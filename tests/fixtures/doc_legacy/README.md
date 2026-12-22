# Legacy Word `.doc` (Word 97–2003 OLE2) Test Fixtures

All binary `.doc` fixtures in this directory are real Microsoft Word OLE2
documents sourced from the **Apache POI** repository under the **Apache License 2.0**:

- Upstream repository: `https://github.com/apache/poi`
- Upstream path: `test-data/document/`
- License: Apache-2.0 (`https://github.com/apache/poi/blob/trunk/LICENSE`)

| File | Size | Purpose |
|---|---|---|
| `simple-table.doc` | 19 KiB | Real Word table extraction |
| `footnote.doc` | 9.5 KiB | Footnotes, endnotes, and comments |
| `MarkAuthorsTable.doc` | 75 KiB | Comments and tracked changes (`w:ins` / `w:del`) |
| `HeaderFooterUnicode.doc` | 28 KiB | Headers, footers, and Unicode text |
| `PasswordProtected.doc` | 20 KiB | Legacy RC4/password-protected `.doc` (rejected pre-flight) |
| `password_password_cryptoapi.doc` | 27 KiB | CryptoAPI-encrypted `.doc` (rejected pre-flight) |
| `textutil-table.doc` | 19 KiB | Synthetic macOS `textutil -convert doc` table fixture (Apache-2.0, generated locally) — verifies `0x07` flattened-table warning |
| `textutil-plain.doc` | 19 KiB | Synthetic macOS `textutil -convert doc` plain-paragraph fixture (Apache-2.0, generated locally) — verifies no false-positive table warning |

## Note on `challenge_footnote_no_part.docx` and `challenge_footnotes.docx`

These two existing synthetic OOXML fixtures under `data/test_files/challenge/`
reference `<w:footnoteReference w:id="..."/>` in `word/document.xml` without
declaring a footnotes relationship in `word/_rels/document.xml.rels` or
including a `word/footnotes.xml` part. Because they are intentionally missing
that OOXML part:

- LibreOffice refuses to load them as source files (`Error: source file could not be loaded`) when converting `.docx -> .doc`.
- `challenge_footnotes_parts.docx` (which includes `word/footnotes.xml` and its relationship) converts cleanly to `.doc`.
- If either malformed `.docx` is saved directly with a `.doc` extension, `format_router.ail` sniffs `PK\x03\x04` (`docx`) and routes it straight to the pure-AILANG `docx_parser` without invoking LibreOffice.
