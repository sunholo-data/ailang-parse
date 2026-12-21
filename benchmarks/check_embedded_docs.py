#!/usr/bin/env python3
"""Embedded documents: e-mail attachments, ZIP --deep entries, and documents
nested inside them, all through docparse/services/embedded_doc.ail.

What it guards:

  1. A document inside a document is parsed, and nesting is followed: a PPTX
     attached to an e-mail keeps the workbook embedded behind its chart (three
     levels: e-mail -> deck -> workbook), with text that exists ONLY in that
     workbook.
  2. Temp files are private to one parse. The e-mail and ZIP paths used to
     extract into names every parse on the host shared
     (/tmp/ailang_email_attach_<n>.<ext>, /tmp/docparse-zip-<n>.<ext>), so two
     parses running at once overwrote, parsed and deleted each other's files.
     Checked deterministically: a sentinel file is planted at each old name
     and must survive the parse byte-for-byte. Then for real: several e-mails
     with different attachments parsed concurrently must each come back with
     only their own content.
  3. Nothing is left behind in the temp directory.

v0.69.0 fails 8 of these. The sentinel checks (A4, Z3) fail on every run,
because it wrote and removed the planted files. The concurrent run failed too:
with six e-mails at once, three parses crashed
("removeFile: remove /tmp/ailang_email_attach_0.docx: no such file or
directory": another parse had already deleted it), and one came back without
its attachment. The hosted API serves concurrent requests, so that was a live
failure mode, not a theoretical one.

Usage: python3 benchmarks/check_embedded_docs.py
"""
from __future__ import annotations

import concurrent.futures
import email.mime.application
import email.mime.multipart
import email.mime.text
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_pptx_integrity import (  # noqa: E402
    CHART1_XML, DOCX_ONLY, REL, WORKBOOK_ONLY, REPO, all_text, build_embedded_pptx, build_zip,
    embedded_xlsx, walk,
)

TEMP_DIR = Path("/tmp/docparse-embedded")
OLD_EML_NAMES = [Path("/tmp/ailang_email_attach_0.docx"), Path("/tmp/ailang_email_attach_1.pptx")]
OLD_ZIP_NAMES = [Path("/tmp/docparse-zip-0.docx"), Path("/tmp/docparse-zip-1.csv")]
SENTINEL = b"sentinel: another parse's temp file, must not be touched\n"
CSV_ONLY = "csv-only-token-4471"


def docx_with(text: str) -> bytes:
    return build_zip({
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>',
    })


DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def build_eml(dest: Path, attachments: list[tuple[str, str, bytes]], body: str) -> None:
    msg = email.mime.multipart.MIMEMultipart("mixed")
    msg["From"] = "Tender Desk <desk@example.com>"
    msg["To"] = "review@example.com"
    msg["Subject"] = "Embedded-document fixture"
    msg["Date"] = "Thu, 10 Dec 2026 10:00:00 +0000"
    msg.attach(email.mime.text.MIMEText(body, "plain"))
    for name, mime, data in attachments:
        main, sub = mime.split("/", 1)
        part = email.mime.application.MIMEApplication(data, _subtype=sub)
        part.replace_header("Content-Type", f'{mime}; name="{name}"')
        part.add_header("Content-Disposition", "attachment", filename=name)
        msg.attach(part)
    dest.write_bytes(msg.as_bytes())


def run(path: Path, out_dir: Path, *flags: str) -> dict | None:
    out_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [str(REPO / "bin/docparse"), str(path), *flags],
        cwd=REPO, capture_output=True, text=True,
        env={**os.environ, "AILANG_NO_TRACE": "1", "DOCPARSE_OUTPUT_DIR": str(out_dir)},
        timeout=300,
    )
    out = out_dir / (path.name + ".json")
    if proc.returncode != 0 or not out.exists():
        print(proc.stdout[-2000:], file=sys.stderr)
        print(proc.stderr[-2000:], file=sys.stderr)
        return None
    return json.loads(out.read_text())


def blocks_of(doc: dict) -> list[dict]:
    return doc.get("document", doc).get("blocks", [])


def kind_sections(blocks: list[dict], kind: str) -> list[dict]:
    return [b for b in walk(blocks) if b.get("type") == "section" and b.get("kind") == kind]


def plant(paths: list[Path]) -> None:
    for p in paths:
        p.write_bytes(SENTINEL)


def sentinel_errors(paths: list[Path], tag: str) -> list[str]:
    errs = []
    for p in paths:
        if not p.exists():
            errs.append(f"{tag}: {p} was deleted: the parse used a temp name shared by every parse on the host")
        elif p.read_bytes() != SENTINEL:
            errs.append(f"{tag}: {p} was overwritten: the parse used a temp name shared by every parse on the host")
    return errs


def leftovers(owner: Path) -> list[str]:
    prefix = "docparse-embed-" + hashlib.sha256(str(owner).encode()).hexdigest()[:16]
    if not TEMP_DIR.exists():
        return []
    return [p.name for p in TEMP_DIR.iterdir() if p.name.startswith(prefix)]


def check_email(tmp: Path) -> list[str]:
    deck = tmp / "deck.pptx"
    build_embedded_pptx(deck)
    eml = tmp / "tender_pack.eml"
    build_eml(eml, [("memo.docx", DOCX_MIME, docx_with(DOCX_ONLY)),
                    ("forecast.pptx", PPTX_MIME, deck.read_bytes())],
              "Pack attached.")
    plant(OLD_EML_NAMES)
    try:
        doc = run(eml, tmp / "out-eml", "--deep")
        errs = sentinel_errors(OLD_EML_NAMES, "A4")
    finally:
        for p in OLD_EML_NAMES:
            p.unlink(missing_ok=True)
    if doc is None:
        return ["A1: e-mail --deep parse failed"] + errs
    blocks = blocks_of(doc)
    atts = kind_sections(blocks, "attachment")
    if len(atts) != 2:
        errs.append(f"A2: expected 2 resolved attachment sections, got {len(atts)}")
    if not any(DOCX_ONLY in all_text(a.get("blocks", [])) for a in atts):
        errs.append("A2: the attached DOCX's text is not inside an attachment section")
    nested = [e for a in atts for e in kind_sections(a.get("blocks", []), "embedded")]
    if not any(WORKBOOK_ONLY in all_text(e.get("blocks", [])) for e in nested):
        errs.append("A3: the workbook behind the attached deck's chart is not nested "
                    "e-mail -> attachment -> slide -> embedded")
    left = leftovers(eml)
    if left:
        errs.append(f"A5: temp files left behind: {left}")
    return errs


def check_zip(tmp: Path) -> list[str]:
    archive = tmp / "bundle.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("memo.docx", docx_with(DOCX_ONLY))
        zf.writestr("notes.csv", f"key,value\nref,{CSV_ONLY}\n")
    archive.write_bytes(buf.getvalue())
    plant(OLD_ZIP_NAMES)
    try:
        doc = run(archive, tmp / "out-zip", "--deep")
        errs = sentinel_errors(OLD_ZIP_NAMES, "Z3")
    finally:
        for p in OLD_ZIP_NAMES:
            p.unlink(missing_ok=True)
    if doc is None:
        return ["Z1: ZIP --deep parse failed"] + errs
    entries = {s.get("name"): all_text(s.get("blocks", [])) for s in kind_sections(blocks_of(doc), "archive-entry")}
    if DOCX_ONLY not in entries.get("memo.docx", ""):
        errs.append(f"Z2: memo.docx not parsed into its archive-entry section (got {sorted(entries)})")
    if CSV_ONLY not in entries.get("notes.csv", ""):
        errs.append(f"Z2: notes.csv not parsed into its archive-entry section (got {sorted(entries)})")
    left = leftovers(archive)
    if left:
        errs.append(f"Z4: temp files left behind: {left}")
    return errs


def check_concurrent(tmp: Path, n: int = 6) -> list[str]:
    tokens = [f"concurrent-attachment-{i}-{hashlib.sha1(str(i).encode()).hexdigest()[:8]}" for i in range(n)]
    emls = []
    for i, tok in enumerate(tokens):
        p = tmp / f"concurrent_{i}.eml"
        build_eml(p, [("memo.docx", DOCX_MIME, docx_with(tok))], f"Message {i}.")
        emls.append(p)
    with concurrent.futures.ThreadPoolExecutor(max_workers=n) as pool:
        docs = list(pool.map(lambda ip: run(ip[1], tmp / f"out-c{ip[0]}", "--deep"), enumerate(emls)))
    errs = []
    for i, doc in enumerate(docs):
        if doc is None:
            errs.append(f"C1: concurrent parse {i} failed")
            continue
        text = all_text(kind_sections(blocks_of(doc), "attachment"))
        if tokens[i] not in text:
            errs.append(f"C2: concurrent parse {i} lost its own attachment")
        others = [t for j, t in enumerate(tokens) if j != i and t in text]
        if others:
            errs.append(f"C3: concurrent parse {i} contains another message's attachment: {others}")
    return errs


# ----------------------------------------------------------------------------
# DOCX: charts, OLE packages and altChunk imports, resolved IN PLACE
# ----------------------------------------------------------------------------

NESTED_ONLY = "Nested workbook inside the embedded memo: NEST-9032."
HTML_ONLY = "Imported HTML chunk reference: HTML-ONLY-1187."
W_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        f'xmlns:r="{REL}" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
        'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office"')
DOCX_CT = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
           '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
           '<Default Extension="xml" ContentType="application/xml"/>'
           '<Default Extension="xlsx" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"/>'
           '<Default Extension="docx" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document"/>'
           '<Default Extension="bin" ContentType="application/vnd.openxmlformats-officedocument.oleObject"/>'
           '<Default Extension="htm" ContentType="application/xhtml+xml"/>'
           '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
           '<Override PartName="/word/charts/chart1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>'
           '</Types>')
ROOT_RELS = f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="word/document.xml"/></Relationships>'


def para(text: str) -> str:
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def ole_para(rid: str, prog: str) -> str:
    return (f'<w:p><w:r><w:object><v:shape id="s{rid}"/>'
            f'<o:OLEObject Type="Embed" ProgID="{prog}" ShapeID="s{rid}" r:id="{rid}"/></w:object></w:r></w:p>')


def rels(entries: list[tuple[str, str, str]]) -> str:
    body = "".join(f'<Relationship Id="{i}" Type="{REL}/{t}" Target="{tg}"/>' for i, t, tg in entries)
    return f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{body}</Relationships>'


def nested_xlsx() -> bytes:
    """embedded_xlsx() with its workbook-only line replaced, so the nested
    workbook's text is distinguishable from the chart's workbook."""
    src = zipfile.ZipFile(io.BytesIO(embedded_xlsx()))
    parts = {n: src.read(n) for n in src.namelist()}
    parts["xl/worksheets/sheet1.xml"] = parts["xl/worksheets/sheet1.xml"].replace(
        WORKBOOK_ONLY.encode(), NESTED_ONLY.encode())
    return build_zip(parts)


def memo_docx() -> bytes:
    """A DOCX with its own OLE workbook: the third level of nesting."""
    doc = (f'<?xml version="1.0" encoding="UTF-8"?><w:document {W_NS}><w:body>'
           f'{para(DOCX_ONLY)}{ole_para("rId7", "Excel.Sheet.12")}</w:body></w:document>')
    return build_zip({
        "[Content_Types].xml": DOCX_CT, "_rels/.rels": ROOT_RELS, "word/document.xml": doc,
        "word/_rels/document.xml.rels": rels([("rId7", "package", "embeddings/Nested_Workbook.xlsx")]),
        "word/embeddings/Nested_Workbook.xlsx": nested_xlsx(),
    })


def build_embedded_docx(dest: Path) -> None:
    chart = ('<w:p><w:r><w:drawing><wp:inline><wp:extent cx="5486400" cy="3200400"/>'
             '<wp:docPr id="1" name="Chart 1"/><a:graphic>'
             '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart">'
             '<c:chart r:id="rId10"/></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>')
    body = (para("Before the chart.") + chart + para("After the chart.")
            + ole_para("rId11", "Word.Document.12") + para("After the memo.")
            + '<w:altChunk r:id="rId12"/>' + para("After the import.")
            + ole_para("rId13", "Package") + para("The end."))
    doc = f'<?xml version="1.0" encoding="UTF-8"?><w:document {W_NS}><w:body>{body}</w:body></w:document>'
    dest.write_bytes(build_zip({
        "[Content_Types].xml": DOCX_CT, "_rels/.rels": ROOT_RELS, "word/document.xml": doc,
        "word/_rels/document.xml.rels": rels([
            ("rId10", "chart", "charts/chart1.xml"),
            ("rId11", "package", "embeddings/Memo.docx"),
            ("rId12", "aFChunk", "afchunk.htm"),
            ("rId13", "oleObject", "embeddings/oleObject1.bin"),
        ]),
        "word/charts/chart1.xml": CHART1_XML,
        "word/charts/_rels/chart1.xml.rels": rels([("rId1", "package", "../embeddings/Microsoft_Excel_Worksheet.xlsx")]),
        "word/embeddings/Microsoft_Excel_Worksheet.xlsx": embedded_xlsx(),
        "word/embeddings/Memo.docx": memo_docx(),
        "word/embeddings/oleObject1.bin": b"\xd0\xcf\x11\xe0 not a document docparse reads",
        "word/afchunk.htm": f"<html><body><p>{HTML_ONLY}</p></body></html>",
    }))


def index_of(blocks: list[dict], pred) -> int:
    return next((i for i, b in enumerate(blocks) if pred(b)), -1)


def check_docx(tmp: Path) -> list[str]:
    path = tmp / "embedded_objects.docx"
    build_embedded_docx(path)
    doc = run(path, tmp / "out-docx")
    if doc is None:
        return ["X1: DOCX parse failed"]
    top = blocks_of(doc)
    errs = []
    emb = {b.get("name"): b for b in kind_sections(top, "embedded")}
    text_at = lambda t: index_of(top, lambda b: b.get("text") == t)
    before, after = text_at("Before the chart."), text_at("After the chart.")
    chart_at = index_of(top, lambda b: "Quarterly Revenue" in all_text([b]))
    book_at = index_of(top, lambda b: b.get("kind") == "embedded" and WORKBOOK_ONLY in all_text([b]))
    if not (0 <= before < chart_at < after):
        errs.append(f"X2: the chart's data is not between the paragraphs around it "
                    f"(before={before}, chart={chart_at}, after={after})")
    if not (chart_at < book_at < after):
        errs.append(f"X3: the chart's workbook is not nested right after its chart "
                    f"(chart={chart_at}, workbook={book_at}, after={after})")
    memo = emb.get("Memo.docx")
    if memo is None or DOCX_ONLY not in all_text(memo.get("blocks", [])):
        errs.append(f"X4: OLE Memo.docx not parsed into an embedded section (sections: {sorted(emb)})")
    elif not any(NESTED_ONLY in all_text(e.get("blocks", []))
                 for e in kind_sections(memo.get("blocks", []), "embedded")):
        errs.append("X5: the workbook inside the embedded memo is not nested inside it")
    chunk = emb.get("afchunk.htm")
    if chunk is None or HTML_ONLY not in all_text(chunk.get("blocks", [])):
        errs.append("X6: altChunk afchunk.htm not imported in place")
    elif not (text_at("After the memo.") < top.index(chunk) < text_at("After the import.")):
        errs.append("X6: altChunk afchunk.htm not where the document imports it")
    ole = emb.get("oleObject1.bin")
    if ole is None or "[Embedded object]" not in all_text(ole.get("blocks", [])):
        errs.append("X7: an OLE .bin payload lost its placeholder (it must stay visible, named for its part)")
    left = leftovers(path)
    if left:
        errs.append(f"X8: temp files left behind: {left}")
    return errs


# ----------------------------------------------------------------------------
# XLSX: charts (via the sheet's drawing) and OLE packages, in their own sheet
# ----------------------------------------------------------------------------

X_NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'


def sheet_xml(rows: list[tuple[str, str]], drawing: bool) -> str:
    cells = "".join(f'<row r="{i}"><c r="A{i}" t="inlineStr"><is><t>{a}</t></is></c>'
                    f'<c r="B{i}" t="inlineStr"><is><t>{b}</t></is></c></row>'
                    for i, (a, b) in enumerate(rows, start=1))
    d = f'<drawing r:id="rId1"/>' if drawing else ""
    return f'<?xml version="1.0" encoding="UTF-8"?><worksheet {X_NS} xmlns:r="{REL}"><sheetData>{cells}</sheetData>{d}</worksheet>'


def build_embedded_xlsx_workbook(dest: Path) -> None:
    ct = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Default Extension="docx" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
          '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
          '<Override PartName="/xl/drawings/drawing1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>'
          '<Override PartName="/xl/charts/chart1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>'
          '</Types>')
    dest.write_bytes(build_zip({
        "[Content_Types].xml": ct,
        "_rels/.rels": f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<?xml version="1.0" encoding="UTF-8"?><workbook {X_NS} xmlns:r="{REL}"><sheets>'
                           '<sheet name="Data" sheetId="1" r:id="rId1"/><sheet name="Notes" sheetId="2" r:id="rId2"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": rels([("rId1", "worksheet", "worksheets/sheet1.xml"), ("rId2", "worksheet", "worksheets/sheet2.xml")]),
        "xl/worksheets/sheet1.xml": sheet_xml([("Quarter", "Revenue"), ("Q1", "10.5"), ("Q2", "12.0")], True),
        "xl/worksheets/sheet2.xml": sheet_xml([("Note", "Text"), ("n1", "plain notes, no objects")], False),
        "xl/worksheets/_rels/sheet1.xml.rels": rels([("rId1", "drawing", "../drawings/drawing1.xml"),
                                                     ("rId2", "package", "../embeddings/Memo.docx")]),
        "xl/drawings/drawing1.xml": '<?xml version="1.0" encoding="UTF-8"?><xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"/>',
        "xl/drawings/_rels/drawing1.xml.rels": rels([("rId1", "chart", "../charts/chart1.xml")]),
        "xl/charts/chart1.xml": CHART1_XML,
        "xl/embeddings/Memo.docx": docx_with(DOCX_ONLY),
    }))


def sheet_named(blocks: list[dict], name: str) -> dict | None:
    return next((b for b in kind_sections(blocks, "sheet") if b.get("name") == name), None)


def check_xlsx(tmp: Path) -> list[str]:
    path = tmp / "embedded_objects.xlsx"
    build_embedded_xlsx_workbook(path)
    doc = run(path, tmp / "out-xlsx")
    if doc is None:
        return ["S1: XLSX parse failed"]
    errs = []
    data, notes = sheet_named(blocks_of(doc), "Data"), sheet_named(blocks_of(doc), "Notes")
    if data is None or notes is None:
        return [f"S1: expected sheets Data and Notes, got {[b.get('name') for b in kind_sections(blocks_of(doc), 'sheet')]}"]
    dtext = all_text(data.get("blocks", []))
    if "Quarterly Revenue" not in dtext or "Series: 2025, 2026 (2 points each)" not in dtext:
        errs.append("S2: the chart's title and series summary are not in the Data sheet")
    elif "16.8" in dtext:
        errs.append("S2: the chart's cached values were repeated (they are copies of cells already in the sheet)")
    memo = [e for e in kind_sections(data.get("blocks", []), "embedded") if e.get("name") == "Memo.docx"]
    if not memo or DOCX_ONLY not in all_text(memo[0].get("blocks", [])):
        errs.append("S3: OLE Memo.docx not parsed into an embedded section of the Data sheet")
    ntext = all_text(notes.get("blocks", []))
    if "Quarterly Revenue" in ntext or DOCX_ONLY in ntext:
        errs.append("S4: the Data sheet's chart or memo leaked into the Notes sheet")
    left = leftovers(path)
    if left:
        errs.append(f"S5: temp files left behind: {left}")
    real = REPO / "data/test_files/xlsxwriter_chart.xlsx"
    rdoc = run(real, tmp / "out-xlsx-real")
    sheet1 = sheet_named(blocks_of(rdoc), "Sheet1") if rdoc else None
    blocks = sheet1.get("blocks", []) if sheet1 else []
    if not any(b.get("text") == "Chart" and b.get("style") == "chart-title" for b in blocks) \
            or "Series: Series 1, Series 2 (5 points each)" not in all_text(blocks):
        errs.append("S6: xlsxwriter_chart.xlsx: the untitled chart is not labelled 'Chart' with its series summary in Sheet1")
    return errs


def report(label: str, total: int, errors: list[str]) -> int:
    for err in errors:
        print(f"FAIL: {err}", file=sys.stderr)
    print(f"{label}: {max(total - len(errors), 0)}/{total} checks passed, {len(errors)} failures")
    return len(errors)


def main() -> int:
    failures = 0
    with tempfile.TemporaryDirectory(prefix="embedded-docs-") as t:
        tmp = Path(t).resolve()
        failures += report("Embedded documents (e-mail --deep, nested)", 6, check_email(tmp))
        failures += report("Embedded documents (ZIP --deep)", 5, check_zip(tmp))
        failures += report("Embedded documents (concurrent parses)", 3, check_concurrent(tmp))
        failures += report("Embedded documents (DOCX charts, OLE, altChunk, in place)", 8, check_docx(tmp))
        failures += report("Embedded documents (XLSX charts and OLE, per sheet)", 6, check_xlsx(tmp))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
