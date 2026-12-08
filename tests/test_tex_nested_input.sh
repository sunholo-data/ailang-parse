#!/usr/bin/env bash
# Regression test for nested LaTeX \input resolving relative to main.tex's rootDir
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

WORK_DIR="tmp_tex_nested_$$"
mkdir -p "$WORK_DIR/sections" "$WORK_DIR/figures"
trap 'rm -rf "$WORK_DIR"' EXIT

cat > "$WORK_DIR/main.tex" <<'EOF'
\documentclass{article}
\title{Nested Input Paper}
\begin{document}
\maketitle
\input{sections/04.data_analysis}
\end{document}
EOF

cat > "$WORK_DIR/sections/04.data_analysis.tex" <<'EOF'
\section{Data Analysis}
Summary of dataset corpora below.
\input{figures/fig_corpora}
EOF

cat > "$WORK_DIR/figures/fig_corpora.tex" <<'EOF'
\begin{table}
\caption{Corpora Breakdown}
Corpus A has 42,000 documents.
\end{table}
EOF

./bin/docparse "$WORK_DIR/main.tex" --convert "$WORK_DIR/out.md"
grep -q "Data Analysis" "$WORK_DIR/out.md"
grep -q "42,000 documents" "$WORK_DIR/out.md"
! grep -q "input not found" "$WORK_DIR/out.md"
echo "PASS: nested 2nd-level \\input resolved relative to main.tex rootDir!"
