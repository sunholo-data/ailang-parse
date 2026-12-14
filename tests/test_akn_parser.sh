#!/usr/bin/env bash
# Akoma Ntoso (LegalDocML) parser: end-to-end through the real CLI.
#
#   1. Differential gate: every fixture's Parse JSON is reduced to an event
#      sequence (sections by eId, headings, text with link targets, notes,
#      tables) and compared with tests/akn_oracle.py, an independent stdlib
#      extractor. Exact agreement is required: eIds, link targets, text
#      (whitespace included), and no footnote text inside body text.
#   2. Direct assertions on the edge-case fixture: metadata, rs-uri precedence,
#      warnings for nested/empty <ref>, table header row, note after the table.
#   3. Malformed Akoma Ntoso fails and writes nothing.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

WORK_DIR="tmp_akn_test_$$"
OUT_DIR="$WORK_DIR/out"
mkdir -p "$OUT_DIR"
trap 'rm -rf "$WORK_DIR"' EXIT

FIX=tests/fixtures/akn
./bin/docparse "$FIX/fedlex_sr0_142_112_681_de.xml" "$FIX/edge_cases.xml" "$FIX/prefixed.xml" \
  --output-dir "$OUT_DIR" > "$WORK_DIR/run.log" 2>&1

echo "=== Differential gate (oracle vs Parse) ==="
for f in fedlex_sr0_142_112_681_de edge_cases prefixed; do
  if python3 -I tests/akn_oracle.py compare "$FIX/$f.xml" "$OUT_DIR/$f.xml.json" > "$WORK_DIR/$f.cmp.json"; then
    echo "PASS $f"
  else
    echo "FAIL $f" >&2
    cat "$WORK_DIR/$f.cmp.json" >&2
    exit 1
  fi
done

echo "=== Edge-case assertions ==="
python3 -I - "$OUT_DIR/edge_cases.xml.json" "$OUT_DIR/fedlex_sr0_142_112_681_de.xml.json" <<'EOF'
import json, sys

def load(p):
    d = json.load(open(p, encoding="utf-8"))
    return d["document"], d.get("warnings", [])

def flat(blocks):
    for b in blocks:
        yield b
        if b.get("type") == "section":
            yield from flat(b.get("blocks", []))

def section(blocks, kind, name):
    return next(b for b in flat(blocks) if b.get("type") == "section" and b.get("kind") == kind and b.get("name") == name)

def check(cond, msg):
    if not cond:
        print("FAIL:", msg, file=sys.stderr)
        sys.exit(1)

doc, warnings = load(sys.argv[1])
blocks = doc["blocks"]
check(doc["format"] == "akn", f"format is {doc['format']!r}")
m = doc["metadata"]
check(m["title"] == "Testgesetz", f"title {m['title']!r} (docTitle, note stripped)")
check(m["created"] == "2020-05-05" and m["modified"] == "2026-01-01", f"dates {m}")

meta = blocks[0]
check(meta["kind"] == "akn-meta" and meta["name"] == "https://example.org/eli/cc/1/2", f"akn-meta {meta}")
lines = [b["text"] for b in meta["blocks"]]
for want in ("language: de", "docNumber: 999.1", "expression: https://example.org/eli/cc/1/2/de",
             "date.jolux:dateDocument: 2020-05-05"):
    check(want in lines, f"akn-meta missing {want!r}: {lines}")

art1 = section(blocks, "article", "art_1")
check(art1["blocks"][0]["type"] == "heading" and art1["blocks"][0]["text"] == "Art. 1a Zweck",
      f"art_1 heading {art1['blocks'][0]}")
note = art1["blocks"][1]
check(note["kind"] == "footnote" and note["blocks"][0]["text"].startswith("Eingefügt durch"), f"art_1 note {note}")

p1 = section(blocks, "paragraph", "art_1/para_1")["blocks"][1]
check(p1["text"] == "Siehe SR 999.9 und particuliers conformément Art. 2.", f"para_1 text {p1['text']!r}")
hrefs = {r.get("href") for r in p1["runs"] if r.get("href")}
check(hrefs == {"https://example.org/eli/cc/9/9"}, f"rs-uri must win over a taxonomy href: {hrefs}")

check(any("nested <ref>" in w for w in warnings), f"no nested-ref warning: {warnings}")
check(any("no visible text" in w for w in warnings), f"no empty-ref warning: {warnings}")

art3 = section(blocks, "article", "art_3")["blocks"]
table = next(b for b in art3 if b["type"] == "table")
text = lambda c: c if isinstance(c, str) else c["text"]
check([text(c) for c in table["headers"]] == ["Klasse", "Fr."], f"table headers {table['headers']}")
check([[text(c) for c in r] for r in table["rows"]] == [["A", "650"]], f"table rows {table['rows']}")
check(art3[art3.index(table) + 1]["kind"] == "footnote", "cell footnote must follow the table")

def body(blocks):  # everything except the contents of note sections
    for b in blocks:
        if b.get("type") == "section":
            if b.get("kind") != "footnote":
                yield from body(b.get("blocks", []))
        else:
            yield b

check(any("Eingefügt" in b.get("text", "") for b in flat(blocks)), "leak check cannot see the note text (instrument blind)")
for b in body(blocks):
    if b.get("type") in ("text", "heading") and "Eingefügt" in b.get("text", ""):
        check(False, f"footnote text leaked into body: {b['text']!r}")

p4 = section(blocks, "article", "art_4")["blocks"][1]["text"]
check(p4 == "Gemäss Art.\u00a041\u00a0Abs. 2.", f"NBSP: trimmed at block edges, kept inside: {p4!r}")

real, _ = load(sys.argv[2])
check(real["format"] == "akn", "real Fedlex file not routed to the AKN parser")
check(sum(1 for b in flat(real["blocks"]) if b.get("type") == "table") > 0, "real fixture tables missing")
print("edge-case assertions: OK")
EOF

echo "=== Malformed Akoma Ntoso fails and writes nothing ==="
printf '<akomaNtoso xmlns="http://docs.oasis-open.org/legaldocml/ns/akn/3.0"><act><body>' > "$WORK_DIR/bad.xml"
if ./bin/docparse "$WORK_DIR/bad.xml" --convert "$OUT_DIR/bad.md" > /dev/null 2>&1; then
  echo "FAIL: malformed AKN should fail" >&2
  exit 1
fi
test ! -f "$OUT_DIR/bad.md"
echo "malformed: OK"

echo "All Akoma Ntoso tests passed"
