# Batch-mode memory & scaling — package-side analysis

Response to the maintainer request of 21 Dec 2026 (v0.73.0, AILANG v1.0.0,
Apple M2 measurements): ~0.8 GB peak RSS per `ailang run --batch` docparse
process, ~280 MB with an empty arg list, and 8 workers slower than 4 on a
laptop. This document answers what the *package* can answer from code
inspection, and hands the runtime-side questions (a) and (c) to whoever has
shell access, with a concrete method.

Scope note: this analysis was produced in a sandbox with no shell, no
execution, and no package resolution (see "Environment blockers" at the end),
so it is code reading plus a profiling plan, not measurements.

## (b) Are outputs released per file? YES — verified in code

The batch path is `docparse/main.ail`:

- `parseLoop` (called from `parseFiles` ← `main`) processes one file at a
  time: `parseOne → runParse → writeOutputs`. Each file's `ParseOutcome` /
  result record is a local binding inside `runParse`; nothing is consed onto a
  list, and the only thing propagated between files is the failure count
  (`parseLoop(rest, …) + (if ok then 0 else 1)`).
- `writeOutputs` writes each file's `.json` / `.md` / converted output to disk
  as soon as that file finishes ("each file's outputs written as soon as it
  finishes" is the documented batch contract, and eparse's per-directory
  batches depend on it).
- There is no module-level or shared-memory cache anywhere in the parse path:
  `docparse/services/orchestrator.ail` is deliberately data-returning and pure
  (its design notes: "Data-returning, never effectful-printing"), and AILANG
  has no mutable module state that could retain parsed documents between
  iterations.

One nit worth knowing (not a fix, just a fact): `parseLoop` is **not
tail-recursive** — the `+ (if ok …)` happens after the recursive call, so one
stack frame per input file is live for the whole batch. A frame holds ~11
arguments, so 360 files ≈ tens of KB. Irrelevant at any realistic batch size,
but if the runtime ever reports stack pressure on million-file batches, this
is the line to make accumulator-style.

Conclusion for (b): the package does not hold 0.8 GB. Per-file outputs are
released; the batch loop's live set between files is the file-path list plus
one frame.

## (a) What plausibly holds the ~0.8 GB — runtime-side, with the numbers

The package-side live set cannot account for the measured numbers, so the
~0.8 GB is `ailang run --batch` machinery. The data points bracket it:

- ~280 MB with an empty arg list — the baseline: compiled program, evaluator,
  runtime init. Already large before any document is parsed.
- ~812 MB at 360 small DOCX (19 KB each) and ~822 MB at 200 synthetic
  30-page contracts — i.e. the *same* peak regardless of corpus size or file
  size. That flatness is the signature of a fixed per-run allocation
  (program image + one-shot buffers), not of retained per-file data, and is
  consistent with (b).

Candidates to check, in order of likelihood:

1. **Go GC high-water, not live data.** Default `GOGC=100` means the heap
   grows to ~2× live size before collecting, and Go returns memory to the OS
   slowly (RSS is a high-water mark). A ~400 MB live peak → ~800 MB RSS.
   Test: run with `GOMEMLIMIT=512MiB` and/or `GOGC=50` — if peak RSS drops
   proportionally with no wall-clock cliff, this is the whole story and the
   fix is a documented `GOMEMLIMIT` recommendation (or runtime default) for
   batch workers, not a package change.
2. **Per-run buffers held until exit** (stdout buffering of the block dump,
   the parse-JSON string built by `output_formatter.formatResult` before
   `writeFile`). In AILANG the string is built whole before writing — for a
   30-page contract the JSON is megabytes, not hundreds; only a runtime-side
   accumulation (e.g. batch harness collecting per-file stdout) could make
   this large. Test: `GODEBUG=gctrace=1` and watch whether heap-in-use drops
   back between files (package-side claim above predicts it does) while RSS
   stays flat (Go not returning memory).
3. **The compiled program image itself.** 280 MB baseline with zero work says
   the docparse program (1041-line main + ~100 service modules + 5 deps)
   costs ~1/3 of the peak by itself. If the batch harness compiles once per
   `ailang run` invocation, that is per-worker, per-process overhead — the
   same reason worker density caps at ~26 GB/32 cores.

Method for a shell-equipped follow-up (one command each, on the same 200-file
synthetic corpus):

```bash
# 1. Is it the Go GC ceiling?
GOMEMLIMIT=512MiB GOGC=50 /usr/bin/time -l ailang run --batch --entry main \
  docparse/main.ail FILES... 2>&1 | tail -3

# 2. Does live heap drop between files (package releases) while RSS stays up?
GODEBUG=gctrace=1 ailang run --batch ... 2> gctrace.log   # look at heap-in-use per GC

# 3. Where exactly: Go CPU/heap profile if the runtime exposes pprof; else
#    bisect by running main with a stub entry that reads+discards files.
```

## (c) Linux x86 multi-core scaling run — method to quote numbers

The 8-worker regression on M2 (20.8 docs/s vs 33.9 at 4) is consistent with
E-core scheduling plus memory pressure at ~0.8 GB/worker (8 × 0.8 GB > the
useful share of 24 GB). On a server, per the pitch numbers:

- Machine: Linux x86_64, all-P-core (e.g. 32 vCPU), ≥ 64 GB RAM; pin workers
  with `taskset`/`GOMAXPROCS` so the docparse process and the batch driver
  don't fight.
- Sweep workers = 1, 2, 4, 8, 16, 32 on the 50×30-page contract per worker
  corpus; record wall, CPU, peak RSS per worker.
- Quote: docs/s per node, and core-hours per million docs =
  `cpu_seconds_total / (workers × 3600) × 1e6 / docs_total`.
- Report whether 8→16→32 stays linear once RSS/worker is known; if the
  `GOMEMLIMIT` test in (a) moves the knee, re-run the sweep at that limit —
  the density headline is "docs/s per GB", which is what prospects' engineers
  will compute from your numbers.

## Environment blockers (why this wasn't measured here)

- The sandbox binary is AILANG v1.0.1 while `ailang.lock` was generated by
  v1.3.0 (toolchain-skew warning on every check), and registry fetching is
  operator-blocked (`sunholo/a2ui@0.2.0` pinned but not cached), so
  `ailang check`, `ailang test`, `ailang run`, and any probe program fail at
  package resolution before doing anything. A shell-equipped environment with
  the v1.3.0 toolchain (or a pre-warmed package cache) is needed for (c).
- No shell in this lane: `/usr/bin/time`, `gctrace` capture and `taskset`
  sweeps are all out of reach here by construction.

## Package changes in this commit

- Documentation only: this file. No source changes, no export changes, no
  effect-ceiling changes — nothing in the findings justified touching
  `docparse/main.ail` (the batch loop is already release-per-file), and the
  remaining actions are runtime-side work in the ailang repo.
