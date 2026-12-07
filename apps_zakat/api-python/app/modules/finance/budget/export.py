"""Export xlsx Inquiry Anggaran: sheet Ringkasan (per pemilik) + Rincian (per item)."""

from __future__ import annotations

import io
from decimal import Decimal
from typing import Any

from app.modules.finance.budget.schema import BudgetOwnerSummaryResponse
from app.shared.xlsx import safe_cell

_IDR_FMT = '#,##0'
_PCT_FMT = '0.0%'


def _ratio(realization: Decimal | float, budget: Decimal | float) -> float | None:
    """Penyerapan sebagai rasio (0.25 = 25%); None bila anggaran 0."""
    b = float(budget or 0)
    return float(realization or 0) / b if b > 0 else None


def build_summary_xlsx(
    summary: BudgetOwnerSummaryResponse,
    items: list[dict[str, Any]],
    branch_label: str = 'Semua cabang',
) -> bytes:
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    head_fill = PatternFill('solid', fgColor='DDE7F0')
    total_fill = PatternFill('solid', fgColor='F4F4F5')
    bold = Font(bold=True)
    top_line = Border(top=Side(style='thin', color='A1A1AA'))

    wb = openpyxl.Workbook()

    def write_sheet(ws, title_rows: list[tuple[str, Any]], headers: list[str], body: list[list[Any]],
                    money_cols: set[int], pct_cols: set[int], total: list[Any] | None, widths: list[int]):
        ws['A1'] = 'Inquiry Anggaran'
        ws['A1'].font = Font(bold=True, size=13)
        r = 2
        for label, value in title_rows:
            ws.cell(row=r, column=1, value=label).font = bold
            ws.cell(row=r, column=2, value=safe_cell(value))
            r += 1
        header_row = r + 1
        for c, h in enumerate(headers, 1):
            cell = ws.cell(row=header_row, column=c, value=h)
            cell.font = bold
            cell.fill = head_fill
            cell.alignment = Alignment(horizontal='right' if c in money_cols | pct_cols else 'left')
        rows = body + ([total] if total else [])
        for i, values in enumerate(rows, header_row + 1):
            is_total = total is not None and i == header_row + len(rows)
            for c, v in enumerate(values, 1):
                cell = ws.cell(row=i, column=c, value=safe_cell(float(v) if isinstance(v, Decimal) else v))
                if c in money_cols:
                    cell.number_format = _IDR_FMT
                elif c in pct_cols:
                    cell.number_format = _PCT_FMT
                if is_total:
                    cell.font = bold
                    cell.fill = total_fill
                    cell.border = top_line
        for c, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(c)].width = w
        ws.freeze_panes = ws.cell(row=header_row + 1, column=1)

    # ── Sheet 1: Ringkasan per pemilik ────────────────────────────────────────
    owners = sorted(summary.rows, key=lambda x: x.total_budget, reverse=True)
    tot_budget = sum((o.total_budget for o in owners), Decimal(0))
    tot_real = sum((o.total_realization for o in owners), Decimal(0))
    ws1 = wb.active
    ws1.title = 'Ringkasan'
    write_sheet(
        ws1,
        [('Tahun', summary.period_value), ('Cabang', branch_label)],
        ['No', 'Pemilik Anggaran', 'Anggaran', 'Realisasi', 'Sisa', 'Penyerapan'],
        [
            [i, o.owner_name.strip(), o.total_budget, o.total_realization, o.remaining,
             _ratio(o.total_realization, o.total_budget)]
            for i, o in enumerate(owners, 1)
        ],
        money_cols={3, 4, 5},
        pct_cols={6},
        total=['', 'Total', tot_budget, tot_real, tot_budget - tot_real, _ratio(tot_real, tot_budget)],
        widths=[6, 40, 20, 20, 20, 12],
    )

    # ── Sheet 2: Rincian per item ─────────────────────────────────────────────
    ws2 = wb.create_sheet('Rincian')
    write_sheet(
        ws2,
        [('Tahun', summary.period_value), ('Cabang', branch_label)],
        ['No', 'Pemilik Anggaran', 'Kode', 'Kelompok Kegiatan', 'Rincian Kebutuhan',
         'Anggaran', 'Realisasi', 'Sisa', 'Penyerapan'],
        [
            [i, it.get('owner_name') or '', it.get('budget_code') or '', it.get('item_group') or '',
             it.get('item_name') or '', it['amount'], it['realization'],
             it['amount'] - it['realization'], _ratio(it['realization'], it['amount'])]
            for i, it in enumerate(items, 1)
        ],
        money_cols={6, 7, 8},
        pct_cols={9},
        total=None,
        widths=[6, 32, 12, 32, 40, 18, 18, 18, 12],
    )

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
