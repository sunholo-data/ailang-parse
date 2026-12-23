#!/usr/bin/env bash
# Zero-Python / zero-uv end-to-end verification for pure-AILANG poppler backends.
# Runs pdftotext, poppler, auto-free, poppler-slides, and words (highlight anchoring)
# with a scrubbed PATH containing ONLY ailang + poppler-utils + mktemp (no python, no uv).

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

for req in ailang pdftotext pdfinfo pdfimages pdftohtml pdftoppm mktemp; do
  command -v "$req" >/dev/null || { echo "SKIP: missing required binary $req"; exit 0; }
done

NOPPY="$(mktemp -d /tmp/docparse-nopy-bin-XXXXXX)"
OUT="$(mktemp -d /tmp/docparse-nopy-out-XXXXXX)"
cleanup() { rm -rf "$NOPPY" "$OUT"; }
trap cleanup EXIT

for bin in ailang pdftotext pdfinfo pdfimages pdftohtml pdftoppm mktemp; do
  ln -s "$(command -v "$bin")" "$NOPPY/$bin"
done

# Confirm python3 and uv are completely unreachable on NOPPY PATH.
if PATH="$NOPPY" /bin/sh -c 'command -v python3 >/dev/null 2>&1 || command -v uv >/dev/null 2>&1'; then
  echo "FAIL: python3 or uv still reachable on scrubbed PATH"
  exit 1
fi

run_nopy() {
  local backend="$1"
  shift
  PATH="$NOPPY" DOCPARSE_PDF_BACKEND="$backend" ailang run \
    --caps IO,FS,Env,AI,Clock,Net,Process \
    --max-recursion-depth 50000 \
    --entry main docparse/main.ail "$@"
}

echo "=== 1. pdftotext (simple_text.pdf, zero Python/uv) ==="
run_nopy pdftotext data/test_files/simple_text.pdf --stdout json > "$OUT/simple_pdftotext.json"
grep -q '"blocks"' "$OUT/simple_pdftotext.json"

echo "=== 2. poppler (table_report.pdf, zero Python/uv) ==="
run_nopy poppler data/test_files/table_report.pdf --stdout json > "$OUT/table_poppler.json"
grep -q '"type":"table"' "$OUT/table_poppler.json"

echo "=== 3. auto-free (multipage_spec.pdf, zero Python/uv) ==="
run_nopy auto-free data/test_files/multipage_spec.pdf --stdout json > "$OUT/spec_autofree.json"
grep -q '"type":"heading"' "$OUT/spec_autofree.json"

echo "=== 4. poppler-slides (multipage_spec.pdf -> pptx, zero Python/uv) ==="
run_nopy "" data/test_files/multipage_spec.pdf --convert "$OUT/slides.pptx" >/dev/null
[ -s "$OUT/slides.pptx" ] || { echo "FAIL: slides.pptx missing or empty"; exit 1; }

echo "=== 5. words highlight anchoring (challenge_pdf_highlights.pdf, zero Python/uv) ==="
run_nopy pdftotext data/test_files/challenge/challenge_pdf_highlights.pdf --stdout json > "$OUT/highlights.json"
grep -q 'shall indemnify' "$OUT/highlights.json"
grep -q 'net thirty days' "$OUT/highlights.json"

echo "=== 6. Zero /tmp/docparse-poppler-* leftovers ==="
if compgen -G "/tmp/docparse-poppler-*" >/dev/null; then
  echo "FAIL: temp dir leftovers found:"
  ls -ld /tmp/docparse-poppler-*
  exit 1
fi

echo "PASS: all 5 pure-AILANG poppler PDF modes verified with ZERO python3/uv on PATH"
