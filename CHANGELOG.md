# Changelog

All notable changes to AILANG Parse are documented here. This changelog is
derived from [design docs](design_docs/README.md) (the authoritative source
for feature context) and git history.

Format: version headers link to git compare views. SDK versions are tracked
separately — see `sdks/` for per-SDK changelogs.

---
## [Unreleased]
- EML parsing for `multipart/alternative` messages now preserves hyperlinks from the sibling `text/html` part (including nested `multipart/related` wrappers, base64/quoted-printable decoding, and anchors inside paragraphs, headings, lists, tables, and sections) as additive `LinkBlock` entries while keeping the `text/plain` body block unchanged.
- HTML table parsing now preserves inline formatting (`<strong>`, `<em>`, `<code>`, `<u>`, `<del>`, `<sup>`, `<sub>`) and hyperlinks (`<a href>`) as structured `TableCell.runs` on `<th>`/`<td>` cells (excluding nested tables and skipped tags), so HTML conversions to DOCX, XLSX, HTML, and Markdown keep real formatting and clickable links instead of literal Markdown markers.
- HTML to Markdown preserves code fences, language hints and indentation for `<pre>` blocks inside `<ins>` and `<del>` (#250).
- Markdown table writing and read-back now preserve table-cell hyperlinks (including header cells, blank-label links, angle-bracketed destinations with spaces/parens such as `#'Other tab'!B9`, external `#fragment` targets, relative URIs, and merged/spanned cells) without auto-linking plain URLs or formulas.
- HTML to Markdown now preserves fenced code, language hints and indentation inside links. The destination follows the example as a separate link so the code appears once (#250).
- HTML to Markdown now preserves fenced code, language hints and indentation inside definition terms (`<dt>`) (#250).
- XLSX generation now preserves explicit header-row hyperlinks, internal workbook destinations (`#Sheet!A1`, `#NamedDestination` via OOXML `location`), external `#fragment` targets, and relative URI links on round-trip without auto-linking plain URL strings in headers.
- HTML to Markdown now retains terms, descriptions and fenced code examples in definition lists grouped with `<div>` (#250).
- HTML to Markdown preserves fenced code, language hints and indentation inside figure captions (#250).
- The sign-in window's terms and privacy links, and the "More info" links in the Python, JavaScript and Go tools, point at pages that exist. `llms-full.txt` gives the current approval address, `app.docparse.sunholo.com`.
- HTML to Markdown now preserves fenced code and its language inside disclosure widgets and custom elements in definition descriptions (#250).
- HTML to Markdown now preserves fenced code, language hints and indentation when block containers wrap `<pre>` inside a definition description (`<dd>`) (#250).
- HTML to Markdown now preserves code fences, language hints and indentation for `<pre>` blocks directly inside definition descriptions (`<dd>`) (#250).
- HTML to Markdown now skips language classes containing backticks so code fences remain valid and other language hints can still apply (#250).
- Inline code spans containing backticks, surrounding spaces, or literal backslashes now follow CommonMark §6.1 across HTML parsing, Markdown/QMD writing, and Markdown inline reading (multi-backtick delimiters with space padding and exact-length closing match).
- HTML to Markdown now preserves code examples containing their own backtick fences. The Markdown reader keeps the language and full example when reading longer fences (#250).
- HTML to Markdown now reads `language-*` classes on `<pre>` when a sole `<code>` child does not specify a language (#250).
- HTML to Markdown now preserves nested lists inside wrappers such as `<div>` and `<section>`, keeping child text out of the parent item (#251).
- HTML to Markdown now preserves the fenced code language when HTML comments surround a single `<code>` element inside `<pre>` (#250).
- HTML to Markdown now uses the first nonempty `language-*` class on `<pre><code>` and ignores unrelated classes such as `no-language-js` (#250).
- HTML to Markdown now keeps the fenced code language when whitespace surrounds a single `<code>` element inside `<pre>`, preserving indentation and newlines (#250).
- The installed `docparse-pdf` shim now limits temporary backend dependencies to releases available through 2026-12-30, reducing unexpected changes between runs (#260). Project environments are unchanged.
- Added a Linux DOCX scaling benchmark with measured throughput, per-worker peak memory and CPU cost for 1–32 workers ([results and VM limits](benchmarks/throughput/README.md), #244).
- Fixed HTML table parsing so nested tables are emitted once without duplicating cells/rows into the outer table, `<tfoot>` and multiple `<tbody>` sections are preserved in order, mixed `<td>`/`<th>` cells keep document column order, captions stay scoped to direct children, and `colspan`/`rowspan` > 10 are parsed properly.
- Added `docparse-render --page N` and AILANG `renderPage` to return a single page as a base64 PNG for visual review (#21).
- Discard truncated pdfinfo page counts so large PDFs cannot be reported with only the leading digits (#259).
- HTML code blocks preserve explicit `<br>` line breaks between highlighted tokens (#249).

- Fixed duplicate nested HTML list text and preserved item depth in Markdown (#251).
- HTML to Markdown preserves the language of fenced code blocks and avoids extra inline backticks inside `<pre><code>` (#250).


## [v0.82.1](https://github.com/sunholo-data/ailang-parse/compare/v0.82.0...v0.82.1) — 2026-12-29

**Requires AILANG >= 1.7.0** (unchanged).

### Fixed
- **A PDF drawn from hundreds of thousands of tiny pictures could take a server down.** The picture limit applied only after `pdftohtml` had unpacked everything: UFC 3-240-13FN (4.4 MB) wrote 393,944 files, 1.6 GB of disk blocks, and where `/tmp` is memory (Cloud Run) that is 1.6 GB of memory. On the `poppler` backends unpacking now stops at 100 MB (four times the picture limit if that is more), and the PDF is read without pictures: text, fonts and links are kept, and a warning says so. `--pdf-picture-limit none` turns the stop off.

## [v0.82.0](https://github.com/sunholo-data/ailang-parse/compare/v0.81.1...v0.82.0) — 2026-12-29

**Requires AILANG >= 1.7.0** (unchanged). Large PDFs parse, limits can be raised, and whatever a limit leaves out is reported.

**Breaking for code that calls the PDF modules directly:** `ExternalDocResult` and `PopplerLayoutRaw` have a new field `warnings: [string]`; `runPdfWords` and `fetchPdfWords` return a `Result`; `runPdftotext` and `runPdfWords` need `FS` as well as `Process`; `runPopplerRaw` takes a picture limit. Code that builds `ParseOptions` by hand must add `pdfPictureLimit: 0, xlsxRowLimit: 0`. The CLI, the hosted API and the SDKs are unaffected.

### Fixed
- **Excel sheets over 5,000 rows lost the rest without a word.** The limit stays the default, but is now reported and can be raised. The same goes for merged ranges past 500.
- **Large PDFs failed with "0 blocks (no text layer?)"** on `poppler`, `auto-local`, `auto-free` and `hybrid`. The runtime keeps 10 MB of a command's output, and word positions pass that at around 100 dense pages (40 CFR 122: 128 pages, 11 MB). The cut-off output read as an empty document. It is now read in full through a temp file.
- **The default `pdftotext` backend cut very long documents short without an error.** Past 10 MB of text the rest was dropped and the exit code was 0. Same fix.
- **PDFs with thousands of pictures stopped at "FS budget exhausted: limit=5000".** The file and console operation budgets are gone: the installed command had no way to raise them.
- **PDFs drawn from hundreds of thousands of tiny pictures** (UFC 3-240-13FN: 393,944) ran out of file operations while the temporary files were deleted one by one. The folder is now removed in one step.
- **A failed PDF read names its cause** (output limit, timeout, missing program) instead of "no text layer".

### Added
- **Warnings, on the console and in the JSON `warnings`, for losses that were silent:** pictures left out, fonts/links/pictures unreadable because `pdftohtml` failed, words that could not be re-read with `pdftotext`, comments listed without the text they mark, and archive files past the first 200 listed or 50 parsed.
- **Settings that raise the limits**, listed under "Limits" in `--help` and named in each warning: `--xlsx-row-limit N|none` and `--pdf-picture-limit SIZE|none` (also `DOCPARSE_XLSX_ROW_LIMIT`, `DOCPARSE_PDF_PICTURE_LIMIT`, and `ParseOptions.xlsxRowLimit` / `pdfPictureLimit`). A value that is not a limit stops the run.
- `--process-timeout` and `--process-max-output` (`DOCPARSE_PROCESS_MAX_OUTPUT`, bytes, default 256 MB) for `bin/docparse`. The installed `docparse` and `docparse-pdf` commands use the same default, and `docparse` now has the 20-minute process timeout `docparse-pdf` had.
- `tests/test_large_pdf.sh` and `tests/test_limits.sh`, in CI.

---

## [v0.81.1](https://github.com/sunholo-data/ailang-parse/compare/v0.81.0...v0.81.1) — 2026-12-29

**Requires AILANG >= 1.7.0** (unchanged).

### Fixed
- **A page range on an encrypted scan sent the whole file to the model.** These files (they open without a password but cannot be cut in memory) relied on Gemini's `page_options`, and Vertex AI (eu) was seen to read other pages anyway. Poppler now cuts the selected pages first, so only they are sent, for the title/author lookup too. `page_options` is left for files neither can cut.
- **Docker: parsed files were lost with the container.** `docker run -v $(pwd):/data docparse /data/report.docx` wrote `report.docx.json` and `report.docx.md` to `/app` inside the container. They now go to `/data` when it is mounted and writable (`scripts/docker-entrypoint.sh`); `DOCPARSE_OUTPUT_DIR` still overrides that. CI now builds the image and checks where the files land.
- **Docker: no PDF could be parsed, and the documented `--ai` command failed.** The image now includes poppler, so PDFs with a text layer parse without AI, and `--ai <model>` works for PDFs, scans and images. AI access is granted only with `--ai`; running programs is allowed only for PDFs, and only poppler's.

---

## [v0.81.0](https://github.com/sunholo-data/ailang-parse/compare/v0.80.0...v0.81.0) — 2026-12-29

**Requires AILANG >= 1.7.0** (unchanged from v0.80.0). `aiCallsUsed` is now the number of PDF pages sent to the model, and a page range is a per-request option.

**Breaking for code that builds `ParseOptions` by hand:** add `pdfPages: ""`. The CLI, the hosted API and the SDKs are unaffected.

### Fixed
- **`aiCallsUsed` said 1 for every whole-document AI read** (`ai` backend, and `hybrid` on a full scan), however many pages were sent. It is now the page count. Retries and the metadata probe are still not counted.
- **The page count of an AI-read PDF came from the model's own answer.** When the model did not give one it was 0, and a requested page range was then ignored: the whole document was read. The count now comes from the file (`pdf_pages`, then `pdfinfo`), and `metadata.pageCount` with it.
- **The title/author lookup reads one page, not the whole PDF.** Every AI parse opened with a metadata request carrying the full file, so reading 2 pages of a 300-page scan still sent all 300. It now sends the first selected page.
- **A page range that selects nothing is refused** (`invalid_page_range`) on every PDF backend. `--pages 9` on a 6-page PDF used to return the whole document.

### Added
- **`ParseOptions.pdfPages`** (`"1-5,9"`, `"3-"`; `""` = all pages): physical pages to read, applied before extraction. The CLI fills it from `--pages` / `DOCPARSE_PAGES`; the orchestrator no longer reads that variable, so a server can set a range per request. **Callers that build a `ParseOptions` record by hand must add the field.**
- `orchestrator.planPdfAiPages`: how many pages a parse would send to the model, without calling it, so a server can check an allowance first. On `hybrid` that is only the pages with no text layer.
- `pdf_ai_pages.pdfDocPageCount`: a PDF's page count with no AI call.
- `tests/test_ai_page_count.sh`: page counts and ranges on digital, scanned and mixed PDFs, offline.

---

## [v0.80.0](https://github.com/sunholo-data/ailang-parse/compare/v0.79.0...v0.80.0) — 2026-12-29

**Requires AILANG >= 1.7.0** (was 1.3.0), because `sunholo/a2ui` 0.4.0 does.

### Changed
- **`sunholo/a2ui` 0.2.0 -> 0.4.0.** The `components` module used by `a2ui_formatter.ail` is unchanged, so `a2ui` and `a2ui+editable` output is the same. 0.4.0 also adds A2UI 1.0 modules (`protocol_v1`, `view`), which AILANG Parse does not use yet.
- **Browser runtime and Docker image move to AILANG v1.7.0** to match the new minimum; the Docker build stage moves to Go 1.26.12, which v1.7.0 needs.

### Fixed
- **`docparse --check`, `--test` and `--prove` skipped the three `pdf_poppler_*` modules** added in v0.79.0 (`assets/bin/docparse`).

---

## [v0.79.0](https://github.com/sunholo-data/ailang-parse/compare/v0.78.0...v0.79.0) — 2026-12-22

**Requires AILANG >= 1.3.0.** Pure-AILANG poppler PDF backends (`pdftotext`, `pdftotext-paged`, `words`, `poppler`, `poppler-slides`) — zero Python and zero `uv` required for all deterministic PDF parsing, scanned-PDF detection, highlight anchoring, and PDF-to-slides conversion.

### Added
- **Pure-AILANG poppler text, words & text-layer audit (`docparse/services/pdf_poppler_text.ail`):**
  - Direct `! {Process}` port of `pdftotext -layout`, `pdftotext -bbox` (bottom-left user-space coordinate flip + XML entity unescaping for highlight anchoring), `pdfinfo` page counts, and the lazy `pdfimages -list` + `pdfinfo` scanned-PDF text-layer audit (`66` inline & property tests).
- **Pure-AILANG poppler layout & slide engine (`docparse/services/pdf_poppler_xml.ail`, `docparse/services/pdf_poppler_layout.ail`):**
  - Direct `! {FS, Process}` port of `pdftotext -bbox-layout`, `pdftohtml -xml`, and `pdftoppm` (`poppler` and `poppler-slides`): XML-1.0 control-char sanitization, small-caps joining, PDF bookmark outlines, 2-column gutter segmentation, heading size ranking & numbered headings, bullets/lists, column-aligned tables with wrapped-cell folding, inline bold/italic/link runs, margin furniture detection, embedded body images (6 MB budget), pure-AILANG binary P6 PPM diagram coverage, and guaranteed recursive temp-dir cleanup (`65` inline tests).
- **Zero-Python regression gate (`tests/test_pdf_pure_ailang.sh`):**
  - Verifies `pdftotext`, `poppler`, `auto-free`, `poppler-slides`, and `words` highlight anchoring end-to-end with a scrubbed `PATH` containing no `python3` or `uv` and zero temp leftovers.

### Changed
- **Direct pure-AILANG dispatch in `docparse/services/pdf_backend_external.ail`:**
  - Routes `pdftotext`, `pdftotext-paged`, `poppler`, `poppler-slides`, and `fetchPdfWords` directly to the new pure-AILANG modules while keeping identical `! {FS, Process}` signatures; `uv` + `assets/pdf_backends/adapter.py` is now invoked only for Python-library OCR/ML backends (`docling`, `rapidocr-image`, `liteparse`, Enterprise plugins).

---

## [v0.78.0](https://github.com/sunholo-data/ailang-parse/compare/v0.77.0...v0.78.0) — 2026-12-22

**Requires AILANG >= 1.3.0.** Zero-Python pure-AILANG legacy Word `.doc` backend (`std/bytes` + `std/fs` + `std/zip` + `std/process.execWith`) and silent flattened-table detection (`0x07` row markers).

### Changed
- **Eliminated Python `.doc` adapter (`assets/doc_backends/adapter.py` removed):**
  - Added pure (`! {}`) `docparse/services/ole2_doc.ail`: bounded OLE2 CFB reader (FAT/DIFAT/MiniFAT with Floyd cycle detection), UTF-16-LE encryption stream detection, FIB `fEncrypted` (`0x0100`) pre-flight check, and MS-DOC `0x07 0x07` / `0x07 0x00 0x07 0x00` table row-marker scan (38 inline & property tests).
  - Rewrote `docparse/services/doc_backend_external.ail` in 100% pure AILANG calling headless `soffice` directly via `std/process.execWith` (`clearEnv: true`, scrubbed env, per-call timeout with process-group kill, throwaway profile disabling macros/links, `std/zip` `word/document.xml` validation, recursive temp cleanup).

### Added
- **Flattened-table warning for legacy `.doc` (`orchestrator.ail`):**
  - When a `.doc` source contains MS-DOC table cell/row markers (`0x07`) in `WordDocument` yet LibreOffice emits zero `<w:tbl>` tables (e.g. macOS `textutil -convert doc` and some third-party `.doc` writers), `warnings[]` now reports a specific warning instead of failing silently.
  - Added `tests/fixtures/doc_legacy/textutil-table.doc` and `textutil-plain.doc` plus live `clearEnv: true` secret canary verification in `tests/test_doc_legacy.sh` (19/19 PASS).

---

## [v0.77.0](https://github.com/sunholo-data/ailang-parse/compare/v0.76.0...v0.77.0) — 2026-12-22

**Requires AILANG >= 1.3.0.** Hardened legacy Word `.doc` (Word 97–2003 OLE2) support with content-sniffing for disguised RTF/HTML/DOCX `.doc` files and an optional isolated LibreOffice adapter feeding the full `docx_parser` pipeline.

### Added
- **Content-sniffing disguised `.doc` files (`docparse/services/format_router.ail`):**
  - `.doc` files that are actually RTF (`{\rtf`, e.g. macOS `textutil`), HTML (`<!DOCTYPE`/`<html`), or OOXML ZIP (`PK\x03\x04`) are sniffed and routed directly to native pure-AILANG parsers with zero LibreOffice dependency.
- **Hardened legacy Word `.doc` external adapter (`assets/doc_backends/adapter.py`, `docparse/services/doc_backend_external.ail`):**
  - Pure-Python OLE2 CFB + WordDocument FIB pre-flight validation rejects password-protected/encrypted (`password_protected`) and truncated/damaged (`corrupt_file`) `.doc` files cleanly before invoking LibreOffice.
  - Runs headless `soffice` in a throwaway profile with macros (`MacroSecurityLevel=3`, `DisableMacrosExecution=true`) and external link updates (`UpdateLinks=0`) disabled, completely scrubbed environment (zero inherited secrets/credentials), process-group `SIGKILL` timeout (`DOCPARSE_DOC_TIMEOUT`, default 30s), and ZIP/`word/document.xml` output verification.
  - Wired into `orchestrator.ail` (`parseDocument`, keeping `parseDocumentPure` pure `{FS}`), restoring `filename` and `format: "doc"`, preserving OOXML `word/*.xml` citation anchor paths in `citation_anchors.ail`, cleaning up temp `.docx` files on Ok/Err, and emitting a `"Converted from legacy Word .doc (97-2003) via LibreOffice"` warning.
  - Verified against 6 real Apache-2.0 MS Word-authored `.doc` fixtures (`tests/test_doc_legacy.sh`, 14/14 PASS) covering tables, comments, tracked changes, footnotes/endnotes, headers/footers, password-protected files, damaged files, disguised RTF/HTML/DOCX, missing `soffice`, and scrubbed env isolation.

---

## [v0.76.0](https://github.com/sunholo-data/ailang-parse/compare/v0.75.0...v0.76.0) — 2026-12-22

**Requires AILANG >= 1.3.0.** DOCX run highlights, block bookmarks, footnote/endnote reference runs & exact approximation warnings, XLSX shared/array/typed-cache formula fidelity, multi-table single-sheet XLSX export (`## Sheet:`), and DXF `INSERT` rotation + unattributed per-instance tables (`#190`, `#240`, `#241`).

### Added
- **DOCX run highlights, block bookmarks, footnote/endnote reference runs & exact warnings (#190):**
  - Added `InlineRun.highlight` (`w:highlight` named palette + run-level `w:shd` fill), `TextBlock.bookmarks`, `HeadingBlock.bookmarks`, `withBookmarks`, `blockBookmarks`, and `cellDisplayText` in `docparse/types/document.ail`.
  - Added `docparse/services/docx_inline.ail` and `docparse/services/docx_warnings.ail` (custom-style, cached-field, unattached-bookmark, missing-footnotes-part, and orphan-comment warnings surfaced cleanly in `warnings[]`).
  - Linked inline footnote/endnote reference runs (`[1]` / `[e1]`, `href: "#footnote-N"` / `"#endnote-N"`, `vertAlign: "superscript"`) to named `footnote`/`endnote` sections, rendered as `[^1]`/`[^1]:` and `[^e1]`/`[^e1]:` in Markdown and `<a href="#footnote-N">` / `id="footnote-N"` in HTML.
  - Serialized `highlight` and `bookmarks` in both `citation_anchors.ail` and `output_formatter.ail`, preserved highlights across DOCX→DOCX (`w:shd`), HTML (`background-color`), ODF (`fo:background-color`), and PPTX (`<a:highlight>`), and exposed `InlineRun.highlight` and `Block.bookmarks` across all 4 client SDKs (`sdk-v0.16.0`).
  - Added `benchmarks/check_docx_runs.py` (6/6 exact checks) to CI.
- **XLSX shared formula shifting, array/boolean/error formulas & cached values (#190):**
  - Added `xlsxShiftFormula` in `docparse/services/xlsx_refs.ail` and shared-formula master/dependent shifting, array formulas, typed cached results (`str`, `b`→`TRUE`/`FALSE`, `e`→`#DIV/0!`), uncached-formula warnings, and Markdown `=formula` fallback (`cellDisplayText`).
  - Added `benchmarks/create_formula_fixtures.py --verify` + `data/test_files/xlsx_formulas.xlsx` to CI.
- **XLSX multi-table single-sheet export (`## Sheet: <name>`) (#240):**
  - Explicit case-insensitive `Sheet: <name>` headings in `docparse/services/xlsx_generator.ail` group subheadings, text, links, comments, and multiple tables onto a single worksheet with blank-row spacing, while preserving exact backwards compatibility when no `Sheet:` markers are present.
- **DXF `INSERT` rotation & unattributed per-instance table (#241):**
  - Extracts DXF group code `50` rotation angle on `INSERT` entities in `docparse/services/dxf_parser.ail` and emits a capped (500-row) `Unattributed Block References` per-instance table (`Block | Layer | X | Y | Rotation (deg)`).

---

## [v0.75.0](https://github.com/sunholo-data/ailang-parse/compare/v0.74.0...v0.75.0) — 2026-12-21

**Requires AILANG >= 1.3.0.** Full AILANG `v1.3.0` feature adoption across CLI, browser WASM, AI error handling, and pure schema validation.

### Added
- **CLI `--stdout md|json` pipe mode & `--read-only` (`FS[mode=read]`) (#239):**
  - `docparse <file> --stdout md|json` streams clean Markdown or JSON directly to stdout with zero banner lines and zero sidecar files written to disk (ignoring `DOCPARSE_OUTPUT_DIR`).
  - `--read-only` executes under AILANG `v1.3.0`'s runtime-enforced `--caps IO,FS[mode=read],Env` capability mode (`E_FS_READ_ONLY` verified live across 7 formats).
  - Updated `docs/selfhost.html` Zero Telemetry & Air-Gapped section and added `tests/test_stdout_readonly.sh` (27 assertions).
- **Pure `std/jsonschema` spec validators (`docparse/services/spec_schema.ail`):**
  - Exported pure (`! {}`) Draft 2020-12 JSON Schema validators for `docparse-cad/v1` (DXF), `docparse-bim/v1` (IFC), and XFA `--fill values.json` with 34 inline tests.
- **Offline `$0` AI stub test suite (`tests/test_ai_stub.sh`, `tests/fixtures/ai_stub_fixtures.json`):**
  - Exercises both fixture HIT replay and fixture MISS fail-soft handling across all AI-backed services without live API calls (15 assertions).

### Changed
- **Non-throwing `std/ai` `Result` APIs:** Migrated `docparse/services/layout_ai.ail`, `docparse/services/direct_ai_parser.ail`, and `docparse/services/ai_generator.ail` to `callMediaResult`, `callJsonResult`, `callJsonSimpleResult`, and `callResult` with fail-soft error handling and zero exported signature changes.
- **Browser WASM runtime bumped to AILANG `v1.3.0`:** Refreshed `docs/wasm/ailang.wasm`, `docs/wasm/.ailang-version`, `docs/js/site-data.js`, and `docs/js/wasm-demo.js` — **4.81× faster cold boot** (`3,037ms → 632ms`), **4.23× fewer boot steps**, and **0 budget warnings** (Playwright 15/15 PASS).
- **CI / MCP Registry reliability:** Guarded `jq` polling in `.github/workflows/publish-mcp-registry.yml` against non-object npm/PyPI propagation responses so transient 404 strings retry cleanly.
- **Cleaned stale comments:** Removed obsolete `#607`/`#616`/`#755–#757` workaround comments in `docparse/main.ail`, `assets/bin/docparse`, and `docparse/services/orchestrator.ail` (all closed in AILANG v1.1–v1.3).

---

## [v0.74.0](https://github.com/sunholo-data/ailang-parse/compare/v0.73.0...v0.74.0) — 2026-12-21

**Requires AILANG >= 1.1.0** (bumped from `>=1.0.0` for `sunholo/external_backend@0.2.1` 3-arg `std/process.Timeout`). Citation anchors across core/CLI/API/MCP/SDKs, local in-place DOCX editing, document properties, embedded documents, XFA PDF forms, batch memory limits (`--max-memory 384MB`), and law-firm-ready Apache-2.0 licensing under Holosun ApS.

### Citation Anchors (#242)
- **Deterministic stable block IDs (`blk_<12-hex>`)** computed via `std/crypto.sha256Hex` over `part + "#" + path` in new pure module `docparse/services/citation_anchors.ail` — identical across runs of the same file.
- **Format-aware source locations (`source: {part, path, page?}`)** across DOCX (`word/document.xml`, `word/header.xml`, `word/footer.xml`, `word/footnotes.xml`, `word/endnotes.xml`, `word/comments.xml`), PPTX (`ppt/slides/slideN.xml`), XLSX (`xl/worksheets/sheetN.xml` with Excel A1 refs like `sheet[1]!B7`), PDF (`page[P]/b[I]`, `page`), ODF (`content.xml`), and all other formats.
- **Canonical whole-document `document.plainText` and Unicode code-point `(charStart, charEnd)` offsets** on every block, table cell, and list item (`itemAnchors`), so any sentence-level citation is a `(blockId, charStart, charEnd)` triple slicing `plainText`.
- **Comments and tracked changes:** `CommentBlock` keeps `id` for `parentId` threading and adds `blockId`, `anchorBlockId`, `anchorCharStart`, `anchorCharEnd`.
- **Full surface parity:** emitted by CLI, hosted REST API, and MCP (`output_formatter.ail`), typed across all 4 client SDKs (Go, JS/TS, Python, R — `sdk-v0.15.0`), documented in `docs/api.html` and `docs/docx-parsing.html`, and gated by `benchmarks/check_citation_anchors.py` (15 fixtures + 5 byte-identical 2-run determinism checks).

### Local In-Place DOCX Editing & `--reference-doc` Fix
- **`docparse in.docx --edit OUT.docx`** (`docparse/services/docx_edit.ail`, `docx_edit_cli.ail`): edits an existing `.docx` in place while copying every untouched ZIP entry byte-for-byte with atomic writes and per-op match reporting.
  - `--body-sub OLD=NEW` (run-spanning single-paragraph matcher across `word/document.xml` incl. table cells; errors on 0 or >1 matches unless `--sub-all`), repeatable `--header-sub OLD=NEW`, `--strip-comments`, mutually exclusive `--accept-changes` / `--reject-changes`, and `--verify-text` plain-text diff summary.
- **Fixed `--reference-doc` comment metadata leak:** `docx_template.ail` and `docx_package.ail` now strip `word/commentsExtensible.xml` (Word 2019+/365 comment timestamps) and all `word/comments*.xml` parts, relationships, and `[Content_Types].xml` overrides by prefix. Verified by `tests/test_docx_edit.sh` (13/13) and `benchmarks/verify_generated.py`.

### Document Properties (#224)
- Exposed `metadata.properties` (verbatim OOXML `docProps/core.xml`, `app.xml`, `custom.xml` and ODF `meta.xml` entries including `TotalTime`, `cp:revision`, `cp:lastModifiedBy`) across CLI (`--doc-properties`), API, MCP, and all 4 SDKs, gated by `benchmarks/check_doc_properties.py`.

### Batch Memory & Container Scaling (#243)
- Added `--max-memory SIZE` / `DOCPARSE_MAX_MEMORY` (precedence: flag > `DOCPARSE_MAX_MEMORY` > `AILANG_MEMLIMIT` > batch default `384MB`; `none` disables) in `assets/bin/docparse`, cutting 8-worker batch RSS by 60% (`1,016 MB` → `409 MB`/worker) at 96% throughput (`120.9` vs `126.0 docs/s`).
- Bumped `Dockerfile` to `AILANG_REF=v1.3.0` with `--max-memory cgroup` by default; updated `docs/performance.html` and `docs/document-archives.html`.

### Licensing, Privacy & Client Readiness
- Unified all 6 `LICENSE` files, `NOTICE`, SDK manifests, and `docs/` pages to copyright holder **Holosun ApS (CVR 44324687, Denmark)** under Apache-2.0, with explicit chain-of-title for v0.63.0–v0.68.0 retroactive Apache-2.0 relicensing.
- Added `THIRD_PARTY_LICENSES.md` (verbatim MIT + BSD-2-Clause texts, explicit MIT election for JSZip+pako, Go BSD-3-Clause in `docs/wasm/LICENSE`, and Runtime vs Optional Subprocess vs Benchmark-Only dependency boundary table) and `SECURITY.md`.
- Scoped `docs/terms.html` strictly to the hosted service/trademarks (preserving Apache-2.0 OSS rights), added **Zero Telemetry & Air-Gapped Operation** to `docs/selfhost.html` and `docs/privacy.html`, and removed tracked third-party arXiv/Mollie/GPL `docs/assets/` fixtures in favour of synthetic Apache-2.0 fixtures.

### XFA PDF Forms
XFA PDF forms — the dynamic forms only Adobe Reader opens (insurer, pension, bank and government forms) — are read and filled. Design: [v0_74_0_xfa_forms.md](design_docs/planned/v0_74_0/v0_74_0_xfa_forms.md). New modules: `docparse/services/pdf_xfa`, `pdf_xfa_fill`, `xfa_cli`.

### Reading
- **Detection on every PDF.** A PDF with an `/AcroForm /XFA` entry used to parse to its placeholder page ("requires Adobe Reader 8 or higher") with no hint that the form was missing. The form is now read from its XFA template: a dynamic form (`/NeedsRendering true`, or a placeholder page) becomes the document; a static form's fields follow its page text in an `xfa-form` section. A warning says which, and that form scripts were not run.
- **The form in order:** question text (rich text flattened, embedded floating fields shown as `[name]`), and one `form-field` section per field rendered as `Name: ____`, `☐ Office work`, `○ Nej  ○ Ja`. Parts a script shows only for certain answers are wrapped in `xfa-conditional` sections, labelled in Markdown.
- **`--form-schema`** prints every field as JSON: SOM path, kind, caption, the question it answers (`context`), options (`value=label`), current value, the datasets path it binds to (`dataRef`, `$record`, `bind none`, normal binding), and whether a script sets it (`computed`) or it starts hidden (`conditional`). A real 1.4 MB insurer form: 2,614 fields in ~5 s.
- `pdf_pages`: `pdfXfaPackets` reads the packets (array or single stream, catalog and AcroForm in object streams included).

### Filling
- **`--fill values.json --out filled.pdf`** writes answers into the datasets packet and appends it as an incremental update: the original bytes are kept exactly, so the result is what Adobe itself would save. Checkbox, radio and list values are checked against the form's items (labels accepted, any case); numbers must parse; fields the form does not save are refused. Any unknown path or refused value writes nothing (exit 1) unless `--allow-partial`. The report also lists values a script will overwrite and values inside conditional parts.
- The datasets XML is edited in place (tags located by scan, only the targeted elements change), because a parse/serialize round trip through `std/xml` drops namespace declarations.
- `pdf_pages`: `pdfAppendStreams` (incremental update; classic table after a table, cross-reference stream after a stream; `pdfpgBeByte` Z3-verified).

### Tests
- `tests/test_xfa_forms.sh` (TST-XFA-01..08) on synthetic forms from `tests/fixtures/xfa/make_xfa_fixtures.ail`; set `DOCPARSE_XFA_LOCAL` to a folder of real forms to run fill + read-back on them too. Real forms are never committed.

### Not yet
- Filling single-stream XDP forms, globally bound fields, repeating-subform instances beyond the first, and static-XFA widget appearances.

### Embedded documents (phase 1)
### Fixed
- **Concurrent parses no longer share temp files.** The e-mail `--deep` path extracted
  attachments to `/tmp/ailang_email_attach_<n>.<ext>`, ZIP `--deep` to
  `/tmp/docparse-zip-<n>.<ext>` and DWG conversion to `/tmp/docparse-dwg-conv.dxf`: names every
  parse on the host shared. Running six e-mails at once on v0.69.0, three parses crashed
  (`removeFile: … no such file or directory`, another parse had deleted it) and one came back
  without its attachment. The hosted API serves concurrent requests, so this was a live failure
  mode. Temp names now include a hash of the container's own path.

### Added
- **DOCX charts, embedded objects and imported documents, in place** (deterministic, $0 AI).
  Before this, a Word chart, an OLE object and a `w:altChunk` import were dropped without a
  trace. `docx_parser` now leaves an `embedded` anchor where each sits, and the new
  `docx_embedded.ail` fills it:
  - **Chart:** its cached series and categories, the same blocks a PPTX chart gives (DrawingML
    charts share one schema), followed by the workbook behind it as
    `SectionBlock{kind:"embedded"}`.
  - **OLE `.xlsx`/`.docx`/`.pptx` packages and altChunk imports:** `.docx`/`.xlsx`/`.pptx`/
    `.htm`/`.rtf`, each parsed by its own parser. A `.docx` found inside one is resolved in
    turn, to depth 2, so a workbook inside a memo inside a report reaches the output.
  - **`.bin` OLE payloads and other parts docparse does not read** keep a visible
    `[Embedded object]` line, named for the part.
  - Capped at 64 parts per document. A `.docx` embedded in a PPTX goes through the same
    resolver.
  - In the browser Workbench, an anchor shows its placeholder (`[Chart]`, `[Embedded object]`)
    where the CLI shows the content: the Workbench does not yet read the parts behind it.

- **XLSX charts and embedded objects, in their sheet** (deterministic, $0 AI). A worksheet's
  charts (sheet → drawing → chart) and OLE `.xlsx`/`.docx`/`.pptx` packages used to be dropped.
  Each now goes at the end of its own sheet's section:
  - **Chart:** a `chart-title` line (`Chart` when it has no title) and
    `Series: <names> (<n> points each)`. The values are not repeated, since they are copies of
    cells already in the sheet, and a chart over 10,000 rows would double the output.
  - **OLE packages:** parsed by the same resolver as DOCX.

  Capped at 16 per sheet.
- **DOCX/XLSX chart labels:** an untitled chart is labelled `Chart`, so its data is not read as
  one of the document's own tables. A chart with no cached data reads `[Chart: no cached data]`,
  not "…in PPTX".

### Changed
- **One embedded-document module** (`docparse/services/embedded_doc.ail`) owns the temp file,
  the 32 MiB decoded-size cap (checked before decoding) and the cleanup for e-mail attachments,
  ZIP `--deep` entries and PPTX embedded packages. Each caller passes its parser as a callback,
  so no import cycles form and each caller keeps its own effects. An attachment or archive entry
  over the cap is now named in its section, not decoded regardless (e-mail) or silently
  dropped (ZIP). This is phase 1 of `design_docs/planned/v0_70_0/v0_70_0_embedded_documents.md`.

### Verification
- New CI gate `benchmarks/check_embedded_docs.py`:
  - e-mail → attached deck → workbook behind its chart, three levels deep;
  - ZIP `--deep` entries;
  - sentinel files planted at the old shared temp names must survive the parse byte-for-byte;
  - six e-mails parsed concurrently each return only their own attachment;
  - a DOCX whose chart, workbook, OLE memo (with its own nested workbook), HTML altChunk and
    `.bin` object must each appear between the paragraphs around it;
  - no temp files left behind.

  - XLSX: a chart and an OLE memo appear in their own sheet only; `xlsxwriter_chart.xlsx` gets
    its series summary.

  28 checks in all; v0.69.0 fails 16 of them.
- Golden `xlsxwriter_chart.xlsx.json` gains exactly the two chart blocks; nothing else in it
  changed.
- **OfficeDocBench composite 98.09% → 98.04%** (shown as 98.0%, was 98.1%). The cause is one file,
  `xlsxwriter_chart.xlsx`: its frozen v2.1 ground truth lists only the cells, so the chart's
  title and series line count as extra words in the text-overlap score. The corpus is frozen,
  and the output is not tuned to it.
- `docx_parser` browser type-check cost: 84,710 → 86,811 steps (cap 100,000). The anchors' test
  seam lives in `docx_embedded` to keep it there.

## [v0.73.0](https://github.com/sunholo-data/ailang-parse/compare/v0.72.0...v0.73.0) — 2026-12-16

**Requires AILANG >= 1.0.0** (unchanged). Deterministic offline image OCR with pixel coordinates (`--image-backend rapidocr`, `docparse-ocr/v1`) and CAD/BIM Z3 contract & edge-case coverage.

### Image OCR (`--image-backend rapidocr`)
- **Deterministic offline PP-OCRv4 ONNX backend (`rapidocr-image`)**: uses `rapidocr-onnxruntime` (~35 MiB, Apache-2.0, zero PyTorch, PP-OCRv4 weights bundled in wheel — works under `UV_OFFLINE=1` with zero network and zero AI calls).
- **Multi-scale overlapping tiling**: full-sheet pass plus `3x2` (landscape) / `2x3` (portrait) overlapping tiles (`128 px` overlap) on sheets ≥ 900 px, mapping all detections back to full-image pixel coordinates `(x, y, w, h, angle, conf)` with 90° vertical-label detection.
- **Spatially tight tile-seam deduplication**: collapses overlapping full-sheet/tile detections (`IoU >= 0.5`) and clipped tile-seam fragments (`IoA >= 0.8` + whitespace-normalized substring match), keeping the longer string so standalone nearby callouts (`UNIT`, `1`) are never dropped.
- **`docparse-ocr/v1` output**: emits an `ocr_boxes` `SectionBlock` (`name: "docparse-ocr/v1"`) and compact Markdown coordinate table with padded `view_image` crop boxes, sorted top-to-bottom (`y // 100`) then left-to-right, configurable via `--ocr-min-conf` (default `0.45`).
- Added `benchmarks/check_image_ocr.sh` golden & offline verification suite and `rapidocr` optional extra in `assets/backends-pyproject.toml`.

### CAD / BIM & Browser Demo
- Added 19 Z3-proved contracts across the v0.72.0 CAD/BIM modules, edge-case fixtures for CW/obtuse IFC, survey Unicode DXF, and all 8 IFC structural checks, plus browser WASM bump to AILANG v1.0.0.

## [v0.72.0](https://github.com/sunholo-data/ailang-parse/compare/v0.71.0...v0.72.0) — 2026-12-15

**Requires AILANG >= 1.0.0** (unchanged). DXF and IFC parsers that a person (or an agent) can check engineering work with: per-entity DXF geometry, IFC output with nothing cut off, structural checks, and world placements; DXF writer `mtext`, Windows-1252 text, rotation and linetypes; IFC writer values derived from geometry. New exported modules: `docparse/services/dxf_entities`, `step_p21`, `ifc_frames`, `ifc_geometry`, `ifc_model`, `ifc_checks`.

### DXF

- **Per-entity geometry, opt-in** (`--dxf-entities` or `DOCPARSE_DXF_ENTITIES=1`): a "DXF Entities" table with handle, type, layer, points, closed, length, area, radius, height, rotation and text/block for every entity; polyline length and area include bulge arcs. On 48 real-world drawings, 4,748 rows agree with ezdxf with 0 differences (`benchmarks/check_dxf_entities_ezdxf.py`).
- **Parser fixes:**
  - TEXT is kept literally (backslashes, braces, leading spaces).
  - `\U+XXXX` is decoded, and `%%c`/`%%d`/`%%p` decode to Ø/°/±.
  - The 1e20 "Drawing Extents" sentinel is gone: unset header extents are replaced by the union of entity points, and labelled as such.
  - Pre-R2007 files declared (or defaulting to) ANSI_1252 are decoded as Windows-1252.
  - On those 48 drawings, 2,141 of 2,141 text strings now match ezdxf (29 did not before).
- **Writer:**
  - `mtext` entities, with line breaks, escaping and no length limit.
  - Characters that Windows-1252 has are written as bytes under `$DWGCODEPAGE` ANSI_1252, so ezdxf reads °, ±, Ø, ², é and € back exactly. Others stay `\U+XXXX`.
  - Optional TEXT `rotation`.
  - Layer `linetype`: CONTINUOUS, DASHED or CENTER, using the acad.lin patterns.
  - Read-back also checks MTEXT, the bytes on disk and each layer's linetype.

### IFC

- **Nothing is cut off.** The 500-row element and property caps, the 4-related-objects and 30-class caps are gone, in JSON and Markdown. A new linear STEP reader (`step_p21`) replaces the quadratic one: a 26 MB model went from 434 s to 45 s. More property kinds are read (enumerated, bounded, list, reference, complex, table values, quantities, and type-object psets).
- **Structural checks as warnings** ("IFC check failed: ..."):
  - duplicate or malformed GlobalIds;
  - a `$` or non-IfcObjectPlacement ObjectPlacement;
  - a Representation that is not an IfcProductDefinitionShape;
  - spatial elements not aggregated under the project.

  The spatial and element tables gain GlobalId, Parent and Entity columns, and the element table also gains ObjectType and PredefinedType. Consistency notes flag a property set that a spatial element lacks while its peers have it.
- **World placements and body extents:**
  - IfcLocalPlacement chains are composed.
  - Bounding boxes are given for extrusions, face sets, faceted B-reps, swept disks and mapped items.
  - Other bodies get a stated reason, never a wrong box.
  - Checked against ifcopenshell on 8 models: every placement agrees, and every box agrees exactly or, for curved bodies, within 1%.
- **Fixes:**
  - IfcGridAxis and other non-products are no longer listed as products.
  - IfcProject's LongName no longer shows a context reference.
  - The mixed-frame 3D bounding box is replaced by the world box.
- **Writer:** property values can be derived from geometry (`{"type": "IfcAreaMeasure", "derive": "gross_floor_area"}`, also `footprint_area` and `height`), so stated areas cannot disagree with the model. The read-back now fails on any structural check.

### Checks

`check_cad_bim_writers.sh` runs 67 checks (DXF and IFC writers, their refusals, and the parsers against ezdxf and ifcopenshell), on AILANG v1.0.0 and current. The full `--test` suite and the office structural benchmark (100%) pass, and the browser module budget holds (DXF parser at 94k of 100k type-check steps: split it before adding more).

---

## [v0.71.0](https://github.com/sunholo-data/ailang-parse/compare/v0.70.0...v0.71.0) — 2026-12-15

**Requires AILANG >= 1.0.0** (raised from 0.61.0). The writers below use the `?` operator and standard-library functions that AILANG 0.61.0 lacks (`std/string.padLeft`, `std/list.enumerate`, `find`, `groupBy`, `std/result.mapResult`). The CI floor check now builds AILANG v1.0.0. The browser Workbench is unaffected: it does not load the writer.

### Added

- **DXF writer** (`docparse/services/dxf_writer.ail`): `docparse drawing.json --convert drawing.dxf` writes a DXF R2000 (AC1015) ASCII file from a `docparse-cad/v1` spec: layers, lines, open and closed light-weight polylines, text and circles, in inches, feet, millimetres, centimetres or metres. Design: `design_docs/planned/v0_71_0/v0_71_0_dxf_ifc_writers.md`.
  - The spec is checked before anything is written. Each refusal names its spec path (`entities[0].layer: layer "GIRD" is not declared in layers`): unknown format, unit, entity type or key; an undeclared or duplicate layer; a polyline with too few or repeated points; a zero-length line; a non-positive text height or circle radius; a colour outside 1–255.
  - Output is a pure function of the spec, so the same spec gives the same bytes. Handles come from one counter (`dxfPlan`, Z3-verified), and every entity is owned by the model-space block record.
  - After writing, the file is read back through `parseDxf` and a group-code census. Any difference from the spec in layers, units or per-layer entity counts fails the command and removes the file.
  - `benchmarks/check_cad_bim_writers.sh` loads each fixture in ezdxf 1.4.5 (test-time only): 0 audit errors, 0 fixes, every entity matches the spec, and two runs are byte-identical. 88 inline tests.
- **IFC4 writer** (`docparse/services/ifc_writer.ail`): `docparse model.json --convert model.ifc` writes an IFC4 STEP file from a `docparse-bim/v1` spec: a project, a site (optional origin and rotation), buildings with a closed footprint and a z range, storeys, and typed property sets on the site and buildings; units `m` or `mm`.
  - Each building is aggregated under the site, placed relative to it, and has a `Body`/`SweptSolid` representation: an `IfcExtrudedAreaSolid` of its footprint over its z range. Storeys are aggregated under their building. Units are assigned on the project.
  - Every GlobalId is derived from `docparse-bim/v1|<project name>|<spec path>` (SHA-256, IFC base64), so it is stable across runs and unique in the file. STEP strings are escaped per ISO 10303-21, including `\X2\` for non-ASCII.
  - Refusals name their spec path: a footprint with fewer than 3 or repeated points, z max not above z min, a storey outside its building's z range, duplicate names, an unknown property type, key, unit or format.
  - After writing, the file is read back by an entity census and by `step_ifc_parser`; any difference fails the command and removes the file.
  - `benchmarks/check_ifc_ifcopenshell.py` (ifcopenshell 0.9.0.post1, test-time only): 0 schema and EXPRESS-rule issues on both fixtures, every building body tessellates to its footprint and height (and volume), GlobalIds match an independent derivation, the spatial tree, units and property values and types match the spec. `check_cad_bim_writers.sh` now runs 37 checks (15 DXF, 6 IFC, 16 IFC refusals).

---

## [v0.70.0](https://github.com/sunholo-data/ailang-parse/compare/v0.69.0...v0.70.0) — 2026-12-14

**Requires AILANG >= 0.61.0** (unchanged; checked on v0.64.1 and v1.0.0). New format: Akoma Ntoso (OASIS LegalDocML 3.0), the XML that Swiss federal law (Fedlex), EU and UK legislation and many parliaments publish in. New exported module: `docparse/services/akn_parser`.

### Added
- **Akoma Ntoso parser (`akn_parser.ail`):** `.xml` files whose root is `<akomaNtoso>` (any namespace prefix) are parsed as legislation instead of falling through the generic XML walk, which kept no `eId`, no reference target and no footnote. Hierarchy elements (`chapter`, `section`, `article`, `paragraph`, `item`, ...) become nested `SectionBlock{kind: <element>, name: <eId>}`; `num` + `heading` become one heading (`Art. 41b Stelle für ...`); text containers become `TextBlock`s whose runs carry `<ref>` link targets in place, so a citation's offset in the text is exact; tables become `TableBlock`s with link targets in cell runs.
- **Footnotes kept out of the text:** `<authorialNote>` (in Fedlex: the amendment history, "Eingefügt durch ...", "Aufgehoben durch ...") is removed from the text it sits in and emitted right after that block as `SectionBlock{kind: "footnote"}`, the kind DOCX footnotes already use, so Markdown, HTML, DOCX and Quarto output label it as a footnote.
- **Citations name the act cited:** a link target is `fedlex:rs-uri` when present, else `href` — in Fedlex the `href` of 125 of 1,420 citations in SR 142.20 points at a taxonomy category, not the act.
- **Metadata from FRBR:** title from `docTitle`, `created` = date of the document, `modified` = date of applicability, plus a leading `SectionBlock{kind: "akn-meta", name: <work URI>}` with language, work and expression URIs, document number and every FRBR date.
- **Warnings, not silent loss:** nested `<ref>` (only the innermost target fits a run) and `<ref>` with no visible text are counted in `warnings`.

### Fixed
- **Words glued together in legislation XML:** whitespace between two inline elements (`<i>particuliers</i> <i>conformément</i>`) was dropped by the XML layer; Akoma Ntoso is mixed content, so it is now parsed with `xml:space="preserve"` declared on the root (the XML 1.0 §2.10 mechanism).

### Verification
- `tests/test_akn_parser.sh` (new CI step): a differential gate against `tests/akn_oracle.py`, an independent Python stdlib extractor sharing no code with the parser, on a real Fedlex act (SR 0.142.112.681, with tables) and two edge-case files (nested and empty refs, notes inside numbers, prefixed namespace). Exact agreement is required on `eId` sequence, link targets, all text including whitespace, and no note text in body text.
- Outside CI, the same gate passes on six Fedlex files (SR 142.20 DE/FR/IT, SR 220 Code of Obligations DE, SR 101 Constitution FR, SR 0.142.112.681 DE): 16,425 sections, 7,708 link targets, 0 text mismatches. SR 220 (2.2 MB) parses in about 4 s.
- Mutation-tested: keeping notes inline, ignoring `rs-uri`, and dropping the whitespace-preserving parse each fail the test. `aknHeadingLevel` and `aknLocal` are Z3-verified; `aknCollapse` is test-only (its contract is outside what Z3 can decide).

## [v0.69.0](https://github.com/sunholo-data/ailang-parse/compare/v0.68.1...v0.69.0) — 2026-12-10

**Requires AILANG >= 0.61.0** (unchanged). PPTX embedded workbooks/documents, `--describe` images described in place, and a procurement-tender regression fixture. New exported module: `docparse/services/pptx_package` (CLI-only, so the browser's PPTX bundle does not load the XLSX/DOCX parsers; the Workbench loads them only when a deck actually embeds a package).

### Added
- **Embedded OOXML packages in PPTX (`pptx_package.ail`, `pptx_extras.ail`):** the workbook behind a native chart (`ppt/charts/_rels/chartN.xml.rels`, `.../relationships/package`) and `.xlsx`/`.docx` OLE objects linked from a slide (`.../package` or `.../oleObject`) are parsed with the standard XLSX/DOCX parsers and nested in their slide as `SectionBlock{kind:"embedded", name:"<file name>"}` — deterministic, no AI. This reaches cells the chart cache never shows (source notes, reference numbers). Each package is parsed once per slide, written to a temp file that is removed afterwards, capped at 32 MiB and 16 packages per slide (an explicit placeholder names anything skipped); binary `oleObject*.bin` payloads and external links are ignored. Markdown labels it `*Embedded: <name>*` without a slide-break rule; HTML uses `section-embedded`.
- **Browser parity (`browser_pptx.ail`, `wasm-demo.js`):** new bindings `pptxPartRelsPathFor`, `pptxEmbeddedTargetsFor`, `pptxEmbeddedKindOf`, `pptxEmbeddedNameOf`; the Workbench unzips each embedded package with JSZip and runs it through its own XLSX/DOCX path, nesting the result exactly as the CLI does, and the PPTX Preview renders it inside its slide.

### Fixed
- **PPTX `--describe` duplicated the slide image and never described it (`orchestrator.ail`, `pptx_package.ail`):** every `ppt/media/*` entry was appended as an unanchored image after the last slide (16 blocks became 17) and the slide's own `ImageBlock` kept `data=""`, so the description went to the copy. Slide images are now resolved to temp files in place, keeping their alt text and ZIP-path title; only media no slide references is appended.
- **Images inside sections were never described (`orchestrator.ail`):** `orchEnrich` counted images with the top-level-only `filterImages`, so a document whose images all sit inside sections counted 0 and skipped `describeImages` — PPTX after the fix above, and ODP already (`officeparser.odp`: 7 slide images, 0 described before, 7 now). Now counted recursively. `--describe` on such documents now makes the AI calls it was silently skipping.
- **`--describe` "request failed" hint (`layout_ai.ail`):** ailang reports any transport failure (offline, VPN, proxy, DNS, timeout) as a bare `gemini error: request failed` and drops the cause (sunholo-data/ailang#2705); the warning now says it is the network path to the AI endpoint, not the model or credentials.

### Verification
- `benchmarks/check_pptx_integrity.py` grows from 11 to 36 checks — a synthetic embedded-package deck (chart workbook referenced twice, OLE `.docx`, ignored `.bin`, in-place vs unreferenced images under `describe` via `ailang --ai-stub`) and the new `data/test_files/challenge/challenge_pptx_procurement_tender.pptx` across eight layers — and now runs in CI. Pre-fix code fails 11 of them.
- The fixture has an office-suite golden and a Workbench case in `tests/browser/wasm-smoke.spec.ts`.

## [v0.68.1](https://github.com/sunholo-data/ailang-parse/compare/v0.68.0...v0.68.1) — 2026-12-09

**Requires AILANG >= 0.61.0** (unchanged). PPTX embedded image binding, Workbench thumbnails & AI description pass, explicit non-silent placeholders for unparsed objects, and Apache-2.0 license return.

### Changed: license returned to Apache-2.0
- AILANG Parse (including all v0.63.0–v0.68.0+ releases, parsers, generators, CLI, and SDKs) is now licensed under the **Apache License, Version 2.0** (`LICENSE`), replacing `FSL-1.1-ALv2`.

### Fixed
- **Slide-bound PPTX images (`pptx_extras.ail`, `pptx_parser.ail`, `wasm-demo.js`):** resolve `<a:blip r:embed>` / `r:link` via slide `.rels` into `ImageBlock.title` + real `mime` type; hydrate base64 in-place on each slide in the browser Workbench without duplicating slide images in a detached media tail.
- **Workbench image rendering & AI descriptions (`wasm-demo.js`, `workbench.html`, `docparse-blocks.js`):** wire `describeEmbeddedImages` (recursing into slide sections) into `DocParseEngine.parseFile` when a Gemini API key is configured; render real `<img>` thumbnails in both Blocks and PPTX Preview; replace bare `![image]()` in Markdown with descriptive placeholders (and explicit `.emf`/`.wmf` vector rasterization notices).
- **No silent drops (`pptx_parser.ail`, `pptx_extras.ail`):** emit explicit `[Embedded object: ...]`, `[Embedded graphic: ...]`, `[Embedded video]` / `[Embedded audio]`, `[Chart: no cached data in PPTX]`, and `[SmartArt diagram: no text nodes]` placeholders whenever a PPTX element cannot be deterministically parsed.

## [v0.68.0](https://github.com/sunholo-data/ailang-parse/compare/v0.67.0...v0.68.0) — 2026-12-09

**Requires AILANG >= 0.61.0** (unchanged). PowerPoint (PPTX) integrity & browser WASM parity release: SmartArt diagram extraction, native DrawingML chart extraction, hidden slide detection, table `rowSpan` & cell formatting, hyperlinks, `<mc:AlternateContent>` / equations / `<a:tab/>`, and full website Workbench parity. New exported module: `docparse/services/pptx_extras`.

### Added & Fixed
- **SmartArt & Native Charts (`pptx_extras.ail`, `pptx_parser.ail`):** extract SmartArt content nodes (`ppt/diagrams/data*.xml`, filtering layout/transition duplicates) and DrawingML chart titles + cached data series (`ppt/charts/chart*.xml`, including indexed `c:pt` sorting, literal caches, and `<c:multiLvlStrRef>` multi-level categories) as structured tables.
- **PPTX fidelity (`pptx_parser.ail`, `output_formatter.ail`):** traverse `<mc:AlternateContent>` (`<mc:Choice>` with `<mc:Fallback>`) and `<a14:m><m:oMath>` equations, preserve `<a:tab/>`, resolve `<a:hlinkClick>` external hyperlinks in body runs and table cells, preserve `<a:pPr lvl>` bullet indent levels, detect hidden slides (`<p:sld show="0">`), and serialize `rowSpan` + inline `runs` on merged PPTX table cells.
- **Browser WASM & Workbench parity (`browser_pptx.ail`, `wasm-demo.js`, `docparse-blocks.js`, `workbench.html`):** wire legacy & modern slide comments, SmartArt, Charts, hyperlinks, embedded media (`ppt/media/*`), and `core.xml` metadata into the browser demo; keep explicit 50-slide browser cap with CLI/API notice; preserve slide dividers, speaker-note labels, hidden-slide badges, inline formatting, and escaped table cells in Markdown, Blocks, and Preview tabs.
- **Verification:** added `benchmarks/check_pptx_integrity.py` (11-point synthetic consulting-deck integrity suite) and 4 Playwright WASM regression tests in `tests/browser/wasm-smoke.spec.ts`.

## [v0.67.0](https://github.com/sunholo-data/ailang-parse/compare/v0.66.0...v0.67.0) — 2026-12-08

**Requires AILANG >= 0.61.0** (unchanged). Dogfood & hidden-benchmark polish: root-first LaTeX `\input`/`\include` with commented-out guard, zero-arg preamble `\newcommand`/`\def` macro expansion & TikZ filtering, WHATWG HTML5 Custom Element descent + SVG skip, generic `.zip` manifest & `--deep` inner extraction, optional LibreDWG `dwg2dxf` bridge, and `--image-backend local` (`$0` local `docling-image` OCR).

### Added & Fixed
- **LaTeX (`tex_input_resolver.ail`, `tex_parser.ail`):** root-first nested `\input`/`\include` resolution with `curDir` fallback and `texIsCommentedOut` guard; zero-arg preamble `\newcommand`/`\renewcommand`/`\def` macro expansion in titles, headings, and prose; `\begin{tikzpicture}` & `\definecolor` geometry filtering.
- **HTML5 (`html_parser.ail`):** descend into WHATWG Custom Elements (`contains(tag, "-")` such as `<c-wiz>`, `<devsite-content>`, `<uni-article>`) and structural wrappers (`<hgroup>`, `<search>`, `<dialog>`, `<center>`, `<slot>`), skip `<svg>`/`<canvas>`/`<iframe>`, while keeping form controls inline.
- **Generic `.zip` & `.dwg` (`format_router.ail`, `orchestrator.ail`, `assets/bin/docparse`):** shallow `.zip` archive manifest in `{FS}` (`convert_local.ail`), `--deep` inner deterministic document parsing, and optional LibreDWG `dwg2dxf` conversion on `.dwg`.
- **Local `$0` image OCR (`--image-backend local`):** deterministic dimensions via `image_size.ail` + local `docling-image` OCR with graceful dimension-only fallback when `docling` is absent.

## [v0.66.0](https://github.com/sunholo-data/ailang-parse/compare/v0.65.0...v0.66.0) — 2026-12-08

**Requires AILANG >= 0.61.0** (unchanged). Full engineering benchmark format coverage: shared ISO-10303-21 `.ifc`/`.step` parser, FreeCAD `.fcstd` ZIP+XML parser, structured eCFR `.xml` & UFGS `.sec` specification parser, RFC 5545 `.ics` calendar parser, IESNA LM-63 `.ies` photometric parser + OpenFOAM `FoamFile` sniffing, legacy `.xls` BIFF8 adapter + OLE2 `.doc` refusal, and online website pages + WASM Workbench demos.

### Added: BIM/CAD (`.ifc`, `.step`, `.fcstd`), Specs (`.xml`, `.sec`), Schedules (`.ics`), Photometry (`.ies`) & Legacy `.xls`
- **ISO-10303-21 `.ifc` & `.step`/`.stp` (`step_ifc_parser.ail`, pure `{FS}`):** single-pass selective fold with O(1)-memory 3D `CARTESIAN_POINT` bounding boxes, BIM spatial hierarchies/elements/property sets/quantities, STEP product BOM trees, and Z3-verified `stepDecodeHexDigit` & `stepEntityCountNonNeg`.
- **FreeCAD `.fcstd` (`fcstd_parser.ail`, `{FS}`):** ZIP+XML extraction of metadata, object tree, parametric dimensions/placements/expressions, sketch constraints, and embedded spreadsheets; Z3-verified `fcstdColIndex` & `fcstdObjectCountNonNeg`.
- **Structured `.xml` (eCFR/USLM) & UFGS `.sec` (`xml_spec_parser.ail`, pure `{FS}`):** hierarchical headings, clean prose, lists, and `GPOTABLE` tables; Z3-verified `xmlClampHeadingLevel` & `ecfrDivLevel`.
- **RFC 5545 `.ics` (`ics_parser.ail`, pure `{FS}`):** line unfolding, text unescaping, chronological `VEVENT`/`VTODO` tables; Z3-verified `icsUnfoldCount`.
- **IESNA LM-63 `.ies` (`ies_parser.ail`, pure `{FS}`) & OpenFOAM sniffing:** luminaire metadata, wattage, lumens, nadir/peak candela (Z3-verified `iesMatrixSize`) + `FoamFile` header sniffing for extensionless CFD decks.
- **Legacy `.xls` (`xls_backend_external.ail` + `assets/xls_backends/adapter.py`, `{FS, Process}`):** BIFF8 worksheet extraction via `xlrd` + explicit OLE2 `.doc` refusal; Z3-verified `xlsAdapterPath`.
- **Website & WASM Workbench:** added `ifc-step-parsing.html`, `fcstd-parsing.html`, `xml-sec-parsing.html`, `ics-parsing.html`, `ies-parsing.html`, client-side WASM bridges (`browser_step_ifc`, `browser_xml_spec`, `browser_ics`, `browser_ies`), and synthetic Workbench demos.

## [v0.65.0](https://github.com/sunholo-data/ailang-parse/compare/v0.64.0...v0.65.0) — 2026-12-08

**Requires AILANG >= 0.61.0** (unchanged). Engineering, CAD (`.dxf`), scientific (`.ply`, `.idf`), mixed-scan PDF OCR (`auto-local`), PDF `/ObjStm` PNG predictors 3/4 + indirect xref `/Length`, and bounded CSV schema summaries (`--max-table-rows N`). New exported modules: `docparse/services/dxf_parser`, `docparse/services/ply_parser`, `docparse/services/idf_parser`.

### Added: Deterministic CAD (`.dxf`), `.ply`, `.idf` & Online Workbench Demos
- **AutoCAD ASCII `.dxf` parser (`docparse/services/dxf_parser.ail`, pure `{FS}`):** extracts `$ACADVER`/`$INSUNITS`/extents metadata, layer tables + per-layer geometry counts & bounding boxes, `INSERT`+`ATTRIB` title blocks & static `BLOCKS` text, cleaned `TEXT`/`MTEXT` notes in reading order, and `DIMENSION` substitution. Binary `.dxf` and `.dwg` are refused with explicit errors. Z3-verified `dxfLayerVisible` and `formatDimensionText`.
- **PLY & EnergyPlus IDF parsers (`ply_parser.ail`, `idf_parser.ail`, pure `{FS}`):** fast `end_header`-bounded `.ply` header extraction (Z3-verified `plyHeaderCutIndex`) and EnergyPlus `.idf` building/HVAC inventories (Z3-verified `idfStripCommentLen`).
- **Bounded CSV schema mode (`--max-table-rows N`):** `parseCsvBounded` with Z3-verified `csvHeadCount`/`csvTailCount` emits a compact column schema/min/max/non-null profile plus head/tail sample rows while keeping default `parseCsv` byte-identical.
- **Website & WASM Workbench:** added `dxf-parsing.html`, `ply-parsing.html`, `idf-parsing.html`, browser WASM bridges (`browser_dxf`, `browser_ply`, `browser_idf`), and synthetic Workbench demo files.

### Added: Mixed-PDF Page-Selective Local OCR (`auto-local`) & `/ObjStm` Completeness
- **`--pdf-backend auto-local`:** `poppler` primary + `pdftotext` `<95%` word-loss guard + page-selective `docling-pages` OCR on `textlessPages` only, with graceful fallback when `docling` is not installed. Z3-verified `pdfRouteOnePage`.
- **PDF `/ObjStm` completeness:** added Z3-verified PNG Average (`3`) and Paeth (`4`) predictors (`pdfpgPaeth`, `pdfpgAvgByte`, `pdfpgPaethByte`), indirect xref `/Length N 0 R` fallback, 64 KB `startxref` search window, and explicit `/Encrypt` diagnostics via `scanAnnotationsDetailed`.

### Changed: `bin/docparse` grants each run only the capabilities it uses (#191)

- An Office, text or email parse runs with `IO,FS,Env` again. PDFs and
  `.eml --deep` add `Process`; image/audio/video parses, `--describe`,
  `--summarize` and `--generate` add `AI,Clock`. Since v0.62.0 every run held
  main's whole declared row, `AI` and `Process` included, because AILANG
  v1.0.0-rc.1 refused any narrower `--caps`. From rc.2 an explicit `--caps`
  list is authoritative again (ailang 3f6437efa, sunholo-data/ailang#2507);
  0.6x always behaved that way. v1.0.0-rc.1 itself is no longer supported.
- The wrapper passes `--quiet`, so 1.0 does not print a stderr `Note:` naming
  the declared effects it was not granted.
- The installed `docparse` / `docparse-pdf` shims still grant the full row:
  AILANG pre-flights shims, so narrowing them needs a narrower entry module.
- Verified on AILANG v0.61.1, v0.64.1 and v1.0.0-rc.5+: DOCX, EML,
  `.eml --deep`, PDF, `--convert`, batch, `--eval` (68/68), an image parse and
  `--generate`.

### Changed: publishing and the container follow AILANG v1.0.0-rc.5

- **Publishing installs the registry validator's own AILANG.** The publish job
  used to install the latest final release, on the assumption that the
  validator ran it. For the v1.0.0 soak the validator runs a v1.0.0 release candidate (rc.5 since 2026-12-07), so a
  package whose interface hash differs between the two would be refused with
  PUB005. The job now reads the version from
  `https://registry.ailang.sunholo.com/version` and installs that release,
  checksum-verified. It refuses a version that is not a release tag rather
  than guess.
- **The Dockerfile builds AILANG v1.0.0-rc.5 with Go 1.26.11.** It built
  v0.24.0 with Go 1.24, below this package's `ailang >= 0.61.0` floor, so
  `docker build` as documented in the run-locally guide failed. AILANG
  v1.0.0-rc.5 needs Go 1.26.11.

On v1.0.0-rc.4 and rc.5: `ailang lock` resolves, `./bin/docparse --check` passes for all
98 modules, and `./bin/docparse --prove` reports 0 violations (32 skipped, 1
encoder error, as before).

### Added: rework a reference doc's header/footer text, page markers and heading levels

- `--reference-doc` keeps a template's headers and footers verbatim, which suits
  a one-off template but not a house letterhead reused across documents. Three
  new flags (all DOCX output, all requiring `--reference-doc`) close the gap:
  **`--header-sub "OLD=NEW"`** (repeatable) replaces text in the template's
  header/footer parts — the find may span the runs of one paragraph (Word splits
  phrases across runs freely) but never two paragraphs, and only `<w:t>` text
  changes, so formatting, logos and field codes stay as the template wrote them;
  **`--page-fields`** turns a literal "N(M)" / "(M)" page marker in a header or
  footer run into live PAGE / NUMPAGES fields (cached to the marker's own
  digits, carrying the marker's run formatting), so a document that outgrew the
  template's hardcoded page count stops reporting it; **`--heading-map`** remaps
  markdown heading levels to Word paragraph styles — `--heading-map shift-up`
  (1=Title, 2=Heading1 … 6=Heading5) or explicit pairs like
  `--heading-map "1=Title,2=Heading1"`, applied to the generated body's headings
  only, with any non-empty Word paragraph style name accepted (including the
  template's custom style ids).
- All three require `--reference-doc` and apply to `.docx` output only (same
  validation shape as `--table-style`). With none of them set, carried parts go
  through byte-for-byte exactly as before — verified in the quality gate.
- Implementation: `docx_template.ail` owns the surgery (per-paragraph `<w:t>`
  scanning with cross-run matching and entity-aware escaping; a run-level page
  marker parser that emits `fldSimple` fields with the marker's own formatting
  and cached digits); `docx_generator.ail` threads the options (`generateDocxWithOptionsResult`
  is the new options-carrying export; the existing exports are unchanged) and
  applies the heading map in the body walk. 13 new inline tests on
  `docx_template.ail`; `scripts/verify_document_quality.ail` gains an
  end-to-end `furnitureCheck` (template → options → read-back).

## [v0.64.0](https://github.com/sunholo-data/ailang-parse/compare/v0.63.0...v0.64.0) — 2026-12-05

**Requires AILANG >= 0.61.0** (unchanged). Spreadsheet export people can work in: XLSX and ODS sheets are named from headings, number and date columns are typed, the header row is bold (frozen in XLSX), columns are sized and links are clickable. XLSX dates parse as dates instead of serial numbers. New exported module `docparse/services/sheet_values`.

### Added: spreadsheet export people can sort, filter and click (XLSX and ODS)

Markdown (or any document) converted to `.xlsx` or `.ods` was usable to read
but not as a spreadsheet: tabs were `Content`, `Sheet1`, `Sheet2`, every cell
was text, so sorting and formulas failed after import into Excel or Google
Sheets, and links were lost. Both exports now follow one set of rules
(`docparse/services/sheet_values.ail`):

- **Sheet names from headings.** A heading directly above a table names that
  table's sheet and is not repeated in the `Content` sheet, so a document made
  only of headed tables has no `Content` sheet. Names are made legal: `[ ] : *
  ? / \` removed, cut to 31 characters, no leading or trailing apostrophe, and
  unique ignoring case (`Data`, `Data (2)`; Excel's reserved `History` becomes
  `History (2)`). Parsed sheet names get the same treatment, and ODS export now
  keeps them (it used to rename every sheet `SheetN`).
- **Typed cells.** A column whose cells are all numbers is written as numbers,
  all ISO dates (`YYYY-MM-DD`) as dates shown `yyyy-mm-dd`; the header row is
  left out of the decision. A single cell that is neither keeps the whole
  column as text. Numbers with a leading zero (`007`, zip codes), thousands
  separators, exponents or more than 15 digits stay text, so ids are never
  rounded or stripped.
- **Header row** of a table is bold, and in XLSX frozen so it stays in view.
- **Column widths** from content: longest line plus margin, 8 to 60 characters.
- **Hyperlinks.** A cell that is an `http(s)://` or `mailto:` address, or that
  carries a link (Markdown `[text](url)`, a parsed hyperlink), becomes a
  clickable link showing its text. Relative links stay plain text. Markdown
  table cells show their text, not the raw `[text](url)` syntax.
- XLSX: a sheet with both pictures and cell comments was given two
  `sheetN.xml.rels` parts; the sheet's relationships are now one part.

### Fixed: XLSX dates parse as dates, not serial numbers; ODS links are kept

- A number cell whose style shows a date (built-in formats 14–17 and 22, or a
  custom format with a year or day) now reads as `2026-03-15`, or
  `2026-03-15 09:30` when the format shows a time, instead of the serial
  `46096`. The 1904 date system (`date1904`, old Mac workbooks) is honoured.
  Time-only, percent and currency formats are unchanged (still raw values).
- With the export change above, `.md → .xlsx → .md` round-trips dates.
- ODS: a cell holding a link (`<text:a xlink:href>`) now carries it, as XLSX
  hyperlink cells already did, so `.ods` links round-trip too.

### Fixed: DOCX table columns no longer break words mid-word

- Table column widths were allocated by content weight with a floor of 8
  characters, so a short-label column beside sentence columns got about a
  sixth of their width — narrow enough that its own labels broke mid-word
  ("Appr/oach", "Batc/h", "On/dem/and" in a 3-column reference-doc table).
- Every column now gets a word-fit minimum first (`216 + 120 × longestWord`
  twips: word width at 11pt body text plus Word's default cell margins), and
  the content-weight share is distributed over what is left. When the
  minimums overflow the table (many columns, one very long word) they scale
  to fit, so the grid still sums to the selected width exactly.
- Spanned cells share their longest word over the columns they cover;
  horizontal continuation cells contribute nothing. Same allocation as
  before for tables whose longest words already fit their weight share.

## [v0.63.0](https://github.com/sunholo-data/ailang-parse/compare/v0.62.0...v0.63.0) — 2026-12-01

**Requires AILANG >= 0.61.0** (unchanged). First release under FSL-1.1-ALv2; v0.62.0 and earlier stay Apache-2.0. Release kind `breaking`: five exported `pdfTextLayer*` functions gained `requires { t.pages >= 0 }` (below), a tightened contract the registry classifies as a contract change. Callers that build a `PdfTextLayer` through its constructors are unaffected.

### Fixed: PDF text-layer verdicts state their `pages >= 0` precondition

- `pdfTextLayerSparse`, `pdfTextLayerPartialPages`, `pdfTextLayerStats`, `pdfTextLayerSparseMessage` and `pdfTextLayerPartialWarning` now carry `requires { t.pages >= 0 }`, the invariant both `PdfTextLayer` constructors already keep (`pdfTextLayerUnknown` builds 0; `decodeTextLayer` clamps the adapter's count). `ailang verify --strict` reported that a hand-built layer with `pages = -1` broke the callees' requires and produced "0 of -1 pages have text". No behavior change: the adapter emits `len(pages)` and the decoder clamps it; a new inline test pins the clamp.
- Each also gains an `ensures` (a sparse verdict needs a known, non-empty audit; an unknown audit names no pages; the messages start with their stable `pages=` / `textless_pages=` heads), so all five are proved, not skipped. Verify: 8 → 14 verified, 4 → 0 violations.

### Fixed: Maildir and extensionless messages parse as email; forwarded messages keep their bytes

- A Maildir file (`1757340000.12345_1.host,U=42:2,S`) or an extensionless message was refused as format `unknown`, because content sniffing only knew binary magic numbers. `sniffFormat` now recognises an RFC 5322 header block when the extension routes nowhere, and the banner reports the sniffed format.
- A forwarded message (`message/rfc822` attachment) now keeps its bytes as `attachment-data` (ext `eml`), so it can be extracted like any other attachment. The inline parse still descends into it. A nameless rfc822 part becomes `attachment.eml` instead of a placeholder.
- This work was written on 2026-10-07 on `release/fidelity-email` but never reached `main`. v0.51.0 shipped that branch's DOCX/XLSX fidelity work by another route and left this part behind. `tests/test_eml_maildir_rfc822.sh` (16 checks) now runs in CI.

### Added: author comments and tracked changes from the CLI (#169)

- **JSON block input**: a parse-output JSON file is accepted as input, so `docparse contract.json --convert contract.docx` writes real review markup. In DOCX, `change` blocks become `w:ins`/`w:del` and `comment` blocks become comments. In XLSX, comments become cell notes on the cell their `anchorText` names. In PPTX, they become slide comments. Parse output round-trips: comments and changes in `comments.docx`, `track_changes_move.docx`, `challenge_threaded_comments.xlsx` and `poi_comment.pptx` survive parse → JSON → same format → parse. Only a `.json` that loads as a block list takes this path; any other `.json` is parsed as text, as before.
- **CriticMarkup in Markdown**: `{++inserted++}`, `{--deleted--}` and `{>>comment<<}` in a paragraph parse to `Change` and `Comment` blocks, so `docparse review.md --convert review.docx` produces tracked changes and comments. Code fences are left alone.
- **XLSX generator**: a sheet section's name becomes the sheet name, and its leading name heading is no longer written as an extra row. An XLSX → XLSX conversion used to rename every sheet `Sheet1…` and shift each table down one row. A cell holds one note: later comments on the same cell, such as a threaded reply, join it as `Author: text`.
- **PPTX generator**: in a flat document (no slide sections), a comment becomes a slide comment on its slide instead of `[comment by …]` text.
- Known limit: a tracked move is written as a delete/insert pair.
- `benchmarks/check_authoring.py` (verify_generated L8) parses every authored file back. It fails on the pre-fix code (XLSX comments dropped, flat PPTX comments as text, plain `.json` refused).

### Changed: license is now FSL-1.1-ALv2

- AILANG Parse moves from Apache 2.0 to the Functional Source License 1.1 with an Apache 2.0
  future license (`LICENSE.md`). Any use is permitted except offering it to others as a
  commercial product or service that competes with AILANG Parse or the DocParse API; each
  version becomes Apache 2.0 two years after its release. Commercial licenses:
  docparse@sunholo.com.
- Unchanged: the client SDKs (`sdks/`) and OfficeDocBench (`benchmarks/officedocbench/`) stay
  Apache 2.0, and every release up to and including v0.62.0 stays Apache 2.0.

### Fixed: PPTX comment anchors picked the first text shape, not the slide's title

- On decks with no title placeholder (python-pptx blank layout, HTML-to-PPTX exports, Google
  Slides) the comment anchor was the first `a:t` in document order — usually a footer drawn
  first — so every comment in the deck was labelled with the footer: a slide whose visible
  title is `Recommendation` reported
  `Slide 3: Nordvik Freight · board pack, November 2026 · fictional example`.
- The anchor label now falls back in order: title/ctrTitle placeholder text, then the text
  shape with the largest explicit run font size (ties and size-less shapes keep the topmost
  text shape), then plain `Slide N`. Decks with a real title placeholder are unchanged
  (`challenge_pptx_modern_comments.pptx` still reports `Slide 1: Q3 Revenue Forecast`).

## [v0.62.0](https://github.com/sunholo-data/ailang-parse/compare/v0.61.0...v0.62.0) — 2026-11-30

**Requires AILANG >= 0.61.0** (unchanged). Runs on AILANG 1.0.

### Fixed: docparse starts on AILANG 1.0

- AILANG 1.0 pre-flights an entrypoint's declared effect row against `--caps` and refuses a partial grant (`E_CAPS_MISSING`, v1.0.0-rc.1 decision D1). `docparse/main` declares `{IO, FS, AI, Env, Clock, Net, Process}`, but `assets/bin/docparse` granted `IO,FS,Env` (plus `AI,Clock` or `Process` per path) and the `[bin]` shims `IO,FS,Env` / `IO,FS,Env,Process`. On 1.0, every call failed at launch, including a plain `.eml` parse that uses none of the extra effects. 0.6x failed only when an ungranted effect was actually reached, which is why this went unnoticed.
- All three `main.ail` invocations in the wrapper (`MAIN_CAPS`) and both `[bin]` shims now grant the full row. `--ai`, the process timeout and the batch path behave as before. Verified on AILANG v0.64.1 and v1.0.0-rc.1: single-file and batch `.eml` parse, `--eval` 68/68.
- Least-privilege note: the deterministic path is now granted `AI`, `Net` and `Process` it does not use. Narrowing it again means a deterministic entry with a smaller declared row; `convert_local` (below) is the pattern.

### Added: `convert_local`, a confined offline conversion entry

- **`docparse/services/convert_local.ail`**: `main(req: {input: string, outDir: string}) ! {IO, FS}` converts one document to Markdown at `<outDir>/<file name>.md` through `parseDocumentPure`, for every format that needs no AI, network or subprocess (DOCX, PPTX, XLSX, ODF, EPUB, HTML, Markdown, CSV, email, RTF, text). Its effect row is only `{IO, FS}`, and the argument comes as one record through `--args-json`, so no `Env` is needed to read argv. A host that grants filesystem access alone can run it, and can check that from the type first: AILANG World's base run policy (`security_mode = "restricted"`, caps `[IO, FS]`) is the first such host. PDF and the other AI formats are refused (exit 1) with `parseDocumentPure`'s reason. `outDir` must be relative, with no `..` and no leading `-`. A refused or failed conversion writes nothing. The pure helpers carry 18 inline tests, and `markdownPath`'s `ensures` is Z3-verified. Measured on AILANG v0.64.1 under World's exact policy and scrubbed environment: seven formats converted in 0.4–0.6 s each, warm.

## [v0.61.0](https://github.com/sunholo-data/ailang-parse/compare/v0.60.0...v0.61.0) — 2026-11-27

**Requires AILANG >= 0.61.0** (unchanged). The Floor Check job compiles against v0.61.0, and the package also builds on v0.64.x.

### Fixed: the package compiles on AILANG v0.64

- The published 0.60.0 does not build on AILANG v0.64, which removed the pre-1.0 `@deprecated` stdlib aliases: installing it fails with `IMP010: symbol 'readFileBytes' not exported by 'std/fs'`. This release uses the 1.0 names across 19 modules (c2ab4f0): `std/fs.readFileBytes` → `readFileBase64`, `std/list.nth_or`/`last_or` → `nthOr`/`lastOr`, `member(x, xs)` → `contains(xs, x)`, `std/bytes.slice` → `sliceLen`, `std/math.abs_Float` → `absFloat`. A duplicate `readDocxStyles` in `zip_extract.ail` (MOD007) is removed.

### Added: `Result` forms of every file-writing generator

- **`generate<Fmt>Result`** (`docx_generator.ail`, `xlsx_generator.ail`, `pptx_generator.ail`, `odt_generator.ail`, `odp_generator.ail`, `ods_generator.ail`): each generator returns `Result[string, string]` — `Ok` the success message, `Err` the bare reason (no `"Error generating …:"` prefix) — so a dependent package branches on the constructor instead of string-matching. Requested by specstore, which builds client-letterhead DOCX through `generateDocxWithReference`. A failure still writes no file.
- The string forms are thin wrappers and return exactly what they did before; CLI output and exit codes are byte-identical. `main.ail`'s `emitGenerated` now matches `Err` rather than `startsWith(msg, "Error")`.
- `AGENT.md` documents how a dependent imports the package: `pkg/sunholo/ailang_parse/services/...` names exactly one package. The bare `docparse/...` names in `[exports]` also resolve, but are matched by prefix and become ambiguous if two dependencies share a `module_prefix`. `scripts/verify_document_quality.ail` (CI) checks the `Result` API: a missing reference is `Err` with a bare reason and writes nothing, and the string forms keep their prefix.

## [v0.60.0](https://github.com/sunholo-data/ailang-parse/compare/v0.59.0...v0.60.0) — 2026-11-25

### Added: Composable PDF page router, `auto-free` dual-deterministic guard, `--pages`, and `--ai-resolution` (#177, #179)

- **Composable page-level PDF router** (`docparse/services/pdf_router.ail`, exported): pure, Z3-verified per-page routing (`pdfWordRetentionPct`, `pdfPopplerWordLoss`, `pdfRoutePages`, `pdfPagesForEngine`, `pdfParsePageSpec`, `pdfFilterBlockPages`) with swappable policies (`hybrid`, `auto-free`, or explicit backend).
- **Dual-deterministic `auto-free` PDF backend** (`orchestrator.ail`, `adapter.py`, `bin/docparse`): runs `poppler` by default and inspects live `popplerPageWords` vs `pdftotextPageWords` (zero extra subprocesses), automatically splicing `pdftotext-paged` on any page where `poppler` drops >5% of words ($0 AI cost). `hybrid` uses the same guard for free word-loss rescue while routing only `textlessPages` to AI OCR.
- **Caller-specified `--pages` & `--ai-resolution`** (`bin/docparse`, `orchestrator.ail`): `--pages "1-5,12"` / `"3-"` / `"-3"` filters deterministic output and restricts `ai`/`hybrid` OCR calls strictly to the requested pages; `--ai-resolution low|medium|high` forwards per-page Gemini resolution.
- **Forms PDF furniture guard** (`pdf_furniture.ail`): `pdfFurnitureSafeToStrip` (Z3-verified) prevents stripping legitimate repeated form pages (`forms.pdf` word retention 25.0% → 100.0%; 24-PDF mean retention 92.5% → 95.6%).
- **Benchmarks & docs**: added `benchmarks/pdf/compare_deterministic_pdf.py` (24-PDF `pdftotext` vs `poppler` head-to-head) and a 5-surface feature availability matrix (CLI, Hosted API, MCP, SDKs, Browser WASM) on `docs/docs.html`.

### Fixed: ODF metadata timestamps, ODP slide titles, speaker notes, and table spans (#178)

- **ODF timestamps** (`odt_parser.ail`, `odp_parser.ail`, `ods_parser.ail`): read `meta:creation-date` → `created` and `dc:date` → `modified` per the ODF 1.2/1.3 specification.
- **ODP structure** (`odp_parser.ail`): extract `<draw:frame presentation:class="title"|"subtitle">` as H1/H2 headings, `<presentation:notes>` as `SectionBlock(kind="notes")` (skipping `page-number`/`header`/`footer`/`date-time` placeholders), and `table:number-columns-spanned` / `table:number-rows-spanned`.
- **OfficeDocBench v2.1**: composite score rises from **95.0% → 98.1%** across 87/87 files (ODT 96.0%, ODP 96.9%, ODS 99.9%, Metadata 98.9%, Structure v2 99.0%).

## [v0.59.0](https://github.com/sunholo-data/ailang-parse/compare/v0.58.0...v0.59.0) — 2026-11-25

**Requires AILANG >= 0.61.0** (was >= 0.58.0): uses `std/ai.callMediaResult` and typed `MediaPart` (`File`) for Gemini file slicing controls (`sunholo-data/ailang#2458`).

### Added: Gemini file slicing (`std/ai.callMediaResult`), `pdfBackend="hybrid"`, and OfficeDocBench `gemini_native` adapter (#175)

- **Typed `std/ai.callMediaResult` PDF extraction** (`direct_ai_parser.ail`): migrates `parsePdfOnePageResult` and `aiGetPageCountResult` off the legacy untyped JSON envelope onto `MediaPart` (`File`) with `page_options`, `content_layers: ["page_image"]`, and `DOCPARSE_AI_RESOLUTION` (`low` | `medium` | `high`) support.
- **Opt-in `pdfBackend="hybrid"`** (`orchestrator.ail`, `bin/docparse`): runs deterministic `poppler` on pages with a text layer and slices only `textlessPages` through Gemini AI OCR, auto-escalating full scans (`pdf_text_layer_sparse`). Clean digital PDFs make 0 AI calls. Default stays 100% deterministic.
- **Benchmarks**: added `benchmarks/pdf/hybrid_benchmark.py` and the OfficeDocBench `gemini_native` adapter (`gemini_native_adapter.py`, `gemini-4-neon:medium`).
- **Contract verification**: tightened `csvParseLine` (`csv_parser.ail`) with `requires { length(delimiter) > 0 }` so Z3 verification passes cleanly on AILANG v0.61.1+.

## [v0.58.0](https://github.com/sunholo-data/ailang-parse/compare/v0.57.1...v0.58.0) — 2026-11-17

**Requires AILANG >= 0.58.0** (was >= 0.50.0): the redaction pipeline's guarantee depends on IFC labels crossing module boundaries, which older toolchains do not enforce.

### Added: redaction pipeline, phase 1 — leaks are compile errors (`docparse/redact/`)

- Four modules, no CLI yet: `source` (the one entry: `parseDocumentPure` with no image
  extraction, result labelled `<doc_content>`), `core` (`redactOutcome`, the one declassifier,
  `! {Declassify[label=doc_content]}`), `egress` (the only module that writes or prints; every
  parameter `{not doc_content}`), `policy` (types).
- What phase 1 redacts: comment, tracked-change and document authors become `Reviewer N`
  (numbered by first appearance); tracked deletions dropped by default; comment text and
  speaker notes optional; image/audio/video data always dropped; `mailto:`/`tel:` links replaced,
  query strings removed. A report gives counts and block positions, never values. Detection of
  personal data in body text is phase 2; nothing here claims to find it.
- What is proved: `benchmarks/check_redact_ifc.sh` (CI) writes each way of leaking unredacted
  content into a scratch copy and asserts `ailang check` rejects it — straight to egress, logged,
  laundered under a cleaner label, through a helper, through a declassifier scoped to another
  label — and that the clean pipeline compiles. `benchmarks/check_redact_confinement.py` is the
  stop-gap for what AILANG cannot check yet (stdlib egress accepts labelled values; `FS` also
  permits writes); it goes when AILANG ships the egress policy and `FS[mode=read]`.
- `scripts/verify_redaction.ail`: 45 behaviour checks on hand-built documents and public fixtures.
- **AILANG floor raised to `>=0.58.0`** (was `>=0.50.0`). On v0.57.4 labels stop at module
  boundaries: three of the leaks above compile clean (measured). `Declassify` added to
  `[effects].max` (compile-time only, never a runtime capability).

### Fixed: Markdown to PowerPoint put every heading on one slide (#160)

- A source with no slides of its own (Markdown, DOCX, HTML) went onto a single slide, however it
  was divided, in both PPTX and ODP output. `docparse notes.md --convert slides.pptx` gave one
  slide for two `#` headings, two `##` headings, or headings separated by `---`.
- Slides are now divided as Pandoc divides them (`pptxSlideBreaks` in `pptx_layout`, used by both
  generators). The slide level is the highest heading level followed directly by content; each
  heading at that level starts a slide and is its title, a heading above it is a section title
  slide of its own, and deeper headings stay on their slide. A `---` rule always starts a new
  slide. A rule followed by a heading is one break, so a deck converted to Markdown and back keeps
  its slides (plus a title slide for the author/title block written before the first one).
- A document with no headings and no rules is unchanged: one slide, paginated when it overflows.
  Decks and PDFs, which carry their own slides, are unchanged.

### Fixed: same-named files in a batch overwrote each other's output

- Outputs were named after the input file alone, so `docparse a/Proposal.docx b/Proposal.docx`
  wrote one `Proposal.docx.json` and the second file silently replaced the first. In an archive,
  where the same name turns up in many folders, most of those documents were lost.
- Folders are now kept under the output folder when flat names would be lost: with `-r`
  (relative to the folder given, so `parsed/Clients/Acme/2019/Proposal.docx.json`), and whenever
  two inputs share a file name (relative to their common folder). `DOCPARSE_INPUT_ROOT` sets the
  root explicitly, so separate runs over slices of one archive (`xargs -P`) share one layout.
  Every other batch is laid out flat, exactly as before.
- `bin/docparse.cmd` (Windows) is unchanged.

### Added: `-r` / `--recursive` for folder inputs

- A folder input read only its top level, with no sign that subfolders were skipped.
  `docparse -r /archive --output-dir parsed/` now takes in every subfolder. Without `-r`, a folder
  whose subfolders hold documents prints a note saying so.
- Regression: `benchmarks/check_batch_output_tree.py` (CI) runs the CLI on a nested tree with
  same-named files: `-r`, same-named and differently named paths from two folders, one folder,
  `-r` on a single subfolder, and `DOCPARSE_INPUT_ROOT` across two runs.

### Added: archive throughput benchmark and the document archives page

- `benchmarks/throughput/` builds an archive-shaped mix of Word, PowerPoint and Excel files
  (invented text, random images, fixed seed) and times `docparse` with 1 to N processes.
  Results: `benchmarks/throughput/results/latest.json`.
- `docs/document-archives.html`: how long a large archive takes, how to run it on every core,
  and what takes longer (big spreadsheets, scanned PDFs, image descriptions).

## [v0.57.1](https://github.com/sunholo-data/ailang-parse/compare/v0.57.0...v0.57.1) — 2026-11-12

### Fixed: PDF annotations inside compressed object streams were not found

- Highlights, notes and comments are stored as PDF objects. Word and LaTeX exports, and Acrobat's
  reduced-size save, pack objects into compressed object streams, which a scan of the raw file
  cannot see. Those annotations were skipped, with a warning that the result might be incomplete.
- `pdf_annotations` now reads packed objects through `pdf_pages` (`pdfPackedObjects`), so an
  annotation or a page's annotation list inside an object stream is found like any other. The
  warning remains only for files `pdf_pages` cannot read (encrypted, or a structure it does not
  follow).
- New fixture `challenge_pdf_highlights_in_objstm.pdf` (invented content, written by
  `benchmarks/pdf/make_objstm_annotation_fixture.py`): both highlights sit inside a compressed
  object stream behind a compressed cross-reference stream. Before: 0 annotations. Now: 2, each
  anchored to its text.

## [v0.57.0](https://github.com/sunholo-data/ailang-parse/compare/v0.56.0...v0.57.0) — 2026-11-12

### PDF pages are split natively, with no external tool

- New `docparse/services/pdf_pages`: reads a PDF's structure in AILANG (classic and compressed
  cross-reference data, incremental updates, objects packed in compressed object streams, the
  page tree) and writes one single-page PDF per page, in memory. `pdfPagesSplit` and
  `pdfPagesCount` are exported. Each page file holds the page and what it refers to, with
  inherited page attributes written onto it.
- The AI backend uses it first. `parsePdfResult` and `parsePdf` now send one page per request on
  long PDFs for every caller, including the AI-only path and the browser build, which cannot run
  poppler. poppler's `pdfseparate` remains the second line where a process can be run, and the
  whole-file request the last.
- It refuses encrypted PDFs and files whose structure it cannot follow, so the caller falls back.
- `benchmarks/pdf/native_split_check.py` renders every page from the original and from its split
  file and requires identical images. On 152 PDFs (papers, contracts,
  LibreOffice exports, repo fixtures, one 229-page file) all 1,039 pages were identical.
- `docparse/services/pdf_pages_tool.ail` writes the page files from the command line.


### Fixed: the AI PDF backend sent the whole file with every page request

- A PDF of more than five pages is read page by page, so long output is never cut off. Each of
  those requests carried the whole file with a prompt asking for page N, so the model read every
  page on every call and input tokens grew with the square of the page count. A 39-page paper
  cost about 874k input tokens where 22k would do. A further AI call only counted the pages.
- With poppler available (`pdfinfo`, `pdfseparate`), `--pdf-backend ai` now splits the PDF and
  sends one page per request, and counts pages without an AI call. If poppler is missing or
  will not split the file, it falls back to the old behaviour. New module
  `docparse/services/pdf_ai_pages`; `parsePdfResult` is unchanged for callers without Process.
- On 12 arXiv papers (198 pages) input tokens fall from about 2.34M to about 0.11M. The model no
  longer sees neighbouring pages when it reads a page.
- CLI: the AI path is now granted the Clock capability. Without it a retry after a transient
  provider error ended the run with "effect 'Clock' requires capability".

## [v0.56.0](https://github.com/sunholo-data/ailang-parse/compare/v0.55.7...v0.56.0) — 2026-11-12

### PDF: the poppler backend reads research papers

`--pdf-backend poppler` now finds 84% of section headings on the arXiv headings benchmark, up from
25%, and 71% of the headings it reports are real, up from 34%. No model is involved and the time
per paper is unchanged (about 1 s). The structure round trip on rendered DOCX is unchanged on the
ten benchmark documents; on 38 further repo documents heading level agreement rose from 68% to 90%.

- **Two-column pages are read column by column.** A heading level with text in the other column
  was read as one row with that text and lost. Text that spans both columns (title, abstract,
  wide figures) still comes first. Tables are not split.
- **The PDF's own outline is used.** Where a PDF carries bookmarks, a line matching an entry on
  that page is a heading at the entry's level, including an entry wrapped over two lines.
- **Numbered headings at body size**: "3.2 Method" or "1 INTRODUCTION" is a heading when the
  title is bold or in capitals, or a multi-level number stands apart from the text above.
- **TeX and URW bold fonts count as bold** (CMBX, Nimbus "Medi", "Demi", "-Bd").
- **Small caps read as words**: "I NTRODUCTION" is now "INTRODUCTION".
- **A heading wrapped over two lines is one heading**, not two.
- **Not headings any more**: text set sideways in the margin (arXiv's stamp), a large symbol from
  a formula, an e-mail line.
- **A paragraph with a first-line indent stays one paragraph.**
- Benchmark: `arxiv_headings.py` no longer counts an appendix letter ("A Experiments") as part of
  the heading text. Earlier numbers are restated with this matcher in the results file.
- Benchmark results now include docling (93% recall, 74% precision, 11 s/paper), ai (89%, 65%,
  90 s/paper) and liteparse (9%, 12%).

## [v0.55.7](https://github.com/sunholo-data/ailang-parse/compare/v0.55.6...v0.55.7) — 2026-11-12

### Benchmarks: arXiv headings, a harder PDF test

- New `benchmarks/pdf/arxiv_headings.py`: section headings from a paper's LaTeX source are the
  truth, each PDF backend parses the published PDF. It reports how many papers parsed, heading
  recall, heading precision (the structure round trip has none) and seconds per paper.
  `--fetch` downloads the PDFs; they are not in the repo.
- First results in `benchmarks/pdf/arxiv_headings_results.md`: on 12 papers `poppler` finds 18% of
  headings at 25% precision, against 80% recall on the rendered-DOCX round trip.

### Fixed: poppler backend failed on PDFs with control characters

- `--pdf-backend poppler` raised `ParseError: not well-formed (invalid token)` on PDFs whose fonts
  map glyphs to control codes, which is common in LaTeX math. poppler writes those characters into
  its XML output, raw and as numeric references, and XML 1.0 forbids them. They are now removed
  before parsing. On 15 arXiv papers this took the backend from 4 parsed to 14.

## [v0.55.6](https://github.com/sunholo-data/ailang-parse/compare/v0.55.5...v0.55.6) — 2026-11-10

### Website: Word to Markdown page, MarkItDown on the benchmarks page

- New `docs/docx-to-markdown.html`: DOCX to clean Markdown, with MarkItDown 0.1.5 and AILANG Parse
  output side by side on three public OfficeDocBench files (a tracked move, review comments, a
  nested list), DOCX scores for seven parsers, and CLI, folder, API and Python commands.
- `benchmarks.html` names all ten adapters, adds a MarkItDown FAQ (HTML and JSON-LD) and links the
  side-by-side.
- Inline benchmark fallbacks on five pages were still v1 numbers (MarkItDown 67.9%/51.2%, AILANG
  Parse 92%). `docs/scripts/sync-bench-fallbacks.py` rewrites them from
  `docs/data/officedocbench-summary.json`; CI runs it with `--check`.

### Fixed: Markdown output for numbered lists, links and `--convert`

- **Nested numbered lists render as nested lists.** The Markdown writer indented every level by
  two spaces and numbered the whole list with one counter, so a three-level outline came out as
  `1.` to `15.` and no CommonMark renderer nested it (a child of `1. ` needs three spaces). Each
  level now counts from 1 and a child sits at its parent's content column: 3 spaces under `1. `,
  4 under `10. `. Bulleted lists are unchanged (two spaces per level). The Markdown reader decides
  depth the same way, from an indent stack rather than `indent / 2`, so standard CommonMark lists
  read back at the right depth (grandchildren of a numbered list at 6 spaces used to read as level
  3), and a list that skips a level (Word allows 0 → 2) survives the round trip.
- **Links appear once.** A DOCX link's `text` reads `text (url)` so the target shows to readers
  that ignore `href`. The Markdown, HTML and DOCX writers, which turn `href` into a real link,
  printed that suffix as well: `[Reference](https://x) (https://x)`. They now drop it
  (`dropLinkEchoRuns` in `types/document.ail`). The JSON is unchanged.
- **HYPERLINK fields are links.** `docx_parser` read a `w:fldSimple` `HYPERLINK` field (what our
  own DOCX writer emits) as plain text, so a link written by `--convert out.docx` read back with no
  target. It now carries the target, like `w:hyperlink`. A bookmark-only `HYPERLINK \l` stays text.
- **`--convert` writes only the file it names.** `docparse a.docx --convert a.md` also left
  `a.docx.json` and `a.docx.md` in the current directory. Those parse outputs are now written
  during a conversion only when an output directory is given (`--output-dir` or
  `DOCPARSE_OUTPUT_DIR`), which is what the CI checks that read them back already do.

### Website: campaign attribution and a cookieless visit counter

- `docs/js/components.js` records the first touch of a partner or campaign link
  (`?ref=` plus `utm_source`, `utm_medium`, `utm_campaign`, `utm_content`, `utm_term`) as
  `localStorage.docparse_attr` and a `dp_attr` cookie on `.sunholo.com` (90 days, `SameSite=Lax`,
  `Secure`), so the MCP sign-in page on docparse.ailang.sunholo.com can credit it too. Neither is
  overwritten while either exists. `localStorage.docparse_ref` is kept exactly as before. Invalid
  values are dropped: `ref` must match `^[a-z0-9-]{2,32}$`, a `utm_*` value must be at most 100
  characters with no `<`, `>` or `"`. `ref` and every `utm_*` are stripped from the address bar.
- `docs/js/firebase-app.js` claims `{ref?, utm_*?, landing?}` at sign-in, from `docparse_attr`,
  then `docparse_ref`, then the cookie, and clears all three once the server confirms.
- `window.docparseVisit()` sends one `navigator.sendBeacon` per page load to `/api/v1/visit`:
  `{site, page}` plus the current URL's `ref`/`utm_*`. It sets no cookie and carries no identifier,
  and it is skipped under `navigator.webdriver`, Do Not Track and Global Privacy Control. It runs
  on www.sunholo.com only. Until the DocParse API ships `/api/v1/visit`, the beacon gets a 404,
  which nothing waits on.
- Privacy policy: describes the visit counter, the `dp_attr` cookie, and partners seeing the
  campaign source of a referred sign-up. It drops the stale claim that www.sunholo.com sets `_ga`
  analytics cookies; no Google Analytics runs anywhere on www.sunholo.com.

## [v0.55.5](https://github.com/sunholo-data/ailang-parse/compare/v0.55.4...v0.55.5) — 2026-11-02

### Fixed

- **sunholo/gemini_files 0.2.2 → 0.2.3.** 0.2.2 carried an unused `sunholo/http_helpers`
  dependency, pinned at 0.1.5, which made the package unresolvable next to anything that pins
  http_helpers 0.1.4 (DocParse's billing packages). 0.2.3 drops it. No code change.

## [v0.55.4](https://github.com/sunholo-data/ailang-parse/compare/v0.55.3...v0.55.4) — 2026-11-02

v0.55.3 was tagged but never reached the registry. The publish job compiles with AILANG `dev`,
which after v0.56.1 rejects an effectful lambda passed to the pure `map` (#1958 M2). That
check refused `docs/scripts/pdf_to_powerpoint_templates.ail`. This release has the same
package code as v0.55.3, including gemini_files 0.2.2, and is its first registry release.

### Fixed

- `docs/scripts/pdf_to_powerpoint_templates.ail` reads archive entries with a plain recursion
  instead of an effectful lambda inside `map`. It compiles on AILANG v0.56.1 and on `dev` HEAD.

## [v0.55.3](https://github.com/sunholo-data/ailang-parse/compare/v0.55.2...v0.55.3) — 2026-11-02

### Fixed

- **`--pdf-backend ai` / `pdfBackend: "ai"` works for PDFs over ~375 KB on Vertex AI.**
  Above that size the PDF is uploaded to `GCS_TEMP_BUCKET` and passed to Gemini as a
  `gs://` reference. `sunholo/gemini_files` 0.2.1 stored the PDF's base64 *text* there,
  because GCS ignores `Content-Transfer-Encoding` on a simple upload. Vertex refused it with
  400 "Request contains an invalid argument". On the hosted API every such AI parse failed
  in about 1.3s, for example on public 775 KB, 819 KB and 2.2 MB papers. Bumped to
  gemini_files 0.2.2, which uploads the decoded bytes. Local runs with no
  `GCS_TEMP_BUCKET` were never affected: they send the PDF inline.

## [v0.55.2](https://github.com/sunholo-data/ailang-parse/compare/v0.55.1...v0.55.2) — 2026-11-02

Scanned PDFs fail loudly instead of parsing as blank pages. Callers that
branched on `pdf_backend_failed` for a PDF with no text at all now see
`pdf_text_layer_sparse` for it.

### Fixed

- **A scanned PDF no longer parses as a hollow success.** A PDF whose every
  page is a scan with the same stamp laid over it (78 pages, one ~123-character
  stamp each) parsed with pdftotext to 156 blocks, 92% whitespace and 23
  distinct words, and returned success: the stamp was enough text to get past
  "were any blocks extracted?". The text-layer backends (pdftotext, poppler,
  liteparse) now report what each page holds, and a page counts as textless
  when, after dropping every line that also appears on another page (digits
  normalised, so "Page 3 of 78" repeats), fewer than 12 non-whitespace
  characters are left and an image covers at least half of it (one
  `pdfimages -list`, run only when some page is a candidate). When at most one
  page in ten has text, the document is a scan:
  - default backend: escalates to docling, as a PDF with no text layer did;
    if docling cannot read it either, the parse fails;
  - explicit `--pdf-backend pdftotext|poppler|liteparse` (the hosted API always
    passes one): fails, with no escalation.

  The failure has its own code, `pdf_text_layer_sparse` (a backend that
  breaks is still `pdf_backend_failed`), and a message that starts with
  `pages=N pages_with_text=N distinct_words=N: `, names the remedy
  (`--pdf-backend docling`, local and free, or `--pdf-backend ai` /
  `pdfBackend "ai"`, paid) and never the file path. A PDF with no text at all
  now reports this code too, where it used to be `pdf_backend_failed`. This
  covers `--convert` from a PDF, which reads it through the same path.
- **A stamp drawn as rotated or letter-spaced text no longer hides a scan.**
  pdftotext emits such a stamp as dozens of 1-3 character lines per page, some
  of them digits only ("/0", ":3"). Number-only lines never counted as
  repeated (rows of figures are content), so on the real 78-page scan behind
  this fix they left 32 characters on every page, above the 12-character
  threshold, and the PDF still parsed as a success. A number-only line of at
  most 4 characters whose exact text recurs on at least 40% of pages now counts
  as a stamp fragment. Longer figures, and short ones on few pages, are still
  content; a sweep of 899 local PDFs changed no other verdict.
- A partly scanned PDF still succeeds, with a warning that starts
  `textless_pages=5-6 pages=6: ` and names the pages whose content is missing.
  Slide decks (little text per page, but their own) and repeated form pages
  (identical text, no page images) are not flagged; across 363 local PDFs the
  only documents flagged were scans, image-only decks and figures.
  `benchmarks/check_pdf_text_layer.py` checks all of these on synthetic PDFs
  built by `benchmarks/pdf/text_layer_fixtures.py` (CI).

## [v0.55.1](https://github.com/sunholo-data/ailang-parse/compare/v0.55.0...v0.55.1) — 2026-11-02

v0.55.0 was tagged but never reached the registry: the registry validator's
3m20s budget stopped `ailang check --package .` on all seven attempts. This
release has the same package code as v0.55.0 and is the first registry
release with PDF to PowerPoint and the export fix below it.

### Fixed

- **The package type-checks within the registry validator's budget.** The
  browser mirror of `docparse/` under `docs/ailang/docparse/` (50 of 143
  `.ail` files) is no longer committed. `pages.yml` already generated it on
  every deploy, but the validator type-checked the committed copy along with
  the package. Cold-cache `ailang check --package .` drops from 75.8s to
  57.1s on an M-series Mac. A CI step keeps the mirror out of git (#126).

## [v0.55.0](https://github.com/sunholo-data/ailang-parse/compare/v0.54.0...v0.55.0) — 2026-11-02

### Added

- PDF to PowerPoint: converting a PDF to `pptx` or `odp` makes one slide per
  PDF page. The PDF backends (all but `pdftotext`, whose parse output is
  unchanged) mark page boundaries with empty `page-break` sections (the DOCX
  and EDGAR HTML convention), and the CLI reads a PDF with poppler's slide
  mode when converting to slides.
- Diagram slides: a page that is mostly drawing with short text labels
  (measured from a low-resolution `pdftoppm` render) becomes a picture of the
  page below its title, with its labels in the speaker notes; a drawn table
  stays an editable table.
- `pptx_layout`: slides that would overflow are paginated. Blocks are stacked
  by estimated height and continue onto slides that repeat the title with
  "(cont.)"; lists split by items, tables by rows (header repeated), long text
  at sentences; headings stay with what follows; wide flowed tables are set
  smaller. ODP gets the same on its 3 cm grid. Slides that fit keep their exact
  previous output.
- `benchmarks/pdf/slides_roundtrip.py` and results, and the
  `pdf-to-powerpoint.html` page with example PowerPoint templates built in
  AILANG (`docs/scripts/pdf_to_powerpoint_templates.ail`).

- XLSX: hyperlink targets are kept. Explicit worksheet relationships and
  internal destinations become `TableCell.runs[].href` on the right sheet and
  cell, in native and browser parsing; URL-shaped text and HYPERLINK formulas
  are not inferred as links. Hyperlink metadata is bounded (5000 records,
  100 ranges) with warnings for missing targets. OfficeDocBench composite
  97.70% → 98.08% (`challenge_hyperlinks.xlsx` 66.67% → 100%). (#116)

### Changed

- PPTX/ODP output of content too long for one slide (Markdown, DOCX, busy
  slides) spreads over as many slides as it needs instead of running off the
  bottom.
- With a PPTX `--reference-doc`, slide titles keep their size; only body text
  size is left to the template (before, titles came out at body size).
- poppler: a bullet glyph makes a list item at any size, wrapped list lines
  stay with their item, and symbol-font arrows and bullets map to Unicode.

---

### Fixed

- Package consumers (docparse, the hosted API) can load ailang_parse again:
  `pdf_furniture` (0.54.0) and `pptx_layout` were missing from `[exports]`, so
  importing the orchestrator failed with `LDR001 module not found`; the CLI
  was unaffected. CI now checks that every module an exported module imports
  is exported (`docs/scripts/check-exports.py`).

## [v0.54.0](https://github.com/sunholo-data/ailang-parse/compare/v0.53.0...v0.54.0) — 2026-11-02

### Added

- PDF: `--pdf-backend poppler` recovers document structure from the poppler
  tools the default backend already uses, with no Python packages: headings
  ranked by font size, bulleted and numbered lists, tables from aligned
  columns (wrapped cells folded back, stacked tables kept apart, prose set in
  columns read column by column), paragraphs reflowed, bold and links as
  inline runs, and margin lines that recur across pages tagged as running
  header/footer. Text comes from `pdftotext -bbox-layout`, style from
  `pdftohtml -xml`. Pictures in the body (illustrations, photos, figures) are
  carried as image blocks in their place, sized as they appeared on the page;
  logos in the header/footer band, tiny decorations and full-page backgrounds
  are left out, and a document's images are capped at 6 MB. Opt-in;
  `pdftotext` is unchanged.
- PDF: page furniture leaves the body. A new pure `pdf_furniture` pass moves
  the running header, footer and page numbers into one header and one footer
  section (which DOCX/ODT output writes as real header/footer parts, and which
  a `--reference-doc` replaces with the template's own). It runs on the
  poppler, docling, liteparse and ai backends, and on `--convert` of any PDF
  to a document format; parse output from `pdftotext` is unchanged.
- PDF adapter protocol: list and image blocks, inline runs, and a block's
  page and header/footer region can now cross from the Python adapter.
- `benchmarks/pdf/structure_roundtrip.py`: renders our own DOCX documents to
  PDF and scores each backend's parse against the source (headings, tables,
  lists, header/footer leakage, text).

### Fixed

- PDF (docling): the document is walked item by item instead of through its
  Markdown export, so lists stay lists, page headers/footers are recognised,
  and pictures no longer leave a literal `<!-- image -->` in the output: body
  pictures are carried as images, by the same rules as the poppler backend.
  Heading levels come from heading size when docling reports them all as one
  level. Text is read with docling's pypdfium backend, which does not double
  glyphs a PDF draws twice ("Thee", "Confidrm").
- PDF (liteparse): headings were never detected with liteparse 2.x, which
  renamed `textItems`/`fontSize`; both spellings are read, sizes rank into
  heading levels, and bullet lines become lists.

---

## [v0.53.0](https://github.com/sunholo-data/ailang-parse/compare/v0.52.1...v0.53.0) — 2026-10-26

Also ships v0.52.2, which was versioned but never tagged.

### Added

- HTML: SEC EDGAR filings parse into a document instead of one block or a
  line-per-block stream. A filing fetched from EDGAR's Archives keeps its SGML
  envelope (`<DOCUMENT><TYPE>S-1…<TEXT>`) before `<html>`, which made the whole
  page one text block; the envelope is now skipped. Filings laid out as print
  pages (Workiva and similar: fixed-size page boxes, every line an absolutely
  positioned `<div>` of positioned `<font>` fragments, no `<p>` or `<h1>`) are
  read by the new `html_layout` module: lines regroup into paragraphs by line
  pitch, headings come from font size and weight relative to the body font,
  bullet runs become lists, footnotes stay separate notes, paragraphs split by
  a page break (or by the page's footnotes) rejoin, the running header and
  page number are dropped, and each page leaves an empty `page-break` section
  named by its printed page number. Laid-out tables lose their column-width
  sizing row, blank rows and empty spacer columns (spans narrowed to match,
  with `{merged}` continuations so a spanning header row stays as wide as the
  rows under it), and wrapped cell lines rejoin. On Anthropic's S-1 (14 MB,
  421 pages): 20,554 blocks with no headings → 3,274 blocks with 676 headings,
  129 lists and 421 page markers, in ~7 s (was ~5 s). Ordinary HTML is
  unaffected: a page needs a fixed width and height in points.
  Fixture: `challenge_edgar_layout.html` (invented content).

### Fixed

- PPTX preserves standalone DrawingML space runs in slide text, speaker notes,
  and inline formatting on native and browser paths. Exact source checks catch
  the previous `Everworkervenn` and `Access toFinancefor` output.
- DOCX table cells retain inline formatting, colour and link targets in public
  JSON and generation. Plain paragraphs and blank separators remain alongside
  formatted runs. HTML table rendering, JSON reconstruction/A2UI, and all four
  SDKs preserve the optional cell runs; DOCX and HTML writers now honour run colour.
- OfficeDocBench's source audit now covers selected legacy fields in eight
  cases, including two PPTX cases with jammed words, stale reading order, and
  unused package media incorrectly counted as slide images.

- DOCX relationship-based hyperlinks preserve their targets on inline runs,
  including unformatted and mixed-format labels. Plain-text URL suffixes remain
  available to existing consumers.
- Coalescing adjacent inline runs preserves the link target. It previously
  reset `href` while joining runs for the same link, losing linked text in
  DOCX and other formats that use the shared constructors.
- HTML generation renders inline run targets as escaped clickable anchors,
  preserving the label's formatting during DOCX-to-HTML conversion.
- OfficeDocBench v2 adds source-derived structural scoring, explicit provider
  failures and provenance, and a fresh nine-provider comparison. Selected historical
  annotations are audited against source HTML/XML; warning blocks remain
  diagnostics, images retain reading-order evidence, and formula notation
  accepts an optional leading `=`. Both source audits run in CI.

## v0.52.2 — 2026-10-22 (never tagged; ships in v0.53.0)

### Fixed

- DOCX: every ordered list restarts at 1. All ordered lists shared one
  `<w:num>` instance, and instances of one list definition share a counter, so
  the second list in a document continued from the first (`4. first`,
  `5. second`). Each ordered list in the body now gets its own instance with a
  `startOverride`, with or without `--reference-doc`. (sunholo-data/ailang-packages#153)
- DOCX: nested list items keep their list's style. `numbering.xml` defined
  level 0 only, so a nested item pointed at a level that did not exist and Word
  and LibreOffice rendered nested bullets as `1. 2. 3.`. Both definitions now
  carry all nine levels: bullets `•` `o` `▪`, numbers `1.` `a.` `i.`.
- New CI gate `benchmarks/check_docx_list_numbering.py` reads both back from
  the package XML (and from a LibreOffice render when `soffice` is installed).
- Known limit: a list that starts at another number (`3.`) still starts at 1;
  the list block does not carry its start number yet.
- Browser mirror (`docs/ailang/docparse/`) re-vendored. It had missed v0.52.0's
  picture embedding (`image_embed`, `image_size`) and, after the list fix, no
  longer type-checked against the canonical modules, which the publish
  validator does. CI now fails when the mirror is stale.

## [v0.52.1](https://github.com/sunholo-data/ailang-parse/compare/v0.52.0...v0.52.1) — 2026-10-19

### Fixed

- EML markdown output no longer carries attachment bytes. The `.md` rendering
  printed each attachment's base64 `attachment-data` block as a paragraph, so one
  3.4 MB PNG produced a 3.28 MB line that stalled text readers. The
  `name (mime)` line still marks the attachment; the JSON keeps the bytes for
  `--deep` and downstream extractors. (#95)

## [v0.52.0](https://github.com/sunholo-data/ailang-parse/compare/v0.51.0...v0.52.0) — 2026-10-19

### Fixed — pictures are embedded in every office output, sized from their own pixels

- DOCX, PPTX, XLSX, ODT, ODP and ODS used to write `[Image: alt]` text (or a fixed placeholder box) instead of the picture. Each now embeds an image with bytes as a real media part (`word/media`, `ppt/media`, `xl/media`, `Pictures/`), wired into its relationships, content types or manifest. SVG and images that are only a path or URL keep the placeholder.
- Every embedded picture is sized from its own header (PNG, JPEG, GIF, BMP): its natural size at 96 dpi, scaled down to the column or slot with the aspect ratio kept, and never scaled up. Before this, DOCX drew every picture at 6 × 4 in, so a 4:1 image came out 3:2 and visibly squashed.
- Known limit: PPTX and ODP lay blocks out on a fixed grid, so a picture is capped to its slot, and blocks past the bottom of the slide are not visible. The same overflow already affects text blocks. Flow layout across slides is a separate change.
- Sizing and the embeddable-picture rules live in `docparse/services/image_size.ail` and `image_embed.ail`. Output with no images is byte-identical to the previous release in all six formats.

### Added — Pandoc-style picture size in Markdown

- `![alt](x.png){width=3in}`, `{height=…}`, or both, in `in`, `cm`, `mm`, `pt` or `px`, with whole numbers. The requested size is honoured (and clamped to the column). Percentages and decimals are not converted and fall back to the natural size.
- Before this, an image with an attribute block was not recognised as an image at all: the whole line printed as text and nothing was embedded.
- A local image's `width` and `height` now survive the path-to-bytes step in the orchestrator, where they were dropped before.

## [v0.51.0](https://github.com/sunholo-data/ailang-parse/compare/v0.50.1...v0.51.0) — 2026-10-13

### DOCX/XLSX fidelity: custom heading styles, real lists, breaks, bookmarks, run colour, formulas — and warnings when the output approximates the source

A 14-file head-to-head against the raw OOXML (2026-10-07) found 6 files that
silently lost structure and 0 that said so. Every defect below is fixed, and
each has a fixture-level check (inline tests over the raw XML shape; the
office-suite goldens were regenerated through the orchestrator's own recipe).

**P1 — custom heading styles resolve to headings.** `ChapterTitle` /
`SectionHeader` / `Subsection`, defined with `basedOn` Heading1/2/3, came back
as text blocks with their style name, so every outline missed them.
`docx_parser` now resolves the `styles.xml` `basedOn` chain (with a cycle
guard that bottoms out at 0 instead of hanging) to the nearest built-in
heading name or `w:outlineLvl`, honouring a paragraph's own `w:pPr/
w:outlineLvl` and the style's own `w:outlineLvl` (0-based; 9 = body text, so
Word's `TOCHeading` stays body text). The original style name stays readable
in the source; the block is a heading at the resolved level.

**P2 — lists are lists.** Each `ListBullet`/`ListBullet2`/`ListBullet3`
paragraph used to come back as a separate ONE-ITEM list block with no depth.
Consecutive list paragraphs now merge into ONE `ListBlock`: items
concatenated, per-item nesting level in `itemLevels` (from `w:ilvl`, or —
when a paragraph carries no explicit level — the style's numbering level,
which is how python-docx's `List Bullet 2/3` nest), ordered-vs-bullet kept
per run of same-kind items. An all-level-0 list stays FLAT (no `itemLevels`
in the JSON), and `itemRuns` is dropped when nothing is formatted, so an
ordinary bulleted paragraph serialises as one list, not as before. The merge
runs in both parse paths (plain and comment-anchored), keeping comment anchor
block indices honest.

**P3 — breaks are structure, not blank lines.** A paragraph holding only a
`w:br w:type="page"` used to emit an EMPTY text block, indistinguishable from
a blank line, and a mid-document `w:pPr/w:sectPr` was invisible (only the
final body-level `sectPr` was emitted). Explicit break markers now exist:
`{kind: "page-break"}`, `{kind: "column-break"}` for `w:br` page/column
breaks, and `{kind: "section-break"}` for mid-document `sectPr` — replacing
the empty text block when the paragraph holds nothing else, following the
text when it doesn't. `w:lastRenderedPageBreak` is deliberately NOT emitted:
it marks where Word last *rendered* a page boundary, not where the document
declares one, and including it would move output on every re-save. A page/
column `w:br` no longer also contributes a `\n` to the paragraph text.

**P4 — the parse says what it approximated.** The `[Block]`-returning DOCX
parsers cannot carry a warnings list, so approximations are emitted as
warning-styled blocks at the end of the body — the convention the image cap
and the XLSX truncation warning already use. Emitted when (and only when)
they apply: a referenced paragraph style that `styles.xml` does not define
and that is not a built-in heading (rendered as plain text); field results
returned as the values last cached in the document (`w:fldSimple` /
`w:instrText` — FILENAME showed the original file's name, not the truth);
a `w:footnoteReference` with NO `word/footnotes.xml` part at all; and
`commentRangeStart` with no matching `End` (the comment degrades to
unanchored, which is correct, but it is a degradation). A clean document
emits no warning blocks, so existing output is byte-identical.

**P5 — run colour.** `InlineRun` gains `color` ("#rrggbb" lowercase or "",
same convention as `TableCell.fill/color`), read from `w:color` — the
PASSED/FAILED/WARNING runs in `challenge_formatting.docx` carry it now. The
field joins `coalesceRuns`' identity (like `href` before it: omit it there
and it vanishes before any generator sees it) and is emitted in the JSON only
when set.

**P6 — bookmarks.** `w:bookmarkStart` was dropped entirely, so every
internal link's target resolved to nothing. Each named bookmark is now an
anchor section (`{kind: "bookmark", name: …}`) in document order.

**P1b — XLSX formulas.** Formula cells (`<c><f>expr</f><v>…</v></c>`) came
back as EMPTY cells — no formula, no value. `TableCell` gains `formula`
("`=B2-C2"` form; shared formulas left blank rather than duplicated):
`text` carries the CACHED value the workbook last computed, and when the
workbook stores no cached value (hand-built files write `<v></v>`) the
formula stands alone and the parse warns —
`Sheet "Revenue": 5 formula cell(s) have no cached value; the formulas are
kept but their results are not computed`. A formula cell is never dropped as
a blank cell.

**P2b — footnote text.** `word/footnotes.xml` wraps each note in
`w:footnote`, which is not a body node — so `parseDocxFootnotes` parsed every
note to ZERO blocks and the note text was silently dropped (poi_footnotes.docx
returned the reference and nothing else). The wrappers are now unwrapped
(headers/footers, whose children ARE body nodes, pass through untouched), the
separator/continuation furniture notes are skipped, and endnotes get the same
treatment. The public `sample_docx_footnotes` / `challenge_footnotes.docx`
fixture still lacks a `footnotes.xml` part entirely — the parser now warns
about exactly that, and the fixture needs rebuilding through the normal
fixture scripts (no ZIP writer is available in the deterministic parser, so
the rebuild belongs to the fixture tooling).

**Already right, and now pinned by tests:** comments (author/date/anchor,
table-spanning ranges), orphaned comments, OMML equations, hyperlinks, tables,
Title/Subtitle → H1/H2, tracked changes.

- New inline tests: `docxStyleLevelsView` (basedOn chains, own-outlineLvl
  precedence, the 9=body-text rule, cycle guard), block-shape views for
  custom headings, direct `outlineLvl`, page/column/section breaks,
  bookmark anchors, flat and nested list merging, footnote/endnote
  unwrapping, and every warning message (plus the clean-document no-warning
  case); `xlsxFormulaCellView` (empty cached value, cached value, literal).
- Goldens regenerated through the orchestrator recipe for all 33 affected
  DOCX, 16 XLSX and the stress XLSX; the remaining 60+ goldens are
  byte-identical, which is the determinism check.
- `InlineRun.color` and `TableCell.formula` are additive record fields, empty
  by default and omitted from the JSON when empty, exposed through the
  existing constructors (`plainRun`, `simpleCell`/`mkTable`) — consumers that
  construct records directly must add `color: ""` / `formula: ""` (the type
  error points at the literal).

## [v0.50.1](https://github.com/sunholo-data/ailang-parse/compare/v0.50.0...v0.50.1) — 2026-10-13

### Fixed — a Google Docs comment on a table row was quoted against the next row

- Google Docs wraps `w:commentRangeStart` in a run-level content control (`<w:sdt>` tagged `goog_rdk_N`) and puts `w:commentRangeEnd` and the `w:commentReference` at the start of the **next** row's first cell. The anchor walk only recognised a range start as a direct paragraph child, so the range never opened. The orphaned end was ignored, and the reference became a point anchor quoting the paragraph it sits in: a comment on row 3 printed as `> 4`. Nothing flagged it, and the comment looked confidently anchored. Reported from returned client worksheets, where one misreading reached a synthesis before an audit caught it.
- `docxScanChild` now scans through a run-level `w:sdt` into its `w:sdtContent`, so start and end markers wrapped this way open and close ranges like Word's. The Google layout now quotes row 3 (`Charlie / 30`) as a `range` anchor, the same as the Word-built file.
- An empty range still leaves its comment unanchored. It does not borrow the paragraph it opened in, or the one before, which would be a guess presented as an anchor (§17.13.1 rule since v0.23.0).
- Three inline tests (`docxXmlAnchorSummary`: Google layout, Word layout, both markers sdt-wrapped). The first and third fail without the fix. New gap fixture `challenge_comment_google_sdt.docx` with golden and `check_docx_comment_google_sdt`.

## [v0.50.0](https://github.com/sunholo-data/ailang-parse/compare/v0.49.0...v0.50.0) — 2026-10-06

### Fixed — EML image attachments were dropped, bytes and all

- An `image/*` MIME part produced a `[attachment: name, mime]` placeholder and its base64 was discarded, so a mailed photo or poster could not be recovered from the parse. `eparse attachments --extract` wrote nothing for a message whose index row listed the image (reported from a real 4.6 MB iPhone Mail message; Python's stdlib `email` decodes the same part to a valid PNG, so the bytes were there).
- Images join PDF and the OOXML formats in `emlIsResolvableMime`, so the part is now emitted as an `attachment` section with `attachment-meta`, `attachment-data` (base64) and `attachment-ext`. That is the shape consumers already read for a PDF, so nothing downstream needed changing.
- Attachment detection no longer keys on `Content-Disposition: attachment` alone. iPhone Mail sends a photo as `Content-Disposition: inline; filename=…`, and HTML mail embeds images as a bare `image/png` part with a `Content-ID` and no disposition header at all; neither reached the attachment branch. A part is now an attachment if its disposition says so, or it carries a filename, or its type is one whose bytes we keep. The disposition test stays first, so nothing that already took that branch stops taking it.
- An image with no filename is named from its `Content-ID` — the name the HTML body itself uses (`cid:…`) — with path separators stripped, since the value becomes a filename in a temp directory and in a caller's `--extract` target.
- `--deep` no longer destroys what it cannot parse: resolution replaces the attachment section with the parsed result, which drops the data block, so an image became `[unsupported attachment format: png]`. The pass now skips extensions it has no parser for and leaves their bytes alone.
- Six inline tests, the module's first (`docparse/services/eml_parser.ail` joins the `--test` list). The defect was invisible to a golden diff: exit 0, a well-formed JSON, and a perfectly valid placeholder where the bytes should have been.

## [v0.49.0](https://github.com/sunholo-data/ailang-parse/compare/v0.48.0...v0.49.0) — 2026-10-02

### Fixed — DOCX text after a line break or tab inside a run was silently dropped

- Only the first `<w:t>` of each run was read, so everything after a `<w:br>`, `<w:cr>` or `<w:tab>` in the same run vanished (exit 0, no warning). Google Docs exports lay out soft line breaks (Shift+Enter) this way, so Q/A paragraphs lost their answers, and addresses and signature blocks lost every line after the first.
- `extractRunText` and `extractRunChangeText` now walk the run's children in order: `w:t`/`w:delText` → text, `w:br`/`w:cr` → `\n`, `w:tab` → `\t`, `w:noBreakHyphen` → `-`, `w:softHyphen` → nothing. Tracked insertions and deletions keep their full text too.
- Comment text now goes through the paragraph extractor, so breaks inside comments survive.
- Side effect: a run holding a drawing no longer pulls the first line of a nested textbox into the surrounding paragraph (the old recursive lookup did). The textbox still appears as its own block.
- Inline tests assert the exact block text. Block count is the same before and after the fix, so a count-only gate could not catch this (#86).

### Added — MCP tools accept the API key from a request header

- `mcpParse`, `mcpConvert` and `mcpAccount` resolve the key as: explicit `apiKey` argument, then `Authorization: Bearer <key>`, then `X-API-Key`. An agent connected through an MCP registry that injects the key as a header never holds it in model context.
- `apiKey` (plus `requestId` on `mcpParse` and `action` on `mcpAccount`) is now `@optional`: absent from the tool's `required` list, so a header-only call is not rejected as a missing parameter. Headers arrive through serve-api's `_headers` binding, which is not advertised in the schema and cannot be set from the arguments.
- New `docparse/services/mcp/request` (`resolveApiKey`, `headerApiKey`, `bearerKey`), `@noexpose`.
- Requires AILANG >= 0.50.0 (serve-api `_headers` on MCP + `@optional`, ailang `31be3668b`).

## [v0.48.0](https://github.com/sunholo-data/ailang-parse/compare/v0.47.0...v0.48.0) — 2026-09-29

### The office suite gates on structure, and can now fail CI

v0.47.0's XLSX column shift, sheet/data mislabel and PPTX slide-order bugs all
scored 100% on the office suite. It gated tables on table count and merge
count only (`cell_text_jaccard` was computed and never scored),
`normalize.py` threw section names away, and text was compared as a set of
words. The suite also always exited 0, and `run_benchmarks.py` dropped the
exit code, so CI's "must be 100%" step could not have failed anyway.

New `benchmarks/metrics/structure.py` compares each output to its golden by
position. Three checks are gated:

- **`sections`**: the outline of every section and comment, in order: kind,
  name, and the first text inside, so unnamed slides are distinguishable. It
  covers sheet names and order, slide order, and which slide or sheet each
  notes or comment entry follows.
- **`table_grids`**: every table cell at its (row, col). The header row is
  row 1, so a sheet read from A1 reports its own coordinates.
- **`block_sequence`**: recursive block types, heading levels and list kind.

A failure says what moved. Run against the pre-fix parser (bc7f098):

```
sheet 'Tab 05': holds the data expected under sheet 'Leads' (same header row), which differs from it:
sheet 'Tab 05' (data of sheet 'Leads') row 2 col 3 (C2): expected 'ExampleCo' got 'example-co.example'
sheet 'Sheet1': holds the data expected under sheet 'Sheet2'
slide 1: expected slide "Kickoff" got slide "Timeline"
notes 'Slide 1': missing (expected after slide "Kickoff")
```

Those pre-fix outputs are kept in `benchmarks/office/regressions/v0_47_0_prefix/`.
`benchmarks/check_structure_gate.py` runs in CI and asserts that all four
still fail with these messages, so the gate cannot quietly stop seeing
structure. `eval_office.py` exits 1 below 100%, prints each failing check's
diffs under `## Failures`, and deletes last run's outputs before parsing, so
a file that fails to parse is no longer scored on stale JSON. A new
`--actual-dir DIR` flag scores existing outputs without parsing.

Machine-local values are gone from the comparison. `document.filename` is
ignored. An extracted image's temp path in `src` becomes
`<local-image-file>` on both sides, and its `dataLength` (the path's length)
is dropped. This matches any absolute POSIX, Windows or UNC path or `file:`
URI, so it keeps working when G9 renames the files. Inline base64 and
relative HTML srcs are kept. `generate_golden.sh FILE...` now regenerates
only the named files, writes image paths as the placeholder, and keeps each
golden's existing filename.

Three stale goldens were regenerated. The new gate failed on exactly these
three, and on nothing else in the 111-file suite:

- `ailang_architecture.md` predated f68307e (lazy list continuation). It had
  the four-item "Design Principles" list split into 1-item lists and stray
  paragraphs. It now has one ordered list of four items, which matches the
  source.
- `image_vml.docx` and `pandoc_inline_images.docx` predated 38b0974, which
  moved images to temp files. They held inline base64 lengths, and one
  `pandoc_inline_images` image had a base64 `src` while the other had none.
  All their non-image blocks are unchanged.

### Extracted images no longer overwrite each other across documents

DOCX and PPTX images are written to `/tmp/docparse-images/` and the image
block's `src` is that path. The file was named `docparse-img-<N>`, with `N`
restarting at 0 for every document. Two documents in one batch, or two
concurrent parses under `serve-api`, wrote the same file, and the earlier
document's `src` then named the later document's image. Checked on v0.47.0:
a batch of two DOCX with one `.jpeg` each gave both documents
`src: /tmp/docparse-images/docparse-img-0.jpeg`, holding the second
document's bytes.

The file is now named by the SHA-256 of its decoded bytes:
`docparse-img-<sha256><ext>`. Different images cannot share a name. The same
image gets the same path on every run and every machine, so no golden needs a
path normaliser. `shasum -a 256` of the file matches its name. Each file is
written to a `.part` beside it and renamed into place, so a reader never sees
a half-written image while another parse writes the same bytes.

Temp growth changes shape. Before, files were overwritten, so the directory
held at most the largest document's images. Now it holds one file per
distinct image ever extracted, until something clears it. The parser still
never deletes these files, because the path is its output. A long-running
host (the hosted API's `/tmp` is in-memory on Cloud Run) should remove a
request's image files once the response is built.

New `benchmarks/check_image_temp_paths.py` (in CI) parses three DOCX in one
batch, two of them differing only in their `.jpeg` bytes. It asserts that
each `src` file's sha256 is one of that document's own media entries, that
different images never share a path, and that a re-parse gives the same
`src`. It fails on v0.47.0.

### Workbench matches the server on XLSX sheets and PPTX speaker notes; boots in a fifth of the type-checking

v0.47.0 fixed XLSX sheet order and names, and PPTX speaker notes, on the
server. The browser workbench reads the ZIP in JavaScript and never ran that
code (design doc v0.47.0, G2b and G2):

- **XLSX sheets** were sorted as strings (`sheet10` before `sheet2`) and named
  `Sheet1..N`. They now come from `xl/workbook.xml` through its rels in tab
  order, with their real names, via the server's own
  `xlsxResolveWorkbookSheets` (now exported) behind a new `orderXlsxSheets`
  binding. The spreadsheet preview's tabs use the same order and names. The
  v0.47.0 blank-cell column fix already reached the browser, because
  `parseSheetXml` shares the row fold. The new test now asserts it.
- **PPTX speaker notes** were never read. Each slide's notes now follow it as
  `{kind:"notes", name:"Slide N"}`, exactly as on the server. The notes part is
  resolved through the slide's own rels, never from its number. The pure halves
  of `pptxSlideNotes` are now exported (`pptxNotesPart`, `pptxNotesSection`)
  and are shared by the server and the new `pptxNotesPartFor` and
  `parsePptxNotes` bindings.

`wasm-smoke.spec.ts` checks both against the expectations the server checks
use. `check_xlsx_positions.py` and `create_pptx_order_fixture.py` gained an
`--expect-json` flag for this. The new tests fail on v0.47.0 with
`Sheet1, Sheet2, …` and with no `notes` sections.

WASM type-check headroom (design doc G6, repo side):

- **`docx_generator` is split** into `docx_runs` (run and paragraph XML),
  `docx_table` (tables and lists), `docx_package` (every OPC part except
  document.xml) and `docx_generator` (plan, indexed walk, archive). The
  module went from 151,174 type-checker steps to 77,504, and no piece is over
  the 100k ceiling, so its 155k exemption is gone from `module-budget.spec.ts`.
  Generated DOCX is byte-identical on the ten files compared.
- **Early warning at 85k steps.** `module-budget.spec.ts` prints a `WARNING`
  line, and a GitHub annotation in CI, for any module past 85k. `wasm-demo.js`
  logs a console warning at the same point. `html_parser` (91k) and
  `eml_parser` (87k) are past it today.
- **Per-format lazy loading.** The browser used to type-check all 28 parser
  modules at boot: 752k steps, about 20s on an M-series laptop. It now boots
  9 modules (213k steps, about 4.4s). Each format's parsers load the first time
  a file of that format is parsed. The bindings moved out of
  `docparse_browser` into one `browser_<format>` bridge per format.
  `LAZY_MODULES` in `wasm-demo.js` lists them in dependency order, and
  `engine.call` routes each binding to its bridge. `check-wasm-bindings.py`
  now checks that every lazy module's imports are loaded before it, for every
  format that loads it. The first DOCX, for example, waits about 3s for its
  parsers.

### PPTX → PPTX keeps speaker notes; field text (slide numbers, dates) is read

Since v0.47.0 the parser attaches each slide's speaker notes as
`SectionBlock{kind:"notes", name:"Slide N"}` right after the slide. Converting
a deck back to PPTX still dropped all of them: `pptxSplitBySlides` kept only
slide sections, and the generator wrote no notes parts. On
`pptx_slide_order_notes.pptx`, parse → `--convert` → parse returned 0 of 12
notes (design doc G1).

- The generator now writes `ppt/notesSlides/notesSlideN.xml` for each slide
  that has notes. N is the slide's own number. Each part gets rels in both
  directions and a content-type override. A notes master
  (`notesMaster1.xml` + its own theme) is listed in `<p:notesMasterIdLst>`.
  A notes section attaches to the slide before it. A notes section with no
  slide before it is dropped and counted in the result line.
- `--reference-doc` reuses the template's notes master when it has one.
  Otherwise ours is added, with its theme on a theme part name the template
  does not use. Either way the notes-master id list and relationship are
  rewritten, because python-pptx decks relate a notes master without listing
  it.
- Decks with no notes are byte-identical to before, on both paths.
- Fixed in `pptxTplDropElems`: `"<Relationship"` also matched the root
  `<Relationships>` tag. When the root's first child was a dropped
  relationship, the root's open tag was cut with it. This was the failing
  `pptxTplDropSlideRels_test_2` inline test on main.

`a:fld` runs (slide number, date/time, custom fields) now contribute their
cached `<a:t>`, the value the reader last saw, in slide text, tables and
notes. "Slide `<fld>`10`</fld>` of 13" used to parse as "Slide  of 13" (G4).
Page-furniture placeholders (`sldNum`/`dt`/`ftr`) in notes stay excluded.

Tests:
- `benchmarks/check_pptx_notes_roundtrip.py` (new, in CI). Covers plain and
  three reference decks: no notes master, a related and listed one, and one
  that is related only. Each case requires the identical `(kind, name, text)`
  section list after the round trip, each note directly after its own slide,
  and the notes wiring resolved in the package. On main every case fails
  with `0 != 12`.
- `verify_generated.py` has a new `L7 PptxNotes` stage. It checks that
  python-pptx and LibreOffice (via ODP export) read each generated note on
  the right slide. Keynote was checked by hand and shows all 12 notes on the
  right slides for the plain and both reference-deck outputs.
- `create_pptx_order_fixture.py`: the fixture now has a `slidenum` field in
  one slide body and a `datetime1` field in one notes body. `--verify`
  asserts the exact strings, which fails on main.
- New inline tests: `pptxParaText` and `pptxExtractNoteText` (fields),
  `pptxNotesPara`, `pptxTplFirstNotesMaster` and `pptxTplFreeThemePart`.

### XLSX: comments follow their own sheet, and rows keep their sheet positions

Two gaps left open by the v0.47.0 XLSX fixes (design doc
`v0_47_0_partner_report_followups.md`, G3 and G7).

**Comments were matched to sheets by position.** The Nth comment part went
to the Nth sheet. Excel numbers comment parts by creation order, and only for
sheets that have comments, so whenever a sheet without comments came first,
comments landed on the wrong sheet and were anchored to the wrong cell's text.
Each sheet's comment parts are now read from its own rels
(`xl/worksheets/_rels/sheetN.xml.rels`, Type ending `/comments` or
`/threadedComment`, relative or absolute targets). Threaded-comment authors
come from the person part that `workbook.xml.rels` names. A workbook with no
sheet rels at all, like the hand-built `challenge_threaded_comments.xlsx`,
still works when it has a single sheet. A comment part that no sheet claims is
no longer dropped or guessed onto a sheet. It is emitted unanchored after the
last sheet, and a warning names the part.

**Rows after an empty row moved up.** Excel writes no `<row>` for an empty
row, and rows were appended in the order they were met, so
`pandoc_basic.xlsx`'s row 6 came back as row 4. Rows are now placed by their
`r=`. An interior gap of up to 100 rows is filled with that many blank rows.
A longer gap collapses to one blank separator row with a warning
(`Sheet Gaps: rows 7-399 are empty; collapsed to one blank row.`), so a sheet
never grows by thousands of blank rows. Filled rows count toward the
5,000-row cap. Leading empty rows are not filled, so the header row does not
change, and trailing ones never appear. A blank row inside a vertical merge
keeps its covered-cell markers. Timings are unchanged within noise:
`poi_many_merges.xlsx` 5.43s → 5.47s (median of 6), and a dense
5,000×20 sheet 6.44s → 6.49s.

Tests: `challenge_comments_multisheet.xlsx` (new) and a `Gaps` sheet in
`challenge_sparse_rows.xlsx`, with exact assertions in
`benchmarks/check_xlsx_positions.py`. The same script also checks the
unlinked-part case on a copy of the fixture with its sheet rels removed. Five
goldens gain blank rows where the sheet has them: `pandoc_basic`,
`challenge_formula_cached`, `challenge_formulas`, `challenge_merged_cells`
and `challenge_sparse_rows`.

## [v0.47.0](https://github.com/sunholo-data/ailang-parse/compare/v0.46.0...v0.47.0) — 2026-09-29

### Workbench DOCX parsing works again, and RTF works on the workbench at all

A partner dropped `comments.docx` and `track_changes_move.docx` on the public
workbench and both failed:

```
Module docparse/services/markdown_parser failed: type error in mdProcessLine:
WASM type-checker budget exceeded (8s, 68608 type-checker steps)
```

It was not a DOCX bug. The browser engine type-checks every module in the
bundle at boot, and **the limit is wall-clock, per module**. The markdown
round trip for comments and track changes (4656c78) had grown `markdown_parser`
from 79k to 105k type-checker steps, which is 2.6s on an M4 Max. The partner's
machine was roughly 4x slower, the 8s ran out 68,608 steps in, and the engine
never finished booting. Every parse attempt failed, whatever the format. The
error names the module that was loading when the clock ran out, not the file
that was dropped. Formats that "worked" were parsed after a retry happened to
boot in time.

The hotspot was `mdProcessLine` itself: 46k of the module's 56k steps (after the
split below). Every branch of its 20-way if/else chain did
`let s = flush…(state) in { s | … }` inline, and the checker re-solved the
12-field state record in each one. Moving each branch into a typed helper
(`mdListItemState`, `mdTableLine`, `mdQuoteLine`, …) cut it to 21k. Separately,
three disjoint concerns moved into their own modules, all loaded before
`markdown_parser`:

- `markdown_inline`: inline runs and the block constructors
- `markdown_table`: GFM rows, alignment, and colspan/merged markers
- `markdown_quote`: comment and track-change blockquote readback

Measured on the pinned v0.43.1 runtime (steps are identical on every machine):

- `markdown_parser` 105,374 steps / 2592ms → 21,185 / ~900ms
- largest markdown module is now `markdown_inline` at 31,483 steps
- output is unchanged: office suite 100% across 109 files, round trip 0
  failures across 106

**RTF.** On the workbench, `sample_rtf.rtf` failed on every machine with
`Parse failed: no result from engine.call`. `DocParseEngine.parseFile` listed
`.rtf` as a text format but had no dispatch branch for it, so `r` stayed
undefined. The homepage demo had its own path and always worked. The branch is
now there.

**Budget.** `wasm-demo.js` raises the per-module limit from 8s to 30s. Even
after this fix, `docx_parser`, `xlsx_parser` and `tex_parser` take ~2s each on
an M4 Max. Most of that is not type-checker steps, so splitting cannot remove
it. On the partner's machine they sit at roughly 8s, so an 8s limit left no
margin for them either. The limit stays in place as a guard against a module
that hangs the checker. Any module slower than 8s now logs a console warning
with its step count.

**The gate.** `tests/browser/module-budget.spec.ts` used to print timings and
assert nothing. It now fails when any module in the bundle exceeds **100,000
type-checker steps**; `markdown_parser` at 105k would have been caught. The gate
reads the counts the page records during its real boot
(`docparseWasm.loadStats()`), covers the on-demand generator modules too, and
checks that every module was measured. `docx_generator` (151k, lab page only)
is capped at its current cost. A new smoke test drives the workbench's own
`DocParseEngine.parseFile` with the three partner files and a markdown document
that uses all four markdown modules. Without the RTF branch it fails with the
partner's exact message. `BROWSER_TEST_PORT` overrides the test server port:
8765 is also the local `ailang coordinator` port, and `reuseExistingServer`
silently ran the suite against it.

### PPTX: slides in presentation order, speaker notes attached to their slide

- **Fixed: slide order.** Slide parts were never ordered — `findSlideEntries`
  filtered the ZIP listing as it came — so a real 21-slide deck parsed as
  1, 10, 11, …, 19, 2, 20, 21, 3, …, 9. Order now comes from
  `ppt/presentation.xml`'s `<p:sldIdLst>`, resolved through
  `ppt/_rels/presentation.xml.rels`. That is the order PowerPoint shows: file
  names keep their numbers when slides are dragged around. When those parts are
  missing or unparsable the fallback is a numeric sort on the file name, never
  a lexicographic one. The 500-slide cap is unchanged.
- **Fixed: speaker notes are attached to their slide.** Notes used to be read
  by listing `ppt/notesSlides/` and appended after every slide with no link
  back. Each slide's notes are now resolved through that slide's own
  relationships (`…/notesSlide`), the same way comments already were (never
  by matching `notesSlideN` to `slideN`), and emitted directly after the slide
  as `{"kind": "notes", "name": "Slide N"}`. Markdown labels them
  `*Speaker notes (Slide N):*` (they previously read as more slide text), and
  HTML gives them `class="section-notes"`.
- **Fixed: notes dropped entirely** when the notes text was not in the first
  body placeholder: text inside a group shape, or in a plain text box with no
  body placeholder, was skipped. Every body placeholder is now read, groups
  included, falling back to non-placeholder text shapes. Slide-number, header,
  footer and date placeholders are still excluded.
- **Changed: empty slides keep their section.** A slide with no extractable
  content used to be dropped, which shifted every later slide down one place
  and put the section count out of step with the `Slide N` anchors on notes
  and comments. It now yields an empty `{"kind": "slide", "blocks": []}`.
- **Browser (WASM):** the demo sorted slide file names as strings too. It now
  orders them through a new `orderPptxSlides` binding, which calls the same
  `pptxOrderSlideEntries` as the CLI, and the Playwright smoke test checks
  this. The browser path still extracts no speaker notes.
- New fixture `data/test_files/pptx_slide_order_notes.pptx`, built by
  `benchmarks/create_pptx_order_fixture.py` (`--verify` checks the parser
  against expectations computed from the build script, not from parser
  output). It has 13 slides stored shuffled, a presentation order different
  from the file numbering, `notesSlideN` never matching its slide, one slide
  with no notes, one empty slide that has notes, and notes in a text box and
  in a group.
- Goldens regenerated, each a correct fix: `poi_comment.pptx` and
  `python_pptx_table.pptx` (were in ZIP order, now presentation order;
  poi_comment's comment anchors now name the right slide),
  `challenge_speaker_notes.pptx` and `poi_sampleshow.pptx` (notes follow their
  slide, named), and `python_pptx_slides.pptx` (three empty slides, previously
  no blocks at all).
- `bin/docparse --test` now runs `pptx_parser.ail`'s inline tests, and passes
  `--allow-skips`, because a property derived from an `ensures` over an
  `XmlNode` has no generator and is reported as skipped rather than failed.

### XLSX: blank cells no longer shift values into the wrong column; sheets keep their names and order

Reported by a partner testing a real two-sheet workbook: on one sheet, 28 of
115 rows came back with values moved left. His example row,

```
Jordan | · | ExampleCo | example-co.example | Sam Placeholder | CEO | · | Intro call, 3 July 2026 | · | · | ·
```

parsed as six values in the first six columns.

- **Column positions.** Excel writes no `<c>` element for a blank cell. The
  row walk that reads each cell's `r="B3"` ref and fills the gaps only ran
  when the sheet declared a merge region; every other sheet (most of them)
  was read positionally, so every value after a blank moved left. Rows are
  now always placed by ref, and rows ending in blanks are padded to the
  sheet's width so every row has a cell in every column. Columns past `ZZ`
  are read correctly now; they previously all collapsed to column A.
- **Sheet names and order.** Sheet parts were taken in zip-listing order and
  paired with `workbook.xml`'s names by position. The two orders are
  unrelated: a zip listed alphabetically puts `sheet10` before `sheet2`, and
  part numbers stop following the tabs once a sheet has been moved or
  deleted. The result was a sheet's name attached to another sheet's data.
  The `poi_two_sheets.xlsx` golden had that baked in ("Sheet1" holding
  `Sheet2A1`); it has been corrected. Sheets are now resolved as the format
  defines them, through `<sheet r:id>` and `xl/_rels/workbook.xml.rels`, in
  tab order.
- **Why the suite passed.** The office benchmark scores tables by
  bag-of-words Jaccard, which cannot see either bug. The new
  `benchmarks/check_xlsx_positions.py` asserts exact cell positions and sheet
  order on `challenge_sparse_rows.xlsx` (11 sheets, lexicographic zip order,
  tab order unlike the part numbers, the reported row shape), and runs in CI.
- **Performance.** The merge-aware walk used to scan every merge region for
  every cell. It now narrows to the regions touching the row first:
  `stress/poi_many_merges.xlsx` went from 25s to 5.5s. Reading refs on every
  sheet costs a dense merge-free 5k-row sheet about 3.6s → 6s, kept down by
  a constant-time column read for one- and two-letter columns.

Goldens changed: `challenge_formula_cached`, `challenge_merged_cells`,
`pandoc_basic` and `unstructured_test` (rows padded to sheet width) and
`poi_two_sheets` (sheet/data pairing corrected).

Known, not fixed here: legacy and threaded comment parts are still matched to
sheets by position rather than through each sheet's rels.

### Docs: correct API examples, pricing figures, and stale AI-required claims

- **curl/Python examples** in `integrations.html`, `docs/lab/samples/guide.html`,
  `superdoc.html`, and `workbench.html` used the wrong upload field and no API
  key. `/api/v1/parse` takes the file as `filepath` (not `file`) and the key as
  the `apiKey` form field (not an `Authorization: Bearer` or `X-API-Key`
  header, which that endpoint doesn't read) — verified against
  `parseFileSecure` in `sunholo-data/docparse`'s `api_server.ail`.
- **Free tier daily rate limit**: the JSON-LD on `index.html` and
  `pricing.html` said 500; the live value (`pricing.ail`'s
  `daily_rate_limit`) is 50, matching the page's own visible copy.
- **Output format counts**: "9 output formats" conflated the 4 parse output
  formats (structured JSON blocks, Markdown, HTML, A2UI) with the 9 document
  conversion targets (HTML, Markdown, Quarto, DOCX, PPTX, XLSX, ODT, ODP,
  ODS). Fixed on `index.html` and `terms.html`.
- **CVR number**: added `44324687` (Holosun ApS) to `privacy.html` and
  `terms.html`, matching `docs/templates/proposal.md`.
- **Scanned PDFs no longer require AI as of v0.45.0** (the default path
  escalates `pdftotext` → local `docling`, and AI is opt-in only via
  `--pdf-backend ai`, never automatic). Updated the pages that still said
  scanned PDFs "need AI" or "require the AI backend": `selfhost.html`,
  `pdf-parsing.html`, and `index.html`.

---

## [v0.46.0](https://github.com/sunholo-data/ailang-parse/compare/v0.45.0...v0.46.0) — 2026-09-25

### docx → md → docx keeps comments and track changes

- **Fixed:** converting a reviewed `.docx` to Markdown and back silently
  turned every comment and track change into plain quoted text — no warning,
  exit 0. The Markdown writer renders them as blockquotes
  (`> **Comment (Author, date):** text`, `> [insert by Author on date] text`)
  but the Markdown parser had no rule to read that syntax back. It now
  restores the `CommentBlock` (author, date, text, anchor) and `ChangeBlock`
  (insert / delete / move-to / move-from, author, date, text). Other
  blockquotes are unchanged.
- **Fixed:** a comment anchor, comment or change text spanning several lines
  broke out of its blockquote in Markdown output (continuation lines lost
  their `> `), which misrendered and left the comment unanchored on the way
  back. Every continuation line now keeps its quote marker.
- Not representable in Markdown, so still lost on that route: comment
  threading (reply-to) and comment ids.
- `benchmarks/roundtrip_check.py` now asserts comments and track changes
  survive the Markdown round trip (11 test files failed it before this fix).

### The `[bin]` shim honours the eparse batch contract: N files + `--output-dir`

`docparse/main` now parses `--output-dir DIR` and accepts N positional input
files itself. Previously the batch contract — `docparse f1 f2 ... fN
--output-dir DIR`, which `eparse` calls once per raw leaf directory — lived
only in the bash wrapper (`bin/docparse`), which translated `--output-dir`
into `DOCPARSE_OUTPUT_DIR` and fanned the file list out through
`ailang run --batch`. The `[bin]` shim installed by `ailang install` reaches
`docparse/main` directly with the raw arguments, so through the shim the
second and later files were silently ignored, `--output-dir` was treated as
an input path (or, when it appeared first, as *the* input path), and outputs
landed in the caller's cwd — eparse batches then reported every post-cutover
message as unparsed while exiting 0.

Behaviour through the shim now:

- `docparse a.eml b.eml --output-dir /tmp/parsed/` parses both files and
  writes each file's `.json`/`.md` into `/tmp/parsed/` as soon as that file
  finishes (precedence unchanged: `--output-dir` flag, then
  `DOCPARSE_OUTPUT_DIR`, then cwd).
- Flags (`describe`, `summarize`, `--deep`, `--threaded`,
  `--no-attachment-data`, `--convert`, `--reference-doc`, ...) are separated
  from input paths, so none of them leak into the file list.
- A file that fails to parse or is missing no longer aborts the batch:
  `parseFiles` continues with the remaining files and `main` still exits 1,
  with a `Batch complete: N/M parsed` summary line (multi-file runs only —
  single-file output is unchanged).
- `--convert` with more than one input is refused (exit 2) instead of every
  file overwriting the same target, matching `bin/docparse`.
- Both `[bin]` shims get this: `docparse` and `docparse-pdf` run the same
  module.

The full `bin/docparse` wrapper is unaffected: it still fans out with
`ailang run --batch` for compile-once throughput, and its `DOCPARSE_OUTPUT_DIR`
env now simply agrees with the flag main would have parsed anyway.

---

### Markdown indented code blocks keep their lines

- **A 4-space (or tab) indented code block is now a code block**, the same
  `TextBlock` style `code` a fenced block produces, so Markdown → DOCX (and
  every other generator) keeps its line breaks and column spacing instead of
  collapsing it into one run-on paragraph. Interior blank lines stay inside
  the block; trailing ones are dropped. Indented `-`/`*`/`1.` lines are still
  nested list items, and an indented line inside an open paragraph, list item
  or blockquote is still a lazy continuation.

### OfficeDocBench sheet detection reads the current section shape

- **Sheets feature detection is back to 5/5 (was 0/5).** The parser stopped
  packing the sheet name into the section kind (`"sheet:Q1"` → kind `"sheet"`
  plus a `name` field), but the OfficeDocBench docparse adapter and
  `annotate.py` still matched only the packed form, so every XLSX/ODS file
  reported no sheet names. Both now read `name` from a bare `"sheet"`
  section and still accept the old packed form. Parser output is unchanged;
  this is a benchmark-harness fix only.

### A corrupt Office or ODF file is a failed parse, not a document

- **Fixed:** a corrupt `.docx` (e.g. `printf 'not a zip file' > corrupt.docx`)
  exited 0 and wrote an output file whose only content was
  `XML parse error: XML parse error: empty document`, and folder/batch mode
  counted it as succeeded (a 19-file batch reported 19/19). DOCX, PPTX, XLSX,
  ODT, ODP and ODS now fail with `Error [parse_failed]` on stderr, exit 1,
  write no output file, and batch mode counts them as failed — the same
  contract failed PDF parses got in 0.42.
- Caught: a file that is not a ZIP archive or is an empty one; a DOCX whose
  `word/document.xml` is missing or unparseable; an ODF file whose
  `content.xml` is missing or unparseable; a PPTX with no slides; an XLSX with
  no worksheets.
- New orchestrator error code `parse_failed` (the file is broken) alongside
  `parse_refused` (the format is unsupported). The stdio MCP server reports it
  as `PARSE_FAILED`. API servers that map orchestrator codes should add it;
  unmapped, it falls through to their generic error.
- `benchmarks/failure_check.py` covers a corrupt DOCX and a not-a-deck PPTX.

### Browser demo runs on AILANG v0.43.1 (WASM pin v0.34.0 → v0.43.1)

- `docs/wasm/.ailang-version` and the vendored `ailang.wasm` move to v0.43.1
  (44 MB → 24 MB download). Vendored parser modules were already current.
- Checked locally with the CI Playwright suite: `wasm-smoke` (homepage parses
  sample.docx, footer shows the pin) and `module-budget` pass; the slowest
  module type-check is docx_parser at 2.4 s against the 8 s embedder budget.

---

## [v0.45.0](https://github.com/sunholo-data/ailang-parse/compare/v0.44.0...v0.45.0) — 2026-09-25

### Scanned PDFs escalate to local docling by default; AI is never automatic

- **The default PDF path is now pdftotext → docling, never AI.** An empty
  `pdfBackend` means "the default ladder"; any explicit value, including
  `pdftotext`, is honoured exactly. `bin/docparse` used to export
  `DOCPARSE_PDF_BACKEND=pdftotext` unconditionally, which made every run look
  explicit and disabled the docling escalation the README promised. It now
  forwards the variable only when you set it. The old default-path fallback
  to AI (`parsePdfResult`) is gone: AI costs money and sends the document
  off-machine, so it is opt-in only (`--pdf-backend ai`).
- **Error advice puts the free local option first.** A failed explicit
  backend suggests `--pdf-backend docling` (with `--install-backends` if it is
  missing) before `--pdf-backend ai`, labelled external and paid. The adapter's
  own stderr no longer tells users to use the AI backend.
- **docling now returns the OCR text of scanned pages.** docling lays a
  scanned page out as a single picture and files its OCR text as that
  picture's children, which the default Markdown export skips, so the page
  came out as `<!-- image -->` and the escalation failed with "0 blocks". When
  the default export has no substance, the adapter exports again with
  `traverse_pictures=True`. Text-layer PDFs are unchanged.
- Verified 25 Sept on an image-only PDF (no fonts), installed layout, no
  backend set: "PDF backend 'pdftotext' found no text; recovered via docling
  (29 blocks)", exit 0, no AI.
- The hosted API is unaffected: it always passes an explicit backend.

---

## [v0.44.0](https://github.com/sunholo-data/ailang-parse/compare/v0.43.1...v0.44.0) — 2026-09-25

### PDF backends work straight from `ailang install`

The installed `docparse` shim (v0.42.0) could not run a single PDF backend, for
two independent reasons, and both are fixed:

- **No Process capability.** The shim ran with `--caps IO,FS,Env`, so
  `DOCPARSE_PDF_BACKEND=pdftotext docparse any.pdf` failed immediately with
  `effect 'Process' requires capability, but none provided` — the backend
  bridge runs the Python adapter through `uv run`, which needs Process. The
  everyday `docparse` shim keeps its minimal capability set; a new **`docparse-pdf`**
  shim (same module) adds `Process` — with `--process-timeout 20m`, without
  which the docling tier dies at the 30s default on any real contract. It is a
  separate command because AILANG cannot narrow a capability to a command:
  `Process[cmd=uv]` is rejected at type-check (`EFF_PARAMS_NOT_SUPPORTED` — only
  Rand and AI take effect parameters in v1.0.0), so the narrowness lives in
  which command carries Process, not in the capability itself.
- **The adapter was unreachable from an install.** The bridge resolved the
  adapter and the uv project relative to the *caller's working directory*
  (`adapterPath("")` → `docparse/services/pdf_backends/adapter.py`,
  `backendProject("")` → `.`), which the shim deliberately leaves untouched.
  The adapter has shipped at `assets/pdf_backends/adapter.py` since v0.41.x;
  nothing looked there. `pdf_backend_external` now resolves, in order: explicit
  `DOCPARSE_PROJECT_ROOT` (clone / install.sh prefix — unchanged), the
  cwd-relative adapter when it exists (a clone run without the wrapper —
  unchanged), then `std/package.assetPath("sunholo/ailang_parse", ...)` for the
  installed shim. The exported functions gain `FS` for that resolution; every
  caller (the orchestrator's full ladder) already declared `{FS, Process}`.
- **Installed runs use an ephemeral uv environment.** From the package the
  adapter runs as `uv run --no-project [--with docling|--with liteparse]
  python <adapter>`. `--no-project` ignores any pyproject in the caller's cwd
  and writes nothing into the registry cache; `--with` pulls only the chosen
  backend, so a liteparse or pdftotext run never downloads docling (pdftotext
  and `words` need only the stdlib and poppler). uv caches the environment
  after the first run.
- **liteparse backend fixed.** `LiteParse().parse(path, ocr_enabled=False)`
  raised `TypeError: parse() got an unexpected keyword argument 'ocr_enabled'`
  on liteparse 2.14.3 and 2.14.7 alike: `ocr_enabled` is a constructor option.
  The adapter now calls `LiteParse(ocr_enabled=False).parse(path)`.

Verified 25 Sept outside any clone, with no `DOCPARSE_PROJECT_ROOT`:
pdftotext and liteparse both convert `table_report.pdf` end to end through
the installed-layout path. docling was not exercised (it pulls torch).

`DOCPARSE_PDF_BACKEND=liteparse docparse-pdf file.pdf --convert out.md` now
works from a clean `ailang install` (poppler and uv permitting, as reported by
the installer preflight).

---

## [v0.43.1](https://github.com/sunholo-data/ailang-parse/compare/v0.42.0...v0.43.1) — 2026-09-23

v0.43.0 was tagged but never published: the registry now refuses a version
whose `ailang.toml` does not declare what kind of release it is (`PUB002`,
a hard gate since AILANG v0.41.0). `[release] kind = "feature"` is declared.
The contents are otherwise v0.43.0's, below.

## [v0.43.0](https://github.com/sunholo-data/ailang-parse/compare/v0.42.0...v0.43.0) — 2026-09-23

### XLSX cell colour is extracted, and colour that isn't is reported

Reported as "xlsx: cell fill colour dropped with no warning". The parser never
opened `xl/styles.xml`, so every fill was lost. No xlsx fixture contained a
fill, so the office suite still scored 100%.

- `TableCell` gains `fill` and `color`: `"#rrggbb"` lowercase, or absent when
  none was specified. Absent is not white. `color` is reported only when it
  differs from the workbook's default text colour. Both fields are in the JSON
  output (a coloured cell uses the object form) and in the Python, JS, Go and
  R SDKs. Files without colour produce byte-identical output.
- Resolves `rgb`, `theme` + `tint`, `indexed` (including a workbook's own
  `indexedColors` palette), solid fills and font colour. The shared normaliser
  is `docparse/services/colour.ail`, ready for the other formats.
- New `warnings` on the parse outcome, shown in the JSON and on the terminal:
  conditional formatting (rules and ranges, since the viewer computes those
  colours), pattern fills (reported as their foreground colour), gradient
  fills, and theme colours in a workbook with no readable theme.
- Known gaps: row/column default styles are not applied, and the browser/WASM
  path carries no colour. See
  [the design doc](design_docs/planned/v0_43_0/v0_43_0_colour_extraction.md).
- Four new fixtures, built by `benchmarks/create_colour_fixtures.py`. Its
  `--verify` mode checks the parser against colours computed independently.
  A new `check_colours` office-suite check is keyed by cell position.

---

## [v0.42.0](https://github.com/sunholo-data/ailang-parse/compare/v0.41.3...v0.42.0) — 2026-09-18

### `docparse` on PATH from `ailang install`, and output lands where you are

The manifest gains a `[bin]` table (AILANG v0.40.0 dev, `ailang install`
writes a shim per entry into `~/.ailang/bin`):

```toml
[bin]
docparse = { module = "docparse/main", caps = "IO,FS,Env", run_flags = ["--max-recursion-depth", "50000"] }
```

`ailang install sunholo/ailang_parse` now gives a `docparse` command with no
checkout and no installer: a thin `ailang run` of `docparse/main` from
whatever directory you are in. It parses and converts one file. `AI` is left
out of its caps on purpose — `--caps AI` without `--ai <model>` prints a
four-line warning on stderr on every run — so `describe`/`summarize`, batch
mode, PDF backends and `--install-backends` stay with the full
`bin/docparse` wrapper. `ailang install` warns when an older `docparse`
earlier on PATH (the repo's `~/.local/bin` symlink, say) would shadow the
shim.

**Default output directory is now the caller's cwd.** It used to be
`docparse/data`, which only made sense when the one way to run this was from
a checkout: under the shim it created a `docparse/data/` directory wherever
you happened to be, and under the wrapper every parse landed in the repo
instead of next to you. `docparse/main.ail` now defaults
`DOCPARSE_OUTPUT_DIR` to `.`; `bin/docparse` pins that to the directory you
ran from *before* it `cd`s into the project, so both entry points agree.
Precedence is `--output-dir DIR`, then a `DOCPARSE_OUTPUT_DIR` already in
your environment, then cwd. The benchmark scripts that read
`docparse/data/*.json` back now pin `DOCPARSE_OUTPUT_DIR` there explicitly.

### Memory footprint (m-v1-memory-footprint audit, D1–D3)

Three changes from the package-maintainer agent, merged as #44–#46, ship in
this version:

- **Office images go to temp files, not base64 in the block.** DOCX and PPTX
  media used to be read straight into `ImageBlock.data` as base64 — a 4/3
  blow-up held for the document's lifetime and copied by every consumer.
  Each image is now written under `/tmp/docparse-images/` and the block
  carries the *path* (emitted as `src`); bytes are inlined on demand at
  output time. A 64 MiB per-document cap on decoded image bytes turns a
  media-heavy or malicious archive into a typed error instead of unbounded
  growth. Consumers that read `data` as base64 directly should read `src`.
- **XLSX sheets are freed one at a time.** The evaluator has no tail-call
  optimisation, so a self-recursive sheet loop kept every sheet's rows live
  until the whole workbook finished. Per-sheet work now runs in a called
  function whose frame dies on return, and worksheets are streamed with
  `scanFoldStep` instead of materialising the sheet XML.
- **`markdown_writer` string accumulation is O(n).** `foldl` string
  concatenation over blocks and table rows replaced with `join`.

---

## [v0.41.3](https://github.com/sunholo-data/ailang-parse/compare/v0.41.2...v0.41.3) — 2026-09-11

### Extensionless files from a hosted fetch no longer refuse as "unknown"

`format_router` has sniffed file content since the signed-URL fix
(`resolveFormat()`), but the orchestrator's three entry points
(`parseDocumentPure`, `parseDocument`, `parseDocumentAI`) kept dispatching on
`getExtension()` alone and never called it. A hosted fetch of e.g.
`https://host/files/7` writes a temp path with no extension
(`/tmp/docparse-url-<ts>-7`), so a perfectly good DOCX was refused as
`unknown` — measured at 50 times in 30 days of production. The CLI hit the
identical bug on any extensionless path.

Fixed by having all three entry points ask `resolveFormat()` when the plain
extension yields nothing, via a new `orchDispatchExt()` helper. A normal path
with a real extension pays no extra read; the sniff only runs on the
already-failing case. Covers every format `sniffByBase64Prefix` recognizes —
PDF, PNG, JPG, GIF, MP3, WAV/WebP, and ZIP-based Office/ODF/EPUB — not just
DOCX.

`scripts/test_format_sniffing.ail` previously only asserted `resolveFormat()`
in isolation, which is exactly how this shipped undetected: the detector was
right and the parser ignored it. It now also parses the same extensionless
fixture through `parseDocumentPure` end-to-end and requires blocks back.

## [0.41.2](https://github.com/sunholo-data/ailang-parse/compare/v0.40.0...v0.41.2) — 2026-09-10

The v0.41.0 publication was cancelled to correct the runtime minimum; v0.41.1
was rejected by package validation for missing explicit IO imports. These
changes first ship in v0.41.2, with the imports and template exports corrected.

### Document quality and local verification in AILANG

Requires AILANG **0.35.0+**, which provides the renderer's atomic rename API.

- Add `docparse-render`: local LibreOffice/Poppler rendering, fresh output
  directories, source hashes, page PNGs and optional raster comparison.
- Add `docparse-audit`: read-only DOCX inventories and structural findings, with
  strict exit codes for automation.
- Fit generated DOCX tables to the selected reference section and column width;
  allocate bounded content-sensitive columns, preserve span geometry and mark
  repeating header rows.
- Add AILANG regression verification and installer links for both companions.
  The new implementation uses AILANG and Bash, with no new Python scripts.


### Style templates are verified by binding and by rendering, and in CI

`verify_generated.py` gained six L7 stages. They check **binding**, not
presence, because styling adds a failure the other levels cannot see: a
document can be structurally perfect, carry the template's every part, and
ignore it completely — which is exactly what generated ODT did before this
release, with nothing in the file to say so.

One stage renders with LibreOffice and asserts the template's 55pt heading
appears in the computed output. It was checked by reverting the fix: the stage
fails with "template Heading 1 carried but NOT rendered", so it constrains
something rather than reading green by construction.

**`roundtrip_check.py` and `verify_generated.py` had never run in CI.** Only the
office suite and the failure check did. `.claude/rules/benchmarks.md` names
those two as the guards for the blind spot that let three defects reach
releases — and neither was wired. Both now run in the benchmark job, with
LibreOffice installed alongside poppler in the same commit as the first render
assertion rather than after the first red run.

### `--reference-doc` for HTML

For `.html` output the reference is either a **`.css`**, whose rules replace the
built-in stylesheet wholesale, or an **`.html` shell** containing
`<!-- docparse:content -->` where the generated body is spliced in — every
occurrence, so a two-column shell can place it twice.

A shell without the marker is an error naming it, never an append: appending
would produce a page that opens, looks like the template, and silently omits or
misplaces the content.

The class names generated markup uses are now a documented contract a house
stylesheet can target: `section-header`, `section-footer`, `section-slide`,
`section-textbox`, `merged`, `level-1`..`level-3`.

### `--reference-doc` for ODT

`--reference-doc house.odt` now works for `.odt` output. ODF makes this the
easiest of the three formats for one structural reason: `styles.xml` carries
the styles, the master page and the page layout in a single part, so carrying
that one part brings house fonts, page geometry, headers and footers with it —
no `<w:sectPr>` lift, no relationship-graph rewrite.

The template's `styles.xml` is carried whole and only the style names it does
**not** define are injected, so its `Heading 1` wins while a `List Bullet` it
never defined is still resolvable.

Heading style ids are **read from the template**, not assumed: `style:name`
first, then `style:display-name`, then `style:default-outline-level`. Assuming
`Heading_20_N` would agree with every file the usual tools produce and silently
mis-bind against a hand-built one — the same class of guess as deciding
bullet-vs-numbered from `numId != "1"`. A template whose level-1 heading is
called `HouseTitle` or `Kop1` binds correctly.

A template that defines no heading styles is reported, not refused — the
outcome message says how many of the six levels came from the template. A
letterhead whose only contribution is page geometry and a body font is a real
template.

`--reference-section` and `--table-style` now error for non-DOCX output rather
than being silently ignored.

### Generated ODT headings and lists now name a style

`<text:h>` was emitted with an outline level but **no `text:style-name`**, and
an unnamed heading inherits the default paragraph style. Measured consequence:
a document defining `Heading 1` at 55pt red rendered its headings as ordinary
body text, and there was no way to tell from the file that anything was wrong.
Headings and list items now name `Heading_20_1..6`, `List_20_Bullet` and
`List_20_Number`.

Our own `styles.xml` grew those definitions in the same change — otherwise the
default path would name styles nothing defines, which is the same defect from
the other side. Both sets come from one `odfStyleDefs()` list, so they cannot
disagree. Heading sizes are percentages of the document default rather than
absolute points, so a template setting a 9pt body gets proportionate headings.

Generated ODT bytes change. No benchmark golden moved: the ODT parser reads
headings by outline level, not by style name.

### `--reference-doc` for PPTX — brand a generated deck from a template

`--reference-doc brand.pptx` now works for `.pptx` output, the way it already
did for `.docx`. The reference deck supplies the theme, slide masters, layouts,
table styles, embedded media and slide size; the generated slides supply the
content.

This is the **theme tier**: our slides keep their own shape tree (free-floating
text boxes), so fonts, colours and background follow the template but the
geometry does not. Binding slides to the master's placeholders — what makes
"Reset Slide", outline view and autofit behave — is separate, larger work.

It was not obvious the theme tier was worth shipping alone, since our shapes
carry explicit geometry and run properties. It was measured first: in Keynote
the theme alone restyles them, and in LibreOffice the master's `<p:txStyles>`
and `<p:defaultTextStyle>` do. Both engines change what the reader sees.
Reference mode therefore also drops the font sizes and centring this generator
invented, so the template's typography governs. Bold is deliberately kept —
it is indistinguishable from a run the source document marked bold, and
dropping it would discard real formatting.

An unreadable, non-PPTX or master-less reference is an error that writes
nothing.

### A failed generation now exits non-zero

Generators report failure by returning a string starting `Error` — an
unreadable reference, a template with no master, an unwritable archive. Each
already declined to write a file, but the process still exited **0**, so
`ailang run --batch` and CI scored a failed generation as a success. This is
the same defect `benchmarks/failure_check.py` was written for on the parse side
("a file on disk means a document was parsed"); the generate side had only half
of it. Affects the DOCX `--reference-doc` path shipped in v0.39.0 as well as
the new PPTX one.

### Generated decks are 16:9 by default (`--slide-size`)

`p:sldSz` was hardcoded to 4:3, so every generated `.pptx` came out 4:3 no
matter what the content or the user wanted — two of the eight in-repo PPTX
fixtures are already 16:9.

**The default output geometry changes**: new decks are `12192000x6858000`
(16:9). `--slide-size 4:3` restores the previous `9144000x6858000
type="screen4x3"` exactly. Any other value is an error that writes nothing.

This also makes the slide size a parameter rather than a literal, which is the
prerequisite for a reference deck supplying its own `<p:sldSz>`.

### Installer checksum fix

`install.sh` verified the downloaded tarball against `content_hash` instead of
`tarball_hash` — `metadata.json` carries three `sha256:` fields and it matched
the first. Every real install aborted with a mismatch. The published installer
is served from the docs site, so pushing to `main` fixes it; no new package
version is needed.

CI never caught it because every smoke job passed `--tarball`, which skips the
download and the checksum entirely. There is now an `install-from-registry` job
that installs the published package with no escape hatch and fails if the line
`sha256 verified` is absent from the output.

---

## [v0.40.0](https://github.com/sunholo-data/ailang-parse/compare/v0.39.4...v0.40.0) — 2026-09-05

### `docparse` installs without a git clone

```bash
curl -fsSL https://www.sunholo.com/ailang-parse/install.sh | sh
```

Until now the only way to get the local CLI was cloning this repo. That was bad
for consumers generally and blocking for the case the local CLI exists to serve:
someone whose documents must not be uploaded, choosing between cloning an
unfamiliar 24 MB repo and sending the confidential file to the hosted API.

The cause was that `ailang publish` bundles only `ailang.toml`, `*.ail`,
`AGENT.md` and `assets/**` — so `bin/docparse` and the PDF adapter were absent
from **every published version**. The published `.ail` source was always
runnable; it just had no wrapper to drive it and no adapter to shell out to.

- `assets/bin/docparse` and `assets/pdf_backends/adapter.py` are now the real
  files, with symlinks at the historical paths. One copy, no drift, and the
  clone workflow is unchanged.
- `scripts/install.sh` fetches the package (~400 KB, not the 24 MB repo
  archive), verifies its sha256, materialises the layout, locks once, and links
  onto `PATH`. Output from an installed CLI is byte-identical to a clone's.
- The wrapper now finds its root by walking up for `docparse/main.ail` instead
  of assuming it sits one level below it. That assumption held for exactly one
  layout and broke silently for the rest.

### `docparse --install-backends`

Installs `docling` and `liteparse` through uv. On an installed prefix that
resolves those two and nothing else; a clone keeps using the benchmark
`competitors` extra, which also pulls `unstructured`, `llama-parse`,
`markitdown` and `kreuzberg`.

The `no text layer … and OCR found nothing` error now names this command. That
message reads as "your PDF is corrupt", but the usual cause is that `docling`
was never installed — and since the parser escalates `pdftotext → docling`
automatically, a scanned PDF hits it on the **default** backend.

### Install-from-published CI

A new `install-smoke` workflow installs from the tarball with no checkout,
parses a DOCX and a text-layer PDF, and asserts that a tarball missing
`assets/` refuses to install. Nothing previously tested the published artifact,
which is why a missing wrapper survived every release.

---

## [v0.39.4](https://github.com/sunholo-data/ailang-parse/compare/v0.39.3...v0.39.4) — 2026-09-01

### "0 template parts carried" now says why

A reference doc that is itself a docparse output reports `reference doc
applied, 0 template parts carried`. That is **correct** — such a file has no
theme, headers, footers or embedded fonts to carry — but it reads as failure,
and it cost a caller a real detour proving their template had applied when it
had. The zero case now names the cause:

```
reference doc applied, 0 template parts carried (template declares no theme, headers or fonts)
```

Behaviour is unchanged; only the message is. The non-zero case is byte-identical.

### Vendored browser modules re-synced

`docs/ailang/docparse/services/` had drifted from the canonical tree on three
modules — `docx_generator` (the message above), `eml_parser` and
`markdown_parser` (fixes from v0.37–v0.39 that never reached the mirror). The
registry validator type-checks the whole checkout, so a stale vendored copy is
a publish failure waiting to happen; it already cost the v0.33.0 and v0.37.0
publishes. Re-vendored with `docs/scripts/vendor-wasm-packages.sh`.

### Downstream

The hosted API does not surface the generator's success message — since
docparse v0.22.0 it returns `template_parts_carried` as a number, which is
what a caller should assert on — so this release changes nothing for API
consumers. It matters to CLI and WASM users.

Reference-doc templating over HTTP shipped in docparse v0.22.0 (2026-09-01)
and the SDK pass-through in `sdk-v0.13.0`/`0.13.1`; see
[design_docs/implemented/v0_40_0/](design_docs/implemented/v0_40_0/).

---

## [v0.39.3](https://github.com/sunholo-data/ailang-parse/compare/v0.39.2...v0.39.3) — 2026-08-31

### A failed parse is an error, not a document containing the error

Reported from a batch of nine files: one produced a 114-byte `.md` and the run
said **9/9 succeeded**. The file's entire content was the sentence
`PDF extraction failed: could not execute 'uv'.` It was caught only because
someone was checking output sizes. A batch of client contracts could have lost
one silently.

`pdf_backend_external` states the rule it intends — *"a backend that errors,
exits non-zero, emits non-JSON, or extracts zero blocks is a hard failure the
caller must surface (no silent 1-byte 'successes')"* — and the guard in
`parsePdfViaBackend` does return `Err`. The orchestrator then caught that `Err`
and returned `Ok` with the message as the document's only block. From there
nothing could tell a failure from a parse: the CLI exited 0, wrote the file, and
`ailang run --batch` counted it.

**A failed parse now returns `Err`: exit non-zero, no output file written.** Two
further sites did the same with the deterministic path's refusals (an
unsupported format produced a 45-byte document) and are fixed alongside.

**API-visible.** `parseDocument` / `parseDocumentAI` return `Err` on paths that
previously returned a document. Callers that assumed `Ok` need to handle it —
which is the point: the old shape gave them no way to detect the failure at all.
The MCP server now reports the error's own code (`UNSUPPORTED_FORMAT`,
`BACKEND_ERROR`) and its real `retryable` flag instead of labelling everything
`AI_PROVIDER_ERROR` with `retryable: true`, which told clients to retry an
unsupported format forever.

### docling could never finish a PDF

The message was misleading, and chasing it found a third defect. `uv` was on
PATH and had worked for the other eight files. `ailang run` defaults
`--process-timeout` to **30 seconds**; docling needs ~185s on a 9-page
contract, so it was killed every time. `sunholo/external_backend` then
collapsed all seven `ProcessError` variants into `"could not execute '<cmd>'"`
— the missing-binary phrasing — sending the reader to check a PATH that was
never wrong.

`bin/docparse` now passes `--process-timeout 20m` on the paths that grant
Process, overridable with `DOCPARSE_PROCESS_TIMEOUT`. The reported file parses
to 28,763 bytes of real content instead of 114 bytes of error. **docling had
never once completed a non-trivial PDF.**

Fixed upstream too: `sunholo/external_backend` 0.2.0 adds
`describeProcessError`, which renders each variant with the detail it carries —
timeout duration, output-byte limit, kill signal — and names the flag that
fixes it.

### `benchmarks/failure_check.py`

The regression guard, and the only suite that scores what happens when a parse
*fails*; every other one scores documents that parsed, which is why none of them
saw this. Verified against the pre-fix code: it catches both laundering sites.
Its positive controls are load-bearing — failing everything would satisfy "no
output on failure" too.

Its first CI run went red on exactly that control, and correctly: the runner has
no poppler, so no CI job had ever parsed a PDF. Both workflows now install it,
and the release gate runs the check.

`orchParseError` carries this repo's first `requires` clause. Z3 rejected the
first postcondition honestly — an empty message satisfies nothing — and the
precondition is the real rule: an error with no message is the silent failure in
miniature.

## [v0.39.2](https://github.com/sunholo-data/ailang-parse/compare/v0.39.1...v0.39.2) — 2026-08-28

### Unicode bullet glyphs parse as lists — the Word-paste case

Content that came from Word carries literal bullet characters: a list copied
out as plain text is exactly `• item` lines, and hand-written documents use
the glyph family too. The markdown parser only knew GFM's `-`/`*`/`+`, so
those lines parsed as ONE plain paragraph and a generated DOCX showed literal
`•` runs that render and print fine but do not behave as a list — no
renumbering, no demote/promote, indent lost on paste. Observed on a real
client document generated under a reference doc: the tables styled correctly
and the bullets read as generated.

The parser now treats the unambiguous bullet glyphs (• U+2022, ‣, ⁃, ◦, ▪)
as unordered list markers, including indented lines. The generated DOCX gets
real `w:numPr` list paragraphs wired to word/numbering.xml — Word's own list
behaviour. En dash and middle dot are deliberately not markers: they are live
punctuation in prose (ranges, ellipses) and would convert ordinary lines;
the glyph must be followed by a space, matching Word's paste format.

## [v0.39.1](https://github.com/sunholo-data/ailang-parse/compare/v0.39.0...v0.39.1) — 2026-08-28

### Published manifest declared a floor the package does not meet

0.38.0 and 0.39.0 shipped with `ailang = ">=0.31.0"`, but `eml_parser`'s
charset decoding (v0.38.0) imports `std/bytes.toInts`, which first shipped in
AILANG **v0.33.1** (v0.33.0 does not export it — the floor check caught exactly
that). Floor bumped to `>=0.33.1`, verified by compiling all 53 modules against
a binary built from the v0.33.1 tag with that tag's own stdlib.

### Browser bundle: pin v0.30.0 → v0.34.0, type-check budget 2s → 8s

The same hole, browser side: the in-browser demo pinned ailang.wasm v0.30.0,
whose `std/bytes` also lacks `toInts` — the site's eml charset decoding has
been broken since the vendored parser picked up the v0.38.0 charset work, and
the WASM smoke test failed on it. Pin bumped to v0.34.0 and re-vendored.

The v0.34.0 runtime type-checks measurably slower, and three default-set
modules now exceed its hardcoded 2s per-module type-check budget: docx_parser
2663ms (charset decoding, numbering resolution, style-level lists),
markdown_parser 2335ms, tex_parser 2375ms — measured by the module-budget
spec, not estimated. ailang#662 made the budget embedder-configurable for
exactly this case, so `wasm-demo.js` raises it to 8s at boot: a visitor who
already downloaded a ~42 MB WASM binary prefers a slower boot to a refused
one, and the page shows real per-module progress. The deterministic step
counts still report headroom.

## [v0.39.0](https://github.com/sunholo-data/ailang-parse/compare/v0.38.0...v0.39.0) — 2026-08-28

### `--reference-doc`: style a generated DOCX from an existing one

Quarto/Pandoc's `reference-doc`, natively. An existing `.docx` supplies the look
— `styles.xml`, `numbering.xml`, theme, embedded fonts, headers, footers, page
setup — and the generated body supplies the content.

```bash
docparse annex.md --convert annex.docx --reference-doc letterhead.docx
```

Everything the merge does not regenerate is carried through byte-for-byte, so
licensed fonts and letterhead logos come out exactly as they went in. Verified
against a real client template: 16 of 21 parts byte-identical, four embedded
Helvetica Neue faces and the logo intact, A4 geometry and header references
lifted from the template's body `<w:sectPr>`.

New module `docparse/services/docx_template` does the load and the string
surgery; the merges live next to the definitions they merge in
`docx_generator`. The block → XML layer is untouched.

Four collisions this had to get right, each of which fails silently rather than
loudly:

- **`<w:sectPr>`** carries page size, margins and the header/footer relationship
  ids. Generating our own instead of lifting the template's means no letterhead,
  in a file that opens perfectly. Under revision tracking a second `<w:sectPr>`
  nests inside `<w:sectPrChange>` and is textually last, so those spans are
  removed before the body one is located — otherwise the template's *previous*
  page setup gets applied.
- **numId** — a template that already defines numId 1–7 turns our bullets into
  its numbered list. Our list definitions now take ids above the template's max.
- **Relationship ids** — image rels moved from `rId<N>` to `rIdImage<N>`, so no
  id this generator emits can land on a template's `rId1..rIdN` and the
  template's relationship graph can be carried whole.
- **`word/media/image1.png`** — the template usually has one. Our media is
  written as `dpimage<N>` under a reference doc.

The template's own comment parts (`comments.xml`, `commentsExtended.xml`,
`people.xml`) are dropped with its body, together with their relationships and
content-type overrides: a part left declared but absent is what makes Word
refuse a package outright.

An unreadable or non-DOCX reference is an error that writes nothing.

`benchmarks/verify_generated.py` gains an L6 stage that reads the output back
and asserts the carried parts are byte-identical, the `sectPr` matches the
template's, no numId collides, the template's styleIds survive and no
relationship or override dangles — against two in-repo templates chosen for what
they stress (`docx-hdrftr.docx`: headers, footers, no numbering, sparse styles;
`comments.docx`: the parts that have to be dropped). Confirmed to fail with 18
errors when handed an output generated without the template.

Its relationship-reachability check was resolving targets by string-prefixing
`word/`, which read `Target="../customXml/item1.xml"` as broken and never walked
nested `_rels` parts. It now resolves against the owning directory with `..`
normalisation and walks every `.rels` part — a gap that only appeared once
packages stopped being generated entirely from scratch.

### `--reference-section` and `--table-style`; numbering resolved, not guessed

Three follow-ups to `--reference-doc`, scoped and shipped together. The
numbering one closes the limitation described at the end of the section above.

- **`--reference-section N`** — a multi-section template has one `<w:sectPr>`
  per section plus the body-level one, and the body one is the LAST. On the
  real client template that meant generated documents got the Annex's header
  and no footer when the wanted furniture was the master agreement's. The flag
  picks the section, 1-based the way Word numbers them; the default (no flag)
  is still the last, byte-identical to before. Out of range is an error that
  names the section count and writes nothing. Mid-document `<w:sectPr>`s are
  collected in document order after `<w:sectPrChange>` spans are stripped, and
  the span reader is boundary-aware: a self-closing `<w:sectPr/>` followed by a
  closed one used to be safe only because the old code read the LAST one —
  scanning forward would have swallowed every section in between.
- **Numbering resolution in the DOCX reader.** `isOrderedList` now resolves
  `numId → abstractNum → w:numFmt` from `word/numbering.xml` (previously read
  nowhere in the parse path), matching the paragraph's own `w:ilvl` and falling
  back to lvl 0 for `singleLevel` abstracts. `bullet` → unordered, anything
  else → ordered. Unresolvable cases — no numbering.xml, dangling numId,
  `numStyleLink` indirection — keep the legacy convention, which bounded golden
  movement to zero: every office-suite file either resolves the same way or was
  unresolvable before and after. Proven where it matters: generate a DOCX under
  a template whose numId 1 is decimal (anti-pandoc), and re-reading it now
  reports bullets unordered — the legacy rule called every item ordered.
- **Lists numbered through styles are now lists.** python-docx's `List Bullet`
  and `List Number` put the `numPr` in the STYLE (styles.xml), not on the
  paragraph, and the reader only ever looked at the paragraph — so
  `challenge_numbering.docx` parsed to 25 plain text blocks and zero lists.
  The golden had recorded the defect, not the document. A paragraph now
  resolves its numbering through `pStyle → style numPr → numId` and then the
  same machinery as above (`numId → abstractNum → w:numFmt`), so the file
  parses to 23 list blocks — the numbered outline ordered, the bullets
  unordered, exactly as Word renders it. The decision stays on `w:numFmt`:
  matching on the style NAME would be the same guess-with-a-different-constant
  the old rule was. Regenerated goldens: `challenge_numbering`,
  `challenge_nested_lists`, `challenge_real_world` (text → list blocks), plus
  `docx-hdrftr` — where a footer table cell keeps its literal three spaces
  (xml:space=preserve); that drift predates this change and the suite's
  normalized checks never byte-compare cell text. `basedOn` style chains and
  full style inheritance remain v0.19.0 scope.
- **`--table-style NAME` and template table styles** — generated `<w:tbl>`
  carried hardcoded borders and no `<w:tblStyle>`, so tables were the one
  element that still looked generated under a reference doc. The generator now
  binds to the template's table style — the style named `Table` (Pandoc's
  convention) if present, else the first table style that is not the implicit
  Normal Table — emits `<w:tblStyle>` and drops the hardcoded borders (direct
  formatting would override the style and defeat the binding). `--table-style`
  overrides, matched on styleId then name; an unmatched name is an error that
  lists the template's table styles, and using it without `--reference-doc` is
  an error, since a style reference nothing defines is how Word renders a table
  with no borders at all. The no-template path is byte-identical.

`benchmarks/verify_generated.py` L6 grows matching teeth: a template table
style must actually be bound (and no hardcoded borders alongside it), and a
two-section template synthesized from `docx-hdrftr.docx` must lift section 1 by
number, the last by default, and nothing out of range.


## [v0.38.0](https://github.com/sunholo-data/ailang-parse/compare/v0.37.1...v0.38.0) — 2026-08-27

### Two .eml defects reported via ailang messages

Measured on a real 66,621-message archive: 2,236 messages (3.4%) had raw MIME
in their extracted body, and 2,512 (3.8%) had U+FFFD corrupting Danish text.

- **A `type=` parameter naming a multipart type broke MIME descent.**
  `Content-Type: multipart/mixed; boundary=...; type="multipart/alternative"`
  (RFC 2387 — `type=` declares the media type of a *child*, not the
  container's own type) was misread as the container itself being
  `multipart/alternative`, which routed it into alternative-part selection
  instead of recursing on its boundary. The fallback then emitted the raw
  first child part — boundary markers, headers, undecoded base64 — as one
  literal text block. This is the exact shape Outlook/Exchange produces for
  any rich message with inline images. Fixed by comparing the entity's own
  params-stripped type instead of substring-matching the whole header.
- **Declared charset was ignored; body decoded as UTF-8 unconditionally.**
  Every byte >= 0x80 in a windows-1252 or iso-8859-1 body became U+FFFD.
  Root cause had two layers: `emlSplitHeaderBody` used `substring`, which is
  rune-indexed and silently replaces invalid-UTF-8 bytes while computing
  offsets — destroying non-UTF-8 body bytes before charset decoding ever ran,
  regardless of what the decoder did. Switched to `split`/`join`, which needs
  no rune decode. Then added actual charset decoding (windows-1252 table,
  latin-1 fallback for anything else) at every bytes→string boundary,
  including RFC 2047 encoded-words in header values (`Subject:`, filenames).

Fixing the charset bug surfaced a golden fixture with a literal U+FFFD baked
into its expected output — the same bug, previously enshrined as "correct".
Regenerated that one golden now that the decode is right.

## [v0.37.1](https://github.com/sunholo-data/ailang-parse/compare/v0.37.0...v0.37.1) — 2026-08-27

v0.37.0's publish failed registry validation: `docs/ailang/docparse/` vendors
copies of the parser modules for the browser bundle under the same module
paths as the canonical tree, and the registry validator type-checks the whole
tarball. The vendored copies still constructed the pre-`runs`-field
`TableCell`, so they failed against the new type. Same trap as v0.33.0
(fcb210b) — re-vendored via `vendor-wasm-packages.sh --skip-wasm`, no source
changes.

## [v0.37.0](https://github.com/sunholo-data/ailang-parse/compare/v0.36.0...v0.37.0) — 2026-08-27

### Four defects reported via ailang messages, fixed

- **Markdown: lazy continuation split list items.** A hard-wrapped list-item
  paragraph (CommonMark lazy continuation — a wrapped line with no blank line
  before it) produced a one-item list block plus an orphaned sibling text
  block instead of one complete item. The parser now folds the continuation
  onto the open list item.
- **Markdown output dropped bold/italic/code inside list items.** `itemRuns`
  was parsed correctly but the markdown writer only ever read the flattened
  `items` text, so `**bold**` survived into `blocks` and vanished on the way
  back to markdown. `renderListMd` now re-emits `itemRuns` the same way
  headings and paragraphs already did.
- **DOCX table cells: inline code was not tokenized.** A `` `code` `` span
  inside a GFM table cell reached the DOCX table as literal backtick
  characters — `TableCell` had nowhere to carry per-cell runs. `TableCell`
  gains a `runs` field (markdown_parser only; every other parser leaves it
  empty), and the DOCX generator renders it as a real monospace run.
- **DOCX fenced code wrapped at the margin.** A code block was one paragraph
  per source line at full body font size, so anything wider than the text
  column — an ASCII diagram, say — wrapped and lost its alignment. It is now
  one paragraph with soft line breaks at 8.5pt against the ~10.5pt body.

### New: `--no-attachment-data` for EML/MBOX

Drops `attachment-data`/`attachment-ext` base64 blocks from parsed output
while keeping `attachment-meta`, so a persisted `.eml.json` archive doesn't
carry dead-weight attachment bytes that every downstream consumer discards
anyway. Threaded through `ParseOptions` the same way `--deep`/`--threaded`
are — CLI flag or `DOCPARSE_NO_ATTACHMENT_DATA=1` env var for batch mode.

Office suite 100.0% across 105 files; round-trip 0 failures across 102;
generated-doc checks pass.

## [v0.36.0](https://github.com/sunholo-data/ailang-parse/compare/v0.35.0...v0.36.0) — 2026-08-25

Documentation and tool-schema release. No parser or generator behaviour
changes — the office suite is unchanged at 100.0% across 105 files.

### The tool schemas contradicted the endpoint they describe

`/api/v1/tools` on the hosted server is a pass-through to this package
(`docparse_api`'s `apiTools` is literally `pkgTools()`), so these definitions
**are** what the service advertises. They disagreed with the hosted MCP tool
descriptions on the same server:

| field | said | actually |
|---|---|---|
| `mcpConvert.outputPath` | "path to write output file" | ignored in hosted mode; the document comes back inline |
| `mcpConvert.input` | "path or sample_id" | also accepts `https://` and `gs://` |
| `mcpParse.outputFormat` | `blocks`/`markdown`/`html` | `a2ui` has worked all along |

A client following `outputPath` waited for a file that was never written. The
convert schema now states the hosted contract, including that `encoding`
decides base64 (the six ZIP containers) versus utf8 (html/md/qmd) — branch on
the field, never on the target.

`a2ui+editable` is deliberately **not** in the enum: hosted `mcpParse` hardcodes
`editable="false"`, so advertising it would schema-bless a value that cannot
work there. It is documented in prose as local-only.

### `mcpFormats` now carries the authoring contract

The most useful thing an agent producing a document can read was a source
comment. It now ships in the payload — how to author (write Markdown, convert
it), what survives, what has no Markdown syntax (headers, footers, comments,
tracked changes), and that prompt-based generation is CLI-only.

Also: `docs_url` pointed at `sunholo.com/docparse/`, which is a **live 404** —
that path serves the dashboard, the docs are under `/ailang-parse/`. `tex` and
`rtf` parse but were absent from `input_formats`. Audio and video are listed
but rejected by the hosted deployment, so they are now flagged rather than left
to fail as a bad request.

### A dead branch hiding a live bug

`mcpConvertHosted` routed every input through `filepath` behind an `if/else`
whose two arms were byte-identical — written as though sample IDs needed their
own field, then correctly given the same one, leaving a conditional that could
not branch. Deleting it exposed what it hid: `https://` and `gs://` inputs need
`sourceUrl` and `gcsRef`, so they could never resolve.

### Docs

New [document-generation.html](https://www.sunholo.com/ailang-parse/document-generation.html).
`llms.txt` and `llms-full.txt` both opened "universal document parser" and now
cover generation. Corrections found by exercising the live service rather than
reading source: the device flow's `verification_url` is
`www.sunholo.com/docparse/approve.html?code=…` (not `/device`, and it already
carries the code), expiry is 900s not 600s, and the pending response is an
`AUTHORIZATION_PENDING` error envelope rather than `{"status":"pending"}`.

`tools/list` on the hosted endpoint returned **32** entries, not 7 — `serve-api`
auto-exposes every route, so `parseFileSecure` shadowed `mcpParse` and
`convertDocument` shadowed `mcpConvert`. Documented here; the hosted server has
since hidden the internals with `@nomcp`.

Site-wide, all 22 pages declared `og:url` under `/docparse/<page>`, which 404s —
every social card and crawler-canonical pointed at a dead path. The Block ADT is
11 variants, not the 9 claimed (`llms-full.txt` listed a `Code` variant that does
not exist and omitted `Audio`, `Video` and `Link`).

## [v0.35.0](https://github.com/sunholo-data/ailang-parse/compare/v0.34.0...v0.35.0) — 2026-08-18

### Breaking: three exported symbols moved module

`output_formatter` was split in three. If you import any of these from
`pkg/sunholo/ailang_parse/services/output_formatter`, update the import:

| symbol | was | now |
|---|---|---|
| `renderMarkdown` | `services/output_formatter` | `services/markdown_writer` |
| `printSummary` | `services/output_formatter` | `services/console_report` |
| `printBlocks` | `services/output_formatter` | `services/console_report` |

Everything else in `output_formatter` (`formatResult`, `blocksToJson`,
`metadataToJson`, `renderMarkdownMetaJson`, the cell/JSON helpers) is unchanged
and stays where it was.

### Generated HTML no longer lets document text become markup

`html_generator` escaped 19 of its 20 interpolation sites. The image `src` was
the one that did not, and for HTML input `ImageBlock.data` holds the verbatim
`<img src>` of an untrusted document, so

```
<img src='x&quot; onerror=&quot;alert(1)'>
```

produced a working `onerror` handler in the generated HTML. Both fields are now
escaped like every sibling attribute.

Underneath it was a plain correctness bug. `ImageBlock.data` holds either base64
bytes or a path/URL reference, and both the HTML and Quarto generators assumed
base64 unconditionally — a linked image rendered as
`src="data:image/unknown;base64,photo.png"`, a reference to nothing. `ImageSource`
and its classifier moved from `layout_ai` (which got this right for its own
purposes) into `types/document`, so the describer and the generators now share
one definition, with `imageSrcRef` giving both generators the `src`/`![]()`
target they need.

A new L6 check in `benchmarks/verify_generated.py` reads the generated markup
back and asserts no attribute or tag breakout — the parse-side goldens and
"does the file open" both passed straight through this.

### The browser demo boots again

The in-browser WASM type-checker has a hard 2 second **per-module** budget.
`output_formatter` reached 1344ms — 67% — on a fast laptop, which is over budget
on slower hardware, and the demo failed to initialise entirely:

```
Module docparse/services/output_formatter failed: type error in renderMarkdown:
WASM type-checker budget exceeded (2s)
```

No single function was the hotspot; the cost was several whole-ADT matches over
`Block` accumulating in one module. Since the budget is per module, the fix is
the split above. `console_report` is deliberately absent from the browser bundle
— it is console output behind the `IO` effect, so the browser could never run it
yet was type-checking it on every page load.

- `output_formatter` 1344ms (67% of budget) → 544ms (27%)
- worst module in the bundle 67% → 39%

### Contracts that can actually fail

Thirteen contracts were tautologies — `ensures { listLength(result) >= 0 }` holds
of every list that has ever existed, so Z3 discharged them for free while they
read as coverage. In each case the comment above stated the real property and the
contract stated its inverse. Six became the true form ("empty content produces no
blocks", checked against each parser); seven were removed where no property was
expressible. The codebase has 91 contracts, of which Z3 proves 14.

- **CI now verifies contracts.** Neither `--prove` nor `--verify-contracts` ran in
  any workflow, and `--prove` declared four counters, incremented none and always
  returned 0 — it could not fail. It now gates on violations.
- **`bin/docparse` covered 38 of 50 modules.** The 12 missing included
  `tex_parser`, which carries 19 contracts, more than any other module — nothing
  type-checked or verified it. `docs/scripts/check-module-list.py` holds the line.

### Filed upstream while auditing

`sunholo-data/ailang` [#755](https://github.com/sunholo-data/ailang/issues/755)
(empty list literal in a record encoded as `(Seq Int)` against a correctly-typed
declaration), [#756](https://github.com/sunholo-data/ailang/issues/756) (recursive
callee applied in SMT but never declared),
[#757](https://github.com/sunholo-data/ailang/issues/757) (list patterns
unsupported in the unroller).

## [v0.34.0](https://github.com/sunholo-data/ailang-parse/compare/v0.33.2...v0.34.0) — 2026-08-14

### Markdown becomes an authoring format

Markdown is the input an LLM can actually write, which makes it the practical
way to *generate* a document rather than only to read one. Everything below is
about closing the gap between what a Markdown author can express and what
reaches DOCX/PPTX/XLSX/ODT/ODP/ODS/HTML.

- **YAML front matter** sets `title`, `author` and `date`. Previously there was
  no way at all to give a generated document its core properties — every DOCX
  written from Markdown had empty metadata.
- **Images are read and embedded.** `![alt](diagram.png)` resolved to a text
  placeholder because a Markdown image reference carries a path, not bytes. The
  file is now read (in the orchestrator — the parser is pure and cannot) and
  handed to the generators as base64. A reference that does not resolve keeps
  its placeholder rather than failing the parse.
- **Blockquotes** are parsed. `>` used to survive as a literal character in the
  text of an ordinary paragraph.
- **Nested lists** carry their depth. `ListBlock` gains `itemLevels` (parallel
  to `items`, omitted when flat) and DOCX emits real `w:ilvl` — every sub-item
  previously rendered flush with its parent.
- **Table alignment** survives. `TableCell` gains `align`; `:---:` was parsed
  and then discarded. DOCX gets `w:jc`, HTML gets `text-align`, and the
  Markdown writer re-emits the colons.
- **Runs are written back as Markdown markers.** The reader turned `**bold**`
  into a run; without the inverse, every conversion *through* Markdown quietly
  flattened formatting — docx(bold) → md → docx came out plain. Markers are
  emitted as transitions, so adjacent runs share one pair instead of producing
  `*****`.

### Eight defects found by adversarial sweep

None of these were reported; they came from deliberately hostile fixtures.
Three were introduced by v0.33.0 itself.

- **CSV: a bare quote mid-field swallowed the delimiter.** `x"y,z` parsed as a
  single cell. A quote only opens a quoted field at the *start* of one; mid-field
  it is data.
- **CSV: a UTF-8 BOM stayed in the first header name**, so a consumer looking
  for column `id` found `\uFEFFid`.
- **Inline: backslash escapes were broken** — `\*not italic\*` came out
  italicised with the backslashes left in. Escaped punctuation is now masked
  before any splitting and restored afterwards.
- **Inline: an unmatched `**` was silently deleted** — "2\*\*8 is 256" became
  "28 is 256". A token restored as literal is masked so the weaker levels below
  cannot re-split and drop it.
- **Inline: links whose URL contained `_` or `*` were not parsed at all**, and
  **parentheses in a URL produced a silently wrong href**. Links and code spans
  are now lifted out as atoms before emphasis is peeled, and the destination is
  matched with balanced parens.
- **Inline: emphasis composed with code and links.** `*Source: \`x\`*` kept its
  asterisks literal (reported by docparse); `**bold with *italic* inside**` lost
  the inner span. Both work now.
- **Tables: `{colspan=99}` padded every row to 100 cells.** Clamped to 64.

### API-visible

`TableCell.align` and `ListBlock.itemLevels` are additive and omitted when
empty, so existing JSON is byte-identical. Both are exposed by all four SDKs
(`sdk-v0.12.0`).

`mcpFormats()` was advertising Markdown as `tables: false, images: false` and
HTML as `images: false` — all three wrong, and this is the tool agents read to
decide what the service can do. Corrected against actual parse output.

## [v0.33.2](https://github.com/sunholo-data/ailang-parse/compare/v0.33.1...v0.33.2) — 2026-08-13

### A merged HEADER padded every data row with phantom columns

The mirror of the v0.33.1 generator fix, on the reader side. `mdCellsWidth`
summed the colSpan of every header cell, counting a merged continuation as a
column of its own: `Total {colspan=4}` plus its three continuations read as
**7** columns rather than 4. The table's width is taken from its header, so
every 4-cell data row below was then padded out to seven — three empty columns
per row, and a DOCX grid that no row fits.

Invisible in the existing fixtures because their merged row is the LAST row,
where a too-wide row is simply left alone. In the header it sets the width for
everything beneath it. `data/test_files/merged_header.md` now covers both that
case and a partial span that has to resume counting plain cells after it ends.

Found by generating a feature-demo document and reading its table geometry
back — not by any suite. The round-trip check could not see it either: its own
width calculation had the identical flaw, and its trailing-empty tolerance
hid the padding. Both fixed, and with the parser bug reinstated the check now
fails on seven corpus files.

## [v0.33.1](https://github.com/sunholo-data/ailang-parse/compare/v0.33.0...v0.33.1) — 2026-08-13

### Horizontal merge continuations no longer emit vMerge cells

A `{merged}` cell that follows a `{colspan=N}` cell is a *horizontal*
continuation: the span already occupies that grid position, so it must emit no
`<w:tc>` at all. Every merged cell was instead emitted as a `<w:vMerge>` tc — a
**vertical** merge — on top of the gridSpan that already covered it. One row of
a 4-column table came out 7 grid units wide, `w:tblGrid` was sized to that
widest row, and python-docx refused to read the row (`no tc element at
grid_offset=4`) because the vMerge cells claimed continuation from a row with
no cell at that offset. LibreOffice tolerated it; Word offers to repair.

The generator now walks each row tracking how many grid columns a preceding
span still covers, and drops continuations that fall inside one. `vMerge` is
emitted only where nothing in the row covers the position, which is what it
means.

Reported against 0.33.0, but **not introduced by it**: v0.32.0 emits the same
XML from the same input. What 0.33.0 changed was reachability — teaching the
markdown reader about `{colspan}`/`{merged}` (so span topology round-trips)
routed the markdown path into a generator defect that until then only the
direct XLSX→DOCX path could reach.

`verify_generated.py` now asserts the property that was missing: every row must
span exactly the columns `w:tblGrid` declares, and every cell must be
iterable. Opening the file cleanly did not catch this and neither did the JSON
goldens — it took reading the table geometry back.

## [v0.33.0](https://github.com/sunholo-data/ailang-parse/compare/v0.32.0...v0.33.0) — 2026-08-13

### Structure stops being smuggled through text

Four round-trip defects were reported against 0.32.0. They were one defect:
structure serialised into a plain-text field, then recovered by splitting that
text on a character the data also contains. Generalising the class found nine
more, two of which deleted data outright. See
[`v0_33_0_inband_structure.md`](design_docs/implemented/v0_33_0/v0_33_0_inband_structure.md).

**CSV is now RFC 4180.** The delimiter split is replaced by a quote-aware state
machine: quoted delimiters, `""` escapes and newlines inside quoted fields all
survive. `"Smith, John"` was becoming two columns; a quoted field containing a
newline was becoming two rows.

**Markdown is no longer a lossy pivot.** It is the format every `--convert`
passes through, and its writer and reader were not inverses:

- Cell newlines and pipes are escaped (`<br>`, `\|`) and restored on read. A
  DOCX cell holding two paragraphs used to shatter the table into three lines
  of broken syntax, and re-importing produced a degenerate 1x1 table.
- Empty cells are preserved. `| 1 |  | 3 |` read back as `["1","3"]`, silently
  filing the `3` under the second header.
- Separator rows are detected structurally. Any row *containing* `---` was
  classified as a separator and **deleted** — `| 2024---2025 | fiscal |`
  vanished.
- Escaped pipes no longer split cells; short rows are padded to the header
  width (by colSpan, not cell count); wide rows are left intact rather than
  truncated, because truncating deleted content.
- `{colspan=N}` / `{merged}` finally have a reader, so span topology survives
  instead of leaking as literal text.

**Inline formatting reaches the generators.** The markdown parser produced zero
`InlineRun`s, so every generator was starved rather than incapable: `**bold**`
arrived in Word as six characters plus a word. It now parses bold, italic,
code, strikethrough, links and images, honours CommonMark's intraword `_` rule
(so `snake_case` stays `snake_case`), reads fenced code blocks, and turns `---`
into a real horizontal rule. Links were being lost too, despite `InlineRun.href`
and DOCX hyperlink generation both already existing.

### `SectionBlock` gains `name` — API-visible

A container's identity was packed into its kind (`"sheet:Q1"`), which every
consumer matched by exact equality and therefore never matched. ODS sheets and
ODP slides rendered with **no boundary at all**, running a whole workbook
together into one stream, while XLSX carried a hardcoded `### Sheet` label that
discarded the real name and sat three levels below the heading inside it.

```
{"kind": "sheet:Formats"}  ->  {"kind": "sheet", "name": "Formats"}
```

`name` is omitted when empty, so every other section serialises byte-identically.
All four SDKs expose it. Code matching `kind == "sheet:X"` must move to the
pair — but that match could never have been reliable.

### Verification the suite could not do

The office suite scores JSON goldens and no golden is markdown, so nothing
scored the markdown writer at all; it read 100.0% throughout every defect above.
`benchmarks/roundtrip_check.py` closes that: parse → markdown → parse, asserting
table dimensions, cell text and heading sequence. **0 failures across 101 files**,
where it failed on every file with a table before. It immediately found three
further instances of the same class, including a PPTX title containing a newline
that ended its own heading early.

`generate_golden.sh` never globbed `challenge/*.{docx,pptx,xlsx,html}`, so those
goldens could not be refreshed by the tool meant to refresh them and five test
files had no golden at all. The suite now scores **104 files at 100.0%**.

### Performance

`charAt` is O(i) in AILANG, so the first inline scanner — written with index
arithmetic — was quadratic and took a 41KB document from 2.0s to 16.9s. A
per-character `foldChars` machine was no better. The shipped scanner peels one
marker token at a time with `split`, keeping the hot loop in native code: 4.2s.
`mdJoinLines` now uses `join` rather than folding with string interpolation, and
per-line `listLength(...) == 0` checks became O(1) pattern matches.

## [v0.32.0](https://github.com/sunholo-data/ailang-parse/compare/v0.31.0...v0.32.0) — 2026-08-12

### Generation reaches the SDKs

`POST /api/v1/convert` is live, so all four SDKs gain `convert()` and
`convert_file()`. Each returns **decoded bytes** with metadata alongside: the
wire uses base64 for `docx pptx xlsx odt odp ods` and UTF-8 for `html md qmd`,
and branching on that belongs to the SDK, not to every user's code.

Targets are passed verbatim — the server normalises case, a leading dot and the
`markdown`/`htm`/`quarto` aliases — so a future target needs no SDK release.

`mcpConvert`'s hosted branch now calls the endpoint. It previously demanded an
API key and then converted **locally**, gating work that ran on the caller's own
machine.

### Hyperlinks survive into generated documents

`InlineRun` gains `href`. The URL previously existed only inside the Markdown
marker in `text`, so generators rendering from runs dropped the target and
generators rendering from text leaked raw Markdown — HTML→DOCX put a literal
`[A2UI](https://…)` into Word.

DOCX emits `w:fldSimple` with a HYPERLINK instruction rather than
`w:hyperlink` + `r:id`: the field form carries the target inline, needing no
relationship entry, and `docx_parser` reads `w:fldSimple` back, so it
round-trips. `<dt>`/`<dd>` carry runs now too — a definition list was the last
place a marker reached Word.

### DOCX tables have column widths

`docxTableToXml` emitted no `<w:tblGrid>` and no cell widths. Word auto-fits and
forgives it; ECMA-376 §17.4.49 makes `tblGrid` part of the table's definition,
so spec-following readers (Pages) collapsed every column to one character per
line. Now emits `tblGrid`, per-cell `w:tcW` scaled by `gridSpan`, `tblW` in dxa
and a fixed layout.

### Browser-side generation

`docxPartsFor` and `docxImageEntriesFor` expose every OPC part as pure strings,
so a caller that can ZIP for itself does not need `std/zip`'s filesystem-bound
`createArchive` (ailang-core #644). New `docparse_generate` module keeps the
generator out of the default browser module set — the WASM type-checker's
2-second budget is wall-clock and tight.

### Fixes

- **JSON→blocks flattened all formatting.** `a2ui_jsonToBlock` rebuilt blocks
  with the non-runs constructors, so any round-trip through JSON silently lost
  bold/italic/links. Affects the a2ui consumer, not only browser generation.
- **Adjacent runs are coalesced** by identical formatting — including `href`,
  which every new `InlineRun` field must join or it vanishes before a generator
  sees it.
- **Infinite recursion in two generators** killed six conversion paths
  (DOCX/XLSX/HTML → PPTX and → ODP). `verify_generated.py` gained an L5
  conversion-matrix check.
- **PPTX speaker notes, DOCX hyperlink URLs, field results, section breaks and
  XLSX merged cells** restored — all deleted by one bad sync in March.

### Known conformance gap

ODF `mimetype` entries are DEFLATED where OASIS ODF 1.2 part 3 §3.3 requires
STORED. `std/zip.createArchive` takes no compression method, so no generator can
currently satisfy it. LibreOffice, python-docx/pptx and openpyxl all accept the
files; strict ODF validators and `file(1)` magic sniffing will not.

### Upgrading

**0.31.0 onward is a breaking change for record literals.** `TextBlock`/
`HeadingBlock` carry `runs`, `ListBlock` carries `itemRuns`, and `InlineRun` now
carries `href`, so code constructing those literals directly fails to
type-check. Use `mkText`/`mkHeading`/`mkList`/`mkTextRuns` — the type error
points at the literal rather than at the constructor, which makes this easy to
misread.


## [v0.31.0](https://github.com/sunholo-data/ailang-parse/compare/v0.30.0...v0.31.0) — 2026-08-11

### Six conversion paths were hanging

`odpHasSlideBlocks` and `pptxHasSlideBlocks` recursed on the list they were
already matching instead of its tail, so any source containing a non-slide
`SectionBlock` looped until the 50000-recursion limit. Presentations hid it —
their first section *is* a slide, so the function returns before reaching the
faulty branch — and Markdown hid it too, because it produces no sections at all.
That left the documented `notes.md --convert slides.pptx` path green while these
were dead:

```
inline_formatting.docx -> pptx, odp
unstructured_test.xlsx -> pptx, odp
test.html              -> pptx, odp
```

`verify_generated.py` gained an L5 conversion-matrix check (4 sources × 9
targets) covering the shape that triggers this, since nothing exercised
cross-format conversion before.

### Runs are coalesced

Parsers split runs wherever the source does, which is finer than the formatting
requires: Word starts a new run at property changes and at many non-changes, ODF
splits at every `<text:s/>`. `coalesceRuns` (newly exported from
`docparse/types/document`) merges neighbours whose formatting matches, applied
inside `mkTextRuns` / `mkHeadingRuns` / `mkListRuns` so no parser can forget it.

Formatting is the merge key, so nothing renders differently — verified by
expanding runs to per-character `(char, flags)` pairs across DOCX, HTML, PPTX
and ODT and finding them byte-identical before and after. **JSON output does
change**: run boundaries move and ~89 redundant entries disappear across the
corpus. DOCX → ODT → re-parse now reproduces run segmentation exactly, closing
the limitation recorded in v0.30.0.

### Benchmark honesty (not shipped, but worth recording)

Three OfficeDocBench ground truths encoded the behaviour of a broken or older
parser, so correct output scored worse: `challenge_speaker_notes.pptx` declared
`speaker_notes: present=false` for the file named after them,
`challenge_hyperlinks.docx` listed 4 links where the document declares 7 (three
of its URLs appear nowhere in the file), and `comments.docx` expected the
`[Author] text` prefix that the pre-structured-comment parser used to emit. All
three were `verified: false`. Composite 92.1% → 92.6%.


## [v0.30.0](https://github.com/sunholo-data/ailang-parse/compare/v0.28.0...v0.30.0) — 2026-08-11

### Inline runs — formatting inside a paragraph

`TextBlock` was a flat string, so bold-inside-a-sentence was unrepresentable and
every generator was capped by the type rather than by its own code. Blocks now
carry `runs: [InlineRun]` (and `itemRuns` on lists), added additively: `text` is
untouched, `runs` is omitted when empty, and a document with no formatting
serialises byte-identically to before.

Every format that can carry inline formatting now does, **in both directions**:

| | text | heading | list |
|---|---|---|---|
| DOCX | ✓ / ✓ | ✓ / ✓ | ✓ / ✓ |
| HTML | ✓ / ✓ | ✓ / ✓ | ✓ / ✓ |
| PPTX | ✓ / ✓ | ✓ / ✓ | ✓ / ✓ |
| ODT | ✓ / ✓ | ✓ / ✓ | ✓ / ✓ |
| ODP | — / ✓ | — / ✓ | — / ✓ |
| QMD | — / ✓ | — / ✓ | — / ✓ |

Each dialect needed genuinely different code: WordprocessingML puts run
properties in child elements, DrawingML in attributes on `a:rPr`, and ODF puts
them in a named `<style:style>` the span merely references. XLSX/ODS stay out of
scope — their cells are strings, not paragraphs.

`text` and `runs` are allowed to diverge, and for HTML they deliberately do:
`text` keeps Markdown markers for readability, `runs` carries the same
formatting structurally. Generators prefer `runs` where present, which is what
stops `**bold**` reaching Word as four literal asterisks.

All four SDKs (Python, JS, Go, **R**) expose `runs` / `itemRuns`.

### Five features restored that a bad sync had deleted

`e9de665` (2026-03-30, *"Sync source .ail modules with docs/ailang/ browser
versions"*) ran the sync in the wrong direction and overwrote six parsers with
their reduced browser variants — **845 lines deleted, 38 kept**. The features
went with them, silently, for four months:

- **PPTX speaker notes** — gone entirely, while `docs/pptx-parsing.html` still
  advertised them
- **DOCX hyperlink URLs** — the whole rels subsystem, leaving
  `readDocxRelationships` imported but never called
- **DOCX field results** — `w:fldSimple`, so DATE/NUMPAGES/FILENAME rendered as
  `"Total pages in document: "`
- **DOCX section breaks** — the `w:sectPr` marker block
- **XLSX merged cells** — the entire subsystem, including the gap filling that
  emits the cells Excel omits inside a merge region

Merged cells and track changes are the differentiator this project advertises
over PDF conversion. Goldens covering every one of these had been committed the
whole time; nothing read them.

### The blind spot that hid them

`generate_golden.sh` wrote goldens for `data/test_files/challenge/`, but
`eval_office.py` scanned only the top level with a suffix list that excluded
`.eml`/`.mbox` — so **37 of 99 goldens were generated and never read**. The
suite reported 100.0% throughout. It now reads all 99, and the 100.0% is real.

The office suite also scores *similarity*, not byte-equality, so it cannot fail
on a file whose images stopped resolving. A byte sweep over the whole golden
directory went 73/99 → **99/99 identical**.

### Other fixes

- **ODF whitespace** (§6.1.2–6.1.4) — spaces, tabs and line breaks are
  *elements* in ODF, and `getText` dropped every one, so `officeparser.odt`
  extracted as `"Here is somebold,italic,…"`. New `odf_text` handles both
  directions; all three ODF parsers and generators use it. Distinct from
  ailang-core #646 and not blocked on it.
- **ODF images stopped resolving** — `orchOdf` never called
  `resolveBlockImages`, dropped in the v0.28.0 orchestrator refactor, so `data`
  held the ZIP href instead of the bytes.
- **`test.tsv` reported `format: "csv"`**, and eml/mbox reported `"email"` —
  `orchCsv`/`orchEmail` hardcoded the strategy name over the user's extension.
- **`mediaMimeType` learned `.svg`/`.webp`**, which resolution would otherwise
  have downgraded to `application/octet-stream`.


## [v0.28.0](https://github.com/sunholo-data/ailang-parse/compare/v0.27.0...v0.28.0) — 2026-08-07

### Unified parse orchestration — one recipe per format

The parsers here have always been shared. The *orchestration* — which parser
runs for which extension, and what gets merged in (headers, footers, footnotes,
comments, annotations, backend ladders) — was not. It was written **three
times**: `docparse/main.ail` (CLI), `docparse/services/mcp/tools.ail` (stdio
MCP), and `api_server.ail` in the private docparse repo (hosted API).

That produced ten silent divergences. Nothing ever failed; the three surfaces
simply disagreed about what a document contains. The worst two: the hosted API
dropped **every PDF annotation** on the default backend, and parsed multi-file
LaTeX without `\input` expansion — returning 22 blocks of a 120-block arXiv
paper with no error.

New `docparse/services/orchestrator` owns the recipes. Callers become printers
and serialisers over it:

| | before | after |
|---|---|---|
| `main.ail` (CLI) | 1471 | 450 |
| `mcp/tools.ail` | 493 | 375 |
| `orchestrator.ail` | — | 707 |

**Three entry points, tiered by capability.** Not a design preference — AILANG
has no working effect-row polymorphism (ailang#616), and effects are static, so
one signature would hand every caller the union of all of them:

```
parseDocumentPure  ! {FS}                          deterministic only
parseDocumentAI    ! {AI, Clock, Env, FS, IO, Net} + AI, no subprocess
parseDocument      ! {..., Process}                 full ladder
```

The published stdio-MCP embedder configs launch with `--caps IO,FS,Env`;
handing them `Process` would break every one at runtime. All three share the
same per-format recipes — only the envelope differs. Collapse to one when
effect rows unify.

`parseDocumentPure` **refuses** what it cannot do correctly (pdf, latex,
AI-only media) rather than returning a partial parse. Returning un-expanded
LaTeX would recreate the exact silent-truncation bug this module exists to kill.

### Fixed

- **MCP gains what only the CLI had**: EML `--deep` attachment resolution, PDF
  annotations (unanchored — anchoring needs the adapter subprocess — and
  honestly reported as `anchored: false`), and the shared MIME maps.
- **`mcpConvert` parsed every file twice** — once into a string it discarded,
  then again through a duplicate of the whole extension dispatch. The comment
  above it described both the bug and the fix; the dead parse stayed anyway.
- **MCP passed `ext` where the AI parsers take `mime`** —
  `parseDocumentImage(f, "png")` instead of `"image/png"`.
- **MCP responses hardcoded `warnings: []` and `aiCallsUsed: 0`**; they now
  carry real values, so a client can see when a PDF's annotation list may be
  incomplete.
- **Declared AILANG floor corrected `>=0.29.0` → `>=0.31.0`.** The package uses
  `@allow_empty_ok`, which does not exist before v0.31.0, so resolving on 0.29
  failed at parse time inside the declared range. Caught by the new Minimum
  AILANG Floor Check CI job. The `docs/ailang` mirror is updated too.
- **`evalCollectWords` could not bound memory** (ailang#617).
  `take(10000, flatMap(...))` reads as a cap but AILANG is strict, so `flatMap`
  tokenises the whole document before `take` discards anything — the cap
  bounded the output, never the peak. It OOM'd a host twice despite a comment
  saying it was capped. Now a budgeted walk with identical output.
- **`bin/docparse --eval` could not report a failure.** Under `set -euo
  pipefail` a non-zero `ailang run` aborted the whole scoring loop, so it
  printed 6 of 58 files and died — which reads as "the first six passed". Also
  skips goldens with no local source instead of counting them as failures (93
  goldens vs 58 sources gave the impossible "56/58 passed (37 failures)"), and
  exits non-zero when anything fails so CI can gate on it.

### Notes

- **Behaviour change (CLI):** progress notes print *after* the parse rather than
  during it. The core returns data and cannot stream — the deliberate trade for
  one shared recipe instead of three that drift.
- `exit(1)` on empty extraction was tried and reverted: `exit()` inside a batch
  item panics the entire run (ailang#607), killing a 56-file batch at item 21.
  Now a loud warning.
- PPTX image extraction stays gated on `useAI`, matching long-standing CLI
  behaviour, rather than moving to `extractImages`. The DOCX/PPTX inconsistency
  is real but resolving it silently inside a refactor would change output for
  every existing caller.
- Regression gate: **56/56 golden files score 100**, unchanged from the
  pre-refactor baseline, verified on both v0.31.0 (the declared floor) and
  v0.33.0. `gutenberg_alice.epub` and `gutenberg_moby_dick.epub` are excluded —
  they fail today for unrelated reasons the eval harness had been hiding.

## [v0.22.2](https://github.com/sunholo-data/ailang-parse/compare/v0.22.1...v0.22.2) — 2026-07-15

### Fixed — accurate AILANG toolchain requirement

The manifest declared `ailang = ">=0.24.0"`, but the module actually requires
**AILANG ≥ 0.29.0** — a consumer on an older toolchain hit a silent boot failure
instead of a clear resolver error. Tightened the constraint in `ailang.toml` (and
the `docs/ailang` mirror) so unsupported toolchains fail fast at resolve time.
No code changes.

### v0.27.0 — document chunking (`docparse/services/chunker`)

Implements the long-planned chunker from
`design_docs/planned/unscheduled/chunking.md`. Chunking decides what is
*findable*: an embedding has a finite window, and text past it is not
represented at all. Measured on a real 65k-message mail archive, appending PDF
text to message bodies and embedding the first 3,000 characters left **14M
characters** of successfully-extracted text outside every vector — present in
the output, invisible to semantic search.

- **Four deterministic strategies.** `FixedSize` (token budget + overlap),
  `ByStructure` (new chunk at each heading), `BySection` (one per slide / sheet
  / attachment), and `Auto`, which picks from the document's actual composition
  — tabular and slide formats go to `BySection`, documents with headings to
  `ByStructure`, everything else to `FixedSize`.
- **`BySimilarity` from the design doc is deliberately omitted.** It needs an AI
  round-trip, and a chunker that silently costs money is the wrong default.
  Chunking stays deterministic and free.
- **Blocks are never split.** A table stays whole even when it exceeds the
  budget — an oversized intact table beats two halves of one.
- **Tables keep their contents.** Chunk text uses a chunk-specific renderer,
  not `blockText`, which renders a table as the placeholder `[table]`. Without
  this a chunk would claim to cover a payment schedule while containing none of
  it (verified: `tables.docx` went from 10 to 61 estimated tokens once cells
  were included).
- **Provenance for citation.** Each chunk carries `headingContext` (nearest
  heading above it), `sectionKind`, block index range and `hasTable`, so a
  passage lifted out of a contract can be shown with the clause it came from.
- **Token counts are estimates** (`words × 1.3`, per the design doc's option 1)
  — no tokenizer in AILANG and no model call. Callers sizing against a hard
  model limit should leave headroom.

### v0.26.0 — email attachments: PDF extraction with an OCR fallback

Enables the `email-parse` M6 milestone. Measuring that archive found 8,323
attachments of which **2,455 are PDF** and **zero** are DOCX/XLSX/PPTX — and
pass 1 preserved base64 only for OOXML, so the most common attachment type in
real mail contributed its filename and not one word of its contents.

- **PDF attachments are now resolvable.** `emlIsOfficeMime` →
  `emlIsResolvableMime`, plus `application/pdf`. The two-pass `--deep` resolver
  already existed and worked; PDF was simply absent from the MIME set that
  preserves the bytes, so they were discarded before pass 2 could run.
- **Backend ladder with automatic escalation.** `parsePdfWithFallback` tries
  `pdftotext` (free, ~0s) and escalates to `docling` (free, local OCR, ~9s) when
  it comes back empty. Both tiers are free, so escalation needs no permission;
  `ai` costs money and is never automatic. An explicit `--pdf-backend` choice is
  respected rather than overridden.
  Note `liteparse` is **not** an OCR tier — it infers headings from font sizes
  in the existing text layer and fails on scans exactly as `pdftotext` does.
- **Guard against a false success.** Docling returns `<!-- image -->`
  placeholder blocks for a page it cannot read. That is a non-empty block list,
  so the adapter's "0 blocks is a failure" check passed it and the caller would
  have indexed `<!-- image -->` as the document body. The guard now judges
  substance, not block count.
- **The attachment path never calls `exit()`.** An unreadable attachment is one
  bad file in a mailbox, not a reason to abandon the message — or, in batch
  mode, the remaining files (ailang#607, where `exit()` inside a batch item
  panics the whole run).

Verified on an email carrying the same contract twice, digital and rasterised:
both yield "The Seller shall indemnify the Buyer against all claims", the second
purely via OCR. Gap coverage **64% → 65%** (25 checks); office suite stays at
100% across 58 files.

Design doc: `email-parse` `design_docs/planned/m6-attachment-expansion.md`

### v0.25.0 — PDF annotation anchoring (and three defects it uncovered)

v0.24.0 left PDF annotations `anchored: false`, on the grounds that mapping
/QuadPoints to text needed positional extraction we did not have. Investigating
that turned up three further defects, only one of which was the known gap.

- **The default backend dropped every annotation.** `extractAnnotations` was
  called only on the AI path; the external-backend path — which includes
  `pdftotext`, the DEFAULT — never called it. Annotation support existed only if
  you explicitly opted into `--pdf-backend ai`. On a default run a reviewer's
  comments vanished silently. Now merged on both paths.
- **Every page number was off by one.** `pdfannIsPage` matched `/Type /Page`,
  which is a prefix of `/Type /Pages` — the page-tree node every PDF has. That
  node counted as a page, so real pages started at 2. Harmless while nothing
  consumed page numbers; load-bearing the moment anchoring had to match an
  annotation's page against a word's page.
- **Highlights now report the text they cover.** New `words` mode in adapter.py
  runs `pdftotext -bbox`; AILANG intersects each annotation's quads with the
  words on its page. Membership is by word CENTRE, not overlap: a highlight
  drawn slightly wide clips its neighbour, and any-overlap would pull in a word
  the reviewer never marked. The top-left → bottom-left coordinate flip happens
  once in the adapter, not in every caller.
- **The /ObjStm bail-out was far too broad.** Any object stream anywhere
  returned zero annotations. But object streams are ubiquitous (any Word or
  LaTeX export) while the annotations usually are not inside one — Preview and
  Acrobat append highlights as plain objects. The common shape (export a PDF,
  highlight it in Preview) returned nothing despite the annotations being in
  plain sight. `scanAnnotations` now returns what it can see plus a
  `mayBeIncomplete` flag, and the CLI says so.

Anything unresolvable — point annotations with no quads, highlights over an
image, pages with no text layer — stays `anchored: false` with the page as a
locator. Same rule as DOCX: never dress a guess up as a span.

Gap coverage **60% → 64%** (24 checks): PDF Highlight Anchors 3/3, PDF
Annotations with Object Streams 2/2. New fixtures generated in two passes —
emit the page, ask pdftotext where the glyphs landed, re-emit with /QuadPoints
from those measured boxes, so the quads genuinely cover the words they claim to.

Still not implemented: reading inside object streams. `std/deflate.inflateZlib`
would handle decompression, but locating the stream bytes is the blocker —
offsets from the scanner's lossy UTF-8 string do not map to byte offsets, and
the authoritative offsets live in the xref, which in these files is itself a
compressed stream.

**Effect-signature corrections.** Newer AILANG effect checking caught two real
under-declarations. `sunholo/gemini_files` `uploadToGcs` called `now()` while
declaring only `! {Net, FS, Env}` — fixed upstream and released as
**gemini_files 0.2.1**, which this release depends on; the `Clock` effect then
propagates through `prepareUpload` → `parsePdf` → the MCP tool entries → `main`.
Separately `extractPdfExternal` gained `FS`, which it genuinely uses now that it
reads the PDF for annotations. These were latent, not new: the same failure
reproduces on commits predating this work.

Design doc: [`v0_25_0_pdf_annotation_anchoring.md`](design_docs/implemented/v0_25_0/v0_25_0_pdf_annotation_anchoring.md)

### v0.24.0 — comments across every Office format (XLSX, PPTX, PDF parity)

v0.23.0 anchored DOCX comments. This closes the rest: XLSX and PPTX had **no
comment extraction at all**, while `docs/comments.html` advertised comment text,
author, timestamp, cell references and slide numbers for both.

"Anchor" means something different per format, and this does not pretend
otherwise — `anchorKind` gains `cell` and `slide` alongside `range` / `point` /
`none`.

- **XLSX (§18.7).** Legacy notes (`xl/comments1.xml`, also seen nested as
  `xl/comments/comment1.xml`) and modern threads (`xl/threadedComments/` with
  names from `xl/persons/` and `parentId` replies). Excel never separates a
  comment from its anchor — `ref="B5"` names the cell directly — so there is no
  correlation pass; we additionally resolve the cell's own value, giving
  `B2: 184000` rather than a bare coordinate.
- **XLSX dedup.** Modern Excel writes both shapes, the legacy one being a
  compatibility shim with a placeholder `tc={guid}` author. Threaded wins; the
  duplicate is dropped, so a two-message thread reports as two comments.
- **PPTX (§19.3 + modern).** Legacy `p:cm` with `ppt/commentAuthors.xml`, and
  the `modernComment_*.xml` / `ppt/authors.xml` shape current PowerPoint writes.
  Supporting only the legacy form silently drops comments from every recent
  PowerPoint. Note the modern relationship type is SINGULAR (`modernComment`).
- **PPTX slide association comes from slide relationships**, not filename
  numbering. In `poi_comment.pptx` the two comment parts belong to slides 3 and
  7 — matching `comment1.xml` to `slide1.xml` gets both wrong while appearing to
  work. A PowerPoint comment pins to an x/y point, so the anchor is the slide
  and its opening line; we do not claim a text range the format lacks.
- **PDF annotations** now emit `CommentBlock` like every other format instead of
  a stringly-typed `[Author, page 3, Highlight]` body. `anchored` stays false:
  `/QuadPoints` gives page coordinates, and mapping those to text needs
  positional extraction neither backend provides.

Gap coverage **49% → 60%** (22 checks). XLSX Comments 0% → 100%; three new
checks (XLSX Threaded 4/4, PPTX 3/3, PPTX Modern 3/3) all pass, and the DOCX
checks stay at 100%. New fixtures: `challenge_threaded_comments.xlsx` (thread
plus legacy shim, to catch double-counting) and
`challenge_pptx_modern_comments.pptx`.

**Docs correction:** the `docs/comments.html` capability table claimed PPTX and
XLSX support that did not exist. Those claims are now true, and the table was
corrected where it still overstated — XLSX timestamps, ids and threading are
threaded-only, and XLSX anchor text is the cell value rather than a document
span. Two prose errors fixed: DOCX threading lives in `commentsExtended.xml`
(not `w:commentReference`), and PPTX has two comment formats.

Design doc: [`v0_24_0_comments_all_formats.md`](design_docs/implemented/v0_24_0/v0_24_0_comments_all_formats.md)

### v0.23.0 — DOCX comment anchoring (§17.13.1)

Comments now carry the exact span of document text they annotate. Previously a
comment arrived as `[Author] text` in a detached list at the end of the
document, with no indication of what it referred to — so an agent asked "what
did the reviewer object to?" had to guess a target from proximity or topic. A
confidently misattributed comment (the right comment pinned to the wrong
clause) is worse than no comment support at all, because nothing signals that
it was a guess.

In OOXML the comment *body* lives in `word/comments.xml` keyed by `w:id`, while
the anchored *range* lives in `word/document.xml` as
`w:commentRangeStart`/`w:commentRangeEnd`. The parser now walks the body once,
threading open ranges, and joins the two on `w:id`.

- **New `CommentBlock` Block variant** with `anchorText`, `anchorKind`
  (`range` | `point` | `none`), `anchored`, `anchorBlockIndex`, `parentId` and
  `resolved`. It stays wrapped in `SectionBlock(kind: "comment")`, so consumers
  written against the previous shape keep finding comments where they expect
  them. Strictly additive on the wire.
- **Spliced at the anchor.** Each comment appears exactly once, immediately
  after the block its span ends in, so a linear reader meets the comment beside
  the text it annotates. Unanchored comments trail the document.
- **Degrades instead of guessing.** No matching range, a range with no body, an
  empty range, an unterminated range, or a missing `w:id` all produce
  `anchored: false` with empty `anchorText`. Never a proximity fallback.
- **Handles** ranges nested inside other ranges, ranges crossing paragraph
  boundaries, and ranges spanning table cells and rows.
- **Point anchors.** A bare `w:commentReference` with no range anchors to its
  containing paragraph and is marked `anchorKind: "point"`.
- **Threading.** `word/commentsExtended.xml` supplies `parentId` (via
  `w15:paraIdParent`) and `resolved` (via `w15:done`). Replies inherit their
  parent's anchor — the OOXML thread model, not an inference.
- **Note:** `w:bookmarkStart` also carries a `w:id`, in a separate numbering
  space. Ids are only ever read off comment-specific tags; there is a
  regression fixture for exactly this collision.

Benchmarks: the `DOCX Comment Ranges` gap check (§17.13.1) goes **0% → 100%**,
plus two new checks (`DOCX Comment Orphans` 5/5, `DOCX Comment Ranges in
Tables` 2/2). Office structural suite stays at 100% across 58 files.

The WASM/browser path calls the same pure core
(`parseDocxWithCommentsXml`), so the demo cannot drift back to the unanchored
behaviour. `parseDocxComments` in the browser module now takes
`(commentsXml, documentXml, extXml)` — **breaking change** for direct callers
of that WASM export.

Not included: writing comments back into a `.docx` (read-only for now), and
comment extraction for ODT/PPTX/XLSX, which have no comment support at all yet.

Design doc: [`v0_23_0_docx_comment_anchoring.md`](design_docs/implemented/v0_23_0/v0_23_0_docx_comment_anchoring.md)

### SDKs — v0.8.0 (retry parity across JS, Go, R)

The server now returns `502`/`503`/`504` for transient AI-provider failures
(and marks safe-to-retry `5xx` with `X-AilangParse-Replayable`). The **Python**
SDK already retried these via `RetryPolicy`; this brings the **JS, Go, and R**
SDKs to parity. Retry stays **off by default** (opt in per SDK):

- **JS:** `new DocParse({ retry: { maxRetries: 3 } })` — `RetryPolicy` with
  `retryableStatuses`, `respectReplayable`, `backoffBaseMs`/`backoffMaxMs`.
- **Go:** `docparse.New(key, docparse.WithRetry(docparse.RetryPolicy{MaxRetries: 3}))`.
  Replayable 5xx are always honoured when retries are enabled (a Go bool field
  could not distinguish unset from false).
- **R:** `DocParse$new(retry = list(max_retries = 3))`, built on `httr2::req_retry()`.

`parse` / `parseFile` re-issue the request (rebuilding the body) on each retry
with exponential backoff. All four SDKs bumped to 0.8.0 (`server.json` too).

---

## [v0.22.1](https://github.com/sunholo-data/ailang-parse/compare/v0.21.0...v0.22.1) — 2026-07-15

_(v0.22.0's registry publish failed on a stale `docs/ailang` mirror; the fix ships here.)_

### Fixed — `--describe` fetches linked images and reads the picture

Two field-reported gaps in `--describe`
([design doc](design_docs/implemented/v0_22_1/v0_22_1_describe_image_fetch_and_prompts.md)):

- **HTML external images are no longer a silent no-op.** The HTML path never ran
  the describe pass, and the describe filter only accepted embedded base64
  anyway — so `<img src="assets/x.png">` produced an empty description,
  `aiCallsUsed: 0`, and no warning. Now `describeImages` resolves each image
  source: local file references are **read from disk relative to the document's
  directory**, `data:` URIs are decoded, and remote URLs / unreadable files
  produce a **warning** (surfaced on the terminal and in the JSON `warnings`
  array) instead of a silent empty. `aiCallsUsed` now reflects the **real**
  number of describe calls. Describe is fail-soft per image — one corrupt/rejected
  image warns rather than aborting the parse.
- **Direct images now describe the picture, not just OCR the axes.** Passing a
  chart/graph image ran a document-OCR prompt that returned axis labels and tick
  values but never a reading of the plotted curve (the descriptive prompt was an
  unreachable fallback, since any chart has *some* text). The direct-image prompt
  now leads with a visual reading — chart type, axes + units, and the trend/shape
  of the data — then extracts the literal text. The shared describe prompt
  (Office/HTML/EPUB/ODF) was retuned the same way.

Image describe requests now go through a proper multimodal request instead of
base64 interpolated into a text prompt. Verified end-to-end across HTML, direct
images, DOCX, PPTX, ODT/ODF, and **LaTeX/arXiv** — `\includegraphics` figures are
now described, resolved against the `.tex` directory (the extraction dir for arXiv
`.tar.gz` bundles); PDF/EPS or missing figures degrade to warnings.

Also fixes a **pre-existing DOCX image-extraction bug** surfaced while verifying
describe coverage: `readEmbeddedImage` double-prepended `word/media/`, so every
DOCX embedded image had empty `data` (describe had nothing to work with), and the
`word/media/` directory entry was emitted as a phantom `octet-stream` image. Both
fixed in `zip_extract.ail`; the `pandoc_inline_images.docx` golden is corrected
from `images: 3` to `images: 2`. Structural benchmark stays at 100% across 58 files.

---

## [v0.21.0](https://github.com/sunholo-data/ailang-parse/compare/v0.20.3...v0.21.0) — 2026-07-14

### Added — OMML equation extraction (DOCX + PPTX, §22.1)

Office Math (OMML) equations were silently dropped by every parser: the DOCX
and PPTX walkers read only `w:t` / `a:t` text runs, so `m:oMath` / `m:oMathPara`
subtrees — fractions, superscripts, subscripts — produced empty output. In
answer keys and scientific documents, the equations *are* the payload, so a
worked example like `U = 168 W / 1,40 A` came out as ambiguous flattened text.

- New shared module `docparse/services/omml` renders the math tree as
  machine-usable linear math: `m:f` → `(num)/(den)`, `m:sSup` → `base^(sup)`,
  `m:sSub` → `base_(sub)`, `m:sSubSup`, `m:rad` → `√(e)`, `m:d` → `(e)`.
  Structural children (`m:num`/`m:den`/`m:e`/`m:sup`/`m:sub`) resolve via
  direct-child lookup, so nested equations render correctly.
- Wired into `docx_parser` (`childNodeText`, which also covers table cells) and
  `pptx_parser` (`drawingMLNodeText`) — one renderer, no duplication.
- The equations challenge file + gap check were strengthened to exercise real
  `m:f` fractions and `m:sSub` subscripts (the old fixture used pre-flattened
  text and would pass a broken parser).
- Gap analysis (equations) `0% → 100%` (4/4); office structural benchmark stays
  at **100%** across 58 files; OfficeDocBench composite `92.5% → 92.6%`.

---

## [v0.20.3](https://github.com/sunholo-data/ailang-parse/compare/v0.20.2...v0.20.3) — 2026-06-04

### Fixed — lenient XML parsing (bare `&` in Office files)

Requires **AILANG ≥ 0.24.0** (`std/xml.parseLenient` / `sanitizeXml` landed
there via M-STDLIB-XML-LENIENT; `ailang.toml` bumped accordingly). Office files
produced by non-reference tools sometimes contain an unescaped `&` (a company
name like `Apex Consulting & Partners`, an `R&D` line item, a URL query string).
Go's strict `encoding/xml` — which `std/xml.parse` wraps — aborts the whole
document with `invalid character entity & (no semicolon)`, so the parse returned
a single error block with zero recovered content. Surfaced by a real ODT invoice
submitted via the API/SDK.

- All eight XML-backed parsers (`docx`, `pptx`, `xlsx`, `odt`, `odp`, `ods`,
  `epub`, `docparse_browser`) now call `parseLenient` instead of `parse`.
- `xlsx`'s streaming `parseFold` over `<row>` elements runs `sanitizeXml` on the
  sheet XML first (no lenient fold variant exists).
- `html_parser` is unchanged — it already uses the tolerant `std/html.parse`.
- `sanitizeXml` only escapes a bare `&` that does not begin a valid entity
  (`&amp;`, `&#123;`, `&lt;` pass through; idempotent), so well-formed files are
  byte-identical — the office structural benchmark stays at 100% across 58 files.
- The API Docker image now pins AILANG to the `v0.24.0` release (was tracking
  `dev`) for deterministic builds.

Known gap (deferred to AILANG v2 of the feature): stray `<` and unknown named
entities like `&nbsp;` are still rejected by strict decode.

---

## [v0.20.2](https://github.com/sunholo-data/ailang-parse/compare/v0.20.1...v0.20.2) — 2026-05-29

### Added — AI extraction-path resilience (completes the v0.20.1 work)

Requires **AILANG ≥ 0.23.0** (`callJsonSimpleResult` landed there; `ailang.toml`
bumped accordingly). v0.20.1 hardened only the PDF page-count probe; the
page/image *extraction* calls still used `callJsonSimple` (no Result variant),
so a terminal Gemini failure during extraction escaped as a bare HTTP 500.

- `parsePdfOnePage` now shares its request builder (`pdfPageRequest`) with a new
  Result twin `parsePdfOnePageResult`, which uses `std/ai.callJsonSimpleResult`
  with bounded exponential-backoff retry (`aiCallJsonSimpleWithRetry`).
- `parsePdfResult` now drives the extraction through Result twins
  (`aiExtractWithRetryResult` / `parsePdfAllPagesResult`), so a terminal AI
  failure *anywhere* in the pipeline returns `Err(AIError)` → HTTP 502/503.
- The CLI/browser path (`parsePdf`) is unchanged and stays free of the `Clock`
  effect (it keeps the non-Result twins).

### Fixed (upstream, AILANG v0.23.0) — needs deploy + a skill tweak

- The MCP omitted-param crash (`_str_len` on `Unit`) is fixed in the AILANG
  dispatcher: omitted/null declared params are now rejected with a structured
  "missing required parameter(s)" error. **Takes effect once the hosted docparse
  MCP is deployed on v0.23.0.** Note: an *omitted* `apiKey` now returns that
  generic error, not the friendly `AUTH_REQUIRED` — so the skill must pass
  `apiKey=""` (empty string) when unauthenticated to keep the first-run auth
  flow. (Resolves the long-standing first-run crash; see ailang#258.)

---

## [v0.20.1](https://github.com/sunholo-data/ailang-parse/compare/v0.20.0...v0.20.1) — 2026-05-28

### Added — AI-provider resilience for the hosted parse API

The passthrough service (`/api/v1/parse`) can now absorb transient Gemini
failures and surface typed errors instead of bare 500s — motivated by a
2026-05-27 production incident where the PDF page-count probe failed.

- **`aiCallWithRetry`** — wraps `callResult` with bounded exponential backoff
  (2 retries, 250ms→500ms) on `AIError.retryable`; non-retryable errors return
  immediately. Adds the `Clock` effect.
- **`aiGetPageCountResult`** — Result-returning page-count probe (the call that
  failed in the prod incident).
- **`parsePdfResult`** — `Result[[Block], AIError]` twin of `parsePdf`, used by
  the hosted API to map terminal AI failures to HTTP 502/503. `parsePdf` is
  unchanged, so the CLI / browser / SDK keep their effect signature (no `Clock`
  ripple). Extraction-path coverage is blocked on upstream `callJsonSimpleResult`.

### Fixed

- **`ailang lock`:** dropped a self-dependency (the package listed
  `sunholo/ailang_parse` as its own dependency), which failed with a circular
  dependency error.
- **Claude Code install docs:** the documented command was `claude install
  github:…`, which fails with `Invalid channel` (that command is the CLI
  channel updater, not a plugin installer). Corrected across all pages to the
  real `/plugin marketplace add …` + `/plugin install …@…` flow, and fixed the
  plugin marketplace/manifest so the skill actually installs and registers its
  MCP server ([#1](https://github.com/sunholo-data/ailang-parse/issues/1)).
  Clarified that the skill is cloud-API only — local processing uses the
  `docparse` CLI ([#4](https://github.com/sunholo-data/ailang-parse/issues/4)).

### Added — documentation guards (CI)

- **`check-install-docs.py`** — bans broken install incantations and
  cross-checks the documented command against the live plugin marketplace.
- **`check-doc-examples.py`** — enforces that transcluded (`data-src`) code
  examples resolve to real files, that inline fallbacks byte-match those files,
  and that every example file is syntax-checked (bash / python / node / gofmt /
  json).

---

## [v0.20.0](https://github.com/sunholo-data/ailang-parse/compare/v0.19.0...v0.20.0) — 2026-05-18

### Added — RTF (Rich Text Format) parser

Closes the gap for legacy document workflows. RTF was specified by
Microsoft in 1987 and remains the default "Save As" target for forms,
templates, government documents (Danish Købsaftale, French CERFA),
TextEdit/Pages exports, and many ERP report exports. Until now AILANG
Parse would reject `.rtf` files and recommend a LibreOffice subprocess.

- **`docparse/services/rtf_parser.ail`** — pure AILANG, no external
  dependencies. Char-by-char state machine via `std/string.foldChars`.
- **Encoding support:** `\uNNNN?` Unicode escapes (UTF-8 reassembly via
  `std/bytes.fromInts` + `toString`), `\'XX` CP1252 hex escapes with full
  Windows-1252 translation table for 0x80–0x9F, literal `\\` / `\{` / `\}`.
- **Destination skipping:** `\fonttbl`, `\colortbl`, `\stylesheet`,
  `\info`, `\listtable`, `\themedata`, `\panose`, `\pict`, fields, and all
  starred destinations (`{\*\foo …}`) — including correct handling of
  nested skips (outer skipDepth is preserved when an inner `\*\panose`
  group closes).
- **Routing:** `\par` → paragraph break, `\cell` / `\tab` → tab,
  `\row` → paragraph break.
- **WASM:** browser demo and workbench accept `.rtf`; the same parser
  runs in-browser via the existing AILANG WASM REPL.
- **Sample asset:** `docs/assets/sample_rtf.rtf` exercises Danish,
  French, German, Greek, currency symbols (£/€/¥/©), smart quotes,
  em/en dashes, and form fields.

#### Not handled in v0.20

- Style-based heading detection (`\s1`, `\s2` — needs stylesheet parse)
- Table grid topology (cells/rows currently flattened to TAB-separated
  paragraphs; proper `TableBlock` emission is on the roadmap)
- Embedded images (`\pict` — hex-encoded pixel data, separate decoder)
- Field results (`\fldrslt` — currently skipped along with `\fldinst`)



### SDKs — v0.7.1 (Python only)

Patch release. Source: multivac field finding (`msg_20260516_013726_3d7763f3`)
after wiring `/pubsub_to_store` on Cloud Run.

#### Fixed
- **`parse_gs_uri` now works on Cloud Run / GCE / GKE.** v0.6.0 always
  attempted local v4 signing, which fails on the metadata-server default
  service account (token-only credentials, no private key) and on
  end-user `gcloud auth application-default login` credentials. v0.7.1
  detects token-only credentials and routes them through Google's IAM
  `SignBlob` API instead — the "just works" path on any GCP runtime
  without an SA JSON file.

  **Runtime requirement (one-time IAM grant):** the runtime service
  account needs `roles/iam.serviceAccountTokenCreator` on **itself**.
  Documented in the Python README.

  **New optional argument**: `parse_gs_uri(..., service_account_email=...)`
  overrides the auto-detected SA email (useful for impersonation).

  **Cross-SDK note:** `parse_gs_uri` is Python-only; JS/Go/R never had
  this method. When they pick it up in a future release, they will
  adopt the same auto-detection strategy.

---

### SDKs — v0.7.0 (Python)

Implements [design_docs/planned/v0_20_0/v0_20_0_sdk_v07_extras_images_comments_tablecells.md](design_docs/planned/v0_20_0/v0_20_0_sdk_v07_extras_images_comments_tablecells.md).
Source: multivac end-to-end field-test feedback (msg `msg_20260516_012720_2ed63396`)
and migration ack (msg `msg_20260515_183500_d9476a0d`). Python-only;
JS+Go versions bumped to 0.7.0 for sync but ship no new features.

#### Added
- **`ChunkMetadata.extras: Dict[str, Any]`** — consumer-defined fields
  for `flatten()` chunks (per-tenant tags, confidence scores, etc.).
  Omitted from `to_dict()` when empty.
- **`FlattenPolicy(embed_comments=True)`** — emit a chunk for each
  `CommentBlock` with `change_author`, `extras["resolved"]`,
  `extras["date"]`. Forward-compatible: the parser-side `CommentBlock`
  variant lands separately (see [v0.19.0 comment-threading doc](design_docs/planned/v0_19_0/v0_19_0_comment_threading.md));
  the SDK knob is a no-op until then.
- **`FlattenPolicy(on_table_cell_newlines=..., on_table_cell_pipes=...)`** —
  `"preserve"` (default) | `"escape"` (`\n` → `\\n`, `|` → `\\|`,
  round-trippable) | `"space"` (collapse to ` `, retrieval-friendly).
  Invalid values raise `ValueError` at construction.
- **`Block.resolved: bool`** — new field on the dataclass, populated
  from JSON `resolved` when present. Forward-compat for comment
  threading.

#### Changed (behaviour change)
- **`FlattenPolicy(embed_images=True)` now always emits an `ImageBlock` chunk**,
  even when `description` and `transcription` are empty. The chunk
  text falls back to a machine-readable placeholder
  (`"[image: <mime>, <bytes> bytes]"`). New `extras["image_has_description"]`
  boolean lets consumers distinguish AI-captioned from placeholder
  chunks. v0.6.0 silently dropped empty-description images on free-tier
  parses; this change makes images visible to consumers regardless of
  AI availability. Filter recipe for v0.6.0 behaviour is in the README.

#### Cross-SDK parity
Python ships everything. JS + Go bump to 0.7.0 for version sync; they
will pick up the v0.6.0 `flatten`/`parse_gs_uri`/`RetryPolicy` features
and the v0.7.0 additions together in a future sprint.

---

### SDKs — v0.6.0 (Python, JS), Go (unreleased tag)

Implements [design_docs/planned/v0_20_0/v0_20_0_sdk_ergonomics.md](design_docs/planned/v0_20_0/v0_20_0_sdk_ergonomics.md).
Source: SDK feedback from `multivac-system-services` after refactoring its
chunker onto the Python SDK (msg `msg_20260515_173649_4dbe12bd`).

#### Added
- **`request_id`, `replayable`, `details`, `suggested_fix` on all errors** —
  Python `DocParseError`/`AuthError`/`QuotaError`, JS equivalents, Go
  `*DocParseError`. Populated automatically from response headers + body
  on every non-2xx response (no more dropping `X-Request-Id` on errors).
- **Python `RetryPolicy`** — opt-in retry on the `DocParse` constructor.
  `respect_replayable=True` retries 5xx responses tagged with
  `X-AilangParse-Replayable: true`. Default policy does not retry.
- **Python `parse_gs_uri(gs_uri, *, ttl=900)`** — sign a `gs://` URI and
  parse in one call. Behind the new optional `[gcs]` extra
  (`pip install 'ailang-parse[gcs]'`).
- **Python `ParseResult.flatten(policy)`** — Block ADT → RAG-ready
  `List[Chunk]`. Composable `FlattenPolicy` (`max_chunk_chars`,
  `embed_images`, `embed_changes`, `on_table` row|whole|callable,
  `section_path`).
- **Python `[s3]` extra placeholder** in `pyproject.toml` — `parse_s3_uri`
  ships in a later release.

#### Changed (breaking — minor)
- **Default HTTP timeout bumped 60s → 120s** in Python, JS, Go SDKs.
  Rationale: AI-backed formats (PDF, images) routinely exceed 60s on
  large documents. Code that relied on a 60s upper bound needs to set
  `timeout=60` explicitly.
- **Python `AuthError`/`QuotaError` accept the same kwargs as
  `DocParseError`** (`request_id=`, `suggested_fix=`, `details=`,
  `replayable=`). The legacy positional `AuthError(msg, 401)` form
  still works.

#### Cross-SDK parity
Python v0.6.0 ships all of the above. JS v0.6.0 ships error metadata +
120s default. Go ships the same on the next tag. JS + Go `parse_gs_uri`,
`flatten`, `RetryPolicy` track in a follow-up release.

---

## [0.19.0](https://github.com/sunholo-data/ailang-parse/compare/v0.18.3...v0.19.0) — 2026-05-15

Pluggable PDF parsing backends. The PDF path now dispatches to one of three
engines selected by `--pdf-backend`: the existing AI multimodal pipeline
(default), IBM Docling (deterministic local layout analysis), or run-llama
LiteParse (fastest plain-text extraction). Both new backends are 4–130× faster
than the AI path on real arxiv papers while matching structural quality.

Internally, the dispatch lives in a new AILANG module that delegates to a
Python subprocess via `std/process.exec`, with the subprocess protocol
extracted into a new reusable package `sunholo/external_backend@0.1.0`.

### Added
- **`--pdf-backend ai|docling|liteparse` flag** on the CLI. Default `ai`
  (no behavior change for existing callers). `docling` and `liteparse` are
  opt-in alternatives; selecting either swaps the `AI` capability for
  `Process` so no API key or network round-trip is needed.
- **`docparse/services/pdf_backend_external.ail`** — AILANG module owning
  the external-backend dispatch path. Pure core (`decodeBlock`,
  `decodeBlocks` with a count-preservation contract, `decodeMetadata`,
  `decodeAdapterDoc`) plus a thin effectful outer (`parsePdfViaBackend`
  with `! {IO, Process}`).
- **`docparse/services/pdf_backends/adapter.py`** — Python adapter that
  speaks the JSON protocol expected by the AILANG side. Currently supports
  Docling and LiteParse; new backends are a small addition.
- **`pkg/sunholo/external_backend` dependency** at 0.1.0 — extracted from
  the local implementation. Generic enough to wrap any subprocess-emits-JSON
  helper (OCR engines, embedders, classifiers, …) with typed `BackendError`
  variants (`ExecFailed`, `NonZeroExit`, `InvalidJson`) carrying exit codes
  and stderr.
- **`benchmarks/pdf/compare_backends.py`** — head-to-head harness for PDF
  backends scored against the existing golden files.
- **`benchmarks/pdf/test_pdf_backends.sh`** — integration test that
  exercises all three backends end-to-end through the CLI.

### Changed
- **`parsePdfDocument` in `docparse/main.ail`** routes on the
  `DOCPARSE_PDF_BACKEND` env var. Two helper functions (`extractPdfAI`,
  `extractPdfExternal`) keep both branches as one-line dispatches and
  preserve the existing output pipeline (printing, JSON/MD writeout).
- **`bin/docparse`** parses `--pdf-backend`, conditionally adds `Process`
  to caps (and skips `AI` for the non-AI backends), and threads
  `DOCPARSE_PDF_BACKEND` + `DOCPARSE_PROJECT_ROOT` into the AILANG
  invocation. `--help` documents the new flag.
- **`ailang.toml`** declares `sunholo/external_backend = 0.1.0` and adds
  `Process` to `[effects].max`.

### Removed
- **`ensures` clauses on 13 functions** across `format_router`,
  `zip_extract`, `docx_parser`, `odt_parser`, `odp_parser`. The v0.19.2
  AILANG property-test generator emits invalid `_test.ail` scaffolding for
  most signature shapes that use `ensures` (see
  [ailang-core #236](https://github.com/sunholo-data/ailang/issues/236)).
  Each stripped contract is replaced with a comment documenting the
  invariant, and the inline `tests [...]` blocks still verify the cases
  end-to-end. Restore in a single sweep once #236 is fixed upstream.

### Performance (Hinton distillation arxiv PDF, 108 KB)

| Backend | Time | Headings detected | Notes |
|---|---|---|---|
| `ai` (Gemini 2.5 Flash, default) | 127s | 21 | unchanged |
| `docling` | 28s | 20 | 4.5× faster, local, structural quality on par with AI |
| `liteparse` | 1.0s | n/a (font-size heuristic) | 130× faster, highest char count of any backend |

### SDKs

No SDK changes in this release. The `--pdf-backend` flag is CLI-only;
the hosted API (`/api/v1/parse`) does not currently expose backend
selection. Python and JS SDKs remain at 0.5.4.

---

## [0.18.3](https://github.com/sunholo-data/ailang-parse/compare/v0.18.2...v0.18.3) — 2026-05-14

Adopt new `std/xml` APIs shipped in AILANG v0.19.2-dev
(`nodeKind`, `getAttrMap`) and add a 1.7 MB real-world stress fixture
to the corpus. Pure perf patch — goldens byte-identical.

### Changed
- **`htmlProcessNode` text-node branch uses `nodeKind`** instead of
  `length(tag) == 0`. Same semantics, cleaner code, exhaustive pattern
  match against `KindText | KindElement | KindComment`.
- **`htmlParseImg` uses `getAttrMap`** to extract all 7 image
  attributes (src, alt, width, height, srcset, title, loading) in
  one FFI call + 7 in-memory hash lookups, instead of 7 separate
  `getAttr` FFI crossings. For image-heavy pages this trades 7N
  FFI calls for N + 7N hash lookups.

### Added
- **Stress fixture**: `data/test_files/stress/mollie-create-payment.html`
  — 1.7 MB Mollie API documentation page with 143 `<code>` blocks of
  embedded JSON. Exposes memory-pressure paths that the day-to-day
  sample doesn't (large text inside deeply-nested `<code>`/`<pre>`).
  Golden output checked in at `benchmarks/office/stress/`.
- **Bumped `ailang = ">=0.19.2"`** in ailang.toml — `nodeKind` and
  `getAttrMap` are v0.19.2 APIs.

### Tried and reverted
- **`foldChildren` for `htmlProcessChildren`** regressed Mollie alloc
  from 229 MB → 395 MB. Root cause: replacing `flatMap(htmlProcessNode,
  getChildren(node))` with an AILANG-side `foldChildren` accumulator
  + final `reverse` overshoots flatMap's Go-iterative builtin which
  amortises append in O(1). Reverted. Sent feedback upstream
  (msg_20260514_104913_f639ad74).

### M4 hotfix from AILANG: `flatMapChildren` lands

In response to the regression report, the AILANG team shipped
`std/xml.flatMapChildren` (M-STDLIB-XML-WALK-PERF M4, AILANG commit
`c77094fd`) — a Go-iterative primitive that mirrors `flatMap`'s
pattern but reads children directly from the parsed node, skipping
the `[XmlNode]` materialisation that `getChildren` would pay. We
adopted it on the 11 tree-walking callsites:

```ailang
-- Before:
htmlProcessChildren(getChildren(node))

-- After:
htmlProcessChildrenOf(node)  -- backed by flatMapChildren
```

(Two callsites kept on the old path because they already have a
filtered `[XmlNode]` to consume — the `<picture>` source-filter
and `htmlFindBody`.)

### Measured (Mollie 1.7 MB, AILANG_NO_TRACE=1)

| Pipeline | alloc_space | Wall (warm) |
|---|---|---|
| v0.18.2 baseline | 229 MB | ~0.77s |
| v0.18.3 with `foldChildren` (reverted) | 395 MB | ~0.77s |
| v0.18.3 with `nodeKind` + `getAttrMap` only | 215 MB | ~0.71s |
| **v0.18.3 with M4 `flatMapChildren`** | **193 MB** | **~0.64s** |

Versus the v0.18.2 baseline: **−36 MB (−16%), −0.13s (−17%)**. The
synthetic 39× / 180× numbers from the AILANG bench don't fully
reproduce on Mollie because real cost is also paid in
`htmlDeepText`/`htmlInlineWrap` string interpolation and per-block
JSON serialisation — both unaffected by this primitive. So the
ceiling for this single API change is what we got.

### Upstream proposals sent
- `msg_20260514_100821_cd45490b` — original 6-feature perf proposal
- `msg_20260514_102155_4aab028e` — pprof follow-up (trace = 5× memory)
- `msg_20260514_104913_f639ad74` — `foldChildren` regression analysis

---

## [0.18.2](https://github.com/sunholo-data/ailang-parse/compare/v0.18.1...v0.18.2) — 2026-05-14

Second pure-perf patch. Profile-driven dispatch reordering and a
text-node fast path. Goldens byte-identical (no semantic change).

### Profile findings (sunholo.com, 79 KB, 1,900-node tree)

Captured via `ailang run --emit-trace jsonl` and analysed with `jq`.
Top function-call counts:

| Function | Calls | Cost source |
|---|---|---|
| `std/string.length` | 2,056 | length checks in fast paths |
| `std/xml.getChildren` | 1,918 | FFI per node |
| `std/xml.getTag` | 1,869 | FFI per node |
| `std/list.length` | 1,803 | child-count checks |
| `concat` | 1,735 | list ops |
| `std/string.trim` | 1,715 | text cleaning |
| `htmlDeepText` | 1,714 | recursion |
| `std/xml.getText` | 1,404 | FFI |
| closures (`f`) | 1,037 | lambda overhead |

### Fixes

1. **Text-node fast path in `htmlProcessNode`**. Text nodes have empty
   tag (`""`) and account for ~half of all flatMap invocations during
   a parse. Pre-v0.18.2 they walked the full 30+ branch dispatch and
   fell through to the bottom default. Now they're handled at the top
   of the function via a `length(tag) == 0` check that goes straight
   to `getText → TextBlock`.

2. **`htmlIsBlockTag` reordered by observed frequency** (sample from
   sunholo.com: 132 `<div>`, 40 `<p>`, 37 `<li>`, 24 `<h3>`, …).
   Chained `||` short-circuits on first match, so high-frequency tags
   now match earlier.

### Measured impact

Function-call profile (sunholo.com, same input):

| Metric | v0.18.1 | v0.18.2 | Δ |
|---|---|---|---|
| `htmlDeepText` calls | 1,714 | 1,180 | **−31%** |
| `std/xml.getChildren` calls | 1,918 | 1,384 | **−28%** |
| `std/list.length` calls | 1,803 | 1,269 | **−30%** |
| Total function calls | 21,651 | 20,910 | **−3.4%** |

Wall-clock:

| Phase | v0.18.1 | v0.18.2 |
|---|---|---|
| Cold | 1.07s | **0.81s** (−24%) |
| Warm (median of 4) | 0.62s | **0.59s** (−5%) |

### Upstream proposal

Profile data + 6 ranked AILANG/stdlib feature proposals sent to ailang-core (msg_20260514_100821_cd45490b). Top requests: `std/xml.foldChildren` (eliminates per-node `getChildren` FFI), `std/xml.getAttrMap` (batched attribute access), tail-call optimization, `@inline` hints for small pure functions. Local fixes here are bounded by what's possible without those language/stdlib additions.

### Goldens

Byte-identical to v0.18.1 for all 7 HTML and 2 EML goldens. This is a
pure dispatch-order optimization with no semantic change.

---

## [0.18.1](https://github.com/sunholo-data/ailang-parse/compare/v0.18.0...v0.18.1) — 2026-05-14

Pure-perf patch for the HTML parsing pipeline. No semantic change —
JSON output for non-HTML formats is byte-identical to v0.18.0. The HTML
goldens that differ in this commit are the result of stale v0.17/v0.18
features (page title extraction, table caption capture) that hadn't been
baked into all the goldens because the eval is structure-sensitive,
not byte-sensitive.

### Performance fixes

1. **Single-pass HTML parse** in [docparse/main.ail](docparse/main.ail).
   v0.17.0 added `parseHtmlMetadata(content)` to extract `<title>` /
   `<meta>` into `DocMetadata`. main.ail was calling both `parseHtml(content)`
   AND `parseHtmlMetadata(content)` for the same input — two full
   walks through std/html. New `parseHtmlDoc(content)` returns
   `{blocks, metadata}` from a single `parse()` call. For an 80 KB
   sunholo.com page this halves the std/html invocation cost.

2. **`htmlCollapseNewlines` fast-path**. Called by every `htmlDeepText`
   invocation (including on short fragments that contain no triple-newline).
   The new `find(s, "\n\n\n") < 0` short-circuit returns immediately
   without allocating a `replace` result or running an O(n) comparison
   at the bottom of the recursion. The recursion still handles
   pathological pages with deeply-stacked block breaks.

3. **`imageJsonFields` single-concat**. v0.16.0 emitted optional HTML5
   image attrs (width/height/srcset/title/loading) via five sequential
   `concat` calls — each chained on the previous result, allocating
   five intermediate lists per image. Refactored to build an
   `imageOptionalFields` list once and `concat` it onto the base once.
   For image-heavy pages this drops 4 list allocations per image.

### Stale goldens cleaned up

Four HTML goldens (`test.html`, `ailang_guide.html`, `pandoc_nordics.html`,
`pandoc_planets.html`) refreshed to capture the v0.17 page title and
v0.18 table caption that the parser was already producing but the eval
hadn't been flagging because semantic equivalence beats byte equality.
No code change for these; they're just up to date now.

### Real-world measurements (sunholo.com, 79 KB)

Three warm runs, before vs after:

| Run | v0.18.0 | v0.18.1 |
|---|---|---|
| Cold | 1.17s | 0.96s |
| Warm 1 | 0.73s | 0.63s |
| Warm 2 | 0.62s | 0.70s |

Modest warm savings (~50–100 ms). The bigger structural win is memory:
one less full XmlNode tree allocation per HTML parse. For batch parsing
of many HTML files (email archives, scraped page corpora), that's a
meaningful reduction in peak memory.

### What we considered and didn't do

- **Streaming HTML5 parser** — would require an upstream `std/html`
  feature (chunked/streaming parse). Today std/html returns the whole
  tree in one allocation. Filed for future consideration but out of
  scope for ailang-parse.
- **`parseFold` / `parseElements`** (the XLSX/streaming patterns) —
  don't apply to HTML's heterogeneous nested structure. They work for
  XLSX because sheets have repeated `<row>` elements at a fixed level
  that fold cleanly.
- **`mapSlicesJoin` / `foldSlices`** — these are string-scanning
  optimizations from `std/string`. The hot loops in HTML extraction
  are tree walks, not string scans. They apply to the (deleted-in-v0.14.0)
  in-repo sanitizer but not to the post-std/html pipeline.

---

## [0.18.0](https://github.com/sunholo-data/ailang-parse/compare/v0.17.0...v0.18.0) — 2026-05-14

Tables now carry their captions, header cells carry their accessibility
scope, and a couple of long-tail semantic blocks (`<figure>`/`<figcaption>`,
`<address>`) get proper paired output.

### Changed
- **`TableBlock` extended** with an optional `caption: string` field.
  Populated by the HTML parser from `<caption>` elements (any depth
  under `<table>`); empty for tables emitted by other parsers
  (DOCX/PPTX/ODT/ODS/CSV/Markdown/TeX/XLSX/AI).
- **`TableCell` extended** with an optional `scope: string` field
  matching HTML5's accessibility model (`"row"` | `"col"` | `"rowgroup"` |
  `"colgroup"`). Populated by HTML parser from `<th scope=…>`; empty
  for `<td>` and for cells emitted by other parsers.

### Added
- **`mkTable(rows, headers)`** in [docparse/types/document.ail](docparse/types/document.ail)
  constructs a TableBlock with an empty caption — one-line swap for
  every non-HTML parser. 17 constructor sites migrated.
- **`mkTableFull(rows, headers, caption)`** for HTML parser when
  `<caption>` is present.
- **`scopedCell(text, scope)`** for explicit scoped header cells
  (HTML parser uses it via direct record literal because cell scope
  is per-cell, not per-table).
- **HTML parser captures `<caption>`** — `htmlParseTable` extracts the
  first `<caption>` descendant and passes its trimmed deep text into
  `mkTableFull`. pandoc_planets.html test file now exposes its
  `"Data about the planets of our solar system."` caption that was
  previously dropped entirely.
- **HTML parser captures `<th scope=…>`** — `htmlParseTableCell` reads
  the scope attribute only when the cell tag is `<th>`, so `<td>`
  cells stay scope-less.
- **`<figure>`/`<figcaption>` pairing** — `<figure>` now emits a
  `SectionBlock(kind: "figure")` containing the inner image plus a
  `TextBlock(style: "caption")` for the figcaption text. Previously
  the figure was flattened and the caption floated free.
- **`<address>` block** — emits its own `SectionBlock(kind: "address")`
  for contact info / authorship blocks. Falls back to a
  `TextBlock(style: "address")` when the content is plain text only.

### JSON output
- `TableBlock`'s `caption` is **emitted only when non-empty**, so
  non-HTML tables produce byte-identical JSON to v0.17.0.
- `TableCell`'s `scope` is **emitted only when non-empty**. The
  compact "string-only" cell shortcut (used when colSpan=1 and merged=false)
  upgrades to the verbose `{text, colSpan, merged, scope}` shape
  whenever scope is set.

### Real-world numbers
- **pandoc_planets.html**: `"Data about the planets of our solar system."`
  caption now in JSON. Previously empty.
- **messy_html5_demo.html** (updated to exercise these features):
  table with caption + 3 scoped col-headers + 2 scoped row-headers;
  figure/figcaption pair; address section.

### Goldens
- `messy_html5_demo.html.json` refreshed.
- All other 6 HTML + 2 EML goldens byte-identical (no `<caption>`,
  `<th scope>`, `<figure>`, or `<address>` in those source files).

### Cascade
- 17 in-repo `TableBlock` constructor sites updated to use `mkTable`.
- 9 sites with direct `TableCell` record literals updated to include
  `scope: ""`. All paid in one commit.

---

## [0.17.0](https://github.com/sunholo-data/ailang-parse/compare/v0.16.0...v0.17.0) — 2026-05-14

Three HTML-parser themes shipped together: page metadata extraction,
inline formatting preservation, and semantic block recognition.

### Added — Page metadata extraction
- **`parseHtmlMetadata(content)`** in [html_parser.ail](docparse/services/html_parser.ail)
  walks the parsed HTML tree to extract:
  - `<title>` → `DocMetadata.title` (falls back to `og:title` if absent)
  - `<meta name="author">` → `DocMetadata.author`
  - `<meta name="date">` → `DocMetadata.created` (falls back to
    `<meta property="article:published_time">`)
- **Wired into [docparse/main.ail](docparse/main.ail)** so every HTML
  parse now produces a populated `DocMetadata` instead of an empty one.
  www.sunholo.com now reports its title; the AILANG guide reports
  "Getting Started with AILANG Parse"; previously both were empty.

### Added — Inline formatting markers
- **`<strong>` / `<b>` → `**bold**`** (CommonMark-compatible)
- **`<em>` / `<i>` → `*italic*`**
- **`<code>` / `<kbd>` / `<samp>` → `` `code` ``**
- **`<del>` / `<s>` → `~~strikethrough~~`**
- **`<mark>` → `==highlighted==`**
- **`<a href="X">text</a>` inline → `[text](X)`** — even inside `<p>`
  paragraphs. Anchor-only hrefs (e.g. `href="#section"`) and href-less
  anchors collapse to plain text so output isn't polluted with
  placeholders.
- **`<time datetime="2026-05-14">yesterday</time>` → `yesterday (2026-05-14)`**
  so machine-readable timestamps survive alongside the human label.
- **`<abbr title="Application">App</abbr>` → `App (Application)`**
- **`<cite>` / `<q>` → `"quoted"`**

  Implemented in `htmlInlineWrap` — the inline children of paragraphs,
  headings, list items, table cells, etc. now retain semantic emphasis
  in the extracted text. Real-world impact: 15 `<strong>` and 31
  inline anchors on www.sunholo.com are now preserved instead of being
  flattened to plain text.

### Added — Semantic blocks
- **`<pre><code class="language-X">…</code></pre>`** captures the
  language hint: `TextBlock.style` is set to `"code-X"` (e.g. `"code-python"`,
  `"code-typescript"`) instead of the plain `"code"`. Bare `<pre>`
  without a `<code class="language-*">` child stays `"code"`.
- **`<details>`/`<summary>`** now emit a `SectionBlock(kind: "details")`
  containing a level-3 `HeadingBlock` for the summary plus the
  recursively-extracted body. Previously both fell through to text-only.

### Changed
- `htmlChildTextWithSpacing` and the new `htmlInlineWrap` dispatch
  inline children by tag. Block-level children still get a `\n`
  prefix; inline children get wrapped with the appropriate markdown
  marker; text nodes pass through unchanged.

### Goldens refreshed
- `test_complex.html`, `ailang_guide.html`, `sunholo_homepage.html`,
  `messy_html5_demo.html` — all 4 had structural changes because their
  paragraphs now carry inline formatting markers and their pages have
  extracted titles. `test.html`, `pandoc_nordics.html`,
  `pandoc_planets.html`, and the EML goldens were byte-identical
  (no inline emphasis in the source files).

### Real-world numbers (sunholo.com)
| Metric | v0.16.0 | v0.17.0 |
|---|---|---|
| `DocMetadata.title` | `""` | `"AI Engineering, AI Platforms and AI Solution Architecture - Sunholo"` |
| `<strong>` preserved in JSON | 0 | 15 (as `**...**` markers) |
| Inline anchor URLs in JSON | 0 | 31 (as `[text](href)`) |
| `<a href>` LinkBlocks (top-level) | 31 | 31 (unchanged) |

---

## [0.16.0](https://github.com/sunholo-data/ailang-parse/compare/v0.15.1...v0.16.0) — 2026-05-14

### Changed
- **`ImageBlock` extended with five HTML5 image attributes**:
  ```ailang
  ImageBlock({
    data, description, mime,
    width: int, height: int,
    srcset: string, title: string, loading: string
  })
  ```
  - **`width` / `height`** — pixel dimensions from `<img width=400 height=200>`.
    Parsed as non-negative ints; values like `"100%"` fall back to `0`
    because percentage/fractional sizes aren't modeled.
  - **`srcset`** — responsive-image candidate list from `<img srcset>`.
    For `<picture>` elements, srcsets from sibling `<source>` children
    are concatenated (comma-joined) and inherited by the inner `<img>`
    fallback. The `<img>`'s own `srcset` takes priority if both are
    present (preserves author intent).
  - **`title`** — tooltip / image-credit attribute.
  - **`loading`** — `"lazy"` / `"eager"` from `<img loading=…>`.

### Added
- **`mkImage(data, description, mime)` helper** in
  [docparse/types/document.ail](docparse/types/document.ail) constructs
  an `ImageBlock` with zero/empty defaults for the new fields. Used by
  all parsers that don't have access to the extended HTML5 attributes
  (DOCX, PPTX, ODT, EPUB, Markdown, TeX, AI vision parser, ZIP image
  resolver, a2ui formatter). Net effect on those parsers: 1-line swap
  per constructor site, no schema knowledge required.
- **`mkImageFull(data, description, mime, width, height, srcset, title, loading)`**
  is the long form used by `html_parser.ail` when extracting `<img>` and
  `<picture>` elements.
- **`htmlParsePicture`** in [docparse/services/html_parser.ail](docparse/services/html_parser.ail)
  walks a `<picture>` element's children, collects all `<source srcset>`
  values, and emits a single ImageBlock from the fallback `<img>` with
  the concatenated srcset list inherited.
- **`htmlParseImg`** centralises `<img>` attribute extraction so the
  inline `<img>` branch and the `<picture>` fallback branch use the
  same code path.

### JSON output
- New fields are emitted **only when non-zero / non-empty**:
  ```json
  {
    "type": "image",
    "description": "Responsive hero",
    "mime": "image/unknown",
    "dataLength": 14,
    "src": "hero-small.png",
    "width": 800,
    "height": 400,
    "srcset": "hero-large.png 2x, hero-medium.png 1.5x",
    "title": "Hero illustration"
  }
  ```
  Consumers that don't read the new fields are unaffected — empty
  `width=0`, `srcset=""`, etc. don't appear in the JSON at all. Existing
  goldens for non-HTML formats produce byte-identical JSON.

### Migration notes
- **Type signature is a breaking ADT change** but every in-repo
  constructor was migrated to `mkImage` / `mkImageFull`. Downstream
  consumers that explicitly pattern-match on `ImageBlock(b)` and read
  `b.data`, `b.description`, `b.mime` are unaffected — those three
  fields stay in the same position with the same types. Reads of
  `b.width` / `b.height` / `b.srcset` / `b.title` / `b.loading` are
  new and safe to add.
- **Goldens**: only `messy_html5_demo.html.json` actually changed —
  all other HTML/DOCX/PPTX/ODT goldens produce byte-identical output
  because their image-emitting paths use `mkImage` which fills empty
  defaults that get omitted from JSON.

---

## [0.15.1](https://github.com/sunholo-data/ailang-parse/compare/v0.15.0...v0.15.1) — 2026-05-14

### Added
- **`<picture>` element handling** in [html_parser.ail](docparse/services/html_parser.ail).
  HTML5 responsive-image markup wraps an `<img>` fallback in a `<picture>`
  parent with one or more `<source srcset>` siblings. The browser picks
  one candidate at runtime; for deterministic parsing we recurse into
  `<picture>` and surface the inner `<img>` fallback as a normal
  `ImageBlock`. `<source>` elements have no `src` attribute (only
  `srcset`, which we don't model) so they emit nothing.

  Example: `<picture><source srcset="big.png"><img src="small.png" alt="x"></picture>`
  now produces `ImageBlock(src="small.png", description="x")` instead of
  dropping silently.

  `data/test_files/messy_html5_demo.html` extended with a `<picture>`
  example covering the art-direction pattern; golden refreshed.

### Deferred
- Extending `ImageBlock` with `width`/`height`/`srcset`/`title`/`loading`
  attributes was attempted and reverted: the schema change cascades
  through 13+ files (every parser that constructs `ImageBlock` —
  DOCX/PPTX/ODT/EPUB/Markdown/TeX/AI/a2ui/zip_extract, plus the JSON
  serializer). The blast radius is disproportionate to the value;
  parking until there's a real consumer asking for these fields.

---

## [0.15.0](https://github.com/sunholo-data/ailang-parse/compare/v0.14.1...v0.15.0) — 2026-05-14

### Added
- **`LinkBlock` ADT variant** for HTML anchors. `LinkBlock({text, href, title})`
  captures the visible text and target URL of an `<a href>`. JSON output:
  ```json
  {"type":"link","text":"Try it free","href":"/ailang-parse/","title":""}
  ```
  Every match site that pattern-matches on `Block` gained a sensible
  `LinkBlock` arm:
  - `output_formatter.ail`: JSON serialization + console pretty-print
    (`[link] text → href`) + markdown rendering (`[text](href)`).
  - `html_generator.ail`: round-trips back to `<a href="...">text</a>`,
    preserving `title` if present.
  - `qmd_generator.ail`: markdown link syntax.
  - `odt_generator.ail`: `<text:a xlink:href="...">` proper ODF link.
  - `docx_generator.ail`/`pptx_generator.ail`/`odp_generator.ail`/
    `xlsx_generator.ail`: text downgrade with URL in parens (full
    `<w:hyperlink>` / shape-link round-tripping deferred).
  - `a2ui_formatter.ail`: callout with `href` + `title` metadata.
  - `unstructured_compat.ail`: NarrativeText with `link_urls`
    metadata field (matches unstructured.io's hyperlink schema).
  - `layout_ai.ail`: compact `[link] text → href` representation
    suitable for LLM context.

### Changed
- **HTML parser anchor handling rewritten.** The `<a>` branch now
  treats anchors as HTML5 "transparent" elements: recurses into
  children to surface any block content (images, headings, nested
  structure), and additionally emits a `LinkBlock` when `href` is
  present so the URL is captured.

  Three concrete improvements measured on www.sunholo.com:

  | Metric | v0.14.1 | v0.15.0 | Source |
  |---|---|---|---|
  | Images captured | 4 | **10** | 12 `<img>` in source |
  | Anchor URLs captured | 0 | **31** | 62 `<a href>` in source |
  | LinkBlock support | none | full ADT | — |

  The remaining 2 images / 31 anchors are inside constructs we don't
  yet handle (`<picture>`, anchors with no visible text, etc.).

### Known limitations (not addressed in this release)
- `<img>` attributes beyond `src` + `alt` — `width`, `height`,
  `srcset`, `loading`, `title` — are still ignored. Adding them
  requires extending the `ImageBlock` record, which cascades through
  every parser that constructs `ImageBlock` (DOCX/PPTX/ODT/EPUB/Markdown/TeX).
  Deferred.
- `<picture>` and `<source>` (responsive image art-direction) — not
  yet parsed.
- DOCX/PPTX hyperlink round-trip — the writers currently downgrade
  `LinkBlock` to plain text with the URL in parens. Full
  `<w:hyperlink>` / `<a:hlinkClick>` round-tripping is deferred to a
  future write-back release.

---

## [0.14.1](https://github.com/sunholo-data/ailang-parse/compare/v0.14.0...v0.14.1) — 2026-05-14

### Added
- **Image/audio/video `src` URLs surfaced in JSON output.** Previously,
  the URL was captured into `ImageBlock.data` by HTML/ODT/Markdown/EPUB
  parsers but `output_formatter.ail` only serialized its character
  count (`dataLength`) — the actual URL was thrown away. Inspecting
  parsed output of www.sunholo.com showed image alt text + mime + a
  numeric length, but zero way to recover "where did this image come
  from?" without re-parsing the source. The JSON now emits:
  ```json
  {"type":"image","description":"AILANG Logo","mime":"image/unknown",
   "dataLength":15,"src":"ailang-logo.svg"}
  ```
  The `src` field is **length-gated to 2048 chars**: short URLs/paths
  from HTML, Markdown, ODT, and EPUB surface in the output, while
  DOCX/PPTX inline base64 binary payloads (often megabytes) stay
  represented by `dataLength` alone — emitting them as `src` would
  bloat JSON outputs by orders of magnitude.

  Same change applies to `AudioBlock` and `VideoBlock` for symmetry.

  This is a purely **additive** schema change: existing consumers that
  read `description`/`mime`/`dataLength` continue to work; new
  consumers can opt into the `src` field. Refresh affected goldens
  (`ailang_guide.html`, `test.html`, `messy_html5_demo.html`,
  `sunholo_homepage.html`, `lo_image_mimetype.odt`, `image_vml.docx`,
  `pandoc_inline_images.docx`, `pandoc_basic.pptx`, `officeparser.odt`,
  `officeparser.odp`, `challenge_html_multipart.eml`) — all eval at
  100% against the new shape.

### Known limitations (not addressed in this patch)
- Images nested inside `<a>` tags are still dropped (the anchor branch
  falls through to text-only mode). On www.sunholo.com this loses 8 of
  12 images — they live in `<a class="card"><img></a>` patterns.
- `<a href>` URLs themselves are not captured (62 hrefs on sunholo.com
  → 0 in output). A future `LinkBlock` type or extended `TextBlock`
  with optional `href` would close this.
- `<img>` attributes beyond `src` and `alt` (`width`, `height`,
  `srcset`, `loading`, `title`) and `<picture>`/`<source>` elements
  are not captured. Schema change, deferred.

---

## [0.14.0](https://github.com/sunholo-data/ailang-parse/compare/v0.13.0...v0.14.0) — 2026-05-13

### Changed
- **HTML parser now uses `std/html`** (WHATWG HTML5 spec via Go's
  `golang.org/x/net/html`, shipped in AILANG v0.19.1). The in-repo
  sanitizer pipeline introduced in v0.13.0 — ~475 lines of boolean-
  attribute normalization, tag-stack auto-closing, script stripping,
  conditional-comment stripping, HTML-comment stripping, void-element
  closing, and entity normalization — is **deleted entirely**. Every
  block extractor (`htmlExtractBlocks`, `htmlProcessNode`, `htmlParseTable`,
  `htmlDeepText`, etc.) is unchanged because `std/html` returns the
  same `XmlNode` ADT as `std/xml`.

  Side-effects of switching to a real HTML5 parser:
  - Unicode characters in inline anchors (e.g. `→` in "See how →") are
    now preserved rather than stripped by the entity pipeline.
  - Adjacent inline elements (e.g. "Connect With Us" + `<a>LinkedIn</a>`)
    parse as separate text blocks instead of being concatenated.
  - Document tree shape is the canonical HTML5 tree (always wrapped in
    `<html><head><body>…</body></html>`), which matters only if you
    walked the tree manually — `parseHtml`'s block-list output is
    unaffected.

  Sunholo homepage golden refreshed to reflect the better text
  extraction. All other goldens (test.html, test_complex.html,
  ailang_guide.html, pandoc_nordics.html, pandoc_planets.html,
  messy_html5_demo.html) produce 100%-identical output.

### Requires
- **AILANG ≥ 0.19.1** (was `>=0.12.0`). `std/html` was added upstream
  on 2026-05-13. End-users on AILANG 0.12.x – 0.19.0 must upgrade.

---

## [0.13.0](https://github.com/sunholo-data/ailang-parse/compare/v0.12.9...v0.13.0) — 2026-05-13

### Added
- **Tolerant HTML5 parsing** in [docparse/services/html_parser.ail](docparse/services/html_parser.ail).
  Production HTML pages — sourced from CMSes, scraped websites, HTML email
  templates, and saved browser pages — previously failed deterministic
  parsing because the underlying XML parser is strict and HTML5 is not XML.
  The sanitizer now closes three real-world gaps without an AI fallback:
  - **Boolean attributes** (`<link ... crossorigin>`, `<input disabled>`,
    `<details open>`) are rewritten to `name=""` form for 23 known
    HTML5 booleans (`disabled`, `checked`, `selected`, `readonly`,
    `multiple`, `required`, `autofocus`, `hidden`, `novalidate`,
    `formnovalidate`, `defer`, `async`, `open`, `reversed`, `controls`,
    `autoplay`, `loop`, `muted`, `default`, `ismap`, `nomodule`,
    `crossorigin`, `itemscope`, `playsinline`). Fixed-point iteration
    handles adjacent booleans on the same tag.
  - **Tag-stack auto-closing** walks the token stream maintaining a
    stack of open elements. Stray close tags are dropped; overlapping
    closes (`<p>` closed by `</a>`) trigger implicit closes for
    everything above the target; elements still open at end-of-input
    are closed.
  - **Inline script + conditional-comment stripping** removes
    `<script>...</script>` (JSX, template literals, raw `<`/`&` in JS
    routinely broke the parser) and `<!--[if IE]>...<![endif]-->`
    (HTML email IE-conditionals). HTML comments are now stripped
    rather than left to fail on inner `--`.

  Canonical regression: `curl https://www.sunholo.com` saved at
  [data/test_files/sunholo_homepage.html](data/test_files/sunholo_homepage.html)
  previously produced a single `TextBlock(style: "error")` (XML parse
  failed on the `crossorigin` boolean attribute on line 10). Now
  extracts 13 structured blocks including header, nav, sections,
  h1–h4 headings, lists, and the full footer.

  Well-formed HTML (existing test files: `test.html`, `test_complex.html`,
  `ailang_guide.html`, `pandoc_nordics.html`, `pandoc_planets.html`)
  continues to produce byte-identical output — the tolerant passes are
  no-ops on already-valid input.

  See [v0_13_0_html_tolerant_parsing](design_docs/implemented/v0_13_0/v0_13_0_html_tolerant_parsing.md).

### Known limitations
- Tag-name case-folding (`<P>` → `<p>`) and Word/Office namespace
  stripping (`<o:p>` → `<p>`) are deferred. Real-world impact is
  limited (Word's HTML export is the primary remaining offender;
  `<script>` stripping already handles JSX-style custom-cased React
  components).
- A `std/html` stdlib module wrapping `golang.org/x/net/html` would
  let this whole sanitizer pipeline collapse to a single call. Filed
  as an upstream proposal to the AILANG core.

---

## [0.12.4](https://github.com/sunholo-data/ailang-parse/compare/v0.12.3...v0.12.4) — 2026-04-27

### Added
- **Content-aware format detection** in `format_router.ail`: new `sniffFormat`
  and `resolveFormat` exports plus a `ResolvedFormat` type. The sniffer
  identifies PDF/PNG/JPG/GIF/WAV/WEBP/MP3 via base64-prefix and
  DOCX/PPTX/XLSX/ODT/ODP/ODS/EPUB by inspecting ZIP entries
  ([Content_Types].xml for OOXML, mimetype for ODF/EPUB). `resolveFormat`
  composes extension + content sniffing with a clear precedence so
  callers can confidently route files whose extension is missing,
  ambiguous, or wrong. See [v0_12_4_format_detection_signed_urls](design_docs/implemented/v0_12_4/v0_12_4_format_detection_signed_urls.md).

### Fixed
- **DOCX heading detection** in `docx_parser.ail`: now recognizes the
  space-separated style names some non-conformant tools emit
  (`"Heading 1"` in addition to `"Heading1"`) and maps Word's `Title` /
  `Subtitle` styles to H1/H2 instead of body text.

### Bug Reports Addressed
- `msg_20260427_173916_463d1f6b` (aitana-platform v6) — DOCX served via
  signed GCS URL was producing flat-text output. Root cause: when the
  signed-URL fetch saved the file to a temp path that lost or mangled
  the extension, format detection fell back to the generic `unknown`
  category and bypassed the structured DOCX parser. The new
  `resolveFormat` is the building block; the API server in the
  downstream `docparse` repo wires it in to fix the user-facing bug.

---

## [0.9.3](https://github.com/sunholo-data/ailang-parse/compare/v0.9.2...v0.9.3) — 2026-04-08

### Added
- **Markdown+metadata renderer**: new output mode combining clean markdown with
  structured metadata (change attribution, merged-cell annotations)

---

## [0.9.2](https://github.com/sunholo-data/ailang-parse/compare/v0.9.1...v0.9.2) — 2026-04-07

### Added
- **MCP Registry**: publish to MCP registry with CI job, badge, and install docs
- **llms.txt + llms-full.txt**: AI agent discoverability files
- **Workbench polish**: copy-to-clipboard, mini tutorial, full format list in
  dropzone, progress bar during WASM boot, demo set loader

### SDKs (v0.4.1 → v0.4.6)
- MCP registry metadata
- `markdown` text field, `FormatsResult` helpers, `key_info()`
- Fix Python `parse_file` NameError

---

## [0.9.1](https://github.com/sunholo-data/ailang-parse/compare/v0.9.0...v0.9.1) — 2026-04-04

### Added
- **Workbench page**: dedicated multi-file WASM playground with shared frontend module and CI guards
- **R SDK** (v0.4.0): full feature parity with Python/JS/Go SDKs
- MCP modules reorganized into `docparse/services/mcp/` subdirectory
- Shared credential helpers and auto-load saved API key in MCP bridges (SDK v0.3.1)

---

## [0.9.0](https://github.com/sunholo-data/ailang-parse/compare/v0.8.2...v0.9.0) — 2026-04-01

This was a major release spanning website GTM, email parsing, OfficeDocBench v2,
MCP tooling, multipart file upload, and significant frontend/auth work.

### Added — Email Parsing
- Full EML/MBOX email parsing wired into format router
- Attachment chain parsing and thread reconstruction
- Two-pass Office attachment parsing (`--deep` flag)
- HTML email sanitization (non-XHTML, `<style>` blocks, zero-width Unicode)
- Quoted-printable decoder and HTML sanitizer performance optimization
- Z3 contracts on email and HTML parser pure functions
- 3 AILANG-themed email sample files

### Added — OfficeDocBench v2
- 9 ECMA-376 spec-driven scoring dimensions
- Content Fidelity and Structural Quality metrics
- Pandoc + Raw OOXML benchmark adapters
- Kreuzberg v4.7.2 added as competitor (77.2% composite)
- Results: 69 files, 8 parsers, 7 metrics

### Added — MCP & Agent Tooling
- MCP stdio bridge in JS SDK
- MCP auth, billing, and estimate tools for agent self-discovery

### Added — SDKs (v0.2.0 → v0.3.0)
- `parse_file` / `parseFile` / `ParseFile` multipart upload methods
- Device auth helpers: `client.device_auth()` across Go, Python, JS
- Key persistence: auto-save/load credentials across sessions
- Integration tests for multipart upload and Unstructured compat

### Added — Website & Frontend
- GTM Phases 1-3: messaging cleanup, WASM demo, funnel, comparison table
- A2UI tab: rich document rendering with streaming animation
- Format-specific landing pages (DOCX, XLSX, PPTX, PDF, HTML)
- Dedicated pricing page with build-time price stamping
- Frontend design refresh: distinctive identity, sidebar consistency
- FirebaseUI multi-provider sign-in (email magic link, avatar, sign-out)
- `?env=test|dev|prod` support for Firebase auth and API URLs
- Privacy policy, terms of service, DPA, beta badge

### Added — Parser Improvements
- Batch mode, folder parsing, and Windows CLI for docparse
- Nested SDT element handling in DOCX parser
- Strip Wingdings/symbol font PUA characters from DOCX output
- AILANG native string builtins for email/HTML parsing performance
- HTML deep text extraction: whitespace insertion, newline collapsing
- Case-insensitive file extensions
- Large PDF optimization: upload once, reference by URI (Gemini Files API)
- PPTX large file fix (50 MB in 9.4s), hardened XLSX memory

### Changed
- 10x request limits, reframe daily as rate limit
- Boost free tier to 2,000 req/month
- Rebrand selfhost page as "Install" / "Run Locally"
- Honest speed claims: sub-second for WASM, sub-ms for CLI
- XLSX parser: use `std/map`, `scanFold`, `parseFold` from new AILANG stdlib

### Fixed
- npm publish: OIDC trusted publishing with pinned npm@11.5.0
- JS SDK multipart file upload in ESM contexts
- A2UI export, WASM binary, call pattern fixes
- Firebase auth: apiKey auth, cached key clearing, dashboard paths

---

## [0.8.2](https://github.com/sunholo-data/ailang-parse/compare/v0.8.1...v0.8.2) — 2026-03-17

### Fixed
- AILANG_REGISTRY_VALIDATOR secret in publish workflow
- Repo URLs in SDK manifests (`docparse` → `ailang-parse`)
- Use `astral-sh/setup-uv@v4` in all workflows

---

## [0.8.1](https://github.com/sunholo-data/ailang-parse/compare/v0.8.2...v0.8.1) — 2026-03-17

### Added
- AILANG package publish workflow for registry releases

---

## 0.8.0 — Platform & Ecosystem (March 2026)

- **API keys & Cloud deployment**: Terraform, Firestore, Firebase Auth
- **Agent-friendly API**: capabilities manifest, typed errors, device auth, pricing, tools
- **SDKs**: Python v0.1.3 (PyPI), JS v0.1.3 (npm), Go SDK
- **Website**: 19-page static site on GitHub Pages
- **API playground**: in-browser with Firebase auth, code gen, response panel
- **OfficeDocBench**: AILANG Parse 96.6% vs Unstructured 63.4%, Docling 63.4%, LlamaParse 53.6%
- **Gemini Files API**: upload once, reference by URI for large PDFs
- **WASM threat model**: keep open — Office parsing is costless funnel
- Design docs: [API Keys](design_docs/implemented/v0_8_0/api_keys_cloud_deployment.md) | [Agent API](design_docs/implemented/v0_8_0/agent_friendly_api.md) | [Auth](design_docs/implemented/v0_8_0/auth_security.md) | [SDKs](design_docs/implemented/v0_8_0/sdks.md) | [Website](design_docs/implemented/v0_8_0/website.md) | [Playground](design_docs/implemented/v0_8_0/api_playground.md) | [Ecosystem](design_docs/implemented/v0_8_0/ecosystem.md)

## 0.7.0 — API Server

- REST API via `ailang serve-api` with `@route` annotations
- Unstructured API drop-in compatibility (`POST /general/v0/general`)
- Auto-generated OpenAPI spec + Swagger UI, 25 smoke tests
- Cloud Run `concurrency=80` safe
- Design doc: [API Server](design_docs/implemented/v0_7_0/v0_7_0_api_server.md)

## 0.6.0 — Document Generation

- Block ADT → file output for 8 formats (HTML, DOCX, PPTX, XLSX, ODT, ODP, ODS, Markdown)
- AI-assisted generation: `--generate output.docx --prompt "Q1 sales report"`
- Cross-format conversion via `--convert` flag
- Design docs: [Generation](design_docs/implemented/v0_6_0/v0_6_0_document_generation.md) | [Features](design_docs/implemented/v0_6_0/features.md) | [Verification](design_docs/implemented/v0_6_0/verification_loop.md)

## 0.5.0 — Spec Coverage & Benchmarks

- ECMA-376 spec coverage audit — 19 gaps closed across Rounds 1-3
- OmniDocBench integration (Text ED 0.183, Table TEDS 0.871)
- Large file performance — DOCX/PPTX/XLSX within tier limits
- Design docs: [Spec Audit](design_docs/implemented/v0_5_0/spec_coverage_audit.md) | [External Benchmarks](design_docs/implemented/v0_5_0/external_benchmarks.md) | [Large File Perf](design_docs/implemented/v0_5_0/large_file_performance.md)

## 0.3.0 — Parser Coverage & Format Expansion

- 13 format parsers (DOCX, PPTX, XLSX, CSV, TSV, Markdown, HTML, EPUB, ODT, ODP, ODS, EML, MBOX)
- All parsers in pure AILANG (zero runtime dependencies)
- 53 golden benchmark files at 100% baseline
- AILANG eval module — 8 structural checks with contracts
- ODT/ODP/ODS native parsing — strategic gap, nobody else does this
- Design docs: [Format Expansion](design_docs/implemented/v0_3_0/format_expansion.md) | [Parser Coverage](design_docs/implemented/v0_3_0/v0_3_0_parser_coverage.md) | [Eval](design_docs/implemented/v0_3_0/ailang_benchmark_eval.md)

## 0.1.0 — Initial Release (March 2026)

- Deterministic Office parsing (DOCX, PPTX, XLSX)
- AI-powered PDF extraction via pluggable models
- 18 golden benchmarks at 100% baseline
- Comment extraction, track changes, headers/footers
- PDF benchmark infrastructure with multi-model support
- Competitor adapter framework (Docling, LlamaParse, Unstructured)
- Design doc: [Implementation Report](design_docs/implemented/v0_1_0/v0_1_0_implementation_report.md)
