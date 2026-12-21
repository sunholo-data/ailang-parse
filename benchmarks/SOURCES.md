# Test File Sources & Attribution

Test files in `data/test_files/` come from the sources listed below (plus
additional fixtures noted in `tests/fixtures/` and `docs/assets/`):

## Original (created for AILANG Parse)

Files: `sample.docx`, `comments.docx`, `docx-hdrftr.docx`, `docx-shapes.docx`,
`image_vml.docx`, `merged_cells.docx`, `nested_sdt.docx`, `tables.docx`,
`table_header_rowspan.docx`, `tables-with-incomplete-rows.docx`,
`track_changes_move.docx`, `test.odt`, `test.odp`, `test.ods`, `test.epub`,
`test.html`, `test.csv`, `test.tsv`, `test.md`, `test_quoted.csv`,
`test_complex.html`, `test_code.md`, `challenge/challenge_edgar_layout.html`
(hand-written in the page-layout shape EDGAR filing tools emit; invented content)

License: Apache-2.0 (same as repository LICENSE).

## Pandoc (github.com/jgm/pandoc)

Files: `pandoc_basic.pptx`, `pandoc_basic.xlsx`, `pandoc_notes.docx`,
`pandoc_tc_insertion.docx`, `pandoc_tc_deletion.docx`,
`pandoc_inline_images.docx`, `pandoc_table_list.docx`,
`pandoc_planets.html`, `pandoc_nordics.html`, `pandoc_planets.md`

License: GPL-2.0-or-later
Source: https://github.com/jgm/pandoc

## Apache POI (github.com/apache/poi)

Files: `poi_two_sheets.xlsx`, `poi_many_merges.xlsx`,
`poi_table.pptx`, `poi_sampleshow.pptx`, `poi_comment.pptx`,
`poi_footnotes.docx`

License: Apache-2.0
Source: https://github.com/apache/poi

## LibreOffice Test Files

Files: `lo_basic_cells.ods`, `lo_merged.ods`, `lo_image_mimetype.odt`,
`lo_listformat.odt`, `lo_nested_table.odt`, `lo_table_styles.odt`

License: MPL-2.0
Source: Created with LibreOffice for testing ODF format support.

## OfficeParser Test Files

Files: `officeparser.odt`, `officeparser.odp`, `officeparser.ods`

License: MIT
Source: From officeparser npm package test fixtures.

## Unstructured Test Files

Files: `unstructured_test.pptx`, `unstructured_test.xlsx`

License: Apache-2.0
Source: From unstructured-io test fixtures.

## python-pptx Test Files

Files: `python_pptx_slides.pptx`, `python_pptx_table.pptx`

License: MIT
Source: From python-pptx test fixtures.

## XlsxWriter Test Files

Files: `xlsxwriter_chart.xlsx`

License: BSD-2-Clause
Source: From XlsxWriter test fixtures.

## Project Gutenberg

Files: `gutenberg_alice.epub`, `gutenberg_moby_dick.epub`

License: Public Domain
Source: https://www.gutenberg.org

## Procurement-tender challenge deck

Files: `challenge/challenge_pptx_procurement_tender.pptx`

A fictional procurement-tender evaluation deck (Project Alder / Northbridge
Advisory; bidders Atlas, Boreal, Cedar), supplied as partner evaluation test
data. Every name, figure and reference in it is invented — the deck itself
states it "is for a controlled ingestion test" — and it carries no client or
confidential data. Byte-identical to the deck as received (72,615 bytes,
SHA-256 `9867c597…add20b0`).

It packs eight PPTX extraction layers into seven slides: slide text and
workflow shapes, a merged evaluation table, a native bar chart, the chart's
embedded `.xlsx` workbook (cells the chart never shows), seven speaker
notes, two timestamped reviewer comments, a hidden appendix slide, and an
embedded PNG. `benchmarks/check_pptx_integrity.py` asserts all eight; the
office suite scores it against its golden. Not part of the frozen
OfficeDocBench v2.1 corpus.

License: CC0 / Apache-2.0 (internal evaluation fixture)

## Additional Third-Party & Public Fixtures (outside OfficeDocBench)

### arXivBench LaTeX Sources (not committed — downloaded on demand)

arXiv paper sources are **not committed** to this repository (they remain
under their original authors' / arXiv perpetual non-exclusive licenses). Fetch
them locally on demand with `benchmarks/arxivbench/download_corpus.sh` (see
`benchmarks/arxivbench/corpus_wanted.txt`). Local script checks use the
original Apache-2.0 fixture `data/test_files/synthetic_sample.tex` instead.

### Stress Test Fixtures (`data/test_files/stress/`)

- `poi_many_merges.xlsx`: Apache POI test fixture (Apache-2.0).
- `eml_real_html_qp.eml`: Real-world quoted-printable email stress fixture.

*(The scraped `mollie-create-payment.html` stress fixture and its generated
JSON snapshot were removed from the repository during licensing cleanup.)*

### Sunholo Homepage Snapshot (`data/test_files/sunholo_homepage.html`)

First-party HTML snapshot (`© 2025 Holosun ApS`).

### Legal / Regulatory Test Fixtures (`tests/fixtures/akn/`)

- `fedlex_sr0_142_112_681_de.xml`: Official Swiss federal legal text (Fedlex
  Akoma Ntoso XML; public official legislation).
- `edge_cases.xml`, `prefixed.xml`: Original synthetic fixtures (Apache-2.0).

### Website Demo Assets (`docs/assets/`)

Demo sample files under `docs/assets/` contain **zero GPL-2.0 files**:
- Original/generated fixtures (`sample.*`, `sample_inline_images.docx`,
  `sample_consulting_tender.pptx` via `docs/scripts/build-pptx-demo.py`,
  `health_declaration_example.*`,
  `docs/assets/{docx-parsing,pptx-parsing,xlsx-parsing,markdown-to-excel,pdf-to-powerpoint,pdf-to-word}/`): Apache-2.0.
- Copies of permissive third-party benchmark fixtures (`poi_sampleshow.pptx`,
  `poi_two_sheets.xlsx` — Apache-2.0 from Apache POI; `python_pptx_table.pptx`
  — MIT from python-pptx). These retain their upstream licenses listed above.
- `docs/data/sec-s1-demo.json`: Parsed output derived from a public U.S. SEC
  Form S-1 filing (`sec.gov` EDGAR public filing).

*(Previously committed `docs/assets/pandoc_basic.xlsx`,
`docs/assets/pandoc_planets.md`, and `docs/assets/pandoc_inline_images.docx`
were removed/replaced with the synthetic Apache-2.0
`docs/assets/sample_inline_images.docx`.)*
