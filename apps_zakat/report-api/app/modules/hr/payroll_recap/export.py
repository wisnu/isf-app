"""Excel rekap gaji (`safe_cell()` pada SEMUA sel teks — B16). Tanpa NIK/rekening."""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.modules.hr.payroll_recap.service import AMOUNT_COLS, sum_rows
from app.shared.xlsx import safe_cell

_MONTHS = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus",
           "September", "Oktober", "November", "Desember")
_TEXT_HEADERS = ["NIP", "NAMA", "JABATAN", "BIDANG KERJA", "CABANG"]
_AMOUNT_HEADERS = [
    "GAJI POKOK", "TUNJ. KEHADIRAN", "DPLK (PERUSAHAAN)", "BANTUAN PULSA", "LEMBUR", "UANG MAKAN",
    "JAMSOSTEK (PERUSAHAAN)", "PENDAPATAN LAIN", "JUMLAH PENGHASILAN", "POT. DPLK", "POT. JAMSOSTEK",
    "POT. QARDHUL HASAN", "POT. PAJAK", "POT. LAIN", "JUMLAH POTONGAN", "GAJI BERSIH",
]


def _num(v: object) -> float:
    try:
        return float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0


def period_label(month: int, year: int) -> str:
    name = _MONTHS[month - 1] if 1 <= month <= 12 else str(month)
    return f"Periode: {name} {year}"


def build_payroll_recap_xlsx(rows: list[dict], month: int, year: int, filters_label: str = "") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Rekap Gaji"
    ws.cell(row=1, column=1, value=safe_cell("Laporan Rekap Gaji Karyawan")).font = Font(bold=True, size=14)
    ws.cell(row=2, column=1, value=safe_cell(period_label(month, year))).font = Font(italic=True)
    if filters_label:
        ws.cell(row=3, column=1, value=safe_cell(filters_label)).font = Font(italic=True)
    headers = [*_TEXT_HEADERS, *_AMOUNT_HEADERS]
    for idx, title in enumerate(headers, 1):
        c = ws.cell(row=5, column=idx, value=safe_cell(title))
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(idx)].width = 20
    ws.freeze_panes = "A6"
    for i, r in enumerate(rows):
        n = 6 + i
        texts = [r.get("employee_id"), r.get("employee_name"), r.get("position_name"),
                 r.get("work_unit_name"), r.get("branch_code")]
        for col, v in enumerate(texts, 1):
            ws.cell(row=n, column=col, value=safe_cell("" if v is None else str(v)))
        for j, key in enumerate(AMOUNT_COLS):
            ws.cell(row=n, column=len(_TEXT_HEADERS) + 1 + j, value=_num(r.get(key)))
    total_row = 6 + len(rows)
    ws.cell(row=total_row, column=1, value=safe_cell("TOTAL")).font = Font(bold=True)
    totals = sum_rows(rows)
    for j, key in enumerate(AMOUNT_COLS):
        c = ws.cell(row=total_row, column=len(_TEXT_HEADERS) + 1 + j, value=totals[key])
        c.font = Font(bold=True)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
