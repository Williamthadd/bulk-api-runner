"""The seeded scripts against the sample files in samples/ (no network: ctx.call is faked)."""
from app.sandbox import run_script
from datetime import date, datetime, time

from tests.helpers import WAREHOUSE_XLSX, employee_xlsx, schedule_xlsx, script, workbook


def test_bulk_schedule_is_one_item_holding_an_array_of_groups(tmp_path):
    r = run_script(script("attendance_bulk_schedule.py"), str(schedule_xlsx(tmp_path)), timeout_s=30)
    assert r.ok, r.traceback
    assert r.rows_read == 87 and r.skipped == []
    assert len(r.items) == 1 and r.items[0]["label"] == "3 employee schedule group(s)"
    body = r.items[0]["body"]
    assert isinstance(body, list)
    # one element per (employee, warehouse), in the order they appear in the file: 31 / 25 / 31 shifts
    assert [(g["email"], g["warehouse_name"], len(g["schedules"])) for g in body] == [
        ("william.thaddeus@moladin.com", "Sample Warehouse 1", 31),
        ("jason.adiwijaya@moladin.ai", "Sample Warehouse 2", 25),
        ("bryan.lakaoni@moladin.ai", "Sample Warehouse 3", 31)]
    assert list(body[0]) == ["email", "schedules", "warehouse_name"]       # the backend sets role_id itself
    assert body[0]["schedules"][0] == {"date": "2026-01-01", "scheduled_time_end": "2026-01-01 18:00:00",
                                       "scheduled_time_start": "2026-01-01 09:00:00", "status": "off"}
    assert list(body[0]["schedules"][0]) == ["date", "scheduled_time_end", "scheduled_time_start", "status"]
    dates = [s["date"] for s in body[0]["schedules"]]
    assert dates == sorted(dates)


def _bulk(rows):
    """Run the bulk-schedule script on in-memory rows (every row gets a `_row` number like the real loader)."""
    import tempfile, openpyxl, os
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["email", "warehouse", "date", "start_time", "end_time"])
    for r in rows: ws.append(r)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "s.xlsx"); wb.save(p)
        return run_script(script("attendance_bulk_schedule.py"), p, timeout_s=30)


def test_bulk_schedule_one_bad_row_skips_that_employee_only():
    r = _bulk([["a@x.com", " Main  WH ", "2026-02-01", "09:00", "18:00"],
               ["b@x.com", "Main WH", "2026-02-01", "18:00", "09:00"],          # end before start
               ["b@x.com", "Main WH", "2026-02-02", "09:00", "18:00"],
               ["", "Main WH", "2026-02-03", "09:00", "18:00"],                # no email
               ["a@x.com", "main wh", "2026-02-01", "10:00", "19:00"]])        # second shift on the same date
    assert r.ok, r.traceback
    assert r.items == []                                                       # a@x has a duplicate date, b@x a bad row
    reasons = {s["label"]: s["reason"] for s in r.skipped}
    assert "duplicate date 2026-02-01" in reasons["a@x.com / Main WH"]
    assert "end_time must be after start_time" in reasons["b@x.com / Main WH"]
    assert reasons["row 5"] == "email and warehouse are required"
    r = _bulk([["a@x.com", " Main  WH ", "2026-02-01", "09:00", "18:00"],
               ["b@x.com", "Main WH", "2026-02-01", "18:00", "09:00"]])
    assert [g["warehouse_name"] for g in r.items[0]["body"]] == ["Main WH"]    # whitespace cleaned; b@x skipped
    assert len(r.skipped) == 1


def test_warehouse_sample_row_skipped_for_latitude():
    r = run_script(script("warehouse_create.py"), str(WAREHOUSE_XLSX), timeout_s=30)
    assert r.ok and r.items == []
    assert r.skipped == [{"label": "row 2", "reason": "latitude -12839392.0 must be between -90 and 90"}]


def test_employee_sample_phone_nik_and_role_names(tmp_path):
    r = run_script(script("employee_create.py"), str(employee_xlsx(tmp_path)), timeout_s=30)
    assert r.ok and r.skipped == [], r.traceback
    assert r.items == [{"label": "william.thaddeus@moladin.ai", "body": {
        "employee_email": "william.thaddeus@moladin.ai",
        "employee_name": "William Thaddeus",
        "employee_primary_role": "Employee",
        "employee_warehouse_role_id": [{"role": "Employee", "warehouse": "Sample Warehouse 1"}],
        "moladin_employee_number": "MDI12345",
        "nik": "3673829287458",                 # numeric cell -> string, no ".0"
        "phone_number": "08174949338",          # leading zero restored
        "status": "active"}}]
    assert r.warnings and "13 digits (expected 16)" in r.warnings[0]["msg"]


def test_employee_rules(tmp_path):
    hdr = ["employee_name", "email", "phone_number", "warehouse", "nik", "moladin_employee_number"]
    r = run_script(script("employee_create.py"), str(workbook(tmp_path, hdr, [
        ["A", "a@x.com", "+62 812-3456", " Main   WH ", "1234567890123456", "MDI1"],
        ["B", "A@x.com", "0812", "Main WH", "", "MDI2"],              # same email again
        ["C", "c@x.com", "0812", "", "", "MDI3"],                     # no warehouse
        ["D", "d-at-x.com", "0812", "Main WH", "", "MDI4"],           # bad email
        ["E", "e@x.com", "6281", "Main WH", "", ""],                  # no employee number
    ])), timeout_s=30)
    assert r.ok, r.traceback
    assert [i["body"]["phone_number"] for i in r.items] == ["08123456"]
    assert r.items[0]["body"]["employee_warehouse_role_id"] == [{"role": "Employee", "warehouse": "Main WH"}]
    assert r.warnings == []                                          # 16-digit nik: no warning
    assert [s["reason"] for s in r.skipped] == [
        "duplicate email A@x.com in file", "warehouse (name) is required",
        "valid email is required (max 100)", "moladin_employee_number is required (max 50)"]


def test_warehouse_timezone_and_old_headers():
    import os, tempfile, openpyxl
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["warehouse name", "address", "latitude", "longitude", "attendance radius (meter)", "timezone"])
    ws.append(["Belitung Warehouse", "Jl. Example No. 1, Jakarta", -6.2088, 106.8456, 150, " wib "])
    ws.append(["No Zone", "Jl. B", -6.2, 106.8, 150, None])
    ws.append(["Bad Zone", "Jl. C", -6.2, 106.8, 150, "GMT"])
    ws.append(["Half Radius", "Jl. D", -6.2, 106.8, 10.5, "WIT"])
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "w.xlsx"); wb.save(p)
        r = run_script(script("warehouse_create.py"), p, timeout_s=30)
    assert r.ok, r.traceback
    assert r.items == [{"label": "Belitung Warehouse", "body": {
        "latitude": -6.2088, "longitude": 106.8456, "radius_m": 150, "timezone": "WIB",
        "warehouse_address": "Jl. Example No. 1, Jakarta", "warehouse_name": "Belitung Warehouse"}}]
    assert [s["reason"] for s in r.skipped] == [
        "timezone is required (WIB, WITA or WIT)", "timezone 'GMT' must be one of WIB, WITA, WIT",
        "attendance_radius_meter 10.5 must be a whole number"]


UPDATE_HDR = ["email", "warehouse_name", "date", "current_start_time", "current_end_time",
              "updated_date", "updated_start_time", "updated_end_time"]


def test_bulk_update_schedule_one_item_with_hh_mm_times(tmp_path):
    r = run_script(script("attendance_bulk_update_schedule.py"), str(workbook(tmp_path, UPDATE_HDR, [
        ["A@X.com ", "Main  WH", datetime(2026, 2, 2), time(9), time(18), None, time(10), time(19)],
        ["a@x.com", "main wh", "2026-02-01", "09:00", "18:00", date(2026, 2, 3), "13:00", "22:00"],
        ["b@x.com", "Other WH", datetime(2026, 2, 1), time(8, 0, 40), time(17), None, time(8), time(16)],
    ])), timeout_s=30)
    assert r.ok and r.skipped == [], r.traceback
    assert len(r.items) == 1 and r.items[0]["label"] == "2 employee schedule group(s)"
    a, b = r.items[0]["body"]
    assert list(a) == ["email", "schedules", "warehouse_name"]
    assert a["email"] == "a@x.com" and a["warehouse_name"] == "Main WH"      # first spelling kept, spaces collapsed
    assert a["schedules"] == [                                                # sorted by the current shift
        {"current_end_time": "18:00", "current_start_time": "09:00", "date": "2026-02-01",
         "updated_date": "2026-02-03", "updated_end_time": "22:00", "updated_start_time": "13:00"},
        {"current_end_time": "18:00", "current_start_time": "09:00", "date": "2026-02-02",
         "updated_date": "2026-02-02", "updated_end_time": "19:00", "updated_start_time": "10:00"}]   # blank -> same day
    assert b["schedules"][0]["current_start_time"] == "08:01"                # rounded to the minute


def test_bulk_update_schedule_bad_row_skips_the_group(tmp_path):
    r = run_script(script("attendance_bulk_update_schedule.py"), str(workbook(tmp_path, UPDATE_HDR, [
        ["a@x.com", "WH", "2026-02-01", "09:00", "18:00", None, "19:00", "10:00"],   # updated end before start
        ["a@x.com", "WH", "2026-02-02", "09:00", "18:00", None, "10:00", "19:00"],
        ["b@x.com", "WH", "2026-02-01", "09:00", "18:00", None, "9am", "19:00"],     # not hh:mm
        ["c@x.com", "WH", "2026-02-01", "09:00", "18:00", None, "10:00", "19:00"],
        ["c@x.com", "WH", "2026-02-01", "09:00", "18:00", None, "11:00", "20:00"],   # same current shift twice
        ["", "WH", "2026-02-01", "09:00", "18:00", None, "10:00", "19:00"],
        ["d@x.com", "WH", "2026-02-01", "09:00", "18:00", None, None, "19:00"],      # missing updated start
    ])), timeout_s=30)
    assert r.ok and r.items == [], r.traceback
    reasons = {s["label"]: s["reason"] for s in r.skipped}
    assert "updated_end_time must be after updated_start_time" in reasons["a@x.com / WH"]
    assert "updated_start_time must be hh:mm, got '9am'" in reasons["b@x.com / WH"]
    assert "duplicate row for the shift 2026-02-01 09:00-18:00" in reasons["c@x.com / WH"]
    assert reasons["row 7"] == "email and warehouse_name are required"
    assert "updated_start_time is required" in reasons["d@x.com / WH"]


def test_employee_detail_needs_no_file():
    r = run_script(script("employee_detail.py"), None, timeout_s=30)
    assert r.ok and r.items == [{"label": "employee detail of the current token", "body": None}]
