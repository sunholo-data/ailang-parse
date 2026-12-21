#!/usr/bin/env python3
"""Verify Issue #242 Citation Anchors across DOCX, PPTX, XLSX, ODT, and Markdown.

Checks:
1. document.plainText is present and string-typed.
2. Every non-comment block, table cell, list item anchor, and comment blockId
   carries a valid unique `blk_<12-hex>` ID.
3. Every block, cell, and list item anchor carries `source: {part, path, [page]}`.
4. plainText[charStart:charEnd] == text for every text-bearing block, cell,
   and list item.
5. Anchored comments carry valid `anchorBlockId` pointing to an existing ID
   and valid (anchorCharStart, anchorCharEnd) bounds inside plainText.
6. Format-specific source parts and paths (DOCX word/*.xml, PPTX slideN.xml
   with page=N, XLSX sheetN.xml with Excel A1 refs, ODT content.xml, Markdown).
7. Re-running produces byte-identical IDs, source locations, and offsets.

Usage:
    uv run benchmarks/check_citation_anchors.py
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
BIN = REPO / "bin" / "docparse"
BLK_RE = re.compile(r"^blk_[0-9a-f]{12}$")
A1_PATH_RE = re.compile(r"^sheet\[\d+\]![A-Z]+\d+$")

FIXTURES = [
    ("data/test_files/comments.docx", "docx"),
    ("data/test_files/challenge/challenge_comment_ranges.docx", "docx"),
    ("data/test_files/challenge/challenge_real_world.docx", "docx"),
    ("data/test_files/docx-hdrftr.docx", "docx"),
    ("data/test_files/pandoc_tc_insertion.docx", "docx"),
    ("data/test_files/pandoc_tc_deletion.docx", "docx"),
    ("data/test_files/pandoc_table_list.docx", "docx"),
    ("data/test_files/poi_footnotes.docx", "docx"),
    ("data/test_files/challenge/challenge_pptx_modern_comments.pptx", "pptx"),
    ("data/test_files/challenge/challenge_speaker_notes.pptx", "pptx"),
    ("data/test_files/poi_table.pptx", "pptx"),
    ("data/test_files/challenge/challenge_comments_multisheet.xlsx", "xlsx"),
    ("data/test_files/challenge/challenge_formulas.xlsx", "xlsx"),
    ("data/test_files/officeparser.odt", "odt"),
    ("data/test_files/ailang_architecture.md", "markdown"),
]

DETERMINISM_SAMPLES = [
    "data/test_files/challenge/challenge_comment_ranges.docx",
    "data/test_files/challenge/challenge_pptx_modern_comments.pptx",
    "data/test_files/challenge/challenge_comments_multisheet.xlsx",
    "data/test_files/officeparser.odt",
    "data/test_files/ailang_architecture.md",
]


def parse_file(path: Path, outdir: Path) -> dict[str, Any]:
    env = {**os.environ, "AILANG_NO_TRACE": "1", "DOCPARSE_OUTPUT_DIR": str(outdir)}
    res = subprocess.run(
        [str(BIN), str(path)],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if res.returncode != 0:
        raise RuntimeError(f"docparse failed on {path}: {res.stderr or res.stdout}")
    out_json = outdir / f"{path.name}.json"
    if not out_json.exists():
        raise RuntimeError(f"missing output JSON: {out_json}")
    return json.loads(out_json.read_text(encoding="utf-8"))


def check_source(src: Any, label: str, errors: list[str]) -> None:
    if not isinstance(src, dict):
        errors.append(f"{label}: missing or non-dict source")
        return
    if not isinstance(src.get("part"), str) or not src["part"]:
        errors.append(f"{label}: invalid source.part={src.get('part')!r}")
    if not isinstance(src.get("path"), str) or not src["path"]:
        errors.append(f"{label}: invalid source.path={src.get('path')!r}")
    if "page" in src and (not isinstance(src["page"], int) or src["page"] <= 0):
        errors.append(f"{label}: invalid source.page={src.get('page')!r}")


def check_span(
    plain: str,
    cs: Any,
    ce: Any,
    expected_text: str | None,
    label: str,
    errors: list[str],
) -> None:
    if not isinstance(cs, int) or not isinstance(ce, int):
        errors.append(f"{label}: non-int charStart/charEnd ({cs!r}, {ce!r})")
        return
    if not (0 <= cs <= ce <= len(plain)):
        errors.append(
            f"{label}: span [{cs}:{ce}] out of plainText bounds (len={len(plain)})"
        )
        return
    if expected_text is not None:
        got = plain[cs:ce]
        if got != expected_text:
            errors.append(
                f"{label}: plainText[{cs}:{ce}]={got!r} != {expected_text!r}"
            )


def validate_doc(raw: dict[str, Any], rel_path: str, expected_fmt: str) -> tuple[list[str], dict[str, int]]:
    errors: list[str] = []
    doc = raw.get("document", {})
    plain = doc.get("plainText")
    if not isinstance(plain, str):
        return [f"{rel_path}: missing document.plainText"], {}

    seen_ids: dict[str, str] = {}
    comments: list[tuple[str, dict[str, Any]]] = []
    parts: set[str] = set()
    counts = {
        "blocks": 0,
        "cells": 0,
        "list_items": 0,
        "comments": 0,
        "anchored_comments": 0,
        "changes": 0,
        "a1_cells": 0,
        "pages": 0,
    }

    def record_id(bid: Any, label: str) -> None:
        if not isinstance(bid, str) or not BLK_RE.match(bid):
            errors.append(f"{label}: invalid blk ID {bid!r}")
            return
        if bid in seen_ids:
            errors.append(f"{label}: duplicate ID {bid} (already at {seen_ids[bid]})")
        else:
            seen_ids[bid] = label

    def walk(blocks: list[dict[str, Any]], loc: str) -> None:
        for i, b in enumerate(blocks):
            btype = b.get("type", "?")
            label = f"{rel_path}:{loc}[{i}]({btype})"
            counts["blocks"] += 1
            src = b.get("source")
            check_source(src, label, errors)
            if isinstance(src, dict):
                if isinstance(src.get("part"), str):
                    parts.add(src["part"])
                if isinstance(src.get("page"), int) and src["page"] > 0:
                    counts["pages"] += 1

            cs, ce = b.get("charStart"), b.get("charEnd")
            if btype == "comment":
                counts["comments"] += 1
                record_id(b.get("blockId"), f"{label}.blockId")
                if not isinstance(b.get("id"), str):
                    errors.append(f"{label}: comment.id must remain a string")
                check_span(plain, cs, ce, b.get("text", ""), label, errors)
                comments.append((label, b))
            else:
                record_id(b.get("id"), f"{label}.id")
                if btype in ("text", "heading", "change", "link"):
                    if btype == "change":
                        counts["changes"] += 1
                    check_span(plain, cs, ce, b.get("text", ""), label, errors)
                elif btype in ("image", "video"):
                    check_span(plain, cs, ce, b.get("description", ""), label, errors)
                elif btype == "audio":
                    check_span(plain, cs, ce, b.get("transcription", ""), label, errors)
                elif btype == "table":
                    check_span(plain, cs, ce, None, label, errors)
                    for c_idx, cell in enumerate(b.get("headers", [])):
                        clabel = f"{label}.headers[{c_idx}]"
                        counts["cells"] += 1
                        if not isinstance(cell, dict):
                            errors.append(f"{clabel}: cell must be object with anchor fields")
                            continue
                        record_id(cell.get("id"), clabel)
                        csrc = cell.get("source")
                        check_source(csrc, clabel, errors)
                        if isinstance(csrc, dict) and A1_PATH_RE.match(csrc.get("path", "")):
                            counts["a1_cells"] += 1
                        check_span(plain, cell.get("charStart"), cell.get("charEnd"), cell.get("text", ""), clabel, errors)
                    for r_idx, row in enumerate(b.get("rows", [])):
                        for c_idx, cell in enumerate(row):
                            clabel = f"{label}.rows[{r_idx}][{c_idx}]"
                            counts["cells"] += 1
                            if not isinstance(cell, dict):
                                errors.append(f"{clabel}: cell must be object with anchor fields")
                                continue
                            record_id(cell.get("id"), clabel)
                            csrc = cell.get("source")
                            check_source(csrc, clabel, errors)
                            if isinstance(csrc, dict) and A1_PATH_RE.match(csrc.get("path", "")):
                                counts["a1_cells"] += 1
                            check_span(plain, cell.get("charStart"), cell.get("charEnd"), cell.get("text", ""), clabel, errors)
                elif btype == "list":
                    check_span(plain, cs, ce, None, label, errors)
                    items = b.get("items", [])
                    anchors = b.get("itemAnchors")
                    if not isinstance(anchors, list) or len(anchors) != len(items):
                        errors.append(
                            f"{label}: itemAnchors len mismatch (got {type(anchors).__name__} len={len(anchors) if isinstance(anchors, list) else '?'}, items={len(items)})"
                        )
                    else:
                        for idx, (item, anc) in enumerate(zip(items, anchors)):
                            ilabel = f"{label}.itemAnchors[{idx}]"
                            counts["list_items"] += 1
                            if not isinstance(anc, dict):
                                errors.append(f"{ilabel}: non-dict anchor")
                                continue
                            record_id(anc.get("id"), ilabel)
                            check_source(anc.get("source"), ilabel, errors)
                            check_span(plain, anc.get("charStart"), anc.get("charEnd"), item, ilabel, errors)
                elif btype == "section":
                    check_span(plain, cs, ce, None, label, errors)
                    walk(b.get("blocks", []), f"{loc}[{i}].blocks")
                else:
                    check_span(plain, cs, ce, None, label, errors)

    walk(doc.get("blocks", []), "blocks")

    # Validate comment anchor resolution after collecting all valid blk_* IDs.
    for label, c in comments:
        abid = c.get("anchorBlockId")
        acs = c.get("anchorCharStart")
        ace = c.get("anchorCharEnd")
        if not isinstance(abid, str):
            errors.append(f"{label}: anchorBlockId must be string")
            continue
        if not isinstance(acs, int) or not isinstance(ace, int):
            errors.append(f"{label}: anchorCharStart/End must be int")
            continue
        if c.get("anchored") and abid != "":
            counts["anchored_comments"] += 1
            if abid not in seen_ids:
                errors.append(f"{label}: anchorBlockId {abid} does not match any block/cell ID")
            if not (0 <= acs <= ace <= len(plain)):
                errors.append(f"{label}: anchor span [{acs}:{ace}] out of bounds (len={len(plain)})")
        elif not c.get("anchored"):
            if abid != "" or acs != -1 or ace != -1:
                errors.append(f"{label}: unanchored comment should have ('', -1, -1), got ({abid!r}, {acs}, {ace})")

    # Format-specific checks
    if expected_fmt == "docx":
        if "word/document.xml" not in parts:
            errors.append(f"{rel_path}: expected word/document.xml in source parts, got {sorted(parts)}")
    elif expected_fmt == "pptx":
        if "ppt/slides/slide1.xml" not in parts:
            errors.append(f"{rel_path}: expected ppt/slides/slide1.xml in source parts, got {sorted(parts)}")
        if counts["pages"] == 0:
            errors.append(f"{rel_path}: expected source.page on PPTX slide blocks")
    elif expected_fmt == "xlsx":
        if "xl/worksheets/sheet1.xml" not in parts:
            errors.append(f"{rel_path}: expected xl/worksheets/sheet1.xml in source parts, got {sorted(parts)}")
        if counts["cells"] > 0 and counts["a1_cells"] != counts["cells"]:
            errors.append(f"{rel_path}: expected A1 cell refs on all XLSX cells ({counts['a1_cells']}/{counts['cells']})")
    elif expected_fmt == "odt":
        if "content.xml" not in parts:
            errors.append(f"{rel_path}: expected content.xml in source parts, got {sorted(parts)}")
    elif expected_fmt == "markdown":
        if "markdown" not in parts:
            errors.append(f"{rel_path}: expected markdown in source parts, got {sorted(parts)}")

    return errors, counts


def main() -> int:
    all_errors: list[str] = []
    totals: dict[str, int] = {}

    with tempfile.TemporaryDirectory(prefix="citation-anchors-") as tmp:
        tmp_path = Path(tmp)
        run1_dir = tmp_path / "run1"
        run2_dir = tmp_path / "run2"
        run1_dir.mkdir()
        run2_dir.mkdir()

        for rel, fmt in FIXTURES:
            fp = REPO / rel
            if not fp.exists():
                all_errors.append(f"missing fixture: {rel}")
                continue
            raw = parse_file(fp, run1_dir)
            errs, counts = validate_doc(raw, rel, fmt)
            all_errors.extend(errs)
            for k, v in counts.items():
                totals[k] = totals.get(k, 0) + v
            status = "OK" if not errs else f"FAIL ({len(errs)})"
            print(
                f"  [{status}] {rel}: "
                f"blocks={counts.get('blocks', 0)} cells={counts.get('cells', 0)} "
                f"items={counts.get('list_items', 0)} comments={counts.get('comments', 0)} "
                f"(anchored={counts.get('anchored_comments', 0)}) changes={counts.get('changes', 0)}"
            )
            for e in errs[:5]:
                print(f"      - {e}")

        print("\nDeterminism check (two runs must produce byte-identical JSON):")
        for rel in DETERMINISM_SAMPLES:
            fp = REPO / rel
            if not fp.exists():
                continue
            raw1_bytes = (run1_dir / f"{fp.name}.json").read_bytes()
            parse_file(fp, run2_dir)
            raw2_bytes = (run2_dir / f"{fp.name}.json").read_bytes()
            if raw1_bytes != raw2_bytes:
                all_errors.append(f"{rel}: output changed between run 1 and run 2")
                print(f"  [FAIL] {rel}")
            else:
                print(f"  [OK]   {rel} ({len(raw1_bytes)} bytes identical)")

    print(
        f"\nTotals: {totals.get('blocks', 0)} blocks, {totals.get('cells', 0)} cells, "
        f"{totals.get('list_items', 0)} list items, {totals.get('comments', 0)} comments "
        f"({totals.get('anchored_comments', 0)} anchored), {totals.get('changes', 0)} changes"
    )
    if all_errors:
        print(f"\nFAIL: {len(all_errors)} citation anchor violation(s)", file=sys.stderr)
        return 1
    print("\nPASS: All citation anchor invariants verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
