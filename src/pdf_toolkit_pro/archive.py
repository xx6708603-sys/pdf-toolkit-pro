"""Batch renaming and archiving with conflict handling, logs and dry-run."""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Callable

from .parser import PDFError, load_pdf
from .text import first_line

_ILLEGAL = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def sanitize_filename(name: str, max_len: int = 80) -> str:
    cleaned = _ILLEGAL.sub("_", name).strip().strip(".")
    cleaned = re.sub(r"\s+", "_", cleaned)
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip("_")
    return cleaned or "untitled"


def _file_date(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d")


def build_new_name(path: str | Path, pattern: str = "{date}_{title}",
                   index: int = 1) -> str:
    """Expand pattern fields: {title} {author} {date} {firstline}
    {name} {stem} {pages} {index}. Falls back gracefully on bad PDFs."""
    p = Path(path)
    info: dict[str, str] = {}
    pages = ""
    first = ""
    try:
        doc = load_pdf(p)
        info = doc.info()
        pages = str(doc.page_count)
        first = first_line(p)
    except PDFError:
        first = ""
    values = {
        "title": info.get("Title", "") or first or p.stem,
        "author": info.get("Author", "") or "unknown",
        "date": _file_date(p),
        "firstline": first or p.stem,
        "name": p.name,
        "stem": p.stem,
        "pages": pages or "0",
        "index": f"{index:03d}",
    }
    try:
        expanded = pattern.format(**values)
    except (KeyError, IndexError) as exc:
        raise PDFError(f"invalid rename pattern {pattern!r}: {exc}") from exc
    return sanitize_filename(expanded) + ".pdf"


def _unique_target(target: Path, taken: set[Path], strategy: str) -> Path | None:
    if target not in taken and not target.exists():
        return target
    if strategy == "skip":
        return None
    if strategy == "overwrite":
        return target
    if strategy == "suffix":
        stem, suffix = target.stem, target.suffix
        n = 1
        while True:
            candidate = target.with_name(f"{stem}_{n}{suffix}")
            if candidate not in taken and not candidate.exists():
                return candidate
            n += 1
    raise PDFError(f"unknown conflict strategy: {strategy}")


def _archive_subdir(path: Path, rule: str | Callable[[Path], str]) -> str:
    if callable(rule):
        return sanitize_filename(str(rule(path)))
    if rule == "author":
        try:
            author = load_pdf(path).info().get("Author", "")
        except PDFError:
            author = ""
        return sanitize_filename(author or "unknown")
    if rule == "year":
        return _file_date(path)[:4]
    if rule == "title_initial":
        name = build_new_name(path, "{title}")
        return sanitize_filename(name[:1].upper() or "#")
    if rule == "none":
        return ""
    raise PDFError(f"unknown archive rule: {rule}")


def rename_and_archive(
    sources: list[str | Path],
    out_dir: str | Path,
    pattern: str = "{date}_{title}",
    archive_rule: str | Callable[[Path], str] = "none",
    conflict: str = "suffix",
    dry_run: bool = False,
    copy: bool = True,
    log_path: str | Path | None = None,
) -> list[dict[str, object]]:
    """Rename (and optionally archive into subdirectories) a batch of PDFs.

    Returns one log record per source: {source, target, action, status}.
    With dry_run=True nothing is written. copy=True keeps originals;
    copy=False moves them. Non-PDF / corrupted inputs are logged as
    skipped instead of crashing the batch.
    """
    dest_root = Path(out_dir)
    records: list[dict[str, object]] = []
    taken: set[Path] = set()
    for idx, source in enumerate(sources, start=1):
        src = Path(source)
        record: dict[str, object] = {"source": str(src), "target": "", "action": "", "status": ""}
        if not src.exists():
            record.update(action="skip", status="error: file does not exist")
            records.append(record)
            continue
        if src.suffix.lower() != ".pdf":
            record.update(action="skip", status="error: not a .pdf file")
            records.append(record)
            continue
        try:
            load_pdf(src)  # validate before planning any write
        except PDFError as exc:
            record.update(action="skip", status=f"error: {exc}")
            records.append(record)
            continue
        new_name = build_new_name(src, pattern=pattern, index=idx)
        subdir = _archive_subdir(src, archive_rule)
        target = dest_root / subdir / new_name if subdir else dest_root / new_name
        unique = _unique_target(target, taken, conflict)
        if unique is None:
            record.update(target=str(target), action="skip", status="conflict: target exists")
            records.append(record)
            continue
        taken.add(unique)
        record["target"] = str(unique)
        record["action"] = "copy" if copy else "move"
        if dry_run:
            record["status"] = "dry-run"
        else:
            unique.parent.mkdir(parents=True, exist_ok=True)
            if copy:
                shutil.copy2(src, unique)
            else:
                shutil.move(str(src), str(unique))
            record["status"] = "ok"
        records.append(record)
    if log_path is not None and not dry_run:
        log_file = Path(log_path)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        log_file.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    return records
