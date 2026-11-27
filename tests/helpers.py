from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
SCRIPTS = ROOT / "seed" / "scripts"
SCHEDULE_XLSX = SAMPLES / "EAMS_Schedule_template_1.xlsx"
WAREHOUSE_XLSX = SAMPLES / "Eams_New_Warehouse_Registration_Template.xlsx"
EMPLOYEE_XLSX = SAMPLES / "EAMS_NEW_EMPLOYEE_TEMPLATE.xlsx"


def script(name: str) -> str:
    return (SCRIPTS / name).read_text()


def schedule_xlsx(dest_dir: Path) -> Path:
    """The schedule sample with the columns today's script reads: `warehouse_uuid` becomes `warehouse` (a name).
    Same 87 rows and cell types; one placeholder warehouse name per employee."""
    wb = openpyxl.load_workbook(SCHEDULE_XLSX)
    ws = wb.worksheets[0]
    assert ws.cell(1, 2).value == "warehouse_uuid"
    ws.cell(1, 2).value = "warehouse"
    names: dict[str, str] = {}
    for r in range(2, ws.max_row + 1):
        c = ws.cell(r, 2)
        if c.value:
            c.value = names.setdefault(c.value, f"Sample Warehouse {len(names) + 1}")
    out = Path(dest_dir) / "schedule.xlsx"
    wb.save(out)
    return out


def employee_xlsx(dest_dir: Path, warehouse: str = "Sample Warehouse 1") -> Path:
    """The employee sample with the column today's script needs: `warehouse_uuid` becomes `warehouse` (a name).
    Phone and nik stay numeric cells, as in the original file."""
    wb = openpyxl.load_workbook(EMPLOYEE_XLSX)
    ws = wb.worksheets[0]
    col = [c.value for c in ws[1]].index("warehouse_uuid") + 1
    ws.cell(1, col).value = "warehouse"
    for r in range(2, ws.max_row + 1):
        if ws.cell(r, col).value:
            ws.cell(r, col).value = warehouse
    out = Path(dest_dir) / "employee.xlsx"
    wb.save(out)
    return out


def workbook(dest_dir: Path, header: list, rows: list, name: str = "book.xlsx") -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(header)
    for r in rows:
        ws.append(r)
    out = Path(dest_dir) / name
    wb.save(out)
    return out
