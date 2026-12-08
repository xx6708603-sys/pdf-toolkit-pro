"""Zero-dependency PDF parser: objects, xref basics, FlateDecode, text layer."""
from __future__ import annotations

import re
import zlib
from dataclasses import dataclass, field
from pathlib import Path


class PDFError(Exception):
    """Base class for PDF toolkit errors."""


class NotPDFError(PDFError):
    """Raised when the input is not a PDF file."""


class CorruptedPDFError(PDFError):
    """Raised when a PDF file is structurally corrupted."""


class EncryptedPDFError(PDFError):
    """Raised when a PDF declares encryption (/Encrypt) and cannot be read."""


@dataclass
class PDFObject:
    num: int
    gen: int
    body: bytes  # dictionary / value part (without stream data)
    stream: bytes | None = None

    @property
    def text(self) -> str:
        return self.body.decode("latin-1", errors="replace")

    def get_name(self, key: str) -> str | None:
        m = re.search(r"/" + re.escape(key) + r"\s*/([A-Za-z0-9_+\-.]+)", self.text)
        return m.group(1) if m else None

    def get_ref(self, key: str) -> int | None:
        m = re.search(r"/" + re.escape(key) + r"\s+(\d+)\s+\d+\s+R", self.text)
        return int(m.group(1)) if m else None

    def get_refs(self, key: str) -> list[int]:
        m = re.search(r"/" + re.escape(key) + r"\s*\[(.*?)\]", self.text, re.S)
        if not m:
            single = self.get_ref(key)
            return [single] if single is not None else []
        return [int(x) for x in re.findall(r"(\d+)\s+\d+\s+R", m.group(1))]

    def get_int(self, key: str) -> int | None:
        m = re.search(r"/" + re.escape(key) + r"\s+(-?\d+)(?!\s+\d+\s+R)", self.text)
        return int(m.group(1)) if m else None

    def get_mediabox(self) -> tuple[float, float, float, float] | None:
        m = re.search(
            r"/MediaBox\s*\[\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*\]",
            self.text,
        )
        if not m:
            return None
        return tuple(float(x) for x in m.groups())  # type: ignore[return-value]


@dataclass
class TextItem:
    x: float
    y: float
    text: str
    font_size: float = 12.0


@dataclass
class Page:
    index: int
    mediabox: tuple[float, float, float, float]
    content_refs: list[int]
    items: list[TextItem] = field(default_factory=list)

    @property
    def width(self) -> float:
        return self.mediabox[2] - self.mediabox[0]

    @property
    def height(self) -> float:
        return self.mediabox[3] - self.mediabox[1]

    @property
    def text(self) -> str:
        return items_to_text(self.items)


def items_to_text(items: list[TextItem], y_tolerance: float = 2.0) -> str:
    """Join positioned text items into lines (top-to-bottom, left-to-right)."""
    if not items:
        return ""
    lines: list[list[TextItem]] = []
    for item in sorted(items, key=lambda i: (-i.y, i.x)):
        placed = False
        for line in lines:
            if abs(line[0].y - item.y) <= y_tolerance:
                line.append(item)
                placed = True
                break
        if not placed:
            lines.append([item])
    out_lines = []
    for line in lines:
        line.sort(key=lambda i: i.x)
        parts: list[str] = []
        prev_end: float | None = None
        for it in line:
            if prev_end is not None:
                gap = it.x - prev_end
                if gap > it.font_size * 0.3 and parts and not parts[-1].endswith(" "):
                    parts.append(" ")
            parts.append(it.text)
            prev_end = it.x + len(it.text) * it.font_size * 0.5
        out_lines.append("".join(parts).strip())
    return "\n".join(out_lines)


_OBJ_RE = re.compile(rb"(\d+)\s+(\d+)\s+obj\b(.*?)\bendobj\b", re.S)


def _decode_stream(obj: PDFObject) -> bytes:
    if obj.stream is None:
        return b""
    data = obj.stream
    if "/FlateDecode" in obj.text or "/Fl" in obj.text:
        try:
            return zlib.decompress(data)
        except zlib.error:
            # Try stripping whitespace padding some producers add.
            try:
                return zlib.decompress(data.strip())
            except zlib.error as exc:
                raise CorruptedPDFError(
                    f"object {obj.num}: FlateDecode stream cannot be decompressed"
                ) from exc
    return data


def _parse_objects(data: bytes) -> dict[int, PDFObject]:
    objects: dict[int, PDFObject] = {}
    for m in _OBJ_RE.finditer(data):
        num, gen, raw = int(m.group(1)), int(m.group(2)), m.group(3)
        stream: bytes | None = None
        body = raw
        sidx = raw.find(b"stream")
        if sidx != -1:
            eidx = raw.rfind(b"endstream")
            if eidx == -1:
                raise CorruptedPDFError(f"object {num}: stream without endstream")
            body = raw[:sidx]
            start = sidx + len(b"stream")
            if raw[start:start + 2] == b"\r\n":
                start += 2
            elif raw[start:start + 1] in (b"\n", b"\r"):
                start += 1
            end = eidx
            if raw[end - 2:end] == b"\r\n":
                end -= 2
            elif raw[end - 1:end] in (b"\n", b"\r"):
                end -= 1
            stream = raw[start:end]
        objects[num] = PDFObject(num=num, gen=gen, body=body.strip(), stream=stream)
    return objects


def _parse_trailer(data: bytes) -> dict[str, int | None]:
    info_ref: int | None = None
    root_ref: int | None = None
    encrypt = False
    for m in re.finditer(rb"trailer\s*<<(.*?)>>", data, re.S):
        body = m.group(1).decode("latin-1", errors="replace")
        im = re.search(r"/Info\s+(\d+)\s+\d+\s+R", body)
        if im:
            info_ref = int(im.group(1))
        rm = re.search(r"/Root\s+(\d+)\s+\d+\s+R", body)
        if rm:
            root_ref = int(rm.group(1))
        if "/Encrypt" in body:
            encrypt = True
    if b"/Encrypt" in data and encrypt is False:
        # XRef-stream PDFs carry /Encrypt in the xref stream dictionary.
        encrypt = bool(re.search(rb"/Encrypt\s+\d+\s+\d+\s+R", data))
    return {"info": info_ref, "root": root_ref, "encrypt": 1 if encrypt else 0}


def _unescape_pdf_string(raw: bytes) -> str:
    out = bytearray()
    i = 0
    while i < len(raw):
        c = raw[i]
        if c == 0x5C and i + 1 < len(raw):  # backslash
            nxt = raw[i + 1]
            mapping = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8,
                       ord("f"): 12, ord("("): 40, ord(")"): 41, ord("\\"): 92}
            if nxt in mapping:
                out.append(mapping[nxt])
                i += 2
            elif 48 <= nxt <= 55:  # octal, up to 3 digits
                j = i + 1
                digits = b""
                while j < len(raw) and len(digits) < 3 and 48 <= raw[j] <= 55:
                    digits += bytes([raw[j]])
                    j += 1
                out.append(int(digits, 8) & 0xFF)
                i = j
            elif nxt in (10, 13):  # line continuation
                i += 2
                if nxt == 13 and i < len(raw) and raw[i] == 10:
                    i += 1
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(c)
            i += 1
    return _decode_pdf_text_bytes(bytes(out))


def _decode_pdf_text_bytes(raw: bytes) -> str:
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", errors="replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1", errors="replace")


def _parse_literal_string(data: bytes, start: int) -> tuple[str, int]:
    """Parse a (...) literal starting at index of '('. Return (text, next_index)."""
    depth = 0
    i = start
    buf = bytearray()
    while i < len(data):
        c = data[i]
        if c == 0x5C and depth >= 1 and i + 1 < len(data):
            buf.append(c)
            buf.append(data[i + 1])
            i += 2
            continue
        if c == 0x28:
            depth += 1
            if depth > 1:
                buf.append(c)
        elif c == 0x29:
            depth -= 1
            if depth == 0:
                return _unescape_pdf_string(bytes(buf)), i + 1
            buf.append(c)
        else:
            buf.append(c)
        i += 1
    raise CorruptedPDFError("unterminated literal string in content stream")


_TOKEN_RE = re.compile(
    rb"\[(?P<array>.*?)\]\s*TJ|"
    rb"(?P<num>-?\d+(?:\.\d+)?)|"
    rb"/(?P<name>[A-Za-z0-9_+\-.]+)|"
    rb"(?P<op>[A-Za-z'\"*]+)",
    re.S,
)


def _extract_items_from_content(content: bytes) -> list[TextItem]:
    items: list[TextItem] = []
    x = y = 0.0
    line_x = line_y = 0.0
    font_size = 12.0
    leading = 14.0
    stack: list[object] = []
    i = 0
    n = len(content)
    in_text = False
    while i < n:
        c = content[i]
        if c in b" \t\r\n\x0c\x00":
            i += 1
            continue
        if c == 0x25:  # % comment
            j = content.find(b"\n", i)
            i = n if j == -1 else j + 1
            continue
        if c == 0x28:  # (
            text, i = _parse_literal_string(content, i)
            stack.append(("str", text))
            continue
        if c == 0x3C and content[i + 1:i + 2] != b"<":  # <hex>
            j = content.find(b">", i)
            if j == -1:
                raise CorruptedPDFError("unterminated hex string in content stream")
            hexpart = re.sub(rb"\s+", b"", content[i + 1:j])
            if len(hexpart) % 2:
                hexpart += b"0"
            try:
                raw = bytes.fromhex(hexpart.decode("ascii"))
            except ValueError:
                raw = b""
            stack.append(("str", _decode_pdf_text_bytes(raw)))
            i = j + 1
            continue
        if c == 0x5B:  # [ array for TJ
            depth = 0
            j = i
            parts: list[object] = []
            while j < n:
                ch = content[j]
                if ch == 0x28:
                    text, j = _parse_literal_string(content, j)
                    parts.append(("str", text))
                    continue
                if ch == 0x5B:
                    depth += 1
                    j += 1
                    continue
                if ch == 0x5D:
                    depth -= 1
                    j += 1
                    if depth == 0:
                        break
                    continue
                m = re.match(rb"-?\d+(?:\.\d+)?", content[j:])
                if m and depth == 1:
                    parts.append(("num", float(m.group(0))))
                    j += len(m.group(0))
                    continue
                j += 1
            stack.append(("array", parts))
            i = j
            continue
        m = re.match(rb"-?\d+(?:\.\d+)?", content[i:])
        if m:
            stack.append(("num", float(m.group(0))))
            i += len(m.group(0))
            continue
        m = re.match(rb"/[A-Za-z0-9_+\-.]+", content[i:])
        if m:
            stack.append(("name", m.group(0)[1:].decode("latin-1")))
            i += len(m.group(0))
            continue
        m = re.match(rb"[A-Za-z'\"*]+", content[i:])
        if m:
            op = m.group(0).decode("latin-1")
            i += len(m.group(0))
            nums = [v for k, v in stack if k == "num"]
            if op == "BT":
                in_text = True
                x = y = line_x = line_y = 0.0
            elif op == "ET":
                in_text = False
            elif op == "Tf" and nums:
                font_size = float(nums[-1])
            elif op == "TL" and nums:
                leading = float(nums[-1])
            elif op in ("Td", "TD") and len(nums) >= 2:
                line_x += float(nums[-2])
                line_y += float(nums[-1])
                x, y = line_x, line_y
                if op == "TD":
                    leading = -float(nums[-1])
            elif op == "Tm" and len(nums) >= 6:
                line_x, line_y = float(nums[-2]), float(nums[-1])
                x, y = line_x, line_y
            elif op == "T*":
                line_y -= leading
                x, y = line_x, line_y
            elif op in ("Tj", "'", '"'):
                strs = [v for k, v in stack if k == "str"]
                if op in ("'", '"'):
                    line_y -= leading
                    x, y = line_x, line_y
                if strs and in_text:
                    text = str(strs[-1])
                    if text:
                        items.append(TextItem(x=x, y=y, text=text, font_size=font_size))
                        x += len(text) * font_size * 0.5
            elif op == "TJ":
                arrays = [v for k, v in stack if k == "array"]
                if arrays and in_text:
                    buf: list[str] = []
                    for kind, val in arrays[-1]:  # type: ignore[union-attr]
                        if kind == "str":
                            buf.append(str(val))
                        elif kind == "num" and float(val) < -200:
                            buf.append(" ")
                    text = "".join(buf)
                    if text:
                        items.append(TextItem(x=x, y=y, text=text, font_size=font_size))
                        x += len(text) * font_size * 0.5
            stack = []
            continue
        i += 1
    return items


class PDFDocument:
    """Parsed PDF document (text-layer oriented, zero dependencies)."""

    def __init__(self, data: bytes, source: str = "<bytes>"):
        self.source = source
        if not data.startswith(b"%PDF-"):
            raise NotPDFError(f"{source}: missing %PDF- header, not a PDF file")
        header = data[:32].decode("latin-1", errors="replace")
        m = re.search(r"%PDF-(\d+\.\d+)", header)
        self.version = m.group(1) if m else "unknown"
        if b"%%EOF" not in data[-2048:]:
            raise CorruptedPDFError(f"{source}: missing %%EOF marker (truncated file?)")
        trailer = _parse_trailer(data)
        if trailer["encrypt"]:
            raise EncryptedPDFError(
                f"{source}: PDF declares /Encrypt; encrypted PDFs are not supported"
            )
        self.objects = _parse_objects(data)
        if not self.objects:
            raise CorruptedPDFError(f"{source}: no indirect objects found")
        self.info_ref = trailer["info"]
        self.root_ref = trailer["root"]
        self._pages = self._collect_pages()

    @classmethod
    def from_path(cls, path: str | Path) -> "PDFDocument":
        p = Path(path)
        if not p.exists():
            raise PDFError(f"{p}: file does not exist")
        return cls(p.read_bytes(), source=str(p))

    # -- structure ---------------------------------------------------------
    def _catalog(self) -> PDFObject:
        if self.root_ref is not None and self.root_ref in self.objects:
            return self.objects[self.root_ref]
        for obj in self.objects.values():
            if obj.get_name("Type") == "Catalog":
                return obj
        raise CorruptedPDFError(f"{self.source}: no /Catalog object found")

    def _collect_pages(self) -> list[Page]:
        catalog = self._catalog()
        pages_ref = catalog.get_ref("Pages")
        if pages_ref is None or pages_ref not in self.objects:
            raise CorruptedPDFError(f"{self.source}: catalog has no valid /Pages reference")
        ordered: list[int] = []

        def walk(ref: int, inherited_box: tuple[float, float, float, float] | None, depth: int) -> None:
            if depth > 50:
                raise CorruptedPDFError(f"{self.source}: page tree too deep (cycle?)")
            obj = self.objects.get(ref)
            if obj is None:
                raise CorruptedPDFError(f"{self.source}: page tree references missing object {ref}")
            box = obj.get_mediabox() or inherited_box
            typ = obj.get_name("Type")
            kids = obj.get_refs("Kids")
            if typ == "Page" or (not kids and obj.get_refs("Contents")):
                ordered.append(ref)
                # stash inherited box on the object for later use
                obj._inherited_box = box  # type: ignore[attr-defined]
                return
            if not kids:
                raise CorruptedPDFError(f"{self.source}: /Pages node {ref} has no /Kids")
            for kid in kids:
                walk(kid, box, depth + 1)

        walk(pages_ref, None, 0)
        pages: list[Page] = []
        for idx, ref in enumerate(ordered):
            obj = self.objects[ref]
            box = obj.get_mediabox() or getattr(obj, "_inherited_box", None) or (0.0, 0.0, 612.0, 792.0)
            content_refs = obj.get_refs("Contents")
            items: list[TextItem] = []
            for cref in content_refs:
                cobj = self.objects.get(cref)
                if cobj is None:
                    raise CorruptedPDFError(f"{self.source}: page {idx + 1} references missing content {cref}")
                items.extend(_extract_items_from_content(_decode_stream(cobj)))
            pages.append(Page(index=idx, mediabox=box, content_refs=content_refs, items=items))
        return pages

    # -- public API --------------------------------------------------------
    @property
    def page_count(self) -> int:
        return len(self._pages)

    @property
    def pages(self) -> list[Page]:
        return list(self._pages)

    def page_sizes(self) -> list[tuple[float, float]]:
        return [(p.width, p.height) for p in self._pages]

    def extract_text(self, page: int | None = None) -> str:
        if page is not None:
            if not 0 <= page < len(self._pages):
                raise PDFError(f"page index {page} out of range (0..{len(self._pages) - 1})")
            return self._pages[page].text
        return "\n".join(p.text for p in self._pages)

    def info(self) -> dict[str, str]:
        from .metadata import parse_info_dict

        if self.info_ref is None or self.info_ref not in self.objects:
            return {}
        return parse_info_dict(self.objects[self.info_ref].body)


def load_pdf(path: str | Path) -> PDFDocument:
    return PDFDocument.from_path(path)
