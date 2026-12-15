#!/usr/bin/env bash
# External conformance for the CAD writer (design D6, v0.71.0 phase 1: DXF).
#
# For every spec under data/test_files/cad/*.cad.json:
#   1. `docparse SPEC --convert OUT.dxf` succeeds (it validates, writes and
#      reads the file back with the DXF parser itself);
#   2. a second conversion gives identical bytes (byte-reproducible);
#   3. ezdxf loads it with no warnings, audit() reports zero errors AND zero
#      fixes, and the layers, units and entities match the spec
#      (benchmarks/check_dxf_ezdxf.py).
# For every spec under data/test_files/cad/refusals/: the conversion exits
# non-zero, names the spec path of the problem, and writes no file.
#
# ezdxf is a test-time dependency only, run in an ephemeral uv environment:
#   uv run --no-project --with ezdxf python -I benchmarks/check_dxf_ezdxf.py
#
# Usage (repo root): bash benchmarks/check_cad_bim_writers.sh
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$(mktemp -d "${TMPDIR:-/tmp}/cad-writers.XXXXXX")"
trap 'rm -rf "$OUT"' EXIT INT TERM

pass=0
fail=0
ok()  { echo "  ok   $1"; pass=$((pass + 1)); }
bad() { echo "  FAIL $1"; [ -n "${2:-}" ] && printf '%s\n' "$2" | tail -4 | sed 's/^/       /'; fail=$((fail + 1)); }

echo "DXF: generate, reproduce"
pairs=()
for spec in "$ROOT"/data/test_files/cad/*.cad.json; do
  name="$(basename "$spec" .cad.json)"
  a="$OUT/$name.dxf"
  b="$OUT/$name.again.dxf"
  if log=$("$ROOT/bin/docparse" "$spec" --convert "$a" 2>&1) && [ -f "$a" ]; then
    ok "$name: generated and read back"
    pairs+=("$spec" "$a")
  else
    bad "$name: conversion failed" "$log"
    continue
  fi
  if "$ROOT/bin/docparse" "$spec" --convert "$b" > /dev/null 2>&1 && cmp -s "$a" "$b"; then
    ok "$name: byte-reproducible ($(wc -c < "$a" | tr -d ' ') bytes)"
  else
    bad "$name: second conversion differs"
  fi
done

echo "DXF: ezdxf load + audit"
if [ ${#pairs[@]} -gt 0 ]; then
  if (cd "$ROOT" && uv run --quiet --no-project --with ezdxf python -I benchmarks/check_dxf_ezdxf.py "${pairs[@]}"); then
    pass=$((pass + ${#pairs[@]} / 2))
  else
    fail=$((fail + 1))
  fi
fi

echo "DXF: refusals write nothing"
for spec in "$ROOT"/data/test_files/cad/refusals/*.cad.json; do
  name="$(basename "$spec" .cad.json)"
  target="$OUT/refused-$name.dxf"
  log=$("$ROOT/bin/docparse" "$spec" --convert "$target" 2>&1)
  code=$?
  msg=$(printf '%s\n' "$log" | grep '^Error generating DXF: ' | head -1)
  if [ $code -ne 0 ] && [ ! -e "$target" ] && printf '%s' "$msg" | grep -qE '^Error generating DXF: [a-z]+(\[[0-9]+\])?(\.[a-z]+(\[[0-9]+\])?)*: '; then
    ok "$name: ${msg#Error generating DXF: }"
  else
    bad "$name: exit $code, file written: $([ -e "$target" ] && echo yes || echo no)" "$log"
  fi
done

echo ""
echo "check_cad_bim_writers: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
