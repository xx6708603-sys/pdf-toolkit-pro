# pdf-toolkit-pro

Zero-dependency PDF text-layer toolkit for office batch work: parse, extract
text, merge, split, pull tables into CSV, manage metadata, and rename/archive
hundreds of PDFs by rule — with nothing but the Python 3.11+ standard library.

## 使用场景 (Use cases)

- **财务/行政归档**：把扫描仪导出的 `scan001.pdf`、`scan002.pdf` 按发票标题与
  部门批量重命名并归档到子目录，先 dry-run 预览再执行，全程有 JSON 日志。
- **合同与报告拼装**：把多份 PDF 按顺序合并成一个交付包，或把长报告按页拆分、
  只抽取需要的页码段（`1-3,5`）。
- **数据清洗流水线**：把 PDF 里的价目表、清单等文本层表格抽成 CSV，直接喂给
  Excel / pandas / 数据库导入。
- **文档体检**：批量生成元数据报表（页数、版本、标题、作者、页面尺寸），
  损坏文件、加密文件、非 PDF 文件逐条报错而不中断整批任务。
- **无依赖环境**：内网机器、受限 CI、离线笔记本上装不了 PyPDF2/pdfplumber 时，
  本工具零依赖、单文件可审计。

## 安装 (Install)

```bash
git clone <your-fork-url> pdf-toolkit-pro
cd pdf-toolkit-pro
pip install .          # or simply: PYTHONPATH=src python3 your_script.py
```

Requires Python 3.11+. No third-party packages.

## 快速开始 (Quick start)

```python
from pdf_toolkit_pro import (
    extract_text, extract_table_csv, merge_pdfs, split_pdf,
    rename_and_archive, metadata_report, report_to_csv, set_metadata,
)

print(extract_text("invoice.pdf"))                    # text layer, all pages
merge_pdfs(["a.pdf", "b.pdf"], "pack.pdf")            # page-level merge
split_pdf("pack.pdf", "parts/")                       # one PDF per page
print(extract_table_csv("price-list.pdf"))            # heuristic table -> CSV
set_metadata("pack.pdf", "pack-tagged.pdf", title="Billing Pack Final")
print(report_to_csv(metadata_report(["a.pdf", "b.pdf"])))
records = rename_and_archive(
    ["scan001.pdf", "scan002.pdf"], "archive/",
    pattern="{author}_{title}", archive_rule="author",
    dry_run=True,                                     # preview, writes nothing
)
```

Rename patterns support `{title}`, `{author}`, `{date}`, `{firstline}`,
`{name}`, `{stem}`, `{pages}` and `{index}`. Archive rules: `author`,
`year`, `title_initial`, `none`, or any callable. Conflict strategies:
`suffix` (default), `skip`, `overwrite`.

## 真实示例 (Verified example)

`examples/demo.py` generates its own sample PDFs (an invoice and a price
table), then merges, splits, extracts a table to CSV, retags metadata, prints
a batch report and archives by author. Run it:

```bash
PYTHONPATH=src python3 examples/demo.py
```

Actual output (captured verbatim from a real run; re-running the demo
reproduces it exactly):

<!-- demo-output-start -->
```
scan001.pdf: pages=1 sizes=[(595.0, 842.0)] version=1.4
scan002.pdf: pages=1 sizes=[(595.0, 842.0)] version=1.4
--- invoice text ---
Invoice 2026-001
Customer: Acme Ltd
Total due: 1250.00 USD
merged.pdf: pages=2
split into 2 files: ['merged_p001.pdf', 'merged_p002.pdf']
price-page.pdf text first line: Item Qty Price
--- price table CSV ---
Item,Qty,Price
Widget,10,12.50
Gadget,4,30.00
retagged title: Billing Pack Final
--- metadata report ---
file,status,pages,version,first_page_size,title,author,subject,keywords,creator,producer,creationdate,moddate
examples/output/inbox/scan001.pdf,ok,1,1.4,595x842,Invoice 2026-001,Finance Team,,,,,,
examples/output/inbox/scan002.pdf,ok,1,1.4,595x842,Price List Q4,Sales Team,,,,,,
--- archive dry-run ---
scan001.pdf -> examples/output/archive/Finance_Team/Finance_Team_Invoice_2026-001.pdf [dry-run]
scan002.pdf -> examples/output/archive/Sales_Team/Sales_Team_Price_List_Q4.pdf [dry-run]
archived 2 files; log: archive-log.json
```
<!-- demo-output-end -->

Generated files land in `examples/output/` (merged PDF, per-page splits,
archived copies and `archive-log.json`).

## 功能一览 (Features)

| Module | What it does |
| --- | --- |
| `parser.py` | Indirect-object parsing, trailer/Info refs, FlateDecode decompression, page-tree walk with inherited MediaBox, `Tj`/`TJ` text extraction with word-gap handling, page count & sizes |
| `writer.py` | Self-written PDF writer: correct classic xref table, optional FlateDecode, positioned text, Info dictionary (ASCII + UTF-16BE) |
| `merge.py` | Page-level merge in order, split to one file per page, page-range extraction (`parse_page_range("1-3,5", n)`) |
| `text.py` | Full/per-page text, first line, word count, line search |
| `tables.py` | Heuristic table detection from text positions/gaps, column padding, CSV export |
| `metadata.py` | Read/write Title/Author/Subject/Keywords/Creator/Producer/dates, batch report → CSV |
| `archive.py` | Rule-based rename + archive subdirectories, conflict strategies, JSON operation log, dry-run, copy/move |
| errors | `NotPDFError`, `CorruptedPDFError`, `EncryptedPDFError` — batch jobs log and continue |

## 限制 (Limitations)

- **仅文本层 PDF**：本工具解析 PDF 的文本绘制操作符（`Tj`/`TJ` 等）。扫描件、
  图片型 PDF 没有文本层，抽不到文字——这类文件需要先 OCR（如 Tesseract、
  云 OCR API）生成文本层后再处理。
- **合并/拆分保留文本层与页面尺寸**，不携带矢量图形、图片、批注与表单域；
  需要像素级保真的合并请使用专业 PDF 引擎。
- **表格抽取是启发式**：基于文本位置与间距对齐，适合空格对齐/等宽排布的
  表格；复杂跨页表、合并单元格表需要版面分析工具复核。
- **加密 PDF 不支持**：声明 `/Encrypt` 的文件会明确报错，不尝试解密。
- 字体编码以 WinAnsi/UTF-16BE 文本字符串为主；使用自定义 CID 映射且无
  ToUnicode 的老旧 PDF 可能出现乱码。
- XRef 流（PDF 1.5+ 压缩交叉引用）文件按对象扫描方式解析，绝大多数
  文本层文件可读，但对象流（ObjStm）内嵌对象不在解析范围内。

## 变现对接 (Monetization fit)

本仓库按「可直接交付的服务零件」设计，适合接数据清洗与文档处理类服务：

- **Fiverr / Upwork 服务**：批量 PDF 合并拆分、PDF 表格转 Excel/CSV、
  发票归档命名——`rename_and_archive` 的 dry-run + 日志就是交付证据。
- **企业内包**：财务、法务、行政的月度文档整理流水线，零依赖意味着可直接
  部署进客户内网、无供应链审批负担。
- **SaaS/工具站零件**：`extract_table_csv` 与 `metadata_report` 可直接挂到
  在线转换工具的后端批处理队列。
- **增值路径**：在文本层之上叠加 OCR、发票字段结构化抽取、重复文件去重，
  形成分层定价（基础批处理 → 结构化数据 → 智能归档）。

## 路线图 (Roadmap)

- [ ] ToUnicode CMap 解析，提升老旧 CID 字体文件的抽取准确率
- [ ] 对象流（ObjStm）与 XRef 流的完整解析
- [ ] 表格跨页拼接与表头重复识别
- [ ] 可选 OCR 适配层（外部引擎接口，核心保持零依赖）
- [ ] 命令行入口（`pdf-toolkit merge/split/extract/archive`）

## 测试 (Tests)

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

37 tests, all passing — including write→read round-trips, merge/split
round-trips, randomized对照 tests (seeded), xref offset verification, and
error-path coverage for non-PDF / truncated / encrypted inputs.

## License

MIT — see [LICENSE](LICENSE).
