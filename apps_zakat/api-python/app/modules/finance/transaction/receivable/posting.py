"""Posting and cancellation helpers for Piutang (EAR / PEAR)."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from asyncpg import Connection

from app.shared.accounting import (
    PostingItem, account_info, assert_posting_date_open, build_lines, gl_for_cash_account,
    gl_for_receivable, to_posting_date, write_journal,
)
from app.shared.actor import require_actor

_AR_GL_CODE = '110201'
_FUND_ENTITY_AMIL = 4
_PARAM_JOURNAL_ID = '10'


def _to_date(value: date | datetime | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


async def get_or_create_daily_batch(
    conn: Connection,
    actual_date: date | str,
    user_id: str,
    branch_code: str,
) -> tuple[int, date]:
    """Get or create user's daily transaction batch and return (batch_id, batch_date)."""
    target_date = _to_date(actual_date)
    uid = require_actor(user_id, 'user_id').upper()

    row = await conn.fetchrow(
        """SELECT batchid, batchdate
           FROM transaction.transactionbatch
           WHERE CAST(batchdate AS DATE) = $1
             AND UPPER(inputer) = $2
             AND branchcode = $3
           ORDER BY batchid DESC
           LIMIT 1""",
        target_date,
        uid,
        branch_code,
    )
    if row:
        raw_bd = row['batchdate']
        batch_date = _to_date(raw_bd) if raw_bd is not None else target_date
        return int(row['batchid']), batch_date

    batch_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionbatch')"))
    await conn.execute(
        """INSERT INTO transaction.transactionbatch
           (batchid, batchdate, description, inputer, branchcode, isclosed, isposted)
           VALUES ($1, $2, 'Batch Transaksi Piutang', $3, $4, 'F', 'F')""",
        batch_id,
        target_date,
        uid,
        branch_code,
    )
    return batch_id, target_date


async def ensure_ar_account(
    conn: Connection,
    tx_code: str,
    debtor_type: str,
    debtor_id: int,
    debtor_code: str,
    debtor_name: str,
    branch_code: str,
    actual_date: date | str,
) -> tuple[str, str]:
    """Lookup (and auto-create for EAR) AR financialaccount + accountreceivable."""
    ar_type = 'E' if debtor_type == 'E' else 'D'
    opening_date = _to_date(actual_date)

    if ar_type == 'E':
        expected_account_no = f"AR.{branch_code}.IDR.{debtor_code}"
        row = await conn.fetchrow(
            """SELECT ar.accountno,
                      COALESCE(NULLIF(fa.accountcode, ''), $4) AS ar_gl_code
               FROM transaction.accountreceivable ar
               LEFT JOIN transaction.financialaccount fa ON fa.accountno = ar.accountno
               WHERE ar.accountreceivabletype = 'E'
                 AND ar.employeeid = $1
                 AND (fa.branchcode = $2 OR ar.accountno = $3)
               LIMIT 1""",
            str(debtor_code),
            branch_code,
            expected_account_no,
            _AR_GL_CODE,
        )
    else:
        expected_account_no = f"EXT.AR.{int(debtor_id):07d}"
        row = await conn.fetchrow(
            """SELECT ar.accountno,
                      COALESCE(NULLIF(fa.accountcode, ''), $2) AS ar_gl_code
               FROM transaction.accountreceivable ar
               LEFT JOIN transaction.financialaccount fa ON fa.accountno = ar.accountno
               WHERE ar.accountreceivabletype = 'D'
                 AND ar.debtorid = $1
               LIMIT 1""",
            int(debtor_id),
            _AR_GL_CODE,
        )

    if row:
        return str(row['accountno']), str(row['ar_gl_code'] or _AR_GL_CODE)

    if tx_code != 'EAR':
        raise ValueError(
            'Rekening piutang belum dibuat. Buat transaksi Pinjam (EAR) terlebih dahulu.'
        )

    account_name = (debtor_name or expected_account_no)[:50]
    await conn.execute(
        """INSERT INTO transaction.financialaccount
           (accountno, accountname, branchcode, currencycode, financialaccounttype,
            status, balance, openingdate, accountcode)
           VALUES ($1, $2, $3, 'IDR', 'R', 'A', 0, $4, $5)""",
        expected_account_no,
        account_name,
        branch_code,
        opening_date,
        _AR_GL_CODE,
    )

    if ar_type == 'E':
        await conn.execute(
            """INSERT INTO transaction.accountreceivable
               (accountno, accountreceivabletype, employeeid, debtorid)
               VALUES ($1, 'E', $2, NULL)""",
            expected_account_no,
            str(debtor_code),
        )
    else:
        await conn.execute(
            """INSERT INTO transaction.accountreceivable
               (accountno, accountreceivabletype, employeeid, debtorid)
               VALUES ($1, 'D', NULL, $2)""",
            expected_account_no,
            int(debtor_id),
        )

    return expected_account_no, _AR_GL_CODE


async def cancel_receivable(
    conn: Connection,
    transaction_id: int,
    user_id: str,
) -> None:
    """Cancel an existing EAR/PEAR transaction, reverse balances and delete journals."""
    tx = await conn.fetchrow(
        """SELECT transactionid, transactionno, transactioncode, authstatus, isposted, journalno
           FROM transaction.transaction
           WHERE transactionid = $1
             AND transactioncode IN ('EAR', 'PEAR')""",
        transaction_id,
    )
    if not tx:
        raise ValueError(f'Transaksi piutang {transaction_id} tidak ditemukan')
    if (tx['authstatus'] or '') == 'C':
        raise ValueError(f'Transaksi piutang {transaction_id} sudah dibatalkan')

    # Cek periode atas tanggal jurnal yang akan dihapus (hari tertutup → dailybalance tidak cocok)
    journal_no = tx['journalno']
    old_date = None
    if journal_no:
        old_date = await conn.fetchval(
            "SELECT journal_date FROM transaction.journal WHERE journal_no = $1", journal_no,
        )
    if old_date is None:
        old_date = await conn.fetchval(
            "SELECT actualdate FROM transaction.transaction WHERE transactionid = $1", transaction_id,
        )
    if old_date is not None:
        await assert_posting_date_open(conn, to_posting_date(old_date))

    items = await conn.fetch(
        """SELECT ti.transactionitemid, ti.amount, ti.mutationtype,
                  ati.accountno, ati.isupdatebalance
           FROM transaction.transactionitem ti
           JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
           WHERE ti.transactionid = $1""",
        transaction_id,
    )
    for item in items:
        if (item.get('isupdatebalance') or 'T') != 'T':
            continue
        amt = float(item['amount'] or 0)
        # Posting added +amt for 'D' and -amt for 'C'; reverse negates that delta.
        reverse_delta = -amt if item['mutationtype'] == 'D' else amt
        await conn.execute(
            """UPDATE transaction.financialaccount
               SET balance = COALESCE(balance, 0) + $1
               WHERE accountno = $2""",
            reverse_delta,
            item['accountno'],
        )

    if journal_no:
        await conn.execute(
            "DELETE FROM transaction.journalblock WHERE journal_no = $1", journal_no
        )
        await conn.execute(
            "DELETE FROM transaction.journalitem WHERE fl_journal = $1", journal_no
        )
        await conn.execute(
            "DELETE FROM transaction.journal WHERE journal_no = $1", journal_no
        )

    await conn.execute(
        """UPDATE transaction.transaction
           SET authstatus = 'C', authoperationmode = 'E', isposted = 'F'
           WHERE transactionid = $1""",
        transaction_id,
    )

    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    hist_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transhistoryofchanges')"))
    await conn.execute(
        """INSERT INTO transaction.transhistoryofchanges
           (historyid, transactionid, transactionno, userid, processtime, changetype)
           VALUES ($1, $2, $3, $4, $5, 'E')""",
        hist_id,
        transaction_id,
        tx['transactionno'],
        require_actor(user_id, 'user_id').upper(),
        now_naive,
    )


async def _resolve_debtor(conn: Connection, debtor_id: int, debtor_type: str | None) -> dict:
    if debtor_type in ('E', 'X'):
        row = await conn.fetchrow(
            """SELECT debtorid, debtorcode, debtorname, debtortype
               FROM transaction.debtor_all
               WHERE debtorid = $1 AND debtortype = $2
               LIMIT 1""",
            debtor_id,
            debtor_type,
        )
    else:
        rows = await conn.fetch(
            """SELECT debtorid, debtorcode, debtorname, debtortype
               FROM transaction.debtor_all
               WHERE debtorid = $1
               LIMIT 2""",
            debtor_id,
        )
        if len(rows) > 1:
            raise ValueError(
                f"Debtor ID {debtor_id} ambigu; sertakan debtor_type ('E' atau 'X')"
            )
        row = rows[0] if rows else None

    if not row:
        raise ValueError(f"Debtor '{debtor_id}' tidak ditemukan")
    return dict(row)


async def _resolve_counter_account(
    conn: Connection,
    channel_type: str,
    cash_account_no: str,
    gl_account_code: str,
) -> dict:
    if channel_type == 'C':
        row = await conn.fetchrow(
            """SELECT ca.accountno,
                      COALESCE(NULLIF(ca.accountinterface, ''), fa.accountcode, ca.accountno) AS gl_code,
                      COALESCE(fa.accountname, ca.accountno) AS account_name,
                      COALESCE(NULLIF(ca.cashcode, ''), 'KAS') AS cash_code
               FROM transaction.cashaccount ca
               LEFT JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
               WHERE ca.accountno = $1""",
            cash_account_no,
        )
        if not row:
            raise ValueError(f"Rekening kas/bank '{cash_account_no}' tidak ditemukan")
        return {
            'ref_account_no': row['accountno'],
            'account_name': row['account_name'] or row['accountno'],
            # GL kas/bank = cashaccount.accountinterface (tanpa fallback nomor rekening)
            'gl_code': await gl_for_cash_account(conn, row['accountno']),
            'cash_code': row['cash_code'] or 'KAS',
        }

    row = await conn.fetchrow(
        """SELECT account_code, COALESCE(account_name, account_code) AS account_name
           FROM transaction.account
           WHERE account_code = $1 AND is_detail = 'T'
           LIMIT 1""",
        gl_account_code,
    )
    if not row:
        raise ValueError(f"Akun GL '{gl_account_code}' tidak ditemukan atau bukan akun detail")
    return {
        'ref_account_no': row['account_code'],
        'account_name': row['account_name'] or row['account_code'],
        'gl_code': row['account_code'],
        'cash_code': 'GL',
    }


async def post_receivable(
    conn: Connection,
    payload: dict,
    user_id: str,
    branch_code: str,
) -> int:
    """Post EAR/PEAR receivable transaction with journal, batch, and balance updates."""
    raw_fund_entity = payload.get('fund_entity')
    if raw_fund_entity is not None and int(raw_fund_entity) != _FUND_ENTITY_AMIL:
        raise ValueError('fund_entity harus 4 (Dana Amil)')

    transaction_type = (payload.get('transaction_type') or '').strip().upper()
    if transaction_type not in ('P', 'B'):
        raise ValueError("transaction_type harus 'P' (Pinjam) atau 'B' (Bayar)")
    tx_code = 'EAR' if transaction_type == 'P' else 'PEAR'

    channel_type = (payload.get('channel_type') or '').strip().upper()
    if channel_type not in ('C', 'G'):
        raise ValueError("channel_type harus 'C' (Kas/Bank) atau 'G' (Rekening Ledger)")

    cash_account_no = (payload.get('cash_account_no') or '').strip()
    gl_account_code = (payload.get('gl_account_code') or '').strip()
    if channel_type == 'C' and not cash_account_no:
        raise ValueError("cash_account_no wajib diisi untuk channel_type 'C'")
    if channel_type == 'G' and not gl_account_code:
        raise ValueError("gl_account_code wajib diisi untuk channel_type 'G'")

    amount_dec = Decimal(str(payload['amount']))
    if amount_dec <= 0:
        raise ValueError('amount harus lebih besar dari 0')
    amount_val = float(amount_dec)

    debtor_id = int(payload['debtor_id'])
    uid = require_actor(user_id, 'user_id').upper()[:20]
    branch = (branch_code or '001')[:5]
    reference_no = (payload.get('reference_no') or '')[:30]
    description = (payload.get('description') or '')[:100]
    casher = (payload.get('casher') or uid)[:30]
    actual_date = _to_date(payload['actual_date'])

    # Cek periode akuntansi + kunci posting (shared) SEBELUM menulis apa pun
    period = await assert_posting_date_open(conn, actual_date)

    orig_tx_id = payload.get('original_transaction_id')
    if orig_tx_id:
        await cancel_receivable(conn, int(orig_tx_id), uid)

    batch_id, batch_date = await get_or_create_daily_batch(conn, actual_date, uid, branch)
    debtor = await _resolve_debtor(conn, debtor_id, payload.get('debtor_type'))
    debtor_code = str(debtor['debtorcode'] or '')
    debtor_name = str(debtor['debtorname'] or '')
    debtor_type = str(debtor['debtortype'] or '')

    ar_account_no, ar_gl_code = await ensure_ar_account(
        conn,
        tx_code=tx_code,
        debtor_type=debtor_type,
        debtor_id=debtor_id,
        debtor_code=debtor_code,
        debtor_name=debtor_name,
        branch_code=branch,
        actual_date=batch_date,
    )

    # GL piutang = GlobalGLInterface menurut accountreceivabletype (GLIEMP / GLIEXTDEB)
    ar_gl_code = await gl_for_receivable(conn, ar_account_no)
    counter = await _resolve_counter_account(conn, channel_type, cash_account_no, gl_account_code)
    counter_branch = branch
    if channel_type == 'C':
        counter_branch = (await account_info(conn, counter['ref_account_no']))['branch_code'] or branch
    cash_code = counter['cash_code'] if channel_type == 'C' else 'GL'

    year = batch_date.year
    month = batch_date.month
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)

    tx_prefix = 'KK' if tx_code == 'EAR' else 'KM'
    seq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
    transaction_no = f"{tx_prefix}-{year}-{branch}-{cash_code}-{int(seq):07d}"

    jseq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
    journal_no = f"{tx_code}001.{year}.{month:02d}.{int(jseq):07d}"

    paid_to = debtor_name[:30] if tx_code == 'EAR' else casher[:30]
    received_from = casher[:30] if tx_code == 'EAR' else debtor_name[:30]
    channel_account_no = (cash_account_no if channel_type == 'C' else gl_account_code)[:30]

    transaction_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transaction')"))
    await conn.execute(
        """INSERT INTO transaction.transaction
           (transactionid, transactionno, transactioncode, transactiondate, transactiontime,
            actualdate, branchcode, inputer, channelcode, channelaccountno,
            receivedfrom, paidto, donorname, amount, currencycode, rate,
            referenceno, description, authstatus, isposted, batchid, journalno)
           VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
                   $11, $12, $13, $14, 'IDR', 1.0, $15, $16, 'T', 'T', $17, $18)""",
        transaction_id,
        transaction_no,
        tx_code,
        now_naive,
        now_naive,
        batch_date,
        branch,
        uid,
        channel_type,
        channel_account_no,
        received_from,
        paid_to,
        debtor_name[:150],
        amount_val,
        reference_no,
        description,
        batch_id,
        journal_no,
    )

    block_id = int(await conn.fetchval("SELECT nextval('transaction.seq_journalblock')"))
    await conn.execute(
        """INSERT INTO transaction.journalblock
           (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
           VALUES ($1, 'Transaction', $2, $3, 'CORE', $4)""",
        block_id,
        transaction_id,
        journal_no,
        tx_code,
    )
    # Leg 1: AR account item (EAR -> Debit, PEAR -> Credit)
    ar_mutation = 'D' if tx_code == 'EAR' else 'C'
    ar_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
    await conn.execute(
        """INSERT INTO transaction.transactionitem
           (transactionitemid, transactionid, branchcode, currencycode,
            mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
            description, refaccountno, refaccountname, accountcode, parameterjournalid)
           VALUES ($1, $2, $3, 'IDR', $4, CAST($5 AS NUMERIC), 1.0, CAST($5 AS NUMERIC), 'A', $6, $7, $8, $9, $10)""",
        ar_item_id,
        transaction_id,
        branch,
        ar_mutation,
        amount_val,
        description,
        ar_account_no,
        debtor_name[:100],
        ar_gl_code,
        _PARAM_JOURNAL_ID,
    )
    await conn.execute(
        """INSERT INTO transaction.accounttransactionitem
           (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
           VALUES ($1, $2, 'A', $3, 'T')""",
        ar_item_id,
        ar_account_no,
        _FUND_ENTITY_AMIL,
    )
    ar_delta = amount_val if ar_mutation == 'D' else -amount_val
    await conn.execute(
        """UPDATE transaction.financialaccount
           SET balance = COALESCE(balance, 0) + $1
           WHERE accountno = $2""",
        ar_delta,
        ar_account_no,
    )
    posting_items = [PostingItem(
        transaction_item_id=ar_item_id, journal_code=_PARAM_JOURNAL_ID, account_code=ar_gl_code,
        branch_code=branch, mutation_type=ar_mutation, amount=amount_dec,
        ref_account_no=ar_account_no, ref_account_name=debtor_name[:100] or None,
        description=description, source_class_id='AccountTransactionItem',
    )]

    # Leg 2: Counter account item (EAR -> Credit, PEAR -> Debit)
    counter_mutation = 'C' if tx_code == 'EAR' else 'D'
    counter_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))

    if channel_type == 'C':
        await conn.execute(
            """INSERT INTO transaction.transactionitem
               (transactionitemid, transactionid, branchcode, currencycode,
                mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                description, refaccountno, refaccountname, accountcode, parameterjournalid)
               VALUES ($1, $2, $3, 'IDR', $4, CAST($5 AS NUMERIC), 1.0, CAST($5 AS NUMERIC), 'A', $6, $7, $8, $9, $10)""",
            counter_item_id,
            transaction_id,
            counter_branch,
            counter_mutation,
            amount_val,
            description,
            counter['ref_account_no'],
            counter['account_name'][:100],
            counter['gl_code'],
            _PARAM_JOURNAL_ID,
        )
        await conn.execute(
            """INSERT INTO transaction.accounttransactionitem
               (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
               VALUES ($1, $2, 'A', 0, 'T')""",
            counter_item_id,
            counter['ref_account_no'],
        )
        cash_delta = amount_val if counter_mutation == 'D' else -amount_val
        await conn.execute(
            """UPDATE transaction.financialaccount
               SET balance = COALESCE(balance, 0) + $1
               WHERE accountno = $2""",
            cash_delta,
            counter['ref_account_no'],
        )
        counter_source_class = 'AccountTransactionItem'
    else:
        await conn.execute(
            """INSERT INTO transaction.transactionitem
               (transactionitemid, transactionid, branchcode, currencycode,
                mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                description, refaccountno, refaccountname, accountcode,
                parameterjournalid, glnumber, glname)
               VALUES ($1, $2, $3, 'IDR', $4, CAST($5 AS NUMERIC), 1.0, CAST($5 AS NUMERIC), 'G', $6, $7, $8, $7, $9, $7, $8)""",
            counter_item_id,
            transaction_id,
            branch,
            counter_mutation,
            amount_val,
            description,
            counter['ref_account_no'],
            counter['account_name'][:100],
            _PARAM_JOURNAL_ID,
        )
        counter_source_class = 'GLTransactionItem'

    posting_items.append(PostingItem(
        transaction_item_id=counter_item_id, journal_code=_PARAM_JOURNAL_ID,
        account_code=counter['gl_code'], branch_code=counter_branch,
        mutation_type=counter_mutation, amount=amount_dec,
        ref_account_no=counter['ref_account_no'], ref_account_name=counter['account_name'][:100],
        description=description, source_class_id=counter_source_class,
    ))
    lines = await build_lines(conn, posting_items, tx_branch_code=branch)
    await write_journal(
        conn, journal_no=journal_no, journal_type=tx_code, tx_date=batch_date,
        period=period, description=description, userid=uid,
        branch_code=branch, source_app_ref=str(transaction_id),
        block_id=block_id, lines=lines, now=now_naive,
    )

    hist_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transhistoryofchanges')"))
    await conn.execute(
        """INSERT INTO transaction.transhistoryofchanges
           (historyid, transactionid, transactionno, userid, processtime, changetype)
           VALUES ($1, $2, $3, $4, $5, 'I')""",
        hist_id,
        transaction_id,
        transaction_no,
        uid,
        now_naive,
    )

    return transaction_id
