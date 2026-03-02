"""
Align audio to text using Whisper - generates .timings.json from the actual audio.
Run after main.py to get karaoke-perfect sync (timings derived from the audio itself).

Usage:
  python align_audio.py path/to/chapter.mp3
  python align_audio.py path/to/Audio_folder   # all .mp3 in folder
"""
import json
import sys
from pathlib import Path


def align_mp3(mp3_path: Path, model_size: str = "base") -> bool:
    """Run Whisper on MP3, save word timings to .timings.json. Returns True on success."""
    try:
        import certifi
        import os
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
        os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())
        import whisper
    except ImportError:
        print("Install whisper: pip install openai-whisper")
        return False

    txt_path = mp3_path.with_suffix(".txt")
    timings_path = mp3_path.with_suffix(".timings.json")
    if not txt_path.exists():
        print(f"  Skip {mp3_path.name}: no .txt")
        return False

    print(f"  Aligning {mp3_path.name}...")
    model = whisper.load_model(model_size)
    # base/small don't support word_timestamps; medium+ do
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
            # fallback: use segment text as one "word"
            text = seg.get("text", "").strip()
            if text:
                word_timings.append({"time": seg.get("start", 0), "word": text})

    if not word_timings:
        print(f"  No words from Whisper for {mp3_path.name}")
        return False

    timings_path.write_text(json.dumps(word_timings, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  Saved {len(word_timings)} words to {timings_path.name}")
    return True


def main():
    if len(sys.argv) < 2:
        print("Usage: python align_audio.py <file.mp3 or folder>")
        sys.exit(1)
    p = Path(sys.argv[1])
    model = sys.argv[2] if len(sys.argv) > 2 else "medium"
    if model not in ("tiny", "base", "small", "medium", "large", "large-v2", "large-v3"):
        model = "medium"
    if p.is_file() and p.suffix.lower() == ".mp3":
        align_mp3(p, model)
    elif p.is_dir():
        for mp3 in sorted(p.glob("*.mp3")):
            align_mp3(mp3, model)
    else:
        print("Provide an .mp3 file or a folder containing .mp3 files")
        sys.exit(1)


if __name__ == "__main__":
    main()
