"""Tests for type deserialization — Block ADT, ParseResult, metadata, errors."""
import pytest
from ailang_parse.types import (
    Block, Cell, DocMetadata, Summary, ParseResult,
    HealthResult, FormatsResult, KeyInfo, Quota, Usage, UsageInfo,
    Element, ElementMetadata, ResponseMeta,
    DocParseError, AuthError, QuotaError,
)


# ── Cell ──

class TestCell:
    def test_rich_cell_preserves_run_formatting_and_plain_cells_stay_plain(self):
        cell = Cell.from_raw({"text": "linked", "runs": [{"text": "linked", "bold": True, "color": "#123456", "href": "https://example.com"}]})
        assert cell.runs[0].text == "linked"
        assert cell.runs[0].bold is True
        assert cell.runs[0].color == "#123456"
        assert cell.runs[0].href == "https://example.com"
        assert Cell.from_raw("plain").runs == []

    def test_from_string(self):
        cell = Cell.from_raw("hello")
        assert cell.text == "hello"
        assert cell.col_span == 1
        assert cell.merged is False

    def test_from_dict(self):
        cell = Cell.from_raw({"text": "merged", "colSpan": 3, "merged": True})
        assert cell.text == "merged"
        assert cell.col_span == 3
        assert cell.merged is True

    def test_from_dict_defaults(self):
        cell = Cell.from_raw({})
        assert cell.text == ""
        assert cell.col_span == 1
        assert cell.merged is False

    def test_from_other(self):
        cell = Cell.from_raw(42)
        assert cell.text == "42"


# ── Block ──

class TestBlock:
    def test_text_block(self):
        b = Block.from_dict({"type": "text", "text": "Hello world", "style": "Normal"})
        assert b.type == "text"
        assert b.text == "Hello world"
        assert b.style == "Normal"

    def test_heading_block(self):
        b = Block.from_dict({"type": "heading", "text": "Title", "level": 2})
        assert b.type == "heading"
        assert b.level == 2

    def test_table_block(self):
        b = Block.from_dict({
            "type": "table",
            "headers": ["A", "B"],
            "rows": [["1", "2"], [{"text": "3", "colSpan": 2, "merged": True}]],
        })
        assert b.type == "table"
        assert len(b.headers) == 2
        assert b.headers[0].text == "A"
        assert len(b.rows) == 2
        assert b.rows[1][0].col_span == 2

    def test_change_block(self):
        b = Block.from_dict({
            "type": "change",
            "text": "deleted text",
            "changeType": "deletion",
            "author": "Alice",
            "date": "2024-01-01",
        })
        assert b.change_type == "deletion"
        assert b.author == "Alice"

    def test_list_block(self):
        b = Block.from_dict({"type": "list", "items": ["a", "b"], "ordered": True})
        assert b.items == ["a", "b"]
        assert b.ordered is True

    def test_image_block(self):
        b = Block.from_dict({
            "type": "image",
            "description": "chart",
            "mime": "image/png",
            "dataLength": 1024,
        })
        assert b.description == "chart"
        assert b.mime == "image/png"
        assert b.data_length == 1024

    def test_section_block(self):
        b = Block.from_dict({
            "type": "section",
            "kind": "header",
            "blocks": [{"type": "text", "text": "inner"}],
        })
        assert b.kind == "header"
        assert len(b.children) == 1
        assert b.children[0].text == "inner"

    def test_defaults(self):
        b = Block.from_dict({})
        assert b.type == ""
        assert b.text == ""
        assert b.level == 0
        assert b.headers == []
        assert b.rows == []
        assert b.children == []


# ── Metadata / Summary ──

class TestMetadata:
    def test_from_dict(self):
        m = DocMetadata.from_dict({
            "title": "Report",
            "author": "Bob",
            "created": "2024-01-01",
            "modified": "2024-06-01",
            "pageCount": 5,
        })
        assert m.title == "Report"
        assert m.page_count == 5

    def test_defaults(self):
        m = DocMetadata.from_dict({})
        assert m.title == ""
        assert m.page_count == 0
        assert m.properties == []

    def test_properties(self):
        m = DocMetadata.from_dict({
            "author": "Jesse Rosenthal",
            "properties": [
                {"source": "docProps/app.xml", "path": "Properties/TotalTime", "name": "TotalTime", "value": "25"},
                {"source": "docProps/core.xml", "path": "cp:coreProperties/dcterms:created",
                 "name": "dcterms:created", "value": "2016-05-09T20:15:00Z", "type": "dcterms:W3CDTF"},
                "not a property",
            ],
        })
        assert len(m.properties) == 2
        assert m.properties[0].source == "docProps/app.xml"
        assert m.properties[0].type == ""
        assert m.properties[1].type == "dcterms:W3CDTF"
        assert m.property("TotalTime") == "25"
        assert m.property("cp:revision") is None


class TestSummary:
    def test_from_dict(self):
        s = Summary.from_dict({"totalBlocks": 10, "headings": 3, "tables": 2, "images": 1, "changes": 4})
        assert s.total_blocks == 10
        assert s.changes == 4


# ── ParseResult ──

class TestParseResult:
    def test_full(self):
        r = ParseResult.from_dict({
            "status": "ok",
            "filename": "test.docx",
            "format": "docx",
            "blocks": [{"type": "text", "text": "hi"}],
            "metadata": {"title": "T"},
            "summary": {"totalBlocks": 1},
        })
        assert r.status == "ok"
        assert r.filename == "test.docx"
        assert len(r.blocks) == 1
        assert r.metadata.title == "T"
        assert r.summary.total_blocks == 1

    def test_empty(self):
        r = ParseResult.from_dict({})
        assert r.blocks == []
        assert r.metadata.title == ""

    def test_nodes_defaults_empty(self):
        r = ParseResult.from_dict({"status": "ok", "format": "blocks"})
        assert r.nodes == []


# ── HealthResult / FormatsResult ──

class TestHealthResult:
    def test_from_dict(self):
        h = HealthResult.from_dict({"status": "ok", "version": "1.0", "service": "docparse", "formats_parse": 12, "formats_generate": 9})
        assert h.status == "ok"
        assert h.formats_parse == 12


class TestFormatsResult:
    def test_from_dict(self):
        f = FormatsResult.from_dict({"parse": ["docx", "pdf"], "generate": ["html"], "ai_required": ["pdf"]})
        assert "docx" in f.parse
        assert f.ai_required == ["pdf"]


# ── Key management types ──

class TestKeyTypes:
    def test_quota(self):
        q = Quota.from_dict({"requestsPerDay": 100, "requestsPerMonth": 1000, "aiLimitPerRequest": 5, "fsLimitPerRequest": 10})
        assert q.requests_per_day == 100

    def test_key_info(self):
        k = KeyInfo.from_dict({"status": "active", "key": "dp_abc", "keyId": "k1", "label": "test", "tier": "free", "created": "2024-01-01", "quota": {"requestsPerDay": 50}})
        assert k.key == "dp_abc"
        assert k.quota.requests_per_day == 50

    def test_usage_info(self):
        u = UsageInfo.from_dict({"status": "ok", "keyId": "k1", "tier": "free", "usage": {"requestsToday": 5}, "quota": {"requestsPerDay": 50}})
        assert u.usage.requests_today == 5


# ── Unstructured compat types ──

class TestElement:
    def test_from_dict(self):
        e = Element.from_dict({
            "type": "NarrativeText",
            "element_id": "abc123",
            "text": "Hello",
            "metadata": {"filename": "test.docx", "filetype": "docx"},
        })
        assert e.type == "NarrativeText"
        assert e.metadata.filename == "test.docx"


# ── FormatsResult helpers (#6) ──

class TestFormatsResultHelpers:
    def _f(self):
        return FormatsResult(
            parse=["docx", "pdf", "html"],
            generate=["docx", "html"],
            ai_required=["pdf"],
        )

    def test_supports_basic(self):
        assert self._f().supports("docx") is True
        assert self._f().supports("xlsx") is False

    def test_supports_case_insensitive(self):
        assert self._f().supports("DOCX") is True

    def test_supports_strips_leading_dot(self):
        assert self._f().supports(".docx") is True
        assert self._f().supports(".PDF") is True

    def test_supports_generate(self):
        assert self._f().supports("docx", "generate") is True
        assert self._f().supports("pdf", "generate") is False

    def test_is_deterministic(self):
        f = self._f()
        assert f.is_deterministic("docx") is True
        assert f.is_deterministic("html") is True
        assert f.is_deterministic("pdf") is False  # AI-required
        assert f.is_deterministic("xlsx") is False  # not supported

    def test_is_deterministic_case_insensitive(self):
        assert self._f().is_deterministic(".DOCX") is True


# ── ParseResult.text field (#2) ──

class TestParseResultText:
    def test_text_default_empty(self):
        r = ParseResult.from_dict({"status": "ok", "blocks": []})
        assert r.text == ""

    def test_text_populated_from_dict(self):
        r = ParseResult.from_dict({"status": "ok", "text": "# Heading"})
        assert r.text == "# Heading"


# ── Errors ──

class TestErrors:
    def test_docparse_error(self):
        e = DocParseError("fail", 500)
        assert str(e) == "fail"
        assert e.status_code == 500

    def test_auth_error(self):
        e = AuthError("bad key", 401)
        assert isinstance(e, DocParseError)
        assert e.status_code == 401

    def test_quota_error(self):
        e = QuotaError("over limit", tier="free", used=100, limit=50)
        assert e.status_code == 429
        assert e.tier == "free"

    def test_docparse_error_details(self):
        err = DocParseError("bad", details={"field": "name"}, request_id="req_123")
        assert err.details == {"field": "name"}
        assert err.request_id == "req_123"

    def test_docparse_error_details_defaults(self):
        err = DocParseError("oops")
        assert err.details is None
        assert err.request_id == ""


# ── ResponseMeta ──

class TestResponseMeta:
    def test_response_meta_from_headers(self):
        headers = {
            "X-Request-Id": "req_abc123",
            "X-DocParse-Tier": "pro",
            "X-DocParse-Quota-Remaining-Day": "195",
            "X-DocParse-Quota-Remaining-Month": "9800",
            "X-DocParse-Quota-Remaining-Ai": "450",
            "X-AilangParse-Format": "docx",
            "X-AilangParse-Replayable": "true",
        }
        meta = ResponseMeta.from_headers(headers)
        assert meta.request_id == "req_abc123"
        assert meta.tier == "pro"
        assert meta.quota_remaining_day == 195
        assert meta.quota_remaining_month == 9800
        assert meta.quota_remaining_ai == 450
        assert meta.format == "docx"
        assert meta.replayable is True

    def test_response_meta_defaults(self):
        meta = ResponseMeta.from_headers({})
        assert meta.request_id == ""
        assert meta.tier == ""
        assert meta.quota_remaining_day == -1
        assert meta.quota_remaining_month == -1
        assert meta.quota_remaining_ai == -1
        assert meta.format == ""
        assert meta.replayable is False

    def test_response_meta_non_numeric_quota(self):
        headers = {"X-DocParse-Quota-Remaining-Day": "not-a-number"}
        meta = ResponseMeta.from_headers(headers)
        assert meta.quota_remaining_day == -1


def test_inline_runs_decode():
    """runs / item_runs decode with the right flags, and stay empty when absent."""
    from ailang_parse.types import Block, InlineRun

    b = Block.from_dict({
        "type": "text",
        "text": "plain bold x2",
        "runs": [
            {"text": "plain "},
            {"text": "bold", "bold": True},
            {"text": "2", "vertAlign": "superscript"},
        ],
    })
    assert [r.text for r in b.runs] == ["plain ", "bold", "2"]
    assert [r.bold for r in b.runs] == [False, True, False]
    assert b.runs[2].vert_align == "superscript"

    # itemRuns is parallel to items; an unformatted item is an empty list
    l = Block.from_dict({
        "type": "list",
        "items": ["one", "two"],
        "itemRuns": [[{"text": "one", "italic": True}], []],
    })
    assert len(l.item_runs) == len(l.items)
    assert l.item_runs[0][0].italic is True
    assert l.item_runs[1] == []

    # A block with no formatting keeps the pre-InlineRun shape
    plain = Block.from_dict({"type": "text", "text": "nothing here"})
    assert plain.runs == []
    assert plain.item_runs == []


def test_convert_result_decodes_both_encodings():
    """encoding is load-bearing: base64 for containers, utf8 for html/md/qmd."""
    import base64
    from ailang_parse.types import ConvertResult

    zip_bytes = b"PK\x03\x04fakezip"
    r = ConvertResult.from_dict({
        "status": "success", "request_id": "req_c1",
        "source_format": "zip-office", "source_subtype": "docx",
        "target": "pptx", "filename": "report.pptx",
        "content_type": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "encoding": "base64", "size_bytes": len(zip_bytes),
        "content": base64.b64encode(zip_bytes).decode(),
    })
    assert r.content == zip_bytes
    assert r.filename == "report.pptx"
    assert r.source_subtype == "docx"
    assert r.size_bytes == len(zip_bytes)

    t = ConvertResult.from_dict({
        "status": "success", "target": "md", "filename": "a.md",
        "encoding": "utf8", "content": "# Hello",
    })
    assert t.text == "# Hello"
    assert t.content == b"# Hello"


def test_inline_run_href():
    from ailang_parse.types import Block
    b = Block.from_dict({"type": "text", "runs": [
        {"text": "docs", "href": "https://example.com"}, {"text": " plain"}]})
    assert b.runs[0].href == "https://example.com"
    assert b.runs[1].href == ""


def test_inline_run_highlight_and_block_bookmarks():
    b = Block.from_dict({
        "type": "heading",
        "text": "Overview",
        "level": 1,
        "bookmarks": ["overview", "intro"],
        "runs": [
            {"text": "Over", "highlight": "#ffff00"},
            {"text": "view"},
        ],
    })
    assert b.bookmarks == ["overview", "intro"]
    assert b.runs[0].highlight == "#ffff00"
    assert b.runs[1].highlight == ""

    plain = Block.from_dict({"type": "text", "text": "no bookmarks"})
    assert plain.bookmarks == []
    assert plain.runs == []


class TestCitationAnchors:
    def test_full_document_and_slices(self):
        from ailang_parse import SourceLocation, ItemAnchor
        plain = "Termination\nEither party may terminate.\nFee\n$100\nItem A\nItem B\nPlease review"
        r = ParseResult.from_dict({
            "status": "success",
            "filename": "msa.docx",
            "format": "zip-office",
            "plainText": plain,
            "blocks": [
                {
                    "type": "heading",
                    "id": "blk_111111111111",
                    "text": "Termination",
                    "level": 2,
                    "source": {"part": "word/document.xml", "path": "body/p[0]", "page": 2, "bbox": [72, 120.5, 540, 140]},
                    "charStart": 0,
                    "charEnd": 11,
                },
                {
                    "type": "text",
                    "id": "blk_222222222222",
                    "text": "Either party may terminate.",
                    "source": {"part": "word/document.xml", "path": "body/p[1]"},
                    "charStart": 12,
                    "charEnd": 39,
                },
                {
                    "type": "table",
                    "id": "blk_333333333333",
                    "source": {"part": "word/document.xml", "path": "body/tbl[0]"},
                    "charStart": 40,
                    "charEnd": 48,
                    "headers": [
                        {"text": "Fee", "id": "blk_333333333334", "source": {"part": "word/document.xml", "path": "body/tbl[0]/tr[0]/tc[0]"}, "charStart": 40, "charEnd": 43},
                    ],
                    "rows": [
                        [{"text": "$100", "id": "blk_333333333335", "source": {"part": "word/document.xml", "path": "body/tbl[0]/tr[1]/tc[0]"}, "charStart": 44, "charEnd": 48}],
                    ],
                },
                {
                    "type": "list",
                    "id": "blk_444444444444",
                    "items": ["Item A", "Item B"],
                    "source": {"part": "word/document.xml", "path": "body/list[0]"},
                    "charStart": 49,
                    "charEnd": 62,
                    "itemAnchors": [
                        {"id": "blk_444444444445", "source": {"part": "word/document.xml", "path": "body/list[0]/li[0]"}, "charStart": 49, "charEnd": 55},
                        {"id": "blk_444444444446", "source": {"part": "word/document.xml", "path": "body/list[0]/li[1]"}, "charStart": 56, "charEnd": 62},
                    ],
                },
                {
                    "type": "comment",
                    "id": "7",
                    "blockId": "blk_555555555555",
                    "parentId": "3",
                    "text": "Please review",
                    "anchored": True,
                    "anchorKind": "range",
                    "anchorText": "terminate",
                    "anchorBlockId": "blk_222222222222",
                    "anchorCharStart": 29,
                    "anchorCharEnd": 38,
                    "source": {"part": "word/comments.xml", "path": "comments/c[7]"},
                    "charStart": 63,
                    "charEnd": 76,
                },
            ],
        })

        assert r.plain_text == plain
        h = r.blocks[0]
        assert isinstance(h.source, SourceLocation)
        assert h.source.page == 2
        assert h.source.bbox == [72.0, 120.5, 540.0, 140.0]
        assert h.char_start == 0
        assert r.plain_text[h.char_start:h.char_end] == h.text

        cell = r.blocks[2].rows[0][0]
        assert cell.id == "blk_333333333335"
        assert r.plain_text[cell.char_start:cell.char_end] == "$100"

        lst = r.blocks[3]
        assert len(lst.item_anchors) == 2
        assert isinstance(lst.item_anchors[0], ItemAnchor)
        assert r.plain_text[lst.item_anchors[1].char_start:lst.item_anchors[1].char_end] == "Item B"

        cm = r.blocks[4]
        assert cm.id == "7"
        assert cm.parent_id == "3"
        assert cm.block_id == "blk_555555555555"
        assert cm.anchor_block_id == "blk_222222222222"
        assert r.plain_text[cm.anchor_char_start:cm.anchor_char_end] == "terminate"

    def test_defaults_and_negative_one_preserved(self):
        legacy = Block.from_dict({"type": "text", "text": "hi"})
        assert legacy.source is None
        assert legacy.char_start is None
        assert legacy.char_end is None
        assert legacy.item_anchors == []
        assert legacy.block_id == ""
        assert legacy.anchor_block_id == ""
        assert legacy.anchor_char_start is None
        assert legacy.anchor_char_end is None

        unanchored = Block.from_dict({
            "type": "comment",
            "id": "9",
            "anchorBlockId": "",
            "anchorCharStart": -1,
            "anchorCharEnd": -1,
        })
        assert unanchored.anchor_char_start == -1
        assert unanchored.anchor_char_end == -1

        assert ParseResult.from_dict({"status": "ok"}).plain_text == ""
