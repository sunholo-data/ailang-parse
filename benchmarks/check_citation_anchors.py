"""OfficeDocBench-style gate for citation anchors (stable ids + offsets).

The citation contract (docparse/services/anchors): every block, table cell,
list item and comment span gets a stable id (SHA-256 of part + structural
path, deterministic across runs) and a (start, end) character span into a
plainText rendering emitted alongside. A citation stored today must resolve
next year, which makes TWO properties non-negotiable:

  1. UNIQUE  — no two anchors in one run share an id (duplicate block text,
     repeated table cells and repeated list items are the shapes that break
     position+text-match citation; they must never collide here either).
  2. STABLE  — two separate CLI runs of the same file produce byte-identical
     anchors (same ids, same paths, same offsets).

Plus the span contract: substring(plainText, start, end) == text for every
anchor, and every anchor's text appears verbatim in the parse output JSON.

Run from the repo root:  python3 benchmarks/check_citation_anchors.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# A format mix: Office (headers/footers/footnotes/comments spliced into one
# block list), a deck (slide sections), a workbook (sheet sections with cell
# anchors), a text format (the trivial case).
FIXTURES = [
    "data/test_files/comments.docx",
    "data/test_files/sample.docx",
    "data/test_files/poi_comment.pptx",
    "data/test_files/poi_two_sheets.xlsx",
    "data/test_files/test.md",
]


def run_cli(path: Path, outdir: Path) -> dict:
    """One docparse run with DOCPARSE_ANCHORS=1; returns the anchors sidecar."""
    env = dict(os.environ, DOCPARSE_ANCHORS="1")
    proc = subprocess.run(
        [str(ROOT / "bin/docparse"), str(path), "--output-dir", str(outdir)],
        cwd=ROOT, capture_output=True, text=True, env=env,
    )
    if proc.returncode != 0:
        raise SystemExit(
            f"FAIL {path.name}: docparse exited {proc.returncode}\n"
            f"{proc.stdout[-800:]}{proc.stderr[-800:]}"
        )
    sidecar = outdir / f"{path.name}.anchors.json"
    if not sidecar.exists():
        raise SystemExit(f"FAIL {path.name}: no {sidecar.name} written (DOCPARSE_ANCHORS=1 ignored?)")
    return json.loads(sidecar.read_text(encoding="utf-8"))


def check_anchors(ad: dict, parse_json: dict) -> list[str]:
    """Contract violations, empty when the sidecar is good."""
    problems: list[str] = []
    anchors = ad.get("anchors", [])
    plain = ad.get("plainText", "")

    ids = [a.get("id", "") for a in anchors]
    if len(ids) != len(set(ids)):
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        problems.append(f"duplicate ids: {dupes[:5]}")
    if any(not i.startswith("b_") or len(i) != 18 for i in ids):
        problems.append("ids must be 'b_' + 16 hex chars")

    paths = [a.get("path", "") for a in anchors]
    if len(paths) != len(set(paths)):
        problems.append("duplicate paths (ids would collide across files)")

    for a in anchors:
        start, end, text = a.get("start", -1), a.get("end", -1), a.get("text", "")
        if not (0 <= start <= end <= len(plain)):
            problems.append(f"{a.get('path')}: span [{start},{end}) out of bounds")
        elif plain[start:end] != text:
            problems.append(f"{a.get('path')}: plainText[{start}:{end}] != {text!r}")
        if not text:
            problems.append(f"{a.get('path')}: empty anchor text")

    # Every text-bearing block in the parse output is anchored somewhere.
    doc = parse_json.get("document", parse_json)

    def texts(blocks: list) -> list[str]:
        out = []
        for b in blocks:
            t = b.get("type")
            if t in ("text", "heading", "link", "change"):
                out.append(b.get("text", ""))
            elif t == "comment":
                out.append(b.get("text", ""))
            elif t == "list":
                out.extend(b.get("items", []))
            elif t == "table":
                for row in b.get("headers", []) + [c for r in b.get("rows", []) for c in r]:
                    cell = row if isinstance(row, str) else row.get("text", "")
                    if cell:
                        out.append(cell)
            elif t == "section":
                out.extend(texts(b.get("blocks", [])))
        return [t for t in out if t]

    anchored_texts = {a.get("text", "") for a in anchors}
    missing = [t for t in texts(doc.get("blocks", [])) if t not in anchored_texts]
    if missing:
        problems.append(f"unanchored block text(s), first: {missing[0]!r}")
    return problems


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
            if not path.exists():
                print(f"{rel}\n  SKIP fixture not present")
                continue
            print(rel)
            first = run_cli(path, tmpdir / "run1" / path.stem)
            parse = json.loads(
                (tmpdir / "run1" / path.stem / f"{path.name}.json").read_text(encoding="utf-8")
            )
            second = run_cli(path, tmpdir / "run2" / path.stem)

            n = len(first.get("anchors", []))
            check(n > 0, f"anchors emitted ({n})")
            problems = check_anchors(first, parse)
            check(not problems, "unique ids, in-bounds offsets, spans match plainText"
                  + ("" if not problems else f" — {problems[0]}"))
            check(first == second, "byte-identical across two runs (stable ids + offsets)")

    print(f"\ncitation anchors: {'all checks passed' if failures == 0 else f'{failures} check(s) FAILED'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
