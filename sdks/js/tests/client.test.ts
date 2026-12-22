/**
 * Tests for @ailang/parse SDK — types, client, unwrap, error handling.
 * Uses Node built-in test runner and a local mock HTTP server.
 */
import { describe, it, before, after } from "node:test";
import assert from "node:assert/strict";
import http from "node:http";

import { DocParse } from "../src/client.ts";
import {
  DocParseError, AuthError, QuotaError,
  supportsFormat, isDeterministic,
  type FormatsResult, type Block,
} from "../src/types.ts";
import { UnstructuredClient } from "../src/compat.ts";

// ── Mock HTTP server ──

let server: http.Server;
let baseUrl: string;
let mockStatus = 200;
let mockBody: any = {};
let mockHeaders: Record<string, string> = {};
let lastRequestBody: any = null;
// Per-call response queue (for retry tests): the i-th request gets the i-th
// entry; the last entry repeats once exhausted. `requestCount` counts requests.
let mockResponses: Array<{ status: number; body: any; headers?: Record<string, string> }> | null = null;
let requestCount = 0;
// When set, served verbatim as text/html instead of JSON (front-end error pages).
let mockRawBody: string | null = null;

function setMock(status: number, body: any, headers: Record<string, string> = {}) {
  mockStatus = status;
  mockBody = body;
  mockHeaders = headers;
  mockResponses = null;
  requestCount = 0;
  mockRawBody = null;
}

function setMockQueue(responses: Array<{ status: number; body: any; headers?: Record<string, string> }>) {
  mockResponses = responses;
  requestCount = 0;
}

before(async () => {
  server = http.createServer((req, res) => {
    // Drain request body
    const chunks: Buffer[] = [];
    req.on("data", (c: Buffer) => chunks.push(c));
    req.on("end", () => {
      // Capture request body for assertion
      const raw = Buffer.concat(chunks).toString();
      try { lastRequestBody = JSON.parse(raw); } catch { lastRequestBody = raw; }

      requestCount++;
      let status = mockStatus, body = mockBody, extraHeaders = mockHeaders;
      if (mockResponses && mockResponses.length) {
        const r = mockResponses[Math.min(requestCount - 1, mockResponses.length - 1)];
        status = r.status; body = r.body; extraHeaders = r.headers ?? {};
      }
      const responseBody = mockRawBody ?? JSON.stringify(body);
      const hdrs: Record<string, string> = {
        "Content-Type": mockRawBody !== null ? "text/html; charset=UTF-8" : "application/json",
        "Content-Length": Buffer.byteLength(responseBody).toString(),
        ...extraHeaders,
      };
      res.writeHead(status, hdrs);
      res.end(responseBody);
    });
  });

  await new Promise<void>((resolve) => {
    server.listen(0, "127.0.0.1", () => resolve());
  });
  const addr = server.address() as { port: number };
  baseUrl = `http://127.0.0.1:${addr.port}`;
});

after(() => {
  server?.close();
});

// ── Type tests ──

describe("types", () => {
  it("DocParseError has statusCode", () => {
    const e = new DocParseError("fail", 500);
    assert.equal(e.message, "fail");
    assert.equal(e.statusCode, 500);
    assert.ok(e instanceof Error);
  });

  it("AuthError defaults to 401", () => {
    const e = new AuthError();
    assert.equal(e.statusCode, 401);
    assert.ok(e instanceof DocParseError);
  });

  it("QuotaError has tier info", () => {
    const e = new QuotaError("over", "free", 100, 50);
    assert.equal(e.statusCode, 429);
    assert.equal(e.tier, "free");
    assert.equal(e.used, 100);
    assert.equal(e.limit, 50);
  });
});

// ── Client construction ──

describe("client construction", () => {
  it("accepts explicit API key", () => {
    const c = new DocParse({ apiKey: "dp_test123" });
    // We can verify by making a request later; just ensure no throw
    assert.ok(c);
  });

  it("strips trailing slash from baseUrl", () => {
    const c = new DocParse({ baseUrl: "http://localhost:8080/" });
    assert.ok(c);
  });

  it("reads DOCPARSE_API_KEY from env", () => {
    const prev = process.env.DOCPARSE_API_KEY;
    process.env.DOCPARSE_API_KEY = "dp_envkey";
    try {
      const c = new DocParse();
      assert.ok(c);
    } finally {
      if (prev === undefined) delete process.env.DOCPARSE_API_KEY;
      else process.env.DOCPARSE_API_KEY = prev;
    }
  });
});

// ── Unwrap logic (tested indirectly via API calls) ──

describe("health", () => {
  it("returns HealthResult on success", async () => {
    setMock(200, {
      result: JSON.stringify({
        status: "ok",
        version: "1.2.3",
        service: "docparse",
        formats_parse: 12,
        formats_generate: 9,
      }),
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const h = await c.health();
    assert.equal(h.status, "ok");
    assert.equal(h.version, "1.2.3");
    assert.equal(h.formats_parse, 12);
  });
});

describe("retry", () => {
  const okEnvelope = { result: JSON.stringify({ status: "ok", format: "blocks", blocks: [] }) };

  it("retries a transient 503 then succeeds", async () => {
    setMockQueue([
      { status: 503, body: { error: "transient" } },
      { status: 503, body: { error: "transient" } },
      { status: 200, body: okEnvelope },
    ]);
    const c = new DocParse({ apiKey: "dp_x", baseUrl, retry: { maxRetries: 3, backoffBaseMs: 1, backoffMaxMs: 2 } });
    const res = await c.parse("sample_docx_formatting");
    assert.ok(res);
    assert.equal(requestCount, 3);
  });

  it("does not retry by default", async () => {
    setMockQueue([{ status: 503, body: { error: "transient" } }]);
    const c = new DocParse({ apiKey: "dp_x", baseUrl });
    await assert.rejects(() => c.parse("x"), (e: any) => e instanceof DocParseError && e.statusCode === 503);
    assert.equal(requestCount, 1);
  });

  it("retries a replayable 500", async () => {
    setMockQueue([
      { status: 500, body: { error: "replayable" }, headers: { "X-AilangParse-Replayable": "true" } },
      { status: 200, body: okEnvelope },
    ]);
    const c = new DocParse({ apiKey: "dp_x", baseUrl, retry: { maxRetries: 2, backoffBaseMs: 1 } });
    const res = await c.parse("x");
    assert.ok(res);
    assert.equal(requestCount, 2);
  });

  it("does not retry a non-retryable 400", async () => {
    setMockQueue([{ status: 400, body: { error: "bad" } }]);
    const c = new DocParse({ apiKey: "dp_x", baseUrl, retry: { maxRetries: 3, backoffBaseMs: 1 } });
    await assert.rejects(() => c.parse("x"));
    assert.equal(requestCount, 1);
  });
});

describe("formats", () => {
  it("returns FormatsResult on success", async () => {
    setMock(200, {
      result: JSON.stringify({
        parse: ["docx", "pdf", "html"],
        generate: ["docx", "html"],
        ai_required: ["pdf"],
      }),
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const f = await c.formats();
    assert.ok(f.parse.includes("docx"));
    assert.deepEqual(f.ai_required, ["pdf"]);
  });
});

describe("FormatsResult helpers (#6)", () => {
  const f: FormatsResult = {
    parse: ["docx", "pdf", "html"],
    generate: ["docx", "html"],
    ai_required: ["pdf"],
    status: "ok",
  };
  it("supportsFormat is case-insensitive", () => {
    assert.equal(supportsFormat(f, "docx"), true);
    assert.equal(supportsFormat(f, "DOCX"), true);
    assert.equal(supportsFormat(f, ".docx"), true);
    assert.equal(supportsFormat(f, "xlsx"), false);
  });
  it("supportsFormat operation defaults to parse", () => {
    assert.equal(supportsFormat(f, "pdf"), true);
    assert.equal(supportsFormat(f, "pdf", "generate"), false);
  });
  it("isDeterministic excludes ai_required", () => {
    assert.equal(isDeterministic(f, "docx"), true);
    assert.equal(isDeterministic(f, "html"), true);
    assert.equal(isDeterministic(f, "pdf"), false);
    assert.equal(isDeterministic(f, "xlsx"), false);
  });
});

describe("parse markdown raw-string (#2)", () => {
  it("parse() returns ParseResult.text for raw markdown response", async () => {
    setMock(200, { result: "# Title\n\nBody paragraph\n" });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.parse("doc.md", "markdown");
    assert.equal(r.status, "ok");
    assert.equal(r.text, "# Title\n\nBody paragraph\n");
    assert.equal(r.format, "markdown");
    assert.deepEqual(r.blocks, []);
  });

  it("parseFile() returns ParseResult.text for raw html response", async () => {
    setMock(200, { result: "<h1>Title</h1>" });
    const { mkdtempSync, writeFileSync } = await import("fs");
    const { join } = await import("path");
    const { tmpdir } = await import("os");
    const dir = mkdtempSync(join(tmpdir(), "ailang-md-test-"));
    const local = join(dir, "doc.html");
    writeFileSync(local, Buffer.from("<h1>x</h1>"));
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.parseFile(local, "html");
    assert.equal(r.text, "<h1>Title</h1>");
    assert.equal(r.format, "html");
  });
});

describe("parse a2ui list response", () => {
  it("parse() returns ParseResult.nodes for a2ui adjacency-list response", async () => {
    const nodes = [
      { id: "doc", type: "container", children: ["b_0"] },
      { id: "b_0", type: "text", props: [{ key: "text", value: "Hello" }] },
    ];
    setMock(200, { result: JSON.stringify(nodes) });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.parse("sample.docx", "a2ui");
    assert.equal(r.status, "ok");
    assert.equal(r.format, "a2ui");
    assert.equal(r.nodes?.length, 2);
    assert.equal(r.nodes?.[0].id, "doc");
    assert.deepEqual(r.blocks, []);
  });
});

describe("parse markdown+metadata", () => {
  it("returns ParseResult with markdown, sections, metadata", async () => {
    const inner = {
      format: "markdown+metadata",
      filename: "report.docx",
      markdown: "# Title\n\nBody paragraph",
      metadata: { title: "Report", author: "Alice",
        properties: [{ source: "docProps/app.xml", path: "Properties/TotalTime", name: "TotalTime", value: "25" }] },
      summary: { totalBlocks: 3, headings: 1 },
      sections: [
        { heading: "", level: 0, markdown: "Preamble" },
        { heading: "Title", level: 1, markdown: "Body paragraph" },
      ],
    };
    setMock(200, { result: JSON.stringify(inner) });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.parse("report.docx", "markdown+metadata");
    assert.equal(r.status, "ok");
    assert.equal(r.format, "markdown+metadata");
    assert.equal(r.markdown, "# Title\n\nBody paragraph");
    assert.equal(r.metadata.title, "Report");
    assert.deepEqual(r.metadata.properties, [
      { source: "docProps/app.xml", path: "Properties/TotalTime", name: "TotalTime", value: "25" },
    ]);
    assert.equal(r.summary.headings, 1);
    assert.equal(r.sections.length, 2);
    assert.equal(r.sections[0].level, 0);
    assert.equal(r.sections[1].heading, "Title");
    assert.equal(r.sections[1].markdown, "Body paragraph");
    assert.deepEqual(r.blocks, []);
  });
});

describe("structured error", () => {
  it("carries suggestedFix from server", async () => {
    setMock(200, {
      error: "AUTH_REQUIRED",
      message: "An API key is required.",
      suggested_fix: "Call mcpAuth to start device authorization.",
    });
    const c = new DocParse({ apiKey: "", baseUrl });
    await assert.rejects(
      () => c.parse("report.docx"),
      (e: any) => {
        assert.ok(e instanceof DocParseError);
        assert.equal(e.suggestedFix, "Call mcpAuth to start device authorization.");
        return true;
      },
    );
  });
});

describe("parse", () => {
  it("returns ParseResult with blocks", async () => {
    setMock(200, {
      result: JSON.stringify({
        status: "ok",
        filename: "sample.docx",
        format: "docx",
        blocks: [
          { type: "heading", text: "Title", level: 1 },
          { type: "text", text: "Body paragraph" },
        ],
        metadata: { title: "Sample", author: "Test" },
        summary: { totalBlocks: 2, headings: 1 },
      }),
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.parse("sample.docx");
    assert.equal(r.status, "ok");
    assert.equal(r.blocks.length, 2);
    assert.equal(r.blocks[0].type, "heading");
    assert.equal(r.metadata.title, "Sample");
    assert.equal(r.summary.totalBlocks, 2);
  });
});

// ── Error handling ──

describe("error handling", () => {
  it("throws AuthError on 401", async () => {
    setMock(401, { error: "unauthorized" });
    const c = new DocParse({ apiKey: "dp_bad", baseUrl });
    await assert.rejects(() => c.health(), AuthError);
  });

  it("throws QuotaError on 429", async () => {
    setMock(429, { error: "quota exceeded" });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await assert.rejects(() => c.health(), QuotaError);
  });

  it("throws DocParseError on envelope error", async () => {
    setMock(200, { error: "parse failed" });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await assert.rejects(() => c.parse("bad.docx"), DocParseError);
  });

  it("throws DocParseError on 500", async () => {
    setMock(500, { error: "internal" });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await assert.rejects(() => c.health(), DocParseError);
  });

  it("routes envelope 'Invalid or expired API key' to AuthError", async () => {
    setMock(200, { error: "Invalid or expired API key" });
    const c = new DocParse({ apiKey: "dp_bad", baseUrl });
    await assert.rejects(() => c.parse("sample.docx"), AuthError);
  });

  it("routes inner-result auth error to AuthError", async () => {
    setMock(200, {
      result: JSON.stringify({ error: { message: "Invalid or expired API key" } }),
    });
    const c = new DocParse({ apiKey: "dp_bad", baseUrl });
    await assert.rejects(() => c.parse("sample.docx"), AuthError);
  });

  it("routes 'Unauthorized' envelope error to AuthError", async () => {
    setMock(200, { error: "Unauthorized" });
    const c = new DocParse({ apiKey: "dp_bad", baseUrl });
    await assert.rejects(() => c.parse("sample.docx"), AuthError);
  });

  it("non-auth envelope error stays as plain DocParseError (not AuthError)", async () => {
    setMock(200, { error: "malformed document" });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await assert.rejects(
      () => c.parse("bad.docx"),
      (e: unknown) => e instanceof DocParseError && !(e instanceof AuthError),
    );
  });
});

// ── Unstructured compat ──

describe("UnstructuredClient compat", () => {
  it("partition returns elements", async () => {
    setMock(200, {
      result: JSON.stringify([
        { type: "NarrativeText", element_id: "abc", text: "Hello", metadata: { filename: "test.docx" } },
        { type: "Title", element_id: "def", text: "Heading", metadata: {} },
      ]),
    });
    const uc = new UnstructuredClient({ serverUrl: baseUrl, apiKey: "dp_test" });
    const elements = await uc.general.partition({ file: "sample.docx" });
    assert.equal(elements.length, 2);
    assert.equal(elements[0].type, "NarrativeText");
    assert.equal(elements[0].text, "Hello");
  });

  it("partition throws on error", async () => {
    setMock(200, { error: "parse failed" });
    const uc = new UnstructuredClient({ serverUrl: baseUrl });
    await assert.rejects(() => uc.general.partition({ file: "bad.docx" }), DocParseError);
  });

  it("partition routes envelope auth error to AuthError", async () => {
    setMock(200, { error: "Invalid or expired API key" });
    const uc = new UnstructuredClient({ serverUrl: baseUrl, apiKey: "dp_bad" });
    await assert.rejects(() => uc.general.partition({ file: "sample.docx" }), AuthError);
  });

  it("partition routes inner-result auth error to AuthError", async () => {
    setMock(200, {
      result: JSON.stringify({ error: { message: "Invalid or expired API key" } }),
    });
    const uc = new UnstructuredClient({ serverUrl: baseUrl, apiKey: "dp_bad" });
    await assert.rejects(() => uc.general.partition({ file: "sample.docx" }), AuthError);
  });

  it("partition routes 401 status to AuthError", async () => {
    setMock(401, { error: "unauthorized" });
    const uc = new UnstructuredClient({ serverUrl: baseUrl, apiKey: "dp_bad" });
    await assert.rejects(() => uc.general.partition({ file: "sample.docx" }), AuthError);
  });

  it("partition routes 429 status to QuotaError", async () => {
    setMock(429, { error: "quota" });
    const uc = new UnstructuredClient({ serverUrl: baseUrl, apiKey: "dp_test" });
    await assert.rejects(() => uc.general.partition({ file: "sample.docx" }), QuotaError);
  });
});

// ── KeyManager ──

describe("KeyManager", () => {
  it("list returns key list", async () => {
    setMock(200, {
      result: JSON.stringify({ status: "ok", keys: [{ key_id: "k1" }] }),
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const out: any = await c.keys.list("u1");
    assert.equal(out.status, "ok");
    assert.equal(out.keys[0].key_id, "k1");
  });

  it("revoke returns success", async () => {
    setMock(200, { result: JSON.stringify({ status: "revoked" }) });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const out: any = await c.keys.revoke("k1", "u1");
    assert.equal(out.status, "revoked");
  });

  it("rotate returns new key info", async () => {
    setMock(200, {
      result: JSON.stringify({
        status: "active", key: "dp_newkey", keyId: "k2",
        label: "rotated", tier: "free", created: "2026-04-08",
        quota: { requestsPerDay: 50 },
      }),
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const info: any = await c.keys.rotate("k1");
    assert.equal(info.key, "dp_newkey");
  });

  it("usage returns usage info", async () => {
    setMock(200, {
      result: JSON.stringify({
        status: "ok", keyId: "k1", tier: "free",
        usage: { requestsToday: 3, requestsThisMonth: 10, totalRequests: 100 },
        quota: { requestsPerDay: 50 },
      }),
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const u: any = await c.keys.usage("k1");
    assert.equal(u.usage.requestsToday, 3);
  });

  it("propagates auth error from envelope", async () => {
    setMock(200, { error: "Invalid or expired API key" });
    const c = new DocParse({ apiKey: "dp_bad", baseUrl });
    await assert.rejects(() => c.keys.list("u1"), AuthError);
  });
});

describe("keyInfo (#8)", () => {
  it("falls back to keys.list to resolve key_id, then caches", async () => {
    // First mock = keys.list response. Replace before second call.
    setMock(200, {
      result: JSON.stringify({
        status: "ok",
        keys: [
          { key_id: "k_other", key: "dp_other" },
          { key_id: "k_match", key: "dp_test" },
        ],
      }),
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    // Stub usage() to avoid juggling two mock responses on the shared server.
    const calls: string[] = [];
    (c as any).keys.usage = async (kid: string) => {
      calls.push(kid);
      return { status: "ok", keyId: kid };
    };
    const info: any = await c.keyInfo();
    assert.equal(info.keyId, "k_match");
    assert.deepEqual(calls, ["k_match"]);
    // Second call should be cached — no extra list lookup needed.
    setMock(500, { error: "would fail if list re-queried" });
    await c.keyInfo();
    assert.deepEqual(calls, ["k_match", "k_match"]);
  });

  it("throws when no api key configured", async () => {
    const prev = process.env.DOCPARSE_API_KEY;
    delete process.env.DOCPARSE_API_KEY;
    try {
      const c = new DocParse({ baseUrl: "http://nokey.test" });
      await assert.rejects(() => c.keyInfo(), DocParseError);
    } finally {
      if (prev !== undefined) process.env.DOCPARSE_API_KEY = prev;
    }
  });
});

// ── parseFile multipart upload ──

describe("parseFile", () => {
  it("uploads local file via multipart", async () => {
    setMock(200, {
      result: JSON.stringify({
        status: "ok",
        filename: "upload.docx",
        format: "docx",
        blocks: [{ type: "text", text: "hello" }],
        metadata: {},
        summary: { totalBlocks: 1 },
      }),
    });
    // Write a real temp file so the readFileSync path works
    const { mkdtempSync, writeFileSync } = await import("fs");
    const { join } = await import("path");
    const { tmpdir } = await import("os");
    const dir = mkdtempSync(join(tmpdir(), "ailang-parse-test-"));
    const local = join(dir, "upload.docx");
    writeFileSync(local, Buffer.from("PK\x03\x04 fake docx"));
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.parseFile(local);
    assert.equal(r.status, "ok");
    assert.equal(r.blocks[0].text, "hello");
  });

  it("parseFile routes 401 to AuthError", async () => {
    setMock(401, { error: "unauthorized" });
    const { mkdtempSync, writeFileSync } = await import("fs");
    const { join } = await import("path");
    const { tmpdir } = await import("os");
    const dir = mkdtempSync(join(tmpdir(), "ailang-parse-test-"));
    const local = join(dir, "upload.docx");
    writeFileSync(local, Buffer.from("PK\x03\x04 fake"));
    const c = new DocParse({ apiKey: "dp_bad", baseUrl });
    await assert.rejects(() => c.parseFile(local), AuthError);
  });

  it("parseFile routes envelope auth error to AuthError", async () => {
    setMock(200, { error: "Invalid or expired API key" });
    const { mkdtempSync, writeFileSync } = await import("fs");
    const { join } = await import("path");
    const { tmpdir } = await import("os");
    const dir = mkdtempSync(join(tmpdir(), "ailang-parse-test-"));
    const local = join(dir, "upload.docx");
    writeFileSync(local, Buffer.from("PK\x03\x04 fake"));
    const c = new DocParse({ apiKey: "dp_bad", baseUrl });
    await assert.rejects(() => c.parseFile(local), AuthError);
  });
});

// ── responseMeta (header extraction) ──

describe("responseMeta", () => {
  it("parse captures response headers as responseMeta", async () => {
    setMock(
      200,
      { result: "# Hello\n" },
      {
        "X-Request-Id": "req_abc123",
        "X-DocParse-Tier": "pro",
        "X-DocParse-Quota-Remaining-Day": "1990",
        "X-DocParse-Quota-Remaining-Month": "9500",
        "X-DocParse-Quota-Remaining-Ai": "450",
        "X-AilangParse-Format": "markdown",
        "X-AilangParse-Replayable": "true",
      },
    );
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.parse("doc.md", "markdown");
    assert.ok(r.responseMeta, "responseMeta should be populated");
    assert.equal(r.responseMeta!.requestId, "req_abc123");
    assert.equal(r.responseMeta!.tier, "pro");
    assert.equal(r.responseMeta!.quotaRemainingDay, 1990);
    assert.equal(r.responseMeta!.quotaRemainingMonth, 9500);
    assert.equal(r.responseMeta!.quotaRemainingAi, 450);
    assert.equal(r.responseMeta!.format, "markdown");
    assert.equal(r.responseMeta!.replayable, true);
  });

  it("parse defaults responseMeta fields when headers missing", async () => {
    setMock(200, { result: "# Hello\n" });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.parse("doc.md", "markdown");
    assert.ok(r.responseMeta, "responseMeta should still be present");
    assert.equal(r.responseMeta!.requestId, "");
    assert.equal(r.responseMeta!.tier, "");
    assert.equal(r.responseMeta!.quotaRemainingDay, -1);
    assert.equal(r.responseMeta!.replayable, false);
  });

  it("parseFile captures response headers as responseMeta", async () => {
    setMock(
      200,
      {
        result: JSON.stringify({
          status: "ok", filename: "f.docx", format: "docx",
          blocks: [{ type: "text", text: "hi" }], metadata: {}, summary: { totalBlocks: 1 },
        }),
      },
      {
        "X-Request-Id": "req_file456",
        "X-DocParse-Tier": "business",
        "X-AilangParse-Replayable": "false",
      },
    );
    const { mkdtempSync, writeFileSync } = await import("fs");
    const { join } = await import("path");
    const { tmpdir } = await import("os");
    const dir = mkdtempSync(join(tmpdir(), "ailang-meta-test-"));
    const local = join(dir, "f.docx");
    writeFileSync(local, Buffer.from("PK\x03\x04 fake"));
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.parseFile(local);
    assert.ok(r.responseMeta);
    assert.equal(r.responseMeta!.requestId, "req_file456");
    assert.equal(r.responseMeta!.tier, "business");
    assert.equal(r.responseMeta!.replayable, false);
  });
});

// ── parseUrl / sourceUrl ──

describe("parseUrl", () => {
  it("sends sourceUrl in request body", async () => {
    setMock(200, {
      result: JSON.stringify({
        status: "ok", filename: "remote.html", format: "html",
        blocks: [{ type: "text", text: "fetched" }], metadata: {}, summary: { totalBlocks: 1 },
      }),
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await c.parse("", "blocks", { sourceUrl: "https://example.com/page.html" });
    assert.ok(lastRequestBody, "request body should be captured");
    assert.equal(lastRequestBody.sourceUrl, "https://example.com/page.html");
    assert.equal(lastRequestBody.filepath, "");
  });

  it("parseUrl delegates to parse with sourceUrl", async () => {
    setMock(200, {
      result: JSON.stringify({
        status: "ok", filename: "remote.pdf", format: "pdf",
        blocks: [], metadata: {}, summary: { totalBlocks: 0 },
      }),
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.parseUrl("https://example.com/doc.pdf");
    assert.equal(r.status, "ok");
    assert.ok(lastRequestBody);
    assert.equal(lastRequestBody.sourceUrl, "https://example.com/doc.pdf");
    assert.equal(lastRequestBody.filepath, "");
    assert.equal(lastRequestBody.outputFormat, "blocks");
  });

  it("parseUrl passes custom outputFormat", async () => {
    setMock(200, { result: "<h1>Title</h1>" });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await c.parseUrl("https://example.com/doc.pdf", "html");
    assert.ok(lastRequestBody);
    assert.equal(lastRequestBody.outputFormat, "html");
    assert.equal(lastRequestBody.sourceUrl, "https://example.com/doc.pdf");
  });
});

// ── Structured dict error with details and requestId ──

describe("structured dict error", () => {
  it("carries details and requestId from dict error envelope", async () => {
    setMock(200, {
      error: {
        message: "File too large for tier",
        details: { maxBytes: 10485760, actualBytes: 52428800, tier: "free" },
      },
      request_id: "req_err789",
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await assert.rejects(
      () => c.parse("huge.pdf"),
      (e: any) => {
        assert.ok(e instanceof DocParseError);
        assert.equal(e.message, "File too large for tier");
        assert.equal(e.requestId, "req_err789");
        assert.equal(e.details.maxBytes, 10485760);
        assert.equal(e.details.actualBytes, 52428800);
        assert.equal(e.details.tier, "free");
        return true;
      },
    );
  });

  it("dict error with suggested_fix populates suggestedFix", async () => {
    setMock(200, {
      error: {
        message: "Unsupported format",
        suggested_fix: "Use /api/v1/formats to check supported types.",
        details: { format: "xyz" },
      },
      request_id: "req_sf001",
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await assert.rejects(
      () => c.parse("file.xyz"),
      (e: any) => {
        assert.ok(e instanceof DocParseError);
        assert.equal(e.suggestedFix, "Use /api/v1/formats to check supported types.");
        assert.equal(e.details.format, "xyz");
        assert.equal(e.requestId, "req_sf001");
        return true;
      },
    );
  });

  it("inner-result dict error carries details and requestId", async () => {
    setMock(200, {
      result: JSON.stringify({
        error: {
          message: "AI quota exceeded",
          details: { aiUsed: 500, aiLimit: 500 },
        },
        request_id: "req_inner456",
      }),
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await assert.rejects(
      () => c.parse("report.pdf"),
      (e: any) => {
        assert.ok(e instanceof DocParseError);
        assert.equal(e.message, "AI quota exceeded");
        assert.equal(e.requestId, "req_inner456");
        assert.equal(e.details.aiUsed, 500);
        assert.equal(e.details.aiLimit, 500);
        return true;
      },
    );
  });
});

describe("InlineRun", () => {
  it("retains cell formatting through an API parse response", async () => {
    setMock(200, { result: JSON.stringify({ blocks: [{ type: "table", rows: [[{
      text: "linked", runs: [{ text: "linked", bold: true, color: "#123456", href: "https://example.com" }],
    }]] }] }) });
    const client = new DocParse({ apiKey: "dp_test", baseUrl });
    const result = await client.parse("rich-cells.docx");
    const run = result.blocks[0].rows?.[0][0].runs?.[0];
    assert.equal(run?.text, "linked");
    assert.equal(run?.bold, true);
    assert.equal(run?.color, "#123456");
    assert.equal(run?.href, "https://example.com");
  });
  it("decodes runs and itemRuns with the right flags", () => {
    const b: Block = JSON.parse(`{
      "type": "text",
      "text": "plain bold x2",
      "runs": [
        {"text": "plain "},
        {"text": "bold", "bold": true},
        {"text": "2", "vertAlign": "superscript"}
      ]
    }`);
    assert.deepEqual(b.runs?.map((r) => r.text), ["plain ", "bold", "2"]);
    assert.equal(b.runs?.[1].bold, true);
    assert.equal(b.runs?.[0].bold, undefined);
    assert.equal(b.runs?.[2].vertAlign, "superscript");

    // itemRuns is parallel to items; an unformatted item is an empty list
    const l: Block = JSON.parse(`{
      "type": "list",
      "items": ["one", "two"],
      "itemRuns": [[{"text": "one", "italic": true}], []]
    }`);
    assert.equal(l.itemRuns?.length, l.items?.length);
    assert.equal(l.itemRuns?.[0][0].italic, true);
    assert.deepEqual(l.itemRuns?.[1], []);
  });

  it("leaves runs absent when the source carried no formatting", () => {
    const plain: Block = JSON.parse(`{"type":"text","text":"nothing here"}`);
    assert.equal(plain.runs, undefined);
    assert.equal(plain.itemRuns, undefined);
  });

  it("decodes run highlight and block bookmarks when present, and leaves them absent otherwise", () => {
    const h: Block = JSON.parse(`{
      "type": "heading",
      "text": "Overview",
      "level": 1,
      "bookmarks": ["overview", "intro"],
      "runs": [
        {"text": "Over", "highlight": "#ffff00"},
        {"text": "view"}
      ]
    }`);
    assert.deepEqual(h.bookmarks, ["overview", "intro"]);
    assert.equal(h.runs?.[0].highlight, "#ffff00");
    assert.equal(h.runs?.[1].highlight, undefined);

    const plain: Block = JSON.parse(`{"type":"text","text":"no bookmarks"}`);
    assert.equal(plain.bookmarks, undefined);
    assert.equal(plain.runs, undefined);
  });
});

describe("convert", () => {
  it("decodes base64 targets to bytes and echoes metadata", async () => {
    const zip = Buffer.from("PK\u0003\u0004fakezip");
    setMock(200, {
      result: JSON.stringify({
        status: "success", request_id: "req_c1", source_format: "zip-office",
        source_subtype: "docx", target: "pptx", filename: "report.pptx",
        content_type: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        encoding: "base64", size_bytes: zip.length, content: zip.toString("base64"),
      }),
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.convert("report.docx", { target: "pptx" });
    assert.deepEqual(Buffer.from(r.content), zip);
    assert.equal(r.filename, "report.pptx");
    assert.equal(r.target, "pptx");
    assert.equal(r.sourceSubtype, "docx");
    assert.equal(r.sizeBytes, zip.length);
    assert.equal(lastRequestBody.target, "pptx");
  });

  it("decodes utf8 targets without base64", async () => {
    // encoding is load-bearing: html/md/qmd come back as readable UTF-8.
    setMock(200, {
      result: JSON.stringify({
        status: "success", target: "md", filename: "a.md",
        content_type: "text/markdown", encoding: "utf8",
        size_bytes: 7, content: "# Hello",
      }),
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.convert("a.docx", { target: "md" });
    assert.equal(r.text(), "# Hello");
  });

  it("sends the target verbatim so the server can normalise it", async () => {
    setMock(200, { result: JSON.stringify({ status: "success", target: "html", encoding: "utf8", content: "<p/>" }) });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await c.convert("x.docx", { target: "MARKDOWN" });
    assert.equal(lastRequestBody.target, "MARKDOWN");
  });
});

// ── pdfBackend on parse entry points ──

const OK_PARSE = {
  result: JSON.stringify({
    status: "ok", filename: "doc.pdf", format: "pdf",
    blocks: [], metadata: {}, summary: { totalBlocks: 0 },
  }),
};

async function tempFile(name: string, size: number | Buffer): Promise<string> {
  const { mkdtempSync, writeFileSync, truncateSync } = await import("fs");
  const { join } = await import("path");
  const { tmpdir } = await import("os");
  const p = join(mkdtempSync(join(tmpdir(), "ailang-parse-test-")), name);
  if (typeof size === "number") {
    writeFileSync(p, "");
    truncateSync(p, size); // sparse: no real disk use
  } else {
    writeFileSync(p, size);
  }
  return p;
}

describe("pdfBackend", () => {
  it("parse sends pdfBackend and gcsRef", async () => {
    setMock(200, OK_PARSE);
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await c.parse("", "blocks", { pdfBackend: "ai", gcsRef: "gs://b/big.pdf" });
    assert.equal(lastRequestBody.pdfBackend, "ai");
    assert.equal(lastRequestBody.gcsRef, "gs://b/big.pdf");
  });

  it("parse omits pdfBackend by default", async () => {
    setMock(200, OK_PARSE);
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await c.parse("sample_pdf");
    assert.equal("pdfBackend" in lastRequestBody, false);
    assert.equal("gcsRef" in lastRequestBody, false);
  });

  it("parseUrl sends pdfBackend", async () => {
    setMock(200, OK_PARSE);
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await c.parseUrl("https://example.com/scan.pdf", "blocks", { pdfBackend: "poppler" });
    assert.equal(lastRequestBody.pdfBackend, "poppler");
    assert.equal(lastRequestBody.sourceUrl, "https://example.com/scan.pdf");
  });

  it("parseFile sends pdfBackend as a form field", async () => {
    setMock(200, OK_PARSE);
    const local = await tempFile("scan.pdf", Buffer.from("%PDF-1.4"));
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await c.parseFile(local, "blocks", { pdfBackend: "ai" });
    assert.match(String(lastRequestBody), /name="pdfBackend"\r\n\r\nai\r\n/);
  });

  it("parseFile omits pdfBackend by default", async () => {
    setMock(200, OK_PARSE);
    const local = await tempFile("doc.pdf", Buffer.from("%PDF-1.4"));
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await c.parseFile(local);
    assert.equal(String(lastRequestBody).includes('name="pdfBackend"'), false);
  });
});

// ── Uploads over the platform's 32 MiB request cap ──

describe("FILE_TOO_LARGE", () => {
  it("exports the cap", async () => {
    const mod = await import("../src/index.ts");
    assert.equal(mod.MAX_DIRECT_UPLOAD_BYTES, 33554432);
    assert.equal(mod.FILE_TOO_LARGE, "FILE_TOO_LARGE");
  });

  it("parseFile over the cap throws before sending", async () => {
    setMock(200, OK_PARSE);
    const big = await tempFile("big.pdf", 33554432 + 1);
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await assert.rejects(() => c.parseFile(big), (e: any) => {
      assert.ok(e instanceof DocParseError);
      assert.equal(e.code, "FILE_TOO_LARGE");
      assert.equal(e.statusCode, 413);
      assert.equal(e.details.size_bytes, 33554433);
      assert.equal(e.details.limit_bytes, 33554432);
      assert.match(e.message, /parseUrl/);
      assert.match(e.message, /\/api\/v1\/upload\/url/);
      return true;
    });
    assert.equal(requestCount, 0);
  });

  it("parseFile at exactly the cap is sent", async () => {
    setMock(200, OK_PARSE);
    const ok = await tempFile("ok.pdf", 33554432);
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await c.parseFile(ok);
    assert.equal(requestCount, 1);
  });

  it("HTML 413 from the front end becomes FILE_TOO_LARGE", async () => {
    setMock(413, {});
    mockRawBody = "<!DOCTYPE html><html><title>Error 413 (Request Entity Too Large)!!1</title></html>";
    const local = await tempFile("doc.pdf", Buffer.from("%PDF-1.4"));
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await assert.rejects(() => c.parseFile(local), (e: any) => {
      assert.ok(e instanceof DocParseError);
      assert.equal(e.code, "FILE_TOO_LARGE");
      assert.equal(e.statusCode, 413);
      assert.equal(/<html/i.test(e.message), false);
      assert.match(e.message, /sourceUrl/);
      return true;
    });
  });

  it("JSON 413 from the API keeps its own message and code", async () => {
    setMock(413, { error: { code: "FILE_TOO_LARGE", message: "File exceeds your tier limit (10 MB)" } });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await assert.rejects(() => c.parse("sample_pdf"), (e: any) => {
      assert.equal(e.code, "FILE_TOO_LARGE");
      assert.match(e.message, /tier limit/);
      return true;
    });
  });

  it("compat partition over the cap throws before sending", async () => {
    setMock(200, {});
    const big = await tempFile("big.docx", 33554432 + 1);
    const uc = new UnstructuredClient({ serverUrl: baseUrl, apiKey: "dp_test" });
    await assert.rejects(() => uc.general.partition({ file: big }), (e: any) => {
      assert.equal(e.code, "FILE_TOO_LARGE");
      return true;
    });
    assert.equal(requestCount, 0);
  });

  it("structured envelope code is exposed", async () => {
    setMock(200, { error: { code: "FILE_TOO_LARGE", message: "too big" }, request_id: "r1" });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    await assert.rejects(() => c.parse("x"), (e: any) => {
      assert.equal(e.code, "FILE_TOO_LARGE");
      assert.equal(e.requestId, "r1");
      return true;
    });
  });
});

// ── Citation anchors ──

describe("citation anchors", () => {
  it("preserves plainText, block/cell/item anchors, and comment threading", async () => {
    const plainText = "Termination\nEither party may terminate.\nFee\n$100\nItem A\nItem B\nPlease review";
    setMock(200, {
      result: JSON.stringify({
        status: "success",
        filename: "msa.docx",
        format: "zip-office",
        plainText,
        blocks: [
          {
            type: "heading",
            id: "blk_111111111111",
            text: "Termination",
            level: 2,
            source: { part: "word/document.xml", path: "body/p[0]", page: 2, bbox: [72, 120.5, 540, 140] },
            charStart: 0,
            charEnd: 11,
          },
          {
            type: "text",
            id: "blk_222222222222",
            text: "Either party may terminate.",
            source: { part: "word/document.xml", path: "body/p[1]" },
            charStart: 12,
            charEnd: 39,
          },
          {
            type: "table",
            id: "blk_333333333333",
            source: { part: "word/document.xml", path: "body/tbl[0]" },
            charStart: 40,
            charEnd: 48,
            headers: [
              { text: "Fee", id: "blk_333333333334", source: { part: "word/document.xml", path: "body/tbl[0]/tr[0]/tc[0]" }, charStart: 40, charEnd: 43 },
            ],
            rows: [
              [{ text: "$100", id: "blk_333333333335", source: { part: "word/document.xml", path: "body/tbl[0]/tr[1]/tc[0]" }, charStart: 44, charEnd: 48 }],
            ],
          },
          {
            type: "list",
            id: "blk_444444444444",
            items: ["Item A", "Item B"],
            source: { part: "word/document.xml", path: "body/list[0]" },
            charStart: 49,
            charEnd: 62,
            itemAnchors: [
              { id: "blk_444444444445", source: { part: "word/document.xml", path: "body/list[0]/li[0]" }, charStart: 49, charEnd: 55 },
              { id: "blk_444444444446", source: { part: "word/document.xml", path: "body/list[0]/li[1]" }, charStart: 56, charEnd: 62 },
            ],
          },
          {
            type: "comment",
            id: "7",
            blockId: "blk_555555555555",
            parentId: "3",
            text: "Please review",
            anchored: true,
            anchorKind: "range",
            anchorText: "terminate",
            anchorBlockId: "blk_222222222222",
            anchorCharStart: 29,
            anchorCharEnd: 38,
            source: { part: "word/comments.xml", path: "comments/c[7]" },
            charStart: 63,
            charEnd: 76,
          },
        ],
        metadata: {},
        summary: { totalBlocks: 5 },
      }),
    });

    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.parse("msa.docx");
    assert.equal(r.plainText, plainText);

    const h = r.blocks[0];
    assert.equal(h.id, "blk_111111111111");
    assert.equal(h.source?.page, 2);
    assert.deepEqual(h.source?.bbox, [72, 120.5, 540, 140]);
    assert.equal(r.plainText?.slice(h.charStart, h.charEnd), h.text);

    const cell = r.blocks[2].rows?.[0][0];
    assert.equal(cell?.id, "blk_333333333335");
    assert.equal(r.plainText?.slice(cell?.charStart, cell?.charEnd), "$100");

    const lst = r.blocks[3];
    assert.equal(lst.itemAnchors?.length, lst.items?.length);
    assert.equal(r.plainText?.slice(lst.itemAnchors?.[1].charStart, lst.itemAnchors?.[1].charEnd), "Item B");

    const cm = r.blocks[4];
    assert.equal(cm.id, "7");
    assert.equal(cm.parentId, "3");
    assert.equal(cm.blockId, "blk_555555555555");
    assert.equal(cm.anchorBlockId, "blk_222222222222");
    assert.equal(r.plainText?.slice(cm.anchorCharStart, cm.anchorCharEnd), "terminate");
  });

  it("defaults plainText to empty string on legacy responses", async () => {
    setMock(200, {
      result: JSON.stringify({
        status: "ok",
        filename: "old.docx",
        format: "docx",
        blocks: [{ type: "text", text: "hi" }],
        metadata: {},
        summary: { totalBlocks: 1 },
      }),
    });
    const c = new DocParse({ apiKey: "dp_test", baseUrl });
    const r = await c.parse("old.docx");
    assert.equal(r.plainText, "");
    assert.equal(r.blocks[0].source, undefined);
    assert.equal(r.blocks[0].charStart, undefined);
  });
});
