from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from app.modules.fundraising.donation_confirm_schema import (
    DonationTransactionListResponse,
    DonationTransactionRow,
    Pagination,
)
from app.shared.actor import require_actor
from app.shared.db import fetch_all, fetch_one, get_pool
from app.shared.terbilang import terbilang

# Diskriminator donasi — sama dengan list/delete.
_DONATION_CODES = ('SD001', 'SD002')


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
            conds.append(f"d.donorno ILIKE ${param_idx}")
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
            d.donorno AS donor_no,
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
    - Hanya transaksi BELUM diotorisasi (authstatus='F') dan BELUM diposting yang
      boleh dihapus di layar ini. authstatus bukan 'F' atau isposted='T' → 409 (jurnal &
      saldo tidak dibalik di sini; pembatalan lewat Histori Transaksi finance, yang
      memakai jalur maker-checker). Tidak ada lagi cek role SPVFUND (K1/D9).
    """
    actor = require_actor(user_id, "user_id")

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

            if (row["authstatus"] or "F") != "F" or (row["isposted"] or "F") == "T":
                raise HTTPException(
                    status_code=409,
                    detail="Transaksi sudah diotorisasi/diposting. Gunakan menu Histori "
                    "Transaksi (Keuangan) untuk pembatalan",
                )

            # D6: kurangi donortotalfund donor terkait (hanya bila barisnya ada).
            credits = await conn.fetch(
                """
                SELECT ati.donorid, ati.fundentity, CAST(ti.amount AS float) AS amount
                FROM transaction.transactionitem ti
                JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
                WHERE ti.transactionid = $1 AND ti.mutationtype = 'C' AND ati.donorid IS NOT NULL
                """,
                transaction_id,
            )
            for c in credits:
                await _shift_donor_total(conn, c["donorid"], None, c["fundentity"], float(c["amount"] or 0))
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


# ── Detail ────────────────────────────────────────────────────────────────────

async def get_detail(transaction_id: int, scope_branch: str | None = None) -> dict | None:
    """Detail donasi: header + item kredit + kas/bank + status otorisasi/posting.
    `None` bila bukan donasi / di luar cabang (router → 404)."""
    params: list = [transaction_id]
    branch_sql = ""
    if scope_branch:
        params.append(scope_branch)
        branch_sql = "AND TRIM(t.branchcode) = $2"
    head = await fetch_one(
        f"""
        SELECT t.transactionid AS transaction_id, t.transactionno AS transaction_no,
               to_char(t.transactiondate, 'YYYY-MM-DD') AS transaction_date,
               to_char(t.actualdate, 'YYYY-MM-DD') AS actual_date,
               t.branchcode AS branch_code, c.nama_cabang AS branch_name,
               t.inputer AS inputer, t.authstatus AS auth_status, t.authuser AS auth_user,
               to_char(t.authdate, 'YYYY-MM-DD') AS auth_date,
               t.isposted AS is_posted, t.journalno AS journal_no,
               t.description AS description, t.referenceno AS reference_no,
               t.channelaccountno AS channel_account_no, fa.accountname AS channel_account_name,
               t.donorid AS donor_id, t.donorno AS donor_no, t.donorname AS donor_name
        FROM transaction.transaction t
        LEFT JOIN transaction.financialaccount fa ON fa.accountno = t.channelaccountno
        LEFT JOIN enterprise.cabang c ON c.kode_cabang = t.branchcode
        WHERE t.transactionid = $1
          AND t.transactioncode IN ('SD001', 'SD002')
          AND EXISTS (SELECT 1 FROM transaction.transactionitem x
                      WHERE x.transactionid = t.transactionid AND x.mutationtype = 'C')
          {branch_sql}
        """,
        *params,
    )
    if not head:
        return None
    items = await fetch_all(
        """
        SELECT ti.transactionitemid AS transaction_item_id, ati.accountno AS account_no,
               fa.accountname AS account_name, ati.fundentity AS fund_entity,
               CAST(ti.amount AS float) AS amount, ti.description AS description,
               ati.donorid AS donor_id
        FROM transaction.transactionitem ti
        LEFT JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
        LEFT JOIN transaction.financialaccount fa ON fa.accountno = ati.accountno
        WHERE ti.transactionid = $1 AND ti.mutationtype = 'C'
        ORDER BY ti.transactionitemid
        """,
        transaction_id,
    )
    item_rows = [dict(r) for r in items]
    return {
        "transaction_id": head["transaction_id"],
        "transaction_no": head["transaction_no"],
        "transaction_date": head["transaction_date"],
        "actual_date": head["actual_date"],
        "branch_code": head["branch_code"],
        "branch_name": head["branch_name"],
        "inputer": head["inputer"],
        "auth_status": head["auth_status"],
        "auth_user": head["auth_user"],
        "auth_date": head["auth_date"],
        "is_posted": head["is_posted"],
        "journal_no": head["journal_no"],
        "description": head["description"],
        "reference_no": head["reference_no"],
        "channel": {
            "account_no": head["channel_account_no"],
            "account_name": head["channel_account_name"],
        },
        "donor": {
            "donor_id": head["donor_id"],
            "donor_no": head["donor_no"],
            "donor_name": head["donor_name"],
        },
        "amount": sum(float(i["amount"] or 0) for i in item_rows),
        "items": item_rows,
    }


# ── Update Donor ──────────────────────────────────────────────────────────────

async def _shift_donor_total(
    conn, old_donor_id: int | None, new_donor_id: int | None, fund_entity: int | None, amount: float,
) -> None:
    """D6: `fund.donortotalfund` hanya dipelihara bila barisnya sudah ada.

    Kurangi baris donor lama dan tambah ke baris donor baru untuk entity efektif dan
    total (`fundentity=0`), masing-masing HANYA bila barisnya ada — tidak membuat baris baru
    (selaras `finance/inquiry/transaction_history/delete.py`)."""
    entities = [0] + ([int(fund_entity)] if fund_entity else [])
    for fe in entities:
        for donor_id, sign in ((old_donor_id, -1), (new_donor_id, 1)):
            if not donor_id:
                continue
            existing = await conn.fetchrow(
                "SELECT totalfundid FROM fund.donortotalfund "
                "WHERE donorid = $1 AND fundentity = $2 ORDER BY totalfundid LIMIT 1",
                donor_id, fe,
            )
            if existing:
                await conn.execute(
                    "UPDATE fund.donortotalfund SET totalamount = COALESCE(totalamount,0) + $1 "
                    "WHERE totalfundid = $2",
                    sign * amount, int(existing["totalfundid"]),
                )


async def update_donor(
    transaction_item_id: int,
    new_donor_id: int,
    user_id: str | None = None,
    scope_branch: str | None = None,
) -> dict:
    """Ganti donatur pada item donasi (parity `fEditTransactionDonatur`, diperbaiki).

    Satu transaksi dengan `FOR UPDATE` pada header:
    - Item harus donasi (SD001/SD002, mutationtype 'C') dalam cabang user (404 bila tidak).
    - MVP (D3-A): hanya transaksi `authstatus='F'` dan belum diposting; selain itu 409 →
      arahkan ke Histori Transaksi finance.
    - Donor baru: ada, aktif, dalam cabang user (IDOR), bukan donor lama, bukan donor anonim
      (id 1, D5 rekomendasi).
    - Update item DAN header transaksi (donorid/donorno/donorname), `donortotalfund` (D6),
      lalu catat `transhistoryofchanges` 'E'.
    """
    actor = require_actor(user_id, "user_id")
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            params: list = [transaction_item_id]
            branch_sql = ""
            if scope_branch:
                params.append(scope_branch)
                branch_sql = "AND TRIM(t.branchcode) = $2"
            row = await conn.fetchrow(
                f"""
                SELECT t.transactionid, t.transactionno, t.authstatus, t.isposted,
                       ati.donorid AS old_donor_id, ati.fundentity,
                       CAST(ti.amount AS float) AS amount
                FROM transaction.transactionitem ti
                JOIN transaction.transaction t ON t.transactionid = ti.transactionid
                LEFT JOIN transaction.accounttransactionitem ati
                       ON ati.transactionitemid = ti.transactionitemid
                WHERE ti.transactionitemid = $1
                  AND ti.mutationtype = 'C'
                  AND t.transactioncode IN ('SD001', 'SD002')
                  {branch_sql}
                FOR UPDATE OF t
                """,
                *params,
            )
            if not row:
                raise HTTPException(status_code=404, detail="Item transaksi tidak ditemukan")

            if (row["authstatus"] or "F") != "F" or (row["isposted"] or "F") == "T":
                raise HTTPException(
                    status_code=409,
                    detail="Transaksi sudah diotorisasi/diposting, donatur tidak dapat diganti "
                    "di layar ini. Ajukan perubahan lewat Histori Transaksi",
                )

            donor_params: list = [new_donor_id]
            donor_branch_sql = ""
            if scope_branch:
                donor_params.append(scope_branch)
                donor_branch_sql = "AND TRIM(branchcode) = $2"
            donor = await conn.fetchrow(
                f"SELECT donorid, donorno, donorname, status FROM fund.donor "
                f"WHERE donorid = $1 {donor_branch_sql}",
                *donor_params,
            )
            if not donor:
                raise HTTPException(status_code=404, detail="Donatur baru tidak ditemukan")
            if (donor["status"] or "A") != "A":
                raise HTTPException(status_code=422, detail="Donatur baru tidak aktif")
            if int(donor["donorid"]) == 1:
                raise HTTPException(
                    status_code=422,
                    detail="Donatur anonim (Hamba Allah) tidak dapat dipilih sebagai donatur baru",
                )
            if row["old_donor_id"] is not None and int(row["old_donor_id"]) == int(donor["donorid"]):
                raise HTTPException(
                    status_code=422,
                    detail="Donor Transaksi Baru tidak boleh sama dengan Donor Transaksi Lama",
                )

            await conn.execute(
                "UPDATE transaction.accounttransactionitem SET donorid = $1 "
                "WHERE transactionitemid = $2",
                int(donor["donorid"]), transaction_item_id,
            )
            await conn.execute(
                "UPDATE transaction.transaction SET donorid = $1, donorno = $2, donorname = $3, "
                "updatedate = $4 WHERE transactionid = $5",
                int(donor["donorid"]), donor["donorno"], donor["donorname"],
                datetime.now(), row["transactionid"],
            )
            await _shift_donor_total(
                conn, row["old_donor_id"], int(donor["donorid"]),
                row["fundentity"], float(row["amount"] or 0),
            )
            hist_id = await conn.fetchval(
                "SELECT nextval('transaction.seq_transhistoryofchanges')"
            )
            await conn.execute(
                """INSERT INTO transaction.transhistoryofchanges
                   (historyid, transactionid, transactionno, userid, processtime, changetype)
                   VALUES ($1,$2,$3,$4,$5,'E')""",
                hist_id, row["transactionid"], row["transactionno"],
                actor.upper(), datetime.now(timezone.utc),
            )
    return {
        "transaction_item_id": transaction_item_id,
        "transaction_id": row["transactionid"],
        "donor_id": int(donor["donorid"]),
    }


# ── Post Journal (Placeholder) ────────────────────────────────────────────────

async def post_journal(transaction_id: int) -> None:
    """
    Placeholder — post_journal belum diimplementasi.
    Melibatkan subsistem akuntansi yang kompleks.
    """
    raise NotImplementedError("post_journal belum diimplementasi")


# ── Receipt (Kwitansi) ────────────────────────────────────────────────────────

def _split_address(text: str, width: int = 50, lines: int = 2) -> list[str]:
    """Pecah alamat per `width` karakter (parity ALAMAT1/ALAMAT2 legacy)."""
    text = (text or "").strip()
    out = [text[i:i + width] for i in range(0, len(text), width)][:lines]
    return out + [""] * (lines - len(out))


async def get_receipt(
    transaction_id: int, scope_branch: str | None = None, printed_by: str | None = None,
) -> dict | None:
    """Data kwitansi (JSON; FE mencetak via window.print). `None` → 404.

    Parity `Voucher.GetKwitansiVoucherDebet`: penerima = donor, baris = item 'C',
    kas = akun channel. Nama lembaga dari `transaction.parameterglobal` `COMPNAME`
    (bukan hardcode)."""
    detail = await get_detail(transaction_id, scope_branch=scope_branch)
    if not detail:
        return None
    donor_row = None
    if detail["donor"]["donor_id"]:
        donor_row = await fetch_one(
            """
            SELECT CONCAT_WS(', ', NULLIF(addressstreet, ''), NULLIF(addresskelurahan, ''),
                             NULLIF(addresskecamatan, ''), NULLIF(addresscity, '')) AS address
            FROM fund.donor WHERE donorid = $1
            """,
            detail["donor"]["donor_id"],
        )
    org = await fetch_one(
        "SELECT nilai_parameter_string AS v FROM transaction.parameterglobal "
        "WHERE kode_parameter = 'COMPNAME'"
    )
    total = float(detail["amount"])
    lines = [
        {
            "line": n,
            "account_code": i["account_no"],
            "account_name": i["account_name"],
            "description": i["description"],
            "amount": float(i["amount"] or 0),
        }
        for n, i in enumerate(detail["items"], 1)
    ]
    now = datetime.now(ZoneInfo("Asia/Jakarta"))
    return {
        "transaction_no": detail["transaction_no"],
        "received_from": detail["donor"]["donor_name"],
        "donor_no": detail["donor"]["donor_no"],
        "address_lines": _split_address((donor_row or {}).get("address") or ""),
        "amount": total,
        "amount_in_words": terbilang(total),
        "organization_name": ((org or {}).get("v") or "").strip(),
        "printed_by": (printed_by or "").strip().upper() or None,
        "printed_at": now.isoformat(timespec="seconds"),
        "paid_date": detail["actual_date"],
        "description": detail["description"],
        "currency_symbol": "Rp",
        "auth_status": detail["auth_status"],
        "cash_account": {
            "name": detail["channel"]["account_name"],
            "code": detail["channel"]["account_no"],
        },
        "lines": lines,
        "total": total,
    }
