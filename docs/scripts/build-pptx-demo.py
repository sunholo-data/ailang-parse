#!/usr/bin/env python3
"""Generate docs/assets/sample_consulting_tender.pptx — a visually polished,
100% valid 16:9 PowerPoint deck (opens cleanly in PowerPoint, Keynote, Google
Slides, and LibreOffice) designed for live Workbench demos and A/B tests.

Run with: .venv/bin/python docs/scripts/build-pptx-demo.py
"""
from __future__ import annotations

import io
import struct
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/assets/sample_consulting_tender.pptx"

NAVY = RGBColor(0x0F, 0x25, 0x47)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
SLATE = RGBColor(0x33, 0x41, 0x55)
MUTED = RGBColor(0x64, 0x74, 0x8B)
LIGHT_BG = RGBColor(0xF8, 0xFA, 0xFC)
ROW_ALT = RGBColor(0xF1, 0xF5, 0xF9)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
AMBER_BG = RGBColor(0xFE, 0xF3, 0xC7)
AMBER_TXT = RGBColor(0x92, 0x40, 0x0E)


def make_diagram_png(width: int = 540, height: int = 180) -> bytes:
    """Create a crisp 540x180 PNG architecture flow (3 connected tiers) using stdlib."""
    bg = (248, 250, 252)
    border = (29, 78, 216)
    fill_a = (219, 234, 254)
    fill_b = (209, 250, 229)
    fill_c = (254, 243, 199)
    arrow = (51, 65, 85)

    boxes = [
        (24, 34, 160, 146, fill_a),
        (202, 34, 338, 146, fill_b),
        (380, 34, 516, 146, fill_c),
    ]
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            r, g, b = bg
            for x1, y1, x2, y2, col in boxes:
                if x1 <= x <= x2 and y1 <= y <= y2:
                    if x - x1 < 2 or x2 - x < 2 or y - y1 < 2 or y2 - y < 2:
                        r, g, b = border
                    else:
                        r, g, b = col
                    break
            if 87 <= y <= 93 and ((162 <= x <= 200) or (340 <= x <= 378)):
                r, g, b = arrow
            raw.extend((r, g, b))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def add_header_bar(slide, kicker: str, title: str, slide_num: str, hidden: bool = False) -> None:
    # Subtle light background
    bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = LIGHT_BG
    bg.line.fill.background()

    # Top accent bar
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.14))
    bar.fill.solid()
    bar.fill.fore_color.rgb = AMBER_TXT if hidden else NAVY
    bar.line.fill.background()

    # Kicker
    kbox = slide.shapes.add_textbox(Inches(0.65), Inches(0.32), Inches(10.5), Inches(0.32))
    kp = kbox.text_frame.paragraphs[0]
    kr = kp.add_run()
    kr.text = kicker.upper()
    kr.font.size = Pt(11)
    kr.font.bold = True
    kr.font.color.rgb = AMBER_TXT if hidden else BLUE

    # Title placeholder-like box
    tbox = slide.shapes.add_textbox(Inches(0.65), Inches(0.64), Inches(11.8), Inches(0.75))
    tp = tbox.text_frame.paragraphs[0]
    tr = tp.add_run()
    tr.text = title
    tr.font.size = Pt(28)
    tr.font.bold = True
    tr.font.color.rgb = NAVY

    # Footer
    fbox = slide.shapes.add_textbox(Inches(0.65), Inches(7.02), Inches(12.0), Inches(0.32))
    fp = fbox.text_frame.paragraphs[0]
    fr = fp.add_run()
    fr.text = f"Nordic Strategy Advisory  ·  Nordic Rail Digital Transformation Tender  ·  {slide_num}"
    fr.font.size = Pt(10)
    fr.font.color.rgb = MUTED


def build_pptx(out_path: Path) -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    prs.core_properties.title = "Nordic Rail Digital Transformation — Winning Tender Proposal"
    prs.core_properties.author = "Nordic Strategy Advisory"
    blank = prs.slide_layouts[6]

    # ── Slide 1: Executive Summary ──
    s1 = prs.slides.add_slide(blank)
    add_header_bar(s1, "Public Sector Tender · Executive Summary", "Executive Summary: Nordic Rail Digital Core", "Slide 1 of 4")

    card = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.65), Inches(1.6), Inches(12.0), Inches(4.9))
    card.fill.solid()
    card.fill.fore_color.rgb = WHITE
    card.line.color.rgb = RGBColor(0xE2, 0xE8, 0xF0)

    body = s1.shapes.add_textbox(Inches(0.95), Inches(1.85), Inches(11.4), Inches(4.4))
    tf = body.text_frame
    tf.word_wrap = True

    p0 = tf.paragraphs[0]
    p0.level = 0
    p0.space_after = Pt(14)
    r1 = p0.add_run()
    r1.text = "Phased 18-month modernization delivering "
    r1.font.size = Pt(18)
    r1.font.color.rgb = SLATE
    r2 = p0.add_run()
    r2.text = "18% operating cost reduction"
    r2.font.size = Pt(18)
    r2.font.bold = True
    r2.font.color.rgb = NAVY
    r3 = p0.add_run()
    r3.text = " with zero unplanned downtime ("
    r3.font.size = Pt(18)
    r3.font.color.rgb = SLATE
    r4 = p0.add_run()
    r4.text = "EU Rail Interoperability Benchmark"
    r4.font.size = Pt(18)
    r4.font.underline = True
    r4.font.color.rgb = BLUE
    r4.hyperlink.address = "https://www.sunholo.com/ailang-parse/pptx-parsing.html"
    r5 = p0.add_run()
    r5.text = ")."
    r5.font.size = Pt(18)
    r5.font.color.rgb = SLATE

    for label, detail in [
        ("Wave 1 (Months 1–6):", "Telemetry ingestion and shadow-mode legacy ERP cutover"),
        ("Wave 2 (Months 7–18):", "Predictive maintenance rollout across 14 Nordic depots"),
        ("Governance:", "Fixed-fee milestone gates with 60 internal engineers trained"),
    ]:
        p = tf.add_paragraph()
        p.level = 1
        p.space_after = Pt(10)
        rl = p.add_run()
        rl.text = f"•  {label}\t"
        rl.font.size = Pt(16)
        rl.font.bold = True
        rl.font.color.rgb = NAVY
        rd = p.add_run()
        rd.text = detail
        rd.font.size = Pt(16)
        rd.font.color.rgb = SLATE

    s1.notes_slide.notes_text_frame.text = (
        "WIN FACTOR: Procurement scored this tender 92/100 on technical risk because "
        "Wave 1 ran parallel shadow-mode telemetry before retiring the mainframe. "
        "Reuse this exact phasing argument in future transport bids."
    )

    # ── Slide 2: Delivery Framework & Architecture (Visual flow + SmartArt XML + real PNG) ──
    s2 = prs.slides.add_slide(blank)
    add_header_bar(s2, "Methodology & Architecture", "Delivery Framework & Target Architecture", "Slide 2 of 4")

    stages = [
        ("1. Discover", "Audit depot sensors &\nregulatory SLA baselines"),
        ("2. Design", "Shadow-mode gateway,\nzero mainframe lock-in"),
        ("3. Deliver", "Phased rollout across\n14 Nordic depots"),
        ("4. Embed", "Handover runbooks &\ntrain 60 engineers"),
    ]
    for idx, (st_title, st_body) in enumerate(stages):
        left = Inches(0.65 + idx * 3.05)
        box = s2.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, Inches(1.65), Inches(2.85), Inches(1.75))
        box.fill.solid()
        box.fill.fore_color.rgb = NAVY if idx == 0 else WHITE
        box.line.color.rgb = BLUE
        stf = box.text_frame
        stf.word_wrap = True
        sp1 = stf.paragraphs[0]
        sp1.alignment = PP_ALIGN.CENTER
        sr1 = sp1.add_run()
        sr1.text = st_title
        sr1.font.size = Pt(16)
        sr1.font.bold = True
        sr1.font.color.rgb = WHITE if idx == 0 else NAVY
        sp2 = stf.add_paragraph()
        sp2.alignment = PP_ALIGN.CENTER
        sp2.space_before = Pt(6)
        sr2 = sp2.add_run()
        sr2.text = st_body
        sr2.font.size = Pt(12)
        sr2.font.color.rgb = LIGHT_BG if idx == 0 else SLATE

    # Real embedded PNG diagram with alt text
    png_bytes = make_diagram_png()
    pic = s2.shapes.add_picture(io.BytesIO(png_bytes), Inches(2.2), Inches(3.85), width=Inches(8.9))
    pic._element.nvPicPr.cNvPr.set(
        "descr",
        "Three-tier ingestion flow: Legacy Telemetry -> Validation Gateway -> Predictive Maintenance Lakehouse",
    )

    s2.notes_slide.notes_text_frame.text = (
        "Point out Stage 4 (training 60 internal engineers) — two competing bids proposed "
        "permanent managed-service lock-in, which disqualified them on public-sector sovereignty criteria."
    )

    # ── Slide 3: Commercial Pricing (merged colSpan + rowSpan table) + Native 2-Series Bar Chart ──
    s3 = prs.slides.add_slide(blank)
    add_header_bar(s3, "Commercial Proposal", "Commercial Pricing & 3-Year Savings Forecast", "Slide 3 of 4")

    tbl_shape = s3.shapes.add_table(4, 3, Inches(0.65), Inches(1.75), Inches(5.6), Inches(4.5))
    tbl = tbl_shape.table
    tbl.columns[0].width = Inches(2.8)
    tbl.columns[1].width = Inches(1.4)
    tbl.columns[2].width = Inches(1.4)

    # Merge: (0,0)-(1,0) rowSpan=2, and (0,1)-(0,2) colSpan=2
    tbl.cell(0, 0).merge(tbl.cell(1, 0))
    tbl.cell(0, 1).merge(tbl.cell(0, 2))

    table_data = [
        (0, 0, "Workstream", True, NAVY, WHITE),
        (0, 1, "Fixed Fee (€K)", True, NAVY, WHITE),
        (1, 1, "Wave 1", True, BLUE, WHITE),
        (1, 2, "Wave 2", True, BLUE, WHITE),
        (2, 0, "Architecture & Cutover", False, WHITE, SLATE),
        (2, 1, "480", False, WHITE, SLATE),
        (2, 2, "620", False, WHITE, SLATE),
        (3, 0, "Depot Rollout & Training", False, ROW_ALT, SLATE),
        (3, 1, "190", False, ROW_ALT, SLATE),
        (3, 2, "540", False, ROW_ALT, SLATE),
    ]
    for r, c, txt, is_bold, bg_c, fg_c in table_data:
        cell = tbl.cell(r, c)
        cell.fill.solid()
        cell.fill.fore_color.rgb = bg_c
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if c == 0 and r >= 2 else PP_ALIGN.CENTER
        run = p.add_run()
        run.text = txt
        run.font.size = Pt(14)
        run.font.bold = is_bold
        run.font.color.rgb = fg_c

    chart_data = CategoryChartData()
    chart_data.categories = ["Year 1", "Year 2", "Year 3"]
    chart_data.add_series("Conservative", (1.4, 3.8, 6.2))
    chart_data.add_series("Target Case", (2.1, 5.4, 8.9))
    chart_shape = s3.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(6.6), Inches(1.75), Inches(6.05), Inches(4.5), chart_data
    )
    chart = chart_shape.chart
    chart.has_title = True
    chart.chart_title.text_frame.text = "Projected Annual Client Savings (€M)"
    chart.has_legend = True

    s3.notes_slide.notes_text_frame.text = (
        "COMMERCIAL FLOOR: Total fixed fee €1.83M. Do not discount Wave 1 below €640K — "
        "margin floor is 34% blended."
    )

    # ── Slide 4: Hidden Backup Slide (show="0") ──
    s4 = prs.slides.add_slide(blank)
    s4._element.set("show", "0")
    add_header_bar(
        s4,
        "HIDDEN BACKUP SLIDE · INTERNAL ONLY",
        "Internal Post-Mortem: Competitor Comparison",
        "Slide 4 of 4 (Hidden)",
        hidden=True,
    )

    warn = s4.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.65), Inches(1.65), Inches(12.0), Inches(4.8))
    warn.fill.solid()
    warn.fill.fore_color.rgb = AMBER_BG
    warn.line.color.rgb = AMBER_TXT
    wtf = warn.text_frame
    wtf.word_wrap = True
    wp1 = wtf.paragraphs[0]
    wp1.space_after = Pt(14)
    wr1 = wp1.add_run()
    wr1.text = "Hidden backup slide — excluded from client presentation, retained for internal bid intelligence."
    wr1.font.size = Pt(17)
    wr1.font.bold = True
    wr1.font.color.rgb = AMBER_TXT

    wp2 = wtf.add_paragraph()
    wp2.space_after = Pt(12)
    wr2 = wp2.add_run()
    wr2.text = "•  Competitor B bid €2.15M with a 24-month timeline; Competitor C failed mandatory ISO 27001 depot audit."
    wr2.font.size = Pt(15)
    wr2.font.color.rgb = SLATE

    wp3 = wtf.add_paragraph()
    wr3 = wp3.add_run()
    wr3.text = "•  Attached financial model: CostModel.xlsx (embedded workbook placeholder retained by parser)."
    wr3.font.size = Pt(15)
    wr3.font.color.rgb = SLATE

    # Save valid python-pptx deck to buffer, then inject modern comment + SmartArt diagramData
    buf = io.BytesIO()
    prs.save(buf)
    buf.seek(0)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(buf, "r") as zin, zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)

            if item.filename == "[Content_Types].xml":
                text = data.decode("utf-8")
                additions = (
                    '<Override PartName="/ppt/authors.xml" ContentType="application/vnd.ms-powerpoint.authors+xml"/>'
                    '<Override PartName="/ppt/comments/modernComment_1.xml" ContentType="application/vnd.ms-powerpoint.comments+xml"/>'
                    '<Override PartName="/ppt/diagrams/data1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.diagramData+xml"/>'
                )
                data = text.replace("</Types>", additions + "</Types>").encode("utf-8")

            elif item.filename == "ppt/slides/_rels/slide1.xml.rels":
                text = data.decode("utf-8")
                rel = '<Relationship Id="rIdCm1" Type="http://schemas.microsoft.com/office/2018/8/relationships/modernComment" Target="../comments/modernComment_1.xml"/>'
                data = text.replace("</Relationships>", rel + "</Relationships>").encode("utf-8")

            elif item.filename == "ppt/slides/_rels/slide2.xml.rels":
                text = data.decode("utf-8")
                rel = '<Relationship Id="rIdDgm1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/diagramData" Target="../diagrams/data1.xml"/>'
                data = text.replace("</Relationships>", rel + "</Relationships>").encode("utf-8")

            zout.writestr(item, data)

        zout.writestr(
            "ppt/authors.xml",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p188:authorLst xmlns:p188="http://schemas.microsoft.com/office/powerpoint/2018/8/main">
  <p188:author id="{E1}" name="Elena Lindholm (Managing Partner)"/>
</p188:authorLst>""",
        )
        zout.writestr(
            "ppt/comments/modernComment_1.xml",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p188:cmLst xmlns:p188="http://schemas.microsoft.com/office/powerpoint/2018/8/main"
  xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p188:cm id="{C1}" authorId="{E1}" created="2026-11-27T14:20:00Z">
    <p188:txBody><a:p><a:r><a:t>Client CFO specifically praised the shadow-mode risk guarantee. Keep the 18% benchmark audited against 2025 Nordic actuals before citing in DACH tenders.</a:t></a:r></a:p></p188:txBody>
  </p188:cm>
</p188:cmLst>""",
        )
        zout.writestr(
            "ppt/diagrams/data1.xml",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<dgm:dataModel xmlns:dgm="http://schemas.openxmlformats.org/drawingml/2006/diagram"
  xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <dgm:ptLst>
    <dgm:pt modelId="0" type="doc"/>
    <dgm:pt modelId="1"><dgm:t><a:p><a:r><a:t>SmartArt Stage 1: Discover — Audit depot sensors and regulatory SLA baselines</a:t></a:r></a:p></dgm:t></dgm:pt>
    <dgm:pt modelId="2"><dgm:t><a:p><a:r><a:t>SmartArt Stage 2: Design — Shadow-mode validation gateway with zero mainframe lock-in</a:t></a:r></a:p></dgm:t></dgm:pt>
    <dgm:pt modelId="3"><dgm:t><a:p><a:r><a:t>SmartArt Stage 3: Deliver — Phased rollout across 14 Nordic maintenance depots</a:t></a:r></a:p></dgm:t></dgm:pt>
    <dgm:pt modelId="4"><dgm:t><a:p><a:r><a:t>SmartArt Stage 4: Embed — Handover runbooks and train 60 internal engineers</a:t></a:r></a:p></dgm:t></dgm:pt>
  </dgm:ptLst>
</dgm:dataModel>""",
        )

    print(f"Wrote {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    build_pptx(OUT)
