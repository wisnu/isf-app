"""Business logic for Uang Muka Penyerahan (Cash Advance)."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from asyncpg import Connection

from app.shared.accounting import (
    PostingItem, account_info, assert_posting_date_open, build_lines, gl_for_cash_account,
    gl_for_receivable, to_posting_date, write_journal,
)
from app.shared.db import get_pool
from app.shared.scope import add_branch_filter
from .schema import CashAdvanceCreate, CashAdvanceUpdate


async def list_uang_muka(
    db: Connection,
    branch_code: str,
    page: int = 1,
    limit: int = 25,
    date_from: str = "",
    date_to: str = "",
    employee_id: str = "",
    authstatus: str = "",
) -> tuple[list[dict], int]:
    """List Uang Muka transactions with optional filters."""
    offset = (page - 1) * limit

    # Build WHERE conditions
    where_parts = [
        "t.transactioncode = 'CA'",
        "ati.accounttitype = 'C'",
        "ati.cattype = 'D'",
        "ar.accountreceivabletype = 'C'",
    ]
    params = []
    param_idx = 1

    if branch_code:
        where_parts.append(f"t.branchcode = ${param_idx}")
        params.append(branch_code)
        param_idx += 1

    if date_from:
        where_parts.append(f"CAST(t.actualdate AS DATE) >= ${param_idx}")
        params.append(date.fromisoformat(date_from))
        param_idx += 1

    if date_to:
        where_parts.append(f"CAST(t.actualdate AS DATE) <= ${param_idx}")
        params.append(date.fromisoformat(date_to))
        param_idx += 1

    if employee_id:
        where_parts.append(f"ar.employeeid = ${param_idx}")
        params.append(employee_id)
        param_idx += 1

    if authstatus:
        where_parts.append(f"t.authstatus = ${param_idx}")
        params.append(authstatus)
        param_idx += 1

    where_clause = " AND ".join(where_parts)

    # Count total
    total = await db.fetchval(
        f"""
        SELECT COUNT(DISTINCT t.transactionid)
        FROM transaction.transaction t
        JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
        JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
        JOIN transaction.financialaccount fa ON fa.accountno = ati.accountno
        JOIN transaction.accountreceivable ar ON ar.accountno = ati.accountno
        WHERE {where_clause}
        """,
        *params
    )

    # Fetch rows
    limit_param_idx = param_idx
    offset_param_idx = param_idx + 1
    params.append(limit)
    params.append(offset)

    rows = await db.fetch(
        f"""
        SELECT DISTINCT
            t.transactionid,
            t.transactionno AS transaction_no,
            CAST(t.actualdate AS VARCHAR) as actual_date,
            t.amount,
            t.authstatus AS auth_status,
            t.branchcode AS branch_code,
            t.inputer,
            t.description,
            fa.accountname as employee_name,
            ar.employeeid AS employee_id
        FROM transaction.transaction t
        JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
        JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
        JOIN transaction.financialaccount fa ON fa.accountno = ati.accountno
        JOIN transaction.accountreceivable ar ON ar.accountno = ati.accountno
        WHERE {where_clause}
        ORDER BY actual_date DESC, transactionid DESC
        LIMIT ${limit_param_idx} OFFSET ${offset_param_idx}
        """,
        *params
    )

    return [dict(r) for r in rows], total


async def get_uang_muka_detail(
    db: Connection,
    transaction_id: int,
    scope_branch: str | None = None,
) -> dict | None:
    """Get full detail of Uang Muka transaction including has_return_trans flag."""
    sql, params = add_branch_filter(
        """
        SELECT
            t.transactionid,
            t.transactionno AS transaction_no,
            CAST(t.actualdate AS VARCHAR) as actual_date,
            t.amount,
            t.authstatus AS auth_status,
            t.branchcode AS branch_code,
            t.inputer,
            t.description,
            ar.employeeid AS employee_id,
            fa.accountname as employee_name,
            ca.accountno as cash_account_no,
            t.referenceno as reference_no,
            EXISTS(
                SELECT 1 FROM transaction.transactionitem ti2
                JOIN transaction.accounttransactionitem ati2 ON ati2.transactionitemid = ti2.transactionitemid
                WHERE ti2.transactionid = t.transactionid
                  AND ati2.accounttitype = 'C'
                  AND ati2.cattype = 'C'
            ) as has_return_trans
        FROM transaction.transaction t
        JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
        JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
        JOIN transaction.financialaccount fa ON fa.accountno = ati.accountno
        JOIN transaction.accountreceivable ar ON ar.accountno = ati.accountno
        LEFT JOIN transaction.transactionitem ti_cash
            ON ti_cash.transactionid = t.transactionid AND ti_cash.mutationtype = 'C'
        LEFT JOIN transaction.cashaccount ca ON ca.accountno = ti_cash.refaccountno
        WHERE t.transactionid = $1
          AND t.transactioncode = 'CA'
          AND ati.accounttitype = 'C'
          AND ati.cattype = 'D'
          AND ar.accountreceivabletype = 'C'
        """,
        [transaction_id],
        't.branchcode',
        scope_branch,
    )
    row = await db.fetchrow(sql + " LIMIT 1", *params)

    return dict(row) if row else None


async def create_from_payload(
    payload: dict,
    user_id: str,
    branch_code: str,
) -> int:
    """Otorisasi dispatcher entity `uang_muka` — buat transaksi CA setelah AUTHORIZED.

    Port legacy CashAdvanceTransaction (data 2026: mis. KK-2026-001-LAZ-0001874 / CA.2026.11.0016091):
    - D rekening uang muka karyawan `CA.{branch}.IDR.{employeeid}` (GL GlobalGLInterface GLICASHADV),
      ATI accounttitype 'C' / cattype 'D' / fundentity 4, sumber jurnal `CATransactItem`
    - C rekening kas/bank (GL cashaccount.accountinterface)
    - parameterjournal '10', journal_type/transaction_tag 'CA', nomor jurnal CA.YYYY.MM.SEQ7
    - saldo kedua rekening di-update (piutang naik, kas turun)
    Idempotensi dispatch (klaim dispatch_started_at) ditangani core otorisasi (otorisasi/006).
    Returns transactionid (result_entity_id).
    """
    pool = get_pool()

    actual_date = to_posting_date(payload['actual_date'])
    employee_id = str(payload.get('employee_id') or '').strip()
    if not employee_id:
        raise ValueError('Karyawan wajib diisi')
    cash_account_no = str(payload.get('cash_account_no') or '').strip()  # = cashaccount.accountno
    if not cash_account_no:
        raise ValueError('Rekening kas wajib diisi')
    amount = Decimal(str(payload['amount']))
    if amount <= 0:
        raise ValueError('Nominal uang muka harus lebih dari 0')
    reference_no = payload.get('reference_no', '') or ''
    description = payload.get('description', '') or ''
    received_from = payload.get('received_from', '') or user_id.upper()
    fund_entity = 4  # Amil (hardcoded legacy)
    if int(payload.get('budget_id') or 0) > 0:
        # Legacy BudgetTransaction + UpdateRealization belum di-port → tolak, jangan diam-diam diabaikan.
        raise ValueError('Uang muka dengan anggaran belum didukung')
    real_memo_id = int(payload.get('real_memo_id') or 0)

    year = actual_date.year
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    journal_code = '10'

    async with pool.acquire() as conn:
        async with conn.transaction():
            # Cek periode akuntansi + kunci posting (shared) SEBELUM menulis apa pun
            period = await assert_posting_date_open(conn, actual_date)

            # 1. Karyawan harus ada di personalia (varchar id); nama dari DB, bukan dari client
            employee_name = await conn.fetchval(
                """
                SELECT i.individuname FROM personalia.employee e
                JOIN personalia.individu i ON i.individuid = e.individuid
                WHERE e.employeeid = $1
                """,
                employee_id,
            )
            if not employee_name:
                raise ValueError('Karyawan tidak ditemukan')

            # 2. Rekening kas/bank
            cash_row = await conn.fetchrow(
                """SELECT ca.accountno, NULLIF(TRIM(ca.cashcode), '') AS cashcode
                   FROM transaction.cashaccount ca WHERE ca.accountno = $1""",
                cash_account_no,
            )
            if not cash_row:
                raise ValueError(f'Rekening kas {cash_account_no} tidak ditemukan')
            # Legacy GenerateTransactionNumber (Transaction.py:214): cashcode kosong → 'LAZ'
            cash_code = cash_row['cashcode'] or 'LAZ'

            # 3. Rekening uang muka karyawan (EmployeeCashAdvance, accountreceivabletype 'C')
            employee_ca_account = await conn.fetchval(
                """SELECT accountno FROM transaction.accountreceivable
                   WHERE employeeid = $1 AND accountreceivabletype = 'C'
                   ORDER BY (accountno = $2) DESC, accountno
                   LIMIT 1""",
                employee_id, f"CA.{branch_code}.IDR.{employee_id}",
            )
            if not employee_ca_account:
                # Legacy: CA.{branch}.IDR.{employeeid}, nama rekening = nama karyawan
                # (financialaccounttype 'R'; kode GL di-resolve saat posting via GLICASHADV).
                employee_ca_account = f"CA.{branch_code}.IDR.{employee_id}"
                await conn.execute(
                    """INSERT INTO transaction.financialaccount
                       (accountno, accountname, branchcode, currencycode, financialaccounttype,
                        status, balance, openingdate)
                       VALUES ($1, $2, $3, 'IDR', 'R', 'A', 0, $4)""",
                    employee_ca_account, employee_name[:50], branch_code, actual_date,
                )
                await conn.execute(
                    """INSERT INTO transaction.accountreceivable
                       (accountno, accountreceivabletype, employeeid)
                       VALUES ($1, 'C', $2)""",
                    employee_ca_account, employee_id,
                )

            # GL: uang muka = GLICASHADV; kas = cashaccount.accountinterface (tanpa fallback)
            employee_gl = await gl_for_receivable(conn, employee_ca_account)
            cash_gl = await gl_for_cash_account(conn, cash_account_no)
            emp_info = await account_info(conn, employee_ca_account)
            cash_info = await account_info(conn, cash_account_no)
            emp_branch = emp_info['branch_code'] or branch_code
            cash_branch = cash_info['branch_code'] or branch_code

            # 4. Nomor: KK-YYYY-BRANCH-CASHCODE-SEQ7 ; jurnal CA.YYYY.MM.SEQ7 (format legacy)
            voucher_code = await conn.fetchval(
                "SELECT NULLIF(TRIM(vouchercode), '') FROM transaction.transactiontype WHERE transactioncode = 'CA'"
            ) or 'KK'
            seq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
            transaction_no = f"{voucher_code}-{year}-{branch_code}-{cash_code}-{int(seq):07d}"
            jseq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
            journal_no = f"CA.{year}.{actual_date.month:02d}.{int(jseq):07d}"
            desc = description or f"Uang muka {employee_name}"

            # 5. Header transaksi
            transaction_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transaction')"))
            await conn.execute(
                """INSERT INTO transaction.transaction
                   (transactionid, transactiondate, transactiontime, actualdate,
                    referenceno, description, inputer, transactioncode, channelcode,
                    branchcode, authstatus, isposted, journalno, amount, currencycode,
                    transactionno, receivedfrom, rate)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,'CA','10',$8,'T','F',$9,$10,'IDR',$11,$12,1.0)""",
                transaction_id, now_naive, now_naive, actual_date,
                reference_no, desc, user_id.upper(), branch_code,
                journal_no, amount, transaction_no, received_from,
            )

            # 6. Journal block
            block_id = int(await conn.fetchval("SELECT nextval('transaction.seq_journalblock')"))
            await conn.execute(
                """INSERT INTO transaction.journalblock
                   (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
                   VALUES ($1,'Transaction',$2,$3,'CORE','CA')""",
                block_id, transaction_id, journal_no,
            )

            # 7. DEBIT rekening uang muka karyawan (piutang naik)
            ca_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
            await conn.execute(
                """INSERT INTO transaction.transactionitem
                   (transactionitemid, transactionid, branchcode, currencycode,
                    mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                    description, refaccountno, refaccountname, accountcode, parameterjournalid)
                   VALUES ($1,$2,$3,'IDR','D',$4,1.0,$10,'A',$5,$6,$7,$8,$9)""",
                ca_item_id, transaction_id, emp_branch, amount, desc,
                employee_ca_account, emp_info['account_name'], employee_gl, journal_code,
                float(amount),  # ekuivalenamount = double precision (amount = numeric)
            )
            await conn.execute(
                """INSERT INTO transaction.accounttransactionitem
                   (transactionitemid, accounttitype, accountno, cattype, fundentity, isupdatebalance)
                   VALUES ($1,'C',$2,'D',$3,'T')""",
                ca_item_id, employee_ca_account, fund_entity,
            )
            await conn.execute(
                "UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1",
                employee_ca_account, amount,
            )

            # 8. CREDIT rekening kas/bank (uang keluar)
            cash_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
            await conn.execute(
                """INSERT INTO transaction.transactionitem
                   (transactionitemid, transactionid, branchcode, currencycode,
                    mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                    description, refaccountno, refaccountname, accountcode, parameterjournalid)
                   VALUES ($1,$2,$3,'IDR','C',$4,1.0,$10,'A',$5,$6,$7,$8,$9)""",
                cash_item_id, transaction_id, cash_branch, amount, desc,
                cash_account_no, cash_info['account_name'], cash_gl, journal_code,
                float(amount),
            )
            await conn.execute(
                """INSERT INTO transaction.accounttransactionitem
                   (transactionitemid, accountno, isupdatebalance)
                   VALUES ($1,$2,'T')""",
                cash_item_id, cash_account_no,
            )
            await conn.execute(
                "UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) - $2 WHERE accountno = $1",
                cash_account_no, amount,
            )

            # 9. Jurnal
            posting_items = [
                PostingItem(
                    transaction_item_id=ca_item_id, journal_code=journal_code, account_code=employee_gl,
                    branch_code=emp_branch, mutation_type='D', amount=amount,
                    ref_account_no=employee_ca_account, ref_account_name=emp_info['account_name'],
                    description=desc, source_class_id='CATransactItem',
                ),
                PostingItem(
                    transaction_item_id=cash_item_id, journal_code=journal_code, account_code=cash_gl,
                    branch_code=cash_branch, mutation_type='C', amount=amount,
                    ref_account_no=cash_account_no, ref_account_name=cash_info['account_name'],
                    description=desc, source_class_id='AccountTransactionItem',
                ),
            ]
            lines = await build_lines(conn, posting_items, tx_branch_code=branch_code)
            await write_journal(
                conn, journal_no=journal_no, journal_type='CA', tx_date=actual_date,
                period=period, description=desc, userid=user_id.upper(),
                branch_code=branch_code, source_app_ref=str(transaction_id),
                block_id=block_id, lines=lines, now=now_naive,
            )

            # 10. Tautan memo realisasi (legacy CashAdvanceMemoInfo per item uang muka)
            if real_memo_id > 0:
                await conn.execute(
                    """INSERT INTO transaction.cashadvancememoinfo
                       (transactionid, transactionitemid, realmemoid)
                       VALUES ($1, $2, $3)""",
                    transaction_id, ca_item_id, real_memo_id,
                )

            # 11. History
            hist_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transhistoryofchanges')"))
            await conn.execute(
                """INSERT INTO transaction.transhistoryofchanges
                   (historyid, transactionid, transactionno, userid, processtime, changetype)
                   VALUES ($1,$2,$3,$4,$5,'I')""",
                hist_id, transaction_id, transaction_no, user_id.upper(), now_naive,
            )

    return transaction_id


# Lookup functions
async def lookup_employee(
    search: str = "",
    branch_code: str = "",
    active_only: bool = True,
) -> list[dict]:
    """Lookup karyawan (personalia.employee + individu) berdasarkan nama / ID karyawan.

    `employee_id` = personalia.employee.employeeid (varchar) = transaction.accountreceivable.employeeid,
    jadi cocok dengan rekening UM yang sudah ada. Cabang karyawan = individu.branchcode.
    """
    pool = get_pool()

    where_parts: list[str] = []
    params: list = []

    if active_only:
        where_parts.append("e.isactive = 'T'")

    if search.strip():
        esc = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        params.append(f"%{esc}%")
        where_parts.append(
            f"(i.individuname ILIKE ${len(params)} ESCAPE '\\' OR e.employeeid ILIKE ${len(params)} ESCAPE '\\')"
        )

    if branch_code:
        params.append(branch_code)
        where_parts.append(f"i.branchcode = ${len(params)}")

    where_clause = ("WHERE " + " AND ".join(where_parts)) if where_parts else ""

    rows = await pool.fetch(
        f"""
        SELECT e.employeeid AS employee_id,
               i.individuname AS employee_name,
               e.employeeid AS employee_number
        FROM personalia.employee e
        JOIN personalia.individu i ON i.individuid = e.individuid
        {where_clause}
        ORDER BY i.individuname, e.employeeid
        LIMIT 50
        """,
        *params
    )

    return [dict(r) for r in rows]


async def lookup_cash_account(
    branch_code: str = "",
) -> list[dict]:
    """Lookup cash account."""
    pool = get_pool()

    where_parts = ["fa.status = 'A'"]
    params = []
    param_idx = 1

    if branch_code:
        where_parts.append(f"fa.branchcode = ${param_idx}")
        params.append(branch_code)
        param_idx += 1

    where_clause = " AND ".join(where_parts)

    rows = await pool.fetch(
        f"""
        SELECT ca.accountno AS cash_account_no, fa.accountname AS cash_account_name, ca.accountno AS account_no
        FROM transaction.cashaccount ca
        JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
        WHERE {where_clause}
        ORDER BY fa.accountname
        LIMIT 100
        """,
        *params
    )

    return [dict(r) for r in rows]


async def lookup_budget(
    search: str = "",
) -> list[dict]:
    """Lookup budget."""
    pool = get_pool()

    where_parts = ["b.isactive = true"]
    params = []
    param_idx = 1

    if search:
        where_parts.append(f"LOWER(b.budgetcode) LIKE LOWER('%' || ${param_idx} || '%')")
        params.append(search)
        param_idx += 1

    where_clause = " AND ".join(where_parts)

    rows = await pool.fetch(
        f"""
        SELECT b.budgetid AS budget_id, b.budgetcode AS budget_code, b.description, bo.ownername AS owner_name
        FROM transaction.budget b
        LEFT JOIN transaction.budgetowner bo ON bo.budgetownerid = b.budgetownerid
        WHERE {where_clause}
        ORDER BY b.budgetcode
        LIMIT 50
        """,
        *params
    )

    return [dict(r) for r in rows]
