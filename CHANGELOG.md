# Changelog

All notable changes to pdf-toolkit-pro are documented here.
Format follows Keep a Changelog; versions follow Semantic Versioning.

## [1.0.0] - 2026-12-08

### Added
- Zero-dependency PDF parser: indirect objects, trailer/Info references,
  FlateDecode stream decompression, page tree walk with inherited MediaBox.
- Text-layer extraction for `Tj` / `TJ` / `'` / `"` operators with word-gap
  heuristics, literal-string escapes, hex strings and UTF-16BE decoding.
- Self-written PDF writer emitting a correct classic xref table, optional
  FlateDecode compression, positioned text items and Info dictionaries.
- Page-level merge, split and page-range extraction with round-trip fidelity.
- Heuristic table extraction to CSV based on text positions and gaps.
- Batch rename/archive by metadata, first line or date with conflict
  strategies (`suffix` / `skip` / `overwrite`), JSON operation log and dry-run.
- Metadata read/write (Title, Author, Subject, Keywords, Creator, Producer,
  dates) and batch metadata reports as CSV.
- Graceful errors for non-PDF, corrupted and encrypted inputs
  (`NotPDFError`, `CorruptedPDFError`, `EncryptedPDFError`).
- unittest suite including write→read round-trips, merge/split round-trips
  and randomized对照 tests; runnable `examples/demo.py`.
