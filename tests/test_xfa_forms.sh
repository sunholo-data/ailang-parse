#!/usr/bin/env bash
# XFA PDF forms: detection, reading, --form-schema and --fill (TST-XFA-01..08).
#
# Fixtures are synthetic (tests/fixtures/xfa/make_xfa_fixtures.ail): real XFA
# forms are insurer and government forms that may not be redistributed. To run
# the same checks against real forms you keep locally, point
# DOCPARSE_XFA_LOCAL at a folder of them (TST-XFA-08); nothing from them is
# written outside this run's temporary folder.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/xfa_test.XXXXXX")"
trap 'rm -rf "$WORK_DIR"' EXIT
FX="$WORK_DIR/fx"
OUT="$WORK_DIR/out"
mkdir -p "$OUT"

ailang run --quiet --entry main --caps IO,FS,Env tests/fixtures/xfa/make_xfa_fixtures.ail "$FX" >/dev/null

DYN="$FX/xfa_dynamic_min.pdf"
XDP="$FX/xfa_single_stream.pdf"
PLAIN="$FX/acroform_plain.pdf"

fail() { echo "FAIL: $*" >&2; exit 1; }

# The JSON object of one field, from --form-schema output (compact, one line).
field() { perl -pe 's/\},\{/}\n{/g' "$1" | grep -F "{\"path\":\"$2\"" || true; }
has() { printf '%s' "$1" | grep -qF -- "$2" || fail "$3: expected $2 in: $1"; }

echo "=== TST-XFA-01: dynamic XFA parses to the form, not the placeholder ==="
./bin/docparse "$DYN" --output-dir "$OUT/p1" > "$OUT/p1.log" 2>&1
MD="$OUT/p1/xfa_dynamic_min.pdf.md"
grep -q "dynamic XFA form" "$OUT/p1.log" || fail "no dynamic-XFA warning"
grep -q "Parsed XFA form: 13 fields" "$OUT/p1.log" || fail "field count"
grep -q "Health questionnaire (test)" "$MD" || fail "title draw missing"
grep -q "Name: Prefilled Person" "$MD" || fail "prefilled value not read"
grep -q "Have you seen a doctor in the last \[periode\]?" "$MD" || fail "embedded floating field not shown as [name]"
grep -q "○ No  ○ Yes" "$MD" || fail "radio group not rendered"
grep -q "Shown by the form only for certain answers" "$MD" || fail "conditional part not labelled"
if grep -q "Please wait" "$MD"; then fail "placeholder text leaked into the output"; fi
if grep -q "fld_Stamp" "$MD"; then fail "hidden captionless field (plumbing) shown in text"; fi
echo "  TST-XFA-01 PASS"

echo "=== TST-XFA-02: --form-schema paths, bindings, kinds and flags ==="
./bin/docparse "$DYN" --form-schema > "$OUT/schema.json"
S="$OUT/schema.json"
f=$(field "$S" "form1[0].page1[0].fld_Name[0]");      has "$f" '"dataPath":"form1[0].applicant[0].name[0]"' "dataRef \$record"
                                                       has "$f" '"value":"Prefilled Person"' "value"
f=$(field "$S" "form1[0].page1[0].fld_Age[0]");       has "$f" '"kind":"number"' "numericEdit"
f=$(field "$S" "form1[0].page1[0].chk_Office[0]");    has "$f" '"options":["1","0"]' "checkbox items"
                                                       has "$f" '"dataPath":"form1[0].page1[0].chk_Office[0]"' "normal binding"
f=$(field "$S" "form1[0].page1[0].lst_Country[0]");   has "$f" '"options":["DK=Denmark","SE=Sweden"]' "choiceList save values"
f=$(field "$S" "form1[0].page1[0].fld_Tmp[0]");       has "$f" '"dataPath":""' "bind none"
f=$(field "$S" "form1[0].page1[0].fld_Check[0]");     has "$f" '"computed":true' "calculate"
f=$(field "$S" "form1[0].page1[0].fld_Stamp[0]");     has "$f" '"computed":true' "set by initialize script"
f=$(field "$S" "form1[0].page1[0].q1[0].rbt_Q1[0]");  has "$f" '"dataPath":"form1[0].q1[0].answer[0]"' "\$. under a bound subform"
                                                       has "$f" '"options":["N=No","Y=Yes"]' "exclGroup members"
                                                       has "$f" 'Have you seen a doctor' "question as context"
f=$(field "$S" "form1[0].page1[0].q1_yes[0].fld_Detail[0]"); has "$f" '"conditional":true' "presence hidden"
f=$(field "$S" "form1[0].page1[0].sub_extra[0].fld_Extra[0]"); has "$f" '"conditional":true' "hidden by initialize script"
f=$(field "$S" "form1[0].page1[0].scratch[0].fld_Note[0]");    has "$f" '"dataPath":"form1[0].page1[0].fld_Note[0]"' "bind none subform is transparent for data"
if grep -q "btn_Submit" "$S"; then fail "buttons are not fields to fill"; fi
echo "  TST-XFA-02 PASS"

echo "=== TST-XFA-03: an unknown path or bad value writes nothing (exit 1) ==="
cat > "$OUT/bad.json" <<'EOF'
{ "form1[0].page1[0].fld_Age[0]": "forty",
  "form1[0].page1[0].nope[0]": "x",
  "form1[0].page1[0].fld_Tmp[0]": "y",
  "form1[0].page1[0].fld_Date[0]": "2026-12-17" }
EOF
if ./bin/docparse "$DYN" --fill "$OUT/bad.json" --out "$OUT/bad.pdf" > "$OUT/bad.log" 2>&1; then fail "bad fill exited 0"; fi
test ! -e "$OUT/bad.pdf" || fail "bad fill wrote a file"
grep -q "Unknown path, not written (1)" "$OUT/bad.log" || fail "unknown not reported"
grep -q "fld_Age\[0\]: a number field" "$OUT/bad.log" || fail "number rejection not reported"
grep -q "fld_Tmp\[0\]: the form does not save this field" "$OUT/bad.log" || fail "bind-none rejection not reported"
grep -q "Valid, would be filled (1)" "$OUT/bad.log" || fail "valid value not listed as would-be-filled"
echo "  TST-XFA-03 PASS"

echo "=== TST-XFA-04: fill, then read every value back; original bytes kept ==="
cat > "$OUT/good.json" <<'EOF'
{ "form1[0].page1[0].fld_Name[0]": "Ann <O'Hara> & Co",
  "form1[0].page1[0].fld_Age[0]": 42,
  "form1[0].page1[0].chk_Office[0]": true,
  "form1[0].page1[0].lst_Country[0]": "sweden",
  "form1[0].page1[0].q1[0].rbt_Q1[0]": "yes",
  "form1[0].page1[0].q1_yes[0].fld_Detail[0]": "Knee, 2025",
  "form1[0].page1[0].fld_Date[0]": "2026-12-17" }
EOF
./bin/docparse "$DYN" --fill "$OUT/good.json" --out "$OUT/filled.pdf" > "$OUT/good.log" 2>&1 || { cat "$OUT/good.log"; fail "good fill failed"; }
grep -q "Filled (7)" "$OUT/good.log" || fail "fill count"
grep -q "Inside a part the form shows only for certain answers" "$OUT/good.log" || fail "conditional fill not flagged"
n=$(wc -c < "$DYN" | tr -d ' ')
head -c "$n" "$OUT/filled.pdf" | cmp -s - "$DYN" || fail "original bytes changed"
./bin/docparse "$OUT/filled.pdf" --form-schema > "$OUT/s2.json"
S2="$OUT/s2.json"
has "$(field "$S2" "form1[0].page1[0].fld_Name[0]")" "\"value\":\"Ann <O'Hara> & Co\"" "escaped text round-trip"
has "$(field "$S2" "form1[0].page1[0].fld_Age[0]")" '"value":"42"' "number"
has "$(field "$S2" "form1[0].page1[0].chk_Office[0]")" '"value":"1"' "checkbox on value"
has "$(field "$S2" "form1[0].page1[0].lst_Country[0]")" '"value":"SE"' "label -> save value"
has "$(field "$S2" "form1[0].page1[0].q1[0].rbt_Q1[0]")" '"value":"Y"' "radio label -> item value (new data group created)"
has "$(field "$S2" "form1[0].page1[0].q1_yes[0].fld_Detail[0]")" '"value":"Knee, 2025"' "second value in the same new group"
has "$(field "$S2" "form1[0].page1[0].fld_Date[0]")" '"value":"2026-12-17"' "value under a self-closing group"
if command -v pdfinfo >/dev/null 2>&1; then
  pdfinfo "$OUT/filled.pdf" 2>&1 | grep -q "Form: *XFA" || fail "poppler does not read the filled file as XFA"
  if pdfinfo "$OUT/filled.pdf" 2>&1 | grep -qi "error"; then fail "poppler reports errors on the filled file"; fi
fi
echo "  TST-XFA-04 PASS"

echo "=== TST-XFA-05: filling a filled file chains a second update ==="
echo '{ "form1[0].page1[0].fld_Age[0]": 43 }' > "$OUT/again.json"
./bin/docparse "$OUT/filled.pdf" --fill "$OUT/again.json" --out "$OUT/filled2.pdf" > /dev/null 2>&1 || fail "second fill failed"
./bin/docparse "$OUT/filled2.pdf" --form-schema > "$OUT/s3.json"
has "$(field "$OUT/s3.json" "form1[0].page1[0].fld_Age[0]")" '"value":"43"' "second update wins"
has "$(field "$OUT/s3.json" "form1[0].page1[0].q1_yes[0].fld_Detail[0]")" '"value":"Knee, 2025"' "first update kept"
if ./bin/docparse "$OUT/filled.pdf" --fill "$OUT/again.json" --out "$OUT/filled.pdf" > /dev/null 2>&1; then fail "--out equal to the input must be refused"; fi
echo "  TST-XFA-05 PASS"

echo "=== TST-XFA-06: one XDP stream, placeholder without /NeedsRendering ==="
./bin/docparse "$XDP" --output-dir "$OUT/p6" > "$OUT/p6.log" 2>&1
grep -q "dynamic XFA form" "$OUT/p6.log" || fail "placeholder page not recognised"
grep -q "City: Aarhus" "$OUT/p6/xfa_single_stream.pdf.md" || fail "single-stream XDP not read"
echo '{ "root[0].main[0].fld_City[0]": "Odense" }' > "$OUT/city.json"
if ./bin/docparse "$XDP" --fill "$OUT/city.json" --out "$OUT/city.pdf" > "$OUT/city.log" 2>&1; then fail "single-stream fill should be refused for now"; fi
grep -q "single-stream XDP form is not supported yet" "$OUT/city.log" || fail "single-stream refusal reason"
echo "  TST-XFA-06 PASS"

echo "=== TST-XFA-06b: static XFA keeps its page text, fields follow ==="
./bin/docparse "$FX/xfa_static.pdf" --output-dir "$OUT/p6b" > "$OUT/p6b.log" 2>&1
grep -q "static XFA form" "$OUT/p6b.log" || fail "static XFA not reported"
SMD="$OUT/p6b/xfa_static.pdf.md"
grep -q "Static questionnaire page" "$SMD" || fail "static page text lost"
grep -q "Name: Prefilled Person" "$SMD" || fail "static form fields not appended"
echo "  TST-XFA-06b PASS"

echo "=== TST-XFA-07: a plain AcroForm is not mistaken for XFA ==="
set +e; ./bin/docparse "$PLAIN" --form-schema > "$OUT/plain.log" 2>&1; rc=$?; set -e
[ "$rc" -eq 3 ] || fail "--form-schema on a non-XFA PDF should exit 3 (got $rc)"
./bin/docparse "$PLAIN" --output-dir "$OUT/p7" > "$OUT/p7.log" 2>&1
if grep -q "XFA" "$OUT/p7.log"; then fail "plain AcroForm parse mentions XFA"; fi
grep -q "Plain AcroForm" "$OUT/p7/acroform_plain.pdf.md" || fail "plain AcroForm page text lost"
echo "  TST-XFA-07 PASS"

echo "=== TST-XFA-09: the website sample is reproducible and fills ==="
cmp -s "$FX/health_declaration_example.pdf" docs/assets/health_declaration_example.pdf \
  || fail "docs/assets/health_declaration_example.pdf differs from the generator; rerun make_xfa_fixtures.ail and copy it"
./bin/docparse docs/assets/health_declaration_example.pdf --fill docs/assets/health_declaration_example.answers.json \
  --out "$OUT/example_filled.pdf" > "$OUT/example.log" 2>&1 || { cat "$OUT/example.log"; fail "sample answers do not fill"; }
grep -q "Filled (22)" "$OUT/example.log" || fail "sample fill count"
./bin/docparse "$OUT/example_filled.pdf" --form-schema > "$OUT/example.json"
has "$(field "$OUT/example.json" "form1[0].side1[0].sub_Q1_yes[0].fld_Condition[0]")" '"value":"Sprained ankle (sports injury)"' "sample follow-up answer"
cmp -s "$OUT/example_filled.pdf" docs/assets/health_declaration_example.filled.pdf \
  || fail "docs/assets/health_declaration_example.filled.pdf is stale; refill it from the answers file"
echo "  TST-XFA-09 PASS"

echo "=== TST-XFA-08: real forms from DOCPARSE_XFA_LOCAL (optional) ==="
if [ -n "${DOCPARSE_XFA_LOCAL:-}" ] && [ -d "$DOCPARSE_XFA_LOCAL" ]; then
  found=0
  for real in "$DOCPARSE_XFA_LOCAL"/*; do
    [ -f "$real" ] || continue
    # Real forms often arrive misnamed (.fdf); work on a .pdf copy in WORK_DIR.
    copy="$WORK_DIR/real_$found.pdf"; cp "$real" "$copy"
    if ! ./bin/docparse "$copy" --form-schema > "$OUT/real.json" 2>/dev/null; then continue; fi
    found=$((found + 1))
    nf=$(grep -o '{"path"' "$OUT/real.json" | wc -l | tr -d ' ')
    [ "$nf" -gt 0 ] || fail "$(basename "$real"): no fields"
    # Fill the first saved text field, read it back.
    p=$(grep -o '{"path":"[^"]*","kind":"text"[^}]*"dataPath":"[^"]\+[^}]*}' "$OUT/real.json" | head -1 | sed 's/^{"path":"\([^"]*\)".*/\1/' || true)
    [ -n "$p" ] || continue
    printf '{ "%s": "xfa-local-check" }' "$p" > "$OUT/real_values.json"
    ./bin/docparse "$copy" --fill "$OUT/real_values.json" --out "$OUT/real_filled.pdf" > /dev/null 2>&1 || fail "$(basename "$real"): fill failed"
    ./bin/docparse "$OUT/real_filled.pdf" --form-schema | grep -q '"value":"xfa-local-check"' || fail "$(basename "$real"): value not read back"
    echo "  $(basename "$real"): $nf fields, fill + read-back OK"
  done
  echo "  TST-XFA-08 PASS ($found real forms)"
else
  echo "  TST-XFA-08 SKIP (set DOCPARSE_XFA_LOCAL to a folder of real XFA forms)"
fi

echo ""
echo "All XFA form tests passed."
