"""Heuristic table extraction to CSV from the text layer.

Strategy: group positioned text items into lines by y coordinate, split each
line into cells by large x gaps (or 2+ spaces in plain text), then align
columns across rows by cell index. Works for monospaced / space-aligned
tables that exist in the text layer; it is not a layout-analysis engine.
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from .parser import TextItem, load_pdf

_GAP_FACTOR = 1.2  # gap > font_size * factor starts a new cell


def lines_to_cells(lines: list[str]) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in lines:
        if not line.strip():
            continue
        cells = [c.strip() for c in re.split(r"\s{2,}|\t", line.strip())]
        rows.append([c for c in cells if c != ""] or [line.strip()])
    return rows


def items_to_cells(items: list[TextItem], y_tolerance: float = 2.0) -> list[list[str]]:
    if not items:
        return []
    lines: list[list[TextItem]] = []
    for item in sorted(items, key=lambda i: (-i.y, i.x)):
        for line in lines:
            if abs(line[0].y - item.y) <= y_tolerance:
                line.append(item)
                break
        else:
            lines.append([item])
    rows: list[list[str]] = []
    for line in lines:
        line.sort(key=lambda i: i.x)
        cells: list[str] = []
        current = ""
        prev_end: float | None = None
        for it in line:
            if prev_end is not None:
                gap = it.x - prev_end
                if gap > it.font_size * _GAP_FACTOR:
                    cells.append(current.strip())
                    current = ""
                elif gap > it.font_size * 0.3 and current and not current.endswith(" "):
                    current += " "
            current += it.text
            prev_end = it.x + len(it.text) * it.font_size * 0.5
        if current.strip():
            cells.append(current.strip())
        if cells:
            rows.append(cells)
    return rows


def normalize_rows(rows: list[list[str]]) -> list[list[str]]:
    """Pad rows to the widest row length so the CSV is rectangular."""
    width = max((len(r) for r in rows), default=0)
    return [r + [""] * (width - len(r)) for r in rows]


def detect_table(rows: list[list[str]], min_rows: int = 2, min_cols: int = 2) -> bool:
    """A block counts as a table when most rows share >= min_cols cells."""
    if len(rows) < min_rows:
        return False
    multi = sum(1 for r in rows if len(r) >= min_cols)
    return multi >= max(2, len(rows) // 2)


def extract_table_rows(path: str | Path, page: int | None = None) -> list[list[str]]:
    doc = load_pdf(path)
    pages = [doc.pages[page]] if page is not None else doc.pages
    rows: list[list[str]] = []
    for p in pages:
        rows.extend(items_to_cells(p.items))
    return normalize_rows(rows)


def rows_to_csv(rows: list[list[str]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerows(rows)
    return buf.getvalue()


def extract_table_csv(path: str | Path, page: int | None = None) -> str:
    return rows_to_csv(extract_table_rows(path, page=page))


def write_table_csv(source: str | Path, output: str | Path,
                    page: int | None = None) -> Path:
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(extract_table_csv(source, page=page), encoding="utf-8")
    return out
