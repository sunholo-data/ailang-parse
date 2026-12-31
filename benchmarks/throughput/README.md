# DOCX worker scaling on Linux x86-64 (#244)

Run from the repo root with Python 3.10+ and AILANG on PATH. The benchmark
uses only the Python standard library and the checkout's AILANG DOCX parser.
The existing `run.sh` measures a separate mixed Office CLI workload.

```bash
export GOMAXPROCS=1 OTEL_SDK_DISABLED=true
python3 -m unittest discover -s benchmarks/throughput
python3 benchmarks/throughput/scaling.py --documents 2 1 2  # smoke test
for trial in 1 2 3 4 5; do
  python3 benchmarks/throughput/scaling.py || exit 1
done > /tmp/scaling.jsonl
```

Positional arguments select worker counts. The default sweep covers 1, 2,
4, 8, 16 and 32. Check memory headroom first. Each worker starts one AILANG
process and reads the same 50 synthetic DOCX files in a temporary directory.
Each file has 30 pages separated by explicit page breaks, with one heading
and five clauses per page. The files contain no tables or images. The worker
calls `parseDocx` and checks for 180 blocks per document. A failed worker or
missing completion marker invalidates the case.

## Measurement

One untimed parse warms the cache before each sweep. Each case measures
wall time from first worker launch to last exit, including process startup
and completion logging. Corpus creation and log validation are outside the
timer. Linux `wait4` supplies each worker's peak resident memory and its
user plus system CPU time. The JSON lines preserve individual peaks in launch
order. Peaks may occur at different times.

- Server throughput divides all completed documents by elapsed wall seconds.
- CPU core-hours per million equal summed worker CPU seconds times
  1,000,000 divided by 3,600 and by completed documents. Provisioned idle
  cores and the Python driver are excluded.

## Results on 2026-12-31

AILANG Parse 0.82.1 (base eec6182), AILANG 1.10.0, Linux x86-64 KVM,
Intel Xeon 2.80 GHz, five visible logical CPUs, 8 GiB memory limit.
The cgroup CPU quota was 161,300 µs per 100,000 µs period (1.613 CPUs).
Higher worker counts measure contention under this quota. These figures
apply only to this VM and synthetic parser workload. The original laptop
fixtures were unavailable, so direct speed comparisons would be misleading.

The table pools five batches per worker count, dividing total documents
by total wall time and using total CPU time for cost. RSS shows the largest
single worker peak across all five trials. [Raw measurements](results/linux-x86_64.jsonl)
are in sweep order.

| Workers | Documents | Docs/s | Max worker RSS (MiB) | CPU core-hours/million |
|---:|---:|---:|---:|---:|
| 1 | 250 | 112.72 | 121.71 | 2.472 |
| 2 | 500 | 176.35 | 124.08 | 2.542 |
| 4 | 1000 | 177.97 | 134.46 | 2.518 |
| 8 | 2000 | 167.24 | 134.71 | 2.658 |
| 16 | 4000 | 157.36 | 135.83 | 2.839 |
| 32 | 8000 | 170.36 | 135.71 | 2.626 |

Two workers came within 1% of the highest observed throughput (four
workers). Adding more workers increased memory demand without improving
throughput on this CPU quota.
