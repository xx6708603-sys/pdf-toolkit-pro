"""End-to-end demo: generate office PDFs, then merge, split, extract, archive.

Run from the repository root:
    PYTHONPATH=src python3 examples/demo.py
Output files are written to examples/output/.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pdf_toolkit_pro import (
    PageSpec,
    extract_pages,
    extract_table_csv,
    extract_text,
    load_pdf,
    merge_pdfs,
    metadata_report,
    rename_and_archive,
    report_to_csv,
    set_metadata,
    split_pdf,
    write_pdf,
    write_text_pdf,
)
from pdf_toolkit_pro.parser import TextItem

OUT = Path(__file__).resolve().parent / "output"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    inbox = OUT / "inbox"
    inbox.mkdir(exist_ok=True)

    # 1. Generate two source PDFs (invoice + price table) with metadata.
    invoice = write_text_pdf(
        inbox / "scan001.pdf",
        "Invoice 2026-001\nCustomer: Acme Ltd\nTotal due: 1250.00 USD",
        info={"Title": "Invoice 2026-001", "Author": "Finance Team"},
    )
    table_items = [
        TextItem(x=56, y=700, text="Item"), TextItem(x=220, y=700, text="Qty"),
        TextItem(x=320, y=700, text="Price"),
        TextItem(x=56, y=680, text="Widget"), TextItem(x=220, y=680, text="10"),
        TextItem(x=320, y=680, text="12.50"),
        TextItem(x=56, y=660, text="Gadget"), TextItem(x=220, y=660, text="4"),
        TextItem(x=320, y=660, text="30.00"),
    ]
    price_list = write_pdf(
        inbox / "scan002.pdf",
        [PageSpec(items=table_items)],
        info={"Title": "Price List Q4", "Author": "Sales Team"},
    )

    # 2. Inspect: page counts, sizes, extracted text.
    for path in (invoice, price_list):
        doc = load_pdf(path)
        print(f"{path.name}: pages={doc.page_count} sizes={doc.page_sizes()} version={doc.version}")
    print("--- invoice text ---")
    print(extract_text(invoice))

    # 3. Merge, then split back and extract one page.
    merged = merge_pdfs([invoice, price_list], OUT / "merged.pdf",
                        info={"Title": "Billing Pack", "Author": "Finance Team"})
    print(f"merged.pdf: pages={load_pdf(merged).page_count}")
    parts = split_pdf(merged, OUT / "parts")
    print(f"split into {len(parts)} files: {[p.name for p in parts]}")
    picked = extract_pages(merged, [1], OUT / "price-page.pdf")
    print(f"price-page.pdf text first line: {extract_text(picked).splitlines()[0]}")

    # 4. Table -> CSV.
    print("--- price table CSV ---")
    print(extract_table_csv(price_list).strip())

    # 5. Metadata: retag the merged file and print a batch report.
    tagged = set_metadata(merged, OUT / "merged-tagged.pdf",
                          title="Billing Pack Final", keywords="invoice,price-list")
    print(f"retagged title: {load_pdf(tagged).info()['Title']}")
    print("--- metadata report ---")
    repo_root = Path(__file__).resolve().parents[1]
    rows = metadata_report([invoice, price_list])
    for row in rows:  # print repo-relative paths so output is reproducible
        row["file"] = str(Path(str(row["file"])).relative_to(repo_root))
    print(report_to_csv(rows).strip())

    # 6. Rename + archive by author (dry-run first, then for real).
    plan = rename_and_archive([invoice, price_list], OUT / "archive",
                              pattern="{author}_{title}", archive_rule="author",
                              dry_run=True)
    print("--- archive dry-run ---")
    for record in plan:
        target = Path(str(record["target"])).relative_to(repo_root)
        print(f"{Path(str(record['source'])).name} -> {target} [{record['status']}]")
    done = rename_and_archive([invoice, price_list], OUT / "archive",
                              pattern="{author}_{title}", archive_rule="author",
                              log_path=OUT / "archive-log.json")
    print(f"archived {sum(1 for r in done if r['status'] == 'ok')} files; log: archive-log.json")


if __name__ == "__main__":
    main()
