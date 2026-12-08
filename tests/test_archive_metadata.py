import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pdf_toolkit_pro import (
    build_new_name,
    get_metadata,
    load_pdf,
    metadata_report,
    rename_and_archive,
    report_to_csv,
    sanitize_filename,
    set_metadata,
    write_text_pdf,
)


class TestMetadata(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.path = write_text_pdf(
            self.dir / "report.pdf", "Body text",
            info={"Title": "Q4 Report", "Author": "Ada"},
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_read_metadata(self):
        info = get_metadata(self.path)
        self.assertEqual(info["Title"], "Q4 Report")
        self.assertEqual(info["Author"], "Ada")

    def test_set_metadata_preserves_pages(self):
        out = set_metadata(self.path, self.dir / "tagged.pdf",
                           title="Q4 Final", author="Ada Lovelace", keywords="q4,finance")
        info = get_metadata(out)
        self.assertEqual(info["Title"], "Q4 Final")
        self.assertEqual(info["Author"], "Ada Lovelace")
        self.assertEqual(info["Keywords"], "q4,finance")
        self.assertEqual(load_pdf(out).extract_text(), "Body text")
        self.assertIn("ModDate", info)

    def test_metadata_report_and_csv(self):
        bad = self.dir / "bad.pdf"
        bad.write_bytes(b"not a pdf at all")
        rows = metadata_report([self.path, bad])
        self.assertEqual(rows[0]["status"], "ok")
        self.assertEqual(rows[0]["pages"], 1)
        self.assertTrue(str(rows[1]["status"]).startswith("error"))
        csv_text = report_to_csv(rows)
        self.assertIn("Q4 Report", csv_text)
        self.assertIn("file,status,pages", csv_text.splitlines()[0])


class TestArchive(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.src = self.dir / "inbox"
        self.src.mkdir()
        self.a = write_text_pdf(self.src / "scan1.pdf", "Invoice Alpha\namount 100",
                                info={"Title": "Invoice Alpha", "Author": "Finance"})
        self.b = write_text_pdf(self.src / "scan2.pdf", "Invoice Beta\namount 200",
                                info={"Title": "Invoice Beta", "Author": "Finance"})
        self.bad = self.src / "broken.pdf"
        self.bad.write_bytes(b"%PDF-1.4 truncated")

    def tearDown(self):
        self.tmp.cleanup()

    def test_sanitize_filename(self):
        self.assertEqual(sanitize_filename('a/b:c*d?e"f<g>h|i'), "a_b_c_d_e_f_g_h_i")
        self.assertEqual(sanitize_filename("   "), "untitled")

    def test_build_new_name_from_metadata(self):
        name = build_new_name(self.a, "{author}_{title}")
        self.assertEqual(name, "Finance_Invoice_Alpha.pdf")

    def test_dry_run_writes_nothing(self):
        out = self.dir / "archive"
        records = rename_and_archive([self.a, self.b], out, pattern="{title}",
                                     archive_rule="author", dry_run=True)
        self.assertEqual([r["status"] for r in records], ["dry-run", "dry-run"])
        self.assertFalse(out.exists())

    def test_archive_by_author_with_log(self):
        out = self.dir / "archive"
        log = self.dir / "log.json"
        records = rename_and_archive([self.a, self.b, self.bad], out,
                                     pattern="{title}", archive_rule="author",
                                     log_path=log)
        self.assertEqual(records[0]["status"], "ok")
        self.assertTrue((out / "Finance" / "Invoice_Alpha.pdf").exists())
        self.assertTrue((out / "Finance" / "Invoice_Beta.pdf").exists())
        self.assertTrue(str(records[2]["status"]).startswith("error"))
        saved = json.loads(log.read_text(encoding="utf-8"))
        self.assertEqual(len(saved), 3)
        # originals kept when copy=True (default)
        self.assertTrue(self.a.exists())

    def test_conflict_suffix_strategy(self):
        out = self.dir / "archive"
        rename_and_archive([self.a], out, pattern="{title}")
        records = rename_and_archive([self.a], out, pattern="{title}", conflict="suffix")
        self.assertTrue(str(records[0]["target"]).endswith("Invoice_Alpha_1.pdf"))

    def test_conflict_skip_strategy(self):
        out = self.dir / "archive"
        rename_and_archive([self.a], out, pattern="{title}")
        records = rename_and_archive([self.a], out, pattern="{title}", conflict="skip")
        self.assertEqual(records[0]["action"], "skip")

    def test_move_mode_removes_source(self):
        out = self.dir / "archive"
        records = rename_and_archive([self.a], out, pattern="{title}", copy=False)
        self.assertEqual(records[0]["action"], "move")
        self.assertFalse(self.a.exists())


if __name__ == "__main__":
    unittest.main()
