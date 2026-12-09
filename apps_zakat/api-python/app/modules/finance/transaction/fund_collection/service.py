from __future__ import annotations
from datetime import date, datetime, timezone
from decimal import Decimal

from app.modules.finance.transaction.fund_distribution.repo import get_cashaccount, get_branch_cash
from app.modules.finance.transaction.fund_collection.schema import (
    CHANNEL_CODE_MAP, PenghimpunanCreate, PenghimpunanCreateResult,
)
from app.modules.finance.transaction.fund_collection.repo import search_donors
from app.shared.accounting import (
    PostingItem, account_info, assert_posting_date_open, build_lines,
    gl_for_cash_account, gl_for_collection, to_posting_date, write_journal,
)
from app.shared.db import get_pool


async def lookup_donor(search: str = '', scope_branch: str | None = None) -> list[dict]:
    """Lookup donatur form penghimpunan (S1: single-branch → donatur cabangnya saja)."""
    return await search_donors((search or '').strip(), branch=scope_branch or None)


async def _get_or_create_batch(
    conn, actual_date: date, user_id: str, branch_code: str, now: datetime,
) -> int:
    row = await conn.fetchrow(
        """SELECT batchid FROM transaction.transactionbatch
           WHERE DATE(batchdate) = $1 AND UPPER(inputer) = $2 AND branchcode = $3
           ORDER BY batchid DESC LIMIT 1""",
        actual_date, user_id.upper(), branch_code,
    )
    if row:
        return int(row['batchid'])
    batch_id = await conn.fetchval("SELECT nextval('transaction.seq_transactionbatch')")
    await conn.execute(
        """INSERT INTO transaction.transactionbatch
           (batchid, batchdate, description, inputer, branchcode, isclosed, isposted)
           VALUES ($1, $2, 'Penghimpunan Dana', $3, $4, 'F', 'F')""",
        int(batch_id), actual_date, user_id.upper(), branch_code,
    )
    return int(batch_id)


async def _resolve_payment(
    conn, req: PenghimpunanCreate, branch_code: str,
) -> tuple[str, str, str]:
    """Return (payment_accountno, payment_interface_coa, cash_code)."""
    if req.payment_type == 'B':
        ca = await get_cashaccount(req.payment_account_no or '')
        if not ca:
            raise ValueError(f'Rekening bank {req.payment_account_no} tidak ditemukan')
        return (
            ca['accountno'],
            ca.get('accountinterface') or ca['accountno'],
            ca.get('cashcode') or 'BANK',
        )
    elif req.payment_type == 'K':
        ca = await get_cashaccount(req.payment_account_no or '')
        if not ca:
            raise ValueError(f'Rekening kas kecil {req.payment_account_no} tidak ditemukan')
        return (
            ca['accountno'],
            ca.get('accountinterface') or ca['accountno'],
            ca.get('cashcode') or 'KAS',
        )
    elif req.payment_type == 'C':
        ca = await get_branch_cash(branch_code, req.currency_code)
        if not ca:
            raise ValueError(f'Rekening kas cabang {branch_code} tidak ditemukan')
        return (
            ca['accountno'],
            ca.get('accountinterface') or ca['accountno'],
            'KAS',
        )
    elif req.payment_type == 'A':
        code = req.asset_code or ''
        return (code, code, 'ASET')
    raise ValueError(f'payment_type tidak dikenal: {req.payment_type}')


async def create_fund_collection(
    req: PenghimpunanCreate,
    user_id: str,
    branch_code: str,
) -> PenghimpunanCreateResult:
    pool = get_pool()
    now = datetime.now(timezone.utc)
    now_naive = now.replace(tzinfo=None)
    actual_date = to_posting_date(req.actual_date)
    year = actual_date.year

    # Legacy Collection.py:139-144 — kode jurnal '15' (RAK) bila cabang produk ≠ cabang transaksi
    journal_code = '10' if req.product_branch_code == branch_code else '15'
    total_amount = sum(item.amount for item in req.items)
    channel_code = CHANNEL_CODE_MAP[req.payment_type]

    async with pool.acquire() as conn:
        async with conn.transaction():
            # Cek periode akuntansi + kunci posting (shared) SEBELUM menulis apa pun
            period = await assert_posting_date_open(conn, actual_date)
            batch_id = await _get_or_create_batch(conn, actual_date, user_id, branch_code, now)
            payment_acctno, _payment_coa, cash_code = await _resolve_payment(conn, req, branch_code)
            # GL kaki kas/bank = cashaccount.accountinterface; aset (A) = kode GL aset langsung
            if req.payment_type == 'A':
                payment_gl = (req.asset_code or '').strip()
                payment_branch = branch_code
                payment_name = None
            else:
                payment_gl = await gl_for_cash_account(conn, payment_acctno)
                pinfo = await account_info(conn, payment_acctno)
                payment_branch = pinfo['branch_code'] or branch_code
                payment_name = pinfo['account_name']

            seq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
            transaction_no = f"KM-{year}-{branch_code}-{cash_code}-{int(seq):07d}"

            jseq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
            journal_no = f"SD001.{year}.{actual_date.month:02d}.{int(jseq):07d}"

            transaction_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transaction')"))
            await conn.execute(
                """INSERT INTO transaction.transaction
                   (transactionid, transactiondate, transactiontime, actualdate,
                    referenceno, description, inputer, transactioncode, channelcode,
                    branchcode, authstatus, isposted, batchid,
                    donorid, donorno, donorname, marketerid,
                    paidto, amount, currencycode, rate,
                    transactionno, channelaccountno, sponsorid, volunteerid)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,'SD001',$8,$9,'P','F',$10,
                           $11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22)""",
                transaction_id, actual_date, now_naive, actual_date,
                req.reference_no, req.description, user_id.upper(),
                channel_code, branch_code, batch_id,
                req.donor_id, req.donor_no, req.donor_name, req.marketer_id,
                req.paid_to or user_id.upper(),
                total_amount, req.currency_code, req.rate,
                transaction_no,
                payment_acctno if req.payment_type != 'A' else req.asset_code,
                req.sponsor_id, req.volunteer_id,
            )

            block_id = int(await conn.fetchval("SELECT nextval('transaction.seq_journalblock')"))
            await conn.execute(
                """INSERT INTO transaction.journalblock
                   (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
                   VALUES ($1,'Transaction',$2,$3,'CORE','SD001')""",
                block_id, transaction_id, journal_no,
            )

            posting_items: list[PostingItem] = []

            # Product items: credit (uang masuk ke dana)
            for item in req.items:
                item_gl = await gl_for_collection(conn, item.account_no, item.fund_entity)
                info = await account_info(conn, item.account_no)
                item_branch = info['branch_code'] or branch_code
                item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
                await conn.execute(
                    """INSERT INTO transaction.transactionitem
                       (transactionitemid, transactionid, branchcode, currencycode,
                        mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                        description, refaccountno, refaccountname, accountcode, parameterjournalid)
                       VALUES ($1,$2,$3,$4,'C',$5,$6,$7,'A',$8,$9,$10,$11,$12)""",
                    item_id, transaction_id, item_branch, req.currency_code,
                    item.amount, req.rate, item.amount * req.rate,
                    item.description or req.description,
                    item.account_no, info['account_name'], item_gl, journal_code,
                )
                await conn.execute(
                    """INSERT INTO transaction.accounttransactionitem
                       (transactionitemid, accounttitype, accountno,
                        fundentity, isupdatebalance)
                       VALUES ($1,'D',$2,$3,'T')""",
                    item_id, item.account_no, item.fund_entity,
                )
                # Uang masuk: balance bertambah
                await conn.execute(
                    "UPDATE transaction.financialaccount SET balance = COALESCE(balance,0) + $2 WHERE accountno = $1",
                    item.account_no, item.amount,
                )
                posting_items.append(PostingItem(
                    transaction_item_id=item_id, journal_code=journal_code, account_code=item_gl,
                    branch_code=item_branch, mutation_type='C', amount=Decimal(str(item.amount)),
                    currency_code=req.currency_code, rate=Decimal(str(req.rate)),
                    ref_account_no=item.account_no, ref_account_name=info['account_name'],
                    description=item.description or req.description,
                    source_class_id='DonorTransactionItem', product_id=item.product_id,
                    percentage_of_amil=Decimal(str(item.percentage_of_amil)),
                ))

            # Payment item: debit (kas/bank diterima)
            pay_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
            await conn.execute(
                """INSERT INTO transaction.transactionitem
                   (transactionitemid, transactionid, branchcode, currencycode,
                    mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                    description, refaccountno, refaccountname, accountcode, parameterjournalid)
                   VALUES ($1,$2,$3,$4,'D',$5,$6,$7,$8,$9,$10,$11,$12,$13)""",
                pay_item_id, transaction_id, payment_branch, req.currency_code,
                total_amount, req.rate, total_amount * req.rate,
                'G' if req.payment_type == 'A' else 'A',
                req.description, payment_acctno, payment_name, payment_gl, journal_code,
            )
            if req.payment_type != 'A':
                await conn.execute(
                    """INSERT INTO transaction.accounttransactionitem
                       (transactionitemid, accountno, isupdatebalance)
                       VALUES ($1,$2,'T')""",
                    pay_item_id, payment_acctno,
                )
                await conn.execute(
                    "UPDATE transaction.financialaccount SET balance = COALESCE(balance,0) + $2 WHERE accountno = $1",
                    payment_acctno, total_amount,
                )
            posting_items.append(PostingItem(
                transaction_item_id=pay_item_id, journal_code=journal_code, account_code=payment_gl,
                branch_code=payment_branch, mutation_type='D', amount=Decimal(str(total_amount)),
                currency_code=req.currency_code, rate=Decimal(str(req.rate)),
                ref_account_no=payment_acctno, ref_account_name=payment_name,
                description=req.description,
                source_class_id='GLTransactionItem' if req.payment_type == 'A' else 'AccountTransactionItem',
            ))

            lines = await build_lines(conn, posting_items, tx_branch_code=branch_code)
            await write_journal(
                conn, journal_no=journal_no, journal_type='SD001', tx_date=actual_date,
                period=period, description=req.description, userid=user_id.upper(),
                branch_code=branch_code, source_app_ref=str(transaction_id),
                block_id=block_id, lines=lines, now=now_naive,
            )

            await conn.execute(
                "UPDATE transaction.transaction SET journalno = $2 WHERE transactionid = $1",
                transaction_id, journal_no,
            )

            hist_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transhistoryofchanges')"))
            await conn.execute(
                """INSERT INTO transaction.transhistoryofchanges
                   (historyid, transactionid, transactionno, userid, processtime, changetype)
                   VALUES ($1,$2,$3,$4,$5,'I')""",
                hist_id, transaction_id, transaction_no, user_id.upper(), now_naive,
            )

    return PenghimpunanCreateResult(transaction_id=transaction_id, transaction_no=transaction_no)


async def create_from_payload(payload: dict, user_id: str, branch_code: str) -> int:
    """Adapter untuk otorisasi dispatcher. Menerima dict payload, return transaction_id."""
    req = PenghimpunanCreate(**payload)
    result = await create_fund_collection(req, user_id, branch_code)
    return result.transaction_id
