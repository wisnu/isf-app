"""Business logic for Piutang (Pinjam/Bayar — EAR/PEAR)."""
from __future__ import annotations

from datetime import date
from asyncpg import Connection

from app.shared.actor import require_actor
from app.shared.db import get_pool
from app.shared.scope import add_branch_filter
from . import posting

_AR_INFO_LATERAL = """
LEFT JOIN LATERAL (
    SELECT
        ar.accountno AS ar_account_no,
        ar.accountreceivabletype AS ar_type,
        CASE
            WHEN ar.accountreceivabletype = 'E' THEN 'E'
            WHEN ar.accountreceivabletype = 'D' THEN 'X'
            ELSE ''
        END AS debtor_type,
        da.debtorid AS debtor_id,
        COALESCE(da.debtorcode, ar.employeeid, '') AS debtor_code,
        COALESCE(da.debtorname, fa.accountname, '') AS resolved_debtor_name,
        COALESCE(fa.accountname, '') AS ar_account_name
    FROM transaction.transactionitem ti
    JOIN transaction.accounttransactionitem ati
        ON ati.transactionitemid = ti.transactionitemid
    JOIN transaction.accountreceivable ar
        ON ar.accountno = ati.accountno
    LEFT JOIN transaction.financialaccount fa
        ON fa.accountno = ar.accountno
    LEFT JOIN transaction.debtor_all da
        ON (
            (ar.accountreceivabletype = 'E' AND da.debtortype = 'E' AND da.debtorcode = ar.employeeid)
            OR
            (ar.accountreceivabletype = 'D' AND da.debtortype = 'X' AND da.debtorid = ar.debtorid)
        )
    WHERE ti.transactionid = t.transactionid
      AND ar.accountreceivabletype IN ('E', 'D')
    ORDER BY ti.transactionitemid ASC
    LIMIT 1
) ar_info ON true
"""


async def list_receivable(
    db: Connection,
    branch_code: str = '',
    page: int = 1,
    limit: int = 25,
    transaction_type: str = '',
    debtor_type: str = '',
    date_from: str = '',
    date_to: str = '',
) -> tuple[list[dict], int]:
    """List Piutang transactions (EAR=Pinjam, PEAR=Bayar) with optional filters."""
    offset = (page - 1) * limit

    where_parts = ["t.transactioncode IN ('EAR', 'PEAR')"]
    params: list = []
    param_idx = 1

    if branch_code:
        where_parts.append(f"t.branchcode = ${param_idx}")
        params.append(branch_code)
        param_idx += 1

    if transaction_type in ('P', 'B'):
        tx_code = 'EAR' if transaction_type == 'P' else 'PEAR'
        where_parts.append(f"t.transactioncode = ${param_idx}")
        params.append(tx_code)
        param_idx += 1

    if debtor_type in ('E', 'X'):
        where_parts.append(f"ar_info.debtor_type = ${param_idx}")
        params.append(debtor_type)
        param_idx += 1

    if date_from:
        where_parts.append(f"CAST(t.actualdate AS DATE) >= ${param_idx}")
        params.append(date.fromisoformat(date_from))
        param_idx += 1

    if date_to:
        where_parts.append(f"CAST(t.actualdate AS DATE) <= ${param_idx}")
        params.append(date.fromisoformat(date_to))
        param_idx += 1

    where_clause = ' AND '.join(where_parts)

    total = await db.fetchval(
        f"""
        SELECT COUNT(*)
        FROM transaction.transaction t
        {_AR_INFO_LATERAL}
        WHERE {where_clause}
        """,
        *params,
    )

    limit_param_idx = param_idx
    offset_param_idx = param_idx + 1
    rows = await db.fetch(
        f"""
        SELECT
            t.transactionid AS id,
            t.transactionno AS transaction_no,
            t.transactioncode AS transaction_code,
            CASE WHEN t.transactioncode = 'EAR' THEN 'P' ELSE 'B' END AS transaction_type,
            CAST(CAST(t.actualdate AS DATE) AS VARCHAR) AS actual_date,
            t.branchcode AS branch_code,
            COALESCE(t.inputer, '') AS inputer,
            COALESCE(
                NULLIF(ar_info.resolved_debtor_name, ''),
                CASE WHEN t.transactioncode = 'EAR' THEN t.paidto ELSE t.receivedfrom END,
                ''
            ) AS debtor_name,
            COALESCE(ar_info.debtor_type, '') AS debtor_type,
            COALESCE(
                NULLIF(ar_info.ar_account_name, ''),
                CASE WHEN t.transactioncode = 'EAR' THEN t.paidto ELSE t.receivedfrom END,
                ''
            ) AS account_name,
            t.amount,
            COALESCE(t.currencycode, 'IDR') AS currency_code,
            CASE t.authstatus
                WHEN 'T' THEN 'AUTHORIZED'
                WHEN 'C' THEN 'CANCELLED'
                ELSE 'PENDING'
            END AS status,
            t.referenceno AS reference_no,
            t.description
        FROM transaction.transaction t
        {_AR_INFO_LATERAL}
        WHERE {where_clause}
        ORDER BY t.actualdate DESC, t.transactionid DESC
        LIMIT ${limit_param_idx} OFFSET ${offset_param_idx}
        """,
        *params,
        limit,
        offset,
    )

    return [dict(r) for r in rows], int(total or 0)


async def get_receivable_detail(
    db: Connection,
    transaction_id: int,
    scope_branch: str | None = None,
) -> dict | None:
    """Get full detail of Receivable transaction (including edit fields).

    `scope_branch` terisi → transaksi cabang lain diperlakukan tidak ada (None).
    """
    sql, params = add_branch_filter(
        f"""
        SELECT
            t.transactionid AS id,
            t.transactionno AS transaction_no,
            t.transactioncode AS transaction_code,
            CASE WHEN t.transactioncode = 'EAR' THEN 'P' ELSE 'B' END AS transaction_type,
            CASE
                WHEN counter_info.transactionitemtype = 'G' THEN 'G'
                WHEN counter_info.transactionitemtype = 'A' THEN 'C'
                WHEN t.channelcode = 'G' THEN 'G'
                ELSE 'C'
            END AS channel_type,
            CASE
                WHEN (
                    CASE
                        WHEN counter_info.transactionitemtype = 'G' THEN 'G'
                        WHEN counter_info.transactionitemtype = 'A' THEN 'C'
                        WHEN t.channelcode = 'G' THEN 'G'
                        ELSE 'C'
                    END
                ) = 'C'
                THEN COALESCE(NULLIF(counter_info.refaccountno, ''), t.channelaccountno, '')
                ELSE ''
            END AS cash_account_no,
            CASE
                WHEN (
                    CASE
                        WHEN counter_info.transactionitemtype = 'G' THEN 'G'
                        WHEN counter_info.transactionitemtype = 'A' THEN 'C'
                        WHEN t.channelcode = 'G' THEN 'G'
                        ELSE 'C'
                    END
                ) = 'G'
                THEN COALESCE(NULLIF(counter_info.accountcode, ''), t.channelaccountno, '')
                ELSE ''
            END AS gl_account_code,
            CASE
                WHEN counter_info.transactionitemtype = 'G'
                THEN COALESCE(counter_info.refaccountname, '')
                ELSE ''
            END AS gl_account_name,
            ar_info.debtor_id,
            COALESCE(ar_info.debtor_code, '') AS debtor_code,
            COALESCE(
                NULLIF(ar_info.resolved_debtor_name, ''),
                CASE WHEN t.transactioncode = 'EAR' THEN t.paidto ELSE t.receivedfrom END,
                ''
            ) AS debtor_name,
            COALESCE(ar_info.debtor_type, '') AS debtor_type,
            COALESCE(ar_info.ar_account_no, '') AS account_no,
            COALESCE(ar_info.ar_account_name, '') AS account_name,
            t.amount,
            COALESCE(t.referenceno, '') AS reference_no,
            COALESCE(t.description, '') AS description,
            CASE
                WHEN t.transactioncode = 'EAR' THEN COALESCE(t.receivedfrom, '')
                ELSE COALESCE(t.paidto, '')
            END AS casher,
            CAST(CAST(t.actualdate AS DATE) AS VARCHAR) AS actual_date,
            COALESCE(t.authstatus, '') AS auth_status,
            CASE t.authstatus
                WHEN 'T' THEN 'AUTHORIZED'
                WHEN 'C' THEN 'CANCELLED'
                ELSE 'PENDING'
            END AS status,
            t.branchcode AS branch_code,
            COALESCE(t.inputer, '') AS inputer,
            COALESCE(t.currencycode, 'IDR') AS currency_code
        FROM transaction.transaction t
        {_AR_INFO_LATERAL}
        LEFT JOIN LATERAL (
            SELECT
                ti_c.transactionitemtype,
                ti_c.refaccountno,
                ti_c.refaccountname,
                ti_c.accountcode
            FROM transaction.transactionitem ti_c
            WHERE ti_c.transactionid = t.transactionid
              AND NOT EXISTS (
                  SELECT 1
                  FROM transaction.accounttransactionitem ati_c
                  JOIN transaction.accountreceivable ar_c
                      ON ar_c.accountno = ati_c.accountno
                  WHERE ati_c.transactionitemid = ti_c.transactionitemid
                    AND ar_c.accountreceivabletype IN ('E', 'D')
              )
            ORDER BY ti_c.transactionitemid DESC
            LIMIT 1
        ) counter_info ON true
        WHERE t.transactionid = $1
          AND t.transactioncode IN ('EAR', 'PEAR')
        """,
        [transaction_id],
        't.branchcode',
        scope_branch,
    )
    row = await db.fetchrow(sql + " LIMIT 1", *params)

    return dict(row) if row else None


async def get_debtor_by_id(
    db: Connection,
    debtor_id: int,
    debtor_type: str = '',
) -> dict | None:
    """Lookup single debtor from DEBTOR_ALL view."""
    if debtor_type in ('E', 'X'):
        row = await db.fetchrow(
            """
            SELECT
                d.debtorid AS debtor_id,
                d.debtorcode AS debtor_code,
                d.debtorname AS debtor_name,
                d.debtortype AS debtor_type,
                d.branchcode AS branch_code
            FROM transaction.debtor_all d
            WHERE d.debtorid = $1 AND d.debtortype = $2
            LIMIT 1
            """,
            int(debtor_id),
            debtor_type,
        )
        return dict(row) if row else None

    rows = await db.fetch(
        """
        SELECT
            d.debtorid AS debtor_id,
            d.debtorcode AS debtor_code,
            d.debtorname AS debtor_name,
            d.debtortype AS debtor_type,
            d.branchcode AS branch_code
        FROM transaction.debtor_all d
        WHERE d.debtorid = $1
        LIMIT 2
        """,
        int(debtor_id),
    )
    if len(rows) > 1:
        raise ValueError(
            f"Debtor ID {debtor_id} ditemukan pada lebih dari satu tipe; sertakan debtor_type ('E' atau 'X')"
        )
    return dict(rows[0]) if rows else None


async def get_transaction_no(db: Connection, transaction_id: int) -> str | None:
    """Fetch transactionno by transactionid."""
    return await db.fetchval(
        "SELECT transactionno FROM transaction.transaction WHERE transactionid = $1",
        transaction_id,
    )


async def lookup_debtors(
    db: Connection,
    branch_code: str = '',
    search: str = '',
    limit: int = 50,
) -> list[dict]:
    """Lookup debtors from DEBTOR_ALL view (union of Employee + ExternalDebtor)."""
    where_parts: list[str] = []
    params: list = []
    param_idx = 1

    if branch_code:
        where_parts.append(f"d.branchcode = ${param_idx}")
        params.append(branch_code)
        param_idx += 1

    if search:
        where_parts.append(
            f"(LOWER(d.debtorname) LIKE LOWER('%' || ${param_idx} || '%') "
            f"OR LOWER(d.debtorcode) LIKE LOWER('%' || ${param_idx} || '%'))"
        )
        params.append(search)
        param_idx += 1

    where_clause = ' WHERE ' + ' AND '.join(where_parts) if where_parts else ''

    rows = await db.fetch(
        f"""
        SELECT
            d.debtorid AS debtor_id,
            d.debtorcode AS debtor_code,
            d.debtorname AS debtor_name,
            d.debtortype AS debtor_type,
            d.branchcode AS branch_code
        FROM transaction.debtor_all d
        {where_clause}
        ORDER BY d.debtorname
        LIMIT ${param_idx}
        """,
        *params,
        limit,
    )

    return [dict(r) for r in rows]


async def list_external_debtors(
    db: Connection,
    branch_code: str = '',
    search: str = '',
    page: int = 1,
    limit: int = 25,
) -> tuple[list[dict], int]:
    """List external debtors with pagination (no isactive column in schema)."""
    offset = (page - 1) * limit
    where_parts: list[str] = []
    params: list = []
    param_idx = 1

    if branch_code:
        where_parts.append(f"ed.branchcode = ${param_idx}")
        params.append(branch_code)
        param_idx += 1

    if search:
        where_parts.append(
            f"(LOWER(COALESCE(ed.debtorname, '')) LIKE LOWER('%' || ${param_idx} || '%') "
            f"OR LOWER(COALESCE(ed.debtorcode, '')) LIKE LOWER('%' || ${param_idx} || '%'))"
        )
        params.append(search)
        param_idx += 1

    where_clause = ' WHERE ' + ' AND '.join(where_parts) if where_parts else ''

    total = await db.fetchval(
        f"SELECT COUNT(*) FROM transaction.externaldebtor ed {where_clause}",
        *params,
    )

    rows = await db.fetch(
        f"""
        SELECT
            ed.debtorid AS debtor_id,
            ed.debtorcode AS debtor_code,
            ed.debtorname AS debtor_name,
            ed.debtorphone AS debtor_phone,
            ed.debtoraddress AS debtor_address,
            ed.description,
            COALESCE(ed.branchcode, '') AS branch_code
        FROM transaction.externaldebtor ed
        {where_clause}
        ORDER BY ed.debtorname
        LIMIT ${param_idx} OFFSET ${param_idx + 1}
        """,
        *params,
        limit,
        offset,
    )

    return [dict(r) for r in rows], int(total or 0)


async def lookup_cash_accounts(
    db: Connection,
    branch_code: str = '',
    search: str = '',
) -> list[dict]:
    """Lookup active cash/bank accounts."""
    where_parts = ["COALESCE(fa.status, 'A') = 'A'"]
    params: list = []
    param_idx = 1

    if branch_code:
        where_parts.append(f"fa.branchcode = ${param_idx}")
        params.append(branch_code)
        param_idx += 1

    if search:
        where_parts.append(
            f"(LOWER(ca.accountno) LIKE LOWER('%' || ${param_idx} || '%') "
            f"OR LOWER(COALESCE(fa.accountname, '')) LIKE LOWER('%' || ${param_idx} || '%'))"
        )
        params.append(search)
        param_idx += 1

    where_clause = ' AND '.join(where_parts)

    rows = await db.fetch(
        f"""
        SELECT
            ca.accountno AS account_no,
            ca.accountno AS cash_account_no,
            COALESCE(fa.accountname, ca.accountno) AS account_name,
            COALESCE(NULLIF(ca.cashcode, ''), ca.accountno) AS cash_code,
            COALESCE(fa.currencycode, ca.accountcurrency, 'IDR') AS currency_code,
            COALESCE(fa.branchcode, '') AS branch_code,
            COALESCE(ca.cashaccounttype, '') AS cash_account_type
        FROM transaction.cashaccount ca
        JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
        WHERE {where_clause}
        ORDER BY account_name
        LIMIT 500
        """,
        *params,
    )

    return [dict(r) for r in rows]


async def lookup_gl_accounts(
    db: Connection,
    search: str = '',
) -> list[dict]:
    """Lookup detail GL accounts from transaction.account."""
    where_parts = ["c.is_detail = 'T'"]
    params: list = []
    param_idx = 1

    if search:
        where_parts.append(
            f"(LOWER(c.account_code) LIKE LOWER('%' || ${param_idx} || '%') "
            f"OR LOWER(COALESCE(c.account_name, '')) LIKE LOWER('%' || ${param_idx} || '%'))"
        )
        params.append(search)
        param_idx += 1

    where_clause = ' AND '.join(where_parts)

    rows = await db.fetch(
        f"""
        SELECT
            c.account_code AS account_code,
            COALESCE(c.account_name, '') AS account_name,
            COALESCE(c.account_type, '') AS account_type,
            COALESCE(c.fl_parent_account, '') AS parent_account_code
        FROM transaction.account c
        WHERE {where_clause}
        ORDER BY c.account_code
        LIMIT 1000
        """,
        *params,
    )

    return [dict(r) for r in rows]


async def has_ar_account(
    db: Connection,
    debtor_type: str,
    debtor_id: int,
    debtor_code: str,
    branch_code: str,
) -> bool:
    """Check whether an AR account already exists (pre-check for PEAR/Bayar)."""
    if debtor_type == 'E':
        expected_account_no = f"AR.{branch_code}.IDR.{debtor_code}"
        val = await db.fetchval(
            """
            SELECT ar.accountno
            FROM transaction.accountreceivable ar
            LEFT JOIN transaction.financialaccount fa ON fa.accountno = ar.accountno
            WHERE ar.accountreceivabletype = 'E'
              AND ar.employeeid = $1
              AND (fa.branchcode = $2 OR ar.accountno = $3)
            LIMIT 1
            """,
            str(debtor_code),
            branch_code,
            expected_account_no,
        )
        return val is not None

    expected_account_no = f"EXT.AR.{int(debtor_id):07d}"
    val = await db.fetchval(
        """
        SELECT ar.accountno
        FROM transaction.accountreceivable ar
        WHERE ar.accountreceivabletype = 'D'
          AND (ar.debtorid = $1 OR ar.accountno = $2)
        LIMIT 1
        """,
        int(debtor_id),
        expected_account_no,
    )
    return val is not None


async def create_from_payload(
    payload: dict,
    user_id: str,
    branch_code: str,
) -> int:
    """Create (or replace on edit) Piutang transaction from otorisasi payload."""
    normalized = dict(payload)
    normalized['debtor_id'] = int(normalized['debtor_id'])

    uid = require_actor(user_id, 'user_id')
    branch = (branch_code or '').strip() or '001'

    pool = get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            return await posting.post_receivable(conn, normalized, uid, branch)
