from __future__ import annotations
import io
from .schema import HistoryResult
from app.shared.xlsx import safe_cell

_IDR = '{:,.0f}'


def _lpj_text(row) -> str:
    if row.transaction_code == 'CA':
        if row.settlement_transaction_no:
            return f'Sudah LPJ: {row.settlement_transaction_no} ({row.settlement_date or ""})'
        if row.pending_settlement_status:
            return f'LPJ menunggu otorisasi (diajukan {row.pending_settlement_submitted_at or ""})'
        return 'Belum LPJ'
    if row.source_transaction_no:
        return f'LPJ atas {row.source_transaction_no}'
    return ''


def build_xlsx(result: HistoryResult, begin: str, end: str) -> bytes:
    try:
        import openpyxl
        from openpyxl.styles import Alignment, Font, PatternFill
    except ImportError:
        raise RuntimeError('openpyxl not installed')

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Riwayat Uang Muka'

    def bold(cell):
        cell.font = Font(bold=True)

    period = begin if begin == end else f'{begin} s/d {end}'
    ws['A1'] = 'Rekening'
    ws['B1'] = safe_cell(f'{result.account_no} — {result.account_name}')
    bold(ws['A1'])
    ws['A2'] = 'Periode'
    ws['B2'] = safe_cell(period)
    bold(ws['A2'])
    ws['A3'] = 'Saldo Awal'
    ws['B3'] = safe_cell(result.beginning_balance)
    bold(ws['A3'])

    headers = ['Tanggal', 'Kode Transaksi', 'No. Transaksi', 'Debet', 'Kredit', 'Saldo', 'Keterangan', 'Ref', 'Inputer', 'Status', 'LPJ']
    header_row = 5
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=header_row, column=col, value=safe_cell(h))
        cell.font = Font(bold=True)
        fill = PatternFill('solid', fgColor='DDEEFF')
        cell.fill = fill

    for i, row in enumerate(result.rows, header_row + 1):
        ws.cell(row=i, column=1,  value=safe_cell(row.actual_date))
        ws.cell(row=i, column=2,  value=safe_cell(row.transaction_code or ''))
        ws.cell(row=i, column=3,  value=safe_cell(row.transaction_no or ''))
        ws.cell(row=i, column=4,  value=safe_cell(row.debet if row.debet else None))
        ws.cell(row=i, column=5,  value=safe_cell(row.kredit if row.kredit else None))
        ws.cell(row=i, column=6,  value=safe_cell(row.running_balance))
        ws.cell(row=i, column=7,  value=safe_cell(row.description or ''))
        ws.cell(row=i, column=8,  value=safe_cell(row.reference_no or ''))
        ws.cell(row=i, column=9,  value=safe_cell(row.inputer or ''))
        ws.cell(row=i, column=10, value=safe_cell(row.auth_status))
        ws.cell(row=i, column=11, value=safe_cell(_lpj_text(row)))

    footer_row = header_row + len(result.rows) + 2
    ws.cell(row=footer_row, column=1, value='Total').font = Font(bold=True)
    ws.cell(row=footer_row, column=4, value=safe_cell(result.total_debet)).font = Font(bold=True)
    ws.cell(row=footer_row, column=5, value=safe_cell(result.total_kredit)).font = Font(bold=True)
    ws.cell(row=footer_row, column=6, value=safe_cell(result.ending_balance)).font = Font(bold=True)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
