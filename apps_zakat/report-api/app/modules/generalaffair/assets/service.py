"""DWH query service for Fixed Asset List report (`dwh.v_ga_fixed_asset`)."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.shared.db import fetch_all_dwh, fetch_one_dwh, ping_dwh

CAP = 50_000


def _build_where(
    *,
    asset_type_id: int | None = None,
    category: str = 'A',
    register_date_from: str | None = None,
    register_date_to: str | None = None,
    status: str | None = None,
    branch: str | None = None,
) -> tuple[str, list[Any]]:
    conds: list[str] = []
    params: list[Any] = []

    if asset_type_id is not None:
        params.append(asset_type_id)
        conds.append(f"asset_type_id = ${len(params)}")

    cat = (category or 'A').strip().upper()
    if cat in ('T', 'K'):
        params.append(cat)
        conds.append(f"category = ${len(params)}")

    df = date.fromisoformat(register_date_from) if register_date_from else None
    dt = date.fromisoformat(register_date_to) if register_date_to else None
    if df and dt and df > dt:
        raise ValueError('Tanggal register awal tidak boleh lebih besar dari tanggal register akhir')
    if df:
        params.append(df)
        conds.append(f"register_date >= ${len(params)}")
    if dt:
        params.append(dt)
        conds.append(f"register_date <= ${len(params)}")

    if status and status.strip() in ('1', '2'):
        params.append(status.strip())
        conds.append(f"status = ${len(params)}")

    if branch and branch.strip():
        params.append(branch.strip().upper())
        conds.append(f"branch_code = ${len(params)}")

    where = ('WHERE ' + ' AND '.join(conds)) if conds else ''
    return where, params


_SELECT_COLS = """
    deprasset_id,
    register_number,
    asset_name,
    asset_type_id,
    asset_type_name,
    parent_type_code,
    parent_type_name,
    category,
    fund_entity,
    model,
    CAST(register_date AS VARCHAR) AS register_date,
    CAST(init_value AS FLOAT8) AS init_value,
    CAST(depreciation_accum_value AS FLOAT8) AS depreciation_accum_value,
    CAST(book_value AS FLOAT8) AS book_value,
    CAST(depreciation_value AS FLOAT8) AS depreciation_value,
    depreciation_sequence,
    depreciation_state,
    status,
    CAST(retire_date AS VARCHAR) AS retire_date,
    retire_reason,
    description,
    branch_code,
    branch_name
"""


async def list_asset_report(
    *,
    asset_type_id: int | None = None,
    category: str = 'A',
    register_date_from: str | None = None,
    register_date_to: str | None = None,
    status: str | None = None,
    branch: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> dict | None:
    if not await ping_dwh():
        return None

    where, params = _build_where(
        asset_type_id=asset_type_id,
        category=category,
        register_date_from=register_date_from,
        register_date_to=register_date_to,
        status=status,
        branch=branch,
    )

    agg = await fetch_one_dwh(
        f"""
        SELECT
            COUNT(*) AS total_assets,
            CAST(COALESCE(SUM(init_value), 0) AS FLOAT8) AS total_init_value,
            CAST(COALESCE(SUM(depreciation_accum_value), 0) AS FLOAT8) AS total_accum_value,
            CAST(COALESCE(SUM(book_value), 0) AS FLOAT8) AS total_book_value
        FROM dwh.v_ga_fixed_asset
        {where}
        """,
        *params,
    )
    total = int(agg['total_assets']) if agg else 0

    offset = (page - 1) * page_size
    limit_idx = len(params) + 1
    offset_idx = len(params) + 2
    rows = await fetch_all_dwh(
        f"""
        SELECT {_SELECT_COLS}
        FROM dwh.v_ga_fixed_asset
        {where}
        ORDER BY asset_type_name ASC, register_number ASC, deprasset_id ASC
        LIMIT ${limit_idx} OFFSET ${offset_idx}
        """,
        *params,
        page_size,
        offset,
    )

    return {
        'rows': rows,
        'summary': {
            'total_assets': total,
            'total_init_value': float((agg or {}).get('total_init_value') or 0),
            'total_accum_value': float((agg or {}).get('total_accum_value') or 0),
            'total_book_value': float((agg or {}).get('total_book_value') or 0),
        },
        'pagination': {
            'page': page,
            'page_size': page_size,
            'total': total,
            'total_pages': -(-total // page_size) if total else 0,
        },
    }


async def export_asset_report_rows(
    *,
    asset_type_id: int | None = None,
    category: str = 'A',
    register_date_from: str | None = None,
    register_date_to: str | None = None,
    status: str | None = None,
    branch: str | None = None,
) -> list[dict] | None:
    if not await ping_dwh():
        return None

    where, params = _build_where(
        asset_type_id=asset_type_id,
        category=category,
        register_date_from=register_date_from,
        register_date_to=register_date_to,
        status=status,
        branch=branch,
    )
    return await fetch_all_dwh(
        f"""
        SELECT {_SELECT_COLS}
        FROM dwh.v_ga_fixed_asset
        {where}
        ORDER BY asset_type_name ASC, register_number ASC, deprasset_id ASC
        LIMIT {CAP}
        """,
        *params,
    )
