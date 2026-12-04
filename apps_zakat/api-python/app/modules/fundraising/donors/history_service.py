"""Histori transaksi per donatur (`fDonaturTransHistory`) — laporan operasional.

Perbedaan disengaja dari legacy: transaksi difilter ke cabang user single-branch
(`scope_branch`), legacy tanpa filter cabang/otorisasi."""

from __future__ import annotations

import io
from datetime import date

from app.modules.fundraising.donors.extras_common import ServiceError
from app.shared.db import fetch_all, fetch_one
from app.shared.xlsx import safe_cell

MAX_EXPORT_ROWS = 20000
# fund_entity yang dikeluarkan dari total periode (aturan cetak legacy).
_EXCLUDED_ENTITIES = (4, 5)

_BASE_FROM = """
    FROM transaction.accounttransactionitem ati
    JOIN transaction.transactionitem ti ON ti.transactionitemid = ati.transactionitemid
    JOIN transaction.transaction t ON t.transactionid = ti.transactionid
"""


def parse_period(begin: str, end: str) -> tuple[date, date]:
    try:
        b, e = date.fromisoformat(begin), date.fromisoformat(end)
    except ValueError:
        raise ServiceError(422, "VALIDATION_ERROR", "Format tanggal harus YYYY-MM-DD")
    if b > e:
        raise ServiceError(422, "VALIDATION_ERROR", "Tanggal awal tidak boleh lebih besar dari tanggal akhir")
    return b, e


def _branch(params: list, scope_branch: str | None) -> str:
    if not scope_branch:
        return ""
    params.append(scope_branch)
    return f" AND TRIM(t.branchcode) = ${len(params)}"


async def get_donor_header(donor_id: int, scope_branch: str | None = None) -> dict | None:
    params: list = [donor_id]
    sql = """
        SELECT d.donorid AS donor_id, d.donorno AS donor_no, d.donorname AS donor_name,
               d.donortype AS donor_type, d.npwz AS npwz, d.npwp AS npwp,
               CONCAT_WS(', ', NULLIF(d.addressstreet, ''), NULLIF(d.addresskelurahan, ''),
                         NULLIF(d.addresskecamatan, ''), NULLIF(d.addresscity, '')) AS address
        FROM fund.donor d WHERE d.donorid = $1
    """
    if scope_branch:
        params.append(scope_branch)
        sql += " AND TRIM(d.branchcode) = $2"
    row = await fetch_one(sql, *params)
    return dict(row) if row else None


async def search_donors(q: str, scope_branch: str | None, limit: int = 20) -> list[dict]:
    """Pencarian donor ringan (donor_no / nama) untuk SearchSelect. Min. 2 karakter."""
    q = (q or "").strip()
    if len(q) < 2:
        return []
    params: list = [f"%{q}%"]
    sql = """
        SELECT donorid AS donor_id, donorno AS donor_no, donorname AS donor_name,
               donortype AS donor_type, status AS status
        FROM fund.donor
        WHERE (donorno ILIKE $1 OR donorname ILIKE $1)
    """
    if scope_branch:
        params.append(scope_branch)
        sql += f" AND TRIM(branchcode) = ${len(params)}"
    params.append(max(1, min(limit, 50)))
    sql += f" ORDER BY donorname, donorid LIMIT ${len(params)}"
    return [dict(r) for r in await fetch_all(sql, *params)]


async def list_transactions(
    donor_id: int, begin: str, end: str, page: int, page_size: int, scope_branch: str | None,
) -> dict:
    b, e = parse_period(begin, end)
    page = max(1, page)
    page_size = max(1, min(200, page_size))

    params: list = [donor_id, b, e]
    where = (
        " WHERE ati.donorid = $1 AND t.actualdate >= $2 "
        "AND t.actualdate < CAST($3 AS date) + 1"
    ) + _branch(params, scope_branch)

    total = int((await fetch_one(f"SELECT CAST(COUNT(*) AS INTEGER) AS c {_BASE_FROM} {where}", *params) or {}).get("c", 0))
    rows = await fetch_all(
        f"""
        SELECT ti.transactionitemid AS transaction_item_id, t.transactionid AS transaction_id,
               t.transactionno AS transaction_no,
               to_char(t.actualdate, 'YYYY-MM-DD') AS actual_date,
               t.transactioncode AS transaction_code, t.branchcode AS branch_code,
               ti.mutationtype AS mutation_type, CAST(ti.amount AS float) AS amount,
               ati.fundentity AS fund_entity, t.referenceno AS reference_no,
               ti.description AS description, t.inputer AS inputer
        {_BASE_FROM} {where}
        ORDER BY t.actualdate, ti.transactionitemid
        LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}
        """,
        *params, page_size, (page - 1) * page_size,
    )
    period_total = await _sum(donor_id, scope_branch, period=(b, e))
    grand_total = await _sum(donor_id, scope_branch, period=None)
    return {
        "rows": [dict(r) for r in rows],
        "pagination": {
            "page": page, "limit": page_size, "total": total,
            "total_pages": (total + page_size - 1) // page_size if total else 0,
        },
        "summary": {"period_total": period_total, "grand_total": grand_total},
    }


async def _sum(donor_id: int, scope_branch: str | None, period: tuple[date, date] | None) -> float:
    """period_total: mutasi 'C' & fund_entity ∉ (4,5) dalam periode.
    grand_total: seluruh mutasi 'C' donor (tanpa batas periode)."""
    params: list = [donor_id]
    where = " WHERE ati.donorid = $1 AND ti.mutationtype = 'C'"
    if period:
        params += [period[0], period[1]]
        where += (
            " AND t.actualdate >= $2 AND t.actualdate < CAST($3 AS date) + 1"
            " AND COALESCE(ati.fundentity, 0) NOT IN (4, 5)"
        )
    where += _branch(params, scope_branch)
    row = await fetch_one(f"SELECT CAST(COALESCE(SUM(ti.amount), 0) AS float) AS s {_BASE_FROM} {where}", *params)
    return float((row or {}).get("s") or 0)


async def export_rows(donor_id: int, begin: str, end: str, scope_branch: str | None) -> list[dict]:
    b, e = parse_period(begin, end)
    params: list = [donor_id, b, e]
    where = (
        " WHERE ati.donorid = $1 AND t.actualdate >= $2 "
        "AND t.actualdate < CAST($3 AS date) + 1"
    ) + _branch(params, scope_branch)
    rows = await fetch_all(
        f"""
        SELECT to_char(t.actualdate, 'DD-MM-YYYY') AS actual_date, CAST(ti.amount AS float) AS amount,
               ti.mutationtype AS mutation_type, ti.description AS description,
               t.transactionno AS transaction_no
        {_BASE_FROM} {where}
        ORDER BY t.actualdate, ti.transactionitemid
        LIMIT {MAX_EXPORT_ROWS}
        """,
        *params,
    )
    return [dict(r) for r in rows]


def build_xlsx(donor: dict, begin: str, end: str, rows: list[dict]) -> bytes:
    import openpyxl
    from openpyxl.styles import Font

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Histori Donatur"
    bold = Font(bold=True)
    ws["A1"], ws["B1"] = "No Donatur", safe_cell(donor.get("donor_no") or "")
    ws["A2"], ws["B2"] = "Nama", safe_cell(donor.get("donor_name") or "")
    ws["A3"], ws["B3"] = "Periode", safe_cell(f"{begin} s/d {end}")
    for c in ("A1", "A2", "A3"):
        ws[c].font = bold
    headers = ["No", "Tanggal", "Jumlah", "Mutasi", "Keterangan", "No Transaksi"]
    for col, h in enumerate(headers, 1):
        ws.cell(row=5, column=col, value=h).font = bold
    for n, r in enumerate(rows, 1):
        ws.cell(row=5 + n, column=1, value=n)
        ws.cell(row=5 + n, column=2, value=safe_cell(r["actual_date"]))
        ws.cell(row=5 + n, column=3, value=r["amount"])
        ws.cell(row=5 + n, column=4, value=safe_cell(r["mutation_type"] or ""))
        ws.cell(row=5 + n, column=5, value=safe_cell(r["description"] or ""))
        ws.cell(row=5 + n, column=6, value=safe_cell(r["transaction_no"] or ""))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
