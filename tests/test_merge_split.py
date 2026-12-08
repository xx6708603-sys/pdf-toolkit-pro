import random
import string
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pdf_toolkit_pro import (
    PageSpec,
    extract_pages,
    load_pdf,
    merge_pdfs,
    parse_page_range,
    split_pdf,
    write_pdf,
    write_text_pdf,
)


class TestMergeSplit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.a = write_text_pdf(self.dir / "a.pdf", "Alpha page one\nAlpha detail")
        self.b = write_pdf(self.dir / "b.pdf", [
            PageSpec(lines=["Bravo page one"]),
            PageSpec(lines=["Bravo page two"]),
        ])

    def tearDown(self):
        self.tmp.cleanup()

    def test_merge_page_count_and_order(self):
        out = merge_pdfs([self.a, self.b], self.dir / "merged.pdf")
        doc = load_pdf(out)
        self.assertEqual(doc.page_count, 3)
        self.assertEqual(doc.extract_text(page=0), "Alpha page one\nAlpha detail")
        self.assertEqual(doc.extract_text(page=1), "Bravo page one")
        self.assertEqual(doc.extract_text(page=2), "Bravo page two")

    def test_split_then_merge_roundtrip(self):
        merged = merge_pdfs([self.a, self.b], self.dir / "m.pdf")
        parts = split_pdf(merged, self.dir / "parts")
        self.assertEqual(len(parts), 3)
        for part in parts:
            self.assertEqual(load_pdf(part).page_count, 1)
        rejoined = merge_pdfs(parts, self.dir / "rejoined.pdf")
        original = load_pdf(merged)
        again = load_pdf(rejoined)
        self.assertEqual(again.page_count, original.page_count)
        self.assertEqual(again.extract_text(), original.extract_text())

    def test_extract_selected_pages(self):
        merged = merge_pdfs([self.a, self.b], self.dir / "m.pdf")
        out = extract_pages(merged, [2, 0], self.dir / "picked.pdf")
        doc = load_pdf(out)
        self.assertEqual(doc.page_count, 2)
        self.assertEqual(doc.extract_text(page=0), "Bravo page two")
        self.assertEqual(doc.extract_text(page=1), "Alpha page one\nAlpha detail")

    def test_parse_page_range(self):
        self.assertEqual(parse_page_range("1-3,5", 6), [0, 1, 2, 4])
        self.assertEqual(parse_page_range("2", 6), [1])
        with self.assertRaises(Exception):
            parse_page_range("9", 6)

    def test_merge_empty_list_rejected(self):
        with self.assertRaises(Exception):
            merge_pdfs([], self.dir / "x.pdf")

    def test_random_roundtrip(self):
        rng = random.Random(20261208)
        for trial in range(12):
            lines = []
            for _ in range(rng.randint(1, 6)):
                words = [
                    "".join(rng.choices(string.ascii_letters, k=rng.randint(2, 8)))
                    for _ in range(rng.randint(1, 5))
                ]
                lines.append(" ".join(words))
            text = "\n".join(lines)
            path = write_text_pdf(self.dir / f"r{trial}.pdf", text)
            self.assertEqual(load_pdf(path).extract_text(), text, f"trial {trial}")

    def test_random_merge_split_roundtrip(self):
        rng = random.Random(42)
        sources = []
        expected_pages = []
        for doc_idx in range(3):
            pages = []
            for _ in range(rng.randint(1, 3)):
                line = f"doc{doc_idx} " + "".join(rng.choices(string.ascii_lowercase, k=6))
                pages.append(PageSpec(lines=[line]))
                expected_pages.append(line)
            sources.append(write_pdf(self.dir / f"s{doc_idx}.pdf", pages))
        merged = merge_pdfs(sources, self.dir / "all.pdf")
        doc = load_pdf(merged)
        self.assertEqual(doc.page_count, len(expected_pages))
        self.assertEqual([doc.extract_text(page=i) for i in range(doc.page_count)], expected_pages)
        parts = split_pdf(merged, self.dir / "split")
        rejoined = merge_pdfs(parts, self.dir / "all2.pdf")
        self.assertEqual(load_pdf(rejoined).extract_text(), doc.extract_text())


if __name__ == "__main__":
    unittest.main()
