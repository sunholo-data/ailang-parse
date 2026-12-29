#!/usr/bin/env bash
# aiCallsUsed must be the PDF pages sent to the model: the hosted API bills on
# it. It used to say 1 for any whole-document `ai` parse or hybrid full scan.
# Offline: --ai-stub answers every model call. Needs poppler.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v pdfinfo >/dev/null || { echo "needs poppler (pdfinfo)" >&2; exit 2; }
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT

python3 - "$W" <<'PY'
import sys
def pdf(path, kinds):
    # kinds: "t" a page of text, "s" a scanned page (picture, no text layer)
    objs, kids = {}, []
    objs[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    img = bytes([200, 120, 60, 200]) 
    objs[4] = b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceGray /BitsPerComponent 8 /Length 4 >>\nstream\n" + img + b"\nendstream"
    n = 5
    for i, k in enumerate(kinds, 1):
        if k == "t":
            lines = b" ".join(b"(Page %d line %d has ordinary words in its text layer.) Tj T*" % (i, j) for j in range(20))
            body = b"BT /F1 11 Tf 14 TL 60 740 Td " + lines + b" ET"
        else:
            body = b"q 612 0 0 792 0 0 cm /Im0 Do Q"
        objs[n] = b"<< /Length %d >>\nstream\n%s\nendstream" % (len(body), body)
        objs[n+1] = b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R /Resources << /Font << /F1 3 0 R >> /XObject << /Im0 4 0 R >> >> >>" % n
        kids.append(b"%d 0 R" % (n+1)); n += 2
    objs[2] = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(kids), b" ".join(kids))
    out, off = b"%PDF-1.4\n", {}
    for k in sorted(objs):
        off[k] = len(out); out += b"%d 0 obj\n%s\nendobj\n" % (k, objs[k])
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % n + b"".join(b"%010d 00000 n \n" % off[k] for k in range(1, n))
    out += b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (n, x)
    open(path, "wb").write(out)
w = sys.argv[1]
pdf(w+"/digital.pdf", "tttttt"); pdf(w+"/scan.pdf", "ssssss")
pdf(w+"/mixed.pdf", "ttsstt"); pdf(w+"/short.pdf", "sss")
PY

# Prints what planPdfAiPages says for the same file, backend and range: the
# hosted API reserves that many pages, so it must equal what the parse uses.
cat > "$W/plan_harness.ail" <<'AIL'
module plan_harness
import docparse/services/orchestrator (planPdfAiPages, defaultParseOptions)
import std/env (getArgs, getEnvOr)
import std/io (println)
import std/result (Ok, Err)
export func main() -> () ! {IO, FS, Env, Process} = {
  let opts = {defaultParseOptions() | pdfBackend: getEnvOr("P_BACKEND", ""), pdfPages: getEnvOr("P_PAGES", "")};
  match planPdfAiPages(getEnvOr("P_FILE", ""), opts) {
    Ok(n) => println("plan=${show(n)}"),
    Err(e) => println("plan=refused ${e.code}")
  }
}
AIL
# Each case has its own output directory, so they run at the same time.
n=0; pids=()
check() { # file backend pages expected(aiCallsUsed/pageCount, or "refused")
  n=$((n+1)); local d="$W/case$n"; mkdir -p "$d/out"
  echo "  FAIL $1 $2 pages='$3': the case crashed" >"$d/result"
  ( set +e; if DOCPARSE_PDF_BACKEND="$2" DOCPARSE_PAGES="$3" DOCPARSE_OUTPUT_DIR="$d/out" \
       ailang run --entry main --caps IO,FS,Env,AI,Net,Process,Clock --ai-stub \
         docparse/main.ail "$W/$1.pdf" >"$d/log" 2>&1
    then got="$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print("%s/%s"%(d["aiCallsUsed"],d["document"]["metadata"].get("pageCount")))' "$d/out/$1.pdf.json" 2>/dev/null || echo "no output")"
    elif [ -z "$(ls -A "$d/out")" ]; then got=refused
    else got="failed but wrote output"; fi
    if [ "$2" = ai ] || [ "$2" = hybrid ]; then
      plan="$(P_FILE="$W/$1.pdf" P_BACKEND="$2" P_PAGES="$3" ailang run --package-dir "$PWD" --relax-modules \
        --entry main --caps IO,FS,Env,Process "$W/plan_harness.ail" 2>>"$d/log" | sed -n 's/^plan=\([^ ]*\).*/\1/p')"
      [ "$plan" = "${got%%/*}" ] || got="$got but planned '$plan'"
    fi
    if [ "$got" = "$4" ]; then echo "  ok   $1 $2 pages='$3' -> $got" >"$d/result"
    else { echo "  FAIL $1 $2 pages='$3': expected $4, got $got"; tail -5 "$d/log"; } >"$d/result"; fi ) &
  pids+=($!)
  if [ $((n % 4)) -eq 0 ]; then wait "${pids[@]}"; pids=(); fi   # at most 4 at once
}
check digital ai     ""     6/6
check scan    ai     ""     6/6
check short   ai     ""     3/3
check scan    ai     "2-3"  2/6
check scan    hybrid ""     6/6
check scan    hybrid "5-"   2/6
check digital hybrid ""     0/6
check mixed   hybrid ""     2/6
check mixed   hybrid "1-3"  1/6
check digital ""     ""     0/6
# A range that selects nothing must not fall through to the whole document.
check scan    ai     "9"    refused
check scan    hybrid "abc"  refused
check digital ""     "9"    refused
[ ${#pids[@]} -eq 0 ] || wait "${pids[@]}"
for i in $(seq 1 "$n"); do cat "$W/case$i/result"; done
fail=0; for i in $(seq 1 "$n"); do grep -q '^  ok' "$W/case$i/result" || fail=$((fail+1)); done
echo "$((n-fail)) passed, $fail failed"
[ "$fail" -eq 0 ]
