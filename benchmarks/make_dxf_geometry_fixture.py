r"""Write data/test_files/cad/geometry_sample.dxf with ezdxf (test-time only).

An invented drawing that exercises what `docparse --dxf-entities` reports and
the docparse writer never produces: bulged LWPOLYLINE segments in both
directions, an ARC, a POINT, rotated TEXT, an MTEXT longer than 250
characters (chunked over group 3) with a direction vector, an INSERT with
ATTRIBs, a HATCH (listed without geometry), and TEXT values with
backslashes, braces, leading spaces, \U+XXXX escapes and %% codes.

    uv run --no-project --with ezdxf python -I benchmarks/make_dxf_geometry_fixture.py OUT.dxf
"""

import sys

import ezdxf

doc = ezdxf.new("R2000", setup=False)
doc.header["$INSUNITS"] = 6
for name, color in [("OUTLINE", 7), ("SLOTS", 3), ("NOTES", 2), ("MARKS", 1)]:
    doc.layers.add(name, color=color)
blk = doc.blocks.new("TAGBOX")
blk.add_lwpolyline([(0, 0), (2, 0), (2, 1), (0, 1)], close=True)
blk.add_attdef("ID", (0.1, 0.1), dxfattribs={"height": 0.25})

msp = doc.modelspace()
msp.add_lwpolyline([(0, 0), (30, 0), (30, 20), (0, 20)], close=True, dxfattribs={"layer": "OUTLINE"})
# A 10 x 4 slot with semicircular ends, counter-clockwise, then clockwise.
msp.add_lwpolyline([(2, 2, 0), (12, 2, 1), (12, 6, 0), (2, 6, 1)], format="xyb", close=True,
                   dxfattribs={"layer": "SLOTS"})
msp.add_lwpolyline([(2, 14, 0), (12, 14, -1), (12, 10, 0), (2, 10, -1)], format="xyb", close=True,
                   dxfattribs={"layer": "SLOTS"})
# Mixed shallow bulges, closed and open.
msp.add_lwpolyline([(15, 2, 0.3), (25, 2, 0), (25, 8, -0.2), (15, 8, 0)], format="xyb", close=True,
                   dxfattribs={"layer": "SLOTS"})
msp.add_lwpolyline([(15, 12, 0.5), (20, 12, 0), (25, 15, 0)], format="xyb", dxfattribs={"layer": "SLOTS"})
msp.add_line((0, 0), (30, 20), dxfattribs={"layer": "MARKS"})
msp.add_circle((5, 17), 1.25, dxfattribs={"layer": "MARKS"})
msp.add_arc((20, 17), 2.5, 30, 160, dxfattribs={"layer": "MARKS"})
msp.add_point((29, 1), dxfattribs={"layer": "MARKS"})
msp.add_text("PLAN 1:100", dxfattribs={"layer": "NOTES", "height": 0.5, "rotation": 30}).set_placement((1, 21))
msp.add_text("  INDENTED NOTE", dxfattribs={"layer": "NOTES", "height": 0.35}).set_placement((1, 22))
msp.add_text("PATH C:\\DATA {REV}", dxfattribs={"layer": "NOTES", "height": 0.35}).set_placement((1, 23))
msp.add_text("TEMP 85\\U+00B0F %%p2 %%c50 100%%%", dxfattribs={"layer": "NOTES", "height": 0.35}).set_placement((1, 24))
mt = msp.add_mtext("GENERAL NOTES:\\P" + " ".join(f"{i}. ITEM TEXT FOR LINE {i}." for i in range(1, 16)),
                   dxfattribs={"layer": "NOTES", "char_height": 0.3, "width": 12})
mt.dxf.insert = (32, 20)
mt.dxf.text_direction = (0, 1, 0)
ref = msp.add_blockref("TAGBOX", (26, 18), dxfattribs={"layer": "MARKS", "rotation": 45})
ref.add_auto_attribs({"ID": "T-1"})
hatch = msp.add_hatch(color=5, dxfattribs={"layer": "OUTLINE"})
hatch.paths.add_polyline_path([(26, 2), (29, 2), (29, 5), (26, 5)], is_closed=True)
doc.saveas(sys.argv[1])
