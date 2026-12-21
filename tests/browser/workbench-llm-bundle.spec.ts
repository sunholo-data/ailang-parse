import { test, expect, type Page } from "@playwright/test";
import { resolve } from "node:path";
import { execFileSync } from "node:child_process";

// The workbench "LLM bundle": parse a deck with an embedded picture in the
// browser, download the .zip, and read it BACK. Asserting the button exists
// would pass with an empty or base64-stuffed zip; what a no-API-key evaluator
// needs is a Markdown file whose image reference resolves to a real image
// file inside the same zip, and JSON small enough to paste into a model.
//
// Fixtures:
//   docs/assets/sample_consulting_tender.pptx — the workbench's own sample:
//     one PNG on slide 2 that carries authored alt text.
//   docs/assets/sample_inline_images.docx — two synthetic JPEGs with no
//     description, the case a no-API-key evaluator actually hits.
//   docs/assets/comments.docx — Office authorship and editing history:
//     TotalTime 25 (minutes), cp:revision 10, creator / last modified by.
//   docs/assets/sample_odt.odt — the ODF equivalents: meta:editing-duration
//     PT27S, one editing cycle, nanosecond creation timestamp.

const DECK = resolve(__dirname, "../../docs/assets/sample_consulting_tender.pptx");
const DOCX = resolve(__dirname, "../../docs/assets/sample_inline_images.docx");
const AUTHORED = resolve(__dirname, "../../docs/assets/comments.docx");
const ODT = resolve(__dirname, "../../docs/assets/sample_odt.odt");

type DocProperty = { source: string; path: string; name: string; value: string; type?: string };
type DocMetadata = {
  filename: string;
  format: string;
  sources: string[];
  properties: DocProperty[];
  file?: { name: string; bytes: number; lastModified: string; lastModifiedSource: string };
};

async function downloadBundle(page: Page, name: string) {
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.locator('.wb-action[data-action="llm-bundle"]').click(),
  ]);
  expect(download.suggestedFilename()).toBe(name);
  const zipPath = test.info().outputPath(name);
  await download.saveAs(zipPath);
  return readZip(zipPath);
}

async function bootWorkbench(page: Page, fixture: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  await page.goto("/workbench.html");
  try {
    await page.waitForFunction(
      () => (window as unknown as { DocParseEngine?: { isReady: () => boolean } }).DocParseEngine?.isReady() === true,
      null,
      { timeout: 60_000 },
    );
  } catch (e) {
    throw new Error(`${(e as Error).message}\n${errors.join("\n")}`);
  }
  await page.locator("#wb-file-input").setInputFiles(fixture);
  await expect(page.locator("#wb-panel-blocks .wb-block").first()).toBeVisible({ timeout: 60_000 });
  return errors;
}

// Unzip with the Python stdlib (present on every CI runner) and return the
// entry list plus the text members.
function readZip(path: string): { names: string[]; text: Record<string, string>; pngMagic: Record<string, boolean> } {
  const script = [
    "import json, sys, zipfile",
    "z = zipfile.ZipFile(sys.argv[1])",
    "names = [n for n in z.namelist() if not n.endswith('/')]  # JSZip also writes folder entries",
    "text = {n: z.read(n).decode('utf-8') for n in names if n.endswith(('.md', '.json', '.txt'))}",
    "magic = {n: z.read(n)[:8] == b'\\x89PNG\\r\\n\\x1a\\n' for n in names if n.startswith('images/')}",
    "print(json.dumps({'names': names, 'text': text, 'pngMagic': magic}))",
  ].join("\n");
  return JSON.parse(execFileSync("python3", ["-I", "-c", script, path], { encoding: "utf8" }));
}

test("workbench LLM bundle: markdown + extracted images + slim JSON", async ({ page }) => {
  const errors = await bootWorkbench(page, DECK);

  // Inspector action advertises what is inside.
  const action = page.locator('.wb-action[data-action="llm-bundle"]');
  await expect(page.locator("#wb-llm-badge")).toHaveText("MD + 1 image");

  // Per-image quick actions sit on the image block.
  const imgBlock = page.locator("#wb-panel-blocks .wb-block", { has: page.locator("img") }).first();
  await expect(imgBlock.locator('[data-img-action="download"]')).toBeVisible();
  await expect(imgBlock.locator('[data-img-action="copy"]')).toBeVisible();

  const [single] = await Promise.all([
    page.waitForEvent("download"),
    imgBlock.locator('[data-img-action="download"]').click(),
  ]);
  expect(single.suggestedFilename()).toBe("slide-2-image1.png");

  const [download] = await Promise.all([page.waitForEvent("download"), action.click()]);
  expect(download.suggestedFilename()).toBe("sample_consulting_tender-llm-bundle.zip");
  const zipPath = test.info().outputPath("bundle.zip");
  await download.saveAs(zipPath);
  const zip = readZip(zipPath);

  expect(zip.names.sort()).toEqual([
    "README.txt",
    "images/slide-2-image1.png",
    "metadata.json",
    "sample_consulting_tender.json",
    "sample_consulting_tender.md",
  ]);
  const deckMeta = JSON.parse(zip.text["metadata.json"]) as DocMetadata;
  expect(deckMeta.properties).toContainEqual({
    source: "docProps/core.xml", path: "cp:coreProperties/dc:creator", name: "dc:creator", value: "Nordic Strategy Advisory",
  });
  expect(zip.pngMagic["images/slide-2-image1.png"]).toBe(true);

  const md = zip.text["sample_consulting_tender.md"];
  // Every image reference in the markdown resolves to a file in the zip.
  const refs = [...md.matchAll(/!\[[^\]]*\]\(([^)]+)\)/g)].map((m) => m[1]);
  expect(refs.length).toBeGreaterThan(0);
  for (const r of refs) expect(zip.names).toContain(r);
  expect(md).not.toMatch(/[A-Za-z0-9+/]{200,}/); // no base64 runs

  const jsonText = zip.text["sample_consulting_tender.json"];
  expect(jsonText).not.toMatch(/[A-Za-z0-9+/]{200,}/);
  const json = JSON.parse(jsonText);
  expect(json.images).toEqual([
    expect.objectContaining({ path: "images/slide-2-image1.png", mime: "image/png" }),
  ]);
  expect(jsonText).toContain('"imagePath": "images/slide-2-image1.png"');

  expect(zip.text["README.txt"]).toContain(
    "Upload sample_consulting_tender.md (and any files in images/) together into ChatGPT, Claude, or Gemini",
  );

  // Markdown tab: callout with the bundle button; JSON tab: no base64 bloat.
  await page.locator('.wb-tab[data-tab="markdown"]').click();
  await expect(page.locator("#wb-llm-callout")).toBeVisible();
  await expect(page.locator("#wb-llm-callout")).toContainText("Includes 1 embedded image");
  // Authored alt text counts as a description: no nudge towards an AI key.
  await expect(page.locator("#wb-llm-callout-key")).toBeHidden();
  await page.locator('.wb-tab[data-tab="json"]').click();
  await expect(page.locator("#wb-llm-callout")).toBeVisible();
  const shown = await page.locator("#wb-panel-json").textContent();
  expect(shown).toContain('"imagePath": "images/slide-2-image1.png"');
  expect(shown).not.toMatch(/[A-Za-z0-9+/]{200,}/);
  await page.locator('.wb-tab[data-tab="blocks"]').click();
  await expect(page.locator("#wb-llm-callout")).toBeHidden();

  expect(errors).toEqual([]);
});

test("workbench LLM bundle: undescribed images get the no-key path", async ({ page }) => {
  const errors = await bootWorkbench(page, DOCX);
  await expect(page.locator("#wb-llm-badge")).toHaveText("MD + 2 images");

  // The hint on each undescribed image offers both routes.
  const imgBlocks = page.locator("#wb-panel-blocks .wb-block", { has: page.locator("img") });
  await expect(imgBlocks).toHaveCount(2);
  await expect(imgBlocks.first()).toContainText("drop it into your LLM with the LLM bundle (.zip)");
  await expect(imgBlocks.first()).toContainText("Gemini API key in the Inspector");

  await page.locator('.wb-tab[data-tab="markdown"]').click();
  await expect(page.locator("#wb-llm-callout")).toContainText("Includes 2 embedded images");
  await expect(page.locator("#wb-llm-callout-key")).toBeVisible();

  // The callout's own button produces the same bundle.
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.locator("#wb-llm-callout [data-llm-bundle]").click(),
  ]);
  expect(download.suggestedFilename()).toBe("sample_inline_images-llm-bundle.zip");
  const zipPath = test.info().outputPath("bundle.zip");
  await download.saveAs(zipPath);
  const zip = readZip(zipPath);
  const images = zip.names.filter((n) => n.startsWith("images/")).sort();
  expect(images).toEqual(["images/image1.jpg", "images/image2.jpg"]);
  const md = zip.text["sample_inline_images.md"];
  for (const img of images) expect(md).toContain(`](${img})`);
  expect(md).not.toContain("Gemini API key");

  // The secondary link takes you to the key field.
  await page.locator("#wb-llm-callout-key").click();
  await expect(page.locator("#wb-aikey-input")).toBeFocused();

  expect(errors).toEqual([]);
});

// The use case behind metadata.json: who wrote a document and how long it was
// edited, read from what Office / LibreOffice recorded, untranslated.
test("workbench LLM bundle: metadata.json keeps authorship and editing time verbatim (OOXML)", async ({ page }) => {
  const errors = await bootWorkbench(page, AUTHORED);
  const zip = await downloadBundle(page, "comments-llm-bundle.zip");
  expect(zip.names).toContain("metadata.json");

  const meta = JSON.parse(zip.text["metadata.json"]) as DocMetadata;
  expect(meta.filename).toBe("comments.docx");
  expect(meta.format).toBe("docx");
  expect(meta.sources).toEqual(["docProps/core.xml", "docProps/app.xml"]);
  const prop = (name: string) => meta.properties.find((p) => p.name === name);
  expect(prop("TotalTime")).toEqual({ source: "docProps/app.xml", path: "Properties/TotalTime", name: "TotalTime", value: "25" });
  expect(prop("cp:revision")).toEqual({ source: "docProps/core.xml", path: "cp:coreProperties/cp:revision", name: "cp:revision", value: "10" });
  expect(prop("dc:creator")?.value).toBe("Jesse Rosenthal");
  expect(prop("cp:lastModifiedBy")?.value).toBe("Jesse Rosenthal");
  expect(prop("dcterms:created")).toEqual({
    source: "docProps/core.xml", path: "cp:coreProperties/dcterms:created", name: "dcterms:created",
    value: "2016-05-09T20:15:00Z", type: "dcterms:W3CDTF",
  });
  expect(prop("dc:title")?.value).toBe(""); // empty properties are kept
  // Every property of both parts, in file order: core.xml has 9, app.xml 18.
  expect(meta.properties.length).toBe(27);
  expect(meta.file?.name).toBe("comments.docx");
  expect(meta.file?.lastModified).toMatch(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/);

  const md = zip.text["comments.md"];
  expect(md).toContain("\n## Document metadata\n");
  expect(md).toContain("| TotalTime | 25 | docProps/app.xml |");
  expect(md).toContain("| cp:lastModifiedBy | Jesse Rosenthal | docProps/core.xml |");
  expect(md).toContain("Empty in the file: dc:title, dc:subject, cp:keywords, dc:description, TitlesOfParts.");
  expect(zip.text["README.txt"]).toContain("TotalTime in docProps/app.xml (total editing time in minutes)");

  // The Markdown tab shows the same section the bundle carries.
  await page.locator('.wb-tab[data-tab="markdown"]').click();
  await expect(page.locator("#wb-panel-markdown")).toContainText("| cp:revision | 10 | docProps/core.xml |");

  expect(errors).toEqual([]);
});

test("workbench LLM bundle: metadata.json keeps ODF editing duration and timestamps verbatim", async ({ page }) => {
  const errors = await bootWorkbench(page, ODT);
  const zip = await downloadBundle(page, "sample_odt-llm-bundle.zip");
  const meta = JSON.parse(zip.text["metadata.json"]) as DocMetadata;
  expect(meta.sources).toEqual(["meta.xml"]);
  const prop = (name: string) => meta.properties.find((p) => p.name === name);
  expect(prop("meta:editing-duration")).toEqual({
    source: "meta.xml", path: "office:document-meta/office:meta/meta:editing-duration", name: "meta:editing-duration", value: "PT27S",
  });
  expect(prop("meta:editing-cycles")?.value).toBe("1");
  // The timestamp exactly as written, nanoseconds and no zone included.
  expect(prop("meta:creation-date")?.value).toBe("2016-07-01T15:03:39.133671653");
  expect(prop("meta:table-count")?.path).toBe("office:document-meta/office:meta/meta:document-statistic/@meta:table-count");

  const md = zip.text["sample_odt.md"];
  expect(md).toContain("| meta:editing-duration | PT27S | meta.xml |");
  expect(md).toContain("| meta:document-statistic/@meta:table-count | 1 | meta.xml |");

  expect(errors).toEqual([]);
});
