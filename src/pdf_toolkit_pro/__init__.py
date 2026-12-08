"""pdf-toolkit-pro: zero-dependency PDF text-layer toolkit for office batches."""

from .archive import build_new_name, rename_and_archive, sanitize_filename
from .merge import extract_pages, merge_pdfs, parse_page_range, split_pdf
from .metadata import get_metadata, metadata_report, report_to_csv, set_metadata
from .parser import (
    CorruptedPDFError,
    EncryptedPDFError,
    NotPDFError,
    PDFDocument,
    PDFError,
    load_pdf,
)
from .tables import extract_table_csv, extract_table_rows, write_table_csv
from .text import extract_pages as extract_page_texts
from .text import extract_text, first_line, search_text, word_count
from .writer import PageSpec, build_pdf, write_pdf, write_text_pdf

__version__ = "1.0.0"

__all__ = [
    "CorruptedPDFError",
    "EncryptedPDFError",
    "NotPDFError",
    "PDFDocument",
    "PDFError",
    "PageSpec",
    "__version__",
    "build_new_name",
    "build_pdf",
    "extract_page_texts",
    "extract_pages",
    "extract_table_csv",
    "extract_table_rows",
    "extract_text",
    "first_line",
    "get_metadata",
    "load_pdf",
    "merge_pdfs",
    "metadata_report",
    "parse_page_range",
    "rename_and_archive",
    "report_to_csv",
    "sanitize_filename",
    "search_text",
    "set_metadata",
    "split_pdf",
    "word_count",
    "write_pdf",
    "write_table_csv",
    "write_text_pdf",
]
