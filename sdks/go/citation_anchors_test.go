package docparse

import (
	"encoding/json"
	"testing"
)

func intPtr(v int) *int { return &v }

func TestCitationAnchorsDecodeAndSlice(t *testing.T) {
	raw := `{
		"status": "success",
		"filename": "msa.docx",
		"format": "zip-office",
		"plainText": "Termination\nEither party may terminate.\nFee\n$100\nItem A\nItem B\nPlease review",
		"blocks": [
			{
				"type": "heading",
				"id": "blk_111111111111",
				"text": "Termination",
				"level": 2,
				"source": {"part": "word/document.xml", "path": "body/p[0]", "page": 2, "bbox": [72.0, 120.5, 540.0, 140.0]},
				"charStart": 0,
				"charEnd": 11
			},
			{
				"type": "text",
				"id": "blk_222222222222",
				"text": "Either party may terminate.",
				"source": {"part": "word/document.xml", "path": "body/p[1]"},
				"charStart": 12,
				"charEnd": 39
			},
			{
				"type": "table",
				"id": "blk_333333333333",
				"source": {"part": "word/document.xml", "path": "body/tbl[0]"},
				"charStart": 40,
				"charEnd": 48,
				"headers": [
					{
						"text": "Fee",
						"id": "blk_333333333334",
						"source": {"part": "word/document.xml", "path": "body/tbl[0]/tr[0]/tc[0]"},
						"charStart": 40,
						"charEnd": 43
					}
				],
				"rows": [
					[
						{
							"text": "$100",
							"id": "blk_333333333335",
							"source": {"part": "word/document.xml", "path": "body/tbl[0]/tr[1]/tc[0]"},
							"charStart": 44,
							"charEnd": 48
						}
					]
				]
			},
			{
				"type": "list",
				"id": "blk_444444444444",
				"items": ["Item A", "Item B"],
				"source": {"part": "word/document.xml", "path": "body/list[0]"},
				"charStart": 49,
				"charEnd": 62,
				"itemAnchors": [
					{
						"id": "blk_444444444445",
						"source": {"part": "word/document.xml", "path": "body/list[0]/li[0]"},
						"charStart": 49,
						"charEnd": 55
					},
					{
						"id": "blk_444444444446",
						"source": {"part": "word/document.xml", "path": "body/list[0]/li[1]"},
						"charStart": 56,
						"charEnd": 62
					}
				]
			},
			{
				"type": "comment",
				"id": "7",
				"blockId": "blk_555555555555",
				"parentId": "3",
				"text": "Please review",
				"author": "Alice",
				"anchored": true,
				"anchorKind": "range",
				"anchorText": "terminate",
				"anchorBlockIndex": 1,
				"anchorBlockId": "blk_222222222222",
				"anchorCharStart": 29,
				"anchorCharEnd": 38,
				"source": {"part": "word/comments.xml", "path": "comments/c[7]"},
				"charStart": 63,
				"charEnd": 76
			}
		],
		"metadata": {},
		"summary": {"totalBlocks": 5}
	}`

	var res ParseResult
	if err := json.Unmarshal([]byte(raw), &res); err != nil {
		t.Fatalf("unmarshal: %v", err)
	}

	if res.PlainText == "" {
		t.Fatal("expected plainText to be populated")
	}

	// Heading with charStart=0, page, bbox
	h := res.Blocks[0]
	if h.ID != "blk_111111111111" {
		t.Fatalf("unexpected heading id: %q", h.ID)
	}
	if h.Source == nil || h.Source.Part != "word/document.xml" || h.Source.Path != "body/p[0]" {
		t.Fatalf("unexpected heading source: %+v", h.Source)
	}
	if h.Source.Page == nil || *h.Source.Page != 2 || len(h.Source.BBox) != 4 {
		t.Fatalf("unexpected page/bbox: %+v", h.Source)
	}
	if h.CharStart == nil || *h.CharStart != 0 || h.CharEnd == nil || *h.CharEnd != 11 {
		t.Fatalf("unexpected heading offsets: %v %v", h.CharStart, h.CharEnd)
	}
	if got := res.PlainText[*h.CharStart:*h.CharEnd]; got != h.Text {
		t.Fatalf("heading slice = %q, want %q", got, h.Text)
	}

	// Table cell anchors
	tbl := res.Blocks[2]
	hdr := tbl.Headers[0]
	if hdr.ID != "blk_333333333334" || hdr.Source == nil || hdr.CharStart == nil || hdr.CharEnd == nil {
		t.Fatalf("missing header cell anchor: %+v", hdr)
	}
	if got := res.PlainText[*hdr.CharStart:*hdr.CharEnd]; got != "Fee" {
		t.Fatalf("header slice = %q, want Fee", got)
	}
	cell := tbl.Rows[0][0]
	if cell.ID != "blk_333333333335" || cell.CharStart == nil || cell.CharEnd == nil {
		t.Fatalf("missing body cell anchor: %+v", cell)
	}
	if got := res.PlainText[*cell.CharStart:*cell.CharEnd]; got != "$100" {
		t.Fatalf("cell slice = %q, want $100", got)
	}

	// List item anchors
	lst := res.Blocks[3]
	if len(lst.ItemAnchors) != len(lst.Items) {
		t.Fatalf("itemAnchors len = %d, want %d", len(lst.ItemAnchors), len(lst.Items))
	}
	for i, a := range lst.ItemAnchors {
		if got := res.PlainText[a.CharStart:a.CharEnd]; got != lst.Items[i] {
			t.Fatalf("item %d slice = %q, want %q", i, got, lst.Items[i])
		}
	}

	// Comment preserves id/parentId and adds blockId + anchorBlockId + anchor span
	c := res.Blocks[4]
	if c.ID != "7" || c.ParentID != "3" || c.BlockID != "blk_555555555555" {
		t.Fatalf("comment IDs wrong: id=%q parentId=%q blockId=%q", c.ID, c.ParentID, c.BlockID)
	}
	if c.AnchorBlockID != "blk_222222222222" {
		t.Fatalf("unexpected anchorBlockId: %q", c.AnchorBlockID)
	}
	if c.AnchorCharStart == nil || c.AnchorCharEnd == nil {
		t.Fatalf("missing comment anchor offsets: %v %v", c.AnchorCharStart, c.AnchorCharEnd)
	}
	if got := res.PlainText[*c.AnchorCharStart:*c.AnchorCharEnd]; got != "terminate" {
		t.Fatalf("comment anchor slice = %q, want terminate", got)
	}
}

func TestCitationAnchorsZeroOffsetRoundTripAndCompactCellReset(t *testing.T) {
	b := Block{
		Type:      "text",
		ID:        "blk_000000000001",
		Text:      "Hi",
		CharStart: intPtr(0),
		CharEnd:   intPtr(2),
	}
	out, err := json.Marshal(b)
	if err != nil {
		t.Fatal(err)
	}
	var obj map[string]any
	if err := json.Unmarshal(out, &obj); err != nil {
		t.Fatal(err)
	}
	if obj["charStart"] != float64(0) || obj["charEnd"] != float64(2) {
		t.Fatalf("charStart=0 must not be omitted: %s", out)
	}

	var c Cell
	if err := json.Unmarshal([]byte(`{"text":"A","id":"blk_aaaaaaaaaaaa","source":{"part":"word/document.xml","path":"body/tbl[0]/tr[0]/tc[0]"},"charStart":0,"charEnd":1}`), &c); err != nil {
		t.Fatal(err)
	}
	if c.ID == "" || c.Source == nil || c.CharStart == nil || *c.CharStart != 0 {
		t.Fatalf("expected cell anchor fields: %+v", c)
	}
	if err := json.Unmarshal([]byte(`"plain"`), &c); err != nil {
		t.Fatal(err)
	}
	if c.ID != "" || c.Source != nil || c.CharStart != nil || c.CharEnd != nil {
		t.Fatalf("stale anchor fields after compact cell: %+v", c)
	}
}
