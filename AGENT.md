# AILANG Parse — Universal Document Parsing

## Why Use AILANG Parse

You need one tool for every document format. AILANG Parse parses **16 input formats** into **4 structured output formats** — and generates documents in **9** — Office documents in 11ms, PDFs and images via AI, audio and video transcription. No format-specific libraries. No separate OCR pipeline. No inconsistent output schemas.

Every format returns the same block structure: headings, tables, lists, images, sections. Your downstream code handles one schema regardless of whether the input was a DOCX, a scanned PDF, or a video recording.

**Parse anything. Get consistent structure. Move on.**

**For AI agents using the hosted service:** fetch <https://www.sunholo.com/ailang-parse/llms-full.txt> for a single-request reference covering the hosted MCP endpoint, RFC 8628 device authorization flow, and all 7 MCP tools.

## Quick Start (CLI)

```bash
# Install AILANG CLI first: https://github.com/sunholo-data/ailang
# Then:
git clone https://github.com/sunholo-data/ailang-parse.git
cd ailang-parse

# Parse Office documents (deterministic, instant)
./bin/docparse data/test_files/sample.docx

# Parse with AI (PDF, images)
GOOGLE_API_KEY="" ./bin/docparse document.pdf --ai gemini-3.5-flash-lite

# Convert between formats
./bin/docparse report.docx --convert output.html

# Generate documents from prompts
ailang run --entry main --caps IO,FS,Env,AI --ai gemini-3.5-flash-lite \
  docparse/main.ail --generate report.docx --prompt "Q1 sales report with tables"
```

## Installed shims: `docparse` and `docparse-pdf`

`ailang install sunholo/ailang_parse` gives you two commands, no clone needed.
`docparse` handles every deterministic format (DOCX, PPTX, XLSX, ODT, ODP, ODS,
HTML, MD, CSV, EML, EPUB, RTF, …) with `IO,FS,Env` — no subprocess rights.
`docparse-pdf` is the same parser with `Process` added, for the local PDF
backends, which run the bundled Python adapter (`assets/pdf_backends/`) through
`uv run`:

```bash
DOCPARSE_PDF_BACKEND=liteparse docparse-pdf scan.pdf --convert out.md
```

- `pdftotext` (default tier) needs poppler on PATH.
- `docling` / `liteparse` run through `uv run --no-project --with <backend>`,
  an ephemeral environment in uv's cache holding only that backend; first use
  needs network once, later runs reuse the cache.
- AI parsing (`--pdf-backend ai`, `describe`, `summarize`) stays a deliberate
  opt-in through the full `bin/docparse` wrapper with `--ai` — neither shim
  carries the AI capability, so a local-policy "never send the PDF to Gemini"
  rule is enforced by the shim's own capability set.

## Email attachments need the second pass: `--deep` / `deep: true`

EML/MBOX parsing is deliberately two-pass. The first pass is pure and
deterministic: it preserves PDF and Office attachment bytes as base64
`attachment-data` blocks, but it cannot extract their text — reading a PDF
attachment means running the PDF backend ladder, which shells out. The second
pass does that, and it is one parameter away:

- **CLI**: `docparse message.eml --deep` (batch runs: `DOCPARSE_DEEP=1`)
- **Hosted API**: `"deep": true` on the parse request
- **stdio MCP / `parseDocumentPure`**: not available in-process (no Process
  capability in the embedder's caps) — use the CLI or the hosted API

A shallow parse that leaves deep-parseable attachments unresolved says so in
the outcome's `warnings` (which attachment, and how to run the second pass)
on every output surface, so "attachments preserved and recoverable" is never
the only signal. Image attachments are preserved as bytes but never parsed —
`--deep` leaves their data blocks untouched — and `--no-attachment-data`
omits the base64 entirely while keeping `attachment-meta`.

## Using it from another AILANG package

Add the dependency, then import through `pkg/sunholo/ailang_parse/...`. The
bare names that `[exports]` lists (`docparse/services/...`, this package's
`module_prefix`) also resolve, but the `pkg/` form names exactly one package.
The bare form is resolved by prefix: if two of your dependencies ever declare
the same `module_prefix`, the loader tries each, and the bare import no longer
says which package you meant. Use `pkg/`.

```ailang
import std/io (println)
import std/result (Ok, Err)
import pkg/sunholo/ailang_parse/services/markdown_parser (parseMarkdown, parseMarkdownMeta)
import pkg/sunholo/ailang_parse/services/docx_generator (generateDocxWithReferenceResult)

func letter(md: string, out: string, letterhead: string) -> () ! {IO, FS} {
  let doc = {format: "markdown", filename: "letter.md",
             metadata: parseMarkdownMeta(md), blocks: parseMarkdown(md)};
  match generateDocxWithReferenceResult(doc, out, letterhead, 0, "") {
    Ok(msg) => println(msg),       -- "Generated DOCX: out.docx (reference doc applied, ...)"
    Err(why) => println(why)       -- the bare reason; nothing was written
  }
}
```

Every file-writing generator has a `Result[string, string]` form:
`generateDocxResult`, `generateDocxWithReferenceResult`, `generateXlsxResult`,
`generatePptxResult`, `generatePptxWithReferenceResult`, `generateOdtResult`,
`generateOdtWithReferenceResult`, `generateOdpResult`, `generateOdsResult`.
`Err` carries the reason without a prefix, and a failure writes no file. The
older string forms (`generateDocx`, ...) are unchanged: they return the same
success message, or `"Error generating DOCX: <reason>"` on failure, which a
caller would have to string-match. Prefer the `Result` forms.

The markdown parser and these generators need only `FS`.

## Reference-doc furniture: header text, page markers, heading levels

`--reference-doc` keeps a template's headers and footers **verbatim**. For a
one-off template that is right; for a house letterhead reused across many
documents it usually is not. Three CLI flags (all `.docx` output, all requiring
`--reference-doc`) rework the template's furniture without forking it:

```bash
docparse annex.md --convert annex.docx --reference-doc letterhead.docx \
  --header-sub "STATEMENT OF WORK=JANUARY FOCUS" \
  --header-sub "2025=2026" \
  --page-fields \
  --heading-map shift-up
```

- **`--header-sub "OLD=NEW"`** (repeatable, applied in the order given) replaces
  text in the template's header/footer parts. A find may span the runs of one
  paragraph (Word splits phrases across runs freely) but never two paragraphs,
  and only `<w:t>` text changes — formatting, logos and field codes stay exactly
  as the template wrote them. The replacement may be empty (deletes the text).
- **`--page-fields`** converts a literal `N(M)` / `(M)` page marker in a header
  or footer run into live `PAGE` / `NUMPAGES` fields (`fldSimple`, cached to the
  marker's own digits, keeping the marker's run formatting), so a document that
  outgrew the template's hardcoded page count stops reporting it. Only a run
  whose text is exactly the marker is converted.
- **`--heading-map`** remaps markdown heading levels to Word paragraph styles:
  `--heading-map shift-up` (1=Title, 2=Heading1 … 6=Heading5) or explicit pairs
  like `--heading-map "1=Title,2=Heading1"`. Applied to the generated body's
  headings only; any non-empty Word paragraph style name works, including
  custom style ids the template defines.

From a package, the same behaviour is available programmatically:
`generateDocxWithOptionsResult(doc, out, ref, section, tableStyle, opts)` takes
a `DocxRefOptions` record (`headerSubs` / `pageFields` / `headingMap`);
`generateDocxWithReferenceResult` is that function with default options. With
none of the options set, carried parts go through byte-for-byte exactly as
before. The CLI validates shape (`OLD=NEW`, `LEVEL=STYLE` with level 1-6) and
errors before any file is written if a flag is malformed, used without
`--reference-doc`, or aimed at non-DOCX output.

## In-place DOCX editing: `--edit`

"Clean up the counterparty's last version for signature" — a 2-char typo split
across runs, a stale status line, comments to remove, tracked changes to
resolve, a header that still says DISCUSSION DRAFT — is the common
legal/commercial task where reformatting is unacceptable. Markdown round-trips
regenerate every paragraph and lose the counterparty's own formatting; hosted
editing sends the document off-machine. `--edit` does it locally against the
original package:

```bash
docparse contract.docx --edit final.docx \
  --accept-changes \
  --body-sub "xtagreed=agreed" \
  --header-sub "DISCUSSION DRAFT=FOR SIGNATURE" \
  --strip-comments
```

- **`--edit OUT.docx`** names the OUTPUT; the input is never modified, so a
  failed edit can never have damaged the original.
- **`--body-sub OLD=NEW`** (repeatable, applied in the order given) replaces
  text in `word/document.xml` — body paragraphs and table cells included. The
  matcher is the reference-doc `--header-sub` matcher: a find may span the
  runs of one paragraph, never two, and only `<w:t>` text changes —
  formatting, drawings and field codes stay exactly as they were.
- **`--header-sub OLD=NEW`** in edit mode applies the same matcher to the
  input document's header and footer parts (no `--reference-doc` involved).
- **`--strip-comments`** removes the comment anchors, the `word/comments*.xml`
  and `word/people.xml` parts, their relationship entries and their
  content-type overrides — all together, because a dangling reference is what
  makes Word refuse a package outright.
- **`--accept-changes` / `--reject-changes`** resolve `w:ins` / `w:del` /
  `w:moveFrom` / `w:moveTo` (accept keeps insertions and removes deletions;
  reject does the opposite, restoring deleted text as visible `w:t`).
  Formatting history (`w:rPrChange` / `w:pPrChange`) is dropped on accept and
  restored to the original formatting on reject; structural markers (section
  or table revision markers, move ranges, deleted paragraph marks) are
  dropped rather than structurally resolved — visible in the report, not
  silent.
- **`--sub-all`** allows a substitution to replace EVERY occurrence. Without
  it, a find matching 0 or more than 1 times fails the edit.

Every op prints a per-op report (`body-sub "xtagreed" -> "agreed": 2 matches,
paragraph 1`), and ANY op that matched nothing — or hit the multi-match guard
— exits non-zero with NOTHING written: a silent no-op on a contract is the
dangerous failure, and a caller that gets a file back can trust that every
listed op happened. Everything the ops do not touch — styles, numbering,
rsids, headers, media, embedded fonts — is copied byte-for-byte.

Programmatically: `editDocx(inputPath, outputPath, ops, subAll)` in
`docparse/services/docx_edit` takes an `[EditOp]` (`BodySub`, `HeaderSub`,
`StripComments`, `AcceptChanges`, `RejectChanges`) and returns
`Result[[EditReport], string]`; `Ok(reports)` with a failed report means
nothing was written. Needs only `FS`.


## SDKs

```bash
pip install ailang-parse          # Python
npm install @ailang/parse         # JavaScript/TypeScript
go get github.com/sunholo-data/ailang-parse-go  # Go
```

## What You Get

| Capability | Formats | Speed |
|------------|---------|-------|
| **Office parsing** | DOCX, PPTX, XLSX, ODT, ODP, ODS | 11ms deterministic |
| **Web/text parsing** | HTML, Markdown, CSV, EPUB, EML | 5-15ms deterministic |
| **PDF parsing** | PDF (text + scanned) | AI-powered, any model |
| **Image parsing** | PNG, JPG, GIF, TIFF, WebP | AI-powered, any model |
| **Audio transcription** | MP3, WAV | AI-powered |
| **Video transcription** | MP4 | AI-powered |
| **Document generation** | DOCX, PPTX, XLSX, ODT, ODP, ODS, HTML, MD, QMD | Instant |

Office parsing preserves structural details competitors miss: track changes, comments, merged cells, headers/footers, footnotes, text boxes, speaker notes. These aren't extras — they're the data your users created.

## Block Types

All formats return the same block structure:

| Block Type | Description |
|-----------|-------------|
| `Text` | Paragraphs with style metadata |
| `Heading` | H1-H6 with level |
| `Table` | Rows and cells with merge info |
| `Image` | Binary data + MIME type + optional AI description |
| `Audio` | Audio content + transcription |
| `Video` | Video content + transcription |
| `List` | Ordered/unordered items |
| `Section` | Named containers (slides, sheets, chapters) |
| `Change` | Track changes (insertions, deletions) |
| `Link` | Hyperlink with text, href and title |
| `Comment` | Review comment with author, date, anchor and thread parent |

## Authoring comments and track changes from the CLI

`Change` and `Comment` blocks have always been part of the parse schema; two
paths now author them into real Office markup — no second toolchain needed.

**Blocks JSON input.** A parse-output JSON file (`{"document": {"blocks":
[...]}}`, `{"blocks": [...]}`, or a bare block array) passed as the input is
loaded instead of parsed, so the same file that records what a document
contains can produce one:

```bash
# contract.json carries Change and Comment blocks in the parse schema
docparse contract.json --convert contract.docx
docparse budget.json   --convert budget.xlsx    # comments anchored to cells
docparse deck.json     --convert deck.pptx      # comments pinned to slides
```

Only a `.json` that loads as a block list with at least one block is read
this way. Any other `.json` (data, config, an API response) is parsed as text,
as it always was.

A `change` block becomes real `<w:ins>`/`<w:del>` revision markup in DOCX
(`changeType` `"insert"`/`"delete"`, with `author` and W3CDTF `date`). A parsed
move (`move-from`/`move-to`) is written as a delete/insert pair: text and author
survive, the link between the two halves does not.

A `comment` block becomes a real comment:

- **DOCX**: a comment range plus `word/comments.xml`.
- **XLSX**: a cell note (`xl/commentsN.xml` + legacy VML shape) on the cell its
  `anchorText` names (`"B5"` or `"B5: cell value"`). It pins to the sheet it is
  in, or follows: inside a `sheet` section, in a `comment` section after it (the
  parse-output shape), or right after a table. A sheet section's name becomes
  the sheet name, and its leading name heading is not written as a row, so the
  table starts at A1 and refs land where they came from. A cell holds one note:
  later comments on the same cell join it as `"Author: text"`. A comment with no
  sheet or table to pin to stays a text row.
- **PPTX**: a slide comment (`ppt/comments/commentN.xml` +
  `ppt/commentAuthors.xml`) on the slide it belongs to: the slide section it
  follows (parse-output shape), or in a flat document, the slide its block
  lands on.

Every other block type and field is optional and defaults the way the parse
side writes them; unknown block types are skipped, not fatal.
`benchmarks/check_authoring.py` (verify_generated L8) parses each authored file
back and checks the comments and changes survive.

**CriticMarkup in Markdown.** The parser reads the CriticMarkup convention
(<https://criticmarkup.com>) inside paragraphs, so plain Markdown can carry
revisions with no docparse-specific syntax:

```markdown
The fee is {--10000--}{++12000++} {>>confirm with client<<} net.
```

`{++inserted++}` stays in the paragraph and yields a `Change(insert)`;
`{--deleted--}` leaves the paragraph and yields a `Change(delete)`; `{>>comment<<}`
leaves the paragraph and yields a `Comment` anchored to the surrounding text.
Convert as usual: `docparse review.md --convert review.docx`. The existing
blockquote comment/track-change readback is unchanged and still wins when both
are present.

## AI Configuration

AILANG Parse uses AILANG's AI effect — any model AILANG supports works:

```bash
./bin/docparse scan.pdf --ai gemini-3.5-flash-lite          # Google (default; fast)
./bin/docparse scan.pdf --ai granite-docling           # Local Ollama (free)
./bin/docparse scan.pdf --ai claude-haiku-4-5          # Anthropic
```

AI usage is bounded by capability budgets (`AI @limit=30`), so costs are predictable.

## Why One Schema Matters

Splitting parsing across multiple libraries means multiple output schemas, multiple failure modes, and format-specific handling scattered through your codebase. AILANG Parse eliminates that. A DOCX and a scanned PDF return the same block structure. Your extraction logic, your summarization pipeline, your RAG chunking — they all work on one schema.

Deterministic formats (Office, HTML, CSV) return **identical output every time** — same input, same blocks, byte-for-byte. AI-powered formats (PDF, images, audio, video) return the same schema with model-dependent content.
