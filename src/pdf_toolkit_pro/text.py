"""Text extraction helpers built on the parser."""
from __future__ import annotations

from pathlib import Path

from .parser import PDFDocument, TextItem, load_pdf


def extract_text(path: str | Path, page: int | None = None) -> str:
    return load_pdf(path).extract_text(page=page)


def extract_pages(path: str | Path) -> list[str]:
    doc = load_pdf(path)
    return [p.text for p in doc.pages]


def extract_items(path: str | Path, page: int = 0) -> list[TextItem]:
    doc = load_pdf(path)
    return list(doc.pages[page].items)


def first_line(path: str | Path) -> str:
    doc = load_pdf(path)
    for page in doc.pages:
        for line in page.text.split("\n"):
            if line.strip():
                return line.strip()
    return ""


def word_count(path: str | Path) -> int:
    return len(extract_text(path).split())


def search_text(path: str | Path, needle: str) -> list[tuple[int, str]]:
    """Return (page_index, line) pairs containing needle (case-sensitive)."""
    doc: PDFDocument = load_pdf(path)
    hits: list[tuple[int, str]] = []
    for page in doc.pages:
        for line in page.text.split("\n"):
            if needle in line:
                hits.append((page.index, line))
    return hits
