"""Excel export 5 laporan ATK (semua sel string lewat `safe_cell()`, B16)."""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.shared.xlsx import safe_cell

TITLES = {
    'receipt': 'Laporan Penerimaan ATK',
    'return': 'Laporan Retur ATK',
    'usage': 'Laporan Pemakaian ATK',
    'disposal': 'Laporan ATK Hilang/Rusak',
    'recap': 'Laporan Rekap ATK',
}


def _dmy(iso: str | None) -> str:
    if not iso:
        return ''
    p = str(iso)[:10].split('-')
    return f'{p[2]}-{p[1]}-{p[0]}' if len(p) == 3 else str(iso)


def _header(ws, header_row: int, cols: list[tuple[str, int]]) -> None:
    for i, (title, width) in enumerate(cols, 1):
        c = ws.cell(row=header_row, column=i, value=safe_cell(title))
        c.font = Font(bold=True, color='FFFFFF')
        c.fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = f'A{header_row + 1}'


def _s(v) -> str:
    return safe_cell('' if v is None else str(v))


def build_tx_xlsx(kind: str, rows: list[dict], filters_label: str = '') -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = TITLES[kind].replace('/', '-')[:31]
    ws.cell(row=1, column=1, value=safe_cell(TITLES[kind])).font = Font(bold=True, size=14)
    ws.cell(row=2, column=1, value=safe_cell(filters_label or 'Semua Data')).font = Font(italic=True)

    has_po = kind == 'receipt'
    cols = [('NO', 6), ('TANGGAL', 13), ('NO. TRANSAKSI', 22), ('CABANG', 10)]
    if has_po:
        cols += [('NO. PO / INVOICE', 22), ('PENERIMA', 22)]
    cols += [
        ('KODE ATK', 16), ('NAMA ATK', 32), ('SATUAN', 10), ('QTY', 12),
        ('KETERANGAN ITEM', 30), ('KETERANGAN TRANSAKSI', 30), ('INPUT USER', 16),
    ]
    header_row = 4
    _header(ws, header_row, cols)

    total = 0.0
    for idx, r in enumerate(rows, 1):
        rn = header_row + idx
        qty = float(r.get('qty') or 0)
        total += qty
        vals: list = [
            idx,
            _s(_dmy(r.get('transaction_date'))),
            _s(r.get('transaction_no')),
            _s(r.get('branch_code')),
        ]
        if has_po:
            vals += [_s(r.get('po_number')), _s(r.get('receive_by'))]
        vals += [_s(r.get('inv_code')), _s(r.get('inv_name')), _s(r.get('unit_code'))]
        qty_col = len(vals) + 1
        vals += [qty, _s(r.get('item_description')), _s(r.get('tx_description')), _s(r.get('input_user'))]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(row=rn, column=c, value=v)
            if c == qty_col:
                cell.number_format = '#,##0.##'

    qty_col = 9 if has_po else 7
    tr = header_row + len(rows) + 1
    ws.cell(row=tr, column=qty_col - 1, value='TOTAL').font = Font(bold=True)
    c = ws.cell(row=tr, column=qty_col, value=total)
    c.font = Font(bold=True)
    c.number_format = '#,##0.##'

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_recap_xlsx(rows: list[dict], filters_label: str = '', meta_note: str = '') -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = TITLES['recap'][:31]
    ws.cell(row=1, column=1, value=safe_cell(TITLES['recap'])).font = Font(bold=True, size=14)
    ws.cell(row=2, column=1, value=safe_cell(filters_label or 'Semua Data')).font = Font(italic=True)
    ws.cell(row=3, column=1, value=safe_cell(meta_note or '')).font = Font(italic=True)

    cols = [
        ('NO', 6), ('KODE ATK', 16), ('NAMA ATK', 32), ('SATUAN', 10), ('STOK AWAL', 13),
        ('PENERIMAAN', 13), ('RETUR', 13), ('PEMAKAIAN', 13), ('HILANG/RUSAK', 14),
        ('PENYESUAIAN OPNAME', 18), ('STOK AKHIR', 13),
    ]
    header_row = 5
    _header(ws, header_row, cols)

    num_keys = ['opening_qty', 'receipt_qty', 'return_qty', 'usage_qty', 'disposal_qty',
                'opname_adjustment_qty', 'closing_qty']
    for idx, r in enumerate(rows, 1):
        rn = header_row + idx
        ws.cell(row=rn, column=1, value=idx)
        ws.cell(row=rn, column=2, value=_s(r.get('inv_code')))
        ws.cell(row=rn, column=3, value=_s(r.get('inv_name')))
        ws.cell(row=rn, column=4, value=_s(r.get('unit_code')))
        for j, k in enumerate(num_keys, 5):
            cell = ws.cell(row=rn, column=j, value=float(r.get(k) or 0))
            cell.number_format = '#,##0.##'

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
