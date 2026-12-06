"""Export xlsx rekap absensi (`safe_cell()` di semua sel teks, B16)."""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.shared.xlsx import safe_cell

_HEADERS = [
    ('NO', 6),
    ('NIK', 14),
    ('NAMA KARYAWAN', 28),
    ('BIDANG KERJA', 24),
    ('JABATAN', 24),
    ('CABANG', 12),
    ('HADIR', 9),
    ('CUTI', 9),
    ('IZIN', 9),
    ('SAKIT', 9),
    ('TIDAK EFEKTIF', 14),
    ('TANPA KETERANGAN', 18),
    ('JAM LEMBUR', 12),
    ('TOTAL HARI', 12),
]


def build_attendance_recap_xlsx(rows: list[dict], filters_label: str = '') -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = 'Rekap Absensi'

    ws.cell(row=1, column=1, value=safe_cell('Laporan Rekapitulasi Absensi Karyawan')).font = Font(bold=True, size=14)
    ws.cell(row=2, column=1, value=safe_cell(filters_label or 'Semua Data')).font = Font(italic=True)

    header_row = 4
    for col_idx, (title, width) in enumerate(_HEADERS, 1):
        c = ws.cell(row=header_row, column=col_idx, value=safe_cell(title))
        c.font = Font(bold=True, color='FFFFFF')
        c.fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[get_column_letter(col_idx)].width = width
    ws.freeze_panes = f'A{header_row + 1}'

    totals = {'present': 0, 'leave': 0, 'permit': 0, 'sick': 0, 'ineffective': 0, 'absent': 0,
              'overtime': 0.0, 'days': 0}

    for idx, r in enumerate(rows, start=1):
        row_num = header_row + idx
        present = int(r.get('present_count') or 0)
        leave = int(r.get('leave_count') or 0)
        permit = int(r.get('permit_count') or 0)
        sick = int(r.get('sick_count') or 0)
        ineffective = int(r.get('ineffective_count') or 0)
        absent = int(r.get('absent_count') or 0)
        overtime = float(r.get('total_overtime_hours') or 0)
        days = int(r.get('total_days') or 0)
        totals['present'] += present
        totals['leave'] += leave
        totals['permit'] += permit
        totals['sick'] += sick
        totals['ineffective'] += ineffective
        totals['absent'] += absent
        totals['overtime'] += overtime
        totals['days'] += days

        ws.cell(row=row_num, column=1, value=idx)
        ws.cell(row=row_num, column=2, value=safe_cell(r.get('employee_id') or ''))
        ws.cell(row=row_num, column=3, value=safe_cell(r.get('full_name') or ''))
        ws.cell(row=row_num, column=4, value=safe_cell(r.get('work_unit_name') or ''))
        ws.cell(row=row_num, column=5, value=safe_cell(r.get('position_name') or ''))
        ws.cell(row=row_num, column=6, value=safe_cell(r.get('branch_code') or ''))
        for c_idx, val in ((7, present), (8, leave), (9, permit), (10, sick),
                           (11, ineffective), (12, absent)):
            ws.cell(row=row_num, column=c_idx, value=val)
        ws.cell(row=row_num, column=13, value=overtime).number_format = '#,##0.00'
        ws.cell(row=row_num, column=14, value=days)

    total_row = header_row + len(rows) + 1
    ws.cell(row=total_row, column=3, value='TOTAL').font = Font(bold=True)
    for c_idx, val in ((7, totals['present']), (8, totals['leave']), (9, totals['permit']),
                       (10, totals['sick']), (11, totals['ineffective']), (12, totals['absent']),
                       (13, totals['overtime']), (14, totals['days'])):
        c = ws.cell(row=total_row, column=c_idx, value=val)
        c.font = Font(bold=True)
        if c_idx == 13:
            c.number_format = '#,##0.00'

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
