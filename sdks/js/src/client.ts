/**
 * AILANG Parse HTTP client — handles API communication, response unwrapping,
 * and persistent credential storage.
 */

import type { ParseResult, ConvertResult, HealthResult, FormatsResult, DocParseOptions, ResponseMeta, RetryPolicy } from "./types.js";
import { DocParseError, AuthError, QuotaError, fileTooLargeError, checkUploadSize } from "./types.js";
import { KeyManager } from "./keys.js";

// @ts-ignore — plain JS sibling module, no .d.ts
import { DEFAULT_BASE_URL, loadSavedKey, saveKey } from "./credentials.js";
export { DEFAULT_BASE_URL };

export class DocParse {
  private apiKey: string;
  private baseUrl: string;
  private timeout: number;
  /** Resolved retry policy (defaults applied). */
  private retry: Required<RetryPolicy>;
  /**
   * Stored key id, populated from saved credentials or a successful
   * `deviceAuth()` flow. Used by {@link keyInfo} when no explicit id is
   * passed.
   */
  private keyId: string;

  /** Key management methods. */
  keys: KeyManager;

  /**
   * Create a new AILANG Parse client.
   *
   * API key resolution order:
   * 1. Explicit ``apiKey`` in options
   * 2. ``DOCPARSE_API_KEY`` environment variable (Node.js)
   * 3. Saved credentials in ``~/.config/ailang-parse/credentials.json``
   */
  constructor(opts?: DocParseOptions) {
    this.baseUrl = ((opts?.baseUrl || DEFAULT_BASE_URL) as string).replace(/\/$/, "");
    // Default 120s — AI-backed formats (PDF, images) routinely exceed 60s.
    this.timeout = opts?.timeout || 120000;

    // Resolve API key: explicit > env var > saved credentials
    let key = opts?.apiKey || "";
    let keyId = "";
    if (!key) {
      try { key = process.env.DOCPARSE_API_KEY || ""; } catch { /* browser */ }
    }
    if (!key) {
      const saved = loadSavedKey(this.baseUrl);
      if (saved) {
        key = saved.api_key;
        keyId = saved.key_id || "";
      }
    }

    this.apiKey = key;
    this.keyId = keyId;
    this.keys = new KeyManager(this);

    const r = opts?.retry ?? {};
    this.retry = {
      maxRetries: r.maxRetries ?? 0,
      retryableStatuses: r.retryableStatuses ?? [502, 503, 504],
      respectReplayable: r.respectReplayable ?? true,
      backoffBaseMs: r.backoffBaseMs ?? 1000,
      backoffMaxMs: r.backoffMaxMs ?? 30000,
    };
  }

  private _shouldRetry(status: number, replayable: boolean): boolean {
    if (this.retry.maxRetries <= 0) return false;
    if (this.retry.retryableStatuses.includes(status)) return true;
    return this.retry.respectReplayable && status >= 500 && status < 600 && replayable;
  }

  private _retryDelayMs(attempt: number): number {
    return Math.min(this.retry.backoffBaseMs * 2 ** attempt, this.retry.backoffMaxMs);
  }

  private static _sleep(ms: number): Promise<void> {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  /**
   * Issue `makeRequest()` and retry transient failures (502/503/504, plus
   * replayable 5xx) per the retry policy. `makeRequest` must build a fresh
   * Request — including its own AbortController/timeout — on each call, since
   * fetch consumes the body. Network errors are retried on the same budget as
   * HTTP 5xx. Returns the final Response for the caller to unwrap.
   */
  private async _sendWithRetry(makeRequest: () => Promise<Response>): Promise<Response> {
    let attempt = 0;
    for (;;) {
      let resp: Response;
      try {
        resp = await makeRequest();
      } catch (e) {
        if (attempt >= this.retry.maxRetries) throw e;
        await DocParse._sleep(this._retryDelayMs(attempt));
        attempt++;
        continue;
      }
      const replayable = (resp.headers.get("X-AilangParse-Replayable") || "").toLowerCase() === "true";
      if (!this._shouldRetry(resp.status, replayable) || attempt >= this.retry.maxRetries) {
        return resp;
      }
      await DocParse._sleep(this._retryDelayMs(attempt));
      attempt++;
    }
  }

  /**
   * Raise the right exception type from a non-2xx response, populating
   * requestId / replayable / details / suggestedFix from headers + body.
   * Returns silently on 2xx.
   */
  private static async _raiseForResponse(resp: Response): Promise<void> {
    if (resp.ok) return;
    const meta = DocParse._extractMeta(resp.headers);
    let body: any = null;
    let text = "";
    try {
      text = await resp.text();
      try { body = JSON.parse(text); } catch { body = null; }
    } catch {
      /* network read failed — fall back to status-only */
    }
    if (resp.status === 413 && (body === null || typeof body !== "object")) {
      // The hosting platform's front end, not the API: an HTML page for a
      // request over its 32 MiB cap.
      throw fileTooLargeError(undefined, meta.requestId);
    }
    let msg: string | undefined;
    let code = "";
    if (body && typeof body === "object") {
      msg = body.error || body.message;
      if (msg && typeof msg === "object") {
        code = (msg as any).code || "";
        msg = (msg as any).message || JSON.stringify(msg);
      }
    }
    if (!msg) msg = text || `HTTP ${resp.status}`;
    const suggestedFix: string =
      (body && (body.suggested_fix || body.suggestedFix)) || "";
    const common = {
      requestId: meta.requestId,
      suggestedFix,
      details: body,
      replayable: meta.replayable,
      code,
    };
    if (resp.status === 401) {
      throw new AuthError(msg || "Invalid or missing API key", common);
    }
    if (resp.status === 429) {
      throw new QuotaError(msg || "Quota exceeded", { ...common, tier: meta.tier });
    }
    throw new DocParseError(`API error: ${resp.status} ${msg}`, {
      statusCode: resp.status,
      ...common,
    });
  }

  /** Extract response metadata from API response headers. */
  private static _extractMeta(headers: Headers): ResponseMeta {
    return {
      requestId: headers.get("X-Request-Id") || "",
      tier: headers.get("X-DocParse-Tier") || "",
      quotaRemainingDay: parseInt(headers.get("X-DocParse-Quota-Remaining-Day") || "-1", 10),
      quotaRemainingMonth: parseInt(headers.get("X-DocParse-Quota-Remaining-Month") || "-1", 10),
      quotaRemainingAi: parseInt(headers.get("X-DocParse-Quota-Remaining-Ai") || "-1", 10),
      format: headers.get("X-AilangParse-Format") || "",
      replayable: (headers.get("X-AilangParse-Replayable") || "").toLowerCase() === "true",
    };
  }

  /** Parse a document by sample ID or server-side filepath. Returns structured blocks.
   *  For uploading local files, use {@link parseFile} instead.
   *  `outputFormat`: `"blocks"` (default), `"markdown"`, `"html"`, `"markdown+metadata"`,
   *  `"a2ui"`, or `"a2ui+editable"`. A2UI formats return an adjacency-list in `result.nodes`.
   *
   *  Options:
   *  - `sourceUrl` — HTTPS signed/public URL the server fetches instead of a path.
   *  - `gcsRef` — `gs://` ref returned by `POST /api/v1/upload/url` (Business tier),
   *    the route for files over the 32 MiB direct-upload limit.
   *  - `pdfBackend` — how a PDF is read: `""` (server default, `pdftotext`),
   *    `"pdftotext"`, `"poppler"`, or `"ai"`. `"ai"` sends page images to Google
   *    Gemini via Vertex AI — for scanned or image-only PDFs — and is billed as an
   *    AI request. Ignored for non-PDF sources; not validated here, so a new
   *    backend does not need an SDK release. */
  async parse(filepath: string, outputFormat = "blocks", opts?: { sourceUrl?: string; gcsRef?: string; pdfBackend?: string }): Promise<ParseResult> {
    const url = this.baseUrl + "/api/v1/parse";
    const body: Record<string, string> = { filepath, outputFormat };
    if (this.apiKey) body.apiKey = this.apiKey;
    if (opts?.sourceUrl) body.sourceUrl = opts.sourceUrl;
    if (opts?.gcsRef) body.gcsRef = opts.gcsRef;
    if (opts?.pdfBackend) body.pdfBackend = opts.pdfBackend;

    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (this.apiKey) headers["x-api-key"] = this.apiKey;
    const payload = JSON.stringify(body);

    const resp = await this._sendWithRetry(() => {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), this.timeout);
      return fetch(url, { method: "POST", headers, body: payload, signal: controller.signal })
        .finally(() => clearTimeout(timer));
    });
    await DocParse._raiseForResponse(resp);
    const meta = DocParse._extractMeta(resp.headers);
    const result = DocParse._buildParseResult(this._unwrap(await resp.json()), outputFormat);
    result.responseMeta = meta;
    return result;
  }

  /**
   * Convert a document to another format.
   *
   * Targets: `html md qmd docx pptx xlsx odt odp ods`. Normalised server-side
   * (case-insensitive, leading dot stripped, `markdown`/`htm`/`quarto` aliased),
   * so deliberately not validated here — a new target must not require an SDK
   * release.
   *
   * ```ts
   * const r = await client.convert("sample_docx_formatting", { target: "pptx" });
   * await fs.writeFile(r.filename, r.content);
   * console.log((await client.convert("notes.md", { target: "html" })).text());
   * ```
   *
   * `referenceDoc` styles the generated document after a template — a `.docx`
   * for a docx target (theme, fonts, headers/footers, page setup), a `.pptx`
   * for a pptx target (theme, masters, layouts) — the CLI's
   * `--reference-doc`. It takes a URL or `gs://` ref here, not a local path
   * (no multipart convert exists in this SDK yet). `referenceSection` picks
   * which of the template's sections supplies the page setup (1-based; omit
   * for the template's last section). `tableStyle` binds generated tables to
   * one of the template's table styles and requires `referenceDoc`; it and
   * `referenceSection` are DOCX-only. A PDF converted to pptx/odp is read one
   * slide per page unless `pdfBackend` names a backend other than `poppler`.
   */
  async convert(filepath: string, opts: { target: string; sourceUrl?: string; gcsRef?: string; pdfBackend?: string; referenceDoc?: string; referenceSection?: number; tableStyle?: string }): Promise<ConvertResult> {
    const url = this.baseUrl + "/api/v1/convert";
    const body: Record<string, string> = { target: opts.target };
    if (filepath) body.filepath = filepath;
    if (this.apiKey) body.apiKey = this.apiKey;
    if (opts.sourceUrl) body.sourceUrl = opts.sourceUrl;
    if (opts.gcsRef) body.gcsRef = opts.gcsRef;
    if (opts.pdfBackend) body.pdfBackend = opts.pdfBackend;
    if (opts.referenceDoc) body.referenceDoc = opts.referenceDoc;
    if (opts.referenceSection !== undefined) body.referenceSection = String(opts.referenceSection);
    if (opts.tableStyle) body.tableStyle = opts.tableStyle;

    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (this.apiKey) headers["x-api-key"] = this.apiKey;
    const payload = JSON.stringify(body);

    const resp = await this._sendWithRetry(() => {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), this.timeout);
      return fetch(url, { method: "POST", headers, body: payload, signal: controller.signal })
        .finally(() => clearTimeout(timer));
    });
    await DocParse._raiseForResponse(resp);
    const meta = DocParse._extractMeta(resp.headers);
    const result = DocParse._buildConvertResult(this._unwrap(await resp.json()));
    result.responseMeta = meta;
    return result;
  }

  /** Decode the wire payload into bytes. `encoding` is load-bearing: never infer it. */
  private static _buildConvertResult(d: any): ConvertResult {
    const encoding = d.encoding ?? "base64";
    const raw: string = d.content ?? "";
    const content = encoding === "base64"
      ? Uint8Array.from(atob(raw), (c) => c.charCodeAt(0))
      : new TextEncoder().encode(raw);
    return {
      content,
      filename: d.filename ?? "",
      contentType: d.content_type ?? "",
      target: d.target ?? "",
      sourceFormat: d.source_format ?? "",
      sourceSubtype: d.source_subtype ?? "",
      sizeBytes: d.size_bytes ?? content.length,
      status: d.status ?? "",
      requestId: d.request_id ?? "",
      referenceDocApplied: d.reference_doc_applied ?? false,
      templatePartsCarried: d.template_parts_carried ?? 0,
      text() { return new TextDecoder().decode(this.content); },
    };
  }

  /**
   * Parse a document from a URL. Convenience wrapper around {@link parse}.
   *
   * The server fetches the URL (HTTPS only) and enforces the tier's file-size
   * limit (Free: 10 MB, Pro: 25 MB, Business: 50 MB). This is the route for
   * files over the 32 MiB direct-upload limit of {@link parseFile}.
   * `pdfBackend` is as in {@link parse}.
   */
  async parseUrl(url: string, outputFormat = "blocks", opts?: { pdfBackend?: string }): Promise<ParseResult> {
    return this.parse("", outputFormat, { sourceUrl: url, pdfBackend: opts?.pdfBackend });
  }

  /**
   * Upload a local file and parse it. Returns structured blocks.
   *
   * Uses multipart/form-data to upload the file directly to the API.
   * Works on all tiers, up to the tier's file-size limit (Free: 10 MB,
   * Pro: 25 MB) and never above 32 MiB: the hosting platform caps a direct
   * upload at 32 MiB on every tier. A larger file throws `DocParseError` with
   * `code === "FILE_TOO_LARGE"` before anything is sent; use {@link parseUrl}
   * or `parse("", fmt, { gcsRef })` for it (Business: up to 50 MB).
   * `pdfBackend` is as in {@link parse}.
   *
   * @example
   * ```ts
   * const result = await client.parseFile("report.docx");
   * console.log(result.blocks);
   * const scanned = await client.parseFile("scan.pdf", "markdown", { pdfBackend: "ai" });
   * ```
   */
  async parseFile(filepath: string, outputFormat = "blocks", opts?: { pdfBackend?: string }): Promise<ParseResult> {
    const url = this.baseUrl + "/api/v1/parse";
    // Detect Node.js vs browser
    const isNode = typeof process !== "undefined" && process.versions?.node;
    const pdfBackend = opts?.pdfBackend || "";

    // Build a fresh FormData per attempt — fetch consumes the body, so a retry
    // must re-create it. (Node: re-wrap the file bytes; browser: re-append the File.)
    let makeForm: () => FormData;
    if (isNode) {
      const { readFileSync, statSync } = await import("fs");
      const { basename } = await import("path");
      checkUploadSize(statSync(filepath).size);
      const fileData = readFileSync(filepath);
      const name = basename(filepath);
      makeForm = () => {
        const form = new FormData();
        form.append("filepath", new Blob([fileData]), name);
        form.append("outputFormat", outputFormat);
        if (this.apiKey) form.append("apiKey", this.apiKey);
        if (pdfBackend) form.append("pdfBackend", pdfBackend);
        return form;
      };
    } else {
      // Browser: `filepath` is a File/Blob.
      const size = (filepath as any)?.size;
      if (typeof size === "number") checkUploadSize(size);
      makeForm = () => {
        const form = new FormData();
        form.append("filepath", filepath as any);
        form.append("outputFormat", outputFormat);
        if (this.apiKey) form.append("apiKey", this.apiKey);
        if (pdfBackend) form.append("pdfBackend", pdfBackend);
        return form;
      };
    }

    const headers: Record<string, string> = {};
    if (this.apiKey) headers["x-api-key"] = this.apiKey;

    const resp = await this._sendWithRetry(() => {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), this.timeout);
      return fetch(url, { method: "POST", headers, body: makeForm() as any, signal: controller.signal })
        .finally(() => clearTimeout(timer));
    });
    await DocParse._raiseForResponse(resp);
    const meta = DocParse._extractMeta(resp.headers);
    const result = DocParse._buildParseResult(this._unwrap(await resp.json()), outputFormat);
    result.responseMeta = meta;
    return result;
  }

  /**
   * Build a ParseResult from a possibly-raw API response. For
   * `outputFormat: "markdown"` / `"html"` the API returns a raw rendered
   * string; `_unwrap` surfaces it as `{raw: "<str>"}`. We promote that to
   * `ParseResult.text` so callers receive the rendered output instead of
   * a silently-empty result.
   */
  private static _buildParseResult(data: any, outputFormat: string): ParseResult {
    if (data && typeof data === "object" && typeof data.raw === "string") {
      return {
        status: "ok",
        filename: "",
        format: outputFormat,
        blocks: [],
        metadata: {} as any,
        summary: {} as any,
        text: data.raw,
        markdown: "",
        sections: [],
      };
    }
    if (Array.isArray(data)) {
      return {
        status: "ok",
        filename: "",
        format: outputFormat,
        blocks: [],
        metadata: {} as any,
        summary: {} as any,
        text: "",
        markdown: "",
        sections: [],
        nodes: data,
      };
    }
    const status = data?.status || (data?.format ? "ok" : "");
    return {
      status,
      filename: data?.filename || "",
      format: data?.format || "",
      blocks: data?.blocks || [],
      metadata: data?.metadata || ({} as any),
      summary: data?.summary || ({} as any),
      text: data?.text || "",
      plainText: data?.plainText ?? "",
      markdown: data?.markdown || "",
      sections: data?.sections || [],
    };
  }

  /** Check API health. */
  async health(): Promise<HealthResult> {
    return this._call("GET", "/api/v1/health") as Promise<HealthResult>;
  }

  /** List supported formats. */
  async formats(): Promise<FormatsResult> {
    return this._call("GET", "/api/v1/formats") as Promise<FormatsResult>;
  }

  /**
   * Return live usage + quota info for the *currently configured* key.
   *
   * @param keyId - Explicit key ID to look up. When provided, skips all
   *   resolution logic and queries usage directly.
   *
   * Resolution order for the key id:
   * 1. Explicit `keyId` parameter.
   * 2. The id stored on the client (saved credentials or {@link deviceAuth}).
   * 3. Otherwise call `keys.list("")` and find the entry whose `key`
   *    matches `apiKey`. The resolved id is cached for future calls.
   *
   * Throws if no path can resolve a key id — the AILANG API has no
   * `/auth/whoami` endpoint, so the SDK needs either a saved credential,
   * a list-able admin key, or an explicit `keyId`.
   */
  async keyInfo(keyId?: string): Promise<any> {
    if (keyId) {
      return this.keys.usage(keyId);
    }
    if (!this.apiKey) {
      throw new DocParseError("client.keyInfo() requires an API key on the client");
    }
    if (!this.keyId) {
      let listing: any;
      try {
        listing = await this.keys.list("");
      } catch (e) {
        throw new DocParseError(
          "client.keyInfo() requires a saved credential or deviceAuth flow — " +
          "pass keyId explicitly to client.keys.usage(): " + (e as Error).message,
        );
      }
      const keys = Array.isArray(listing?.keys) ? listing.keys : [];
      for (const k of keys) {
        if (k && (k.key === this.apiKey || k.api_key === this.apiKey)) {
          this.keyId = k.key_id || k.keyId || "";
          if (this.keyId) break;
        }
      }
      if (!this.keyId) {
        throw new DocParseError(
          "client.keyInfo() could not resolve key_id — pass it explicitly to client.keys.usage()",
        );
      }
    }
    return this.keys.usage(this.keyId);
  }

  /**
   * Run the device authorization flow (RFC 8628) to obtain an API key.
   *
   * Requests a device code, prints the verification URL, then polls until
   * the user approves. On success the key is stored on this client instance.
   *
   * @param label - Key label (default: "default")
   * @param scope - Access scope (default: "parse")
   * @param pollInterval - Override poll interval in ms (default: from server)
   * @param timeout - Max time to wait in ms (default: 900000 = 15 min)
   * @returns Object with api_key, key_id, tier, label
   */
  async deviceAuth(opts?: {
    label?: string;
    scope?: string;
    pollInterval?: number;
    timeout?: number;
  }): Promise<{
    api_key: string;
    key_id: string;
    tier: string;
    label: string;
    verification_url: string;
    poll_url: string;
  }> {
    const label = opts?.label || "default";
    const scope = opts?.scope || "parse";
    const timeout = opts?.timeout || 900_000;

    // 1. Request device code (unauthenticated)
    const resp = await fetch(this.baseUrl + "/api/v1/auth/device", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ label, scope }),
    });
    if (!resp.ok) throw new DocParseError(`Device auth request failed: ${resp.status}`, resp.status);
    const data = this._unwrap(await resp.json());

    const deviceCode = data.device_code;
    const userCode = data.user_code;
    const url = data.verification_url || "";
    const interval = opts?.pollInterval || (data.interval || 5) * 1000;

    // 2. Print instructions
    console.log(`\n  Authorize this device:`);
    console.log(`  ${url}`);
    console.log(`  Code: ${userCode}\n`);

    // 3. Poll until approved or timeout
    const deadline = Date.now() + timeout;
    while (Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, interval));
      const pollResp = await fetch(this.baseUrl + "/api/v1/auth/device/poll", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ deviceCode }),
      });
      const pollData = this._unwrap(await pollResp.json());

      if (pollData.status === "approved" && pollData.api_key) {
        this.apiKey = pollData.api_key;
        this.keyId = pollData.key_id || "";
        const result = {
          api_key: pollData.api_key,
          key_id: pollData.key_id || "",
          tier: pollData.tier || "free",
          label: pollData.label || label,
          verification_url: url,
          poll_url: this.baseUrl + "/api/v1/auth/device/poll",
        };
        saveKey(result.api_key, this.baseUrl, result.key_id, result.tier, result.label);
        return result;
      }

      const err = pollData.error || "";
      if (err && err !== "AUTHORIZATION_PENDING") {
        throw new DocParseError(pollData.message || err);
      }
    }
    throw new DocParseError("Device authorization timed out");
  }

  /** Detect auth-related error messages from server-side envelope errors. */
  private static _isAuthErrorMessage(msg: string): boolean {
    if (!msg) return false;
    const m = msg.toLowerCase();
    return (
      m.includes("invalid or expired api key") ||
      m.includes("invalid api key") ||
      m.includes("missing api key") ||
      m.includes("unauthorized") ||
      m.includes("api key required")
    );
  }

  /** Throw AuthError for auth-like messages, otherwise DocParseError. */
  private static _raiseEnvelopeError(
    msg: string, suggestedFix = "",
    details: Record<string, unknown> = {}, requestId = "", code = "",
  ): never {
    if (DocParse._isAuthErrorMessage(msg)) throw new AuthError(msg, { code });
    throw new DocParseError(msg, { suggestedFix, details, requestId, code });
  }

  /** Unwrap serve-api response envelope. */
  private _unwrap(outer: any): any {
    if (outer.error) {
      if (typeof outer.error === "string") {
        const suggested = outer.suggested_fix || "";
        const msg = outer.message || outer.error;
        // Legacy shape {error: "CODE", message: "..."}: the string is the
        // code only when a separate message accompanies it.
        const code = outer.message ? outer.error : "";
        DocParse._raiseEnvelopeError(msg, suggested, {}, "", code);
      }
      if (typeof outer.error === "object") {
        const err = outer.error;
        const msg = err.message || JSON.stringify(err);
        const suggested = err.suggested_fix || "";
        const details = err.details || {};
        const requestId = outer.request_id || "";
        DocParse._raiseEnvelopeError(msg, suggested, details, requestId, err.code || "");
      }
      // Unknown error shape — return for caller handling
      return outer;
    }
    const resultStr = outer.result || "";
    if (!resultStr) return outer;
    try {
      const inner = JSON.parse(resultStr);
      // Check for error in inner result (API wraps errors in envelope too)
      if (inner?.error) {
        const err = inner.error;
        if (typeof err === "object") {
          const msg = err.message || JSON.stringify(err);
          const suggested = err.suggested_fix || "";
          const details = err.details || {};
          const requestId = inner.request_id || "";
          DocParse._raiseEnvelopeError(msg, suggested, details, requestId, err.code || "");
        }
        DocParse._raiseEnvelopeError(String(err));
      }
      return inner;
    } catch (e) {
      if (e instanceof DocParseError) throw e;
      return { raw: resultStr };
    }
  }

  /** Internal: make an API call and unwrap the serve-api response envelope. */
  async _call(method: string, path: string, args?: string[]): Promise<any> {
    const url = this.baseUrl + path;
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
    };
    if (this.apiKey) {
      headers["x-api-key"] = this.apiKey;
    }

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeout);

    try {
      const resp = await fetch(url, {
        method,
        headers,
        body: method !== "GET" ? JSON.stringify({ args: args || [] }) : undefined,
        signal: controller.signal,
      });

      await DocParse._raiseForResponse(resp);

      const outer = await resp.json();

      return this._unwrap(outer);
    } finally {
      clearTimeout(timer);
    }
  }
}
