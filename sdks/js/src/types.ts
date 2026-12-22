/** AILANG Parse types — Block ADT, ParseResult, metadata, errors. */

// ── Errors ──

export interface DocParseErrorOpts {
  statusCode?: number;
  suggestedFix?: string;
  details?: Record<string, unknown> | null;
  requestId?: string;
  replayable?: boolean;
  /** Machine-readable error code, e.g. `"FILE_TOO_LARGE"`. */
  code?: string;
}

export class DocParseError extends Error {
  statusCode: number;
  suggestedFix: string;
  details: Record<string, unknown> | null;
  requestId: string;
  replayable: boolean;
  /**
   * Machine-readable error code from the API's structured error envelope
   * (e.g. `"FILE_TOO_LARGE"`), or `""` when the server sent none.
   */
  code: string;
  /**
   * Backwards-compatible: `new DocParseError("msg")`,
   * `new DocParseError("msg", 500)`, or
   * `new DocParseError("msg", { statusCode: 500, requestId: "r" })`.
   */
  constructor(message: string, statusOrOpts: number | DocParseErrorOpts = 0,
              suggestedFix: string = "",
              details: Record<string, unknown> | null = null,
              requestId: string = "") {
    super(message);
    this.name = "DocParseError";
    if (typeof statusOrOpts === "object" && statusOrOpts !== null) {
      this.statusCode = statusOrOpts.statusCode ?? 0;
      this.suggestedFix = statusOrOpts.suggestedFix ?? "";
      this.details = statusOrOpts.details ?? null;
      this.requestId = statusOrOpts.requestId ?? "";
      this.replayable = statusOrOpts.replayable ?? false;
      this.code = statusOrOpts.code ?? "";
    } else {
      this.statusCode = statusOrOpts;
      this.suggestedFix = suggestedFix;
      this.details = details;
      this.requestId = requestId;
      this.replayable = false;
      this.code = "";
    }
  }
}

/**
 * Largest request body the hosting platform (Cloud Run, HTTP/1) accepts.
 * A direct multipart upload above this never reaches the API, on any tier.
 */
export const MAX_DIRECT_UPLOAD_BYTES = 32 * 1024 * 1024;

/** `DocParseError.code` for a file too large to upload or parse. */
export const FILE_TOO_LARGE = "FILE_TOO_LARGE";

const LARGE_FILE_ROUTES =
  "For larger files, pass a signed or public https URL with parseUrl() " +
  "(or the sourceUrl option); the server fetches it, up to your tier's " +
  "file-size limit. On Business, POST /api/v1/upload/url, PUT the file to " +
  "the returned upload_url, then pass its gcs_ref as parse(\"\", fmt, { gcsRef }).";

/**
 * The structured error for an upload over the platform's request cap.
 * `sizeBytes` is undefined when the SDK did not measure the upload — a 413
 * page that came back from the hosting platform's front end.
 */
export function fileTooLargeError(sizeBytes?: number, requestId = ""): DocParseError {
  const lead = sizeBytes === undefined
    ? "Upload rejected by the hosting platform (HTTP 413)."
    : `File is ${sizeBytes} bytes.`;
  const details: Record<string, unknown> = { limit_bytes: MAX_DIRECT_UPLOAD_BYTES };
  if (sizeBytes !== undefined) details.size_bytes = sizeBytes;
  return new DocParseError(
    `${lead} Direct uploads are limited to 32 MiB (${MAX_DIRECT_UPLOAD_BYTES} bytes) ` +
    `by the hosting platform on every tier. ${LARGE_FILE_ROUTES}`,
    { statusCode: 413, code: FILE_TOO_LARGE, suggestedFix: LARGE_FILE_ROUTES, details, requestId },
  );
}

/** Throw FILE_TOO_LARGE before sending an upload whose size exceeds the cap. */
export function checkUploadSize(sizeBytes: number): void {
  if (sizeBytes > MAX_DIRECT_UPLOAD_BYTES) throw fileTooLargeError(sizeBytes);
}

export class AuthError extends DocParseError {
  constructor(message: string = "Invalid or missing API key",
              opts: DocParseErrorOpts = {}) {
    super(message, { statusCode: 401, ...opts });
    this.name = "AuthError";
  }
}

export interface QuotaErrorOpts extends DocParseErrorOpts {
  tier?: string;
  used?: number;
  limit?: number;
}

export class QuotaError extends DocParseError {
  tier: string;
  used: number;
  limit: number;
  /**
   * Backwards-compatible: legacy positional form
   * `new QuotaError("msg", "free", 100, 50)` and the new opts-bag form
   * `new QuotaError("msg", { tier: "free", requestId: "r" })` both work.
   */
  constructor(message: string = "Quota exceeded",
              tierOrOpts: string | QuotaErrorOpts = {},
              used: number = 0, limit: number = 0) {
    let opts: QuotaErrorOpts;
    if (typeof tierOrOpts === "string") {
      opts = { tier: tierOrOpts, used, limit };
    } else {
      opts = tierOrOpts;
    }
    super(message, { statusCode: 429, ...opts });
    this.name = "QuotaError";
    this.tier = opts.tier ?? "";
    this.used = opts.used ?? 0;
    this.limit = opts.limit ?? 0;
  }
}

// ── Citation Anchors ──

/** Where a block, table cell, or list item originated inside the source document. */
export interface SourceLocation {
  part: string;
  path: string;
  page?: number;
  bbox?: number[];
}

/** Deterministic ID, source location, and offsets into `ParseResult.plainText` for one list item. */
export interface ItemAnchor {
  id: string;
  source: SourceLocation;
  charStart: number;
  charEnd: number;
}

// ── Cell ──

export interface Cell {
  text: string;
  colSpan: number;
  merged: boolean;
  /** "" | "left" | "center" | "right"; absent when unspecified. */
  align?: string;
  /** Background colour, "#rrggbb" lowercase; absent when none was specified (not white). */
  fill?: string;
  /** Cell-level font colour, "#rrggbb" lowercase; absent when none was specified. */
  color?: string;
  /** Inline cell formatting; absent for unformatted cells. */
  runs?: InlineRun[];
  /** Deterministic citation anchor ID (`"blk_<12-hex>"`). */
  id?: string;
  /** Source location within the document package. */
  source?: SourceLocation;
  /** Inclusive start offset within `ParseResult.plainText` (or `-1` if absent). */
  charStart?: number;
  /** Exclusive end offset within `ParseResult.plainText` (or `-1` if absent). */
  charEnd?: number;
}

// ── Block (discriminated union via type field) ──

/**
 * A run of text with uniform character formatting inside a paragraph.
 * Populated by the DOCX, HTML, PPTX and ODT parsers; absent when the source
 * carried no inline formatting.
 *
 * `text` and the block's `text` are allowed to differ: HTML keeps Markdown
 * markers in `text` for readability while `runs` carries the same formatting
 * structurally. `text` is for reading, runs are for rendering.
 */
export interface InlineRun {
  text: string;
  /** Link target; absent when the run is not a link. */
  href?: string;
  bold?: boolean;
  italic?: boolean;
  underline?: boolean;
  strike?: boolean;
  code?: boolean;
  vertAlign?: string;
  color?: string;
  /** Background highlight colour, "#rrggbb" lowercase; absent when none was specified. */
  highlight?: string;
}

/**
 * A converted document from `POST /api/v1/convert`.
 *
 * `content` is always decoded bytes regardless of how the wire encoded it —
 * base64 for the container targets, UTF-8 for html/md/qmd. Branching on
 * `encoding` is the SDK's job, not the caller's.
 */
export interface ConvertResult {
  content: Uint8Array;
  filename: string;
  contentType: string;
  target: string;
  sourceFormat: string;
  sourceSubtype: string;
  sizeBytes: number;
  status: string;
  requestId: string;
  referenceDocApplied: boolean;
  templatePartsCarried: number;
  /** The document as text. Only meaningful for html/md/qmd targets. */
  text(): string;
  responseMeta?: ResponseMeta;
}

export interface Block {
  type: "text" | "heading" | "table" | "list" | "image" | "audio" | "video" | "section" | "change" | "link" | "comment";
  text: string;
  level: number;
  style: string;
  // ChangeBlock
  changeType?: string;
  author?: string;
  date?: string;
  // TableBlock
  headers?: Cell[];
  rows?: Cell[][];
  // ListBlock
  items?: string[];
  ordered?: boolean;
  // Inline character formatting. `runs` applies to text/heading blocks;
  // `itemRuns` is parallel to `items` — same length, or absent.
  runs?: InlineRun[];
  itemRuns?: InlineRun[][];
  // ImageBlock / AudioBlock / VideoBlock
  description?: string;
  transcription?: string;
  mime?: string;
  dataLength?: number;
  // CommentBlock. For comment blocks `id` is the comment ID (preserving
  // `parentId` threading) and `blockId` holds the deterministic `"blk_<12-hex>"`
  // anchor ID; for all other blocks `id` is the deterministic `"blk_<12-hex>"` ID.
  // `anchorText` is the span of document text this comment annotates. When
  // `anchored` is false the anchor could not be resolved and `anchorText` is
  // empty — the comment has no known target, and callers must not infer one
  // from surrounding blocks.
  id?: string;
  anchorText?: string;
  anchorKind?: "range" | "point" | "cell" | "slide" | "none";
  anchored?: boolean;
  anchorBlockIndex?: number;
  parentId?: string; // set on threaded replies
  resolved?: boolean;
  // Citation anchors (offsets into `ParseResult.plainText`).
  /** Deterministic `"blk_<12-hex>"` ID on comment blocks (keeps `id`/`parentId` threading intact). */
  blockId?: string;
  /** Source part and structural path within the document. */
  source?: SourceLocation;
  /** Inclusive start character offset within `ParseResult.plainText`. */
  charStart?: number;
  /** Exclusive end character offset within `ParseResult.plainText`. */
  charEnd?: number;
  /** Per-item citation anchors on `list` blocks, aligned 1:1 with `items`. */
  itemAnchors?: ItemAnchor[];
  /** Deterministic `blk_*` ID of the block annotated by this comment. */
  anchorBlockId?: string;
  /** Inclusive start character offset of the comment anchor within `ParseResult.plainText`. */
  anchorCharStart?: number;
  /** Exclusive end character offset of the comment anchor within `ParseResult.plainText`. */
  anchorCharEnd?: number;
  /** Nesting depth per list item, parallel to `items`; absent for a flat list. */
  itemLevels?: number[];
  /** Bookmark anchor names starting inside a text/heading block; absent when none. */
  bookmarks?: string[];
  // SectionBlock. `name` is the container's own identity (sheet name, slide
  // title, chapter); absent for sections that have no name of their own.
  kind?: string;
  name?: string;
  blocks?: Block[];
}

// ── Metadata ──

/**
 * One document property exactly as the file records it (OOXML
 * docProps/core.xml, app.xml, custom.xml; ODF meta.xml). `name` is the file's
 * qualified name (dc:creator, TotalTime, meta:editing-duration) or a custom
 * property's name; `value` is untranslated; `type` is the declared type
 * (xsi:type, vt:*) when the file gives one; `source` is the part and `path`
 * the element path inside it.
 */
export interface DocProperty {
  source: string;
  path: string;
  name: string;
  value: string;
  type?: string;
}

export interface DocMetadata {
  title: string;
  author: string;
  created: string;
  modified: string;
  pageCount: number;
  /**
   * Every property the document records, verbatim: editing time and
   * authorship history (TotalTime, cp:revision, cp:lastModifiedBy,
   * meta:editing-duration, ...). Empty for formats without property parts;
   * absent from servers older than the field.
   */
  properties?: DocProperty[];
}

export interface Summary {
  totalBlocks: number;
  headings: number;
  tables: number;
  images: number;
  changes: number;
}

// ── Results ──

/** A heading-delimited section of a document (markdown+metadata output). */
export interface Section {
  heading: string;
  level: number;
  markdown: string;
}

/** Metadata extracted from API response HTTP headers. */
export interface ResponseMeta {
  requestId: string;
  tier: string;
  quotaRemainingDay: number;
  quotaRemainingMonth: number;
  quotaRemainingAi: number;
  format: string;
  replayable: boolean;
}

export interface ParseResult {
  status: string;
  filename: string;
  format: string;
  blocks: Block[];
  metadata: DocMetadata;
  summary: Summary;
  /**
   * Raw rendered output for `outputFormat: "markdown"` / `"html"`.
   * Empty string for the default `"blocks"` output, which populates
   * `blocks` instead.
   */
  text: string;
  /**
   * Canonical whole-document plain text matching block, cell, and list-item
   * character offsets (`charStart`/`charEnd`).
   */
  plainText?: string;
  /** Full rendered markdown body for `outputFormat: "markdown+metadata"`. */
  markdown: string;
  /** Heading-sliced sections for `outputFormat: "markdown+metadata"`. */
  sections: Section[];
  /** A2UI adjacency-list nodes for `outputFormat: "a2ui"`. */
  nodes?: any[];
  /** HTTP response metadata (request ID, tier, quota remaining). */
  responseMeta?: ResponseMeta;
}

export interface HealthResult {
  status: string;
  version: string;
  service: string;
  formats_parse: number;
  formats_generate: number;
}

export interface FormatsResult {
  parse: string[];
  generate: string[];
  ai_required: string[];
  status: string;
}

/**
 * Free-function helpers for FormatsResult — case-insensitive and tolerant
 * of a leading dot. Exported as standalone functions (rather than methods)
 * so the FormatsResult interface stays a plain destructurable object.
 */
function _normalizeFormat(fmt: string): string {
  return fmt.toLowerCase().replace(/^\./, "");
}

export function supportsFormat(
  formats: FormatsResult,
  fmt: string,
  operation: "parse" | "generate" = "parse",
): boolean {
  const target = _normalizeFormat(fmt);
  const haystack = operation === "generate" ? formats.generate : formats.parse;
  return haystack.some((x) => _normalizeFormat(x) === target);
}

export function isDeterministic(
  formats: FormatsResult,
  fmt: string,
): boolean {
  if (!supportsFormat(formats, fmt, "parse")) return false;
  const target = _normalizeFormat(fmt);
  return !formats.ai_required.some((x) => _normalizeFormat(x) === target);
}

// ── Key management ──

export interface Quota {
  requestsPerDay: number;
  requestsPerMonth: number;
  aiLimitPerRequest: number;
  fsLimitPerRequest: number;
}

export interface KeyInfo {
  status: string;
  key: string;
  keyId: string;
  label: string;
  tier: string;
  created: string;
  quota: Quota;
  message?: string;
}

export interface Usage {
  requestsToday: number;
  requestsThisMonth: number;
  totalRequests: number;
}

export interface UsageInfo {
  status: string;
  keyId: string;
  tier: string;
  usage: Usage;
  quota: Quota;
}

// ── Unstructured compatibility ──

export interface ElementMetadata {
  filename?: string;
  filetype?: string;
  category_depth?: number;
  image_mime_type?: string;
  text_as_html?: string;
}

export interface Element {
  type: string;
  element_id: string;
  text: string;
  metadata: ElementMetadata;
}

// ── Client options ──

/**
 * Retry configuration for transient parse failures. Mirrors the Python SDK's
 * RetryPolicy. The server returns 502/503/504 for transient AI-provider
 * failures and marks safe-to-retry 5xx with `X-AilangParse-Replayable`.
 *
 * The default (no `retry` option) does NOT retry — opt in with `maxRetries`:
 *
 * ```ts
 * new DocParse({ retry: { maxRetries: 3 } });
 * ```
 *
 * Delay before retry N is `min(backoffBaseMs * 2 ** N, backoffMaxMs)`.
 */
export interface RetryPolicy {
  /** Maximum number of retries (0 = no retry). */
  maxRetries?: number;
  /** HTTP statuses that always trigger a retry. Default `[502, 503, 504]`. */
  retryableStatuses?: number[];
  /** Also retry any 5xx carrying `X-AilangParse-Replayable: true`. Default `true`. */
  respectReplayable?: boolean;
  /** Exponential backoff base, milliseconds. Default `1000`. */
  backoffBaseMs?: number;
  /** Upper bound on per-retry delay, milliseconds. Default `30000`. */
  backoffMaxMs?: number;
}

export interface DocParseOptions {
  apiKey?: string;
  baseUrl?: string;
  timeout?: number;
  /** Retry policy for transient parse failures. Default: no retry. */
  retry?: RetryPolicy;
}
