#!/usr/bin/env bash
# Regenerate the example files shown on docs/markdown-to-excel.html.
#
# Source: docs/assets/markdown-to-excel/suppliers.md (invented data).
# Output, next to it:
#   suppliers.xlsx / suppliers.ods  the generated workbooks (download links)
#   workbook.json                   what the XLSX contains, cell by cell, read
#                                   back with openpyxl (not with docparse): the
#                                   page draws its sheet view from this file
#   roundtrip.json                  the first sheet's table as docparse parses
#                                   the generated XLSX back
#
# Needs: this repo's bin/docparse and uv (openpyxl runs under uv).
# Run from anywhere:  bash docs/scripts/build-markdown-to-excel-assets.sh
set -euo pipefail

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$REPO/docs/assets/markdown-to-excel"
SRC="$OUT/suppliers.md"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

gen() {  # target extension
  "$REPO/bin/docparse" "$SRC" --convert "$OUT/suppliers.$1" --output-dir "$WORK" > "$WORK/$1.log" 2>&1
  [ -s "$OUT/suppliers.$1" ] || { cat "$WORK/$1.log" >&2; exit 1; }
}
gen xlsx
gen ods

# What a spreadsheet program sees: openpyxl reads the file independently of
# docparse, so the page shows the workbook, not docparse's opinion of it.
uv run --quiet --with openpyxl==3.1.5 python -I - "$OUT/suppliers.xlsx" "$OUT/workbook.json" <<'PY'
import datetime, json, sys
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

wb = load_workbook(sys.argv[1])
sheets = []
for ws in wb.worksheets:
    rows = []
    for row in ws.iter_rows():
        cells = []
        for c in row:
            v = c.value
            if isinstance(v, datetime.datetime):
                kind, shown = "date", v.date().isoformat()
            elif isinstance(v, (int, float)):
                kind, shown = "number", repr(v) if isinstance(v, float) else str(v)
            elif v is None:
                kind, shown = "empty", ""
            else:
                kind, shown = "text", str(v)
            cell = {"v": shown, "t": kind}
            if c.font is not None and c.font.b:
                cell["bold"] = True
            if c.hyperlink is not None and c.hyperlink.target:
                cell["href"] = c.hyperlink.target
            cells.append(cell)
        rows.append(cells)
    widths = [round(ws.column_dimensions[get_column_letter(i + 1)].width or 8.43, 1)
              for i in range(ws.max_column)]
    sheets.append({"name": ws.title, "frozen": ws.freeze_panes, "widths": widths, "rows": rows})
json.dump({"file": "suppliers.xlsx", "sheets": sheets}, open(sys.argv[2], "w"), indent=1)
PY

# Parse the generated workbook back with docparse.
"$REPO/bin/docparse" "$OUT/suppliers.xlsx" --output-dir "$WORK" > "$WORK/parse.log" 2>&1
python3 -I - "$WORK/suppliers.xlsx.json" "$OUT/roundtrip.json" <<'PY'
import json, sys
def tables(blocks):  # a workbook parses to one section per sheet
    for b in blocks:
        if b.get("type") == "table":
            yield b
        yield from tables(b.get("blocks", []))
table = next(tables(json.load(open(sys.argv[1]))["document"]["blocks"]))
def plain(c):
    if isinstance(c, str):
        return c
    out = {"text": c["text"]}
    href = next((r["href"] for r in c.get("runs", []) if r.get("href")), None)
    if href:
        out["href"] = href
    return out
json.dump({"type": "table", "headers": table["headers"],
           "rows": [[plain(c) for c in r] for r in table["rows"]]},
          open(sys.argv[2], "w"), indent=1)
PY

# Write both into the page between their markers, so crawlers and readers
# without JavaScript see the same workbook (the page's script only switches tabs).
python3 -I - "$OUT/workbook.json" "$OUT/roundtrip.json" "$REPO/docs/markdown-to-excel.html" <<'PY'
import html, json, re, sys
book = json.load(open(sys.argv[1]))
trip = json.load(open(sys.argv[2]))
page_path = sys.argv[3]
esc = html.escape

def col_letter(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s

def cell_html(c):
    cls = ["m2x-" + c["t"]]
    if c.get("bold"):
        cls.append("m2x-b")
    body = esc(c["v"])
    if c.get("href"):
        body = '<a href="%s" rel="nofollow noopener">%s</a>' % (esc(c["href"]), body)
    kind = {"number": "number", "date": "date", "text": "text", "empty": "empty"}[c["t"]]
    return '<td class="%s" title="%s">%s</td>' % (" ".join(cls), kind, body)

out = ['<div class="m2x-book">',
       '  <div class="m2x-book-bar"><span>%s</span>' % esc(book["file"]),
       '    <span class="m2x-legend"><span class="m2x-l-number">number</span>'
       '<span class="m2x-l-date">date</span><span class="m2x-l-text">text</span></span>',
       '    <label><input type="checkbox" class="m2x-types"> Show cell types</label></div>']
for n, sheet in enumerate(book["sheets"]):
    frozen_rows = int(re.sub(r"[A-Z]+", "", sheet["frozen"])) - 1 if sheet.get("frozen") else 0
    cols = "".join('<col style="width:%dpx">' % round(w * 7 + 5) for w in sheet["widths"])
    head = "".join("<th>%s</th>" % col_letter(i) for i in range(len(sheet["widths"])))
    rows = []
    for r, row in enumerate(sheet["rows"]):
        cls = ' class="m2x-frozen"' if r < frozen_rows else ""
        rows.append('<tr%s><th>%d</th>%s</tr>' % (cls, r + 1, "".join(cell_html(c) for c in row)))
    out.append('  <div class="m2x-sheet" role="tabpanel" aria-label="%s"%s>' % (esc(sheet["name"]), "" if n == 0 else " hidden"))
    out.append('    <table class="m2x-grid"><colgroup><col style="width:34px">%s</colgroup>' % cols)
    out.append('      <thead><tr><th class="m2x-corner"></th>%s</tr></thead>' % head)
    out.append('      <tbody>\n        ' + "\n        ".join(rows) + '\n      </tbody></table>')
    out.append('  </div>')
out.append('  <div class="m2x-tabs" role="tablist" aria-label="Sheets">')
for n, sheet in enumerate(book["sheets"]):
    out.append('    <button class="m2x-tab" role="tab" aria-selected="%s">%s</button>' % ("true" if n == 0 else "false", esc(sheet["name"])))
out.append('  </div>')
out.append('</div>')
workbook_html = "\n".join(out)

# The first sheet's header and first two rows, as docparse parsed them back.
dump = lambda v: json.dumps(v, ensure_ascii=False)
lines = ['{', ' "type": "table",', ' "headers": %s,' % dump(trip["headers"]), ' "rows": [']
lines += ['  %s,' % dump(r) for r in trip["rows"][:2]]
lines += ['  ...', ' ]', '}']
trip_html = '      <pre><code class="language-json">%s</code></pre>' % esc("\n".join(lines))

page = open(page_path).read()
for name, body in (("workbook", workbook_html), ("roundtrip", trip_html)):
    pat = re.compile(r"(<!-- m2x:%s -->\n).*?(<!-- /m2x:%s -->)" % (name, name), re.S)
    page, n = pat.subn(lambda m: m.group(1) + body + "\n" + m.group(2), page)
    assert n == 1, "marker m2x:%s not found in %s" % (name, page_path)
open(page_path, "w").write(page)
PY

echo "Wrote $OUT: suppliers.xlsx, suppliers.ods, workbook.json, roundtrip.json; stamped docs/markdown-to-excel.html"
