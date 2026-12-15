# Design Doc: DXF and IFC4 writers from a structured spec (v0.71.0)

**Status**: Planned
**Date**: 2026-12-15
**Author**: Mark + Claude
**Target**: v0.71.0 (`[release] kind = "minor"`: two new `--convert` targets, nothing removed)
**Priority**: P1 for ple-harness
**Estimated**: DXF 1–2 days, IFC 3–4 days, including tests and read-back checks
**Dependencies**: none. The DXF and STEP/IFC parsers (`docparse/services/dxf_parser.ail`,
`docparse/services/step_ifc_parser.ail`) already exist and serve as the read-back check.
**Requested by**: ple-harness (Physical Engineering's Last Exam agent harness), which today has
its agents hand-write CAD and BIM files with Python

## Problem

AILANG Parse reads DXF and IFC but writes neither. Its `--convert` targets are html, docx, pptx,
xlsx, odt, odp, ods, md and qmd.

ple-harness agents produce engineering deliverables. Eight of the 29 public development tasks ask
for a CAD or BIM file:

| Deliverable | Tasks | How agents write it today |
|---|---|---|
| DXF drawing (layers, closed polylines, text, tags) | 5 | Python with `ezdxf` |
| IFC4 model as raw STEP text, no BIM library in the workspace | 1 | Python string building |
| IFC4 model built by a Python `ifcopenshell` script the task itself requires | 2 | Python `ifcopenshell` (out of scope for writing; see Non-goals) |

The raw STEP case fails on structure, not engineering. The harness's saved answer for that task
(a file the agent produced, checked only against the task's published IFC conventions) has:

- one GlobalId shared by all seven buildings;
- a shape representation written into the *ObjectPlacement* slot of six buildings, and a
  product definition shape in the placement slot of the seventh, so no building has a body;
- no `IfcRelAggregates` from the site to the buildings;
- the identity property set on one building of seven.

Each of these is a rule a writer can hold by construction. A model asked to emit STEP text by
hand gets them wrong under time pressure, and nothing in the workspace tells it.

## Goal

```bash
docparse plan.cad.json  --convert plan.dxf    # DXF R2000, ASCII
docparse model.bim.json --convert model.ifc   # IFC4 STEP physical file
```

- **Deterministic and `{FS}` only**, like every generator: no AI, network or processes, so it
  runs in AILANG World's confined conversion (`convert_local.ail`) and inside task containers.
- **Structure by construction.** The input is a small JSON spec. The writer owns handles,
  GlobalIds, entity references, attribute order, aggregation and string escaping.
- **Refuse rather than repair.** An open profile, a zero-depth extrusion, a self-intersecting
  footprint or a storey outside its solid is an error with the spec path, not a silent fix.
- **Read back what was written.** Every write is parsed again with the existing DXF or STEP
  parser, and the counts and names are compared with the spec before the command succeeds.

## Non-goals

- A general IFC authoring API, or IFC2X3/IFC4X3. v1 covers project, site, buildings, storeys,
  extruded-solid bodies and property sets: what a site or massing model needs.
- Replacing `ifcopenshell` where a task requires a Python script that uses it. There, AILANG
  Parse's part is the read-back check of the script's output (`docparse model.ifc`), not the
  writing.
- DWG, DXF blocks with attributes, dimensions, hatches or paper-space layouts in v1.
- Geometry processing beyond what validity needs (no booleans, no tessellation).

## Design

### D1. Input: two JSON spec formats, selected by `format`

**`docparse-cad/v1`** (DXF):

```json
{"format": "docparse-cad/v1", "units": "ft",
 "layers": [{"name": "ZONES", "color": 3}],
 "entities": [
   {"type": "lwpolyline", "layer": "ZONES", "points": [[0,0],[40,0],[40,25],[0,25]], "closed": true},
   {"type": "line", "layer": "GRID", "start": [0,0], "end": [0,120]},
   {"type": "text", "layer": "NOTES", "at": [5,5], "height": 1.0, "text": "ZONE 1"},
   {"type": "circle", "layer": "GRID", "center": [0,0], "radius": 1.5}]}
```

Units map to `$INSUNITS` (in 1, ft 2, mm 4, cm 5, m 6). Layers used by entities but not
declared are refused, so a typo in a layer name fails loudly.

**`docparse-bim/v1`** (IFC4):

```json
{"format": "docparse-bim/v1", "units": "m",
 "project": {"name": "Campus"},
 "site": {"name": "Site", "psets": {"SiteData": {"json": {"type": "IfcText", "value": "{...}"}}}},
 "buildings": [
   {"name": "B1", "footprint": [[10,10],[90,10],[90,60],[10,60]], "z": [0, 12],
    "storeys": [{"name": "L1", "elevation": 0}, {"name": "L2", "elevation": 6}],
    "psets": {"Layout": {"Tag": {"type": "IfcText", "value": "B1"},
                         "Phase": {"type": "IfcInteger", "value": 1}}}}]}
```

Property values are typed (`IfcText`, `IfcLabel`, `IfcIdentifier`, `IfcInteger`, `IfcReal`,
`IfcBoolean`, `IfcLengthMeasure`, `IfcAreaMeasure`), so the writer never guesses a type.

### D2. DXF output: R2000 (AC1015) ASCII

R2000 is the oldest version with `LWPOLYLINE`, and `ezdxf`, AutoCAD and LibreCAD read it. The
writer emits HEADER (`$ACADVER`, `$INSUNITS`, `$HANDSEED`), CLASSES, TABLES (VPORT, LTYPE with
`CONTINUOUS`, LAYER, STYLE `Standard`, VIEW, UCS, APPID `ACAD`, DIMSTYLE, BLOCK_RECORD), BLOCKS
(`*Model_Space`, `*Paper_Space`), ENTITIES and OBJECTS (root dictionary). Handles are assigned
from one counter, and owner handles point at the model-space block record. The table set is the
minimum a strict reader accepts without running its own repair.

### D3. IFC output: IFC4 STEP

- Header: `FILE_SCHEMA(('IFC4'))`, `ViewDefinition[DesignTransferView]`, fixed timestamp
  argument so output is byte-reproducible.
- Units: SI length, area and volume (`METRE` for `"units": "m"`; `MILLI` prefix for `"mm"`).
- One `IfcProject`, one model context and a `Body` subcontext.
- Site under the project, buildings under the site, storeys under their building, each by
  `IfcRelAggregates`.
- Each building: identity placement, `IfcProductDefinitionShape` holding one
  `IfcShapeRepresentation('Body','SweptSolid')` with an `IfcExtrudedAreaSolid` over an
  `IfcArbitraryClosedProfileDef` on an `IfcPolyline`, positioned at `z[0]`, depth `z[1]-z[0]`.
- Property sets via `IfcRelDefinesByProperties`, one relation per set.
- **GlobalIds** are 22-character IFC base64 of a 128-bit value derived from the spec path
  (`buildings/B1`, `buildings/B1/storeys/L2`, …), so they are unique and stable across runs.
- **STEP strings**: apostrophes doubled, backslashes doubled, non-ASCII as `\X2\…\X0\`.

### D4. Contracts

The pure core carries `requires`/`ensures` contracts that Z3 checks where the shapes allow:

- a profile has at least 3 points and nonzero signed area; the writer closes it itself;
- extrusion depth is positive; each storey elevation lies in `[z0, z1]`; elevations are distinct;
- every entity reference points backwards to an emitted id (the writer emits in dependency
  order, so the file never forward-references);
- GlobalId encoding is total and injective on distinct spec paths.

Simple-polygon checking (no self-intersection) is an O(n²) segment test in the pure core, with
inline tests, since it is not a Z3 shape.

### D5. Read-back

After writing, the command parses the file with the existing parser and checks:

- DXF: the same layer names, and per layer the same count of each entity type;
- IFC: one project, the spec's building and storey names, every building with a body and its
  property sets, and unique GlobalIds.

A mismatch is a non-zero exit naming the first difference. This is the "generate, read back"
loop the project already relies on.

### D6. External conformance tests (test-time only)

`benchmarks/check_cad_bim_writers.sh` opens generated fixtures with `ezdxf` (`audit()` must report
no errors and no fixes) and `ifcopenshell` (load, `ifcopenshell.validate`, and geometry
tessellation of every body), through `uv run --with`. These are test dependencies, never
runtime ones.

## Integration with ple-harness (separate repository)

- The harness's `convert_doc` tool gains `.dxf` and `.ifc` targets with a `.json` spec input.
- The AILANG World `connector:docparse:convert` connector needs the new targets; that is a
  request to the World team, with the harness falling back to the host `docparse` meanwhile.
- The harness prompt then points the agent at the spec formats, and its own stage gate checks
  that every DXF and IFC deliverable was produced by `convert_doc` and read back.

## Phases

1. DXF writer, spec validation, read-back, inline tests, `ezdxf` conformance.
2. IFC writer, GlobalIds, escaping, contracts, read-back, `ifcopenshell` conformance including
   tessellation.
3. CLI wiring (`--convert` by extension plus `format`), docs, CHANGELOG, release.

## Acceptance

- `ezdxf` audits every DXF fixture with zero errors and zero fixes.
- `ifcopenshell` loads, validates and tessellates every IFC fixture, and each building's
  projected footprint equals its spec polygon.
- Both writers are byte-reproducible for the same spec.
- Each refusal in D1–D4 has a fixture that triggers it.
