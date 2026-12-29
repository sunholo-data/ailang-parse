#!/usr/bin/env bash
# What actually reaches the model for a page-limited scan. --ai-host hands every
# model call to a local socket; this records the PDFs in those calls. A page
# limit caps cost only if NO request carries the rest of the file, including the
# title/author lookup, which used to send the whole PDF every time.
# Offline, no AI. Needs poppler (pdfinfo).
set -uo pipefail
cd "$(dirname "$0")/.."
command -v pdfinfo >/dev/null || { echo "needs poppler (pdfinfo)"; exit 2; }
W="$(mktemp -d /tmp/aipages.XXXXXX)"; HOST=""
trap '[ -n "$HOST" ] && kill "$HOST" 2>/dev/null; rm -rf "$W"' EXIT

cat >"$W/host.py" <<'PY'
import base64, json, os, socket, subprocess, sys, threading
work = sys.argv[1]; srv = socket.socket(socket.AF_UNIX); srv.bind(f"{work}/s"); srv.listen(8)
lock = threading.Lock(); n = 0
def serve(c):
    global n
    for line in c.makefile("rb"):
        for m in json.loads(line).get("media", []):
            with lock: n += 1; p = f"{work}/sent{n}.pdf"
            open(p, "wb").write(base64.b64decode(m["bytes_b64"]))
            info = subprocess.run(["pdfinfo", p], capture_output=True, text=True).stdout
            pages = [l.split()[1] for l in info.splitlines() if l.startswith("Pages:")] or ["?"]
            with lock, open(f"{work}/log", "a") as f: f.write(pages[0] + "\n")
        c.sendall(b'{"ok":true,"text":"[]"}\n')
while True: threading.Thread(target=serve, args=(srv.accept()[0],), daemon=True).start()
PY
# A 6-page PDF with no text layer.
python3 - "$W/scan.pdf" <<'PY'
import sys
n = 6; objs = [b"<</Type/Catalog/Pages 2 0 R>>",
  b"<</Type/Pages/Count %d/Kids[%s]>>" % (n, b" ".join(b"%d 0 R" % (3 + 2*i) for i in range(n)))]
for i in range(n):
    s = b"0.5 g %d 100 200 200 re f" % (50 + i)
    objs += [b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<<>>/Contents %d 0 R>>" % (4 + 2*i),
             b"<</Length %d>>stream\n%s\nendstream" % (len(s), s)]
out = b"%PDF-1.4\n"; offs = []
for k, o in enumerate(objs, 1): offs.append(len(out)); out += b"%d 0 obj\n%s\nendobj\n" % (k, o)
x = len(out); out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs)+1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
open(sys.argv[1], "wb").write(out + b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (len(objs)+1, x))
PY
# The same, encrypted (opens without a password): pdf_pages refuses it, poppler cuts it.
uv run -q --no-project --with pypdf --with cryptography python -I - "$W" <<'PY' || { echo "could not encrypt the fixture"; exit 2; }
import sys
from pypdf import PdfReader, PdfWriter
w = PdfWriter(clone_from=PdfReader(sys.argv[1] + "/scan.pdf")); w.encrypt("", "owner", algorithm="AES-128"); w.write(sys.argv[1] + "/locked.pdf")
PY
python3 "$W/host.py" "$W" & HOST=$!
for _ in $(seq 50); do [ -S "$W/s" ] && break; sleep 0.1; done

fail=0
check() { # file, pages, expected requests: title/author lookup + one per page
  rm -f "$W/log"
  DOCPARSE_PAGES="$2" DOCPARSE_PDF_BACKEND=ai DOCPARSE_OUTPUT_DIR="$W" ailang run --entry main \
    --caps IO,FS,Env,AI,Net,Process,Clock --ai-host "unix://$W/s" docparse/main.ail "$W/$1.pdf" >"$W/out" 2>&1
  local got; got="$(tr '\n' ' ' <"$W/log" 2>/dev/null)"
  local want; want="$(printf '1 %.0s' $(seq "$3"))"
  if [ "$got" = "$want" ]; then echo "  ok   $1 pages='$2': $3 requests, one page each"
  else echo "  FAIL $1 pages='$2': pages per request [$got], want [$want]"; tail -3 "$W/out"; fail=1; fi
}
check scan "2-3" 3
check scan "5"   2
check scan ""    7
check locked "5"   2
check locked "2-3" 3
check locked ""    7
[ $fail = 0 ] && echo "PASS: no request carries more than one page" || exit 1
