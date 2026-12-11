# Design Doc: One embedded-document resolver for every container format (v0.70.0)

**Status**: Planned
**Date**: 2026-12-10
**Author**: Mark + Claude
**Target**: v0.70.0 (`[release] kind = "feature"`)
**Priority**: P1
**Dependencies**: v0.69.0 (PPTX embedded packages, `pptx_package.ail`)

## Problem

A document inside a document is a general shape. Today, three separate code paths handle it, each in its own way, and every other container drops the inner document silently.

| Path | Today | Section kind | Temp file | Depth |
|---|---|---|---|---|
| EML/MBOX attachments (`orchEmlResolveOneBlock`) | DOCX, XLSX, PPTX, PDF | `attachment` | `/tmp/ailang_email_attach_${counter}.ext` | 1 |
| ZIP `--deep` (`orchZipDeepEntries`) | every deterministic format | `archive-entry` | `/tmp/docparse-zip-${idx}.ext` | 1 (nested ZIP refused) |
| PPTX embeddings (`pptx_package`, v0.69.0) | `.xlsx`/`.docx` behind charts and OLE objects | `embedded` | `/tmp/docparse-embedded/<sha(path)>-<sha(bytes)>-idx` | 1 |

Problems with the current state:

- **Temp-name races.** The EML and ZIP paths derive temp names from a walk counter, so two concurrent parses on one host (the API runs `concurrency=80`) can write and delete each other's files. Only the PPTX path uses content-hashed names.
- **No recursion and no shared budget.** A PPTX attached to an email is parsed by `parsePptxWithEmbedded`, but a DOCX attached to an email that itself embeds a workbook is not followed. There's no depth cap and no total-bytes cap across one parse, only per-path ones.
- **Silent drops.** None of the following has any embedded-object handling (0 matches for `embeddings`, `oleObj`, `c:chart`, `draw:object`, `EmbeddedFile` in their parsers):
  - **DOCX:** native Word charts (`word/charts/chartN.xml` and the workbook behind them), OLE objects (`word/embeddings/*`), `altChunk` imports. A Word chart vanishes without even a placeholder.
  - **XLSX:** charts (`xl/charts/`, with cached series and titles) and OLE objects (`xl/embeddings/`).
  - **ODT/ODP/ODS:** `draw:object` sub-documents (`Object 1/content.xml`), i.e. embedded charts and spreadsheets.
  - **PDF:** embedded files (`/EmbeddedFiles`, e.g. the XML invoice inside ZUGFeRD/Factur-X).

## Design

### D1. One module: `docparse/services/embedded_doc.ail` (FS, CLI-only)

```
export func parseEmbeddedBytes(ctx: EmbedCtx, name: string, bytes: Bytes) -> [Block] ! {IO, FS, Process}
export func resolveEmbedded(ctx: EmbedCtx, container: string, blocks: [Block]) -> [Block] ! {IO, FS, Process}
type EmbedCtx = { owner: string, depth: int, maxDepth: int, budget: int, projectRoot: string }
```

- **Temp files:** named `<sha256(owner)[:16]>-<sha256(bytes)[:16]>-<idx>.part`, then renamed to the real extension. This is the v0.69.0 scheme, now used by every path. The file is removed after parsing, including on error.
- **Dispatch by extension:** one table, recursive, and it lives in this module. The container parsers it calls are leaf parsers (`parseDocx`, `parseXlsxWithWarnings`, `parsePptx`, the ODF parsers, the PDF ladder), so there is no import cycle. Recursion is `parseEmbeddedBytes → leaf parser → resolveEmbedded → parseEmbeddedBytes` within this one module.
- **Caps:**
  - `maxDepth` = 3. Anything deeper becomes a placeholder `[Embedded <name>: nesting limit]`.
  - `budget` = 64 MiB of decoded bytes across the whole parse.
  - The existing per-entry (32 MiB) and per-anchor (16) caps.
  - Nested ZIP stays refused, as the zip-bomb guard.
- **Policy:** never `exit()`. An inner document that can't be read becomes a warning block inside its own section, as the EML path already does.

### D2. Anchors: parsers emit placeholders, the resolver fills them

The leaf parsers stay pure and FS-only. Where they meet an embedded part, they emit an **empty placeholder** at the exact place it occurs:

```
SectionBlock{kind:"embedded", name:"<zip path of the part>", blocks:[]}
```

`resolveEmbedded` then walks the tree, reads each placeholder's part from the container, and fills it in. `name` becomes the part's basename. An unfilled placeholder (unknown kind, over cap) gets a single explanatory text block, so nothing is silent.

This is how slide images already work: the parser puts the ZIP path in `ImageBlock.title` with `data=""`, and `pptxResolveSlideImages` fills them in. v0.69.0's PPTX path (anchor = slide, appended) migrates to it. Per format:

| Format | Where the placeholder goes | What it points at |
|---|---|---|
| PPTX | the `graphicFrame` holding the chart or OLE object, inside its slide | chart rels → `/package`; slide rels → `/package`/`/oleObject` |
| DOCX | the paragraph holding `w:drawing/…/c:chart` or `w:object/o:OLEObject`; `w:altChunk` in body order | `word/_rels/document.xml.rels` → chart part → its rels; `altChunk` → `aFChunk` part |
| XLSX | after the sheet's table, in drawing order | `xl/worksheets/_rels` → drawing → drawing rels → chart / embeddings |
| ODT/ODP/ODS | the `draw:frame` holding `draw:object` | `xlink:href="./Object 1"` → `Object 1/content.xml` parsed as an ODF body |
| PDF | after the last page | `/EmbeddedFiles` name tree (separate phase, see Phasing) |

**Charts in DOCX and XLSX** reuse `parsePptxChartXml` as it is. DrawingML charts are the same schema in all three OOXML formats. It moves to `ooxml_chart.ail` and becomes the text of the placeholder (series and categories), with the workbook behind the chart nested beneath it.

### D3. Compatibility of section kinds

`attachment` and `archive-entry` are existing JSON contracts that SDK users branch on. They stay as they are, and `embedded` joins them. What changes is the shared machinery, not the output shape. A provenance field is a later, separate decision (it would need a Block ADT change and an SDK release).

### D4. Browser parity

`embedded_doc` needs FS, so it stays CLI-only. The browser does the same work in `wasm-demo.js` (JSZip on the inner bytes → the existing `parseXlsxZip`/`parseDocxZip`/`parsePptxZip`), with one generic `parseEmbeddedPackage(kind, bytes, depth)` and the same caps. The pure helpers (`pptxPartRelsPath`, `pptxResolvePartTarget`, `pptxEmbeddedPackageTargets`) are OPC-generic. They move to `opc_rels.ail` under neutral names and are re-exported for the browser.

## Phasing

1. **`embedded_doc.ail` + migration.** EML, ZIP `--deep` and PPTX go through it. This fixes the temp races and adds depth 3 and the shared budget. No new formats yet, and output stays byte-identical on the office suite (the gate).
2. **DOCX:** in-place charts (cache text), chart workbooks, OLE `.xlsx`/`.docx`/`.pptx`, `altChunk`.
3. **XLSX:** charts and OLE objects.
4. **ODF:** `draw:object`.
5. **PDF:** `/EmbeddedFiles`. This is the largest phase, because the native PDF reader has to walk the name tree. It may ship as a separate release.

## Verification

- **Fixtures:** one generated fixture per phase (in the style of `check_pptx_integrity.py`). Each has a token that exists **only** in the inner document, plus a recursion fixture: an EML → DOCX → embedded XLSX with a depth-4 chain that must stop at 3 with a placeholder.
- **Must fail on the old code:** every new check fails on v0.69.0. This is the same rule as #218, where pre-fix code failed 11 checks.
- **Race:** two concurrent parses of the same EML/ZIP on one host both produce complete output. This needs a test that can fail on the counter-based names.
- **Office suite, roundtrip, verify_generated, failure_check:** unchanged. Goldens change only for files that really contain embedded objects, and each such golden diff is reviewed.
- **Browser:** a Playwright case per new format, plus the module-budget gate (`markdown_writer` is at 88.9k of 100k, so new rendering goes in a new module, not there).
