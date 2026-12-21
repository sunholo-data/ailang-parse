#!/usr/bin/env bash
set -euo pipefail

# End-to-end verification for:
#   1. --reference-doc dropping word/commentsExtensible.xml and word/comments*.xml
#   2. bin/docparse in.docx --edit out.docx [ops...] byte-for-byte preservation
#      and safety checks.

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DOCPARSE="$REPO_ROOT/bin/docparse"
TMPDIR="$(mktemp -d)"
trap 'rm -rf "$TMPDIR"' EXIT

pass=0
fail=0

ok() {
  echo "  PASS: $1"
  pass=$((pass + 1))
}

bad() {
  echo "  FAIL: $1"
  fail=$((fail + 1))
}

# Build synthetic fixtures from real repo DOCX files.
python3 - "$REPO_ROOT" "$TMPDIR" <<'PY'
import sys, zipfile, pathlib

repo = pathlib.Path(sys.argv[1])
tmp = pathlib.Path(sys.argv[2])

# 1. comments_ext.docx: comments.docx + commentsExtensible.xml + commentsFuture.xml
src_cmt = repo / "data/test_files/comments.docx"
dst_cmt = tmp / "comments_ext.docx"
with zipfile.ZipFile(src_cmt, "r") as zin, zipfile.ZipFile(dst_cmt, "w", zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        data = zin.read(item.filename)
        if item.filename == "word/_rels/document.xml.rels":
            s = data.decode("utf-8")
            extra = (
                '<Relationship Id="rId90" Type="http://schemas.microsoft.com/office/2018/08/relationships/commentsExtensible" Target="commentsExtensible.xml"/>'
                '<Relationship Id="rId91" Type="http://schemas.microsoft.com/office/2099/01/relationships/commentsFuture" Target="commentsFuture.xml"/>'
            )
            data = s.replace("</Relationships>", extra + "</Relationships>").encode("utf-8")
        elif item.filename == "[Content_Types].xml":
            s = data.decode("utf-8")
            extra = (
                '<Override PartName="/word/commentsExtensible.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.commentsExtensible+xml"/>'
                '<Override PartName="/word/commentsFuture.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.commentsFuture+xml"/>'
            )
            data = s.replace("</Types>", extra + "</Types>").encode("utf-8")
        zout.writestr(item, data)
    zout.writestr("word/commentsExtensible.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w16cex:commentsExtensible xmlns:w16cex="http://schemas.microsoft.com/office/word/2018/wordml/cex"/>')
    zout.writestr("word/commentsFuture.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:commentsFuture/>')

# 2. edit_fixture.docx: docx-hdrftr.docx with a run-spanning typo, a table cell,
#    and a repeated token ("DUP").
src_hdr = repo / "data/test_files/docx-hdrftr.docx"
dst_edit = tmp / "edit_fixture.docx"
with zipfile.ZipFile(src_hdr, "r") as zin, zipfile.ZipFile(dst_edit, "w", zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        data = zin.read(item.filename)
        if item.filename == "word/document.xml":
            s = data.decode("utf-8")
            inject = (
                '<w:p><w:r><w:t>Parties </w:t></w:r><w:r><w:rPr><w:b/></w:rPr><w:t>xt</w:t></w:r><w:r><w:t>agreed today.</w:t></w:r></w:p>'
                '<w:tbl><w:tblPr><w:tblBorders><w:insideH w:val="single"/></w:tblBorders></w:tblPr>'
                '<w:tr><w:tc><w:p><w:r><w:t>TBD_FEE</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
                '<w:p><w:r><w:t>DUP one</w:t></w:r></w:p>'
                '<w:p><w:r><w:t>DUP two</w:t></w:r></w:p>'
            )
            data = s.replace("</w:body>", inject + "</w:body>").encode("utf-8")
        elif item.filename == "word/header1.xml":
            s = data.decode("utf-8")
            if "</w:hdr>" in s:
                data = s.replace("</w:hdr>", '<w:p><w:r><w:t>DRAFT </w:t></w:r><w:r><w:t>2025</w:t></w:r></w:p></w:hdr>').encode("utf-8")
        zout.writestr(item, data)

# 3. sample.md for --reference-doc test
(tmp / "sample.md").write_text("# Test Heading\n\nBody text for reference-doc check.\n", encoding="utf-8")
PY

echo "=== Test 1: --reference-doc drops word/commentsExtensible.xml & comments*.xml ==="
REF_RUNNER="$REPO_ROOT/tests/.tmp_ref_comments_test.ail"
trap 'rm -rf "$TMPDIR" "$REF_RUNNER"' EXIT
cat > "$REF_RUNNER" <<'AIL'
module docparse/tests/ref_comments_test
import std/io (println, exit)
import std/env (getArgs)
import std/result (Ok, Err)
import docparse/services/markdown_parser (parseMarkdown, parseMarkdownMeta)
import docparse/services/docx_generator (generateDocxWithReferenceResult)
export func main() -> () ! {IO, FS, Env} =
  match getArgs() {
    [refDoc, outDoc] => {
      let md = "# Test Heading\n\nBody text for reference-doc check.\n";
      let doc = {format: "markdown", filename: "sample.md", metadata: parseMarkdownMeta(md), blocks: parseMarkdown(md)};
      match generateDocxWithReferenceResult(doc, outDoc, refDoc, 0, "") {
        Ok(msg) => println(msg),
        Err(e) => { println("Error: ${e}"); exit(1) }
      }
    },
    _ => exit(2)
  }
AIL
if (cd "$REPO_ROOT" && ailang run --quiet --relax-modules --entry main --caps IO,FS,Env --max-recursion-depth 50000 \
      "$REF_RUNNER" "$TMPDIR/comments_ext.docx" "$TMPDIR/ref_out.docx") > "$TMPDIR/ref.log" 2>&1; then
  python3 - "$TMPDIR/ref_out.docx" <<'PY' && ok "zero comments* parts, rels, overrides in ref_out.docx" || bad "comments* leaked into ref_out.docx"
import sys, re, zipfile, xml.etree.ElementTree as ET
with zipfile.ZipFile(sys.argv[1]) as z:
    names = z.namelist()
    bad_parts = [n for n in names if n.startswith("word/comments") and n.endswith(".xml")]
    assert not bad_parts, f"leaked parts: {bad_parts}"
    for n in names:
        if n.endswith(".xml") or n.endswith(".rels"):
            ET.fromstring(z.read(n))
    rels = z.read("word/_rels/document.xml.rels").decode("utf-8")
    assert not re.search(r'Target="(?:/word/)?comments[^"]*\.xml"', rels), f"leaked rels: {rels}"
    ct = z.read("[Content_Types].xml").decode("utf-8")
    assert not re.search(r'PartName="/word/comments[^"]*\.xml"', ct), f"leaked ct: {ct}"
PY
else
  cat "$TMPDIR/ref.log"
  bad "--reference-doc conversion exited non-zero"
fi

echo "=== Test 2: --edit run-spanning body-sub + table cell + --verify-text ==="
if "$DOCPARSE" "$TMPDIR/edit_fixture.docx" --edit "$TMPDIR/edited.docx" \
     --body-sub "xtagreed=agreed" --body-sub "TBD_FEE=\$12,500" --verify-text > "$TMPDIR/edit.log" 2>&1; then
  grep -q "body-sub 'xtagreed'->'agreed': 1 match" "$TMPDIR/edit.log" && ok "match report for xtagreed" || bad "missing match report"
  grep -q "Text diff (word/document.xml)" "$TMPDIR/edit.log" && ok "--verify-text printed diff" || bad "missing --verify-text diff"
python3 - "$TMPDIR/edit_fixture.docx" "$TMPDIR/edited.docx" <<'PY' && ok "body-sub, table cell, and byte-for-byte untouched parts verified" || bad "edit verification failed"
import sys, re, zipfile, xml.etree.ElementTree as ET
with zipfile.ZipFile(sys.argv[1]) as zin, zipfile.ZipFile(sys.argv[2]) as zout:
    assert set(zin.namelist()) == set(zout.namelist()), "entry list changed"
    for n in zin.namelist():
        if n != "word/document.xml":
            assert zin.read(n) == zout.read(n), f"untouched part modified: {n}"
    doc_bytes = zout.read("word/document.xml")
    ET.fromstring(doc_bytes)
    doc = doc_bytes.decode("utf-8")
    plain = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", doc))
    assert "Parties agreed today." in plain and "xtagreed" not in plain, f"run-spanning sub failed: {plain!r}"
    assert "$12,500" in plain and "TBD_FEE" not in plain, f"table cell sub failed: {plain!r}"
    assert '<w:insideH w:val="single"/>' in doc, "w:insideH corrupted"
PY
else
  cat "$TMPDIR/edit.log"
  bad "--edit body-sub exited non-zero"
fi

echo "=== Test 3: --edit safety (0 matches, ambiguous >1, --sub-all, mutex, in-place) ==="
if "$DOCPARSE" "$TMPDIR/edit_fixture.docx" --edit "$TMPDIR/fail0.docx" --body-sub "NO_SUCH_TEXT=X" > "$TMPDIR/f0.log" 2>&1; then
  bad "0-match should have exited non-zero"
else
  [ ! -e "$TMPDIR/fail0.docx" ] && ok "0-match exited non-zero without writing output" || bad "0-match wrote output file"
fi

if "$DOCPARSE" "$TMPDIR/edit_fixture.docx" --edit "$TMPDIR/fail_dup.docx" --body-sub "DUP=ONE" > "$TMPDIR/fdup.log" 2>&1; then
  bad "ambiguous >1 match without --sub-all should have exited non-zero"
else
  [ ! -e "$TMPDIR/fail_dup.docx" ] && ok "ambiguous match exited non-zero without writing output" || bad "ambiguous match wrote output file"
fi

if "$DOCPARSE" "$TMPDIR/edit_fixture.docx" --edit "$TMPDIR/ok_all.docx" --body-sub "DUP=ONE" --sub-all > "$TMPDIR/okall.log" 2>&1; then
  grep -q "body-sub 'DUP'->'ONE': 2 matches" "$TMPDIR/okall.log" && ok "--sub-all replaced 2 matches" || bad "wrong --sub-all count"
else
  cat "$TMPDIR/okall.log"
  bad "--sub-all exited non-zero"
fi

if "$DOCPARSE" "$TMPDIR/edit_fixture.docx" --edit "$TMPDIR/fail_mutex.docx" --accept-changes --reject-changes > "$TMPDIR/fmut.log" 2>&1; then
  bad "accept+reject together should have exited non-zero"
else
  [ ! -e "$TMPDIR/fail_mutex.docx" ] && ok "accept+reject refused without writing output" || bad "accept+reject wrote output"
fi

if "$DOCPARSE" "$TMPDIR/edit_fixture.docx" --edit "$TMPDIR/edit_fixture.docx" --body-sub "xtagreed=agreed" > "$TMPDIR/finp.log" 2>&1; then
  bad "in-place overwrite should have exited non-zero"
else
  ok "in-place overwrite refused"
fi

echo "=== Test 4: --edit --strip-comments on comments_ext.docx ==="
if "$DOCPARSE" "$TMPDIR/comments_ext.docx" --edit "$TMPDIR/stripped.docx" --strip-comments > "$TMPDIR/strip.log" 2>&1; then
  python3 - "$TMPDIR/comments_ext.docx" "$TMPDIR/stripped.docx" <<'PY' && ok "all comment artifacts stripped; untouched parts byte-identical" || bad "strip-comments verification failed"
import sys, re, zipfile, xml.etree.ElementTree as ET
changed = {"word/document.xml", "word/_rels/document.xml.rels", "[Content_Types].xml"}
with zipfile.ZipFile(sys.argv[1]) as zin, zipfile.ZipFile(sys.argv[2]) as zout:
    onames = zout.namelist()
    for n in onames:
        assert not (n.startswith("word/comments") and n.endswith(".xml")), f"leftover comment part: {n}"
        assert n != "word/people.xml", "leftover people.xml"
        if n not in changed:
            assert zin.read(n) == zout.read(n), f"untouched part modified: {n}"
        else:
            ET.fromstring(zout.read(n))
    doc = zout.read("word/document.xml").decode("utf-8")
    for tag in ("commentRangeStart", "commentRangeEnd", "commentReference", "CommentReference"):
        assert tag not in doc, f"leftover {tag} in document.xml"
    rels = zout.read("word/_rels/document.xml.rels").decode("utf-8")
    assert not re.search(r'Target="(?:/word/)?comments[^"]*\.xml"', rels), "leftover comment rel"
    assert 'Target="people.xml"' not in rels, "leftover people rel"
    ct = zout.read("[Content_Types].xml").decode("utf-8")
    assert not re.search(r'PartName="/word/comments[^"]*\.xml"', ct), "leftover comment override"
    assert 'PartName="/word/people.xml"' not in ct, "leftover people override"
PY
else
  cat "$TMPDIR/strip.log"
  bad "--strip-comments exited non-zero"
fi

echo "=== Test 5: --edit --accept-changes / --reject-changes ==="
"$DOCPARSE" "$REPO_ROOT/data/test_files/pandoc_tc_insertion.docx" --edit "$TMPDIR/ins_acc.docx" --accept-changes > "$TMPDIR/ia.log" 2>&1
"$DOCPARSE" "$REPO_ROOT/data/test_files/pandoc_tc_insertion.docx" --edit "$TMPDIR/ins_rej.docx" --reject-changes > "$TMPDIR/ir.log" 2>&1
"$DOCPARSE" "$REPO_ROOT/data/test_files/pandoc_tc_deletion.docx" --edit "$TMPDIR/del_acc.docx" --accept-changes > "$TMPDIR/da.log" 2>&1
"$DOCPARSE" "$REPO_ROOT/data/test_files/pandoc_tc_deletion.docx" --edit "$TMPDIR/del_rej.docx" --reject-changes > "$TMPDIR/dr.log" 2>&1

python3 - "$REPO_ROOT/data/test_files" "$TMPDIR" <<'PY' && ok "accept/reject on real insertion & deletion fixtures verified" || bad "accept/reject verification failed"
import sys, re, zipfile, pathlib
src = pathlib.Path(sys.argv[1])
tmp = pathlib.Path(sys.argv[2])

def text_of(path):
    import xml.etree.ElementTree as ET
    with zipfile.ZipFile(path) as z:
        raw = z.read("word/document.xml")
        ET.fromstring(raw)
        xml = raw.decode("utf-8")
        return xml, "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml))

def check_untouched(p_in, p_out):
    with zipfile.ZipFile(p_in) as zin, zipfile.ZipFile(p_out) as zout:
        assert set(zin.namelist()) == set(zout.namelist())
        for n in zin.namelist():
            if n != "word/document.xml":
                assert zin.read(n) == zout.read(n), f"modified {n} in {p_out.name}"

for pair in [
    (src / "pandoc_tc_insertion.docx", tmp / "ins_acc.docx"),
    (src / "pandoc_tc_insertion.docx", tmp / "ins_rej.docx"),
    (src / "pandoc_tc_deletion.docx", tmp / "del_acc.docx"),
    (src / "pandoc_tc_deletion.docx", tmp / "del_rej.docx"),
]:
    check_untouched(*pair)

xml, txt = text_of(tmp / "ins_acc.docx")
assert "<w:ins" not in xml and "two exciting insertions." in txt, f"ins_acc bad: {txt!r}"
xml, txt = text_of(tmp / "ins_rej.docx")
assert "<w:ins" not in xml and "two exciting" not in txt and "This is a text with insertions." in txt, f"ins_rej bad: {txt!r}"
xml, txt = text_of(tmp / "del_acc.docx")
assert "<w:del" not in xml and "excessively modified" not in txt and "a deletion." in txt, f"del_acc bad: {txt!r}"
xml, txt = text_of(tmp / "del_rej.docx")
assert "<w:del" not in xml and "w:delText" not in xml and "an excessively modified deletion." in txt, f"del_rej bad: {txt!r}"
PY

echo "=== Test 6: --edit --header-sub preserves word/document.xml byte-for-byte ==="
if "$DOCPARSE" "$TMPDIR/edit_fixture.docx" --edit "$TMPDIR/hdr_edited.docx" --header-sub "DRAFT 2025=FINAL 2026" --verify-text > "$TMPDIR/hdr.log" 2>&1; then
  grep -q "header-sub 'DRAFT 2025'->'FINAL 2026': 1 match" "$TMPDIR/hdr.log" && ok "header-sub match report" || bad "missing header-sub match report"
  python3 - "$TMPDIR/edit_fixture.docx" "$TMPDIR/hdr_edited.docx" <<'PY' && ok "header-sub edited only word/header1.xml; document.xml byte-identical" || bad "header-sub verification failed"
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as zin, zipfile.ZipFile(sys.argv[2]) as zout:
    for n in zin.namelist():
        if n != "word/header1.xml":
            assert zin.read(n) == zout.read(n), f"untouched part modified: {n}"
    hdr = zout.read("word/header1.xml").decode("utf-8")
    assert "FINAL 2026" in hdr and "DRAFT " not in hdr, f"header not updated: {hdr}"
PY
else
  cat "$TMPDIR/hdr.log"
  bad "--header-sub exited non-zero"
fi

echo ""
echo "Summary: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
