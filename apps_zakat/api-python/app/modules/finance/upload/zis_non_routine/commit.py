"""Dispatcher otorisasi Upload ZIS Non Rutin (legacy TRANS042 upload / TRANS045 hapus).

Kerangka posting mengikuti `zis_multi_bank/commit.py`; perbedaan:
- satu rekening bank + satu produk default per batch, produk di-resolve ulang dari DB
  (tanpa fallback cabang '001', A1) — `product_id`/`bank_code` payload tidak dipercaya;
- `batchupload.batchuploadtype='B'` + `accountno` terisi; transaksi `SDULBA`;
- re-cek periode semua tanggal + duplikat per rekening vs DB di dalam transaksi (A6), diserialkan
  per rekening dengan advisory lock agar dua batch identik tidak lolos bersamaan;
- donor di-resolve ulang dari keterangan (donor_* payload tidak dipercaya — payload REJECTED bisa
  direvisi lewat update_and_submit generik);
- kolom transaksi mengikuti data SDULBA legacy (parity report B1/M1–M4/m1–m4):
  `transactiondate` = tanggal proses (WIB), `actualdate`/`journal_date` = tanggal mutasi,
  `journal.transaction_date` = waktu proses, `rate=1`, `ekuivalenamount=amount`, `journalblockid`,
  audit AutoApproval (`authuser='AUTO APPROVAL'`, `authaction='A'`, `authoperationmode='I'`),
  `channelcode` NULL, item bank `accounttitype` NULL, `batchid` = `transactionbatch` per tanggal mutasi;
- `transactionno` = pola kas masuk `fund_collection` (`KM-{tahun}-{cabang}-{cashcode}-{seq:07d}`,
  cashcode kosong → 'LAZ'), dicek unik terhadap data yang sudah ada (sequence < nomor legacy).

`authorized_by` = approver (diteruskan core otorisasi, `register_dispatcher(pass_authorizer=True)`);
auto-AUTHORIZED (≤ limit) → `AUTO_APPROVER`. Idempotensi dispatch ditangani core (006).
"""
from __future__ import annotations

import math
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import asyncpg

from app.shared.accounting import (
    PostingItem, account_info, assert_posting_date_open, build_lines,
    gl_for_cash_account, gl_for_collection, to_posting_date, write_journal,
)
from app.shared.actor import require_actor
from app.shared.db import get_pool

# reuse: zis_multi_bank — donor default (DEF_DONOR), auto-create donatur individu, DonorTotalFund
from app.modules.finance.upload.zis_multi_bank.commit import (
    _create_nonemployee_individual_donor,
    _get_default_donor,
    _upsert_donor_total_fund,
)
from app.modules.finance.upload.zis_multi_bank.parse import extract_donor_name

from . import parse, repository as repo
from .schema import FUND_ENTITY_MAP

TX_CODE = 'SDULBA'
JOURNAL_CODE = '10'
DEFAULT_CASH_CODE = 'LAZ'   # cashaccount.cashcode kosong di seluruh data → pola legacy 'LAZ'
TX_DESC_MAX = 100           # transaction.description / transactionitem.description VARCHAR(100)
DONOR_NAME_MAX = 150        # transaction.donorname VARCHAR(150)
AUTH_USER = 'AUTO APPROVAL'  # transaction.authuser legacy AutoApproval (57.667/57.669 baris SDULBA dev)
AUTO_APPROVER = 'SYSTEM_AUTO'  # approver untuk auto-AUTHORIZED (= authorizer_id approval_log core)
MAX_NUMBER_ATTEMPTS = 1000
_WIB = ZoneInfo('Asia/Jakarta')  # "tanggal sistem" (pola finance/closing/service.py)


def _now_wib() -> datetime:
    return datetime.now(_WIB).replace(tzinfo=None)


def _required_authorizer(authorized_by: str | None) -> str:
    who = (authorized_by or '').strip()
    if not who:
        raise ValueError('Identitas pengotorisasi tidak tersedia untuk dispatcher')
    return who


def _normalize_rows(raw_rows: object) -> list[dict]:
    """Validasi baris payload tanpa DB (defense in depth): nominal finite > 0 maks 2 desimal,
    tanggal ISO. Gagal → ValueError (submission kembali PENDING + dispatch_error)."""
    if not isinstance(raw_rows, list) or not raw_rows:
        raise ValueError('Payload Upload ZIS Non Rutin tidak memiliki baris transaksi')
    if len(raw_rows) > parse.MAX_DATA_ROWS:
        raise ValueError(f'Jumlah transaksi melebihi batas {parse.MAX_DATA_ROWS} baris')
    out: list[dict] = []
    for idx, r in enumerate(raw_rows, start=1):
        if not isinstance(r, dict):
            raise ValueError(f'Transaksi nomor {idx} tidak valid')
        no = r.get('row_no', idx)
        raw_amt = r.get('amount')
        try:
            if isinstance(raw_amt, bool) or not math.isfinite(float(raw_amt)) or float(raw_amt) <= 0:
                raise ValueError
            amount = Decimal(str(raw_amt))
            if amount.as_tuple().exponent < -2:  # type: ignore[operator]
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError(f'Transaksi nomor {no} tidak valid: nominal') from None
        text = str(r.get('transaction_date') or '').strip()
        try:
            if len(text) != 10:
                raise ValueError
            tdate = date.fromisoformat(text)
        except ValueError:
            raise ValueError(f'Transaksi nomor {no} tidak valid: tanggal') from None
        out.append({'row_no': no, 'date': tdate, 'description': r.get('description'), 'amount': amount})
    return out


def _exhausted() -> ValueError:
    return ValueError(
        f'Gagal membangkitkan nomor unik setelah {MAX_NUMBER_ATTEMPTS} percobaan; '
        'sequence transaction.seq_transactionnumber perlu disesuaikan (di bawah nomor legacy)'
    )


async def _next_transaction_no(conn, taken_cache: dict[str, set[str]], prefix: str) -> str:
    """nextval('transaction.seq_transactionnumber') → `{prefix}{seq:07d}`, lewati nomor yang sudah ada.

    `transactionno` tanpa index/unique: nomor terpakai untuk prefix dimuat SEKALI per batch (satu
    scan) lalu dicek di memori. Penulis baru lain memakai sequence yang sama → nilai seq berbeda,
    jadi tabrakan hanya mungkin dengan nomor legacy yang sudah ada (snapshot cukup)."""
    if prefix not in taken_cache:
        rows = await conn.fetch(
            'SELECT transactionno FROM transaction.transaction WHERE transactionno LIKE $1',
            prefix + '%',
        )
        taken_cache[prefix] = {str(r['transactionno']) for r in rows}
    taken = taken_cache[prefix]
    for _ in range(MAX_NUMBER_ATTEMPTS):
        seq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
        number = f'{prefix}{int(seq):07d}'
        if number not in taken:
            taken.add(number)
            return number
    raise _exhausted()


async def _next_journal_no(conn, prefix: str) -> str:
    """Nomor jurnal pola fund_collection (`{TYPE}.{tahun}.{bulan}.{seq}`, seq dari sequence yang
    sama); `journal_no` ber-PK → cek EXISTS murah, cegah bentrok dengan jurnal legacy."""
    for _ in range(MAX_NUMBER_ATTEMPTS):
        seq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
        number = f'{prefix}{int(seq):07d}'
        if not await conn.fetchval(
            'SELECT EXISTS (SELECT 1 FROM transaction.journal WHERE journal_no = $1)', number,
        ):
            return number
    raise _exhausted()


async def _transaction_batch(conn, cache: dict, trx_date: date, inputer: str, branch: str) -> int:
    """`transactionbatch` per tanggal mutasi + user + cabang (legacy BatchHelper.GetBatchUser;
    pola lookup sama dengan fund_collection._get_or_create_batch)."""
    if trx_date in cache:
        return cache[trx_date]
    row = await conn.fetchrow(
        """SELECT batchid FROM transaction.transactionbatch
           WHERE CAST(batchdate AS DATE) = $1 AND UPPER(inputer) = $2 AND branchcode = $3
           ORDER BY batchid DESC LIMIT 1""",
        trx_date, inputer.upper(), branch,
    )
    if row:
        cache[trx_date] = int(row['batchid'])
        return cache[trx_date]
    batch_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionbatch')"))
    await conn.execute(
        """INSERT INTO transaction.transactionbatch
           (batchid, batchdate, description, inputer, branchcode, isclosed, isposted)
           VALUES ($1, $2, $3, $4, $5, 'F', 'F')""",
        batch_id, trx_date, f'{inputer.upper()}_{trx_date:%d/%m/%Y}'[:100], inputer.upper(), branch,
    )
    cache[trx_date] = batch_id
    return batch_id


async def create_from_payload(
    payload: dict, user_id: str, branch_code: str, authorized_by: str | None = None,
) -> int:
    """Dispatcher `zis_non_routine_upload` — batch 'B' + donor baru + transaksi SDULBA + jurnal."""
    eff_branch = (branch_code or '').strip()
    if not eff_branch:
        # A7: cabang posting = primary_branch maker (dari baris submission) — tanpa fallback '001'
        raise ValueError('Cabang posting (branch_code submission) kosong')
    actor = require_actor(user_id, 'user_id')
    authorizer = _required_authorizer(authorized_by)
    account_no = str(payload.get('account_no') or '').strip()
    if not account_no:
        raise ValueError('Rekening bank tidak ada pada payload')
    description_hdr = str(payload.get('description') or '').strip().upper()[:200]
    if not description_hdr:
        raise ValueError('Keterangan batch kosong')
    filename = str(payload.get('filename') or 'upload')[:400]
    scope_branch = str(payload.get('scope_branch') or '').strip()
    if scope_branch and scope_branch != eff_branch:
        raise ValueError('Cabang pengajuan tidak sesuai dengan scope cabang pengguna')
    rows = _normalize_rows(payload.get('rows'))

    now = _now_wib()
    process_date = now.date()
    batch_inputer = actor if authorizer == AUTO_APPROVER else authorizer

    async with get_pool().acquire() as conn:
        async with conn.transaction():
            # Serialkan dispatch per rekening: cek duplikat + insert atomik terhadap batch lain.
            await conn.execute(
                'SELECT pg_advisory_xact_lock(hashtext($1))', f'isf:zis_non_routine:{account_no}',
            )
            bank = await repo.get_bank_account(account_no, None, conn=conn)
            if not bank:
                raise ValueError(f'Rekening bank {account_no} tidak ditemukan / tidak aktif')
            # m8: user single-branch (scope tersimpan saat submit) hanya boleh rekening cabangnya
            if scope_branch and (bank.get('branch_code') or '') != scope_branch:
                raise ValueError(f'Rekening bank {account_no} di luar cabang pengguna')
            parse.get_bank_format(bank['bank_code'], bank['bank_name'])  # bank harus didukung
            product = await repo.get_default_product(bank, eff_branch, conn=conn)
            product_name = product['productname']
            coll_acct = product['product_accountno']
            fund_entity = FUND_ENTITY_MAP.get(str(product['fundcategory'] or 'I'), 2)
            pct_amil = product['percentageofamilfunds']

            # Periode SEMUA tanggal mutasi sebelum menulis apa pun (satu tertutup → batch ditolak)
            periods: dict[date, dict] = {}
            for r in rows:
                if r['date'] not in periods:
                    periods[r['date']] = await assert_posting_date_open(conn, to_posting_date(r['date']))

            for r in rows:
                r['description'] = parse.clean_description(r['description'], product_name)
                r['donor_name'] = extract_donor_name(r['description'])

            # A6: re-cek duplikat vs DB (file sama di-submit dua kali sebelum approve)
            days = sorted(periods)
            existing = await repo.get_existing_keys(
                account_no, bank['bank_account_no'], days[0], days[-1], conn=conn,
            )
            for r in rows:
                if parse.dup_key(r['date'].isoformat(), r['description'], r['amount']) in existing:
                    raise ValueError(
                        f"Transaksi nomor {r['row_no']} tidak valid: Data sudah pernah di upload"
                    )

            # Donor: resolve ulang dari keterangan; nama baru → auto-create (JoinDate = tgl terawal)
            default_donor = await _get_default_donor(conn)
            donor_map = await repo.find_individual_donors_by_names(
                {r['donor_name'] for r in rows}, conn=conn,
            )
            new_dates: dict[str, date] = {}
            for r in rows:
                name = r['donor_name']
                if name and name not in donor_map:
                    if name not in new_dates or r['date'] < new_dates[name]:
                        new_dates[name] = r['date']
            created: dict[str, tuple[int, str, str]] = {}
            for name, jdate in new_dates.items():
                created[name] = await _create_nonemployee_individual_donor(
                    conn, donor_name=name, join_date=jdate, branch_code=eff_branch,
                )
            donor_cache: dict[int, tuple[int, str, str]] = {default_donor[0]: default_donor}

            cash_code = (await conn.fetchval(
                'SELECT cashcode FROM transaction.cashaccount WHERE accountno = $1', account_no,
            ) or '').strip() or DEFAULT_CASH_CODE
            cash_gl = await gl_for_cash_account(conn, account_no)
            cash_info = await account_info(conn, account_no)
            cash_branch = cash_info['branch_code'] or eff_branch
            coll_gl = await gl_for_collection(conn, coll_acct, fund_entity)
            coll_info = await account_info(conn, coll_acct)
            coll_branch = coll_info['branch_code'] or eff_branch

            # 1. Header batch 'B' (accountno = rekening bank; authorizeduser = approver, M1)
            batch_id = int(await conn.fetchval("SELECT nextval('transaction.seq_batchupload')"))
            total_hdr = sum((r['amount'] for r in rows), Decimal('0'))
            await conn.execute(
                """INSERT INTO transaction.batchupload (batchid, filename, description, branchcode,
                    accountno, uploaduser, authorizeduser, uploaddate, totalrecord, totalamount,
                    batchuploadtype, authstatus)
                   VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, 'B', 'A')""",
                batch_id, filename, description_hdr, eff_branch, account_no, actor, authorizer,
                now, len(rows), total_hdr,
            )

            tx_batches: dict[date, int] = {}
            taken_numbers: dict[str, set[str]] = {}
            for r in rows:
                trx_date: date = r['date']
                amount: Decimal = r['amount']
                item_desc: str = r['description']
                tx_desc = item_desc[:TX_DESC_MAX]
                name = r['donor_name']
                is_create_new = 'F'
                if name and name in created:
                    donor_id, donor_no, donor_name = created[name]
                    is_create_new = 'T'
                else:
                    donor_id = donor_map.get(name) if name else None
                    donor_id = donor_id if donor_id is not None else default_donor[0]
                    if donor_id not in donor_cache:
                        drow = await conn.fetchrow(
                            'SELECT donorid, donorno, donorname FROM fund.donor WHERE donorid = $1',
                            donor_id,
                        )
                        donor_cache[donor_id] = (
                            (int(drow['donorid']), drow['donorno'] or '', drow['donorname'] or 'HAMBA ALLAH')
                            if drow else default_donor
                        )
                    donor_id, donor_no, donor_name = donor_cache[donor_id]

                batch_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_batchuploaditem')"))
                await conn.execute(
                    """INSERT INTO transaction.batchuploaditem (batchitemid, batchid, transactiondate,
                        amount, description, validationstatus, donorid, donornamefromdesc,
                        iscreatenewdonor, productid, authstatus)
                       VALUES ($1, $2, $3, $4, $5, 'T', $6, $7, $8, $9, 'A')""",
                    batch_item_id, batch_id, trx_date, amount, item_desc, donor_id, name or '',
                    is_create_new, int(product['productid']),
                )

                tx_batch_id = await _transaction_batch(conn, tx_batches, trx_date, batch_inputer, eff_branch)
                transactionno = await _next_transaction_no(
                    conn, taken_numbers, f'KM-{trx_date.year}-{eff_branch}-{cash_code}-',
                )
                # Nomor jurnal = pola fund_collection (SD001.{tahun}.{bulan tgl transaksi}.{seq})
                journal_no = await _next_journal_no(
                    conn, f'{TX_CODE}.{trx_date.year}.{trx_date.month:02d}.',
                )

                transaction_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transaction')"))
                await conn.execute(
                    """INSERT INTO transaction.transaction (transactionid, transactiondate,
                        transactiontime, actualdate, referenceno, description, inputer,
                        transactioncode, channelcode, channelaccountno, branchcode, authstatus,
                        isposted, batchid, donorid, donorno, donorname, amount, currencycode, rate,
                        transactionno, journalno, authuser, authaction, authdate, authoperationmode,
                        updatedate)
                       VALUES ($1, $2, $3, $4, '', $5, $6, 'SDULBA', NULL, $7, $8, 'T', 'T', $9, $10,
                               $11, $12, $13, 'IDR', 1, $14, $15, $16, 'A', $3, 'I', $3)""",
                    transaction_id, process_date, now, trx_date, tx_desc, actor, account_no,
                    eff_branch, tx_batch_id, donor_id, donor_no, (donor_name or '')[:DONOR_NAME_MAX],
                    amount, transactionno, journal_no, AUTH_USER,
                )

                block_id = int(await conn.fetchval("SELECT nextval('transaction.seq_journalblock')"))
                await conn.execute(
                    """INSERT INTO transaction.journalblock
                       (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
                       VALUES ($1, 'Transaction', $2, $3, 'CORE', 'SDULBA')""",
                    block_id, transaction_id, journal_no,
                )
                await conn.execute(
                    'UPDATE transaction.transaction SET journalblockid = $2 WHERE transactionid = $1',
                    transaction_id, block_id,
                )

                # KREDIT rekening produk (accounttitype 'D')
                item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
                await conn.execute(
                    """INSERT INTO transaction.transactionitem (transactionitemid, transactionid,
                        branchcode, currencycode, mutationtype, amount, rate, ekuivalenamount,
                        transactionitemtype, description, refaccountno, refaccountname, accountcode,
                        parameterjournalid)
                       VALUES ($1, $2, $3, 'IDR', 'C', $4, 1, CAST($4 AS numeric), 'A', $5, $6, $7, $8, '10')""",
                    item_id, transaction_id, coll_branch, amount, tx_desc, coll_acct,
                    coll_info['account_name'], coll_gl,
                )
                await conn.execute(
                    """INSERT INTO transaction.accounttransactionitem (transactionitemid,
                        accounttitype, accountno, fundentity, donorid, percentageofamil, isupdatebalance)
                       VALUES ($1, 'D', $2, $3, $4, $5, 'T')""",
                    item_id, coll_acct, fund_entity, donor_id, pct_amil,
                )
                await conn.execute(
                    'UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 '
                    'WHERE accountno = $1',
                    coll_acct, amount,
                )
                # Parity DonaturModule.SetTotalFund: fundentity spesifik + fundentity 0 (total)
                await _upsert_donor_total_fund(conn, donor_id, fund_entity, float(amount))
                await _upsert_donor_total_fund(conn, donor_id, 0, float(amount))

                # DEBET rekening bank (accounttitype NULL — parity data legacy)
                bank_item_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')"))
                await conn.execute(
                    """INSERT INTO transaction.transactionitem (transactionitemid, transactionid,
                        branchcode, currencycode, mutationtype, amount, rate, ekuivalenamount,
                        transactionitemtype, description, refaccountno, refaccountname, accountcode,
                        parameterjournalid)
                       VALUES ($1, $2, $3, 'IDR', 'D', $4, 1, CAST($4 AS numeric), 'A', $5, $6, $7, $8, '10')""",
                    bank_item_id, transaction_id, cash_branch, amount, tx_desc, account_no,
                    cash_info['account_name'], cash_gl,
                )
                await conn.execute(
                    """INSERT INTO transaction.accounttransactionitem (transactionitemid,
                        accounttitype, accountno, isupdatebalance)
                       VALUES ($1, NULL, $2, 'T')""",
                    bank_item_id, account_no,
                )
                await conn.execute(
                    'UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 '
                    'WHERE accountno = $1',
                    account_no, amount,
                )

                posting_items = [
                    PostingItem(
                        transaction_item_id=item_id, journal_code=JOURNAL_CODE, account_code=coll_gl,
                        branch_code=coll_branch, mutation_type='C', amount=amount,
                        ref_account_no=coll_acct, ref_account_name=coll_info['account_name'],
                        description=item_desc, source_class_id='DonorTransactionItem',
                    ),
                    PostingItem(
                        transaction_item_id=bank_item_id, journal_code=JOURNAL_CODE, account_code=cash_gl,
                        branch_code=cash_branch, mutation_type='D', amount=amount,
                        ref_account_no=account_no, ref_account_name=cash_info['account_name'],
                        description=item_desc, source_class_id='AccountTransactionItem',
                    ),
                ]
                lines = await build_lines(conn, posting_items, tx_branch_code=eff_branch)
                # journal_date = tanggal mutasi (periode yang dicek)
                await write_journal(
                    conn, journal_no=journal_no, journal_type=TX_CODE, tx_date=trx_date,
                    period=periods[trx_date], description=item_desc, userid=actor,
                    branch_code=eff_branch, source_app_ref=str(transaction_id),
                    block_id=block_id, lines=lines, now=now,
                )
                # M2: journal.transaction_date = waktu proses (parity legacy), journal_date tetap mutasi
                await conn.execute(
                    'UPDATE transaction.journal SET transaction_date = $2 WHERE journal_no = $1',
                    journal_no, now,
                )

                await conn.execute(
                    'UPDATE transaction.batchuploaditem SET transactionid = $2, transactionno = $3 '
                    'WHERE batchitemid = $1',
                    batch_item_id, transaction_id, transactionno,
                )
                history_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transhistoryofchanges')"))
                await conn.execute(
                    """INSERT INTO transaction.transhistoryofchanges
                       (historyid, transactionid, transactionno, userid, processtime, changetype)
                       VALUES ($1, $2, $3, $4, $5, 'I')""",
                    history_id, transaction_id, transactionno, authorizer, now,
                )

    return batch_id


def integrity_problem(info: dict | None) -> str | None:
    """m7: blok hapus bila jumlah item ≠ totalrecord atau transaksi SDULBA ≠ item."""
    if not info:
        return None
    items = int(info.get('item_count') or 0)
    total = int(info.get('totalrecord') or 0)
    txs = int(info.get('tx_count') or 0)
    if items != total:
        return f'Data batch tidak konsisten (jumlah item {items} ≠ total record {total}); hubungi administrator'
    if txs != items:
        return f'Data batch tidak konsisten (transaksi SDULBA {txs} ≠ jumlah item {items}); hubungi administrator'
    return None


async def delete_from_payload(
    payload: dict, user_id: str, branch_code: str, authorized_by: str | None = None,
) -> int:
    """Dispatcher `zis_non_routine_delete` — rollback atomik batch 'B' (SQL legacy View_data.py).

    Hanya `batch_id` yang dipercaya. Re-cek periode semua tanggal (K2) + integritas (m7) di dalam
    transaksi; `FOR UPDATE NOWAIT` pada batch, DonorTotalFund, FinancialAccount.
    History 'D' memakai approver hapus (legacy: user eksekutor).
    """
    require_actor(user_id, 'user_id')
    authorizer = _required_authorizer(authorized_by)
    try:
        batch_id = int(payload.get('batch_id') or 0)
    except (TypeError, ValueError):
        batch_id = 0
    if batch_id <= 0:
        raise ValueError('batch_id tidak ditemukan pada payload')

    try:
        async with get_pool().acquire() as conn:
            async with conn.transaction():
                batch = await conn.fetchrow(
                    """SELECT batchid, COALESCE(authstatus, 'P') AS authstatus
                       FROM transaction.batchupload
                       WHERE batchid = $1 AND batchuploadtype = 'B'
                       FOR UPDATE NOWAIT""",
                    batch_id,
                )
                if not batch:
                    raise ValueError(f'Batch {batch_id} tidak ditemukan')
                if batch['authstatus'] != 'A':
                    raise ValueError(f'Batch {batch_id} belum terotorisasi; tidak dapat dihapus')

                problem = integrity_problem(await repo.get_batch_integrity(batch_id, conn=conn))
                if problem:
                    raise ValueError(problem)

                # K2: periode semua tanggal batch harus masih terbuka (race: ditutup setelah submit)
                for d in await repo.get_batch_transaction_dates(batch_id, conn=conn):
                    await assert_posting_date_open(conn, to_posting_date(d))

                await _rollback_batch(conn, batch_id, authorizer)
    except asyncpg.LockNotAvailableError:
        raise ValueError(f'Data batch {batch_id} sedang diproses transaksi lain; coba lagi') from None
    return batch_id


async def _rollback_batch(conn, batch_id: int, actor: str) -> None:
    await conn.execute(
        """CREATE TEMP TABLE tmp_znr_tx_group (
               donorid INTEGER,
               fundentity INTEGER,
               transactionid INTEGER,
               transactionno VARCHAR(30),
               transactionitemid INTEGER,
               channelaccountno VARCHAR(30),
               productaccountno VARCHAR(30),
               journalno VARCHAR(30),
               amount NUMERIC(30, 6)
           ) ON COMMIT DROP"""
    )
    # Basis pengurang = item penghimpunan (accounttitype 'D') transaksi SDULBA milik batch
    await conn.execute(
        """INSERT INTO tmp_znr_tx_group
           (donorid, fundentity, transactionid, transactionno, transactionitemid,
            channelaccountno, productaccountno, journalno, amount)
           SELECT ati.donorid, ati.fundentity, t.transactionid, t.transactionno,
                  ti.transactionitemid, t.channelaccountno, ati.accountno, t.journalno,
                  SUM(CASE WHEN ti.mutationtype = 'C' THEN ti.amount ELSE -1 * ti.amount END)
           FROM transaction.transaction t
           JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
           JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
           JOIN transaction.batchuploaditem h ON h.transactionid = t.transactionid
           WHERE ati.accounttitype = 'D'
             AND t.transactioncode = 'SDULBA'
             AND h.batchid = $1
           GROUP BY ati.donorid, ati.fundentity, t.transactionid, t.transactionno,
                    ti.transactionitemid, t.channelaccountno, ati.accountno, t.journalno""",
        batch_id,
    )
    await conn.execute(
        """SELECT d.totalfundid
           FROM fund.donortotalfund d
           WHERE EXISTS (
               SELECT 1 FROM tmp_znr_tx_group g
               WHERE g.donorid = d.donorid
                 AND (g.fundentity = d.fundentity OR d.fundentity = 0)
           )
           FOR UPDATE NOWAIT"""
    )
    await conn.execute(
        """SELECT f.accountno
           FROM transaction.financialaccount f
           WHERE EXISTS (
               SELECT 1 FROM tmp_znr_tx_group g
               WHERE g.channelaccountno = f.accountno OR g.productaccountno = f.accountno
           )
           FOR UPDATE NOWAIT"""
    )
    await conn.execute(
        """UPDATE fund.donortotalfund d
           SET totalamount = COALESCE(d.totalamount, 0) - grp.amount
           FROM (
               SELECT donorid, fundentity, SUM(amount) AS amount
               FROM tmp_znr_tx_group
               WHERE donorid IS NOT NULL AND fundentity IS NOT NULL
               GROUP BY donorid, fundentity
           ) grp
           WHERE grp.donorid = d.donorid AND grp.fundentity = d.fundentity"""
    )
    await conn.execute(
        """UPDATE fund.donortotalfund d
           SET totalamount = COALESCE(d.totalamount, 0) - grp.amount
           FROM (
               SELECT donorid, SUM(amount) AS amount
               FROM tmp_znr_tx_group
               WHERE donorid IS NOT NULL
               GROUP BY donorid
           ) grp
           WHERE grp.donorid = d.donorid AND d.fundentity = 0"""
    )
    await conn.execute(
        """UPDATE transaction.financialaccount f
           SET balance = COALESCE(f.balance, 0) - grp.amount
           FROM (
               SELECT channelaccountno, SUM(amount) AS amount
               FROM tmp_znr_tx_group
               WHERE channelaccountno IS NOT NULL
               GROUP BY channelaccountno
           ) grp
           WHERE grp.channelaccountno = f.accountno"""
    )
    await conn.execute(
        """UPDATE transaction.financialaccount f
           SET balance = COALESCE(f.balance, 0) - grp.amount
           FROM (
               SELECT productaccountno, SUM(amount) AS amount
               FROM tmp_znr_tx_group
               WHERE productaccountno IS NOT NULL
               GROUP BY productaccountno
           ) grp
           WHERE grp.productaccountno = f.accountno"""
    )

    tx_rows = await conn.fetch('SELECT DISTINCT transactionid, transactionno FROM tmp_znr_tx_group')
    now_naive = _now_wib()
    for tx in tx_rows:
        history_id = int(await conn.fetchval("SELECT nextval('transaction.seq_transhistoryofchanges')"))
        await conn.execute(
            """INSERT INTO transaction.transhistoryofchanges
               (historyid, changetype, transactionno, transactionid, userid, processtime)
               VALUES ($1, 'D', $2, $3, $4, $5)""",
            history_id, tx['transactionno'], tx['transactionid'], actor, now_naive,
        )

    for sql in (
        'DELETE FROM transaction.journalitem j WHERE EXISTS '
        '(SELECT 1 FROM tmp_znr_tx_group g WHERE g.journalno = j.fl_journal)',
        'DELETE FROM transaction.journalblock j WHERE EXISTS '
        '(SELECT 1 FROM tmp_znr_tx_group g WHERE g.journalno = j.journal_no)',
        'DELETE FROM transaction.journal j WHERE EXISTS '
        '(SELECT 1 FROM tmp_znr_tx_group g WHERE g.journalno = j.journal_no)',
        'DELETE FROM transaction.accounttransactionitem a WHERE EXISTS '
        '(SELECT 1 FROM transaction.transactionitem ti JOIN tmp_znr_tx_group g '
        'ON g.transactionid = ti.transactionid WHERE ti.transactionitemid = a.transactionitemid)',
        'DELETE FROM transaction.transactionitem ti WHERE EXISTS '
        '(SELECT 1 FROM tmp_znr_tx_group g WHERE g.transactionid = ti.transactionid)',
        'DELETE FROM transaction.transaction t WHERE EXISTS '
        '(SELECT 1 FROM tmp_znr_tx_group g WHERE g.transactionid = t.transactionid)',
    ):
        await conn.execute(sql)
    await conn.execute('DELETE FROM transaction.batchuploaditem WHERE batchid = $1', batch_id)
    await conn.execute(
        "DELETE FROM transaction.batchupload WHERE batchid = $1 AND batchuploadtype = 'B'", batch_id,
    )
