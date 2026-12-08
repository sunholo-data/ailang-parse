#!/usr/bin/env bash
# End-to-end synthetic tests for v0.66.0 M1-M6:
#   TST-IFC-01, TST-STEP-01, TST-STEP-02, TST-FCSTD-01, TST-FCSTD-02,
#   TST-SPEC-01, TST-SPEC-02, TST-ICS-01, TST-IES-01 (incl. OpenFOAM), TST-XLS-01
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

WORK_DIR="tmp_v066_test_$$"
OUT_DIR="$WORK_DIR/out"
mkdir -p "$OUT_DIR/local"
trap 'rm -rf "$WORK_DIR"' EXIT

echo "=== M1: TST-IFC-01 & TST-STEP-01 & TST-STEP-02 ==="
cat > "$WORK_DIR/model.ifc" <<'EOF'
ISO-10303-21;
HEADER;
/* multi-line
   BIM comment */
FILE_DESCRIPTION(('ViewDefinition [CoordinationView]'),'2;1');
FILE_NAME('model.ifc','2026-12-08T10:00:00',('J. Architect'),('Sunholo AEC'),'IfcOpenShell','Revit 2026','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCPROJECT('0xProj',$,'Office Tower',$,$,$,$,$,#2);
#2=IFCUNITASSIGNMENT((#3));
#3=IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.);
#10=IFCBUILDINGSTOREY('0xS1',$,'Level 1',$,$,$,$,'Ground Floor',.ELEMENT.,0.0);
#11=IFCBUILDINGSTOREY('0xS3',$,'Level 3',$,$,$,$,'Mechanical Floor',.ELEMENT.,7600.0);
#20=IFCBEAM('0xB1',$,'B-101',$,'W14X30',$,$,'TAG-B1');
#21=IFCELECTRICDISTRIBUTIONBOARD('0xE1',$,'MDP-3A',$,'400A Panel',$,$,'TAG-E1');
#22=IFCRELCONTAINEDINSPATIALSTRUCTURE('0xR1',$,$,$,(#20),#10);
#23=IFCRELCONTAINEDINSPATIALSTRUCTURE('0xR2',$,$,$,(#21),#11);
#30=IFCPROPERTYSINGLEVALUE('Reference',$,IFCLABEL('W14X30'),$);
#31=IFCPROPERTYSINGLEVALUE('NominalCurrent',$,IFCREAL(400.0),$);
#32=IFCPROPERTYSET('0xPS1',$,'Pset_BeamCommon',$,(#30));
#33=IFCPROPERTYSET('0xPS2',$,'Pset_Electrical',$,(#31));
#34=IFCRELDEFINESBYPROPERTIES('0xRD1',$,$,$,(#20),#32);
#35=IFCRELDEFINESBYPROPERTIES('0xRD2',$,$,$,(#21),#33);
#36=IFCQUANTITYLENGTH('Length',$,$,6000.0,$);
#37=IFCELEMENTQUANTITY('0xEQ1',$,'Qto_BeamBaseQuantities',$,$,(#36));
#38=IFCRELDEFINESBYPROPERTIES('0xRD3',$,$,$,(#20),#37);
#40=IFCCARTESIANPOINT((0.0,0.0,0.0));
#41=IFCCARTESIANPOINT((12000.0,8000.0,7600.0));
ENDSEC;
END-ISO-10303-21;
EOF

cp "$WORK_DIR/model.ifc" "$WORK_DIR/extensionless_ifc"
./bin/docparse "$WORK_DIR/model.ifc" --convert "$OUT_DIR/model.ifc.md"
grep -q "millimeters" "$OUT_DIR/model.ifc.md"
grep -q "Level 1" "$OUT_DIR/model.ifc.md"
grep -q "7600.0" "$OUT_DIR/model.ifc.md"
grep -q "W14X30" "$OUT_DIR/model.ifc.md"
grep -q "400.0" "$OUT_DIR/model.ifc.md"
grep -q "6000.0" "$OUT_DIR/model.ifc.md"

ailang run --entry main --caps IO,FS \
  --args-json "{\"input\":\"$WORK_DIR/extensionless_ifc\",\"outDir\":\"$OUT_DIR/local\"}" \
  docparse/services/convert_local.ail
grep -q "Office Tower" "$OUT_DIR/local/extensionless_ifc.md"

cat > "$WORK_DIR/target_flange.step" <<'EOF'
ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('STEP AP214 Assembly'),'2;1');
FILE_NAME('target_flange.step','2026-12-08T11:00:00',('M. Mech'),('Sunholo'),'OpenCASCADE','FreeCAD','');
FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));
ENDSEC;
DATA;
#1=SI_UNIT(.MILLI.,.METRE.);
#10=PRODUCT('ASM-01','ParentBracket','Main mounting bracket',());
#11=PRODUCT_DEFINITION_FORMATION('RevA','',#10);
#12=PRODUCT_DEFINITION('design','',#11,$);
#20=PRODUCT('PRT-02','TargetFlange','Bolted steel flange',());
#21=PRODUCT_DEFINITION_FORMATION('RevB','',#20);
#22=PRODUCT_DEFINITION('design','',#21,$);
#30=NEXT_ASSEMBLY_USAGE_OCCURRENCE('NAUO-1','FlangeLeft','',#12,#22,$);
#31=NEXT_ASSEMBLY_USAGE_OCCURRENCE('NAUO-2','FlangeRight','',#12,#22,$);
#40=MANIFOLD_SOLID_BREP('FlangeSolid',#41);
#50=CARTESIAN_POINT('',(0.0,0.0,0.0));
#51=CARTESIAN_POINT('',(120.0,80.0,25.0));
ENDSEC;
END-ISO-10303-21;
EOF

cp "$WORK_DIR/target_flange.step" "$WORK_DIR/extensionless_step"
./bin/docparse "$WORK_DIR/target_flange.step" --convert "$OUT_DIR/flange.md"
grep -q "ParentBracket" "$OUT_DIR/flange.md"
grep -q "TargetFlange" "$OUT_DIR/flange.md"
grep -q "120 × 80 × 25" "$OUT_DIR/flange.md"

ailang run --entry main --caps IO,FS \
  --args-json "{\"input\":\"$WORK_DIR/extensionless_step\",\"outDir\":\"$OUT_DIR/local\"}" \
  docparse/services/convert_local.ail
grep -q "ParentBracket" "$OUT_DIR/local/extensionless_step.md"

echo "corrupt step" > "$WORK_DIR/bad.step"
if ./bin/docparse "$WORK_DIR/bad.step" --convert "$OUT_DIR/bad_step.md" 2>/dev/null; then
  echo "FAIL: corrupt step should fail" >&2; exit 1
fi
test ! -f "$OUT_DIR/bad_step.md"
echo "  M1 PASS"

echo "=== M2: TST-FCSTD-01 & TST-FCSTD-02 ==="
python3 - "$WORK_DIR/bracket.FCStd" "$WORK_DIR/bad.FCStd" <<'PY'
import sys, zipfile
doc_xml = """<?xml version='1.0' encoding='utf-8'?>
<Document SchemaVersion="4" ProgramVersion="0.21.2">
  <Properties>
    <Property name="Label" type="App::PropertyString"><String value="BracketAssembly"/></Property>
    <Property name="CreatedBy" type="App::PropertyString"><String value="J. Mech"/></Property>
  </Properties>
  <Objects>
    <Object type="PartDesign::Pad" name="Pad" id="1"/>
    <Object type="Sketcher::SketchObject" name="Sketch" id="2"/>
    <Object type="Spreadsheet::Sheet" name="Spreadsheet" id="3"/>
  </Objects>
  <ObjectData>
    <Object name="Pad">
      <Properties>
        <Property name="Label" type="App::PropertyString"><String value="MainPad"/></Property>
        <Property name="Length" type="App::PropertyLength"><Float value="45.0"/></Property>
        <Property name="ExpressionEngine" type="App::PropertyExpressionEngine">
          <ExpressionEngine count="1">
            <Expression path="Length" expression="Spreadsheet.B1 * 1.5"/>
          </ExpressionEngine>
        </Property>
      </Properties>
    </Object>
    <Object name="Sketch">
      <Properties>
        <Property name="Label" type="App::PropertyString"><String value="BaseSketch"/></Property>
        <Property name="Constraints" type="Sketcher::PropertyConstraintList">
          <ConstraintList count="1">
            <Constrain Name="HoleDia" Type="14" Value="12.0"/>
          </ConstraintList>
        </Property>
      </Properties>
    </Object>
    <Object name="Spreadsheet">
      <Properties>
        <Property name="Label" type="App::PropertyString"><String value="Params"/></Property>
        <Property name="cells" type="Spreadsheet::PropertySheet">
          <Cells count="2">
            <Cell address="A1" content="Base"/>
            <Cell address="B1" content="30" alias="base_len"/>
          </Cells>
        </Property>
      </Properties>
    </Object>
  </ObjectData>
</Document>"""
with zipfile.ZipFile(sys.argv[1], "w") as zf:
    zf.writestr("Document.xml", doc_xml)
    zf.writestr("PartShape.brp", "CASCADE BRep placeholder")
with zipfile.ZipFile(sys.argv[2], "w") as zf:
    zf.writestr("Other.txt", "no document xml here")
PY

./bin/docparse "$WORK_DIR/bracket.FCStd" --convert "$OUT_DIR/bracket.md"
grep -q "BracketAssembly" "$OUT_DIR/bracket.md"
grep -q "45.0" "$OUT_DIR/bracket.md"
grep -q "Spreadsheet.B1" "$OUT_DIR/bracket.md"
grep -q "HoleDia=12.0" "$OUT_DIR/bracket.md"
grep -q "base_len" "$OUT_DIR/bracket.md"

if ./bin/docparse "$WORK_DIR/bad.FCStd" --convert "$OUT_DIR/bad_fcstd.md" 2>/dev/null; then
  echo "FAIL: bad FCStd should fail" >&2; exit 1
fi
test ! -f "$OUT_DIR/bad_fcstd.md"
echo "  M2 PASS"

echo "=== M3: TST-SPEC-01 & TST-SPEC-02 ==="
cat > "$WORK_DIR/26 05 19.00 10.SEC" <<'EOF'
<SEC>
<SCN>26 05 19.00 10</SCN>
<STL>INSULATED WIRE AND CABLE</STL>
<PRT><TTL>PART 1 GENERAL</TTL>
<SPT><TTL>1.1 REFERENCES</TTL>
<TXT>Comply with <RID>NFPA 70</RID> for <MET>50 mm</MET> (<ENG>2 in</ENG>) conduit.</TXT>
</SPT></PRT></SEC>
EOF

./bin/docparse "$WORK_DIR/26 05 19.00 10.SEC" --convert "$OUT_DIR/ufgs.md"
grep -q "26 05 19.00 10" "$OUT_DIR/ufgs.md"
grep -q "PART 1 GENERAL" "$OUT_DIR/ufgs.md"
grep -q "NFPA 70" "$OUT_DIR/ufgs.md"
! grep -q "<TXT>" "$OUT_DIR/ufgs.md"

cat > "$WORK_DIR/cfr431.xml" <<'EOF'
<ECFR><DIV5 N="431"><HEAD>10 CFR Part 431</HEAD><DIV8 N="431.196"><HEAD>§ 431.196 Efficiency standards</HEAD><GPOTABLE><BOXHD><CHED>kVA</CHED><CHED>Efficiency (%)</CHED></BOXHD><ROW><ENT>15</ENT><ENT>97.70</ENT></ROW></GPOTABLE></DIV8></DIV5></ECFR>
EOF
./bin/docparse "$WORK_DIR/cfr431.xml" --convert "$OUT_DIR/cfr431.md"
grep -q "10 CFR Part 431" "$OUT_DIR/cfr431.md"
grep -q "97.70" "$OUT_DIR/cfr431.md"

echo "<ECFR><unclosed>" > "$WORK_DIR/bad.xml"
if ./bin/docparse "$WORK_DIR/bad.xml" --convert "$OUT_DIR/bad_xml.md" 2>/dev/null; then
  echo "FAIL: malformed xml should fail" >&2; exit 1
fi
test ! -f "$OUT_DIR/bad_xml.md"
echo "  M3 PASS"

echo "=== M4: TST-ICS-01 ==="
cat > "$WORK_DIR/calendar.ics" <<'EOF'
BEGIN:VCALENDAR
VERSION:2.0
X-WR-CALNAME:Plant Outage Schedule
X-WR-TIMEZONE:America/New_York
BEGIN:VEVENT
DTSTART:20261215T080000Z
DTEND:20261215T120000Z
SUMMARY:Switchgear Maintenance
RRULE:FREQ=WEEKLY;COUNT=3
DESCRIPTION:Inspect busbar\, breaker
  and relay settings.
END:VEVENT
BEGIN:VTODO
SUMMARY:Submit LOTO plan
DUE:20261214T170000Z
STATUS:NEEDS-ACTION
END:VTODO
END:VCALENDAR
EOF
./bin/docparse "$WORK_DIR/calendar.ics" --convert "$OUT_DIR/cal.md"
grep -q "Plant Outage Schedule" "$OUT_DIR/cal.md"
grep -q "Switchgear Maintenance" "$OUT_DIR/cal.md"
grep -q "Inspect busbar, breaker and relay settings." "$OUT_DIR/cal.md"
grep -q "Submit LOTO plan" "$OUT_DIR/cal.md"
echo "  M4 PASS"

echo "=== M5: TST-IES-01 & OpenFOAM Sniff ==="
cat > "$WORK_DIR/L1.ies" <<'EOF'
IESNA:LM-63-2002
[TEST] LAB-101
[MANUFAC] Sunholo Lighting
[LUMINAIRE] LED High-Bay 58W
TILT=NONE
2 3200 1.0 3 2 1 1 1.0 4.0 0.25
1.0 1.0 58.0
0 45 90
0 90
1800 1400 200
1750 1350 180
EOF
./bin/docparse "$WORK_DIR/L1.ies" --convert "$OUT_DIR/ies.md"
grep -q "58 W" "$OUT_DIR/ies.md"
grep -q "6400 lm" "$OUT_DIR/ies.md"
grep -q "feet" "$OUT_DIR/ies.md"
grep -q "1800 cd" "$OUT_DIR/ies.md"

cat > "$WORK_DIR/controlDict" <<'EOF'
FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    object      controlDict;
}
application     buoyantPimpleFoam;
endTime         600;
EOF
ailang run --entry main --caps IO,FS \
  --args-json "{\"input\":\"$WORK_DIR/controlDict\",\"outDir\":\"$OUT_DIR/local\"}" \
  docparse/services/convert_local.ail
grep -q "buoyantPimpleFoam" "$OUT_DIR/local/controlDict.md"
echo "  M5 PASS"

echo "=== M6: TST-XLS-01 (BIFF8 .xls & OLE2 .doc refusal) ==="
uv run --no-project --with xlwt python - "$WORK_DIR/climate.xls" <<'PY'
import sys, xlwt
wb = xlwt.Workbook()
s1 = wb.add_sheet("ReturnPeriods")
s1.write(0, 0, "Period_Yr"); s1.write(0, 1, "Rain_mm")
s1.write(1, 0, 10); s1.write(1, 1, 75.5)
s1.write(2, 0, 100); s1.write(2, 1, 142.0)
s2 = wb.add_sheet("Notes")
s2.write(0, 0, "Station"); s2.write(0, 1, "NOAA-01")
wb.save(sys.argv[1])
PY
./bin/docparse "$WORK_DIR/climate.xls" --convert "$OUT_DIR/climate.md"
grep -q "ReturnPeriods" "$OUT_DIR/climate.md"
grep -q "142" "$OUT_DIR/climate.md"
grep -q "NOAA-01" "$OUT_DIR/climate.md"

python3 -c "open('$WORK_DIR/legacy.doc', 'wb').write(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'\x00'*64)"
if ./bin/docparse "$WORK_DIR/legacy.doc" --convert "$OUT_DIR/legacy_doc.md" 2>/dev/null; then
  echo "FAIL: legacy .doc should be refused" >&2; exit 1
fi
test ! -f "$OUT_DIR/legacy_doc.md"
echo "  M6 PASS"

echo "All v0.66.0 M1-M6 acceptance tests passed!"
