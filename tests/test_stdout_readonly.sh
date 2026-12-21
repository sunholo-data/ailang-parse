#!/usr/bin/env bash
# Test --stdout md|json pipe mode (#239) and AILANG v1.3.0 FS[mode=read] (--read-only)
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DOCPARSE="$REPO_ROOT/bin/docparse"
TEST_DIR="$REPO_ROOT/data/test_files"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

PASS=0
FAIL=0

ok() {
  echo "  PASS: $1"
  PASS=$((PASS + 1))
}

fail() {
  echo "  FAIL: $1" >&2
  FAIL=$((FAIL + 1))
}

assert_empty_dir() {
  local dir="$1" label="$2"
  local count
  count="$(ls -A "$dir" | wc -l | tr -d ' ')"
  if [ "$count" -eq 0 ]; then
    ok "$label (0 files created)"
  else
    fail "$label (expected 0 files, found: $(ls -A "$dir" | tr '\n' ' '))"
  fi
}

assert_exit2() {
  local label="$1"
  shift
  local out_err rc
  out_err="$(mktemp)"
  set +e
  "$DOCPARSE" "$@" > /dev/null 2> "$out_err"
  rc=$?
  set -e
  if [ "$rc" -eq 2 ] && grep -q "Error:" "$out_err"; then
    ok "$label (exit 2)"
  else
    fail "$label (rc=$rc, stderr=$(cat "$out_err"))"
  fi
  rm -f "$out_err"
}

echo "=== Validation rejections (exit 2) ==="
assert_exit2 "--read-only + --convert" "$TEST_DIR/sample.docx" --read-only --convert "$TMP/out.md"
assert_exit2 "--read-only + --output-dir" "$TEST_DIR/sample.docx" --read-only --output-dir "$TMP/out"
assert_exit2 "--read-only + --generate" --read-only --generate "$TMP/out.docx" --prompt "hello"
assert_exit2 "--read-only + --edit" "$TEST_DIR/sample.docx" --read-only --edit "$TMP/out.docx" --strip-comments
assert_exit2 "--read-only + --fill" "$TEST_DIR/sample.docx" --read-only --fill "$TMP/v.json" --out "$TMP/f.pdf"
assert_exit2 "invalid --stdout foo" "$TEST_DIR/sample.docx" --stdout foo
assert_exit2 "missing --stdout value" "$TEST_DIR/sample.docx" --stdout
assert_exit2 "multi-file --stdout json" "$TEST_DIR/merged_header.md" "$TEST_DIR/ailang_formats.csv" --stdout json
assert_exit2 "--stdout json + --convert" "$TEST_DIR/sample.docx" --stdout json --convert "$TMP/out.md"
assert_exit2 "--stdout json + --edit" "$TEST_DIR/sample.docx" --stdout json --edit "$TMP/out.docx" --strip-comments
assert_exit2 "--stdout json + --fill" "$TEST_DIR/sample.docx" --stdout json --fill "$TMP/v.json" --out "$TMP/f.pdf"

echo ""
echo "=== --stdout json & md purity + zero sidecars ==="
CWD_CLEAN="$TMP/cwd_clean"
mkdir -p "$CWD_CLEAN"
OUT_ENV="$TMP/out_env"
mkdir -p "$OUT_ENV"

JSON_OUT="$(cd "$CWD_CLEAN" && DOCPARSE_OUTPUT_DIR="$OUT_ENV" "$DOCPARSE" "$TEST_DIR/sample.docx" --stdout json)"
python3 - "$JSON_OUT" <<'PY'
import json, re, sys
data = json.loads(sys.argv[1])
doc = data["document"]
assert isinstance(doc.get("plainText"), str) and len(doc["plainText"]) > 0, "missing/empty document.plainText"
blocks = doc.get("blocks", [])
assert len(blocks) > 0, "expected non-empty blocks"
blk_ids = []
for b in blocks:
    bid = b.get("blockId") if b.get("type") == "comment" else b.get("id")
    assert isinstance(bid, str) and re.fullmatch(r"blk_[0-9a-f]{12}", bid), f"bad block id: {bid!r}"
    assert isinstance(b.get("source"), dict) and b["source"].get("part"), f"bad source: {b.get('source')!r}"
    assert isinstance(b.get("charStart"), int) and isinstance(b.get("charEnd"), int), "missing charStart/charEnd"
    blk_ids.append(bid)
assert len(blk_ids) > 0
PY
ok "sample.docx --stdout json valid JSON with plainText, blk_* IDs, source, charStart/charEnd"
assert_empty_dir "$CWD_CLEAN" "sample.docx --stdout json cwd"
assert_empty_dir "$OUT_ENV" "sample.docx --stdout json ignores DOCPARSE_OUTPUT_DIR"

MD_OUT="$(cd "$CWD_CLEAN" && "$DOCPARSE" "$TEST_DIR/sample.docx" --stdout md)"
if [ -n "$MD_OUT" ] && ! printf '%s' "$MD_OUT" | grep -qE "=== AILANG Parse|^File:     |^Format:   |--- Content Blocks ---|JSON output written|Markdown output written"; then
  ok "sample.docx --stdout md clean Markdown without banner lines"
else
  fail "sample.docx --stdout md contained banner lines or was empty"
fi
assert_empty_dir "$CWD_CLEAN" "sample.docx --stdout md cwd"

# Explicit --read-only with --stdout json
RO_OUT="$(cd "$CWD_CLEAN" && "$DOCPARSE" "$TEST_DIR/sample.docx" --read-only --stdout json)"
python3 -c 'import json, sys; d=json.loads(sys.argv[1]); assert d["document"]["plainText"]' "$RO_OUT"
ok "sample.docx --read-only --stdout json"
assert_empty_dir "$CWD_CLEAN" "sample.docx --read-only --stdout json cwd"

echo ""
echo "=== Multi-format FS[mode=read] coverage ==="
FIXTURES=(
  "sample.docx"
  "pandoc_basic.pptx"
  "pandoc_basic.xlsx"
  "officeparser.odt"
  "pandoc_planets.html"
  "merged_header.md"
  "ailang_formats.csv"
)
for name in "${FIXTURES[@]}"; do
  path="$TEST_DIR/$name"
  fmt_out="$(cd "$CWD_CLEAN" && "$DOCPARSE" "$path" --stdout json)"
  python3 - "$name" "$fmt_out" <<'PY'
import json, re, sys
name, raw = sys.argv[1], sys.argv[2]
data = json.loads(raw)
doc = data["document"]
assert isinstance(doc.get("plainText"), str), f"{name}: missing plainText"
blocks = doc.get("blocks", [])
assert len(blocks) > 0, f"{name}: no blocks"
b0 = blocks[0]
bid = b0.get("blockId") if b0.get("type") == "comment" else b0.get("id")
assert isinstance(bid, str) and re.fullmatch(r"blk_[0-9a-f]{12}", bid), f"{name}: bad id {bid!r}"
PY
  ok "$name --stdout json under FS[mode=read]"
done
assert_empty_dir "$CWD_CLEAN" "all 7 fixtures cwd after --stdout json"

echo ""
echo "=== Runtime E_FS_READ_ONLY enforcement check ==="
RO_ERR="$(cd "$REPO_ROOT" && ailang run --quiet --entry main --caps "IO,FS[mode=read],Env" --max-recursion-depth 50000 docparse/main.ail "$TEST_DIR/merged_header.md" 2>&1 || true)"
if printf '%s' "$RO_ERR" | grep -q "E_FS_READ_ONLY"; then
  ok "AILANG runtime enforces E_FS_READ_ONLY on mutating FS op"
else
  fail "expected E_FS_READ_ONLY when sidecar write attempted under FS[mode=read] (got: $RO_ERR)"
fi

echo ""
echo "=== Summary: $PASS passed, $FAIL failed ==="
[ "$FAIL" -eq 0 ]
