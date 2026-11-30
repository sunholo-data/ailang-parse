#!/usr/bin/env bash
set -uo pipefail

# Generate golden expected outputs for the Office structural benchmark.
# Uses AILANG batch mode: compile once, run all inputs (~5-15x faster than sequential).

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
GOLDEN_DIR="$SCRIPT_DIR/office/golden"
TEST_DIR="$REPO_DIR/data/test_files"
OUTPUT_DIR="$REPO_DIR/docparse/data"

TIMEOUT=${TIMEOUT:-300}  # Timeout for entire batch run in seconds

mkdir -p "$GOLDEN_DIR"

cd "$REPO_DIR"

# Usage: bash benchmarks/generate_golden.sh              # every suite file
#        bash benchmarks/generate_golden.sh FILE [FILE]  # just these (a path,
#            or a name under data/test_files/ or data/test_files/challenge/)
# Regenerating one golden should not rewrite the other hundred.

# Collect all test files (stress tests live in data/test_files/stress/ and are excluded by path)
FILES=()
if [ "$#" -gt 0 ]; then
  for arg in "$@"; do
    if [ -f "$arg" ]; then FILES+=("$(cd "$(dirname "$arg")" && pwd)/$(basename "$arg")")
    elif [ -f "$TEST_DIR/$arg" ]; then FILES+=("$TEST_DIR/$arg")
    elif [ -f "$TEST_DIR/challenge/$arg" ]; then FILES+=("$TEST_DIR/challenge/$arg")
    else echo "No such test file: $arg" >&2; exit 2
    fi
  done
else
# The challenge/ office files are scored by the suite but were missing from
# this list, so their goldens could not be refreshed here at all — they had to
# be hand-edited or left stale. Globbed on the same extensions as the top level.
for f in "$TEST_DIR"/*.docx "$TEST_DIR"/*.pptx "$TEST_DIR"/*.xlsx \
         "$TEST_DIR"/*.odt "$TEST_DIR"/*.odp "$TEST_DIR"/*.ods \
         "$TEST_DIR"/*.epub "$TEST_DIR"/*.html "$TEST_DIR"/*.csv "$TEST_DIR"/*.tsv "$TEST_DIR"/*.md \
         "$TEST_DIR"/challenge/*.docx "$TEST_DIR"/challenge/*.pptx "$TEST_DIR"/challenge/*.xlsx \
         "$TEST_DIR"/challenge/*.html \
         "$TEST_DIR"/challenge/*.eml "$TEST_DIR"/challenge/*.mbox; do
  [ -f "$f" ] || continue
  FILES+=("$f")
done
fi

TOTAL=${#FILES[@]}
echo "=== Generating golden outputs for $TOTAL files (batch mode) ==="
echo ""

# Create a timestamp marker so we can detect which outputs were freshly written
MARKER=$(mktemp)
sleep 1  # ensure marker is older than any output about to be written

# Run batch mode with portable timeout (background + watchdog)
START=$(date +%s)

DOCPARSE_OUTPUT_DIR="$OUTPUT_DIR" ailang run --entry main --caps IO,FS,Env,AI,Clock,Net,Process \
    --max-recursion-depth 50000 --batch \
    docparse/main.ail "${FILES[@]}" > /dev/null 2>&1 &
BATCH_PID=$!

# Watchdog: kill batch if it exceeds timeout
(sleep "$TIMEOUT" && kill "$BATCH_PID" 2>/dev/null) &
WATCHDOG_PID=$!

# Wait for batch to finish (ignore non-zero exit from partial failures)
wait "$BATCH_PID" 2>/dev/null
BATCH_RC=$?

# Clean up watchdog
kill "$WATCHDOG_PID" 2>/dev/null || true
wait "$WATCHDOG_PID" 2>/dev/null || true

END=$(date +%s)
ELAPSED=$((END - START))

if [ "$BATCH_RC" -ne 0 ]; then
  echo "  (batch exited with code $BATCH_RC — some files may have failed)"
  echo ""
fi

# Copy outputs and track results
PASS=0
FAIL=0
FAIL_LIST=()

for f in "${FILES[@]}"; do
  fname="$(basename "$f")"
  output_json="$OUTPUT_DIR/${fname}.json"

  if [ -f "$output_json" ] && [ "$output_json" -nt "$MARKER" ]; then
    # Not a plain copy: extracted images carry a temp-file path in `src`
    # (and dataLength = that path's length), which is machine- and
    # run-specific. write_golden.py replaces it with a placeholder the suite
    # compares against, and keeps an existing golden's document.filename so
    # regenerating does not churn it (the suite ignores filename).
    python3 "$SCRIPT_DIR/metrics/write_golden.py" "$output_json" "$GOLDEN_DIR/${fname}.json"
    echo "  $fname ... OK"
    PASS=$((PASS + 1))
  else
    echo "  $fname ... FAIL"
    FAIL=$((FAIL + 1))
    FAIL_LIST+=("$fname")
  fi
done

rm -f "$MARKER"

echo ""
echo "Generated $PASS golden outputs ($FAIL failures) in ${ELAPSED}s (batch mode)"
echo "Output: $GOLDEN_DIR/"

if [ ${#FAIL_LIST[@]} -gt 0 ]; then
  echo ""
  echo "Failed files:"
  for f in "${FAIL_LIST[@]}"; do
    echo "  - $f"
  done
fi
