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
feature is extracted cleanly. Exits 0 on pass, non-zero on failure.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import zipfile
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


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="pptx-integrity-") as tmp:
        tmp_dir = Path(tmp)
        pptx_path = tmp_dir / "synthetic_consulting.pptx"
        out_dir = tmp_dir / "out"
        out_dir.mkdir()
        build_synthetic_pptx(pptx_path)

        run = subprocess.run(
            [str(REPO / "bin/docparse"), str(pptx_path)],
            cwd=REPO,
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "AILANG_NO_TRACE": "1",
                "DOCPARSE_OUTPUT_DIR": str(out_dir),
            },
            timeout=120,
        )
        if run.returncode != 0:
            print(run.stdout, file=sys.stderr)
            print(run.stderr, file=sys.stderr)
            return 1

        out_json = out_dir / (pptx_path.name + ".json")
        if not out_json.exists():
            print(f"expected output JSON not found: {out_json}", file=sys.stderr)
            return 1

        raw = json.loads(out_json.read_text())
        errors = check_blocks(raw["document"]["blocks"])
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)

        total_checks = 11
        passed = total_checks - len(errors)
        print(f"PPTX integrity check: {passed}/{total_checks} checks passed, {len(errors)} failures")
        return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
