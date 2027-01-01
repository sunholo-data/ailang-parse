# @ailang/parse

JavaScript/TypeScript client and MCP server for the [AILANG Parse](https://www.sunholo.com/ailang-parse/) document parsing API. Parse 19 formats (including LaTeX/arXiv and RTF), generate 9 — zero dependencies, native fetch.

## Install

```bash
npm install @ailang/parse
```

## MCP Server (Claude Desktop, Cursor, VS Code)

Run as a stdio MCP server that bridges to the hosted AILANG Parse API. Requires Node.js >= 18.

```json
{
  "mcpServers": {
    "ailang-parse": {
      "command": "npx",
      "args": ["-y", "@ailang/parse", "mcp"]
    }
  }
}
```

Add to `claude_desktop_config.json` (Claude Desktop), `.cursor/mcp.json` (Cursor), or `.vscode/settings.json` (VS Code). Provides 7 tools: parse, convert, formats, estimate, auth, auth-poll, and account.

## Quick Start

```typescript
import { DocParse } from '@ailang/parse'

const client = new DocParse({ apiKey: 'dp_your_key_here' });

// Parse a document
const result = await client.parse('report.docx');
console.log(`${result.blocks.length} blocks, format: ${result.format}`);

for (const block of result.blocks) {
  switch (block.type) {
    case 'heading':
      console.log(`  H${block.level}: ${block.text}`);
      break;
    case 'table':
      console.log(`  Table: ${block.headers?.length} cols, ${block.rows?.length} rows`);
      break;
    case 'change':
      console.log(`  ${block.changeType} by ${block.author}: ${block.text}`);
      break;
    default:
      console.log(`  ${block.type}: ${block.text?.slice(0, 80)}`);
  }
}
```

## Parse Documents

```typescript
// Parse with different output formats
const blocks = await client.parse('report.docx');                    // Block ADT (default)
const markdown = await client.parse('report.docx', 'markdown');      // Markdown
const html = await client.parse('report.docx', 'html');              // HTML
const mdMeta = await client.parse('report.docx', 'markdown+metadata'); // Markdown with sections

// Upload a local file (multipart)
const result = await client.parseFile('local/report.docx');

// Parse from a signed URL (GCS, S3, Azure Blob — no local file needed)
const result = await client.parseUrl(
  'https://storage.googleapis.com/bucket/doc.docx?X-Goog-Signature=...',
  'markdown+metadata',
);

// Access structured data
console.log(result.status);           // "success"
console.log(result.blocks);           // Block[]
console.log(result.metadata.title);   // Document title
console.log(result.summary.tables);   // Number of tables

// Every property the file records, verbatim (DOCX/PPTX/XLSX/ODT/ODP/ODS):
// authorship, dates and editing time under their original names
const editMinutes = result.metadata.properties?.find((p) => p.name === 'TotalTime')?.value; // "25"

// markdown+metadata format includes sections
console.log(result.markdown);
for (const s of result.sections) {
  console.log(`  ${s.heading}: ${s.markdown.slice(0, 60)}...`);
}
```

## PDF Backends

`parse`, `parseUrl` and `parseFile` take a `pdfBackend` option (so does
`convert`). It only affects PDF sources:

| `pdfBackend` | How the PDF is read | Billed as |
|---|---|---|
| `""` (default) | server default, currently `pdftotext` | a standard request |
| `"pdftotext"` | text layer, deterministic | a standard request |
| `"poppler"` | structure from poppler: headings, lists, tables, pictures, header/footer | a standard request |
| `"ai"` | page images are sent to Google Gemini via Vertex AI; needed for scanned or image-only PDFs | an **AI request** (counts against the AI quota) |

```typescript
const scanned = await client.parseFile('scan.pdf', 'blocks', { pdfBackend: 'ai' });
const report = await client.parseUrl('https://example.com/report.pdf', 'blocks', { pdfBackend: 'poppler' });
const sample = await client.parse('sample_pdf', 'markdown', { pdfBackend: 'pdftotext' });
```

The model and processing region used for `"ai"` are listed by
`GET /api/v1/capabilities` under `ai_processing`.

A scanned PDF read with a text backend (the default) fails with error code
`PDF_TEXT_LAYER_SPARSE` instead of returning blank pages; retry it with `pdfBackend: "ai"`.

## File Size Limits

| | Free | Pro | Business |
|---|---|---|---|
| Per-file limit | 10 MB | 25 MB | 50 MB |
| Direct upload (`parseFile`, compat `partition`) | 10 MB | 25 MB | **32 MB** |
| `sourceUrl` / `parseUrl` | 10 MB | 25 MB | 50 MB |
| `POST /api/v1/upload/url` + `gcs_ref` | — | — | 50 MB |

Direct upload is limited to 32 MB (32 MiB, 33,554,432 bytes) by the hosting
platform on every tier. A request above that never reaches the API, so the
SDK checks the size first and throws `DocParseError` with
`code === "FILE_TOO_LARGE"` without sending anything. If the platform rejects
an upload anyway (HTTP 413 with an HTML page), the SDK throws the same error.

Larger files (Business, up to 50 MB) go by URL instead:

```typescript
import { DocParseError, FILE_TOO_LARGE } from '@ailang/parse';

try {
  await client.parseFile('big.pdf');
} catch (e) {
  if (!(e instanceof DocParseError) || e.code !== FILE_TOO_LARGE) throw e;
  // A signed or public https URL; the server fetches it.
  await client.parseUrl(signedUrl);
  // Or, on Business: POST /api/v1/upload/url, PUT the file to the
  // returned upload_url, then:
  await client.parse('', 'blocks', { gcsRef: 'gs://...' });
}
```

## Response Metadata

Every parse result includes quota and request metadata from response headers:

```typescript
const result = await client.parse('report.docx');
const meta = result.responseMeta;

console.log(meta.requestId);           // "req_abc123"
console.log(meta.tier);                // "free", "pro", or "business"
console.log(meta.quotaRemainingDay);   // Requests left today
console.log(meta.quotaRemainingMonth); // Requests left this month
console.log(meta.quotaRemainingAi);    // AI pages remaining
console.log(meta.format);             // Detected input format ("docx", etc.)
console.log(meta.replayable);         // Whether this request can be replayed
```

## Block Types

All 11 block types are fully typed:

```typescript
import type { Block, Cell, SourceLocation, ItemAnchor, ParseResult } from '@ailang/parse'

// Type narrowing via block.type
for (const block of result.blocks) {
  if (block.type === 'section') {
    console.log(`Section: ${block.kind}`);  // "slide", "header", etc.
    for (const child of block.blocks ?? []) {
      console.log(`  ${child.type}: ${child.text}`);
    }
  }
}
```

## Citation Anchors

Every parsed block, table cell, and list item carries a deterministic `blk_<12-hex>` `id`, a `source` (`{ part, path, page?, bbox? }`), and character offsets (`charStart`, `charEnd`) into `result.plainText`:

```typescript
for (const b of result.blocks) {
  if (b.charStart !== undefined && b.charEnd !== undefined && b.charStart >= 0) {
    const quote = result.plainText?.slice(b.charStart, b.charEnd);
    console.log(`[${b.id}] (${b.source?.part}#${b.source?.path}) ${quote}`);
  }
}
```

On `comment` blocks, `id` stays the comment ID (preserving `parentId` threading), while `blockId` holds the deterministic `blk_<12-hex>` ID and `anchorBlockId` / `anchorCharStart` / `anchorCharEnd` point to the annotated span.

## API Key Management

API key resolution (checked in order):
1. Explicit `apiKey` in constructor options
2. `DOCPARSE_API_KEY` environment variable (Node.js)
3. Saved credentials in `~/.config/ailang-parse/credentials.json`

Use the device auth flow to get an API key. The user signs in once — the key is saved automatically and reused in future sessions.

```typescript
import { DocParse } from '@ailang/parse';

// First time: deviceAuth() opens browser, user signs in, key saved to disk
const client = new DocParse();
await client.deviceAuth({ label: 'my-agent' });

// Future sessions: key auto-loaded from ~/.config/ailang-parse/credentials.json
const client = new DocParse();
const result = await client.parse('report.docx');

// Usage / Rotate / Revoke
const usage = await client.keys.usage('keyId123', 'user123');
const newKey = await client.keys.rotate('keyId123', 'user123');
await client.keys.revoke('keyId123', 'user123');
```

## Migrating from Unstructured

```typescript
// Before
import { UnstructuredClient } from 'unstructured-client';
const client = new UnstructuredClient({ serverUrl: 'https://api.unstructured.io' });

// After — one import change
import { UnstructuredClient } from '@ailang/parse'
const client = new UnstructuredClient({
  serverUrl: 'https://api.parse.sunholo.com'
});

// All existing code works unchanged
const elements = await client.general.partition({ file: 'report.docx' });
```

## Error Handling

```typescript
import { DocParse, DocParseError, AuthError, QuotaError } from '@ailang/parse'

try {
  const result = await client.parse('file.docx');
} catch (e) {
  if (e instanceof AuthError) console.log('Bad API key');
  else if (e instanceof QuotaError) console.log('Quota exceeded');
  else if (e instanceof DocParseError) {
    console.log(`API error: ${e.statusCode}`);
    console.log(`  code: ${e.code}`);                        // e.g. "FILE_TOO_LARGE"
    console.log(`  suggested fix: ${e.suggestedFix}`);
    console.log(`  details: ${JSON.stringify(e.details)}`);  // Structured error details
    console.log(`  request ID: ${e.requestId}`);             // For support/debugging
  }
}
```

## Configuration

```typescript
const client = new DocParse({
  apiKey: 'dp_your_key',
  baseUrl: 'https://your-deployment.run.app',  // Custom endpoint
  timeout: 120000,                              // Request timeout (ms)
});
```

### Retry on transient failures

`parse` / `parseFile` can retry transient AI-provider failures (the server
returns `502`/`503`/`504`, and marks safe-to-retry `5xx` with
`X-AilangParse-Replayable`). Retry is **off by default** — opt in with `retry`:

```typescript
const client = new DocParse({
  apiKey: 'dp_your_key',
  retry: {
    maxRetries: 3,            // default 0 (no retry)
    retryableStatuses: [502, 503, 504],
    respectReplayable: true,  // also retry replayable 5xx
    backoffBaseMs: 1000,      // delay N = min(base * 2**N, max)
    backoffMaxMs: 30000,
  },
});
```

## Browser Usage

Works in browsers with native `fetch`:

```html
<script type="module">
  import { DocParse } from './node_modules/@ailang/parse/src/index.js';

  const client = new DocParse({ apiKey: 'dp_your_key' });
  const health = await client.health();
  console.log(health.status); // "healthy"
</script>
```

## License

Apache 2.0 — see [LICENSE](LICENSE), same as the rest of the AILANG Parse project.

## Links

- [AILANG Parse Website](https://www.sunholo.com/ailang-parse/)
- [API Documentation](https://www.sunholo.com/ailang-parse//api.html)
- [GitHub](https://github.com/sunholo-data/ailang-parse)
