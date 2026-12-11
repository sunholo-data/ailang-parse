"""Source-derived gate for metadata.properties (document properties, verbatim).

For each fixture, the property parts (OOXML docProps/core.xml, app.xml,
custom.xml; ODF meta.xml) are read here with Python's own XML parser, and the
CLI's metadata.properties must match them exactly: the same names (the file's
qualified names), the same untranslated values, the same parts, in file
order. Derived from the source, not from a golden, so a golden cannot carry a
bug in.

Also: --doc-properties appends the "Document metadata" Markdown section and
the default output has none; a format without property parts reports [].

Run from the repo root:  python3 benchmarks/check_doc_properties.py
"""
from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = [
    "data/test_files/comments.docx",       # TotalTime 25, cp:revision 10
    "data/test_files/poi_comment.pptx",    # custom.xml, TotalTime 20048
    "data/test_files/poi_two_sheets.xlsx", # vt:vector values
    "data/test_files/officeparser.odt",    # editing cycles, statistics, repeated keywords
    "docs/assets/sample_odt.odt",          # editing duration, nanosecond timestamps
    "data/test_files/test.odp",
    "data/test_files/test.ods",
]
OOXML_PARTS = ["docProps/core.xml", "docProps/app.xml", "docProps/custom.xml"]
ODF_PARTS = ["meta.xml"]
NO_PROPERTIES = "data/test_files/test.csv"


def qnames(xml: bytes) -> dict[str, str]:
    """Namespace URI -> the prefix the file itself uses ('' for a default)."""
    out: dict[str, str] = {}
    for _event, (prefix, uri) in ET.iterparse(io.BytesIO(xml), events=("start-ns",)):
        out.setdefault(uri, prefix)
    return out


def qname(tag: str, ns: dict[str, str]) -> str:
    if not tag.startswith("{"):
        return tag
    uri, local = tag[1:].split("}", 1)
    prefix = ns.get(uri, "")
    return f"{prefix}:{local}" if prefix else local


def leaves(el: ET.Element) -> list[str]:
    kids = list(el)
    if not kids:
        return [el.text or ""]
    return [t for k in kids for t in leaves(k)]


def expected(part: str, xml: bytes) -> list[tuple[str, str, str]]:
    ns = qnames(xml)
    root = ET.fromstring(xml)
    container = root
    if qname(root.tag, ns) == "office:document-meta":
        container = next((c for c in root if qname(c.tag, ns) == "office:meta"), root)
    out = []
    for el in container:
        tag = qname(el.tag, ns)
        attrs = [(qname(k, ns), v) for k, v in el.attrib.items()]
        if tag == "property":
            kids = list(el)
            value = "; ".join(leaves(kids[0])) if kids else (el.text or "")
            out.append((part, el.attrib.get("name", ""), value))
        elif tag == "meta:user-defined":
            out.append((part, dict(attrs).get("meta:name", ""), el.text or ""))
        elif not list(el) and not (el.text or "") and attrs:
            out.extend((part, name, value) for name, value in attrs)
        else:
            out.append((part, tag, "; ".join(leaves(el))))
    return out


def source_properties(path: Path) -> list[tuple[str, str, str]]:
    z = zipfile.ZipFile(path)
    names = set(z.namelist())
    parts = OOXML_PARTS if path.suffix.lower() in (".docx", ".pptx", ".xlsx") else ODF_PARTS
    return [p for part in parts if part in names for p in expected(part, z.read(part))]


def run_cli(path: Path, outdir: Path, *flags: str) -> tuple[dict, str]:
    proc = subprocess.run([str(ROOT / "bin/docparse"), str(path), "--output-dir", str(outdir), *flags],
                          cwd=ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"FAIL {path.name}: docparse exited {proc.returncode}\n{proc.stdout[-800:]}{proc.stderr[-800:]}")
    doc = json.loads((outdir / f"{path.name}.json").read_text(encoding="utf-8"))["document"]
    md = (outdir / f"{path.name}.md").read_text(encoding="utf-8")
    return doc, md


def main() -> int:
    failures = 0

    def check(ok: bool, what: str) -> None:
        nonlocal failures
        print(f"  {'ok  ' if ok else 'FAIL'} {what}")
        failures += 0 if ok else 1

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        for rel in FIXTURES:
            path = ROOT / rel
            print(rel)
            want = source_properties(path)
            doc, md = run_cli(path, tmpdir / "plain" / path.stem)
            got = [(p["source"], p["name"], p["value"]) for p in doc["metadata"].get("properties", [])]
            check(len(want) > 0, f"fixture has properties ({len(want)})")
            if got != want:
                first = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
                check(False, f"metadata.properties == source; first difference at #{first}: "
                             f"got {got[first] if first < len(got) else None}, want {want[first] if first < len(want) else None}")
            else:
                check(True, "metadata.properties matches the source parts exactly")
            # .../dc:creator, .../meta:document-statistic/@meta:word-count, or a
            # custom property's .../property[@name='X']/vt:lpwstr
            check(all(p["path"].endswith("/" + p["name"]) or p["path"].endswith("/@" + p["name"])
                      or f"[@name='{p['name']}']" in p["path"] or f"[@meta:name='{p['name']}']" in p["path"]
                      for p in doc["metadata"]["properties"]), "every property's element path ends at it")
            check("## Document metadata" not in md, "default Markdown has no metadata section")
            _doc, md_on = run_cli(path, tmpdir / "on" / path.stem, "--doc-properties")
            shown = next(((n, v) for _s, n, v in want if v and "|" not in v and "\n" not in v), None)
            check("\n## Document metadata\n" in md_on, "--doc-properties appends the section")
            if shown:
                check(f" | {shown[1]} | " in md_on, f"section lists {shown[0]} = {shown[1]!r}")

        print(NO_PROPERTIES)
        doc, _md = run_cli(ROOT / NO_PROPERTIES, tmpdir / "csv")
        check(doc["metadata"].get("properties") == [], "a format without property parts reports []")

    print(f"\ndoc properties: {'all checks passed' if failures == 0 else f'{failures} check(s) FAILED'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
