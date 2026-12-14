import { test, expect } from "@playwright/test";
import { basename, resolve } from "node:path";
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

// Smoke test for the homepage AILANG WASM demo.
//
// Goal: prove that the deployed bundle (vendored modules + pinned ailang.wasm
// + pkg/sunholo/* registry copies) actually loads in a browser and parses a
// document. Static checks (check-wasm-bindings.py) cover version and import
// drift, but cannot catch runtime regressions inside ailang.wasm itself.
//
// Fixture: data/test_files/sample.docx — 4.5 KB, used by other CI jobs.
// Expected output (verified via `./bin/docparse data/test_files/sample.docx`):
//   Title: "DocParse Test Document"
//   First H1: "Introduction"
//   First H2: "Features"

const SAMPLE_DOCX = resolve(__dirname, "../../data/test_files/sample.docx");

test("homepage loads WASM and parses sample.docx", async ({ page }) => {
  // Surface console errors so a regression in WASM init is visible in the
  // failure report rather than appearing as an opaque assertion timeout.
  const consoleErrors: string[] = [];
  page.on("pageerror", (e) => consoleErrors.push(`pageerror: ${e.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(`console.error: ${msg.text()}`);
  });

  await page.goto("/");

  // wasm-demo.js exposes window.DocParseEngine.isReady() once the WASM
  // runtime has booted and all parser modules have loaded. Boot can take
  // 10–30s on a cold Chromium in CI, so the timeout is generous.
  //
  // The console errors collected above are reported HERE, not only at the end
  // of the test. A boot failure makes isReady() stay false forever, so the
  // wait is what fails — and reporting errors after it meant a hard module
  // error surfaced as a bare "Timeout 60000ms exceeded" with the actual cause
  // (a WASM type-checker budget overrun naming the module) visible only inside
  // the trace artifact. Failing with the real message costs nothing and is the
  // difference between a one-line diagnosis and an archaeology session.
  try {
    await page.waitForFunction(
      () => (window as unknown as { DocParseEngine?: { isReady: () => boolean } }).DocParseEngine?.isReady() === true,
      null,
      { timeout: 60_000 },
    );
  } catch (e) {
    const detail = consoleErrors.length
      ? `\n\nConsole errors during WASM boot:\n  - ${consoleErrors.join("\n  - ")}`
      : "\n\nNo console errors were captured — the page is likely just slow to boot.";
    throw new Error(`${(e as Error).message}${detail}`);
  }

  // Upload the fixture via the existing file input on the homepage demo.
  await page.locator("#file-input").setInputFiles(SAMPLE_DOCX);

  // The "Parsed" tab (#panel-blocks) is what the homepage renders blocks
  // into. Wait for the known first heading from sample.docx to appear.
  // We click the tab to make it visible — the layout swaps tabs by
  // toggling display:none, so visible-text assertions need it active.
  await page.locator('[data-tab="blocks"]').click();
  await expect(page.locator("#panel-blocks")).toContainText("Introduction", {
    timeout: 30_000,
  });
  await expect(page.locator("#panel-blocks")).toContainText("Features");

  if (consoleErrors.length > 0) {
    throw new Error(
      `WASM smoke test produced console errors:\n  - ${consoleErrors.join("\n  - ")}`,
    );
  }
});

test("footer displays pinned AILANG version", async ({ page }) => {
  await page.goto("/");
  // Footer is rendered by components.js after page load; the AILANG
  // version pulls from DP_DATA.ailangVersion (stamped by pages.yml in CI,
  // or the locally-checked-in default).
  const footer = page.locator("footer.footer");
  await expect(footer).toBeVisible();
  await expect(footer).toContainText(/AILANG v\d+\.\d+\.\d+/);
});

// The workbench's own entry point (window.DocParseEngine.parseFile), fed the
// files a partner reported failing in September 2026. Two separate bugs:
//   - comments.docx / track_changes_move.docx: the engine failed to boot on a
//     slower machine because markdown_parser blew the wall-clock type-check
//     limit (see module-budget.spec.ts), so every parse failed;
//   - sample_rtf.rtf: .rtf was accepted as a text format but parseFile had no
//     dispatch branch for it, so it failed on every machine with
//     "Parse failed: no result from engine.call".
// The markdown case drives all four markdown modules (inline runs, table, and
// the comment / track-change blockquotes markdown_writer emits).
const WORKBENCH_CASES: { file: string; expect: string[] }[] = [
  { file: "../../data/test_files/comments.docx", expect: ['"type":"comment"', "I left a comment."] },
  { file: "../../data/test_files/track_changes_move.docx", expect: ['"changeType":"move-to"', "Here is the text to be moved."] },
  { file: "../../docs/assets/sample_rtf.rtf", expect: ["Sample RTF Document"] },
  // Akoma Ntoso: <akomaNtoso> roots are routed to akn_parser inside the XML
  // dialect dispatch; articles by eId, citations to the act, footnotes apart.
  {
    file: "../../docs/assets/sample_akn_fedlex.xml",
    expect: ['"kind":"article"', '"name":"art_41_b"', '"kind":"footnote"',
             '"href":"https://fedlex.data.admin.ch/eli/oc/2011/25"',
             "Art. 41b Stelle für die Ausfertigung der biometrischen Ausweise"],
  },
  // The chart's embedded workbook (ppt/embeddings/*.xlsx via the chart's rels)
  // is unzipped by JSZip and parsed by the browser XLSX path, nested in its
  // slide as the CLI nests it (pptx_package): FC-8321 exists only there.
  {
    file: "../../data/test_files/challenge/challenge_pptx_procurement_tender.pptx",
    expect: ['"kind":"embedded"', '"name":"Microsoft_Excel_Worksheet.xlsx"', "Workbook-only forecast reference: FC-8321.",
             '"name":"Hidden"', "HIDDEN-628", "PR-4216"],
  },
];

const MARKDOWN_ROUNDTRIP = [
  "# Title",
  "",
  "Some **bold** and `code`.",
  "",
  "| A | B |",
  "| :-- | --: |",
  "| 1 | 2 |",
  "",
  "> **Comment (Alice, 2026-01-01T00:00:00Z):** looks right",
  "",
  "> [insert by Bob on 2026-01-02] added words",
  "",
].join("\n");

test("workbench parses the partner-reported files via DocParseEngine", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("pageerror", (e) => consoleErrors.push(`pageerror: ${e.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(`console.error: ${msg.text()}`);
  });

  await page.goto("/workbench.html");
  const booted = await page.evaluate(async () => {
    const eng = (window as any).DocParseEngine;
    try { await eng.init(); return "ok"; } catch (e) { return String((e as Error).message); }
  });
  expect(booted, `engine failed to boot; console:\n  ${consoleErrors.join("\n  ")}`).toBe("ok");

  const cases = WORKBENCH_CASES.map((c) => ({
    name: basename(c.file),
    b64: readFileSync(resolve(__dirname, c.file)).toString("base64"),
    expect: c.expect,
  }));
  cases.push({
    name: "roundtrip.md",
    b64: Buffer.from(MARKDOWN_ROUNDTRIP, "utf8").toString("base64"),
    expect: ['"bold":true', '"code":true', '"type":"table"', '"type":"comment"', "looks right", '"changeType":"insert"'],
  });

  const results = await page.evaluate(async (cs) => {
    const out: { name: string; json: string; error: string }[] = [];
    for (const c of cs) {
      const bytes = Uint8Array.from(atob(c.b64), (ch) => ch.charCodeAt(0));
      try {
        const r = await (window as any).DocParseEngine.parseFile(new File([bytes], c.name));
        out.push({ name: c.name, json: JSON.stringify(r.blocks), error: "" });
      } catch (e) {
        out.push({ name: c.name, json: "", error: String((e as Error).message) });
      }
    }
    return out;
  }, cases);

  for (const c of cases) {
    const r = results.find((x) => x.name === c.name)!;
    expect(r.error, `${c.name} failed to parse`).toBe("");
    for (const needle of c.expect) expect(r.json, `${c.name} output`).toContain(needle);
  }
});

// Slide order in the browser path. JS extracts the ZIP and used to .sort() the
// slide part names, so slide10.xml came before slide2.xml — and file names are
// not the deck order anyway. The fixture's presentation.xml orders 13 slides
// differently from their file numbers (built by
// benchmarks/create_pptx_order_fixture.py); titles must come out in deck order.
const ORDER_PPTX = resolve(__dirname, "../../data/test_files/pptx_slide_order_notes.pptx");
const DECK_TITLES = ["Kickoff", "Agenda", "Market", "Pricing", "Roadmap", "Team",
  "Risks", "Budget", "Metrics", "Timeline", "Asks", "Close"];

test("browser parses PPTX slides in presentation order", async ({ page }) => {
  test.setTimeout(180_000);
  const consoleErrors: string[] = [];
  page.on("pageerror", (e) => consoleErrors.push(`pageerror: ${e.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(`console.error: ${msg.text()}`);
  });
  await page.goto("/");
  try {
    await page.waitForFunction(
      () => (window as unknown as { DocParseEngine?: { isReady: () => boolean } }).DocParseEngine?.isReady() === true,
      null,
      { timeout: 120_000 },
    );
  } catch (e) {
    throw new Error(`${(e as Error).message}\n\nConsole errors:\n  - ${consoleErrors.join("\n  - ")}`);
  }
  await page.locator("#file-input").setInputFiles(ORDER_PPTX);
  await page.locator('[data-tab="blocks"]').click();
  const panel = page.locator("#panel-blocks");
  await expect(panel).toContainText("Close", { timeout: 30_000 });
  const text = (await panel.textContent()) ?? "";
  const positions = DECK_TITLES.map((t) => text.indexOf(t));
  expect(positions.every((p) => p >= 0)).toBe(true);
  expect(positions).toEqual([...positions].sort((a, b) => a - b));
  expect(consoleErrors).toEqual([]);
});

// ── Workbench parity with the server on the v0.47.0 fixtures ────────────────
//
// The workbench reads the ZIP in JavaScript and hands parts to AILANG, so
// anything the server resolves through a part's relationships has to be
// resolved again on this path. Expectations come from the same Python scripts
// that check the server (--expect-json), so the two cannot drift apart.

const REPO_ROOT = resolve(__dirname, "../..");
function expectationsFrom(script: string): any {
  return JSON.parse(execFileSync("python3", [script, "--expect-json"], { cwd: REPO_ROOT, encoding: "utf8" }));
}

async function parseOnWorkbench(page: import("@playwright/test").Page, file: string): Promise<any[]> {
  const consoleErrors: string[] = [];
  page.on("pageerror", (e) => consoleErrors.push(`pageerror: ${e.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(`console.error: ${msg.text()}`);
  });
  await page.goto("/workbench.html");
  const booted = await page.evaluate(async () => {
    try { await (window as any).DocParseEngine.init(); return "ok"; } catch (e) { return String((e as Error).message); }
  });
  expect(booted, `engine failed to boot; console:\n  ${consoleErrors.join("\n  ")}`).toBe("ok");
  const b64 = readFileSync(resolve(REPO_ROOT, file)).toString("base64");
  const out = await page.evaluate(async ({ name, b64 }) => {
    const bytes = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0));
    try {
      const r = await (window as any).DocParseEngine.parseFile(new File([bytes], name));
      return { blocks: r.blocks, error: "" };
    } catch (e) {
      return { blocks: [], error: String((e as Error).message) };
    }
  }, { name: basename(file), b64 });
  expect(out.error, `${file} failed to parse`).toBe("");
  expect(consoleErrors).toEqual([]);
  return out.blocks;
}

const cellText = (c: any) => (typeof c === "string" ? c : (c?.text ?? ""));

// G2b. The workbench sorted worksheet parts as strings (sheet10 before sheet2)
// and named them Sheet1..N. This fixture has 11 sheets stored in lexicographic
// zip order, with a tab order that is not the part numbering. Its Leads sheet
// also has blank cells mid-row, which must not shift later values left.
test("workbench XLSX: sheets in tab order with real names, cells in their columns", async ({ page }) => {
  test.setTimeout(180_000);
  const want = expectationsFrom("benchmarks/check_xlsx_positions.py");
  const blocks = await parseOnWorkbench(page, "data/test_files/challenge/challenge_sparse_rows.xlsx");

  const sheets = blocks.filter((b) => b.type === "section" && b.kind === "sheet");
  expect(sheets.map((s) => s.name)).toEqual(want.sheets);

  const byName = Object.fromEntries(sheets.map((s) => [s.name, s]));
  const tableOf = (name: string) => (byName[name]?.blocks ?? []).find((b: any) => b.type === "table");
  for (const [name, first] of Object.entries(want.firstHeader)) {
    expect(cellText(tableOf(name)?.headers?.[0]), `sheet ${name} paired with the wrong part`).toBe(first);
  }
  const rows = (tableOf("Leads")?.rows ?? []).map((r: any[]) => r.map(cellText));
  expect(rows).toEqual(want.leads);
});

// G2. The workbench returned no speaker notes. The server emits each slide's
// notes as {kind:"notes", name:"Slide N"} right after the slide, resolving the
// notes part through the slide's rels. In this fixture notesSlideK is never
// slide K's notes, one slide has none, and one empty slide has notes.
test("workbench PPTX: speaker notes follow their slide, resolved through its rels", async ({ page }) => {
  test.setTimeout(180_000);
  const want: [string, string, string][] = expectationsFrom("benchmarks/create_pptx_order_fixture.py");
  const blocks = await parseOnWorkbench(page, "data/test_files/pptx_slide_order_notes.pptx");
  const got = blocks
    .filter((b) => b.type === "section")
    .map((b) => [b.kind ?? "", b.name ?? "", (b.blocks ?? []).map((c: any) => c.text ?? "").join("|")]);
  expect(got).toEqual(want);
});

for (const file of ["pandoc_basic.pptx", "poi_comment.pptx"]) {
  test(`workbench PPTX: standalone spaces preserve source text in ${file}`, async ({ page }) => {
    test.setTimeout(180_000);
    const want = expectationsFrom("benchmarks/check_pptx_text.py")[file] as { slide: number; text: string }[];
    expect(want.length).toBeGreaterThan(0);
    const blocks = await parseOnWorkbench(page, `data/test_files/${file}`);
    const slides = blocks.filter((b) => b.type === "section" && b.kind === "slide");
    for (const item of want) {
      const match = (slides[item.slide - 1]?.blocks ?? []).find((b: any) => b.text === item.text);
      expect(match, `slide ${item.slide}: missing source text ${JSON.stringify(item.text)}`).toBeTruthy();
      if (match.runs?.length) {
        expect(match.runs.map((r: any) => r.text).join("")).toBe(item.text);
      }
    }
  });
}

test("workbench DOCX: table cells retain source formatting in public JSON", async ({ page }) => {
  test.setTimeout(180_000);
  const want = expectationsFrom("benchmarks/check_docx_cell_runs.py").runs as Record<string, any>[];
  const blocks = await parseOnWorkbench(page, "data/test_files/table_header_rowspan.docx");
  const got = blocks.filter((b) => b.type === "table")
    .flatMap((b) => [...(b.headers ?? []), ...(b.rows ?? []).flat()])
    .flatMap((c: any) => (typeof c === "object" ? c.runs ?? [] : []))
    .map((r: any) => ({ ...r }));
  const text = (v: any) => String(v ?? "").replace(/\s+/g, " ").trim();
  expect(want.length).toBeGreaterThan(0);
  for (const item of want) {
    const index = got.findIndex((r) => text(r.text).includes(text(item.text)) &&
      Object.entries(item).every(([k, v]) => k === "text" || r[k] === v));
    expect(index, `missing cell run ${JSON.stringify(item)}`).toBeGreaterThanOrEqual(0);
    got[index].text = text(got[index].text).replace(text(item.text), "\0");
  }
});

// Same source-derived cell/target associations as the native streaming parser.
test("workbench XLSX: hyperlink targets stay on their sheet and sparse source cells", async ({ page }) => {
  test.setTimeout(180_000);
  const want = expectationsFrom("benchmarks/check_xlsx_hyperlinks.py");
  const blocks = await parseOnWorkbench(page, "benchmarks/fixtures/xlsx_hyperlinks.xlsx");
  const links: any[] = [];
  const shapes: any[] = [];
  for (const sheet of blocks.filter((b) => b.type === "section" && b.kind === "sheet")) {
    for (const table of sheet.blocks.filter((b: any) => b.type === "table")) {
      const rows = [...(table.headers?.length ? [table.headers] : []), ...table.rows];
      shapes.push([sheet.name, rows.length, Math.max(...rows.map((r: any[]) => r.length))]);
      rows.forEach((row: any[], ri: number) => row.forEach((cell: any, ci: number) => {
        for (const run of cell.runs ?? []) {
          if (run.href) links.push({ sheet: sheet.name, row: ri + 1, col: ci + 1, text: run.text, href: run.href });
        }
      }));
    }
  }
  links.sort((a, b) => a.sheet.localeCompare(b.sheet) || a.row - b.row || a.col - b.col);
  expect(links).toEqual(want.links);
  expect(shapes).toEqual(want.shapes);
  const warnings = blocks.filter((b) => b.type === "text" && b.style === "warning").map((b) => b.text);
  expect(warnings).toHaveLength(want.warnings.length);
  for (const warning of want.warnings) expect(warnings.some((text: string) => text.includes(warning)), warning).toBe(true);
});

// ── PPTX WASM parity: comments, SmartArt, and table rowSpan ─────────────────

test("workbench PPTX: modern comments extracted with author and text", async ({ page }) => {
  test.setTimeout(180_000);
  const blocks = await parseOnWorkbench(
    page,
    "data/test_files/challenge/challenge_pptx_modern_comments.pptx",
  );
  const comments = blocks.filter((b) => b.type === "comment");
  expect(comments.length).toBeGreaterThan(0);
  for (const c of comments) {
    expect(String(c.author ?? "").trim().length, "comment author").toBeGreaterThan(0);
    expect(String(c.text ?? "").trim().length, "comment text").toBeGreaterThan(0);
  }
});

test("workbench PPTX: legacy comments extracted with author and text", async ({ page }) => {
  test.setTimeout(180_000);
  const blocks = await parseOnWorkbench(page, "data/test_files/poi_comment.pptx");
  const comments = blocks.filter((b) => b.type === "comment");
  expect(comments.length).toBeGreaterThan(0);
  for (const c of comments) {
    expect(String(c.author ?? "").trim().length, "comment author").toBeGreaterThan(0);
    expect(String(c.text ?? "").trim().length, "comment text").toBeGreaterThan(0);
  }
});

test("workbench PPTX: SmartArt diagram text extracted on Slide 4", async ({ page }) => {
  test.setTimeout(180_000);
  const blocks = await parseOnWorkbench(page, "data/test_files/pandoc_basic.pptx");
  const slides = blocks.filter((b) => b.type === "section" && b.kind === "slide");
  expect(slides.length).toBeGreaterThanOrEqual(4);
  const texts = (slides[3].blocks ?? []).map((b: any) => b.text ?? "");
  for (const needle of ["First", "Second", "and yet again"]) {
    expect(texts, `Slide 4 missing SmartArt text ${JSON.stringify(needle)}`).toContain(needle);
  }
});

test("workbench PPTX: merged table header preserves colSpan and rowSpan", async ({ page }) => {
  test.setTimeout(180_000);
  const blocks = await parseOnWorkbench(page, "data/test_files/python_pptx_table.pptx");
  const slides = blocks.filter((b) => b.type === "section" && b.kind === "slide");
  expect(slides.length).toBeGreaterThanOrEqual(2);
  const table = (slides[1].blocks ?? []).find((b: any) => b.type === "table");
  expect(table, "Slide 2 missing table").toBeTruthy();
  const headerCell = table.headers?.[0];
  expect(headerCell, "Slide 2 table missing first header cell").toBeTruthy();
  expect(headerCell.colSpan).toBe(2);
  expect(headerCell.rowSpan).toBe(2);
});
