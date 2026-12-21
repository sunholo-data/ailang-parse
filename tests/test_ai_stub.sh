#!/usr/bin/env bash
# Deterministic $0 offline AI stub test using AILANG v1.3.0 --ai-stub-fixtures.
#
# Exercises all migrated non-throwing std/ai Result APIs offline:
#   - layout_ai.describeImages        (std/ai.callMediaResult with Image part)
#   - layout_ai.inferTableStructure   (std/ai.callJsonResult)
#   - layout_ai.inferReadingOrder     (std/ai.callJsonSimpleResult)
#   - layout_ai.cleanExtractedText    (std/ai.callResult)
#   - direct_ai_parser.parseImage     (std/ai.callMediaResult with Image part)
#   - direct_ai_parser.parseDocumentImage (std/ai.callMediaResult + fence strip)
#   - ai_generator.aiGenerateBlocks   (std/ai.callJsonSimpleResult)
#
# Verifies both:
#   1. Fixture HIT replay (deterministic responses decoded into Block ADTs).
#   2. Fixture MISS fail-soft handling (typed Err(AIError), zero crashes).
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

FIXTURES="$REPO_ROOT/tests/fixtures/ai_stub_fixtures.json"
WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

PNG_B64="iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
PNG_FILE="$WORK_DIR/pixel.png"
python3 - "$PNG_B64" "$PNG_FILE" <<'EOF'
import base64, sys
with open(sys.argv[2], "wb") as f:
    f.write(base64.b64decode(sys.argv[1]))
EOF

EMPTY_FIX="$WORK_DIR/empty_fixtures.json"
printf '{"version": 1, "fixtures": []}\n' > "$EMPTY_FIX"

HARNESS="$WORK_DIR/ai_stub_harness.ail"
cat > "$HARNESS" <<'EOF'
module ai_stub_harness

import docparse/services/layout_ai (describeImages, inferTableStructure, inferReadingOrder, cleanExtractedText)
import docparse/services/direct_ai_parser (parseImage, parseDocumentImage)
import docparse/services/ai_generator (aiGenerateBlocks)
import docparse/types/document (Block, TextBlock, HeadingBlock, TableBlock, ImageBlock, mkText, mkImage, mkTable, simpleCell, blockText, cellText)
import std/env (getArgs)
import std/io (println)
import std/list (length as listLength, nth)
import std/option (Some, None)

func firstText(blocks: [Block]) -> string =
  match blocks {
    [] => "",
    b :: _ => blockText(b)
  }

func firstStyle(blocks: [Block]) -> string =
  match blocks {
    [] => "",
    TextBlock(t) :: _ => t.style,
    HeadingBlock(_) :: _ => "heading",
    ImageBlock(_) :: _ => "image",
    TableBlock(_) :: _ => "table",
    _ => "other"
  }

func firstImageDesc(blocks: [Block]) -> string =
  match blocks {
    ImageBlock(img) :: _ => img.description,
    _ => ""
  }

func firstHeader(b: Block) -> string =
  match b {
    TableBlock(t) => match t.headers {
      h :: _ => cellText(h),
      [] => ""
    },
    _ => ""
  }

export func main() -> () ! {AI, FS, IO, Env} {
  let args = getArgs();
  let imgPath = match nth(args, 0) {
    Some(p) => p,
    None => ""
  };
  let pngB64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==";

  let descRes = describeImages(".", [mkImage("data:image/png;base64,${pngB64}", "", "image/png")]);
  println("DESC calls=${show(descRes.aiCalls)} warnings=${show(listLength(descRes.warnings))} text=${firstImageDesc(descRes.blocks)}");
  match descRes.warnings {
    w :: _ => println("DESC_WARN ${w}"),
    [] => ()
  };

  let tbl = mkTable([[simpleCell("1")]], [simpleCell("orig")]);
  let tblRes = inferTableStructure(tbl);
  println("TABLE header=${firstHeader(tblRes)}");

  let ordRes = inferReadingOrder([mkText("first", "Normal", 0), mkText("second", "Normal", 0)]);
  println("ORDER first=${firstText(ordRes)} len=${show(listLength(ordRes))}");

  let clnRes = cleanExtractedText([mkText("raw broken text", "Normal", 0)]);
  println("CLEAN len=${show(listLength(clnRes))} text=${firstText(clnRes)}");

  let imgRes = parseImage(imgPath, "image/png");
  println("PARSE_IMG len=${show(listLength(imgRes))} desc=${firstImageDesc(imgRes)}");

  let docImgRes = parseDocumentImage(imgPath, "image/png");
  println("PARSE_DOC_IMG len=${show(listLength(docImgRes))} style=${firstStyle(docImgRes)} text=${firstText(docImgRes)}");

  let genRes = aiGenerateBlocks("Q1 summary", "md");
  println("GEN len=${show(listLength(genRes))} style=${firstStyle(genRes)} text=${firstText(genRes)}")
}
EOF

assert_contains() {
  local haystack="$1"
  local needle="$2"
  local label="$3"
  if ! grep -Fq -- "$needle" <<< "$haystack"; then
    echo "FAIL [$label]: expected output to contain: $needle" >&2
    echo "--- actual output ---" >&2
    echo "$haystack" >&2
    exit 1
  fi
  echo "PASS $label"
}

echo "=== 1. Fixture HIT replay (\$0 offline) ==="
HIT_OUT="$(ailang run --package-dir "$REPO_ROOT" --relax-modules --caps AI,FS,IO,Env --ai-stub --ai-stub-fixtures "$FIXTURES" "$HARNESS" "$PNG_FILE")"
assert_contains "$HIT_OUT" "DESC calls=1 warnings=0 text=A single opaque red pixel PNG used as an offline vision fixture." "layout_ai.describeImages HIT"
assert_contains "$HIT_OUT" "TABLE header=Metric" "layout_ai.inferTableStructure HIT"
assert_contains "$HIT_OUT" "ORDER first=second len=2" "layout_ai.inferReadingOrder HIT"
assert_contains "$HIT_OUT" "CLEAN len=1 text=Clean normalized text." "layout_ai.cleanExtractedText HIT"
assert_contains "$HIT_OUT" "PARSE_IMG len=1 desc=Solid 1x1 red pixel image." "direct_ai_parser.parseImage HIT"
assert_contains "$HIT_OUT" "PARSE_DOC_IMG len=2 style=heading text=Scanned Title" "direct_ai_parser.parseDocumentImage HIT (fence stripped)"
assert_contains "$HIT_OUT" "GEN len=2 style=heading text=Q1 Summary" "ai_generator.aiGenerateBlocks HIT"

echo "=== 2. Fixture MISS fail-soft handling (non-throwing AIError) ==="
MISS_OUT="$(ailang run --package-dir "$REPO_ROOT" --relax-modules --caps AI,FS,IO,Env --ai-stub --ai-stub-fixtures "$EMPTY_FIX" "$HARNESS" "$PNG_FILE")"
assert_contains "$MISS_OUT" "DESC calls=0 warnings=1 text=" "layout_ai.describeImages MISS fail-soft"
assert_contains "$MISS_OUT" "DESC_WARN describe: AI could not describe embedded image" "layout_ai.describeImages MISS warning"
assert_contains "$MISS_OUT" "TABLE header=orig" "layout_ai.inferTableStructure MISS preserves table"
assert_contains "$MISS_OUT" "ORDER first=first len=2" "layout_ai.inferReadingOrder MISS preserves order"
assert_contains "$MISS_OUT" "CLEAN len=1 text=raw broken text" "layout_ai.cleanExtractedText MISS preserves text"
assert_contains "$MISS_OUT" "PARSE_IMG len=1 desc=AI image description failed:" "direct_ai_parser.parseImage MISS fail-soft"
assert_contains "$MISS_OUT" "PARSE_DOC_IMG len=1 style=error text=AI image extraction failed:" "direct_ai_parser.parseDocumentImage MISS fail-soft"
assert_contains "$MISS_OUT" "GEN len=1 style=error text=AI generation failed:" "ai_generator.aiGenerateBlocks MISS fail-soft"

echo "All offline AI stub tests passed."
