#!/usr/bin/env bash
# Compare the single-page response against Poppler's full-document output.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
pdf=data/test_files/multipage_spec.pdf
pdftoppm -r 100 -png "$pdf" "$tmp/ref"
bin/docparse-render "$pdf" --page 2 --dpi 100 > "$tmp/result.json"
python3 - "$tmp" <<'PY'
import base64, json, pathlib, sys
root = pathlib.Path(sys.argv[1])
result = json.loads((root / "result.json").read_text())
assert result["encoding"] == "base64" and result["content_type"] == "image/png"
pages = {int(p.stem.split("-")[1]): p.read_bytes() for p in root.glob("ref-*.png")}
assert pages[1] != pages[2]
assert base64.b64decode(result["content"], validate=True) == pages[2]
PY
for page in 0 -1 abc 2147483648 9999; do
  if bin/docparse-render "$pdf" --page "$page" > /dev/null 2>&1; then
    echo "Unexpected success for page $page" >&2
    exit 1
  fi
done

# Stand in for LibreOffice so the Office path runs even on Poppler-only CI.
cat > "$tmp/soffice" <<'STUB'
#!/usr/bin/env bash
set -eu
dir="$(dirname "${!#}")"
test -s "$dir/input.docx"
echo "$dir" > "$(dirname "$0")/stage"
cp data/test_files/multipage_spec.pdf "$dir/input.pdf"
STUB
chmod +x "$tmp/soffice"
bin/docparse-render data/test_files/sample.docx --soffice "$tmp/soffice" --page 2 --dpi 100 > "$tmp/office.json"
cmp "$tmp/result.json" "$tmp/office.json"
test ! -e "$(cat "$tmp/stage")"
if bin/docparse-render data/test_files/sample.docx --soffice "$tmp/soffice" --page 9999 > /dev/null; then
  exit 1
fi
test ! -e "$(cat "$tmp/stage")"

# A page request must never silently switch to a full render.
if bin/docparse-render "$pdf" --page 1 --output-dir "$tmp/all" > /dev/null 2>&1; then
  exit 1
fi
test ! -e "$tmp/all"
if bin/docparse-render "$pdf" --page 1 --compare "$pdf" > /dev/null 2>&1; then
  exit 1
fi
