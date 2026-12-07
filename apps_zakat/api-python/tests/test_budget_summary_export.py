"""build_summary_xlsx — sheet Ringkasan + Rincian Inquiry Anggaran."""

from __future__ import annotations

import io
from decimal import Decimal

import openpyxl

from app.modules.finance.budget.export import build_summary_xlsx
from app.modules.finance.budget.schema import BudgetOwnerSummaryResponse, BudgetOwnerSummaryRow


def _owner(i: int, name: str, budget: str, real: str) -> BudgetOwnerSummaryRow:
    b, r = Decimal(budget), Decimal(real)
    return BudgetOwnerSummaryRow(owner_id=i, owner_name=name, total_budget=b, total_realization=r, remaining=b - r)


def _load(data: bytes):
    return openpyxl.load_workbook(io.BytesIO(data))


def test_summary_sheet_sorted_by_budget_with_total_and_ratio():
    summary = BudgetOwnerSummaryResponse(
        period_id=1,
        period_value=2026,
        rows=[_owner(1, ' KECIL', '100', '50'), _owner(2, 'BESAR', '1000', '0'), _owner(3, 'NOL', '0', '0')],
    )
    wb = _load(build_summary_xlsx(summary, [], 'Cabang 001'))
    ws = wb['Ringkasan']
    rows = list(ws.iter_rows(values_only=True))
    assert rows[1][:2] == ('Tahun', 2026)
    assert rows[2][:2] == ('Cabang', 'Cabang 001')
    body = rows[5:8]
    assert [r[1] for r in body] == ['BESAR', 'KECIL', 'NOL']  # urut anggaran terbesar, nama di-trim
    assert body[1][5] == 0.5
    assert body[2][5] is None  # anggaran 0 → penyerapan kosong, bukan ZeroDivisionError
    total = rows[8]
    assert total[1] == 'Total'
    assert total[2:5] == (1100, 50, 1050)
    assert ws.cell(row=7, column=6).number_format == '0.0%'


def test_detail_sheet_rows_and_formula_injection_guard():
    summary = BudgetOwnerSummaryResponse(period_id=1, period_value=2026, rows=[])
    items = [
        {'owner_name': 'IT', 'budget_code': '0101', 'item_group': 'Server', 'item_name': '=HYPERLINK("x")',
         'amount': Decimal('200'), 'realization': Decimal('50')},
    ]
    wb = _load(build_summary_xlsx(summary, items))
    rows = list(wb['Rincian'].iter_rows(values_only=True))
    assert rows[2][:2] == ('Cabang', 'Semua cabang')
    row = rows[5]
    assert row[:4] == (1, 'IT', '0101', 'Server')
    assert row[4] == '\'=HYPERLINK("x")'
    assert row[5:9] == (200, 50, 150, 0.25)
