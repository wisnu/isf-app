"""Excel slip gaji (`safe_cell()` pada SEMUA sel teks). Rekening hanya ter-mask."""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font

from app.modules.hr.payroll_recap.export import period_label
from app.shared.xlsx import safe_cell


def _num(v: object) -> float:
    try:
        return float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0


def build_slip_xlsx(slip: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Slip Gaji"
    ws.cell(row=1, column=1, value=safe_cell("Slip Gaji Karyawan")).font = Font(bold=True, size=14)
    ws.cell(row=2, column=1, value=safe_cell(period_label(int(slip["month_period"]), slip["year_period"])))
    meta = [("NIP", "employee_id"), ("Nama", "employee_name"), ("Bidang Kerja", "work_unit"),
            ("Jabatan", "position"), ("Rencana Gaji", "scheme_name"), ("Rekening", "account_no_masked")]
    for i, (label, key) in enumerate(meta):
        ws.cell(row=4 + i, column=1, value=safe_cell(label)).font = Font(bold=True)
        v = slip.get(key)
        ws.cell(row=4 + i, column=2, value=safe_cell("" if v is None else str(v)))
    row = 4 + len(meta) + 1
    for title, key in (("PENDAPATAN", "income_items"), ("POTONGAN", "deduction_items")):
        ws.cell(row=row, column=1, value=safe_cell(title)).font = Font(bold=True)
        row += 1
        for it in slip.get(key) or []:
            ws.cell(row=row, column=1, value=safe_cell(str(it.get("item_name") or "")))
            ws.cell(row=row, column=2, value=_num(it.get("item_value")))
            row += 1
        row += 1
    totals = slip.get("totals") or {}
    for label, key in (("Jumlah Penghasilan", "gross_total"), ("Jumlah Potongan", "deduction_total"),
                       ("Gaji Bersih", "net_salary")):
        ws.cell(row=row, column=1, value=safe_cell(label)).font = Font(bold=True)
        ws.cell(row=row, column=2, value=_num(totals.get(key))).font = Font(bold=True)
        row += 1
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 28
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
