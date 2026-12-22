#!/usr/bin/env bash
set -euo pipefail

# End-to-end test suite for pure-AILANG legacy Word .doc (Word 97-2003 OLE2) support.
# Covers:
#   - Pure-AILANG inline tests (ole2_doc.ail + doc_backend_external.ail)
#   - Real Apache-2.0 MS Word .doc fixtures (tables, footnotes, endnotes,
#     comments, tracked changes, headers/footers, Unicode, citation anchors,
#     conversion warning, zero false-positive flattened-table warnings)
#   - Synthetic macOS textutil .doc fixtures (0x07 UTF-16-LE flattened-table
#     warning fires on textutil-table.doc and NOT on textutil-plain.doc)
#   - Password-protected / CryptoAPI-encrypted .doc rejection (pre-flight)
#   - Corrupt / truncated .doc rejection
#   - Disguised RTF / HTML / DOCX files with .doc extension (bypass soffice)
#   - Missing soffice binary (clean refusal)
#   - Scrubbed subprocess environment canary test (clearEnv: true)
#   - Zero leftover /tmp/docparse-doc-* or /tmp/docparse-embedded/* temp files

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

CLI="$ROOT/bin/docparse"
FIX="$ROOT/tests/fixtures/doc_legacy"
TMP="$(mktemp -d -t docparse-doc-legacy-test-XXXXXX)"
trap 'rm -rf "$TMP"' EXIT

PASS=0
FAIL=0

ok() {
  echo "  PASS: $1"
  PASS=$((PASS + 1))
}

bad() {
  echo "  FAIL: $1" >&2
  FAIL=$((FAIL + 1))
}

run_parse() {
  local outdir="$1"
  shift
  mkdir -p "$outdir"
  "$CLI" "$@" --output-dir "$outdir"
}

echo "=== 1. Pure-AILANG inline tests (ole2_doc.ail + doc_backend_external.ail) ==="
if ailang test --allow-skips docparse/services/ole2_doc.ail docparse/services/doc_backend_external.ail; then
  ok "ailang test ole2_doc.ail doc_backend_external.ail"
else
  bad "ailang test failed"
fi

echo "=== 2. Real MS Word .doc fixtures ==="
check_real_doc() {
  local name="$1"
  local extra_check="$2"
  local outdir="$TMP/out_${name%.doc}"
  local log="$TMP/log_${name%.doc}.txt"
  if run_parse "$outdir" "$FIX/$name" >"$log" 2>&1; then
    local json_file="$outdir/${name}.json"
    if [ ! -f "$json_file" ]; then
      bad "$name produced no JSON output ($json_file)"
      cat "$log" >&2
      return
    fi
    if python3 - "$json_file" "$name" "$extra_check" <<'PY'; then
import json, sys

json_path, name, check = sys.argv[1], sys.argv[2], sys.argv[3]
data = json.load(open(json_path, encoding="utf-8"))
doc = data["document"]
assert doc["format"] == "doc", f"format={doc['format']}"
assert doc["filename"].endswith(name), f"filename={doc['filename']}"
plain = doc.get("plainText", "")
assert len(plain.strip()) > 0, "plainText is empty"

warnings = data.get("warnings", [])
assert any("Converted from legacy Word .doc" in w for w in warnings), f"missing conversion warning: {warnings}"
flat_needle = "table cell markers (0x07) but LibreOffice produced no tables"
has_flat = any(flat_needle in w for w in warnings)

def walk(blocks):
    for b in blocks:
        yield b
        if b.get("type") == "section":
            yield from walk(b.get("blocks", []))

all_blocks = list(walk(doc["blocks"]))
assert all_blocks, "no blocks extracted"

# Check citation anchors on top-level/nested blocks.
parts = set()
has_blk_id = False
for b in all_blocks:
    bid = b.get("blockId") if b.get("type") == "comment" else b.get("id")
    if isinstance(bid, str) and bid.startswith("blk_") and len(bid) == 16:
        has_blk_id = True
    src = b.get("source", {})
    if src.get("part"):
        parts.add(src["part"])
    assert isinstance(b.get("charStart"), int) and isinstance(b.get("charEnd"), int), f"missing offsets on {b.get('type')}"
assert has_blk_id, "no blk_* citation anchor ID found"
assert "word/document.xml" in parts, f"expected word/document.xml in source parts, got {parts}"

types = {b.get("type") for b in all_blocks}
kinds = {b.get("kind") for b in all_blocks if b.get("type") == "section"}

if check == "table":
    assert "table" in types, f"expected table block, got types={types}"
    assert not has_flat, f"unexpected flattened-table warning on {name}: {warnings}"
elif check == "footnote":
    assert "footnote" in kinds, f"expected footnote section, got kinds={kinds}"
    assert "word/footnotes.xml" in parts, f"expected word/footnotes.xml, got {parts}"
    assert "endnote" in kinds or "comment" in kinds, f"expected endnote/comment section, got kinds={kinds}"
    assert not has_flat, f"unexpected flattened-table warning on {name}: {warnings}"
elif check == "revisions":
    assert "comment" in kinds, f"expected comment section, got kinds={kinds}"
    assert "word/comments.xml" in parts, f"expected word/comments.xml, got {parts}"
    assert "change" in types, f"expected tracked change block, got types={types}"
    assert not has_flat, f"unexpected flattened-table warning on {name}: {warnings}"
elif check == "headerfooter":
    assert "header" in kinds and "footer" in kinds, f"expected header+footer sections, got kinds={kinds}"
    assert "word/header.xml" in parts and "word/footer.xml" in parts, f"got parts={parts}"
    assert not has_flat, f"unexpected flattened-table warning on {name}: {warnings}"
elif check == "textutil_table":
    assert has_flat, f"expected flattened-table warning on {name}, got {warnings}"
    assert "table" not in types, f"expected no table block on {name}, got types={types}"
elif check == "textutil_plain":
    assert not has_flat, f"unexpected flattened-table warning on {name}: {warnings}"

print(f"{name}: blocks={len(all_blocks)} types={sorted(types)} kinds={sorted(kinds)} parts={sorted(parts)} flatWarn={has_flat}")
PY
      ok "$name ($extra_check)"
    else
      bad "$name assertions failed"
    fi
  else
    bad "$name exited non-zero"
    cat "$log" >&2
  fi
}

check_real_doc "simple-table.doc" "table"
check_real_doc "footnote.doc" "footnote"
check_real_doc "MarkAuthorsTable.doc" "revisions"
check_real_doc "HeaderFooterUnicode.doc" "headerfooter"
check_real_doc "textutil-table.doc" "textutil_table"
check_real_doc "textutil-plain.doc" "textutil_plain"

echo "=== 3. Password-protected & encrypted .doc rejection ==="
for enc in PasswordProtected.doc password_password_cryptoapi.doc; do
  outdir="$TMP/out_enc_${enc%.doc}"
  log="$TMP/log_enc_${enc%.doc}.txt"
  if run_parse "$outdir" "$FIX/$enc" >"$log" 2>&1; then
    bad "$enc unexpectedly succeeded"
  else
    if grep -qiE "password-protected|encrypted" "$log"; then
      if [ -z "$(ls -A "$outdir" 2>/dev/null)" ]; then
        ok "$enc rejected cleanly with 0 output files"
      else
        bad "$enc wrote output files: $(ls -A "$outdir")"
      fi
    else
      bad "$enc error missing password-protected/encrypted: $(cat "$log")"
    fi
  fi
done

echo "=== 4. Damaged / truncated .doc rejection ==="
CORRUPT_BIN="$TMP/corrupt.doc"
TRUNC_BIN="$TMP/truncated.doc"
printf "not a real word document at all\n" > "$CORRUPT_BIN"
python3 -c 'import pathlib, sys; pathlib.Path(sys.argv[1]).write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 92)' "$TRUNC_BIN"
for badf in "$CORRUPT_BIN" "$TRUNC_BIN"; do
  bname="$(basename "$badf" .doc)"
  outdir="$TMP/out_$bname"
  log="$TMP/log_$bname.txt"
  if run_parse "$outdir" "$badf" >"$log" 2>&1; then
    bad "$bname.doc unexpectedly succeeded"
  else
    if grep -qiE "corrupt|not a valid" "$log"; then
      if [ -z "$(ls -A "$outdir" 2>/dev/null)" ]; then
        ok "$bname.doc rejected cleanly with 0 output files"
      else
        bad "$bname.doc wrote output files: $(ls -A "$outdir")"
      fi
    else
      bad "$bname.doc error missing corrupt/not a valid: $(cat "$log")"
    fi
  fi
done

echo "=== 5. Disguised RTF / HTML / DOCX .doc files (no soffice!) ==="
RTF_DOC="$TMP/disguised_rtf.doc"
HTML_DOC="$TMP/disguised_html.doc"
DOCX_DOC="$TMP/disguised_docx.doc"
DOCX_NOPART_DOC="$TMP/challenge_footnote_no_part.doc"

printf '{\\rtf1\\ansi\\deff0 {\\fonttbl {\\f0 Courier;}} \\f0\\fs24 Disguised RTF legacy document.\\par}\n' > "$RTF_DOC"
printf '<!DOCTYPE html><html><body><h1>Disguised HTML Title</h1><p>Hello from HTML disguised as doc.</p></body></html>\n' > "$HTML_DOC"
cp "$ROOT/data/test_files/challenge/challenge_footnotes_parts.docx" "$DOCX_DOC"
cp "$ROOT/data/test_files/challenge/challenge_footnote_no_part.docx" "$DOCX_NOPART_DOC"

check_disguised() {
  local path="$1"
  local expected_fmt="$2"
  local expected_text="$3"
  local bname
  bname="$(basename "$path")"
  local outdir="$TMP/out_disguised_${bname%.doc}"
  local log="$TMP/log_disguised_${bname%.doc}.txt"
  if DOCPARSE_SOFFICE_BIN=/nonexistent/soffice run_parse "$outdir" "$path" >"$log" 2>&1; then
    local json_file="$outdir/${bname}.json"
    if python3 - "$json_file" "$expected_fmt" "$expected_text" <<'PY'; then
import json, sys
jpath, fmt, needle = sys.argv[1], sys.argv[2], sys.argv[3]
data = json.load(open(jpath, encoding="utf-8"))
doc = data["document"]
assert doc["format"] == fmt, f"expected format={fmt}, got {doc['format']}"
assert needle in doc.get("plainText", ""), f"expected {needle!r} in plainText={doc.get('plainText', '')!r}"
PY
      ok "$bname routed natively to $expected_fmt without LibreOffice"
    else
      bad "$bname content/format mismatch"
    fi
  else
    bad "$bname failed with DOCPARSE_SOFFICE_BIN=/nonexistent/soffice"
    cat "$log" >&2
  fi
}

check_disguised "$RTF_DOC" "rtf" "Disguised RTF legacy document"
check_disguised "$HTML_DOC" "html" "Disguised HTML Title"
check_disguised "$DOCX_DOC" "docx" "footnote"
check_disguised "$DOCX_NOPART_DOC" "docx" "Quarterly Figures"

echo "=== 6. Missing soffice binary on real OLE2 .doc ==="
outdir="$TMP/out_nosoffice"
log="$TMP/log_nosoffice.txt"
if DOCPARSE_SOFFICE_BIN=/nonexistent/soffice run_parse "$outdir" "$FIX/simple-table.doc" >"$log" 2>&1; then
  bad "missing soffice unexpectedly succeeded"
else
  if grep -qiE "soffice_unavailable|LibreOffice.*not installed" "$log"; then
    if [ -z "$(ls -A "$outdir" 2>/dev/null)" ]; then
      ok "missing soffice cleanly refused with 0 output files"
    else
      bad "missing soffice wrote output files: $(ls -A "$outdir")"
    fi
  else
    bad "missing soffice unexpected error: $(cat "$log")"
  fi
fi

echo "=== 7. Scrubbed subprocess environment canary test (clearEnv: true) ==="
FAKE_SOFFICE="$TMP/fake_soffice.sh"
ENV_DUMP="$TMP/stub_env.txt"
cat > "$FAKE_SOFFICE" <<EOF
#!/usr/bin/env bash
env > "$ENV_DUMP"
echo "stub invoked" >&2
exit 1
EOF
chmod +x "$FAKE_SOFFICE"
outdir="$TMP/out_env_canary"
log="$TMP/log_env_canary.txt"
DOCPARSE_SECRET_CANARY=super_secret_canary \
OPENAI_API_KEY=sk-canary-test \
DOCPARSE_SOFFICE_BIN="$FAKE_SOFFICE" \
  run_parse "$outdir" "$FIX/simple-table.doc" >"$log" 2>&1 || true
if [ ! -f "$ENV_DUMP" ]; then
  bad "fake soffice stub was not executed"
elif grep -qE "DOCPARSE_SECRET_CANARY|super_secret_canary|OPENAI_API_KEY|sk-canary-test" "$ENV_DUMP"; then
  bad "secret env leaked to soffice subprocess: $(cat "$ENV_DUMP")"
elif grep -q "^SAL_USE_VCLPLUGIN=svp$" "$ENV_DUMP" && grep -q "^TMPDIR=/tmp/docparse-doc-" "$ENV_DUMP"; then
  ok "clearEnv: true dropped secrets and set isolated SAL_USE_VCLPLUGIN/TMPDIR"
else
  bad "expected isolated env vars missing in stub dump: $(cat "$ENV_DUMP")"
fi

echo "=== 8. Temp directory cleanup check ==="
LEFTOVER_DOC="$(find /tmp -maxdepth 1 -name 'docparse-doc-*' 2>/dev/null || true)"
LEFTOVER_EMB="$(find /tmp/docparse-embedded -mindepth 1 2>/dev/null || true)"
if [ -n "$LEFTOVER_DOC" ]; then
  bad "leftover /tmp/docparse-doc-* entries: $LEFTOVER_DOC"
else
  ok "zero leftover /tmp/docparse-doc-* temp dirs"
fi
if [ -n "$LEFTOVER_EMB" ]; then
  bad "leftover /tmp/docparse-embedded/* entries: $LEFTOVER_EMB"
else
  ok "zero leftover /tmp/docparse-embedded/* temp files"
fi

echo ""
echo "Summary: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
