from datetime import date, datetime, time

import openpyxl
import pytest

from app.xlsx_loader import XlsxError, detect_types, list_sheets, load_rows, preview, read_csv
from tests.helpers import EMPLOYEE_XLSX, SCHEDULE_XLSX, WAREHOUSE_XLSX


@pytest.fixture
def book(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "first"
    ws.append(["  name ", "when", "start", "qty", "price", None, "name"])
    ws.append(["a", datetime(2026, 1, 2), time(9, 30), 3, 1.5, None, "dup"])
    ws.append([None, None, None, None, None, None, None])          # fully empty -> skipped
    ws.append(["   ", None, None, None, None, None, None])         # whitespace only -> skipped
    ws.append(["b", date(2026, 1, 3), time(18, 0), 4.0, None, "x", None])
    other = wb.create_sheet("second")
    other.append(["title row"])
    other.append(["k", "v"])
    other.append([1, "one"])
    p = tmp_path / "t.xlsx"
    wb.save(p)
    return p


def test_types_kept_and_empty_rows_skipped(book):
    cols, rows = load_rows(str(book))
    assert cols == ["name", "when", "start", "qty", "price", "column_F", "name_2"]
    assert [r["_row"] for r in rows] == [2, 5]
    r = rows[0]
    assert r["name"] == "a"
    assert isinstance(r["when"], datetime) and r["when"] == datetime(2026, 1, 2)
    assert isinstance(r["start"], time) and r["start"] == time(9, 30)
    assert r["qty"] == 3 and isinstance(r["price"], float)
    assert r["column_F"] is None and r["name_2"] == "dup"
    assert rows[1]["start"] == time(18, 0)


def test_sheet_and_header_row(book):
    assert list_sheets(str(book)) == ["first", "second"]
    cols, rows = load_rows(str(book), "second", header_row=2)
    assert cols == ["k", "v"]
    assert rows == [{"k": 1, "v": "one", "_row": 3}]
    with pytest.raises(XlsxError):
        load_rows(str(book), "nope")
    with pytest.raises(XlsxError):
        load_rows(str(book), "second", header_row=50)


def test_preview_detects_types(book):
    p = preview(str(book))
    assert p["types"]["when"] == "date"
    assert p["types"]["start"] == "time"
    assert p["types"]["qty"] == "integer"
    assert p["types"]["name"] == "text"
    assert p["rows"][0]["when"] == "2026-01-02" and p["rows"][0]["start"] == "09:30:00"
    assert p["total_rows"] == 2


def test_samples_load():
    cols, rows = load_rows(str(SCHEDULE_XLSX))
    assert cols == ["email", "warehouse_uuid", "date", "start_time", "end_time"]
    assert len(rows) == 87
    assert isinstance(rows[0]["date"], datetime) and isinstance(rows[0]["start_time"], time)
    _, rows = load_rows(str(WAREHOUSE_XLSX))
    assert len(rows) == 1 and rows[0]["latitude"] == -12839392.0
    _, rows = load_rows(str(EMPLOYEE_XLSX))
    assert len(rows) == 1 and rows[0]["phone number"] == 8174949338.0
    assert detect_types(["a"], [{"a": 1}, {"a": 1.5}]) == {"a": "number"}


def test_preview_header_row_beyond_end_falls_back_to_1(book):
    with pytest.raises(XlsxError, match="Header row 50 is beyond the end of the sheet .the last row with data is row 3"):
        load_rows(str(book), "second", header_row=50)
    p = preview(str(book), "second", header_row=50)
    assert p["header_row"] == 1 and p["header_row_reset_from"] == 50 and p["columns"] == ["title row", "column_B"]
    assert preview(str(book), "second", header_row=2)["header_row_reset_from"] is None
    # formatted-but-empty rows below the data count as "beyond the end" too
    assert preview(str(EMPLOYEE_XLSX), None, 100)["header_row_reset_from"] == 100


def _csv(tmp_path, data: bytes, name="t.csv"):
    p = tmp_path / name
    p.write_bytes(data)
    return p


def test_csv_text_values_empty_cells_none_and_empty_rows_skipped(tmp_path):
    p = _csv(tmp_path, b'name,qty,note,name\r\n"Smith, J",007,,dup\r\n,,,\r\n"multi\nline",1.50,  ,x\r\n')
    cols, rows = load_rows(str(p), sheet="ignored for csv")
    assert cols == ["name", "qty", "note", "name_2"]
    assert rows[0] == {"name": "Smith, J", "qty": "007", "note": None, "name_2": "dup", "_row": 2}
    assert rows[1]["name"] == "multi\nline" and rows[1]["qty"] == "1.50" and rows[1]["_row"] == 4
    assert list_sheets(str(p)) == []


@pytest.mark.parametrize("data, delimiter, encoding", [
    ("a;b\n1;2\n".encode("utf-8-sig"), ";", "utf-8"),
    ("a\tb\n1\t2\n".encode(), "\t", "utf-8"),
    ("a|b\n1|2\n".encode(), "|", "utf-8"),
    ("caf\u00e9;b\n1;2\n".encode("cp1252"), ";", "windows-1252"),
    ("a,b\n1,2\n".encode("utf-16"), ",", "utf-16"),
    ('"x;y",b\n1,2\n'.encode(), ",", "utf-8"),          # a ; inside quotes does not count
    ("sep=;\na,b;c\n1,5;2\n".encode(), ";", "utf-8"),   # Excel's sep= line
])
def test_csv_delimiter_and_encoding(tmp_path, data, delimiter, encoding):
    p = _csv(tmp_path, data)
    assert read_csv(p)[1] == {"delimiter": delimiter, "encoding": encoding}
    cols, rows = load_rows(str(p))
    assert len(cols) == 2 and len(rows) == 1


def test_csv_preview_and_header_row(tmp_path):
    p = _csv(tmp_path, b"title\nk,v\n1,one\n")
    assert load_rows(str(p), header_row=2) == (["k", "v"], [{"k": "1", "v": "one", "_row": 3}])
    pv = preview(str(p), None, 9)
    assert pv["format"] == "csv" and pv["sheet"] is None and pv["sheets"] == []
    assert pv["header_row"] == 1 and pv["header_row_reset_from"] == 9 and pv["types"]["title"] == "text"
    assert preview(str(EMPLOYEE_XLSX))["format"] == "xlsx"


def test_csv_rejects_workbooks_and_binary(tmp_path):
    with pytest.raises(XlsxError, match="Excel workbook with a .csv name"):
        load_rows(str(_csv(tmp_path, EMPLOYEE_XLSX.read_bytes())))
    with pytest.raises(XlsxError, match="does not look like a CSV"):
        load_rows(str(_csv(tmp_path, b"a,b\n\x00\x01,2\n", "bin.csv")))
