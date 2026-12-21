# Katalog SQL Dispatcher Otorisasi — Finance · Transaksi

| Item | Nilai |
|---|---|
| Dokumen | Katalog SQL dispatcher `otorisasi.submission` · portal **Zakat** · grup **finance-transaction** |
| Versi / tanggal | 1.0 / 2026-12-21 |
| Sumber kode | Branch `dev` (worktree `tsd-disp-txn`), dibaca 2026-12-21. Setiap klaim memakai rujukan `file:baris` |
| Registry | `AZ/service.py:_register_defaults()` (`:115-160` untuk grup ini) |
| `entity_type` grup ini | `penghimpunan`, `penyaluran`, `uang_muka`, `uang_muka_pengembalian`, `transfer_antar_rekening`, `piutang`, `transaksi_umum`, `amil_income`, `amil_expense` |
| Format acuan | [`TSD_sample.md`](../../TSD_sample.md) · konvensi [`finance/README.md`](../finance/README.md#cara-membaca) |

> Dokumen ini **tidak untuk dieksekusi**. Tujuannya: untuk tiap `entity_type`, menunjukkan **SQL apa saja, urut, yang dijalankan dispatcher**
> saat submission di-AUTHORIZE, ditambah helper posting jurnal/saldo yang dipakai bersama. SQL disalin dari kode (bind `$n` + komentar sumber nilai).
> Mesin di sekitar dispatcher (save-and-submit, limit, claim, finalize, revert, sweeper) **tidak diulang** — lihat
> [00-authorization.md](../finance/00-authorization.md): [B3 save-and-submit](../finance/00-authorization.md#cell-b3) ·
> [B5 approve](../finance/00-authorization.md#cell-b5) · [B6 dispatch](../finance/00-authorization.md#cell-b6) ·
> [B8 sweeper](../finance/00-authorization.md#cell-b8).

Singkatan path (semua relatif ke `apps_zakat/`):

| Singkatan | Path |
|---|---|
| `T/` | `api-python/app/modules/finance/transaction/` |
| `SA/` | `api-python/app/shared/accounting/` |
| `AZ/` | `api-python/app/modules/finance/monitoring/authorization/` |
| `BFF/` | `bff-api/app/modules/finance/` |

---

## Daftar isi

| `entity_type` | Anchor | Tabel target utama | Dokumen TSD terkait |
|---|---|---|---|
| `penghimpunan` | [#penghimpunan](#penghimpunan) | `transaction.transaction`, `transactionitem`, `accounttransactionitem`, `journal*`, `financialaccount` (+) | [01](../finance/01-fund-collection.md) |
| `penyaluran` | [#penyaluran](#penyaluran) | idem (saldo −) | [02](../finance/02-fund-distribution.md) |
| `uang_muka` | [#uang_muka](#uang_muka) | `financialaccount`*, `accountreceivable`*, `transaction`, `transactionitem`, `accounttransactionitem` (tanpa jurnal & saldo) | [07](../finance/07-cash-advance.md) |
| `uang_muka_pengembalian` | [#uang_muka_pengembalian](#uang_muka_pengembalian) | `transaction`, `journal*`, `financialaccount`, `accounttransactionitem` (U), `cashadvancereturninfo` | [07](../finance/07-cash-advance.md) |
| `transfer_antar_rekening` | [#transfer_antar_rekening](#transfer_antar_rekening) | `transaction`, `journal*`, `financialaccount` (−/+) | [04](../finance/04-inter-account-transfer.md) |
| `piutang` | [#piutang](#piutang) | `transaction`, `transactionbatch`, `accountreceivable`, `financialaccount`, `journal*` (+ batal transaksi lama saat edit) | [08](../finance/08-receivable.md) |
| `transaksi_umum` | [#transaksi_umum](#transaksi_umum) | `transaction`, `journal*`, `financialaccount` (hanya item B) | [03](../finance/03-general-transaction.md) |
| `amil_income` | [#amil_income](#amil_income) | `transaction`, `journal*`, `financialaccount` | [05](../finance/05-amil-income.md) |
| `amil_expense` | [#amil_expense](#amil_expense) | `transaction`, `journal*`, `financialaccount` (−) | [06](../finance/06-amil-expense.md) |
| *Helper bersama* | [#helper-bersama](#helper-bersama) | periode, GL, template jurnal, `journal`, `journalitem`, `journalblock`, `transhistoryofchanges`, batch | – |
| *Temuan lintas entity* | [#temuan-lintas](#temuan-lintas) | – | – |

`*` = kolom/objek yang ditulis tidak ada di DDL baseline — lihat bagian `uang_muka`.

---

## Cara membaca & konvensi

| Elemen | Arti |
|---|---|
| `sql("PH.3", …)` | Menjalankan SQL berlabel `PH.3` di bagian entity yang sama. Label `H.n` ada di [Helper bersama](#helper-bersama) |
| Prefiks label | `PH` penghimpunan · `PY` penyaluran · `UM` uang_muka · `LP` uang_muka_pengembalian (LPJ) · `TI` transfer · `PI` piutang · `GT` transaksi umum · `AI` amil_income · `AE` amil_expense · `H` helper |
| `tolak(exc)` | `raise` exception di dalam `conn.transaction()` → rollback total, lalu `execute_dispatch` me-revert submission (lihat [Kontrak umum](#kontrak-umum)) |
| `# $n = …` | Sumber nilai bind |
| ⚠ | Perlu verifikasi ke skema/data aktual, atau temuan review |

Verifikasi skema: dokumen ini **tidak** menjalankan query ke DB. Kecocokan kolom diperiksa terhadap DDL baseline
`docs/reference/datadictionary/ddl_all_schema.sql`; DB dev/prod bisa berbeda dari baseline (⚠ tiap kali disebut).

---

<a id="kontrak-umum"></a>
## Kontrak umum dispatcher grup ini

| Aspek | Nilai |
|---|---|
| Signature | `async def create_from_payload(payload: dict, user_id: str, branch_code: str) -> int` — dipanggil `dispatcher(payload=…, user_id=submitted_by, branch_code=…)` (`AZ/service.py:463-468` jalur approve; `:736-738` jalur bypass limit) |
| `user_id` | `submission.submitted_by` (maker), **bukan** approver. Dipakai sebagai `inputer`/`userid_create`/`userid_posting` (UPPERCASE) |
| `pass_authorizer` | **Tidak** dipakai oleh satu pun entity grup ini (`register_dispatcher` tanpa `pass_authorizer`, `AZ/service.py:115-160`) → approver tidak tercatat di tabel bisnis, hanya di `otorisasi.approval_log` |
| Hold guard | **Tidak ada** — tak satu pun entity grup ini ada di `_HOLD_GUARD_PROVIDERS` (`AZ/service.py:223-252`). Konsekuensi: tak ada pengecekan "satu pengajuan tertunda per objek"; submit ganda membentuk dua transaksi |
| Approver | Tidak ada di `_ENTITY_APPROVER_MENU` (`BFF/monitoring.py:73-94`) → approve/tolak = pemegang `finance.monitoring.authorization` aksi `edit` (`_require_decider`, `BFF/monitoring.py:246-253`) |
| `result_entity_id` | `transaction.transaction.transactionid` yang baru dibuat (return dispatcher → `_finalize_after_dispatch`, `AZ/service.py:472`) |
| Batas transaksi DB | Semua dispatcher: **satu** `async with pool.acquire() as conn: async with conn.transaction():` (isolasi default READ COMMITTED). Tidak ada `FOR UPDATE`, `NOWAIT`, maupun advisory lock eksklusif; satu-satunya lock eksplisit = **advisory lock shared Tutup Buku** ([H.1a](#h1)) kecuali `uang_muka` yang tidak memanggil guard periode |
| Penomoran | `nextval` pada sequence tidak ikut rollback → kegagalan menyisakan lubang nomor (bukan kesalahan data) |
| Kegagalan | Exception apa pun dari dispatcher → rollback seluruh transaksi bisnis; jalur approve: `revert_processing(id,'PENDING', safe_error(exc)[:500])` (`AZ/service.py:470`); jalur bypass: `revert_processing(id,'DRAFT',None)` lalu exception dilempar ke endpoint (`:739-741`) |
| Pesan error | `safe_error` (`api-python/app/shared/errors.py:66-79`): `ValueError`/`LookupError` → pesan asli (termasuk `PostingConfigError`, `PeriodClosedError`); `KeyError`, `asyncpg.PostgresError`, pydantic `ValidationError` → **pesan generik** "Terjadi kesalahan pada server…" (detail hanya di log) |
| Posting ganda | Dicegah mesin otorisasi (claim atomik `dispatch_started_at`; [B6](../finance/00-authorization.md#cell-b6)). Celah residual: crash proses **setelah commit dispatcher, sebelum `finalize_authorized`** → submission `PROCESSING` + `dispatch_started_at` terisi → sweeper → `PERLU_CEK_MANUAL` ([B8](../finance/00-authorization.md#cell-b8)). Dispatcher grup ini **tidak** menulis `dispatched_at`/`result_entity_id` di dalam transaksi bisnisnya |

Penentu limit auto-AUTHORIZE (`AZ/service.py:573-583`, `:666-…`):

| `entity_type` | `transactioncode` limit | Extractor total | Efek |
|---|---|---|---|
| `penghimpunan` | `SD001` | `_sum_items_amount` | bisa auto-AUTHORIZE bila `0 < Σ items.amount ≤ nilai_limit` |
| `penyaluran` | `DD001` | `_sum_items_amount` | idem |
| `uang_muka` | `KK` | `_top_level_amount` | idem (⚠ kode `KK` vs `transactioncode` posting `CA`) |
| `piutang` | `EAR` (untuk Pinjam **dan** Bayar) | `_top_level_amount` | idem |
| `amil_income` | `CI` | `_sum_items_amount` | idem |
| `uang_muka_pengembalian`, `transfer_antar_rekening`, `transaksi_umum`, `amil_expense` | **tidak ada** | default `_sum_items_amount` | `nilai_limit = 0` → **selalu PENDING**, harus di-approve |

---

<a id="penghimpunan"></a>
## `penghimpunan` — Penghimpunan Dana (SD001)

| Aspek | Nilai |
|---|---|
| Dispatcher | `T/fund_collection/service.py:247` `create_from_payload` → `create_fund_collection` (`:80-244`); registry `AZ/service.py:115` |
| Layar / menu key | Penghimpunan Dana · `finance.transactions.fund_collection` (`shared/constants/menu-keys.ts:41`; entity ada di `_ENTITY_MENU`, `BFF/monitoring.py:17`) |
| Approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | Limit `SD001` · posting `transactioncode='SD001'` (`:128`) |
| `pass_authorizer` / hold guard | tidak / tidak ada |
| `result_entity_id` | `transactionid` |
| Batas transaksi | 1× `conn.transaction()` (`:97`); advisory lock shared ([H.1a](#h1)) |
| `payload` (dibaca via `PenghimpunanCreate(**payload)`, `fund_collection/schema.py:19-47`) | `actual_date`, `reference_no`, `description`, `paid_to`, `donor_id`, `donor_no`, `donor_name`, `marketer_id`, `sponsor_id`, `volunteer_id`, `payment_type` ∈ {K,C,B,A}, `payment_account_no`, `asset_code`, `rate`, `currency_code`, `product_branch_code`, `items[]` {`product_id`, `account_no`, `amount`>0, `description`, `fund_entity`, `percentage_of_amil`}. Field lain (mis. `_display`) diabaikan pydantic |

### Pseudo-code

```python
req = PenghimpunanCreate(**payload)                       # pydantic; gagal → ValidationError (pesan generik)
actual_date = to_posting_date(req.actual_date)
journal_code = '10' if req.product_branch_code == branch_code else '15'   # '15' = lintas cabang (RAK)
total = Σ item.amount;  channel_code = CHANNEL_CODE_MAP[payment_type]     # K→P, C→R, B→A, A→G
async with conn.transaction():
    period   = assert_posting_date_open(conn, actual_date)                 # H.1 (lock shared + cek kalender)
    batch_id = sql("H.12")                                                 # get-or-create batch harian
    # --- resolusi rekening pembayaran
    if payment_type in ('B','K'):  ca = sql("H.14", payment_account_no)    # koneksi pool terpisah
        if not ca: tolak(ValueError('Rekening bank/kas kecil … tidak ditemukan'))
    elif payment_type == 'C':      ca = sql("H.15", branch_code, currency_code)
        if not ca: tolak(ValueError('Rekening kas cabang … tidak ditemukan'))
    elif payment_type == 'A':      payment_acctno = asset_code or ''       # tanpa query
    if payment_type == 'A':  payment_gl = asset_code.strip(); payment_branch = branch_code; payment_name = None
    else:                    payment_gl = sql("H.3", payment_acctno)       # tolak PostingConfigError bila accountinterface kosong
                             pinfo = sql("H.2", payment_acctno); payment_branch = pinfo.branch or branch_code
    transaction_no = f"KM-{year}-{branch_code}-{cash_code}-{nextval(seq_transactionnumber):07d}"       # H.9
    journal_no     = f"SD001.{year}.{month:02d}.{nextval(seq_transactionnumber):07d}"                  # H.9
    transaction_id = nextval(seq_transaction)                                                          # H.9
    sql("PH.1")                                                            # INSERT transaction  (authstatus='P', isposted='F')
    block_id = nextval(seq_journalblock); sql("H.10", tag='SD001')
    for item in req.items:                                                 # kaki KREDIT dana (produk)
        gl   = sql("H.4", item.account_no, item.fund_entity)               # glinterface PHP_*; fund_entity 4 → PostingConfigError
        info = sql("H.2", item.account_no)
        item_id = nextval(seq_transactionitem)
        sql("PH.2"); sql("PH.3"); sql("PH.4")                              # item, ati, saldo produk +amount
        posting_items += PostingItem(mutation='C', journal_code, gl, product_id, percentage_of_amil, …)
    pay_item_id = nextval(seq_transactionitem)                             # kaki DEBET kas/bank (total)
    sql("PH.5")
    if payment_type != 'A': sql("PH.6"); sql("PH.7")                       # ati + saldo kas/bank +total
    lines = build_lines(conn, posting_items)                               # H.7 (template parameterjournalitem)
    write_journal(conn, journal_no, 'SD001', …, lines)                     # H.8 (valid akun, accountinstance, seimbang, INSERT journal+journalitem)
    sql("PH.8")                                                            # UPDATE transaction.journalno
    sql("H.11", changetype='I')                                            # history
return transaction_id
```

### SQL berurutan

Pra-posting (urut eksekusi): [H.1](#h1) periode → [H.12](#h12) batch → [H.14](#h14)/[H.15](#h15) rekening → [H.3](#h3)/[H.2](#h2) → [H.9](#h9) nomor.

```sql
-- PH.1 (fund_collection/service.py:120) INSERT transaction (header). authstatus='P', isposted='F' literal
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate,
  referenceno, description, inputer, transactioncode, channelcode,
  branchcode, authstatus, isposted, batchid,
  donorid, donorno, donorname, marketerid,
  paidto, amount, currencycode, rate,
  transactionno, channelaccountno, sponsorid, volunteerid)
VALUES ($1,$2,$3,$4,$5,$6,$7,'SD001',$8,$9,'P','F',$10,
        $11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22);
-- $1=transaction_id  $2=actual_date  $3=now (UTC naive)  $4=actual_date  $5=reference_no  $6=description
-- $7=UPPER(user_id)  $8=channel_code  $9=branch_code  $10=batch_id  $11=donor_id  $12=donor_no  $13=donor_name
-- $14=marketer_id  $15=paid_to or UPPER(user_id)  $16=Σ items.amount  $17=currency_code  $18=rate
-- $19=transaction_no  $20=payment_acctno (asset_code bila tipe A)  $21=sponsor_id  $22=volunteer_id
```
```sql
-- PH.2 (fund_collection/service.py:157, per item) INSERT transactionitem — kaki KREDIT produk
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'C',$5,$6,$7,'A',$8,$9,$10,$11,$12);
-- $1=item_id  $2=transaction_id  $3=cabang rekening produk (H.2) atau branch_code  $4=currency_code
-- $5=item.amount  $6=rate  $7=amount*rate  $8=item.description or description
-- $9=item.account_no  $10=account_name (H.2)  $11=GL (H.4)  $12=journal_code ('10'|'15')
```
```sql
-- PH.3 (fund_collection/service.py:168, per item) INSERT accounttransactionitem
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accounttitype, accountno, fundentity, isupdatebalance)
VALUES ($1,'D',$2,$3,'T');
-- $1=item_id  $2=item.account_no  $3=item.fund_entity
```
```sql
-- PH.4 (fund_collection/service.py:176, per item) saldo rekening produk BERTAMBAH
UPDATE transaction.financialaccount SET balance = COALESCE(balance,0) + $2 WHERE accountno = $1;
-- $1=item.account_no  $2=item.amount
```
```sql
-- PH.5 (fund_collection/service.py:192) INSERT transactionitem — kaki DEBET kas/bank/aset (total)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'D',$5,$6,$7,$8,$9,$10,$11,$12,$13);
-- $1=pay_item_id  $2=transaction_id  $3=payment_branch  $4=currency_code  $5=total  $6=rate  $7=total*rate
-- $8='G' bila tipe A selain itu 'A'  $9=description  $10=payment_acctno  $11=payment_name  $12=payment_gl  $13=journal_code
```
```sql
-- PH.6 (fund_collection/service.py:204) INSERT accounttransactionitem kas/bank — hanya bila payment_type != 'A'
INSERT INTO transaction.accounttransactionitem (transactionitemid, accountno, isupdatebalance)
VALUES ($1,$2,'T');
-- $1=pay_item_id  $2=payment_acctno
```
```sql
-- PH.7 (fund_collection/service.py:210) saldo kas/bank BERTAMBAH — hanya bila payment_type != 'A'
UPDATE transaction.financialaccount SET balance = COALESCE(balance,0) + $2 WHERE accountno = $1;
-- $1=payment_acctno  $2=total
```
Sesudah PH.7: `build_lines` ([H.7](#h7)) → `write_journal` ([H.8](#h8)); lalu:
```sql
-- PH.8 (fund_collection/service.py:231) tautkan nomor jurnal ke header
UPDATE transaction.transaction SET journalno = $2 WHERE transactionid = $1;
-- $1=transaction_id  $2=journal_no
```
Terakhir [H.11](#h11) (`changetype='I'`, `service.py:236-242`). Bentuk dinamis: PH.2–PH.4 diulang per `items[]`; PH.5 selalu 1×.

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `transaction.accountingday` | ✓ | | | | H.1b, H.1c |
| `transaction.transactionbatch` | ✓ | ✓ | | | H.12a-c |
| `transaction.cashaccount` / `financialaccount` | ✓ | | ✓ (saldo) | | H.14, H.15, H.3, H.2, PH.4, PH.7 |
| `transaction.productaccount` / `product` / `glinterface` | ✓ | | | | H.4a, H.4b |
| `transaction.parameterjournal(item)` | ✓ | | | | H.7 |
| `transaction.account` / `accountinstance` | ✓ | | | | H.8a, H.8b |
| `transaction.transaction` | | ✓ | ✓ (`journalno`) | | PH.1, PH.8 |
| `transaction.transactionitem` | | ✓ | | | PH.2, PH.5 |
| `transaction.accounttransactionitem` | | ✓ | | | PH.3, PH.6 |
| `transaction.journalblock` / `journal` / `journalitem` | | ✓ | | | H.10, H.8c, H.8d |
| `transaction.transhistoryofchanges` | | ✓ | | | H.11 |

### Kegagalan

| Penyebab | Exception | Pesan di `dispatch_error` |
|---|---|---|
| Payload tak valid (items kosong, `amount ≤ 0`, tanggal salah, `payment_type` di luar K/C/B/A) | pydantic `ValidationError` (dilempar **sebelum** transaksi) | generik |
| Periode tak ada/ditutup | `PeriodClosedError` (ValueError) | pesan asli |
| Rekening bank/kas tak ditemukan; `accountinterface` kosong; GL interface produk (`PHP_*`) / `parameterjournal` / akun GL / `accountinstance` tak ada; jurnal tidak seimbang; `fund_entity` ∉ {1,2,3,5} | `ValueError` / `PostingConfigError` | pesan asli |
| Error DB (kolom terlalu panjang, tipe) | `asyncpg.PostgresError` | generik |

Tak ada posting parsial (semua dalam 1 transaksi). Risiko ganda: submit dua kali menghasilkan dua transaksi (tanpa hold guard/idempotensi).

### Rujukan & catatan review

TSD: [01-fund-collection.md](../finance/01-fund-collection.md). Selisih kode sekarang vs TSD 2026-12-07:

1. TSD 01 ditulis sebelum refaktor posting ke `app/shared/accounting` (periode, GL via `glinterface`, `accountinstance`, template `parameterjournal`). Bagian jurnal di TSD 01 perlu disegarkan dengan [H.1–H.8](#helper-bersama) di sini.
2. ⚠ `authstatus='P'`, `isposted='F'` **tidak pernah diubah** sesudah AUTHORIZED (`PH.1`) — sama dengan TSD 01 Catatan #2; sebaliknya dispatcher lain di grup ini menulis `'T'`. Masih terbuka (tak ada `UPDATE transaction.transaction SET authstatus` di jalur otorisasi).
3. ⚠ `fund_entity = 4` (Amil) → `gl_for_collection` hanya memetakan {1,2,3,5} (`SA/account_instance.py:32`, `:172-181`) → penghimpunan produk Amil selalu `PostingConfigError`.
4. ⚠ Lintas cabang (`product_branch_code ≠ branch_code`) memakai kode jurnal `'15'`; `docs/todos/2026-12-09-001-tutup-buku-backdate/parity-gl.md` (butir 4) mencatat akun RAK `1910101` tidak ada di COA dev → posting ditolak.
5. ⚠ Tipe `A`: FE tidak mengirim `asset_code` (TSD 01 #1) → `payment_acctno=''` (`:77`); sekarang `write_journal` menolak GL kosong (`H.8a`) sehingga gagal dengan pesan "Kode akun GL '…' tidak valid", bukan lagi jurnal berakun kosong seperti di TSD 01.
6. `H.14`/`H.15` berjalan di **koneksi pool terpisah** (bukan `conn` transaksi) — hanya membaca data yang sudah commit; aman, tetapi menahan 2 koneksi per dispatch.
7. ⚠ Nilai `parameterjournalitem` untuk kode `10`/`15` ada di DB, bukan di repo — dikonfirmasi hanya lewat laporan parity (SD002 0 selisih), tidak oleh dokumen ini.

---

<a id="penyaluran"></a>
## `penyaluran` — Penyaluran Dana (DD001)

| Aspek | Nilai |
|---|---|
| Dispatcher | `T/fund_distribution/service.py:243` → `create_fund_distribution` (`:74-240`); registry `AZ/service.py:116` |
| Layar / menu key | Penyaluran Dana · `finance.transactions.fund_distribution` (`menu-keys.ts:40`; `_ENTITY_MENU`, `BFF/monitoring.py:18`) |
| Approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | Limit `DD001` · posting `'DD001'` (`:124`) |
| `pass_authorizer` / hold guard | tidak / tidak ada |
| `result_entity_id` | `transactionid` |
| Batas transaksi | 1× `conn.transaction()` (`:95`); advisory lock shared |
| `payload` (`PenyaluranCreate`, `fund_distribution/schema.py:36-68`) | `actual_date`, `reference_no`, `description`, `paid_to`, `received_from`, `payment_type` ∈ {K,C,B,A}, `payment_account_no`, `asset_code`, `rate`, `currency_code`, **`fund_account_no`** (wajib), `product_branch_code`, `donor_id`, `sponsor_id`, `volunteer_id`, `items[]` {`product_id`, `account_no`, `ashnaf`, `amount`>0, `description`, `fund_entity`, `dist_item_account`, `distribution_category`; `budget_id`/`budget_code` diterima tapi tidak dipakai} |

### Pseudo-code

```python
req = PenyaluranCreate(**payload)
for item in req.items:                                              # validasi di dalam fungsi (sebelum transaksi)
    if item.fund_entity == 1 and item.ashnaf in ('L','',None): tolak(ValueError('Ashnaf wajib diisi untuk produk Zakat (fund_entity=1)'))
journal_code = '10' if req.product_branch_code == branch_code else '15'
async with conn.transaction():
    period = assert_posting_date_open(conn, actual_date)            # H.1
    batch_id = sql("H.12")                                          # description 'Penyaluran Dana'
    (payment_acctno, _, cash_code) = resolve_payment(...)           # H.14 (B/K) | H.15 (C) | asset_code (A) — sama dengan penghimpunan
    payment_gl/branch/name  = (A: asset_code, branch_code, None) else (H.3, H.2)
    transaction_no = f"KK-{year}-{branch_code}-{cash_code}-{nextval:07d}"
    journal_no     = f"DD001.{year}.{month:02d}.{nextval:07d}"
    sql("PY.1"); block_id = nextval(seq_journalblock); sql("H.10", tag='DD001')
    for item in items:                                              # kaki DEBET program/produk penyaluran
        gl   = sql("H.5", req.fund_account_no, item.account_no, item.ashnaf)   # GetDistributionInterface pada rekening SUMBER DANA
        info = sql("H.2", item.account_no)
        sql("PY.2"); sql("PY.3"); sql("PY.4")                       # saldo item.account_no BERKURANG
    sql("PY.5")                                                     # kaki KREDIT kas/bank (total)
    if payment_type != 'A': sql("PY.6"); sql("PY.7")                # saldo kas/bank BERKURANG
    write_journal(... 'DD001' ...)                                  # H.7, H.8
    sql("PY.8"); sql("H.11", changetype='I')
return transaction_id
```

### SQL berurutan

Pra-posting identik dengan penghimpunan: [H.1](#h1) → [H.12](#h12) (`description='Penyaluran Dana'`) → [H.14](#h14)/[H.15](#h15) → [H.3](#h3)/[H.2](#h2) → [H.9](#h9).

```sql
-- PY.1 (fund_distribution/service.py:118) INSERT transaction. authstatus='P', isposted='F'
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate,
  referenceno, description, inputer, transactioncode, channelcode,
  branchcode, authstatus, isposted, batchid, donorid,
  paidto, receivedfrom, amount, currencycode, rate,
  transactionno, channelaccountno, sponsorid, volunteerid)
VALUES ($1,$2,$3,$4,$5,$6,$7,'DD001',$8,$9,'P','F',$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20);
-- $1=transaction_id $2=actual_date $3=now(UTC naive) $4=actual_date $5=reference_no $6=description $7=UPPER(user_id)
-- $8=channel_code $9=branch_code $10=batch_id $11=donor_id $12=paid_to $13=received_from $14=Σ amount
-- $15=currency_code $16=rate $17=transaction_no $18=payment_acctno (asset_code bila A) $19=sponsor_id $20=volunteer_id
```
```sql
-- PY.2 (fund_distribution/service.py:152, per item) INSERT transactionitem — kaki DEBET
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'D',$5,$6,$7,'A',$8,$9,$10,$11,$12);
-- $9=item.account_no $10=account_name (H.2) $11=GL (H.5) $12=journal_code ; sisanya seperti PH.2
```
```sql
-- PY.3 (fund_distribution/service.py:163, per item) INSERT accounttransactionitem
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accounttitype, accountno, ashnaf,
  fundentity, distributionitemaccount, distributioncategory,
  fundaccountno, isupdatebalance)
VALUES ($1,'Z',$2,$3,$4,$5,$6,$7,'T');
-- $1=item_id $2=item.account_no $3=ashnaf bila fund_entity==1 else 'L' $4=fund_entity
-- $5=dist_item_account $6=distribution_category $7=req.fund_account_no
```
```sql
-- PY.4 (fund_distribution/service.py:175, per item) saldo item.account_no BERKURANG (tanpa cek kecukupan)
UPDATE transaction.financialaccount SET balance = COALESCE(balance,0) - $2 WHERE accountno = $1;
-- $1=item.account_no $2=item.amount
```
```sql
-- PY.5 (fund_distribution/service.py:189) INSERT transactionitem — kaki KREDIT kas/bank/aset (total)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'C',$5,$6,$7,$8,$9,$10,$11,$12,$13);
-- $8='G' bila tipe A selain itu 'A'; sisanya seperti PH.5
```
```sql
-- PY.6 (fund_distribution/service.py:201) INSERT accounttransactionitem kas/bank — hanya bila payment_type != 'A'
INSERT INTO transaction.accounttransactionitem (transactionitemid, accountno, isupdatebalance)
VALUES ($1,$2,'T');
```
```sql
-- PY.7 (fund_distribution/service.py:206) saldo kas/bank BERKURANG — hanya bila payment_type != 'A'
UPDATE transaction.financialaccount SET balance = COALESCE(balance,0) - $2 WHERE accountno = $1;
-- $1=payment_acctno $2=total
```
```sql
-- PY.8 (fund_distribution/service.py:227) tautkan nomor jurnal
UPDATE transaction.transaction SET journalno = $2 WHERE transactionid = $1;
```
Jurnal: [H.7](#h7) → [H.8](#h8) (`journal_type='DD001'`); history [H.11](#h11) (`service.py:232-238`). Bentuk dinamis: PY.2–PY.4 per item.

### Matriks tabel

Sama dengan penghimpunan, perbedaan: `glinterfaceidentifier` (SELECT, [H.5b/c](#h5)) menggantikan `glinterface` langsung; saldo **berkurang** (PY.4, PY.7); `accounttransactionitem.accounttitype='Z'`. Saldo `fund_account_no` **tidak** diubah.

### Kegagalan

Sama dengan penghimpunan, ditambah: ashnaf zakat kosong → `ValueError` (pesan asli, **sebelum** transaksi); identifier GL penyaluran tak ditemukan / jenis dana produk sumber tidak terdefinisi → `PostingConfigError`.

### Rujukan & catatan review

TSD: [02-fund-distribution.md](../finance/02-fund-distribution.md).

1. Bagian jurnal TSD 02 usang untuk alasan yang sama seperti TSD 01 (refaksi `shared/accounting`).
2. ⚠ Tidak ada cek saldo (PY.4/PY.7) → saldo bisa negatif (TSD 02 #6 masih berlaku).
3. ⚠ `authstatus='P'`/`isposted='F'` tidak berubah (TSD 02 #5 masih berlaku; `dwh.v_distribution` meneruskan apa adanya).
4. ⚠ `gl_for_distribution` memakai `fund_account_no` & `item.account_no` dari client tanpa validasi cabang (TSD 02 #10).
5. Validasi ashnaf hanya bila `fund_entity == 1` yang **dikirim client** (TSD 02 #8 masih berlaku).

---

<a id="uang_muka"></a>
## `uang_muka` — Penyerahan Uang Muka (CA)

| Aspek | Nilai |
|---|---|
| Dispatcher | `T/cash_advance/service.py:161` `create_from_payload` (`:161-355`); registry `AZ/service.py:143` |
| Layar / menu key | Uang Muka (Penyerahan) · `finance.transactions.cash_advance` (`menu-keys.ts:42`). **Tidak ada** di `_ENTITY_MENU` BFF (maker tak bisa melihat daftar pengajuannya, ⚠ TSD 07) |
| Approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | Limit `KK` (`AZ/service.py:580`) · posting `transactioncode='CA'` (`:260`) — ⚠ kode limit ≠ kode posting |
| `pass_authorizer` / hold guard | tidak / tidak ada |
| `result_entity_id` | `transactionid` |
| Batas transaksi | 1× `conn.transaction()` (`:189`). **Tidak** memanggil `assert_posting_date_open` → tanpa cek periode & tanpa advisory lock Tutup Buku |
| `payload` (dibaca dengan `payload[...]`/`.get`, **tanpa** pydantic di dispatcher) | `actual_date` (ISO), `employee_id` (int), `employee_name`, `cash_account_no`, `amount`, `reference_no`, `description`, `budget_id` (default 0), `real_memo_id` (default 0) |

> ⚠ **Dispatcher ini menulis ke objek/kolom yang tidak ada di DDL baseline** (rinci di Catatan review). Dokumen ini menyalin **perilaku kode apa adanya**;
> hampir pasti gagal di tahap awal bila skema DB mengikuti baseline. TSD 07 mencatat hal yang sama untuk DB dev.

### Pseudo-code

```python
actual_date = date.fromisoformat(payload['actual_date'])     # KeyError/ValueError bila salah
async with conn.transaction():                               # TANPA assert_posting_date_open
    # Langkah 1: akun uang muka pegawai (accountreceivabletype='C')
    acct = sql("UM.1", employee_id)                          # ⚠ employeeid varchar(20) vs param int
    if not acct:
        n = sql("UM.2")                                      # ⚠ sequence transaction.seq_accountno tidak ada di DDL
        acct = f"CA-{employee_id}-{n:05d}"
        sql("UM.3"); sql("UM.4")                             # INSERT financialaccount + accountreceivable (kolom ⚠)
    transaction_no = f"KK-{year}-{branch_code}-{cash_code}-{nextval:07d}"   # cash_code = sql("UM.5") atau 'KAS'
    journal_no     = f"KK001.{year}.{month:02d}.{nextval:07d}"              # hanya STRING; tidak ada jurnal dibuat
    sql("UM.6")                                              # INSERT transaction (authstatus='T', isposted=false)
    sql("UM.7"); sql("UM.8")                                 # item AR (debit) + ati
    ca_account = sql("UM.9")                                 # re-select cashaccount
    sql("UM.10"); sql("UM.11")                               # item kas (kredit) + ati
    if budget_id > 0:      sql("UM.12")                      # INSERT transactionbudget ⚠ relasi tak ada
    if real_memo_id > 0:   sql("UM.13")                      # INSERT cashadvancememoinfo ⚠ kolom memoid tak ada
return transaction_id          # TIDAK ada: batch, journalblock/journal/journalitem, UPDATE saldo, history
```

### SQL berurutan

```sql
-- UM.1 (cash_advance/service.py:191) cari akun uang muka pegawai
SELECT accountno FROM transaction.accountreceivable
WHERE employeeid = $1 AND accountreceivabletype = 'C' LIMIT 1;
-- $1=employee_id (int dari payload)
```
```sql
-- UM.2 (cash_advance/service.py:204) — hanya bila UM.1 kosong
SELECT nextval('transaction.seq_accountno');
```
```sql
-- UM.3 (cash_advance/service.py:210) — hanya bila UM.1 kosong
INSERT INTO transaction.financialaccount
(accountno, accountname, description, accounttype, isactive, createddate, createdby)
VALUES ($1, $2, $3, 'CA', true, $4, $5);
-- $1="CA-{employee_id}-{seq:05d}" $2="Cash Advance - {employee_name}" $3="Employee cash advance for {employee_name}" $4=now_naive $5=UPPER(user_id)
```
```sql
-- UM.4 (cash_advance/service.py:224) — hanya bila UM.1 kosong
INSERT INTO transaction.accountreceivable
(accountno, employeeid, accountreceivabletype, isactive, createddate, createdby)
VALUES ($1, $2, 'C', true, $3, $4);
-- $1=akun baru $2=employee_id $3=now_naive $4=UPPER(user_id)
```
```sql
-- UM.5 (cash_advance/service.py:239)
SELECT cashcode FROM transaction.cashaccount WHERE accountno = $1;   -- $1=cash_account_no ; kosong → 'KAS'
```
Penomoran: dua `nextval('transaction.seq_transactionnumber')` (nomor transaksi `:237`, nomor jurnal `:249`) + `nextval('transaction.seq_transaction')` (`:253`) — lihat [H.9](#h9).
```sql
-- UM.6 (cash_advance/service.py:254) INSERT transaction
INSERT INTO transaction.transaction
(transactionid, transactiondate, transactiontime, actualdate,
 referenceno, description, inputer, transactioncode, channelcode,
 branchcode, authstatus, isposted, journalno, amount, currencycode)
VALUES ($1, $2, $3, $4, $5, $6, $7, 'CA', '10', $8, 'T', false, $9, $10, 'IDR');
-- $1=transaction_id $2=now_naive.date() $3=now_naive.time() (⚠ time → kolom timestamp) $4=actual_date $5=reference_no
-- $6=description $7=UPPER(user_id) $8=branch_code $9=journal_no (string saja) $10=amount.
-- ⚠ transactionno TIDAK diisi (NULL); isposted=false literal
```
```sql
-- UM.7 (cash_advance/service.py:277) INSERT transactionitem — baris 1: akun uang muka pegawai
INSERT INTO transaction.transactionitem
(transactionitemid, transactionid, sequenceno, accountno, debitamount, creditamount)
VALUES ($1, $2, 1, $3, $4, 0);
-- $1=item_id_1 (nextval seq_transactionitem) $2=transaction_id $3=employee_ca_account $4=amount
-- ⚠ kolom sequenceno/accountno/debitamount/creditamount tidak ada di DDL baseline transactionitem
```
```sql
-- UM.8 (cash_advance/service.py:290) INSERT accounttransactionitem
INSERT INTO transaction.accounttransactionitem
(transactionitemid, accountno, accounttitype, cattype, amount, basecurrencyamount, exchangerate)
VALUES ($1, $2, 'C', 'D', $3, $3, 1.0);
-- ⚠ amount/basecurrencyamount/exchangerate tidak ada di DDL baseline
```
```sql
-- UM.9 (cash_advance/service.py:302)
SELECT accountno FROM transaction.cashaccount WHERE accountno = $1;   -- $1=cash_account_no
```
```sql
-- UM.10 (cash_advance/service.py:307) INSERT transactionitem — baris 2: kas
INSERT INTO transaction.transactionitem
(transactionitemid, transactionid, sequenceno, accountno, debitamount, creditamount)
VALUES ($1, $2, 2, $3, 0, $4);
-- $1=item_id_2 $3=ca_account $4=amount
```
```sql
-- UM.11 (cash_advance/service.py:319) INSERT accounttransactionitem (kas)
INSERT INTO transaction.accounttransactionitem
(transactionitemid, accountno, accounttitype, cattype, amount, basecurrencyamount, exchangerate)
VALUES ($1, $2, 'A', '', $3, $3, 1.0);
```
```sql
-- UM.12 (cash_advance/service.py:331) hanya bila budget_id > 0
INSERT INTO transaction.transactionbudget (transactionid, budgetid)
VALUES ($1, $2) ON CONFLICT DO NOTHING;
-- ⚠ relasi transaction.transactionbudget tidak ada di DDL baseline (yang ada: budgettransaction(transactionid, budgetid, transactionitemid, budgettranstype))
```
```sql
-- UM.13 (cash_advance/service.py:344) hanya bila real_memo_id > 0
INSERT INTO transaction.cashadvancememoinfo (transactionid, memoid)
VALUES ($1, $2) ON CONFLICT DO NOTHING;
-- ⚠ DDL baseline: kolom (transactionid, transactionitemid, realmemoid) — tidak ada memoid
```

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `accountreceivable` | ✓ | ✓* | | | UM.1, UM.4 |
| `financialaccount` | | ✓* | | | UM.3 |
| `cashaccount` | ✓ | | | | UM.5, UM.9 |
| `transaction` | | ✓ | | | UM.6 |
| `transactionitem` | | ✓* | | | UM.7, UM.10 |
| `accounttransactionitem` | | ✓* | | | UM.8, UM.11 |
| `transactionbudget` | | ✓* | | | UM.12 |
| `cashadvancememoinfo` | | ✓* | | | UM.13 |
| `journalblock`/`journal`/`journalitem`, `transactionbatch`, `transhistoryofchanges`, saldo `financialaccount` | – | – | – | – | **tidak disentuh** |

`*` = menulis kolom/relasi yang tidak ada di DDL baseline.

### Kegagalan

Hampir semua langkah punya risiko `asyncpg.PostgresError`/`DataError` bila skema = baseline → rollback → `PENDING` + pesan generik. Tidak ada validasi payload di dispatcher: `KeyError` bila `actual_date`/`employee_id`/`employee_name`/`cash_account_no`/`amount` hilang (pesan generik); `budget_id: null` eksplisit → `TypeError` pada `budget_id > 0`.
Bila skema ternyata cocok: tak ada risiko posting parsial (1 transaksi), tetapi hasilnya **tanpa jurnal & tanpa saldo** (lihat review #1).

### Rujukan & catatan review

TSD: [07-cash-advance.md](../finance/07-cash-advance.md) (bagian ① — Catatan review #1, #3, #6, #8, #9).

1. ⚠ **Ketidakcocokan skema (DDL baseline `ddl_all_schema.sql`)**: tidak ada sequence `transaction.seq_accountno`; `transactionitem` tidak punya `sequenceno/accountno/debitamount/creditamount`; `accounttransactionitem` tidak punya `amount/basecurrencyamount/exchangerate`; `financialaccount` tidak punya `description/accounttype/isactive/createddate/createdby`; `accountreceivable` tidak punya `isactive/createddate/createdby` dan `employeeid` bertipe `varchar(20)` (parameter `employee_id` int → `DataError` di UM.1); relasi `transactionbudget` tidak ada; `cashadvancememoinfo.memoid` tidak ada. TSD 07 (verifikasi dev 2026-12-07) menyimpulkan sama; **tidak diverifikasi ulang** terhadap DB hari ini.
2. ⚠ Bila pun berhasil, hasilnya tidak konsisten dengan dispatcher lain: **tidak ada jurnal, tidak ada update saldo AR/kas, tidak ada batch/history, `transactionno` NULL**. `parity-gl.md` (butir 6) mencatat "CA: tidak ada jalur posting di isf-app".
3. ⚠ `transactiontime` diisi `datetime.time` (`:264`) untuk kolom `timestamp` → `asyncpg` menolak `time` (periksa tipe kolom aktual). Pola sama muncul di LP.5, TI.5, GT.2.
4. ⚠ Tanpa `assert_posting_date_open`: transaksi bisa tercatat pada tanggal tertutup dan tidak mengambil advisory lock Tutup Buku.
5. ⚠ `authstatus='T'` langsung (tanpa melalui status pending) dan `isposted=false` (literal boolean ke kolom `varchar`; di DDL baseline `varchar(1)` → bila diterima Postgres menjadi `'false'` → `value too long`, atau tersimpan `'false'` bila kolom lebih lebar).
6. ⚠ Limit memakai kode `KK`, padahal `transactiontype` hanya memuat `CA/CAR/EAR/PEAR` (TSD 07 #6) — user dengan limit `KK` bisa melewati approver, tetapi ada tidaknya baris `KK` di `enterprise.limittransaksi` tidak diverifikasi.

---

<a id="uang_muka_pengembalian"></a>
## `uang_muka_pengembalian` — Pengembalian / LPJ Uang Muka (CAR)

| Aspek | Nilai |
|---|---|
| Dispatcher | `T/cash_advance_settlement/service.py:132` `create_from_payload` (`:132-340`); registry `AZ/service.py:145` |
| Layar / menu key | LPJ Uang Muka · `finance.transactions.cash_advance_lpj` (`menu-keys.ts:43`). Tidak ada di `_ENTITY_MENU` BFF |
| Approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | **Tidak ada limit** (selalu PENDING) · posting `'CAR'` (`:236`) |
| `pass_authorizer` / hold guard | tidak / tidak ada |
| `result_entity_id` | `transactionid` LPJ |
| Batas transaksi | 1× `conn.transaction()` (`:157`); advisory lock shared; **tidak ada `FOR UPDATE`** pada item uang muka yang dikembalikan |
| `payload` (tanpa pydantic di dispatcher) | `actual_date`, `ref_transaction_item_id` (item DEBIT AR uang muka asal), `ref_amount`, `amount`, `cash_account_no`, `reference_no`, `description`, `fund_entity` (default 4). Field `ref_transaction_no`, `employee_*`, `paid_to` ada di schema tetapi **tidak dibaca** dispatcher |

### Pseudo-code

```python
actual_date = to_posting_date(payload['actual_date'])
ref_item_id = int(payload['ref_transaction_item_id']); ref_amount = float(payload['ref_amount']); amount = float(payload['amount'])
async with conn.transaction():
    period = assert_posting_date_open(conn, actual_date)                          # H.1
    if round(ref_amount,2) != round(amount,2):
        tolak(ValueError('Nominal pengembalian harus sama dengan nominal uang muka (LPJ dengan rincian biaya belum didukung)'))
    ca_item = sql("LP.1", ref_item_id)
    if not ca_item:                              tolak(ValueError(f'CA item {ref_item_id} tidak ditemukan'))
    if ca_item.returntransactionitemid is not None: tolak(ValueError('Uang muka ini sudah memiliki pengembalian (LPJ)'))
    cash_acct = sql("LP.2", cash_account_no)     # ⚠ WHERE ca.cashaccountno = $1
    if not cash_acct:                            tolak(ValueError(f'Rekening kas {cash_account_no} tidak ditemukan'))
    employee_gl = sql("H.6", employee_accountno) # GLICASHADV
    cash_gl     = sql("H.3", cash_financial_accountno)
    emp_info = sql("H.2", employee_accountno); cash_info = sql("H.2", cash_financial_accountno)
    transaction_no = f"KK-{year}-{branch_code}-{cash_code}-{nextval:07d}"        # cash_code = cashcode or 'LAZ'
    journal_no     = f"CAR.{year}.{month:02d}.{nextval:07d}"
    sql("LP.3"); sql("H.10", tag='CAR')
    # kaki KREDIT: akun uang muka pegawai (piutang berkurang) memakai ref_amount dari CLIENT
    sql("LP.4"); sql("LP.5"); sql("LP.6")
    # kaki DEBET: kas
    sql("LP.7"); sql("LP.8"); sql("LP.9")
    write_journal(... journal_type='CAR', journal_code='10' ...)                  # H.7, H.8
    sql("LP.10")                                  # tandai item uang muka asal sudah dikembalikan
    sql("LP.11")                                  # cashadvancereturninfo
    sql("H.11", changetype='I')
return transaction_id
```

### SQL berurutan

Setelah [H.1](#h1):
```sql
-- LP.1 (cash_advance_settlement/service.py:170) item uang muka asal (DEBIT AR) — validasi ada & masih terbuka
SELECT ati.transactionitemid,
       ati.accountno AS employee_accountno,
       ati.returntransactionitemid,
       ti.transactionid AS ca_transactionid,
       t.transactionno AS ca_transactionno
FROM transaction.accounttransactionitem ati
JOIN transaction.transactionitem ti ON ti.transactionitemid = ati.transactionitemid
JOIN transaction.transaction t ON t.transactionid = ti.transactionid
WHERE ati.transactionitemid = $1
  AND ati.accounttitype = 'C'
  AND ati.cattype = 'D';
-- $1=ref_transaction_item_id. ⚠ tanpa FOR UPDATE; tidak membaca ti.amount; tidak memeriksa cabang/pegawai
```
```sql
-- LP.2 (cash_advance_settlement/service.py:196) rekening kas
SELECT ca.accountno, ca.cashcode,
       COALESCE(ca.accountinterface, ca.accountno) AS interface_accountno
FROM transaction.cashaccount ca
WHERE ca.cashaccountno = $1;
-- $1=cash_account_no. ⚠ kolom cashaccount.cashaccountno tidak ada di DDL baseline (kolom ada: accountno)
```
Kemudian [H.6](#h6) (GL uang muka), [H.3](#h3), [H.2](#h2)×2, [H.9](#h9) (dua `nextval seq_transactionnumber`, `:218`, `:222`).
```sql
-- LP.3 (cash_advance_settlement/service.py:230) INSERT transaction
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate,
  referenceno, description, inputer, transactioncode, channelcode,
  branchcode, authstatus, isposted, journalno, amount, currencycode,
  transactionno)
VALUES ($1,$2,$3,$4,$5,$6,$7,'CAR','10',$8,'T',false,$9,$10,'IDR',$11);
-- $1=transaction_id $2=actual_date $3=now_naive.time() (⚠ time→timestamp) $4=actual_date $5=reference_no
-- $6=desc (description atau "Pengembalian {ca_transactionno}") $7=UPPER(user_id) $8=branch_code $9=journal_no $10=amount $11=transaction_no
```
Lalu [H.10](#h10) `journalblock` tag `CAR` (`:244-249`).
```sql
-- LP.4 (cash_advance_settlement/service.py:253) INSERT transactionitem — KREDIT akun uang muka pegawai
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, accountcode, parameterjournalid)
VALUES ($1,$2,$3,'IDR','C',$4,1.0,$4,'A',$5,$6,$7,$8);
-- $1=car_item_id $2=transaction_id $3=emp_branch $4=ref_amount (CLIENT) $5=desc $6=employee_accountno $7=employee_gl $8='10'
```
```sql
-- LP.5 (cash_advance_settlement/service.py:263) INSERT accounttransactionitem
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accounttitype, accountno, cattype, fundentity, isupdatebalance)
VALUES ($1,'C',$2,'C',$3,'T');
-- $1=car_item_id $2=employee_accountno $3=fund_entity (default 4)
```
```sql
-- LP.6 (cash_advance_settlement/service.py:268) saldo akun uang muka pegawai BERKURANG
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) - $2 WHERE accountno = $1;
-- $1=employee_accountno $2=ref_amount
```
```sql
-- LP.7 (cash_advance_settlement/service.py:276) INSERT transactionitem — DEBET kas
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, accountcode, parameterjournalid)
VALUES ($1,$2,$3,'IDR','D',$4,1.0,$4,'A',$5,$6,$7,$8);
-- $3=cash_branch $4=amount $6=cash_financial_accountno $7=cash_gl $8='10'
```
```sql
-- LP.8 (cash_advance_settlement/service.py:285) INSERT accounttransactionitem kas
INSERT INTO transaction.accounttransactionitem (transactionitemid, accountno, isupdatebalance)
VALUES ($1,$2,'T');
```
```sql
-- LP.9 (cash_advance_settlement/service.py:290) saldo kas BERTAMBAH
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1;
-- $1=cash_financial_accountno $2=amount
```
Jurnal: [H.7](#h7) (`journal_code='10'`; `source_class_id`: `CAReturnTransactItem` untuk AR, `AccountTransactionItem` untuk kas) → [H.8](#h8) (`journal_type='CAR'`).
```sql
-- LP.10 (cash_advance_settlement/service.py:318) tandai item uang muka asal sudah dikembalikan
UPDATE transaction.accounttransactionitem SET returntransactionitemid = $2 WHERE transactionitemid = $1;
-- $1=ref_item_id $2=car_item_id.  ⚠ tidak ada "AND returntransactionitemid IS NULL" → tidak melindungi dari LPJ ganda paralel
```
```sql
-- LP.11 (cash_advance_settlement/service.py:325) hubungan sumber–pengembalian
INSERT INTO transaction.cashadvancereturninfo
 (sourcetransactionid, returntransactionid, branchcode, returnamount, reimburseamount)
VALUES ($1,$2,$3,$4,0);
-- $1=ca_transaction_id $2=transaction_id $3=branch_code $4=amount
```
Terakhir [H.11](#h11) (`:332-338`). Bentuk statis: 2 item (tidak ada loop).

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `accountingday` | ✓ | | | | H.1 |
| `accounttransactionitem` / `transactionitem` / `transaction` (item asal) | ✓ | | | | LP.1 |
| `cashaccount` | ✓ | | | | LP.2, H.3 |
| `accountreceivable`, `globalglinterface` | ✓ | | | | H.6 |
| `financialaccount` | ✓ | | ✓ | | H.2, LP.6, LP.9 |
| `transaction` | | ✓ | | | LP.3 |
| `transactionitem` | | ✓ | | | LP.4, LP.7 |
| `accounttransactionitem` | | ✓ | ✓ (`returntransactionitemid`) | | LP.5, LP.8, LP.10 |
| `journalblock` / `journal` / `journalitem` | | ✓ | | | H.10, H.8 |
| `cashadvancereturninfo` | | ✓ | | | LP.11 |
| `transhistoryofchanges` | | ✓ | | | H.11 |
| `transactionbatch` | – | – | – | – | tidak dipakai |

### Kegagalan

`ValueError` pesan asli: nominal tak sama, item tak ditemukan/sudah dikembalikan, rekening kas tak ditemukan, periode tertutup, `PostingConfigError`. ⚠ **LP.2 memakai kolom yang tidak ada di DDL baseline** → `asyncpg.UndefinedColumnError` → rollback → `PENDING` + pesan generik **pada setiap dispatch** (bila DB = baseline).

### Rujukan & catatan review

TSD: [07-cash-advance.md](../finance/07-cash-advance.md) (bagian ②, Catatan #2, #4).

1. ⚠ **LP.2 `cashaccountno`** — payload `cash_account_no` berisi `cashaccount.accountno` (FE LPJ memakai lookup `/cash-advance/lookup/cash-account`, `CashAdvanceLPJCreateView.vue:80-81`, yang mengembalikan `ca.accountno AS cash_account_no`, `cash_advance/service.py:415`); kolom `cashaccountno` tidak ada di DDL baseline. TSD 07 #2 mencatat hal sama untuk DB dev. Belum ada submission `uang_muka_pengembalian` yang pernah berhasil di dev (TSD 07).
2. Sudah berubah sejak TSD 07: dispatcher kini memakai `assert_posting_date_open`, GL dari `GlobalGLInterface`/`accountinterface`, dan menolak nominal tak sama (`ref_amount ≠ amount`) — TSD 07 #4(b) (tanpa validasi) **usang**; TSD 07 #4(c) (`fl_account` = nomor akun) usang karena `write_journal` memakai kode GL.
3. ⚠ `ref_amount` dipercaya dari client: LP.1 tidak membaca `ti.amount` item asal → LPJ bisa memposting nominal sembarang selama `ref_amount == amount` (kredit piutang pegawai + debit kas sebesar nilai itu). Tidak ada pengecekan cabang/pegawai item asal terhadap `branch_code`/`employee_id`.
4. ⚠ **Race LPJ ganda**: LP.1 tanpa `FOR UPDATE` dan LP.10 tanpa guard `IS NULL`; dua submission LPJ untuk uang muka yang sama yang berjalan paralel dapat sama-sama lolos dan memposting dua kali. Tanpa hold guard.
5. ⚠ `transactiontime = now_naive.time()` (LP.3) dan `isposted=false` (lihat [uang_muka](#uang_muka) review #3, #5).
6. `transactionbatch` tidak dipakai (`batchid` NULL).

---

<a id="transfer_antar_rekening"></a>
## `transfer_antar_rekening` — Transfer Antar Rekening (TI)

| Aspek | Nilai |
|---|---|
| Dispatcher | `T/inter_account_transfer/service.py:152` `create_from_payload` (`:152-325`); registry `AZ/service.py:148` |
| Layar / menu key | Transfer Antar Rekening · `finance.transactions.fund_transfer` (`menu-keys.ts:44`). Tidak ada di `_ENTITY_MENU` BFF |
| Approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | **Tidak ada limit** (selalu PENDING) · posting `'TI'` (`:235`) |
| `pass_authorizer` / hold guard | tidak / tidak ada |
| `result_entity_id` | `transactionid` |
| Batas transaksi | 1× `conn.transaction()` (`:174`); advisory lock shared; tanpa `FOR UPDATE` |
| `payload` (tanpa pydantic di dispatcher) | `actual_date`, `source_account_no`, `dest_account_no` (keduanya `cashaccount.accountno`), `amount`, `description`, `reference_no` |

### Pseudo-code

```python
actual_date = to_posting_date(payload['actual_date']); amount = float(payload['amount'])
async with conn.transaction():
    period = assert_posting_date_open(conn, actual_date)                 # H.1
    src = sql("TI.1", source_account_no);  if not src: tolak(ValueError(f'Rekening sumber {…} tidak ditemukan'))
    dst = sql("TI.2", dest_account_no);    if not dst: tolak(ValueError(f'Rekening tujuan {…} tidak ditemukan'))
    if src.accountno == dst.accountno: tolak(ValueError('Rekening sumber dan tujuan tidak boleh sama'))
    src_gl = sql("H.3", src); dst_gl = sql("H.3", dst); src_info = sql("H.2", src); dst_info = sql("H.2", dst)
    transaction_no = f"TI-{year}-{branch_code}-{src.cashcode or '000'}-{nextval:07d}"
    journal_no     = f"TI001.{year}.{month:02d}.{nextval:07d}"; journal_code = 'TI'
    sql("TI.3"); sql("H.10", tag='TI')
    sql("TI.4"); sql("TI.5"); sql("TI.6")        # KREDIT sumber, saldo −
    sql("TI.7"); sql("TI.8"); sql("TI.9")        # DEBET tujuan, saldo +
    write_journal(... journal_type='TI' ...)      # H.7, H.8
    sql("H.11", changetype='I')
return transaction_id
```

### SQL berurutan

Setelah [H.1](#h1):
```sql
-- TI.1 (inter_account_transfer/service.py:179) rekening sumber
SELECT ca.accountno,
       COALESCE(ca.cashcode, '000') AS cashcode,
       COALESCE(ca.accountinterface, ca.accountno) AS interface_accountno
FROM transaction.cashaccount ca
WHERE ca.accountno = $1;                       -- $1=source_account_no
```
```sql
-- TI.2 (inter_account_transfer/service.py:194) rekening tujuan
SELECT ca.accountno,
       COALESCE(ca.accountinterface, ca.accountno) AS interface_accountno
FROM transaction.cashaccount ca
WHERE ca.accountno = $1;                       -- $1=dest_account_no
```
Lalu [H.3](#h3)×2, [H.2](#h2)×2, [H.9](#h9) (`:218`, `:222`, `:228`).
```sql
-- TI.3 (inter_account_transfer/service.py:230) INSERT transaction
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate,
  referenceno, description, inputer, transactioncode, channelcode,
  branchcode, authstatus, isposted, journalno, amount, currencycode,
  transactionno)
VALUES ($1,$2,$3,$4,$5,$6,$7,'TI','10',$8,'T',false,$9,$10,'IDR',$11);
-- $2=actual_date $3=now_naive.time() (⚠) $4=actual_date $8=branch_code $9=journal_no $10=amount $11=transaction_no
```
[H.10](#h10) tag `TI` (`:243-248`).
```sql
-- TI.4 (inter_account_transfer/service.py:253) transactionitem — KREDIT sumber
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, accountcode, parameterjournalid)
VALUES ($1,$2,$3,'IDR','C',$4,1.0,$4,'A',$5,$6,$7,$8);
-- $3=src_branch $4=amount $5=description $6=src_financial_accountno $7=src_gl $8='TI'
```
```sql
-- TI.5 (inter_account_transfer/service.py:262) accounttransactionitem sumber
INSERT INTO transaction.accounttransactionitem (transactionitemid, accountno, isupdatebalance)
VALUES ($1,$2,'T');
```
```sql
-- TI.6 (inter_account_transfer/service.py:267) saldo sumber BERKURANG (tanpa cek kecukupan)
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) - $2 WHERE accountno = $1;
```
```sql
-- TI.7 (inter_account_transfer/service.py:275) transactionitem — DEBET tujuan
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, accountcode, parameterjournalid)
VALUES ($1,$2,$3,'IDR','D',$4,1.0,$4,'A',$5,$6,$7,$8);
-- $3=dst_branch $6=dst_financial_accountno $7=dst_gl $8='TI'
```
```sql
-- TI.8 (inter_account_transfer/service.py:284) accounttransactionitem tujuan
INSERT INTO transaction.accounttransactionitem (transactionitemid, accountno, isupdatebalance)
VALUES ($1,$2,'T');
```
```sql
-- TI.9 (inter_account_transfer/service.py:289) saldo tujuan BERTAMBAH
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1;
```
Jurnal: [H.7](#h7) (kode jurnal `TI`) → [H.8](#h8) (`journal_type='TI'`), [H.11](#h11) (`:317-322`). Bentuk statis: tepat 2 item.

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `accountingday` | ✓ | | | | H.1 |
| `cashaccount` | ✓ | | | | TI.1, TI.2, H.3 |
| `financialaccount` | ✓ | | ✓ | | H.2, TI.6, TI.9 |
| `transaction` | | ✓ | | | TI.3 |
| `transactionitem` | | ✓ | | | TI.4, TI.7 |
| `accounttransactionitem` | | ✓ | | | TI.5, TI.8 |
| `journalblock`/`journal`/`journalitem` | | ✓ | | | H.10, H.8 |
| `transhistoryofchanges` | | ✓ | | | H.11 |

### Kegagalan

`ValueError` (pesan asli): rekening tak ditemukan, sumber = tujuan, periode tertutup, `PostingConfigError` (GL/instance/parameter jurnal `TI`). `KeyError` (generik) bila payload tak lengkap. Tak ada posting parsial.

### Rujukan & catatan review

TSD: [04-inter-account-transfer.md](../finance/04-inter-account-transfer.md).

1. Bagian jurnal TSD 04 usang (refaktor shared accounting + cek periode).
2. ⚠ TSD 04 #1: `otorisasi.entity_config` dev tidak memuat `transfer_antar_rekening` → `save_and_submit` 400 sebelum dispatcher tercapai; **tidak diverifikasi ulang** di dokumen ini.
3. ⚠ Tidak ada validasi bahwa rekening sumber/tujuan milik `branch_code`/hak user (TSD 04 #5) — dispatcher hanya memeriksa keberadaan.
4. ⚠ Deadlock: `UPDATE` saldo sumber lalu tujuan tidak diurutkan menurut `accountno` (TSD 04 #8): dua transfer silang paralel dapat saling kunci → salah satu gagal (kembali `PENDING`).
5. ⚠ `transactiontime = now_naive.time()` dan `isposted=false` (lihat [uang_muka](#uang_muka) #3, #5).
6. `TI.1` memilih `COALESCE(ca.accountinterface, ca.accountno) AS interface_accountno` tetapi nilainya **tidak dipakai**; GL sebenarnya dari [H.3](#h3) (`accountinterface` tanpa fallback).

---

<a id="piutang"></a>
## `piutang` — Piutang Pinjam (EAR) / Bayar (PEAR)

| Aspek | Nilai |
|---|---|
| Dispatcher | `T/receivable/service.py:539` `create_from_payload` (`:539-554`) → `T/receivable/posting.py:311` `post_receivable` (`:311-565`); registry `AZ/service.py:151` |
| Layar / menu key | Piutang · `finance.transactions.receivable` (`menu-keys.ts:48`). Tidak ada di `_ENTITY_MENU` BFF (TSD 08 #1) |
| Approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | Limit `EAR` untuk Pinjam **dan** Bayar (`AZ/service.py:581`; `PEAR` tak dipetakan) · posting `tx_code` = `'EAR'` (`transaction_type='P'`) atau `'PEAR'` (`'B'`) |
| `pass_authorizer` / hold guard | tidak / tidak ada |
| `result_entity_id` | `transactionid` baru |
| Batas transaksi | 1× `conn.transaction()` (`service.py:553`); advisory lock shared. Edit: pembatalan transaksi lama (`cancel_receivable`) **di dalam transaksi yang sama** |
| `payload` (router `receivable/router.py:75-87` menyusun `data`) | `transaction_type` ('P'/'B'), `channel_type` ('C'/'G'), `cash_account_no`, `gl_account_code`, `debtor_id`, `debtor_type` ('E'/'X'), `debtor_code`, `debtor_name`, `amount`, `actual_date`, `reference_no`, `description`, `casher`, `fund_entity` (harus 4), `items=[{'amount'}]` (hanya untuk limit), `original_transaction_id` (edit) |

### Pseudo-code

```python
normalized = dict(payload); normalized['debtor_id'] = int(normalized['debtor_id'])   # KeyError bila tak ada
uid = require_actor(user_id); branch = (branch_code or '001')
async with conn.transaction():                                   # service.py:553 → post_receivable
    if fund_entity is not None and int(fund_entity) != 4: tolak(ValueError('fund_entity harus 4 (Dana Amil)'))
    tx_code = 'EAR' if transaction_type == 'P' else 'PEAR'        # validasi P/B, channel C/G, rekening wajib, amount > 0 → ValueError
    period = assert_posting_date_open(conn, actual_date)          # H.1  (tanggal BARU)
    if original_transaction_id:  cancel_receivable(conn, original_transaction_id, uid)   # PI.1–PI.8 (edit)
    batch_id, batch_date = sql("H.13")                            # batch harian 'Batch Transaksi Piutang'
    debtor = sql("PI.9", debtor_id, debtor_type)                  # view debtor_all; ambigu → ValueError
    ar_account_no, _ = ensure_ar_account(...)                     # PI.10/PI.11 (SELECT), bila belum ada & EAR: PI.12 + PI.13/PI.14; bila PEAR: tolak(ValueError('Rekening piutang belum dibuat. Buat transaksi Pinjam (EAR) terlebih dahulu.'))
    ar_gl_code = sql("H.6", ar_account_no)                        # GLIEMP / GLIEXTDEB
    counter = _resolve_counter_account(...)                       # C: PI.15 + H.3 ; G: PI.16
    transaction_no = f"{'KK' if EAR else 'KM'}-{batch_date.year}-{branch}-{cash_code}-{nextval:07d}"
    journal_no     = f"{tx_code}001.{year}.{month:02d}.{nextval:07d}"
    sql("PI.17"); sql("H.10", tag=tx_code)
    # leg 1: akun piutang (EAR → D, PEAR → C)
    sql("PI.18"); sql("PI.19"); sql("PI.20")
    # leg 2: lawan (EAR → C, PEAR → D)
    if channel_type == 'C': sql("PI.21"); sql("PI.22"); sql("PI.23")   # saldo kas/bank ±
    else:                   sql("PI.24")                                # item GL ('G'), tanpa ati, tanpa saldo
    write_journal(... journal_type=tx_code ...)                   # H.7, H.8 — tx_date=batch_date
    sql("H.11", changetype='I')
return transaction_id
```

### SQL berurutan

[H.1](#h1) lebih dulu. Bila `original_transaction_id` (edit) — `cancel_receivable` (`posting.py:152-235`):

```sql
-- PI.1 (receivable/posting.py:158) header transaksi lama (EAR/PEAR)
SELECT transactionid, transactionno, transactioncode, authstatus, isposted, journalno
FROM transaction.transaction
WHERE transactionid = $1 AND transactioncode IN ('EAR', 'PEAR');          -- $1=original_transaction_id
-- tidak ada → ValueError('Transaksi piutang … tidak ditemukan'); authstatus='C' → ValueError('… sudah dibatalkan')
```
```sql
-- PI.2 (receivable/posting.py:174) tanggal jurnal lama (bila journalno ada)
SELECT journal_date FROM transaction.journal WHERE journal_no = $1;
-- PI.3 (receivable/posting.py:178) fallback bila PI.2 kosong
SELECT actualdate FROM transaction.transaction WHERE transactionid = $1;
```
Lalu `assert_posting_date_open(conn, tanggal_lama)` ([H.1](#h1) lagi).
```sql
-- PI.4 (receivable/posting.py:184) item transaksi lama
SELECT ti.transactionitemid, ti.amount, ti.mutationtype, ati.accountno, ati.isupdatebalance
FROM transaction.transactionitem ti
JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
WHERE ti.transactionid = $1;
```
```sql
-- PI.5 (receivable/posting.py:198) balik saldo, per item dengan isupdatebalance='T'
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $1 WHERE accountno = $2;
-- $1 = −amount bila mutationtype='D', +amount bila 'C'; $2=ati.accountno
```
```sql
-- PI.6 (receivable/posting.py:207) hapus jurnal lama — bila journalno ada
DELETE FROM transaction.journalblock WHERE journal_no = $1;
DELETE FROM transaction.journalitem  WHERE fl_journal = $1;      -- PI.6b (:210)
DELETE FROM transaction.journal      WHERE journal_no = $1;      -- PI.6c (:213)
```
```sql
-- PI.7 (receivable/posting.py:217) tandai transaksi lama batal
UPDATE transaction.transaction
SET authstatus = 'C', authoperationmode = 'E', isposted = 'F'
WHERE transactionid = $1;
```
```sql
-- PI.8 (receivable/posting.py:226) history perubahan lama (changetype 'E') — nextval seq_transhistoryofchanges (:225)
INSERT INTO transaction.transhistoryofchanges
 (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1, $2, $3, $4, $5, 'E');
-- $2=id lama $3=transactionno lama $4=UPPER(actor) $5=now_naive
```
Baris `transactionitem`/`accounttransactionitem` lama **tidak dihapus**. Posting baru:

```sql
-- H.13 batch harian (receivable/posting.py:37, :55) — lihat Helper bersama
```
```sql
-- PI.9 (receivable/posting.py:240) debitur (bila debtor_type 'E'/'X'); PI.9b (:249) bila tipe tak diberikan
SELECT debtorid, debtorcode, debtorname, debtortype
FROM transaction.debtor_all
WHERE debtorid = $1 AND debtortype = $2 LIMIT 1;                   -- PI.9
SELECT debtorid, debtorcode, debtorname, debtortype
FROM transaction.debtor_all WHERE debtorid = $1 LIMIT 2;           -- PI.9b (>1 baris → ValueError 'ambigu')
```
```sql
-- PI.10 (receivable/posting.py:83) akun piutang karyawan (debtor_type 'E')
SELECT ar.accountno, COALESCE(NULLIF(fa.accountcode, ''), $4) AS ar_gl_code
FROM transaction.accountreceivable ar
LEFT JOIN transaction.financialaccount fa ON fa.accountno = ar.accountno
WHERE ar.accountreceivabletype = 'E' AND ar.employeeid = $1
  AND (fa.branchcode = $2 OR ar.accountno = $3)
LIMIT 1;
-- $1=str(debtor_code) $2=branch $3="AR.{branch}.IDR.{debtor_code}" $4='110201'
```
```sql
-- PI.11 (receivable/posting.py:100) akun piutang non-karyawan (selain 'E')
SELECT ar.accountno, COALESCE(NULLIF(fa.accountcode, ''), $2) AS ar_gl_code
FROM transaction.accountreceivable ar
LEFT JOIN transaction.financialaccount fa ON fa.accountno = ar.accountno
WHERE ar.accountreceivabletype = 'D' AND ar.debtorid = $1
LIMIT 1;                                                           -- $1=debtor_id $2='110201'
```
Bila PI.10/PI.11 kosong dan `tx_code='EAR'` (Pinjam pertama):
```sql
-- PI.12 (receivable/posting.py:120) akun keuangan baru
INSERT INTO transaction.financialaccount
 (accountno, accountname, branchcode, currencycode, financialaccounttype,
  status, balance, openingdate, accountcode)
VALUES ($1, $2, $3, 'IDR', 'R', 'A', 0, $4, $5);
-- $1="AR.{branch}.IDR.{debtor_code}" (E) | "EXT.AR.{debtor_id:07d}" (D)  $2=debtor_name[:50]  $3=branch  $4=batch_date  $5='110201'
-- PI.13 (receivable/posting.py:133) tipe E
INSERT INTO transaction.accountreceivable (accountno, accountreceivabletype, employeeid, debtorid)
VALUES ($1, 'E', $2, NULL);                                        -- $2=str(debtor_code)
-- PI.14 (receivable/posting.py:141) tipe D
INSERT INTO transaction.accountreceivable (accountno, accountreceivabletype, employeeid, debtorid)
VALUES ($1, 'D', NULL, $2);                                        -- $2=int(debtor_id)
```
Lalu [H.6](#h6) (GL piutang dari `GlobalGLInterface`; menimpa `ar_gl_code` sementara). Rekening lawan:
```sql
-- PI.15 (receivable/posting.py:274) channel_type 'C' — kas/bank, lalu H.3 (:290) untuk GL
SELECT ca.accountno,
       COALESCE(NULLIF(ca.accountinterface, ''), fa.accountcode, ca.accountno) AS gl_code,
       COALESCE(fa.accountname, ca.accountno) AS account_name,
       COALESCE(NULLIF(ca.cashcode, ''), 'KAS') AS cash_code
FROM transaction.cashaccount ca
LEFT JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.accountno = $1;                                           -- $1=cash_account_no (tidak ada → ValueError)
-- PI.16 (receivable/posting.py:294) channel_type 'G' — akun GL detail
SELECT account_code, COALESCE(account_name, account_code) AS account_name
FROM transaction.account
WHERE account_code = $1 AND is_detail = 'T' LIMIT 1;               -- $1=gl_account_code
```
Untuk `'C'` juga [H.2](#h2) (cabang rekening, `:380`). Penomoran [H.9](#h9) (`:388`, `:391`, `:398`).
```sql
-- PI.17 (receivable/posting.py:400) INSERT transaction. authstatus='T', isposted='T'
INSERT INTO transaction.transaction
 (transactionid, transactionno, transactioncode, transactiondate, transactiontime,
  actualdate, branchcode, inputer, channelcode, channelaccountno,
  receivedfrom, paidto, donorname, amount, currencycode, rate,
  referenceno, description, authstatus, isposted, batchid, journalno)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
        $11, $12, $13, $14, 'IDR', 1.0, $15, $16, 'T', 'T', $17, $18);
-- $1=transaction_id $2=transaction_no $3=tx_code $4=now_naive $5=now_naive $6=batch_date $7=branch $8=uid
-- $9=channel_type ('C'|'G') $10=cash_account_no | gl_account_code $11=received_from (EAR: casher; PEAR: debtor_name)
-- $12=paid_to (EAR: debtor_name; PEAR: casher) $13=debtor_name[:150] $14=amount $15=reference_no[:30]
-- $16=description[:100] $17=batch_id $18=journal_no
```
[H.10](#h10) tag = `tx_code` (`:428-436`).
```sql
-- PI.18 (receivable/posting.py:441) transactionitem — leg piutang (EAR→D, PEAR→C)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1, $2, $3, 'IDR', $4, $5, 1.0, $5, 'A', $6, $7, $8, $9, $10);
-- $4=ar_mutation $5=amount $7=ar_account_no $8=debtor_name[:100] $9=ar_gl_code (H.6) $10='10'
```
```sql
-- PI.19 (receivable/posting.py:458) accounttransactionitem leg piutang
INSERT INTO transaction.accounttransactionitem (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
VALUES ($1, $2, 'A', $3, 'T');                                     -- $3=4 (Dana Amil)
```
```sql
-- PI.20 (receivable/posting.py:466) saldo akun piutang (EAR +amount, PEAR −amount)
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $1 WHERE accountno = $2;
```
Leg lawan, `channel_type='C'`:
```sql
-- PI.21 (receivable/posting.py:486) transactionitem kas/bank (EAR→C, PEAR→D)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1, $2, $3, 'IDR', $4, $5, 1.0, $5, 'A', $6, $7, $8, $9, $10);
-- $3=counter_branch (cabang rekening) $7=counter.ref_account_no $8=account_name[:100] $9=counter.gl_code (H.3) $10='10'
-- PI.22 (receivable/posting.py:503) accounttransactionitem
INSERT INTO transaction.accounttransactionitem (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
VALUES ($1, $2, 'A', 0, 'T');
-- PI.23 (receivable/posting.py:510) saldo kas/bank (counter 'D' +amount, 'C' −amount)
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $1 WHERE accountno = $2;
```
Leg lawan, `channel_type='G'` (tanpa `accounttransactionitem`, tanpa update saldo):
```sql
-- PI.24 (receivable/posting.py:520) transactionitem item GL
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode,
  parameterjournalid, glnumber, glname)
VALUES ($1, $2, $3, 'IDR', $4, $5, 1.0, $5, 'G', $6, $7, $8, $7, $9, $7, $8);
-- $3=branch $7=gl_account_code $8=account_name[:100] $9='10'
```
Jurnal: [H.7](#h7) (kode `10`) → [H.8](#h8) (`journal_type=tx_code`, `tx_date=batch_date`); history [H.11](#h11) (`:553-563`).

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `transaction` | ✓ (lama) | ✓ | ✓ (`authstatus='C'`) | | PI.1, PI.17, PI.7 |
| `transactionitem` / `accounttransactionitem` | ✓ (lama) | ✓ | | | PI.4, PI.18–19, PI.21–22, PI.24 |
| `transactionbatch` | ✓ | ✓ | | | H.13 |
| `debtor_all` (view) | ✓ | | | | PI.9, PI.9b |
| `accountreceivable` | ✓ | ✓ (EAR pertama) | | | PI.10–11, PI.13–14 |
| `financialaccount` | ✓ | ✓ (EAR pertama) | ✓ | | PI.12, PI.5, PI.20, PI.23 |
| `cashaccount` / `account` | ✓ | | | | PI.15, PI.16 |
| `journal` | ✓ (lama) | ✓ | | ✓ (edit) | PI.2, H.8c, PI.6c |
| `journalblock` / `journalitem` | | ✓ | | ✓ (edit) | H.10, H.8d, PI.6, PI.6b |
| `transhistoryofchanges` | | ✓ (`'E'` lama + `'I'` baru) | | | PI.8, H.11 |

### Kegagalan

Semua `ValueError` (pesan asli): validasi tipe/channel/amount/`fund_entity`, debitur tak ada/ambigu, Bayar tanpa rekening piutang, rekening kas/GL tak ditemukan, transaksi lama tak ada/sudah batal, periode tertutup, `PostingConfigError`. `KeyError` bila `debtor_id`/`amount`/`actual_date` hilang (generik). Semua dalam satu transaksi → edit gagal = transaksi lama utuh.

### Rujukan & catatan review

TSD: [08-receivable.md](../finance/08-receivable.md) — skema piutang cocok DDL baseline (kecuali yang dicatat di bawah).

1. Kode sudah memakai posting bersama + cek periode; TSD 08 bagian jurnal perlu disegarkan dengan [H.7–H.8](#helper-bersama). `ar_gl_code` dari `ensure_ar_account` (`'110201'` / `fa.accountcode`) **ditimpa** oleh [H.6](#h6) (`posting.py:376`) — `transactionitem.accountcode` = GL `GlobalGLInterface`, sedangkan `financialaccount.accountcode` = `'110201'` (PI.12). ⚠ Bisa berbeda; verifikasi isi `globalglinterface`.
2. ⚠ `cancel_receivable` tanpa `FOR UPDATE` (TSD 08 #3): dua edit paralel atas transaksi yang sama sama-sama lolos cek `authstatus='C'` dan membalik saldo dua kali.
3. ⚠ `assert_posting_date_open` untuk tanggal baru dijalankan **sebelum** pembatalan; periode tanggal lama dicek lagi di PI.2/PI.3 — bila tanggal baru terbuka tetapi lama tertutup, seluruh edit ditolak (disengaja).
4. ⚠ Batch ([H.13](#h13)) tidak memfilter `isclosed`/`description`, select-then-insert tanpa lock → batch ganda untuk (tanggal, user, cabang) pada dispatch paralel.
5. ⚠ `ensure_ar_account` SELECT lalu INSERT tanpa lock; duplikat tertahan PK `accountno` (dispatch kedua gagal & bisa diulang).
6. ⚠ Edit tidak memeriksa dampak hilir (EAR yang sudah punya PEAR) maupun kecukupan saldo (TSD 08 #4).
7. ⚠ `transactiondate`/`transactiontime`= `now_naive` (UTC tanpa zona) sedangkan `actualdate=batch_date`. `isposted='T'` & `authstatus='T'` sejak awal (satu-satunya entity grup ini dengan `isposted='T'`).
8. ⚠ Kolom dipotong diam-diam: `reference_no[:30]`, `description[:100]`, `debtor_name[:150]`/`[:100]`, `uid[:20]`, `branch[:5]` (`posting.py:344-347`, `:419`, `:453`).

---

<a id="transaksi_umum"></a>
## `transaksi_umum` — Transaksi Umum (GT)

| Aspek | Nilai |
|---|---|
| Dispatcher | `T/general/service.py:131` `create_from_payload` (`:131-359`); registry `AZ/service.py:154` |
| Layar / menu key | Transaksi Umum · `finance.transactions.general` (`menu-keys.ts:45`; `_ENTITY_MENU`, `BFF/monitoring.py:26`) |
| Approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | **Tidak ada limit** (selalu PENDING) · posting `'GT'` (`:180`) |
| `pass_authorizer` / hold guard | tidak / tidak ada |
| `result_entity_id` | `transactionid` |
| Batas transaksi | 1× `conn.transaction()` (`:157`); advisory lock shared |
| `payload` (= `GeneralCreate.model_dump()` minus `inputer_id`/`branch_code`, `general/router.py:103-104`) | `actual_date`, `description`, `reference_no`, `items[]` berdiskriminator `item_type`: **G** {`account_code`,`account_name`,`mutation_type`,`amount`,`description`} · **B** {`account_no`,`account_name`,`mutation_type`,`amount`,`description`} · **C** {`product_account_no`,`product_name`,`donor_id`,`fund_entity`,`amount`,`description`} · **D** {`dist_account_no`,`dist_account_name`,`fund_account_no`,`ashnaf`,`fund_entity`,`mutation_type`,`amount`,`description`} |

### Pseudo-code

```python
actual_date = to_posting_date(payload['actual_date']); items = payload['items']
total_amount = Σ float(i['amount']) for i in items if i['mutation_type'] == 'D'     # ⚠ KeyError untuk item tipe C (tak punya mutation_type)
async with conn.transaction():
    period = assert_posting_date_open(conn, actual_date)                  # H.1
    transaction_no = f"GT-{year}-{branch_code}-{nextval:07d}"             # tanpa cash_code
    journal_no     = f"GT001.{year}.{month:02d}.{nextval:07d}"; journal_code = '10'
    transaction_id = nextval(seq_transaction)
    sql("GT.1"); block_id = nextval(seq_journalblock); sql("H.10", tag='GT')
    for item in items:
        item_id = nextval(seq_transactionitem)
        if item_type == 'G':    sql("GT.2")                                 # item GL; GL = account_code (divalidasi H.8a)
        elif item_type == 'B':  gl = sql("H.3", account_no); br = sql("H.2", account_no)
                                sql("GT.3"); sql("GT.4"); sql("GT.5")       # saldo: C → +amount, D → −amount
        elif item_type == 'C':  gl = sql("H.4", product_account_no, fund_entity); br = sql("H.2", …)
                                sql("GT.6"); sql("GT.7")                    # selalu KREDIT; saldo TIDAK diubah
        elif item_type == 'D':  gl = sql("H.5", fund_account_no, dist_account_no, ashnaf); br = sql("H.2", dist_account_no)
                                sql("GT.8"); sql("GT.9")                    # saldo TIDAK diubah
        else:                   tolak(ValueError(f"Unknown item_type: {item_type}"))
        posting_items += PostingItem(mutation=…, journal_code='10', gl, …)
    write_journal(... journal_type='GT' ...)                              # H.7, H.8
    sql("H.11", changetype='I')
return transaction_id
```

### SQL berurutan

[H.1](#h1) → [H.9](#h9) (`:162`, `:166`, `:173`).
```sql
-- GT.1 (general/service.py:175) INSERT transaction
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate,
  referenceno, description, inputer, transactioncode, channelcode,
  branchcode, authstatus, isposted, journalno, amount, currencycode,
  transactionno)
VALUES ($1,$2,$3,$4,$5,$6,$7,'GT','10',$8,'T',false,$9,$10,'IDR',$11);
-- $2=actual_date $3=now_naive.time() (⚠) $4=actual_date $8=branch_code $9=journal_no $10=total_amount (Σ item D) $11=transaction_no
```
[H.10](#h10) tag `GT` (`:188-193`). Per item (`nextval seq_transactionitem`, `:203`):
```sql
-- GT.2 (general/service.py:217) item_type 'G' — GL/ledger
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid,
  glnumber, glname)
VALUES ($1,$2,$3,'IDR',$4,$5,1.0,$5,'G',$6,$7,$8,$7,$9,$7,$8);
-- $3=branch_code $4=mutation_type $5=amount $6=item_desc $7=account_code (refaccountno=accountcode=glnumber) $8=account_name $9='10'
```
```sql
-- GT.3 (general/service.py:238) item_type 'B' — kas/bank
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,'IDR',$4,$5,1.0,$5,'A',$6,$7,$8,$9,$10);
-- $3=cabang rekening (H.2) $7=account_no $8=account_name $9=gl (H.3) $10='10'
-- GT.4 (general/service.py:250)
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
VALUES ($1, $2, 'A', 0, 'T');
-- GT.5 (general/service.py:259) ⚠ arah: Kredit (+), Debet (−) — kebalikan modul lain
UPDATE transaction.financialaccount SET balance = balance + $1 WHERE accountno = $2;
-- $1 = amount * (1 bila mutation_type='C' else −1)  $2=account_no   (tanpa COALESCE)
```
```sql
-- GT.6 (general/service.py:278) item_type 'C' — penghimpunan (selalu KREDIT)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,'IDR','C',$4,1.0,$4,'A',$5,$6,$7,$8,$9);
-- $3=cabang rekening produk (H.2) $5=item_desc $6=product_account_no $7=product_name $8=gl (H.4) $9='10'
-- GT.7 (general/service.py:289)
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance, donorid)
VALUES ($1, $2, 'D', $3, 'T', $4);                 -- $3=fund_entity $4=donor_id (default 0)
```
```sql
-- GT.8 (general/service.py:311) item_type 'D' — penyaluran
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,'IDR',$4,$5,1.0,$5,'A',$6,$7,$8,$9,$10);
-- $3=cabang dist_account (H.2) $4=mutation_type $7=dist_account_no $8=dist_account_name $9=gl (H.5) $10='10'
-- GT.9 (general/service.py:323)
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accountno, accounttitype, fundentity,
  isupdatebalance, ashnaf, distributionitemaccount, fundaccountno)
VALUES ($1, $2, 'Z', $3, 'T', $4, $5, $6);
-- $2=dist_account_no $3=fund_entity $4=ashnaf $5=dist_account_no $6=fund_account_no
```
Jurnal: [H.7](#h7) (kode `10`; `source_class_id`: `GLTransactionItem` G · `AccountTransactionItem` B · `DonorTransactionItem` C · `ZakahDistTransactItem` D) → [H.8](#h8) (`journal_type='GT'`) → [H.11](#h11) (`:351-357`). Bentuk dinamis: sub-blok per tipe item, urut `items[]`.

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `accountingday` | ✓ | | | | H.1 |
| `cashaccount`/`financialaccount` | ✓ | | ✓ (tipe B) | | H.3, H.2, GT.5 |
| `productaccount`/`product`/`glinterface`/`glinterfaceidentifier` | ✓ | | | | H.4, H.5 |
| `transaction` | | ✓ | | | GT.1 |
| `transactionitem` | | ✓ | | | GT.2, GT.3, GT.6, GT.8 |
| `accounttransactionitem` | | ✓ | | | GT.4, GT.7, GT.9 |
| `journalblock`/`journal`/`journalitem` | | ✓ | | | H.10, H.8 |
| `transhistoryofchanges` | | ✓ | | | H.11 |
| `transactionbatch` | – | – | – | – | tidak dipakai |

### Kegagalan

`ValueError`: item_type tak dikenal, periode tertutup, `PostingConfigError` (GL tak valid / instance tak ada / jurnal tidak seimbang). `KeyError` (generik) pada item tipe C (`total_amount`, lihat review #1) atau field wajib hilang.

### Rujukan & catatan review

TSD: [03-general-transaction.md](../finance/03-general-transaction.md).

1. ⚠ **`KeyError: 'mutation_type'`** pada item tipe C — `ItemPenghimpunan` tidak punya `mutation_type`, `model_dump()` tidak menghasilkannya, sedangkan `total_amount` (`:152-154`) membaca `i['mutation_type']` untuk **semua** item. GT berisi penghimpunan selalu gagal → `PENDING` + pesan generik (sama dengan TSD 03 #1; masih berlaku).
2. TSD 03 #12 (`fl_account` = nomor rekening) **usang**: `write_journal` kini memakai kode GL (`gl_for_cash_account`, `gl_for_collection`, `gl_for_distribution`), validasi akun detail, `accountinstance`, dan cek periode. Nomor baris di TSD 03 (`service.py:248-255` dll.) bergeser.
3. ⚠ Arah saldo kas/bank (GT.5): `C → +`, `D → −`, **kebalikan** TI.6/TI.9, AI, AE, PH, PY — TSD 03 #3 masih berlaku; perlu keputusan bisnis. GT.5 juga tanpa `COALESCE` (saldo NULL tetap NULL).
4. ⚠ Tipe C & D menulis `isupdatebalance='T'` tetapi tidak meng-UPDATE saldo produk/program (TSD 03 #4).
5. ⚠ `total_amount` = Σ kaki Debet saja (item C tidak dihitung) → header `amount` = total debit.
6. ⚠ `transactiontime = now_naive.time()` dan `isposted=false` (lihat [uang_muka](#uang_muka) #3, #5).
7. Validator pydantic `GeneralCreate.validate_items` (`general/schema.py:140-175`) hanya berjalan di endpoint submit; dispatcher **tidak** memvalidasi ulang keseimbangan (hanya `assert_balanced` di [H.8](#h8)).

---

<a id="amil_income"></a>
## `amil_income` — Penerimaan Amil (CI)

| Aspek | Nilai |
|---|---|
| Dispatcher | `T/amil_income/service.py:175` `create_from_payload` (`:175-375`); registry `AZ/service.py:157` |
| Layar / menu key | Penerimaan Amil · `finance.transactions.amil_income` (`menu-keys.ts:46`). Tidak ada di `_ENTITY_MENU` BFF |
| Approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | Limit `CI` (`AZ/service.py:582`, extractor `_sum_items_amount`) · posting `'CI'` (`:235`) |
| `pass_authorizer` / hold guard | tidak / tidak ada |
| `result_entity_id` | `transactionid` |
| Batas transaksi | 1× `conn.transaction()` (`:207`); advisory lock shared |
| `payload` (tanpa pydantic di dispatcher) | `actual_date`, `payment_type` (default 'B'; hanya menentukan `channelcode`), `description`, `reference_no`, `paid_to`, `received_from`, `bank_account_no` (**wajib**, rekening tujuan), `rate`, `items[]` {`account_code` (wajib, GL pendapatan), `account_name`, `amount`, `rate`, `currency_code`, `description`, opsional `cash_account_no` + `fund_account_no` (kaki sumber `C20`)} |

### Pseudo-code

```python
if not items:             tolak(ValueError('Minimal 1 item GL account wajib'))
if not dest_account_no:   tolak(ValueError('Rekening kas/bank tujuan (bank_account_no) wajib diisi'))
channel_code = 'P' if payment_type == 'K' else 'R'; total = Σ float(i.amount)
async with conn.transaction():
    period = assert_posting_date_open(conn, actual_date)                    # H.1
    dest    = sql("AI.1", dest_account_no)                                  # _resolve_account (nama, mata uang, cashcode)
    dest_gl = sql("H.3", dest_account_no); dest_branch = sql("H.2", dest_account_no).branch or branch_code
    voucher_code = sql("AI.2") or 'KM'
    transaction_no = f"{voucher_code}-{year}-{branch_code}-{cash_code}-{nextval:07d}"   # cash_code = dest.cash_code or dest_account_no
    journal_no     = f"CI001.{year}.{month:02d}.{nextval:07d}"
    sql("AI.3"); sql("H.10", tag='CI')
    for item in items:
        if not item.account_code: tolak(ValueError('Kode akun GL item wajib diisi'))
        sql("AI.4")                                                          # KREDIT GL pendapatan (item 'G', pjid '10')
        if item.cash_account_no:                                             # kaki sumber (C20)
            src = sql("AI.1", cash_account_no); src_gl = sql("H.3", …); src_branch = sql("H.2", …)
            fund_product_id = sql("AI.5", fund_account_no) if fund_account_no else None
            if not fund_product_id: tolak(ValueError('Rekening sumber dana (fund_account_no) wajib & valid untuk kas sumber …'))
            sql("AI.6"); sql("AI.7"); sql("AI.8")                            # KREDIT kas sumber, saldo −amount
    sql("AI.9"); sql("AI.10"); sql("AI.11")                                  # DEBET rekening tujuan (total), saldo +total
    write_journal(... journal_type='CI' ...)                                 # H.7 (kode '10' & 'C20'), H.8
    sql("H.11", changetype='I')
return transaction_id
```

### SQL berurutan

[H.1](#h1) lebih dulu.
```sql
-- AI.1 (amil_income/service.py:157) _resolve_account — dipanggil untuk tujuan & tiap kas sumber
SELECT COALESCE(NULLIF(ca.accountinterface, ''), fa.accountcode, '') AS gl_code,
       COALESCE(fa.accountname, '')   AS account_name,
       COALESCE(fa.currencycode, ca.accountcurrency, 'IDR') AS currency_code,
       COALESCE(NULLIF(ca.cashcode, ''), '') AS cash_code
FROM transaction.cashaccount ca
LEFT JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.accountno = $1;       -- tidak ada baris → dict kosong (gl_code='', account_name='')
-- ⚠ GL sebenarnya dari H.3 (gagal bila accountinterface kosong/ rekening tak ada)
```
Kemudian [H.3](#h3) (`:212`), [H.2](#h2) (`:213`).
```sql
-- AI.2 (amil_income/service.py:219) kode voucher
SELECT vouchercode FROM transaction.transactiontype WHERE transactioncode = 'CI';   -- kosong → 'KM'
```
[H.9](#h9) (`:222`, `:224`, `:228`).
```sql
-- AI.3 (amil_income/service.py:229) INSERT transaction. authstatus='T', isposted='F'
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate,
  referenceno, description, inputer, transactioncode, channelcode,
  branchcode, authstatus, isposted, journalno, amount, currencycode,
  transactionno, channelaccountno, paidto, receivedfrom, rate)
VALUES ($1,$2,$3,$4,$5,$6,$7,'CI',$8,$9,'T','F',$10,$11,$12,$13,$14,$15,$16,$17);
-- $1=transaction_id $2=now_naive (transactiondate) $3=now_naive $4=actual_date $5=reference_no $6=description
-- $7=UPPER(user_id) $8=channel_code ('P'|'R') $9=branch_code $10=journal_no $11=total_amount $12=currency (rekening tujuan)
-- $13=transaction_no $14=dest_account_no $15=paid_to or UPPER(user_id) $16=received_from $17=rate
```
[H.10](#h10) tag `CI` (`:244-249`). Per item (`nextval seq_transactionitem`, `:274`):
```sql
-- AI.4 (amil_income/service.py:276) transactionitem — KREDIT GL pendapatan
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode,
  parameterjournalid, glnumber, glname)
VALUES ($1,$2,$3,$4,'C',$5,$6,$7,'G',$8,$9,$10,$9,'10',$9,$10);
-- $3=branch_code $4=item_currency $5=amount $6=item_rate $7=amount*rate $8=item_desc $9=account_code $10=account_name
```
Bila item punya `cash_account_no` (kaki sumber `C20`):
```sql
-- AI.5 (amil_income/service.py:297) produk dari rekening sumber dana
SELECT productid FROM transaction.productaccount WHERE accountno = $1;   -- $1=fund_account_no
-- AI.6 (amil_income/service.py:307) transactionitem — KREDIT kas sumber, parameterjournalid 'C20'
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'C',$5,$6,$7,'A',$8,$9,$10,$11,'C20');
-- $3=src_branch $9=source_no $10=src.account_name $11=src_gl (H.3)
-- AI.7 (amil_income/service.py:317)
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accountno, accounttitype, fundentity,
  isupdatebalance, fundaccountno)
VALUES ($1, $2, 'A', 0, 'T', $3);                  -- $2=source_no $3=fund_account_no
-- AI.8 (amil_income/service.py:324) saldo kas sumber BERKURANG
UPDATE transaction.financialaccount SET balance = balance - $1 WHERE accountno = $2;
```
Rekening tujuan (setelah loop; `nextval` `:333`):
```sql
-- AI.9 (amil_income/service.py:335) transactionitem — DEBET rekening amil (total)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'D',$5,$6,$7,'A',$8,$9,$10,$11,'10');
-- $3=dest_branch $4=currency $5=total_amount $6=rate $7=total*rate $9=dest_account_no $10=dest.account_name $11=dest_gl
-- AI.10 (amil_income/service.py:345)
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
VALUES ($1, $2, 'A', 0, 'T');
-- AI.11 (amil_income/service.py:351) saldo rekening tujuan BERTAMBAH
UPDATE transaction.financialaccount SET balance = balance + $1 WHERE accountno = $2;   -- $1=total_amount $2=dest_account_no
```
Jurnal: [H.7](#h7) (kode `10` utk item GL & tujuan; `C20` utk kas sumber — kaki `R` memakai `product_id` hasil AI.5) → [H.8](#h8) (`journal_type='CI'`) → [H.11](#h11) (`:367-373`). Bentuk dinamis: AI.4 per item; AI.5–AI.8 hanya untuk item ber-`cash_account_no`.

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `cashaccount` / `financialaccount` | ✓ | | ✓ (saldo) | | AI.1, H.3, H.2, AI.8, AI.11 |
| `transactiontype` | ✓ | | | | AI.2 |
| `productaccount` | ✓ | | | | AI.5 |
| `transaction` | | ✓ | | | AI.3 |
| `transactionitem` | | ✓ | | | AI.4, AI.6, AI.9 |
| `accounttransactionitem` | | ✓ | | | AI.7, AI.10 |
| `journalblock`/`journal`/`journalitem` | | ✓ | | | H.10, H.8 |
| `transhistoryofchanges` | | ✓ | | | H.11 |

### Kegagalan

`ValueError`: items kosong, `bank_account_no` kosong, `account_code` item kosong, `fund_account_no` tidak valid untuk kas sumber, periode tertutup, rekening tak punya `accountinterface`, `PostingConfigError` (GL tak detail/ instance / parameter jurnal `C20` / jurnal tidak seimbang). `KeyError` (generik) bila `actual_date` hilang.

### Rujukan & catatan review

TSD: [05-amil-income.md](../finance/05-amil-income.md).

1. TSD 05 #2 (jurnal tidak seimbang untuk kaki `C20`) **usang**: `parity-gl.md` (butir 3) mencatat kaki `PDG_PORSI_AMIL` kini dibuat oleh template `C20` (hasil parity CI 115/115, 0 selisih) dan `fund_account_no` wajib untuk item kas sumber (AI.5). TSD 05 #3 (`lastitemno`) juga usang — `write_journal` mengisi `lastitemno = len(resolved)`.
2. ⚠ Isi `parameterjournalitem` untuk `C20` tidak ada di repo; akurasi bergantung data DB.
3. ⚠ `AI.1` mengembalikan data kosong bila rekening tak ada, tetapi [H.3](#h3) menolak lebih dulu → tidak ada lagi `fl_account=''` (TSD 05 #5 sebagian usang; validasi cabang/`isamilaccount` tetap tidak ada).
4. ⚠ `isposted='F'` sementara `journal.is_posted='T'`; `authuser`/`authdate` NULL (TSD 05 #9).
5. ⚠ Presisi: `float` Python → `numeric` (TSD 05 #7); `valuta_code` jurnal `IDR` bila mata uang item ≠ IDR (`H.7` hanya memakai `currencybase`).
6. Submit ganda dengan `reference_no` sama membentuk dua transaksi (tanpa hold guard, TSD 05 #13).

---

<a id="amil_expense"></a>
## `amil_expense` — Pengeluaran Amil (CO)

| Aspek | Nilai |
|---|---|
| Dispatcher | `T/amil_expense/service.py:182` `create_from_payload` (`:182-341`); registry `AZ/service.py:160` |
| Layar / menu key | Pengeluaran Amil · `finance.transactions.amil_expense` (`menu-keys.ts:47`). Tidak ada di `_ENTITY_MENU` BFF |
| Approver | `finance.monitoring.authorization` · `edit` |
| Limit / `transactioncode` | **Tidak ada limit** (selalu PENDING) · posting `'CO'` (`:242`) |
| `pass_authorizer` / hold guard | tidak / tidak ada |
| `result_entity_id` | `transactionid` |
| Batas transaksi | 1× `conn.transaction()` (`:214`); advisory lock shared |
| `payload` (tanpa pydantic di dispatcher) | `actual_date`, `payment_type` (default 'K'; hanya `channelcode`), `description`, `reference_no`, `paid_to`, `received_from` (default `UPPER(user_id)`), `bank_account_no` **atau** `petty_cash_account_no` (rekening pembayar, wajib), `rate`, `items[]` {`account_code` (GL beban), `account_name`, `amount`, `rate`, `currency_code`, `description`}. Data anggaran per item (`budget_*`) diterima schema tetapi **tidak dibaca** dispatcher |

### Pseudo-code

```python
if not items:           tolak(ValueError('Minimal 1 item GL account wajib'))
if not dest_account_no: tolak(ValueError('Rekening kas/bank pengeluaran wajib diisi'))
channel_code = 'P' if payment_type == 'K' else 'R'; total = Σ float(i.amount)
async with conn.transaction():
    period = assert_posting_date_open(conn, actual_date)                   # H.1
    dest = sql("AE.1", dest_account_no); dest_gl = sql("H.3", …); dest_branch = sql("H.2", …).branch or branch_code
    voucher_code = sql("AE.2") or 'KK'
    transaction_no = f"{voucher_code}-{year}-{branch_code}-{cash_code}-{nextval:07d}"
    journal_no     = f"CO001.{year}.{month:02d}.{nextval:07d}"
    sql("AE.3"); sql("H.10", tag='CO')
    for item in items:
        if not item.account_code: tolak(ValueError('Kode akun GL item wajib diisi'))
        sql("AE.4")                                                         # DEBET GL beban (item 'G', pjid '10')
    sql("AE.5"); sql("AE.6"); sql("AE.7")                                   # KREDIT rekening pembayar (total), saldo −total
    write_journal(... journal_type='CO' ...)                                # H.7, H.8
    sql("H.11", changetype='I')
return transaction_id
```

### SQL berurutan

[H.1](#h1) lebih dulu.
```sql
-- AE.1 (amil_expense/service.py:164) _resolve_account (rekening pembayar)
SELECT COALESCE(NULLIF(ca.accountinterface, ''), fa.accountcode, '') AS gl_code,
       COALESCE(fa.accountname, '')   AS account_name,
       COALESCE(fa.currencycode, ca.accountcurrency, 'IDR') AS currency_code,
       COALESCE(NULLIF(ca.cashcode, ''), '') AS cash_code
FROM transaction.cashaccount ca
LEFT JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.accountno = $1;                                       -- $1=dest_account_no
```
[H.3](#h3) (`:219`), [H.2](#h2) (`:220`).
```sql
-- AE.2 (amil_expense/service.py:226) kode voucher
SELECT vouchercode FROM transaction.transactiontype WHERE transactioncode = 'CO';   -- kosong → 'KK'
```
[H.9](#h9) (`:229`, `:231`, `:235`).
```sql
-- AE.3 (amil_expense/service.py:237) INSERT transaction. authstatus='T', isposted='F'
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate,
  referenceno, description, inputer, transactioncode, channelcode,
  branchcode, authstatus, isposted, journalno, amount, currencycode,
  transactionno, channelaccountno, paidto, receivedfrom, rate)
VALUES ($1,$2,$3,$4,$5,$6,$7,'CO',$8,$9,'T','F',$10,$11,$12,$13,$14,$15,$16,$17);
-- $2=now_naive $3=now_naive $4=actual_date $8=channel_code $9=branch_code $10=journal_no $11=total $12=currency
-- $13=transaction_no $14=dest_account_no $15=paid_to ('' bila kosong) $16=received_from or UPPER(user_id) $17=rate
```
[H.10](#h10) tag `CO` (`:251-256`). Per item:
```sql
-- AE.4 (amil_expense/service.py:283) transactionitem — DEBET GL beban
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode,
  parameterjournalid, glnumber, glname)
VALUES ($1,$2,$3,$4,'D',$5,$6,$7,'G',$8,$9,$10,$9,'10',$9,$10);
-- $3=branch_code $4=item_currency $5=amount $6=item_rate $7=amount*rate $8=item_desc $9=account_code $10=account_name
```
Setelah loop (`nextval seq_transactionitem` `:298`):
```sql
-- AE.5 (amil_expense/service.py:300) transactionitem — KREDIT rekening pembayar (total)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, rate, ekuivalenamount, transactionitemtype,
  description, refaccountno, refaccountname, accountcode, parameterjournalid)
VALUES ($1,$2,$3,$4,'C',$5,$6,$7,'A',$8,$9,$10,$11,'10');
-- $3=dest_branch $4=currency $5=total $6=rate $7=total*rate $9=dest_account_no $10=dest.account_name $11=dest_gl
-- AE.6 (amil_expense/service.py:310)
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accountno, accounttitype, fundentity, isupdatebalance)
VALUES ($1, $2, 'A', 0, 'T');
-- AE.7 (amil_expense/service.py:316) saldo rekening pembayar BERKURANG (tanpa cek kecukupan)
UPDATE transaction.financialaccount SET balance = balance - $1 WHERE accountno = $2;
```
Jurnal: [H.7](#h7) (kode `10`) → [H.8](#h8) (`journal_type='CO'`) → [H.11](#h11) (`:333-339`). Bentuk dinamis: AE.4 per item.

### Matriks tabel

| Tabel | S | I | U | D | Label |
|---|---|---|---|---|---|
| `cashaccount` / `financialaccount` | ✓ | | ✓ (saldo) | | AE.1, H.3, H.2, AE.7 |
| `transactiontype` | ✓ | | | | AE.2 |
| `transaction` | | ✓ | | | AE.3 |
| `transactionitem` | | ✓ | | | AE.4, AE.5 |
| `accounttransactionitem` | | ✓ | | | AE.6 |
| `journalblock`/`journal`/`journalitem` | | ✓ | | | H.10, H.8 |
| `transhistoryofchanges` | | ✓ | | | H.11 |
| `transactionbudget` / `budgettransaction` | – | – | – | – | **tidak ditulis** (anggaran tidak diposting) |

### Kegagalan

`ValueError`: items kosong, rekening pembayar kosong, `account_code` kosong, periode tertutup, rekening tak punya `accountinterface`, `PostingConfigError` (GL tak detail / instance / jurnal tak seimbang). `KeyError` (generik) bila `actual_date` hilang.

### Rujukan & catatan review

TSD: [06-amil-expense.md](../finance/06-amil-expense.md).

1. TSD 06 #7 (`fl_account=''` bila rekening tak ada) usang — [H.3](#h3) kini menolak; validasi bahwa `account_code` = akun beban amil (`310301`) tetap **tidak** ada.
2. ⚠ Tanpa mapping limit → selalu PENDING (TSD 06 #2).
3. ⚠ Data anggaran per item tidak diposting (TSD 06 #3); tidak ada INSERT ke tabel anggaran transaksi.
4. ⚠ Saldo bisa negatif (AE.7 tanpa cek; TSD 06 #4); `UPDATE` tanpa `COALESCE`.
5. ⚠ Semantik `paid_to`/`received_from` terbalik dibanding CI (TSD 06 #11).
6. ⚠ `isposted='F'` vs `journal.is_posted='T'`; `authuser`/`authdate` NULL (TSD 06 #10).

---

<a id="helper-bersama"></a>
## Helper bersama

Dipakai oleh banyak dispatcher di atas; didokumentasikan sekali. Semua SQL di dalam `conn.transaction()` milik dispatcher, kecuali H.14/H.15.

<a id="h1"></a>
### H.1 · `assert_posting_date_open(conn, tx_date)` — kalender & kunci Tutup Buku

Rujukan: `SA/period_guard.py:60-101`, `SA/close_lock.py:20-23`. Dipanggil oleh semua dispatcher grup ini **kecuali `uang_muka`**. Saklar darurat `ACCOUNTING_PERIOD_CHECK_ENABLED` (default true) hanya mematikan penolakan; kunci & pengambilan periode tetap jalan (`period_guard.py:83-84`).

```python
sql("H.1a")                                           # kunci shared; menunggu bila Tutup Buku memegang kunci exclusive
row = sql("H.1b", posting_datetime(tx_date))
if not settings.accounting_period_check_enabled: return info(row)    # tanpa penolakan
if not row: tolak(PeriodClosedError('Tanggal posting dd-mm-yyyy tidak tersedia pada periode akuntansi. Silakan tambahkan pada data periode akuntansi.'))
if row.periode_status.strip().upper() not in ('A','O'):
    tolak(PeriodClosedError('Tanggal posting … sudah ditutup (tutup buku/hari libur), tidak bisa melakukan transaksi.'))
active = sql("H.1c")                                  # hari aktif pertama (periode_status='A')
if isinstance(active, date) and tx_date < active: tolak(PeriodClosedError('… sudah ditutup …'))
return {fl_accountingyear, fl_accountingperiode, periode_code}       # → kolom periode pada journal (H.8c)
```
```sql
-- H.1a (shared/accounting/close_lock.py:23)
SELECT pg_advisory_xact_lock_shared(hashtext($1));     -- $1='isf:accounting_close'
-- H.1b (shared/accounting/period_guard.py:68)
SELECT periode_status, isworkday, periode_code, fl_accountingperiode, fl_accountingyear
FROM transaction.accountingday
WHERE datevalue = $1
ORDER BY fl_accountingyear, fl_accountingperiode, periode_code
LIMIT 1;                                               -- $1=tanggal 00:00
-- H.1c (shared/accounting/period_guard.py:93)
SELECT CAST(datevalue AS DATE)
FROM transaction.accountingday
WHERE periode_status = 'A'
ORDER BY datevalue
LIMIT 1;
```
Lock xact otomatis lepas saat commit/rollback. Tanggal `datetime` ditolak dengan `TypeError` (`:64-65`); semua dispatcher menormalkan via `to_posting_date`.

<a id="h2"></a>
### H.2 · `account_info(conn, accountno)`
```sql
-- H.2 (shared/accounting/account_instance.py:113)
SELECT branchcode, accountname, currencycode FROM transaction.financialaccount WHERE accountno = $1;
```
Tidak ada baris → `PostingConfigError('Rekening … tidak ditemukan')`. Hasil: cabang & nama rekening (`branch_code` kosong → pemanggil jatuh ke `branch_code` transaksi).

<a id="h3"></a>
### H.3 · `gl_for_cash_account(conn, accountno)` — GL kas/bank
```sql
-- H.3 (shared/accounting/account_instance.py:128)
SELECT NULLIF(TRIM(accountinterface), '') FROM transaction.cashaccount WHERE accountno = $1;
```
Kosong → `PostingConfigError('Akun GL (account interface) rekening kas/bank … belum diset')`.

<a id="h4"></a>
### H.4 · `gl_for_collection(conn, product_accountno, fund_entity)` — GL penghimpunan
`fund_entity` → interface: `{1: PHP_ZAKAT, 2: PHP_INFAQ, 3: PHP_WAKAF, 5: PHP_NONHALAL}` (`account_instance.py:32`); lainnya (termasuk 4) → `PostingConfigError('Jenis dana … tidak valid untuk penghimpunan rekening …')`.
```sql
-- H.4a (shared/accounting/account_instance.py:158) _product_of_account
SELECT pa.productid, p.productcode, p.fundcategory, p.programcategory, p.programtype
FROM transaction.productaccount pa
JOIN transaction.product p ON p.productid = pa.productid
WHERE pa.accountno = $1;                              -- tidak ada → PostingConfigError('Rekening produk … tidak ditemukan')
-- H.4b (shared/accounting/account_instance.py:139) gl_for_product_interface
SELECT NULLIF(TRIM(g.accountcode), '') AS accountcode, p.productcode
FROM transaction.product p
LEFT JOIN transaction.glinterface g
  ON g.productid = p.productid AND g.interfacecode = $2
WHERE p.productid = $1
ORDER BY g.interfaceid
LIMIT 1;                                              -- $1=productid $2=interface (PHP_*) ; kosong → PostingConfigError
```

<a id="h5"></a>
### H.5 · `gl_for_distribution(conn, fund_product_accountno, dist_product_accountno, ashnaf)` — GL penyaluran
Port `GetDistributionInterface` pada rekening sumber dana. Dua kali [H.4a](#h4) (rekening sumber dana & rekening program), lalu identifier, lalu [H.4b](#h4) pada produk sumber dana dengan `interfacecode` hasil identifier.
```python
fund_category = fund.fundcategory.upper();  fund_category = 'I' if fund_category == 'T' else fund_category
if fund_category == 'Z': row = sql("H.5b", fund_category, ashnaf, dist.programcategory, dist.programtype)
elif fund_category in ('I','W','A','N'): row = sql("H.5c", fund_category, dist.programcategory, dist.programtype)
else: tolak(PostingConfigError('Jenis dana produk sumber dana … tidak terdefinisi'))
if not row or not row.interfacecode: tolak(PostingConfigError('Identifier GL penyaluran tidak ditemukan (…)'))
return sql("H.4b", fund.productid, row.interfacecode)
```
```sql
-- H.5b (shared/accounting/account_instance.py:197) fundcategory 'Z'
SELECT interfacecode FROM transaction.glinterfaceidentifier
WHERE fundcategory = $1 AND ashnaf = $2 AND programcategory = $3
  AND programtype = $4 AND interfacetype = 'D'
ORDER BY identifier_id LIMIT 1;
-- H.5c (shared/accounting/account_instance.py:207) fundcategory I/W/A/N
SELECT interfacecode FROM transaction.glinterfaceidentifier
WHERE fundcategory = $1 AND programcategory = $2
  AND programtype = $3 AND interfacetype = 'D'
ORDER BY identifier_id LIMIT 1;
```

<a id="h6"></a>
### H.6 · `gl_for_receivable(conn, accountno)` — GL piutang / uang muka
Peta: `E→GLIEMP`, `D→GLIEXTDEB`, `C→GLICASHADV`, `P→GLIDISTCASHADV` (`account_instance.py:35-40`); tipe tak dikenal → `PostingConfigError('Jenis rekening piutang … tidak dikenali')`.
```sql
-- H.6a (shared/accounting/account_instance.py:240)
SELECT accountreceivabletype FROM transaction.accountreceivable WHERE accountno = $1;
-- H.6b (shared/accounting/account_instance.py:229) gl_for_global_interface
SELECT NULLIF(TRIM(accountcode), '') FROM transaction.globalglinterface WHERE glinterfacecode = $1;
```
Kosong → `PostingConfigError('Global GL interface … belum diset')`.

<a id="h7"></a>
### H.7 · `build_lines(conn, posting_items, tx_branch_code)` — template `parameterjournal`
Rujukan: `SA/account_instance.py:273-401`. Per `PostingItem`, ambil template menurut `journal_code` (`'10'`, `'15'`, `'TI'`, `'C20'`, di-cache per panggilan), lalu bentuk kaki jurnal:
```sql
-- H.7 (shared/accounting/account_instance.py:277) load_journal_template
SELECT i.parameterjournalitemid, i.accountbase, i.accountcode, i.branchbase,
       i.basesign, i.currencybase, i.amountbase, i.ratebase, i.description,
       i.issendjournaldescription
FROM transaction.parameterjournalitem i
JOIN transaction.parameterjournal p ON p.parameterjournalid = i.parameterjournalid
WHERE p.journalcode = $1
ORDER BY i.parameterjournalitemid;                   -- kosong → PostingConfigError('Parameter jurnal … tidak ditemukan')
```
```python
for t in template:                                   # AccountBase: T (kode GL item / extra[code]) · P (kode tetap) · R (GL interface produk → H.4b) · lain → PostingConfigError
    branch   = tx_branch_code if t.branchbase=='T' else '001' if t.branchbase=='M' else item.branch_code
    currency = 'IDR' if t.currencybase=='I' else item.currency_code
    side     = MNEMONICS[(item.mutation_type, t.basesign)]      # (D,P)→D (D,N)→C (C,P)→C (C,N)→D
    value    = Amount | EkuivAmount | Amil/PHP(+Ekuiv)Amount (butuh percentage_of_amil) | RAKAmount (butuh transaction_amount) | lain → PostingConfigError
```
⚠ Isi `parameterjournal(item)` ada di DB. Konfirmasi parity: `docs/todos/2026-12-09-001-tutup-buku-backdate/parity-gl.md` (SD002/SDMULTI/DD001/GT/TI/CO/CI/EAR/PEAR/CAR — 0 selisih terhadap data legacy dev); kode `15`/`C10`/`C15` tidak pernah dipakai di data dev.

<a id="h8"></a>
### H.8 · `write_journal(...)` — header & item jurnal
Rujukan: `SA/journal_writer.py:76-119`, `SA/account_instance.py:406-496`.
```python
resolved = resolve_lines(conn, lines, default_branch)     # H.8a + H.8b
assert_balanced(resolved)                                 # Σdebit = Σkredit (toleransi 0.05), juga ekuivalen; else PostingConfigError('Jurnal tidak seimbang (debit … ≠ kredit …)')
sql("H.8c")                                               # INSERT journal (journal_state 'C' bila seimbang per cabang+valuta, else 'I')
for no, ln in enumerate(resolved, 1): sql("H.8d")         # INSERT journalitem per baris
```
```sql
-- H.8a (shared/accounting/account_instance.py:422) validasi akun GL detail
SELECT account_code FROM transaction.account
WHERE account_code = ANY(CAST($1 AS TEXT[])) AND is_detail = 'T';
-- kode tak ada → PostingConfigError("Kode akun GL '…' tidak valid / bukan akun detail")
-- H.8b (shared/accounting/account_instance.py:435) accountinstance per (GL, cabang, valuta)
SELECT ai.account_code, ai.branch_code, ai.currency_code, ai.accountinstance_id
FROM transaction.accountinstance ai
JOIN unnest(CAST($1 AS TEXT[]), CAST($2 AS TEXT[]), CAST($3 AS TEXT[]))
     AS k(account_code, branch_code, currency_code)
  ON ai.account_code = k.account_code
 AND ai.branch_code = k.branch_code
 AND ai.currency_code = k.currency_code
ORDER BY ai.accountinstance_id;
-- tidak ada → PostingConfigError('Account instance untuk (GL, cabang, valuta) tidak tersedia') — instance TIDAK dibuat otomatis
-- H.8c (shared/accounting/journal_writer.py:102)
INSERT INTO transaction.journal
 (journal_no, journal_type, journal_date, journal_date_posting,
  transaction_date, description, userid_create, userid_posting,
  is_posted, status, journal_state, branch_code,
  source_app, source_app_class, source_app_ref, lastitemno,
  periode_code, fl_accountingperiode, fl_accountingyear)
VALUES ($1,$2,$3,$3,$3,$4,$5,$6,'T','C',$7,$8,$9,$10,$11,$12,$13,$14,$15);
-- $1=journal_no $2=journal_type (SD001/DD001/CAR/TI/EAR|PEAR/GT/CI/CO) $3=tanggal 00:00 (journal_date=posting=transaction_date)
-- $4=description[:200] $5=UPPER(user_id)[:20] $6=userid_posting (=userid) $7=journal_state ('C'|'I') $8=branch_code
-- $9='CORE' $10='Transaction' $11=str(transaction_id) $12=len(resolved) $13..$15=periode_code, fl_accountingperiode, fl_accountingyear (H.1)
-- H.8d (shared/accounting/journal_writer.py:55) per baris
INSERT INTO transaction.journalitem
 (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit,
  description, branch_code, valuta_code, journalitemtype, journalitemstatus,
  kode_kurs, nilai_kurs, accountinstance_id, subaccountcode, subaccountname,
  additionaldescription, userid_create, userid_posting, datecreate, dateposting,
  id_journalblock, source_class_id, source_key_id)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,'P',$10,$11,$12,$13,$14,$15,$16,$16,$17,$17,$18,$19,$20);
-- $1=journal_no $2=urutan 1..n $3=GL $4=debit $5=kredit $6=description[:200] $7=cabang $8=valuta $9='V' $10='BOOKING'
-- $11=nilai_kurs (1 bila IDR) $12=accountinstance_id $13=subaccountcode (no rekening) $14=subaccountname $15=additionaldescription
-- $16=userid[:20] $17=now (UTC naive) $18=id_journalblock $19=source_class_id $20=source_key_id (= transactionitemid)
```
Nominal jurnal diambil dari `Decimal(str(float))` — lihat [Temuan lintas](#temuan-lintas) #8.

<a id="h9"></a>
### H.9 · Penomoran (sequence)

| Fungsi | SQL | Dipakai |
|---|---|---|
| Nomor transaksi & nomor jurnal (2× per transaksi) | `SELECT nextval('transaction.seq_transactionnumber')` | semua |
| `transactionid` | `SELECT nextval('transaction.seq_transaction')` | semua |
| `transactionitemid` | `SELECT nextval('transaction.seq_transactionitem')` | semua (1× per item) |
| `id_journalblock` | `SELECT nextval('transaction.seq_journalblock')` | semua kecuali `uang_muka` |
| `historyid` | `SELECT nextval('transaction.seq_transhistoryofchanges')` | semua kecuali `uang_muka` |
| `batchid` | `SELECT nextval('transaction.seq_transactionbatch')` | `penghimpunan`, `penyaluran`, `piutang` |
| nomor akun uang muka | `SELECT nextval('transaction.seq_accountno')` | `uang_muka` (⚠ sequence tidak ada di DDL baseline) |

Format nomor: `penghimpunan` `KM-{thn}-{cabang}-{cashcode}-{7 digit}` · `penyaluran`/`uang_muka`/`uang_muka_pengembalian` `KK-…` · `transfer` `TI-{thn}-{cabang}-{cashcode}-…` · `transaksi_umum` `GT-{thn}-{cabang}-{7 digit}` · `amil_*` `{vouchercode}-…` · `piutang` `KK` (EAR)/`KM` (PEAR). Nomor jurnal: `{kode}.{thn}.{bulan 2 digit}.{7 digit}` (`SD001`, `DD001`, `KK001`*, `CAR`, `TI001`, `EAR001`/`PEAR001`, `GT001`, `CI001`, `CO001`). Satu sequence (`seq_transactionnumber`) dipakai untuk nomor transaksi **dan** jurnal → nomor loncat 2.

<a id="h10"></a>
### H.10 · `journalblock`
```sql
-- H.10 (mis. fund_collection/service.py:142; juga fund_distribution:136, cash_advance_settlement:244, inter_account_transfer:243,
--       receivable/posting.py:428, general:188, amil_income:244, amil_expense:251)
INSERT INTO transaction.journalblock
 (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1,'Transaction',$2,$3,'CORE',<tag>);
-- $1=block_id $2=transaction_id $3=journal_no ; <tag>: 'SD001' | 'DD001' | 'CAR' | 'TI' | $4=tx_code (EAR|PEAR) | 'GT' | 'CI' | 'CO'
```
`uang_muka` tidak membuat `journalblock`.

<a id="h11"></a>
### H.11 · `transhistoryofchanges` (riwayat 'I')
```sql
-- H.11 (mis. fund_collection/service.py:237; tiap dispatcher memiliki salinan identik)
INSERT INTO transaction.transhistoryofchanges
 (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1,$2,$3,$4,$5,'I');
-- $1=hist_id $2=transaction_id $3=transaction_no $4=UPPER(user_id) $5=now (UTC naive)
```
`uang_muka` tidak menulis riwayat. `piutang` edit menulis juga `'E'` untuk transaksi lama (PI.8).

<a id="h12"></a>
### H.12 · Batch harian (`penghimpunan`, `penyaluran`)
Rujukan: `T/fund_collection/service.py:22-40`; salinan `T/fund_distribution/service.py:16-34` (hanya `description` berbeda).
```sql
-- H.12a (fund_collection/service.py:25)
SELECT batchid FROM transaction.transactionbatch
WHERE DATE(batchdate) = $1 AND UPPER(inputer) = $2 AND branchcode = $3
ORDER BY batchid DESC LIMIT 1;                        -- $1=actual_date $2=UPPER(user_id) $3=branch_code ; ada → pakai
-- H.12b (fund_collection/service.py:33) hanya bila H.12a kosong
SELECT nextval('transaction.seq_transactionbatch');
-- H.12c (fund_collection/service.py:35)
INSERT INTO transaction.transactionbatch
 (batchid, batchdate, description, inputer, branchcode, isclosed, isposted)
VALUES ($1, $2, 'Penghimpunan Dana', $3, $4, 'F', 'F');   -- penyaluran: 'Penyaluran Dana'
```
Tidak memfilter `isclosed`/`description`; select-then-insert tanpa lock.

<a id="h13"></a>
### H.13 · Batch harian (`piutang`)
Rujukan: `T/receivable/posting.py:27-64`. Sama dengan H.12 kecuali kondisi tanggal `CAST(batchdate AS DATE) = $1`, `description='Batch Transaksi Piutang'`, dan `batchdate` baris yang ada dikembalikan sebagai `batch_date` (dipakai untuk `actualdate`, nomor, dan tanggal jurnal).
```sql
-- H.13a (receivable/posting.py:37)
SELECT batchid, batchdate FROM transaction.transactionbatch
WHERE CAST(batchdate AS DATE) = $1 AND UPPER(inputer) = $2 AND branchcode = $3
ORDER BY batchid DESC LIMIT 1;
-- H.13b (receivable/posting.py:54)  SELECT nextval('transaction.seq_transactionbatch');
-- H.13c (receivable/posting.py:55)
INSERT INTO transaction.transactionbatch
 (batchid, batchdate, description, inputer, branchcode, isclosed, isposted)
VALUES ($1, $2, 'Batch Transaksi Piutang', $3, $4, 'F', 'F');
```

<a id="h14"></a>
### H.14 · `get_cashaccount(account_no)` (pembayaran tipe B/K)
```sql
-- H.14 (fund_distribution/repo.py:179) — via fetch_one TANPA conn → koneksi pool terpisah dari transaksi dispatcher
SELECT ca.accountno, ca.accountinterface, ca.cashaccounttype,
       ca.cashcode, fa.currencycode, fa.branchcode
FROM transaction.cashaccount ca
JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.accountno = $1;
```
<a id="h15"></a>
### H.15 · `get_branch_cash(branch, currency)` (pembayaran tipe C)
```sql
-- H.15 (fund_distribution/repo.py:190) — koneksi pool terpisah
SELECT ca.accountno, ca.accountinterface
FROM transaction.cashaccount ca
JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.cashaccounttype = 'R' AND fa.branchcode = $1
  AND fa.currencycode = $2
LIMIT 1;                                             -- $1=branch_code $2=currency_code
```
`penghimpunan` dan `penyaluran` mengimpor keduanya dari `fund_distribution/repo.py` (`fund_collection/service.py:5`).

---

<a id="temuan-lintas"></a>
## Temuan lintas entity

Status ⚠ = dari pembacaan kode + DDL baseline; **belum** diuji E2E, DB dev/prod tidak di-query oleh dokumen ini.

| # | Entity | Temuan | Rujukan |
|---|---|---|---|
| 1 | `uang_muka` | Menulis kolom/objek yang tidak ada di DDL baseline; tidak membuat jurnal/saldo/batch/history; tanpa cek periode | `cash_advance/service.py:204-353` |
| 2 | `uang_muka_pengembalian` | `WHERE ca.cashaccountno = $1` — kolom tak ada di DDL baseline → setiap dispatch gagal | `cash_advance_settlement/service.py:196-202` |
| 3 | `uang_muka_pengembalian` | `ref_amount` dari client dipercaya (tidak dibaca dari item asal); race LPJ ganda (tanpa `FOR UPDATE`, UPDATE tanpa guard `IS NULL`) | `:170-185`, `:251-271`, `:318-321` |
| 4 | `transaksi_umum` | `KeyError: 'mutation_type'` untuk item tipe C pada `total_amount` | `general/service.py:152-154` |
| 5 | `transaksi_umum` | Arah saldo kas/bank terbalik dibanding entity lain; tipe C/D tidak menggerakkan saldo | `general/service.py:257-263` |
| 6 | TI/GT/CAR/CA | `transactiontime` diisi `datetime.time` untuk kolom `timestamp` (DDL baseline); `isposted=false` literal boolean ke `varchar(1)` | `inter_account_transfer:236`, `general:181`, `cash_advance_settlement:237`, `cash_advance:264` |
| 7 | `penghimpunan`, `penyaluran` | `authstatus='P'`/`isposted='F'` tak pernah diperbarui; entity lain `'T'` | `fund_collection:128`, `fund_distribution:124` |
| 8 | semua | Nominal diproses sebagai `float` Python lalu `Decimal(str(float))` → derau presisi bila nilai tak eksak (mis. `0.1+0.2`) masuk `journalitem`; `ekuivalenamount`/`rate` bertipe `double precision` | PH.2–PH.5, `SA/journal_writer.py` |
| 9 | semua kecuali LPJ/TI | Tanpa cek kecukupan saldo (saldo bisa negatif); tanpa validasi kepemilikan cabang rekening atas `branch_code` | PY.4/PY.7, TI.6, AE.7 |
| 10 | semua | Tanpa hold guard/idempotensi: dua submission identik → dua transaksi | `AZ/service.py:223-252` |
| 11 | `penghimpunan`/`penyaluran` | Lintas cabang (kode jurnal `15`) bergantung akun RAK `1910101` yang tidak ada di COA dev | `parity-gl.md` butir 4 |
| 12 | `penghimpunan` | `fund_entity=4` (Amil) tak dapat diposting (`gl_for_collection`) | `SA/account_instance.py:32,172-181` |
| 13 | `TI`, `piutang` | Urutan `UPDATE` saldo tidak terurut → potensi deadlock antar transaksi paralel; `piutang` edit tanpa `FOR UPDATE` | TI.6/TI.9, PI.1 |
| 14 | semua | Crash proses setelah commit dispatcher dan sebelum `finalize_authorized` → `PROCESSING` + `PERLU_CEK_MANUAL` (posting sudah terjadi); tidak ada penanda idempotensi di tabel bisnis | `AZ/service.py:397-421` |
| 15 | doc | TSD [01](../finance/01-fund-collection.md)–[08](../finance/08-receivable.md) (2026-12-07) mendahului refaktor `app/shared/accounting` (cek periode, GL via `glinterface`/`accountinterface`, `accountinstance`, template `parameterjournal`); butir yang usang ditandai di tiap Catatan review di atas | – |
