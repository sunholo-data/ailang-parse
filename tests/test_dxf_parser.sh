#!/usr/bin/env bash
# End-to-end tests for Milestone 1: Pure-AILANG ASCII .dxf parser (TST-CAD-01..07)
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

WORK_DIR="tmp_dxf_test_$$"
OUT_DIR="$WORK_DIR/out"
trap 'rm -rf "$WORK_DIR"' EXIT

python3 benchmarks/generate_dxf_fixtures.py "$WORK_DIR"

echo "=== TST-CAD-01: Mechanical plan via bin/docparse & convert_local ==="
./bin/docparse "$WORK_DIR/mechanical_plan.dxf" --convert "$OUT_DIR/cli_mech.md"
MD="$OUT_DIR/cli_mech.md"
grep -q "millimeters" "$MD"
grep -q "AutoCAD 2013 (AC1027)" "$MD"
grep -q "SHEET=M-401" "$MD"
grep -q "REV=RevC" "$MD"
grep -q "STATUS=ISSUED FOR DESIGN" "$MD"
grep -q "COOLING-TOWER-PAD" "$MD"
grep -q "Ø250" "$MD"
grep -q "45°" "$MD"
grep -q "±2mm" "$MD"
grep -q "1/2 IN/FT" "$MD"
grep -q "12.5 TYP." "$MD"
grep -q "Frozen" "$MD"
grep -q "Off" "$MD"
grep -q "Locked" "$MD"

# Confined offline conversion ({IO, FS} only)
ailang run --entry main --caps IO,FS \
  --args-json "{\"input\":\"$WORK_DIR/mechanical_plan.dxf\",\"outDir\":\"$OUT_DIR/local\"}" \
  docparse/services/convert_local.ail
test -f "$OUT_DIR/local/mechanical_plan.dxf.md"
grep -q "12.5 TYP." "$OUT_DIR/local/mechanical_plan.dxf.md"
echo "  TST-CAD-01 PASS"

echo "=== TST-CAD-02: Superseded drawing static BLOCKS text + ATTRIB ==="
ailang run --entry main --caps IO,FS \
  --args-json "{\"input\":\"$WORK_DIR/superseded_sheet.dxf\",\"outDir\":\"$OUT_DIR/local\"}" \
  docparse/services/convert_local.ail
grep -q "REV=RevB" "$OUT_DIR/local/superseded_sheet.dxf.md"
grep -q "WATERMARK=SUPERSEDED" "$OUT_DIR/local/superseded_sheet.dxf.md"
echo "  TST-CAD-02 PASS"

echo "=== TST-CAD-03: Extensionless ASCII DXF content sniffing ==="
ailang run --entry main --caps IO,FS \
  --args-json "{\"input\":\"$WORK_DIR/extensionless_dxf\",\"outDir\":\"$OUT_DIR/local\"}" \
  docparse/services/convert_local.ail
test -f "$OUT_DIR/local/extensionless_dxf.md"
grep -q "SHEET=M-401" "$OUT_DIR/local/extensionless_dxf.md"
echo "  TST-CAD-03 PASS"

echo "=== TST-CAD-07: Binary DXF and DWG refused, 0 files written ==="
if ./bin/docparse "$WORK_DIR/binary_drawing.dxf" --convert "$OUT_DIR/should_not_exist_bin.md" 2>/dev/null; then
  echo "FAIL: binary DXF should have exited non-zero" >&2
  exit 1
fi
test ! -f "$OUT_DIR/should_not_exist_bin.md"

if ./bin/docparse "$WORK_DIR/proprietary.dwg" --convert "$OUT_DIR/should_not_exist_dwg.md" 2>/dev/null; then
  echo "FAIL: DWG should have exited non-zero" >&2
  exit 1
fi
test ! -f "$OUT_DIR/should_not_exist_dwg.md"

if ailang run --entry main --caps IO,FS \
  --args-json "{\"input\":\"$WORK_DIR/binary_drawing.dxf\",\"outDir\":\"$OUT_DIR/local\"}" \
  docparse/services/convert_local.ail 2>/dev/null; then
  echo "FAIL: convert_local should have refused binary DXF" >&2
  exit 1
fi
test ! -f "$OUT_DIR/local/binary_drawing.dxf.md"
echo "  TST-CAD-07 PASS"

echo "All DXF parser tests passed!"
