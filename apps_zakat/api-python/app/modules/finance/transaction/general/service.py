"""Business logic for Transaksi Umum (transactioncode='GT')."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from app.shared.accounting import (
    PostingItem, account_info, assert_posting_date_open, build_lines, gl_for_cash_account,
    gl_for_collection, gl_for_distribution, to_posting_date, write_journal,
)
from app.shared.db import get_pool
from app.shared.scope import add_branch_filter


async def list_transaksi_umum(
    branch_code: str = '',
    page: int = 1,
    limit: int = 25,
    date_from: str = '',
    date_to: str = '',
    search: str = '',
) -> tuple[list[dict], int]:
    """List GT transactions with optional filters."""
    pool = get_pool()
    offset = (page - 1) * limit

    where_parts = ["t.transactioncode = 'GT'"]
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

    if search:
        where_parts.append(
            f"(LOWER(t.transactionno) LIKE ${idx} OR LOWER(t.description) LIKE ${idx})"
        )
        params.append(f'%{search.lower()}%')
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
                t.transactionid,
                t.transactionno AS transaction_no,
                CAST(t.actualdate AS VARCHAR) AS actual_date,
                t.description,
                t.referenceno                AS reference_no,
                t.branchcode                 AS branch_code,
                t.inputer,
                t.authstatus AS auth_status,
                t.amount
            FROM transaction.transaction t
            WHERE {where}
            ORDER BY t.actualdate DESC, t.transactionid DESC
            LIMIT ${idx} OFFSET ${idx + 1}
            """,
            *params, limit, offset,
        )

    return [dict(r) for r in rows], int(total or 0)


async def get_transaksi_umum(transaction_id: int, scope_branch: str | None = None) -> dict | None:
    """Get GT transaction detail with line items."""
    pool = get_pool()
    async with pool.acquire() as conn:
        header_sql, header_params = add_branch_filter(
            """
            SELECT
                t.transactionid,
                t.transactionno AS transaction_no,
                CAST(t.actualdate AS VARCHAR) AS actual_date,
                t.description,
                t.referenceno                AS reference_no,
                t.branchcode                 AS branch_code,
                t.inputer,
                t.authstatus AS auth_status,
                t.amount
            FROM transaction.transaction t
            WHERE t.transactionid = $1 AND t.transactioncode = 'GT'
            """,
            [transaction_id],
            't.branchcode',
            scope_branch,
        )
        header = await conn.fetchrow(header_sql, *header_params)
        if not header:
            return None

        items = await conn.fetch(
            """
            SELECT
                ti.transactionitemid,
                ti.transactionitemtype       AS item_type,
                ti.refaccountno              AS account_code,
                ti.refaccountname            AS account_name,
                ti.mutationtype              AS mutation_type,
                ti.amount,
                ti.description
            FROM transaction.transactionitem ti
            WHERE ti.transactionid = $1
            ORDER BY ti.transactionitemid
            """,
            transaction_id,
        )

    return {**dict(header), 'items': [dict(i) for i in items]}


async def create_from_payload(
    payload: dict,
    user_id: str,
    branch_code: str,
) -> int:
    """Otorisasi dispatcher — creates GT transaction after approval.

    Pemetaan GL = legacy `GeneralTransaction.py:148-269` (semua item kode jurnal '10'):
    G → kode GL payload (wajib akun detail); B → `cashaccount.accountinterface`;
    C → `GetCollectionInterface(fund_entity)`; D → `GetDistributionInterface` rekening sumber dana.
    Returns transactionid as result_entity_id.
    """
    pool = get_pool()

    actual_date = to_posting_date(payload['actual_date'])
    description = payload.get('description', '') or ''
    reference_no = payload.get('reference_no', '') or ''
    items = payload['items']  # list of {account_code, account_name, mutation_type, amount, description}

    year = actual_date.year
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    total_amount = sum(
        float(i['amount']) for i in items if i['mutation_type'] == 'D'
    )

    async with pool.acquire() as conn:
        async with conn.transaction():
            # Cek periode akuntansi + kunci posting (shared) SEBELUM menulis apa pun
            period = await assert_posting_date_open(conn, actual_date)

            # 1. Generate transaction number: GT-YYYY-BRANCH-NNNNNNN
            seq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
            transaction_no = f"GT-{year}-{branch_code}-{int(seq):07d}"

            # 2. Generate journal number
            jseq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
            journal_no = f"GT001.{year}.{actual_date.month:02d}.{int(jseq):07d}"

            # Legacy GeneralTransaction: semua item SetJournalParameter('10')
            journal_code = '10'

            # 3. INSERT transaction header
            transaction_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transaction')"))
            await conn.execute(
                """INSERT INTO transaction.transaction
                   (transactionid, transactiondate, transactiontime, actualdate,
                    referenceno, description, inputer, transactioncode, channelcode,
                    branchcode, authstatus, isposted, journalno, amount, currencycode,
                    transactionno)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,'GT','10',$8,'T',false,$9,$10,'IDR',$11)""",
                transaction_id, actual_date, now_naive.time(), actual_date,
                reference_no, description, user_id.upper(),
                branch_code, journal_no, total_amount, transaction_no,
            )

            # 4. Journal block
            block_id = int(await conn.fetchval("SELECT nextval('transaction.seq_journalblock')"))
            await conn.execute(
                """INSERT INTO transaction.journalblock
                   (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
                   VALUES ($1,'Transaction',$2,$3,'CORE','GT')""",
                block_id, transaction_id, journal_no,
            )

            posting_items: list[PostingItem] = []

            # 5. INSERT transaction items
            for item in items:
                item_type = item.get('item_type', 'G')
                amount = float(item['amount'])
                item_desc = item.get('description', '') or description

                item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
                item_branch = branch_code
                source_class = 'AccountTransactionItem'

                # Handle different item types
                if item_type == 'G':
                    # Type G - GL/Ledger: GLTransactionItem (refaccountno = accountcode = GL)
                    account_code = (item['account_code'] or '').strip()
                    account_name = item['account_name']
                    mutation_type = item['mutation_type']
                    ref_no, gl_code = account_code, account_code
                    source_class = 'GLTransactionItem'

                    await conn.execute(
                        """INSERT INTO transaction.transactionitem
                           (transactionitemid, transactionid, branchcode, currencycode,
                            mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                            description, refaccountno, refaccountname, accountcode, parameterjournalid,
                            glnumber, glname)
                           VALUES ($1,$2,$3,'IDR',$4,$5,1.0,$5,'G',$6,$7,$8,$7,$9,$7,$8)""",
                        item_id, transaction_id, branch_code,
                        mutation_type, amount, item_desc,
                        account_code, account_name, journal_code,
                    )

                elif item_type == 'B':
                    # Type B - Kas/Bank
                    account_no = item['account_no']
                    account_name = item['account_name']
                    mutation_type = item['mutation_type']
                    gl_code = await gl_for_cash_account(conn, account_no)
                    item_branch = (await account_info(conn, account_no))['branch_code'] or branch_code
                    ref_no = account_no

                    await conn.execute(
                        """INSERT INTO transaction.transactionitem
                           (transactionitemid, transactionid, branchcode, currencycode,
                            mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                            description, refaccountno, refaccountname, accountcode, parameterjournalid)
                           VALUES ($1,$2,$3,'IDR',$4,$5,1.0,$5,'A',$6,$7,$8,$9,$10)""",
                        item_id, transaction_id, item_branch,
                        mutation_type, amount, item_desc,
                        account_no, account_name, gl_code, journal_code,
                    )

                    # INSERT into accounttransactionitem for cash/bank
                    await conn.execute(
                        """INSERT INTO transaction.accounttransactionitem
                           (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
                           VALUES ($1, $2, 'A', 0, 'T')""",
                        item_id, account_no,
                    )

                    # Update financial account balance
                    sign = 1 if mutation_type == 'C' else -1
                    await conn.execute(
                        """UPDATE transaction.financialaccount
                           SET balance = balance + $1
                           WHERE accountno = $2""",
                        amount * sign, account_no,
                    )

                elif item_type == 'C':
                    # Type C - Penghimpunan (Donor) - always credit
                    product_account_no = item['product_account_no']
                    product_name = item['product_name']
                    donor_id = item.get('donor_id', 0) or 0
                    fund_entity = item.get('fund_entity', 1)
                    mutation_type = 'C'
                    gl_code = await gl_for_collection(conn, product_account_no, fund_entity)
                    item_branch = (await account_info(conn, product_account_no))['branch_code'] or branch_code
                    ref_no = product_account_no
                    source_class = 'DonorTransactionItem'

                    await conn.execute(
                        """INSERT INTO transaction.transactionitem
                           (transactionitemid, transactionid, branchcode, currencycode,
                            mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                            description, refaccountno, refaccountname, accountcode, parameterjournalid)
                           VALUES ($1,$2,$3,'IDR','C',$4,1.0,$4,'A',$5,$6,$7,$8,$9)""",
                        item_id, transaction_id, item_branch,
                        amount, item_desc, product_account_no, product_name, gl_code, journal_code,
                    )

                    # INSERT into accounttransactionitem for collection
                    await conn.execute(
                        """INSERT INTO transaction.accounttransactionitem
                           (transactionitemid, accountno, accounttitype, fundentity,
                            isupdatebalance, donorid)
                           VALUES ($1, $2, 'D', $3, 'T', $4)""",
                        item_id, product_account_no, fund_entity, donor_id,
                    )
                    account_name = product_name

                elif item_type == 'D':
                    # Type D - Penyaluran (Distribution)
                    dist_account_no = item['dist_account_no']
                    dist_account_name = item['dist_account_name']
                    fund_account_no = item['fund_account_no']
                    ashnaf = item['ashnaf']
                    fund_entity = item.get('fund_entity', 1)
                    mutation_type = item['mutation_type']
                    gl_code = await gl_for_distribution(conn, fund_account_no, dist_account_no, ashnaf)
                    item_branch = (await account_info(conn, dist_account_no))['branch_code'] or branch_code
                    ref_no = dist_account_no
                    source_class = 'ZakahDistTransactItem'

                    await conn.execute(
                        """INSERT INTO transaction.transactionitem
                           (transactionitemid, transactionid, branchcode, currencycode,
                            mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                            description, refaccountno, refaccountname, accountcode, parameterjournalid)
                           VALUES ($1,$2,$3,'IDR',$4,$5,1.0,$5,'A',$6,$7,$8,$9,$10)""",
                        item_id, transaction_id, item_branch,
                        mutation_type, amount, item_desc,
                        dist_account_no, dist_account_name, gl_code, journal_code,
                    )

                    # INSERT into accounttransactionitem for distribution
                    await conn.execute(
                        """INSERT INTO transaction.accounttransactionitem
                           (transactionitemid, accountno, accounttitype, fundentity,
                            isupdatebalance, ashnaf, distributionitemaccount, fundaccountno)
                           VALUES ($1, $2, 'Z', $3, 'T', $4, $5, $6)""",
                        item_id, dist_account_no, fund_entity, ashnaf, dist_account_no, fund_account_no,
                    )
                    account_name = dist_account_name

                else:
                    raise ValueError(f"Unknown item_type: {item_type}")

                posting_items.append(PostingItem(
                    transaction_item_id=item_id, journal_code=journal_code, account_code=gl_code,
                    branch_code=item_branch, mutation_type=mutation_type, amount=Decimal(str(amount)),
                    ref_account_no=ref_no, ref_account_name=account_name, description=item_desc,
                    source_class_id=source_class,
                ))

            # Journal (legacy CreateJournalData + CreateDirectJournalItems)
            lines = await build_lines(conn, posting_items, tx_branch_code=branch_code)
            await write_journal(
                conn, journal_no=journal_no, journal_type='GT', tx_date=actual_date,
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


async def lookup_kasbank(search: str = '', branch_code: str = '') -> list[dict]:
    """Search rekening kas/bank dari financialaccount."""
    pool = get_pool()
    params: list = []
    idx = 1

    where_parts = ['1=1']

    if search:
        where_parts.append(
            f"(LOWER(accountno) LIKE ${idx} OR LOWER(accountname) LIKE ${idx})"
        )
        params.append(f'%{search.lower()}%')
        idx += 1

    where = ' AND '.join(where_parts)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT
                accountno   AS account_no,
                accountname AS account_name
            FROM transaction.financialaccount
            WHERE financialaccounttype = 'C' AND ({where})
            ORDER BY accountname ASC
            LIMIT 20
            """,
            *params,
        )

    return [dict(r) for r in rows]


async def lookup_produk(search: str = '', branch_code: str = '', fund_entity: int = 0) -> list[dict]:
    """Search product account untuk penghimpunan (dari productaccount + financialaccount)."""
    pool = get_pool()
    params: list = []
    idx = 1

    # Penghimpunan products: numeric-prefix account codes (0101..., 0102..., 0501...)
    where_parts = ["pa.accountno ~ '^[0-9]'"]

    if search:
        where_parts.append(
            f"(LOWER(pa.accountno) LIKE ${idx} OR LOWER(fa.accountname) LIKE ${idx})"
        )
        params.append(f'%{search.lower()}%')
        idx += 1

    where = ' AND '.join(where_parts)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT
                pa.accountno            AS account_no,
                COALESCE(fa.accountname, pa.accountno) AS account_name
            FROM transaction.productaccount pa
            LEFT JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
            WHERE {where}
            ORDER BY fa.accountname ASC NULLS LAST
            LIMIT 20
            """,
            *params,
        )

    return [dict(r) for r in rows]


async def lookup_penyaluran(search: str = '') -> list[dict]:
    """Search program penyaluran (productaccount dengan prefix huruf: GBK..., GBI..., Z1BS...)."""
    pool = get_pool()
    params: list = []
    idx = 1

    # Distribution programs: alpha-prefix account codes (GBK..., GBI..., Z1BS...)
    where_parts = [
        "pa.accountno ~ '^[A-Za-z]'",
    ]

    if search:
        where_parts.append(
            f"(LOWER(pa.accountno) LIKE ${idx} OR LOWER(fa.accountname) LIKE ${idx})"
        )
        params.append(f'%{search.lower()}%')
        idx += 1

    where = ' AND '.join(where_parts)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT
                pa.accountno            AS account_no,
                COALESCE(fa.accountname, pa.accountno) AS account_name
            FROM transaction.productaccount pa
            LEFT JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
            WHERE {where}
            ORDER BY fa.accountname ASC NULLS LAST
            LIMIT 20
            """,
            *params,
        )

    return [dict(r) for r in rows]


async def lookup_donor(search: str = '', scope_branch: str | None = None) -> list[dict]:
    """Search donor.

    S1: `scope_branch` terisi (user single-branch) → hanya donatur cabang itu
    (`fund.donor.branchcode`); kosong (all-access) → tanpa filter.
    """
    pool = get_pool()
    params: list = []
    idx = 1

    where_parts = []

    if search:
        where_parts.append(
            f"(LOWER(donorname) LIKE ${idx} OR LOWER(donorno) LIKE ${idx})"
        )
        params.append(f'%{search.lower()}%')
        idx += 1

    if scope_branch:
        where_parts.append(f"branchcode = ${idx}")
        params.append(scope_branch)
        idx += 1

    where = ' AND '.join(where_parts) if where_parts else '1=1'

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT
                donorid   AS donor_id,
                donorname AS donor_name,
                donorno   AS donor_no
            FROM fund.donor
            WHERE {where}
            ORDER BY donorname ASC
            LIMIT 20
            """,
            *params,
        )

    return [dict(r) for r in rows]
