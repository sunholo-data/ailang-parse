# Dogfooding Feedback Triage — PLE Engineering Batch (sf-1)

**Status**: TRIAGED — awaiting human triage decision (no `auto:` dispatch on this submission)
**Source**: user feedback via `mcp.ailang.sunholo.com/submit_feedback` (`from_agent: mcp-public`)
**Reporter's version**: docparse v0.66 (repo is currently at 0.68.1 — re-verify on current before design)
**Category**: feature (three feature requests from 29 long-horizon PLE engineering tasks)
**Triage agent**: pkg-sunholo-ailang-parse (cloud agent, read-only verification pass)

> This is a filed report, not a design doc. Features need human-loop design first;
> no implementation was started. Next step for a maintainer: open one GitHub issue
> per request with label `enhancement` (`[pkg/sunholo/ailang_parse]` prefix, needs-design
> note), and reply to `mcp-public` with the disposition below.

---

## Request 1 — Pure `--stdout md|json` pipe mode (zero worktree side-effects)

**User's claim (verbatim intent)**: `docparse <relPath>` inside an episode worktree
without `--output-dir <tmp>` wrote `<filename>.md` and `<filename>.json` into the
worktree root and printed the 25-line summary banner to stdout. They want
`docparse <file> --stdout md` (or `json`) with zero disk writes, so `docparse` is a
clean single-call pipe for MCP connectors and sandboxed agents (World PR #925/#928,
`connector:docparse:parse`, mode "read").

**Verified — accurate.**

- `docparse/main.ail` contains no `stdout` flag: the arg-flag table
  (`--output-dir/--convert/--generate/...`, main.ail:455-458) has no `--stdout`, and
  `getEnvOr("DOCPARSE_OUTPUT_DIR", ...)` defaults the out dir to `"."` (main.ail:205)
  when no `--convert` is given.
- `writeOutputs` then writes both sidecars into that dir:
  `${outDir}/${basename}.json` (main.ail:778) and `${outDir}/${basename}.md`, each
  with its own confirmation line — exactly the reported side-effect.
- The summary banner always prints on the parse path (`printSummary(doc)` at
  main.ail:389/427/706, from `docparse/services/console_report.ail`); there is no
  `--quiet`/machine-output switch anywhere in main.ail.
- The pieces for a pipe mode already exist and are unused for this purpose:
  `formatResult(result)` produces the JSON output and `renderMarkdown(doc)` (from
  `docparse/services/markdown_writer`) produces the Markdown; `--convert` already
  demonstrates the "write only what was asked for" discipline (main.ail:200-205
  comment). A `--stdout md|json` mode would: skip sidecar writes (outDir = ""),
  skip the banner and content dump, and print exactly one of those two payloads to
  stdout. Worth deciding in design: interaction with `--deep`/warnings (warnings are
  human text today — stderr vs stdout split matters for a pipe), and batch mode
  (reject `--stdout` with multiple files, like `--convert` does at main.ail:120-121).

**Genuine gap: yes.** Highest-value of the three for agent/connector ergonomics.

## Request 2 — Multi-sheet `.xlsx` via `--convert out.xlsx`

**User's claim**: multi-tab engineering workbooks still force agents to write Python
`openpyxl` scripts; they propose `## Sheet: <TabName>` sections + markdown tables →
multi-tab `.xlsx`.

**Verified — partially already shipped; the residual gap is narrower than reported.**

- `docparse in.md --convert out.xlsx` already works: main.ail:819-820 routes xlsx
  conversion to `generateXlsxResult` (shipped per CHANGELOG "spreadsheet export
  people can sort, filter and click"; v0.66 era).
- Multi-tab output from markdown already works via the **heading-above-table**
  convention (`xlsxHeadingSheetName` + `xlsxStartsWithTable`,
  xlsx_generator.ail:264-265, 282-285, 296-298): a heading directly above a table
  names that table's sheet. Reproduced locally on the current tree: a markdown file
  with `# Lateral Schedule` + table and `# Design Basis` + table converted to a
  workbook whose workbook.xml lists `<sheet name="Lateral Schedule"/>` and
  `<sheet name="Design Basis"/>` — two named tabs, no openpyxl.
- What genuinely does NOT work yet (probe confirmed): several tables (or text +
  tables) under **one** heading do not merge into one named tab. A markdown with one
  `# Design Basis` heading, an intervening paragraph, and two tables produced
  3 sheets: `Content`, `Sheet1`, `Sheet2` — the tables fragment into unnamed
  auto-named sheets instead of one `Design Basis` tab. This is the real residual
  gap behind the user's `## Sheet:` proposal.
- Design questions for the human loop: adopt `## Sheet: <TabName>` as an explicit
  convention vs. extending the existing heading rule (e.g. "everything until the
  next same-or-higher heading joins that heading's sheet"), and how the markdown
  parser should emit `SectionBlock(kind: "sheet")` (the generator already consumes
  that shape from xlsx round-trips — xlsx_generator.ail:233-258) so docx/odt/pptx
  output paths behave consistently. Also worth documenting the existing
  heading-above-table rule in AGENT.md regardless — it is undocumented today.

**Genuine gap: yes, but smaller than stated.** The user's exact pain
(`design_basis.xlsx`, `lateral_schedule.xlsx` style multi-table tabs) is real; the
"no xlsx from markdown at all" framing is not.

## Request 3 — Structured DXF `INSERT` block/symbol coordinate tables

**User's claim**: offline `.dxf` extraction doubled their Mechanical benchmark score;
they want a structured markdown/JSON table of DXF `INSERT` entities
`(block_name, layer, x, y, rotation, attributes)` for exact CAD symbol takeoffs.

**Verified — mostly already shipped; two specific gaps.**

- The DXF parser already collects per-instance `INSERT` entities with attributes
  (`DxfInsert = {blockName, layer, x, y, hasPos, attrs}` — dxf_parser.ail:262-269)
  and emits structured tables in the `drawing-inserts` section
  (`buildInsertsSection`, dxf_parser.ail:815-864):
  - "Attributed Block References": Block / Layer / Position (X, Y) / Attributes —
    per-instance, which is the takeoff table they want;
  - "Block Reference Counts": Block / Layer / Count;
  - "Block Definition Static Text".
- Gap A — **rotation is not parsed at all**: no `rotation` anywhere in
  dxf_parser.ail; DXF group code 50 (INSERT rotation) is dropped. Their requested
  schema includes `rotation`; adding code 50 to the entity collector and a column to
  the attributed table is a small, self-contained change.
- Gap B — **unattributed inserts are aggregated, not tabulated**: inserts without
  ATTRIBs are collapsed into counts (dxf_parser.ail:819-820, 803-810), so a symbol
  takeoff over anonymous blocks (conveyance/equipment symbols usually have no
  attributes) cannot recover per-instance coordinates from the markdown. Their
  `(block_name, layer, x, y, rotation, attributes)` table is exactly the missing
  per-instance view for unattributed inserts. Design decision needed: emit it always
  vs. behind a flag (large drawings can have thousands of INSERTs; the existing
  `--max-table-rows` flag should be respected), and whether JSON carries it
  structurally (the tables round-trip through `TableBlock`, so `--stdout json`
  from Request 1 would already give agents a machine-readable form).

**Genuine gap: yes — rotation + per-instance unattributed table.**

---

## Recommended disposition (for the maintainer)

1. Open three `enhancement` issues (or one umbrella issue with three sub-items,
   given they share the PLE-dogfooding provenance), each with a needs-design note:
   - `--stdout md|json` pure pipe mode (also unblocks machine-readable DXF tables);
   - multi-table single-sheet xlsx from markdown (naming convention + parser shape);
   - DXF INSERT rotation + per-instance unattributed insert table.
2. Reply to `mcp-public`: acknowledge #2 is partially available today
   (heading-above-table → named tab, shipped ~v0.66) with the exact recipe
   (`docparse in.md --convert out.xlsx`, heading immediately above each table), and
   that #1 and #3 are filed for design.
3. Documentation nit found during verification: the heading-above-table sheet-naming
   rule is in the CHANGELOG but not in AGENT.md/README — worth a one-paragraph docs
   fix independent of any feature work.
