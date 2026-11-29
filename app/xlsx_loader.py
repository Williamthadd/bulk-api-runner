"""Read an xlsx sheet or a CSV file into a list of dicts.

xlsx keeps the native openpyxl value types. CSV has no types: every value is text, and an empty cell is None.
"""
from __future__ import annotations

import codecs
import csv
import io
from collections import Counter
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter


class XlsxError(ValueError):
    pass


class HeaderRowBeyondEnd(XlsxError):
    def __init__(self, header_row: int, last_row: int) -> None:
        self.header_row, self.last_row = header_row, last_row
        super().__init__(f"Header row {header_row} is beyond the end of the sheet "
                         f"(the last row with data is row {last_row})")


def _is_empty(v: Any) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def _open(path: str):
    try:
        return load_workbook(path, data_only=True, read_only=True)
    except Exception as e:  # noqa: BLE001
        raise XlsxError(f"Cannot open workbook: {e}") from e


CSV_DELIMITERS = (",", ";", "\t", "|")


def is_csv(path: str | Path) -> bool:
    return str(path).lower().endswith(".csv")


def _decode(raw: bytes) -> tuple[str, str]:
    """(text, encoding). UTF-8 (with or without BOM, as Excel's "CSV UTF-8"), UTF-16 with BOM, else Windows-1252."""
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16"), "utf-16"
    try:
        return raw.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode("cp1252"), "windows-1252"
    except UnicodeDecodeError:
        return raw.decode("latin-1"), "latin-1"


def _sniff_delimiter(text: str) -> str:
    """The candidate that appears most often (outside quotes) in the first non-empty line; ',' by default."""
    for line in text.splitlines():
        if line.strip():
            counts, quoted = Counter(), False
            for ch in line:
                if ch == '"':
                    quoted = not quoted
                elif not quoted and ch in CSV_DELIMITERS:
                    counts[ch] += 1
            return counts.most_common(1)[0][0] if counts else ","
    return ","


def read_csv(path: str | Path) -> tuple[list[tuple], dict]:
    """(records, info). info = {"delimiter", "encoding"}. Excel's optional first line `sep=;` is honoured."""
    raw = Path(path).read_bytes()
    if raw[:2] == b"PK":
        raise XlsxError("This is an Excel workbook with a .csv name. Save it as .csv from Excel, or upload it as .xlsx")
    text, encoding = _decode(raw)
    if "\x00" in text:
        raise XlsxError("This does not look like a CSV text file")
    first, nl, rest = text.partition("\n")
    marker = first.strip()
    if marker.lower().startswith("sep=") and len(marker) == 5:
        delimiter, text = marker[4], rest
    else:
        delimiter = _sniff_delimiter(text)
    try:
        records = [tuple(None if v == "" else v for v in rec)
                   for rec in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)]
    except csv.Error as e:
        raise XlsxError(f"Cannot read the CSV file: {e}") from e
    return records, {"delimiter": delimiter, "encoding": encoding}


def list_sheets(path: str) -> list[str]:
    if is_csv(path):
        return []   # a CSV file has no sheets
    wb = _open(path)
    try:
        return list(wb.sheetnames)
    finally:
        wb.close()


def _headers(raw: tuple) -> list[str | None]:
    names: list[str | None] = []
    seen: Counter[str] = Counter()
    for i, v in enumerate(raw):
        name = "" if v is None else str(v).strip()
        if not name:
            names.append(None)  # resolved later if the column holds data
            continue
        seen[name] += 1
        names.append(name if seen[name] == 1 else f"{name}_{seen[name]}")
    return names


def load_rows(path: str, sheet: str | None = None, header_row: int = 1) -> tuple[list[str], list[dict]]:
    """Return (columns, rows). Each row dict has the header texts as keys plus `_row` (Excel row number,
    or the record number in a CSV file).

    - Header texts are stripped; duplicate headers get a `_2`, `_3` suffix.
    - Columns without a header are only kept if they contain data (named `column_<LETTER>`).
    - Completely empty rows are skipped.
    - CSV files have no sheets: `sheet` is ignored.
    """
    if header_row < 1:
        raise XlsxError("header row must be >= 1")
    if is_csv(path):
        header, data = _collect(read_csv(path)[0], header_row)
    else:
        wb = _open(path)
        try:
            if sheet:
                if sheet not in wb.sheetnames:
                    raise XlsxError(f"Sheet '{sheet}' not found. Available: {', '.join(wb.sheetnames)}")
                ws = wb[sheet]
            else:
                ws = wb.worksheets[0]
            header, data = _collect(ws.iter_rows(values_only=True), header_row)
        finally:
            wb.close()
    return _build(header, data)


def _collect(records, header_row: int) -> tuple[tuple, list[tuple[int, tuple]]]:
    header: tuple | None = None
    data: list[tuple[int, tuple]] = []
    last_row = 0   # last row that has any value (sheets often have formatted but empty rows below)
    for rnum, values in enumerate(records, start=1):
        if not all(_is_empty(v) for v in values):
            last_row = rnum
        if rnum < header_row:
            continue
        if rnum == header_row:
            header = tuple(values)
            continue
        if all(_is_empty(v) for v in values):
            continue
        data.append((rnum, tuple(values)))
    if header is None or header_row > last_row:
        raise HeaderRowBeyondEnd(header_row, last_row)
    return header, data


def _build(header: tuple, data: list[tuple[int, tuple]]) -> tuple[list[str], list[dict]]:
    width = max([len(header)] + [len(v) for _, v in data]) if data else len(header)
    names = _headers(tuple(header) + (None,) * (width - len(header)))
    for i, n in enumerate(names):
        if n is None and any(i < len(v) and not _is_empty(v[i]) for _, v in data):
            names[i] = f"column_{get_column_letter(i + 1)}"
    columns = [n for n in names if n is not None]

    rows: list[dict] = []
    for rnum, values in data:
        row: dict[str, Any] = {}
        for i, n in enumerate(names):
            if n is not None:
                row[n] = values[i] if i < len(values) else None
        row["_row"] = rnum
        rows.append(row)
    return columns, rows


def type_name(v: Any) -> str | None:
    if v is None or (isinstance(v, str) and v.strip() == ""):
        return None
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, datetime):
        return "date" if v.time() == time(0) else "datetime"
    if isinstance(v, date):
        return "date"
    if isinstance(v, time):
        return "time"
    if isinstance(v, timedelta):
        return "duration"
    if isinstance(v, int):
        return "integer"
    if isinstance(v, float):
        return "integer" if v.is_integer() else "number"
    if isinstance(v, str):
        return "text"
    return type(v).__name__


def detect_types(columns: list[str], rows: list[dict]) -> dict[str, str]:
    out: dict[str, str] = {}
    for c in columns:
        cnt = Counter(t for t in (type_name(r.get(c)) for r in rows) if t)
        if not cnt:
            out[c] = "empty"
        elif len(cnt) == 1:
            out[c] = next(iter(cnt))
        elif set(cnt) <= {"integer", "number"}:
            out[c] = "number"
        elif set(cnt) <= {"date", "datetime"}:
            out[c] = "datetime"
        else:
            out[c] = "mixed (" + ", ".join(t for t, _ in cnt.most_common()) + ")"
    return out


def display_value(v: Any) -> Any:
    """JSON-safe rendering for the preview table."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d") if v.time() == time(0) else v.isoformat(sep=" ")
    if isinstance(v, (date, time)):
        return v.isoformat()
    if isinstance(v, timedelta):
        return str(v)
    if isinstance(v, float):
        return int(v) if v.is_integer() and abs(v) < 1e15 else v
    if isinstance(v, (int, str, bool)):
        return v
    return str(v)


def preview(path: str, sheet: str | None = None, header_row: int = 1, limit: int = 50) -> dict:
    """Preview of the sheet (or CSV file). A header row beyond the end of the sheet falls back to row 1;
    `header_row_reset_from` then holds the row that was asked for."""
    sheets = list_sheets(path)
    reset_from = None
    try:
        columns, rows = load_rows(path, sheet, header_row)
    except HeaderRowBeyondEnd:
        if header_row == 1:
            raise
        reset_from, header_row = header_row, 1
        columns, rows = load_rows(path, sheet, header_row)
    csv_info = read_csv(path)[1] if is_csv(path) else None
    return {
        "format": "csv" if csv_info else "xlsx",
        "csv": csv_info,                 # {"delimiter", "encoding"} for CSV files
        "sheets": sheets,
        "sheet": sheet or (sheets[0] if sheets else None),
        "header_row": header_row,
        "header_row_reset_from": reset_from,
        "columns": columns,
        "types": detect_types(columns, rows),
        "total_rows": len(rows),
        "rows": [{**{c: display_value(r.get(c)) for c in columns}, "_row": r["_row"]} for r in rows[:limit]],
    }
