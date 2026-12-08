import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pdf_toolkit_pro import (
    PageSpec,
    extract_table_csv,
    extract_table_rows,
    extract_text,
    first_line,
    search_text,
    word_count,
    write_pdf,
    write_table_csv,
    write_text_pdf,
)
from pdf_toolkit_pro.parser import TextItem
from pdf_toolkit_pro.tables import detect_table, lines_to_cells, normalize_rows, rows_to_csv


class TestTextHelpers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.path = write_text_pdf(
            self.dir / "doc.pdf",
            "Quarterly Report\nRevenue grew fast\nCosts stayed flat",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_extract_text(self):
        self.assertIn("Quarterly Report", extract_text(self.path))

    def test_first_line_and_word_count(self):
        self.assertEqual(first_line(self.path), "Quarterly Report")
        self.assertEqual(word_count(self.path), 8)

    def test_search_text(self):
        hits = search_text(self.path, "Revenue")
        self.assertEqual(hits, [(0, "Revenue grew fast")])
        self.assertEqual(search_text(self.path, "missing"), [])


class TestTables(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        items = [
            TextItem(x=56, y=700, text="Name"), TextItem(x=200, y=700, text="Qty"),
            TextItem(x=300, y=700, text="Price"),
            TextItem(x=56, y=680, text="Apple"), TextItem(x=200, y=680, text="10"),
            TextItem(x=300, y=680, text="3.50"),
            TextItem(x=56, y=660, text="Pear"), TextItem(x=200, y=660, text="4"),
            TextItem(x=300, y=660, text="5.25"),
        ]
        self.path = write_pdf(self.dir / "table.pdf", [PageSpec(items=items)])

    def tearDown(self):
        self.tmp.cleanup()

    def test_positioned_table_to_rows(self):
        rows = extract_table_rows(self.path)
        self.assertEqual(rows[0], ["Name", "Qty", "Price"])
        self.assertEqual(rows[1], ["Apple", "10", "3.50"])
        self.assertEqual(rows[2], ["Pear", "4", "5.25"])

    def test_table_csv_output(self):
        csv_text = extract_table_csv(self.path)
        self.assertIn("Name,Qty,Price", csv_text)
        self.assertIn("Apple,10,3.50", csv_text)

    def test_write_table_csv_file(self):
        out = write_table_csv(self.path, self.dir / "out.csv")
        self.assertEqual(out.read_text(encoding="utf-8"), extract_table_csv(self.path))

    def test_lines_to_cells_space_aligned(self):
        rows = lines_to_cells(["Name   Qty   Price", "Apple  10    3.50"])
        self.assertEqual(rows[0], ["Name", "Qty", "Price"])
        self.assertEqual(rows[1], ["Apple", "10", "3.50"])

    def test_detect_and_normalize(self):
        rows = [["a", "b"], ["c"], ["d", "e"]]
        self.assertTrue(detect_table(rows))
        self.assertFalse(detect_table([["only one cell"]]))
        self.assertEqual(normalize_rows(rows)[1], ["c", ""])
        self.assertEqual(rows_to_csv([["x", "y"]]).strip(), "x,y")


if __name__ == "__main__":
    unittest.main()
