"""DWH query service untuk 5 laporan ATK (`dwh.v_ga_atk_*`).

4 laporan transaksi (penerimaan/retur/pemakaian/hilang-rusak) membaca view per-jenis;
rekap membaca `dwh.v_ga_atk_mutation` dengan SATU query agregasi (tanpa N+1).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from app.shared.db import fetch_all_dwh, ping_dwh

CAP = 50_000

# jenis laporan -> (view, apakah punya kolom po_number/receive_by)
TX_REPORTS: dict[str, tuple[str, bool]] = {
    'receipt': ('dwh.v_ga_atk_receipt', True),
    'return': ('dwh.v_ga_atk_return', False),
    'usage': ('dwh.v_ga_atk_usage', False),
    'disposal': ('dwh.v_ga_atk_disposal', False),
}

_TX_COLS_BASE = """
    transaction_id,
    transaction_item_id,
    transaction_no,
    CAST(transaction_date AS VARCHAR) AS transaction_date,
    branch_code,
    {extra}
    inv_id,
    inv_code,
    inv_name,
    unit_code,
    CAST(qty AS FLOAT8) AS qty,
    item_description,
    tx_description,
    input_user
"""
_TX_ORDER = "ORDER BY transaction_date ASC, transaction_id ASC, transaction_item_id ASC"


def _validate_range(date_from: date, date_to: date) -> None:
    if date_from > date_to:
        raise ValueError('Tanggal awal tidak boleh lebih besar dari tanggal akhir')


def _norm_branch(branch: str | None) -> str | None:
    b = (branch or '').strip().upper()
    return b or None


def _escape_like(s: str) -> str:
    return s.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def _tx_query(
    kind: str,
    date_from: date,
    date_to: date,
    inv_id: int | None,
    branch: str | None,
) -> tuple[str, list[Any]]:
    view, has_po = TX_REPORTS[kind]  # KeyError bila kind tidak dikenal (whitelist)
    _validate_range(date_from, date_to)
    params: list[Any] = [date_from, date_to]
    conds = ['transaction_date >= $1', 'transaction_date <= $2']
    if inv_id is not None:
        params.append(inv_id)
        conds.append(f'inv_id = ${len(params)}')
    b = _norm_branch(branch)
    if b:
        params.append(b)
        conds.append(f'branch_code = ${len(params)}')
    extra = 'po_number,\n    receive_by,' if has_po else ''
    cols = _TX_COLS_BASE.format(extra=extra)
    sql = f"SELECT {cols}, COUNT(*) OVER() AS _total FROM {view} WHERE {' AND '.join(conds)} {_TX_ORDER}"
    return sql, params


def _pagination(page: int, page_size: int, total: int) -> dict:
    return {
        'page': page,
        'page_size': page_size,
        'total': total,
        'total_pages': -(-total // page_size) if total else 0,
    }


def _strip_total(rows: list[dict]) -> tuple[list[dict], int]:
    total = int(rows[0]['_total']) if rows else 0
    return [{k: v for k, v in r.items() if k != '_total'} for r in rows], total


async def list_tx_report(
    kind: str,
    *,
    date_from: date,
    date_to: date,
    inv_id: int | None = None,
    branch: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> dict | None:
    sql, params = _tx_query(kind, date_from, date_to, inv_id, branch)
    if not await ping_dwh():
        return None
    n = len(params)
    paged = f'{sql} LIMIT ${n + 1} OFFSET ${n + 2}'
    rows = await fetch_all_dwh(paged, *params, page_size, (page - 1) * page_size)
    rows, total = _strip_total(rows)
    if not rows and page > 1:
        # halaman di luar jangkauan: ambil total dari halaman pertama
        first = await fetch_all_dwh(paged, *params, 1, 0)
        _, total = _strip_total(first)
    return {'rows': rows, 'pagination': _pagination(page, page_size, total)}


async def export_tx_report_rows(
    kind: str,
    *,
    date_from: date,
    date_to: date,
    inv_id: int | None = None,
    branch: str | None = None,
) -> list[dict] | None:
    sql, params = _tx_query(kind, date_from, date_to, inv_id, branch)
    if not await ping_dwh():
        return None
    rows = await fetch_all_dwh(f'{sql} LIMIT {CAP + 1}', *params)
    if len(rows) > CAP:
        raise ValueError(f'Data melebihi batas export {CAP:,} baris — persempit filter')
    rows, _ = _strip_total(rows)
    return rows


# ── Rekap ────────────────────────────────────────────────────────────────────
#
# Model (per item per cabang), urutan kejadian = (transaction_date, transaction_id):
#   level(t) = qty opname (S) terakhir sebelum t + Σ mutasi bertanda SETELAH opname tsb.
#   - opening  = level pada akhir (date_from - 1)
#   - closing  = level pada akhir date_to
#   - R/T/U/D  = Σ qty per jenis dalam [date_from, date_to]   (R = penerimaan, T = retur — TIDAK tertukar)
#   - opname_adjustment = closing - (opening + R - T - U - D) → selisih akibat opname dalam periode
# Mutasi di hari opname dengan transaction_id < id opname sudah tercermin di qty opname,
# sehingga TIDAK dihitung lagi (batas transaction_id > opname_tx_id) → tanpa double-count.

_RECAP_BASE = """
WITH base AS (
    SELECT inv_id, inv_code, inv_name, unit_code, branch_code, transaction_id,
           transaction_date, inv_trans_type, qty,
           CASE inv_trans_type WHEN 'R' THEN qty WHEN 'T' THEN -qty
                               WHEN 'U' THEN -qty WHEN 'D' THEN -qty ELSE 0 END AS signed
      FROM dwh.v_ga_atk_mutation
     WHERE transaction_date <= $2
       AND inv_trans_type IN ('R', 'T', 'U', 'D', 'S')
       {filters}
),
ob AS (
    SELECT DISTINCT ON (inv_id, branch_code)
           inv_id, branch_code, transaction_date AS od, transaction_id AS oid, qty AS oqty
      FROM base
     WHERE inv_trans_type = 'S' AND transaction_date < $1
     ORDER BY inv_id, branch_code, transaction_date DESC, transaction_id DESC
),
oc AS (
    SELECT DISTINCT ON (inv_id, branch_code)
           inv_id, branch_code, transaction_date AS od, transaction_id AS oid, qty AS oqty
      FROM base
     WHERE inv_trans_type = 'S'
     ORDER BY inv_id, branch_code, transaction_date DESC, transaction_id DESC
),
per_branch AS (
    SELECT b.inv_id, b.branch_code,
           MAX(b.inv_code) AS inv_code, MAX(b.inv_name) AS inv_name, MAX(b.unit_code) AS unit_code,
           COALESCE(MAX(ob.oqty), 0) + COALESCE(SUM(b.signed) FILTER (
               WHERE b.inv_trans_type <> 'S' AND b.transaction_date < $1
                 AND (ob.od IS NULL OR (b.transaction_date, b.transaction_id) > (ob.od, ob.oid))
           ), 0) AS opening_qty,
           COALESCE(SUM(b.qty) FILTER (WHERE b.inv_trans_type = 'R' AND b.transaction_date >= $1), 0) AS receipt_qty,
           COALESCE(SUM(b.qty) FILTER (WHERE b.inv_trans_type = 'T' AND b.transaction_date >= $1), 0) AS return_qty,
           COALESCE(SUM(b.qty) FILTER (WHERE b.inv_trans_type = 'U' AND b.transaction_date >= $1), 0) AS usage_qty,
           COALESCE(SUM(b.qty) FILTER (WHERE b.inv_trans_type = 'D' AND b.transaction_date >= $1), 0) AS disposal_qty,
           COALESCE(MAX(oc.oqty), 0) + COALESCE(SUM(b.signed) FILTER (
               WHERE b.inv_trans_type <> 'S'
                 AND (oc.od IS NULL OR (b.transaction_date, b.transaction_id) > (oc.od, oc.oid))
           ), 0) AS closing_qty
      FROM base b
      LEFT JOIN ob ON ob.inv_id = b.inv_id AND ob.branch_code = b.branch_code
      LEFT JOIN oc ON oc.inv_id = b.inv_id AND oc.branch_code = b.branch_code
     GROUP BY b.inv_id, b.branch_code
)
"""

_RECAP_SELECT = """
SELECT inv_id, MAX(inv_code) AS inv_code, MAX(inv_name) AS inv_name, MAX(unit_code) AS unit_code,
       CAST(SUM(opening_qty) AS FLOAT8) AS opening_qty,
       CAST(SUM(receipt_qty) AS FLOAT8) AS receipt_qty,
       CAST(SUM(return_qty) AS FLOAT8) AS return_qty,
       CAST(SUM(usage_qty) AS FLOAT8) AS usage_qty,
       CAST(SUM(disposal_qty) AS FLOAT8) AS disposal_qty,
       CAST(SUM(closing_qty) AS FLOAT8) AS closing_qty,
       CAST(SUM(closing_qty - opening_qty - receipt_qty + return_qty + usage_qty + disposal_qty) AS FLOAT8)
           AS opname_adjustment_qty,
       COUNT(*) OVER() AS _total
  FROM per_branch
 GROUP BY inv_id
 ORDER BY MAX(inv_code) ASC, inv_id ASC
"""


def _recap_query(
    date_from: date, date_to: date, search: str | None, branch: str | None
) -> tuple[str, list[Any]]:
    _validate_range(date_from, date_to)
    params: list[Any] = [date_from, date_to]
    filters = ''
    b = _norm_branch(branch)
    if b:
        params.append(b)
        filters += f' AND branch_code = ${len(params)}'
    s = (search or '').strip()
    if s:
        params.append(f'%{_escape_like(s)}%')
        i = len(params)
        filters += f" AND (inv_code ILIKE ${i} ESCAPE '\\' OR inv_name ILIKE ${i} ESCAPE '\\')"
    return _RECAP_BASE.format(filters=filters) + _RECAP_SELECT, params


def _recap_meta_sql(branch: str | None) -> str:
    cond = ' AND branch_code = $3' if _norm_branch(branch) else ''
    return f"""
    SELECT
      CAST(MAX(transaction_date) FILTER (WHERE transaction_date < $1) AS VARCHAR) AS ref_before,
      COUNT(DISTINCT transaction_id) FILTER (WHERE transaction_date >= $1) AS in_period_count,
      CAST(MIN(transaction_date) FILTER (WHERE transaction_date >= $1) AS VARCHAR) AS in_period_first,
      CAST(MAX(transaction_date) FILTER (WHERE transaction_date >= $1) AS VARCHAR) AS in_period_last
    FROM dwh.v_ga_atk_mutation
    WHERE inv_trans_type = 'S' AND transaction_date <= $2{cond}
    """


def _dmy(iso: str | None) -> str:
    if not iso:
        return ''
    p = str(iso)[:10].split('-')
    return f'{p[2]}-{p[1]}-{p[0]}' if len(p) == 3 else str(iso)


def build_meta_note(meta: dict | None, date_from: date, date_to: date) -> tuple[str, str | None]:
    """Susun `meta_note` + `effective_from` (tanggal opname acuan stok awal, ISO; None = dari nol)."""
    meta = meta or {}
    ref = meta.get('ref_before')
    n_in = int(meta.get('in_period_count') or 0)
    parts: list[str] = []
    if ref:
        parts.append(f'Stok awal mengacu pada Stock Opname terakhir tanggal {_dmy(ref)}.')
    else:
        parts.append('Tidak ada Stock Opname sebelum periode; stok awal dihitung dari seluruh mutasi (mulai 0).')
    if n_in:
        first, last = meta.get('in_period_first'), meta.get('in_period_last')
        rng = _dmy(first) if first == last else f'{_dmy(first)} s/d {_dmy(last)}'
        parts.append(
            f'Terdapat {n_in} Stock Opname dalam periode ({rng}); stok akhir mengacu pada opname terakhir '
            'dan selisihnya ditampilkan pada kolom penyesuaian opname.'
        )
    return ' '.join(parts), ref


async def list_recap(
    *,
    date_from: date,
    date_to: date,
    search: str | None = None,
    branch: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> dict | None:
    sql, params = _recap_query(date_from, date_to, search, branch)
    if not await ping_dwh():
        return None
    n = len(params)
    paged = f'{sql} LIMIT ${n + 1} OFFSET ${n + 2}'
    rows = await fetch_all_dwh(paged, *params, page_size, (page - 1) * page_size)
    rows, total = _strip_total(rows)
    if not rows and page > 1:
        first = await fetch_all_dwh(paged, *params, 1, 0)
        _, total = _strip_total(first)
    meta_params: list[Any] = [date_from, date_to]
    if _norm_branch(branch):
        meta_params.append(_norm_branch(branch))
    meta_rows = await fetch_all_dwh(_recap_meta_sql(branch), *meta_params)
    note, eff = build_meta_note(meta_rows[0] if meta_rows else None, date_from, date_to)
    return {
        'rows': rows,
        'pagination': _pagination(page, page_size, total),
        'meta_note': note,
        'effective_from': eff,
    }


async def export_recap_rows(
    *,
    date_from: date,
    date_to: date,
    search: str | None = None,
    branch: str | None = None,
) -> tuple[list[dict], str] | None:
    sql, params = _recap_query(date_from, date_to, search, branch)
    if not await ping_dwh():
        return None
    rows = await fetch_all_dwh(f'{sql} LIMIT {CAP + 1}', *params)
    if len(rows) > CAP:
        raise ValueError(f'Data melebihi batas export {CAP:,} baris — persempit filter')
    rows, _ = _strip_total(rows)
    meta_params: list[Any] = [date_from, date_to]
    if _norm_branch(branch):
        meta_params.append(_norm_branch(branch))
    meta_rows = await fetch_all_dwh(_recap_meta_sql(branch), *meta_params)
    note, _ = build_meta_note(meta_rows[0] if meta_rows else None, date_from, date_to)
    return rows, note
