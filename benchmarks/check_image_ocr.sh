#!/usr/bin/env bash
# Golden & offline verification for --image-backend rapidocr (docparse-ocr/v1).
#
# Tests:
#   1. Unit tests for _rapidocr_dedup (IoA >= 0.8 tile-seam partial dedup without
#      dropping nearby standalone callouts like 'UNIT' or '1').
#   2. Synthetic 1600x1100 architectural/MEP blueprint PNG with horizontal +
#      90-degree vertical callouts: end-to-end `./bin/docparse --image-backend rapidocr`
#      under UV_OFFLINE=1 and GOOGLE_API_KEY="" (zero network, zero AI calls).
#   3. Verifies docparse-ocr/v1 JSON section, compact Markdown coordinate table,
#      vertical label recovery, bounding-box accuracy, --ocr-min-conf, and latency.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/docparse-rapidocr-test.XXXXXX")"
trap 'rm -rf "$WORK_DIR"' EXIT

echo "=== 1. Warm uv cache & run rapidocr dedup/tiling unit tests ==="
uv run --no-project --with rapidocr-onnxruntime --with pillow python - "$REPO_ROOT" "$WORK_DIR" <<'PY'
import importlib.util
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

repo = Path(sys.argv[1])
work = Path(sys.argv[2])

spec = importlib.util.spec_from_file_location("adapter", repo / "assets/pdf_backends/adapter.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# --- Tile grid tests ---
grid_s, tiles_s = mod._rapidocr_tile_boxes(600, 400)
assert grid_s == "1x1" and tiles_s == [], f"small image should be 1x1: {grid_s}"

grid_l, tiles_l = mod._rapidocr_tile_boxes(1600, 1100)
assert grid_l == "3x2" and len(tiles_l) == 6, f"landscape should be 3x2: {grid_l}, {len(tiles_l)}"

grid_p, tiles_p = mod._rapidocr_tile_boxes(1100, 1600)
assert grid_p == "2x3" and len(tiles_p) == 6, f"portrait should be 2x3: {grid_p}, {len(tiles_p)}"

# --- Spatially tight tile-seam dedup tests ---
deduped = mod._rapidocr_dedup([
    # Full phrase from tile A
    {"text": "POWER DISTRIBUTION UNIT", "x": 480, "y": 200, "w": 300, "h": 30, "angle": 0, "conf": 0.96},
    # Clipped partial phrase at tile seam (IoA = 1.0 inside full phrase) -> MUST drop
    {"text": "POWER DISTRIBUT", "x": 482, "y": 201, "w": 180, "h": 28, "angle": 0, "conf": 0.91},
    # Full phrase from full-sheet pass (IoU > 0.85) -> MUST drop
    {"text": "POWER DISTRIBUTION UNIT", "x": 481, "y": 200, "w": 298, "h": 30, "angle": 0, "conf": 0.92},
    # Standalone 'UNIT' sitting near 'CRAH UNIT' (disjoint box, IoA = 0.0) -> MUST KEEP
    {"text": "CRAH UNIT", "x": 100, "y": 500, "w": 160, "h": 28, "angle": 0, "conf": 0.95},
    {"text": "UNIT", "x": 300, "y": 500, "w": 70, "h": 28, "angle": 0, "conf": 0.94},
    {"text": "1", "x": 390, "y": 500, "w": 20, "h": 28, "angle": 0, "conf": 0.93},
])
texts = [d["text"] for d in deduped]
assert "POWER DISTRIBUTION UNIT" in texts, f"missing full phrase: {texts}"
assert "POWER DISTRIBUT" not in texts, f"clipped seam fragment not deduped: {texts}"
assert "CRAH UNIT" in texts, f"missing CRAH UNIT: {texts}"
assert "UNIT" in texts, f"standalone UNIT falsely dropped: {texts}"
assert "1" in texts, f"standalone 1 falsely dropped: {texts}"
assert len(deduped) == 4, f"expected 4 deduped items, got {len(deduped)}: {texts}"
print("PASS: tiling + spatially tight IoA>=0.8 dedup unit tests")

# --- Synthesize 1600x1100 engineering blueprint PNG ---
W, H = 1600, 1100
img = Image.new("RGB", (W, H), "white")
draw = ImageDraw.Draw(img)

# Try to load a crisp TrueType font; fall back to Pillow default sized font.
font_lg = font_md = None
for cand in [
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]:
    if Path(cand).exists():
        font_lg = ImageFont.truetype(cand, 32)
        font_md = ImageFont.truetype(cand, 26)
        break
if font_lg is None:
    font_lg = ImageFont.load_default(size=32)
    font_md = ImageFont.load_default(size=26)

# Border & grid lines
draw.rectangle([30, 30, W - 30, H - 30], outline="black", width=3)
draw.line([533, 30, 533, H - 30], fill="#cccccc", width=1)
draw.line([1066, 30, 1066, H - 30], fill="#cccccc", width=1)
draw.line([30, 550, W - 30, 550], fill="#cccccc", width=1)

# Horizontal callouts (including one spanning the x=533 tile seam!)
draw.text((80, 90), "STRUCTURAL GRID DIMENSIONS", fill="black", font=font_lg)
draw.text((430, 220), "POWER DISTRIBUTION UNIT", fill="black", font=font_md)
draw.text((120, 420), "EL +4200 mm", fill="black", font=font_md)
draw.text((1120, 320), "CRAH UNIT", fill="black", font=font_md)
draw.text((1350, 320), "UNIT", fill="black", font=font_md)
draw.text((700, 820), "CHW-S 150 DN", fill="black", font=font_md)

# 90-degree vertical callout
vtxt = Image.new("RGBA", (360, 60), (255, 255, 255, 0))
vdraw = ImageDraw.Draw(vtxt)
vdraw.text((10, 10), "CENTRELINES", fill="black", font=font_lg)
vrot = vtxt.rotate(90, expand=True)
img.paste(vrot, (950, 140), vrot)

sheet_path = work / "blueprint.png"
img.save(sheet_path)
print(f"Created synthetic blueprint: {sheet_path} ({W}x{H})")
PY

echo "=== 2. Direct adapter.py rapidocr-image under UV_OFFLINE=1 ==="
ADAPTER_JSON="$WORK_DIR/adapter.json"
UV_OFFLINE=1 uv run --no-project --with rapidocr-onnxruntime --with pillow \
  python assets/pdf_backends/adapter.py rapidocr-image "$WORK_DIR/blueprint.png" > "$ADAPTER_JSON"

python3 - "$ADAPTER_JSON" <<'PY'
import json, sys

data = json.loads(open(sys.argv[1]).read())
ocr = data.get("ocr") or {}
assert ocr.get("schema") == "docparse-ocr/v1", f"bad schema: {ocr.get('schema')}"
assert ocr.get("width") == 1600 and ocr.get("height") == 1100, f"bad dims: {ocr}"
assert ocr.get("image_backend") == "rapidocr"
assert ocr.get("tile_grid") == "3x2", f"bad grid: {ocr.get('tile_grid')}"
items = ocr.get("items") or []
joined = " | ".join(it["text"].upper() for it in items)
joined_compact = "".join(joined.split())
for expected in ["STRUCTURAL", "POWERDISTRIBUTIONUNIT", "4200", "CRAHUNIT", "CHW", "CENTRELINES"]:
    assert expected in joined_compact, f"missing '{expected}' in OCR output: {joined}"

# Verify whitespace-variant duplicates were collapsed (only 1 '4200' box)
el = [it for it in items if "4200" in it["text"]]
assert len(el) == 1, f"expected 1 deduplicated 4200 callout, got {len(el)}: {el}"
assert abs(el[0]["x"] - 120) <= 25 and abs(el[0]["y"] - 420) <= 25, f"EL bbox drift: {el}"

# Verify standalone 'UNIT' was NOT dropped next to 'CRAH UNIT'
standalone_unit = [it for it in items if it["text"].strip().upper() == "UNIT"]
assert standalone_unit, f"standalone UNIT was dropped: {items}"

# Verify vertical label detected with angle 90 or 270
vert = [it for it in items if "CENTRELINES" in it["text"].upper()]
assert vert, f"CENTRELINES not found: {items}"
assert vert[0]["angle"] in (90, 270), f"expected vertical angle 90/270, got {vert[0]}"
print(f"PASS: adapter rapidocr-image recovered {len(items)} callouts (incl. vertical CENTRELINES @ {vert[0]['angle']} deg)")
PY

echo "=== 3. End-to-end ./bin/docparse --image-backend rapidocr (UV_OFFLINE=1, GOOGLE_API_KEY='') ==="
OUT_DIR="$WORK_DIR/out"
mkdir -p "$OUT_DIR"
START_TS=$(python3 -c 'import time; print(time.monotonic())')
UV_OFFLINE=1 GOOGLE_API_KEY="" ./bin/docparse "$WORK_DIR/blueprint.png" \
  --image-backend rapidocr --ocr-min-conf 0.45 --output-dir "$OUT_DIR"
END_TS=$(python3 -c 'import time; print(time.monotonic())')

python3 - "$OUT_DIR/blueprint.png.json" "$OUT_DIR/blueprint.png.md" "$START_TS" "$END_TS" <<'PY'
import json, sys

jdoc = json.loads(open(sys.argv[1]).read())
md = open(sys.argv[2]).read()
elapsed = float(sys.argv[4]) - float(sys.argv[3])

assert jdoc.get("aiCallsUsed") == 0, f"expected 0 AI calls, got {jdoc.get('aiCallsUsed')}"
blocks = jdoc["document"]["blocks"]
assert blocks and blocks[0]["type"] == "section", f"expected section block: {blocks[:1]}"
assert blocks[0]["kind"] == "ocr_boxes", f"expected kind=ocr_boxes: {blocks[0]}"
assert blocks[0].get("name") == "docparse-ocr/v1", f"expected name=docparse-ocr/v1: {blocks[0]}"

assert "# blueprint.png (1600x1100 px, rapidocr, 3x2," in md, f"bad md header:\n{md[:300]}"
assert "| Text | x | y | w | h | Angle | Conf | Suggested crop" in md, f"missing table header:\n{md[:400]}"
assert "POWERDISTRIBUTIONUNIT" in "".join(md.upper().split()), f"missing POWER DISTRIBUTION UNIT in md:\n{md}"
assert "CENTRELINES" in md.upper(), f"missing CENTRELINES in md:\n{md}"
assert '{"x":' in md, f"missing suggested crop JSON in md:\n{md}"
assert elapsed < 30.0, f"latency ceiling exceeded: {elapsed:.2f}s"
print(f"PASS: end-to-end docparse --image-backend rapidocr ({elapsed:.2f}s, 0 AI calls, offline)")
PY

echo "=== ALL IMAGE OCR CHECKS PASSED ==="
