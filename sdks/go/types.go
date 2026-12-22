// Package docparse provides a Go client for the AILANG Parse document parsing API.
package docparse

import (
	"encoding/json"
	"strings"
)

// Block represents a parsed content block (11 variants discriminated by Type).
// InlineRun is a run of text with uniform character formatting inside a
// paragraph. Populated by the DOCX, HTML, PPTX and ODT parsers; empty when the
// source carried no inline formatting.
//
// Text and the block's Text are allowed to differ: HTML keeps Markdown markers
// in Text for readability while Runs carries the same formatting structurally.
// Text is for reading, runs are for rendering.
type InlineRun struct {
	Text      string `json:"text"`
	Bold      bool   `json:"bold,omitempty"`
	Italic    bool   `json:"italic,omitempty"`
	Underline bool   `json:"underline,omitempty"`
	Strike    bool   `json:"strike,omitempty"`
	Code      bool   `json:"code,omitempty"`
	// Href is the link target; empty when the run is not a link.
	Href      string `json:"href,omitempty"`
	VertAlign string `json:"vertAlign,omitempty"`
	Color     string `json:"color,omitempty"`
	// Highlight is the background highlight colour, "#rrggbb" lowercase; empty when absent.
	Highlight string `json:"highlight,omitempty"`
}

// SourceLocation identifies where a block, table cell, or list item
// originated inside the source document.
type SourceLocation struct {
	Part string    `json:"part"`
	Path string    `json:"path"`
	Page *int      `json:"page,omitempty"`
	BBox []float64 `json:"bbox,omitempty"`
}

// ItemAnchor provides the deterministic ID, source location, and character
// offsets within ParseResult.PlainText for a single list item.
type ItemAnchor struct {
	ID        string         `json:"id"`
	Source    SourceLocation `json:"source"`
	CharStart int            `json:"charStart"`
	CharEnd   int            `json:"charEnd"`
}

type Block struct {
	Type string `json:"type"` // text, heading, table, list, image, audio, video, section, change, link, comment

	// TextBlock / HeadingBlock / ChangeBlock
	Text  string `json:"text,omitempty"`
	Level int    `json:"level,omitempty"`
	Style string `json:"style,omitempty"`

	// ChangeBlock
	ChangeType string `json:"changeType,omitempty"`
	Author     string `json:"author,omitempty"`
	Date       string `json:"date,omitempty"`

	// TableBlock
	Headers []Cell   `json:"headers,omitempty"`
	Rows    [][]Cell `json:"rows,omitempty"`

	// ListBlock
	Items   []string `json:"items,omitempty"`
	Ordered bool     `json:"ordered,omitempty"`

	// Inline character formatting. Runs applies to text/heading blocks;
	// ItemRuns is parallel to Items — same length, or empty.
	Runs     []InlineRun   `json:"runs,omitempty"`
	ItemRuns [][]InlineRun `json:"itemRuns,omitempty"`

	// ImageBlock / AudioBlock / VideoBlock
	Description   string `json:"description,omitempty"`
	Transcription string `json:"transcription,omitempty"`
	Mime          string `json:"mime,omitempty"`
	DataLength    int    `json:"dataLength,omitempty"`

	// CommentBlock. ID is the comment ID for comment blocks (so ParentID
	// threading stays intact) and the deterministic "blk_<12-hex>" citation ID
	// for all other block types. AnchorText is the span of document text the
	// comment annotates. When Anchored is false the anchor could not be
	// resolved and AnchorText is empty — treat the comment as having no known
	// target rather than inferring one from nearby blocks.
	ID               string `json:"id,omitempty"`
	AnchorText       string `json:"anchorText,omitempty"`
	AnchorKind       string `json:"anchorKind,omitempty"` // range, point, cell, slide, none
	Anchored         bool   `json:"anchored,omitempty"`
	AnchorBlockIndex int    `json:"anchorBlockIndex,omitempty"`
	ParentID         string `json:"parentId,omitempty"` // set on threaded replies
	Resolved         bool   `json:"resolved,omitempty"`

	// Citation anchors (deterministic IDs, source coordinates, and offsets
	// into ParseResult.PlainText). On comment blocks, ID remains the comment
	// ID for ParentID threading while BlockID carries the "blk_<12-hex>" ID.
	BlockID         string          `json:"blockId,omitempty"`
	Source          *SourceLocation `json:"source,omitempty"`
	CharStart       *int            `json:"charStart,omitempty"`
	CharEnd         *int            `json:"charEnd,omitempty"`
	ItemAnchors     []ItemAnchor    `json:"itemAnchors,omitempty"`
	AnchorBlockID   string          `json:"anchorBlockId,omitempty"`
	AnchorCharStart *int            `json:"anchorCharStart,omitempty"`
	AnchorCharEnd   *int            `json:"anchorCharEnd,omitempty"`

	// ItemLevels is the nesting depth per list item, parallel to Items;
	// empty for a flat list.
	ItemLevels []int `json:"itemLevels,omitempty"`

	// Bookmarks names the bookmark anchors that start inside a text or heading
	// block (e.g. for internal "#name" links); empty when absent.
	Bookmarks []string `json:"bookmarks,omitempty"`

	// SectionBlock (recursive). Name is the container's own identity (sheet
	// name, slide title, chapter); empty for sections with no name of their own.
	Kind     string  `json:"kind,omitempty"`
	Name     string  `json:"name,omitempty"`
	Children []Block `json:"blocks,omitempty"`
}

// Cell represents a table cell (simple text or merged).
type Cell struct {
	Text    string `json:"text"`
	ColSpan int    `json:"colSpan,omitempty"`
	Merged  bool   `json:"merged,omitempty"`
	// "" | "left" | "center" | "right"; empty means unspecified.
	Align string `json:"align,omitempty"`
	// Direct cell colour, "#rrggbb" lowercase; empty means none was specified
	// (not white). Fill is the background, Color the cell-level font colour.
	Fill  string      `json:"fill,omitempty"`
	Color string      `json:"color,omitempty"`
	Runs  []InlineRun `json:"runs,omitempty"`
	// Citation anchor fields for this cell (offsets into ParseResult.PlainText).
	ID        string          `json:"id,omitempty"`
	Source    *SourceLocation `json:"source,omitempty"`
	CharStart *int            `json:"charStart,omitempty"`
	CharEnd   *int            `json:"charEnd,omitempty"`
}

// UnmarshalJSON handles both string ("A") and object ({"text":"A","colSpan":2}) forms.
func (c *Cell) UnmarshalJSON(data []byte) error {
	// Try string first
	var s string
	if err := json.Unmarshal(data, &s); err == nil {
		*c = Cell{Text: s, ColSpan: 1}
		return nil
	}
	// Otherwise unmarshal as struct
	type cellAlias Cell
	var alias cellAlias
	if err := json.Unmarshal(data, &alias); err != nil {
		return err
	}
	*c = Cell(alias)
	if c.ColSpan == 0 {
		c.ColSpan = 1
	}
	return nil
}

// DocMetadata contains document metadata.
type DocMetadata struct {
	Title     string `json:"title"`
	Author    string `json:"author"`
	Created   string `json:"created"`
	Modified  string `json:"modified"`
	PageCount int    `json:"pageCount"`
	// Properties holds every property the document records, verbatim:
	// editing time and authorship history (TotalTime, cp:revision,
	// cp:lastModifiedBy, meta:editing-duration, ...). Empty for formats
	// without property parts.
	Properties []DocProperty `json:"properties,omitempty"`
}

// DocProperty is one document property exactly as the file records it
// (OOXML docProps/core.xml, app.xml, custom.xml; ODF meta.xml). Name is the
// file's qualified name (dc:creator, TotalTime) or a custom property's name;
// Value is untranslated; Type is the declared type (xsi:type, vt:*) or "";
// Source is the part and Path the element path inside it.
type DocProperty struct {
	Source string `json:"source"`
	Path   string `json:"path"`
	Name   string `json:"name"`
	Value  string `json:"value"`
	Type   string `json:"type,omitempty"`
}

// Property returns the value of the first property with this name and
// whether there was one.
func (m DocMetadata) Property(name string) (string, bool) {
	for _, p := range m.Properties {
		if p.Name == name {
			return p.Value, true
		}
	}
	return "", false
}

// Summary contains block count summary.
type Summary struct {
	TotalBlocks int `json:"totalBlocks"`
	Headings    int `json:"headings"`
	Tables      int `json:"tables"`
	Images      int `json:"images"`
	Changes     int `json:"changes"`
}

// Section is a heading-delimited section of a document.
// Returned when outputFormat="markdown+metadata".
type Section struct {
	Heading  string `json:"heading"`
	Level    int    `json:"level"`
	Markdown string `json:"markdown"`
}

// ResponseMeta contains metadata extracted from API response HTTP headers.
type ResponseMeta struct {
	RequestID           string `json:"requestId"`
	Tier                string `json:"tier"`
	QuotaRemainingDay   int    `json:"quotaRemainingDay"`
	QuotaRemainingMonth int    `json:"quotaRemainingMonth"`
	QuotaRemainingAI    int    `json:"quotaRemainingAi"`
	Format              string `json:"format"`
	Replayable          bool   `json:"replayable"`
}

// ParseResult is the response from /api/v1/parse.
type ParseResult struct {
	Status   string      `json:"status"`
	Filename string      `json:"filename"`
	Format   string      `json:"format"`
	Blocks   []Block     `json:"blocks"`
	Metadata DocMetadata `json:"metadata"`
	Summary  Summary     `json:"summary"`
	// Text is the raw rendered output for outputFormat="markdown" / "html".
	// Empty for the default "blocks" output, which populates Blocks instead.
	Text string `json:"text,omitempty"`
	// PlainText is the canonical whole-document plain text matching block,
	// cell, and list-item character offsets (charStart/charEnd).
	PlainText string `json:"plainText,omitempty"`
	// Markdown is the full rendered markdown body for outputFormat="markdown+metadata".
	Markdown string `json:"markdown,omitempty"`
	// Sections are heading-sliced document sections for outputFormat="markdown+metadata".
	Sections []Section `json:"sections,omitempty"`
	// Nodes holds the A2UI adjacency-list for outputFormat="a2ui".
	Nodes []interface{} `json:"-"`
	// ResponseMeta contains request ID, tier, and quota remaining from HTTP headers.
	ResponseMeta *ResponseMeta `json:"-"`
}

// HealthResult is the response from /api/v1/health.
type HealthResult struct {
	Status         string  `json:"status"`
	Version        string  `json:"version"`
	Service        string  `json:"service"`
	FormatsParse   float64 `json:"formats_parse"`
	FormatsGenerate float64 `json:"formats_generate"`
}

// FormatsResult is the response from /api/v1/formats.
type FormatsResult struct {
	Parse      []string `json:"parse"`
	Generate   []string `json:"generate"`
	AIRequired []string `json:"ai_required"`
	Status     string   `json:"status"`
}

// normalizeFormat lowercases and strips a leading "." for tolerant matching.
func normalizeFormat(fmt string) string {
	return strings.TrimPrefix(strings.ToLower(fmt), ".")
}

// Supports reports whether fmt is supported for the given operation
// ("parse" or "generate"). Case-insensitive and tolerant of a leading ".".
func (f *FormatsResult) Supports(format, operation string) bool {
	target := normalizeFormat(format)
	haystack := f.Parse
	if operation == "generate" {
		haystack = f.Generate
	}
	for _, x := range haystack {
		if normalizeFormat(x) == target {
			return true
		}
	}
	return false
}

// IsDeterministic reports whether fmt is parseable without an AI backend.
// True iff Supports(fmt, "parse") and fmt is not in AIRequired.
func (f *FormatsResult) IsDeterministic(format string) bool {
	if !f.Supports(format, "parse") {
		return false
	}
	target := normalizeFormat(format)
	for _, x := range f.AIRequired {
		if normalizeFormat(x) == target {
			return false
		}
	}
	return true
}

// Quota contains tier quota limits.
type Quota struct {
	RequestsPerDay     int `json:"requestsPerDay"`
	RequestsPerMonth   int `json:"requestsPerMonth"`
	AILimitPerRequest  int `json:"aiLimitPerRequest"`
	FSLimitPerRequest  int `json:"fsLimitPerRequest"`
}

// KeyInfo is the response from the device auth approve/poll endpoints.
type KeyInfo struct {
	Status  string `json:"status"`
	Key     string `json:"key"`
	KeyID   string `json:"keyId"`
	Label   string `json:"label"`
	Tier    string `json:"tier"`
	Created string `json:"created"`
	Quota   Quota  `json:"quota"`
	Message string `json:"message,omitempty"`
}

// Usage contains usage counters.
type Usage struct {
	RequestsToday      int `json:"requestsToday"`
	RequestsThisMonth  int `json:"requestsThisMonth"`
	TotalRequests      int `json:"totalRequests"`
}

// UsageInfo is the response from /api/v1/keys/usage.
type UsageInfo struct {
	Status string `json:"status"`
	KeyID  string `json:"keyId"`
	Tier   string `json:"tier"`
	Usage  Usage  `json:"usage"`
	Quota  Quota  `json:"quota"`
}

// Element is an Unstructured-compatible document element.
type Element struct {
	Type      string          `json:"type"`
	ElementID string          `json:"element_id"`
	Text      string          `json:"text"`
	Metadata  ElementMetadata `json:"metadata"`
}

// ElementMetadata contains Unstructured-compatible element metadata.
type ElementMetadata struct {
	Filename      string `json:"filename,omitempty"`
	Filetype      string `json:"filetype,omitempty"`
	CategoryDepth int    `json:"category_depth,omitempty"`
	ImageMimeType string `json:"image_mime_type,omitempty"`
	TextAsHTML    string `json:"text_as_html,omitempty"`
}

// serveAPIResponse is the outer wrapper from ailang serve-api.
type serveAPIResponse struct {
	Result    string `json:"result"`
	Module    string `json:"module"`
	Func      string `json:"func"`
	ElapsedMs int    `json:"elapsed_ms"`
	Error     string `json:"error,omitempty"`
}
