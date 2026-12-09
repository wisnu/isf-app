"""Dispatcher services untuk Upload ZIS Multi Bank (TRANS046 upload & TRANS047 delete)."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from app.shared.accounting import (
    PeriodClosedError, PostingItem, account_info, assert_posting_date_open, build_lines,
    gl_for_cash_account, gl_for_collection, to_posting_date, write_journal,
)
from app.shared.db import get_pool

from .schema import FUND_ENTITY_MAP, PRODUCT_COLUMN_MAP, PRODUCT_ID_MAP, validate_row_amounts


async def _get_default_donor(conn) -> tuple[int, str, str]:
    row = await conn.fetchrow(
        """SELECT nilai_parameter
           FROM transaction.parameterglobal
           WHERE kode_parameter = 'DEF_DONOR'"""
    )
    donor_id = int(row['nilai_parameter']) if row and row['nilai_parameter'] is not None else 1
    drow = await conn.fetchrow(
        "SELECT donorid, donorno, donorname FROM fund.donor WHERE donorid = $1",
        donor_id,
    )
    if drow:
        return int(drow['donorid']), (drow['donorno'] or ''), (drow['donorname'] or 'HAMBA ALLAH')
    return donor_id, '', 'HAMBA ALLAH'


async def _next_donor_no(conn, prefix: str = 'P') -> str:
    """Generate nomor donatur berikutnya via fund.custom_idgen (pola fundraising/donors)."""
    row = await conn.fetchrow(
        "SELECT last_id FROM fund.custom_idgen WHERE idname = 'DONOR' AND idcode = $1 FOR UPDATE",
        prefix,
    )
    if row:
        new_id = int(row['last_id']) + 1
        await conn.execute(
            "UPDATE fund.custom_idgen SET last_id = $1 WHERE idname = 'DONOR' AND idcode = $2",
            new_id, prefix,
        )
    else:
        current_max = await conn.fetchval(
            """SELECT COALESCE(MAX(CAST(SUBSTRING(donorno, 2) AS INTEGER)), 0)
               FROM fund.donor
               WHERE donorno LIKE $1""",
            prefix + '%',
        )
        new_id = int(current_max or 0) + 1
        await conn.execute(
            "INSERT INTO fund.custom_idgen (idname, idcode, last_id, locked) VALUES ('DONOR', $1, $2, 'F')",
            prefix, new_id,
        )
    return prefix + str(new_id).zfill(7)


async def _create_nonemployee_individual_donor(
    conn,
    *,
    donor_name: str,
    join_date: date,
    branch_code: str,
) -> tuple[int, str, str]:
    """Auto-register donatur individu eksternal baru (parity create_nonemployee_individualdonor)."""
    existing = await conn.fetchrow(
        """SELECT d.donorid, d.donorno, d.donorname
           FROM fund.donor d
           JOIN fund.individualdonor di ON di.donorid = d.donorid
           WHERE UPPER(d.donorname) = UPPER($1)
             AND COALESCE(d.status, 'A') <> 'N'
           ORDER BY d.donorid
           LIMIT 1""",
        donor_name,
    )
    if existing:
        return int(existing['donorid']), (existing['donorno'] or ''), (existing['donorname'] or donor_name)

    donor_id = int(await conn.fetchval("SELECT nextval('fund.seq_donor')"))
    donor_no = await _next_donor_no(conn, 'P')
    clean_name = donor_name.upper()[:200]

    await conn.execute(
        """INSERT INTO fund.donor
           (donorid, donorno, donorname, status, branchcode, joindate, npwp, npwz,
            economicsector, phonenumber, fax, addressstreet, addresskelurahan,
            addresskecamatan, addresscity, addresspostalcode, addressstate,
            idpropinsi, idnegara, marketerid, donortype)
           VALUES ($1,$2,$3,'A',$4,$5,'','','','','','','','','','','',NULL,NULL,NULL,'P')""",
        donor_id, donor_no, clean_name, branch_code, join_date,
    )
    await conn.execute(
        """INSERT INTO fund.individualdonor
           (donorid, gender, birthplace, birthdate, identitytype, identitynumber,
            religion, maritalstate, email, mobilephone, statusrumah,
            isinternalemployee, workidentitynumber, workareaid, workareaidinitial,
            workunit, workposition, workbusinessarea, fworkid,
            donorgroup, idpropinsioffice, officeaddress, officekelurahan, officekecamatan,
            officecity, officephonenumber, officepostalcode,
            corporatename, jobposition, couplename, child)
           VALUES ($1,'','',NULL,'K','',NULL,'','','','','F','',NULL,NULL,'','','',NULL,'N',NULL,'','','','','','','','',NULL,NULL)""",
        donor_id,
    )
    return donor_id, donor_no, clean_name


async def _resolve_product_account(conn, product_id: int, branch_code: str) -> dict | None:
    """Resolve rekening produk + kategori dana. Coba branch aktif lalu fallback '001'."""
    for candidate_branch in ([branch_code, '001'] if branch_code != '001' else ['001']):
        row = await conn.fetchrow(
            """SELECT pa.accountno,
                      COALESCE(p.fundcategory, 'I') AS fundcategory
               FROM transaction.productaccount pa
               JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
               JOIN transaction.product p ON p.productid = pa.productid
               WHERE pa.productid = $1
                 AND fa.branchcode = $2
                 AND fa.financialaccounttype = 'P'
                 AND COALESCE(fa.status, 'A') = 'A'
               ORDER BY pa.accountno
               LIMIT 1""",
            product_id, candidate_branch,
        )
        if row:
            return dict(row)
    return None


async def _resolve_bank_account(conn, bank_account_no: str) -> dict | None:
    row = await conn.fetchrow(
        """SELECT accountno, bankaccountno, cashcode
           FROM transaction.cashaccount
           WHERE bankaccountno = $1 OR accountno = $1
           LIMIT 1""",
        bank_account_no,
    )
    return dict(row) if row else None


async def _upsert_donor_total_fund(conn, donor_id: int, fund_entity: int, amount: float) -> None:
    existing = await conn.fetchrow(
        """SELECT totalfundid
           FROM fund.donortotalfund
           WHERE donorid = $1 AND fundentity = $2
           ORDER BY totalfundid
           LIMIT 1""",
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
        new_id = int(await conn.fetchval("SELECT nextval('fund.seq_donortotalfund')"))
        await conn.execute(
            """INSERT INTO fund.donortotalfund
               (totalfundid, donorid, fundentity, totalamount)
               VALUES ($1, $2, $3, $4)""",
            new_id, donor_id, fund_entity, amount,
        )


def _parse_iso_date(raw: str | None) -> date:
    if raw:
        return date.fromisoformat(raw[:10])
    return datetime.now(timezone.utc).date()


def _required_trx_date(r: dict) -> date:
    """Tanggal transaksi baris wajib (tanpa fallback "sekarang") — untuk posting jurnal."""
    raw = r.get('transaction_date')
    if not raw:
        raise PeriodClosedError(f"Tanggal transaksi baris ke-{r.get('row_no')} kosong")
    return to_posting_date(str(raw))


async def create_from_payload(payload: dict, user_id: str, branch_code: str) -> int:
    """Dispatcher zis_multi_bank_upload (TRANS046) — commit batch + donor + SDMULTI + jurnal."""
    eff_branch = branch_code or '001'
    filename = str(payload.get('filename') or 'upload.xlsx')
    description_hdr = str(payload.get('description') or '').upper()
    rows = payload.get('rows') or []
    if not rows:
        raise ValueError('Payload Upload ZIS Multi Bank tidak memiliki baris transaksi')
    # H2 (defense in depth): validasi ulang nominal sebelum posting apa pun.
    for r in rows:
        msg = validate_row_amounts(r if isinstance(r, dict) else {})
        if msg:
            raise ValueError(msg)

    pool = get_pool()
    now = datetime.now(timezone.utc)
    now_naive = now.replace(tzinfo=None)
    year = now.year

    async with pool.acquire() as conn:
        async with conn.transaction():
            # Cek periode akuntansi semua tanggal baris SEBELUM menulis apa pun
            # (satu baris di hari tertutup → seluruh batch ditolak; satu transaksi atomik)
            periods: dict[date, dict] = {}
            for r in rows:
                d = _required_trx_date(r)
                if d not in periods:
                    periods[d] = await assert_posting_date_open(conn, d)

            default_donor = await _get_default_donor(conn)

            # 1. Buat header BatchUpload (batchuploadtype = 'M')
            batch_id = int(await conn.fetchval("SELECT nextval('transaction.seq_batchupload')"))
            total_amount_hdr = sum(float(r.get('amount') or 0) for r in rows)
            await conn.execute(
                """INSERT INTO transaction.batchupload
                   (batchid, filename, description, branchcode, uploaduser, authorizeduser,
                    uploaddate, totalrecord, totalamount, batchuploadtype, authstatus)
                   VALUES ($1, $2, $3, $4, $5, $5, $6, $7, $8, 'M', 'A')""",
                batch_id, filename, description_hdr, eff_branch, user_id,
                now_naive, len(rows), total_amount_hdr,
            )

            # 2. Kumpulkan dan auto-create donatur baru (JoinDate = tanggal transaksi paling awal)
            new_donor_dates: dict[str, date] = {}
            for r in rows:
                if r.get('is_donor_registered') == 'F':
                    dname = str(r.get('donor_name_from_desc') or '').strip().upper()
                    if not dname:
                        continue
                    trx_dt = _parse_iso_date(r.get('transaction_date'))
                    if dname not in new_donor_dates or trx_dt < new_donor_dates[dname]:
                        new_donor_dates[dname] = trx_dt

            created_donors: dict[str, tuple[int, str, str]] = {}
            for dname, jdate in new_donor_dates.items():
                created_donors[dname] = await _create_nonemployee_individual_donor(
                    conn, donor_name=dname, join_date=jdate, branch_code=eff_branch,
                )

            # Cache lookup productaccount & cashaccount
            product_acct_cache: dict[str, tuple[int, str, int]] = {}
            bank_cache: dict[str, dict] = {}
            donor_info_cache: dict[int, tuple[int, str, str]] = {default_donor[0]: default_donor}

            # 3. Proses setiap baris transaksi dalam satu transaksi atomik
            for r in rows:
                trx_date = _required_trx_date(r)
                item_desc = str(r.get('description') or description_hdr).replace('`', '')
                ref_no = str(r.get('reference_no') or '')
                bank_acct_no = str(r.get('bank_account_no') or '').strip()

                if bank_acct_no not in bank_cache:
                    bank_row = await _resolve_bank_account(conn, bank_acct_no)
                    if not bank_row:
                        raise ValueError(
                            f'Nomor Rekening Bank {bank_acct_no} tidak terdaftar di sistem'
                        )
                    bank_cache[bank_acct_no] = bank_row
                bank = bank_cache[bank_acct_no]
                cash_accountno = bank['accountno']
                cash_code = bank.get('cashcode') or 'KM'
                cash_gl = await gl_for_cash_account(conn, cash_accountno)
                cash_info = await account_info(conn, cash_accountno)
                cash_branch = cash_info['branch_code'] or eff_branch

                # Resolve donor
                donor_name_desc = str(r.get('donor_name_from_desc') or '').strip().upper()
                is_reg = r.get('is_donor_registered') == 'T'
                is_create_new = 'F'
                if not is_reg and donor_name_desc and donor_name_desc in created_donors:
                    donor_id, donor_no, donor_name = created_donors[donor_name_desc]
                    is_create_new = 'T'
                else:
                    donor_id = int(r.get('donor_id') or default_donor[0])
                    if donor_id not in donor_info_cache:
                        drow = await conn.fetchrow(
                            "SELECT donorid, donorno, donorname FROM fund.donor WHERE donorid = $1",
                            donor_id,
                        )
                        if drow:
                            donor_info_cache[donor_id] = (
                                int(drow['donorid']),
                                drow['donorno'] or '',
                                drow['donorname'] or 'HAMBA ALLAH',
                            )
                        else:
                            donor_info_cache[donor_id] = default_donor
                    donor_id, donor_no, donor_name = donor_info_cache[donor_id]

                # Kumpulkan produk dengan amount > 0
                active_products: list[tuple[str, int, float, str, int]] = []
                total_item_amount = 0.0
                product_amounts: dict[str, float] = {}
                for prod_key, json_field, db_col in PRODUCT_COLUMN_MAP:
                    amt = float(r.get(json_field) or 0.0)
                    product_amounts[db_col] = amt
                    if amt <= 0.0:
                        continue
                    if prod_key not in product_acct_cache:
                        prod_id = PRODUCT_ID_MAP[prod_key]
                        pa = await _resolve_product_account(conn, prod_id, eff_branch)
                        if not pa:
                            raise ValueError(
                                f'Rekening produk {prod_key} ({prod_id}) untuk cabang {eff_branch} tidak ditemukan'
                            )
                        fund_entity = FUND_ENTITY_MAP.get(str(pa['fundcategory'] or 'I'), 2)
                        product_acct_cache[prod_key] = (prod_id, pa['accountno'], fund_entity)
                    prod_id, coll_acct, fund_entity = product_acct_cache[prod_key]
                    active_products.append((prod_key, prod_id, amt, coll_acct, fund_entity))
                    total_item_amount += amt

                if not active_products:
                    raise ValueError(
                        f"Baris ke-{r.get('row_no')} tidak memiliki nominal produk > 0"
                    )

                # Insert BatchUploadItem
                batch_item_id = int(
                    await conn.fetchval("SELECT nextval('transaction.seq_batchuploaditem')")
                )
                await conn.execute(
                    """INSERT INTO transaction.batchuploaditem
                       (batchitemid, batchid, transactiondate, amount, description, referenceno,
                        bankaccountno, accountno, validationstatus, donorid, donornamefromdesc,
                        iscreatenewdonor, authstatus,
                        amountzakatprofesi, amountzakatmaal, amountzakatfitrah,
                        amountzakatperusahaan, amountinfaq, amountinfaqterikat,
                        amountdpu, amountanakyatim, amountanakasuh,
                        amounttitipanwakaf, amounttitipanqurban,
                        amountqurban, amountnonhalal, amountfidyah)
                       VALUES ($1,$2,$3,$4,$5,$6,$7,$8,'T',$9,$10,$11,'A',
                               $12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22,$23,$24,$25)""",
                    batch_item_id, batch_id, trx_date, total_item_amount, item_desc, ref_no,
                    bank_acct_no, cash_accountno, donor_id, donor_name_desc, is_create_new,
                    product_amounts['amountzakatprofesi'],
                    product_amounts['amountzakatmaal'],
                    product_amounts['amountzakatfitrah'],
                    product_amounts['amountzakatperusahaan'],
                    product_amounts['amountinfaq'],
                    product_amounts['amountinfaqterikat'],
                    product_amounts['amountdpu'],
                    product_amounts['amountanakyatim'],
                    product_amounts['amountanakasuh'],
                    product_amounts['amounttitipanwakaf'],
                    product_amounts['amounttitipanqurban'],
                    product_amounts['amountqurban'],
                    product_amounts['amountnonhalal'],
                    product_amounts['amountfidyah'],
                )

                # Generate transactionno + journal_no
                seq_no = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
                transactionno = f"SDMULTI-{year}-{eff_branch}-{cash_code}-{int(seq_no):07d}"
                jseq = await conn.fetchval("SELECT nextval('transaction.seq_transactionnumber')")
                journal_no = f"J{eff_branch}-{year}-{int(jseq):07d}"

                # Insert Transaction header (set channelaccountno untuk rollback delete!)
                transaction_id = int(
                    await conn.fetchval("SELECT nextval('transaction.seq_transaction')")
                )
                await conn.execute(
                    """INSERT INTO transaction.transaction
                       (transactionid, transactiondate, transactiontime, actualdate,
                        referenceno, description, inputer, transactioncode, channelcode,
                        channelaccountno, branchcode, authstatus, isposted, batchid,
                        donorid, donorname, amount, currencycode, transactionno, journalno)
                       VALUES ($1, $2, $3, $2, $4, $5, $6, 'SDMULTI', 'A',
                               $7, $8, 'A', 'T', $9, $10, $11, $12, 'IDR', $13, $14)""",
                    transaction_id, trx_date, now_naive,
                    ref_no, item_desc, user_id,
                    cash_accountno, eff_branch, batch_id,
                    donor_id, donor_name, total_item_amount, transactionno, journal_no,
                )

                # Journal block + header
                block_id = int(
                    await conn.fetchval("SELECT nextval('transaction.seq_journalblock')")
                )
                await conn.execute(
                    """INSERT INTO transaction.journalblock
                       (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
                       VALUES ($1, 'Transaction', $2, $3, 'CORE', 'SDMULTI')""",
                    block_id, transaction_id, journal_no,
                )
                posting_items: list[PostingItem] = []
                # Sisi KREDIT per produk aktif
                for _prod_key, _prod_id, amt, coll_acct, fund_entity in active_products:
                    coll_gl = await gl_for_collection(conn, coll_acct, fund_entity)
                    coll_info = await account_info(conn, coll_acct)
                    coll_branch = coll_info['branch_code'] or eff_branch
                    item_id = int(
                        await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')")
                    )
                    await conn.execute(
                        """INSERT INTO transaction.transactionitem
                           (transactionitemid, transactionid, branchcode, currencycode,
                            mutationtype, amount, transactionitemtype, description,
                            refaccountno, refaccountname, accountcode, parameterjournalid)
                           VALUES ($1, $2, $3, 'IDR', 'C', $4, 'A', $5, $6, $7, $8, '10')""",
                        item_id, transaction_id, coll_branch, amt, item_desc, coll_acct,
                        coll_info['account_name'], coll_gl,
                    )
                    await conn.execute(
                        """INSERT INTO transaction.accounttransactionitem
                           (transactionitemid, accounttitype, accountno, fundentity,
                            donorid, isupdatebalance)
                           VALUES ($1, 'D', $2, $3, $4, 'T')""",
                        item_id, coll_acct, fund_entity, donor_id,
                    )
                    await conn.execute(
                        """UPDATE transaction.financialaccount
                           SET balance = COALESCE(balance, 0) + $2
                           WHERE accountno = $1""",
                        coll_acct, amt,
                    )
                    # Parity DonaturModule.SetTotalFund: update fundentity spesifik + fundentity = 0
                    await _upsert_donor_total_fund(conn, donor_id, fund_entity, amt)
                    await _upsert_donor_total_fund(conn, donor_id, 0, amt)

                    posting_items.append(PostingItem(
                        transaction_item_id=item_id, journal_code='10', account_code=coll_gl,
                        branch_code=coll_branch, mutation_type='C', amount=Decimal(str(amt)),
                        ref_account_no=coll_acct, ref_account_name=coll_info['account_name'],
                        description=item_desc, source_class_id='DonorTransactionItem',
                    ))

                # Sisi DEBIT bank
                bank_item_id = int(
                    await conn.fetchval("SELECT nextval('transaction.seq_transactionitem')")
                )
                await conn.execute(
                    """INSERT INTO transaction.transactionitem
                       (transactionitemid, transactionid, branchcode, currencycode,
                        mutationtype, amount, transactionitemtype, description,
                        refaccountno, refaccountname, accountcode, parameterjournalid)
                       VALUES ($1, $2, $3, 'IDR', 'D', $4, 'A', $5, $6, $7, $8, '10')""",
                    bank_item_id, transaction_id, cash_branch, total_item_amount, item_desc,
                    cash_accountno, cash_info['account_name'], cash_gl,
                )
                await conn.execute(
                    """INSERT INTO transaction.accounttransactionitem
                       (transactionitemid, accounttitype, accountno, isupdatebalance)
                       VALUES ($1, 'A', $2, 'T')""",
                    bank_item_id, cash_accountno,
                )
                await conn.execute(
                    """UPDATE transaction.financialaccount
                       SET balance = COALESCE(balance, 0) + $2
                       WHERE accountno = $1""",
                    cash_accountno, total_item_amount,
                )
                posting_items.append(PostingItem(
                    transaction_item_id=bank_item_id, journal_code='10', account_code=cash_gl,
                    branch_code=cash_branch, mutation_type='D',
                    amount=Decimal(str(total_item_amount)),
                    ref_account_no=cash_accountno, ref_account_name=cash_info['account_name'],
                    description=item_desc, source_class_id='AccountTransactionItem',
                ))
                lines = await build_lines(conn, posting_items, tx_branch_code=eff_branch)
                await write_journal(
                    conn, journal_no=journal_no, journal_type='SDMULTI', tx_date=trx_date,
                    period=periods[trx_date], description=item_desc, userid=user_id,
                    branch_code=eff_branch, source_app_ref=str(transaction_id),
                    block_id=block_id, lines=lines, now=now_naive,
                )

                # Link BatchUploadItem -> Transaction
                await conn.execute(
                    """UPDATE transaction.batchuploaditem
                       SET transactionid = $2, transactionno = $3
                       WHERE batchitemid = $1""",
                    batch_item_id, transaction_id, transactionno,
                )

                # Audit history
                history_id = int(
                    await conn.fetchval("SELECT nextval('transaction.seq_transhistoryofchanges')")
                )
                await conn.execute(
                    """INSERT INTO transaction.transhistoryofchanges
                       (historyid, transactionid, transactionno, userid, processtime, changetype)
                       VALUES ($1, $2, $3, $4, $5, 'I')""",
                    history_id, transaction_id, transactionno, user_id, now_naive,
                )

    return batch_id


async def delete_from_payload(payload: dict, user_id: str, branch_code: str) -> int:
    """Dispatcher zis_multi_bank_delete (TRANS047) — rollback atomik via temp table."""
    pool = get_pool()
    batch_id = int(payload.get('batch_id') or 0)
    if not batch_id:
        raise ValueError('batch_id tidak ditemukan pada payload')

    async with pool.acquire() as conn:
        async with conn.transaction():
            batch = await conn.fetchrow(
                """SELECT batchid
                   FROM transaction.batchupload
                   WHERE batchid = $1 AND batchuploadtype = 'M'""",
                batch_id,
            )
            if not batch:
                raise ValueError(f'Batch {batch_id} tidak ditemukan')

            # Cek periode atas tanggal jurnal yang akan dihapus (SEBELUM menghapus apa pun)
            date_rows = await conn.fetch(
                """SELECT DISTINCT CAST(COALESCE(j.journal_date, t.actualdate) AS DATE) AS d
                   FROM transaction.batchuploaditem h
                   JOIN transaction.transaction t ON t.transactionid = h.transactionid
                   LEFT JOIN transaction.journal j ON j.journal_no = t.journalno
                   WHERE h.batchid = $1""",
                batch_id,
            )
            for dr in date_rows:
                if dr['d'] is not None:
                    await assert_posting_date_open(conn, to_posting_date(dr['d']))

            await conn.execute(
                """CREATE TEMP TABLE tmp_zmb_tx_group (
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

            await conn.execute(
                """INSERT INTO tmp_zmb_tx_group
                   (donorid, fundentity, transactionid, transactionno, transactionitemid,
                    channelaccountno, productaccountno, journalno, amount)
                   SELECT ati.donorid,
                          ati.fundentity,
                          t.transactionid,
                          t.transactionno,
                          ti.transactionitemid,
                          t.channelaccountno,
                          ati.accountno,
                          t.journalno,
                          SUM(CASE WHEN ti.mutationtype = 'C' THEN ti.amount ELSE -1 * ti.amount END)
                   FROM transaction.transaction t
                   JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
                   JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
                   JOIN transaction.batchuploaditem h ON h.transactionid = t.transactionid
                   WHERE ati.accounttitype = 'D'
                     AND t.transactioncode = 'SDMULTI'
                     AND h.batchid = $1
                   GROUP BY ati.donorid, ati.fundentity, t.transactionid, t.transactionno,
                            ti.transactionitemid, t.channelaccountno, ati.accountno, t.journalno""",
                batch_id,
            )

            # Lock baris terkait sebelum update saldo
            await conn.execute(
                """SELECT d.totalfundid
                   FROM fund.donortotalfund d
                   WHERE EXISTS (
                       SELECT 1 FROM tmp_zmb_tx_group g
                       WHERE g.donorid = d.donorid
                         AND (g.fundentity = d.fundentity OR d.fundentity = 0)
                   )
                   FOR UPDATE NOWAIT"""
            )
            await conn.execute(
                """SELECT f.accountno
                   FROM transaction.financialaccount f
                   WHERE EXISTS (
                       SELECT 1 FROM tmp_zmb_tx_group g
                       WHERE g.channelaccountno = f.accountno
                          OR g.productaccountno = f.accountno
                   )
                   FOR UPDATE NOWAIT"""
            )

            # Reverse donortotalfund per fundentity + total (fundentity = 0)
            await conn.execute(
                """UPDATE fund.donortotalfund d
                   SET totalamount = COALESCE(d.totalamount, 0) - grp.amount
                   FROM (
                       SELECT donorid, fundentity, SUM(amount) AS amount
                       FROM tmp_zmb_tx_group
                       WHERE donorid IS NOT NULL AND fundentity IS NOT NULL
                       GROUP BY donorid, fundentity
                   ) grp
                   WHERE grp.donorid = d.donorid
                     AND grp.fundentity = d.fundentity"""
            )
            await conn.execute(
                """UPDATE fund.donortotalfund d
                   SET totalamount = COALESCE(d.totalamount, 0) - grp.amount
                   FROM (
                       SELECT donorid, SUM(amount) AS amount
                       FROM tmp_zmb_tx_group
                       WHERE donorid IS NOT NULL
                       GROUP BY donorid
                   ) grp
                   WHERE grp.donorid = d.donorid
                     AND d.fundentity = 0"""
            )

            # Reverse saldo rekening bank & rekening produk
            await conn.execute(
                """UPDATE transaction.financialaccount f
                   SET balance = COALESCE(f.balance, 0) - grp.amount
                   FROM (
                       SELECT channelaccountno, SUM(amount) AS amount
                       FROM tmp_zmb_tx_group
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
                       FROM tmp_zmb_tx_group
                       WHERE productaccountno IS NOT NULL
                       GROUP BY productaccountno
                   ) grp
                   WHERE grp.productaccountno = f.accountno"""
            )

            # Audit trail penghapusan
            tx_rows = await conn.fetch(
                "SELECT DISTINCT transactionid, transactionno FROM tmp_zmb_tx_group"
            )
            now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
            for tx in tx_rows:
                history_id = int(
                    await conn.fetchval("SELECT nextval('transaction.seq_transhistoryofchanges')")
                )
                await conn.execute(
                    """INSERT INTO transaction.transhistoryofchanges
                       (historyid, changetype, transactionno, transactionid, userid, processtime)
                       VALUES ($1, 'D', $2, $3, $4, $5)""",
                    history_id, tx['transactionno'], tx['transactionid'], user_id, now_naive,
                )

            # Delete jurnal -> item transaksi -> transaksi -> batch
            await conn.execute(
                """DELETE FROM transaction.journalitem j
                   WHERE EXISTS (
                       SELECT 1 FROM tmp_zmb_tx_group g WHERE g.journalno = j.fl_journal
                   )"""
            )
            await conn.execute(
                """DELETE FROM transaction.journalblock j
                   WHERE EXISTS (
                       SELECT 1 FROM tmp_zmb_tx_group g WHERE g.journalno = j.journal_no
                   )"""
            )
            await conn.execute(
                """DELETE FROM transaction.journal j
                   WHERE EXISTS (
                       SELECT 1 FROM tmp_zmb_tx_group g WHERE g.journalno = j.journal_no
                   )"""
            )
            await conn.execute(
                """DELETE FROM transaction.accounttransactionitem a
                   WHERE EXISTS (
                       SELECT 1
                       FROM transaction.transactionitem ti
                       JOIN tmp_zmb_tx_group g ON g.transactionid = ti.transactionid
                       WHERE ti.transactionitemid = a.transactionitemid
                   )"""
            )
            await conn.execute(
                """DELETE FROM transaction.transactionitem ti
                   WHERE EXISTS (
                       SELECT 1 FROM tmp_zmb_tx_group g WHERE g.transactionid = ti.transactionid
                   )"""
            )
            await conn.execute(
                """DELETE FROM transaction.transaction t
                   WHERE EXISTS (
                       SELECT 1 FROM tmp_zmb_tx_group g WHERE g.transactionid = t.transactionid
                   )"""
            )

            await conn.execute(
                "DELETE FROM transaction.batchuploaditem WHERE batchid = $1",
                batch_id,
            )
            await conn.execute(
                "DELETE FROM transaction.batchupload WHERE batchid = $1 AND batchuploadtype = 'M'",
                batch_id,
            )

    return batch_id
