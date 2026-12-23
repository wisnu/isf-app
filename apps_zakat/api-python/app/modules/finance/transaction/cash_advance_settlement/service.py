"""Business logic for Uang Muka Pengembalian / LPJ (Cash Advance Return, transactioncode='CAR')."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from asyncpg import Connection

from app.shared.accounting import (
    PostingItem, account_info, assert_posting_date_open, build_lines, gl_for_cash_account,
    gl_for_receivable, to_posting_date, write_journal,
)
from app.shared.db import get_pool


async def list_pengembalian(
    db: Connection,
    branch_code: str,
    page: int = 1,
    limit: int = 25,
    date_from: str = "",
    date_to: str = "",
    employee_id: str = "",
) -> tuple[list[dict], int]:
    offset = (page - 1) * limit

    where_parts = [
        "t.transactioncode = 'CAR'",
        "ati.accounttitype = 'C'",
        "ati.cattype = 'C'",
        "ar.accountreceivabletype = 'C'",
    ]
    params: list = []
    idx = 1

    if branch_code:
        where_parts.append(f"t.branchcode = ${idx}")
        params.append(branch_code)
        idx += 1
    if date_from:
        where_parts.append(f"CAST(t.actualdate AS DATE) >= ${idx}")
        params.append(date.fromisoformat(date_from))
        idx += 1
    if date_to:
        where_parts.append(f"CAST(t.actualdate AS DATE) <= ${idx}")
        params.append(date.fromisoformat(date_to))
        idx += 1
    if employee_id:
        where_parts.append(f"ar.employeeid = ${idx}")
        params.append(employee_id)
        idx += 1

    where = " AND ".join(where_parts)

    total = await db.fetchval(
        f"""SELECT COUNT(DISTINCT t.transactionid)
            FROM transaction.transaction t
            JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
            JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
            JOIN transaction.financialaccount fa ON fa.accountno = ati.accountno
            JOIN transaction.accountreceivable ar ON ar.accountno = ati.accountno
            WHERE {where}""",
        *params,
    )

    params_page = params + [limit, offset]
    rows = await db.fetch(
        f"""SELECT DISTINCT
                t.transactionid,
                t.transactionno AS transaction_no,
                CAST(t.actualdate AS VARCHAR) AS actual_date,
                t.amount,
                t.authstatus AS auth_status,
                t.branchcode AS branch_code,
                t.inputer,
                t.description,
                t.referenceno AS reference_no,
                fa.accountname AS employee_name,
                ar.employeeid AS employee_id
            FROM transaction.transaction t
            JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
            JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
            JOIN transaction.financialaccount fa ON fa.accountno = ati.accountno
            JOIN transaction.accountreceivable ar ON ar.accountno = ati.accountno
            WHERE {where}
            -- SELECT DISTINCT: ORDER BY wajib memakai kolom di select list (#46).
            ORDER BY actual_date DESC, transactionid DESC
            LIMIT ${idx} OFFSET ${idx + 1}""",
        *params_page,
    )
    return [dict(r) for r in rows], int(total or 0)


async def lookup_open_cash_advance(
    employee_id: str,
    branch_code: str = "",
) -> list[dict]:
    """Return open (belum di-LPJ) CA transactions for this employee."""
    pool = get_pool()
    params: list = [employee_id]
    branch_filter = ""
    if branch_code:
        branch_filter = " AND t.branchcode = $2"
        params.append(branch_code)

    rows = await pool.fetch(
        f"""SELECT
                t.transactionid,
                t.transactionno AS transaction_no,
                CAST(t.actualdate AS VARCHAR) AS actual_date,
                t.description,
                ti.amount,
                ti.transactionitemid
            FROM transaction.transaction t
            JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
            JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
            JOIN transaction.accountreceivable ar ON ar.accountno = ati.accountno
            WHERE t.transactioncode = 'CA'
              AND t.authstatus = 'T'
              AND ati.accounttitype = 'C'
              AND ati.cattype = 'D'
              AND ar.accountreceivabletype = 'C'
              AND ar.employeeid = $1
              AND ati.returntransactionitemid IS NULL
              {branch_filter}
            ORDER BY t.actualdate DESC
            LIMIT 50""",
        *params,
    )
    return [dict(r) for r in rows]


async def create_from_payload(
    payload: dict,
    user_id: str,
    branch_code: str,
) -> int:
    """Otorisasi dispatcher — creates CAR transaction after supervisor approves.

    Returns transactionid as result_entity_id.
    """
    pool = get_pool()

    actual_date = to_posting_date(payload['actual_date'])
    ref_item_id = int(payload['ref_transaction_item_id'])
    ref_amount = float(payload['ref_amount'])
    amount = float(payload['amount'])
    cash_account_no = payload['cash_account_no']  # = cashaccount.accountno (lookup/cash-account)
    reference_no = payload.get('reference_no', '')
    description = payload.get('description', '')
    fund_entity = int(payload.get('fund_entity', 4))

    year = actual_date.year
    now = datetime.now(timezone.utc)
    now_naive = now.replace(tzinfo=None)

    async with pool.acquire() as conn:
        async with conn.transaction():
            # Cek periode akuntansi + kunci posting (shared) SEBELUM menulis apa pun
            period = await assert_posting_date_open(conn, actual_date)

            # Legacy CashAdvanceReturn: selisih uang muka vs pengembalian dibukukan lewat item
            # biaya (D/G) yang belum didukung di sini → tolak agar jurnal tidak timpang.
            if round(ref_amount, 2) != round(amount, 2):
                raise ValueError(
                    'Nominal pengembalian harus sama dengan nominal uang muka '
                    '(LPJ dengan rincian biaya belum didukung)'
                )

            # 1. Fetch original CA employee item — validates it exists and is still open
            ca_item = await conn.fetchrow(
                """SELECT ati.transactionitemid,
                          ati.accountno AS employee_accountno,
                          ati.returntransactionitemid,
                          ti.transactionid AS ca_transactionid,
                          t.transactionno AS ca_transactionno
                   FROM transaction.accounttransactionitem ati
                   JOIN transaction.transactionitem ti
                     ON ti.transactionitemid = ati.transactionitemid
                   JOIN transaction.transaction t
                     ON t.transactionid = ti.transactionid
                   WHERE ati.transactionitemid = $1
                     AND ati.accounttitype = 'C'
                     AND ati.cattype = 'D'""",
                ref_item_id,
            )
            if not ca_item:
                raise ValueError(f'CA item {ref_item_id} tidak ditemukan')
            if ca_item['returntransactionitemid'] is not None:
                raise ValueError('Uang muka ini sudah memiliki pengembalian (LPJ)')

            employee_accountno = ca_item['employee_accountno']
            ca_transaction_id = int(ca_item['ca_transactionid'])
            ca_transactionno = ca_item['ca_transactionno'] or ''

            # 2. Look up cash account (cashaccount.accountno = financial accountno)
            cash_acct = await conn.fetchrow(
                """SELECT ca.accountno, NULLIF(TRIM(ca.cashcode), '') AS cashcode
                   FROM transaction.cashaccount ca
                   WHERE ca.accountno = $1""",
                cash_account_no,
            )
            if not cash_acct:
                raise ValueError(f'Rekening kas {cash_account_no} tidak ditemukan')

            cash_financial_accountno = cash_acct['accountno']
            cash_code = cash_acct['cashcode'] or 'LAZ'
            # GL: uang muka = GlobalGLInterface GLICASHADV (EmployeeCashAdvance.GetAccountInterface);
            # kas = cashaccount.accountinterface (tanpa fallback nomor rekening)
            employee_gl = await gl_for_receivable(conn, employee_accountno)
            cash_gl = await gl_for_cash_account(conn, cash_financial_accountno)
            emp_info = await account_info(conn, employee_accountno)
            cash_info = await account_info(conn, cash_financial_accountno)
            emp_branch = emp_info['branch_code'] or branch_code
            cash_branch = cash_info['branch_code'] or branch_code

            # 3. Generate transaction number (same KK- prefix as CA)
            seq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
            transaction_no = f"KK-{year}-{branch_code}-{cash_code}-{int(seq):07d}"

            # 4. Generate journal number
            jseq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
            journal_no = f"CAR.{year}.{actual_date.month:02d}.{int(jseq):07d}"

            desc = description or f"Pengembalian {ca_transactionno}"
            journal_code = '10'

            # 5. INSERT transaction
            transaction_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transaction')"))
            await conn.execute(
                """INSERT INTO transaction.transaction
                   (transactionid, transactiondate, transactiontime, actualdate,
                    referenceno, description, inputer, transactioncode, channelcode,
                    branchcode, authstatus, isposted, journalno, amount, currencycode,
                    transactionno)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,'CAR','10',$8,'T','F',$9,$10,'IDR',$11)""",
                transaction_id, now_naive, now_naive, actual_date,
                reference_no, desc, user_id.upper(),
                branch_code, journal_no, amount, transaction_no,
            )

            # 6. Journal infrastructure
            block_id = int(await conn.fetchval("SELECT nextval('transaction.seq_journalblock')"))
            await conn.execute(
                """INSERT INTO transaction.journalblock
                   (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
                   VALUES ($1,'Transaction',$2,$3,'CORE','CAR')""",
                block_id, transaction_id, journal_no,
            )

            # 7. CAR CREDIT item — employee AR account (receivable reduces)
            car_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
            await conn.execute(
                """INSERT INTO transaction.transactionitem
                   (transactionitemid, transactionid, branchcode, currencycode,
                    mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                    description, refaccountno, accountcode, parameterjournalid)
                   VALUES ($1,$2,$3,'IDR','C',$4,1.0,$9,'A',$5,$6,$7,$8)""",
                car_item_id, transaction_id, emp_branch,
                ref_amount, desc, employee_accountno, employee_gl, journal_code,
                ref_amount,  # ekuivalenamount (double) terpisah dari amount (numeric)
            )
            await conn.execute(
                """INSERT INTO transaction.accounttransactionitem
                   (transactionitemid, accounttitype, accountno, cattype, fundentity, isupdatebalance)
                   VALUES ($1,'C',$2,'C',$3,'T')""",
                car_item_id, employee_accountno, fund_entity,
            )
            await conn.execute(
                "UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) - $2 WHERE accountno = $1",
                employee_accountno, ref_amount,
            )

            # 8. Cash DEBIT item — cash account (money coming back)
            cash_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
            await conn.execute(
                """INSERT INTO transaction.transactionitem
                   (transactionitemid, transactionid, branchcode, currencycode,
                    mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                    description, refaccountno, accountcode, parameterjournalid)
                   VALUES ($1,$2,$3,'IDR','D',$4,1.0,$9,'A',$5,$6,$7,$8)""",
                cash_item_id, transaction_id, cash_branch,
                amount, desc, cash_financial_accountno, cash_gl, journal_code,
                amount,
            )
            await conn.execute(
                """INSERT INTO transaction.accounttransactionitem
                   (transactionitemid, accountno, isupdatebalance)
                   VALUES ($1,$2,'T')""",
                cash_item_id, cash_financial_accountno,
            )
            await conn.execute(
                "UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1",
                cash_financial_accountno, amount,
            )

            posting_items = [
                PostingItem(
                    transaction_item_id=car_item_id, journal_code=journal_code, account_code=employee_gl,
                    branch_code=emp_branch, mutation_type='C', amount=Decimal(str(ref_amount)),
                    ref_account_no=employee_accountno, ref_account_name=emp_info['account_name'],
                    description=desc, source_class_id='CAReturnTransactItem',
                ),
                PostingItem(
                    transaction_item_id=cash_item_id, journal_code=journal_code, account_code=cash_gl,
                    branch_code=cash_branch, mutation_type='D', amount=Decimal(str(amount)),
                    ref_account_no=cash_financial_accountno, ref_account_name=cash_info['account_name'],
                    description=desc, source_class_id='AccountTransactionItem',
                ),
            ]
            lines = await build_lines(conn, posting_items, tx_branch_code=branch_code)
            await write_journal(
                conn, journal_no=journal_no, journal_type='CAR', tx_date=actual_date,
                period=period, description=desc, userid=user_id.upper(),
                branch_code=branch_code, source_app_ref=str(transaction_id),
                block_id=block_id, lines=lines, now=now_naive,
            )

            # 9. Mark original CA item as returned
            await conn.execute(
                "UPDATE transaction.accounttransactionitem SET returntransactionitemid = $2 WHERE transactionitemid = $1",
                ref_item_id, car_item_id,
            )

            # 10. Record return relationship
            await conn.execute(
                """INSERT INTO transaction.cashadvancereturninfo
                   (sourcetransactionid, returntransactionid, branchcode, returnamount, reimburseamount)
                   VALUES ($1,$2,$3,$4,0)""",
                ca_transaction_id, transaction_id, branch_code, amount,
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
