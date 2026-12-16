#!/usr/bin/env bash
# External conformance for the CAD and BIM writers (design D6, v0.71.0
# phase 1: DXF, phase 2: IFC4).
#
# For every spec under data/test_files/cad/*.cad.json:
#   1. `docparse SPEC --convert OUT.dxf` succeeds (it validates, writes and
#      reads the file back with the DXF parser itself);
#   2. a second conversion gives identical bytes (byte-reproducible);
#   3. ezdxf loads it with no warnings, audit() reports zero errors AND zero
#      fixes, and the layers, units and entities match the spec
#      (benchmarks/check_dxf_ezdxf.py);
#   4. the parser's --dxf-entities table matches ezdxf's reading of it, and
#      of the fixtures data/test_files/cad/*.dxf
#      (benchmarks/check_dxf_entities_ezdxf.py).
# For every spec under data/test_files/cad/refusals/: the conversion exits
# non-zero, names the spec path of the problem, and writes no file.
#
# For every spec under data/test_files/bim/*.bim.json the same, with
# ifcopenshell instead of ezdxf: open, validate (schema and EXPRESS rules),
# tessellate every building body and compare it, the spatial tree, GlobalIds
# and property sets with the spec (benchmarks/check_ifc_ifcopenshell.py).
# Each refusal under data/test_files/bim/refusals/ must name the exact spec
# path listed in bim_refusal_path below. Each written IFC, and each
# hand-written parser fixture under data/test_files/ifc/, is also parsed by
# docparse: it must give no warnings, and its placement and body-extent table
# must agree with ifcopenshell (check_ifc_ifcopenshell.py --compare-parse).
#
# ezdxf and ifcopenshell are test-time dependencies only, run in ephemeral uv
# environments (ifcopenshell pinned: its validator and geometry kernel change
# between releases; pytest is what its EXPRESS rule executor imports):
#   uv run --no-project --with ezdxf python -I benchmarks/check_dxf_ezdxf.py
#   uv run --no-project --with ifcopenshell==0.9.0.post1 --with pytest \
#     python -I benchmarks/check_ifc_ifcopenshell.py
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

# The parser's per-entity table (--dxf-entities) against ezdxf's own reading
# of the same files: every generated drawing, plus the ezdxf-made fixtures
# under data/test_files/cad/*.dxf (bulges, arcs, MTEXT, INSERT, TEXT codes;
# benchmarks/make_dxf_geometry_fixture.py writes geometry_sample.dxf).
echo "DXF: --dxf-entities agrees with ezdxf"
dxfs=()
for ((i = 1; i < ${#pairs[@]}; i += 2)); do dxfs+=("${pairs[$i]}"); done
for f in "$ROOT"/data/test_files/cad/*.dxf; do [ -f "$f" ] && dxfs+=("$f"); done
if [ ${#dxfs[@]} -gt 0 ]; then
  mkdir -p "$OUT/entities"
  if log=$("$ROOT/bin/docparse" "${dxfs[@]}" --dxf-entities --output-dir "$OUT/entities" 2>&1); then
    eargs=()
    for f in "${dxfs[@]}"; do eargs+=("$f" "$OUT/entities/$(basename "$f").json"); done
    if (cd "$ROOT" && uv run --quiet --no-project --with ezdxf python -I benchmarks/check_dxf_entities_ezdxf.py "${eargs[@]}"); then
      pass=$((pass + ${#dxfs[@]}))
    else
      fail=$((fail + 1))
    fi
  else
    bad "--dxf-entities parse failed" "$log"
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

echo "IFC: generate, reproduce"
pairs=()
for spec in "$ROOT"/data/test_files/bim/*.bim.json; do
  name="$(basename "$spec" .bim.json)"
  a="$OUT/$name.ifc"
  b="$OUT/$name.again.ifc"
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

echo "IFC: the parser reads each written file (and data/test_files/ifc/*.ifc) with no warnings"
parsed=()
ifcs=()
for ((i = 0; i < ${#pairs[@]}; i += 2)); do ifcs+=("${pairs[i + 1]}"); done
for ifc in "$ROOT"/data/test_files/ifc/*.ifc; do ifcs+=("$ifc"); done
for ifc in "${ifcs[@]}"; do
  name="$(basename "$ifc" .ifc)"
  if log=$("$ROOT/bin/docparse" "$ifc" --output-dir "$OUT/parsed-$name" 2>&1) && [ -f "$OUT/parsed-$name/$name.ifc.json" ]; then
    warnings=$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["warnings"]))' "$OUT/parsed-$name/$name.ifc.json")
    if [ "$warnings" = "0" ]; then
      ok "$name: parsed, 0 warnings"
      parsed+=("$ifc" "$OUT/parsed-$name/$name.ifc.json")
    else
      bad "$name: the parser warns ($warnings)" "$(python3 -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["warnings"]))' "$OUT/parsed-$name/$name.ifc.json")"
    fi
  else
    bad "$name: the parser failed" "$log"
  fi
done

echo "IFC: faulty parser fixture fires all 8 structural and consistency checks"
faulty_ifc="$ROOT/data/test_files/ifc/faulty/all_eight_checks.ifc"
if [ -f "$faulty_ifc" ]; then
  if log=$("$ROOT/bin/docparse" "$faulty_ifc" --output-dir "$OUT/parsed-faulty" 2>&1) && [ -f "$OUT/parsed-faulty/all_eight_checks.ifc.json" ]; then
    if python3 - "$OUT/parsed-faulty/all_eight_checks.ifc.json" <<'PY'
import json, sys
warnings = json.load(open(sys.argv[1]))["warnings"]
want = [
    "IFC check failed: GlobalIds are unique:",
    "IFC check failed: GlobalIds are 22 characters of IFC base64, the first 0-3:",
    "IFC check failed: Products have an ObjectPlacement (spatial elements, and anything with a Representation):",
    "IFC check failed: ObjectPlacement is an IfcObjectPlacement:",
    "IFC check failed: Representation is an IfcProductDefinitionShape:",
    "IFC check failed: Spatial elements are reached from the project through IfcRelAggregates:",
    "IFC consistency: No spatial element lacks property sets that others of its class have:",
    "IFC consistency: A property (set and name) has one value type:",
]
missing = [w for w in want if not any(x.startswith(w) for x in warnings)]
if missing:
    print("missing warnings:\n  " + "\n  ".join(missing), file=sys.stderr)
    print("got warnings:\n  " + "\n  ".join(warnings), file=sys.stderr)
    sys.exit(1)
PY
    then
      ok "all_eight_checks: all 8 structural and consistency warnings fired"
    else
      bad "all_eight_checks: expected warnings missing"
    fi
  else
    bad "all_eight_checks: parser failed" "$log"
  fi
fi

echo "IFC: ifcopenshell open + validate + tessellate"
if [ ${#pairs[@]} -gt 0 ]; then
  if (cd "$ROOT" && uv run --quiet --no-project --with ifcopenshell==0.9.0.post1 --with pytest \
        python -I benchmarks/check_ifc_ifcopenshell.py "${pairs[@]}"); then
    pass=$((pass + ${#pairs[@]} / 2))
  else
    fail=$((fail + 1))
  fi
fi

echo "IFC: the parser's placements and body boxes against ifcopenshell"
if [ ${#parsed[@]} -gt 0 ]; then
  if (cd "$ROOT" && uv run --quiet --no-project --with ifcopenshell==0.9.0.post1 --with pytest \
        python -I benchmarks/check_ifc_ifcopenshell.py --compare-parse "${parsed[@]}"); then
    pass=$((pass + ${#parsed[@]} / 2))
  else
    fail=$((fail + 1))
  fi
fi

# The spec path each BIM refusal must name.
bim_refusal_path() {
  case "$1" in
    derive_no_floor)             echo 'buildings[0].psets.Areas.GrossFloorArea.derive' ;;
    derive_on_site)              echo 'site.psets.Areas.SiteArea.derive' ;;
    derive_type_mismatch)        echo 'buildings[0].psets.Areas.Height.type' ;;
    derive_unknown)              echo 'buildings[0].psets.Areas.Volume.derive' ;;
    derive_with_value)           echo 'buildings[0].psets.Areas.GrossFloorArea' ;;
    duplicate_building_name)     echo 'buildings[1].name' ;;
    duplicate_key)               echo 'buildings[0].z' ;;
    duplicate_storey_name)       echo 'buildings[0].storeys[1].name' ;;
    footprint_closing_vertex)    echo 'buildings[0].footprint[4]' ;;
    footprint_collinear)         echo 'buildings[0].footprint' ;;
    footprint_repeated_vertex)   echo 'buildings[0].footprint[2]' ;;
    footprint_self_intersecting) echo 'buildings[0].footprint' ;;
    footprint_two_points)        echo 'buildings[0].footprint' ;;
    misspelt_key)                echo 'buildings[0].storys' ;;
    pset_value_type_mismatch)    echo 'buildings[0].psets.Identity.Phase.value' ;;
    storey_above_building)       echo 'buildings[0].storeys[1].elevation' ;;
    storey_same_elevation)       echo 'buildings[0].storeys[1].elevation' ;;
    unknown_format)              echo 'format' ;;
    unknown_pset_type)           echo 'site.psets.Identity.Code.type' ;;
    unknown_unit)                echo 'units' ;;
    zero_height)                 echo 'buildings[1].z' ;;
    *)                           echo '' ;;
  esac
}

echo "IFC: refusals write nothing"
for spec in "$ROOT"/data/test_files/bim/refusals/*.bim.json; do
  name="$(basename "$spec" .bim.json)"
  target="$OUT/refused-$name.ifc"
  want="$(bim_refusal_path "$name")"
  log=$("$ROOT/bin/docparse" "$spec" --convert "$target" 2>&1)
  code=$?
  msg=$(printf '%s\n' "$log" | grep '^Error generating IFC: ' | head -1)
  if [ -n "$want" ] && [ $code -ne 0 ] && [ ! -e "$target" ] && [ "${msg#Error generating IFC: "$want": }" != "$msg" ]; then
    ok "$name: ${msg#Error generating IFC: }"
  else
    bad "$name: exit $code, file written: $([ -e "$target" ] && echo yes || echo no), want path '${want:-(none listed)}'" "$log"
  fi
done

echo ""
echo "check_cad_bim_writers: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
