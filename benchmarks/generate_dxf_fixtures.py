#!/usr/bin/env python3
"""Generate synthetic ASCII DXF, binary DXF, and DWG test fixtures for M1.

All fixtures are 100% synthetic (no external datasets).
Usage:
    python3 benchmarks/generate_dxf_fixtures.py <output_dir>
"""

import os
import sys


def pair(code: int, value) -> str:
    return f"  {code}\n{value}\n"


def make_mechanical_plan() -> str:
    parts = []
    # HEADER
    parts.append(pair(0, "SECTION"))
    parts.append(pair(2, "HEADER"))
    parts.append(pair(9, "$ACADVER"))
    parts.append(pair(1, "AC1027"))
    parts.append(pair(9, "$INSUNITS"))
    parts.append(pair(70, 4))  # millimeters
    parts.append(pair(9, "$MEASUREMENT"))
    parts.append(pair(70, 1))
    parts.append(pair(9, "$EXTMIN"))
    parts.append(pair(10, 0.0))
    parts.append(pair(20, 0.0))
    parts.append(pair(9, "$EXTMAX"))
    parts.append(pair(10, 841.0))
    parts.append(pair(20, 594.0))
    parts.append(pair(0, "ENDSEC"))

    # TABLES -> LAYER (4 layers: normal, frozen, off, locked)
    parts.append(pair(0, "SECTION"))
    parts.append(pair(2, "TABLES"))
    parts.append(pair(0, "TABLE"))
    parts.append(pair(2, "LAYER"))
    layers = [
        ("A-ANNO-TTLB", 7, "CONTINUOUS", 0),
        ("M-PIPE", 3, "CONTINUOUS", 4),       # locked
        ("S-GRID", 8, "CENTER", 1),           # frozen
        ("X-DEMO", -1, "DASHED", 0),          # off (negative color)
    ]
    for name, color, lt, flags in layers:
        parts.append(pair(0, "LAYER"))
        parts.append(pair(2, name))
        parts.append(pair(70, flags))
        parts.append(pair(62, color))
        parts.append(pair(6, lt))
    parts.append(pair(0, "ENDTAB"))
    parts.append(pair(0, "ENDSEC"))

    # BLOCKS
    parts.append(pair(0, "SECTION"))
    parts.append(pair(2, "BLOCKS"))
    parts.append(pair(0, "BLOCK"))
    parts.append(pair(2, "TITLEBLOCK_A1"))
    parts.append(pair(8, "A-ANNO-TTLB"))
    parts.append(pair(0, "TEXT"))
    parts.append(pair(8, "A-ANNO-TTLB"))
    parts.append(pair(10, 700.0))
    parts.append(pair(20, 40.0))
    parts.append(pair(1, "CONFIDENTIAL - DO NOT SCALE"))
    parts.append(pair(0, "ENDBLK"))
    parts.append(pair(0, "ENDSEC"))

    # ENTITIES
    parts.append(pair(0, "SECTION"))
    parts.append(pair(2, "ENTITIES"))

    # Title-block INSERT + 5 ATTRIBs
    parts.append(pair(0, "INSERT"))
    parts.append(pair(8, "A-ANNO-TTLB"))
    parts.append(pair(2, "TITLEBLOCK_A1"))
    parts.append(pair(66, 1))
    parts.append(pair(10, 0.0))
    parts.append(pair(20, 0.0))
    attrs = [
        ("SHEET", "M-401"),
        ("TITLE", "CHILLED WATER PLANT PLAN"),
        ("DRAWN_BY", "J. SMITH"),
        ("REV", "RevC"),
        ("STATUS", "ISSUED FOR DESIGN"),
    ]
    for tag, val in attrs:
        parts.append(pair(0, "ATTRIB"))
        parts.append(pair(8, "A-ANNO-TTLB"))
        parts.append(pair(2, tag))
        parts.append(pair(1, val))
    parts.append(pair(0, "SEQEND"))

    # 3 unattributed equipment INSERTs
    for idx in range(3):
        parts.append(pair(0, "INSERT"))
        parts.append(pair(8, "M-PIPE"))
        parts.append(pair(2, "COOLING-TOWER-PAD"))
        parts.append(pair(10, 100.0 + idx * 120.0))
        parts.append(pair(20, 250.0))

    # MTEXT & TEXT notes (ordered intentionally out of Y order to test sorting)
    parts.append(pair(0, "TEXT"))
    parts.append(pair(8, "A-ANNO-TTLB"))
    parts.append(pair(10, 50.0))
    parts.append(pair(20, 100.0))
    parts.append(pair(1, "2. SLOPE PIPING \\S1#2; IN/FT"))

    parts.append(pair(0, "MTEXT"))
    parts.append(pair(8, "A-ANNO-TTLB"))
    parts.append(pair(10, 50.0))
    parts.append(pair(20, 400.0))
    parts.append(pair(1, "{\\fArial|b1;1. GENERAL NOTES:\\PALL HEADER PIPES %%c250 AT 45%%d %%p2mm}"))

    # 3 DIMENSIONs ("", "<>", "<> TYP.")
    dims = [
        ("M-PIPE", "", "300.0", 120.0, 180.0),
        ("M-PIPE", "<>", "450.5", 240.0, 180.0),
        ("M-PIPE", "<> TYP.", "12.5", 360.0, 180.0),
    ]
    for layer, explicit, measured, x, y in dims:
        parts.append(pair(0, "DIMENSION"))
        parts.append(pair(8, layer))
        parts.append(pair(10, x))
        parts.append(pair(20, y))
        parts.append(pair(1, explicit))
        parts.append(pair(42, measured))

    # 50 geometry entities (25 LINE + 25 LWPOLYLINE)
    for i in range(25):
        parts.append(pair(0, "LINE"))
        parts.append(pair(8, "M-PIPE"))
        parts.append(pair(10, float(i * 10)))
        parts.append(pair(20, 50.0))
        parts.append(pair(11, float(i * 10 + 100)))
        parts.append(pair(21, 150.0))

    for i in range(25):
        parts.append(pair(0, "LWPOLYLINE"))
        parts.append(pair(8, "S-GRID"))
        parts.append(pair(10, float(i * 20)))
        parts.append(pair(20, 10.0))
        parts.append(pair(10, float(i * 20)))
        parts.append(pair(20, 500.0))

    parts.append(pair(0, "ENDSEC"))
    parts.append(pair(0, "EOF"))
    return "".join(parts)


def make_superseded_sheet() -> str:
    parts = [
        pair(0, "SECTION"), pair(2, "HEADER"),
        pair(9, "$ACADVER"), pair(1, "AC1032"),
        pair(9, "$INSUNITS"), pair(70, 1),
        pair(0, "ENDSEC"),
        pair(0, "SECTION"), pair(2, "BLOCKS"),
        pair(0, "BLOCK"), pair(2, "REV_STAMP"), pair(8, "A-ANNO-REV"),
        pair(0, "TEXT"), pair(8, "A-ANNO-REV"),
        pair(10, 400.0), pair(20, 300.0),
        pair(1, "WATERMARK=SUPERSEDED"),
        pair(0, "ENDBLK"),
        pair(0, "ENDSEC"),
        pair(0, "SECTION"), pair(2, "ENTITIES"),
        pair(0, "INSERT"), pair(8, "A-ANNO-REV"), pair(2, "REV_STAMP"),
        pair(66, 1), pair(10, 400.0), pair(20, 300.0),
        pair(0, "ATTRIB"), pair(8, "A-ANNO-REV"), pair(2, "REV"), pair(1, "RevB"),
        pair(0, "ATTRIB"), pair(8, "A-ANNO-REV"), pair(2, "SHEET"), pair(1, "A-101"),
        pair(0, "SEQEND"),
        pair(0, "ENDSEC"),
        pair(0, "EOF"),
    ]
    return "".join(parts)


def generate_all(out_dir: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    mech = make_mechanical_plan()
    with open(os.path.join(out_dir, "mechanical_plan.dxf"), "w", encoding="utf-8") as f:
        f.write(mech)
    with open(os.path.join(out_dir, "extensionless_dxf"), "w", encoding="utf-8") as f:
        f.write(mech)
    with open(os.path.join(out_dir, "superseded_sheet.dxf"), "w", encoding="utf-8") as f:
        f.write(make_superseded_sheet())
    with open(os.path.join(out_dir, "binary_drawing.dxf"), "wb") as f:
        f.write(b"AutoCAD Binary DXF\r\n\x1a\x00\x00\x00SECTION\x00\xff\xfe\x01\x02")
    with open(os.path.join(out_dir, "proprietary.dwg"), "wb") as f:
        f.write(b"AC1027\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05")


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "/tmp/dxf_fixtures"
    generate_all(target)
    print(f"Generated synthetic DXF/DWG fixtures in {target}")
