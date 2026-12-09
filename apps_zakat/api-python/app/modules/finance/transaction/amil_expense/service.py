"""Business logic for Pengeluaran Amil (transactioncode='CO').

Model verified against legacy scripts/Transaction/CashOut.py.
Mirrors the proven journal/balance pattern of general_service.py.

A Pengeluaran Amil transaction posts 2 kinds of legs:
  1. GL expense debit    — amil expense account (310301-*), mutationtype 'D', parameterjournalid '10'
  2. destination credit  — the chosen kas/bank account, 'C', total, pjid '10'
Each account leg also writes accounttransactionitem + updates financialaccount.balance,
and every leg writes a journalitem under one journalblock/journal (mirrors transaksi_umum).

DELTA vs amil_income (CI):
  - Journal direction REVERSED: GL='D' (Debit Expense), Account='C' (Kredit Cash out)
  - account_type='X' (Expense, not 'I' Income)
  - NO isamilaccount filter for bank lookup (all active accounts allowed)
  - Grid simpler: no cash_account_no/fund_product columns
  - Default payment_type='K' (Kas), not 'B' (Bank)
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from app.shared.accounting import (
    PostingItem, account_info, assert_posting_date_open, build_lines, gl_for_cash_account,
    to_posting_date, write_journal,
)
from app.shared.db import get_pool
from app.shared.scope import add_branch_filter

# amil expense accounts live under 310301 BEBAN AMIL (account_type='X')
_GL_AMIL_PREFIX = '31'


async def list_amil_expense(
    branch_code: str = '',
    page: int = 1,
    limit: int = 25,
    date_from: str = '',
    date_to: str = '',
) -> tuple[list[dict], int]:
    """List CO transactions with optional filters."""
    pool = get_pool()
    offset = (page - 1) * limit

    where_parts = ["t.transactioncode = 'CO'"]
    params: list = []
    idx = 1

    if branch_code:
        where_parts.append(f't.branchcode = ${idx}')
        params.append(branch_code)
        idx += 1
    if date_from:
        where_parts.append(f'CAST(t.actualdate AS DATE) >= ${idx}')
        params.append(date.fromisoformat(date_from))
        idx += 1
    if date_to:
        where_parts.append(f'CAST(t.actualdate AS DATE) <= ${idx}')
        params.append(date.fromisoformat(date_to))
        idx += 1

    where = ' AND '.join(where_parts)

    async with pool.acquire() as conn:
        total = await conn.fetchval(
            f'SELECT COUNT(DISTINCT t.transactionid) FROM transaction.transaction t WHERE {where}',
            *params,
        )
        rows = await conn.fetch(
            f"""
            SELECT
                t.transactionid                 AS id,
                t.transactionno,
                CAST(t.actualdate AS VARCHAR) AS actual_date,
                COALESCE(t.channelaccountno, '') AS bank_account_no,
                COALESCE(fa.accountname, '')    AS bank_account_name,
                CAST(t.amount AS NUMERIC(18,2)) AS total_amount,
                COALESCE(t.referenceno, '')     AS reference_no,
                COALESCE(t.description, '')      AS description,
                COALESCE(t.inputer, '')          AS inputer,
                t.branchcode                     AS branch_code,
                t.authstatus                     AS auth_status,
                COALESCE(t.authuser, '')         AS auth_user,
                CASE WHEN t.authdate IS NULL THEN '' ELSE CAST(t.authdate AS VARCHAR) END AS auth_date,
                COALESCE(t.channelcode, '')      AS channel_code,
                CASE WHEN t.authstatus = 'T' THEN 'AUTHORIZED' ELSE 'PENDING' END AS status
            FROM transaction.transaction t
            LEFT JOIN transaction.financialaccount fa ON fa.accountno = t.channelaccountno
            WHERE {where}
            ORDER BY t.actualdate DESC, t.transactionid DESC
            LIMIT ${idx} OFFSET ${idx + 1}
            """,
            *params, limit, offset,
        )

    return [dict(r) for r in rows], int(total or 0)


async def get_amil_expense(transaction_id: int, scope_branch: str | None = None) -> dict | None:
    """Get CO transaction detail with GL line items."""
    pool = get_pool()
    async with pool.acquire() as conn:
        header_sql, header_params = add_branch_filter(
            """
            SELECT
                t.transactionid,
                t.transactionno,
                CAST(t.actualdate AS VARCHAR) AS actual_date,
                COALESCE(t.channelaccountno, '') AS bank_account_no,
                COALESCE(fa.accountname, '')    AS bank_account_name,
                COALESCE(t.referenceno, '')     AS reference_no,
                COALESCE(t.description, '')      AS description,
                CAST(COALESCE(t.rate, 1.0) AS NUMERIC(15,4)) AS rate,
                CAST(t.amount AS NUMERIC(18,2)) AS total_amount,
                COALESCE(t.inputer, '')          AS inputer,
                t.branchcode                     AS branch_code,
                COALESCE(t.paidto, '')           AS paid_to,
                COALESCE(t.receivedfrom, '')     AS received_from,
                t.authstatus                     AS auth_status,
                COALESCE(t.authuser, '')         AS auth_user,
                CASE WHEN t.authdate IS NULL THEN '' ELSE CAST(t.authdate AS VARCHAR) END AS auth_date,
                COALESCE(t.channelcode, '')      AS channel_code,
                CASE WHEN t.authstatus = 'T' THEN 'AUTHORIZED' ELSE 'PENDING' END AS status
            FROM transaction.transaction t
            LEFT JOIN transaction.financialaccount fa ON fa.accountno = t.channelaccountno
            WHERE t.transactionid = $1 AND t.transactioncode = 'CO'
            """,
            [transaction_id],
            't.branchcode',
            scope_branch,
        )
        header = await conn.fetchrow(header_sql, *header_params)
        if not header:
            return None

        # GL expense items only (type 'G'); the kas/bank legs are internal postings
        items = await conn.fetch(
            """
            SELECT
                ti.transactionitemid                 AS transaction_item_id,
                ti.accountcode                        AS account_code,
                -- transactionitem tidak punya kolom accountname; nama GL ada di refaccountname/glname
                COALESCE(ti.refaccountname, ti.glname, '') AS account_name,
                CAST(ti.amount AS NUMERIC(18,2))      AS amount,
                COALESCE(ti.currencycode, 'IDR')      AS currency_code,
                CAST(COALESCE(ti.rate, 1.0) AS NUMERIC(15,4)) AS rate,
                CAST(COALESCE(ti.ekuivalenamount, ti.amount) AS NUMERIC(18,2)) AS ekuivalen_amount,
                ti.mutationtype                       AS mutation_type,
                COALESCE(ti.description, '')          AS description
            FROM transaction.transactionitem ti
            WHERE ti.transactionid = $1 AND ti.transactionitemtype = 'G'
            ORDER BY ti.transactionitemid
            """,
            transaction_id,
        )

    return {**dict(header), 'items': [dict(i) for i in items]}


async def _resolve_account(conn, accountno: str) -> dict:
    """Resolve a cash/bank account's GL code, name, currency and cashcode."""
    # GL code of a cash/bank account is held in cashaccount.accountinterface
    row = await conn.fetchrow(
        """
        SELECT
            COALESCE(NULLIF(ca.accountinterface, ''), fa.accountcode, '') AS gl_code,
            COALESCE(fa.accountname, '')   AS account_name,
            COALESCE(fa.currencycode, ca.accountcurrency, 'IDR') AS currency_code,
            COALESCE(NULLIF(ca.cashcode, ''), '') AS cash_code
        FROM transaction.cashaccount ca
        LEFT JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
        WHERE ca.accountno = $1
        """,
        accountno,
    )
    return dict(row) if row else {
        'gl_code': '', 'account_name': '', 'currency_code': 'IDR', 'cash_code': '',
    }


async def create_from_payload(
    payload: dict,
    user_id: str,
    branch_code: str,
) -> int:
    """Otorisasi dispatcher — creates the CO transaction after approval.

    Returns transactionid (result_entity_id).
    """
    pool = get_pool()

    actual_date = to_posting_date(payload['actual_date'])
    payment_type = (payload.get('payment_type') or 'K').upper()  # 'K' | 'C' | 'B'
    description = payload.get('description', '') or ''
    reference_no = payload.get('reference_no', '') or ''
    paid_to = payload.get('paid_to', '') or ''
    received_from = payload.get('received_from', '') or user_id.upper()
    dest_account_no = payload.get('bank_account_no', '') or payload.get('petty_cash_account_no', '') or ''
    rate = float(payload.get('rate', 1.0) or 1.0)
    items = payload.get('items', [])

    if not items:
        raise ValueError('Minimal 1 item GL account wajib')
    if not dest_account_no:
        raise ValueError('Rekening kas/bank pengeluaran wajib diisi')

    year = actual_date.year
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    channel_code = 'P' if payment_type == 'K' else 'R'
    total_amount = sum(float(i.get('amount', 0)) for i in items)

    async with pool.acquire() as conn:
        async with conn.transaction():
            # Cek periode akuntansi + kunci posting (shared) SEBELUM menulis apa pun
            period = await assert_posting_date_open(conn, actual_date)
            dest = await _resolve_account(conn, dest_account_no)
            # GL kas/bank = cashaccount.accountinterface (tanpa fallback; legacy GetAccountInterface)
            dest_gl = await gl_for_cash_account(conn, dest_account_no)
            dest_branch = (await account_info(conn, dest_account_no))['branch_code'] or branch_code
            posting_items: list[PostingItem] = []
            currency = dest['currency_code'] or 'IDR'
            cash_code = dest['cash_code'] or dest_account_no

            # 1. Numbers: KK-YYYY-BRANCH-CASHCODE-SEQ7 ; journal CO001.YYYY.MM.SEQ7
            voucher_code = await conn.fetchval(
                "SELECT vouchercode FROM transaction.transactiontype WHERE transactioncode = 'CO'"
            ) or 'KK'
            seq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
            transaction_no = f"{voucher_code}-{year}-{branch_code}-{cash_code}-{int(seq):07d}"
            jseq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
            journal_no = f"CO001.{year}.{actual_date.month:02d}.{int(jseq):07d}"

            # 2. Header
            transaction_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transaction')"))
            await conn.execute(
                """INSERT INTO transaction.transaction
                   (transactionid, transactiondate, transactiontime, actualdate,
                    referenceno, description, inputer, transactioncode, channelcode,
                    branchcode, authstatus, isposted, journalno, amount, currencycode,
                    transactionno, channelaccountno, paidto, receivedfrom, rate)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,'CO',$8,$9,'T','F',$10,$11,$12,$13,$14,$15,$16,$17)""",
                transaction_id, now_naive, now_naive, actual_date,
                reference_no, description, user_id.upper(), channel_code, branch_code,
                journal_no, total_amount, currency, transaction_no,
                dest_account_no, paid_to, received_from, rate,
            )

            # 3. Journal block + journal header
            block_id = int(await conn.fetchval("SELECT nextval('transaction.seq_journalblock')"))
            await conn.execute(
                """INSERT INTO transaction.journalblock
                   (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
                   VALUES ($1,'Transaction',$2,$3,'CORE','CO')""",
                block_id, transaction_id, journal_no,
            )

            def _post(item_id: int, journal_code: str, gl: str, mutation: str, amount: float,
                      desc: str, ref_no: str, ref_name: str | None, item_branch: str,
                      source_class: str, currency: str = 'IDR', item_rate: float = 1.0,
                      product_id: int | None = None) -> None:
                posting_items.append(PostingItem(
                    transaction_item_id=item_id, journal_code=journal_code, account_code=gl,
                    branch_code=item_branch, mutation_type=mutation, amount=Decimal(str(amount)),
                    currency_code=currency or 'IDR', rate=Decimal(str(item_rate)),
                    ref_account_no=ref_no, ref_account_name=ref_name, description=desc,
                    source_class_id=source_class, product_id=product_id,
                ))

            # 4. GL expense items (debit) — DELTA: mutationtype='D' vs amil_income 'C'
            for item in items:
                amount = float(item.get('amount', 0))
                item_rate = float(item.get('rate', 1.0) or 1.0)
                account_code = (item.get('account_code', '') or '').strip()
                if not account_code:
                    raise ValueError('Kode akun GL item wajib diisi')
                account_name = item.get('account_name', '') or ''
                item_desc = item.get('description', '') or description
                item_currency = item.get('currency_code', 'IDR') or 'IDR'

                gl_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
                await conn.execute(
                    """INSERT INTO transaction.transactionitem
                       (transactionitemid, transactionid, branchcode, currencycode,
                        mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                        description, refaccountno, refaccountname, accountcode,
                        parameterjournalid, glnumber, glname)
                       VALUES ($1,$2,$3,$4,'D',$5,$6,$7,'G',$8,$9,$10,$9,'10',$9,$10)""",
                    gl_item_id, transaction_id, branch_code, item_currency,
                    amount, item_rate, amount * item_rate, item_desc,
                    account_code, account_name,
                )
                # GL expense item is debited → posting to debit side
                _post(gl_item_id, '10', account_code, 'D', amount, item_desc, account_code,
                      account_name, branch_code, 'GLTransactionItem', item_currency, item_rate)

            # 5. Destination kas/bank credit (total) — DELTA: mutationtype='C' vs amil_income 'D'
            dest_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
            await conn.execute(
                """INSERT INTO transaction.transactionitem
                   (transactionitemid, transactionid, branchcode, currencycode,
                    mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                    description, refaccountno, refaccountname, accountcode, parameterjournalid)
                   VALUES ($1,$2,$3,$4,'C',$5,$6,$7,'A',$8,$9,$10,$11,'10')""",
                dest_item_id, transaction_id, dest_branch, currency,
                total_amount, rate, total_amount * rate, description,
                dest_account_no, dest['account_name'], dest_gl,
            )
            await conn.execute(
                """INSERT INTO transaction.accounttransactionitem
                   (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
                   VALUES ($1, $2, 'A', 0, 'T')""",
                dest_item_id, dest_account_no,
            )
            # destination kas/bank is credited (disbursement) → asset balance decreases
            await conn.execute(
                "UPDATE transaction.financialaccount SET balance = balance - $1 WHERE accountno = $2",
                total_amount, dest_account_no,
            )
            # GL expense is debited side, bank/kas is credited side
            _post(dest_item_id, '10', dest_gl, 'C', total_amount, description, dest_account_no,
                  dest['account_name'], dest_branch, 'AccountTransactionItem', currency, rate)

            lines = await build_lines(conn, posting_items, tx_branch_code=branch_code)
            await write_journal(
                conn, journal_no=journal_no, journal_type='CO', tx_date=actual_date,
                period=period, description=description, userid=user_id.upper(),
                branch_code=branch_code, source_app_ref=str(transaction_id),
                block_id=block_id, lines=lines, now=now_naive,
            )

            # 6. History
            hist_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transhistoryofchanges')"))
            await conn.execute(
                """INSERT INTO transaction.transhistoryofchanges
                   (historyid, transactionid, transactionno, userid, processtime, changetype)
                   VALUES ($1,$2,$3,$4,$5,'I')""",
                hist_id, transaction_id, transaction_no, user_id.upper(), now_naive,
            )

    return transaction_id


async def get_bank_accounts_lookup(
    branch_code: str = '',
) -> list[dict]:
    """Lookup bank/kas accounts (TANPA isamilaccount filter — DELTA vs amil_income).

    For CO (pengeluaran), all active bank accounts can be used.
    """
    pool = get_pool()
    where_parts = ["COALESCE(fa.status, 'A') = 'A'"]
    params: list = []
    idx = 1
    if branch_code:
        where_parts.append(f'fa.branchcode = ${idx}')
        params.append(branch_code)
        idx += 1
    where = ' AND '.join(where_parts)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT
                ca.accountno                       AS account_no,
                COALESCE(fa.accountname, ca.accountno) AS account_name,
                COALESCE(ca.bankname, '')          AS bank_name,
                COALESCE(NULLIF(ca.cashcode, ''), ca.accountno) AS cash_code,
                COALESCE(fa.currencycode, ca.accountcurrency, 'IDR') AS currency_code,
                COALESCE(fa.status, 'A')           AS status,
                COALESCE(fa.branchcode, '')        AS branch_code
            FROM transaction.cashaccount ca
            LEFT JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
            WHERE {where}
            ORDER BY account_name
            """,
            *params,
        )
    return [dict(r) for r in rows]


async def get_petty_cash_accounts_lookup(
    branch_code: str = '',
) -> list[dict]:
    """Lookup petty cash accounts (kas kecil) for Kas payment type."""
    pool = get_pool()
    where_parts = ["COALESCE(fa.status, 'A') = 'A'"]
    params: list = []
    idx = 1
    if branch_code:
        where_parts.append(f'fa.branchcode = ${idx}')
        params.append(branch_code)
        idx += 1
    where = ' AND '.join(where_parts)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT
                ca.accountno                       AS account_no,
                COALESCE(fa.accountname, ca.accountno) AS account_name,
                COALESCE(NULLIF(ca.cashcode, ''), ca.accountno) AS cash_code,
                COALESCE(fa.currencycode, ca.accountcurrency, 'IDR') AS currency_code,
                COALESCE(fa.status, 'A')           AS status,
                COALESCE(fa.branchcode, '')        AS branch_code
            FROM transaction.cashaccount ca
            LEFT JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
            WHERE {where}
            ORDER BY account_name
            """,
            *params,
        )
    return [dict(r) for r in rows]


async def get_gl_accounts_lookup(
    branch_code: str = '',
    search: str = '',
) -> list[dict]:
    """Lookup amil expense GL accounts (account_type='X', leaf, 310301-* family).

    DELTA vs amil_income: account_type='X' (Expense) not 'I' (Income).
    """
    pool = get_pool()
    # Legacy fCashOut filter (fCashOut_intr.py:109): fl_cpa_AccountCode='310301' AND account_type='X'.
    # fl_cpa_accountcode (the amil cost-posting classifier), NOT fl_parent_account — the latter is
    # the COA-hierarchy parent and would return nothing. 310301='SALDO DANA AMIL' scopes to Beban Amil (530xxx).
    where_parts = [
        "c.account_type = 'X'",
        "c.is_detail = 'T'",
        "c.fl_cpa_accountcode = '310301'",
    ]
    params: list = []
    idx = 1
    if search:
        where_parts.append(f"(LOWER(c.account_code) LIKE ${idx} OR LOWER(c.account_name) LIKE ${idx})")
        params.append(f'%{search.lower()}%')
        idx += 1
    where = ' AND '.join(where_parts)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT
                c.account_code                   AS account_code,
                c.account_name                   AS account_name,
                c.account_type                   AS account_type,
                COALESCE(c.fl_parent_account, '') AS parent_account_code,
                COALESCE(p.account_name, '')     AS parent_account_name,
                'A'                              AS status
            FROM transaction.account c
            LEFT JOIN transaction.account p ON p.account_code = c.fl_parent_account
            WHERE {where}
            ORDER BY c.account_code
            """,
            *params,
        )
    return [dict(r) for r in rows]


async def lookup_budget(
    search: str = '',
) -> list[dict]:
    """Lookup budget (kode budget + pemilik) for amil expense grid items.

    amil_expense grid carries budget_code/budget_owner (visible) — DELTA vs amil_income
    which had no budget columns. Mirrors cash_advance.lookup_budget; aliases ownername
    to budget_owner so the FE LookupBudget shape matches directly.
    """
    pool = get_pool()
    # Schema: transaction.budget(budgetcode, ownerid, budgettype, isdetail) — no isactive column;
    # owner via transaction.budgetowner(ownerid, ownername). All live budgets are budgettype='Y'.
    where_parts = ["b.budgettype = 'Y'"]
    params: list = []
    idx = 1
    if search:
        where_parts.append(f"LOWER(b.budgetcode) LIKE ${idx}")
        params.append(f'%{search.lower()}%')
        idx += 1
    where = ' AND '.join(where_parts)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT
                b.budgetcode               AS budget_code,
                COALESCE(bo.ownername, '') AS budget_owner
            FROM transaction.budget b
            LEFT JOIN transaction.budgetowner bo ON bo.ownerid = b.ownerid
            WHERE {where}
            ORDER BY b.budgetcode
            LIMIT 50
            """,
            *params,
        )
    return [dict(r) for r in rows]


async def get_next_transaction_number(
    payment_type: str = 'K',
    branch_code: str = '',
    bank_account_no: str = '',
) -> dict:
    """Preview the next CO transaction number (sequence not consumed)."""
    pool = get_pool()
    year = datetime.now(timezone.utc).year

    async with pool.acquire() as conn:
        voucher_code = await conn.fetchval(
            "SELECT vouchercode FROM transaction.transactiontype WHERE transactioncode = 'CO'"
        ) or 'KK'
        cash_code = bank_account_no or 'IDR'
        if bank_account_no:
            acc = await _resolve_account(conn, bank_account_no)
            cash_code = acc['cash_code'] or bank_account_no
        seq = await conn.fetchval("SELECT last_value FROM transaction.seq_transactionnumber")

    next_seq = int(seq or 0) + 1
    prefix = f"{voucher_code}-{year}-{branch_code}-{cash_code}"
    return {
        'next_number': f"{prefix}-{next_seq:07d}",
        'prefix': prefix,
        'sequence': next_seq,
    }
