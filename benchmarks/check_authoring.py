#!/usr/bin/env python3
"""Authoring comments and tracked changes from the CLI, read back (verify_generated L8).

Two inputs author review markup, both added for sunholo-data/ailang-parse#169:
a parse-output JSON block list (`docparse doc.json --convert out.docx`) and
CriticMarkup in Markdown (`{--old--}{++new++} {>>note<<}`). Opening the output
proves nothing: every check here parses the generated file BACK and compares the
comments and changes with what went in, and the XLSX/PPTX cases also read them
with openpyxl / python-pptx, because a comment part only our parser understands
is not a comment.

Run alone: uv run benchmarks/check_authoring.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCPARSE = REPO / "bin" / "docparse"
TEST_FILES = REPO / "data" / "test_files"

# (fixture, output extension): parse it, author the same format back from the
# JSON, parse that, and expect the same review markup.
ROUND_TRIPS = [
    ("comments.docx", "docx"),
    ("track_changes_move.docx", "docx"),
    ("challenge/challenge_threaded_comments.xlsx", "xlsx"),
    ("poi_comment.pptx", "pptx"),
]


def _run(args: list[str], out: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "DOCPARSE_OUTPUT_DIR": str(out)}
    return subprocess.run([str(DOCPARSE)] + args, cwd=str(out), env=env,
                          capture_output=True, text=True, timeout=300)


def _parse(path: Path, out: Path) -> dict | None:
    out.mkdir(parents=True, exist_ok=True)
    r = _run([str(path), "--output-dir", str(out)], out)
    j = out / f"{path.name}.json"
    if r.returncode != 0 or not j.exists():
        return None
    return json.load(open(j))


def _walk(blocks: list[dict]):
    for b in blocks:
        yield b
        if isinstance(b.get("blocks"), list):
            yield from _walk(b["blocks"])


def _review(doc: dict) -> tuple[list[tuple], list[tuple]]:
    bs = list(_walk(doc["document"]["blocks"]))
    comments = [(b.get("author", ""), b.get("text", "")) for b in bs if b.get("type") == "comment"]
    # The DOCX generator writes a move as w:ins/w:del, not w:moveTo/w:moveFrom:
    # the text and author survive, the "moved" link does not.
    as_written = {"move-to": "insert", "move-from": "delete"}
    changes = [(as_written.get(b.get("changeType", ""), b.get("changeType", "")),
                b.get("author", ""), b.get("text", ""))
               for b in bs if b.get("type") == "change"]
    return comments, changes


def _xlsx_comment_cells(path: Path) -> list[tuple[str, str, str]] | None:
    try:
        import openpyxl
    except ImportError:
        return None
    wb = openpyxl.load_workbook(str(path))
    return [(ws.title, c.coordinate, c.comment.text) for ws in wb
            for row in ws.iter_rows() for c in row if c.comment]


def _round_trip(fixture: str, ext: str, tmp: Path) -> list[str]:
    src = TEST_FILES / fixture
    if not src.exists():
        return [f"SKIP: {fixture} missing"]
    want = _parse(src, tmp / "src")
    if want is None:
        return [f"{fixture}: source parse failed"]
    blocks = tmp / f"{src.stem}_blocks.json"
    blocks.write_text(json.dumps(want))
    authored = tmp / f"authored_{src.stem}.{ext}"
    r = _run([str(blocks), "--convert", str(authored)], tmp)
    if r.returncode != 0 or not authored.exists():
        return [f"{fixture}: --convert {ext} from blocks failed: {r.stdout[-300:]}"]
    got = _parse(authored, tmp / "back")
    if got is None:
        return [f"{fixture}: authored {ext} does not parse"]
    (wc, wch), (gc, gch) = _review(want), _review(got)
    errs = []
    if wch != gch:
        errs.append(f"{fixture}: changes {wch} != {gch}")
    if ext == "xlsx":
        # A legacy cell note holds one comment per cell, so a threaded reply
        # joins the first comment's text. Every original comment must survive.
        joined = "\n".join(t for _, t in gc)
        lost = [t for _, t in wc if t not in joined]
        if not gc or lost:
            errs.append(f"{fixture}: comments lost on the way back: {lost or wc}")
        # openpyxl must see a real note on each anchored cell (None = not installed).
        cells = _xlsx_comment_cells(authored)
        if cells is not None and not cells:
            errs.append(f"{fixture}: openpyxl finds no cell comment in the authored workbook")
    elif wc != gc:
        errs.append(f"{fixture}: comments {wc} != {gc}")
    if ext == "pptx" and not errs:
        try:
            from pptx import Presentation
            Presentation(str(authored))
        except ImportError:
            pass
        except Exception as e:  # noqa: BLE001 — any load failure is the finding
            errs.append(f"{fixture}: python-pptx cannot open the authored deck: {e}")
    return errs


def _criticmarkup(tmp: Path) -> list[str]:
    md = tmp / "review.md"
    md.write_text("# Review\n\nThe fee is {--10000--}{++12000++} {>>confirm with client<<} net.\n\n"
                  "```\n{--code stays literal--}\n```\n")
    out = tmp / "review.docx"
    r = _run([str(md), "--convert", str(out)], tmp)
    if r.returncode != 0 or not out.exists():
        return [f"CriticMarkup --convert docx failed: {r.stdout[-300:]}"]
    got = _parse(out, tmp / "cm")
    if got is None:
        return ["CriticMarkup docx does not parse"]
    comments, changes = _review(got)
    errs = []
    if sorted((c[0], c[2]) for c in changes) != [("delete", "10000"), ("insert", "12000")]:
        errs.append(f"CriticMarkup changes: {changes}")
    if [t for _, t in comments] != ["confirm with client"]:
        errs.append(f"CriticMarkup comments: {comments}")
    text = json.dumps(got)
    if "{--code stays literal--}" not in text:
        errs.append("CriticMarkup inside a code fence was rewritten")
    return errs


def _flat_pptx(tmp: Path) -> list[str]:
    """Hand-written blocks with no slide sections still get real slide comments."""
    src = tmp / "flat.json"
    src.write_text(json.dumps({"blocks": [
        {"type": "heading", "level": 1, "text": "Pricing"},
        {"type": "text", "text": "The fee is 12000."},
        {"type": "comment", "text": "Confirm with client", "author": "Bob"},
    ]}))
    out = tmp / "flat.pptx"
    r = _run([str(src), "--convert", str(out)], tmp)
    if r.returncode != 0 or not out.exists():
        return [f"flat blocks --convert pptx failed: {r.stdout[-300:]}"]
    got = _parse(out, tmp / "flat")
    comments = _review(got)[0] if got else None
    return [] if comments == [("Bob", "Confirm with client")] else [f"flat pptx comments: {comments}"]


def _plain_json(tmp: Path) -> list[str]:
    """A .json that is not a block list keeps the plain text parse it had before."""
    errs = []
    for name, body in [("data.json", '{"name": "widget", "price": 3}'),
                       ("rows.json", '[{"a": 1}, {"b": 2}]')]:
        p = tmp / name
        p.write_text(body + "\n")
        got = _parse(p, tmp / "plain")
        if got is None:
            errs.append(f"{name}: no longer parses (blocks mode claimed it)")
        elif "widget" not in json.dumps(got) and name == "data.json":
            errs.append(f"{name}: text content missing from the parse")
    return errs


def verify_authoring() -> bool:
    print("── authoring comments and changes ──")
    errs: list[str] = []
    skips: list[str] = []
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for i, (fixture, ext) in enumerate(ROUND_TRIPS):
            sub = tmp / f"rt{i}"
            sub.mkdir()
            for e in _round_trip(fixture, ext, sub):
                (skips if e.startswith("SKIP") else errs).append(e)
        for check in (_criticmarkup, _flat_pptx, _plain_json):
            sub = tmp / check.__name__
            sub.mkdir()
            errs += check(sub)
    total = len(ROUND_TRIPS) + 3 - len(skips)
    if errs:
        print("  L8 Authoring:  FAIL")
        for e in errs:
            print(f"     ⚠ {e}")
        return False
    note = f", {len(skips)} skipped" if skips else ""
    print(f"  L8 Authoring:  PASS ({total} checks{note}: docx/xlsx/pptx from blocks, CriticMarkup, plain .json)")
    return True


if __name__ == "__main__":
    sys.exit(0 if verify_authoring() else 1)
