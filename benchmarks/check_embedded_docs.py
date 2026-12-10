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
    DOCX_ONLY, WORKBOOK_ONLY, REPO, all_text, build_embedded_pptx, build_zip, walk,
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
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
