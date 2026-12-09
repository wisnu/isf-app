"""GL posting helper (`GT` journal) for Fixed Asset Depreciation (O7)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from app.shared.accounting import JournalLine, assert_posting_date_open, write_journal


def validate_accounting_period(
    tx_date: date,
    accounting_day: dict | None,
    accounting_year: dict | None,
) -> str | None:
    """Pratinjau (read-only) status periode untuk layar kalkulasi depresiasi.

    Returns error message string if invalid/closed, otherwise `None`.
    Jalur posting memakai `assert_posting_date_open` (app.shared.accounting) di dalam
    transaksi posting — fungsi ini hanya untuk pesan pratinjau.
    """
    if not accounting_day or not accounting_day.get('datevalue'):
        return 'Tanggal akuntansi aktif (accountingday) tidak ditemukan'

    dv = accounting_day['datevalue']
    if isinstance(dv, datetime):
        active_date = dv.date()
    elif isinstance(dv, date):
        active_date = dv
    else:
        active_date = date.fromisoformat(str(dv)[:10])

    last_close_date = active_date - timedelta(days=1)
    if tx_date <= last_close_date:
        return (
            f"Periode tanggal {tx_date.isoformat()} sudah tutup buku "
            f"(tanggal aktif: {active_date.isoformat()})"
        )

    if not accounting_year:
        return f"Tahun akuntansi {tx_date.year} tidak terdaftar"
    if str(accounting_year.get('periode_status') or '').strip().upper() == 'C':
        return f"Tahun akuntansi {tx_date.year} sudah ditutup (status C)"
    return None


async def post_depreciation_gl(
    conn: Any,
    *,
    branch_code: str,
    tx_date: date,
    process_date: date,
    amount: Decimal,
    description: str,
    reference_no: str,
    depr_cost_account: str,
    depr_cost_name: str,
    depr_account: str,
    depr_account_name: str,
    maker_user_id: str,
    approver_user_id: str,
    accounting_day: dict | None = None,
    account_instances: dict[str, int] | None = None,
) -> tuple[int, str]:
    """Post balanced `GT` journal to `transaction.*` within active `conn.transaction()`.

    Populates `accountinstance_id`, `isposted='T'`, `journalitemstatus='P'`,
    `transactionbatch`, `externaltransaction`, `transhistoryofchanges`, `journalblock`,
    `journal`, and 2 `journalitem` rows. Returns `(core_transactionid, transaction_no)`.

    Periode jurnal (`periode_code/fl_accountingperiode/fl_accountingyear`) diambil dari `tx_date`
    lewat `assert_posting_date_open` (bukan hari aktif); accountinstance di-resolve
    `resolve_lines` (akun detail + instance wajib ada). `accounting_day`/`account_instances`
    dipertahankan hanya untuk kompatibilitas pemanggil lama (tidak dipakai).
    """
    if amount.is_nan() or amount.is_infinite() or amount <= 0:
        raise ValueError('Nominal posting jurnal depresiasi harus > 0')

    # Cek periode akuntansi tanggal transaksi + kunci posting (shared) SEBELUM menulis apa pun
    period = await assert_posting_date_open(conn, tx_date)

    now_naive = datetime.utcnow()
    maker = (maker_user_id or '').strip().upper()
    approver = (approver_user_id or '').strip().upper()

    # 1. Reuse open EXT batch for branch + process_date, or create one
    batch_row = await conn.fetchrow(
        """
        SELECT batchid
        FROM transaction.transactionbatch
        WHERE branchcode = $1
          AND batchtag = 'EXT'
          AND CAST(batchdate AS DATE) = $2
          AND COALESCE(isclosed, 'F') = 'F'
        ORDER BY batchid DESC
        LIMIT 1
        """,
        branch_code,
        process_date,
    )
    if batch_row:
        batch_id = int(batch_row['batchid'])
    else:
        batch_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionbatch')"))
        batch_no = f"EXT-{process_date.strftime('%Y%m%d')}-{branch_code}-{batch_id}"
        await conn.execute(
            """
            INSERT INTO transaction.transactionbatch (
                batchid, batchno, batchdate, description, branchcode,
                inputer, isclosed, isposted, batchtag
            )
            VALUES ($1, $2, $3, $4, $5, $6, 'F', 'F', 'EXT')
            """,
            batch_id,
            batch_no[:30],
            process_date,
            'Batch Depresiasi Aset Tetap',
            branch_code,
            maker[:30],
        )

    # 2. Allocate transaction & journal identifiers
    core_tx_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transaction')"))
    seq = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')"))
    jseq = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')"))
    block_id = int(await conn.fetchval("SELECT nextval('transaction.seq_journalblock')"))

    transaction_no = f"GT-{tx_date.year}-{branch_code}-{seq:07d}"
    journal_no = f"GT.{tx_date.year}.{tx_date.month:02d}.{jseq:07d}"

    # 3. transaction.transaction
    await conn.execute(
        """
        INSERT INTO transaction.transaction (
            transactionid, transactiondate, transactiontime, actualdate,
            referenceno, description, inputer, transactioncode, channelcode,
            branchcode, authstatus, authuser, authdate, isposted, batchid,
            journalblockid, journalno, amount, currencycode, rate, transactionno
        )
        VALUES (
            $1, $2, $3, $4,
            $5, $6, $7, 'GT', '10',
            $8, 'T', $9, $3, 'T', $10,
            $11, $12, $13, 'IDR', 1.0, $14
        )
        """,
        core_tx_id,
        process_date,
        now_naive,
        tx_date,
        reference_no[:30],
        description[:200],
        maker[:30],
        branch_code,
        approver[:50],
        batch_id,
        block_id,
        journal_no,
        amount,
        transaction_no,
    )

    # 4. transaction.externaltransaction
    ext_tx_id = int(await conn.fetchval("SELECT nextval('transaction.seq_externaltransaction')"))
    await conn.execute(
        """
        INSERT INTO transaction.externaltransaction (exttransactionid, subsystemcode, transactionid)
        VALUES ($1, 'ADM', $2)
        """,
        ext_tx_id,
        core_tx_id,
    )

    # 5. transaction.transhistoryofchanges
    hist_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transhistoryofchanges')"))
    await conn.execute(
        """
        INSERT INTO transaction.transhistoryofchanges (
            historyid, transactionid, transactionno, userid, processtime, changetype
        )
        VALUES ($1, $2, $3, $4, $5, 'I')
        """,
        hist_id,
        core_tx_id,
        transaction_no,
        maker[:30],
        now_naive,
    )

    # 6. transaction.journalblock
    await conn.execute(
        """
        INSERT INTO transaction.journalblock (
            id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag
        )
        VALUES ($1, 'Transaction', $2, $3, 'CORE', 'GT')
        """,
        block_id,
        core_tx_id,
        journal_no,
    )

    # 7 & 8. 2 transactionitem (Debit biaya, Kredit akumulasi) + journal + journalitem
    specs = (
        ('D', depr_cost_account, depr_cost_name, amount, Decimal('0')),
        ('C', depr_account, depr_account_name, Decimal('0'), amount),
    )
    lines: list[JournalLine] = []
    for mut_type, acct_code, acct_name, debit_amt, credit_amt in specs:
        tx_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
        await conn.execute(
            """
            INSERT INTO transaction.transactionitem (
                transactionitemid, transactionid, branchcode, currencycode,
                mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
                description, refaccountno, refaccountname, accountcode,
                glnumber, glname, parameterjournalid
            )
            VALUES (
                $1, $2, $3, 'IDR',
                $4, $5, 1.0, $5, 'G',
                $6, $7, $8, $7,
                $7, $8, '10'
            )
            """,
            tx_item_id,
            core_tx_id,
            branch_code,
            mut_type,
            amount,
            description[:200],
            acct_code,
            (acct_name or acct_code)[:100],
        )
        lines.append(JournalLine(
            gl_account_code=acct_code, branch_code=branch_code,
            debit=debit_amt, credit=credit_amt,
            subaccount_no=acct_code, subaccount_name=(acct_name or acct_code)[:100],
            description=description[:200], source_class_id='GLTransactionItem',
            source_key_id=tx_item_id,
        ))

    await write_journal(
        conn, journal_no=journal_no, journal_type='GT', tx_date=tx_date, period=period,
        description=description[:200], userid=maker[:20], userid_posting=approver[:20],
        branch_code=branch_code, source_app_ref=str(core_tx_id), block_id=block_id,
        lines=lines, now=now_naive,
    )

    return core_tx_id, transaction_no
