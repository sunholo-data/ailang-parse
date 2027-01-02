# Preserve Office table values and column positions

status: PROPOSED — awaiting Mark's approval

I reproduced these cases with AILANG v1.10.3 on 35c293c using temporary
copies of fixtures in `data/test_files/`. After editing the XML inside
each ZIP, run the following from the repository root with the copy's path.

```sh
ailang run --entry main --caps IO,FS \
  --args-json '{"input":"probe.docx","outDir":"out"}' docparse/services/convert_local.ail
```

## 1. Keep nested DOCX rows and cells inside their parent cell

In `sample.docx`, replace the body with a three-column table headed
`ID | City | Total` and one row `X | Lima | 12`. After the Lima paragraph
insert a one-cell table containing `InnerToken`, then an empty paragraph.
Markdown repeats the value three times and moves the total to a fourth column.

```text
| X | Lima<br>InnerToken<br> | InnerToken | 12 |
| InnerToken |
```

**Scope.** In `docparse/services/docx_parser.ail:1261,1281`, stop row and
cell discovery at nested table boundaries. Keep the existing flattening
of nested text inside the containing cell.

**Acceptance.** One data row has three cells, with Lima and one InnerToken
in City and 12 in Total. A flat table with the same headers is unchanged.

## 2. Honor omitted leading columns in DOCX

In the same three-column layout without nesting, add a row with
`<w:trPr><w:gridBefore w:val="1"/></w:trPr>` followed by just two cells,
Oslo and 42. The converter emits `| Oslo | 42 |`, placing the city under
ID and the amount under City.

**Scope.** In `docparse/services/docx_parser.ail:1280–1283`, account for
the row offset before parsing physical cells. Bound padding by the declared
table grid width to avoid excessive allocation on malformed input.

**Acceptance.** Markdown emits `|  | Oslo | 42 |`. A following complete
row stays aligned. Missing, negative and oversized offsets are handled safely.

## 3. Preserve every visible run in XLSX inline strings

In `pandoc_basic.xlsx`, replace A2 in `xl/worksheets/sheet1.xml` with

```xml
<c r="A2" t="inlineStr"><is><r><t>North</t></r><r><rPr><b/></rPr><t>East</t></r></is></c>
```

The Person column reads `North`. Formatting part of a name silently
truncates the exported value.

**Scope.** Replace the first-text lookup in
`docparse/services/xlsx_parser.ail:1188–1193` with ordered extraction of
direct text and visible run text. Exclude phonetic annotations (`rPh`).

**Acceptance.** A2 reads `NorthEast`. Keep spaces marked with
`xml:space="preserve"`, plain inline strings and empty cells intact.
A Japanese base string with a phonetic guide exports only the base text.
