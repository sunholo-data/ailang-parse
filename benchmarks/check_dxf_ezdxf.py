r"""Check docparse-written DXF files against their specs with ezdxf (test-time only).

Usage (from check_cad_bim_writers.sh):
    uv run --no-project --with ezdxf python -I benchmarks/check_dxf_ezdxf.py SPEC DXF [SPEC DXF ...]

For each pair it requires:
  - ezdxf loads the file with no WARNING-or-worse log record;
  - doc.audit() reports zero errors AND zero fixes;
  - $ACADVER is AC1015 and $INSUNITS is the spec's unit code;
  - the file's own LAYER table lists layer "0" (unless the spec declares it)
    then the spec's layers, in order; ezdxf's layer table has the same names
    and colours ("Defpoints" is ignored: ezdxf adds it on load when absent);
  - every layer has the spec's linetype (CONTINUOUS by default), each
    linetype a layer uses has its acad.lin pattern, and no other is written;
  - model space holds the spec's entities in order: same type, layer, points,
    closed flag, text, height, TEXT rotation, width and radius (coordinates to 1e-6). The
    stored TEXT/MTEXT value (ezdxf decodes the file as $DWGCODEPAGE
    ANSI_1252) holds every Windows-1252 character as itself, so °, ±, Ø, ²
    and é read back exactly; only other characters are \U+XXXX. TEXT
    is compared after ezdxf's own decoding (decode_dxf_unicode, caret_decode);
    MTEXT by its plain text (ezdxf's plain_text after decode_dxf_unicode:
    \P line breaks, \\ \{ \} escapes) and, separately, every group 1/3
    value of every MTEXT in the file is at most 250 characters;
  - per layer, the count of each entity type equals the spec's.

Prints one line per file and exits non-zero if any check fails.
"""

import json
import logging
import sys
from collections import Counter

import ezdxf
from ezdxf.lldxf.encoding import decode_dxf_unicode
from ezdxf.tools.text import caret_decode

UNITS = {"in": 1, "ft": 2, "mm": 4, "cm": 5, "m": 6}
TOL = 1e-6


class Collect(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.records = []

    def emit(self, record):
        self.records.append(f"{record.levelname}: {record.getMessage()}")


def close(a, b):
    return abs(float(a) - float(b)) <= TOL


def kind_key(e):
    t = e["type"]
    if t == "lwpolyline":
        return "LWPOLYLINE/closed" if e.get("closed", False) else "LWPOLYLINE/open"
    return t.upper()


def file_key(e):
    t = e.dxftype()
    if t == "LWPOLYLINE":
        return "LWPOLYLINE/closed" if e.closed else "LWPOLYLINE/open"
    return t


LINETYPES = {"DASHED": [0.5, -0.25], "CENTER": [1.25, -0.25, 0.25, -0.25]}


def encode_char(c):
    """How the writer stores one character: itself when Windows-1252 has it
    (the file is written in $DWGCODEPAGE ANSI_1252), else \\U+XXXX."""
    try:
        c.encode("cp1252")
        return c
    except UnicodeEncodeError:
        return "\\U+%04X" % ord(c)


def raw_text(t):
    return "".join("^ " if c == "^" else encode_char(c) for c in t)


def raw_mtext(t):
    esc = {"\n": "\\P", "\\": "\\\\", "{": "\\{", "}": "\\}", "^": "^ "}
    return "".join(esc.get(c) or encode_char(c) for c in t)


def compare_entity(i, s, e):
    """First difference between spec entity s and DXF entity e, or None."""
    where = f"entities[{i}]"
    if kind_key(s) != file_key(e):
        return f"{where}: spec {kind_key(s)}, file {file_key(e)}"
    if s["layer"] != e.dxf.layer:
        return f"{where}: spec layer {s['layer']}, file {e.dxf.layer}"
    t = s["type"]
    if t == "line":
        got = [e.dxf.start.x, e.dxf.start.y, e.dxf.end.x, e.dxf.end.y]
        want = list(s["start"]) + list(s["end"])
        if not all(close(a, b) for a, b in zip(got, want)):
            return f"{where}: line {want} != {got}"
    elif t == "lwpolyline":
        pts = [(p[0], p[1]) for p in e.get_points("xy")]
        if len(pts) != len(s["points"]) or not all(
            close(a[0], b[0]) and close(a[1], b[1]) for a, b in zip(pts, s["points"])
        ):
            return f"{where}: points {s['points']} != {pts}"
    elif t == "text":
        # R2000 strings carry characters outside the code page as \U+XXXX;
        # ezdxf leaves the escape in dxf.text (it writes the same escape) and
        # decodes it on request. A literal caret is written "^ ".
        # Characters Windows-1252 has must come back as themselves, not as
        # escapes ezdxf would have to decode.
        if e.dxf.text != raw_text(s["text"]):
            return f"{where}: stored text {e.dxf.text!r}, want {raw_text(s['text'])!r}"
        text = caret_decode(decode_dxf_unicode(e.dxf.text))
        if text != s["text"]:
            return f"{where}: text {s['text']!r} != {text!r}"
        if not close(e.dxf.height, s["height"]):
            return f"{where}: height {s['height']} != {e.dxf.height}"
        if not (close(e.dxf.insert.x, s["at"][0]) and close(e.dxf.insert.y, s["at"][1])):
            return f"{where}: at {s['at']} != {e.dxf.insert}"
        if not close(e.dxf.rotation, s.get("rotation", 0)):
            return f"{where}: rotation {s.get('rotation', 0)} != {e.dxf.rotation}"
    elif t == "mtext":
        if e.text != raw_mtext(s["text"]):
            return f"{where}: stored mtext {e.text[:60]!r}, want {raw_mtext(s['text'])[:60]!r}"
        copy = e.copy()
        copy.text = decode_dxf_unicode(e.text)
        text = copy.plain_text(split=False)
        if text != s["text"]:
            return f"{where}: mtext {s['text']!r} != {text!r}"
        if not close(e.dxf.char_height, s["height"]):
            return f"{where}: height {s['height']} != {e.dxf.char_height}"
        if not close(e.dxf.get("width", 0.0), s.get("width", 0.0)):
            return f"{where}: width {s.get('width', 0.0)} != {e.dxf.get('width')}"
        if not (close(e.dxf.insert.x, s["at"][0]) and close(e.dxf.insert.y, s["at"][1])):
            return f"{where}: at {s['at']} != {e.dxf.insert}"
    elif t == "circle":
        if not close(e.dxf.radius, s["radius"]):
            return f"{where}: radius {s['radius']} != {e.dxf.radius}"
        if not (close(e.dxf.center.x, s["center"][0]) and close(e.dxf.center.y, s["center"][1])):
            return f"{where}: center {s['center']} != {e.dxf.center}"
    return None


def raw_layer_names(dxf_path):
    """Layer names as the file itself declares them, in order.

    ezdxf creates a missing layer "0" (and "Defpoints") on load without a
    warning, so its layer table cannot show that the writer left one out."""
    lines = open(dxf_path, encoding="cp1252").read().split("\n")
    pairs = [(lines[i].strip(), lines[i + 1]) for i in range(0, len(lines) - 1, 2)]
    names, in_layer_table, in_record = [], False, False
    for i, (code, value) in enumerate(pairs):
        if code == "0":
            in_record = in_layer_table and value == "LAYER"
            if value == "TABLE":
                in_layer_table = i + 1 < len(pairs) and pairs[i + 1] == ("2", "LAYER")
            elif value == "ENDTAB":
                in_layer_table = False
        elif code == "2" and in_record:
            names.append(value)
    return names


def long_mtext_values(dxf_path):
    """Group 1/3 values longer than 250 characters inside MTEXT entities."""
    lines = open(dxf_path, encoding="cp1252").read().split("\n")
    pairs = [(lines[i].strip(), lines[i + 1]) for i in range(0, len(lines) - 1, 2)]
    bad, in_mtext = [], False
    for code, value in pairs:
        if code == "0":
            in_mtext = value == "MTEXT"
        elif in_mtext and code in ("1", "3") and len(value) > 250:
            bad.append(len(value))
    return bad


def check(spec_path, dxf_path):
    spec = json.load(open(spec_path, encoding="utf-8"))
    logger = logging.getLogger("ezdxf")
    handler = Collect()
    logger.addHandler(handler)
    try:
        doc = ezdxf.readfile(dxf_path)
    finally:
        logger.removeHandler(handler)
    auditor = doc.audit()
    problems = []
    problems += [f"load: {r}" for r in handler.records]
    problems += [f"audit error {e.code}: {e.message}" for e in auditor.errors]
    problems += [f"audit fix {f.code}: {f.message}" for f in auditor.fixes]

    if doc.dxfversion != "AC1015":
        problems.append(f"$ACADVER {doc.dxfversion}, want AC1015")
    if doc.header.get("$INSUNITS") != UNITS[spec["units"]]:
        problems.append(f"$INSUNITS {doc.header.get('$INSUNITS')}, want {UNITS[spec['units']]}")

    want_layers = {l["name"]: l.get("color", 7) for l in spec["layers"]}
    want_layers.setdefault("0", 7)
    got_layers = {l.dxf.name: l.dxf.color for l in doc.layers}
    if "Defpoints" not in want_layers:
        got_layers.pop("Defpoints", None)
    if got_layers != want_layers:
        problems.append(f"layers: spec {sorted(want_layers.items())}, file {sorted(got_layers.items())}")

    # Linetypes: each layer's, and the pattern of every one a layer uses
    # (acad.lin, simple dashes: dash > 0, gap < 0).
    want_lt = {l["name"]: l.get("linetype", "CONTINUOUS").upper() for l in spec["layers"]}
    want_lt.setdefault("0", "CONTINUOUS")
    got_lt = {l.dxf.name: l.dxf.linetype.upper() for l in doc.layers if l.dxf.name in want_lt}
    if got_lt != want_lt:
        problems.append(f"layer linetypes: spec {sorted(want_lt.items())}, file {sorted(got_lt.items())}")
    for name in sorted(set(want_lt.values()) - {"CONTINUOUS"}):
        lt = doc.linetypes.get(name) if doc.linetypes.has_entry(name) else None
        tags = [(t.code, t.value) for t in lt.pattern_tags.tags] if lt is not None and lt.pattern_tags else None
        want = LINETYPES[name]
        want_tags = [(72, 65), (73, len(want)), (40, sum(abs(x) for x in want))] + [p for x in want for p in ((49, x), (74, 0))]
        if tags != want_tags:
            problems.append(f"linetype {name}: pattern {tags}, want {want_tags}")
    extra_lt = {lt.dxf.name.upper() for lt in doc.linetypes} - {"BYBLOCK", "BYLAYER", "CONTINUOUS"} - set(want_lt.values())
    if extra_lt:
        problems.append(f"linetypes no layer uses: {sorted(extra_lt)}")

    want_raw = [l["name"] for l in spec["layers"]]
    if "0" not in want_raw:
        want_raw = ["0"] + want_raw
    raw = raw_layer_names(dxf_path)
    if raw != want_raw:
        problems.append(f"LAYER table in the file: {raw}, want {want_raw}")

    for n in long_mtext_values(dxf_path):
        problems.append(f"MTEXT group value of {n} characters (limit 250)")

    ents = list(doc.modelspace())
    want_counts = Counter((s["layer"], kind_key(s)) for s in spec["entities"])
    got_counts = Counter((e.dxf.layer, file_key(e)) for e in ents)
    if want_counts != got_counts:
        diff = sorted(set(want_counts) | set(got_counts))
        first = next(k for k in diff if want_counts[k] != got_counts[k])
        problems.append(f"count {first[0]}|{first[1]}: spec {want_counts[first]}, file {got_counts[first]}")
    if len(ents) == len(spec["entities"]):
        for i, (s, e) in enumerate(zip(spec["entities"], ents)):
            d = compare_entity(i, s, e)
            if d:
                problems.append(d)
                break

    name = dxf_path.rsplit("/", 1)[-1]
    summary = (f"audit errors={len(auditor.errors)} fixes={len(auditor.fixes)}, "
               f"load warnings={len(handler.records)}, layers={len(want_layers)}, "
               f"entities={len(ents)}/{len(spec['entities'])}")
    if problems:
        print(f"  FAIL {name}: {summary}")
        for p in problems[:8]:
            print(f"       {p}")
        return False
    print(f"  ok   {name}: {summary}")
    return True


def main(argv):
    if len(argv) < 2 or len(argv) % 2:
        print(__doc__)
        return 2
    results = [check(argv[i], argv[i + 1]) for i in range(0, len(argv), 2)]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
