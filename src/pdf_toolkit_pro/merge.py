"""Page-level merge, split and extraction.

Pages are re-rendered from their extracted text items and original page
sizes, so merged output preserves the text layer and geometry. Vector
graphics and images are not carried over (see README limitations).
"""
from __future__ import annotations

from pathlib import Path

from .parser import PDFDocument, PDFError, load_pdf
from .writer import PageSpec, write_pdf


def _page_spec(doc: PDFDocument, index: int) -> PageSpec:
    page = doc.pages[index]
    return PageSpec.from_items(page.items, width=page.width, height=page.height)


def merge_pdfs(inputs: list[str | Path], output: str | Path,
               info: dict[str, str] | None = None) -> Path:
    """Merge PDFs in order into one output file. Returns output path."""
    if not inputs:
        raise PDFError("merge_pdfs requires at least one input file")
    specs: list[PageSpec] = []
    for path in inputs:
        doc = load_pdf(path)
        specs.extend(_page_spec(doc, i) for i in range(doc.page_count))
    merged_info = dict(info or {})
    if not merged_info:
        first_info = load_pdf(inputs[0]).info()
        if first_info.get("Title"):
            merged_info["Title"] = first_info["Title"]
    return write_pdf(output, specs, info=merged_info or None)


def extract_pages(source: str | Path, pages: list[int], output: str | Path) -> Path:
    """Extract the given 0-based page indexes (in the given order) to output."""
    doc = load_pdf(source)
    if not pages:
        raise PDFError("extract_pages requires at least one page index")
    specs: list[PageSpec] = []
    for idx in pages:
        if not 0 <= idx < doc.page_count:
            raise PDFError(f"page index {idx} out of range (0..{doc.page_count - 1})")
        specs.append(_page_spec(doc, idx))
    return write_pdf(output, specs, info=doc.info() or None)


def split_pdf(source: str | Path, out_dir: str | Path,
              pattern: str = "{stem}_p{page:03d}.pdf") -> list[Path]:
    """Split every page into its own PDF file. Returns created paths in order."""
    doc = load_pdf(source)
    src = Path(source)
    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    for i in range(doc.page_count):
        name = pattern.format(stem=src.stem, page=i + 1, index=i)
        target = dest / name
        write_pdf(target, [_page_spec(doc, i)], info=doc.info() or None)
        created.append(target)
    return created


def parse_page_range(spec: str, page_count: int) -> list[int]:
    """Parse a 1-based range spec like '1-3,5' into 0-based indexes."""
    result: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo_s, hi_s = part.split("-", 1)
            lo, hi = int(lo_s), int(hi_s)
            if lo > hi:
                raise PDFError(f"invalid page range: {part}")
            result.extend(range(lo - 1, hi))
        else:
            result.append(int(part) - 1)
    for idx in result:
        if not 0 <= idx < page_count:
            raise PDFError(f"page {idx + 1} out of range (document has {page_count} pages)")
    return result
