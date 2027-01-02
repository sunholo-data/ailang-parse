#!/usr/bin/env python3
"""Round-trip check: parse(f) -> markdown -> parse(markdown).

The office suite scores structural counts and text similarity against JSON
goldens, and no golden is markdown. That leaves the markdown writer and reader
completely unscored — which is how a DOCX table with a two-paragraph cell came
to shatter into three lines of broken pipe syntax while the suite read 100%.

This checks the one property the writer and reader owe each other: what
markdown can represent must survive the trip.

  tables       same count, same dimensions, same cell text
  headings     same (level, text) sequence
  lists        every list keeps its kind (numbered/bulleted), item count and
               per-item nesting depth, in order — CommonMark nesting is where
               writer and reader must agree (a child of "1. " sits at 3 spaces)
  annotations  same comments (author, date, text, anchor) and track changes
               (type, author, date, text), in order — the writer renders both
               as blockquotes and the reader reads that syntax back

Blocks markdown cannot represent (images, section containers, comment
threading) are out of scope by construction and are not asserted on.

Usage:
  uv run benchmarks/roundtrip_check.py            # all office test files
  uv run benchmarks/roundtrip_check.py --verbose  # show every mismatch
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TEST_DIR = REPO / "data" / "test_files"
OUT_DIR = REPO / "docparse" / "data"

MAX_MD_BYTES = 64 * 1024

EXTS = (".docx", ".pptx", ".xlsx", ".odt", ".odp", ".ods",
        ".epub", ".html", ".csv", ".tsv", ".md")


def collect_files() -> list[Path]:
    files = [p for p in sorted(TEST_DIR.iterdir())
             if p.is_file() and p.suffix.lower() in EXTS]
    files += sorted((TEST_DIR / "challenge").glob("*.eml"))
    files += sorted((TEST_DIR / "challenge").glob("*.mbox"))
    files += [p for p in sorted((TEST_DIR / "challenge").iterdir())
              if p.is_file() and p.suffix.lower() in EXTS]
    return files


def batch_parse(files: list[Path], timeout: int = 300) -> None:
    """Parse every file in one AILANG batch run (compile once)."""
    cmd = ["ailang", "run", "--entry", "main", "--caps", "IO,FS,Env,AI,Clock,Net,Process",
           "--max-recursion-depth", "50000", "--batch",
           "docparse/main.ail", *[str(f) for f in files]]
    subprocess.run(cmd, cwd=str(REPO), stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=timeout,
                   # main.ail writes beside the caller by default; pin it to OUT_DIR.
                   env={**os.environ, "DOCPARSE_OUTPUT_DIR": str(OUT_DIR)})


def walk(blocks: list[dict]):
    """Yield every block, descending into sections."""
    for b in blocks:
        yield b
        if b.get("type") == "section":
            yield from walk(b.get("blocks", []))


def tables(blocks: list[dict]) -> list[tuple]:
    out = []
    for b in walk(blocks):
        if b.get("type") != "table":
            continue
        width = grid_width(b.get("headers", []))
        headers = strip_trailing_empty([cell_info(c) for c in b.get("headers", [])])
        # Trailing empty cells are padding, not content: a short row is padded
        # out to the header width on the way back in, which is a repair rather
        # than a corruption.
        rows = [strip_trailing_empty([cell_info(c) for c in r])
                for r in b.get("rows", [])]
        # Rows WIDER than the header. Short rows are legitimately padded out
        # (a repair), so only overflow is interesting: a row covering more
        # columns than the header means the table describes a grid no row
        # fits, which is what Word offers to repair.
        overflow = sorted({grid_width(r) for r in b.get("rows", [])
                           if grid_width(r) > width})
        out.append((tuple(headers), tuple(tuple(r) for r in rows), width, overflow))
    return out


def grid_width(cells: list) -> int:
    """Columns a row covers.

    A merged cell sitting inside a preceding cell's span occupies no column of
    its own, so summing every colSpan over-counts: "Total {colspan=4}" plus its
    three continuations is 4 columns, not 7. Getting this wrong is what padded
    every data row of a merged-header table out to seven cells.
    """
    total = 0
    cover = 0
    for c in cells:
        span = c.get("colSpan", 1) if isinstance(c, dict) else 1
        merged = c.get("merged", False) if isinstance(c, dict) else False
        if merged and cover > 0:
            cover -= 1
            continue
        total += span
        cover = span - 1
    return total


def strip_trailing_empty(cells: list[tuple]) -> list[tuple]:
    out = list(cells)
    while out and out[-1][0] == "" and not out[-1][2]:
        out.pop()
    return out


def cell_info(c) -> tuple[str, str, tuple[tuple[str, str], ...]]:
    """Return (raw_text, display_text, links) for a cell.

    A pipe table pads its cells with spaces, so a reader must trim them and
    leading/trailing whitespace inside a cell is not representable. A formula
    cell saved without a cached value renders as "=formula" (document.ail
    cellDisplayText). Cells with explicit link runs render as Markdown links
    (keeping raw "[label](href)" in `text` on read-back), so linked cells are
    compared on their run display text and (label, href) pairs.
    """
    if isinstance(c, dict) and not c.get("text") and c.get("formula"):
        raw = "=" + c["formula"]
    else:
        raw = (c if isinstance(c, str) else c.get("text", "")).strip()
    if isinstance(c, dict) and c.get("runs"):
        runs = c["runs"]
        display = "".join(r.get("text", "") for r in runs).strip()
        links = tuple((r.get("text", "").strip(), r["href"]) for r in runs if r.get("href"))
        return (raw, display, links)
    return (raw, raw, ())


def cells_match(ca: tuple, cb: tuple) -> bool:
    # When the source cell carried explicit link runs, both the visible text
    # and the link targets must survive Markdown writing and read-back.
    if ca[2]:
        return ca[1] == cb[1] and ca[2] == cb[2]
    return ca[0] == cb[0]


def rows_match(ra: tuple, rb: tuple) -> bool:
    return len(ra) == len(rb) and all(cells_match(ca, cb) for ca, cb in zip(ra, rb))


def headings(blocks: list[dict]) -> list[tuple]:
    # Markdown headings are one line: a heading whose text contains a newline
    # cannot come back byte-identical, so compare on collapsed whitespace.
    return [(b.get("level"), " ".join((b.get("text") or "").split()))
            for b in walk(blocks) if b.get("type") == "heading"]


def lists(blocks: list[dict]) -> list[tuple]:
    # Shape, not text: item text legitimately differs by inline markup the
    # first parse kept as literal "**" and the second reads as formatting.
    out = []
    for b in walk(blocks):
        if b.get("type") == "list":
            items = b.get("items") or []
            out.append((bool(b.get("ordered")), len(items),
                        tuple(b.get("itemLevels") or [0] * len(items))))
    return out


def ws(s) -> str:
    return " ".join((s or "").split())


def annotations(blocks: list[dict]) -> list[tuple]:
    # Whitespace is collapsed: a multi-paragraph comment or anchor is carried
    # as wrapped blockquote lines and comes back joined by single spaces.
    out = []
    for b in walk(blocks):
        t = b.get("type")
        if t == "comment":
            out.append(("comment", b.get("author"), b.get("date"), ws(b.get("text")),
                        ws(b.get("anchorText")) if b.get("anchored") else "",
                        bool(b.get("anchored"))))
        elif t == "change":
            out.append(("change", b.get("changeType"), b.get("author"),
                        b.get("date"), ws(b.get("text"))))
    return out


def load(path: Path) -> list[dict]:
    with open(path) as fh:
        return json.load(fh)["document"]["blocks"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    files = collect_files()
    print(f"=== Round-trip check: {len(files)} files ===\n")

    # Pass 1: source -> .json + .md
    batch_parse(files)

    # Pass 2: the emitted .md back through the parser. Copied aside first so a
    # document's own name does not collide with its round-trip output.
    rt_dir = OUT_DIR / "roundtrip"
    rt_dir.mkdir(exist_ok=True)
    pairs, skipped = [], []
    for f in files:
        md = OUT_DIR / f"{f.name}.md"
        if not md.exists():
            continue
        # Markdown parsing is super-linear in document length (pre-existing;
        # the 1.3MB Moby Dick render takes minutes). Cap the input rather than
        # let one file dominate the run — and say which ones were skipped.
        size = md.stat().st_size
        if size > MAX_MD_BYTES:
            skipped.append((f.name, size))
            continue
        rt = rt_dir / f"{f.name}.rt.md"
        # Some parsers emit bytes that are not valid UTF-8 (legacy RTF/ODF
        # encodings); copy them through verbatim rather than failing the run.
        rt.write_bytes(md.read_bytes())
        pairs.append((f, OUT_DIR / f"{f.name}.json", rt))

    if skipped:
        print(f"skipped {len(skipped)} file(s) whose markdown exceeds "
              f"{MAX_MD_BYTES // 1024}KB:")
        for name, size in skipped:
            print(f"  - {name} ({size // 1024}KB)")
        print()

    batch_parse([rt for _, _, rt in pairs])

    failures, checked = [], 0
    for src, first_json, rt_md in pairs:
        second_json = OUT_DIR / f"{rt_md.name}.json"
        if not first_json.exists() or not second_json.exists():
            failures.append((src.name, "no output produced"))
            continue
        a, b = load(first_json), load(second_json)
        checked += 1

        ta, tb = tables(a), tables(b)
        if len(ta) != len(tb):
            failures.append((src.name, f"table count {len(ta)} -> {len(tb)}"))
        else:
            for i, (x, y) in enumerate(zip(ta, tb)):
                # Grid width, not cell count: trailing-empty tolerance below
                # hides a header that gained phantom columns, which is exactly
                # how a merged-header table padded every data row to 7.
                if x[2] != y[2]:
                    failures.append((src.name,
                                     f"table {i} grid width {x[2]} -> {y[2]}"))
                elif set(y[3]) - set(x[3]):
                    # Overflow that was not there before. Short rows being
                    # padded out is a repair and is fine; a row growing PAST
                    # the header is a grid no row fits.
                    failures.append((src.name,
                                     f"table {i} rows now overflow the header: "
                                     f"header covers {y[2]} columns, rows cover "
                                     f"{sorted(set(y[3]) - set(x[3]))}"))
                elif len(x[0]) != len(y[0]):
                    failures.append((src.name,
                                     f"table {i} width {len(x[0])} -> {len(y[0])}"))
                elif len(x[1]) != len(y[1]):
                    failures.append((src.name,
                                     f"table {i} rows {len(x[1])} -> {len(y[1])}"))
                elif not rows_match(x[0], y[0]):
                    failures.append((src.name, f"table {i} cell text/links at header"))
                elif any(not rows_match(ra, rb) for ra, rb in zip(x[1], y[1])):
                    where = next((f"{r},{c}" for r, (ra, rb) in enumerate(zip(x[1], y[1]))
                                  for c, (ca, cb) in enumerate(zip(ra, rb)) if not cells_match(ca, cb)),
                                 "row")
                    failures.append((src.name, f"table {i} cell text/links at {where}"))

        # Markdown legitimately gains headings the block list did not have: a
        # section's name and the document title have nowhere else to live in a
        # text format. So the requirement is that no original heading is lost
        # or altered — a subsequence, not equality.
        ha, hb = headings(a), headings(b)
        missing = subsequence_gap(ha, hb)
        if missing is not None:
            failures.append((src.name, f"heading lost or altered: {missing!r}"))

        # Like headings, Markdown may GAIN lists (an e-mail body's "- " lines,
        # a "1. Summary ..... 2" contents line), so: no original list lost or
        # reshaped, as a subsequence.
        missing = subsequence_gap(lists(a), lists(b))
        if missing is not None:
            failures.append((src.name, f"list lost or reshaped "
                                       f"(ordered, items, levels): {missing!r}"))

        aa, ab = annotations(a), annotations(b)
        if aa != ab:
            failures.append((src.name,
                             f"comments/track changes {len(aa)} -> {len(ab)}, "
                             f"first difference: {first_delta(aa, ab)}"))

    print(f"checked:  {checked}")
    print(f"failures: {len(failures)}\n")
    if failures:
        shown = failures if args.verbose else failures[:25]
        for name, why in shown:
            print(f"  FAIL {name}: {why}")
        if len(failures) > len(shown):
            print(f"  ... and {len(failures) - len(shown)} more (--verbose)")
        return 1
    print("All round-trips preserve tables, headings, lists, comments and track changes.")
    return 0


def subsequence_gap(want: list, have: list):
    """Return the first element of `want` missing from `have` in order."""
    it = iter(have)
    for w in want:
        for h in it:
            if h == w:
                break
        else:
            return w
    return None


def first_delta(a: list, b: list):
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else None
        y = b[i] if i < len(b) else None
        if x != y:
            return f"{x!r} -> {y!r}"
    return "none"


if __name__ == "__main__":
    sys.exit(main())
