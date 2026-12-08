#!/usr/bin/env bash
# End-to-end tests for Milestone 4: Bounded CSV schema mode + pure-AILANG .ply & .idf parsers
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

WORK_DIR="tmp_m4_test_$$"
OUT_DIR="$WORK_DIR/out"
mkdir -p "$OUT_DIR"
trap 'rm -rf "$WORK_DIR"' EXIT

echo "=== TST-CSV-01: 8,760-row synthetic hourly weather CSV with --max-table-rows 40 ==="
python3 - "$WORK_DIR/weather_8760.csv" <<'PY'
import sys
with open(sys.argv[1], "w", encoding="utf-8") as f:
    f.write("hour,temp_c,rh_pct,wind_ms,solar_wm2,precip_flag\n")
    for h in range(1, 8761):
        temp = round(10.0 + (h % 24) * 0.5, 1)
        rh = 40 + (h % 50)
        wind = round(1.5 + (h % 10) * 0.3, 1)
        solar = (h % 24) * 30
        flag = "true" if h % 12 == 0 else "false"
        f.write(f"{h},{temp},{rh},{wind},{solar},{flag}\n")
PY

./bin/docparse "$WORK_DIR/weather_8760.csv" --max-table-rows 40 --convert "$OUT_DIR/weather.md"
SIZE=$(wc -c < "$OUT_DIR/weather.md")
echo "  weather.md size: ${SIZE} bytes"
test "$SIZE" -lt 15360
grep -q "8760 data rows" "$OUT_DIR/weather.md"
grep -q "temp_c" "$OUT_DIR/weather.md"
grep -q "8760 / 8760" "$OUT_DIR/weather.md"
grep -q "boolean" "$OUT_DIR/weather.md"
echo "  TST-CSV-01 PASS"

echo "=== TST-PLY-01: Synthetic .ply header via CLI and convert_local ({IO, FS}) ==="
cat > "$WORK_DIR/scan.ply" <<'EOF'
ply
format binary_little_endian 1.0
comment Synthetic LiDAR scan header
element vertex 250000
property float x
property float y
property float z
property uchar intensity
element face 0
property list uchar int vertex_indices
end_header
FAKE_PAYLOAD_BYTES_NOT_PARSED
EOF

./bin/docparse "$WORK_DIR/scan.ply" --convert "$OUT_DIR/scan_cli.md"
grep -q "binary_little_endian 1.0" "$OUT_DIR/scan_cli.md"
grep -q "250000" "$OUT_DIR/scan_cli.md"
grep -q "Synthetic LiDAR scan header" "$OUT_DIR/scan_cli.md"

ailang run --entry main --caps IO,FS \
  --args-json "{\"input\":\"$WORK_DIR/scan.ply\",\"outDir\":\"$OUT_DIR/local\"}" \
  docparse/services/convert_local.ail
test -f "$OUT_DIR/local/scan.ply.md"
grep -q "250000" "$OUT_DIR/local/scan.ply.md"
echo "  TST-PLY-01 PASS"

echo "=== TST-IDF-01: Synthetic EnergyPlus .idf via CLI and convert_local ({IO, FS}) ==="
cat > "$WORK_DIR/plant.idf" <<'EOF'
!- Synthetic EnergyPlus Chiller Plant Model
Version, 24.1;
Building,
  Central Cooling Plant,  !- Name
  0.0,                    !- North Axis
  City,                   !- Terrain
  0.04,                   !- Loads Convergence Tolerance
  0.4;                    !- Temperature Convergence Tolerance
Timestep, 4;
RunPeriod, AnnualRun, 1, 1, , 12, 31;
Zone, Chiller_Room, 0, 0, 0, 0, 1, 1;
Zone, Admin_Office, 0, 0, 0, 0, 1, 1;
Chiller:Electric:EIR, Chiller_Main_01, 1200000, 5.8;
CoolingTower:VariableSpeed, CT_01, 1500000;
EOF

./bin/docparse "$WORK_DIR/plant.idf" --convert "$OUT_DIR/plant_cli.md"
grep -q "Central Cooling Plant" "$OUT_DIR/plant_cli.md"
grep -q "24.1" "$OUT_DIR/plant_cli.md"
grep -q "Chiller:Electric:EIR" "$OUT_DIR/plant_cli.md"
grep -q "CoolingTower:VariableSpeed" "$OUT_DIR/plant_cli.md"

ailang run --entry main --caps IO,FS \
  --args-json "{\"input\":\"$WORK_DIR/plant.idf\",\"outDir\":\"$OUT_DIR/local\"}" \
  docparse/services/convert_local.ail
test -f "$OUT_DIR/local/plant.idf.md"
grep -q "Central Cooling Plant" "$OUT_DIR/local/plant.idf.md"
echo "  TST-IDF-01 PASS"

echo "All M4 CSV/PLY/IDF tests passed!"
