#!/usr/bin/env bash
set -euo pipefail

# End-to-end test suite for legacy Word .doc (Word 97-2003 OLE2) support.
# Covers:
#   - Real Apache-2.0 MS Word .doc fixtures (tables, footnotes, endnotes,
#     comments, tracked changes, headers/footers, Unicode, citation anchors,
#     conversion warning)
#   - Password-protected / CryptoAPI-encrypted .doc rejection (pre-flight)
#   - Corrupt / truncated .doc rejection
#   - Disguised RTF / HTML / DOCX files with .doc extension (bypass soffice)
#   - Missing soffice binary (clean refusal)
#   - Scrubbed subprocess environment canary test + --check-available

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

CLI="$ROOT/bin/docparse"
FIX="$ROOT/tests/fixtures/doc_legacy"
ADAPTER="$ROOT/assets/doc_backends/adapter.py"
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

echo "=== 1. Python adapter unit checks (scrubbed env, --check-available, preflight) ==="
if python3 - "$ADAPTER" "$FIX" <<'PY'; then
import json, os, pathlib, subprocess, sys, tempfile

adapter_path = pathlib.Path(sys.argv[1])
fix_dir = pathlib.Path(sys.argv[2])
sys.path.insert(0, str(adapter_path.parent))
import adapter

# Scrubbed env must drop arbitrary secrets/API keys.
os.environ["DOCPARSE_SECRET_CANARY"] = "leak_check"
os.environ["OPENAI_API_KEY"] = "sk-canary"
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = "/tmp/fake-creds.json"
env = adapter._scrubbed_env("/tmp/fake-docparse-dir")
assert "DOCPARSE_SECRET_CANARY" not in env, f"canary leaked: {env}"
assert "OPENAI_API_KEY" not in env, f"OPENAI_API_KEY leaked: {env}"
assert "GOOGLE_APPLICATION_CREDENTIALS" not in env, f"GCP creds leaked: {env}"
assert env["HOME"] == "/tmp/fake-docparse-dir/home"
assert env["TMPDIR"] == "/tmp/fake-docparse-dir"
assert env["SAL_USE_VCLPLUGIN"] == "svp"

# Pre-flight encryption & corruption checks.
assert adapter.preflight_check_doc(fix_dir / "PasswordProtected.doc")[0] == "password_protected"
assert adapter.preflight_check_doc(fix_dir / "password_password_cryptoapi.doc")[0] == "password_protected"
assert adapter.preflight_check_doc(fix_dir / "simple-table.doc") == (None, None)

# Cell-mark counting: the ground truth behind the flattened-table warning.
# The real Word table fixture carries >= 2 cell marks (cell mark + row-end
# mark); an encrypted file reports -1 (unknown) and a table-less count is
# asserted nowhere — footnote/headerfooter fixtures may legitimately hold 0.
marks = adapter.preflight_doc_info(fix_dir / "simple-table.doc")
assert marks[0] is None and marks[2] >= 2, f"expected >= 2 cell marks in table fixture: {marks}"
assert adapter.preflight_doc_info(fix_dir / "PasswordProtected.doc")[2] == -1

with tempfile.NamedTemporaryFile(suffix=".doc", delete=False) as tf:
    tf.write(adapter.OLE2_MAGIC + b"\x00" * 50)
    trunc = pathlib.Path(tf.name)
try:
    assert adapter.preflight_check_doc(trunc)[0] == "corrupt_file"
finally:
    trunc.unlink(missing_ok=True)

# --check-available (normal + forced missing).
r1 = subprocess.run([sys.executable, str(adapter_path), "--check-available"], capture_output=True, text=True)
assert r1.returncode == 0, f"check-available rc={r1.returncode} err={r1.stderr}"
j1 = json.loads(r1.stdout)
assert j1.get("available") is True and j1.get("soffice"), f"expected soffice available: {j1}"

env2 = dict(os.environ)
env2["DOCPARSE_SOFFICE_BIN"] = "/nonexistent/soffice"
r2 = subprocess.run([sys.executable, str(adapter_path), "--check-available"], env=env2, capture_output=True, text=True)
assert r2.returncode == 0, f"check-available missing rc={r2.returncode}"
j2 = json.loads(r2.stdout)
assert j2 == {"available": False}, f"expected unavailable: {j2}"

print("adapter unit checks OK")
PY
  ok "adapter unit checks (scrubbed env, preflight, --check-available)"
else
  bad "adapter unit checks failed"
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
    # The flattened-table warning must stay silent when the table survived.
    assert not any("table cell marks" in w for w in warnings), \
        f"flatten warning must not fire when the table survived: {warnings}"
elif check == "footnote":
    assert "footnote" in kinds, f"expected footnote section, got kinds={kinds}"
    assert "word/footnotes.xml" in parts, f"expected word/footnotes.xml, got {parts}"
    assert "endnote" in kinds or "comment" in kinds, f"expected endnote/comment section, got kinds={kinds}"
elif check == "revisions":
    assert "comment" in kinds, f"expected comment section, got kinds={kinds}"
    assert "word/comments.xml" in parts, f"expected word/comments.xml, got {parts}"
    assert "change" in types, f"expected tracked change block, got types={types}"
elif check == "headerfooter":
    assert "header" in kinds and "footer" in kinds, f"expected header+footer sections, got kinds={kinds}"
    assert "word/header.xml" in parts and "word/footer.xml" in parts, f"got parts={parts}"

print(f"{name}: blocks={len(all_blocks)} types={sorted(types)} kinds={sorted(kinds)} parts={sorted(parts)}")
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

echo ""
echo "Summary: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
