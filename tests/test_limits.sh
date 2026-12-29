#!/usr/bin/env bash
# Limits must be visible (a warning naming the setting that raises them) and
# expandable. A 7,000-row sheet used to come back with 5,000 rows and no word.
set -euo pipefail
cd "$(dirname "$0")/.."
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
python3 - "$W" <<'PY'
import sys, zipfile
def xlsx(path, rows, merges=0, strings=False):
    cell = (lambda i: '<c r="A%d" t="s"><v>%d</v></c>' % (i, i-1)) if strings else (lambda i: '<c r="A%d"><v>%d</v></c>' % (i, i))
    m = "".join('<mergeCell ref="A%d:B%d"/>' % (i, i) for i in range(1, merges + 1))
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>')
        z.writestr("xl/workbook.xml", '<workbook %s xmlns:r="%s"><sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>' % (ns, rel))
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="%s/worksheet" Target="worksheets/sheet1.xml"/></Relationships>' % rel)
        if strings:
            z.writestr("xl/sharedStrings.xml", '<sst %s>%s</sst>' % (ns, "".join("<si><t>text %d</t></si>" % i for i in range(1, rows + 1))))
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet %s><sheetData>%s</sheetData>%s</worksheet>' % (
            ns, "".join('<row r="%d">%s</row>' % (i, cell(i)) for i in range(1, rows + 1)),
            "<mergeCells>%s</mergeCells>" % m if m else ""))
w = sys.argv[1]
xlsx(w + "/r5000.xlsx", 5000); xlsx(w + "/r7000.xlsx", 7000)
xlsx(w + "/merges.xlsx", 600, merges=600); xlsx(w + "/strings.xlsx", 60000, strings=True)
PY
fail() { echo "FAIL $1"; exit 1; }
pids=()
run() { # dir file args...
  local d="$1" f="$2"; shift 2
  ( ./bin/docparse "$W/$f" --output-dir "$W/$d" "$@" >"$W/$d.log" 2>&1 || { echo "FAIL $d"; tail -5 "$W/$d.log"; exit 1; } ) & pids+=($!)
}
run exact r5000.xlsx
run cut r7000.xlsx
run flag r7000.xlsx --xlsx-row-limit 6000
run none r7000.xlsx --xlsx-row-limit none
DOCPARSE_XLSX_ROW_LIMIT=none run env r7000.xlsx
run merges merges.xlsx
run mergesnone merges.xlsx --xlsx-row-limit none
run strings strings.xlsx --xlsx-row-limit none
bad=0; for p in "${pids[@]}"; do wait "$p" || bad=1; done; [ "$bad" = 0 ] || exit 1

check() { # dir file rows(table lines without the separator) warning("" = none)
  python3 - "$W/$1/$2" "$3" "$4" <<'PY' || fail "$1"
import json, sys
path, rows, want = sys.argv[1], int(sys.argv[2]), sys.argv[3]
got = sum(1 for l in open(path + ".md") if l.startswith("|")) - 1
warns = json.load(open(path + ".json"))["warnings"]
ok = got == rows and (any(want in w and "--xlsx-row-limit" in w for w in warns) if want else warns == [])
if not ok: print("rows", got, "expected", rows, "warnings", warns)
sys.exit(not ok)
PY
  [ -z "$4" ] || grep -q "⚠.*$4" "$W/$1.log" || fail "$1: not on the console"
}
check exact r5000.xlsx 5000 ""
check cut r7000.xlsx 5000 "first 5000 rows"
check flag r7000.xlsx 6000 "first 6000 rows"
check none r7000.xlsx 7000 ""
check env r7000.xlsx 7000 ""
check merges merges.xlsx 600 "first 500 merged ranges"
check mergesnone merges.xlsx 600 ""
check strings strings.xlsx 60000 ""
grep -q "text 60000" "$W/strings/strings.xlsx.md" || fail "strings: last text missing"

# A value that is not a limit stops the run instead of using the default.
if ./bin/docparse "$W/r5000.xlsx" --xlsx-row-limit lots --output-dir "$W/bad" >"$W/bad.log" 2>&1; then fail "bad value accepted"; fi
grep -q "none for no limit" "$W/bad.log" || fail "bad value: no explanation"
echo "limits: all checks passed"
