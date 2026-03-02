"""
Generate a Markdown report of chapter lengths (words, chars, estimated pages)
for an EPUB. Uses only ebooklib + BeautifulSoup (no edge_tts).
"""
import sys
from pathlib import Path

from bs4 import BeautifulSoup
from ebooklib import epub, ITEM_DOCUMENT

WORDS_PER_PAGE = 250  # rough estimate for Hebrew/English prose


def clean_chapter_text(html_content: bytes) -> str:
    soup = BeautifulSoup(html_content, "lxml", from_encoding="utf-8")
    for element in soup(["script", "style"]):
        element.decompose()
    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines()]
    non_empty = [line for line in lines if line]
    return "\n\n".join(non_empty)


def get_chapters(book: epub.EpubBook) -> list[tuple[str, str]]:
    chapters = []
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


def main() -> None:
    epub_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("Blood.epub")
    if not epub_path.exists():
        print(f"File not found: {epub_path}", file=sys.stderr)
        sys.exit(1)

    book = epub.read_epub(str(epub_path))
    chapters = get_chapters(book)

    out_path = epub_path.parent / "chapters_report.md"
    total_words = 0
    total_chars = 0

    lines = [
        f"# דוח פרקים: {epub_path.name}",
        "",
        f"**סה״כ פרקים:** {len(chapters)}",
        "",
        "| # | כותרת | מילים | תווים | עמודים (משוער) |",
        "|---|--------|-------|-------|------------------|",
    ]

    for idx, (title, text) in enumerate(chapters, start=1):
        words = len(text.split())
        chars = len(text)
        pages = round(words / WORDS_PER_PAGE, 1) if words else 0
        total_words += words
        total_chars += chars
        # Escape pipe in title for markdown table
        title_esc = title.replace("|", "\\|")
        lines.append(f"| {idx} | {title_esc} | {words:,} | {chars:,} | {pages} |")

    lines.extend([
        "",
        "---",
        f"**סה״כ מילים:** {total_words:,}",
        f"**סה״כ תווים:** {total_chars:,}",
        f"**סה״כ עמודים (משוער):** {round(total_words / WORDS_PER_PAGE, 1)}",
        "",
        "*אומדן עמודים: ~250 מילים לעמוד.*",
    ])

    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Written: {out_path}")


if __name__ == "__main__":
    main()
