"""Excel export for GA Fixed Asset List report (`safe_cell()` protected, B16)."""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.shared.xlsx import safe_cell

_CATEGORY_LABEL = {'T': 'Aset Tetap', 'K': 'Aset Kelolaan'}
_STATUS_LABEL = {'1': 'Tersedia', '2': 'Dihapuskan'}


def _dmy(iso: str | None) -> str:
    if not iso:
        return ''
    parts = str(iso)[:10].split('-')
    return f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts) == 3 else str(iso)


def build_asset_list_xlsx(rows: list[dict], filters_label: str = '') -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = 'Daftar Aset'

    ws.cell(row=1, column=1, value=safe_cell('Laporan Daftar Aset Tetap & Aset Kelolaan')).font = Font(
        bold=True, size=14
    )
    ws.cell(row=2, column=1, value=safe_cell(filters_label or 'Semua Data')).font = Font(italic=True)

    header_row = 4
    cols = [
        ('NO', 6),
        ('JENIS ASET', 24),
        ('NO. REGISTER', 18),
        ('NAMA ASET', 28),
        ('KATEGORI', 16),
        ('MODEL / MERK', 20),
        ('TGL PEROLEHAN', 15),
        ('NILAI PEROLEHAN', 18),
        ('AKUM. PENYUSUTAN', 18),
        ('NILAI BUKU', 18),
        ('STATUS', 14),
        ('CABANG', 20),
        ('KETERANGAN', 32),
    ]
    for col_idx, (title, width) in enumerate(cols, 1):
        c = ws.cell(row=header_row, column=col_idx, value=safe_cell(title))
        c.font = Font(bold=True, color='FFFFFF')
        c.fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[get_column_letter(col_idx)].width = width
    ws.freeze_panes = f'A{header_row + 1}'

    total_init = 0.0
    total_accum = 0.0
    total_book = 0.0

    for idx, r in enumerate(rows, start=1):
        row_num = header_row + idx
        init_val = float(r.get('init_value') or 0)
        accum_val = float(r.get('depreciation_accum_value') or 0)
        book_val = float(r.get('book_value') or 0)
        total_init += init_val
        total_accum += accum_val
        total_book += book_val

        cat = _CATEGORY_LABEL.get(str(r.get('category') or ''), str(r.get('category') or ''))
        st = _STATUS_LABEL.get(str(r.get('status') or ''), str(r.get('status') or ''))
        branch_disp = r.get('branch_name') or r.get('branch_code') or ''

        ws.cell(row=row_num, column=1, value=idx)
        ws.cell(row=row_num, column=2, value=safe_cell(r.get('asset_type_name') or ''))
        ws.cell(row=row_num, column=3, value=safe_cell(r.get('register_number') or ''))
        ws.cell(row=row_num, column=4, value=safe_cell(r.get('asset_name') or ''))
        ws.cell(row=row_num, column=5, value=safe_cell(cat))
        ws.cell(row=row_num, column=6, value=safe_cell(r.get('model') or ''))
        ws.cell(row=row_num, column=7, value=safe_cell(_dmy(r.get('register_date'))))

        for c_idx, num_val in ((8, init_val), (9, accum_val), (10, book_val)):
            cell = ws.cell(row=row_num, column=c_idx, value=num_val)
            cell.number_format = '#,##0'

        ws.cell(row=row_num, column=11, value=safe_cell(st))
        ws.cell(row=row_num, column=12, value=safe_cell(branch_disp))
        ws.cell(row=row_num, column=13, value=safe_cell(r.get('description') or ''))

    total_row_num = header_row + len(rows) + 1
    ws.cell(row=total_row_num, column=7, value='TOTAL').font = Font(bold=True)
    for c_idx, tot_val in ((8, total_init), (9, total_accum), (10, total_book)):
        c = ws.cell(row=total_row_num, column=c_idx, value=tot_val)
        c.font = Font(bold=True)
        c.number_format = '#,##0'

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
