#!/usr/bin/env python3
"""Tests for Milestone 2: mixed text+scan PDF page-selective docling OCR (auto-local).

Generates a synthetic 5-page PDF (4 born-digital text pages + 1 full-page
rasterized image page with a repeated running footer stamp) using pure Python
(no external PDF creation library required), then verifies:
  - adapter._contiguous_page_ranges collapses page lists cleanly
  - poppler text-layer audit identifies page 5 as textless
  - ./bin/docparse --pdf-backend auto-local exits 0, preserves pages 1-4, and
    either splices docling OCR for page 5 (if docling is installed) OR degrades
    gracefully with textless_pages=5 + `docparse --install-backends` warning.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "assets" / "pdf_backends"))

import adapter  # noqa: E402


def build_synthetic_mixed_pdf(path: Path) -> None:
    """Create a valid 5-page PDF: pages 1-4 have digital text + footer,
    page 5 has ONLY the repeated footer + a full-page rasterized RGB image."""
    objs: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objs.append(body)
        return len(objs)

    # 1: Catalog, 2: Pages (placeholders patched below)
    catalog_id = add_obj(b"")
    pages_id = add_obj(b"")
    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    # Full-page rasterized image XObject (100x100 RGB white image drawn across 612x792)
    raw_rgb = b"\xff\xff\xff" * (100 * 100)
    comp_rgb = zlib.compress(raw_rgb)
    img_id = add_obj(
        f"<< /Type /XObject /Subtype /Image /Width 100 /Height 100 "
        f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode "
        f"/Length {len(comp_rgb)} >>\nstream\n".encode("ascii")
        + comp_rgb
        + b"\nendstream"
    )

    page_ids: list[int] = []
    for pno in range(1, 6):
        if pno <= 4:
            stream = (
                f"BT /F1 16 Tf 72 720 Td (Engineering Report Section {pno}) Tj ET\n"
                f"BT /F1 11 Tf 72 680 Td (Digital body text on page {pno} with unique parameters alpha-{pno} and beta-{pno}.) Tj ET\n"
                f"BT /F1 9 Tf 72 40 Td (CONFIDENTIAL RUNNING FOOTER) Tj ET\n"
            ).encode("ascii")
            res = f"<< /Font << /F1 {font_id} 0 R >> >>"
        else:
            # Page 5: full-page image covering the page + only the repeated footer stamp
            stream = (
                b"q 600 0 0 760 6 16 cm /Im1 Do Q\n"
                b"BT /F1 9 Tf 72 40 Td (CONFIDENTIAL RUNNING FOOTER) Tj ET\n"
            )
            res = f"<< /Font << /F1 {font_id} 0 R >> /XObject << /Im1 {img_id} 0 R >> >>"

        c_id = add_obj(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream"
        )
        p_id = add_obj(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
            f"/Resources {res} /Contents {c_id} 0 R >>".encode("ascii")
        )
        page_ids.append(p_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objs[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    objs[pages_id - 1] = f"<< /Type /Pages /Kids [ {kids} ] /Count {len(page_ids)} >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for idx, body in enumerate(objs, 1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objs) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    path.write_bytes(bytes(out))


def test_contiguous_ranges() -> None:
    assert adapter._contiguous_page_ranges([]) == []
    assert adapter._contiguous_page_ranges([13]) == [(13, 13)]
    assert adapter._contiguous_page_ranges([3, 7, 8, 9, 13, 7]) == [(3, 3), (7, 9), (13, 13)]
    print("  _contiguous_page_ranges PASS")


def test_auto_local_mixed_pdf() -> None:
    with tempfile.TemporaryDirectory(prefix="docparse_m2_") as td:
        pdf_path = Path(td) / "mixed_5page.pdf"
        out_md = Path(td) / "mixed_5page.md"
        build_synthetic_mixed_pdf(pdf_path)

        # 1. Verify poppler text-layer audit flags page 5 as textless
        poppler_doc = adapter.run_poppler(pdf_path)
        tl = poppler_doc.get("textLayer", {})
        assert tl.get("pages") == 5, f"expected 5 pages, got {tl}"
        assert tl.get("textlessPages") == [5], f"expected textlessPages=[5], got {tl}"
        print("  poppler textLayer audit (textlessPages=[5]) PASS")

        # 2. Run ./bin/docparse --pdf-backend auto-local
        proc = subprocess.run(
            [str(REPO_ROOT / "bin" / "docparse"), str(pdf_path),
             "--pdf-backend", "auto-local", "--convert", str(out_md)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"docparse failed ({proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        assert out_md.exists(), "expected markdown output to be written"
        md_text = out_md.read_text(encoding="utf-8")
        for pno in range(1, 5):
            assert f"alpha-{pno}" in md_text, f"missing page {pno} content in markdown"

        # Either docling succeeded and spliced page 5, or degraded gracefully with warning
        combined = proc.stdout + "\n" + proc.stderr
        if "docling OCR on page(s) 5" in combined:
            print("  TST-PDF-01 (auto-local + docling-pages splice) PASS")
        else:
            assert "textless_pages=5" in combined, f"expected textless_pages=5 warning:\n{combined}"
            assert "docparse --install-backends" in combined, f"expected install hint:\n{combined}"
            print("  TST-PDF-02 (auto-local graceful fallback without docling) PASS")


if __name__ == "__main__":
    test_contiguous_ranges()
    test_auto_local_mixed_pdf()
    print("All M2 mixed-PDF tests passed!")
