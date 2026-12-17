# Design Doc: XFA PDF forms — read the form, then fill it (v0.74.0)

**Status**: In progress — phases 1 (read, `--form-schema`) and 2 (fill) implemented on `feat/xfa-forms`; see *Implementation notes*
**Date**: 2026-12-17
**Author**: Mark + Claude
**Target**: v0.74.0 (`[release] kind = "minor"`: new parse output for XFA PDFs, two new flags)
**Dependencies**: `docparse/services/pdf_pages.ail` (cross-reference and object-stream reader),
`std/deflate` (FlateDecode), `std/xml`
**Related**: [form_filling.md](../unscheduled/form_filling.md) — the general form-field design.
That doc lists XFA as a non-goal. This doc reverses that for XFA specifically, for the reason below.

## Problem

A real insurer health declaration (a Danish pension insurer's form, sent to a customer as a PDF)
parses to two blocks today:

```
The document you are trying to load requires Adobe Reader 8 or higher. ...
For information on how to install Adobe Reader ...
```

That text is the *placeholder page* every dynamic XFA form carries for viewers that do not
understand XFA. The real form — 3,620 fields, about 450 questions with conditional follow-ups —
lives as XML packets inside the PDF's `/AcroForm /XFA` entry. docparse returns the placeholder with
no hint that anything is missing, so a caller (or an agent) concludes the PDF has no content.

XFA is deprecated in PDF 2.0, but it is far from gone: Scandinavian insurance and pension forms,
government forms (US IRS/USCIS historically, many EU agencies) and bank forms built in Adobe
LiveCycle are still sent out as dynamic XFA. The only filler for them is Adobe Reader. Being the
tool that reads — and fills — them without Adobe is a real differentiator, and the parts needed
(PDF object reading, inflate, XML) already exist in the stack.

## What the stress-test form looks like

Measured on the real file (kept locally, **not** committed — see Test corpus):

| Property | Value |
|---|---|
| File | 1.38 MB, PDF 1.7, xref stream + object streams, one placeholder page |
| XFA packets | preamble, config, template (7.0 MB XML), localeSet, datasets (474 KB), connectionSet, xmpmeta, postamble |
| Fields | 3,620: textEdit 3,227, checkButton 2,265 (counting exclGroup members), numericEdit 10, button 10, imageEdit 3, dateTimeEdit 2 |
| Binding | 2,162 explicit `bind match="dataRef" ref="$...."`, 2,667 `match="none"` (not saved), rest by name |
| Repeating subforms | 31 with `occur max="-1"` |
| Conditional display | ~23,700 `presence` settings, flipped by JavaScript on Ja/Nej clicks |
| Script-computed fields | `fld_CheckSum32` (built from global data by script) |
| Submission | `btn_Submit` posts to the insurer's URL |
| `std/xml` on the template | parses in < 1 s, 235 MB RSS |

## Goals

1. **Detect.** Any PDF with an `/XFA` entry is recognised as an XFA form; the parse says so
   instead of silently returning the placeholder.
2. **Read.** Parse the template + datasets into blocks in document order: headings and question
   text from `draw` elements, and one field per `field` / `exclGroup` with its SOM path, kind,
   caption, options and current value.
3. **Schema.** `--form-schema` prints the flat field list as JSON — the shape a caller (or an LLM)
   fills in.
4. **Fill.** `--fill values.json --out filled.pdf` writes values into the datasets packet and
   appends it as an incremental update. Everything else in the file is byte-identical.

## Non-goals

- **Rendering.** We do not lay out XFA. Adobe (and pdf.js) render from template + datasets.
- **Running form scripts.** No JavaScript/FormCalc. Consequences are reported, not hidden: fields
  whose value is set by a script (`calculate`, or written in an event script) are flagged
  `computed`; subforms hidden until a script shows them are flagged `conditional`.
- **Submitting.** The caller sends the filled file; we do not POST to the form's submit URL.
- **Signatures.** A form with a signed signature field is refused for fill (an incremental update
  would invalidate nothing, but changing data under a signature is not something to do silently).
- **Static XFA re-flattening.** For static XFA with AcroForm widgets we fill the datasets only;
  updating widget appearance streams is phase 3.

## Design

### Layer 1 — packets out of the PDF (`pdf_pages.ail`)

New export:

```ailang
export func pdfXfaPackets(pdfBase64: string) -> Result[[{ name: string, xml: string }], string]
```

catalog → `/AcroForm` (inline or reference; may sit in an object stream) → `/XFA`, which is
either a single stream reference or an array `[(name) N 0 R (name) N 0 R ...]`. Each stream is read
with the existing `pdfpgStreamBytes` / `pdfpgStreamLen` and inflated with `pdfpgInflate` when
`/FlateDecode`. Any other filter → Err naming the filter. `Ok([])` means "not an XFA form".

The array parser is a pure function with a contract (every returned ref is ≥ 0; names are
non-empty) so it is covered by `--prove`.

### Layer 2 — the form model (`pdf_xfa.ail`)

```ailang
export type XfaField = {
  path: string,       -- SOM path, e.g. form1.side1.sub_Kunde.fld_Navn[0]
  dataPath: string,   -- where its value lives in datasets ("" = not saved, bind none)
  kind: string,       -- text | number | date | checkbox | radio | choice | button | signature | image
  caption: string,    -- visible caption, whitespace-normalised
  options: [string],  -- radio/choice: "value=label" pairs; checkbox: on-value
  value: string,      -- current value from datasets ("" when empty)
  computed: bool,     -- has <calculate> or is written by a script
  conditional: bool   -- an ancestor subform starts hidden
}
```

Walk the template in document order. Names: unnamed subforms are transparent; named ones add a
SOM segment with an index for siblings of the same name. Data binding, implemented in this order:

1. `bind match="none"` → `dataPath = ""`.
2. `bind match="dataRef" ref="$.a.b"` → resolved against the *data scope* of the enclosing
   subform; `$record.` / `$data.` / `!` forms resolved from the root.
3. `bind match="global"` → first data node of that name anywhere.
4. Otherwise (normal/once) → scope + field name.

A subform's own `bind` moves the data scope for everything below it. This covers the stress-test
form's three patterns; anything we cannot resolve is reported, never guessed silently.

Draws and fields become blocks:

- `draw` with text → `TextBlock` (or `HeadingBlock` when the draw is a section title — heuristic:
  bold/large font in its `font` element). Rich text (`exData` XHTML) is flattened to text.
- `field` / `exclGroup` → `SectionBlock(kind: "form-field", name: path, blocks: [caption, value])`.
  This is the interim shape the repo used for comments before `CommentBlock` existed; consumers
  that ignore unknown section kinds keep working. A dedicated `FormFieldBlock` (per
  form_filling.md) replaces it when the DOCX form work lands, without changing `--form-schema`.

### Layer 3 — routing (`orchestrator.ail`)

Before text extraction, every PDF is checked with `pdfXfaPackets`. When packets exist:

- **dynamic XFA** (placeholder page, or `NeedsRendering true`) → the XFA blocks *are* the
  document; the placeholder text is dropped and a warning says so.
- **static XFA** (real page content plus XFA) → page text as today, plus the form fields appended
  as a section.

### Layer 4 — fill (`pdf_xfa_fill.ail`)

```ailang
export func xfaFill(pdfBase64: string, values: [(string, string)]) -> Result[{ pdf: string, report: FillReport }, string]
```

1. For each `(path, value)`, find the field in the model, check the value against its kind
   (checkbox/radio value must be one of `options`, number must parse), and set the data node at
   `dataPath`, creating missing intermediate nodes. **The datasets XML is edited as text**: tags
   are located with one regex scan, and only the targeted element's bytes change (see notes).
2. Deflate the datasets (`std/deflate.deflateZlib`), and append to the original bytes:
   one new stream object reusing the datasets object number, a classic xref section for it,
   and a trailer with `/Prev` pointing at the old xref. Original bytes are untouched —
   the cleanest guarantee that nothing else changed.
3. Report `filled`, `unknown` (no such path), `rejected` (value not allowed), `computed`
   (filled but a script will overwrite it), `conditional` (filled inside a section that starts
   hidden — the reader may not see it until they answer the gating question).

Values are keyed by SOM path; `--form-schema` output is exactly the key set.

### CLI

```bash
docparse form.pdf                          # XFA blocks instead of the placeholder
docparse form.pdf --form-schema            # JSON field list
docparse form.pdf --fill answers.json --out filled.pdf
```

## Test corpus

The stress-test form says *Eftertryk/efterligning ikke tilladt* and this repo is public, so it is
**never committed**. It is run locally by `benchmarks/pdf/xfa_local_check.sh` when
`DOCPARSE_XFA_LOCAL` points at a directory of real XFA forms, and skipped otherwise.

Committed fixtures are synthetic, generated by a script in the repo so they are reproducible:

- `xfa_dynamic_min.pdf` — placeholder page, packets as an array, object-stream catalog,
  text/checkbox/radio/number/date fields, one `dataRef` bind, one `bind none`, one hidden subform,
  one `calculate` field, one repeating subform with two instances.
- `xfa_single_stream.pdf` — `/XFA` as one stream, classic xref table.
- `acroform_plain.pdf` — AcroForm without XFA, must produce `Ok([])` and parse as today.

## Test plan

- **Contracts** on the pure parts (XFA array parser, SOM path builder, `$.` ref resolver) — `--prove`.
- **Inline tests** for kind mapping, caption flattening, binding order.
- **Read** golden: synthetic fixtures → expected `--form-schema` JSON.
- **Round-trip**: fill every field of the synthetic form → re-parse → every value reads back; the
  first N bytes of the output equal the input exactly.
- **Viewer check** (local, optional): the filled synthetic file opened in pdf.js renders values.
- **Stress**: the real form parses with ≥ 3,000 fields and every caption non-empty for visible
  fields; fill of a 20-answer JSON round-trips.
- The four standard gates (office suite 100%, roundtrip, verify_generated, failure_check).

## Phasing

1. **Detect + packets + read + `--form-schema`.** Fixes the silent-placeholder bug on its own.
2. **Fill** with the incremental update and the report.
3. **Static XFA widgets**: update AcroForm `/V` and appearance streams alongside datasets.
4. **AcroForm-only forms** via the same field model (closes form_filling.md phase 3).

## Open questions

1. `HeadingBlock` heuristic for draws — font size threshold vs. subform nesting depth. Decide
   against the stress form once the read path works.
2. Should `--fill` accept captions as keys when unique? Friendlier for humans, ambiguous for
   repeated captions ("Hvornår (måned/år)?" appears dozens of times). Start with paths only.
3. pdf.js renders XFA from datasets on open; does Adobe also re-merge datasets, or does it trust a
   cached layout? XFA 3.3 says datasets win for dynamic forms; to be confirmed with a real Adobe
   open of a filled file before calling fill "done".

## Implementation notes (2026-12-17)

What the real form taught us, beyond the plan above:

- **"Conditional" is mostly script-driven.** Static `presence="hidden"` covered 520 fields; the
  real gating is in `initialize` scripts (`sub_Sp1a_ja.presence = "hidden"`). Names an on-open
  script hides (initialize, docReady, ready, layoutReady, calculate, pre*) now count, giving 2,431
  of 2,614 — correct for this form: question 1 gates 1a–1p and each has its own `_ja` follow-up.
  The same scan finds fields a script sets (`computed`). It is name-based: a script that hides an
  object only under some condition still marks it conditional, which is the right default for a
  filler (the report says "answer the question that opens it too").
- **Notices for viewers without JavaScript** ("Blanketten fungerer ikke ...") are hidden by an
  initialize script, so they land in conditional sections rather than being dropped.
- **Embedded floating fields** (`<span xfa:embed="#id"/>` in rich text) carry text a script fills
  in ("de sidste 3 år"); they render as `[name]` so the gap is visible instead of silent.
- **Field context.** Ja/Nej groups have no caption; the question is a sibling `draw`. Each field
  carries `context`: the last three texts drawn in its named section.
- **std/xml does not round-trip namespaces**: `xmlns:xfa="u"` serialises as `xfa="u"` and a
  default `xmlns` is dropped. Hence the text-surgical datasets edit, which is also the better
  design for a legal form (minimal diff). Reported upstream.
- **std/regex `RegexMatch.groups`** holds the whole match at index 0, then the captures (the
  docs say "capture groups"). Reported upstream.
- **Verified on the real form**: original 1,380,101 bytes identical after fill; poppler and pypdf
  (strict) follow the update and read the new datasets with namespaces intact; docparse reads the
  values back. Not yet verified: opening the filled file in Adobe Reader (open question 3).
