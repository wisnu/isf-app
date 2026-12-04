from __future__ import annotations

from datetime import date, datetime, timezone
from fastapi import HTTPException

from app.modules.fundraising.donation_confirm_schema import (
    DonationTransactionListResponse,
    DonationTransactionRow,
    Pagination,
)
from app.shared.actor import require_actor
from app.shared.db import fetch_all, fetch_one, get_pool


# ── List Transactions ─────────────────────────────────────────────────────────

async def list_transactions(
    begin_date: str,  # ISO YYYY-MM-DD
    end_date: str,    # ISO YYYY-MM-DD
    branch_code: str | None = None,
    is_all_branch: bool = False,
    search_category: int | None = None,  # 1=donor_no, 2=donor_name
    search_text: str | None = None,
    amount_from: float | None = None,
    amount_to: float | None = None,
    description: str | None = None,
    limit: int = 25,
    page: int = 1,
    scope_branch: str | None = None,
) -> DonationTransactionListResponse:
    """
    List donation transactions with DISCRIMINATOR:
    - mutationtype = 'C' (donation)
    - transactioncode IN ('SD001', 'SD002')

    Branch (S1):
    - `scope_branch` terisi (BFF, user single-branch) → selalu difilter ke cabang itu;
      `branch_code` / `is_all_branch` dari client diabaikan.
    - tanpa `scope_branch` (all-access) → filter opsional `branch_code` kecuali
      `is_all_branch`.
    """
    page = max(1, page)
    limit = max(1, min(500, limit))

    conds: list[str] = []
    params: list = []

    # DISCRIMINATOR — wajib ada
    conds.append("d2.mutationtype = 'C'")
    conds.append("a.transactioncode IN ('SD001', 'SD002')")

    # Date range — pass as datetime.date so asyncpg binds correctly
    params.append(date.fromisoformat(begin_date))
    params.append(date.fromisoformat(end_date))
    conds.append("CAST(a.actualdate AS DATE) BETWEEN $1 AND $2")

    # Branch: scope dari session (BFF) menang atas filter client.
    effective_branch = scope_branch or (None if is_all_branch else branch_code)
    if effective_branch:
        params.append(effective_branch)
        conds.append(f"a.branchcode = ${len(params)}")

    # Search by donor_no or donor_name
    if search_text and search_text.strip():
        search_pattern = f"%{search_text.strip()}%"
        params.append(search_pattern)
        param_idx = len(params)
        if search_category == 1:
            # Search by donor_no
            conds.append(f"ati.donorid ILIKE ${param_idx}")
        elif search_category == 2:
            # Search by donor_name
            conds.append(f"d.donorname ILIKE ${param_idx}")

    # Amount range
    if amount_from is not None:
        params.append(amount_from)
        conds.append(f"d2.amount >= ${len(params)}")
    if amount_to is not None:
        params.append(amount_to)
        conds.append(f"d2.amount <= ${len(params)}")

    # Description
    if description and description.strip():
        search_desc = f"%{description.strip()}%"
        params.append(search_desc)
        conds.append(f"a.description ILIKE ${len(params)}")

    where_clause = "WHERE " + " AND ".join(conds) if conds else ""

    # Count total
    count_query = f"""
        SELECT CAST(COUNT(*) AS INTEGER) AS c
        FROM transaction.accounttransactionitem ati
        JOIN transaction.transactionitem d2 ON ati.transactionitemid = d2.transactionitemid
        JOIN transaction.transaction a ON d2.transactionid = a.transactionid
        LEFT JOIN fund.donor d ON ati.donorid = d.donorid
        {where_clause}
    """
    count_row = await fetch_one(count_query, *params)
    total = int((count_row or {}).get("c", 0))

    # Fetch rows
    limit_param = len(params) + 1
    offset_param = len(params) + 2

    rows_query = f"""
        SELECT
            a.transactionid AS transaction_id,
            a.transactionno AS transaction_no,
            CAST(a.actualdate AS TEXT) AS actual_date,
            CAST(ati.donorid AS TEXT) AS donor_no,
            d.donorname AS donor_name,
            d2.amount AS amount,
            a.description AS description,
            a.branchcode AS branch_code,
            c.nama_cabang AS branch_name,
            fa_ch.accountname AS channel_name,
            a.channelaccountno AS channel_code,
            fa_pr.accountname AS product_name,
            a.authstatus AS auth_status,
            a.isposted AS is_posted,
            d2.transactionitemid AS transaction_item_id
        FROM transaction.accounttransactionitem ati
        JOIN transaction.transactionitem d2 ON ati.transactionitemid = d2.transactionitemid
        JOIN transaction.transaction a ON d2.transactionid = a.transactionid
        LEFT JOIN fund.donor d ON ati.donorid = d.donorid
        LEFT JOIN transaction.financialaccount fa_ch ON a.channelaccountno = fa_ch.accountno
        LEFT JOIN transaction.financialaccount fa_pr ON ati.accountno = fa_pr.accountno
        LEFT JOIN enterprise.cabang c ON a.branchcode = c.kode_cabang
        {where_clause}
        ORDER BY a.actualdate DESC, a.transactionid DESC
        LIMIT ${limit_param} OFFSET ${offset_param}
    """
    rows = await fetch_all(rows_query, *(params + [limit, (page - 1) * limit]))

    total_pages = (total + limit - 1) // limit if total else 0

    return DonationTransactionListResponse(
        rows=[
            DonationTransactionRow(
                transaction_id=r["transaction_id"],
                transaction_no=r["transaction_no"],
                actual_date=r["actual_date"][:10] if r["actual_date"] else None,
                donor_no=r["donor_no"],
                donor_name=r["donor_name"],
                amount=float(r["amount"]) if r["amount"] else 0.0,
                description=r["description"],
                branch_code=r["branch_code"],
                branch_name=r["branch_name"],
                channel_name=r["channel_name"],
                channel_code=r["channel_code"],
                product_name=r["product_name"],
                auth_status=r["auth_status"],
                is_posted=r["is_posted"],
                transaction_item_id=r["transaction_item_id"],
            )
            for r in rows
        ],
        pagination=Pagination(page=page, limit=limit, total=total, total_pages=total_pages),
    )


# ── Delete Transaction ────────────────────────────────────────────────────────

async def delete_transaction(
    transaction_id: int,
    user_branch_code: str | None = None,
    user_branch_access: str | None = None,
    user_roles: list[str] | None = None,
    scope_branch: str | None = None,
    user_id: str | None = None,
) -> None:
    """
    Hapus transaksi DONASI yang belum terkonfirmasi (cascade transaction,
    transactionitem, accounttransactionitem) + catat transhistoryofchanges.

    Semua dalam SATU transaksi dengan `SELECT ... FOR UPDATE`:
    - Diskriminator sama dengan list: transactioncode IN (SD001, SD002) dan ada item
      mutationtype='C'. Bukan donasi → 404.
    - Cabang: `scope_branch` (BFF) atau, bila user bukan all-access, `user_branch_code`.
      User non-all tanpa cabang → 403 (tidak dilewati diam-diam). Di luar cabang → 404.
    - authstatus='A' atau isposted='T' → 409 (jurnal & saldo tidak dibalik di sini;
      pembatalan lewat Histori Transaksi).
    - authstatus='T' butuh role SPVFUND.
    """
    actor = require_actor(user_id, "user_id")
    roles = user_roles or []

    branch_filter = (scope_branch or "").strip() or None
    if branch_filter is None and user_branch_access != "all":
        branch_filter = (user_branch_code or "").strip() or None
        if branch_filter is None:
            raise HTTPException(status_code=403, detail="Cabang pengguna tidak diketahui")

    async with get_pool().acquire() as conn:
        async with conn.transaction():
            params: list = [transaction_id]
            branch_sql = ""
            if branch_filter:
                params.append(branch_filter)
                branch_sql = "AND TRIM(t.branchcode) = $2"
            row = await conn.fetchrow(
                f"""
                SELECT t.transactionid, t.transactionno, t.branchcode,
                       t.authstatus, t.isposted
                FROM transaction.transaction t
                WHERE t.transactionid = $1
                  AND t.transactioncode IN ('SD001', 'SD002')
                  AND EXISTS (
                      SELECT 1 FROM transaction.transactionitem d2
                      WHERE d2.transactionid = t.transactionid
                        AND d2.mutationtype = 'C'
                  )
                  {branch_sql}
                FOR UPDATE OF t
                """,
                *params,
            )
            if not row:
                raise HTTPException(status_code=404, detail="Transaksi tidak ditemukan")

            auth_status = row["authstatus"] or "F"
            if auth_status == "A" or (row["isposted"] or "F") == "T":
                raise HTTPException(
                    status_code=409,
                    detail="Transaksi sudah diotorisasi/diposting, gunakan menu Histori "
                    "Transaksi untuk pembatalan",
                )
            if auth_status == "T" and "SPVFUND" not in roles:
                raise HTTPException(
                    status_code=403,
                    detail="Hanya supervisor fund yang dapat menghapus transaksi otorisasi",
                )

            await conn.execute(
                """
                DELETE FROM transaction.accounttransactionitem
                WHERE transactionitemid IN (
                    SELECT transactionitemid FROM transaction.transactionitem
                    WHERE transactionid = $1
                )
                """,
                transaction_id,
            )
            await conn.execute(
                "DELETE FROM transaction.transactionitem WHERE transactionid = $1",
                transaction_id,
            )
            await conn.execute(
                "DELETE FROM transaction.transaction WHERE transactionid = $1",
                transaction_id,
            )
            hist_id = await conn.fetchval(
                "SELECT nextval('transaction.seq_transhistoryofchanges')"
            )
            await conn.execute(
                """INSERT INTO transaction.transhistoryofchanges
                   (historyid, transactionid, transactionno, userid, processtime, changetype)
                   VALUES ($1,$2,$3,$4,$5,'D')""",
                hist_id, transaction_id, row["transactionno"],
                actor.upper(), datetime.now(timezone.utc),
            )


# ── Update Donor ──────────────────────────────────────────────────────────────

async def update_donor(
    transaction_item_id: int,
    donor_no: str,
    donor_name: str,
) -> None:
    """Update donor on a transaction item."""
    row = await fetch_one(
        "SELECT transactionitemid FROM transaction.transactionitem WHERE transactionitemid = $1",
        transaction_item_id,
    )
    if not row:
        raise HTTPException(status_code=404, detail="Item transaksi tidak ditemukan")

    async with get_pool().acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                """
                UPDATE transaction.accounttransactionitem
                SET donorid = $1
                WHERE transactionitemid = $2
                """,
                donor_no,
                transaction_item_id,
            )


# ── Post Journal (Placeholder) ────────────────────────────────────────────────

async def post_journal(transaction_id: int) -> None:
    """
    Placeholder — post_journal belum diimplementasi.
    Melibatkan subsistem akuntansi yang kompleks.
    """
    raise NotImplementedError("post_journal belum diimplementasi")


# ── Receipt (Placeholder) ─────────────────────────────────────────────────────

async def get_receipt(transaction_id: int) -> dict:
    """
    Placeholder — receipt generation belum diimplementasi.
    """
    raise NotImplementedError("get_receipt belum diimplementasi")
