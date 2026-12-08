import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pdf_toolkit_pro import (
    CorruptedPDFError,
    EncryptedPDFError,
    NotPDFError,
    PageSpec,
    build_pdf,
    load_pdf,
    write_pdf,
    write_text_pdf,
)
from pdf_toolkit_pro.parser import PDFDocument
import tempfile


class TestWriterParserRoundTrip(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_write_then_read_text_matches(self):
        path = write_text_pdf(self.dir / "a.pdf", "Hello office world\nSecond line here")
        doc = load_pdf(path)
        self.assertEqual(doc.page_count, 1)
        self.assertEqual(doc.extract_text(), "Hello office world\nSecond line here")

    def test_page_count_and_sizes(self):
        pages = [PageSpec(lines=["p1"]), PageSpec(lines=["p2"], width=612, height=792)]
        path = write_pdf(self.dir / "b.pdf", pages)
        doc = load_pdf(path)
        self.assertEqual(doc.page_count, 2)
        self.assertEqual(doc.page_sizes(), [(595.0, 842.0), (612.0, 792.0)])

    def test_uncompressed_stream_also_parses(self):
        path = write_pdf(self.dir / "c.pdf", [PageSpec(lines=["plain stream"])], compress=False)
        self.assertEqual(load_pdf(path).extract_text(), "plain stream")

    def test_special_characters_escape_roundtrip(self):
        text = "Cost (final) \\ total\nQuote 'ok'"
        path = write_text_pdf(self.dir / "d.pdf", text)
        self.assertEqual(load_pdf(path).extract_text(), text)

    def test_xref_offsets_are_correct(self):
        data = build_pdf([PageSpec(lines=["xref check"])])
        text = data.decode("latin-1")
        xref_pos = int(text.split("startxref\n")[1].split("\n")[0])
        self.assertTrue(text[xref_pos:].startswith("xref"))
        # every in-use xref entry must point at its object header
        lines = text[xref_pos:].splitlines()
        count = int(lines[1].split()[1])
        for i in range(1, count):
            offset = int(lines[2 + i].split()[0])
            self.assertTrue(text[offset:].startswith(f"{i} 0 obj"), f"object {i} offset wrong")

    def test_version_reported(self):
        path = write_text_pdf(self.dir / "e.pdf", "v")
        self.assertEqual(load_pdf(path).version, "1.4")

    def test_many_lines_paginate(self):
        text = "\n".join(f"line {i}" for i in range(100))
        path = write_text_pdf(self.dir / "f.pdf", text, lines_per_page=45)
        doc = load_pdf(path)
        self.assertEqual(doc.page_count, 3)
        self.assertIn("line 99", doc.extract_text())


class TestErrorHandling(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_non_pdf_rejected(self):
        path = self.dir / "note.txt"
        path.write_text("just text, not a pdf", encoding="utf-8")
        with self.assertRaises(NotPDFError):
            load_pdf(path)

    def test_truncated_pdf_rejected(self):
        good = build_pdf([PageSpec(lines=["x"])])
        path = self.dir / "trunc.pdf"
        path.write_bytes(good[: len(good) // 2])
        with self.assertRaises(CorruptedPDFError):
            load_pdf(path)

    def test_encrypted_flag_rejected(self):
        good = build_pdf([PageSpec(lines=["secret"])])
        hacked = good.replace(b"/Root 1 0 R", b"/Root 1 0 R /Encrypt 99 0 R")
        path = self.dir / "enc.pdf"
        path.write_bytes(hacked)
        with self.assertRaises(EncryptedPDFError):
            load_pdf(path)

    def test_missing_file_error(self):
        with self.assertRaises(Exception):
            load_pdf(self.dir / "nope.pdf")

    def test_page_index_out_of_range(self):
        doc = PDFDocument(build_pdf([PageSpec(lines=["only"])]))
        with self.assertRaises(Exception):
            doc.extract_text(page=5)


if __name__ == "__main__":
    unittest.main()
