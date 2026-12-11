// Unit + golden tests for docs/js/docparse-blocks.js — the shared block
// transformation layer used by both the homepage WASM demo and the workbench.
//
// Run from repo root:
//
//   node --test docs/js/__tests__/
//
// No browser, no WASM, no headless runner — just Node's built-in test runner
// loading the IIFE into a vm context with a `window` shim. The point is to
// pin the *transformation* layer (section flattening, markdown emission,
// insights counts, merged-cell detection) so the next regression like
// "challenge_merged_cells.xlsx renders empty" gets caught before it ships.

import { test } from 'node:test';
// Non-strict assert: vm.runInContext gives the loaded module its own
// Array/Object prototypes, so deepStrictEqual would fail on values that are
// structurally identical but cross-realm. deepEqual ignores the prototype.
import assert from 'node:assert';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import vm from 'node:vm';

const __dirname = dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = resolve(__dirname, '..', '..', '..');
const BLOCKS_PATH = resolve(REPO_ROOT, 'docs', 'js', 'docparse-blocks.js');
const FIXTURES_DIR = resolve(__dirname, 'fixtures');

// Load docparse-blocks.js into a sandboxed vm context with a window shim,
// then return the resulting `window.DocParseBlocks` object.
function loadDocParseBlocks() {
  const code = readFileSync(BLOCKS_PATH, 'utf8');
  const ctx = { window: {} };
  vm.createContext(ctx);
  vm.runInContext(code, ctx, { filename: 'docparse-blocks.js' });
  if (!ctx.window.DocParseBlocks) {
    throw new Error('docparse-blocks.js did not expose window.DocParseBlocks');
  }
  return ctx.window.DocParseBlocks;
}

function loadFixture(name) {
  return JSON.parse(readFileSync(resolve(FIXTURES_DIR, name), 'utf8'));
}

const DPB = loadDocParseBlocks();

// ── typeOf ──────────────────────────────────────────────────────────────

test('typeOf normalizes canonical types', () => {
  assert.equal(DPB.typeOf({ type: 'heading' }), 'heading');
  assert.equal(DPB.typeOf({ type: 'Table' }), 'table');
  assert.equal(DPB.typeOf({ type: 'section' }), 'section');
  assert.equal(DPB.typeOf({ type: 'image' }), 'image');
});

test('typeOf normalizes legacy aliases', () => {
  assert.equal(DPB.typeOf({ type: 'paragraph' }), 'text');
  assert.equal(DPB.typeOf({ type: 'para' }), 'text');
  assert.equal(DPB.typeOf({ type: 'trackchange' }), 'change');
  assert.equal(DPB.typeOf({ type: 'tracked' }), 'change');
});

test('typeOf returns "unknown" for nullish/garbage', () => {
  assert.equal(DPB.typeOf(null), 'unknown');
  assert.equal(DPB.typeOf(undefined), 'unknown');
  assert.equal(DPB.typeOf({}), 'unknown');
  assert.equal(DPB.typeOf('not an object'), 'unknown');
});

// ── cellText ────────────────────────────────────────────────────────────

test('cellText handles all the shapes parsers actually emit', () => {
  assert.equal(DPB.cellText('plain'), 'plain');           // CSV/XLSX path
  assert.equal(DPB.cellText({ text: 'rich' }), 'rich');   // DOCX path
  assert.equal(DPB.cellText({ text: 'm', colSpan: 2 }), 'm'); // merged
  assert.equal(DPB.cellText(null), '');
  assert.equal(DPB.cellText(undefined), '');
  assert.equal(DPB.cellText({}), '');
});

// ── flatten ─────────────────────────────────────────────────────────────

test('flatten unwraps container sections (sheet, slide, article, thread)', () => {
  const blocks = [
    { type: 'section', kind: 'sheet', blocks: [
      { type: 'heading', text: 'Sheet 1' },
      { type: 'table', rows: [['a', 'b']] },
    ]},
  ];
  const flat = DPB.flatten(blocks);
  assert.equal(flat.length, 2);
  assert.equal(flat[0].type, 'heading');
  assert.equal(flat[1].type, 'table');
  // Tagged with enclosing section kind so consumers can render context.
  assert.equal(flat[0]._sectionKind, 'sheet');
  assert.equal(flat[1]._sectionKind, 'sheet');
});

test('flatten keeps atomic sections intact (comment, header, footer, attachment)', () => {
  const blocks = [
    { type: 'section', kind: 'comment', blocks: [{ type: 'text', text: 'hi' }] },
    { type: 'section', kind: 'header',  blocks: [{ type: 'text', text: 'top' }] },
    { type: 'section', kind: 'footer',  blocks: [{ type: 'text', text: 'bot' }] },
  ];
  const flat = DPB.flatten(blocks);
  assert.equal(flat.length, 3);
  flat.forEach(b => assert.equal(b.type, 'section'));
  assert.deepEqual(flat.map(b => b.kind), ['comment', 'header', 'footer']);
});

test('flatten does not mutate input blocks', () => {
  const original = [{ type: 'section', kind: 'sheet', blocks: [{ type: 'text', text: 'x' }] }];
  const snapshot = JSON.stringify(original);
  DPB.flatten(original);
  assert.equal(JSON.stringify(original), snapshot);
});

test('flatten tolerates non-array input', () => {
  assert.deepEqual(DPB.flatten(null), []);
  assert.deepEqual(DPB.flatten(undefined), []);
  assert.deepEqual(DPB.flatten('nope'), []);
});

test('flatten recurses through nested container sections', () => {
  const blocks = [
    { type: 'section', kind: 'article', blocks: [
      { type: 'section', kind: 'sheet', blocks: [
        { type: 'heading', text: 'deep' },
      ]},
    ]},
  ];
  const flat = DPB.flatten(blocks);
  assert.equal(flat.length, 1);
  assert.equal(flat[0].type, 'heading');
});

// ── merged cell detection ───────────────────────────────────────────────

test('isMergedCell detects colSpan/rowSpan/merged flags', () => {
  assert.equal(DPB.isMergedCell({ text: 'x', colSpan: 2 }), true);
  assert.equal(DPB.isMergedCell({ text: 'x', rowSpan: 3 }), true);
  assert.equal(DPB.isMergedCell({ text: 'x', merged: true }), true);
  assert.equal(DPB.isMergedCell({ text: 'x', colSpan: 1, rowSpan: 1 }), false);
  assert.equal(DPB.isMergedCell('plain'), false);
  assert.equal(DPB.isMergedCell(null), false);
});

test('isMergedTable / countMergedCells walk row arrays', () => {
  const table = { type: 'table', rows: [
    ['a', 'b', 'c'],
    [{ text: 'span', colSpan: 2 }, 'c'],
    ['d', { text: 'r', rowSpan: 2 }, 'e'],
  ]};
  assert.equal(DPB.isMergedTable(table), true);
  assert.equal(DPB.countMergedCells(table), 2);
});

test('isMergedTable returns false for plain string-array tables (current XLSX shape)', () => {
  // This is the shape both CLI and WASM emit today since xlsx_parser uses
  // simpleCell() unconditionally. When merge-range parsing lands, these
  // fixtures will need refreshing.
  const table = { type: 'table', rows: [['Region', 'Revenue'], ['EU', '100']] };
  assert.equal(DPB.isMergedTable(table), false);
  assert.equal(DPB.countMergedCells(table), 0);
});

// ── computeInsights ─────────────────────────────────────────────────────

test('computeInsights walks flattened blocks and tallies features', () => {
  const blocks = [
    { type: 'heading', text: 'H' },
    { type: 'change', changeType: 'insertion', author: 'a', text: 't' },
    { type: 'section', kind: 'comment', blocks: [{ type: 'text', text: 'c' }] },
    { type: 'section', kind: 'header',  blocks: [{ type: 'text', text: 'h' }] },
    { type: 'section', kind: 'sheet',   blocks: [
      { type: 'table', rows: [[{ text: 'm', colSpan: 2 }, 'x']] },
    ]},
  ];
  const i = DPB.computeInsights(blocks);
  assert.equal(i.headings, 1);
  assert.equal(i.changes, 1);
  assert.equal(i.comments, 1);
  assert.equal(i.headfoot, 1);
  assert.equal(i.tables, 1);
  assert.equal(i.merged, 1);
});

// ── toMarkdown ──────────────────────────────────────────────────────────

test('toMarkdown emits headings with correct level', () => {
  const md = DPB.toMarkdown([
    { type: 'heading', level: 1, text: 'H1' },
    { type: 'heading', level: 3, text: 'H3' },
  ]);
  assert.match(md, /^# H1/m);
  assert.match(md, /^### H3/m);
});

test('toMarkdown clamps heading level to [1,6]', () => {
  const md = DPB.toMarkdown([
    { type: 'heading', level: 0, text: 'low' },
    { type: 'heading', level: 99, text: 'high' },
  ]);
  assert.match(md, /^# low/m);
  assert.match(md, /^###### high/m);
});

test('toMarkdown emits tables with header + separator + rows', () => {
  const md = DPB.toMarkdown([{
    type: 'table',
    headers: ['A', 'B'],
    rows: [['1', '2'], ['3', '4']],
  }]);
  assert.match(md, /\| A \| B \|/);
  assert.match(md, /\| --- \| --- \|/);
  assert.match(md, /\| 1 \| 2 \|/);
  assert.match(md, /\| 3 \| 4 \|/);
});

test('toMarkdown derives table headers from first row when headers missing', () => {
  const md = DPB.toMarkdown([{
    type: 'table',
    rows: [['Col1', 'Col2'], ['v1', 'v2']],
  }]);
  assert.match(md, /\| Col1 \| Col2 \|/);
});

test('toMarkdown emits ordered/unordered lists', () => {
  const ul = DPB.toMarkdown([{ type: 'list', items: ['a', 'b'] }]);
  assert.equal(ul, '- a\n- b');
  const ol = DPB.toMarkdown([{ type: 'list', ordered: true, items: ['a', 'b'] }]);
  assert.equal(ol, '1. a\n2. b');
});

test('toMarkdown emits change blocks as quoted lines with author', () => {
  const md = DPB.toMarkdown([{
    type: 'change', changeType: 'insertion', author: 'Mark', text: 'new line',
  }]);
  assert.match(md, /^> \*\*insertion\*\* by Mark: new line$/);
});

test('toMarkdown unwraps sheet sections so XLSX content is not lost', () => {
  // The exact bug that triggered this whole module: XLSX SectionBlock
  // children were dropped because the renderer didn't recurse into sections.
  const md = DPB.toMarkdown([{
    type: 'section', kind: 'sheet', blocks: [
      { type: 'heading', level: 2, text: 'Sheet1' },
      { type: 'table', rows: [['A', 'B']] },
    ],
  }]);
  assert.match(md, /## Sheet1/);
  assert.match(md, /\| A \| B \|/);
});

// ── Golden fixture tests ────────────────────────────────────────────────
// These pin real parser output. If a parser change shifts output shape, the
// fixture has to be regenerated *intentionally*. That's the point.

test('golden: challenge_merged_cells.xlsx — flatten unwraps both sheets', () => {
  const blocks = loadFixture('challenge_merged_cells_xlsx.json');
  // Two sheets at the top level.
  assert.equal(blocks.length, 2);
  assert.equal(blocks[0].type, 'section');
  assert.equal(blocks[0].kind, 'sheet');

  const flat = DPB.flatten(blocks);
  // Each sheet has heading + table → 4 leaves total.
  assert.equal(flat.length, 4);
  const types = flat.map(b => b.type);
  assert.deepEqual(types, ['heading', 'table', 'heading', 'table']);
  // All leaves are tagged with their sheet origin.
  flat.forEach(b => assert.equal(b._sectionKind, 'sheet'));
});

test('golden: challenge_merged_cells.xlsx — markdown contains both tables', () => {
  const blocks = loadFixture('challenge_merged_cells_xlsx.json');
  const md = DPB.toMarkdown(blocks);
  assert.match(md, /Region/);
  assert.match(md, /Revenue/);
  assert.match(md, /Merged 2 rows/);
});

test('golden: challenge_merged_cells.xlsx — insights count both tables', () => {
  const blocks = loadFixture('challenge_merged_cells_xlsx.json');
  const i = DPB.computeInsights(blocks);
  assert.equal(i.tables, 2);
  // Current parser shape: simpleCell() for every cell, so no merged metadata.
  // When xlsx_parser learns merge-range detection, this assertion flips to >0
  // and the fixture has to be regenerated.
  assert.equal(i.merged, 0);
});

test('golden: comments.docx — insights detect comments as atomic sections', () => {
  const blocks = loadFixture('comments_docx.json');
  const i = DPB.computeInsights(blocks);
  assert.ok(i.comments >= 1, 'expected at least one comment');
});

test('golden: track_changes_move.docx — insights detect change blocks', () => {
  const blocks = loadFixture('track_changes_move_docx.json');
  const i = DPB.computeInsights(blocks);
  assert.ok(i.changes >= 1, 'expected at least one change block');
});

test('golden: ailang_formats.csv — single table renders as markdown', () => {
  const blocks = loadFixture('ailang_formats_csv.json');
  assert.equal(blocks.length, 1);
  assert.equal(blocks[0].type, 'table');
  const md = DPB.toMarkdown(blocks);
  assert.match(md, /\|/); // pipes present → table emitted
  assert.match(md, /---/); // separator row present
});

// ── LLM bundle (workbench "Download LLM bundle (.zip)") ────────────────
// The bundle is what a person with no API key drops into ChatGPT / Claude /
// Gemini, so the properties pinned here are the ones that matter there: every
// embedded image becomes exactly one file the Markdown points at, and no
// base64 survives into the Markdown or the JSON.

// 1×1 PNG and 1×1 GIF, real bytes.
const PNG_B64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';
const GIF_B64 = 'R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw==';

function deckWithImages() {
  return [
    { type: 'section', kind: 'slide', blocks: [
      { type: 'heading', level: 1, text: 'Intro' },
    ] },
    { type: 'section', kind: 'slide', blocks: [
      { type: 'heading', level: 1, text: 'Pilot results' },
      { type: 'image', title: 'ppt/media/image1.png', mime: 'image/png', description: '', data: PNG_B64, dataLength: PNG_B64.length },
      // Same picture reused on the slide: one file, not two.
      { type: 'image', title: 'ppt/media/image1.png', mime: 'image/png', description: '', data: PNG_B64, dataLength: PNG_B64.length },
    ] },
    { type: 'section', kind: 'slide', blocks: [
      // data: URL form, different bytes, colliding basename after slugging.
      { type: 'image', title: 'ppt/media/image1.gif', mime: 'image/unknown', description: 'Pilot validation results', data: 'data:image/gif;base64,' + GIF_B64 },
      // No payload: stays a plain reference, no file.
      { type: 'image', title: 'https://example.com/logo.png', mime: 'image/png', description: '' },
    ] },
  ];
}

test('imagePayload accepts raw base64 and data: URLs, rejects junk', () => {
  assert.equal(DPB.imagePayload({ type: 'image', mime: 'image/png', data: PNG_B64 }).base64, PNG_B64);
  const p = DPB.imagePayload({ type: 'image', mime: 'image/png', src: 'data:image/gif;base64,' + GIF_B64 });
  assert.equal(p.mime, 'image/gif', 'data: URL mime describes the bytes');
  assert.equal(p.base64, GIF_B64);
  assert.equal(p.bytes, Buffer.from(GIF_B64, 'base64').length);
  assert.equal(DPB.imagePayload({ type: 'image', data: 'not base64!' }), null);
  assert.equal(DPB.imagePayload({ type: 'image', src: 'https://example.com/a.png' }), null);
  assert.equal(DPB.imagePayload({ type: 'image', src: 'data:image/svg+xml,%3Csvg%3E' }), null);
});

test('indexImages: one file per distinct payload, named by slide, deduplicated', () => {
  const idx = DPB.indexImages(deckWithImages());
  assert.deepEqual(idx.images.map((e) => e.path), [
    'images/slide-2-image1.png',
    'images/slide-3-image1.gif',
  ]);
  assert.equal(idx.images[0].occurrences, 2);
  assert.equal(idx.undescribed, 1, 'only the PNG lacks a description');
  // lookup works on flatten() clones too — the workbench renders clones.
  const blocks = deckWithImages();
  const idx2 = DPB.indexImages(blocks);
  const flatClone = DPB.flatten(blocks).find((b) => b.type === 'image');
  assert.equal(idx2.lookup(flatClone).path, 'images/slide-2-image1.png');
});

test('indexImages: colliding names get a numeric suffix', () => {
  const idx = DPB.indexImages([
    { type: 'image', title: 'word/media/image1.png', mime: 'image/png', data: PNG_B64 },
    { type: 'image', title: 'word/media/image1.png', mime: 'image/png', data: GIF_B64 },
    // Untitled, and the same bytes as the first: no third file.
    { type: 'image', mime: 'image/png', data: PNG_B64 },
  ]);
  assert.deepEqual(idx.images.map((e) => e.name), ['image1.png', 'image1-2.png']);
});

test('buildLlmBundle: markdown points at images/, never carries base64', () => {
  const bundle = DPB.buildLlmBundle(deckWithImages(), 'Tender deck.pptx');
  assert.equal(bundle.stem, 'Tender deck');
  assert.deepEqual(bundle.files.map((f) => f.path), [
    'Tender deck.md', 'Tender deck.json', 'metadata.json', 'README.txt',
    'images/slide-2-image1.png', 'images/slide-3-image1.gif',
  ]);
  const md = bundle.markdown;
  assert.ok(md.includes('![Image 1 (slide 2)](images/slide-2-image1.png)'), md);
  assert.ok(md.includes('![Pilot validation results](images/slide-3-image1.gif)'), md);
  assert.ok(!md.includes(PNG_B64) && !md.includes(GIF_B64), 'no base64 in markdown');
  assert.ok(!/Gemini API key/.test(md.split('example.com')[0]), 'bundled images need no API-key nag');
  // Slide structure from toMarkdown survives.
  assert.match(md, /^# Intro/m);
  assert.match(md, /^---$/m);
});

test('buildLlmBundle: JSON replaces payloads with imagePath and keeps the rest', () => {
  const blocks = deckWithImages();
  const bundle = DPB.buildLlmBundle(blocks, 'deck.pptx');
  const text = bundle.files.find((f) => f.path === 'deck.json').text;
  assert.ok(!text.includes(PNG_B64) && !text.includes(GIF_B64), 'no base64 in JSON');
  const json = JSON.parse(text);
  const imgs = json.blocks.flatMap((s) => s.blocks || []).filter((b) => b.type === 'image');
  assert.deepEqual(imgs.map((b) => b.imagePath), [
    'images/slide-2-image1.png', 'images/slide-2-image1.png', 'images/slide-3-image1.gif', undefined,
  ]);
  assert.equal(imgs[0].title, 'ppt/media/image1.png');
  assert.equal(json.images.length, 2);
  // Parser output is never mutated.
  assert.equal(blocks[1].blocks[1].data, PNG_B64);
});

test('buildLlmBundle: image bytes decode to the original file', () => {
  const bundle = DPB.buildLlmBundle(deckWithImages(), 'deck.pptx');
  const png = bundle.files.find((f) => f.path.endsWith('.png'));
  const bytes = Buffer.from(png.base64, 'base64');
  assert.deepEqual([...bytes.subarray(0, 4)], [0x89, 0x50, 0x4e, 0x47]);
});

test('buildLlmBundle: README names the markdown file and the upload instruction', () => {
  const bundle = DPB.buildLlmBundle(deckWithImages(), 'deck.pptx');
  assert.match(bundle.readme, /Upload deck\.md \(and any files in images\/\) together into ChatGPT, Claude, or Gemini/);
  assert.ok(bundle.readme.trim().split('\n').length <= 5);
});

test('buildLlmBundle: a document without images still bundles md + json', () => {
  const blocks = loadFixture('comments_docx.json');
  const bundle = DPB.buildLlmBundle(blocks, 'comments.docx');
  assert.deepEqual(bundle.files.map((f) => f.path), ['comments.md', 'comments.json', 'metadata.json', 'README.txt']);
  // With no images and no properties the bundle markdown is exactly the plain markdown.
  assert.equal(bundle.markdown, DPB.toMarkdown(blocks));
});

// ── Document metadata ────────────────────────────────────────────────
// What doc_properties.ail returns for data/test_files/comments.docx (trimmed),
// plus an ODF statistic and a value that needs escaping in a table.
const COMMENTS_PROPS = [
  { source: 'docProps/core.xml', path: 'cp:coreProperties/dc:title', name: 'dc:title', value: '' },
  { source: 'docProps/core.xml', path: 'cp:coreProperties/dc:creator', name: 'dc:creator', value: 'Jesse Rosenthal' },
  { source: 'docProps/core.xml', path: 'cp:coreProperties/cp:lastModifiedBy', name: 'cp:lastModifiedBy', value: 'Jesse Rosenthal' },
  { source: 'docProps/core.xml', path: 'cp:coreProperties/cp:revision', name: 'cp:revision', value: '10' },
  { source: 'docProps/core.xml', path: 'cp:coreProperties/dcterms:created', name: 'dcterms:created', value: '2016-05-09T20:15:00Z', type: 'dcterms:W3CDTF' },
  { source: 'docProps/app.xml', path: 'Properties/TotalTime', name: 'TotalTime', value: '25' },
  { source: 'docProps/app.xml', path: 'Properties/Company', name: 'Company', value: 'A | B\nC' },
];
const FILE = { name: 'comments.docx', size: 12345, lastModified: Date.UTC(2026, 11, 10, 9, 30) };

test('buildDocMetadata: properties verbatim, with their sources and the file record', () => {
  const meta = DPB.buildDocMetadata('comments.docx', { format: 'docx', properties: COMMENTS_PROPS, file: FILE });
  assert.equal(meta.filename, 'comments.docx');
  assert.equal(meta.format, 'docx');
  assert.deepEqual(meta.sources, ['docProps/core.xml', 'docProps/app.xml']);
  assert.equal(meta.properties.length, COMMENTS_PROPS.length);
  assert.deepEqual(meta.properties[4], COMMENTS_PROPS[4]);   // type kept
  assert.deepEqual(meta.properties[0], COMMENTS_PROPS[0]);   // empty value kept, no type key
  assert.equal('type' in meta.properties[0], false);
  assert.equal(meta.file.lastModified, '2026-12-10T09:30:00.000Z');
  assert.equal(meta.file.bytes, 12345);
  assert.match(meta.file.lastModifiedSource, /not a document property/);
});

test('metadataMarkdown: a table of the non-empty properties, empties named, cells escaped', () => {
  const meta = DPB.buildDocMetadata('comments.docx', { properties: COMMENTS_PROPS });
  const md = DPB.metadataMarkdown(meta);
  assert.match(md, /^## Document metadata\n/);
  assert.ok(md.includes('| TotalTime | 25 | docProps/app.xml |'));
  assert.ok(md.includes('| cp:revision | 10 | docProps/core.xml |'));
  assert.ok(md.includes('| dcterms:created | 2016-05-09T20:15:00Z | docProps/core.xml |'));
  assert.ok(md.includes('| Company | A \\| B<br>C | docProps/app.xml |'));
  assert.ok(md.endsWith('Empty in the file: dc:title.'));
  assert.equal(md.includes('| dc:title |'), false);
  // Attribute-borne ODF properties read as element/@attribute.
  const odf = DPB.metadataMarkdown(DPB.buildDocMetadata('a.odt', { properties: [
    { source: 'meta.xml', path: 'office:document-meta/office:meta/meta:document-statistic/@meta:word-count', name: 'meta:word-count', value: '1185' },
  ] }));
  assert.ok(odf.includes('| meta:document-statistic/@meta:word-count | 1185 | meta.xml |'));
  // No properties, no section.
  assert.equal(DPB.metadataMarkdown(DPB.buildDocMetadata('a.csv', {})), '');
  assert.equal(DPB.withMetadataMarkdown('# Doc', DPB.buildDocMetadata('a.csv', {})), '# Doc');
});

test('buildLlmBundle: metadata.json and the Markdown section carry the document properties', () => {
  const blocks = loadFixture('comments_docx.json');
  const bundle = DPB.buildLlmBundle(blocks, 'comments.docx', { format: 'docx', properties: COMMENTS_PROPS, file: FILE });
  const metaFile = bundle.files.find((f) => f.path === 'metadata.json');
  const meta = JSON.parse(metaFile.text);
  assert.deepEqual(meta.properties.find((p) => p.name === 'TotalTime'),
    { source: 'docProps/app.xml', path: 'Properties/TotalTime', name: 'TotalTime', value: '25' });
  // The document's Markdown first, then its metadata section.
  assert.ok(bundle.markdown.startsWith(DPB.toMarkdown(blocks)));
  assert.ok(bundle.markdown.includes('\n\n## Document metadata\n'));
  assert.ok(bundle.markdown.includes("metadata.json has each one's element path."));
  assert.match(bundle.readme, /TotalTime in docProps\/app\.xml \(total editing time in minutes\)/);
  // Outside the bundle the section does not point at a file that is not there.
  assert.equal(DPB.metadataMarkdown(meta).includes('metadata.json'), false);
});

test('toMarkdown without opts is unchanged for images (existing callers)', () => {
  const md = DPB.toMarkdown([{ type: 'image', title: 'word/media/image1.png', mime: 'image/png', data: PNG_B64 }]);
  assert.match(md, /^!\[Embedded image: word\/media\/image1\.png \(image\/png\)/);
});
