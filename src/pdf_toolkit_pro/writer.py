"""Self-written PDF writer producing spec-shaped files with a correct xref table."""
from __future__ import annotations

import zlib
from dataclasses import dataclass, field
from pathlib import Path

from .parser import PDFError, TextItem

A4 = (595.0, 842.0)
LETTER = (612.0, 792.0)


@dataclass
class PageSpec:
    """One output page: either plain lines or positioned text items."""

    lines: list[str] = field(default_factory=list)
    items: list[TextItem] = field(default_factory=list)
    width: float = A4[0]
    height: float = A4[1]
    font_size: float = 12.0
    margin: float = 56.0
    leading: float = 16.0

    @classmethod
    def from_text(cls, text: str, width: float = A4[0], height: float = A4[1],
                  font_size: float = 12.0) -> "PageSpec":
        return cls(lines=text.split("\n"), width=width, height=height, font_size=font_size)

    @classmethod
    def from_items(cls, items: list[TextItem], width: float, height: float) -> "PageSpec":
        return cls(items=list(items), width=width, height=height)


def _escape_literal(text: str) -> bytes:
    raw = text.encode("latin-1", errors="replace")
    out = raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    out = out.replace(b"\n", b"\\n").replace(b"\r", b"\\r")
    return b"(" + out + b")"


def encode_pdf_string(text: str) -> bytes:
    """Encode a PDF text string: literal when ASCII-safe, else UTF-16BE hex."""
    if all(32 <= ord(ch) <= 126 for ch in text):
        return _escape_literal(text)
    raw = b"\xfe\xff" + text.encode("utf-16-be")
    return b"<" + raw.hex().encode("ascii") + b">"


def _content_stream(page: PageSpec) -> bytes:
    parts: list[bytes] = [b"BT"]
    if page.items:
        current_size: float | None = None
        for item in page.items:
            if item.font_size != current_size:
                parts.append(f"/F1 {item.font_size:g} Tf".encode("ascii"))
                current_size = item.font_size
            parts.append(f"1 0 0 1 {item.x:g} {item.y:g} Tm".encode("ascii"))
            parts.append(encode_pdf_string(item.text) + b" Tj")
    else:
        parts.append(f"/F1 {page.font_size:g} Tf".encode("ascii"))
        parts.append(f"{page.leading:g} TL".encode("ascii"))
        x = page.margin
        y = page.height - page.margin
        parts.append(f"{x:g} {y:g} Td".encode("ascii"))
        for i, line in enumerate(page.lines):
            if i > 0:
                parts.append(b"T*")
            parts.append(encode_pdf_string(line) + b" Tj")
    parts.append(b"ET")
    return b"\n".join(parts)


def build_pdf(pages: list[PageSpec], info: dict[str, str] | None = None,
              compress: bool = True) -> bytes:
    """Build a complete PDF byte string from page specs."""
    if not pages:
        raise PDFError("cannot build a PDF with zero pages")
    objects: list[bytes] = []  # index 0 -> object 1

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog_num = 1
    pages_num = 2
    font_num = 3
    objects.append(b"")  # catalog slot, filled below
    objects.append(b"")  # pages slot, filled below
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")

    page_nums: list[int] = []
    for page in pages:
        content = _content_stream(page)
        if compress:
            data = zlib.compress(content)
            stream_body = (
                b"<< /Length " + str(len(data)).encode("ascii") +
                b" /Filter /FlateDecode >>\nstream\n" + data + b"\nendstream"
            )
        else:
            stream_body = (
                b"<< /Length " + str(len(content)).encode("ascii") +
                b" >>\nstream\n" + content + b"\nendstream"
            )
        content_num = add(stream_body)
        page_body = (
            b"<< /Type /Page /Parent " + str(pages_num).encode("ascii") +
            b" 0 R /MediaBox [0 0 " + f"{page.width:g} {page.height:g}".encode("ascii") +
            b"] /Resources << /Font << /F1 " + str(font_num).encode("ascii") +
            b" 0 R >> >> /Contents " + str(content_num).encode("ascii") + b" 0 R >>"
        )
        page_nums.append(add(page_body))

    info_num: int | None = None
    if info:
        entries = []
        for key, value in info.items():
            entries.append(b"/" + key.encode("ascii") + b" " + encode_pdf_string(str(value)))
        info_num = add(b"<< " + b" ".join(entries) + b" >>")

    kids = b" ".join(f"{n} 0 R".encode("ascii") for n in page_nums)
    objects[pages_num - 1] = (
        b"<< /Type /Pages /Kids [" + kids + b"] /Count " +
        str(len(page_nums)).encode("ascii") + b" >>"
    )
    objects[catalog_num - 1] = (
        b"<< /Type /Catalog /Pages " + str(pages_num).encode("ascii") + b" 0 R >>"
    )

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for idx, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{idx} 0 obj\n".encode("ascii") + body + b"\nendobj\n"
    xref_pos = len(out)
    count = len(objects) + 1
    out += f"xref\n0 {count}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode("ascii")
    trailer = b"<< /Size " + str(count).encode("ascii") + b" /Root " + str(catalog_num).encode("ascii") + b" 0 R"
    if info_num is not None:
        trailer += b" /Info " + str(info_num).encode("ascii") + b" 0 R"
    trailer += b" >>"
    out += b"trailer\n" + trailer + b"\nstartxref\n" + str(xref_pos).encode("ascii") + b"\n%%EOF\n"
    return bytes(out)


def write_pdf(path: str | Path, pages: list[PageSpec],
              info: dict[str, str] | None = None, compress: bool = True) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(build_pdf(pages, info=info, compress=compress))
    return p


def write_text_pdf(path: str | Path, text: str, info: dict[str, str] | None = None,
                   lines_per_page: int = 45) -> Path:
    lines = text.split("\n")
    pages = [
        PageSpec(lines=lines[i:i + lines_per_page])
        for i in range(0, max(len(lines), 1), lines_per_page)
    ]
    return write_pdf(path, pages, info=info)
