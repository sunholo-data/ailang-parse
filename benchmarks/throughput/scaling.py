"""Measure concurrent AILANG DOCX workers on Linux. See README.md."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile
import time
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
WORKER = "benchmarks/throughput/contracts.ail"


def contract(directory, number):
    paragraphs = []
    for page in range(1, 31):
        page_break = "<w:pageBreakBefore/>" if page > 1 else ""
        paragraphs.append(
            f'<w:p><w:pPr><w:pStyle w:val="Heading1"/>{page_break}</w:pPr>'
            f'<w:r><w:t>Agreement {number}, section {page}</w:t></w:r></w:p>')
        for clause in range(1, 6):
            paragraphs.append(
                f"<w:p><w:r><w:t>{page}.{clause} The supplier shall provide the client "
                f"with a written report within {page + clause} business days of receipt "
                "of the request. The report shall include a summary of outstanding "
                "deliverables, a schedule for completion and an itemized statement "
                "of costs incurred during the reporting period.</w:t></w:r></w:p>")
    with ZipFile(directory / f"contract-{number}.docx", "w", ZIP_DEFLATED) as doc:
        doc.writestr("[Content_Types].xml", """
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Override PartName="/word/document.xml"
    ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>""")
        doc.writestr("_rels/.rels", """
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Target="word/document.xml"
    Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/>
</Relationships>""")
        doc.writestr("word/document.xml",
                     '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                     '<w:body>' + ''.join(paragraphs) + '</w:body></w:document>')


def metrics(count, elapsed, cpu, rss, completed):
    if completed != [count] * len(cpu):
        raise ValueError(f"Incomplete batches: {completed}")
    total = sum(completed)
    return dict(workers=len(cpu), documents=total, seconds=round(elapsed, 4),
                cpu_seconds=round(sum(cpu), 6),
                docs_per_second=round(total / elapsed, 3),
                core_hours_per_million=round(sum(cpu) * 1e6 / (3600 * total), 3),
                peak_rss_mib_by_worker=[round(kib / 1024, 2) for kib in rss])


def command(directory, count):
    return ["ailang", "run", "--quiet", "--entry", "main", "--caps", "IO,FS",
            "--args-json", json.dumps(dict(dir=str(directory), count=count)), WORKER]


def measure(directory, workers, count):
    cpu, rss, completed = [], [], []
    processes = []
    start = time.monotonic()
    try:
        for index in range(workers):
            with (directory / f"{index}.log").open("w") as log:
                processes.append(subprocess.Popen(command(directory, count), cwd=ROOT, stdout=log))
        for process in processes:
            _, status, usage = os.wait4(process.pid, 0)
            process.returncode = os.waitstatus_to_exitcode(status)
            cpu.append(usage.ru_utime + usage.ru_stime)
            rss.append(usage.ru_maxrss)
        elapsed = time.monotonic() - start
    finally:
        for process in processes:
            if process.returncode is None:
                process.kill()
                process.wait()
    for index, process in enumerate(processes):
        output = (directory / f"{index}.log").read_text()
        if process.returncode:
            raise RuntimeError(f"Worker {index} exited {process.returncode}: {output[-500:]}")
        completed.append(output.splitlines().count("parsed"))
    return metrics(count, elapsed, cpu, rss, completed)


def positive(value):
    if int(value) < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return int(value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documents", type=positive, default=50)
    parser.add_argument("workers", type=positive, nargs="*", default=[1, 2, 4, 8, 16, 32])
    args = parser.parse_args()
    if platform.system() != "Linux":
        parser.error("Linux is required for wait4 RSS units")
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        for number in range(1, args.documents + 1):
            contract(directory, number)
        subprocess.run(command(directory, 1), cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        for workers in args.workers:
            print(json.dumps(measure(directory, workers, args.documents)), flush=True)


if __name__ == "__main__":
    main()
