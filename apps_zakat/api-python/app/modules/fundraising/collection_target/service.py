"""Baca Target Penghimpunan (periode + target per produk). Tulis HANYA lewat otorisasi
(`authorization.py`) — tidak ada fungsi tulis langsung di modul ini."""

from __future__ import annotations

from app.modules.fundraising.collection_target.schema import PeriodDetail, PeriodRow, TargetItem
from app.shared.db import fetch_all, fetch_one

# Produk target: tipe C/Z yang detail (isdetail 'T') — legacy FUND011.
PRODUCT_TYPES = ('C', 'Z')
PRODUCT_DETAIL = 'T'


async def list_periods() -> list[PeriodRow]:
    rows = await fetch_all(
        'SELECT periodid AS period_id, periodvalue AS period_year, '
        'periode_code AS period_code, COALESCE(periodamount, 0) AS total_target '
        'FROM fund.colltargetperiod ORDER BY periode_code, periodid'
    )
    return [
        PeriodRow(
            period_id=r['period_id'], period_year=r['period_year'],
            period_code=r['period_code'], total_target=float(r['total_target'] or 0),
        )
        for r in rows
    ]


async def get_period_detail(period_id: int) -> PeriodDetail | None:
    """Header periode + target semua produk C/Z detail (NULL → 0). None bila periode tak ada.

    LEFT JOIN `colltarget` dibatasi per periode (perbaikan bug legacy: join tanpa periodid)."""
    period = await fetch_one(
        'SELECT periodid AS period_id, periodvalue AS period_year, '
        'periode_code AS period_code, COALESCE(periodamount, 0) AS total_target '
        'FROM fund.colltargetperiod WHERE periodid = $1',
        period_id,
    )
    if not period:
        return None
    rows = await fetch_all(
        'SELECT p.productid AS product_id, p.productname AS product_name, '
        'COALESCE(c.targetamount, 0) AS target_amount '
        'FROM transaction.product p '
        'LEFT JOIN fund.colltarget c ON c.productid = p.productid AND c.periodid = $1 '
        'WHERE p.producttype = ANY(CAST($2 AS TEXT[])) AND p.isdetail = $3 '
        'ORDER BY p.productname, p.productid',
        period_id, list(PRODUCT_TYPES), PRODUCT_DETAIL,
    )
    return PeriodDetail(
        period_id=period['period_id'],
        period_year=period['period_year'],
        period_code=period['period_code'],
        total_target=float(period['total_target'] or 0),
        items=[
            TargetItem(
                product_id=r['product_id'], product_name=r['product_name'],
                target_amount=float(r['target_amount'] or 0),
            )
            for r in rows
        ],
    )
