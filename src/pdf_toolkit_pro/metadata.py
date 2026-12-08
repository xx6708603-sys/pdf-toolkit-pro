"""Document metadata (Info dictionary) reading, writing and reporting."""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime, timezone
from pathlib import Path

from .parser import PDFDocument, load_pdf
from .writer import PageSpec, write_pdf

INFO_KEYS = ("Title", "Author", "Subject", "Keywords", "Creator", "Producer",
             "CreationDate", "ModDate")


def parse_info_dict(body: bytes) -> dict[str, str]:
    """Parse an Info dictionary body into {key: value} strings."""
    text = body.decode("latin-1", errors="replace")
    result: dict[str, str] = {}
    for key in INFO_KEYS:
        m = re.search(r"/" + key + r"\s*\((?:\\.|[^\\()])*\)", text)
        if m:
            literal = m.group(0)
            inner = literal[literal.index("("):]
            from .parser import _parse_literal_string

            value, _ = _parse_literal_string(inner.encode("latin-1"), 0)
            result[key] = value
            continue
        m = re.search(r"/" + key + r"\s*<([0-9A-Fa-f\s]+)>", text)
        if m:
            hexpart = re.sub(r"\s+", "", m.group(1))
            if len(hexpart) % 2:
                hexpart += "0"
            raw = bytes.fromhex(hexpart)
            from .parser import _decode_pdf_text_bytes

            result[key] = _decode_pdf_text_bytes(raw)
    return result


def pdf_date(dt: datetime | None = None) -> str:
    dt = dt or datetime.now(timezone.utc)
    return dt.strftime("D:%Y%m%d%H%M%S+00'00'")


def get_metadata(path: str | Path) -> dict[str, str]:
    return load_pdf(path).info()


def set_metadata(source: str | Path, output: str | Path,
                 title: str | None = None, author: str | None = None,
                 subject: str | None = None, keywords: str | None = None,
                 creator: str | None = None, producer: str | None = None) -> Path:
    """Write a copy of source with updated Info fields (pages preserved)."""
    doc = load_pdf(source)
    info = dict(doc.info())
    updates = {"Title": title, "Author": author, "Subject": subject,
               "Keywords": keywords, "Creator": creator, "Producer": producer}
    for key, value in updates.items():
        if value is not None:
            info[key] = value
    info["ModDate"] = pdf_date()
    info.setdefault("CreationDate", pdf_date())
    specs = [
        PageSpec.from_items(p.items, width=p.width, height=p.height)
        for p in doc.pages
    ]
    return write_pdf(output, specs, info=info)


def metadata_report(paths: list[str | Path]) -> list[dict[str, object]]:
    """One row per file: path, pages, sizes and Info fields (errors included)."""
    rows: list[dict[str, object]] = []
    for path in paths:
        row: dict[str, object] = {"file": str(path)}
        try:
            doc: PDFDocument = load_pdf(path)
            row["status"] = "ok"
            row["pages"] = doc.page_count
            row["version"] = doc.version
            sizes = doc.page_sizes()
            row["first_page_size"] = f"{sizes[0][0]:g}x{sizes[0][1]:g}" if sizes else ""
            info = doc.info()
            for key in INFO_KEYS:
                row[key.lower()] = info.get(key, "")
        except Exception as exc:  # report, never crash the batch
            row["status"] = f"error: {exc}"
            row["pages"] = ""
            row["version"] = ""
            row["first_page_size"] = ""
            for key in INFO_KEYS:
                row[key.lower()] = ""
        rows.append(row)
    return rows


def report_to_csv(rows: list[dict[str, object]]) -> str:
    fields = ["file", "status", "pages", "version", "first_page_size"] + [k.lower() for k in INFO_KEYS]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()
