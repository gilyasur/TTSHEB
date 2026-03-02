import argparse
import asyncio
import io
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import edge_tts
from mutagen.mp3 import MP3
from bs4 import BeautifulSoup
from ebooklib import epub, ITEM_DOCUMENT


DEFAULT_VOICE = "he-IL-AvriNeural"
DEFAULT_CHUNK_SIZE = 900  # characters, conservative for edge-tts


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a Hebrew EPUB book to an audiobook using edge-tts."
    )
    parser.add_argument(
        "epub_path",
        type=Path,
        help="Path to the input .epub file.",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=None,
        help="Optional output directory. Defaults to ./[Book_Title]_Audio",
    )
    parser.add_argument(
        "--voice",
        type=str,
        default=DEFAULT_VOICE,
        help=f"edge-tts voice to use (default: {DEFAULT_VOICE})",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=DEFAULT_CHUNK_SIZE,
        help=f"Maximum characters per TTS chunk (default: {DEFAULT_CHUNK_SIZE})",
    )
    parser.add_argument(
        "--chapter",
        type=int,
        default=None,
        help="Optional 1-based index of a single chapter to process (e.g. 2 for the second chapter).",
    )
    parser.add_argument(
        "--pronunciation-map",
        type=Path,
        default=None,
        help="Optional JSON file with word->replacement map to improve TTS pronunciation (e.g., with niqqud).",
    )
    parser.add_argument(
        "--align",
        action="store_true",
        help="After generating each chapter, run Whisper to align audio (pip install openai-whisper). Best karaoke sync.",
    )
    return parser.parse_args()


def slugify(value: str, allow_unicode: bool = False) -> str:
    """
    Simplified slugify to create safe directory/file names.
    """
    value = str(value)
    if allow_unicode:
        value = re.sub(r"\s+", "_", value, flags=re.U).strip("_")
        value = re.sub(r"[^\w\-_.]", "", value, flags=re.U)
    else:
        value = re.sub(r"[^\w\s-]", "", value).strip().lower()
        value = re.sub(r"[\s_-]+", "_", value)
    return value or "book"


def load_pronunciation_map(path: Optional[Path]) -> Dict[str, str]:
    """
    Load a JSON pronunciation map file if provided.
    The JSON should be: { "מקור": "תִּיקוּן" }.
    """
    if path is None:
        return {}
    if not path.exists():
        print(f"Pronunciation map file not found: {path}. Ignoring.")
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            print(f"Pronunciation map file {path} does not contain a JSON object. Ignoring.")
            return {}
        return {str(k): str(v) for k, v in data.items()}
    except Exception as e:
        print(f"Failed to load pronunciation map from {path}: {e}. Ignoring.")
        return {}


def apply_pronunciation_map(text: str, mapping: Dict[str, str]) -> str:
    """
    Replace specific words/names using the pronunciation map.
    Replacements are done on whole words to avoid touching substrings.
    """
    if not mapping:
        return text

    pattern = re.compile(
        "|".join(rf"(?<!\w){re.escape(k)}(?!\w)" for k in mapping.keys())
    )

    def _replacer(match: re.Match) -> str:
        matched = match.group(0)
        return mapping.get(matched, matched)

    return pattern.sub(_replacer, text)


def get_book_and_output_dir(epub_path: Path, output_dir: Optional[Path]) -> Tuple[epub.EpubBook, Path]:
    if not epub_path.exists():
        raise FileNotFoundError(f"EPUB file not found: {epub_path}")

    book = epub.read_epub(str(epub_path))

    if output_dir is not None:
        final_output_dir = output_dir
    else:
        # Try to infer title from metadata
        title = None
        metadata = book.get_metadata("DC", "title")
        if metadata:
            title = metadata[0][0]
        if not title:
            title = epub_path.stem
        safe_title = slugify(title, allow_unicode=True)
        final_output_dir = epub_path.parent / f"{safe_title}_Audio"

    final_output_dir.mkdir(parents=True, exist_ok=True)
    return book, final_output_dir


def clean_chapter_text(html_content: bytes) -> str:
    soup = BeautifulSoup(html_content, "lxml")

    for element in soup(["script", "style"]):
        element.decompose()

    text = soup.get_text(separator="\n")
    # Normalize whitespace and remove excessive blank lines
    lines = [line.strip() for line in text.splitlines()]
    non_empty_lines = [line for line in lines if line]
    return "\n\n".join(non_empty_lines)


def get_chapters(book: epub.EpubBook) -> List[Tuple[str, str]]:
    """
    Return list of (chapter_title, chapter_text).
    Empty or image-only chapters are skipped.
    """
    chapters: List[Tuple[str, str]] = []

    # Map item ids to titles from the spine where possible
    spine_id_to_title = {}
    for order, (item_id, _) in enumerate(book.spine, start=1):
        item = book.get_item_with_id(item_id)
        if item is None:
            continue
        title = getattr(item, "title", None) or f"Chapter {order}"
        spine_id_to_title[item_id] = title

    for item in book.get_items_of_type(ITEM_DOCUMENT):
        raw_html = item.get_content()
        text = clean_chapter_text(raw_html)
        if not text.strip():
            continue

        chapter_id = item.get_id()
        title = spine_id_to_title.get(chapter_id) or getattr(item, "title", None) or chapter_id

        chapters.append((str(title), text))

    return chapters


def chunk_long_paragraph(paragraph: str, max_chars: int) -> List[str]:
    """
    Break an overly long paragraph into smaller chunks without cutting words.
    """
    words = paragraph.split()
    chunks: List[str] = []
    current: List[str] = []
    current_len = 0

    for word in words:
        additional = len(word) + (1 if current else 0)
        if current_len + additional > max_chars and current:
            chunks.append(" ".join(current))
            current = [word]
            current_len = len(word)
        else:
            current.append(word)
            current_len += additional

    if current:
        chunks.append(" ".join(current))

    return chunks


def chunk_text(text: str, max_chars: int) -> List[str]:
    """
    Split chapter text into chunks of at most max_chars characters,
    respecting paragraph boundaries where possible.
    """
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: List[str] = []
    current_chunk: List[str] = []
    current_len = 0

    for para in paragraphs:
        if len(para) > max_chars:
            if current_chunk:
                chunks.append("\n\n".join(current_chunk))
                current_chunk = []
                current_len = 0
            chunks.extend(chunk_long_paragraph(para, max_chars))
            continue

        para_len = len(para)
        separator_len = 2 if current_chunk else 0

        if current_len + separator_len + para_len <= max_chars:
            if current_chunk:
                current_chunk.append(para)
                current_len += separator_len + para_len
            else:
                current_chunk = [para]
                current_len = para_len
        else:
            if current_chunk:
                chunks.append("\n\n".join(current_chunk))
            current_chunk = [para]
            current_len = para_len

    if current_chunk:
        chunks.append("\n\n".join(current_chunk))

    return chunks


async def synthesize_chunk_to_temp(
    text: str,
    voice: str,
) -> Tuple[bytes, List[Tuple[float, str]]]:
    """
    Synthesize a chunk to a bytes buffer. Returns (audio_bytes, [(offset_sec, word), ...]).
    Offsets are relative to the start of this chunk.
    """
    buf = io.BytesIO()
    chunk_words: List[Tuple[float, str]] = []
    communicate = edge_tts.Communicate(text=text, voice=voice)
    async for msg in communicate.stream():
        if msg["type"] == "audio":
            buf.write(msg["data"])
        elif msg["type"] == "WordBoundary":
            offset_100ns = msg.get("offset", 0)
            offset_sec = float(offset_100ns) / 10_000_000.0
            word_text = msg.get("text", "")
            if word_text:
                chunk_words.append((offset_sec, word_text))
    return buf.getvalue(), chunk_words


def get_mp3_duration_sec(data: bytes) -> float:
    """Get duration of MP3 bytes in seconds."""
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        f.write(data)
        path = f.name
    try:
        return MP3(path).info.length
    finally:
        Path(path).unlink(missing_ok=True)


def run_whisper_align(mp3_path: Path, model_size: str = "medium") -> bool:
    """Align MP3 with Whisper, overwrite .timings.json. Returns True on success."""
    try:
        import certifi
        import os
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
        os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())
        import whisper
    except ImportError:
        print("  Install whisper for --align: pip install openai-whisper")
        return False
    timings_path = mp3_path.with_suffix(".timings.json")
    print(f"  Aligning with Whisper ({model_size})...")
    model = whisper.load_model(model_size)
    has_word_ts = model_size in ("medium", "large", "large-v2", "large-v3")
    result = model.transcribe(str(mp3_path), language="he", word_timestamps=has_word_ts)
    word_timings = []
    for seg in result.get("segments", []):
        words = seg.get("words") if has_word_ts else None
        if words:
            for w in words:
                t = w.get("start", seg.get("start", 0))
                word_timings.append({"time": t, "word": w.get("word", "").strip()})
        else:
            text = seg.get("text", "").strip()
            if text:
                word_timings.append({"time": seg.get("start", 0), "word": text})
    if not word_timings:
        return False
    timings_path.write_text(json.dumps(word_timings, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  Saved {len(word_timings)} word timings from audio")
    return True


def format_chapter_filename(index: int, title: str) -> str:
    safe_title = slugify(title, allow_unicode=True)
    prefix = f"{index:02d}"
    return f"{prefix}_{safe_title}.mp3"


async def process_chapter(
    index: int,
    title: str,
    text: str,
    output_dir: Path,
    voice: str,
    chunk_size: int,
    align: bool = False,
) -> None:
    """
    Convert a single chapter's text to an MP3 file.
    """
    print(f"Processing Chapter {index}: {title}...")
    chunks = chunk_text(text, max_chars=chunk_size)
    if not chunks:
        print(f"  Skipping Chapter {index}: no text after chunking.")
        return

    output_path = output_dir / format_chapter_filename(index, title)
    text_path = output_path.with_suffix(".txt")
    timings_path = output_path.with_suffix(".timings.json")

    try:
        word_timings: List[Dict[str, float]] = []
        base_offset = 0.0
        with output_path.open("wb") as f:
            for chunk_idx, chunk in enumerate(chunks, start=1):
                try:
                    print(f"  - Synthesizing chunk {chunk_idx}/{len(chunks)}...")
                    chunk_bytes, chunk_words = await synthesize_chunk_to_temp(chunk, voice=voice)
                    real_duration = get_mp3_duration_sec(chunk_bytes)
                    tts_duration = max((o for o, _ in chunk_words), default=real_duration)
                    if tts_duration <= 0:
                        tts_duration = real_duration
                    scale = real_duration / tts_duration if tts_duration else 1.0
                    for offset_sec, word_text in chunk_words:
                        word_timings.append({
                            "time": base_offset + offset_sec * scale,
                            "word": word_text,
                        })
                    base_offset += real_duration
                    f.write(chunk_bytes)
                except Exception as e:
                    print(f"  ! Error in chunk {chunk_idx}: {e}. Continuing with next chunk.")
        text_path.write_text(text, encoding="utf-8")
        try:
            timings_path.write_text(
                json.dumps(word_timings, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception as e:
            print(f"  ! Failed to write timings for Chapter {index}: {e}")
        print(f"Finished Chapter {index}: saved to {output_path}")
        if align:
            run_whisper_align(output_path)
    except Exception as e:
        print(f"!! Failed to write Chapter {index} ({title}): {e}")


async def convert_epub_to_audiobook(
    epub_path: Path,
    output_dir: Optional[Path],
    voice: str,
    chunk_size: int,
    chapter: Optional[int] = None,
    pronunciation_map_path: Optional[Path] = None,
    align: bool = False,
) -> None:
    book, final_output_dir = get_book_and_output_dir(epub_path, output_dir)
    chapters = get_chapters(book)

    pron_map = load_pronunciation_map(pronunciation_map_path)

    if not chapters:
        print("No text chapters found in EPUB.")
        return

    print(f"Found {len(chapters)} chapters. Output directory: {final_output_dir}")
    if chapter is not None:
        if chapter < 1 or chapter > len(chapters):
            print(f"Requested chapter {chapter} is out of range (1-{len(chapters)}).")
            return
        print(f"Processing only chapter {chapter}.")

    for idx, (title, text) in enumerate(chapters, start=1):
        if chapter is not None and idx != chapter:
            continue
        text_for_tts = apply_pronunciation_map(text, pron_map)
        await process_chapter(
            index=idx,
            title=title,
            text=text_for_tts,
            output_dir=final_output_dir,
            voice=voice,
            chunk_size=chunk_size,
            align=align,
        )

    print("Conversion completed.")


def main() -> None:
    args = parse_args()
    asyncio.run(
        convert_epub_to_audiobook(
            epub_path=args.epub_path,
            output_dir=args.output_dir,
            voice=args.voice,
            chunk_size=args.chunk_size,
            chapter=args.chapter,
            pronunciation_map_path=args.pronunciation_map,
            align=args.align,
        )
    )


if __name__ == "__main__":
    main()

