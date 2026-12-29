#!/usr/bin/env bash
# Large PDFs that used to fail: (1) pdftotext output over the runtime's process
# output cap was cut off and read as "0 blocks (no text layer?)"; (2) a PDF with
# thousands of pictures ran out of FS operations (main's FS @limit). Also: when
# something still has to be left out, the output must say so.
# The cap is lowered here so a small PDF passes it. Needs poppler.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v pdftotext >/dev/null || { echo "needs poppler (pdftotext)" >&2; exit 2; }
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT

python3 - "$W" <<'PY'
import sys
import random; random.seed(1)
def pdf(path, pages, pics, tiles=0, side=1):
    objs, kids = {}, []
    objs[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    n = 4
    for i in range(1, pages + 1):
        body = b"BT /F1 11 Tf 14 TL 60 740 Td " + b" ".join(
            b"(Page %d line %d has ordinary words in its text layer.) Tj T*" % (i, j) for j in range(20)) + b" ET"
        names = b""
        for k in range(pics):
            data = bytes([k % 251]) if side == 1 else random.randbytes(side * side)
            objs[n] = b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceGray /BitsPerComponent 8 /Length %d >>\nstream\n%s\nendstream" % (side, side, len(data), data)
            names += b"/I%d %d 0 R " % (k, n); n += 1
            w, cols = (20, 20) if side == 1 else (180, 2)
            body += b" q %d 0 0 %d %d %d cm /I%d Do Q" % (w, w, 60 + k % cols * (w + 4), 60 + k // cols * (w + 4), k)
        # One picture drawn many times: poppler extracts a file per drawing.
        body += b"".join(b" q 2 0 0 2 %d %d cm /I0 Do Q" % (60 + t % 200 * 2, 60 + t // 200 * 2) for t in range(tiles))
        objs[n] = b"<< /Length %d >>\nstream\n%s\nendstream" % (len(body), body)
        objs[n+1] = b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R /Resources << /Font << /F1 3 0 R >> /XObject << %s >> >> >>" % (n, names)
        kids.append(b"%d 0 R" % (n+1)); n += 2
    objs[2] = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(kids), b" ".join(kids))
    out, off = b"%PDF-1.4\n", {}
    for k in sorted(objs):
        off[k] = len(out); out += b"%d 0 obj\n%s\nendobj\n" % (k, objs[k])
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % n + b"".join(b"%010d 00000 n \n" % off[k] for k in range(1, n))
    out += b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (n, x)
    open(path, "wb").write(out)
pdf(sys.argv[1] + "/text.pdf", 12, 0)
pdf(sys.argv[1] + "/pictures.pdf", 13, 200)
pdf(sys.argv[1] + "/tiles.pdf", 1, 1, 20100)
pdf(sys.argv[1] + "/flood.pdf", 1, 1, 60000)  # ~240 MB of disk blocks as extracted; stopped at 100 MB
pdf(sys.argv[1] + "/heavy.pdf", 1, 4, 0, 900)  # 4 pictures, 2.1 MB each as extracted; the budget is 6 MB
PY

pids=()
run() { # name file backend cap [picture-limit]
  ( mkdir -p "$W/$1"
    DOCPARSE_PROCESS_MAX_OUTPUT="$4" ./bin/docparse "$W/$2" --pdf-backend "$3" --output-dir "$W/$1" ${5:+--pdf-picture-limit "$5"} >"$W/$1.log" 2>&1 \
      || { echo "FAIL $1"; tail -5 "$W/$1.log"; exit 1; } ) & pids+=($!)
}
# -layout output of text.pdf is ~14 KB, -bbox-layout ~200 KB: 5000 cuts both.
for b in poppler auto-local pdftotext; do
  run "$b-full" text.pdf "$b" 268435456
  run "$b-cut" text.pdf "$b" 5000
done
run pictures pictures.pdf auto-local 268435456
run tiles tiles.pdf auto-local 268435456
run heavy heavy.pdf auto-local 268435456
run flood flood.pdf auto-local 268435456
run floodnone flood.pdf auto-local 268435456 none
run heavynone heavy.pdf auto-local 268435456 none
# A pdftohtml that fails: the parse goes on without fonts and pictures.
mkdir "$W/bin"; printf '#!/bin/sh\nexit 3\n' > "$W/bin/pdftohtml"; chmod +x "$W/bin/pdftohtml"
PATH="$W/bin:$PATH" run nohtml text.pdf auto-local 268435456
fail=0; for p in "${pids[@]}"; do wait "$p" || fail=1; done
[ "$fail" = 0 ] || exit 1

for b in poppler auto-local pdftotext; do
  for ext in md json; do
    cmp "$W/$b-full/text.pdf.$ext" "$W/$b-cut/text.pdf.$ext" || { echo "FAIL $b: output differs when the cap is hit"; exit 1; }
  done
  grep -q "Page 12 line 19" "$W/$b-cut/text.pdf.md" || { echo "FAIL $b: last line missing"; exit 1; }
done
grep -q "Page 13 line 19" "$W/pictures/pictures.pdf.md" || { echo "FAIL pictures: last page missing"; exit 1; }
warns() { # name file text: in the console output and in the JSON
  grep -q "$3" "$W/$1.log" && python3 -c 'import json,re,sys; sys.exit(not any(re.search(sys.argv[2], w) for w in json.load(open(sys.argv[1]))["warnings"]))' \
    "$W/$1/$2.json" "$3" || { echo "FAIL $1: no warning '$3'"; exit 1; }
}
warns heavy heavy.pdf "2 of 4 PDF pictures were left out.*--pdf-picture-limit"
grep -q "Page 1 line 19" "$W/tiles/tiles.pdf.md" || { echo "FAIL tiles: text missing"; exit 1; }
warns flood flood.pdf "All pictures in this PDF were left out.*--pdf-picture-limit"
grep -q "Page 1 line 19" "$W/flood/flood.pdf.md" || { echo "FAIL flood: text missing"; exit 1; }
warns nohtml text.pdf "pdftohtml exited 3"
for ok in poppler-full pictures tiles heavynone floodnone; do
  if grep -qi "left out\|could not be read" "$W/$ok.log"; then echo "FAIL $ok: warns although nothing is missing"; exit 1; fi
done
echo "large PDFs: all checks passed"
