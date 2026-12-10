"""End-to-end PPTX integrity check on a synthetic consulting-style deck.

Builds a self-contained PPTX in a temporary directory exercising:
  Slide 1 (active):
    - title placeholder
    - bold + external hyperlink run
    - nested bullet (a:pPr lvl="1")
    - tab run (<a:tab/>)
    - OMML equation (<mc:AlternateContent><mc:Choice><a14:m><m:oMath>)
    - merged table (colSpan=2, rowSpan=2, bold cell text)
    - SmartArt diagram (ppt/diagrams/data1.xml, filtering pres/doc nodes)
    - native Bar Chart (ppt/charts/chart1.xml, title + 2 series)
    - speaker notes (ppt/notesSlides/notesSlide1.xml)
    - modern comment (ppt/comments/modernComment_1.xml + ppt/authors.xml)
  Slide 2 (hidden, <p:sld show="0">):
    - backup appendix slide marked Hidden

Runs ./bin/docparse with output directed to a temp directory and asserts every
feature is extracted cleanly.

A second synthetic deck covers what lives OUTSIDE the slide XML:
  Slide 1: a native chart whose workbook (ppt/embeddings/*.xlsx, linked from
           ppt/charts/_rels/chart1.xml.rels) holds a workbook-only cell; the
           same workbook also linked from the slide (parsed once); an OLE
           .docx on the slide; an OLE .bin (not OOXML: ignored).
  Slide 2: a <p:pic> image, plus a second media entry no slide references.
It asserts the embedded packages land inside slide 1 as
SectionBlock{kind:"embedded"}, their temp files are removed, and under
describe (ailang --ai-stub, no credentials) the slide image is resolved and
described IN PLACE while only the unreferenced image is appended — the
pre-fix orchestrator appended every ppt/media entry after the last slide and
left the slide's own image undescribed.

Finally, data/test_files/challenge/challenge_pptx_procurement_tender.pptx (a
fictional procurement-tender evaluation deck) is checked end to end across
its eight layers: slide text + workflow shapes, merged table, native chart,
the chart's embedded workbook (workbook-only FC-8321), all seven speaker
notes, both reviewer comments, the hidden appendix slide, and the Slide 5
PNG anchored in its slide with no trailing duplicate under describe.

Exits 0 on pass, non-zero on failure.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

CONTENT_TYPES_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
  <Override PartName="/ppt/slides/slide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>
  <Override PartName="/ppt/slides/slide2.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>
  <Override PartName="/ppt/notesSlides/notesSlide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>
  <Override PartName="/ppt/diagrams/data1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.diagramData+xml"/>
  <Override PartName="/ppt/charts/chart1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>
  <Override PartName="/ppt/comments/modernComment_1.xml" ContentType="application/vnd.ms-powerpoint.comments+xml"/>
  <Override PartName="/ppt/authors.xml" ContentType="application/vnd.ms-powerpoint.authors+xml"/>
</Types>
"""

ROOT_RELS_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>
</Relationships>
"""

PRESENTATION_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
                xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <p:sldIdLst>
    <p:sldId id="256" r:id="rId1"/>
    <p:sldId id="257" r:id="rId2"/>
  </p:sldIdLst>
</p:presentation>
"""

PRESENTATION_RELS_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide2.xml"/>
  <Relationship Id="rId3" Type="http://schemas.microsoft.com/office/2018/10/relationships/authors" Target="authors.xml"/>
</Relationships>
"""

SLIDE1_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
       xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
       xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
       xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"
       xmlns:a14="http://schemas.microsoft.com/office/drawing/2010/main"
       xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">
  <p:cSld>
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr/>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
        <p:txBody>
          <a:bodyPr/>
          <a:p><a:r><a:t>Q3 Strategy Review</a:t></a:r></a:p>
        </p:txBody>
      </p:sp>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="3" name="Body"/><p:cNvSpPr/><p:nvPr><p:ph type="body"/></p:nvPr></p:nvSpPr>
        <p:txBody>
          <a:bodyPr/>
          <a:p>
            <a:r><a:t>See </a:t></a:r>
            <a:r>
              <a:rPr b="1"><a:hlinkClick r:id="rIdLink1"/></a:rPr>
              <a:t>Executive Summary</a:t>
            </a:r>
          </a:p>
          <a:p>
            <a:pPr lvl="1"/>
            <a:r><a:t>EMEA expansion target</a:t></a:r>
          </a:p>
          <a:p>
            <a:r><a:t>Metric</a:t></a:r>
            <a:tab/>
            <a:r><a:t>Target</a:t></a:r>
          </a:p>
          <a:p>
            <a:r><a:t>Formula: </a:t></a:r>
            <mc:AlternateContent>
              <mc:Choice Requires="a14">
                <a14:m>
                  <m:oMath>
                    <m:r><m:t>ROI</m:t></m:r>
                    <m:r><m:t>=</m:t></m:r>
                    <m:f>
                      <m:num><m:r><m:t>Gain</m:t></m:r></m:num>
                      <m:den><m:r><m:t>Cost</m:t></m:r></m:den>
                    </m:f>
                  </m:oMath>
                </a14:m>
              </mc:Choice>
              <mc:Fallback>
                <a:r><a:t>ROI fallback</a:t></a:r>
              </mc:Fallback>
            </mc:AlternateContent>
          </a:p>
        </p:txBody>
      </p:sp>
      <p:graphicFrame>
        <p:nvGraphicFramePr><p:cNvPr id="4" name="Table"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr>
        <a:graphic>
          <a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">
            <a:tbl>
              <a:tr h="370840">
                <a:tc gridSpan="2" rowSpan="2">
                  <a:txBody><a:bodyPr/><a:p><a:r><a:rPr b="1"/><a:t>Region Summary</a:t></a:r></a:p></a:txBody>
                </a:tc>
                <a:tc hMerge="1" rowSpan="2"><a:txBody><a:bodyPr/><a:p/></a:txBody></a:tc>
                <a:tc><a:txBody><a:bodyPr/><a:p><a:r><a:t>Notes</a:t></a:r></a:p></a:txBody></a:tc>
              </a:tr>
              <a:tr h="370840">
                <a:tc gridSpan="2" vMerge="1"><a:txBody><a:bodyPr/><a:p/></a:txBody></a:tc>
                <a:tc hMerge="1" vMerge="1"><a:txBody><a:bodyPr/><a:p/></a:txBody></a:tc>
                <a:tc><a:txBody><a:bodyPr/><a:p><a:r><a:t>On track</a:t></a:r></a:p></a:txBody></a:tc>
              </a:tr>
              <a:tr h="370840">
                <a:tc><a:txBody><a:bodyPr/><a:p><a:r><a:t>EMEA</a:t></a:r></a:p></a:txBody></a:tc>
                <a:tc><a:txBody><a:bodyPr/><a:p><a:r><a:t>120M</a:t></a:r></a:p></a:txBody></a:tc>
                <a:tc><a:txBody><a:bodyPr/><a:p><a:r><a:t>Exceeded</a:t></a:r></a:p></a:txBody></a:tc>
              </a:tr>
            </a:tbl>
          </a:graphicData>
        </a:graphic>
      </p:graphicFrame>
    </p:spTree>
  </p:cSld>
</p:sld>
"""

SLIDE1_RELS_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rIdLink1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://example.com/q3-summary" TargetMode="External"/>
  <Relationship Id="rIdDiag1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/diagramData" Target="../diagrams/data1.xml"/>
  <Relationship Id="rIdChart1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart1.xml"/>
  <Relationship Id="rIdNotes1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide" Target="../notesSlides/notesSlide1.xml"/>
  <Relationship Id="rIdComm1" Type="http://schemas.microsoft.com/office/2018/8/relationships/modernComment" Target="../comments/modernComment_1.xml"/>
</Relationships>
"""

DIAGRAM1_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<dgm:dataModel xmlns:dgm="http://schemas.openxmlformats.org/drawingml/2006/diagram"
               xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <dgm:ptLst>
    <dgm:pt modelId="0" type="doc"/>
    <dgm:pt modelId="1"><dgm:t><a:p><a:r><a:t>Discover</a:t></a:r></a:p></dgm:t></dgm:pt>
    <dgm:pt modelId="2" type="pres"><dgm:t><a:p><a:r><a:t>DuplicatePres</a:t></a:r></a:p></dgm:t></dgm:pt>
    <dgm:pt modelId="3"><dgm:t><a:p><a:r><a:t>Deliver</a:t></a:r></a:p></dgm:t></dgm:pt>
  </dgm:ptLst>
</dgm:dataModel>
"""

CHART1_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"
              xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <c:chart>
    <c:title>
      <c:tx><c:rich><a:bodyPr/><a:p><a:r><a:t>Quarterly Revenue</a:t></a:r></a:p></c:rich></c:tx>
    </c:title>
    <c:plotArea>
      <c:barChart>
        <c:ser>
          <c:idx val="0"/><c:order val="0"/>
          <c:tx><c:strRef><c:strCache><c:pt idx="0"><c:v>2025</c:v></c:pt></c:strCache></c:strRef></c:tx>
          <c:cat><c:strRef><c:strCache><c:pt idx="0"><c:v>Q1</c:v></c:pt><c:pt idx="1"><c:v>Q2</c:v></c:pt></c:strCache></c:strRef></c:cat>
          <c:val><c:numRef><c:numCache><c:pt idx="0"><c:v>10.5</c:v></c:pt><c:pt idx="1"><c:v>12.0</c:v></c:pt></c:numCache></c:numRef></c:val>
        </c:ser>
        <c:ser>
          <c:idx val="1"/><c:order val="1"/>
          <c:tx><c:strRef><c:strCache><c:pt idx="0"><c:v>2026</c:v></c:pt></c:strCache></c:strRef></c:tx>
          <c:cat><c:strRef><c:strCache><c:pt idx="0"><c:v>Q1</c:v></c:pt><c:pt idx="1"><c:v>Q2</c:v></c:pt></c:strCache></c:strRef></c:cat>
          <c:val><c:numRef><c:numCache><c:pt idx="0"><c:v>14.2</c:v></c:pt><c:pt idx="1"><c:v>16.8</c:v></c:pt></c:numCache></c:numRef></c:val>
        </c:ser>
      </c:barChart>
    </c:plotArea>
  </c:chart>
</c:chartSpace>
"""

NOTES1_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:notes xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
         xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p:cSld>
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr/>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="2" name="Notes"/><p:cNvSpPr/><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>
        <p:txBody>
          <a:bodyPr/>
          <a:p><a:r><a:t>Highlight the EMEA acceleration during Q&amp;A.</a:t></a:r></a:p>
        </p:txBody>
      </p:sp>
    </p:spTree>
  </p:cSld>
</p:notes>
"""

AUTHORS_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p188:authorLst xmlns:p188="http://schemas.microsoft.com/office/powerpoint/2018/8/main">
  <p188:author id="{A0000001-0000-0000-0000-000000000001}" name="Priya Sharma" initials="PS"/>
</p188:authorLst>
"""

MODERN_COMMENT1_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p188:cmLst xmlns:p188="http://schemas.microsoft.com/office/powerpoint/2018/8/main"
            xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p188:cm id="{C0000001-0000-0000-0000-000000000001}"
           authorId="{A0000001-0000-0000-0000-000000000001}"
           created="2026-09-01T09:00:00Z">
    <p188:txBody>
      <a:bodyPr/>
      <a:p><a:r><a:t>Confirm Q2 margin figures with FP&amp;A.</a:t></a:r></a:p>
    </p188:txBody>
  </p188:cm>
</p188:cmLst>
"""

SLIDE2_HIDDEN_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
       xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
       show="0">
  <p:cSld>
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr/>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
        <p:txBody>
          <a:bodyPr/>
          <a:p><a:r><a:t>Appendix: Methodology</a:t></a:r></a:p>
        </p:txBody>
      </p:sp>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="3" name="Body"/><p:cNvSpPr/><p:nvPr><p:ph type="body"/></p:nvPr></p:nvSpPr>
        <p:txBody>
          <a:bodyPr/>
          <a:p><a:r><a:t>Backup sensitivity assumptions.</a:t></a:r></a:p>
        </p:txBody>
      </p:sp>
    </p:spTree>
  </p:cSld>
</p:sld>
"""


def build_synthetic_pptx(dest: Path) -> None:
    parts = {
        "[Content_Types].xml": CONTENT_TYPES_XML,
        "_rels/.rels": ROOT_RELS_XML,
        "ppt/presentation.xml": PRESENTATION_XML,
        "ppt/_rels/presentation.xml.rels": PRESENTATION_RELS_XML,
        "ppt/slides/slide1.xml": SLIDE1_XML,
        "ppt/slides/_rels/slide1.xml.rels": SLIDE1_RELS_XML,
        "ppt/slides/slide2.xml": SLIDE2_HIDDEN_XML,
        "ppt/diagrams/data1.xml": DIAGRAM1_XML,
        "ppt/charts/chart1.xml": CHART1_XML,
        "ppt/notesSlides/notesSlide1.xml": NOTES1_XML,
        "ppt/authors.xml": AUTHORS_XML,
        "ppt/comments/modernComment_1.xml": MODERN_COMMENT1_XML,
    }
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in parts.items():
            zf.writestr(name, content)


def cell_text(cell) -> str:
    return cell if isinstance(cell, str) else cell.get("text", "")


def check_blocks(blocks: list[dict]) -> list[str]:
    errors: list[str] = []

    slides = [b for b in blocks if b.get("type") == "section" and b.get("kind") == "slide"]
    if len(slides) != 2:
        return [f"expected 2 slide sections, got {len(slides)}"]

    s1_blocks = slides[0].get("blocks", [])

    # 1. Slide 1 title
    if not any(b.get("type") == "heading" and b.get("level") == 1 and b.get("text") == "Q3 Strategy Review" for b in s1_blocks):
        errors.append("slide 1: missing level-1 title heading 'Q3 Strategy Review'")

    # 2. Bold + hyperlink run
    link_block = next((b for b in s1_blocks if b.get("type") == "text" and "Executive Summary" in b.get("text", "")), None)
    if link_block is None:
        errors.append("slide 1: missing bold+hyperlink text block 'Executive Summary'")
    else:
        runs = link_block.get("runs", [])
        if not any(
            r.get("text") == "Executive Summary"
            and r.get("bold") is True
            and r.get("href") == "https://example.com/q3-summary"
            for r in runs
        ):
            errors.append(f"slide 1: missing bold+href run on 'Executive Summary' (runs={runs!r})")

    # 3. Nested bullet (lvl="1")
    if not any(b.get("type") == "text" and b.get("text") == "EMEA expansion target" and b.get("level") == 1 for b in s1_blocks):
        errors.append("slide 1: missing nested bullet 'EMEA expansion target' with level=1")

    # 4. Tab run (<a:tab/>)
    if not any(b.get("type") == "text" and b.get("text") == "Metric\tTarget" for b in s1_blocks):
        tab_candidates = [b.get("text") for b in s1_blocks if "Metric" in b.get("text", "")]
        errors.append(f"slide 1: missing <a:tab/> text 'Metric\\tTarget' (found={tab_candidates!r})")

    # 5. OMML equation (<mc:AlternateContent><mc:Choice><a14:m><m:oMath>)
    if not any(b.get("type") == "text" and "ROI=(Gain)/(Cost)" in b.get("text", "") for b in s1_blocks):
        eq_candidates = [b.get("text") for b in s1_blocks if "Formula" in b.get("text", "") or "ROI" in b.get("text", "")]
        errors.append(f"slide 1: missing OMML equation 'ROI=(Gain)/(Cost)' (found={eq_candidates!r})")

    # 6. Merged table (colSpan=2, rowSpan=2, bold cell text)
    tables = [b for b in s1_blocks if b.get("type") == "table"]
    merged_tbl = next(
        (t for t in tables if t.get("headers") and cell_text(t["headers"][0]) == "Region Summary"),
        None,
    )
    if merged_tbl is None:
        errors.append("slide 1: missing merged table with header 'Region Summary'")
    else:
        h0 = merged_tbl["headers"][0]
        if not isinstance(h0, dict) or h0.get("colSpan") != 2 or h0.get("rowSpan") != 2:
            errors.append(f"slide 1: merged header cell expected colSpan=2,rowSpan=2, got {h0!r}")
        elif not any(r.get("text") == "Region Summary" and r.get("bold") is True for r in h0.get("runs", [])):
            errors.append(f"slide 1: merged header cell missing bold run (cell={h0!r})")

    # 7. SmartArt diagram (ppt/diagrams/data1.xml)
    smartart_texts = [b.get("text") for b in s1_blocks if b.get("type") == "text" and b.get("style") == "smartart"]
    for want in ("Discover", "Deliver"):
        if want not in smartart_texts:
            errors.append(f"slide 1: missing SmartArt block {want!r} (got={smartart_texts!r})")
    if "DuplicatePres" in smartart_texts:
        errors.append("slide 1: SmartArt included layout/pres node 'DuplicatePres'")

    # 8. Native Bar Chart (ppt/charts/chart1.xml)
    if not any(b.get("type") == "text" and b.get("style") == "chart-title" and b.get("text") == "Quarterly Revenue" for b in s1_blocks):
        errors.append("slide 1: missing chart-title block 'Quarterly Revenue'")
    chart_tbl = next(
        (t for t in tables if [cell_text(c) for c in t.get("headers", [])] == ["Category", "2025", "2026"]),
        None,
    )
    if chart_tbl is None:
        errors.append("slide 1: missing bar chart data table with headers ['Category', '2025', '2026']")
    else:
        got_rows = [[cell_text(c) for c in row] for row in chart_tbl.get("rows", [])]
        want_rows = [["Q1", "10.5", "14.2"], ["Q2", "12.0", "16.8"]]
        if got_rows != want_rows:
            errors.append(f"slide 1: chart rows mismatch: expected {want_rows!r}, got {got_rows!r}")

    # 9. Speaker notes
    notes = [b for b in blocks if b.get("type") == "section" and b.get("kind") == "notes" and b.get("name") == "Slide 1"]
    if not notes or not any("Highlight the EMEA acceleration during Q&A." in b.get("text", "") for b in notes[0].get("blocks", [])):
        errors.append("slide 1: missing speaker notes section for Slide 1")

    # 10. Modern comment
    comments = [b for b in blocks if b.get("type") == "comment"]
    if not any(
        c.get("author") == "Priya Sharma"
        and c.get("text") == "Confirm Q2 margin figures with FP&A."
        for c in comments
    ):
        errors.append(f"slide 1: missing modern comment by 'Priya Sharma' (got={comments!r})")

    # 11. Slide 2 (hidden, <p:sld show="0">)
    s2 = slides[1]
    s2_texts = [b.get("text", "") for b in s2.get("blocks", [])]
    if "Appendix: Methodology" not in s2_texts or "Backup sensitivity assumptions." not in s2_texts:
        errors.append(f"slide 2: missing appendix content (got={s2_texts!r})")
    if s2.get("name") != "Hidden":
        errors.append(f"slide 2: expected hidden slide section name=='Hidden', got {s2.get('name')!r}")

    return errors


# ---------------------------------------------------------------------------
# Embedded packages + in-place images (synthetic)
# ---------------------------------------------------------------------------

REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
WORKBOOK_ONLY = "Workbook-only reference: WB-ONLY-5521."
DOCX_ONLY = "Embedded memo reference: DOCX-ONLY-7310."


def build_zip(parts: dict[str, bytes | str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in parts.items():
            zf.writestr(name, content)
    return buf.getvalue()


def png_bytes(rgb: tuple[int, int, int]) -> bytes:
    """A valid 2x2 PNG of one colour (distinct colours -> distinct bytes)."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(rgb) * 2 for _ in range(2))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def embedded_xlsx() -> bytes:
    rows = [("A1", "Quarter", "B1", "Plan"), ("A2", "Q1", "B2", None), ("A3", "Q2", "B3", None)]
    cells = []
    for i, (a, at, b, _) in enumerate(rows, start=1):
        bcell = f'<c r="{b}" t="inlineStr"><is><t>Plan</t></is></c>' if i == 1 else f'<c r="{b}"><v>{10 * i}</v></c>'
        cells.append(f'<row r="{i}"><c r="{a}" t="inlineStr"><is><t>{at}</t></is></c>{bcell}</row>')
    cells.append(f'<row r="5"><c r="A5" t="inlineStr"><is><t>{WORKBOOK_ONLY}</t></is></c></row>')
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             f'<sheetData>{"".join(cells)}</sheetData></worksheet>')
    return build_zip({
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
        "_rels/.rels": f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="{REL}"><sheets><sheet name="ChartData" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{REL}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": sheet,
    })


def embedded_docx() -> bytes:
    return build_zip({
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>{DOCX_ONLY}</w:t></w:r></w:p></w:body></w:document>',
    })


SLIDE_IMG = png_bytes((20, 120, 200))
UNREFERENCED_IMG = png_bytes((200, 40, 40))

P_NS = ('xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        f'xmlns:r="{REL}"')

EMB_SLIDE1_XML = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld {P_NS}><p:cSld><p:spTree>
  <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>
  <p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
    <p:txBody><a:bodyPr/><a:p><a:r><a:t>Embedded data</a:t></a:r></a:p></p:txBody></p:sp>
  <p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="3" name="Chart"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr>
    <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart">
      <c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" r:id="rId2"/>
    </a:graphicData></a:graphic></p:graphicFrame>
  <p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="4" name="Memo"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr>
    <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/presentationml/2006/ole">
      <p:oleObj name="Memo" progId="Word.Document.12" r:id="rId5"><p:embed/></p:oleObj>
    </a:graphicData></a:graphic></p:graphicFrame>
</p:spTree></p:cSld></p:sld>
"""

EMB_SLIDE1_RELS_XML = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId2" Type="{REL}/chart" Target="../charts/chart1.xml"/>
  <Relationship Id="rId3" Type="{REL}/package" Target="../embeddings/Microsoft_Excel_Worksheet.xlsx"/>
  <Relationship Id="rId4" Type="{REL}/oleObject" Target="../embeddings/oleObject1.bin"/>
  <Relationship Id="rId5" Type="{REL}/package" Target="../embeddings/Microsoft_Word_Document.docx"/>
</Relationships>
"""

EMB_CHART_RELS_XML = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="{REL}/package" Target="../embeddings/Microsoft_Excel_Worksheet.xlsx"/>
</Relationships>
"""

EMB_SLIDE2_XML = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld {P_NS}><p:cSld><p:spTree>
  <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>
  <p:sp><p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
    <p:txBody><a:bodyPr/><a:p><a:r><a:t>Results image</a:t></a:r></a:p></p:txBody></p:sp>
  <p:pic><p:nvPicPr><p:cNvPr id="3" name="Picture" descr="Synthetic results chart"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr>
    <p:blipFill><a:blip r:embed="rId2"/></p:blipFill><p:spPr/></p:pic>
</p:spTree></p:cSld></p:sld>
"""

EMB_SLIDE2_RELS_XML = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId2" Type="{REL}/image" Target="../media/image1.png"/>
</Relationships>
"""


def build_embedded_pptx(dest: Path) -> None:
    pres = PRESENTATION_XML  # two slides, rId1/rId2
    parts: dict[str, bytes | str] = {
        "[Content_Types].xml": CONTENT_TYPES_XML.replace(
            '<Default Extension="xml" ContentType="application/xml"/>',
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Default Extension="png" ContentType="image/png"/>'
            '<Default Extension="bin" ContentType="application/vnd.openxmlformats-officedocument.oleObject"/>'
            '<Default Extension="xlsx" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"/>'
            '<Default Extension="docx" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document"/>'),
        "_rels/.rels": ROOT_RELS_XML,
        "ppt/presentation.xml": pres,
        "ppt/_rels/presentation.xml.rels": PRESENTATION_RELS_XML,
        "ppt/slides/slide1.xml": EMB_SLIDE1_XML,
        "ppt/slides/_rels/slide1.xml.rels": EMB_SLIDE1_RELS_XML,
        "ppt/slides/slide2.xml": EMB_SLIDE2_XML,
        "ppt/slides/_rels/slide2.xml.rels": EMB_SLIDE2_RELS_XML,
        "ppt/charts/chart1.xml": CHART1_XML,
        "ppt/charts/_rels/chart1.xml.rels": EMB_CHART_RELS_XML,
        "ppt/embeddings/Microsoft_Excel_Worksheet.xlsx": embedded_xlsx(),
        "ppt/embeddings/Microsoft_Word_Document.docx": embedded_docx(),
        "ppt/embeddings/oleObject1.bin": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 504,
        "ppt/media/image1.png": SLIDE_IMG,
        "ppt/media/image2.png": UNREFERENCED_IMG,
    }
    dest.write_bytes(build_zip(parts))


def walk(blocks: list[dict]):
    for b in blocks:
        yield b
        if b.get("type") == "section":
            yield from walk(b.get("blocks", []))


def all_text(blocks: list[dict]) -> str:
    out = []
    for b in walk(blocks):
        if b.get("text"):
            out.append(b["text"])
        if b.get("type") == "table":
            for row in [b.get("headers", [])] + b.get("rows", []):
                out.extend(cell_text(c) for c in row)
    return "\n".join(out)


def sections(blocks: list[dict], kind: str) -> list[dict]:
    return [b for b in blocks if b.get("type") == "section" and b.get("kind") == kind]


def embedded_in(section: dict) -> list[dict]:
    return sections(section.get("blocks", []), "embedded")


def img_sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_embedded_deterministic(blocks: list[dict], pptx_path: Path) -> list[str]:
    errors: list[str] = []
    slides = sections(blocks, "slide")
    if len(slides) != 2:
        return [f"embedded deck: expected 2 slide sections, got {len(slides)}"]
    emb = embedded_in(slides[0])
    names = [e.get("name") for e in emb]
    # E1: the chart's workbook, once although the chart AND the slide link it
    if names.count("Microsoft_Excel_Worksheet.xlsx") != 1:
        errors.append(f"embedded deck slide 1: expected the workbook exactly once, got sections {names!r}")
    wb = next((e for e in emb if e.get("name") == "Microsoft_Excel_Worksheet.xlsx"), None)
    if wb is not None:
        if WORKBOOK_ONLY not in all_text(wb.get("blocks", [])):
            errors.append("embedded deck slide 1: workbook-only cell WB-ONLY-5521 missing from the embedded workbook")
        if not sections(wb.get("blocks", []), "sheet") or sections(wb["blocks"], "sheet")[0].get("name") != "ChartData":
            errors.append("embedded deck slide 1: embedded workbook should carry its sheet section 'ChartData'")
    # E2: the OLE .docx on the slide
    doc = next((e for e in emb if e.get("name") == "Microsoft_Word_Document.docx"), None)
    if doc is None or DOCX_ONLY not in all_text(doc.get("blocks", [])):
        errors.append(f"embedded deck slide 1: missing embedded .docx with {DOCX_ONLY!r} (sections={names!r})")
    # E3: a binary OLE payload is not an OOXML package
    if any(n and n.endswith(".bin") for n in names):
        errors.append("embedded deck slide 1: oleObject1.bin parsed as an embedded package")
    # E4: chart data table first, the workbook behind it after
    s1 = slides[0].get("blocks", [])
    kinds = [("chart" if b.get("type") == "table" else b.get("name")) for b in s1
             if b.get("type") == "table" or (b.get("type") == "section" and b.get("kind") == "embedded")]
    if kinds[:2] != ["chart", "Microsoft_Excel_Worksheet.xlsx"]:
        errors.append(f"embedded deck slide 1: expected chart table then its workbook, got {kinds!r}")
    if embedded_in(slides[1]):
        errors.append("embedded deck slide 2: has embedded sections it does not link")
    # E5: temp copies removed
    prefix = f"docparse-embed-{hashlib.sha256(str(pptx_path).encode()).hexdigest()[:16]}-"
    tmp = Path("/tmp/docparse-embedded")
    leftovers = [p.name for p in tmp.iterdir() if p.name.startswith(prefix)] if tmp.exists() else []
    if leftovers:
        errors.append(f"embedded deck: temp copies not removed: {leftovers!r}")
    # E6: deterministic image stays inline on slide 2, nothing appended
    img = [b for b in slides[1].get("blocks", []) if b.get("type") == "image"]
    if len(img) != 1 or img[0].get("title") != "ppt/media/image1.png":
        errors.append(f"embedded deck slide 2: expected one inline image titled ppt/media/image1.png, got {img!r}")
    if any(b.get("type") == "image" for b in blocks):
        errors.append("embedded deck: deterministic parse appended a top-level image")
    return errors


def check_embedded_describe(det: list[dict], desc: dict) -> list[str]:
    errors: list[str] = []
    blocks = desc["document"]["blocks"]
    top_images = [b for b in blocks if b.get("type") == "image"]
    # D1: only the media no slide references is appended — exactly once
    if len(blocks) != len(det) + 1 or len(top_images) != 1:
        errors.append(f"embedded deck describe: expected {len(det)} blocks + 1 unreferenced image, "
                      f"got {len(blocks)} blocks with {len(top_images)} top-level images")
    elif img_sha(UNREFERENCED_IMG) not in (top_images[0].get("src") or ""):
        errors.append(f"embedded deck describe: appended image is not the unreferenced one: {top_images[0]!r}")
    if any(img_sha(SLIDE_IMG) in (b.get("src") or "") for b in top_images):
        errors.append("embedded deck describe: the slide's own image was appended again after the last slide")
    # D2: the slide image is resolved and described where it stands
    slides = sections(blocks, "slide")
    img = [b for b in slides[1].get("blocks", []) if b.get("type") == "image"] if len(slides) == 2 else []
    if len(img) != 1:
        errors.append(f"embedded deck describe: slide 2 should keep exactly one image, got {img!r}")
    else:
        if img_sha(SLIDE_IMG) not in (img[0].get("src") or ""):
            errors.append(f"embedded deck describe: slide 2 image not resolved in place (src={img[0].get('src')!r})")
        if img[0].get("title") != "ppt/media/image1.png":
            errors.append("embedded deck describe: slide 2 image lost its ZIP-path title")
        if img[0].get("description") == "Synthetic results chart":
            errors.append("embedded deck describe: slide 2 image was not described (still its alt text)")
    if desc.get("aiCallsUsed") != 2:
        errors.append(f"embedded deck describe: expected 2 AI calls (slide image + unreferenced image), got {desc.get('aiCallsUsed')}")
    return errors


# ---------------------------------------------------------------------------
# End-to-end: the procurement-tender challenge deck (eight layers)
# ---------------------------------------------------------------------------

TENDER = REPO / "data/test_files/challenge/challenge_pptx_procurement_tender.pptx"


def check_tender(blocks: list[dict]) -> list[str]:
    errors: list[str] = []
    slides = sections(blocks, "slide")
    if len(blocks) != 16 or len(slides) != 7:
        return [f"tender: expected 16 top-level blocks / 7 slides, got {len(blocks)} / {len(slides)}"]
    texts = lambda s: [b.get("text", "") for b in s.get("blocks", []) if b.get("type") == "text"]

    # 1. visible slide text and the slide 6 workflow shapes/arrows
    s6 = texts(slides[5])
    for want in ("Receive tender", "Security review", "Award approval", "Remediation and retest"):
        if want not in s6:
            errors.append(f"tender layer 1: slide 6 missing workflow shape {want!r}")
    if not any("PASS" in t for t in s6) or not any("FAIL" in t for t in s6):
        errors.append(f"tender layer 1: slide 6 missing PASS/FAIL connectors (got {s6!r})")
    if "Maximum authorized budget: DKK 4.25m" not in texts(slides[1]):
        errors.append("tender layer 1: slide 2 body text missing")

    # 2. slide 3 merged evaluation table
    tbl = next((b for b in slides[2].get("blocks", []) if b.get("type") == "table"), None)
    if tbl is None:
        errors.append("tender layer 2: slide 3 table missing")
    else:
        hdr = tbl.get("headers", [])
        spans = [(cell_text(c), c.get("colSpan")) for c in hdr if isinstance(c, dict) and c.get("colSpan", 1) > 1]
        if spans != [("Atlas", 2), ("Boreal", 2), ("Cedar", 2)] or len(hdr) != 8 or len(tbl.get("rows", [])) != 7:
            errors.append(f"tender layer 2: expected 8-column header with Atlas/Boreal/Cedar spanning 2 and 7 rows, got spans={spans!r} rows={len(tbl.get('rows', []))}")
        rows = {cell_text(r[0]): [cell_text(c) for c in r] for r in tbl.get("rows", [])}
        if rows.get("Total", [])[3::2] != ["81.90", "85.20", "80.10"]:
            errors.append(f"tender layer 2: weighted totals wrong: {rows.get('Total')!r}")
        if rows.get("Price (DKK m)", [])[2::2] != ["4.35", "4.10", "3.95"]:
            errors.append(f"tender layer 2: prices wrong: {rows.get('Price (DKK m)')!r}")

    # 3. slide 4 native bar chart (cached series)
    s4 = slides[3].get("blocks", [])
    chart = next((b for b in s4 if b.get("type") == "table"), None)
    want_rows = [["Q1", "850", "820"], ["Q2", "960", "1145"], ["Q3", "1040", "1080"], ["Q4", "900", "955"]]
    if chart is None or [cell_text(c) for c in chart.get("headers", [])] != ["Category", "Plan (DKK k)", "Forecast (DKK k)"] \
            or [[cell_text(c) for c in r] for r in chart.get("rows", [])] != want_rows:
        errors.append(f"tender layer 3: slide 4 chart table wrong: {chart!r}"[:300])

    # 4. slide 4 embedded workbook, including cells the chart never shows
    emb = embedded_in(slides[3])
    if [e.get("name") for e in emb] != ["Microsoft_Excel_Worksheet.xlsx"]:
        errors.append(f"tender layer 4: expected one embedded workbook on slide 4, got {[e.get('name') for e in emb]!r}")
    else:
        wb_text = all_text(emb[0].get("blocks", []))
        for want in ("Workbook-only forecast reference: FC-8321.",
                     "Source: fictional Project Alder quarterly forecast; amounts in DKK thousands."):
            if want not in wb_text:
                errors.append(f"tender layer 4: embedded workbook missing {want!r}")
    if any(embedded_in(s) for i, s in enumerate(slides) if i != 3):
        errors.append("tender layer 4: an embedded section appeared outside slide 4")

    # 5. all seven speaker notes, each after its own slide
    notes = {n.get("name"): all_text(n.get("blocks", [])) for n in sections(blocks, "notes")}
    want_notes = {"Slide 1": ["ALDER-NOTE-739"], "Slide 2": ["18 December 2026 at 14:30 CET", "DKK 185,000"],
                  "Slide 3": ["SEC-4812"], "Slide 4": ["DKK 63,500"], "Slide 5": ["PV-2026-318"],
                  "Slide 6": ["ROUTE-247"], "Slide 7": ["HIDDEN-628"]}
    for name, wants in want_notes.items():
        for want in wants:
            if want not in notes.get(name, ""):
                errors.append(f"tender layer 5: notes {name} missing {want!r}")
    for i, b in enumerate(blocks):
        if b.get("type") == "section" and b.get("kind") == "notes":
            prev_slides = len(sections(blocks[:i], "slide"))
            if b.get("name") != f"Slide {prev_slides}":
                errors.append(f"tender layer 5: notes {b.get('name')!r} follows slide {prev_slides}")

    # 6. both timestamped reviewer comments, anchored to their slides
    comments = [b for b in blocks if b.get("type") == "comment"]
    want_c = [("Eva Larsen", "PR-4216", "Slide 2:", "2026-12-10T09:00:00"),
              ("Mikkel Holm", "DKK 97,500", "Slide 3:", "2026-12-10T09:15:00")]
    for author, needle, anchor, date in want_c:
        if not any(c.get("author") == author and needle in c.get("text", "") and c.get("date") == date
                   and (c.get("anchorText") or "").startswith(anchor) and c.get("anchored") for c in comments):
            errors.append(f"tender layer 6: missing comment by {author!r} with {needle!r} anchored to {anchor!r}")

    # 7. slide 7 hidden appendix
    if slides[6].get("name") != "Hidden":
        errors.append(f"tender layer 7: slide 7 should be named 'Hidden', got {slides[6].get('name')!r}")
    for want in ("Contingency ceiling: DKK 312,000", "Fallback contract reference: NBR-7906"):
        if want not in texts(slides[6]):
            errors.append(f"tender layer 7: hidden slide missing {want!r}")

    # 8. slide 5 PNG anchored in its slide, nothing appended
    imgs = [b for b in slides[4].get("blocks", []) if b.get("type") == "image"]
    if len(imgs) != 1 or imgs[0].get("mime") != "image/png" or imgs[0].get("title") != "ppt/media/image1.png" \
            or imgs[0].get("description") != "Pilot validation results":
        errors.append(f"tender layer 8: slide 5 image wrong: {imgs!r}")
    if any(b.get("type") == "image" for b in blocks):
        errors.append("tender layer 8: a top-level image block was appended")
    return errors


def check_tender_describe(det: list[dict], desc: dict) -> list[str]:
    errors: list[str] = []
    blocks = desc["document"]["blocks"]
    if len(blocks) != len(det):
        errors.append(f"tender describe: {len(blocks)} top-level blocks vs {len(det)} deterministic (a duplicate image was appended?)")
    if any(b.get("type") == "image" for b in blocks):
        errors.append("tender describe: a top-level image block was appended after the last slide")
    slides = sections(blocks, "slide")
    imgs = [b for b in slides[4].get("blocks", []) if b.get("type") == "image"] if len(slides) == 7 else []
    if len(imgs) != 1 or not (imgs[0].get("src") or "").endswith(".png") \
            or imgs[0].get("title") != "ppt/media/image1.png":
        errors.append(f"tender describe: slide 5 image not resolved in place: {imgs!r}")
    elif imgs[0].get("description") == "Pilot validation results":
        errors.append("tender describe: slide 5 image was not described (still its alt text)")
    if desc.get("aiCallsUsed") != 1:
        errors.append(f"tender describe: expected exactly 1 AI call, got {desc.get('aiCallsUsed')}")
    return errors


# ---------------------------------------------------------------------------
# Runners
# ---------------------------------------------------------------------------

def run_docparse(pptx_path: Path, out_dir: Path) -> dict | None:
    out_dir.mkdir(parents=True, exist_ok=True)
    run = subprocess.run(
        [str(REPO / "bin/docparse"), str(pptx_path)],
        cwd=REPO, capture_output=True, text=True,
        env={**os.environ, "AILANG_NO_TRACE": "1", "DOCPARSE_OUTPUT_DIR": str(out_dir)},
        timeout=180,
    )
    return read_output(run, out_dir, pptx_path)


def run_describe_stub(pptx_path: Path, out_dir: Path) -> dict | None:
    """describe mode with ailang's stub AI: the orchestration (which images
    are resolved, where, and how many are sent) runs for real; only the model
    reply is canned, so no credentials or network are needed."""
    out_dir.mkdir(parents=True, exist_ok=True)
    run = subprocess.run(
        ["ailang", "run", "--quiet", "--entry", "main", "--caps", "IO,FS,Env,AI,Clock",
         "--max-recursion-depth", "50000", "--ai-stub",
         "docparse/main.ail", str(pptx_path), "describe"],
        cwd=REPO, capture_output=True, text=True,
        env={**os.environ, "AILANG_NO_TRACE": "1", "DOCPARSE_OUTPUT_DIR": str(out_dir)},
        timeout=180,
    )
    return read_output(run, out_dir, pptx_path)


def read_output(run: subprocess.CompletedProcess, out_dir: Path, pptx_path: Path) -> dict | None:
    if run.returncode != 0:
        print(run.stdout, file=sys.stderr)
        print(run.stderr, file=sys.stderr)
        return None
    out_json = out_dir / (pptx_path.name + ".json")
    if not out_json.exists():
        print(f"expected output JSON not found: {out_json}", file=sys.stderr)
        return None
    return json.loads(out_json.read_text())


def report(label: str, total: int, errors: list[str]) -> int:
    for err in errors:
        print(f"FAIL: {err}", file=sys.stderr)
    print(f"{label}: {total - len(errors) if len(errors) <= total else 0}/{total} checks passed, {len(errors)} failures")
    return len(errors)


def main() -> int:
    failures = 0
    with tempfile.TemporaryDirectory(prefix="pptx-integrity-") as tmp:
        tmp_dir = Path(tmp)

        # 1. Slide-XML features (synthetic consulting deck)
        pptx_path = tmp_dir / "synthetic_consulting.pptx"
        build_synthetic_pptx(pptx_path)
        raw = run_docparse(pptx_path, tmp_dir / "out")
        failures += report("PPTX integrity (slide XML)", 11,
                           check_blocks(raw["document"]["blocks"]) if raw else ["docparse failed"])

        # 2. Embedded packages + in-place images (synthetic)
        emb_path = tmp_dir / "synthetic_embedded.pptx"
        build_embedded_pptx(emb_path)
        det = run_docparse(emb_path, tmp_dir / "out-emb")
        desc = run_describe_stub(emb_path, tmp_dir / "out-emb-describe")
        errs = check_embedded_deterministic(det["document"]["blocks"], emb_path) if det else ["docparse failed"]
        if det and desc:
            errs += check_embedded_describe(det["document"]["blocks"], desc)
        elif det:
            errs.append("describe (--ai-stub) run failed")
        failures += report("PPTX integrity (embedded packages + images)", 13, errs)

        # 3. The procurement-tender challenge deck, end to end
        det = run_docparse(TENDER, tmp_dir / "out-tender")
        desc = run_describe_stub(TENDER, tmp_dir / "out-tender-describe")
        errs = check_tender(det["document"]["blocks"]) if det else ["docparse failed"]
        if det and desc:
            errs += check_tender_describe(det["document"]["blocks"], desc)
        elif det:
            errs.append("describe (--ai-stub) run failed")
        failures += report("PPTX integrity (procurement tender, 8 layers)", 12, errs)

    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
