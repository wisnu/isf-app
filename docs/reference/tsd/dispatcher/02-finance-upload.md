# Katalog SQL Dispatcher Otorisasi — Finance Upload (`hc_zis_*`, `zis_multi_bank_*`, `zis_non_routine_*`)

| Item | Nilai |
|---|---|
| Dokumen | Katalog SQL dispatcher otorisasi · grup **finance-upload** · portal **Zakat** (DB `mziss_laz`, dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-21 |
| Sumber kode | Branch `dev` (worktree `docs/tsd-disp-upl`, base commit `7c4e0e03`). Setiap klaim diberi `file:baris` |
| Cakupan `entity_type` | `hc_zis_upload`, `hc_zis_delete`, `hc_zis_update_date`, `zis_multi_bank_upload`, `zis_multi_bank_delete`, `zis_non_routine_upload`, `zis_non_routine_delete` |
| Registry | `api-python/app/modules/finance/monitoring/authorization/service.py:121-139` (`_register_defaults`) |
| Format acuan | [`TSD_sample.md`](../../TSD_sample.md) · konvensi notasi di [`finance/README.md` §4](../finance/README.md#cara-membaca) |
| Batas | **Tidak** menjelaskan mesin otorisasi (save-and-submit, claim, finalize, revert, sweeper) — lihat [00-authorization.md](../finance/00-authorization.md) (B3 bypass limit, B5 approve, B6 dispatch, B8 sweeper). **Tidak** mencakup *Upload Penghimpunan* batch (`finance/upload/collection`, [finance/09](../finance/09-upload-collection.md)): itu bukan dispatcher otorisasi, jalurnya `POST /api/transaction/upload/penghimpunan/batches/{id}/approve` → `approve_batch_background()` dengan `batchupload.authstatus` `P/Q/A/F` |

> Dokumen ini **tidak untuk dieksekusi**. SQL disalin dari kode (PostgreSQL, asyncpg, bind `$1, $2…`); komentar `-- $n = …` menjelaskan sumber nilai.
> Pseudo-code hanya notasi alur keputusan. Pengecekan skema dilakukan terhadap `docs/reference/datadictionary/ddl_all_schema.sql` dan migrasi `infra/db/migrations/**` — **tanpa query DB**, jadi item bertanda ⚠ perlu diverifikasi ke skema/data aktual.

---

## Daftar isi

| `entity_type` | Anchor | Fungsi bisnis | Tabel target utama | Dokumen TSD terkait |
|---|---|---|---|---|
| `hc_zis_upload` | [#hc_zis_upload](#hc_zis_upload) | Upload ZIS Rutin (potongan gaji karyawan, HC) — posting `SD002` | `transaction.humancapitalbatch`, `humancapitalbatchitem`, `transaction.transaction` (+item/jurnal), `fund.donor`, `fund.donortotalfund` | [finance/11](../finance/11-upload-hc-zis.md) |
| `hc_zis_delete` | [#hc_zis_delete](#hc_zis_delete) | Hapus batch HC ZIS (reverse posting) | idem (DELETE + pembalikan saldo) | [finance/11](../finance/11-upload-hc-zis.md) (B6) |
| `hc_zis_update_date` | [#hc_zis_update_date](#hc_zis_update_date) | Ubah tanggal transaksi batch HC ZIS | `transaction.transaction`, `transaction.journal`, `humancapitalbatch` | [finance/11](../finance/11-upload-hc-zis.md) (B7) |
| `zis_multi_bank_upload` | [#zis_multi_bank_upload](#zis_multi_bank_upload) | Upload ZIS Multi Bank (multi rekening, multi produk per baris) — posting `SDMULTI` | `transaction.batchupload`/`batchuploaditem`, `transaction.transaction` (+item/jurnal), `fund.donor`, `fund.donortotalfund` | [finance/10](../finance/10-upload-zis-multi-bank.md) |
| `zis_multi_bank_delete` | [#zis_multi_bank_delete](#zis_multi_bank_delete) | Hapus batch Multi Bank (rollback atomik) | idem (DELETE + pembalikan saldo) | [finance/10](../finance/10-upload-zis-multi-bank.md) (B6) |
| `zis_non_routine_upload` | [#zis_non_routine_upload](#zis_non_routine_upload) | Upload ZIS Non Rutin (mutasi bank mentah, 1 rekening + 1 produk default per batch) — posting `SDULBA` | `batchupload` (tipe `B`)/`batchuploaditem`, `transaction.transaction` (+item/jurnal), `transactionbatch`, `fund.donor`, `fund.donortotalfund` | **Belum ada TSD** (dokumen ini yang pertama) |
| `zis_non_routine_delete` | [#zis_non_routine_delete](#zis_non_routine_delete) | Hapus batch Non Rutin (rollback atomik) | idem (DELETE + pembalikan saldo) | **Belum ada TSD** |
| *(helper)* | [#helper-bersama](#helper-bersama) | Cek periode, GL/jurnal, donor, rollback batch | `transaction.accountingday`, `journal*`, `accountinstance`, `fund.custom_idgen` | – |

Label SQL: `HZU.n` (hc_zis_upload), `HZD.n` (hc_zis_delete), `HZT.n` (hc_zis_update_date), `ZMU.n` / `ZMD.n` (multi bank upload/delete), `ZNU.n` / `ZND.n` (non routine upload/delete), `H<n>.x` (helper bersama).

Singkatan path (semua relatif ke `apps_zakat/`):

| Singkatan | Path |
|---|---|
| `hc/commit.py` | `api-python/app/modules/finance/upload/hc_zis/commit.py` |
| `zmb/commit.py` | `api-python/app/modules/finance/upload/zis_multi_bank/commit.py` |
| `znr/commit.py`, `znr/repository.py` | `api-python/app/modules/finance/upload/zis_non_routine/{commit,repository}.py` |
| `auth/service.py` | `api-python/app/modules/finance/monitoring/authorization/service.py` |
| `acct/…` | `api-python/app/shared/accounting/{period_guard,close_lock,account_instance,journal_writer}.py` |
| `donors/service.py` | `api-python/app/modules/fundraising/donors/service.py` |
| `bff/monitoring.py`, `bff/upload.py` | `bff-api/app/modules/finance/{monitoring,upload,upload_zis_non_routine}.py` |

---

## 0. Cara dispatcher dipanggil (ringkasan; detail di [00-authorization.md](../finance/00-authorization.md))

| Aspek | Perilaku | Sumber |
|---|---|---|
| Signature | `await dispatcher(payload=…, user_id=submitted_by, branch_code=submission.branch_code[, authorized_by=…])`; return `int` → `submission.result_entity_id` | `auth/service.py:424-473` (approve), `:709-760` (bypass limit) |
| `pass_authorizer` | **Hanya** `zis_non_routine_upload` & `zis_non_routine_delete` (`pass_authorizer=True`). Approver = `authorizer_id` `APPROVED` terakhir di `otorisasi.approval_log` (`_last_approver`, `auth/service.py:47-59`); jalur auto-AUTHORIZED (≤ limit) → `'SYSTEM_AUTO'` (`AUTO_APPROVER`, `:23`, `:735`). Lima entity lain **tidak** menerima approver | `auth/service.py:133-139`, `:461-462` |
| Hold guard | **Tidak ada** untuk ketujuh entity (tidak ada di `_HOLD_GUARD_PROVIDERS`, `auth/service.py:223-253`). Komentar registry (`:129-133`) menyebut keputusan eksplisit untuk Non Rutin | `auth/service.py:129-133` |
| Limit / `transactioncode` | `ENTITY_TRANSACTION_CODE` hanya: `zis_multi_bank_upload → SDMULTI`, `zis_non_routine_upload → SDULBA` (`auth/service.py:573-582`). Lima lain **tanpa** kode → limit 0 → **selalu PENDING** (approve manual supervisor, dispatch via BackgroundTask). Extractor total: ZMB `_sum_zis_multi_bank_products` (`:605-621`), ZNR `_sum_zis_non_routine_amount` (`:624-645`) | `auth/service.py:573-582,666-677` |
| Bypass limit | Hanya dua entity upload di atas; dispatcher dijalankan **di dalam request submit** (bukan BackgroundTask) — batch ribuan baris memblok request (`_decide_and_finalize`, `auth/service.py:722-742`) | `auth/service.py:709-760` |
| Approver (BFF) | Kelima entity di atas tidak ada di `_ENTITY_APPROVER_MENU` → approve/reject memakai menu `finance.monitoring.authorization` aksi `edit` (default). Tidak ada juga di `_ENTITY_MENU` BFF (⚠ lihat Catatan review) | `bff/monitoring.py:73-92` |
| Gagal | Exception apa pun → `revert_processing(…, 'PENDING', safe_error(exc)[:500])` → `dispatch_error` terisi; tanpa `claim` ulang otomatis (lihat 00·B6/B8) | `auth/service.py:469-471` |

---

<a id="hc_zis_upload"></a>
## hc_zis_upload — Upload ZIS Rutin (potongan gaji HC), kode transaksi `SD002`

| Item | Nilai |
|---|---|
| Dispatcher | `create_from_payload(payload, user_id, branch_code)` — `hc/commit.py:359-499` |
| Menu asal / key | Layar Upload ZIS Rutin → BFF `POST /api/finance/upload/hc-zis/submit` memakai `finance.upload.zis_routine` (aksi `tambah` diturunkan dari method POST). `parse` memakai aksi `view`. Daftar/ubah tanggal/hapus: `finance.upload.zis_routine_list` — `bff/upload.py:131-132,142-181` |
| Menu approver | `finance.monitoring.authorization` · `edit` (entity tidak ada di `_ENTITY_APPROVER_MENU`, `bff/monitoring.py:73-92`) |
| Limit / `transactioncode` | **Tidak ada** di `ENTITY_TRANSACTION_CODE` → selalu PENDING. Kode transaksi data = `SD002` (di-*hardcode* `hc/commit.py:247,259`) |
| `pass_authorizer` | `False` (`inputer` = maker, approver tidak tercatat di data transaksi) |
| Hold guard | Tidak ada. Pengganti di sisi submit: `_is_duplicate_period` menolak `batch_period_desc` yang sudah ada di `humancapitalbatch` atau masih `DRAFT/PENDING/PROCESSING` (`hc_zis/service.py:32-48,63-66`) |
| `result_entity_id` | `humancapitalbatch.batchid` (`hc/commit.py:499`) |
| Batas transaksi DB | **Bukan satu transaksi.** Koneksi `pool.acquire()` tanpa transaksi pembungkus: (1) `resolve_fund_configs` autocommit read-only; (2) cek periode dalam transaksi sendiri (`:377-378`); (3) INSERT header batch dalam transaksi sendiri (`:398-410`); (4) **per item** satu `conn.transaction()` berisi INSERT item + donor + semua transaksi/jurnal/saldo semua dana item tsb (`:429-497`). Heartbeat `_heartbeat` autocommit di luar transaksi item |
| Lock | Tidak ada `FOR UPDATE` pada batch/saldo. Lock implisit: baris `financialaccount` (UPDATE saldo, ditahan sampai commit item), `fund.custom_idgen … FOR UPDATE` (nomor donor), advisory lock *shared* tutup buku (H1.a) per `assert_posting_date_open` |
| Idempotensi / resume | Batch di-*resume* bila `humancapitalbatch.batchperioddesc` sama sudah ada; item yang `datano`-nya sudah ada di `humancapitalbatchitem` dilewati (`:380-396,416-417`) |

**Struktur `payload`** (model `HCZisSubmitRequest`, `hc_zis/schema.py:61-67`; `totals` dihitung ulang server `hc_zis/service.py:70`):

| Field payload | Dibaca dispatcher | Dipakai untuk |
|---|---|---|
| `batch_period_desc` | `:364` | kunci resume + `humancapitalbatch.batchperioddesc` |
| `tanggal_transaksi` (ISO) | `:365,369-371` | `tx_date` → `transactiondate`/`actualdate`/`journal_date`; kosong → `PeriodClosedError` |
| `namafile` | `:366` | `humancapitalbatch.namafile` ⚠ (lihat catatan) |
| `totals.grand_total` | `:368,408` | `humancapitalbatch.grandtotal` |
| `items[]`: `data_no`, `business_area_code`, `business_area_desc`, `employee_number`, `employee_name`, `birth_place`, `work_area_name`, `mobile_phone`, `birth_date`, `gender`, `marital_status`, `position`, `organization_unit`, `zakat_amount`, `infaq_amount`, `anak_asuh_amount`, `anak_yatim_amount`, `wakaf_amount`, `taqurma_amount` | `:413-497` | item batch, donor karyawan, nominal per dana. `wakaf_amount` **disimpan tapi tidak diposting** (`:17`, komentar `Wakaf=3 is SKIPPED`) |

Peta dana (`hc/commit.py:18-29`): `zakat_amount→amountzakat` (fund_entity 1, `BANKZAKAT`), `infaq_amount→amountinfaq` (2, `BANKINFAQ`), `anak_asuh_amount→amountanakasuh` (2, `BANKASUH`), `anak_yatim_amount→amountanakyatim` (2, `BANKYATIM`), `taqurma_amount→amountqurban` (2, `BANKQURBAN`).

### Alur (pseudo-code)

```python
# hc/commit.py:359-499
tx_date = to_posting_date(payload.tanggal_transaksi) or raise PeriodClosedError          # :369-371
async with pool.acquire() as conn:                                                       # TANPA transaksi pembungkus
    fund_configs = resolve_fund_configs(conn, items)                                     # HZU.1–HZU.3 + H5   (:374)
        # tiap dana yang dipakai: BANKxxx kosong / cashaccount tak ada / productid NULL /
        # cabang kas kosong / rekening produk tak ada → kumpul error → raise ValueError   (:94-95)
    async with conn.transaction(): assert_posting_date_open(conn, tx_date)               # H1.a–H1.c          (:377-378)
    batch_id = sql("HZU.4", batchperioddesc)                                             # (:384-388)
    done_datano = set()
    if batch_id is not None:                                                             # RESUME
        done_datano = {int(r.datano) for r in sql("HZU.5", batch_id)}                    # ⚠ int(NULL) → TypeError
    else:
        async with conn.transaction():
            batch_id = sql("HZU.6", ...)                                                 # INSERT header (RETURNING)
    for idx, item in enumerate(items, 1):
        if idx % 100 == 0: sql("HZU.7")                                                  # heartbeat submission
        if int(item.data_no or 0) in done_datano: continue                               # sudah terposting
        total = Σ max(nominal, 0) untuk 5 dana (wakaf tidak dihitung)
        if total <= 0: continue                                                          # baris tanpa dana positif: tidak disimpan
        async with conn.transaction():                                                   # SATU transaksi per item
            batchitemid = sql("HZU.8", ...)                                              # INSERT humancapitalbatchitem
            donor_id = get_or_create_donor(item)                                         # HZU.9–HZU.13
            assert_posting_date_open(conn, tx_date)                                      # H1 lagi (:212)
            for fund in 5 dana:
                if nominal(fund) <= 0: continue
                cfg = fund_configs[fund] or raise ValueError("Konfigurasi dana … belum tersedia")
                seq1 = nextval(seq_transactionnumber); transactionno = f"BPZIS-{year}-{seq1:07d}"   # year = tahun UTC saat dispatch
                seq2 = nextval(seq_transactionnumber); journal_no   = f"J{branch_code}-{year}-{seq2:07d}"
                trx_id = sql("HZU.14", ...)                                              # INSERT transaction
                sql("HZU.15")                                                            # journalblock
                sql("HZU.16")                                                            # transactionitem KREDIT (rek. produk)
                sql("HZU.17"); sql("HZU.18")                                             # accounttransactionitem 'D' + saldo produk +
                upsert_donortotalfund(donor, fund_entity, nominal)                       # HZU.19  (fundentity spesifik saja)
                sql("HZU.20")                                                            # transactionitem DEBET (kas)
                sql("HZU.21"); sql("HZU.22")                                             # accounttransactionitem 'C' + saldo kas +
                lines = build_lines(items kredit+debet, kode jurnal '10')                # H2
                write_journal(...)                                                       # H3, H4
                sql("HZU.23")                                                            # transaction.journalno
                sql("HZU.24")                                                            # humancapitalbatchitem isprocessed='Y', transactionid (dana terakhir)
return batch_id
```

### SQL berurutan

```sql
-- HZU.1 (hc/commit.py:41-46) parameter rekening bank per dana — dibaca sekali per dispatch, autocommit
SELECT kode_parameter, nilai_parameter_string
FROM transaction.parameterglobal
WHERE kode_parameter = ANY(CAST($1 AS varchar[]));
-- $1 = daftar bank_param dana yang punya nominal > 0 pada ≥1 item: BANKZAKAT/BANKINFAQ/BANKASUH/BANKYATIM/BANKQURBAN

-- HZU.2 (hc/commit.py:59-65) rekening kas/bank per dana; dijalankan per dana yang dipakai
SELECT accountno, cashcode, productid
FROM transaction.cashaccount
WHERE bankaccountno = $1 OR accountno = $1
ORDER BY accountno LIMIT 1;
-- $1 = nilai BANKxxx (kosong → error "belum diisi"; tidak ketemu → "tidak terdaftar di cashaccount"; productid NULL → error)

-- (lanjutan resolve_fund_configs, per dana) account_info(kas) = H5.a; gl_for_cash_account = H5.b

-- HZU.3 (hc/commit.py:154-165) rekening produk (kolektif) di cabang rekening kas
SELECT pa.accountno
FROM transaction.productaccount pa
JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
WHERE pa.productid = $1
  AND fa.branchcode = $2
  AND fa.financialaccounttype = 'P'
  AND fa.currencycode = 'IDR'
  AND COALESCE(fa.status, 'A') = 'A'
ORDER BY pa.accountno LIMIT 1;
-- $1 = cashaccount.productid · $2 = cabang rekening kas (account_info). Tidak ada fallback cabang
-- lalu: account_info(rek. produk) = H5.a ; gl_for_collection = H5.c + H5.d (fund_entity 1/2 → PHP_ZAKAT/PHP_INFAQ)

-- (cek periode, H1.a–H1.c — dipanggil di :378 dan di setiap item :212)

-- HZU.4 (hc/commit.py:384-388) cari batch periode ini (mode resume)
SELECT batchid FROM transaction.humancapitalbatch
WHERE batchperioddesc = $1 ORDER BY batchid DESC LIMIT 1;
-- $1 = payload.batch_period_desc

-- HZU.5 (hc/commit.py:393) item yang sudah terposting (hanya jika HZU.4 menemukan batch)
SELECT datano FROM transaction.humancapitalbatchitem WHERE batchid = $1;

-- HZU.6 (hc/commit.py:399-410) header batch baru (hanya bila HZU.4 kosong); transaksi DB sendiri
INSERT INTO transaction.humancapitalbatch
 (batchperioddesc, transactiondate, uploaduserid, uploaddate,
  namafile, branchcode, grandtotal, totalrecord)
VALUES ($1, CAST($2 AS DATE), $3, NOW(), $4, $5, $6, $7)
RETURNING batchid;
-- $1 = batch_period_desc · $2 = tx_date (date) · $3 = user_id (maker) · $4 = namafile · $5 = branch_code submission
-- $6 = totals.grand_total · $7 = len(items). batchid = DEFAULT nextval('transaction.seq_humancapitalbatch') (migrasi 018)

-- HZU.7 (hc/commit.py:351-356) heartbeat tiap item ke-100 (autocommit, di luar transaksi item)
UPDATE otorisasi.submission SET updated_at = NOW()
WHERE entity_type = 'hc_zis_upload' AND status = 'PROCESSING'
  AND payload->>'batch_period_desc' = $1;

-- HZU.8 (hc/commit.py:431-464) item batch — awal transaksi item
INSERT INTO transaction.humancapitalbatchitem
 (batchid, datano, businessareacode, businessareadescription,
  employeenumber, name, birthplace, workareaname, mobilephone,
  birthdate, gender, maritalstatus, position, organizationalunit,
  amountzakat, amountinfaq, amountanakasuh, amountanakyatim,
  amountwakaf, amountqurban, totalamount)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9,
        CASE WHEN $10 = '' THEN NULL ELSE CAST($10 AS DATE) END,
        $11, $12, $13, $14,
        $15, $16, $17, $18, $19, $20, $21)
RETURNING batchitemid;
-- $2 = int(item.data_no) · $15..$20 = nominal (float; wakaf disimpan) · $21 = Σ nominal > 0 (tanpa wakaf)
-- batchitemid = DEFAULT nextval('transaction.seq_humancapitalbatchitem') (migrasi 018)

-- HZU.9 (hc/commit.py:110-115) cari donor karyawan berdasarkan NIP (hanya bila employee_number tidak kosong)
SELECT di.donorid FROM fund.individualdonor di
JOIN fund.donor d ON d.donorid = di.donorid
WHERE di.workidentitynumber = $1
ORDER BY di.donorid LIMIT 1;
-- bila ketemu → pakai donorid itu; selain itu HZU.10–HZU.13

-- HZU.10 (hc/commit.py:122)
SELECT nextval('fund.seq_donor');

-- HZU.11 nomor donor 'P' + 7 digit: donors/service.py:_next_donor_no(conn,'P') (donors/service.py:60-82) = H6.b

-- HZU.12 (hc/commit.py:126-132) donor baru
INSERT INTO fund.donor
 (donorid, donorno, branchcode, status, donorgroup, donorname, donortype,
  input_user, input_date)
VALUES ($1, $2, $3, 'A', 'R', $4, 'I', $5, NOW());
-- $1 = HZU.10 · $2 = HZU.11 · $3 = branch_code[:5] atau NULL · $4 = name[:200] (fallback NIP / 'KARYAWAN')
-- $5 = user_id[:20] (maker). donorgroup 'R', donortype 'I', status 'A' = hardcoded

-- HZU.13 (hc/commit.py:134-149) detail donor individu
INSERT INTO fund.individualdonor
 (donorid, gender, maritalstate, birthdate, birthplace, workidentitynumber,
  workbusinessarea, workposition, workunit, mobilephone, isinternalemployee)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, 'T');
-- $2 = gender[:1] · $3 = marital_status[:1] · $4 = birth_date (datetime, atau NULL) · $6 = NIP[:30]
-- $7 = business_area_desc[:200] · $8 = position[:200] · $9 = organization_unit[:200] · $10 = mobile_phone tanpa spasi[:20]

-- === per dana dengan nominal > 0 (hc/commit.py:214-338) ===
-- HZU.13a (hc/commit.py:234,236) dua kali: nomor transaksi & nomor jurnal
SELECT nextval('transaction.seq_transactionnumber');
-- HZU.13b (hc/commit.py:240)
SELECT nextval('transaction.seq_transaction');

-- HZU.14 (hc/commit.py:241-252) header transaksi
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate,
  description, inputer, transactioncode, channelcode,
  branchcode, authstatus, isposted, batchid,
  donorid, donorname, amount, currencycode, transactionno)
VALUES ($1, $2, $3, $2, $4, $5, 'SD002', 'A', $6,
        'T', 'T', $7, $8, $9, $10, 'IDR', $11);
-- $1 = seq_transaction · $2 = tx_date (payload) · $3 = now UTC naive · $4 = "HC ZIS {nama} {label dana}"
-- $5 = user_id (maker) · $6 = branch_code submission · $7 = batch_id (humancapitalbatch.batchid) · $8 = donor_id
-- $9 = nama karyawan · $10 = nominal dana · $11 = "BPZIS-{tahun UTC}-{seq:07d}". authstatus/isposted langsung 'T'
-- (tidak mengisi channelaccountno, donorno, rate, journalblockid, authuser/authaction)

-- HZU.15 (hc/commit.py:255-261) journal block (id dari nextval('transaction.seq_journalblock'))
INSERT INTO transaction.journalblock
 (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1, 'Transaction', $2, $3, 'CORE', 'SD002');
-- $2 = transactionid · $3 = journal_no "J{branch_code}-{tahun UTC}-{seq:07d}"

-- HZU.16 (hc/commit.py:264-273) item KREDIT = rekening produk kolektif (id: nextval('transaction.seq_transactionitem'))
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, transactionitemtype, description, refaccountno,
  refaccountname, accountcode, parameterjournalid)
VALUES ($1, $2, $3, 'IDR', 'C', $4, 'A', $5, $6, $7, $8, '10');
-- $3 = cabang rekening produk · $6 = rekening produk · $7 = nama rekening · $8 = GL (H5.d, PHP_*) · kode jurnal '10' (hardcoded)

-- HZU.17 (hc/commit.py:275-278)
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accounttitype, accountno, fundentity, donorid, isupdatebalance)
VALUES ($1, 'D', $2, $3, $4, 'T');

-- HZU.18 (hc/commit.py:281-283) saldo rekening produk bertambah
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1;

-- HZU.19 (hc/commit.py:169-189 → _upsert_donor_total_fund) = H6.d, hanya untuk fundentity spesifik (TIDAK fundentity 0)

-- HZU.20 (hc/commit.py:289-297) item DEBET = rekening kas/bank (id: nextval('transaction.seq_transactionitem'))
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, transactionitemtype, description, refaccountno,
  refaccountname, accountcode, parameterjournalid)
VALUES ($1, $2, $3, 'IDR', 'D', $4, 'A', $5, $6, $7, $8, '10');
-- $3 = cabang rekening kas · $8 = GL kas (cashaccount.accountinterface)

-- HZU.21 (hc/commit.py:299-302)
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accounttitype, accountno, isupdatebalance)
VALUES ($1, 'C', $2, 'T');
-- accounttitype 'C' (bandingkan 'A' di Multi Bank, NULL di Non Rutin)

-- HZU.22 (hc/commit.py:305-306) saldo rekening kas bertambah
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1;

-- jurnal: H2 (build_lines, kode '10', 2 PostingItem) → H3 (resolve_lines) → H4.a/H4.b (write_journal, journal_type 'SD002', userid = maker)

-- HZU.23 (hc/commit.py:331-334)
UPDATE transaction.transaction SET journalno = $2 WHERE transactionid = $1;

-- HZU.24 (hc/commit.py:337-342) tandai item terproses — dijalankan per dana, jadi transactionid = transaksi DANA TERAKHIR
UPDATE transaction.humancapitalbatchitem
SET isprocessed = 'Y', transactionid = $2, donorid = $3
WHERE batchitemid = $1;
```

### Matriks tabel

| Tabel | S | I | U | D | Label SQL |
|---|---|---|---|---|---|
| `transaction.parameterglobal` | ✔ | | | | HZU.1 |
| `transaction.cashaccount` | ✔ | | | | HZU.2, H5.b |
| `transaction.productaccount`, `financialaccount` | ✔ | | ✔ (saldo) | | HZU.3, H5.a, H5.c, HZU.18, HZU.22 |
| `transaction.glinterface`, `product` | ✔ | | | | H5.c, H5.d |
| `transaction.accountingday` | ✔ | | | | H1.b, H1.c |
| `transaction.humancapitalbatch` | ✔ | ✔ | | | HZU.4, HZU.6 |
| `transaction.humancapitalbatchitem` | ✔ | ✔ | ✔ | | HZU.5, HZU.8, HZU.24 |
| `fund.individualdonor` / `fund.donor` | ✔ | ✔ | | | HZU.9, HZU.12, HZU.13 |
| `fund.custom_idgen` | ✔ | ✔ | ✔ | | H6.b (via HZU.11) |
| `fund.donortotalfund` | ✔ | ✔ | ✔ | | H6.d (HZU.19) |
| `transaction.transaction` | | ✔ | ✔ (`journalno`) | | HZU.14, HZU.23 |
| `transaction.journalblock` / `journal` / `journalitem` | | ✔ | | | HZU.15, H4.a, H4.b |
| `transaction.transactionitem` / `accounttransactionitem` | | ✔ | | | HZU.16–HZU.17, HZU.20–HZU.21 |
| `transaction.accountinstance`, `account`, `parameterjournal(item)` | ✔ | | | | H3.a, H3.b, H2.a |
| `otorisasi.submission` | | | ✔ (`updated_at`) | | HZU.7 |
| `transaction.transhistoryofchanges` | | | | | **tidak ditulis** |
| sequence | – | `seq_humancapitalbatch`, `seq_humancapitalbatchitem` (default kolom), `seq_donor`, `seq_transactionnumber` (×2/dana), `seq_transaction`, `seq_journalblock`, `seq_transactionitem` (×2/dana), `seq_donortotalfund` | | | |

### Kegagalan

| Kondisi | Exception | Akibat |
|---|---|---|
| `tanggal_transaksi` kosong | `PeriodClosedError` (turunan `ValueError`) `hc/commit.py:370` | tak ada tulisan; submission → PENDING + `dispatch_error` |
| Konfigurasi dana belum lengkap (BANKxxx kosong, kas/rekening produk tak ada, GL kosong) | `ValueError('Konfigurasi Upload ZIS Rutin belum lengkap: …')` `:95`; `PostingConfigError` (turunan `ValueError`) dari H5 | tak ada tulisan |
| Periode tertutup/tak tersedia | `PeriodClosedError` (H1) di `:378` (sebelum header) atau `:212` (per item) | `:378` → tak ada tulisan; `:212` → rollback item itu saja, item + header sebelumnya **tetap ter-commit** |
| `datano` NULL pada baris `humancapitalbatchitem` batch yang ditemukan | `TypeError` dari `int(None)` `:392` ⚠ | dispatch gagal setiap kali (lihat Catatan review) |
| Akun GL/accountinstance/template jurnal tak ada, jurnal tak seimbang | `PostingConfigError` (H2/H3/H4) | rollback item; item/header sebelumnya tetap |
| Error DB lain (mis. kolom tak ada, `batchperioddesc` > 50 karakter) | `asyncpg` exception | idem |

**Risiko posting ganda/parsial:** header + item sebelumnya ter-commit sebelum kegagalan; *approve* ulang memakai resume (HZU.4/HZU.5) sehingga item yang sudah ada tidak diposting ulang — bukti terposting = keberadaan baris `humancapitalbatchitem` (diinsert **dalam transaksi yang sama** dengan transaksi/jurnalnya, `:429-497`). Posting ganda hanya mungkin bila `data_no` payload tidak unik (set `done_datano` tidak diperbarui dalam satu run) atau bila batch berbeda dipakai ulang karena `batchperioddesc` sama (lihat Catatan).

### Rujukan & Catatan review

- TSD terkait: [finance/11 · B5](../finance/11-upload-hc-zis.md#cell-b5) (upload), [B6](../finance/11-upload-hc-zis.md#cell-b6) (hapus), [B7](../finance/11-upload-hc-zis.md#cell-b7) (ubah tanggal). Mesin: [00 · B3](../finance/00-authorization.md#cell-b3), [B5](../finance/00-authorization.md#cell-b5), [B6](../finance/00-authorization.md#cell-b6), [B8](../finance/00-authorization.md#cell-b8).
- **TSD finance/11 sudah usang** (dibuat 2026-12-07; file `commit.py` sekarang 665 baris, TSD merujuk `:290-502`):
  1. TSD B5: "tidak ada transaksi pembungkus / dispatch tidak atomik / posting ganda saat approve ulang" (⚠#3) — **kode sekarang punya resume per `datano`** (`:380-417`) dan transaksi per item; risiko posting ganda sebagian besar tertutup (sisa risiko di atas).
  2. TSD ⚠#6 "tanggal transaksi = waktu dispatch, tanpa cek periode" — **kode sekarang memakai `tanggal_transaksi` payload** (`:369-371`, kolom `transactiondate`/`actualdate` = `$2`) dan memanggil `assert_posting_date_open` (`:212,378`); jurnal ditulis lewat `write_journal` (kolom periode terisi, `journalitem` berformat accountinstance — H4), bukan `INSERT journalitem` manual seperti TSD B5.5–B5.9.
  3. TSD ⚠#5 "`continue` senyap bila parameter/rekening tak ada" — **sekarang `ValueError`** (`:94-95`, `:222`), dan juga divalidasi saat submit (`hc_zis/service.py:75-76`).
  4. TSD ⚠#8 "`is_duplicate` tidak ditegakkan" — **sekarang ditegakkan** saat submit (`hc_zis/service.py:63-66`).
  5. TSD ⚠#1 "kolom `branchcode/grandtotal/totalrecord` tidak ada" — migrasi `infra/db/migrations/transaction/018_hc_zis_schema_compat.sql` menambahkannya (plus `datano`, `totalamount`, `isprocessed`, `organizationalunit`). Snapshot `ddl_all_schema.sql` **belum** memuatnya (⚠ pastikan 018 sudah diapply di prod).
  6. TSD ⚠#4 "`humancapitalbatchitem.transactionid` hanya menyimpan dana terakhir; hapus/ubah tanggal hanya menyentuh satu transaksi" — **sebagian teratasi di dispatcher hapus/ubah tanggal**: kini memakai `batch_transaction_ids` (semua transaksi `SD002` bernomor `BPZIS-%` dengan `transaction.batchid` = batch, `hc/commit.py:502-517`). Kolom `transactionid` item **tetap** hanya dana terakhir (HZU.24).
  7. Masih berlaku: tidak ada `transhistoryofchanges` (⚠#10), `accounttitype='C'` pada sisi kas (⚠#11), entity tidak ada di `_ENTITY_MENU`/`ENTITY_TRANSACTION_CODE` (⚠#12), `birth_date` teks bebas bisa gagal di `CAST` (⚠#13).
- **Temuan baru:**
  1. ⚠ **Resume vs data legacy:** `done_datano = {int(r['datano']) …}` (`:391-396`) → `TypeError` bila batch dengan `batchperioddesc` sama adalah batch legacy (kolom `datano` hasil migrasi 018 bernilai NULL pada baris lama). Gagal tertutup (PENDING), tetapi approve tidak akan pernah berhasil sampai data diperbaiki. Penjaga submit (`_is_duplicate_period`) sebenarnya sudah menolak periode yang ada di `humancapitalbatch`, jadi jalur ini hanya tercapai lewat balapan/legacy.
  2. ⚠ **Resume memakai `batchperioddesc` saja** (tanpa cabang/ID submission) dan header tidak diperbarui saat resume (`grandtotal`, `totalrecord`, `transactiondate` tetap dari dispatch pertama).
  3. ⚠ **Cabang kosong untuk user akses seluruh cabang:** BFF mengirim `branch_code=''` bila `branch_access='all'` (`_branch_for_session`, `bff/upload.py:135-139`; submit `:163-181`). Dispatcher tidak punya fallback/validasi (berbeda dengan Non Rutin) → `humancapitalbatch.branchcode=''`, `transaction.branchcode=''`, nomor jurnal `J-{tahun}-…`, `build_lines(tx_branch_code='')`, `write_journal(branch_code='')`. Dampak tergantung template jurnal `'10'` (⚠ isi `parameterjournalitem` tidak diperiksa).
  4. ⚠ **Kode jurnal selalu `'10'`** (`parameterjournalid`, `:270,294`), sedangkan fund_collection memilih `'15'` bila cabang rekening produk ≠ cabang transaksi ([finance/01:609](../finance/01-fund-collection.md)). Di HC cabang rekening produk = cabang rekening kas (`:73-76`) yang bisa berbeda dari `branch_code` maker → jurnal lintas cabang tanpa kaki RAK (⚠ verifikasi template `'10'` vs `'15'`).
  5. ⚠ **`donortotalfund` fundentity `0` tidak diperbarui** (`:284`) padahal Multi Bank/Non Rutin memperbarui keduanya (paritas legacy `SetTotalFund`); dispatcher hapus HC membalik hanya `fundentity` spesifik (HZD.2), konsisten internal tetapi total (0) tak pernah naik/turun untuk data HC.
  6. ⚠ **Waktu:** `transactiontime`/`datecreate` = UTC naive (`:209-210`), tahun nomor `BPZIS-`/`J…` = tahun UTC; Non Rutin memakai WIB.
  7. ⚠ `humancapitalbatch.batchperioddesc` `varchar(50)` (DDL) — payload lebih panjang → error DB saat dispatch (tidak ada pemotongan/validasi panjang).
  8. ⚠ `heartbeat` (HZU.7) memfilter `payload->>'batch_period_desc'` tanpa ID submission: dua submission `PROCESSING` dengan periode sama (mestinya mustahil karena guard duplikat) akan saling menyentuh `updated_at`.

---

<a id="hc_zis_delete"></a>
## hc_zis_delete — Hapus batch HC ZIS

| Item | Nilai |
|---|---|
| Dispatcher | `delete_from_payload(payload, user_id, branch_code)` — `hc/commit.py:541-606` |
| Menu asal / key | Daftar Upload ZIS Rutin → `DELETE /api/finance/upload/hc-zis/batches/{id}`; `require_menu(finance.upload.zis_routine_list)` aksi `hapus` (method DELETE) — `bff/upload.py:245-262`; submit: `hc_zis/service.py:87-123` |
| Menu approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | Tidak ada → selalu PENDING |
| `pass_authorizer` | `False`. Tidak ada pencatatan approver di data (tidak ada `transhistoryofchanges`) |
| Hold guard | Tidak ada. `submit_delete` **tidak** memeriksa pengajuan hapus yang masih tertunda (berbeda dengan ZMB/ZNR) ⚠ |
| `result_entity_id` | **`None`** — fungsi tidak `return` apa pun (`:541-606`) |
| Batas transaksi DB | `is_new_app_batch` + `batch_transaction_ids` dijalankan **di luar** transaksi (autocommit, `:549-551`); semua tulisan dan cek periode dalam **satu** `conn.transaction()` (`:553-606`) |
| Lock | **Tidak ada** `FOR UPDATE`/NOWAIT/advisory selain lock shared tutup buku (H1.a). Baris `financialaccount`/`donortotalfund` terkunci implisit oleh UPDATE |

**Struktur `payload`:** hanya `batch_id` yang dibaca (`:544`); `batch_period_desc`, `transaction_date` hanya informasi (`hc_zis/service.py:116-120`).

### Alur (pseudo-code)

```python
batch_id = int(payload.batch_id or 0) or raise ValueError('batch_id missing in payload')     # :544-546
async with pool.acquire() as conn:
    if not sql("HZD.1", batch_id): raise ValueError(LEGACY_BATCH_MSG)                        # :549-550 (batch bukan buatan aplikasi baru)
    trx_ids = sql("HZD.2", batch_id)                                                         # :551
    async with conn.transaction():
        if trx_ids:
            for d in sql("HZD.3", trx_ids): assert_posting_date_open(conn, d)                # H1; :556-565 (periode tiap tanggal jurnal)
        for trx_id in trx_ids:
            sql("HZD.4", trx_id)                                                             # balik saldo (dana + kas)
            sql("HZD.5", trx_id)                                                             # balik donortotalfund
            journal_no = sql("HZD.6", trx_id)
            if journal_no:
                sql("HZD.7a"); sql("HZD.7b"); sql("HZD.7c")                                  # hapus journalitem → block → journal
            sql("HZD.8a"); sql("HZD.8b"); sql("HZD.8c")                                      # hapus ati → ti → transaction
        sql("HZD.9a"); sql("HZD.9b"); sql("HZD.9c")                                          # passedreport, item, header batch
```

### SQL berurutan

```sql
-- HZD.1 (hc/commit.py:527-531) batch dibuat dispatcher hc_zis_upload yang sudah AUTHORIZED
SELECT 1 FROM otorisasi.submission
WHERE entity_type = 'hc_zis_upload' AND status = 'AUTHORIZED' AND result_entity_id = $1
LIMIT 1;

-- HZD.2 (hc/commit.py:511-516) semua transaksi SD002 batch (bukan hanya humancapitalbatchitem.transactionid)
SELECT transactionid FROM transaction.transaction
WHERE batchid = $1 AND transactioncode = 'SD002' AND transactionno LIKE 'BPZIS-%'
ORDER BY transactionid;

-- HZD.3 (hc/commit.py:556-562) tanggal jurnal yang akan dihapus → dicek periodenya (H1) sebelum menulis apa pun
SELECT DISTINCT CAST(COALESCE(j.journal_date, t.actualdate) AS DATE) AS d
FROM transaction.transaction t
LEFT JOIN transaction.journal j ON j.journal_no = t.journalno
WHERE t.transactionid = ANY(CAST($1 AS INT[]));

-- === per transaksi ===
-- HZD.4 (hc/commit.py:569-578) balik saldo semua rekening bertanda isupdatebalance='T' (produk & kas)
UPDATE transaction.financialaccount fa
SET balance = COALESCE(fa.balance, 0) - CAST(ti.amount AS numeric)
FROM transaction.transactionitem ti
JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
WHERE ti.transactionid = $1
  AND ati.accountno = fa.accountno
  AND ati.isupdatebalance = 'T';

-- HZD.5 (hc/commit.py:580-590) balik total donasi per donor+fundentity (hanya sisi 'D' = rekening produk)
UPDATE fund.donortotalfund dtf
SET totalamount = COALESCE(dtf.totalamount, 0) - CAST(ti.amount AS numeric)
FROM transaction.transactionitem ti
JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
WHERE ti.transactionid = $1
  AND ati.accounttitype = 'D'
  AND dtf.donorid = ati.donorid
  AND dtf.fundentity = ati.fundentity;

-- HZD.6 (hc/commit.py:592-594)
SELECT journalno FROM transaction.transaction WHERE transactionid = $1;

-- HZD.7a (hc/commit.py:596) jika journal_no tidak kosong
DELETE FROM transaction.journalitem WHERE fl_journal = $1;
-- HZD.7b (hc/commit.py:597)
DELETE FROM transaction.journalblock WHERE journal_no = $1;
-- HZD.7c (hc/commit.py:598)
DELETE FROM transaction.journal WHERE journal_no = $1;

-- HZD.8a (hc/commit.py:600)
DELETE FROM transaction.accounttransactionitem WHERE transactionitemid IN
  (SELECT transactionitemid FROM transaction.transactionitem WHERE transactionid = $1);
-- HZD.8b (hc/commit.py:601)
DELETE FROM transaction.transactionitem WHERE transactionid = $1;
-- HZD.8c (hc/commit.py:602)
DELETE FROM transaction.transaction WHERE transactionid = $1;

-- === setelah semua transaksi ===
-- HZD.9a (hc/commit.py:604)
DELETE FROM transaction.humancapitalpassedreport WHERE batchid = $1;
-- HZD.9b (hc/commit.py:605)
DELETE FROM transaction.humancapitalbatchitem WHERE batchid = $1;
-- HZD.9c (hc/commit.py:606)
DELETE FROM transaction.humancapitalbatch WHERE batchid = $1;
```

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `otorisasi.submission` | ✔ | | | | HZD.1 |
| `transaction.transaction` | ✔ | | | ✔ | HZD.2, HZD.3, HZD.6, HZD.8c |
| `transaction.journal` | ✔ | | | ✔ | HZD.3, HZD.7c |
| `transaction.journalitem` / `journalblock` | | | | ✔ | HZD.7a, HZD.7b |
| `transaction.transactionitem` / `accounttransactionitem` | ✔ | | | ✔ | HZD.4, HZD.5, HZD.8a, HZD.8b |
| `transaction.financialaccount` | | | ✔ | | HZD.4 |
| `fund.donortotalfund` | | | ✔ | | HZD.5 |
| `transaction.humancapitalpassedreport` / `humancapitalbatchitem` / `humancapitalbatch` | | | | ✔ | HZD.9a–c |
| `transaction.accountingday` | ✔ | | | | H1.b, H1.c |
| `fund.donor`, `individualdonor`, `custom_idgen` | | | | | **tidak disentuh** (donor hasil upload tetap ada) |
| `transaction.transhistoryofchanges` | | | | | **tidak ditulis** |

### Kegagalan

| Kondisi | Exception | Akibat |
|---|---|---|
| `batch_id` kosong | `ValueError('batch_id missing in payload')` `:546` | tak ada tulisan |
| Batch legacy / bukan hasil `hc_zis_upload` terotorisasi | `ValueError(LEGACY_BATCH_MSG)` `:550` | tak ada tulisan |
| Periode salah satu tanggal jurnal tertutup | `PeriodClosedError` `:565` | tak ada tulisan (cek dilakukan sebelum DELETE; transaksi rollback) |
| Error DB | `asyncpg` exception | rollback total (satu transaksi) |

**Risiko:** (1) tanpa lock batch & tanpa guard pengajuan hapus tertunda, dua submission hapus untuk batch yang sama dapat disetujui; yang kedua mendapati `is_new_app_batch` masih `True` (submission upload tetap `AUTHORIZED`) tetapi `trx_ids` kosong → menghapus 0 baris dan **sukses tanpa error**; bila berjalan bersamaan, kedua transaksi membaca `trx_ids` yang sama dan pembalikan saldo (HZD.4/HZD.5) berpotensi terjadi dua kali ⚠ (perlu uji konkurensi). (2) Dispatcher mengembalikan `None` → `result_entity_id` kosong (bukan `batch_id`).

### Rujukan & Catatan review

- TSD: [finance/11 · B6](../finance/11-upload-hc-zis.md#cell-b6). **Usang:** TSD B6 menyatakan dispatcher mengikuti `humancapitalbatchitem.transactionid` (hanya dana terakhir), tanpa cek periode, tanpa pemeriksaan batch legacy. Kode sekarang: `batch_transaction_ids` (semua dana), `assert_posting_date_open` atas tanggal jurnal, dan penolakan batch legacy (`LEGACY_BATCH_MSG`, `:535-538`).
- Masih berlaku: tidak ada filter cabang di dispatcher (cabang dijaga `submit_delete` via `add_branch_filter`, `hc_zis/service.py:97-105`), donor hasil upload tidak dihapus & `custom_idgen` tidak dikembalikan, tidak ada `transhistoryofchanges` (berbeda dengan ZMB/ZNR).
- ⚠ HZD.2 mengandalkan `transaction.batchid` + `transactioncode='SD002'` + `transactionno LIKE 'BPZIS-%'` karena ID batch HC bertabrakan dengan `batchupload` (docstring `:503-509`); transaksi yang `batchid`-nya ditimpa/dikoreksi di luar dispatcher tidak ikut terhapus.
- ⚠ HZD.3 membaca `COALESCE(j.journal_date, t.actualdate)`: bila `journalno` kosong (jurnal gagal terbentuk) tanggal diambil dari `actualdate`.

---

<a id="hc_zis_update_date"></a>
## hc_zis_update_date — Ubah tanggal transaksi batch HC ZIS

| Item | Nilai |
|---|---|
| Dispatcher | `update_date_from_payload(payload, user_id, branch_code)` — `hc/commit.py:609-665` |
| Menu asal / key | Daftar Upload ZIS Rutin → `PUT /api/finance/upload/hc-zis/batches/{id}/date`; `finance.upload.zis_routine_list` aksi `edit` (PUT) — `bff/upload.py:224-242`; submit `hc_zis/service.py:126-164` |
| Menu approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | Tidak ada → selalu PENDING |
| `pass_authorizer` | `False` |
| Hold guard | Tidak ada (dan tidak ada cek pengajuan tertunda lain untuk batch yang sama) |
| `result_entity_id` | **`None`** (tidak ada `return`) |
| Batas transaksi DB | Cek legacy + `batch_transaction_ids` di luar transaksi; semua cek periode dan UPDATE dalam satu `conn.transaction()` (`:624-665`) |
| Lock | Tidak ada selain lock shared tutup buku (H1.a); UPDATE mengunci baris `transaction`/`journal`/`humancapitalbatch` secara implisit |

**Struktur `payload`:** `batch_id`, `tanggal_baru` (ISO) dibaca (`:612-615`); `tanggal_lama`, `batch_period_desc` hanya informasi (`hc_zis/service.py:156-160`).

### Alur (pseudo-code)

```python
batch_id, tanggal_baru = int(payload.batch_id or 0), payload.tanggal_baru
if not batch_id or not tanggal_baru: raise ValueError('batch_id or tanggal_baru missing in payload')   # :614-615
new_date = to_posting_date(tanggal_baru)                                                              # :617 (format salah → ValueError)
async with pool.acquire() as conn:
    if not sql("HZD.1", batch_id): raise ValueError(LEGACY_BATCH_MSG)                                 # :620-621 (SQL sama HZD.1)
    trx_ids = sql("HZD.2", batch_id)                                                                  # :622
    async with conn.transaction():
        new_period = assert_posting_date_open(conn, new_date)                                         # H1 — periode TANGGAL BARU
        if trx_ids:
            for d in sql("HZD.3", trx_ids): assert_posting_date_open(conn, d)                         # periode semua tanggal LAMA
        for trx_id in trx_ids:
            sql("HZT.1", trx_id, new_date)                                                            # transaction.actualdate/transactiondate
            journal_no = sql("HZD.6", trx_id)
            if journal_no: sql("HZT.2", journal_no, new_date, new_period)                             # journal
        sql("HZT.3", batch_id, new_date)                                                              # header batch
```

### SQL berurutan

```sql
-- HZD.1, HZD.2, HZD.3, HZD.6 : identik dengan hc_zis_delete (hc/commit.py:527-531, 511-516, 629-635, 645-647)
-- (HZD.3 di sini: hc/commit.py:630-635 — `ids` = trx_ids)

-- HZT.1 (hc/commit.py:641-644)
UPDATE transaction.transaction SET actualdate = $2, transactiondate = $2 WHERE transactionid = $1;
-- $2 = new_date (date)

-- HZT.2 (hc/commit.py:650-660)
UPDATE transaction.journal
SET journal_date = $2,
    journal_date_posting = $2,
    transaction_date = $2,
    periode_code = $3,
    fl_accountingperiode = $4,
    fl_accountingyear = $5
WHERE journal_no = $1;
-- $3..$5 = periode_code, fl_accountingperiode, fl_accountingyear milik new_date (hasil H1.b)

-- HZT.3 (hc/commit.py:663-664)
UPDATE transaction.humancapitalbatch SET transactiondate = $2 WHERE batchid = $1;
```

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `otorisasi.submission` | ✔ | | | | HZD.1 |
| `transaction.transaction` | ✔ | | ✔ | | HZD.2, HZD.3, HZD.6, HZT.1 |
| `transaction.journal` | ✔ | | ✔ | | HZD.3, HZT.2 |
| `transaction.humancapitalbatch` | | | ✔ | | HZT.3 |
| `transaction.accountingday` | ✔ | | | | H1.b, H1.c |
| `transaction.journalitem` | | | | | **tidak diubah** (`dateposting`/`datecreate` tetap tanggal lama) ⚠ |
| `transaction.transhistoryofchanges` | | | | | **tidak ditulis** |

### Kegagalan

| Kondisi | Exception | Akibat |
|---|---|---|
| `batch_id`/`tanggal_baru` kosong | `ValueError` `:615` | tak ada tulisan |
| `tanggal_baru` bukan ISO | `ValueError` dari `date.fromisoformat` (`to_posting_date`) | tak ada tulisan |
| Batch legacy | `ValueError(LEGACY_BATCH_MSG)` | tak ada tulisan |
| Periode tanggal baru/lama tertutup | `PeriodClosedError` | rollback (belum ada UPDATE) |

### Rujukan & Catatan review

- TSD: [finance/11 · B7](../finance/11-upload-hc-zis.md#cell-b7). **Usang:** TSD menyatakan "tidak ada pemeriksaan periode tertutup", "`journal.transaction_date` tidak diubah", periode jurnal diisi dari bulan/tahun string. Kode sekarang: cek periode tanggal baru **dan** semua tanggal lama (`:626-638`), `transaction_date` ikut diubah, `periode_code/fl_accountingperiode/fl_accountingyear` diambil dari `accountingday` (bukan `split('-')`).
- ⚠ `journalitem.dateposting`, `journalitem.datecreate`, `transaction.transactiontime` tidak diubah → sumber laporan yang membaca kolom itu (bukan `journal_date`) tetap memakai tanggal lama.
- ⚠ Tanpa cek `tanggal_baru` = tanggal lama maupun duplikasi pengajuan; tanpa `transhistoryofchanges`.
- ⚠ Hanya transaksi yang ditemukan `batch_transaction_ids` (pola `BPZIS-%`) yang berubah; `humancapitalbatch.transactiondate` tetap berubah walau `trx_ids` kosong.

---

<a id="zis_multi_bank_upload"></a>
## zis_multi_bank_upload — Upload ZIS Multi Bank, kode transaksi `SDMULTI`

| Item | Nilai |
|---|---|
| Dispatcher | `create_from_payload(payload, user_id, branch_code)` — `zmb/commit.py:181-487` |
| Menu asal / key | Upload ZIS Multi Bank → BFF `POST /api/finance/upload/zis-multi-bank/submit`, `finance.upload.zis_multi_bank` (aksi `tambah` dari POST; parse = `view`) — `bff/upload.py:271-325` |
| Menu approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | `ENTITY_TRANSACTION_CODE['zis_multi_bank_upload'] = 'SDMULTI'` (`auth/service.py:577`); total = Σ field produk per baris (`:605-621`, bukan `amount` klien). User dengan limit ≥ total → **auto-AUTHORIZED di dalam request submit** |
| `pass_authorizer` | `False` → `batchupload.authorizeduser` = `user_id` (maker) ⚠ |
| Hold guard | Tidak ada |
| `result_entity_id` | `batchupload.batchid` (`zmb/commit.py:487`) |
| Batas transaksi DB | **Satu** `conn.transaction()` untuk seluruh batch (`:200-201`) — cek periode, header, donor, semua baris, jurnal, histori. Kegagalan di baris mana pun me-rollback semuanya |
| Lock | Tidak ada `FOR UPDATE` pada saldo/donor di jalur upload; `fund.custom_idgen … FOR UPDATE` saat membuat nomor donor; advisory lock shared tutup buku (H1.a) |

**Struktur `payload`:** `filename`, `description`, `rows[]` (`:184-186`). Per baris (`ParsedRow`, `zis_multi_bank/schema.py:101-…`): `row_no`, `bank_account_no`, `transaction_date`, `description`, `reference_no`, `amount`, `donor_id`, `donor_name_from_desc`, `is_donor_registered` (`'T'`/`'F'`), dan 14 field produk `zakat_profesi, zakat_maal, zakat_fitrah, zakat_perusahaan, infaq, infaq_terikat, dpu, anak_yatim, anak_asuh, titipan_wakaf, titipan_qurban, qurban, non_halal, fidyah` (`PRODUCT_COLUMN_MAP`, `schema.py:26-41`). ID produk **hardcoded** (`PRODUCT_ID_MAP`, `schema.py:8-23`: 518, 5, 141, 575, 95, 572, 145, 143, 142, 12, 574, 144, 516, 569). `fund_entity` dari `product.fundcategory` via `FUND_ENTITY_MAP` (Z→1, T/I→2, W→3, A→4, N→5; `schema.py:91-98`).

### Alur (pseudo-code)

```python
eff_branch = branch_code or '001'                                              # :183  ⚠ fallback '001'
rows = payload.rows or raise ValueError('Payload … tidak memiliki baris transaksi')   # :186-188
for r in rows: if validate_row_amounts(r): raise ValueError(msg)               # :190-193 (amount ≈ Σ produk, ≥0, finite)
async with pool.acquire() as conn, conn.transaction():                          # SATU transaksi
    for r in rows:
        periods[tgl] = assert_posting_date_open(conn, _required_trx_date(r))   # H1; tanggal kosong → PeriodClosedError (:173-178,204-208)
    default_donor = sql("ZMU.1")+sql("ZMU.2")                                  # H6.a
    batch_id = nextval(seq_batchupload); sql("ZMU.3")                          # INSERT batchupload tipe 'M', authstatus 'A'
    new_donor_dates = {upper(nama): min(tgl)} untuk r.is_donor_registered=='F' dan nama tak kosong
    for nama, jdate in new_donor_dates: created[nama] = H6.c(...)              # cari donor individu by nama → INSERT baru
    for r in rows:
        bank = sql("ZMU.4", r.bank_account_no) atau raise ValueError('Nomor Rekening Bank … tidak terdaftar')   # cache
        cash_gl = H5.b ; cash_info = H5.a
        donor = created[nama] jika (tidak terdaftar & nama ∈ created) else sql("ZMU.5", r.donor_id) (fallback donor default)
        active_products = [p for p in 14 produk if r[p] > 0]
        for p in active_products: pa = sql("ZMU.6", prod_id, eff_branch → fallback '001') atau raise ValueError(...)
        if not active_products: raise ValueError('Baris ke-N tidak memiliki nominal produk > 0')
        sql("ZMU.7")                                                           # INSERT batchuploaditem
        transactionno = f"SDMULTI-{year}-{eff_branch}-{cashcode or 'KM'}-{seq:07d}"   # year = tahun UTC
        journal_no    = f"J{eff_branch}-{year}-{seq:07d}"
        sql("ZMU.8")                                                           # INSERT transaction (+ channelaccountno = rek. bank)
        sql("ZMU.9")                                                           # journalblock
        for p in active_products:                                              # sisi KREDIT per produk
            gl = H5.d ; info = H5.a
            sql("ZMU.10"); sql("ZMU.11"); sql("ZMU.12")                        # ti 'C', ati 'D', saldo produk
            H6.d(donor, fund_entity) ; H6.d(donor, 0)                          # donortotalfund spesifik + total
        sql("ZMU.13"); sql("ZMU.14"); sql("ZMU.15")                            # sisi DEBET bank: ti 'D' (total baris), ati 'A', saldo bank
        lines = build_lines(items kredit.. + debet, '10'); write_journal(...)  # H2, H3, H4 (journal_type 'SDMULTI', userid = maker)
        sql("ZMU.16")                                                          # link batchuploaditem → transaksi
        sql("ZMU.17")                                                          # transhistoryofchanges 'I'
return batch_id
```

### SQL berurutan

```sql
-- (periode: H1.a–H1.c per tanggal unik, zmb/commit.py:205-208)

-- ZMU.1/ZMU.2 = H6.a donor default (zmb/commit.py:16-29)

-- ZMU.3 (zmb/commit.py:213-222) header batch (id: nextval('transaction.seq_batchupload'))
INSERT INTO transaction.batchupload
 (batchid, filename, description, branchcode, uploaduser, authorizeduser,
  uploaddate, totalrecord, totalamount, batchuploadtype, authstatus)
VALUES ($1, $2, $3, $4, $5, $5, $6, $7, $8, 'M', 'A');
-- $2 = payload.filename · $3 = description.upper() · $4 = eff_branch · $5 = user_id (maker) — dipakai untuk uploaduser DAN authorizeduser
-- $6 = now UTC naive · $7 = len(rows) · $8 = Σ r.amount (nilai klien)

-- donor baru (zmb/commit.py:236-239): H6.c — SELECT donor individu by nama → nextval fund.seq_donor → H6.b → INSERT fund.donor → INSERT fund.individualdonor

-- ZMU.4 (zmb/commit.py:131-137) rekening bank per baris (cache per bank_account_no)
SELECT accountno, bankaccountno, cashcode
FROM transaction.cashaccount
WHERE bankaccountno = $1 OR accountno = $1
LIMIT 1;
-- $1 = r.bank_account_no. Lalu H5.b (gl_for_cash_account) dan H5.a (account_info) — dipanggil ULANG tiap baris (:263-264, tanpa cache)

-- ZMU.5 (zmb/commit.py:277-280) donor terdaftar (jika donor_id tidak ada di cache; tidak ketemu → donor default)
SELECT donorid, donorno, donorname FROM fund.donor WHERE donorid = $1;

-- ZMU.6 (zmb/commit.py:111-124) rekening produk + kategori dana, dicoba untuk eff_branch lalu '001'
SELECT pa.accountno,
       COALESCE(p.fundcategory, 'I') AS fundcategory
FROM transaction.productaccount pa
JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
JOIN transaction.product p ON p.productid = pa.productid
WHERE pa.productid = $1
  AND fa.branchcode = $2
  AND fa.financialaccounttype = 'P'
  AND COALESCE(fa.status, 'A') = 'A'
ORDER BY pa.accountno
LIMIT 1;
-- $1 = PRODUCT_ID_MAP[produk] · $2 = eff_branch, lalu '001' bila kosong (kecuali eff_branch sudah '001')

-- ZMU.7 (zmb/commit.py:322-350) item batch (id: nextval('transaction.seq_batchuploaditem'))
INSERT INTO transaction.batchuploaditem
 (batchitemid, batchid, transactiondate, amount, description, referenceno,
  bankaccountno, accountno, validationstatus, donorid, donornamefromdesc,
  iscreatenewdonor, authstatus,
  amountzakatprofesi, amountzakatmaal, amountzakatfitrah,
  amountzakatperusahaan, amountinfaq, amountinfaqterikat,
  amountdpu, amountanakyatim, amountanakasuh,
  amounttitipanwakaf, amounttitipanqurban,
  amountqurban, amountnonhalal, amountfidyah)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,'T',$9,$10,$11,'A',
        $12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22,$23,$24,$25);
-- $4 = Σ produk > 0 (total_item_amount) · $5 = description baris (backtick dibuang; fallback description header) · $6 = reference_no
-- $7 = bank_account_no (payload) · $8 = cashaccount.accountno · $9 = donor_id · $10 = nama donor dari keterangan · $11 = 'T'/'F' donor baru
-- $12..$25 = 14 nominal produk (produk 0 ikut tersimpan 0)

-- ZMU.7a (zmb/commit.py:353,355) dua kali nomor transaksi & nomor jurnal
SELECT nextval('transaction.seq_transactionnumber');

-- ZMU.8 (zmb/commit.py:359-374) header transaksi (id: nextval('transaction.seq_transaction'))
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate,
  referenceno, description, inputer, transactioncode, channelcode,
  channelaccountno, branchcode, authstatus, isposted, batchid,
  donorid, donorname, amount, currencycode, transactionno, journalno)
VALUES ($1, $2, $3, $2, $4, $5, $6, 'SDMULTI', 'A',
        $7, $8, 'T', 'T', $9, $10, $11, $12, 'IDR', $13, $14);
-- $2 = tanggal transaksi baris · $3 = now UTC naive · $4 = reference_no · $6 = user_id (maker) · $7 = cashaccount.accountno (dipakai rollback hapus!)
-- $8 = eff_branch · $9 = batch_id · $11 = nama donor · $12 = Σ produk · $13 = "SDMULTI-{tahun UTC}-{eff_branch}-{cashcode|'KM'}-{seq:07d}"
-- $14 = "J{eff_branch}-{tahun UTC}-{seq:07d}". authstatus/isposted langsung 'T'

-- ZMU.9 (zmb/commit.py:381-385) (id: nextval('transaction.seq_journalblock'))
INSERT INTO transaction.journalblock
 (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1, 'Transaction', $2, $3, 'CORE', 'SDMULTI');

-- === per produk aktif (sisi KREDIT) — H5.d dan H5.a dipanggil untuk rekening produk (zmb/commit.py:389-390) ===
-- ZMU.10 (zmb/commit.py:396-403) (id: nextval('transaction.seq_transactionitem'))
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, transactionitemtype, description,
  refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1, $2, $3, 'IDR', 'C', $4, 'A', $5, $6, $7, $8, '10');

-- ZMU.11 (zmb/commit.py:405-409)
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accounttitype, accountno, fundentity,
  donorid, isupdatebalance)
VALUES ($1, 'D', $2, $3, $4, 'T');

-- ZMU.12 (zmb/commit.py:412-415)
UPDATE transaction.financialaccount
SET balance = COALESCE(balance, 0) + $2
WHERE accountno = $1;

-- donortotalfund: H6.d(donor, fund_entity) lalu H6.d(donor, 0) (zmb/commit.py:418-419)

-- === sisi DEBET bank (1 item per baris, nominal = total baris) ===
-- ZMU.13 (zmb/commit.py:433-440) (id: nextval('transaction.seq_transactionitem'))
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, transactionitemtype, description,
  refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1, $2, $3, 'IDR', 'D', $4, 'A', $5, $6, $7, $8, '10');

-- ZMU.14 (zmb/commit.py:442-445)
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accounttitype, accountno, isupdatebalance)
VALUES ($1, 'A', $2, 'T');

-- ZMU.15 (zmb/commit.py:448-451)
UPDATE transaction.financialaccount
SET balance = COALESCE(balance, 0) + $2
WHERE accountno = $1;

-- jurnal: build_lines (H2, kode '10', N item kredit + 1 item debet) → write_journal (H3, H4.a, H4.b), journal_type 'SDMULTI', userid = maker (:460-466)

-- ZMU.16 (zmb/commit.py:470-473)
UPDATE transaction.batchuploaditem SET transactionid = $2, transactionno = $3 WHERE batchitemid = $1;

-- ZMU.17 (zmb/commit.py:477-485) histori (id: nextval('transaction.seq_transhistoryofchanges'))
INSERT INTO transaction.transhistoryofchanges
 (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1, $2, $3, $4, $5, 'I');
-- $4 = user_id (maker), bukan approver
```

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `transaction.accountingday` | ✔ | | | | H1.b, H1.c |
| `transaction.parameterglobal` | ✔ | | | | H6.a (ZMU.1) |
| `fund.donor` / `individualdonor` | ✔ | ✔ | | | ZMU.2, ZMU.5, H6.c |
| `fund.custom_idgen` | ✔ | ✔ | ✔ | | H6.b |
| `fund.donortotalfund` | ✔ | ✔ | ✔ | | H6.d |
| `transaction.batchupload` | | ✔ | | | ZMU.3 |
| `transaction.batchuploaditem` | | ✔ | ✔ | | ZMU.7, ZMU.16 |
| `transaction.cashaccount` | ✔ | | | | ZMU.4, H5.b |
| `transaction.productaccount` / `product` / `financialaccount` | ✔ | | ✔ (saldo) | | ZMU.6, H5.a, H5.c, H5.d, ZMU.12, ZMU.15 |
| `transaction.transaction` | | ✔ | | | ZMU.8 |
| `transaction.journalblock` / `journal` / `journalitem` | | ✔ | | | ZMU.9, H4.a, H4.b |
| `transaction.transactionitem` / `accounttransactionitem` | | ✔ | | | ZMU.10–ZMU.11, ZMU.13–ZMU.14 |
| `transaction.accountinstance`, `account`, `parameterjournal(item)`, `glinterface` | ✔ | | | | H2, H3, H5 |
| `transaction.transhistoryofchanges` | | ✔ | | | ZMU.17 |

### Kegagalan

| Kondisi | Exception | Akibat |
|---|---|---|
| `rows` kosong; nominal tak valid | `ValueError` `:188,193` | tak ada tulisan |
| Tanggal baris kosong | `PeriodClosedError` `:177` | rollback seluruh batch |
| Periode tertutup/tak tersedia | `PeriodClosedError` (H1) | rollback seluruh batch |
| Rekening bank tak terdaftar / rekening produk cabang tak ada / baris tanpa nominal produk | `ValueError` `:256,304,314` | rollback seluruh batch |
| GL/accountinstance/jurnal tak seimbang | `PostingConfigError` (H2–H4) | rollback seluruh batch |
| `COLLECTION_INTERFACE` tak punya `fund_entity` 4 (kategori `A`) | `PostingConfigError('Jenis dana 4 tidak valid…')` (H5.c) ⚠ | rollback |

**Risiko posting ganda/parsial:** tidak ada commit parsial (satu transaksi). Posting ganda hanya bila approve diulang setelah **commit sukses tetapi finalisasi submission gagal** — ditangani core (claim `dispatch_started_at`, 00·B6/B8) dan tidak ada kunci idempotensi di dispatcher (tidak ada cek duplikat `reference_no`/baris terhadap data yang ada; duplikasi hanya dijaga saat parse/submit di sisi klien — [finance/10 ⚠1](../finance/10-upload-zis-multi-bank.md#catatan-review)). Transaksi tunggal panjang (ribuan baris) menahan lock `financialaccount` sampai commit akhir; jalur bypass limit menjalankannya di dalam request HTTP.

### Rujukan & Catatan review

- TSD: [finance/10 · B5](../finance/10-upload-zis-multi-bank.md#cell-b5). Substansi TSD 10 (satu transaksi, `eff_branch or '001'`, `authorizeduser=uploaduser`, tanpa `FOR UPDATE` donortotalfund) **masih sesuai kode**, tetapi nomor baris di TSD (`commit.py:168-187`) bergeser ke `:181-201`. ⚠ Saya tidak memverifikasi per-cell apakah TSD 10 sudah menggambarkan: cek periode `assert_posting_date_open` (`:204-208`), penulisan jurnal lewat `write_journal` (H4, kolom periode + accountinstance terisi), dan `_required_trx_date` (tanggal kosong ditolak, `:173-178`) — periksa B5.5–B5.9 TSD terhadap H1–H4.
- ⚠ **Tidak ada validasi server atas donor & duplikat:** `donor_id`, `is_donor_registered`, `donor_name_from_desc` dipercaya dari payload (`:227-231,271-275`); tidak ada re-cek duplikat vs DB dalam dispatcher (berbeda dengan Non Rutin ZNU.A6).
- ⚠ `batchupload.authorizeduser = uploaduser = maker` (`:219-220`) dan `transhistoryofchanges.userid = maker`; jejak approver hanya di `otorisasi.approval_log`. Non Rutin sudah memakai approver (pass_authorizer).
- ⚠ **Fallback cabang `'001'`** (`:183`, `:110`): `branch_access='all'` → `branch_code=''` → batch/transaksi bercabang `001`, rekening produk dicari di `001` bila cabang tak punya (posting ke rekening produk cabang lain tanpa peringatan).
- ⚠ **Kode jurnal `'10'` hardcoded** padahal cabang rekening produk (`coll_branch`) bisa ≠ `eff_branch` (fallback `'001'`); fund_collection memakai `'15'` untuk kasus itu (lihat catatan HC #4).
- ⚠ `donortotalfund` upsert tanpa `FOR UPDATE` dan tanpa unique `(donorid, fundentity)` → dua dispatch paralel untuk donor sama dapat menghasilkan baris ganda ([finance/10 ⚠9](../finance/10-upload-zis-multi-bank.md#catatan-review)).
- ⚠ `account_info`/`gl_for_cash_account` dipanggil ulang tiap baris (`:263-264`) walau bank di-cache — banyak query berulang pada batch besar (efisiensi, bukan korektness).
- ⚠ `fund.individualdonor.donorgroup` ditulis `'N'` (H6.c) dan `fund.donor.donorgroup` tidak diisi; HC mengisi `fund.donor.donorgroup='R'` — inkonsistensi antar jalur. Kolom `individualdonor.donorgroup` hanya ada lewat migrasi `infra/db/migrations/fund/V001__add_individualdonor_work_fields.sql:5` (tidak ada di snapshot DDL) ⚠ verifikasi di prod.

---

<a id="zis_multi_bank_delete"></a>
## zis_multi_bank_delete — Hapus batch Multi Bank

| Item | Nilai |
|---|---|
| Dispatcher | `delete_from_payload(payload, user_id, branch_code)` — `zmb/commit.py:490-698` |
| Menu asal / key | Daftar Multi Bank → `DELETE /api/finance/upload/zis-multi-bank/batches/{id}`; `finance.upload.zis_multi_bank_list` aksi `hapus` (DELETE) — `bff/upload.py:369-383`; submit `zis_multi_bank/service.py:167-192` |
| Menu approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | Tidak ada → selalu PENDING |
| `pass_authorizer` | `False` → `transhistoryofchanges.userid` = maker hapus |
| Hold guard | Tidak ada; pengganti di submit: `has_pending_delete_submission` (`zis_multi_bank/service.py:174-175`) |
| `result_entity_id` | `batch_id` (`:698`) |
| Batas transaksi DB | **Satu** `conn.transaction()` (`:498-696`) |
| Lock | `SELECT … FOR UPDATE NOWAIT` pada `fund.donortotalfund` dan `transaction.financialaccount` yang terkait (H8.c, H8.d). **Tidak** mengunci baris `batchupload` ⚠. Kegagalan lock → `asyncpg.LockNotAvailableError` mentah (tidak ditangkap, berbeda dengan Non Rutin) |

**Struktur `payload`:** hanya `batch_id` dibaca (`:493`); `filename`, `description`, `total_rows`, `total_amount` informasi (`zis_multi_bank/service.py:179-185`).

### Alur & SQL

```python
batch_id = int(payload.batch_id or 0) or raise ValueError('batch_id tidak ditemukan pada payload')   # :493-495
async with pool.acquire() as conn, conn.transaction():
    batch = sql("ZMD.1") or raise ValueError(f'Batch {batch_id} tidak ditemukan')                    # tipe 'M' (tidak cek authstatus)
    for d in sql("ZMD.2"): assert_posting_date_open(conn, d)                                         # H1
    rollback_batch(<TMP>='tmp_zmb_tx_group', <TXCODE>='SDMULTI', actor=user_id)                      # H8.a … H8.o
    sql("ZMD.15"); sql("ZMD.16")                                                                     # hapus item & header batch
return batch_id
```

```sql
-- ZMD.1 (zmb/commit.py:499-504)
SELECT batchid
FROM transaction.batchupload
WHERE batchid = $1 AND batchuploadtype = 'M';

-- ZMD.2 (zmb/commit.py:509-516) tanggal jurnal yang akan dihapus
SELECT DISTINCT CAST(COALESCE(j.journal_date, t.actualdate) AS DATE) AS d
FROM transaction.batchuploaditem h
JOIN transaction.transaction t ON t.transactionid = h.transactionid
LEFT JOIN transaction.journal j ON j.journal_no = t.journalno
WHERE h.batchid = $1;

-- (ZMD.3 … ZMD.14 = H8.a … H8.o) rollback batch lewat tabel sementara — SQL lengkap di H8 (bagian Helper bersama),
--   dengan <TMP> = tmp_zmb_tx_group, <TXCODE> = 'SDMULTI'
--   baris sumber: zmb/commit.py:521-533 (CREATE TEMP), 535-558 (isi), 561-580 (lock), 583-630 (balik donortotalfund & saldo),
--   633-646 (history), 649-687 (DELETE jurnal & transaksi)

-- ZMD.15 (zmb/commit.py:689-692)
DELETE FROM transaction.batchuploaditem WHERE batchid = $1;
-- ZMD.16 (zmb/commit.py:693-696)
DELETE FROM transaction.batchupload WHERE batchid = $1 AND batchuploadtype = 'M';
```

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `transaction.batchupload` | ✔ | | | ✔ | ZMD.1, ZMD.16 |
| `transaction.batchuploaditem` | ✔ | | | ✔ | ZMD.2, H8.b, ZMD.15 |
| `transaction.transaction` / `transactionitem` / `accounttransactionitem` | ✔ | | | ✔ | H8.b, H8.m–H8.o |
| `transaction.journal` / `journalblock` / `journalitem` | ✔ | | | ✔ | ZMD.2, H8.j–H8.l |
| `fund.donortotalfund` | ✔ (lock) | | ✔ | | H8.c, H8.e, H8.f |
| `transaction.financialaccount` | ✔ (lock) | | ✔ | | H8.d, H8.g |
| `transaction.transhistoryofchanges` | | ✔ | | | H8.i |
| `transaction.accountingday` | ✔ | | | | H1 |
| `fund.donor` / `individualdonor` / `custom_idgen` | | | | | tidak disentuh |

### Kegagalan

| Kondisi | Exception | Akibat |
|---|---|---|
| `batch_id` kosong / batch tipe `M` tak ada | `ValueError` | tak ada tulisan |
| Periode salah satu tanggal tertutup | `PeriodClosedError` | tak ada tulisan |
| Lock NOWAIT gagal | `asyncpg.LockNotAvailableError` | rollback; pesan lewat `safe_error` |
| Error DB lain | exception | rollback total |

**Risiko:** tidak ada cek `authstatus='A'`, integritas (`totalrecord` vs jumlah item), maupun lock batch. Dua approve bersamaan: yang kedua kemungkinan gagal di `FOR UPDATE NOWAIT` (ZMD baris lock H8.c/H8.d) atau, setelah yang pertama commit, di ZMD.1 ("Batch … tidak ditemukan") — gagal aman. Batch `M` yang **berasal dari jalur lain** (Upload Penghimpunan, [finance/09](../finance/09-upload-collection.md)) ikut bisa dihapus karena filter hanya `batchuploadtype='M'`, namun H8 hanya membalik transaksi bertanda `SDMULTI`; baris batch/item tetap dihapus (ZMD.15–16) ⚠.

### Rujukan & Catatan review

- TSD: [finance/10 · B6](../finance/10-upload-zis-multi-bank.md#cell-b6) — struktur (tabel sementara, NOWAIT, urutan DELETE, histori 'D') **sesuai** kode saat ini; nomor baris TSD bergeser (`commit.py:476-671` → `:490-698`).
- ⚠ Donor yang dibuat otomatis tidak dihapus; `custom_idgen` tidak dikembalikan.
- ⚠ Basis pembalikan hanya transaksi yang punya `batchuploaditem.transactionid` dan item `accounttitype='D'` (`H8.b`): transaksi dengan jurnal yang gagal terbentuk atau item tanpa `'D'` tidak ikut dibalik.

---

<a id="zis_non_routine_upload"></a>
## zis_non_routine_upload — Upload ZIS Non Rutin (mutasi bank mentah), kode transaksi `SDULBA`

> Entity ini **belum punya TSD** — dokumentasikan paling rinci. Padanan legacy: TRANS042 (upload) / TRANS045 (hapus). Kerangka posting meniru Multi Bank dengan perbedaan: satu rekening bank + satu produk default per batch (di-resolve ulang dari DB), kolom mengikuti data legacy `SDULBA`, re-cek duplikat & periode di dalam transaksi, approver tercatat.

| Item | Nilai |
|---|---|
| Dispatcher | `create_from_payload(payload, user_id, branch_code, authorized_by=None)` — `znr/commit.py:170-438` |
| Menu asal / key | Upload ZIS Non Rutin → BFF `POST /api/finance/upload/zis-non-routine/submit`, `finance.upload.zis_non_routine` aksi `tambah` (parse `view`) — `bff/upload_zis_non_routine.py:29-30,99-134` (`submit` `:120`). BFF menimpa identitas/cabang dari sesi (`_STRIP_BODY_KEYS`, `:41-46`) dan `branch_code` = `primary_branch` (403 bila kosong, `_posting_branch` `:48-54`, `_actor_params` `:57-62`); `scope_branch` dari `branch_scope(request)` |
| Menu approver | `finance.monitoring.authorization` · `edit` (tidak ada di `_ENTITY_APPROVER_MENU`) |
| Limit / `transactioncode` | `ENTITY_TRANSACTION_CODE['zis_non_routine_upload'] = 'SDULBA'` (`auth/service.py:579`). Total = Σ `rows[*].amount` dihitung ulang, fail-closed bila ada baris ≤ 0/NaN/inf/bool (`_sum_zis_non_routine_amount`, `:624-645`). ≤ limit → auto-AUTHORIZED (approver `SYSTEM_AUTO`) di dalam request submit |
| `pass_authorizer` | **`True`** (`auth/service.py:135-137`). `authorized_by` wajib terisi (`_required_authorizer`, `znr/commit.py:64-68`) → disimpan di `batchupload.authorizeduser` dan `transhistoryofchanges.userid` |
| Hold guard | **Tidak ada** (keputusan eksplisit, `auth/service.py:129-133`). Pengganti: advisory lock per rekening + re-cek duplikat/periode di dispatcher |
| `result_entity_id` | `batchupload.batchid` (`znr/commit.py:438`) |
| Batas transaksi DB | **Satu** `conn.transaction()` untuk seluruh batch (`:196-197`) — dari advisory lock sampai histori baris terakhir |
| Lock | `pg_advisory_xact_lock(hashtext('isf:zis_non_routine:{account_no}'))` (ZNU.1); lock shared tutup buku (H1.a); `fund.custom_idgen … FOR UPDATE` (H6.b); baris `financialaccount` terkunci implisit oleh UPDATE saldo. Tidak ada `FOR UPDATE` pada `donortotalfund` di jalur upload |
| Batas | `parse.MAX_DATA_ROWS = 5000` baris (`znr/parse.py:29`, dicek `znr/commit.py:76-77`) |

**Struktur `payload`** (dibangun `zis_non_routine/service.py:244-258`; yang **dibaca** dispatcher dicetak tebal):

| Field | Dibaca | Catatan |
|---|---|---|
| `account_no` | **ya** (`:180-182`) | rekening kas/bank (`cashaccount.accountno`); dicek ulang ke DB |
| `description` | **ya** (`:183-185`) | `.upper()[:200]`; kosong → `ValueError('Keterangan batch kosong')` |
| `filename` | **ya** (`:186`) | `[:400]`, default `'upload'` |
| `scope_branch` | **ya** (`:187-189`) | ≠ cabang posting → `ValueError`; juga mengunci cabang rekening (`:206-207`) |
| `rows[]`: `row_no`, `transaction_date` (ISO), `description`, `amount` | **ya** (`_normalize_rows`, `:71-100`) | nominal finite > 0 maks 2 desimal; tanggal ISO 10 karakter; maks 5000 baris |
| `bank_account_no`, `bank_code`, `bank_name`, `product_id`, `product_name`, `total_rows`, `total_amount`, `rows[].donor_id`, `rows[].donor_name_from_desc`, `rows[].is_donor_registered` | tidak | tidak dipercaya; produk, bank, donor di-resolve ulang |

### Alur (pseudo-code)

```python
eff_branch = (branch_code or '').strip() or raise ValueError('Cabang posting … kosong')       # :174-177 (tanpa fallback '001')
actor      = require_actor(user_id, 'user_id')                                                # :178
authorizer = _required_authorizer(authorized_by)                                              # :179 (SYSTEM_AUTO bila auto-authorize)
account_no, description_hdr, filename, scope_branch = …                                       # :180-189
rows = _normalize_rows(payload.rows)                                                          # :190  (validasi tanpa DB)
now = _now_wib(); process_date = now.date()                                                   # :192-193 (WIB)
batch_inputer = actor if authorizer == 'SYSTEM_AUTO' else authorizer                          # :194

async with pool.acquire() as conn, conn.transaction():                                        # SATU transaksi
    sql("ZNU.1", account_no)                                                                  # advisory lock per rekening
    bank = sql("ZNU.2", account_no) or raise ValueError('Rekening bank … tidak ditemukan / tidak aktif')
    if scope_branch and bank.branch_code != scope_branch: raise ValueError('… di luar cabang pengguna')   # m8
    parse.get_bank_format(bank.bank_code, bank.bank_name)                                     # bank harus didukung (kode, bukan SQL)
    product = get_default_product(bank, eff_branch)                                           # ZNU.3, ZNU.4  (tanpa fallback cabang)
    fund_entity = FUND_ENTITY_MAP[product.fundcategory or 'I']                                # default 2
    for tgl unik: periods[tgl] = assert_posting_date_open(conn, tgl)                          # H1 untuk SEMUA tanggal dulu
    for r in rows: r.description = clean_description(r.description, product.productname); r.donor_name = extract_donor_name(r.description)
    existing = sql("ZNU.5", account_no, bank_account_no, tgl_min, tgl_maks+1)                 # A6 duplikat
    for r in rows: if dup_key(r) in existing: raise ValueError('Transaksi nomor N tidak valid: Data sudah pernah di upload')
    default_donor = H6.a ; donor_map = sql("ZNU.6", {nama})                                   # donor individu by nama
    for nama baru (tidak di donor_map): created[nama] = H6.c(join_date = tgl terawal)
    cash_code = sql("ZNU.7") or 'LAZ' ; cash_gl = H5.b ; cash_info = H5.a
    coll_gl = H5.c+H5.d(coll_acct, fund_entity) ; coll_info = H5.a
    batch_id = nextval(seq_batchupload); sql("ZNU.8")                                         # INSERT batchupload tipe 'B', authstatus 'A', authorizeduser = approver
    for r in rows:
        donor = created[nama] (iscreatenewdonor 'T') | donor_map[nama] | default_donor (+ZNU.9 bila belum di cache)
        sql("ZNU.10")                                                                         # batchuploaditem (iscreatenewdonor, productid, authstatus 'A')
        tx_batch_id = _transaction_batch(trx_date, batch_inputer, eff_branch)                 # ZNU.11–ZNU.13  (cache per tanggal mutasi)
        transactionno = _next_transaction_no(f"KM-{tahun}-{eff_branch}-{cash_code}-")         # ZNU.14 + nextval  (lewati nomor yg sudah ada, maks 1000 percobaan)
        journal_no    = _next_journal_no(f"SDULBA.{tahun}.{bulan:02d}.")                      # nextval + ZNU.15 (EXISTS)
        sql("ZNU.16") … sql("ZNU.31")                                                         # transaksi, block, item kredit/debit, saldo, donortotalfund, jurnal, link, histori
return batch_id
```

### SQL berurutan

```sql
-- ZNU.1 (znr/commit.py:199-201) serialkan dispatch per rekening
SELECT pg_advisory_xact_lock(hashtext($1));
-- $1 = 'isf:zis_non_routine:{account_no}'

-- ZNU.2 (znr/repository.py:25-51 via znr/commit.py:202) rekening bank aktif (tipe 'A', bankcode terisi)
SELECT c.accountno,
       COALESCE(c.bankaccountno, '') AS bank_account_no,
       COALESCE(fa.accountname, '') AS account_name,
       COALESCE(c.bankcode, '') AS bank_code,
       COALESCE(NULLIF(TRIM(bk.bankname), ''), c.bankname, '') AS bank_name,
       c.productid,
       COALESCE(fa.branchcode, '') AS branch_code
FROM transaction.cashaccount c
JOIN transaction.financialaccount fa ON fa.accountno = c.accountno
LEFT JOIN transaction.bank bk ON bk.bankcode = c.bankcode
WHERE c.cashaccounttype = 'A'
  AND COALESCE(c.bankcode, '') <> ''
  AND COALESCE(fa.status, 'A') = 'A'
  AND c.accountno = $1;
-- $1 = payload.account_no (scope_branch=None dari dispatcher → tanpa filter cabang SQL; cek cabang dilakukan di kode :206-207)

-- ZNU.3 (znr/repository.py:62-69 via znr/commit.py:209) produk default rekening
SELECT p.productid,
       COALESCE(p.productname, '') AS productname,
       COALESCE(NULLIF(TRIM(p.fundcategory), ''), 'I') AS fundcategory,
       COALESCE(p.percentageofamilfunds, 0) AS percentageofamilfunds
FROM transaction.product p
WHERE p.productid = $1;
-- $1 = cashaccount.productid (NULL / produk tak ada → DefaultProductError 'Bank yang dipilih belum memiliki produk default')

-- ZNU.4 (znr/repository.py:74-85) rekening produk di CABANG POSTING (tanpa fallback '001')
SELECT pa.accountno
FROM transaction.productaccount pa
JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
WHERE pa.productid = $1
  AND fa.branchcode = $2
  AND fa.financialaccounttype = 'P'
  AND COALESCE(fa.status, 'A') = 'A'
ORDER BY pa.accountno
LIMIT 1;
-- $2 = eff_branch. Tidak ketemu → DefaultProductError('Rekening produk untuk cabang … belum tersedia')

-- (periode: H1.a–H1.c per tanggal unik, znr/commit.py:217-219)

-- ZNU.5 (znr/repository.py:99-113 via znr/commit.py:227-229) kunci duplikat tersimpan
SELECT CAST(CAST(i.transactiondate AS DATE) AS VARCHAR) AS tdate,
       COALESCE(i.description, '') AS description,
       COALESCE(i.amount, 0) AS amount
FROM transaction.batchuploaditem i
JOIN transaction.batchupload b ON b.batchid = i.batchid
WHERE i.transactiondate >= CAST($3 AS DATE)
  AND i.transactiondate < CAST($4 AS DATE)
  AND (
        (b.batchuploadtype = 'B' AND b.accountno = $1)
     OR (b.batchuploadtype = 'M'
         AND (i.accountno = $1 OR ($2 <> '' AND i.bankaccountno = $2)))
  );
-- $1 = account_no · $2 = bank_account_no · $3 = tgl terkecil · $4 = tgl terbesar + 1 hari

-- ZNU.5a donor default: H6.a (_get_default_donor, zmb/commit.py:16-29) — znr/commit.py:237

-- ZNU.6 (znr/repository.py:124-133 via znr/commit.py:238) donor individu aktif berdasarkan nama
SELECT d.donorid,
       UPPER(TRIM(REPLACE(d.donorname, '"', ''))) AS norm_name
FROM fund.donor d
JOIN fund.individualdonor di ON di.donorid = d.donorid
WHERE COALESCE(d.status, 'A') <> 'N'
  AND d.donorname IS NOT NULL
  AND UPPER(TRIM(REPLACE(d.donorname, '"', ''))) = ANY(CAST($1 AS TEXT[]))
ORDER BY d.donorid;
-- $1 = himpunan nama donor hasil extract_donor_name (tanpa string kosong)

-- donor baru: H6.c untuk tiap nama yang tidak ada di ZNU.6 (znr/commit.py:248-251; JoinDate = tanggal mutasi terawal)

-- ZNU.7 (znr/commit.py:254-256) kode kas
SELECT cashcode FROM transaction.cashaccount WHERE accountno = $1;
-- kosong → 'LAZ' (DEFAULT_CASH_CODE)

-- GL & info rekening: H5.b (kas), H5.a (kas), H5.c+H5.d (produk), H5.a (produk)   (znr/commit.py:257-262)

-- ZNU.8 (znr/commit.py:265-274) header batch (id: nextval('transaction.seq_batchupload'))
INSERT INTO transaction.batchupload (batchid, filename, description, branchcode,
    accountno, uploaduser, authorizeduser, uploaddate, totalrecord, totalamount,
    batchuploadtype, authstatus)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, 'B', 'A');
-- $4 = eff_branch · $5 = account_no · $6 = actor (maker) · $7 = authorizer (approver / 'SYSTEM_AUTO') · $8 = now (WIB naive)
-- $9 = len(rows) · $10 = Σ amount (Decimal, dari baris yang divalidasi ulang)

-- === per baris ===
-- ZNU.9 (znr/commit.py:292-295) hanya bila donor_id belum ada di donor_cache
SELECT donorid, donorno, donorname FROM fund.donor WHERE donorid = $1;
-- tidak ketemu → donor default

-- ZNU.10 (znr/commit.py:302-310) item batch (id: nextval('transaction.seq_batchuploaditem'))
INSERT INTO transaction.batchuploaditem (batchitemid, batchid, transactiondate,
    amount, description, validationstatus, donorid, donornamefromdesc,
    iscreatenewdonor, productid, authstatus)
VALUES ($1, $2, $3, $4, $5, 'T', $6, $7, $8, $9, 'A');
-- $5 = description bersih (≤200) · $6 = donor_id · $7 = nama dari keterangan ('' bila tak ada) · $8 = 'T'/'F' · $9 = productid

-- ZNU.11 (znr/commit.py:150-155) transactionbatch per tanggal mutasi + user + cabang (cache per tanggal)
SELECT batchid FROM transaction.transactionbatch
WHERE CAST(batchdate AS DATE) = $1 AND UPPER(inputer) = $2 AND branchcode = $3
ORDER BY batchid DESC LIMIT 1;
-- $1 = tanggal mutasi · $2 = batch_inputer.upper() (maker bila auto-authorize, selain itu approver) · $3 = eff_branch

-- ZNU.12 (znr/commit.py:159) bila ZNU.11 kosong
SELECT nextval('transaction.seq_transactionbatch');
-- ZNU.13 (znr/commit.py:160-165)
INSERT INTO transaction.transactionbatch
 (batchid, batchdate, description, inputer, branchcode, isclosed, isposted)
VALUES ($1, $2, $3, $4, $5, 'F', 'F');
-- $3 = "{INPUTER}_{dd/mm/YYYY}"[:100]

-- ZNU.14 (znr/commit.py:117-120) SEKALI per prefix per batch (cache `taken_numbers`), lalu nextval per nomor
SELECT transactionno FROM transaction.transaction WHERE transactionno LIKE $1;
-- $1 = 'KM-{tahun mutasi}-{eff_branch}-{cash_code}-%'
-- ZNU.14a (znr/commit.py:124) berulang sampai nomor belum terpakai (maks 1000)
SELECT nextval('transaction.seq_transactionnumber');

-- ZNU.15 (znr/commit.py:136-140) nomor jurnal 'SDULBA.{tahun}.{bulan:02d}.{seq:07d}' — nextval (ZNU.14a) lalu
SELECT EXISTS (SELECT 1 FROM transaction.journal WHERE journal_no = $1);

-- ZNU.16 (znr/commit.py:321) id transaksi
SELECT nextval('transaction.seq_transaction');

-- ZNU.17 (znr/commit.py:322-334) header transaksi
INSERT INTO transaction.transaction (transactionid, transactiondate,
    transactiontime, actualdate, referenceno, description, inputer,
    transactioncode, channelcode, channelaccountno, branchcode, authstatus,
    isposted, batchid, donorid, donorno, donorname, amount, currencycode, rate,
    transactionno, journalno, authuser, authaction, authdate, authoperationmode,
    updatedate)
VALUES ($1, $2, $3, $4, '', $5, $6, 'SDULBA', NULL, $7, $8, 'T', 'T', $9, $10,
        $11, $12, $13, 'IDR', 1, $14, $15, $16, 'A', $3, 'I', $3);
-- $2 = process_date (WIB, tanggal proses) · $3 = now (WIB naive; juga authdate & updatedate) · $4 = tanggal MUTASI (actualdate)
-- $5 = description[:100] · $6 = actor (maker) · $7 = account_no (channelaccountno) · $8 = eff_branch
-- $9 = id transactionbatch (ZNU.11–13; BUKAN batchupload) · $10 = donorid · $11 = donorno · $12 = donorname[:150] · $13 = amount
-- $14 = transactionno · $15 = journal_no · $16 = 'AUTO APPROVAL' (AUTH_USER, parity data legacy; approver sebenarnya hanya di batchupload.authorizeduser)

-- ZNU.18 (znr/commit.py:336) 
SELECT nextval('transaction.seq_journalblock');
-- ZNU.19 (znr/commit.py:337-342)
INSERT INTO transaction.journalblock
 (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1, 'Transaction', $2, $3, 'CORE', 'SDULBA');
-- ZNU.20 (znr/commit.py:343-346)
UPDATE transaction.transaction SET journalblockid = $2 WHERE transactionid = $1;

-- ZNU.21 (znr/commit.py:349) id item (nextval('transaction.seq_transactionitem')); ZNU.22 item KREDIT rekening produk (znr/commit.py:350-358)
INSERT INTO transaction.transactionitem (transactionitemid, transactionid,
    branchcode, currencycode, mutationtype, amount, rate, ekuivalenamount,
    transactionitemtype, description, refaccountno, refaccountname, accountcode,
    parameterjournalid)
VALUES ($1, $2, $3, 'IDR', 'C', $4, 1, CAST($4 AS numeric), 'A', $5, $6, $7, $8, '10');

-- ZNU.23 (znr/commit.py:359-364)
INSERT INTO transaction.accounttransactionitem (transactionitemid,
    accounttitype, accountno, fundentity, donorid, percentageofamil, isupdatebalance)
VALUES ($1, 'D', $2, $3, $4, $5, 'T');
-- $5 = product.percentageofamilfunds (disimpan; tidak dipakai di PostingItem)

-- ZNU.24 (znr/commit.py:365-369) saldo produk
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1;

-- ZNU.25 donortotalfund: H6.d(donor, fund_entity) lalu H6.d(donor, 0)  (znr/commit.py:371-372; fungsi dari zmb/commit.py:141-164)

-- ZNU.26 (znr/commit.py:375) id item bank; item DEBET rekening bank (znr/commit.py:376-384)
INSERT INTO transaction.transactionitem (transactionitemid, transactionid,
    branchcode, currencycode, mutationtype, amount, rate, ekuivalenamount,
    transactionitemtype, description, refaccountno, refaccountname, accountcode,
    parameterjournalid)
VALUES ($1, $2, $3, 'IDR', 'D', $4, 1, CAST($4 AS numeric), 'A', $5, $6, $7, $8, '10');

-- ZNU.27 (znr/commit.py:385-390) accounttitype NULL (parity data legacy)
INSERT INTO transaction.accounttransactionitem (transactionitemid,
    accounttitype, accountno, isupdatebalance)
VALUES ($1, NULL, $2, 'T');

-- ZNU.28 (znr/commit.py:391-395) saldo bank
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1;

-- jurnal: build_lines (H2, kode '10', 2 PostingItem: kredit produk 'DonorTransactionItem', debet kas 'AccountTransactionItem')
--   → write_journal (H3, H4.a, H4.b): journal_type 'SDULBA', tx_date = tanggal MUTASI, period = periods[tgl], userid = actor, now = WIB (znr/commit.py:397-418)

-- ZNU.29 (znr/commit.py:420-423) M2: waktu proses (parity legacy), journal_date tetap tanggal mutasi
UPDATE transaction.journal SET transaction_date = $2 WHERE journal_no = $1;
-- $2 = now (WIB naive)

-- ZNU.30 (znr/commit.py:425-429) tautkan item batch ke transaksi
UPDATE transaction.batchuploaditem SET transactionid = $2, transactionno = $3 WHERE batchitemid = $1;

-- ZNU.31 (znr/commit.py:430-436) histori (id: nextval('transaction.seq_transhistoryofchanges'))
INSERT INTO transaction.transhistoryofchanges
 (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1, $2, $3, $4, $5, 'I');
-- $4 = authorizer (approver / 'SYSTEM_AUTO') — berbeda dari Multi Bank (maker)
```

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `transaction.cashaccount`, `bank` | ✔ | | | | ZNU.2, ZNU.7, H5.b |
| `transaction.product` / `productaccount` / `glinterface` | ✔ | | | | ZNU.3, ZNU.4, H5.c, H5.d |
| `transaction.financialaccount` | ✔ | | ✔ (saldo) | | ZNU.2, ZNU.4, H5.a, ZNU.24, ZNU.28 |
| `transaction.accountingday` | ✔ | | | | H1.b, H1.c |
| `transaction.batchupload` | ✔ | ✔ | | | ZNU.5, ZNU.8 |
| `transaction.batchuploaditem` | ✔ | ✔ | ✔ | | ZNU.5, ZNU.10, ZNU.30 |
| `fund.donor` / `individualdonor` | ✔ | ✔ | | | ZNU.6, ZNU.9, H6.a, H6.c |
| `fund.custom_idgen` | ✔ | ✔ | ✔ | | H6.b |
| `fund.donortotalfund` | ✔ | ✔ | ✔ | | H6.d (ZNU.25) |
| `transaction.transactionbatch` | ✔ | ✔ | | | ZNU.11, ZNU.13 |
| `transaction.transaction` | ✔ | ✔ | ✔ (`journalblockid`) | | ZNU.14, ZNU.17, ZNU.20 |
| `transaction.journalblock` / `journal` / `journalitem` | ✔ | ✔ | ✔ (`journal.transaction_date`) | | ZNU.15, ZNU.19, H4.a, H4.b, ZNU.29 |
| `transaction.transactionitem` / `accounttransactionitem` | | ✔ | | | ZNU.22–ZNU.23, ZNU.26–ZNU.27 |
| `transaction.accountinstance`, `account`, `parameterjournal(item)` | ✔ | | | | H2, H3 |
| `transaction.transhistoryofchanges` | | ✔ | | | ZNU.31 |
| sequence | – | `seq_batchupload`, `seq_batchuploaditem`, `seq_transactionbatch`, `seq_transactionnumber` (≥2/baris), `seq_transaction`, `seq_journalblock`, `seq_transactionitem` (×2/baris), `seq_transhistoryofchanges`, `fund.seq_donor`, `fund.seq_donortotalfund` | | | |

### Matriks skenario → data terbentuk

| Skenario | Hasil |
|---|---|
| Auto-authorize (≤ limit `SDULBA`) | `authorized_by='SYSTEM_AUTO'` → `batchupload.authorizeduser`/`transhistoryofchanges.userid` = `SYSTEM_AUTO`; `transactionbatch.inputer` = maker |
| Approve supervisor | `authorizeduser`, histori `'I'`, `transactionbatch.inputer` = approver |
| Donor tak ada di DB | donor individu baru `P…` (H6.c), `iscreatenewdonor='T'` pada item pertama dan seterusnya untuk nama itu |
| Nama donor kosong/tak terbaca | donor default (`DEF_DONOR`), `iscreatenewdonor='F'` |
| File yang sama di-submit dua kali | submission kedua gagal di ZNU.5 → PENDING + `dispatch_error` "Data sudah pernah di upload" |
| Satu tanggal mutasi pada periode tertutup | seluruh batch gagal sebelum ada INSERT (H1 dijalankan dulu untuk semua tanggal) |

### Kegagalan

| Kondisi | Exception | Akibat |
|---|---|---|
| Cabang posting kosong / identitas kosong / approver kosong | `ValueError` / `MissingIdentityError` (`ValueError`) `:177,178,67` | tak ada tulisan |
| `account_no`, `description`, baris tak valid, > 5000 baris | `ValueError` `:182,185,74-99` | tak ada tulisan |
| `scope_branch` ≠ cabang posting; rekening di luar cabang user | `ValueError` `:189,207` | tak ada tulisan |
| Rekening tak ada/tak aktif; bank tak didukung; produk default/rekening produk cabang tak ada | `ValueError`, `UnsupportedFormatError`, `DefaultProductError` (semuanya turunan `ValueError`) | rollback |
| Periode salah satu tanggal tertutup | `PeriodClosedError` | rollback sebelum INSERT |
| Duplikat vs DB | `ValueError` `:232-234` | rollback |
| Nomor unik gagal setelah 1000 percobaan | `ValueError` `_exhausted()` `:103-107` | rollback |
| GL/accountinstance/jurnal tak seimbang; kategori dana `A` (fund_entity 4) tak ada di `COLLECTION_INTERFACE` | `PostingConfigError` ⚠ | rollback |

**Risiko posting ganda/parsial:** tidak ada commit parsial. Dua dispatch bersamaan untuk rekening yang sama diserialkan advisory lock (ZNU.1) dan yang kedua melihat duplikat (ZNU.5) — **hanya bila** yang pertama sudah commit; karena lock dilepas saat commit/rollback, ini aman. Batch besar berjalan sebagai satu transaksi panjang (batas 5000 baris); pada jalur bypass limit dijalankan di dalam request.

### Rujukan & Catatan review

- TSD: **tidak ada**. Kerangka identik dengan [finance/10 · B5](../finance/10-upload-zis-multi-bank.md#cell-b5) (Multi Bank); perbedaan utama sudah dirinci di atas. Spesifikasi sumber di docstring `znr/commit.py:1-21` dan komentar registry `auth/service.py:129-139`.
- Parity legacy tertulis di kode: kolom transaksi mengikuti data legacy SDULBA (`transactiondate`=tanggal proses WIB, `actualdate`/`journal_date`=tanggal mutasi, `journal.transaction_date`=waktu proses, `rate=1`, `ekuivalenamount`, `authuser='AUTO APPROVAL'`, `authaction='A'`, `authoperationmode='I'`, `channelcode` NULL, `accounttitype` NULL pada item bank, `batchid` = `transactionbatch` per tanggal mutasi).
- ⚠ **`transaction.batchid` menunjuk `transactionbatch`, sedangkan `batchuploaditem.batchid` menunjuk `batchupload`** (ID dari sequence berbeda, bisa bertabrakan) — rollback (ZND) mencari transaksi lewat `batchuploaditem.transactionid`, bukan `transaction.batchid`, sehingga aman; tetapi query lain yang menggabung `transaction.batchid` ke `batchupload` akan salah.
- ⚠ `transactionbatch.isposted/isclosed='F'` dibuat dan **tidak pernah diubah** oleh dispatcher; `transactionbatch` tidak dihapus oleh hapus batch (ZND) → sisa baris `transactionbatch` yatim.
- ⚠ `AUTH_USER='AUTO APPROVAL'` ditulis pada **semua** transaksi, termasuk yang disetujui supervisor (parity legacy); identitas approver sebenarnya hanya di `batchupload.authorizeduser` & `transhistoryofchanges`.
- ⚠ **Kode jurnal `'10'` hardcoded**; cabang rekening produk dicari di `eff_branch` (ZNU.4) sehingga `coll_branch == eff_branch` biasanya benar, tetapi `cash_branch` (cabang rekening bank) bisa berbeda (scope user single-branch dikunci `scope_branch`, user akses-all tidak) → jurnal lintas cabang tanpa RAK ⚠ (template `'10'` tidak diperiksa).
- ⚠ `percentage_of_amil` tersimpan di `accounttransactionitem` (ZNU.23) tetapi tidak diteruskan ke `PostingItem`; bila template `'10'` memakai `AmilAmount`/`PHPAmount`, `build_item_lines` akan melempar `PostingConfigError` (`account_instance.py:306-309`). Karena jalur sama dipakai fund_collection dengan kode `'10'`, kemungkinan besar template hanya `Amount` ⚠ verifikasi.
- ⚠ `donortotalfund` upsert tanpa lock/unique (sama dengan Multi Bank) — dilindungi sebagian oleh advisory lock per rekening, tetapi tidak antar rekening berbeda dengan donor sama.
- ⚠ `ENTITY_TRANSACTION_CODE` `SDULBA` juga dipakai `upload_penghimpunan` (`auth/service.py:576`) → limit user `SDULBA` dibagi dua fitur.
- ⚠ Entity tidak ada di `_ENTITY_MENU` BFF (lihat Catatan review global) dan belum ada renderer payload di UI otorisasi (belum diverifikasi: `components/authorization/payload/`).

---

<a id="zis_non_routine_delete"></a>
## zis_non_routine_delete — Hapus batch Non Rutin

| Item | Nilai |
|---|---|
| Dispatcher | `delete_from_payload(payload, user_id, branch_code, authorized_by=None)` — `znr/commit.py:455-499`; rollback inti `_rollback_batch` `:502-629` |
| Menu asal / key | Daftar Non Rutin → `DELETE /api/finance/upload/zis-non-routine/batches/{id}`; `finance.upload.zis_non_routine_list` aksi `hapus` — `bff/upload_zis_non_routine.py:168-189`; submit `zis_non_routine/service.py:357-395` (cek `authstatus='A'`, integritas m7, periode K2, pending delete) |
| Menu approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | **Sengaja tidak didaftarkan** (`auth/service.py:578` komentar) → selalu PENDING |
| `pass_authorizer` | **`True`** → `transhistoryofchanges.userid` (`'D'`) = approver (legacy: user eksekutor); `_required_authorizer` wajib |
| Hold guard | Tidak ada; pengganti: `has_pending_delete_submission` saat submit (`znr/repository.py:298-308`) + `FOR UPDATE NOWAIT` pada batch di dispatcher |
| `result_entity_id` | `batch_id` (`:499`) |
| Batas transaksi DB | **Satu** `conn.transaction()` (`:475-496`) |
| Lock | `batchupload … FOR UPDATE NOWAIT` (ZND.1); `donortotalfund … FOR UPDATE NOWAIT`, `financialaccount … FOR UPDATE NOWAIT` (H8.c/H8.d); lock shared tutup buku. `LockNotAvailableError` ditangkap → `ValueError('Data batch N sedang diproses transaksi lain; coba lagi')` (`:497-498`) |

**Struktur `payload`:** hanya `batch_id` dibaca (`:466-472`); `filename`, `description`, `account_no`, `total_rows`, `total_amount`, `journal_dates` informasi/precheck Tutup Buku (`service.py:379-388`).

### Alur & SQL

```python
require_actor(user_id); authorizer = _required_authorizer(authorized_by)                       # :464-465
batch_id = int(payload.batch_id or 0); if batch_id <= 0: raise ValueError('batch_id tidak ditemukan pada payload')
try:
    async with pool.acquire() as conn, conn.transaction():
        batch = sql("ZND.1") or raise ValueError(f'Batch {batch_id} tidak ditemukan')          # FOR UPDATE NOWAIT, tipe 'B'
        if batch.authstatus != 'A': raise ValueError('… belum terotorisasi; tidak dapat dihapus')
        problem = integrity_problem(sql("ZND.2"))                                              # m7: item ≠ totalrecord, atau transaksi SDULBA ≠ item
        if problem: raise ValueError(problem)
        for d in sql("ZND.3"): assert_posting_date_open(conn, d)                               # K2, H1 — periode SEMUA tanggal
        rollback_batch(<TMP>='tmp_znr_tx_group', <TXCODE>='SDULBA', actor=authorizer)          # H8
        sql("ZND.4"); sql("ZND.5")                                                             # hapus item & header batch (di dalam _rollback_batch)
except LockNotAvailableError: raise ValueError('Data batch … sedang diproses transaksi lain; coba lagi')
return batch_id
```

```sql
-- ZND.1 (znr/commit.py:476-482)
SELECT batchid, COALESCE(authstatus, 'P') AS authstatus
FROM transaction.batchupload
WHERE batchid = $1 AND batchuploadtype = 'B'
FOR UPDATE NOWAIT;

-- ZND.2 (znr/repository.py:282-295 via znr/commit.py:488) integritas batch (guard m7)
SELECT COALESCE(b.totalrecord, 0) AS totalrecord,
       (SELECT COUNT(*) FROM transaction.batchuploaditem i
         WHERE i.batchid = b.batchid) AS item_count,
       (SELECT COUNT(DISTINCT t.transactionid)
          FROM transaction.batchuploaditem i
          JOIN transaction.transaction t ON t.transactionid = i.transactionid
         WHERE i.batchid = b.batchid AND t.transactioncode = 'SDULBA') AS tx_count
FROM transaction.batchupload b
WHERE b.batchid = $1 AND b.batchuploadtype = 'B';

-- ZND.3 (znr/repository.py:259-276 via znr/commit.py:493) semua tanggal yang tersentuh
SELECT DISTINCT d FROM (
    SELECT CAST(h.transactiondate AS DATE) AS d
    FROM transaction.batchuploaditem h
    WHERE h.batchid = $1
    UNION
    SELECT CAST(t.actualdate AS DATE) AS d
    FROM transaction.batchuploaditem h
    JOIN transaction.transaction t ON t.transactionid = h.transactionid
    WHERE h.batchid = $1
    UNION
    SELECT CAST(j.journal_date AS DATE) AS d
    FROM transaction.batchuploaditem h
    JOIN transaction.transaction t ON t.transactionid = h.transactionid
    JOIN transaction.journal j ON j.journal_no = t.journalno
    WHERE h.batchid = $1
) x
WHERE d IS NOT NULL
ORDER BY d;

-- (H8.a … H8.o) rollback batch lewat tabel sementara — SQL lengkap di H8 (Helper bersama) dengan
--   <TMP> = tmp_znr_tx_group, <TXCODE> = 'SDULBA'  (znr/commit.py:503-625)

-- ZND.4 (znr/commit.py:626)
DELETE FROM transaction.batchuploaditem WHERE batchid = $1;
-- ZND.5 (znr/commit.py:627-629)
DELETE FROM transaction.batchupload WHERE batchid = $1 AND batchuploadtype = 'B';
```

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `transaction.batchupload` | ✔ (lock) | | | ✔ | ZND.1, ZND.2, ZND.5 |
| `transaction.batchuploaditem` | ✔ | | | ✔ | ZND.2, ZND.3, H8.b, ZND.4 |
| `transaction.transaction` / `transactionitem` / `accounttransactionitem` | ✔ | | | ✔ | H8.b, H8.m–H8.o |
| `transaction.journal` / `journalblock` / `journalitem` | ✔ | | | ✔ | ZND.3, H8.j–H8.l |
| `fund.donortotalfund` | ✔ (lock) | | ✔ | | H8.c, H8.e, H8.f |
| `transaction.financialaccount` | ✔ (lock) | | ✔ | | H8.d, H8.g |
| `transaction.transhistoryofchanges` | | ✔ | | | H8.i |
| `transaction.accountingday` | ✔ | | | | H1 |
| `transaction.transactionbatch`, `fund.donor`, `individualdonor`, `custom_idgen` | | | | | **tidak disentuh** |

### Kegagalan

| Kondisi | Exception | Akibat |
|---|---|---|
| Identitas/approver kosong; `batch_id` ≤ 0 | `MissingIdentityError`/`ValueError` | tak ada tulisan |
| Batch tak ada / bukan tipe `B` | `ValueError('Batch N tidak ditemukan')` | tak ada tulisan |
| `authstatus ≠ 'A'` | `ValueError` | tak ada tulisan |
| Integritas m7 gagal | `ValueError(problem)` | tak ada tulisan |
| Periode tertutup | `PeriodClosedError` | tak ada tulisan |
| Lock NOWAIT gagal | `LockNotAvailableError` → `ValueError` "sedang diproses transaksi lain" `:497-498` | rollback; submission PENDING, boleh approve ulang |

**Risiko:** gagal aman terhadap hapus ganda (lock batch NOWAIT + cek "tidak ditemukan"). Batch legacy tipe `B` (data lama, tanpa `filename`) lolos bila integritasnya konsisten — transaksi legacy yang ber-`transactioncode='SDULBA'` dan tertaut `batchuploaditem.transactionid` ikut dihapus ⚠ (basis rollback di H8.b).

### Rujukan & Catatan review

- TSD: **tidak ada**. Pola rollback sama dengan [finance/10 · B6](../finance/10-upload-zis-multi-bank.md#cell-b6).
- ⚠ `transactionbatch` yang dibuat saat upload (ZNU.13) tidak dihapus; donor otomatis tidak dihapus; `custom_idgen` tidak dikembalikan.
- ⚠ `transhistoryofchanges 'D'` memakai `_now_wib()` (`:600`) sedangkan jalur Multi Bank memakai UTC.

---

<a id="helper-bersama"></a>
## Helper bersama

Dipakai lebih dari satu dispatcher dalam grup ini. Rujukan silang: [H1](#h1) periode · [H2](#h2) mesin jurnal · [H3](#h3) resolve accountinstance · [H4](#h4) tulis jurnal · [H5](#h5) GL & info rekening · [H6](#h6) donor · [H8](#h8) rollback batch.

<a id="h1"></a>
### H1 · Cek periode posting — `assert_posting_date_open` (`acct/period_guard.py:57-106`)

Dipakai: HZU (`:378`, `:212`), HZD (`:565`), HZT (`:626,638`), ZMU, ZMD, ZNU, ZND. Wajib di dalam `conn.transaction()` (lock transaksi). Bila `settings.accounting_period_check_enabled` bernilai False hanya H1.a–H1.b yang berjalan dan tidak ada error (`:83-84`).

```sql
-- H1.a (acct/close_lock.py:23) lock shared; berpasangan dengan lock exclusive Tutup Buku/BackDate
SELECT pg_advisory_xact_lock_shared(hashtext($1));
-- $1 = 'isf:accounting_close'

-- H1.b (acct/period_guard.py:68-77)
SELECT periode_status, isworkday, periode_code, fl_accountingperiode, fl_accountingyear
FROM transaction.accountingday
WHERE datevalue = $1
ORDER BY fl_accountingyear, fl_accountingperiode, periode_code
LIMIT 1;
-- $1 = tanggal 00:00 (posting_datetime)

-- H1.c (acct/period_guard.py:93-101) hari aktif (dipakai bila H1.b lolos)
SELECT CAST(datevalue AS DATE)
FROM transaction.accountingday
WHERE periode_status = 'A'
ORDER BY datevalue
LIMIT 1;
```

```python
if not row: raise PeriodClosedError("Tanggal posting … tidak tersedia pada periode akuntansi")
if status not in ('A', 'O'): raise PeriodClosedError("Tanggal posting … sudah ditutup (tutup buku/hari libur) …")
if active_day and tx_date < active_day: raise PeriodClosedError("… sudah ditutup …")
return {fl_accountingyear, fl_accountingperiode, periode_code}     # dipakai write_journal (H4.a) / HZT.2
```

<a id="h2"></a>
### H2 · Penyusun kaki jurnal — `build_lines` / `build_item_lines` (`acct/account_instance.py:320-401`)

Dipanggil dengan 2 `PostingItem` (HZU, ZNU) atau N+1 (ZMU), `journal_code='10'`, `tx_branch_code` = cabang posting. Per item membaca template jurnal sekali (cache per panggilan).

```sql
-- H2.a (acct/account_instance.py:277-288)
SELECT i.parameterjournalitemid, i.accountbase, i.accountcode, i.branchbase,
       i.basesign, i.currencybase, i.amountbase, i.ratebase, i.description,
       i.issendjournaldescription
FROM transaction.parameterjournalitem i
JOIN transaction.parameterjournal p ON p.parameterjournalid = i.parameterjournalid
WHERE p.journalcode = $1
ORDER BY i.parameterjournalitemid;
-- $1 = '10'. Kosong → PostingConfigError('Parameter jurnal 10 tidak ditemukan')
```

```python
for t in template:                                  # tiap parameterjournalitem
    base = accountbase                              # 'T' = accountcode item; 'P' = kode tetap; 'R' = glinterface produk (butuh product_id → H5.d)
    branch = tx_branch (bb='T') | '001' (bb='M') | item.branch_code (selain itu)
    side = MNEMONICS[(mutation, basesign)]          # (D,P)→D (D,N)→C (C,P)→C (C,N)→D
    value = _amount_base(item, amountbase)          # 'Amount'/'' → amount; 'EkuivAmount' → amount*rate; Amil*/PHP* butuh percentage_of_amil
```

⚠ Isi template `'10'` tidak dibaca dalam dokumen ini (tergantung data `parameterjournal*`); HZU/ZMU/ZNU tidak mengirim `percentage_of_amil`/`product_id`.

<a id="h3"></a>
### H3 · Resolve accountinstance — `resolve_lines` (`acct/account_instance.py:406-474`) + `assert_balanced` (`:481-496`)

```sql
-- H3.a (acct/account_instance.py:422-428) akun GL harus detail
SELECT account_code FROM transaction.account
WHERE account_code = ANY(CAST($1 AS TEXT[])) AND is_detail = 'T';

-- H3.b (acct/account_instance.py:435-447) accountinstance (GL, cabang, valuta) — TIDAK dibuat otomatis
SELECT ai.account_code, ai.branch_code, ai.currency_code, ai.accountinstance_id
FROM transaction.accountinstance ai
JOIN unnest(CAST($1 AS TEXT[]), CAST($2 AS TEXT[]), CAST($3 AS TEXT[]))
     AS k(account_code, branch_code, currency_code)
  ON ai.account_code = k.account_code
 AND ai.branch_code = k.branch_code
 AND ai.currency_code = k.currency_code
ORDER BY ai.accountinstance_id;
```

Kegagalan: akun bukan detail → `PostingConfigError("Kode akun GL '…' tidak valid / bukan akun detail")`; instance tak ada → `PostingConfigError('Account instance untuk (gl, cabang, valuta) tidak tersedia')`; total debit ≠ kredit (toleransi 0,05; juga ekuivalen) → `PostingConfigError('Jurnal tidak seimbang …')` — **sebelum** ada INSERT jurnal.

<a id="h4"></a>
### H4 · Tulis jurnal — `write_journal` / `insert_journal_items` (`acct/journal_writer.py:76-119`, `:40-73`)

Urutan: H3 → INSERT header → INSERT satu baris `journalitem` per kaki.

```sql
-- H4.a (acct/journal_writer.py:102-109) header jurnal
INSERT INTO transaction.journal
 (journal_no, journal_type, journal_date, journal_date_posting,
  transaction_date, description, userid_create, userid_posting,
  is_posted, status, journal_state, branch_code,
  source_app, source_app_class, source_app_ref, lastitemno,
  periode_code, fl_accountingperiode, fl_accountingyear)
VALUES ($1,$2,$3,$3,$3,$4,$5,$6,'T','C',$7,$8,$9,$10,$11,$12,$13,$14,$15);
-- $2 = 'SD002' | 'SDMULTI' | 'SDULBA' · $3 = tanggal posting 00:00 (journal_date = journal_date_posting = transaction_date)
-- $4 = description[:200] · $5/$6 = user (maker; ZNU: actor) · $7 = 'C' bila seimbang per (cabang, valuta), selain itu 'I'
-- $8 = cabang posting · $9/$10 = 'CORE'/'Transaction' · $11 = transactionid · $12 = jumlah kaki · $13..$15 = periode dari H1.b

-- H4.b (acct/journal_writer.py:55-72) per kaki jurnal
INSERT INTO transaction.journalitem
 (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit,
  description, branch_code, valuta_code, journalitemtype, journalitemstatus,
  kode_kurs, nilai_kurs, accountinstance_id, subaccountcode, subaccountname,
  additionaldescription, userid_create, userid_posting, datecreate, dateposting,
  id_journalblock, source_class_id, source_key_id)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,'P',$10,$11,$12,$13,$14,$15,$16,$16,$17,$17,
        $18,$19,$20);
-- $9 = 'V' · $10 = 'BOOKING' · $13 = nomor rekening (subaccount) · $17 = `now` (HZU/ZMU UTC naive; ZNU WIB)
-- $19 = 'DonorTransactionItem' | 'AccountTransactionItem' · $20 = transactionitemid
```

<a id="h5"></a>
### H5 · GL & info rekening (`acct/account_instance.py`)

```sql
-- H5.a account_info (:113-116)
SELECT branchcode, accountname, currencycode FROM transaction.financialaccount WHERE accountno = $1;
-- tidak ada → PostingConfigError('Rekening … tidak ditemukan')

-- H5.b gl_for_cash_account (:128-131) GL kas/bank
SELECT NULLIF(TRIM(accountinterface), '') FROM transaction.cashaccount WHERE accountno = $1;
-- kosong → PostingConfigError('Akun GL (account interface) rekening kas/bank … belum diset')

-- H5.c _product_of_account (:158-165) (bagian gl_for_collection, :172-181)
SELECT pa.productid, p.productcode, p.fundcategory, p.programcategory, p.programtype
FROM transaction.productaccount pa
JOIN transaction.product p ON p.productid = pa.productid
WHERE pa.accountno = $1;

-- H5.d gl_for_product_interface (:139-148)
SELECT NULLIF(TRIM(g.accountcode), '') AS accountcode, p.productcode
FROM transaction.product p
LEFT JOIN transaction.glinterface g
  ON g.productid = p.productid AND g.interfacecode = $2
WHERE p.productid = $1
ORDER BY g.interfaceid
LIMIT 1;
-- $2 = COLLECTION_INTERFACE[fund_entity]: 1→'PHP_ZAKAT', 2→'PHP_INFAQ', 3→'PHP_WAKAF', 5→'PHP_NONHALAL'; fund_entity 4 → PostingConfigError (:172-179) ⚠
```

<a id="h6"></a>
### H6 · Donor & total donasi

```sql
-- H6.a _get_default_donor (zmb/commit.py:16-29; dipakai ZMU dan ZNU)
SELECT nilai_parameter FROM transaction.parameterglobal WHERE kode_parameter = 'DEF_DONOR';
SELECT donorid, donorno, donorname FROM fund.donor WHERE donorid = $1;
-- $1 = nilai DEF_DONOR (default 1 bila kosong); donor tak ada → (donorid, '', 'HAMBA ALLAH')

-- H6.b nomor donor — dua salinan identik: zmb/commit.py:_next_donor_no (:32-56) dan donors/service.py:_next_donor_no (:60-82; dipakai HC)
SELECT last_id FROM fund.custom_idgen WHERE idname = 'DONOR' AND idcode = $1 FOR UPDATE;
-- ada:   UPDATE fund.custom_idgen SET last_id = $1 WHERE idname = 'DONOR' AND idcode = $2;
-- tidak: SELECT COALESCE(MAX(CAST(SUBSTRING(donorno, 2) AS INTEGER)), 0) FROM fund.donor WHERE donorno LIKE $1;
--        INSERT INTO fund.custom_idgen (idname, idcode, last_id, locked) VALUES ('DONOR', $1, $2, 'F');
-- hasil = prefix 'P' + last_id zero-pad 7 digit

-- H6.c _create_nonemployee_individual_donor (zmb/commit.py:59-105; dipakai ZMU & ZNU)
SELECT d.donorid, d.donorno, d.donorname
FROM fund.donor d
JOIN fund.individualdonor di ON di.donorid = d.donorid
WHERE UPPER(d.donorname) = UPPER($1)
  AND COALESCE(d.status, 'A') <> 'N'
ORDER BY d.donorid
LIMIT 1;
-- ada → pakai; tidak → :
SELECT nextval('fund.seq_donor');
-- + H6.b ('P'), lalu:
INSERT INTO fund.donor
 (donorid, donorno, donorname, status, branchcode, joindate, npwp, npwz,
  economicsector, phonenumber, fax, addressstreet, addresskelurahan,
  addresskecamatan, addresscity, addresspostalcode, addressstate,
  idpropinsi, idnegara, marketerid, donortype)
VALUES ($1,$2,$3,'A',$4,$5,'','','','','','','','','','','',NULL,NULL,NULL,'P');
-- $3 = nama.upper()[:200] · $4 = eff_branch · $5 = join_date (tanggal mutasi terawal)
INSERT INTO fund.individualdonor
 (donorid, gender, birthplace, birthdate, identitytype, identitynumber,
  religion, maritalstate, email, mobilephone, statusrumah,
  isinternalemployee, workidentitynumber, workareaid, workareaidinitial,
  workunit, workposition, workbusinessarea, fworkid,
  donorgroup, idpropinsioffice, officeaddress, officekelurahan, officekecamatan,
  officecity, officephonenumber, officepostalcode,
  corporatename, jobposition, couplename, child)
VALUES ($1,'','',NULL,'K','',NULL,'','','','','F','',NULL,NULL,'','','',NULL,'N',NULL,'','','','','','','','',NULL,NULL);

-- H6.d _upsert_donor_total_fund — salinan identik: hc/commit.py:169-189 (HC; satu kali per dana) dan zmb/commit.py:141-164 (dipakai ZMU & ZNU; dua kali: fundentity spesifik lalu 0)
SELECT totalfundid FROM fund.donortotalfund WHERE donorid = $1 AND fundentity = $2 ORDER BY totalfundid LIMIT 1;
-- ada:   UPDATE fund.donortotalfund SET totalamount = COALESCE(totalamount, 0) + $2 WHERE totalfundid = $1;
-- tidak: SELECT nextval('fund.seq_donortotalfund');
--        INSERT INTO fund.donortotalfund (totalfundid, donorid, fundentity, totalamount) VALUES ($1, $2, $3, $4);
```

> HC memakai varian HZU.9–HZU.13 (cari donor **karyawan** by NIP; donor baru `donortype 'I'`, `donorgroup 'R'`, `isinternalemployee 'T'`); Multi Bank/Non Rutin memakai H6.c (cari by **nama**; donor baru `donortype 'P'`, `isinternalemployee 'F'`).

<a id="h8"></a>
### H8 · Rollback batch lewat tabel sementara (dipakai ZMD & ZND)

Sumber: ZND `znr/commit.py:502-629` (`_rollback_batch`, `actor = authorizer`, `now = _now_wib()`), ZMD `zmb/commit.py:521-696` (`actor = user_id`, `now = UTC naive`; tanpa lock batch & tanpa cek `authstatus`/integritas). SQL **identik** kecuali: nama tabel sementara `<TMP>` (`tmp_znr_tx_group` / `tmp_zmb_tx_group`) dan `<TXCODE>` (`'SDULBA'` / `'SDMULTI'`). Bentuk di bawah = versi ZND; ZMD sama dengan substitusi tersebut. Semua dalam transaksi pemanggil.

```sql
-- H8.a (znr/commit.py:503-514 | zmb/commit.py:521-533) tabel sementara, hilang saat commit/rollback
CREATE TEMP TABLE <TMP> (
    donorid INTEGER, fundentity INTEGER, transactionid INTEGER,
    transactionno VARCHAR(30), transactionitemid INTEGER,
    channelaccountno VARCHAR(30), productaccountno VARCHAR(30),
    journalno VARCHAR(30), amount NUMERIC(30, 6)
) ON COMMIT DROP;

-- H8.b (znr/commit.py:517-534 | zmb/commit.py:535-558) basis pengurang = item penghimpunan (accounttitype 'D') transaksi milik batch
INSERT INTO <TMP>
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
  AND t.transactioncode = <TXCODE>
  AND h.batchid = $1
GROUP BY ati.donorid, ati.fundentity, t.transactionid, t.transactionno,
         ti.transactionitemid, t.channelaccountno, ati.accountno, t.journalno;

-- H8.c (znr/commit.py:535-544 | zmb/commit.py:561-570) kunci donortotalfund terkait
SELECT d.totalfundid FROM fund.donortotalfund d
WHERE EXISTS (SELECT 1 FROM <TMP> g
              WHERE g.donorid = d.donorid AND (g.fundentity = d.fundentity OR d.fundentity = 0))
FOR UPDATE NOWAIT;

-- H8.d (znr/commit.py:545-553 | zmb/commit.py:571-580) kunci financialaccount terkait
SELECT f.accountno FROM transaction.financialaccount f
WHERE EXISTS (SELECT 1 FROM <TMP> g
              WHERE g.channelaccountno = f.accountno OR g.productaccountno = f.accountno)
FOR UPDATE NOWAIT;

-- H8.e (znr/commit.py:554-564 | zmb/commit.py:583-594) balik total per donor+fundentity
UPDATE fund.donortotalfund d
SET totalamount = COALESCE(d.totalamount, 0) - grp.amount
FROM (SELECT donorid, fundentity, SUM(amount) AS amount FROM <TMP>
      WHERE donorid IS NOT NULL AND fundentity IS NOT NULL GROUP BY donorid, fundentity) grp
WHERE grp.donorid = d.donorid AND grp.fundentity = d.fundentity;

-- H8.f (znr/commit.py:565-575 | zmb/commit.py:595-606) balik total (fundentity 0)
UPDATE fund.donortotalfund d
SET totalamount = COALESCE(d.totalamount, 0) - grp.amount
FROM (SELECT donorid, SUM(amount) AS amount FROM <TMP>
      WHERE donorid IS NOT NULL GROUP BY donorid) grp
WHERE grp.donorid = d.donorid AND d.fundentity = 0;

-- H8.g (znr/commit.py:576-597 | zmb/commit.py:609-630) balik saldo rekening bank (channelaccountno) lalu rekening produk
UPDATE transaction.financialaccount f
SET balance = COALESCE(f.balance, 0) - grp.amount
FROM (SELECT channelaccountno, SUM(amount) AS amount FROM <TMP>
      WHERE channelaccountno IS NOT NULL GROUP BY channelaccountno) grp
WHERE grp.channelaccountno = f.accountno;
UPDATE transaction.financialaccount f
SET balance = COALESCE(f.balance, 0) - grp.amount
FROM (SELECT productaccountno, SUM(amount) AS amount FROM <TMP>
      WHERE productaccountno IS NOT NULL GROUP BY productaccountno) grp
WHERE grp.productaccountno = f.accountno;

-- H8.h–H8.i (znr/commit.py:599-608 | zmb/commit.py:633-646) histori 'D' per transaksi
SELECT DISTINCT transactionid, transactionno FROM <TMP>;
SELECT nextval('transaction.seq_transhistoryofchanges');     -- per transaksi
INSERT INTO transaction.transhistoryofchanges
 (historyid, changetype, transactionno, transactionid, userid, processtime)
VALUES ($1, 'D', $2, $3, $4, $5);
-- $4 = ZND: approver (authorized_by) · ZMD: maker hapus (user_id) · $5 = ZND: WIB naive · ZMD: UTC naive

-- H8.j–H8.o (znr/commit.py:610-625 | zmb/commit.py:649-687) hapus jurnal & transaksi — urutan ini
DELETE FROM transaction.journalitem j WHERE EXISTS (SELECT 1 FROM <TMP> g WHERE g.journalno = j.fl_journal);
DELETE FROM transaction.journalblock j WHERE EXISTS (SELECT 1 FROM <TMP> g WHERE g.journalno = j.journal_no);
DELETE FROM transaction.journal j WHERE EXISTS (SELECT 1 FROM <TMP> g WHERE g.journalno = j.journal_no);
DELETE FROM transaction.accounttransactionitem a WHERE EXISTS
  (SELECT 1 FROM transaction.transactionitem ti JOIN <TMP> g ON g.transactionid = ti.transactionid
   WHERE ti.transactionitemid = a.transactionitemid);
DELETE FROM transaction.transactionitem ti WHERE EXISTS (SELECT 1 FROM <TMP> g WHERE g.transactionid = ti.transactionid);
DELETE FROM transaction.transaction t WHERE EXISTS (SELECT 1 FROM <TMP> g WHERE g.transactionid = t.transactionid);
-- label: H8.j journalitem · H8.k journalblock · H8.l journal · H8.m accounttransactionitem · H8.n transactionitem · H8.o transaction
```

> Peta label H8: histori = H8.h–H8.i; hapus `journalitem/journalblock/journal` = H8.j–H8.l; hapus `accounttransactionitem/transactionitem/transaction` = H8.m–H8.o.
>
> ⚠ **Perbedaan perilaku ZMD vs ZND** yang tidak terlihat pada SQL: ZND mengunci batch (`ZND.1`), memeriksa `authstatus`, integritas (m7), dan periode lewat `repo.get_batch_transaction_dates`; ZMD tidak mengunci batch, tidak memeriksa `authstatus`/integritas, dan memeriksa periode dari join `batchuploaditem → transaction → journal` (ZMD.2). Basis pembalikan (H8.b) mensyaratkan `batchuploaditem.transactionid` terisi dan item `accounttitype='D'` — transaksi yang tidak memenuhi tidak dibalik tetapi item/header batch tetap dihapus.
> ⚠ Saldo bank dibalik lewat `transaction.channelaccountno`: ZMU mengisinya (`zmb/commit.py:372`), ZNU mengisi `account_no` (`znr/commit.py:331`), **HC tidak mengisi** (HZU.14) — karena itu HZD memakai pembalikan per-`transactionitem`, bukan H8.

---

## Matriks gabungan: tabel × entity

| Tabel | HZU | HZD | HZT | ZMU | ZMD | ZNU | ZND |
|---|---|---|---|---|---|---|---|
| `transaction.humancapitalbatch` | SI | D | U | | | | |
| `transaction.humancapitalbatchitem` | SIU | D | | | | | |
| `transaction.humancapitalpassedreport` | | D | | | | | |
| `transaction.batchupload` | | | | I | SD | SI | SUD |
| `transaction.batchuploaditem` | | | | IU | SD | SIU | SD |
| `transaction.transactionbatch` | | | | | | SI | |
| `transaction.transaction` | I U | SD | U | I | SD | I U | SD |
| `transaction.transactionitem` / `accounttransactionitem` | I | SD | | I | SD | I | SD |
| `transaction.financialaccount` | U | U | | U | U | U | U |
| `transaction.journal` / `journalblock` / `journalitem` | I | D | U (`journal`) | I | D | I U (`journal`) | D |
| `transaction.transhistoryofchanges` | – | – | – | I | I | I | I |
| `fund.donor` / `individualdonor` | I | | | I | | I | |
| `fund.custom_idgen` | UI | | | UI | | UI | |
| `fund.donortotalfund` | IU (spesifik) | U | | IU (spesifik + 0) | U | IU (spesifik + 0) | U |
| `otorisasi.submission` | U (heartbeat) | S | S | | | | |

(S = SELECT, I = INSERT, U = UPDATE, D = DELETE; `–` = tidak ditulis.)

---

## Catatan review lintas entity (ringkas)

| # | Temuan | Entity | Status |
|---|---|---|---|
| 1 | TSD [finance/11](../finance/11-upload-hc-zis.md) **usang** untuk ketiga dispatcher HC ZIS (resume per `datano`, `tx_date` payload, cek periode, `write_journal`, `batch_transaction_ids`, cek batch legacy, duplikat periode ditegakkan, resolve konfigurasi saat submit). Perlu ditulis ulang B5–B8 + Catatan review | HZU/HZD/HZT | ⚠ dokumen |
| 2 | TSD [finance/10](../finance/10-upload-zis-multi-bank.md): substansi sesuai, nomor baris bergeser; cek periode + `write_journal` + `_required_trx_date` perlu dicek per-cell | ZMU/ZMD | ⚠ dokumen |
| 3 | `zis_non_routine_*` belum punya TSD sama sekali; dokumen ini bisa dijadikan dasar `finance/15-upload-zis-non-routine.md` | ZNU/ZND | dokumen |
| 4 | Ketujuh entity **tidak ada di `_ENTITY_MENU` BFF** (`bff/monitoring.py:16-…`) dan tidak punya hold guard; approver = `finance.monitoring.authorization` `edit` (bukan menu khusus upload). Verifikasi isi `otorisasi.entity_config` (menu key lama `keuangan.monitoring.otorisasi`?) | semua | ⚠ data |
| 5 | Hanya `zis_multi_bank_upload` & `zis_non_routine_upload` berkode limit → hanya keduanya bisa auto-AUTHORIZED, dengan dispatcher dijalankan **di dalam request submit** (batch besar, timeout klien BFF→api-python 30 dtk pada submit Multi Bank `bff/upload.py:319`) ⚠ | ZMU/ZNU | ⚠ risiko |
| 6 | Kode jurnal `'10'` hardcoded di ketiga jalur upload; fund_collection memakai `'15'` untuk lintas cabang. Perlu verifikasi template `parameterjournalitem` `'10'` vs `'15'` bila `cabang rekening produk/bank ≠ cabang posting` | HZU/ZMU/ZNU | ⚠ data |
| 7 | `accounttransactionitem.accounttitype` sisi kas berbeda: HC `'C'`, ZMB `'A'`, ZNR `NULL` | HZU/ZMU/ZNU | ⚠ konsistensi |
| 8 | `fund.donortotalfund` fundentity `0`: HC tidak memperbarui, ZMB/ZNR memperbarui | HZU vs ZMU/ZNU | ⚠ paritas |
| 9 | Zona waktu: ZNR memakai WIB, HC & ZMB memakai UTC naive untuk `transactiontime`/`datecreate`/tahun penomoran (tahun nomor dapat berbeda di sekitar pergantian tahun) | semua | ⚠ |
| 10 | Pencatatan approver: hanya ZNR (`pass_authorizer`); HC/ZMB mencatat maker | semua | desain |
| 11 | `COLLECTION_INTERFACE` tidak memuat `fund_entity` 4 (kategori `A`) tetapi `FUND_ENTITY_MAP` memetakan `A→4`; produk kategori `A` pada ZMB/ZNR → `PostingConfigError` | ZMU/ZNU | ⚠ data |
| 12 | Batch `Upload Penghimpunan` (finance/09) bukan dispatcher otorisasi — jalur `approve_batch_background()` dengan `batchupload.authstatus`; berbagi tabel `batchupload` (`batchuploadtype='M'`, kode `SDMULTI`) dengan ZMB sehingga daftar/hapus ZMB dapat mengenai batch itu | catatan | ⚠ |
| 13 | Snapshot `docs/reference/datadictionary/ddl_all_schema.sql` belum memuat kolom hasil migrasi (`018_hc_zis_schema_compat`, `013_upload_zis_multi_bank_ensure_cols`, `fund/V001`). Verifikasi migrasi sudah diapply di prod | semua | ⚠ data |
