#!/usr/bin/env bash
# End-to-end synthetic regression tests for v0.67.0 dogfood polish:
#   TST-TEX-ROOT-01, TST-TEX-MACRO-01, TST-HTML-WC-01, TST-ZIP-01, TST-IMG-LOCAL-01
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

WORK_DIR="tmp_dogfood_test_$$"
OUT_DIR="$WORK_DIR/out"
mkdir -p "$OUT_DIR/local" "$WORK_DIR/tex/sections" "$WORK_DIR/tex/figures"
trap 'rm -rf "$WORK_DIR"' EXIT

echo "=== TST-TEX-ROOT-01 & TST-TEX-MACRO-01 ==="
cat > "$WORK_DIR/tex/main.tex" <<'EOF'
\documentclass{article}
\newcommand{\bench}{PLE\xspace}
\title{\bench{}: Physical-Engineering's Last Exam}
\begin{document}
\maketitle
%\input{sections/old_draft}
\input{sections/s1}
\end{document}
EOF

cat > "$WORK_DIR/tex/sections/old_draft.tex" <<'EOF'
\section{DELETED OLD DRAFT}
SHOULD_NOT_APPEAR_IN_OUTPUT
EOF

cat > "$WORK_DIR/tex/sections/s1.tex" <<'EOF'
\section{Overview of \bench{}}
Across the four domains of \bench{}, we evaluate engineering tasks.
\definecolor{webInk}{HTML}{1F1F1F}
\begin{tikzpicture}
\draw[rounded corners=6pt] (0,0) rectangle (10,5);
\clip (0,0) -- (1,1);
\end{tikzpicture}
\input{figures/f1}
EOF

cat > "$WORK_DIR/tex/figures/f1.tex" <<'EOF'
\begin{figure}
\caption{Corpus share across \bench{} tasks}
\end{figure}
EOF

./bin/docparse "$WORK_DIR/tex/main.tex" --convert "$OUT_DIR/paper.md"
grep -q "PLE: Physical-Engineering's Last Exam" "$OUT_DIR/paper.md"
grep -q "Overview of PLE" "$OUT_DIR/paper.md"
grep -q "domains of PLE," "$OUT_DIR/paper.md"
grep -q "Corpus share across PLE tasks" "$OUT_DIR/paper.md"
! grep -q "SHOULD_NOT_APPEAR_IN_OUTPUT" "$OUT_DIR/paper.md"
! grep -q "rounded corners=6pt" "$OUT_DIR/paper.md"
! grep -q "webInk" "$OUT_DIR/paper.md"
echo "  TST-TEX-ROOT-01 & TST-TEX-MACRO-01 PASS"

echo "=== TST-HTML-WC-01: HTML5 Custom Elements (<c-wiz>, <devsite-content>) & SVG skip ==="
cat > "$WORK_DIR/wc.html" <<'EOF'
<!DOCTYPE html>
<html><body>
<c-wiz><devsite-content>
  <svg><path d="M0 0 L10 10"/>SVG_ICON_NOISE</svg>
  <article>
    <h1>Cloud Engineering Launch</h1>
    <h2>Architecture Overview</h2>
    <p>Deterministic extraction preserves every heading and table.</p>
    <ul><li>Item Alpha</li><li>Item Beta</li></ul>
    <table><thead><tr><th>Metric</th><th>Value</th></tr></thead>
           <tbody><tr><td>Accuracy</td><td>100%</td></tr></tbody></table>
  </article>
</devsite-content></c-wiz>
</body></html>
EOF

./bin/docparse "$WORK_DIR/wc.html" --convert "$OUT_DIR/wc.md"
grep -q "^# Cloud Engineering Launch" "$OUT_DIR/wc.md"
grep -q "^## Architecture Overview" "$OUT_DIR/wc.md"
grep -q "Item Alpha" "$OUT_DIR/wc.md"
grep -q "| Accuracy | 100% |" "$OUT_DIR/wc.md"
! grep -q "SVG_ICON_NOISE" "$OUT_DIR/wc.md"
echo "  TST-HTML-WC-01 PASS"

echo "=== TST-ZIP-01: Generic Archive.zip shallow manifest & --deep ==="
python3 - "$WORK_DIR/Archive.zip" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w") as zf:
    zf.writestr("memo.md", "# Site Memo\n\nAll concrete pours approved.\n")
    zf.writestr("sched.csv", "Task,Days\nExcavation,12\nFooting,8\n")
PY

ailang run --entry main --caps IO,FS \
  --args-json "{\"input\":\"$WORK_DIR/Archive.zip\",\"outDir\":\"$OUT_DIR/local\"}" \
  docparse/services/convert_local.ail
grep -q "memo.md" "$OUT_DIR/local/Archive.zip.md"
grep -q "sched.csv" "$OUT_DIR/local/Archive.zip.md"

./bin/docparse "$WORK_DIR/Archive.zip" --deep --convert "$OUT_DIR/archive_deep.md"
grep -q "All concrete pours approved." "$OUT_DIR/archive_deep.md"
grep -q "Excavation" "$OUT_DIR/archive_deep.md"
echo "  TST-ZIP-01 PASS"

echo "=== TST-IMG-LOCAL-01: Local $0 image OCR (--image-backend local) ==="
python3 - "$WORK_DIR/schematic.png" <<'PY'
import struct, sys, zlib
def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
w, h = 64, 32
ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
raw = b"".join(b"\x00" + b"\xff\xff\xff" * w for _ in range(h))
png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
open(sys.argv[1], "wb").write(png)
PY

GOOGLE_API_KEY="" ./bin/docparse "$WORK_DIR/schematic.png" --image-backend local --convert "$OUT_DIR/schematic.md"
grep -q "64 × 32 px" "$OUT_DIR/schematic.md"
echo "  TST-IMG-LOCAL-01 PASS"

echo "All v0.67.0 dogfood regression tests passed!"
