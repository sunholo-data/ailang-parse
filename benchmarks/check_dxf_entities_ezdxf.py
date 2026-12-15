r"""Check docparse's --dxf-entities table against ezdxf's reading of the same DXF.

Usage:
    uv run --no-project --with ezdxf python -I benchmarks/check_dxf_entities_ezdxf.py \
        DXF PARSE_JSON [DXF PARSE_JSON ...]

PARSE_JSON is what `docparse DXF --dxf-entities --output-dir D` wrote
(D/<name>.dxf.json). For each pair it requires:
  - the "drawing-entities" table has one row per entity ezdxf reads from the
    ENTITIES section (model space and the active paper space layout), with
    the same handles in the same order, and the same type and layer;
  - LINE: start and end, and length;
  - LWPOLYLINE: every vertex, the closed flag, the perimeter (bulge arcs
    measured with ezdxf.math.bulge_to_arc) and, when closed, the area
    (ezdxf.math.area of the outline with each bulge flattened as its
    ezdxf.math.ConstructionArc, sagitta 1e-8);
  - CIRCLE: centre, radius, circumference and area; ARC: centre and radius;
  - TEXT / MTEXT: insertion point, height, rotation (degrees, mod 360) and
    text (ezdxf's plain text after decode_dxf_unicode; a lone caret is kept
    literal, "^ " is a caret, as docparse documents);
  - INSERT: insertion point, rotation and block name; POINT: location.
Numbers agree to 2e-6 absolute or 1e-6 relative (docparse prints 6 decimals).

Prints one line per file and a total; exits non-zero on any difference.
"""

import json
import math
import sys

import ezdxf
from ezdxf import recover
from ezdxf.lldxf.encoding import decode_dxf_unicode
from ezdxf.math import area, bulge_to_arc, ConstructionArc, Vec2
from ezdxf.tools.text import plain_text

COLS = ["Handle", "Type", "Layer", "Points", "Closed", "Length", "Area",
        "Radius", "Height", "Rotation", "Text / Block"]


def num_ok(got, want, rel=1e-6):
    if got == "":
        return False
    g = float(got)
    return abs(g - want) <= max(2e-6, rel * abs(want))


def pts_ok(cell, want):
    got = [tuple(map(float, p.split(","))) for p in cell.split("; ")] if cell else []
    return len(got) == len(want) and all(
        abs(a[0] - b[0]) <= 2e-6 + 1e-9 * abs(b[0]) and abs(a[1] - b[1]) <= 2e-6 + 1e-9 * abs(b[1])
        for a, b in zip(got, want))


def angle_ok(got, want):
    if got == "":
        return False
    d = (float(got) - want) % 360.0
    return min(d, 360.0 - d) <= 1e-5


def text_value(raw):
    """TEXT as docparse decodes it: \\U+XXXX, "^ " -> "^", %% codes."""
    raw = decode_dxf_unicode(raw).replace("^ ", "\x00").replace("^", "\x01")
    return plain_text(raw).replace("\x01", "^").replace("\x00", "^")


def mtext_value(e):
    raw = decode_dxf_unicode(e.text).replace("^ ", "\x00").replace("^", "\x01")
    e2 = e.copy()
    e2.text = raw
    return e2.plain_text(split=False).replace("\x01", "^").replace("\x00", "^").strip()


def poly_length(e):
    pts = e.get_points("xyb")
    n = len(pts)
    segs = list(zip(pts, pts[1:])) + ([(pts[-1], pts[0])] if e.closed and n > 1 else [])
    total = 0.0
    for (x1, y1, b), (x2, y2, _) in segs:
        a, c = Vec2(x1, y1), Vec2(x2, y2)
        if b == 0 or a.isclose(c):
            total += a.distance(c)
        else:
            _, start, end, radius = bulge_to_arc(a, c, b)
            sweep = (end - start) % math.tau
            total += radius * sweep
    return total


def poly_area(e):
    """Area of the closed polyline with every bulge drawn as its true arc
    (ezdxf's ConstructionArc flattened to a 1e-8 sagitta)."""
    pts = e.get_points("xyb")
    outline = []
    for i, (x1, y1, b) in enumerate(pts):
        a = Vec2(x1, y1)
        c = Vec2(pts[(i + 1) % len(pts)][0], pts[(i + 1) % len(pts)][1])
        outline.append(a)
        if b and not a.isclose(c):
            center, start, end, radius = bulge_to_arc(a, c, b)
            arc = ConstructionArc(center, radius, math.degrees(start), math.degrees(end))
            vs = [Vec2(v) for v in arc.flattening(sagitta=1e-8)]
            if vs[0].distance(a) > vs[0].distance(c):
                vs.reverse()
            outline.extend(vs[1:-1])
    return area(outline)


def check_entity(row, e):
    """First difference between a table row and ezdxf's entity, or None."""
    r = dict(zip(COLS, row))
    t = e.dxftype()
    if r["Type"] != t:
        return f"type {r['Type']} != {t}"
    if r["Layer"] != e.dxf.layer:
        return f"layer {r['Layer']!r} != {e.dxf.layer!r}"
    if t == "LINE":
        s, n = e.dxf.start, e.dxf.end
        if not pts_ok(r["Points"], [(s.x, s.y), (n.x, n.y)]):
            return f"points {r['Points']}"
        if not num_ok(r["Length"], Vec2(s).distance(Vec2(n))):
            return f"length {r['Length']}"
    elif t == "LWPOLYLINE":
        if not pts_ok(r["Points"], [(p[0], p[1]) for p in e.get_points("xy")]):
            return f"points {r['Points'][:80]}"
        if r["Closed"] != ("yes" if e.closed else "no"):
            return f"closed {r['Closed']} != {e.closed}"
        if not num_ok(r["Length"], poly_length(e)):
            return f"length {r['Length']} != {poly_length(e)}"
        if e.closed and not num_ok(r["Area"], poly_area(e), rel=1e-6):
            return f"area {r['Area']} != {poly_area(e)}"
        if not e.closed and r["Area"] != "":
            return f"area on an open polyline: {r['Area']}"
    elif t in ("CIRCLE", "ARC"):
        c = e.dxf.center
        if not pts_ok(r["Points"], [(c.x, c.y)]):
            return f"centre {r['Points']}"
        if not num_ok(r["Radius"], e.dxf.radius):
            return f"radius {r['Radius']} != {e.dxf.radius}"
        if t == "CIRCLE" and not (num_ok(r["Length"], math.tau * e.dxf.radius)
                                  and num_ok(r["Area"], math.pi * e.dxf.radius ** 2)):
            return f"circumference/area {r['Length']}/{r['Area']}"
    elif t == "TEXT":
        i = e.dxf.insert
        if not pts_ok(r["Points"], [(i.x, i.y)]):
            return f"insert {r['Points']}"
        if not num_ok(r["Height"], e.dxf.height):
            return f"height {r['Height']} != {e.dxf.height}"
        if not angle_ok(r["Rotation"], e.dxf.rotation):
            return f"rotation {r['Rotation']} != {e.dxf.rotation}"
        if r["Text / Block"] != text_value(e.dxf.text):
            return f"text {r['Text / Block']!r} != {text_value(e.dxf.text)!r}"
    elif t == "MTEXT":
        i = e.dxf.insert
        if not pts_ok(r["Points"], [(i.x, i.y)]):
            return f"insert {r['Points']}"
        if not num_ok(r["Height"], e.dxf.char_height):
            return f"height {r['Height']} != {e.dxf.char_height}"
        if not angle_ok(r["Rotation"], e.get_rotation()):
            return f"rotation {r['Rotation']} != {e.get_rotation()}"
        if r["Text / Block"] != mtext_value(e):
            return f"text {r['Text / Block']!r} != {mtext_value(e)!r}"
    elif t == "INSERT":
        i = e.dxf.insert
        if not pts_ok(r["Points"], [(i.x, i.y)]):
            return f"insert {r['Points']}"
        if not angle_ok(r["Rotation"], e.dxf.rotation):
            return f"rotation {r['Rotation']} != {e.dxf.rotation}"
        if r["Text / Block"] != e.dxf.name:
            return f"block {r['Text / Block']!r} != {e.dxf.name!r}"
    elif t == "POINT":
        p = e.dxf.location
        if not pts_ok(r["Points"], [(p.x, p.y)]):
            return f"location {r['Points']}"
    return None


def entity_table(parse_json):
    doc = json.load(open(parse_json, encoding="utf-8"))
    for s in doc["document"]["blocks"]:
        if s.get("type") == "section" and s.get("kind") == "drawing-entities":
            for b in s["blocks"]:
                if b.get("type") == "table":
                    if [h["text"] if isinstance(h, dict) else h for h in b["headers"]] != COLS:
                        raise SystemExit(f"{parse_json}: unexpected headers {b['headers']}")
                    return [[c["text"] if isinstance(c, dict) else c for c in row] for row in b["rows"]]
    return []


def check(dxf_path, parse_json, label):
    try:
        doc = ezdxf.readfile(dxf_path)
    except ezdxf.DXFStructureError:
        doc, _ = recover.readfile(dxf_path)
    ents = list(doc.modelspace()) + list(doc.layouts.active_layout())
    rows = entity_table(parse_json)
    problems = []
    if [r[0] for r in rows] != [e.dxf.handle for e in ents]:
        problems.append(f"handles: table has {len(rows)} rows, ezdxf reads {len(ents)} entities "
                        f"(first difference at {next((i for i, (r, e) in enumerate(zip(rows, ents)) if r[0] != e.dxf.handle), min(len(rows), len(ents)))})")
    by_handle = {e.dxf.handle: e for e in ents}
    fields = 0
    for row in rows:
        e = by_handle.get(row[0])
        if e is None:
            continue
        d = check_entity(row, e)
        fields += 1
        if d:
            problems.append(f"{row[0]} {row[1]}: {d}")
    types = {}
    for row in rows:
        types[row[1]] = types.get(row[1], 0) + 1
    summary = f"{len(rows)} rows / {len(ents)} ezdxf entities ({', '.join(f'{k} {v}' for k, v in sorted(types.items()))})"
    if problems:
        print(f"  FAIL {label}: {summary}")
        for p in problems[:6]:
            print(f"       {p}")
        return False, len(rows), len(problems)
    print(f"  ok   {label}: {summary}")
    return True, len(rows), 0


def main(argv):
    if len(argv) < 2 or len(argv) % 2:
        print(__doc__)
        return 2
    anon = "--anonymous" in sys.argv
    results = []
    for k, i in enumerate(range(0, len(argv), 2)):
        label = f"file {k + 1}" if anon else argv[i].rsplit("/", 1)[-1]
        results.append(check(argv[i], argv[i + 1], label))
    rows = sum(r[1] for r in results)
    bad = sum(r[2] for r in results)
    print(f"  {sum(1 for r in results if r[0])}/{len(results)} files agree; {rows} entity rows, {bad} differences")
    return 0 if all(r[0] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main([a for a in sys.argv[1:] if a != "--anonymous"]))
