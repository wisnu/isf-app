"""Dispatcher services for HC ZIS batch operations (otorisasi dispatchers).

These are called automatically by otorisasi when submission status → AUTHORIZED.
All three are registered in otorisasi/service.py:_register_defaults().
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from app.shared.accounting import (
    PeriodClosedError, PostingItem, account_info, assert_posting_date_open, build_lines,
    gl_for_cash_account, gl_for_collection, to_posting_date, write_journal,
)
from app.shared.db import get_pool

# Fund entity mapping for HC ZIS (Wakaf=3 is SKIPPED)
_HC_ZIS_FUNDS: list[dict] = [
    {'field': 'amountzakat', 'payload_field': 'zakat_amount', 'label': 'ZakatProfesi',
     'fund_entity': 1, 'bank_param': 'BANKZAKAT'},
    {'field': 'amountinfaq', 'payload_field': 'infaq_amount', 'label': 'Infaq',
     'fund_entity': 2, 'bank_param': 'BANKINFAQ'},
    {'field': 'amountanakasuh', 'payload_field': 'anak_asuh_amount', 'label': 'AnakAsuh',
     'fund_entity': 2, 'bank_param': 'BANKASUH'},
    {'field': 'amountanakyatim', 'payload_field': 'anak_yatim_amount', 'label': 'AnakYatim',
     'fund_entity': 2, 'bank_param': 'BANKYATIM'},
    {'field': 'amountqurban', 'payload_field': 'taqurma_amount', 'label': 'Qurban',
     'fund_entity': 2, 'bank_param': 'BANKQURBAN'},
]


async def resolve_fund_configs(conn, items: list[dict]) -> dict[str, dict]:
    """Resolve konfigurasi dana yang dipakai sebelum batch atau submission ditulis."""
    used_funds = [
        fund for fund in _HC_ZIS_FUNDS
        if any(float(item.get(fund['payload_field']) or 0) > 0 for item in items)
    ]
    if not used_funds:
        return {}

    rows = await conn.fetch(
        """SELECT kode_parameter, nilai_parameter_string
           FROM transaction.parameterglobal
           WHERE kode_parameter = ANY(CAST($1 AS varchar[]))""",
        [fund['bank_param'] for fund in used_funds],
    )
    params = {row['kode_parameter']: row['nilai_parameter_string'] for row in rows}
    configs = {}
    errors = []
    for fund in used_funds:
        param = fund['bank_param']
        bank = (params.get(param) or '').strip()
        prefix = f"{fund['label']} — {param}"
        if not bank:
            errors.append(f'{prefix} belum diisi')
            continue
        prefix = f'{prefix}={bank}'
        try:
            cash = await conn.fetchrow(
                """SELECT accountno, cashcode, productid
                   FROM transaction.cashaccount
                   WHERE bankaccountno = $1 OR accountno = $1
                   ORDER BY accountno LIMIT 1""",
                bank,
            )
            if not cash:
                raise ValueError('tidak terdaftar di cashaccount')
            product_id = cash['productid']
            if product_id is None:
                raise ValueError('cashaccount belum memiliki productid')
            cash_accountno = cash['accountno']
            cash_info = await account_info(conn, cash_accountno)
            bank_branch = cash_info['branch_code']
            if not bank_branch:
                raise ValueError(f'rekening kas {cash_accountno} belum memiliki cabang')
            collection = await _collection_account(conn, product_id, bank_branch)
            if not collection:
                raise ValueError(f'tidak memiliki rekening produk {product_id} di cabang {bank_branch}')
            fund_entity = fund['fund_entity']
            configs[fund['field']] = {
                'product_id': product_id,
                'fund_entity': fund_entity,
                'cash_accountno': cash_accountno,
                'cashcode': cash['cashcode'] or 'KM',
                'cash_info': cash_info,
                'cash_gl': await gl_for_cash_account(conn, cash_accountno),
                'collection_accountno': collection,
                'collection_info': await account_info(conn, collection),
                'collection_gl': await gl_for_collection(conn, collection, fund_entity),
            }
        except ValueError as exc:
            errors.append(f'{prefix} {exc}')

    if errors:
        raise ValueError('Konfigurasi Upload ZIS Rutin belum lengkap: ' + '; '.join(errors))
    return configs


async def _get_or_create_donor(conn, item: dict, branch_code: str, inputer: str = '') -> int:
    """Cari donor karyawan berdasarkan NIP; buat baru jika belum ada. Returns donorid.

    Paritas legacy `fUploadHCTrans_data.py` (SET_FLAG_NEWDONOR / CREATE_NEWDONOR /
    CREATE_NEWDONORINDIVIDUAL / SET_DONORID): pencocokan `individualdonor.workidentitynumber
    = NIP` (tanpa filter status), donor baru `P` + 7 digit dari `fund.custom_idgen`
    ('DONOR','P'), donorgroup 'R', donortype 'I', status 'A', isinternalemployee 'T'.
    """
    emp_no = (item.get('employeenumber') or '').strip()

    if emp_no:
        row = await conn.fetchrow(
            """SELECT di.donorid FROM fund.individualdonor di
               JOIN fund.donor d ON d.donorid = di.donorid
               WHERE di.workidentitynumber = $1
               ORDER BY di.donorid LIMIT 1""",
            emp_no,
        )
        if row:
            return int(row['donorid'])

    from app.modules.fundraising.donors.service import _next_donor_no

    donor_id = await conn.fetchval("SELECT nextval('fund.seq_donor')")
    donor_no = await _next_donor_no(conn, 'P')
    name = (item.get('name') or emp_no or 'KARYAWAN')[:200]

    await conn.execute(
        """INSERT INTO fund.donor
           (donorid, donorno, branchcode, status, donorgroup, donorname, donortype,
            input_user, input_date)
           VALUES ($1, $2, $3, 'A', 'R', $4, 'I', $5, NOW())""",
        donor_id, donor_no, (branch_code or '')[:5] or None, name, (inputer or '')[:20] or None,
    )
    birth = item.get('birthdate')
    await conn.execute(
        """INSERT INTO fund.individualdonor
           (donorid, gender, maritalstate, birthdate, birthplace, workidentitynumber,
            workbusinessarea, workposition, workunit, mobilephone, isinternalemployee)
           VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, 'T')""",
        donor_id,
        (item.get('gender') or '')[:1] or None,
        (item.get('maritalstatus') or '')[:1] or None,
        datetime.combine(to_posting_date(birth), datetime.min.time()) if birth else None,
        (item.get('birthplace') or '')[:150] or None,
        emp_no[:30] or None,
        (item.get('businessareadescription') or '')[:200] or None,
        (item.get('position') or '')[:200] or None,
        (item.get('organizationalunit') or '')[:200] or None,
        (item.get('mobilephone') or '').replace(' ', '')[:20] or None,
    )
    return int(donor_id)


async def _collection_account(conn, product_id: int, branch_code: str) -> str | None:
    row = await conn.fetchrow(
        """SELECT pa.accountno
           FROM transaction.productaccount pa
           JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
           WHERE pa.productid = $1
             AND fa.branchcode = $2
             AND fa.financialaccounttype = 'P'
             AND fa.currencycode = 'IDR'
             AND COALESCE(fa.status, 'A') = 'A'
           ORDER BY pa.accountno LIMIT 1""",
        product_id, branch_code,
    )
    return row['accountno'] if row else None


async def _upsert_donor_total_fund(conn, donor_id: int, fund_entity: int, amount: float) -> None:
    existing = await conn.fetchrow(
        """SELECT totalfundid FROM fund.donortotalfund
           WHERE donorid = $1 AND fundentity = $2
           ORDER BY totalfundid LIMIT 1""",
        donor_id, fund_entity,
    )
    if existing:
        await conn.execute(
            """UPDATE fund.donortotalfund
               SET totalamount = COALESCE(totalamount, 0) + $2
               WHERE totalfundid = $1""",
            int(existing['totalfundid']), amount,
        )
    else:
        new_id = await conn.fetchval("SELECT nextval('fund.seq_donortotalfund')")
        await conn.execute(
            """INSERT INTO fund.donortotalfund (totalfundid, donorid, fundentity, totalamount)
               VALUES ($1, $2, $3, $4)""",
            int(new_id), donor_id, fund_entity, amount,
        )


async def _commit_hc_item(
    conn,
    item: dict,
    *,
    donor_id: int,
    branch_code: str,
    inputer: str,
    fund_configs: dict[str, dict],
    year: int,
    batch_id: int,
    tx_date: date,
) -> None:
    """Create accounting records for one HC ZIS batch item (per jenis dana aktif).

    `tx_date` = tanggal transaksi payload (keputusan Q7) — dipakai sebagai tanggal transaksi
    & tanggal jurnal (bukan waktu server).
    """
    now = datetime.now(timezone.utc)
    now_naive = now.replace(tzinfo=None)
    # Cek periode akuntansi + kunci posting (shared) di transaksi item SEBELUM menulis jurnal
    period = await assert_posting_date_open(conn, tx_date)

    for fund_def in _HC_ZIS_FUNDS:
        amount_raw = item.get(fund_def['field'])
        amount = float(amount_raw) if amount_raw else 0.0
        if amount <= 0:
            continue

        config = fund_configs.get(fund_def['field'])
        if config is None:
            raise ValueError(f"Konfigurasi dana {fund_def['label']} belum tersedia")
        fund_entity = config['fund_entity']
        coll_acct = config['collection_accountno']
        cash_accountno = config['cash_accountno']
        cash_gl = config['cash_gl']
        cash_info = config['cash_info']
        cash_branch = cash_info['branch_code']
        coll_gl = config['collection_gl']
        coll_info = config['collection_info']
        coll_branch = coll_info['branch_code']

        # Transaction number + journal
        seq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
        transactionno = f'BPZIS-{year}-{int(seq):07d}'
        jseq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
        journal_no = f'J{branch_code}-{year}-{int(jseq):07d}'
        description = f"HC ZIS {item.get('name', '')} {fund_def['label']}"

        trx_id = await conn.fetchval("SELECT nextval('transaction.seq_transaction')")
        await conn.execute(
            """INSERT INTO transaction.transaction
               (transactionid, transactiondate, transactiontime, actualdate,
                description, inputer, transactioncode, channelcode,
                branchcode, authstatus, isposted, batchid,
                donorid, donorname, amount, currencycode, transactionno)
               VALUES ($1, $2, $3, $2, $4, $5, 'SD002', 'A', $6,
                       'T', 'T', $7, $8, $9, $10, 'IDR', $11)""",
            trx_id, tx_date, now_naive,
            description, inputer, branch_code,
            batch_id, donor_id, item.get('name', ''), amount, transactionno,
        )

        # Journal block
        block_id = await conn.fetchval("SELECT nextval('transaction.seq_journalblock')")
        await conn.execute(
            """INSERT INTO transaction.journalblock
               (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
               VALUES ($1, 'Transaction', $2, $3, 'CORE', 'SD002')""",
            int(block_id), trx_id, journal_no,
        )

        # Credit item (fund collection)
        item_id = await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')")
        await conn.execute(
            """INSERT INTO transaction.transactionitem
               (transactionitemid, transactionid, branchcode, currencycode,
                mutationtype, amount, transactionitemtype, description, refaccountno,
                refaccountname, accountcode, parameterjournalid)
               VALUES ($1, $2, $3, 'IDR', 'C', $4, 'A', $5, $6, $7, $8, '10')""",
            item_id, trx_id, coll_branch, amount, description, coll_acct,
            coll_info['account_name'], coll_gl,
        )
        await conn.execute(
            """INSERT INTO transaction.accounttransactionitem
               (transactionitemid, accounttitype, accountno, fundentity, donorid, isupdatebalance)
               VALUES ($1, 'D', $2, $3, $4, 'T')""",
            item_id, coll_acct, fund_entity, donor_id,
        )
        await conn.execute(
            "UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1",
            coll_acct, amount,
        )
        await _upsert_donor_total_fund(conn, donor_id, fund_entity, amount)


        # Debit item (cash)
        bank_item_id = await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')")
        await conn.execute(
            """INSERT INTO transaction.transactionitem
               (transactionitemid, transactionid, branchcode, currencycode,
                mutationtype, amount, transactionitemtype, description, refaccountno,
                refaccountname, accountcode, parameterjournalid)
               VALUES ($1, $2, $3, 'IDR', 'D', $4, 'A', $5, $6, $7, $8, '10')""",
            bank_item_id, trx_id, cash_branch, amount, description, cash_accountno,
            cash_info['account_name'], cash_gl,
        )
        await conn.execute(
            """INSERT INTO transaction.accounttransactionitem
               (transactionitemid, accounttitype, accountno, isupdatebalance)
               VALUES ($1, 'C', $2, 'T')""",
            bank_item_id, cash_accountno,
        )
        await conn.execute(
            "UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1",
            cash_accountno, amount,
        )

        posting_items = [
            PostingItem(
                transaction_item_id=int(item_id), journal_code='10', account_code=coll_gl,
                branch_code=coll_branch, mutation_type='C', amount=Decimal(str(amount)),
                ref_account_no=coll_acct, ref_account_name=coll_info['account_name'],
                description=description, source_class_id='DonorTransactionItem',
            ),
            PostingItem(
                transaction_item_id=int(bank_item_id), journal_code='10', account_code=cash_gl,
                branch_code=cash_branch, mutation_type='D', amount=Decimal(str(amount)),
                ref_account_no=cash_accountno, ref_account_name=cash_info['account_name'],
                description=description, source_class_id='AccountTransactionItem',
            ),
        ]
        lines = await build_lines(conn, posting_items, tx_branch_code=branch_code)
        await write_journal(
            conn, journal_no=journal_no, journal_type='SD002', tx_date=tx_date,
            period=period, description=description, userid=inputer,
            branch_code=branch_code, source_app_ref=str(trx_id),
            block_id=int(block_id), lines=lines, now=now_naive,
        )

        await conn.execute(
            "UPDATE transaction.transaction SET journalno = $2 WHERE transactionid = $1",
            trx_id, journal_no,
        )

        # Mark item as processed + set transactionid
        await conn.execute(
            """UPDATE transaction.humancapitalbatchitem
               SET isprocessed = 'Y', transactionid = $2, donorid = $3
               WHERE batchitemid = $1""",
            item['batchitemid'], trx_id, donor_id,
        )


_HEARTBEAT_EVERY = 100


async def _heartbeat(conn, batch_period_desc: str) -> None:
    """Perbarui updated_at submission PROCESSING agar sweeper (ambang 15 menit) tidak
    menganggap dispatch batch besar yang masih berjalan sebagai macet."""
    await conn.execute(
        """UPDATE otorisasi.submission SET updated_at = NOW()
           WHERE entity_type = 'hc_zis_upload' AND status = 'PROCESSING'
             AND payload->>'batch_period_desc' = $1""",
        batch_period_desc,
    )


async def create_from_payload(payload: dict, user_id: str, branch_code: str) -> int:
    """Dispatcher: hc_zis_upload — INSERT batch + items + create transactions."""
    pool = get_pool()
    year = datetime.now(timezone.utc).year

    batch_period_desc = payload.get('batch_period_desc', '')
    tanggal_transaksi = payload.get('tanggal_transaksi', '')
    namafile = payload.get('namafile', '')
    items_data = payload.get('items', [])
    totals = payload.get('totals', {})
    if not str(tanggal_transaksi or '').strip():
        raise PeriodClosedError('Tanggal transaksi batch HC ZIS wajib diisi')
    tx_date = to_posting_date(str(tanggal_transaksi))

    async with pool.acquire() as conn:
        fund_configs = await resolve_fund_configs(conn, items_data)

        # Cek periode lebih dulu agar header batch tidak dibuat untuk tanggal tertutup
        async with conn.transaction():
            await assert_posting_date_open(conn, tx_date)

        # Resume: batch header periode ini sudah ada (dispatch sebelumnya terputus, mis.
        # server restart) → pakai lagi; item yang sudah tercatat (datano) dilewati agar
        # approve ulang tidak memposting ganda. Item + jurnal di-commit per transaksi item,
        # jadi keberadaan baris item = bukti item itu sudah terposting.
        batch_id = await conn.fetchval(
            """SELECT batchid FROM transaction.humancapitalbatch
               WHERE batchperioddesc = $1 ORDER BY batchid DESC LIMIT 1""",
            batch_period_desc,
        )
        done_datano: set[int] = set()
        if batch_id is not None:
            done_datano = {
                int(r['datano']) for r in await conn.fetch(
                    "SELECT datano FROM transaction.humancapitalbatchitem WHERE batchid = $1",
                    batch_id,
                )
            }
        else:
            async with conn.transaction():
                batch_id = await conn.fetchval(
                    """INSERT INTO transaction.humancapitalbatch
                       (batchperioddesc, transactiondate, uploaduserid, uploaddate,
                        namafile, branchcode, grandtotal, totalrecord)
                       VALUES ($1, CAST($2 AS DATE), $3, NOW(), $4, $5, $6, $7)
                       RETURNING batchid""",
                    # asyncpg butuh `date` (bukan str ISO) untuk parameter yang di-CAST ke DATE
                    batch_period_desc, tx_date, user_id,
                    namafile, branch_code,
                    float(totals.get('grand_total', 0)),
                    len(items_data),
                )

        # Process each item
        for idx, item_data in enumerate(items_data, start=1):
            if idx % _HEARTBEAT_EVERY == 0:
                await _heartbeat(conn, batch_period_desc)
            if int(item_data.get('data_no', 0)) in done_datano:
                continue
            # Hanya nominal > 0 yang diposting (per dana, lihat _commit_hc_item); baris tanpa
            # satu pun dana positif (non-wakaf) dilewati. Nominal negatif = koreksi, tidak diposting.
            posted_amounts = [
                float(item_data.get(k, 0) or 0)
                for k in ('zakat_amount', 'infaq_amount', 'anak_asuh_amount',
                          'anak_yatim_amount', 'taqurma_amount')
            ]
            total_amount = sum(a for a in posted_amounts if a > 0)
            if total_amount <= 0:
                continue

            async with conn.transaction():
                # Insert item row
                batchitemid = await conn.fetchval(
                    """INSERT INTO transaction.humancapitalbatchitem
                       (batchid, datano, businessareacode, businessareadescription,
                        employeenumber, name, birthplace, workareaname, mobilephone,
                        birthdate, gender, maritalstatus, position, organizationalunit,
                        amountzakat, amountinfaq, amountanakasuh, amountanakyatim,
                        amountwakaf, amountqurban, totalamount)
                       VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9,
                               CASE WHEN $10 = '' THEN NULL ELSE CAST($10 AS DATE) END,
                               $11, $12, $13, $14,
                               $15, $16, $17, $18, $19, $20, $21)
                       RETURNING batchitemid""",
                    batch_id,
                    int(item_data.get('data_no', 0)),
                    item_data.get('business_area_code', ''),
                    item_data.get('business_area_desc', ''),
                    item_data.get('employee_number', ''),
                    item_data.get('employee_name', ''),
                    item_data.get('birth_place', ''),
                    item_data.get('work_area_name', ''),
                    item_data.get('mobile_phone', ''),
                    item_data.get('birth_date', ''),
                    item_data.get('gender', ''),
                    item_data.get('marital_status', ''),
                    item_data.get('position', ''),
                    item_data.get('organization_unit', ''),
                    float(item_data.get('zakat_amount', 0)),
                    float(item_data.get('infaq_amount', 0)),
                    float(item_data.get('anak_asuh_amount', 0)),
                    float(item_data.get('anak_yatim_amount', 0)),
                    float(item_data.get('wakaf_amount', 0)),
                    float(item_data.get('taqurma_amount', 0)),
                    total_amount,
                )

                # Map field names to DB column names for _commit_hc_item
                item_db = {
                    'batchitemid': batchitemid,
                    'employeenumber': item_data.get('employee_number', ''),
                    'name': item_data.get('employee_name', ''),
                    'gender': item_data.get('gender', ''),
                    'maritalstatus': item_data.get('marital_status', ''),
                    'birthplace': item_data.get('birth_place', ''),
                    'birthdate': item_data.get('birth_date', '') or None,
                    'mobilephone': item_data.get('mobile_phone', ''),
                    'position': item_data.get('position', ''),
                    'organizationalunit': item_data.get('organization_unit', ''),
                    'businessareadescription': item_data.get('business_area_desc', ''),
                    'amountzakat': float(item_data.get('zakat_amount', 0)),
                    'amountinfaq': float(item_data.get('infaq_amount', 0)),
                    'amountanakasuh': float(item_data.get('anak_asuh_amount', 0)),
                    'amountanakyatim': float(item_data.get('anak_yatim_amount', 0)),
                    'amountwakaf': float(item_data.get('wakaf_amount', 0)),
                    'amountqurban': float(item_data.get('taqurma_amount', 0)),
                }

                donor_id = await _get_or_create_donor(conn, item_db, branch_code, user_id)
                await _commit_hc_item(
                    conn, item_db,
                    donor_id=donor_id,
                    branch_code=branch_code,
                    inputer=user_id,
                    fund_configs=fund_configs,
                    year=year,
                    batch_id=batch_id,
                    tx_date=tx_date,
                )

    return batch_id


async def batch_transaction_ids(conn, batch_id: int) -> list[int]:
    """Semua transaksi yang diposting dispatcher `hc_zis_upload` untuk batch ini.

    Satu baris karyawan bisa menghasilkan beberapa transaksi (satu per dana), sedangkan
    `humancapitalbatchitem.transactionid` hanya menyimpan satu — jadi jangan dipakai sebagai
    sumber. `transaction.batchid` saja juga ambigu (ID batch HC bertabrakan dengan
    `batchupload`), maka dikunci dengan `transactioncode='SD002'` + nomor `BPZIS-` yang hanya
    dibuat dispatcher ini (legacy: `KM-...-BPZIS-...` dengan batchid lain).
    """
    rows = await conn.fetch(
        """SELECT transactionid FROM transaction.transaction
           WHERE batchid = $1 AND transactioncode = 'SD002' AND transactionno LIKE 'BPZIS-%'
           ORDER BY transactionid""",
        batch_id,
    )
    return [int(r['transactionid']) for r in rows]


async def is_new_app_batch(conn, batch_id: int) -> bool:
    """True bila batch dibuat dispatcher `hc_zis_upload` aplikasi baru.

    Batch legacy tidak tertaut ke transaksinya (item tanpa transactionid, transaksi legacy
    memakai batchid lain), jadi hapus / ubah tanggal dari aplikasi baru akan meninggalkan
    posting legacy apa adanya → ditolak (fail-closed).
    """
    return bool(await conn.fetchval(
        """SELECT 1 FROM otorisasi.submission
           WHERE entity_type = 'hc_zis_upload' AND status = 'AUTHORIZED' AND result_entity_id = $1
           LIMIT 1""",
        batch_id,
    ))


LEGACY_BATCH_MSG = (
    'Batch ini diupload dari aplikasi lama (legacy); hapus / ubah tanggal hanya untuk batch '
    'yang diupload dari aplikasi baru'
)


async def delete_from_payload(payload: dict, user_id: str, branch_code: str) -> None:
    """Dispatcher: hc_zis_delete — reverse transactions + delete batch."""
    pool = get_pool()
    batch_id = int(payload.get('batch_id', 0))
    if not batch_id:
        raise ValueError('batch_id missing in payload')

    async with pool.acquire() as conn:
        if not await is_new_app_batch(conn, batch_id):
            raise ValueError(LEGACY_BATCH_MSG)
        trx_ids = await batch_transaction_ids(conn, batch_id)

        async with conn.transaction():
            # Cek periode atas tanggal jurnal yang akan dihapus (SEBELUM menghapus apa pun)
            if trx_ids:
                date_rows = await conn.fetch(
                    """SELECT DISTINCT CAST(COALESCE(j.journal_date, t.actualdate) AS DATE) AS d
                       FROM transaction.transaction t
                       LEFT JOIN transaction.journal j ON j.journal_no = t.journalno
                       WHERE t.transactionid = ANY(CAST($1 AS INT[]))""",
                    trx_ids,
                )
                for dr in date_rows:
                    if dr['d'] is not None:
                        await assert_posting_date_open(conn, to_posting_date(dr['d']))

            for trx_id in trx_ids:
                # Reverse balance for each transaction item
                await conn.execute(
                    """UPDATE transaction.financialaccount fa
                       SET balance = COALESCE(fa.balance, 0) - CAST(ti.amount AS numeric)
                       FROM transaction.transactionitem ti
                       JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
                       WHERE ti.transactionid = $1
                         AND ati.accountno = fa.accountno
                         AND ati.isupdatebalance = 'T'""",
                    trx_id,
                )
                # Reverse donortotalfund
                await conn.execute(
                    """UPDATE fund.donortotalfund dtf
                       SET totalamount = COALESCE(dtf.totalamount, 0) - CAST(ti.amount AS numeric)
                       FROM transaction.transactionitem ti
                       JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
                       WHERE ti.transactionid = $1
                         AND ati.accounttitype = 'D'
                         AND dtf.donorid = ati.donorid
                         AND dtf.fundentity = ati.fundentity""",
                    trx_id,
                )
                # Delete journal items + journal + block
                journal_no = await conn.fetchval(
                    "SELECT journalno FROM transaction.transaction WHERE transactionid = $1", trx_id
                )
                if journal_no:
                    await conn.execute("DELETE FROM transaction.journalitem WHERE fl_journal = $1", journal_no)
                    await conn.execute("DELETE FROM transaction.journalblock WHERE journal_no = $1", journal_no)
                    await conn.execute("DELETE FROM transaction.journal WHERE journal_no = $1", journal_no)

                await conn.execute("DELETE FROM transaction.accounttransactionitem WHERE transactionitemid IN (SELECT transactionitemid FROM transaction.transactionitem WHERE transactionid = $1)", trx_id)
                await conn.execute("DELETE FROM transaction.transactionitem WHERE transactionid = $1", trx_id)
                await conn.execute("DELETE FROM transaction.transaction WHERE transactionid = $1", trx_id)

            await conn.execute("DELETE FROM transaction.humancapitalpassedreport WHERE batchid = $1", batch_id)
            await conn.execute("DELETE FROM transaction.humancapitalbatchitem WHERE batchid = $1", batch_id)
            await conn.execute("DELETE FROM transaction.humancapitalbatch WHERE batchid = $1", batch_id)


async def update_date_from_payload(payload: dict, user_id: str, branch_code: str) -> None:
    """Dispatcher: hc_zis_update_date — update transaction date + journal period."""
    pool = get_pool()
    batch_id = int(payload.get('batch_id', 0))
    tanggal_baru = payload.get('tanggal_baru', '')
    if not batch_id or not tanggal_baru:
        raise ValueError('batch_id or tanggal_baru missing in payload')

    new_date = to_posting_date(str(tanggal_baru))

    async with pool.acquire() as conn:
        if not await is_new_app_batch(conn, batch_id):
            raise ValueError(LEGACY_BATCH_MSG)
        trx_ids = await batch_transaction_ids(conn, batch_id)

        async with conn.transaction():
            # Cek periode tanggal BARU + semua tanggal jurnal LAMA (SEBELUM mengubah apa pun)
            new_period = await assert_posting_date_open(conn, new_date)
            ids = trx_ids
            if ids:
                date_rows = await conn.fetch(
                    """SELECT DISTINCT CAST(COALESCE(j.journal_date, t.actualdate) AS DATE) AS d
                       FROM transaction.transaction t
                       LEFT JOIN transaction.journal j ON j.journal_no = t.journalno
                       WHERE t.transactionid = ANY(CAST($1 AS INT[]))""",
                    ids,
                )
                for dr in date_rows:
                    if dr['d'] is not None:
                        await assert_posting_date_open(conn, to_posting_date(dr['d']))

            for trx_id in trx_ids:
                await conn.execute(
                    "UPDATE transaction.transaction SET actualdate = $2, transactiondate = $2 WHERE transactionid = $1",
                    trx_id, new_date,
                )
                journal_no = await conn.fetchval(
                    "SELECT journalno FROM transaction.transaction WHERE transactionid = $1", trx_id
                )
                if journal_no:
                    await conn.execute(
                        """UPDATE transaction.journal
                           SET journal_date = $2,
                               journal_date_posting = $2,
                               transaction_date = $2,
                               periode_code = $3,
                               fl_accountingperiode = $4,
                               fl_accountingyear = $5
                           WHERE journal_no = $1""",
                        journal_no, new_date, new_period['periode_code'],
                        new_period['fl_accountingperiode'], new_period['fl_accountingyear'],
                    )

            await conn.execute(
                "UPDATE transaction.humancapitalbatch SET transactiondate = $2 WHERE batchid = $1",
                batch_id, new_date,
            )
