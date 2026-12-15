r"""Check docparse-written IFC files against their specs with ifcopenshell (test-time only).

Usage (from check_cad_bim_writers.sh):
    uv run --no-project --with ifcopenshell==0.9.0.post1 --with pytest \
        python -I benchmarks/check_ifc_ifcopenshell.py SPEC IFC [SPEC IFC ...]
    ... check_ifc_ifcopenshell.py --compare-parse IFC PARSED_JSON [IFC PARSED_JSON ...]

(pytest is what ifcopenshell's EXPRESS rule executor imports; nothing here
runs under pytest.)

For each pair it requires:
  - ifcopenshell.open succeeds and the schema is IFC4;
  - ifcopenshell.validate (schema: types, cardinalities, inverses, and with
    express_rules=True the WHERE rules and functions) logs nothing at all;
  - every rooted entity's GlobalId is distinct, and equals
    ifcopenshell.guid.compress(sha256("docparse-bim/v1|<project>|<path>")[:32])
    for the spec path it was written for (an independent derivation);
  - the units on the project: length metre (MILLI for "mm"), square metre,
    cubic metre, radian;
  - the decomposition project > site > buildings > storeys, in spec order,
    with names decoded exactly (non-ASCII included) and storey elevations;
  - each building: an IfcLocalPlacement relative to the site's in
    ObjectPlacement; in Representation an IfcProductDefinitionShape with
    one 'Body'/'SweptSolid' IfcShapeRepresentation of one
    IfcExtrudedAreaSolid of an IfcArbitraryClosedProfileDef on a closed
    IfcPolyline; ifcopenshell.geom tessellates it; in local coordinates its
    vertices projected on the plan are exactly the footprint's points, its
    z range is the spec's, and its volume is |footprint area| * height; in
    world coordinates its bounding box is the footprint moved by the site's
    origin and rotation;
  - each storey placed relative to its building's placement;
  - each property set attached (once) to the object the spec puts it on,
    with each property's value and IFC value type. A derived value
    ("derive" in the spec) is computed here from ifcopenshell's reading of
    the file, not from the spec: footprint_area is the tessellated body's
    volume over its height (m^2), height the body's z extent (file length
    unit), gross_floor_area footprint_area x the building's storeys below
    the body's top (1 when it has none).

--compare-parse checks the parser's "ifc-geometry" table (`docparse
model.ifc --output-dir DIR` writes DIR/model.ifc.json) against ifcopenshell,
for any IFC file, written by docparse or not:
  - X, Y, Z: the translation of ifcopenshell.util.placement.
    get_local_placement(ObjectPlacement), in file units;
  - Min/Max X, Y, Z: the bounding box of ifcopenshell.geom.create_shape in
    world coordinates, divided by the unit scale. Bodies must agree to 1e-6
    (relative), except that where the representation has curves (circles,
    ellipses, swept disks, fillets, arc segments) the parser bounds the true
    curve and the tessellation is inscribed in it, so there a parser box that
    contains ifcopenshell's and is within 1% of its size counts as "curved".
It prints the counts and the largest differences, and fails on any
disagreement.

Prints one line per file and exits non-zero if any check fails.
"""

import hashlib
import json
import logging
import math
import sys

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.guid
import ifcopenshell.util.element
import ifcopenshell.util.placement
import ifcopenshell.util.shape
import ifcopenshell.util.unit
import ifcopenshell.validate

TOL = 1e-6  # in metres, after the file's unit scale
DERIVED = []  # (where, ifcopenshell's value, the file's value) per derived property


def gid(project, path):
    h = hashlib.sha256(f"docparse-bim/v1|{project}|{path}".encode("utf-8")).hexdigest()
    return ifcopenshell.guid.compress(h[:32])


def area(pts):
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))


def settings(world):
    s = ifcopenshell.geom.settings()
    try:
        s.set("use-world-coords", world)
    except Exception:
        s.set(s.USE_WORLD_COORDS, world)
    return s


def plan_points(verts):
    xs, ys = verts[0::3], verts[1::3]
    out = []
    for x, y in zip(xs, ys):
        if not any(abs(x - p[0]) <= 1e-7 and abs(y - p[1]) <= 1e-7 for p in out):
            out.append((x, y))
    return out


def same_point_set(got, want, tol):
    return len(got) == len(want) and all(
        any(abs(g[0] - w[0]) <= tol and abs(g[1] - w[1]) <= tol for g in got) for w in want
    )


def check_value(where, prop, spec_prop):
    want_type = spec_prop["type"]
    nv = prop.NominalValue
    if nv is None or nv.is_a() != want_type:
        return f"{where}: value type {nv.is_a() if nv else None}, spec gives {want_type}"
    got, want = nv.wrappedValue, spec_prop["value"]
    if want_type in ("IfcReal", "IfcLengthMeasure", "IfcAreaMeasure"):
        ok = isinstance(got, float) and abs(got - float(want)) <= 1e-9 * max(1.0, abs(float(want)))
    elif want_type == "IfcInteger":
        ok = isinstance(got, int) and not isinstance(got, bool) and got == want
    elif want_type == "IfcBoolean":
        ok = isinstance(got, bool) and got == want
    else:
        ok = got == want
    return None if ok else f"{where}: value {got!r}, spec gives {want!r}"


def derived_value(name, geo):
    """The value of a derive rule, from ifcopenshell's reading of the building."""
    if geo is None:
        return None
    if name == "footprint_area":
        return geo["area_m2"]
    if name == "height":
        return geo["height"]
    if name == "gross_floor_area":
        return geo["area_m2"] * (geo["floors"] if geo["has_storeys"] else 1)
    return None


def check_psets(problems, obj, path, spec_psets, project, geo=None):
    rels = [r for r in obj.IsDefinedBy if r.is_a("IfcRelDefinesByProperties")]
    names = [r.RelatingPropertyDefinition.Name for r in rels]
    if names != list(spec_psets):
        problems.append(f"{path}: property sets {names}, spec gives {list(spec_psets)}")
        return
    for k, (rel, (pname, props)) in enumerate(zip(rels, spec_psets.items())):
        pset = rel.RelatingPropertyDefinition
        where = f"{path}.psets.{pname}"
        if len(rel.RelatedObjects) != 1:
            problems.append(f"{where}: related to {len(rel.RelatedObjects)} objects, want 1")
        if pset.GlobalId != gid(project, f"{path}.psets[{k}]") or rel.GlobalId != gid(project, f"{path}.psets[{k}]#rel"):
            problems.append(f"{where}: GlobalIds not derived from the spec path")
        got = {p.Name: p for p in pset.HasProperties}
        if list(got) != list(props):
            problems.append(f"{where}: properties {list(got)}, spec gives {list(props)}")
            continue
        for name, sp in props.items():
            if not got[name].is_a("IfcPropertySingleValue"):
                problems.append(f"{where}.{name}: {got[name].is_a()}, not IfcPropertySingleValue")
                continue
            if "derive" in sp:
                want = derived_value(sp["derive"], geo)
                if want is None:
                    problems.append(f"{where}.{name}: cannot derive {sp['derive']} from the file")
                    continue
                sp = {"type": sp["type"], "value": want}
                DERIVED.append((f"{where}.{name}", sp["value"], got[name].NominalValue.wrappedValue if got[name].NominalValue else None))
            d = check_value(f"{where}.{name}", got[name], sp)
            if d:
                problems.append(d)


def check_body(problems, f, b, path, spec_b, site_lp, scale, site_matrix):
    """Check a building's body; return what derived values are computed from."""
    lp = b.ObjectPlacement
    if lp is None or not lp.is_a("IfcLocalPlacement"):
        problems.append(f"{path}: ObjectPlacement is {lp.is_a() if lp else None}, not IfcLocalPlacement")
        return None
    if lp.PlacementRelTo != site_lp:
        problems.append(f"{path}: placement is not relative to the site's")
    pds = b.Representation
    if pds is None or not pds.is_a("IfcProductDefinitionShape"):
        problems.append(f"{path}: Representation is {pds.is_a() if pds else None}, not IfcProductDefinitionShape")
        return None
    reps = pds.Representations
    if len(reps) != 1 or (reps[0].RepresentationIdentifier, reps[0].RepresentationType) != ("Body", "SweptSolid"):
        problems.append(f"{path}: representations {[(r.RepresentationIdentifier, r.RepresentationType) for r in reps]}")
        return None
    items = reps[0].Items
    if len(items) != 1 or not items[0].is_a("IfcExtrudedAreaSolid"):
        problems.append(f"{path}: body items {[i.is_a() for i in items]}")
        return None
    prof = items[0].SweptArea
    if not prof.is_a("IfcArbitraryClosedProfileDef") or not prof.OuterCurve.is_a("IfcPolyline"):
        problems.append(f"{path}: swept area {prof.is_a()}")
        return None
    ring = prof.OuterCurve.Points
    if ring[0] != ring[-1] or len(ring) != len(spec_b["footprint"]) + 1:
        problems.append(f"{path}: polyline of {len(ring)} points is not the footprint closed")

    try:
        local = ifcopenshell.geom.create_shape(settings(False), b)
        world = ifcopenshell.geom.create_shape(settings(True), b)
    except Exception as e:  # noqa: BLE001 - report any tessellation failure
        problems.append(f"{path}: tessellation failed: {e}")
        return None
    v = local.geometry.verts
    fp = [(x * scale, y * scale) for x, y in spec_b["footprint"]]
    z0, z1 = (z * scale for z in spec_b["z"])
    tol = TOL * max(1.0, max(abs(c) for p in fp for c in p))
    if not same_point_set(plan_points(v), fp, tol):
        problems.append(f"{path}: plan vertices {sorted(plan_points(v))}, footprint {sorted(fp)}")
    zs = v[2::3]
    if abs(min(zs) - z0) > tol or abs(max(zs) - z1) > tol:
        problems.append(f"{path}: z range [{min(zs)}, {max(zs)}], spec gives [{z0}, {z1}]")
    vol = ifcopenshell.util.shape.get_volume(local.geometry)
    want_vol = abs(area(fp)) * (z1 - z0)
    if abs(vol - want_vol) > 1e-6 * max(1.0, want_vol):
        problems.append(f"{path}: volume {vol}, footprint area x height gives {want_vol}")

    # World coordinates: the footprint moved by the site's placement.
    # site_matrix is in the file's units; the tessellation is in metres.
    wv = world.geometry.verts
    moved = []
    for x, y in spec_b["footprint"]:
        for z in spec_b["z"]:
            p = site_matrix @ [x, y, z, 1.0]
            moved.append((p[0] * scale, p[1] * scale, p[2] * scale))
    wtol = TOL * max(1.0, max(abs(c) for p in moved for c in p))
    for axis in range(3):
        got = (min(wv[axis::3]), max(wv[axis::3]))
        want = (min(p[axis] for p in moved), max(p[axis] for p in moved))
        if abs(got[0] - want[0]) > wtol or abs(got[1] - want[1]) > wtol:
            problems.append(f"{path}: world {'xyz'[axis]} range {got}, site placement gives {want}")
    height_m = max(zs) - min(zs)
    storeys = [o for r in b.IsDecomposedBy for o in r.RelatedObjects if o.is_a("IfcBuildingStorey")]
    top = max(zs) / scale  # in file units, local to the building
    return {"area_m2": vol / height_m, "height": height_m / scale, "has_storeys": bool(storeys),
            "floors": sum(1 for st in storeys if st.Elevation < top - 1e-9 * max(1.0, abs(top)))}


def check(spec_path, ifc_path):
    spec = json.load(open(spec_path, encoding="utf-8"))
    project_name = spec["project"]["name"]
    problems = []
    f = ifcopenshell.open(ifc_path)
    if f.schema != "IFC4":
        problems.append(f"schema {f.schema}")

    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(f, log, express_rules=True)
    problems += [f"validate: {s.get('level', '')} " + " | ".join(str(s.get("message", s)).split("\n"))[:400]
                 for s in log.statements]

    rooted = f.by_type("IfcRoot")
    ids = [e.GlobalId for e in rooted]
    if len(set(ids)) != len(ids):
        problems.append("GlobalIds repeat")

    scale = ifcopenshell.util.unit.calculate_unit_scale(f)
    want_scale = {"m": 1.0, "mm": 0.001}[spec["units"]]
    if abs(scale - want_scale) > 1e-12:
        problems.append(f"unit scale {scale}, want {want_scale}")

    projects = f.by_type("IfcProject")
    sites = f.by_type("IfcSite")
    if len(projects) != 1 or len(sites) != 1:
        problems.append(f"{len(projects)} projects and {len(sites)} sites, want 1 and 1")
        return report(ifc_path, problems, rooted, 0)
    project, site = projects[0], sites[0]
    units = sorted(
        (u.UnitType, u.Prefix, u.Name) for u in project.UnitsInContext.Units if u.is_a("IfcSIUnit")
    )
    want_units = sorted([
        ("LENGTHUNIT", "MILLI" if spec["units"] == "mm" else None, "METRE"),
        ("AREAUNIT", None, "SQUARE_METRE"),
        ("VOLUMEUNIT", None, "CUBIC_METRE"),
        ("PLANEANGLEUNIT", None, "RADIAN"),
    ])
    if units != want_units or len(project.UnitsInContext.Units) != 4:
        problems.append(f"units {units}, want {want_units}")
    if project.Name != project_name or project.GlobalId != gid(project_name, "project"):
        problems.append(f"project {project.Name!r} {project.GlobalId}")

    agg = project.IsDecomposedBy
    if len(agg) != 1 or list(agg[0].RelatedObjects) != [site] or agg[0].GlobalId != gid(project_name, "project#aggregates"):
        problems.append("project does not aggregate exactly the site")
    if site.Name != spec["site"]["name"] or site.GlobalId != gid(project_name, "site"):
        problems.append(f"site {site.Name!r} {site.GlobalId}")
    site_lp = site.ObjectPlacement
    if site_lp is None or not site_lp.is_a("IfcLocalPlacement") or site_lp.PlacementRelTo is not None:
        problems.append("site placement is not an absolute IfcLocalPlacement")
        return report(ifc_path, problems, rooted, 0)
    site_matrix = ifcopenshell.util.placement.get_local_placement(site_lp)
    origin = spec["site"].get("origin", [0, 0, 0]) + [0] * (3 - len(spec["site"].get("origin", [0, 0, 0])))
    rot = math.radians(spec["site"].get("rotation", 0))
    # get_local_placement works in the file's units.
    want_m = [[math.cos(rot), -math.sin(rot), 0, origin[0]],
              [math.sin(rot), math.cos(rot), 0, origin[1]],
              [0, 0, 1, origin[2]]]
    if any(abs(site_matrix[i][j] - want_m[i][j]) > 1e-6 * max(1.0, abs(want_m[i][j])) for i in range(3) for j in range(4)):
        problems.append(f"site placement matrix {site_matrix.tolist()}, spec gives {want_m}")
    check_psets(problems, site, "site", spec["site"].get("psets", {}), project_name)

    site_aggs = site.IsDecomposedBy
    buildings = [o for r in site_aggs for o in r.RelatedObjects]
    if len(site_aggs) != 1 or site_aggs[0].GlobalId != gid(project_name, "site#aggregates"):
        problems.append(f"site has {len(site_aggs)} aggregations, want 1 with the derived GlobalId")
    if [b.Name for b in buildings] != [b["name"] for b in spec["buildings"]] or not all(b.is_a("IfcBuilding") for b in buildings):
        problems.append(f"site aggregates {[(b.is_a(), b.Name) for b in buildings]}, spec gives {[b['name'] for b in spec['buildings']]}")
        return report(ifc_path, problems, rooted, 0)
    if len(f.by_type("IfcBuilding")) != len(buildings):
        problems.append("buildings outside the site's aggregation")

    bodies = 0
    for i, (b, sb) in enumerate(zip(buildings, spec["buildings"])):
        path = f"buildings[{i}]"
        if b.GlobalId != gid(project_name, path):
            problems.append(f"{path}: GlobalId {b.GlobalId}, spec path gives {gid(project_name, path)}")
        before = len(problems)
        geo = check_body(problems, f, b, path, sb, site_lp, scale, site_matrix)
        bodies += len(problems) == before
        storeys = [o for r in b.IsDecomposedBy for o in r.RelatedObjects]
        want_storeys = sb.get("storeys", [])
        if [(s.Name, s.Elevation) for s in storeys] != [(s["name"], float(s["elevation"])) for s in want_storeys]:
            problems.append(f"{path}: storeys {[(s.Name, s.Elevation) for s in storeys]}, spec gives {want_storeys}")
        if want_storeys and (len(b.IsDecomposedBy) != 1 or b.IsDecomposedBy[0].GlobalId != gid(project_name, f"{path}#aggregates")):
            problems.append(f"{path}: storey aggregation missing or GlobalId not derived")
        for k, s in enumerate(storeys):
            if s.GlobalId != gid(project_name, f"{path}.storeys[{k}]"):
                problems.append(f"{path}.storeys[{k}]: GlobalId not derived from the spec path")
            if s.ObjectPlacement is None or s.ObjectPlacement.PlacementRelTo != b.ObjectPlacement:
                problems.append(f"{path}.storeys[{k}]: not placed relative to its building")
            else:
                z = ifcopenshell.util.placement.get_local_placement(s.ObjectPlacement)[2][3]
                want_z = origin[2] + want_storeys[k]["elevation"]
                if abs(z - want_z) > 1e-6 * max(1.0, abs(want_z)):
                    problems.append(f"{path}.storeys[{k}]: placed at z {z}, want {want_z}")
        check_psets(problems, b, path, sb.get("psets", {}), project_name, geo)
    if len(f.by_type("IfcBuildingStorey")) != sum(len(b.get("storeys", [])) for b in spec["buildings"]):
        problems.append("storeys outside the buildings' aggregations")
    return report(ifc_path, problems, rooted, bodies, len(spec["buildings"]))


def report(ifc_path, problems, rooted, bodies, nbuildings=0):
    name = ifc_path.rsplit("/", 1)[-1]
    summary = (f"validate (schema + express rules) issues={sum(p.startswith('validate:') for p in problems)}, "
               f"GlobalIds={len(rooted)} distinct={len(set(e.GlobalId for e in rooted))}, "
               f"bodies tessellated and matching={bodies}/{nbuildings}")
    if problems:
        print(f"  FAIL {name}: {summary}")
        for p in problems[:10]:
            print(f"       {p}")
        return False
    print(f"  ok   {name}: {summary}")
    return True


def geometry_rows(json_path):
    doc = json.load(open(json_path, encoding="utf-8"))
    blocks = doc.get("document", doc).get("blocks", [])
    for b in blocks:
        if b.get("kind") == "ifc-geometry":
            for t in b.get("blocks", []):
                if t.get("type") == "table":
                    return t["headers"], t["rows"]
    return None, []


def num(cell):
    return float(cell) if cell != "" else None


CURVED = ("IfcCircle", "IfcEllipse", "IfcCircleProfileDef", "IfcEllipseProfileDef",
          "IfcRoundedRectangleProfileDef", "IfcSweptDiskSolid", "IfcIndexedPolyCurve")


def has_curves(f, rep):
    """Whether a representation's tessellation can be inscribed in its true shape."""
    for e in f.traverse(rep):
        if e.is_a() in CURVED or any(e.is_a(c) for c in CURVED):
            if e.is_a("IfcIndexedPolyCurve") and not e.Segments:
                continue
            if e.is_a("IfcIndexedPolyCurve") and not any(s.is_a("IfcArcIndex") for s in e.Segments):
                continue
            return True
        if e.is_a("IfcProfileDef") and any(getattr(e, a, None) for a in ("FilletRadius", "InnerFilletRadius", "EdgeRadius", "OuterFilletRadius")):
            return True
    return False


def compare_parse(ifc_path, json_path):
    """The parser's placements and body boxes against ifcopenshell's."""
    name = ifc_path.rsplit("/", 1)[-1]
    f = ifcopenshell.open(ifc_path)
    scale = ifcopenshell.util.unit.calculate_unit_scale(f)
    headers, rows = geometry_rows(json_path)
    if headers is None:
        print(f"  FAIL {name}: the parser wrote no ifc-geometry table")
        return False
    want_headers = ["Entity", "IFC Class", "Name", "X", "Y", "Z",
                    "Min X", "Min Y", "Min Z", "Max X", "Max Y", "Max Z", "Body"]
    if headers != want_headers:
        print(f"  FAIL {name}: geometry headers {headers}")
        return False
    problems = []
    n = {"placements": 0, "placements_ok": 0, "boxes": 0, "boxes_exact": 0, "boxes_curved": 0,
         "parser_only": 0, "ios_only": 0, "neither": 0, "ios_failed": 0}
    worst_place = worst_box = 0.0
    for row in rows:
        ent = f.by_id(int(row[0].lstrip("#")))
        where = f"{row[0]} {row[1]} {row[2]!r}"
        if ent.is_a().upper() != row[1]:
            problems.append(f"{where}: ifcopenshell reads {ent.is_a()}")
            continue
        xyz = [num(c) for c in row[3:6]]
        if xyz[0] is not None and ent.ObjectPlacement is not None:
            n["placements"] += 1
            m = ifcopenshell.util.placement.get_local_placement(ent.ObjectPlacement)
            dev = max(abs(m[i][3] - xyz[i]) for i in range(3))
            tol = 1e-6 * max(1.0, max(abs(m[i][3]) for i in range(3)))
            worst_place = max(worst_place, dev)
            if dev <= tol:
                n["placements_ok"] += 1
            else:
                problems.append(f"{where}: placement {xyz}, ifcopenshell {[m[i][3] for i in range(3)]}")
        box = [num(c) for c in row[6:12]]
        ios = None
        if ent.Representation is not None:
            try:
                shape = ifcopenshell.geom.create_shape(settings(True), ent)
                v = shape.geometry.verts
                if len(v) >= 3:
                    ios = [min(v[a::3]) / scale for a in range(3)] + [max(v[a::3]) / scale for a in range(3)]
            except Exception:  # noqa: BLE001 - ifcopenshell cannot build every body
                n["ios_failed"] += 1
        if box[0] is None and ios is None:
            n["neither"] += 1
            continue
        if box[0] is None:
            n["ios_only"] += 1
            continue
        if ios is None:
            n["parser_only"] += 1
            continue
        n["boxes"] += 1
        size = max(1.0, max(ios[a + 3] - ios[a] for a in range(3)))
        dev = max(abs(box[i] - ios[i]) for i in range(6))
        worst_box = max(worst_box, dev)
        tol = 1e-6 * max(1.0, max(abs(c) for c in ios))
        contains = all(box[a] <= ios[a] + tol and box[a + 3] >= ios[a + 3] - tol for a in range(3))
        if dev <= tol:
            n["boxes_exact"] += 1
        elif contains and dev <= 0.01 * size and has_curves(f, ent.Representation):
            n["boxes_curved"] += 1
        else:
            problems.append(f"{where}: box {box}, ifcopenshell {[round(c, 6) for c in ios]} ({row[12]})")
    summary = (f"placements {n['placements_ok']}/{n['placements']} agree (max |d| {worst_place:.3g}); "
               f"boxes {n['boxes_exact']} exact + {n['boxes_curved']} curved of {n['boxes']} "
               f"(max |d| {worst_box:.3g} file units); parser only {n['parser_only']}, "
               f"ifcopenshell only {n['ios_only']}, neither {n['neither']}, ifcopenshell failed {n['ios_failed']}")
    if problems:
        print(f"  FAIL {name}: {summary}")
        for p in problems[:10]:
            print(f"       {p}")
        return False
    print(f"  ok   {name}: {summary}")
    return True


def main(argv):
    logging.getLogger("ifcopenshell").setLevel(logging.ERROR)
    compare = argv[:1] == ["--compare-parse"]
    pairs = argv[1:] if compare else argv
    if len(pairs) < 2 or len(pairs) % 2:
        print(__doc__)
        return 2
    run = compare_parse if compare else check
    results = [run(pairs[i], pairs[i + 1]) for i in range(0, len(pairs), 2)]
    if DERIVED:
        print(f"  derived values ({len(DERIVED)}): the file's value, and ifcopenshell's reading of the geometry:")
        for where, want, got in DERIVED:
            print(f"       {where} = {got!r} (ifcopenshell: {want!r})")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
