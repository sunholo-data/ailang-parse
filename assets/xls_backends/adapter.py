"""External legacy Excel 97-2003 (.xls BIFF8) adapter for AILANG Parse.

Invoked from AILANG via std/process.exec through `uv run --no-project --with xlrd==2.0.2`.
Emits JSON on stdout:
    {
      "metadata": {"title": str, "author": str, "created": str, "modified": str, "pageCount": int},
      "sheets": [
        {"name": str, "headers": [str], "rows": [[str]]}
      ]
    }
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def _format_cell(cell, datemode: int) -> str:
    import xlrd

    ctype = cell.ctype
    val = cell.value
    if ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
        return ""
    if ctype == xlrd.XL_CELL_TEXT:
        return str(val).strip()
    if ctype == xlrd.XL_CELL_NUMBER:
        if isinstance(val, float) and val.is_integer():
            return str(int(val))
        return f"{val:g}" if isinstance(val, float) else str(val)
    if ctype == xlrd.XL_CELL_DATE:
        try:
            y, m, d, hh, mm, ss = xlrd.xldate_as_tuple(val, datemode)
            if hh == 0 and mm == 0 and ss == 0:
                return f"{y:04d}-{m:02d}-{d:02d}"
            return f"{y:04d}-{m:02d}-{d:02d} {hh:02d}:{mm:02d}:{ss:02d}"
        except Exception:
            return str(val)
    if ctype == xlrd.XL_CELL_BOOLEAN:
        return "TRUE" if val else "FALSE"
    if ctype == xlrd.XL_CELL_ERROR:
        return xlrd.error_text_from_code.get(val, "#ERROR")
    return str(val)


def main() -> int:
    if len(sys.argv) != 2:
        print("ERR: usage: adapter.py <xls_path>", file=sys.stderr)
        return 1

    xls_path = Path(sys.argv[1])
    if not xls_path.exists():
        print(f"ERR: file not found: {xls_path}", file=sys.stderr)
        return 1

    try:
        import xlrd
    except ImportError as e:
        print(f"ERR: xlrd not installed: {e}", file=sys.stderr)
        return 1

    try:
        wb = xlrd.open_workbook(str(xls_path))
    except Exception as e:
        print(f"ERR: failed to open legacy .xls workbook: {type(e).__name__}: {e}", file=sys.stderr)
        return 1

    sheets = []
    for sh in wb.sheets():
        raw_rows = []
        for r in range(sh.nrows):
            row = [_format_cell(sh.cell(r, c), wb.datemode) for c in range(sh.ncols)]
            while row and row[-1] == "":
                row.pop()
            if any(c != "" for c in row):
                raw_rows.append(row)
        if not raw_rows:
            continue
        max_cols = max(len(r) for r in raw_rows)
        padded = [r + [""] * (max_cols - len(r)) for r in raw_rows]
        headers = padded[0]
        data_rows = padded[1:]
        sheets.append({"name": sh.name, "headers": headers, "rows": data_rows})

    if not sheets:
        print(f"ERR: legacy .xls workbook contains no readable sheet data: {xls_path.name}", file=sys.stderr)
        return 1

    doc = {
        "metadata": {
            "title": "",
            "author": getattr(wb, "user_name", "") or "",
            "created": "",
            "modified": "",
            "pageCount": len(sheets),
        },
        "sheets": sheets,
    }
    json.dump(doc, sys.stdout, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
