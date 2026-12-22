# Third-Party Licenses & Dependency Boundaries

This document separates AILANG Parse's Apache-2.0 core from optional backends, external system subprocesses, benchmark-only tooling, and vendored assets.

- **Repository copyright holder:** Holosun ApS (CVR 44324687, Denmark; trading as Sunholo — <https://www.sunholo.com/>)
- **Repository license:** Apache License, Version 2.0 ([LICENSE](LICENSE))
- **Notice file:** [NOTICE](NOTICE)

> **Chain-of-title note:** All versions of AILANG Parse — including `v0.63.0`–`v0.68.0`, which were retroactively relicensed from `FSL-1.1-ALv2` back to `Apache-2.0` by copyright holder Holosun ApS on 9 December 2026 — together with the client SDKs under `sdks/`, the Word proposal templates under `docs/templates/`, and the evaluation code under `benchmarks/officedocbench/`, are licensed under Apache-2.0. The Sunholo, Holosun, and AILANG names and logos are trademarks of Holosun ApS and are not granted under Apache-2.0.

---

## 1. Licensing Boundary Summary

| Layer | Components | License(s) | Linking / Runtime Relationship | Required for Office / Deterministic Parsing? |
|---|---|---|---|---|
| **Core parser, generator & CLI** | `docparse/`, `assets/bin/` | `Apache-2.0` | Pure AILANG; zero Python, zero GPL/LGPL | Yes |
| **AILANG registry dependencies** | `sunholo/external_backend`, `sunholo/gcp_auth`, `sunholo/a2ui`, `sunholo/logging`, `sunholo/gemini_files` (`ailang.toml` / `ailang.lock`) | `Apache-2.0` | First-party AILANG packages by Holosun ApS | Yes (per feature) |
| **Client SDKs** | `sdks/go/`, `sdks/js/`, `sdks/python/`, `sdks/r/` | `Apache-2.0` | Standalone HTTP/MCP API clients | Optional |
| **Word proposal templates** | `docs/templates/` (OOXML layouts & source) | `Apache-2.0` (logos excluded as trademarks) | Static document assets | Optional |
| **Optional Python backends** | `assets/backends-pyproject.toml` (`docling`, `liteparse`, `rapidocr-onnxruntime`, `pillow`) | `MIT`, `Apache-2.0`, `MIT-CMU` | Invoked as separate `uv run` subprocess via `assets/pdf_backends/adapter.py` | No (PDF layout/OCR & image OCR only) |
| **External OS CLI subprocesses** | `poppler` (`pdftotext`/`pdfinfo`/`pdftoppm`), `LibreOffice` (`soffice`), optional `LibreDWG` (`dwg2dxf`) | `GPL-2.0`/`GPL-3.0`, `MPL-2.0`, `GPL-3.0-or-later` | Executed strictly as separate OS binaries; **never linked and never bundled** | No (PDF / rendering / `.dwg` & legacy `.doc` conversion only) |
| **Benchmark & dev tooling** | `pyproject.toml` (`docparse-benchmarks`: `fpdf2`, `markdown-it-py`, `beautifulsoup4`, `jsonschema`) | `LGPL-3.0-only` (`fpdf2`), `MIT` | Benchmark/test runner only; **never imported by runtime** | No |
| **Optional competitor benchmark extra** | `pyproject.toml` `[project.optional-dependencies].competitors` (`unstructured` → transitive `pypandoc-binary`, `markitdown`, `kreuzberg`, `llama-parse`, etc.) | Mixed incl. `GPL-2.0-or-later` (`pypandoc-binary` bundles Pandoc) | Competitor comparison only; **never used at runtime** | No |

> **No PyMuPDF / fitz:** Neither `PyMuPDF` nor `fitz` appears anywhere in `pyproject.toml`, `assets/backends-pyproject.toml`, `uv.lock`, or runtime code.

---

## 2. Optional Python Backends (`assets/backends-pyproject.toml`)

These packages are installed only if the user explicitly runs `docparse --install-backends` or uses a local ML/OCR backend. They execute in a separate `uv run` Python subprocess and are not linked into AILANG Parse:

| Package | License | Purpose |
|---|---|---|
| `docling` | `MIT` | Local layout & scanned-PDF OCR fallback (`--pdf-backend docling`, `--image-backend local`) |
| `liteparse` | `Apache-2.0` | Fast font-size heading PDF backend (`--pdf-backend liteparse`) |
| `rapidocr-onnxruntime` | `Apache-2.0` | Offline PP-OCRv4 ONNX image OCR (`--image-backend rapidocr`) |
| `pillow` | `MIT-CMU` | Image loading & dimensions |

*Note:* When running from a git clone rather than an installed CLI prefix, `uv run` resolves the root benchmark `pyproject.toml` (which also carries the benchmark-only dependencies in §4). Installed CLI releases copy `assets/backends-pyproject.toml` into `<prefix>/pyproject.toml` for a lean backend-only environment.

Transitive dependencies observed in the development `.venv` include file-level weak-copyleft packages (`certifi` `MPL-2.0`, `pikepdf` `MPL-2.0`, `tqdm` `MPL-2.0 AND MIT`) and `pypdfium2` (`BSD-3-Clause`, `Apache-2.0`, and PDFium dependency licenses).

---

## 3. External System CLI Subprocesses (Not Linked, Not Bundled)

These tools are installed separately by the user via their OS package manager and invoked via process execution (`exec` / `runCommand`):

| Tool / Binary | Typical License | Where Invoked | Purpose |
|---|---|---|---|
| `poppler` (`pdftotext`, `pdfinfo`, `pdftoppm`) | `GPL-2.0` / `GPL-3.0` | `docparse/services/orchestrator.ail`, `assets/pdf_backends/adapter.py`, `docparse/services/document_render.ail` | Default text-layer PDF extraction, page count, PDF-to-PNG rendering |
| `LibreOffice` (`soffice`) | `MPL-2.0` | `docparse/services/document_render.ail`, `docparse/services/doc_backend_external.ail` | Optional Office-to-PDF rendering in `docparse-render` and optional legacy Word `.doc` (97-2003 OLE2) → `.docx` conversion |
| `LibreDWG` (`dwg2dxf`) | `GPL-3.0-or-later` | `docparse/services/orchestrator.ail` | Optional proprietary `.dwg` → ASCII `.dxf` conversion (otherwise `.dwg` is refused cleanly) |

Pure deterministic parsing of DOCX, PPTX, XLSX, ODT, ODP, ODS, HTML, Markdown, CSV, TSV, EPUB, EML, MBOX, LaTeX, RTF, ASCII DXF, IFC, STEP, FCStd, PLY, IDF, Akoma Ntoso, XML specs, ICS, and IES requires **none** of these external binaries.

---

## 4. Benchmark-Only Dependencies (`pyproject.toml`)

The root `pyproject.toml` (`docparse-benchmarks`) is for running test and benchmark suites only and is not distributed as the AILANG Parse runtime:

- `fpdf2` (`2.8.7`) — **`LGPL-3.0-only`** (core benchmark fixture generator dependency)
- `unstructured` (`competitors` optional extra) — transitively installs `pypandoc-binary`, which bundles the **`GPL-2.0-or-later`** Pandoc binary inside its wheel.
- `beautifulsoup4`, `markdown-it-py`, `jsonschema` — `MIT`.

---

## 5. Vendored Assets in Repository

All third-party assets committed to the repository are listed below with exact paths, copyrights, elected licenses, and canonical license-text locations:

| Asset Path | Component & Version | Copyright | License (SPDX) | License Text |
|---|---|---|---|---|
| `docs/vendor/jszip.min.js` | JSZip `v3.10.1` | Stuart Knightley (`2009–2016`) | `MIT` *(explicit election from MIT/GPLv3 dual license)* | [§7 MIT License](#mit-license) |
| *(embedded inside JSZip)* | pako | Andrey Tupitsin, Vitaly Puzrin | `MIT` | [§7 MIT License](#mit-license) |
| `docs/vendor/mammoth.browser.min.js` | Mammoth.js browser bundle *(version not stamped in minified file)* | Michael Williamson (`2013`) | `BSD-2-Clause` | [§7 BSD 2-Clause License](#bsd-2-clause-license) |
| `docs/vendor/firebase/firebase-app-compat.js`, `firebase-auth-compat.js` | Firebase JS SDK `v10.14.1` (`@firebase/app-compat 0.2.43`) | Google LLC | `Apache-2.0` | [LICENSE](LICENSE) |
| `docs/js/prism.min.js` | PrismJS `v1.29.0` | Lea Verou (`2012`) | `MIT` | [§7 MIT License](#mit-license) |
| `docs/wasm/wasm_exec.js` | Go WASM runtime shim | The Go Authors (`2018`) | `BSD-3-Clause` | [docs/wasm/LICENSE](docs/wasm/LICENSE) |
| `docs/wasm/ailang.wasm` | AILANG WASM runtime (pinned in `docs/wasm/.ailang-version`) | Holosun ApS (`2026`) + Go runtime | `Apache-2.0` + `BSD-3-Clause` | [LICENSE](LICENSE), [docs/wasm/LICENSE](docs/wasm/LICENSE) |
| `docs/templates/assets/fonts/Montserrat-Regular.ttf`, `Montserrat-Bold.ttf` | Montserrat fonts | The Montserrat.Git Project Authors (`2024`) | `OFL-1.1` | [docs/templates/assets/fonts/OFL.txt](docs/templates/assets/fonts/OFL.txt) |

---

## 6. Third-Party Test & Demo Fixtures

Benchmark annotations in `benchmarks/officedocbench/ground_truth/` are licensed under **CC-BY-4.0** (Copyright 2026 Holosun ApS). Evaluation code in `benchmarks/officedocbench/` is **Apache-2.0**.

Third-party sample documents under `data/test_files/` and `tests/fixtures/` retain their original upstream licenses (including `GPL-2.0-or-later` Pandoc and `MPL-2.0` LibreOffice test fixtures used solely in OfficeDocBench). Neither arXiv paper sources nor third-party scraped documentation pages are committed (arXivBench downloads on demand via `benchmarks/arxivbench/download_corpus.sh`), and website demo assets under `docs/assets/` contain zero `GPL-2.0` files. See [benchmarks/SOURCES.md](benchmarks/SOURCES.md) for the complete file-by-file inventory.

---

## 7. Embedded License Texts

### MIT License

Applies to:
- **JSZip v3.10.1** (`docs/vendor/jszip.min.js`) — Copyright (c) 2009-2016 Stuart Knightley `<stuart [at] stuartk.com>` *(explicitly elected over GPLv3 under JSZip's dual MIT/GPLv3 license)*
- **pako** *(embedded inside JSZip)* — Copyright (c) 2014-2017 Vitaly Puzrin, Andrey Tupitsin
- **PrismJS v1.29.0** (`docs/js/prism.min.js`) — Copyright (c) 2012 Lea Verou

```text
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### BSD 2-Clause License

Applies to:
- **Mammoth.js browser bundle** (`docs/vendor/mammoth.browser.min.js`) — Copyright (c) 2013 Michael Williamson

```text
Copyright (c) 2013, Michael Williamson
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

   * Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.
   * Redistributions in binary form must reproduce the above
copyright notice, this list of conditions and the following disclaimer
in the documentation and/or other materials provided with the
distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```
