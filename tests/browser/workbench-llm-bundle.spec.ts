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
//   docs/assets/pandoc_inline_images.docx — two JPEGs with no description,
//     the case a no-API-key evaluator actually hits.

const DECK = resolve(__dirname, "../../docs/assets/sample_consulting_tender.pptx");
const DOCX = resolve(__dirname, "../../docs/assets/pandoc_inline_images.docx");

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
    "sample_consulting_tender.json",
    "sample_consulting_tender.md",
  ]);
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
  expect(download.suggestedFilename()).toBe("pandoc_inline_images-llm-bundle.zip");
  const zipPath = test.info().outputPath("bundle.zip");
  await download.saveAs(zipPath);
  const zip = readZip(zipPath);
  const images = zip.names.filter((n) => n.startsWith("images/")).sort();
  expect(images).toEqual(["images/image1.jpg", "images/image2.jpg"]);
  const md = zip.text["pandoc_inline_images.md"];
  for (const img of images) expect(md).toContain(`](${img})`);
  expect(md).not.toContain("Gemini API key");

  // The secondary link takes you to the key field.
  await page.locator("#wb-llm-callout-key").click();
  await expect(page.locator("#wb-aikey-input")).toBeFocused();

  expect(errors).toEqual([]);
});
