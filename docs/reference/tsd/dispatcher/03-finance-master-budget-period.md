# Katalog SQL Dispatcher Otorisasi — Grup 03: Finance Master · Anggaran · Periode Akuntansi · Tutup Buku

| Item | Nilai |
|---|---|
| Dokumen | Katalog SQL dispatcher (`otorisasi.submission` → tabel target) · portal **Zakat** · grup `finance-master-budget-period` |
| Versi / tanggal | 1.0 / 2026-12-21 |
| Sumber kode | Branch `dev` per tanggal dokumen. Setiap SQL disalin dari kode dan diberi rujukan `file:baris` (path relatif ke `apps_zakat/api-python/app/modules/finance/` kecuali disebut lain) |
| `entity_type` dalam grup | `bank`, `budget_owner`, `coa`, `cash_branch`, `petty_cash`, `budget_import`, `budget`, `budget_update`, `budget_delete`, `accounting_year_create`, `accounting_day_update`, `accounting_close_day`, `accounting_backdate` (13) |
| Registry | `monitoring/authorization/service.py:_register_defaults()` — `bank` :117, `budget_owner` :119, `budget_import` :163, `budget` :165, `budget_update` :166, `budget_delete` :168, `accounting_year_create` :196, `accounting_day_update` :197, `accounting_close_day` :200, `accounting_backdate` :201, `coa` :204, `cash_branch` :208, `petty_cash` :209 |
| Mesin di sekitar dispatcher | **Tidak diulang** di sini: klaim `claim_dispatch`, `execute_dispatch`, finalisasi, revert ke `PENDING`, sweeper → lihat [00-authorization.md](../finance/00-authorization.md) ([B3](../finance/00-authorization.md#cell-b3) save-and-submit/limit/hold, [B5](../finance/00-authorization.md#cell-b5) approve, [B6](../finance/00-authorization.md#cell-b6) dispatch, [B8](../finance/00-authorization.md#cell-b8) sweeper) |

> Dokumen ini **tidak untuk dieksekusi**. Pseudo-code hanya notasi alur keputusan; SQL adalah salinan dari kode (bind `$n`).
> Notasi mengikuti [`TSD_sample.md`](../../TSD_sample.md) dan [`finance/README.md`](../finance/README.md#cara-membaca): `sql("X.n", …)` = jalankan blok SQL berlabel; `tolak(…)` = lempar exception (⇒ `execute_dispatch` me-revert submission ke `PENDING` + `dispatch_error`); ⚠ = perlu verifikasi ke skema/data.

## Fakta umum yang berlaku untuk seluruh entity di grup ini

| Fakta | Nilai | Sumber |
|---|---|---|
| Panggilan dispatcher | `dispatcher(payload=…, user_id=<submitted_by (maker)>, branch_code=<cabang submission>)`; **tidak ada** `authorized_by` (tak satu pun entity grup ini memakai `pass_authorizer`) | `monitoring/authorization/service.py:424-460` |
| Limit / `transactioncode` | **Tidak ada** entity grup ini di `ENTITY_TRANSACTION_CODE` (`service.py:573-582`) ⇒ `nilai_limit = 0` ⇒ **tidak pernah bypass**, selalu `PENDING` → approve manual → `PROCESSING` → dispatcher via BackgroundTask | `service.py:701-722` |
| Hold guard (`_HOLD_GUARD_PROVIDERS`, `service.py:223-253`) | Ada untuk: `budget_update`, `budget_delete`, `accounting_year_create`, `accounting_day_update`, `accounting_close_day`, `accounting_backdate`, `coa`, `cash_branch`, `petty_cash`. **Tidak ada** untuk: `bank`, `budget_owner`, `budget_import`, `budget` | `service.py:223-253` |
| Batas transaksi default | `shared/db.py:transaction()` = satu koneksi pool + `conn.transaction()` (rollback bila exception). Pool `command_timeout=15` dtk kecuali statement memberi `timeout=` eksplisit (hanya modul Tutup Buku, `HEAVY_TIMEOUT=600`) | `app/shared/db.py:100-111`, `:28` |
| `result_entity_id` | Kolom integer. Entity PK-varchar (`bank`, `coa`, `cash_branch`, `petty_cash`) mengembalikan `None` ⇒ kolom kosong ⇒ penanda selesai dicatat lewat `dispatched_at` | per entity |
| Approver | Entity yang **tidak** ada di `_ENTITY_APPROVER_MENU` (BFF `monitoring.py:73-94`) di-approve oleh pemegang `finance.monitoring.authorization` aksi `edit`; entity periode/tutup buku punya menu approver sendiri (lihat tiap bagian) | `bff-api/app/modules/finance/monitoring.py:73-94, 226-253` |

## Daftar isi

| `entity_type` | Anchor | Fungsi bisnis | Tabel target utama | TSD terkait |
|---|---|---|---|---|
| `bank` | [#bank](#bank) | Master rekening bank | `transaction.financialaccount`, `transaction.cashaccount` | [12-master-data](../finance/12-master-data.md) (B5.1–B5.3) |
| `budget_owner` | [#budget_owner](#budget_owner) | Master pemilik anggaran (hierarki) | `transaction.budgetowner`, `transaction.budgetownerhierarchy` | [12-master-data](../finance/12-master-data.md) (B5.5–B5.7) |
| `coa` | [#coa](#coa) | Master COA (akun + hierarki + instance) | `transaction.account`, `accounthierarchy`, `accountinstance` | [12-master-data](../finance/12-master-data.md) — **usang** (B5.8) |
| `cash_branch` | [#cash_branch](#cash_branch) | Master Kas Besar/Cabang (`'R'`) | `transaction.financialaccount`, `cashaccount` | [12-master-data](../finance/12-master-data.md) — **usang** |
| `petty_cash` | [#petty_cash](#petty_cash) | Master Kas Kecil (`'P'`) | `transaction.financialaccount`, `cashaccount` | [12-master-data](../finance/12-master-data.md) — **usang** (B5.4 tulis langsung) |
| `budget_import` | [#budget_import](#budget_import) | Import anggaran dari Excel | `transaction.budgetitem`, `transaction.budget` | [13-budget](../finance/13-budget.md) (B5.1–B5.4) |
| `budget` | [#budget](#budget) | Tambah anggaran tunggal | `budgetitem`, `budget` | [13-budget](../finance/13-budget.md) |
| `budget_update` | [#budget_update](#budget_update) | Edit anggaran tunggal | `budget`, `budgetitem` | [13-budget](../finance/13-budget.md) (B5.5) |
| `budget_delete` | [#budget_delete](#budget_delete) | Hapus anggaran + anak bulanan | `transaction.budget` | [13-budget](../finance/13-budget.md) (B5.6) |
| `accounting_year_create` | [#accounting_year_create](#accounting_year_create) | Buat tahun akuntansi (kalender) | `accountingyear`, `accountingperiode`, `accountingday`, `budgetperiod` | — (belum ada TSD) |
| `accounting_day_update` | [#accounting_day_update](#accounting_day_update) | Tandai hari libur/kerja | `transaction.accountingday` | — |
| `accounting_close_day` | [#accounting_close_day](#accounting_close_day) | Tutup Buku harian (chunk bulanan) | `dailybalance`, `accountinstance`, `snapshot_accountinstance`, `accountingday/periode/year`, `accounting_close_run` | — |
| `accounting_backdate` | [#accounting_backdate](#accounting_backdate) | BackDate (buka kembali hari) | idem (DELETE `dailybalance`) | — |
| *(helper)* | [#helper-bersama](#helper-bersama) | `cash_authz.dispatch`, snapshot/SetActiveDay, precheck, run log | – | – |

---

<a id="bank"></a>
## bank — Master Rekening Bank

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `create_from_payload(payload, user_id, branch_code)` — `master/bank/service.py:302-437` (`action` = `create` \| `edit` \| `delete`, default `create`, `:305`) |
| Layar & menu key | Master → Bank (`BankCreateView.vue`, `BankListView.vue`), `finance.bank` (`menu-keys.ts:9`); BFF `_ENTITY_MENU['bank']='finance.bank'` (`monitoring.py:25`), aksi menu dari `payload.action` (create→tambah, edit→edit, delete→hapus, `monitoring.py:154-173`). `bank` ada di `_MASTER_ACCOUNT_ENTITIES` ⇒ `POST /submission/` (DRAFT langsung) ditolak 400 `DIRECT_SUBMISSION_DISABLED` (`monitoring.py:464-475`) — hanya `save-and-submit` |
| Menu approver | Tidak ada di `_ENTITY_APPROVER_MENU` ⇒ `finance.monitoring.authorization:edit` |
| Limit / `transactioncode` | Tidak ada ⇒ selalu `PENDING` |
| `pass_authorizer` | Tidak |
| Hold guard | **Tidak ada** (`bank` tak ada di `_HOLD_GUARD_PROVIDERS`). Pengaman: `FOR UPDATE` di dispatcher (edit/delete) |
| `result_entity_id` | `None` untuk ketiga aksi (`:355, :410, :434`) — PK `accountno` varchar |
| Batas transaksi | Satu `async with transaction()` (`:304`) mencakup seluruh isi fungsi ⇒ `financialaccount` + `cashaccount` atomik. Lock: `SELECT … FOR UPDATE OF ca, fa` (edit/delete, `:285`). Tidak ada advisory lock; `create` bergantung pada sequence `seq_bankcash` |
| Payload dibaca | create: `bank_code`, `account_name`, `currency_code` (default `IDR`), `opening_date` (`YYYY-MM-DD`), `bank_account_no`, `account_interface`, `cash_code`, `product_id`, `is_amil_account` (bool), `branch_code` (opsional, harus = cabang submission). edit: sama + `account_no` (wajib, `KeyError` bila hilang). delete: `account_no`. Semua key diakses `payload.get()` tanpa kanonisasi/whitelist |

### Pseudo-code

```python
def dispatch_bank(payload, user_id, branch_code):
    with db.begin():                                         # :304
        action = payload.get('action', 'create')
        assert_payload_branch(payload, branch_code)          # :295-299  → tolak 'Cabang rekening tidak sesuai…'
        if action == 'create':
            seq = sql("BK.1")                                # nextval('seq_bankcash')
            account_no = f"BANK{seq:04d}"
            bank = sql("BK.2", bank_code=payload.bank_code)  # bankshortname
            bank_name = bank.bankshortname or payload.bank_code
            is_amil = 'T' if payload.is_amil_account else 'F'
            sql("BK.3", ...)                                 # INSERT financialaccount (type 'C', status 'A', balance 0)
            sql("BK.4", ...)                                 # INSERT cashaccount (type 'A', isreconaccount 'F')
        elif action == 'edit':
            account_no = payload['account_no']               # KeyError bila kosong
            lock_bank_account(account_no, branch_code)       # sql("BK.5"); tolak bila bukan 'A' / cabang beda
            bank = sql("BK.2", ...)
            sql("BK.6", ...)                                 # UPDATE financialaccount
            sql("BK.7", ...)                                 # UPDATE cashaccount
        elif action == 'delete':
            account_no = payload['account_no']
            lock_bank_account(account_no, branch_code)       # sql("BK.5")
            if sql("BK.8"): tolak('Rekening bank … sudah memiliki transaksi …')   # accounttransactionitem
            sql("BK.9")                                      # DELETE cashaccount
            sql("BK.10")                                     # DELETE financialaccount
        else:
            tolak(f'Unknown action: {action}')
    return None
```

### SQL (berurutan per aksi)

```sql
-- BK.1 (master/bank/service.py:309) create — nomor rekening
SELECT nextval('seq_bankcash') AS seq;

-- BK.2 (master/bank/service.py:313-317, edit :361-365) nama singkat bank
SELECT bankshortname FROM transaction.bank WHERE bankcode = $1;          -- $1 = payload.bank_code

-- BK.3 (master/bank/service.py:322-335) create — INSERT financialaccount
INSERT INTO transaction.financialaccount
    (accountno, accountname, branchcode, currencycode,
     financialaccounttype, status, balance, openingdate)
VALUES ($1, $2, $3, $4, 'C', 'A', 0, $5);
-- $1 = 'BANK'||lpad(seq,4,'0') · $2 = account_name · $3 = branch_code SUBMISSION · $4 = currency_code (default 'IDR') · $5 = opening_date (date | NULL)

-- BK.4 (master/bank/service.py:337-354) create — INSERT cashaccount
INSERT INTO transaction.cashaccount
    (accountno, bankname, bankaccountno, accountcurrency, cashaccounttype,
     bankcode, accountinterface, cashcode, productid, isamilaccount, isreconaccount)
VALUES ($1, $2, $3, $4, 'A', $5, $6, $7, $8, $9, 'F');
-- $2 = bankshortname (atau bank_code) · $3 = bank_account_no · $4 = currency_code · $5 = bank_code
-- $6 = account_interface · $7 = cash_code|NULL · $8 = product_id|NULL · $9 = 'T'|'F' (is_amil_account)

-- BK.5 (master/bank/service.py:282-288) edit & delete — validasi jenis rekening + kunci baris
SELECT ca.accountno, fa.branchcode FROM transaction.cashaccount ca
JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.accountno = $1 AND ca.cashaccounttype = 'A' FOR UPDATE OF ca, fa;
-- baris kosong ATAU TRIM(branchcode) <> branch_code submission → ValueError "Rekening bank '…' tidak ditemukan" (:291-292)

-- BK.6 (master/bank/service.py:369-384) edit — UPDATE financialaccount
UPDATE transaction.financialaccount SET
    accountname  = $1,
    branchcode   = $2,
    currencycode = $3,
    openingdate  = $4
WHERE accountno = $5;
-- $2 = branch_code submission (sama dengan nilai terkunci) · $4 = opening_date|NULL

-- BK.7 (master/bank/service.py:386-409) edit — UPDATE cashaccount
UPDATE transaction.cashaccount SET
    bankname         = $1,
    bankaccountno    = $2,
    accountcurrency  = $3,
    bankcode         = $4,
    accountinterface = $5,
    cashcode         = $6,
    productid        = $7,
    isamilaccount    = $8
WHERE accountno = $9 AND cashaccounttype = 'A';

-- BK.8 (master/bank/service.py:415-419) delete — cek pemakaian
SELECT 1 AS used FROM transaction.accounttransactionitem WHERE accountno = $1 LIMIT 1;

-- BK.9 (master/bank/service.py:424-428) delete
DELETE FROM transaction.cashaccount WHERE accountno = $1 AND cashaccounttype = 'A';

-- BK.10 (master/bank/service.py:429-433) delete
DELETE FROM transaction.financialaccount WHERE accountno = $1;
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `transaction.bank` | BK.2 | | | |
| `transaction.financialaccount` | BK.5 | BK.3 | BK.6 | BK.10 |
| `transaction.cashaccount` | BK.5 | BK.4 | BK.7 | BK.9 |
| `transaction.accounttransactionitem` | BK.8 | | | |
| sequence `seq_bankcash` | BK.1 (nextval) | | | |

### Kegagalan

| Kondisi | Exception | Akibat |
|---|---|---|
| `action` tak dikenal | `ValueError('Unknown action: …')` (`:437`) | rollback; `PENDING` + `dispatch_error` |
| `payload['account_no']` hilang (edit/delete) | `KeyError` (`:358, :413`) | idem |
| Cabang payload ≠ cabang submission | `ValueError` (`:299`) | idem |
| Rekening bukan tipe `'A'` / cabang lain | `ValueError` (`:292`) | idem |
| Rekening sudah dipakai transaksi (delete) | `ValueError` (`:421-423`) | idem |
| Pelanggaran PK saat INSERT | `asyncpg.UniqueViolationError` | idem |

Risiko posting ganda/parsial: **tidak ada** — satu transaksi DB; dispatch ulang pada `create` akan membuat rekening **baru** (nomor sequence berikutnya) bila submission pernah sukses tetapi status tidak sempat final; mitigasi ada di mesin (klaim `dispatch_started_at`/`dispatched_at`, [00#cell-b6](../finance/00-authorization.md#cell-b6)).

### Rujukan & Catatan review

- TSD: [12-master-data.md](../finance/12-master-data.md) Cell B5.1 (create), B5.2 (edit), B5.3 (delete).
- ⚠ **Nomor baris di TSD 12 sudah bergeser** (mis. dispatcher bank kini `service.py:302-437`); isi alur tidak berubah.
- Pengecekan integritas **hanya** `accounttransactionitem` untuk delete; tidak memeriksa `financialaccount.balance ≠ 0` (bandingkan `cash_authz.validate_against_db` :254-255 yang memeriksa saldo) ⇒ rekening bank bersaldo tetapi tanpa `accounttransactionitem` dapat terhapus. ⚠ verifikasi apakah ini disengaja (parity legacy).
- Tidak ada validasi bahwa `bank_code`, `currency_code`, `account_interface` (akun GL detail), `cash_code` (unik), `product_id` valid/unik — berbeda dari `cash_branch`/`petty_cash` yang memvalidasi semuanya. Nilai tak valid baru gagal di FK/constraint DB (⚠ DB lama diketahui tanpa FK/unique, lihat catatan di `master/coa/authorization.py:12`), sehingga bisa tersimpan diam-diam.
- `nextval('seq_bankcash')` tidak diberi schema (`BK.1`), sedangkan sequence lain memakai `transaction.seq_*` ⇒ bergantung `search_path` koneksi. ⚠ verifikasi.
- `create` tidak ada hold/lock apa pun ⇒ dua approve bersamaan untuk submission berbeda menghasilkan dua rekening (tidak ada kunci unik `bank_account_no`).

---

<a id="budget_owner"></a>
## budget_owner — Master Pemilik Anggaran

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `create_from_payload(payload, user_id, branch_code)` — `master/parameter/service.py:104-116` → `_create` :119-167 (+ `_insert_hierarchy` :170-195), `_update` :198-223, `_delete` :226-254 |
| Layar & menu key | Parameter → Pemilik Anggaran (`BudgetOwnerView.vue` + modal), `finance.parameter.budget_owner` (+ sub-key FE `.create/.edit/.delete`, `menu-keys.ts:75-78`); BFF `_ENTITY_MENU['budget_owner']` (`monitoring.py:27`) |
| Menu approver | Tidak ada di `_ENTITY_APPROVER_MENU` ⇒ `finance.monitoring.authorization:edit` |
| Limit / `transactioncode` | Tidak ada ⇒ selalu `PENDING` |
| `pass_authorizer` | Tidak |
| Hold guard | **Tidak ada** |
| `result_entity_id` | create → `ownerid` (int, `:167`); edit/delete → `None` |
| Batas transaksi | Satu `async with transaction()` (`:106`) ⇒ `budgetowner` + `budgetownerhierarchy` atomik. **Tanpa `FOR UPDATE` / advisory lock** pada baris yang diperiksa |
| Payload dibaca | create: `owner_code`, `owner_name`, `is_detail` (default `'T'`), `parent_owner_id`, `status` (default `'A'`). edit: `owner_id`, `owner_name`, `status` (kode/induk/level **tidak** diubah). delete: `owner_id` |

### Pseudo-code

```python
def dispatch_budget_owner(payload, user_id, branch_code):
    with db.begin():                                               # :106
        action = payload.get('action', 'create')
        if action == 'create':
            tolak_422_if(not owner_code or not owner_name)         # :126-129
            tolak_422_if(is_detail == 'T' and not parent_owner_id) # :130-131
            if sql("BO.1"): tolak(409, "Kode pemilik '…' sudah digunakan")
            level = 1
            if parent_owner_id:
                parent = sql("BO.2")
                tolak_422_if(not parent)                           # 'Parent tidak ditemukan'
                tolak_422_if(parent.is_detail == 'T')              # 'Parent harus bertipe Induk'
                level = parent.level + 1
            ownerid = sql("BO.3")                                  # INSERT … RETURNING ownerid
            sql("BO.4")                                            # self-row hierarchy (level 0)
            if parent_owner_id:
                for anc in sql("BO.5"):                            # leluhur dari parent (urut level)
                    sql("BO.6", anc)                               # 1 baris per leluhur (level+1)
            return ownerid
        elif action == 'edit':
            tolak_422_if(not owner_id or not owner_name)
            if not sql("BO.7"): tolak(404, 'Pemilik anggaran tidak ditemukan')
            sql("BO.8")
        elif action == 'delete':
            tolak_422_if(not owner_id)
            if sql("BO.9").x: tolak(409, 'ada pemilik anggaran child')
            if sql("BO.10").x: tolak(409, 'ada data anggaran yang merujuk')
            sql("BO.11"); sql("BO.12")
        else: tolak(f'Unknown action: {action}')
```

### SQL

```sql
-- BO.1 (master/parameter/service.py:133-135) create — cek duplikat kode
SELECT ownerid FROM transaction.budgetowner WHERE ownercode = $1;

-- BO.2 (master/parameter/service.py:141-145) create — baca induk
SELECT level, is_detail FROM transaction.budgetowner WHERE ownerid = $1;      -- $1 = parent_owner_id

-- BO.3 (master/parameter/service.py:154-164) create — INSERT budgetowner
INSERT INTO transaction.budgetowner
    (ownerid, ownercode, ownername, level, is_detail, parentownerid, status,
     userpengubah, terminalubah)
VALUES (nextval('transaction.seq_budgetowner'), $1, $2, $3, $4, $5, $6, $7, $8)
RETURNING ownerid;
-- $7 = user_id (MAKER, bukan approver) · $8 = branch_code submission (dipakai sebagai "terminalubah")

-- BO.4 (master/parameter/service.py:171-176) create — baris hierarki self (level 0)
INSERT INTO transaction.budgetownerhierarchy (hierarchyid, childownerid, parentownerid, level)
VALUES (nextval('transaction.seq_budgetownerhierarchy'), $1, $1, 0);          -- $1 = ownerid baru

-- BO.5 (master/parameter/service.py:179-188) create — leluhur parent (hanya bila ada parent)
SELECT parentownerid, level
FROM transaction.budgetownerhierarchy
WHERE childownerid = $1
ORDER BY level;                                                               -- $1 = parent_owner_id

-- BO.6 (master/parameter/service.py:190-195) create — dijalankan sekali per baris hasil BO.5
INSERT INTO transaction.budgetownerhierarchy (hierarchyid, childownerid, parentownerid, level)
VALUES (nextval('transaction.seq_budgetownerhierarchy'), $1, $2, $3);
-- $1 = ownerid baru · $2 = anc.parentownerid · $3 = anc.level + 1

-- BO.7 (master/parameter/service.py:208-210) edit — cek ada
SELECT ownerid FROM transaction.budgetowner WHERE ownerid = $1;

-- BO.8 (master/parameter/service.py:214-223) edit
UPDATE transaction.budgetowner
SET ownername = $1, status = $2, userpengubah = $3, terminalubah = $4,
    tglubah = CURRENT_TIMESTAMP
WHERE ownerid = $5;

-- BO.9 (master/parameter/service.py:231-235) delete — cek child
SELECT EXISTS(SELECT 1 FROM transaction.budgetowner WHERE parentownerid = $1) AS x;

-- BO.10 (master/parameter/service.py:241-245) delete — cek anggaran merujuk
SELECT EXISTS(SELECT 1 FROM transaction.budget WHERE ownerid = $1) AS x;

-- BO.11 (master/parameter/service.py:249-251) delete
DELETE FROM transaction.budgetownerhierarchy WHERE childownerid = $1;

-- BO.12 (master/parameter/service.py:252-254) delete
DELETE FROM transaction.budgetowner WHERE ownerid = $1;
```

Catatan kondisi: BO.6 adalah SQL dalam loop (`for anc in ancestors`, `:189`) — jumlah baris = jumlah baris hierarki `parent` (termasuk baris self parent, level 0 ⇒ anak mendapat level 1, dst.).

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `transaction.budgetowner` | BO.1, BO.2, BO.7, BO.9 | BO.3 | BO.8 | BO.12 |
| `transaction.budgetownerhierarchy` | BO.5 | BO.4, BO.6 | | BO.11 |
| `transaction.budget` | BO.10 | | | |
| sequence `seq_budgetowner`, `seq_budgetownerhierarchy` | BO.3, BO.4, BO.6 | | | |

### Kegagalan

`HTTPException(422/404/409)` dan `ValueError` semuanya ditangkap `execute_dispatch` ⇒ rollback ⇒ `PENDING` + `dispatch_error` (via `safe_error`). Tidak ada commit di luar transaksi tunggal ⇒ tidak ada risiko parsial.

### Rujukan & Catatan review

- TSD: [12-master-data.md](../finance/12-master-data.md) Cell B5.5 (create), B5.6 (edit), B5.7 (delete).
- Cek duplikat `owner_code` (BO.1) **tidak atomik** (tanpa lock/unique terjamin) ⇒ dua submission kode sama yang di-approve hampir bersamaan dapat sama-sama lolos. ⚠ verifikasi apakah DB punya unique index `ownercode`.
- `userpengubah` diisi **maker** (`user_id`), bukan approver; `terminalubah` diisi kode cabang (bukan terminal). Konsisten antara create dan edit, tetapi menyesatkan sebagai jejak audit; jejak approver ada di `otorisasi.approval_log`.
- Edit tidak mengubah `parentownerid`/`level`/`is_detail` ⇒ pemindahan induk tidak didukung (hierarki tidak pernah di-rebuild).
- Master ini tidak di-scope cabang (global) tetapi submission membawa `branch_code`; approver lintas cabang tidak dibatasi oleh dispatcher.

---

<a id="coa"></a>
## coa — Master Chart of Account

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `master/coa/authorization.py:create_from_payload` :333-345 → `_create` :249-309, `_edit` :312-318, `_delete` :321-330 |
| Layar & menu key | Master → COA (`CoaCreateView.vue`, `CoaListView.vue`), `finance.coa` (`menu-keys.ts:7`); BFF `_ENTITY_MENU['coa']='finance.coa'` (`monitoring.py:21`); aksi menu dari `payload.action`. Entity **global**: hanya user kantor pusat (`001`) atau akses seluruh cabang (`_GLOBAL_ONLY_ENTITIES`, `monitoring.py:99-104`) |
| Menu approver | Tidak ada di `_ENTITY_APPROVER_MENU` ⇒ `finance.monitoring.authorization:edit` |
| Limit / `transactioncode` | Tidak ada; juga ada di hold guard ⇒ **tidak pernah bypass** |
| `pass_authorizer` | Tidak |
| Hold guard | `coa/authorization.py:submit_guard` :214-244 — canonical payload + advisory lock `coa:tree` + satu pengajuan tertunda per `account_code` (409) + pra-validasi (422). **Tidak** dijalankan di dalam dispatcher (lock dipegang guard selama submit) |
| `result_entity_id` | `None` (PK `account_code` varchar, `:345`) |
| Batas transaksi | Satu `async with transaction()` (`:337`); `pg_advisory_xact_lock(hashtext('coa:tree'))` di awal (`:338`) serialisasi **semua** operasi COA; `FOR UPDATE` pada baris induk/CPA/target |
| Payload dibaca | create: `account_code`, `account_name`, `account_type` ∈ A\|L\|E\|I\|X, `parent_account_code`, `is_detail` (bool), `cpa_account_code` (wajib bila type I/X **dan** detail). edit: `account_code`, `account_name` (hanya nama). delete: `account_code`. Dikanonkan ulang oleh `canonical_payload` (:72-111) sebelum dipakai |

### Pseudo-code

```python
def dispatch_coa(payload, user_id, branch_code):
    p = canonical_payload(copy(payload))          # :336 — ValueError bila tak valid; kunci asing dibuang
    with db.begin():                              # :337
        sql("C.0")                                # advisory lock 'coa:tree'
        if p.action == 'create':
            # _validate_create (:129-147)
            if sql("C.1", p.account_code): tolak("Rekening dengan kode '…' sudah ada")
            parent = sql("C.2", p.parent_account_code)           # FOR UPDATE
            tolak_if(not parent, 'Rekening induk … tidak ditemukan')
            tolak_if(parent.is_detail == 'T', 'induk tidak boleh akun detail')
            tolak_if(trim(parent.account_type) != p.account_type, 'tipe induk harus sama')
            if p.cpa_account_code:
                cpa = sql("C.3", p.cpa_account_code)             # FOR UPDATE
                tolak_if(not cpa or cpa.account_type not in ('L','E') or cpa.is_detail != 'T', …)
            level = parent.account_level + 1
            sql("C.4")                                           # INSERT account
            anc = sql("C.5", p.parent_account_code)              # leluhur parent
            for a in sorted(set(anc) | {parent_code}) + [code]:
                sql("C.6", a, code)                              # INSERT accounthierarchy (leluhur… + self)
            if not p.is_detail: return
            branches   = sql("C.7"); currencies = sql("C.8")
            tolak_if(not branches or not currencies, 'Daftar cabang/valuta kosong…')
            for b in branches:
                for c in currencies:
                    sql("C.9", code, b, c)                       # INSERT accountinstance (balance 0)
            if p.cpa_account_code:
                sql("C.10", code, p.cpa_account_code)            # tautkan fl_cpa_accountinstance
        elif p.action == 'edit':
            row = sql("C.11", p.account_code)                    # FOR UPDATE (= _validate_edit)
            tolak_if(not row, 'tidak ditemukan'); tolak_if(row.is_system == 'T', 'Rekening sistem tidak dapat diubah')
            sql("C.12")                                          # UPDATE account SET account_name…
        else:  # delete
            row = sql("C.11", p.account_code)                    # FOR UPDATE + cek is_system
            for label, check in DELETE_CHECKS:                   # C.13.1 … C.13.12
                if sql(check + ' LIMIT 1', code): tolak(f"tidak dapat dihapus: {label}")
            sql("C.14"); sql("C.15"); sql("C.16")                # DELETE hierarchy, instance, account
    return None
```

### SQL

```sql
-- C.0 (master/coa/authorization.py:116-117) semua aksi — serialisasi pohon COA
SELECT pg_advisory_xact_lock(hashtext($1));                        -- $1 = 'coa:tree'

-- C.1 (master/coa/authorization.py:120-126 via _get_account, dipanggil :131) create — cek kode belum ada
SELECT account_code, account_name, account_level, is_detail, account_type, is_system,
       fl_parent_account, fl_cpa_accountcode
FROM transaction.account WHERE account_code = $1;

-- C.2 (…:133 _get_account(for_update=True)) create — induk; SQL = C.1 + ' FOR UPDATE'
SELECT account_code, account_name, account_level, is_detail, account_type, is_system,
       fl_parent_account, fl_cpa_accountcode
FROM transaction.account WHERE account_code = $1 FOR UPDATE;       -- $1 = parent_account_code

-- C.3 (…:142) create — rekening CPA (hanya bila cpa_account_code); SQL = C.2 dengan $1 = cpa_account_code

-- C.4 (master/coa/authorization.py:256-263) create — INSERT account
INSERT INTO transaction.account
(account_code, account_name, account_type, is_detail, account_level, fl_parent_account,
 fl_cpa_accountcode, isactivaoffbalancesheet, userid_create, time_create)
VALUES ($1, $2, $3, $4, $5, $6, $7, 'F', $8, NOW());
-- $4 = 'T'|'F' · $5 = parent.account_level + 1 · $8 = user_id[:20] (MAKER)

-- C.5 (master/coa/authorization.py:266-270) create — rantai leluhur parent
SELECT fl_parentaccountcode AS ancestor FROM transaction.accounthierarchy
WHERE fl_childaccountcode = $1;                                    -- $1 = parent_account_code

-- C.6 (master/coa/authorization.py:273-278) create — dijalankan per elemen [*ancestor_codes, code]
INSERT INTO transaction.accounthierarchy
(accounthierarchy_id, fl_parentaccountcode, fl_childaccountcode)
VALUES (nextval('transaction.seq_accounthierarchy'), $1, $2);      -- $1 = leluhur (atau code untuk baris self), $2 = code

-- C.7 (master/coa/authorization.py:284-287) create akun DETAIL saja — daftar cabang
SELECT kode_cabang FROM enterprise.cabang WHERE kode_cabang IS NOT NULL ORDER BY kode_cabang;

-- C.8 (master/coa/authorization.py:288-291) — daftar valuta
SELECT currency_code FROM transaction.currency WHERE currency_code IS NOT NULL ORDER BY currency_code;

-- C.9 (master/coa/authorization.py:296-301) — dijalankan per (cabang × valuta)
INSERT INTO transaction.accountinstance
(accountinstance_id, account_code, branch_code, currency_code, balance, isbolehinput)
VALUES (nextval('transaction.seq_accountinstance'), $1, $2, $3, 0, 'T');

-- C.10 (master/coa/authorization.py:303-309) create akun detail dengan CPA
UPDATE transaction.accountinstance AS ai SET fl_cpa_accountinstance = cpa.accountinstance_id
FROM transaction.accountinstance AS cpa
WHERE ai.account_code = $1 AND cpa.account_code = $2
AND cpa.branch_code = ai.branch_code AND cpa.currency_code = ai.currency_code;

-- C.11 (master/coa/authorization.py:313 / :322 → _validate_edit :150-156) edit & delete — SQL = C.2 dengan $1 = account_code (FOR UPDATE)

-- C.12 (master/coa/authorization.py:314-318) edit
UPDATE transaction.account SET account_name = $1, userid_last_modified = $2,
time_last_modified = NOW() WHERE account_code = $3;                -- $2 = user_id[:20] (MAKER)

-- C.13 (master/coa/authorization.py:161-187, dieksekusi :193-195) delete — 12 cek referensi, urut; masing-masing
--       dieksekusi sebagai  <SQL> || ' LIMIT 1'  dengan $1 = account_code; baris ada ⇒ tolak
-- C.13.1  SELECT 1 FROM transaction.account WHERE fl_parent_account = $1
-- C.13.2  SELECT 1 FROM transaction.account WHERE fl_cpa_accountcode = $1 OR fl_lpa_accountcode = $1
-- C.13.3  SELECT 1 FROM transaction.cpalpamapping WHERE fl_cpa_accountcode = $1 OR fl_lpa_accountcode = $1
-- C.13.4  SELECT 1 FROM transaction.journalitem WHERE fl_account = $1
-- C.13.5  SELECT 1 FROM transaction.journalitem ji JOIN transaction.accountinstance ai
--           ON ai.accountinstance_id = ji.accountinstance_id WHERE ai.account_code = $1
-- C.13.6  SELECT 1 FROM transaction.glinterface WHERE accountcode = $1
-- C.13.7  SELECT 1 FROM transaction.glinterfacemember WHERE accountcode = $1
-- C.13.8  SELECT 1 FROM transaction.globalglinterface WHERE accountcode = $1
-- C.13.9  SELECT 1 FROM transaction.parameterjournalitem WHERE accountcode = $1
-- C.13.10 SELECT 1 FROM transaction.transactionitem WHERE accountcode = $1
-- C.13.11 SELECT 1 FROM transaction.cashaccount WHERE accountinterface = $1
-- C.13.12 SELECT 1 FROM transaction.accountinstance WHERE account_code = $1 AND COALESCE(balance, 0) <> 0

-- C.14 (master/coa/authorization.py:324-327) delete
DELETE FROM transaction.accounthierarchy WHERE fl_childaccountcode = $1 OR fl_parentaccountcode = $1;

-- C.15 (master/coa/authorization.py:329) delete
DELETE FROM transaction.accountinstance WHERE account_code = $1;

-- C.16 (master/coa/authorization.py:330) delete
DELETE FROM transaction.account WHERE account_code = $1;
```

Kondisi dinamis: C.6 berulang `len(ancestor_codes)+1` kali; C.9 berulang `|cabang| × |valuta|` kali (bisa ratusan baris); C.10 hanya bila `cpa_account_code` terisi; C.13.* berurutan, berhenti di cek pertama yang menemukan baris.

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `transaction.account` | C.1–C.3, C.11, C.13.1–C.13.2 | C.4 | C.12 | C.16 |
| `transaction.accounthierarchy` | C.5 | C.6 | | C.14 |
| `transaction.accountinstance` | C.13.5, C.13.12 | C.9 | C.10 | C.15 |
| `enterprise.cabang` | C.7 | | | |
| `transaction.currency` | C.8 | | | |
| `transaction.cpalpamapping`, `journalitem`, `glinterface`, `glinterfacemember`, `globalglinterface`, `parameterjournalitem`, `transactionitem`, `cashaccount` | C.13.x | | | |

### Kegagalan

`ValueError` (validasi/kanonisasi) dan `asyncpg` error ⇒ rollback penuh ⇒ `PENDING` + `dispatch_error`. Satu transaksi ⇒ tidak ada risiko parsial; `account`+`accounthierarchy`+`accountinstance` masuk/tidak sama sekali.

### Rujukan & Catatan review

- TSD: [12-master-data.md](../finance/12-master-data.md) Cell B5.8 — **USANG**. Koreksi: (1) `coa` **kini punya dispatcher** (`service.py:204`) dan hold guard (`service.py:248`); (2) `save-and-submit` tidak lagi "AUTHORIZED tanpa tulis"; (3) klaim "tidak ada pre-validasi saat submit" (TSD 12 Cell B3) tidak berlaku untuk `coa`; (4) entity `kas` generik sudah dipecah menjadi `cash_branch` + `petty_cash`.
- Sumber desain: `docs/todos/2026-12-18-002-coa-kas-dispatcher/MIGRATION_ANALYSIS.md` (port `authorize()` legacy `fAccount_*_data`).
- ⚠ C.7 memakai `enterprise.cabang.kode_cabang`, sedangkan validasi cabang Kas (`cash_authz`) memakai `transaction.branch` (`isactive='T'`). Dua sumber cabang berbeda ⇒ cabang tak aktif atau cabang yang hanya ada di salah satu tabel bisa menerima instance COA tetapi menolak rekening kas (atau sebaliknya). ⚠ verifikasi konsistensi data.
- ⚠ C.10: bila instance CPA untuk kombinasi cabang×valuta tertentu belum ada, `fl_cpa_accountinstance` tetap `NULL` tanpa error (precheck Tutup Buku `CPA_PARTICIPANT_MISSING` akan menangkapnya belakangan).
- Penghapusan **menghapus** `accountinstance` (legacy membiarkan yatim, komentar `:328`) — pilihan sadar; saldo nol dijamin C.13.12.
- Edit hanya nama; `userid_*` memakai maker. `canonical_payload` di dispatcher membuang `_display`.

---

<a id="cash_branch"></a>
## cash_branch — Master Kas Besar / Kas Cabang (`cashaccounttype = 'R'`)

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `master/cash_branch/service.py:create_from_payload` :30-33 → `cash_authz.dispatch(ENTITY_CASH_BRANCH, …)` `master/cash_authz.py:345-426` (logika bersama dengan `petty_cash`; SQL di [Helper bersama §H.CASH](#h-cash)) |
| Layar & menu key | Master → Kas (`CashListView.vue`, `CashCreateView.vue`), `finance.cash` (`menu-keys.ts:8`); BFF `_ENTITY_MENU['cash_branch']='finance.cash'` (`monitoring.py:23`), aksi dari `payload.action`. `cash_branch` ∈ `_MASTER_ACCOUNT_ENTITIES` ⇒ hanya via `save-and-submit` (`monitoring.py:464-475`) |
| Menu approver | Tidak ada di `_ENTITY_APPROVER_MENU` ⇒ `finance.monitoring.authorization:edit` ("approver = finance authorization") |
| Limit / `transactioncode` | Tidak ada; di hold guard ⇒ tidak pernah bypass |
| `pass_authorizer` | Tidak |
| Hold guard | `cash_branch/service.py:submit_guard` :36-37 → `cash_authz.submit_guard` :319-340: kanonisasi payload (422), advisory lock per kunci, `_hold_exists` (409: pengajuan kas lain PENDING/PROCESSING pada `account_no` yang sama, atau — create — pada cabang×valuta yang sama, atau `cash_code` sama), `validate_against_db` (422) |
| `result_entity_id` | `None` (`:33`) — PK `accountno` varchar |
| Batas transaksi | Satu `async with transaction()` (`cash_authz.py:351`); advisory lock `pg_advisory_xact_lock(hashtext(key))` untuk key terurut (`lock_keys` :153-163: `cash:branch:{cabang}:{valuta}` (create), `cash:acct:{account_no}` (edit/delete), `cash:code:{cash_code}` (create/edit)); `FOR UPDATE OF ca, fa` (edit/delete) |
| Payload dibaca (setelah `canonical_payload`, `cash_authz.py:101-136`) | create: `account_name` (≤50), `branch_code`, `currency_code`, `account_interface` (≤20, GL detail), `cash_code` (≤10, opsional), `opening_date`. edit: `account_no`, `account_name`, `account_interface`, `cash_code`, `branch_code` (dikunci), `currency_code` (dikunci, harus sama). delete: `account_no`, `branch_code` |

### Pseudo-code

```python
def dispatch_cash_branch(payload, user_id, branch_code):               # cash_authz.dispatch :345
    clean = canonical_payload('cash_branch', payload)                  # ValueError bila bentuk salah
    with db.begin():                                                   # :351
        for key in lock_keys(...): sql("H.CASH.0", key)                # advisory lock terurut
        validate_against_db(clean, branch_code)                        # H.CASH.1–H.CASH.8 (lihat Helper)
        if clean.action == 'create':
            account_no = f"BC.{branch}.{currency}"                     # :358  (satu per cabang × valuta)
            if sql("H.CASH.9", account_no): tolak(f"Rekening '{account_no}' sudah ada")
            sql("H.CASH.10", account_no, ...)                          # INSERT financialaccount
            sql("H.CASH.11", account_no, 'R', ...)                     # INSERT cashaccount
        elif clean.action == 'edit':
            sql("H.CASH.12", clean.account_name, account_no)           # UPDATE financialaccount.accountname
            sql("H.CASH.14", clean.account_interface, clean.cash_code, account_no)   # UPDATE cashaccount ('R')
        else:  # delete
            sql("H.CASH.15", account_no, 'R')                          # DELETE cashaccount
            sql("H.CASH.16", account_no)                               # DELETE financialaccount
    return None
```

### SQL berurutan

| Aksi | Urutan label (SQL di [§H.CASH](#h-cash)) |
|---|---|
| create | `H.CASH.0` (lock `cash:branch:{cabang}:{valuta}` [+ `cash:code:{kode}`]) → `H.CASH.4` (cabang aktif) → `H.CASH.5` (valuta ada) → `H.CASH.6` (duplikat Kas Besar cabang×valuta) → `H.CASH.7` (GL detail) → `H.CASH.8a` (kode kas unik, bila ada) → `H.CASH.9` → `H.CASH.10` → `H.CASH.11` |
| edit | `H.CASH.0` (`cash:acct:{no}` [+ `cash:code`]) → `H.CASH.1` (lock+tipe `'R'`) → bandingkan cabang & valuta (tanpa SQL) → `H.CASH.7` → `H.CASH.8b` → `H.CASH.12` → `H.CASH.14` |
| delete | `H.CASH.0` (`cash:acct:{no}`) → `H.CASH.1` → `H.CASH.2` (pemakaian) → cek `balance` (tanpa SQL, dari baris `H.CASH.1`) → `H.CASH.15` → `H.CASH.16` |

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `transaction.financialaccount` | H.CASH.1, H.CASH.6, H.CASH.9 | H.CASH.10 | H.CASH.12 | H.CASH.16 |
| `transaction.cashaccount` | H.CASH.1, H.CASH.6, H.CASH.8 | H.CASH.11 | H.CASH.14 | H.CASH.15 |
| `transaction.accounttransactionitem` | H.CASH.2 | | | |
| `transaction.branch`, `currency`, `account` | H.CASH.4, H.CASH.5, H.CASH.7 | | | |

### Kegagalan

Semua `ValueError` (cabang tak cocok / rekening tak ditemukan / valuta berubah / saldo ≠ 0 / dipakai transaksi / kode kas dipakai / GL bukan detail / sudah ada) ⇒ rollback ⇒ `PENDING` + `dispatch_error`. Satu transaksi ⇒ tidak ada parsial. Kegagalan guard saat submit = 422/409 (sebelum submission tercipta).

### Rujukan & Catatan review

- TSD: **belum ada** untuk `cash_branch`. [12-master-data.md](../finance/12-master-data.md) Cell A2.2/A4.4/B5.8 menyebut entity `kas` generik tanpa dispatcher dan layar "data dummy" — **USANG**: sejak `docs/todos/2026-12-18-002-coa-kas-dispatcher` entity `kas` dipecah menjadi `cash_branch` (`'R'`) + `petty_cash` (`'P'`), keduanya punya dispatcher + hold guard.
- Ketentuan bisnis: satu Kas Besar per cabang × valuta (`H.CASH.6`) dan `account_no` deterministik `BC.{cabang}.{valuta}`.
- Edit tidak mengubah cabang/valuta; `opening_date` hanya dipakai saat create (diabaikan pada edit).
- ⚠ Hold `create` hanya mengunci pasangan cabang×valuta (`_hold_exists` :211-217); ok karena `account_no` deterministik.

---

<a id="petty_cash"></a>
## petty_cash — Master Kas Kecil (`cashaccounttype = 'P'`)

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `master/petty_cash/service.py:create_from_payload` :185-188 → `cash_authz.dispatch(ENTITY_PETTY_CASH, …)` (`cash_authz.py:345-426`; SQL di [§H.CASH](#h-cash)) |
| Layar & menu key | Master → Kas Kecil (`PettyCashListView.vue`, `PettyCashCreateView.vue`), `finance.petty_cash` (`menu-keys.ts:10`); BFF `_ENTITY_MENU['petty_cash']` (`monitoring.py:24`). **Tulis langsung sudah dihapus**: router BFF petty-cash read-only (`master.py:207` komentar "Tulis Kas Kecil: save-and-submit"); `petty_cash` ∈ `_MASTER_ACCOUNT_ENTITIES` |
| Menu approver | `finance.monitoring.authorization:edit` (tidak ada di `_ENTITY_APPROVER_MENU`) |
| Limit / `transactioncode` | Tidak ada; di hold guard ⇒ tidak pernah bypass |
| `pass_authorizer` | Tidak |
| Hold guard | `petty_cash/service.py:submit_guard` :191-192 → `cash_authz.submit_guard` (sama seperti `cash_branch`, tetapi `create` **tidak** punya hold cabang×valuta; hold hanya per `account_no` / `cash_code`) |
| `result_entity_id` | `None` |
| Batas transaksi | Satu `transaction()` + advisory lock (`cash:acct:{no}` untuk edit/delete; `cash:code:{kode}` bila ada; create Kas Kecil **tanpa** kunci cabang×valuta karena boleh banyak) + `FOR UPDATE OF ca, fa` |
| Payload dibaca | seperti `cash_branch` ditambah `holder_username` (di-`upper()`, harus ada di `enterprise.userapp`) dan `fund_category` ∈ Z,I,W,A,N,T (`cash_authz.py:45`) |

### Pseudo-code (selisih terhadap `cash_branch`)

```python
    ...                                                                # lock + validate_against_db sama
    if clean.action == 'create':
        seq = sql("H.CASH.3")                                          # nextval('transaction.seq_pettycashid')
        account_no = f"PC.{branch}.{currency}.{seq:04d}"
        if sql("H.CASH.9", account_no): tolak("… sudah ada")
        sql("H.CASH.10"); sql("H.CASH.11", ..., 'P', holder_username, fund_category)
    elif clean.action == 'edit':
        sql("H.CASH.12")                                               # accountname
        sql("H.CASH.13")                                               # UPDATE cashaccount: accountinterface, cashcode, username, fundcategory ('P')
    else:
        sql("H.CASH.15", account_no, 'P'); sql("H.CASH.16", account_no)
```

### SQL berurutan

| Aksi | Urutan label |
|---|---|
| create | `H.CASH.0` → `H.CASH.4` → `H.CASH.5` → `H.CASH.7` → `H.CASH.8a` (bila `cash_code`) → `H.CASH.8c` (pemegang, bila `holder_username`) → `H.CASH.3` → `H.CASH.9` → `H.CASH.10` → `H.CASH.11` |
| edit | `H.CASH.0` → `H.CASH.1` (tipe `'P'`) → `H.CASH.7` → `H.CASH.8b` → `H.CASH.8c` → `H.CASH.12` → `H.CASH.13` |
| delete | `H.CASH.0` → `H.CASH.1` → `H.CASH.2` → `H.CASH.15` → `H.CASH.16` |

### Matriks tabel

Sama dengan `cash_branch` ditambah `enterprise.userapp` (SELECT, H.CASH.8c) dan sequence `transaction.seq_pettycashid` (nextval, H.CASH.3).

### Kegagalan

Sama dengan `cash_branch`; tambahan: pemegang tidak ditemukan, jenis dana tak dikenal (di `canonical_payload`).

### Rujukan & Catatan review

- TSD: [12-master-data.md](../finance/12-master-data.md) Cell A4.5 dan **B5.4 (create/update/delete langsung `petty_cash/service.py:395-486`) — USANG**: kode tersebut sudah diganti jalur otorisasi; endpoint `POST/PUT/DELETE /api/finance/master/petty-cash/accounts` tak lagi menulis (BFF read-only). Cell B3.1 (validasi `cash_code` sinkron saat request) kini ada di `cash_authz.validate_against_db` (`H.CASH.8`).
- Keputusan pemilik (memori proyek "COA/Kas dispatcher decisions"): split kas, Kas Kecil lewat maker-checker, approver = otorisasi finance, `fundcategory` Z,I,W,A,N,T.
- Edit Kas Kecil memperbolehkan perubahan pemegang & jenis dana; `H.CASH.13` menimpa `username`/`fundcategory` dengan `NULL` bila payload tidak mengirimnya (`clean.get(...)` → `None`) ⇒ ⚠ edit tanpa field tersebut menghapus pemegang. Pastikan FE selalu mengirim ulang nilainya.

---

<a id="budget_import"></a>
## budget_import — Import Anggaran dari Excel (TRANS036)

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `budget/service.py:import_from_payload` :1073-1087 → `import_budgets` :776-912 |
| Layar & menu key | Anggaran → Import (`BudgetImportView.vue`), `finance.budget.import` (`menu-keys.ts:11`). Submit lewat BFF `POST /api/finance/budget/import` (`bff-api …/finance/budget.py:425-440`, `require_menu(_MENU_IMPORT)`) → api-python `…/budget/import/submit` → `submit_import` (`service.py:1015-1070`) → `authorization_service.save_and_submit`. **Tidak** ada di `_ENTITY_MENU` BFF ⇒ endpoint generik `save-and-submit` menolak 403 `MENU_DENIED` untuk entity ini; hanya jalur modul |
| Menu approver | `finance.monitoring.authorization:edit` (bukan di `_ENTITY_APPROVER_MENU`) ⚠ lihat catatan |
| Limit / `transactioncode` | Tidak ada ⇒ selalu `PENDING` |
| `pass_authorizer` | Tidak |
| Hold guard | **Tidak ada** |
| `result_entity_id` | `None` (`:1087`) |
| Batas transaksi | Satu koneksi pool + `conn.transaction()` luar untuk seluruh file (`:789-791`); tiap baris di **SAVEPOINT** (`async with conn.transaction()`, `:794`). Ada error di baris mana pun ⇒ `raise _ImportRolledBack` ⇒ **seluruh file rollback** (all-or-nothing). Tanpa lock tambahan |
| Payload dibaca | `period_id`, `rows[]` {`row_number`, `owner_code`, `item_group`, `item_name`, `budget_code`, `amount`}; `period_value`, `total_rows`, `total_amount` hanya informasi. Divalidasi ulang oleh `BudgetImportRequest.model_validate` (`:1078`); cabang = cabang submission |

### Pseudo-code

```python
def dispatch_budget_import(payload, user_id, branch_code):
    req = BudgetImportRequest.model_validate({period_id, rows})       # :1078
    tolak_if(not req.rows, 'Payload import anggaran tanpa baris')
    imported, errors = 0, []
    with conn.transaction():                                          # transaksi luar :791
        for row in req.rows:
            try:
                with conn.transaction():                              # savepoint per baris :794
                    owner = sql("BI.1", row.owner_code)               # pemilik detail
                    if not owner: errors.append(...); continue
                    if sql("BI.2", period_id, owner.id, branch_code, row.budget_code).c > 0:
                        errors.append(...); continue                  # termasuk duplikat DALAM file (baris lebih awal sudah ter-INSERT)
                    grp = sql("BI.3", f"GRP_{row.budget_code}", row.item_group, owner.id, branch_code)
                    det = sql("BI.4", row.budget_code, row.item_name, grp.itemid, owner.id, branch_code)
                    sql("BI.5", period_id, owner.id, row.budget_code, det.itemid, row.item_name, float(row.amount), branch_code)
                    imported += 1
            except Exception as e:
                errors.append({row, safe_error(e)})                   # savepoint baris itu di-rollback
        if errors: raise _ImportRolledBack()                          # rollback seluruh file
    if rolled_back:
        tolak(f"Import anggaran dibatalkan ({n} baris gagal): baris r: msg; …")   # 5 pesan pertama, :1084-1086
    return None
```

### SQL

```sql
-- BI.1 (budget/service.py:796-800) per baris — pemilik level detail
SELECT ownerid FROM transaction.budgetowner WHERE ownercode = $1 AND is_detail = 'T';

-- BI.2 (budget/service.py:813-824) per baris — duplikat kode budget
SELECT COUNT(*) AS c FROM transaction.budget
WHERE budgettype = 'Y' AND periodid = $1 AND ownerid = $2
  AND branchcode = $3 AND LOWER(budgetcode) = LOWER($4);

-- BI.3 (budget/service.py:835-849) per baris — kelompok (level 1, is_detail 'F')
INSERT INTO transaction.budgetitem
    (budgetitemcode, budgetitemdescription, level, is_detail, ownerid, branchcode)
VALUES ($1, $2, $3, $4, $5, $6)
RETURNING itemid;
-- $1 = 'GRP_'||budget_code · $2 = item_group · $3 = 1 · $4 = 'F' · $5 = ownerid · $6 = branch_code

-- BI.4 (budget/service.py:853-868) per baris — rincian (level 2, is_detail 'T')
INSERT INTO transaction.budgetitem
    (budgetitemcode, budgetitemdescription, level, is_detail, parentitemid, ownerid, branchcode)
VALUES ($1, $2, $3, $4, $5, $6, $7)
RETURNING itemid;
-- $1 = budget_code · $2 = item_name · $3 = 2 · $4 = 'T' · $5 = itemid BI.3

-- BI.5 (budget/service.py:872-893) per baris — INSERT budget
INSERT INTO transaction.budget
    (periodid, ownerid, budgetcode, itemid, itemcode, itemname,
     currencycode, amount, realization, branchcode, budgettype, isdetail)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
RETURNING budgetid;
-- $4 = itemid BI.4 · $5 = '' · $7 = 'IDR' · $8 = float(amount) · $9 = 0.0 · $11 = 'Y' · $12 = 'F'
```

Kondisi: BI.1–BI.5 diulang per baris payload (`len(rows)` kali; BI.3–BI.5 hanya bila BI.1 & BI.2 lolos).

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `transaction.budgetowner` | BI.1 | | | |
| `transaction.budget` | BI.2 | BI.5 | | |
| `transaction.budgetitem` | | BI.3, BI.4 | | |

### Kegagalan

Ada baris error ⇒ seluruh file rollback ⇒ `ValueError("Import anggaran dibatalkan …")` ⇒ `PENDING` + `dispatch_error`; **approve ulang aman** (tidak ada data masuk). Tidak ada commit di luar transaksi tunggal.

### Rujukan & Catatan review

- TSD: [13-budget.md](../finance/13-budget.md) Cell B5.1–B5.4. Nomor baris TSD (`service.py:742-878`) sudah bergeser ke `:776-912`.
- ⚠ **Periode tahun anggaran (`isopen`) hanya dicek saat submit** (`_validate_period` :932-943 dipanggil `submit_import` :1021), **tidak** saat dispatch. Bila tahun anggaran ditutup antara submit dan approve, import tetap masuk.
- ⚠ Kolom `budget.budgetid`, `budgetitem.itemid` (PK `NOT NULL`) dan `budgetitem.budgetitemname` (`NOT NULL`) tercatat **tanpa default** di `docs/reference/datadictionary/transaction.md` sementara BI.3–BI.5 tidak mengisinya (hanya `budgetitemcode/Description`). Ini sama dengan temuan #1 di TSD 13. Bila DB benar tanpa default/identity, INSERT gagal `NOT NULL violation`. Data dictionary mungkin snapshot lama; **verifikasi ke skema hidup** (tidak ada migrasi di `infra/db/migrations` yang mengatur default kolom ini).
- ⚠ TSD 13 menyebut `entity_config` untuk keempat entity anggaran belum ada di DB dev; tanpa baris `otorisasi.entity_config`, `save_draft`/submit menolak (`service.py:274`, `:767` "entity_type … tidak dikenal"). Verifikasi seed.
- `amount` dikonversi `float` (kolom `double precision`) — presisi desimal anggaran besar tidak terjamin.
- Duplikat kode di dalam satu file terdeteksi karena BI.2 melihat baris BI.5 sebelumnya di transaksi yang sama.

---

<a id="budget"></a>
## budget — Tambah Anggaran Tunggal (TRANS038)

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `budget/service.py:create_from_payload` :1334-1345 → `_validate_new` :1224-1243 → `create_budget` :482-570 |
| Layar & menu key | Anggaran → Revisi → Tambah (`BudgetReviseCreateView.vue`), `finance.budget.revise` aksi `tambah` (BFF `budget.py:298`, `require_menu(_MENU_REVISI, action="tambah")`); submit via `submit_create` (`service.py:1263-1283`) |
| Menu approver | `finance.monitoring.authorization:edit` |
| Limit / `transactioncode` | Tidak ada ⇒ `PENDING` |
| `pass_authorizer` | Tidak |
| Hold guard | **Tidak ada** (hanya `budget_update`/`budget_delete`) |
| `result_entity_id` | `budget_id` (int) |
| Batas transaksi | **Tidak tunggal**: `_validate_new` memakai koneksi pool terpisah (tanpa `conn`) **sebelum** `create_budget` membuka `transaction()` (`:488`); `create_budget` mengulang cek duplikat di dalam transaksi tetapi **tanpa lock** |
| Payload dibaca | `owner_id`, `period_id`, `budget_code`, `item_group`, `item_name`, `amount` (kunci lain diabaikan); cabang = cabang submission |

### Pseudo-code

```python
def dispatch_budget(payload, user_id, branch_code):
    data = BudgetNewRequest.model_validate(pick(payload, 6 field))
    data = trim(data)
    errs = field_errors(budget_code, item_group, item_name, amount)    # wajib + panjang (parse.COLUMNS) + amount > 0
    tolak_if(errs); tolak_if(not branch_code, 'Cabang wajib diisi')
    pv, err = sql("BG.1", period_id)                                   # tahun anggaran root & isopen = 'T'
    tolak_if(err); tolak_if(not sql("BG.2", owner_id), 'bukan pemilik level detail')
    tolak_if(sql("BG.3", ...).c > 0, "Kode Budget '…' sudah ada")      # koneksi terpisah
    with db.begin():                                                   # create_budget :488
        tolak_if(sql("BG.3'", ...).c > 0)                              # cek ulang dalam transaksi
        grp = sql("BG.4"); det = sql("BG.5"); b = sql("BG.6")
    return b.budgetid
```

### SQL

```sql
-- BG.1 (budget/service.py:934-938 via _validate_period, dipanggil :1236)
SELECT periodvalue, isopen FROM transaction.budgetperiod
WHERE periodid = $1 AND parentperiodid IS NULL;

-- BG.2 (budget/service.py:1202-1205 via _owner_is_detail, dipanggil :1239)
SELECT 1 AS ok FROM transaction.budgetowner WHERE ownerid = $1 AND is_detail = 'T';

-- BG.3 (budget/service.py:1212-1220 via _budget_code_taken, dipanggil :1241; koneksi terpisah)
SELECT COUNT(*) AS c FROM transaction.budget WHERE budgettype = 'Y' AND periodid = $1
AND ownerid = $2 AND branchcode = $3 AND LOWER(budgetcode) = LOWER($4);

-- BG.3' (budget/service.py:490-501 create_budget) — cek ulang di dalam transaksi
SELECT COUNT(*) AS c FROM transaction.budget
WHERE budgettype = 'Y' AND periodid = $1 AND ownerid = $2
  AND branchcode = $3 AND LOWER(budgetcode) = LOWER($4);

-- BG.4 (budget/service.py:506-520) INSERT budgetitem level 1
INSERT INTO transaction.budgetitem
    (budgetitemcode, budgetitemdescription, level, is_detail, ownerid, branchcode)
VALUES ($1, $2, $3, $4, $5, $6)
RETURNING itemid;                                 -- 'GRP_'||budget_code, item_group, 1, 'F', owner_id, branch_code

-- BG.5 (budget/service.py:524-539) INSERT budgetitem level 2
INSERT INTO transaction.budgetitem
    (budgetitemcode, budgetitemdescription, level, is_detail, parentitemid, ownerid, branchcode)
VALUES ($1, $2, $3, $4, $5, $6, $7)
RETURNING itemid;                                 -- budget_code, item_name, 2, 'T', itemid BG.4, owner_id, branch_code

-- BG.6 (budget/service.py:543-564) INSERT budget
INSERT INTO transaction.budget
    (periodid, ownerid, budgetcode, itemid, itemcode, itemname,
     currencycode, amount, realization, branchcode, budgettype, isdetail)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
RETURNING budgetid;                               -- period_id, owner_id, budget_code, itemid BG.5, '', item_name, 'IDR', float(amount), 0.0, branch_code, 'Y', 'F'
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `transaction.budgetperiod` | BG.1 | | | |
| `transaction.budgetowner` | BG.2 | | | |
| `transaction.budget` | BG.3, BG.3' | BG.6 | | |
| `transaction.budgetitem` | | BG.4, BG.5 | | |

### Kegagalan

`ValueError` (validasi) / `pydantic.ValidationError` / DB error ⇒ rollback blok `create_budget` ⇒ `PENDING` + `dispatch_error`. Idempotensi: dispatch ulang setelah sukses ditolak cek duplikat (BG.3) ⇒ tidak ada posting ganda. **Celah**: dua submission berbeda dengan kode sama yang di-approve bersamaan dapat sama-sama lolos BG.3/BG.3' (tak ada lock/unique terjamin) ⇒ ⚠ verifikasi unique index.

### Rujukan & Catatan review

- TSD: [13-budget.md](../finance/13-budget.md) — `budget` (tambah) hanya diringkas di Ringkasan/Cell B3.3; B5 mendokumentasikan INSERT lewat jalur import (B5.2–B5.4), yang strukturnya identik dengan BG.4–BG.6.
- Catatan ⚠ DDL (`NOT NULL` tanpa default untuk `budgetid`/`itemid`/`budgetitemname`) dan `entity_config` — sama seperti [budget_import](#budget_import).
- `budget` & `budget_import` tidak terdaftar di BFF `_ENTITY_MENU`/`_ENTITY_APPROVER_MENU`; ⚠ verifikasi bahwa daftar otorisasi (pending) memunculkan submission ini bagi approver finance (filter `_viewable_entity_types` berbasis `_ENTITY_MENU`, `monitoring.py:256-261`).

---

<a id="budget_update"></a>
## budget_update — Edit Anggaran Tunggal (TRANS037)

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `budget/service.py:update_from_payload` :1348-1370 → `edit_budget` :575-664 |
| Layar & menu key | Anggaran → Revisi → Edit (`BudgetReviseListView.vue`), `finance.budget.revise` aksi `edit` (BFF `budget.py:314`); `submit_update` (`service.py:1286-1331`); **cabang submission = cabang budget** (bukan input client) |
| Menu approver | `finance.monitoring.authorization:edit` |
| Limit / `transactioncode` | Tidak ada di `ENTITY_TRANSACTION_CODE`; ada `_top_level_amount` di tabel extractor (`service.py:682`) tetapi entity ber-hold **tidak pernah bypass** (`service.py:719-722`) |
| `pass_authorizer` | Tidak |
| Hold guard | `budget/service.py:hold_guard` :1166-1186 — `payload_budget_id` (int murni), `FOR UPDATE` baris budget cabang submission (`_lock_budgets` :1135-1144), 409 `BUDGET_ON_HOLD` bila ada `budget_update`/`budget_delete` PENDING/PROCESSING lain (`_pending_holds` :1147-1163) |
| `result_entity_id` | `budget_id` (`:1370`) |
| Batas transaksi | Satu `async with transaction()` (`:590`) dengan `SELECT … FOR UPDATE` baris budget (+ filter cabang) |
| Payload dibaca | `budget_id`, `budget_code`, `item_group`, `item_name`, `amount` (`previous`, `owner_id`, `period_id` hanya informasi) |

### Pseudo-code

```python
def dispatch_budget_update(payload, user_id, branch_code):
    budget_id = int(payload.budget_id)                                  # ValueError bila tak ada
    tolak_if(not branch_code, 'Submission edit anggaran tanpa cabang')
    data = BudgetEditRequest.model_validate(pick(4 field)); trim
    tolak_if(field_errors(...))                                         # wajib, panjang, amount > 0
    with db.begin():                                                    # edit_budget :590
        b = sql("BU.1", budget_id, branch_code)                         # FOR UPDATE, filter cabang
        tolak_if(not b, f'Budget {budget_id} not found')
        tolak_if(sql("BU.2", ...).c > 0, "Budget code '…' already exists …")
        sql("BU.3")                                                     # UPDATE budget
        sql("BU.4")                                                     # UPDATE budgetitem level 2
        p = sql("BU.5", b.itemid)
        if p and p.parentitemid: sql("BU.6")                            # UPDATE budgetitem level 1
    return budget_id
```

### SQL

```sql
-- BU.1 (budget/service.py:591-598) — `add_branch_filter` (app/shared/scope.py) menambah " AND branchcode = $2" bila branch_code terisi
SELECT itemid, periodid, ownerid, branchcode FROM transaction.budget
WHERE budgetid = $1 AND budgettype = 'Y' AND branchcode = $2
FOR UPDATE;

-- BU.2 (budget/service.py:602-614) duplikat kode pada periode+pemilik+cabang yang sama
SELECT COUNT(*) AS c FROM transaction.budget
WHERE budgettype = 'Y' AND periodid = $1 AND ownerid = $2
  AND branchcode = $3 AND LOWER(budgetcode) = LOWER($4) AND budgetid <> $5;

-- BU.3 (budget/service.py:621-632)
UPDATE transaction.budget
SET budgetcode = $1, itemname = $2, amount = $3
WHERE budgetid = $4;

-- BU.4 (budget/service.py:635-644) detail (rincian)
UPDATE transaction.budgetitem
SET budgetitemdescription = $1
WHERE itemid = $2 AND level = 2;                   -- $1 = item_name, $2 = budget.itemid

-- BU.5 (budget/service.py:647-651)
SELECT parentitemid FROM transaction.budgetitem WHERE itemid = $1;

-- BU.6 (budget/service.py:653-661) hanya bila parentitemid ada
UPDATE transaction.budgetitem
SET budgetitemdescription = $1
WHERE itemid = $2 AND level = 1;                   -- $1 = item_group, $2 = parentitemid
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `transaction.budget` | BU.1, BU.2 | | BU.3 | |
| `transaction.budgetitem` | BU.5 | | BU.4, BU.6 | |

### Kegagalan

`ValueError` (not found / duplikat / validasi) ⇒ rollback ⇒ `PENDING` + `dispatch_error`. Idempoten (menulis nilai sama berulang menghasilkan state sama; docstring `:1351`). Hold guard menjamin satu perubahan tertunda per budget.

### Rujukan & Catatan review

- TSD: [13-budget.md](../finance/13-budget.md) Cell B5.5 (nomor baris TSD `service.py:541-630` sekarang `:575-664`) dan B3.4/B3.6 (hold guard, `service.py:1067-1151` → `:1101-1186`).
- ⚠ Edit **tidak** menyentuh baris anak bulanan (`budget.parentbudgetid = budget_id`) ⇒ perubahan `amount`/`budgetcode` induk tidak merambat ke anak. Legacy/bisnis: ⚠ verifikasi apakah anak bulanan dipakai.
- ⚠ `budgetitem.budgetitemcode` **tidak** ikut diperbarui saat `budget_code` berubah (BU.4 hanya `budgetitemdescription`) ⇒ kode item tertinggal kode lama.
- ⚠ Periode anggaran (`isopen`) tidak dicek ulang saat dispatch edit.
- `item_group` mengubah **deskripsi kelompok** yang bisa dipakai bersama oleh budget lain bila `parentitemid` sama (kelompok dibuat per budget: `GRP_<kode>`, jadi di jalur normal 1:1).

---

<a id="budget_delete"></a>
## budget_delete — Hapus Anggaran + Anak Bulanan

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `budget/service.py:delete_from_payload` :1408-1414 → `delete_budget` :691-718 (+ `_has_realization` :672-688) |
| Layar & menu key | Anggaran → Revisi → Hapus, `finance.budget.revise` aksi `hapus` (BFF `budget.py:339`); `submit_delete` (`service.py:1373-1405`); cabang submission = cabang budget |
| Menu approver | `finance.monitoring.authorization:edit` |
| Limit / `transactioncode` | Tidak ada; ber-hold ⇒ tidak pernah bypass |
| `pass_authorizer` | Tidak |
| Hold guard | `budget/service.py:hold_guard` (sama dengan `budget_update`) |
| `result_entity_id` | `budget_id` (`:1414`) |
| Batas transaksi | Satu `async with transaction()` (`:699`); baris budget `FOR UPDATE` dengan filter `branchcode = cabang submission` |
| Payload dibaca | `budget_id` (int murni > 0 — `payload_budget_id` :1126-1132) |

### Pseudo-code

```python
def dispatch_budget_delete(payload, user_id, branch_code):
    budget_id = payload_budget_id(payload)                  # ValueError bila bool/str/<=0
    tolak_if(not branch_code, 'Submission hapus anggaran tanpa cabang')
    with db.begin():                                        # :699
        row = sql("BD.1", budget_id, branch_code)           # FOR UPDATE
        tolak_if(not row, f'Budget {budget_id} not found')  # sudah terhapus / cabang lain
        if row.realization != 0 or sql("BD.2", budget_id).c > 0:
            tolak(_HAS_REALIZATION_MSG)                     # 'Anggaran sudah memiliki realisasi/transaksi …'
        sql("BD.3", budget_id)                              # DELETE anak bulanan
        sql("BD.4", budget_id, branch_code)                 # DELETE budget utama
    return budget_id
```

### SQL

```sql
-- BD.1 (budget/service.py:700-706)
SELECT budgetid, realization FROM transaction.budget
WHERE budgetid = $1 AND budgettype = 'Y' AND branchcode = $2 FOR UPDATE;

-- BD.2 (budget/service.py:679-687 via _has_realization; dijalankan hanya bila realization nol/NULL)
SELECT COUNT(*) AS c FROM transaction.budgettransaction bt
WHERE bt.budgetid = $1
   OR bt.budgetid IN (SELECT b2.budgetid FROM transaction.budget b2 WHERE b2.parentbudgetid = $1);

-- BD.3 (budget/service.py:712) anak bulanan dulu
DELETE FROM transaction.budget WHERE parentbudgetid = $1;

-- BD.4 (budget/service.py:713-718)
DELETE FROM transaction.budget WHERE budgetid = $1 AND branchcode = $2;
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `transaction.budget` | BD.1, BD.2 (subquery) | | | BD.3, BD.4 |
| `transaction.budgettransaction` | BD.2 | | | |

### Kegagalan

`ValueError` (tidak ditemukan / punya realisasi / tanpa cabang) ⇒ rollback ⇒ `PENDING` + `dispatch_error`. Idempoten: dispatch ulang setelah terhapus ⇒ "not found" tanpa menulis.

### Rujukan & Catatan review

- TSD: [13-budget.md](../finance/13-budget.md) Cell B5.6 (`service.py:657-684` → sekarang `:691-718`).
- ⚠ Hanya baris `transaction.budget` yang dihapus; baris `budgetitem` (grup `GRP_…` + rincian) yang dibuat saat tambah/import **tetap tinggal (yatim)**; `budgetrevision` (bila ada riwayat revisi) juga tidak disentuh. Verifikasi apakah ini sejalan legacy `fBudgetEditList.DeleteBudget` (komentar kode hanya menyebut urutan anak→induk).
- ⚠ `BD.1` memakai `branchcode = $2` langsung (tanpa `add_branch_filter`) — konsisten fail-closed (cabang kosong ditolak `:697-698`).

---

<a id="accounting_year_create"></a>
## accounting_year_create — Buat Tahun Akuntansi

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `master/accounting_period/authorization.py:dispatch_year_create` :300-356 (+ `_validate_year` :130-148; helper kalender `service.py:build_calendar` :186-224, `read_period_params` :161-175, `get_max_year` :178-183) |
| Layar & menu key | Parameter → Periode Akuntansi → "Buat Tahun", `finance.parameter.accounting_period.create_year` (`menu-keys.ts:84`); BFF `_ENTITY_MENU` (`monitoring.py:45`) + route dedikasi `bff-api …/finance/accounting_period.py` (`_MENU_CREATE_YEAR`). Entity **global**: hanya `branch_access='all'` atau cabang `001` (`_GLOBAL_ONLY_ENTITIES`, `monitoring.py:99-104`) |
| Menu approver | `finance.approval.accounting_period` aksi `edit` (SPVACC/ADM) — `_ENTITY_APPROVER_MENU` (`monitoring.py:89`); approver finance umum (SPVKEU/SPVADM) otomatis masuk `deny_entity_type` |
| Limit / `transactioncode` | Tidak ada ⇒ selalu `PENDING` |
| `pass_authorizer` | Tidak (`del user_id, branch_code`, `:302`) |
| Hold guard | `year_create_submit_guard` :230-259: kanonisasi (422), advisory lock `acc_period:year`, 409 bila `accounting_year_create` lain PENDING/PROCESSING, `_validate_year` (422), stempel `payload.summary` |
| `result_entity_id` | `year` (int, mis. 2027) (`:356`) |
| Batas transaksi | Satu `async with transaction()` (`:304`); `pg_advisory_xact_lock(hashtext('acc_period:year'))` di awal (`:305`). Tidak mengambil kunci Tutup Buku (K) — hanya menambah baris kalender masa depan |
| Payload dibaca | `year` (int 1000–9999), `description` (≤100, opsional), `holiday_dates[]` (ISO, semua harus di tahun `year`, maks 366). `summary` hanya stempel guard; **dibuang** oleh `canonical_year_payload` (:72-104) |

### Pseudo-code

```python
def dispatch_year_create(payload, user_id, branch_code):
    year, description, holidays = canonical_year_payload(copy(payload))   # ValueError bila tak valid
    with db.begin():                                                      # :304
        sql("AY.0")                                                       # advisory lock 'acc_period:year'
        eom, eoy = read_period_params()                                   # sql("AY.1") ; 28 <= eom <= 31, 1 <= eoy <= 12 → else ValueError
        tolak_if(sql("AY.2", str(year)), f'Tahun akuntansi {year} sudah ada')
        max_year = sql("AY.3")
        tolak_if(max_year is None, 'Belum ada tahun akuntansi')
        tolak_if(year != max_year + 1, f'Tahun yang dapat dibuat berikutnya adalah {max_year+1}')
        budget_exists = sql("AY.4", year) is not None
        cal = build_calendar(year, eom, eoy, holidays)                    # murni, tanpa DB
        sql("AY.5", cal.year)                                             # INSERT accountingyear
        for p in cal.periods (12): sql("AY.6", p)                         # INSERT accountingperiode
        sql("AY.7", cal.days (365/366 baris))                             # executemany INSERT accountingday
        if not budget_exists:
            root = sql("AY.8", year)                                      # INSERT budgetperiod root RETURNING periodid
            for m in 1..12: sql("AY.9", m, root.periodid)                 # 12 bulan
    return year
```

### SQL

```sql
-- AY.0 (accounting_period/authorization.py:305)
SELECT pg_advisory_xact_lock(hashtext($1));                          -- $1 = 'acc_period:year'

-- AY.1 (accounting_period/service.py:163-166 via read_period_params, dipanggil authorization.py:132)
SELECT parametercode, parametervalue FROM transaction.parameter
WHERE parametercode IN ('EndOfMonth', 'EndOfYear');                  -- fallback 31/12 bila baris tak ada

-- AY.2 (accounting_period/authorization.py:133-136)
SELECT 1 AS x FROM transaction.accountingyear WHERE periode_code = $1;       -- $1 = str(year)

-- AY.3 (accounting_period/service.py:179-182)
SELECT MAX(CAST(periode_code AS INTEGER)) AS max_year FROM transaction.accountingyear;

-- AY.4 (accounting_period/authorization.py:144-147)
SELECT 1 AS x FROM transaction.budgetperiod WHERE periodvalue = $1 AND parentperiodid IS NULL;   -- $1 = year (int)

-- AY.5 (accounting_period/authorization.py:310-318)
INSERT INTO transaction.accountingyear
(periode_code, description, periode_status, fl_current_periode,
 pcode_accper_start, pcode_accper_end, fl_accountingyear_start)
VALUES ($1, $2, $3, NULL, $4, $5, $6);
-- $1 = str(year) · $2 = description · $3 = 'O' · $4 = 1 · $5 = EndOfYear · $6 = str(year)

-- AY.6 (accounting_period/authorization.py:320-329) × 12 (bulan 1..12)
INSERT INTO transaction.accountingperiode
(fl_accountingyear, periode_code, description, periode_status, is_lastyearperiode,
 pcode_accday_start, pcode_accday_end, fl_accountingperiode_start, fl_accountingyear_start)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9);
-- $2 = bulan · $3 = '<Nama bulan> <year>' · $4 = 'O' · $5 = 'T' bila bulan = EndOfYear else 'F' · $6 = 1 · $7 = EndOfMonth · $8 = bulan · $9 = str(year)

-- AY.7 (accounting_period/authorization.py:330-343) executemany × 365/366 baris
INSERT INTO transaction.accountingday
(fl_accountingyear, fl_accountingperiode, periode_code, datevalue, description,
 periode_status, isworkday, islastperiod)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8);
-- $3 = tanggal dalam bulan · $4 = datetime 00:00 · $5 = '<d> <Bulan> <year>' · $6 = 'C' (libur) | 'O' · $7 = 'F' (libur) | 'T'
-- $8 = 'T' bila d == min(EndOfMonth, jumlah hari bulan) else 'F'

-- AY.8 (accounting_period/authorization.py:345-349) hanya bila budget_exists = False
INSERT INTO transaction.budgetperiod (periodid, periodvalue, isopen, parentperiodid)
VALUES (nextval('transaction.seq_budgetperiod'), $1, 'T', NULL) RETURNING periodid;

-- AY.9 (accounting_period/authorization.py:350-355) × 12
INSERT INTO transaction.budgetperiod (periodid, periodvalue, isopen, parentperiodid)
VALUES (nextval('transaction.seq_budgetperiod'), $1, 'T', $2);        -- $1 = bulan 1..12, $2 = root.periodid
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `transaction.parameter` | AY.1 | | | |
| `transaction.accountingyear` | AY.2, AY.3 | AY.5 | | |
| `transaction.accountingperiode` | | AY.6 | | |
| `transaction.accountingday` | | AY.7 | | |
| `transaction.budgetperiod` | AY.4 | AY.8, AY.9 | | |

### Kegagalan

`ValueError` (tahun sudah ada / bukan `max+1` / parameter periode tak valid / payload tak valid) atau DB error ⇒ rollback seluruh kalender ⇒ `PENDING` + `dispatch_error`. Satu transaksi ⇒ tak ada tahun setengah jadi. Dispatch ulang setelah sukses ditolak `AY.2` ('sudah ada') ⇒ tak ada duplikasi.

### Rujukan & Catatan review

- TSD: **belum ada**. Desain: `docs/todos/2026-12-08-001-periode-akuntansi-tahap2/{specs,plan,MIGRATION_ANALYSIS}.md` (Y1–Y7). Memori proyek: "Periode Akuntansi decisions" — tahap 2 = Buat Tahun + libur via maker-checker.
- Ketentuan bisnis: tahun hanya boleh `max(accountingyear)+1`; kalender dibangun penuh (12 bulan, 365/366 hari, hari libur menjadi `periode_status='C'`/`isworkday='F'`); `budgetperiod` root + 12 bulan dibuat bila belum ada.
- Tabel `accounting.*` usang (berhenti 2013) — dispatcher memakai `transaction.*` (`service.py:6-8`).
- `fl_current_periode` selalu `NULL` pada tahun baru (AY.5).
- ⚠ Hari libur dari payload tidak divalidasi terhadap daftar libur nasional; hanya terhadap tahun.

---

<a id="accounting_day_update"></a>
## accounting_day_update — Tandai Hari Libur / Hari Kerja

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `master/accounting_period/authorization.py:dispatch_day_update` :359-384 (+ `_validate_day` :193-208, `_lock_day_rows` :151-178, `_has_journal_on` :181-190) |
| Layar & menu key | Parameter → Periode Akuntansi → ubah hari, `finance.parameter.accounting_period.edit_day` (`menu-keys.ts:85`); BFF `_ENTITY_MENU` (`monitoring.py:46`); entity **global** (`_GLOBAL_ONLY_ENTITIES`) |
| Menu approver | `finance.approval.accounting_period` aksi `edit` (`monitoring.py:90`) |
| Limit / `transactioncode` | Tidak ada ⇒ selalu `PENDING` |
| `pass_authorizer` | Tidak |
| Hold guard | `day_update_submit_guard` :262-295: advisory lock `acc_period:day:{tanggal}` + **kunci posting shared** (`acquire_posting_lock`), 409 bila `accounting_day_update` lain untuk tanggal sama PENDING/PROCESSING (`_hold_exists` dengan `payload->>'date'`), `_validate_day(for_update=True)`, stempel `payload.before` |
| `result_entity_id` | `YYYYMMDD` sebagai int (`int(target.strftime('%Y%m%d'))`, `:384`) |
| Batas transaksi | Satu `async with transaction()` (`:363`); advisory lock `acc_period:day:{tanggal}` + `pg_advisory_xact_lock_shared(hashtext('isf:accounting_close'))` (bersama-sama dengan posting; saling-eksklusif dengan chunk Tutup Buku/BackDate yang mengambil kunci exclusive); `FOR UPDATE` baris `accountingday` target |
| Payload dibaca | `date` (ISO), `is_workday` (bool), `description` (opsional; bila `None` tidak diubah). `before`/`summary` dibuang oleh `canonical_day_payload` (:107-125) |

### Pseudo-code

```python
def dispatch_day_update(payload, user_id, branch_code):
    target, is_workday, description, has_desc = canonical_day_payload(copy(payload))
    with db.begin():                                                          # :363
        sql("AD.0", f'acc_period:day:{target}')                               # advisory lock per tanggal
        sql("AD.1")                                                           # kunci shared Tutup Buku
        active = sql("AD.2")                                                  # hari aktif (periode_status='A'), tepat 1 baris
        tolak_if(len(active) != 1, 'Hari aktif tidak ditemukan')
        row = sql("AD.3", target)                                             # FOR UPDATE
        tolak_if(row is None, 'Tanggal tidak ada di kalender akuntansi')
        tolak_if(target <= active_date, 'Hanya hari setelah tanggal aktif … yang dapat diubah')
        tolak_if(not (status == 'O' or (status == 'C' and not workday)), "Hari berstatus '…' tidak dapat diubah")
        tolak_if(not changed, 'Tidak ada perubahan')
        if currently_workday and not is_workday and sql("AD.4", target):      # sudah ada jurnal di hari itu
            tolak('Sudah ada jurnal pada tanggal …; tidak dapat dijadikan hari libur')
        sql("AD.5", flag, status, [description], periode_code, fl_accountingperiode, fl_accountingyear)
    return int(target.strftime('%Y%m%d'))
```

### SQL

```sql
-- AD.0 (accounting_period/authorization.py:364-366)
SELECT pg_advisory_xact_lock(hashtext($1));                        -- $1 = 'acc_period:day:YYYY-MM-DD'

-- AD.1 (app/shared/accounting/close_lock.py:21-23, dipanggil authorization.py:367)
SELECT pg_advisory_xact_lock_shared(hashtext($1));                 -- $1 = 'isf:accounting_close'

-- AD.2 (accounting_period/authorization.py:156-159) — dibaca TANPA FOR UPDATE (tak menahan Tutup Buku legacy)
SELECT datevalue FROM transaction.accountingday WHERE periode_status = 'A';

-- AD.3 (accounting_period/authorization.py:164-169)
SELECT fl_accountingyear, fl_accountingperiode, periode_code, description,
periode_status, isworkday FROM transaction.accountingday
WHERE datevalue = CAST($1 AS TIMESTAMP) FOR UPDATE;                -- $1 = datetime 00:00 hari target

-- AD.4 (accounting_period/authorization.py:184-189) hanya bila hari kerja → libur
SELECT 1 AS x FROM transaction.journal
WHERE (journal_date >= $1 AND journal_date < $2)
   OR (journal_date_posting >= $1 AND journal_date_posting < $2) LIMIT 1;      -- $1 = 00:00 target, $2 = +1 hari

-- AD.5 (accounting_period/authorization.py:371-383) — bentuk hasil
UPDATE transaction.accountingday SET isworkday = $1, periode_status = $2[, description = $3]
WHERE periode_code = $n-2 AND fl_accountingperiode = $n-1 AND fl_accountingyear = $n;
-- $1 = 'T' | 'F' · $2 = 'O' (jadi hari kerja) | 'C' (jadi libur) · klausa description hanya bila payload memuat `description`
-- (SQL dibangun dinamis: sets = ['isworkday = $1','periode_status = $2'] + opsional 'description = $3')
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `transaction.accountingday` | AD.2, AD.3 | | AD.5 | |
| `transaction.journal` | AD.4 | | | |

### Kegagalan

Semua `ValueError` ⇒ rollback ⇒ `PENDING` + `dispatch_error` ('Hari … berstatus … tidak dapat diubah', 'Tidak ada perubahan', 'Sudah ada jurnal …'). Satu UPDATE tunggal ⇒ tak ada parsial. Pesan "Tidak ada perubahan" juga muncul bila dispatch diulang setelah sukses ⇒ tak ada efek ganda.

### Rujukan & Catatan review

- TSD: **belum ada**. Desain: `docs/todos/2026-12-08-001-periode-akuntansi-tahap2/`.
- Koeksistensi dengan Tutup Buku: hari ≤ hari aktif tidak pernah disentuh (`:172-173`); `dailybalance`, `journal` tidak ditulis. Precheck Tutup Buku memblokir bila ada `accounting_day_update` tertunda di rentang (`PENDING_DAY_UPDATE`, `closing/precheck.py:385-398`).
- `_has_journal_on` memakai batas atas eksklusif (`:183`, komentar "bug legacy inklusif").
- ⚠ AD.2 sengaja tanpa `FOR UPDATE`; antara AD.2 dan AD.5 hari aktif bisa maju oleh Tutup Buku legacy — dikunci oleh AD.1 hanya terhadap Tutup Buku **isf-app**, bukan proses legacy (komentar `:154-155`).

---

<a id="accounting_close_day"></a>
## accounting_close_day — Tutup Buku

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `closing/authorization.py:dispatch_close_day` :688-724 → `_prepare_close_run` :587-650 → per chunk `_close_one_chunk` :653-685 → `close_chunk_sql` :529-538 |
| Layar & menu key | Tutup Buku (`finance.closing.close_day`, `menu-keys.ts:51`); BFF route dedikasi `bff-api …/finance/closing.py` (`_MENU_CLOSE_DAY`) + `_ENTITY_MENU` (`monitoring.py:48`). Entity **global** |
| Menu approver | `finance.approval.closing` aksi `edit` (ADM; SPVACC masuk `deny_entity_type`) — `monitoring.py:72, 92` |
| Limit / `transactioncode` | Tidak ada ⇒ selalu `PENDING` |
| `pass_authorizer` | Tidak; approver dicari lewat `run_token` → `approval_log` (`_submission_and_approver` :543-556) untuk dicatat di run log |
| Hold guard | `close_day_submit_guard` :210-249: saklar `ACCOUNTING_CLOSE_ENABLED` (`closing/service.py:31-37`, default **false**, `shared/config.py:16`) **dan** `ACCOUNTING_PERIOD_CHECK_ENABLED`, advisory lock `acc_close:submit`, hold **bersama** Tutup Buku/BackDate (409), `expected_active_date` = hari aktif, `validate_close`, `precheck_close` penuh (422), stempel `run_token` (UUID) + `summary` |
| `result_entity_id` | `accounting_close_run.id` (int, `:724`) |
| Batas transaksi | **BUKAN satu transaksi**: (1) `_prepare_close_run` = transaksi sendiri (lock K exclusive, upsert run); (2) **satu transaksi per chunk bulanan** (`_close_one_chunk` :654, lock K exclusive `pg_advisory_xact_lock(hashtext('isf:accounting_close'))`, `get_active_date(for_update=True)`); (3) UPDATE status run `DONE` transaksi terpisah (`:715-720`); (4) heartbeat submission transaksi terpisah (`_heartbeat_submission` :571-582). Tiap chunk commit sendiri ⇒ progres parsial **disengaja** dan bisa di-resume |
| Payload dibaca | `process_date` (ISO), `expected_active_date` (ISO), `notes` (≤200), `run_token` (UUID, distempel guard). `summary` dibuang oleh `canonical_close_payload` (:102-122) |

### Pseudo-code

```python
def dispatch_close_day(payload, user_id, branch_code):
    require_enabled()                                           # V0 — ClosingDisabledError bila saklar mati
    run_token = parse_run_token(payload)                        # UUID wajib
    process_date, expected, notes = canonical_close_payload(copy(payload))
    actor = require_actor(user_id)
    try:
        run, chunks = prepare_close_run(run_token, process_date, expected, notes, actor)   # transaksi #1
    except Exception as e:
        mark_run_failed(run_token, safe_error(e)); raise
    if chunks is None: return run.id                            # run sudah DONE (idempoten)
    try:
        for (c_start, c_end) in chunks:                         # berurutan
            close_one_chunk(run.id, c_start, c_end)             # transaksi per chunk (commit tiap chunk)
            heartbeat_submission(run.submission_id)             # cegah sweeper 15 menit
        sql("CD.RUN.DONE", run.id)                              # transaksi terpisah
    except Exception as e:
        mark_run_failed(run_token, safe_error(e)); raise        # chunk yang sudah commit TETAP
    return run.id

def prepare_close_run(...):                                     # :587-650
    with db.begin():
        sql("CD.P0")                                            # kunci K exclusive
        require_enabled()
        sub_id, approver = sql("CD.P1", 'accounting_close_day', run_token), sql("CD.P2", sub_id)
        active = get_active_date()                              # sql("CL.1")
        run = sql("CD.P3", run_token)                           # FOR UPDATE
        if run is None:
            tolak_if(active != expected, ActiveDateChangedError)         # V3
            run = sql("CD.P4", ...)                             # INSERT run 'CLOSE' RUNNING ON CONFLICT DO NOTHING
            tolak_if(run is None, 'Run tutup buku sedang dibuat proses lain; coba lagi')
        else:
            tolak_if(run.action != 'CLOSE' or run.process_date != process_date, 'run_token tidak cocok …')
            if run.status == 'DONE': return run, None
            if run.last_done_date == process_date:
                sql("CD.P5", run.id); return run, None          # chunk terakhir commit, tinggal status
            resumed_ok = (active == expected) or (last_done and active == next_workday_after(read_calendar(last_done), last_done))
            tolak_if(not resumed_ok, ActiveDateChangedError)
            sql("CD.P6", ...)                                   # status RUNNING, error NULL, heartbeat
        chunks = validate_close(active, process_date)           # V1,V4,V5,V6 (lihat Helper)
        sql("CD.P7", run.id, len(chunks))                       # chunks_total = chunks_done + n
        return run, chunks

def close_one_chunk(run_id, c_start, c_end):                    # :653-685, SATU transaksi
    with db.begin():
        sql("CD.C0")                                            # kunci K exclusive (S0)
        require_enabled()
        active = sql("CL.1 FOR UPDATE")                         # S0b
        tolak_if(active != c_start, 'Hari aktif … tidak sesuai awal chunk …; proses dihentikan')
        tolak_if(sql("CD.C1", c_start), 'Daily balance untuk tanggal ≥ … sudah ada')    # S0c
        issues = precheck_close(c_start, c_end)                 # S0d — 14 cek (lihat Helper §H.PRECHECK)
        tolak_if(has_errors(issues), f'Precheck gagal: {first_error}')
        next_day = next_workday_after(read_calendar(c_end), c_end)
        tolak_if(next_day is None, 'Tidak ada hari kerja berikutnya … Buat tahun akuntansi … terlebih dahulu')
        sql("S1a"); sql("S1b")                                  # balance_sign
        sql("S2", c_start, c_end); sql("S3", c_start, c_end)    # INSERT dailybalance (+ CPA)
        sql("S4", c_start, c_end)                               # trial_balance / harilalu
        snapshot_accountinstance(c_end)                         # S5: SNAP.1–SNAP.3
        set_active_day(next_day)                                # S6: SAD.1–SAD.9
        sql("CD.C2", run_id, c_end)                             # S7 — last_done_date, chunks_done+1
```

### SQL (berurutan)

Urutan eksekusi dalam satu chunk: `CD.C0` → `CL.1` (FOR UPDATE) → `CD.C1` → `PC.*` (§H.PRECHECK) → `CL.2`(kalender) → `S1a` → `S1b` → `S2` → `S3` → `S4` → `SNAP.1` → `SNAP.2` → `SNAP.3` → `SAD.1–SAD.9` → `CD.C2`. SQL `S1a…S4`, `SNAP.*`, `SAD.*`, `CL.*`, `PC.*` didokumentasikan **sekali** di [Helper bersama](#helper-bersama) (dipakai juga oleh `accounting_backdate`).

```sql
-- CD.P0 / CD.C0 (app/shared/accounting/close_lock.py:18, 21) kunci exclusive Tutup Buku
SELECT pg_advisory_xact_lock(hashtext($1));                        -- $1 = 'isf:accounting_close'

-- CD.P1 (closing/authorization.py:544-548 via _submission_and_approver) cari submission lewat run_token
SELECT id FROM otorisasi.submission WHERE entity_type = $1
AND payload->>'run_token' = $2 ORDER BY id DESC LIMIT 1;           -- $1 = 'accounting_close_day'

-- CD.P2 (closing/authorization.py:551-555) approver terakhir
SELECT authorizer_id FROM otorisasi.approval_log WHERE submission_id = $1 AND status = 'APPROVED'
ORDER BY id DESC LIMIT 1;

-- CD.P3 (closing/authorization.py:598-602)
SELECT id, action, status, from_date, process_date, last_done_date, chunks_done
FROM transaction.accounting_close_run WHERE run_token = CAST($1 AS UUID) FOR UPDATE;

-- CD.P4 (closing/authorization.py:606-614) run baru
INSERT INTO transaction.accounting_close_run (run_token, action, submission_id, from_date, process_date,
  status, notes, inputer_id, approver_id, heartbeat_at)
VALUES (CAST($1 AS UUID), 'CLOSE', $2, $3, $4, 'RUNNING', $5, $6, $7, NOW())
ON CONFLICT (run_token) DO NOTHING
RETURNING id, action, status, from_date, process_date, last_done_date, chunks_done;
-- $3 = hari aktif · $4 = process_date · $5 = notes · $6 = actor[:30] (MAKER) · $7 = approver[:30]

-- CD.P5 (closing/authorization.py:625-628) hanya bila last_done_date == process_date
UPDATE transaction.accounting_close_run SET status = 'DONE', error = NULL, finished_at = NOW() WHERE id = $1;

-- CD.P6 (closing/authorization.py:637-642) resume
UPDATE transaction.accounting_close_run SET status = 'RUNNING', error = NULL, heartbeat_at = NOW(),
  approver_id = COALESCE($2, approver_id), submission_id = COALESCE(submission_id, $3)
WHERE id = $1;

-- CD.P7 (closing/authorization.py:644-647)
UPDATE transaction.accounting_close_run SET chunks_total = chunks_done + $2 WHERE id = $1;

-- CD.C1 (closing/authorization.py:662-665) S0c — dailybalance sudah ada?
SELECT 1 AS x FROM transaction.dailybalance WHERE datevalue >= $1 LIMIT 1;      -- $1 = c_start

-- CD.C2 (closing/authorization.py:679-683) S7 — per chunk, di transaksi chunk
UPDATE transaction.accounting_close_run SET last_done_date = $2, chunks_done = chunks_done + 1,
heartbeat_at = NOW() WHERE id = $1;

-- CD.RUN.DONE (closing/authorization.py:716-719) setelah seluruh chunk (transaksi terpisah)
UPDATE transaction.accounting_close_run SET status = 'DONE', error = NULL, finished_at = NOW(),
heartbeat_at = NOW() WHERE id = $1;

-- CD.HB (closing/authorization.py:577-579) heartbeat submission, setiap chunk selesai (transaksi terpisah)
UPDATE otorisasi.submission SET updated_at = NOW() WHERE id = $1 AND status = 'PROCESSING';

-- CD.FAIL (closing/authorization.py:562-565) jalur gagal (transaksi terpisah) — mark_run_failed
UPDATE transaction.accounting_close_run SET status = 'FAILED', error = $2, heartbeat_at = NOW()
WHERE run_token = CAST($1 AS UUID) AND status <> 'DONE';                         -- $2 = pesan[:500]
```

Kondisi dinamis: rencana chunk `plan_chunks` (`closing/service.py:86-118`) = satu chunk per bulan kalender (diperluas melewati hari libur awal bulan berikutnya, dibatasi `process_date`); jumlah chunk = `chunks_total`.

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `transaction.accounting_close_run` | CD.P3 | CD.P4 | CD.P5–P7, CD.C2, CD.RUN.DONE, CD.FAIL | |
| `otorisasi.submission` / `approval_log` | CD.P1, CD.P2, PC.8, PC.10 | | CD.HB | |
| `transaction.dailybalance` | CD.C1, PC.7 | S2, S3 | S4 | |
| `transaction.accountinstance` | S2/S3 (subquery) | | S1a, S1b, SNAP.3 | |
| `transaction.snapshot_accountinstance` | | SNAP.2 | | SNAP.1 |
| `transaction.accountingday` / `accountingperiode` / `accountingyear` | CL.*, PC.4, PC.5, PC.6 | | SAD.1–SAD.9 | |
| `transaction.journal`, `journalitem`, `transaction`, `transactionitem`, `batchupload`, `batchuploaditem` | PC.1–PC.4, PC.6, PC.9 (S2/S3 baca `journal*`, `journalitem`) | | | |

### Kegagalan

| Kondisi | Exception | Akibat |
|---|---|---|
| Saklar mati (`ACCOUNTING_CLOSE_ENABLED=false`, default) | `ClosingDisabledError(ValueError)` | `PENDING` + `dispatch_error`; guard submit sudah menolak 409 lebih dulu |
| Hari aktif berubah / tak sesuai awal chunk | `ActiveDateChangedError` / `ValueError` | run `FAILED`; submission `PENDING`; **chunk yang sudah commit tetap** |
| Precheck gagal di chunk N | `ValueError('Precheck gagal: …')` | idem |
| Tidak ada hari kerja berikutnya | `ValueError` | idem |
| Timeout 600 dtk per statement / error DB | asyncpg exception | rollback chunk berjalan saja |

**Risiko parsial/ganda (penting):** karena commit per chunk, kegagalan di chunk N meninggalkan chunk `1..N-1` **sudah ditutup permanen** (hari aktif sudah maju, `dailybalance` terisi). `revert_processing` ([00#cell-b6](../finance/00-authorization.md#cell-b6)) melepas klaim ⇒ approve ulang menjalankan dispatcher lagi, dan `_prepare_close_run` **melanjutkan** (resume rule `:630-636`: hari aktif = `expected` ATAU hari kerja setelah `last_done_date`) — bukan mengulang dari awal. Pengaman anti-ganda: `CD.C1` (S0c) menolak bila `dailybalance` ≥ `c_start` sudah ada, serta `UNIQUE(run_token)` + `ON CONFLICT DO NOTHING`. Detail `dispatched_at`/`PERLU_CEK_MANUAL` untuk submission lama: lihat [00#cell-b8](../finance/00-authorization.md#cell-b8) (heartbeat CD.HB mencegah sweeper memicu `PERLU_CEK_MANUAL` di tengah proses).

### Rujukan & Catatan review

- TSD: **belum ada**. Desain: `docs/todos/2026-12-09-001-tutup-buku-backdate/{specs,plan,SECURITY-REVIEW,parity-gl}.md`; port dari legacy `CloseDay.py`, `accounting_period.py` (komentar sumber di `authorization.py:1-12`).
- Deviasi dari legacy (tercatat di kode, `:10-11`): CPA digabung (S3), precheck seluruh rentang (legacy hanya hari pertama), snapshot `NULL`→0.0 memakai `IS NULL`, chunk per bulan + lock K.
- ⚠ **Saklar default mati** (`ACCOUNTING_CLOSE_ENABLED=false`) — produksi tetap menutup buku lewat aplikasi lama sampai cutover; dispatcher ini praktis tidak aktif di produksi.
- ⚠ `service.is_enabled()` juga mati bila `ACCOUNTING_PERIOD_CHECK_ENABLED=false` (review keamanan N4).
- ⚠ `S2`/`S3` memakai `INSERT … SELECT` besar tanpa batas baris ⇒ durasi proporsional volume jurnal per bulan; timeout 600 dtk per statement.
- `inputer_id` pada run log = `actor` (maker) dan `approver_id` dari `approval_log` — jejak audit lengkap.

---

<a id="accounting_backdate"></a>
## accounting_backdate — BackDate (buka kembali hari tertutup)

| Item | Nilai |
|---|---|
| Fungsi dispatcher | `closing/authorization.py:dispatch_backdate` :766-813 → `backdate_sql` :751-763 → `snapshot_accountinstance` :510-514 |
| Layar & menu key | BackDate, `finance.closing.backdate` (`menu-keys.ts:52`); BFF `closing.py` (`_MENU_BACKDATE`) + `_ENTITY_MENU` (`monitoring.py:49`). Entity **global** |
| Menu approver | `finance.approval.closing` aksi `edit` (ADM) |
| Limit / `transactioncode` | Tidak ada ⇒ selalu `PENDING` |
| `pass_authorizer` | Tidak (approver dibaca lewat `run_token`, `:788`) |
| Hold guard | `backdate_submit_guard` :252-292: saklar, kanonisasi (alasan 10–200 karakter), lock `acc_close:submit`, hold **bersama** (409), `validate_backdate`, stempel `run_token` + `summary` (`COUNT(*) FROM dailybalance WHERE datevalue > snapshot` untuk pratinjau) |
| `result_entity_id` | `accounting_close_run.id` (`:810`) |
| Batas transaksi | **Satu transaksi** (`:775`) seluruh BackDate: lock K exclusive (`acquire_close_lock`, `:776`) + `get_active_date(for_update=True)` (`:784`). Gagal ⇒ rollback penuh, lalu run `FAILED` dicatat **di luar** transaksi (`_record_backdate_failure` :816-836) |
| Payload dibaca | `process_date` (tanggal buka), `expected_active_date`, `reason` (10–200 karakter; ditulis ke kolom `notes` run), `run_token` |

### Pseudo-code

```python
def dispatch_backdate(payload, user_id, branch_code):
    require_enabled()                                            # B0
    run_token = parse_run_token(payload)
    process_date, expected, reason = canonical_backdate_payload(copy(payload))
    actor = require_actor(user_id)
    try:
        with db.begin():                                         # :775 — SATU transaksi
            sql("CD.C0")                                         # D0: kunci K exclusive
            require_enabled()
            if done := sql("BKD.1", run_token): return done.id   # idempoten
            active = sql("CL.1 FOR UPDATE")
            tolak_if(active != expected, ActiveDateChangedError) # B2
            validate_backdate(active, process_date)              # B1,B3,B4,B7 — lihat bawah
            sub_id, approver = sql("CD.P1", 'accounting_backdate', run_token), sql("CD.P2", sub_id)
            run = sql("BKD.2", ...)                              # D1: INSERT run 'BACKDATE' RUNNING ON CONFLICT DO UPDATE
            snapshot = process_date - 1 hari
            snapshot_accountinstance(snapshot)                   # D2–D4: SNAP.1–SNAP.3
            sql("BKD.3", snapshot)                               # D5: DELETE dailybalance > snapshot
            sql("BKD.4", snapshot)                               # DELETE dailyprojectbalance > snapshot
            sql("BKD.D6a", process_date); sql("BKD.D6b", process_date)          # accountingday
            sql("BKD.D7a", month, str(year)); sql("BKD.D7b", month, str(year)) # accountingperiode
            sql("BKD.D8a", str(year)); sql("BKD.D8b", str(year))               # accountingyear
            sql("BKD.5", run.id, process_date)                   # D9: run DONE
        return run.id
    except Exception as e:
        record_backdate_failure(...)                             # INSERT run FAILED (transaksi terpisah)
        raise

def validate_backdate(active, process_date):                     # :183-197
    day = sql("CL.0", process_date)                              # tolak 'Tanggal tidak ada di kalender akuntansi'
    tolak_if(process_date > active - 1 hari, 'Tanggal buka harus lebih kecil atau sama dengan tanggal tutup buku terakhir (…)')   # B1
    tolak_if(process_date > today_wib, 'Tanggal proses tidak boleh lebih besar dari tanggal hari ini')                             # B3
    tolak_if(day.isworkday != 'T', 'Tanggal buka harus hari kerja')                                                                # B7
```

### SQL (berurutan)

`CD.C0` → `CL.1 FOR UPDATE` → `CL.0` → `CD.P1` → `CD.P2` → `BKD.1`/`BKD.2` → `SNAP.1`, `SNAP.2`, `SNAP.3` → `BKD.3` → `BKD.4` → `BKD.D6a/b` → `BKD.D7a/b` → `BKD.D8a/b` → `BKD.5`. (`CD.*`, `CL.*`, `SNAP.*` di [Helper bersama](#helper-bersama) dan [accounting_close_day](#accounting_close_day).)

```sql
-- BKD.1 (closing/authorization.py:778-781) sudah selesai?
SELECT id FROM transaction.accounting_close_run WHERE run_token = CAST($1 AS UUID) AND status = 'DONE';

-- BKD.2 (closing/authorization.py:789-799) D1
INSERT INTO transaction.accounting_close_run (run_token, action, submission_id, from_date, process_date,
  chunks_total, status, notes, inputer_id, approver_id, heartbeat_at)
VALUES (CAST($1 AS UUID), 'BACKDATE', $2, $3, $4, 1, 'RUNNING', $5, $6, $7, NOW())
ON CONFLICT (run_token) DO UPDATE SET status = EXCLUDED.status, error = NULL,
  from_date = EXCLUDED.from_date, approver_id = EXCLUDED.approver_id,
  heartbeat_at = NOW()
RETURNING id;
-- $3 = hari aktif sekarang · $4 = process_date · $5 = reason · $6 = actor[:30] · $7 = approver[:30]

-- BKD.3 (closing/authorization.py:729, dieksekusi :755) D5
DELETE FROM transaction.dailybalance WHERE datevalue > $1;                      -- $1 = process_date − 1 hari

-- BKD.4 (closing/authorization.py:730, dieksekusi :756)
DELETE FROM transaction.dailyprojectbalance WHERE datevalue > $1;

-- BKD.D6a (closing/authorization.py:733-734) D6
UPDATE transaction.accountingday SET periode_status = 'O'
WHERE ((periode_status = 'C' AND isworkday = 'T') OR periode_status = 'A') AND datevalue > $1;     -- $1 = process_date

-- BKD.D6b (closing/authorization.py:735)
UPDATE transaction.accountingday SET periode_status = 'A' WHERE datevalue = $1;

-- BKD.D7a (closing/authorization.py:739-740) D7 — $1 = bulan (int), $2 = str(tahun)
UPDATE transaction.accountingperiode SET periode_status = 'O'
WHERE (periode_code > $1 AND fl_accountingyear = $2) OR (fl_accountingyear > $2);

-- BKD.D7b (closing/authorization.py:741-742)
UPDATE transaction.accountingperiode SET periode_status = 'A'
WHERE periode_code = $1 AND fl_accountingyear = $2;

-- BKD.D8a (closing/authorization.py:746) D8 — $1 = str(tahun)
UPDATE transaction.accountingyear SET periode_status = 'O' WHERE periode_code > $1;

-- BKD.D8b (closing/authorization.py:747)
UPDATE transaction.accountingyear SET periode_status = 'A' WHERE periode_code = $1;

-- BKD.5 (closing/authorization.py:801-805) D9
UPDATE transaction.accounting_close_run SET status = 'DONE', last_done_date = $2, chunks_done = 1,
finished_at = NOW(), heartbeat_at = NOW() WHERE id = $1;

-- BKD.FAIL (closing/authorization.py:826-834) jalur gagal — TRANSAKSI TERPISAH setelah rollback
INSERT INTO transaction.accounting_close_run (run_token, action, from_date, process_date, status, error,
  notes, inputer_id, heartbeat_at)
VALUES (CAST($1 AS UUID), 'BACKDATE', $2, $3, 'FAILED', $4, $5, $6, NOW())
ON CONFLICT (run_token) DO UPDATE SET status = 'FAILED', error = EXCLUDED.error,
  heartbeat_at = NOW()
WHERE transaction.accounting_close_run.status <> 'DONE';
```

### Matriks tabel

| Tabel | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|
| `transaction.accounting_close_run` | BKD.1 | BKD.2, BKD.FAIL | BKD.2 (upsert), BKD.5 | |
| `transaction.dailybalance` | SNAP.2 (subquery) | | | **BKD.3** |
| `transaction.dailyprojectbalance` | | | | **BKD.4** |
| `transaction.snapshot_accountinstance` | | SNAP.2 | | SNAP.1 |
| `transaction.accountinstance` | SNAP.2 | | SNAP.3 | |
| `transaction.accountingday` / `accountingperiode` / `accountingyear` | CL.0, CL.1 | | BKD.D6–D8 | |
| `otorisasi.submission` / `approval_log` | CD.P1, CD.P2 | | | |

### Kegagalan

`ClosingDisabledError`, `ActiveDateChangedError`, `ValueError` (tanggal tak valid / bukan hari kerja / `> tutup buku terakhir`), DB error ⇒ rollback **seluruh** BackDate (tak ada parsial) ⇒ run `FAILED` (transaksi terpisah) ⇒ submission `PENDING` + `dispatch_error`. Dispatch ulang setelah `DONE` mengembalikan `run.id` yang sama (BKD.1) ⇒ tak ada penghapusan ganda.

### Rujukan & Catatan review

- TSD: **belum ada**. Desain & parity: `docs/todos/2026-12-09-001-tutup-buku-backdate/`; port dari legacy `BackDate.py` (`authorization.py:9`).
- Deviasi disetujui: BackDate hanya ke **hari kerja** (B7).
- ⚠ **Operasi destruktif**: BKD.3 menghapus seluruh `dailybalance` setelah tanggal snapshot; `summary.dailybalance_rows_deleted` (guard) adalah hitungan saat **submit**, bisa berbeda saat approve.
- ⚠ Saklar default mati (lihat accounting_close_day).
- Pesan "(…)" pada B1 memuat `fmt(last_closed)` (`DD-MM-YYYY`).

---

<a id="helper-bersama"></a>
## Helper bersama

Dokumentasi **sekali** untuk helper yang dipakai lebih dari satu dispatcher dalam grup ini.

| Helper | Dipakai oleh | Anchor |
|---|---|---|
| `cash_authz.dispatch` + `validate_against_db` (`master/cash_authz.py`) | `cash_branch`, `petty_cash` | [§H.CASH](#h-cash) |
| Pembacaan kalender & hari aktif (`closing/service.py`) | `accounting_close_day`, `accounting_backdate` | [§H.CLOSE-READ](#h-close-read) |
| SQL Tutup Buku S1–S4 (`closing/authorization.py:307-418`) | `accounting_close_day` | [§H.CLOSE-SQL](#h-close-sql) |
| `snapshot_accountinstance` (SNAP) & `set_active_day` (SAD) | `accounting_close_day` (S5, S6), `accounting_backdate` (D2–D4 = SNAP) | [§H.CLOSE-SQL](#h-close-sql) |
| `precheck_close` (`closing/precheck.py:171-410`) | `accounting_close_day` (guard + tiap chunk) | [§H.PRECHECK](#h-precheck) |
| Kunci K `close_lock` (`app/shared/accounting/close_lock.py`) | `accounting_close_day`, `accounting_backdate` (exclusive); `accounting_day_update` + semua transaksi posting (shared) | — (SQL di CD.C0 / AD.1) |

<a id="h-cash"></a>
### H.CASH — `cash_authz` (Kas Besar `'R'` & Kas Kecil `'P'`)

Parameter: `$cash_type` = `'R'` (`cash_branch`) | `'P'` (`petty_cash`) — `KIND_TYPE` (`cash_authz.py:41`). Semua dijalankan di dalam satu `transaction()` (`dispatch` :351).

```sql
-- H.CASH.0 (master/cash_authz.py:166-168 _acquire_locks) — per key terurut (lock_keys :153-163)
SELECT pg_advisory_xact_lock(hashtext($1));
-- $1 ∈ 'cash:branch:{cabang}:{valuta}' (create cash_branch) · 'cash:acct:{account_no}' (edit/delete) · 'cash:code:{cash_code}' (create/edit bila cash_code)

-- H.CASH.1 (master/cash_authz.py:173-182 _lock_account) edit & delete
SELECT ca.accountno, fa.branchcode, fa.currencycode, fa.balance
FROM transaction.cashaccount ca
JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.accountno = $1 AND ca.cashaccounttype = $2
FOR UPDATE OF ca, fa;
-- baris kosong → "Rekening Kas Besar|Kas Kecil '…' tidak ditemukan"; TRIM(branchcode) ≠ cabang efektif → pesan sama (tak membocorkan cabang lain)

-- H.CASH.2 (master/cash_authz.py:248-251) delete — pemakaian
SELECT 1 AS used FROM transaction.accounttransactionitem WHERE accountno = $1 LIMIT 1;
-- ada → "Data tidak dapat dihapus karena menjadi referensi oleh data lain"; saldo ≠ 0/NULL (dari H.CASH.1, :254-255) → "Rekening yang masih memiliki saldo tidak dapat dihapus"

-- H.CASH.3 (master/cash_authz.py:360) create petty_cash — nomor urut
SELECT nextval('transaction.seq_pettycashid') AS seq;      -- account_no = 'PC.{cabang}.{valuta}.' || lpad(seq,4,'0')

-- H.CASH.4 (master/cash_authz.py:264-267) create — cabang aktif
SELECT 1 AS ok FROM transaction.branch WHERE branchcode = $1 AND isactive = 'T';

-- H.CASH.5 (master/cash_authz.py:270-273) create — valuta
SELECT 1 AS ok FROM transaction.currency WHERE currency_code = $1;

-- H.CASH.6 (master/cash_authz.py:277-286) create cash_branch saja — satu Kas Besar per cabang × valuta
SELECT ca.accountno
FROM transaction.cashaccount ca
JOIN transaction.financialaccount fa ON fa.accountno = ca.accountno
WHERE ca.cashaccounttype = 'R' AND fa.branchcode = $1 AND fa.currencycode = $2
LIMIT 1;

-- H.CASH.7 (master/cash_authz.py:290-293) create & edit — GL Interface harus akun detail
SELECT 1 AS ok FROM transaction.account WHERE account_code = $1 AND is_detail = 'T';

-- H.CASH.8a (master/cash_authz.py:298-303) create — kode kas unik (hanya bila cash_code terisi)
SELECT accountno FROM transaction.cashaccount WHERE cashcode = $1 LIMIT 1;
-- H.CASH.8b (edit) — sama + ' AND accountno <> $2' (kecualikan dirinya)
SELECT accountno FROM transaction.cashaccount WHERE cashcode = $1 AND accountno <> $2 LIMIT 1;

-- H.CASH.8c (master/cash_authz.py:306-310) create & edit petty_cash — pemegang kas (bila holder_username)
SELECT 1 AS ok FROM enterprise.userapp WHERE UPPER(id_user) = $1;

-- H.CASH.9 (master/cash_authz.py:362-365) create — pastikan account_no belum ada
SELECT 1 AS used FROM transaction.financialaccount WHERE accountno = $1;

-- H.CASH.10 (master/cash_authz.py:367-377) create
INSERT INTO transaction.financialaccount
    (accountno, accountname, branchcode, currencycode,
     financialaccounttype, status, balance, balancedeposit, openingdate)
VALUES ($1, $2, $3, $4, 'C', 'A', 0, 0, $5);
-- $1 = 'BC.{cabang}.{valuta}' (cash_branch) | 'PC.{cabang}.{valuta}.{NNNN}' (petty_cash) · $5 = opening_date | date.today()

-- H.CASH.11 (master/cash_authz.py:378-388) create
INSERT INTO transaction.cashaccount
    (accountno, cashaccounttype, accountinterface, cashcode, accountcurrency,
     username, fundcategory)
VALUES ($1, $2, $3, $4, $5, $6, $7);
-- $2 = 'R' | 'P' · $3 = account_interface · $4 = cash_code|NULL · $5 = currency · $6 = holder_username|NULL (cash_branch: selalu NULL) · $7 = fund_category|NULL

-- H.CASH.12 (master/cash_authz.py:394-397) edit (kedua entity)
UPDATE transaction.financialaccount SET accountname = $1 WHERE accountno = $2;

-- H.CASH.13 (master/cash_authz.py:399-407) edit petty_cash
UPDATE transaction.cashaccount SET
    accountinterface = $1, cashcode = $2, username = $3, fundcategory = $4
WHERE accountno = $5 AND cashaccounttype = 'P';

-- H.CASH.14 (master/cash_authz.py:409-415) edit cash_branch
UPDATE transaction.cashaccount SET accountinterface = $1, cashcode = $2
WHERE accountno = $3 AND cashaccounttype = 'R';

-- H.CASH.15 (master/cash_authz.py:419-422) delete — urutan legacy: cashaccount dulu
DELETE FROM transaction.cashaccount WHERE accountno = $1 AND cashaccounttype = $2;

-- H.CASH.16 (master/cash_authz.py:423-426) delete
DELETE FROM transaction.financialaccount WHERE accountno = $1 AND financialaccounttype = 'C';
```

Validasi tanpa SQL (di `validate_against_db` :229-313): cabang payload (bila ada) harus = cabang submission (`:236-238`); edit: valuta payload (bila ada) harus = valuta rekening (`:258-261`).

<a id="h-close-read"></a>
### H.CLOSE-READ — pembacaan hari aktif & kalender (`closing/service.py`)

```sql
-- CL.1 (closing/service.py:123-130 read_active_dates; get_active_date :133 → tepat 1 baris, else "Hari aktif tidak ditemukan / lebih dari satu")
SELECT datevalue FROM transaction.accountingday WHERE periode_status = 'A';        -- dispatcher memakai varian + ' FOR UPDATE' (for_update=True)

-- CL.0 (closing/service.py:141-146 read_day)
SELECT fl_accountingyear, fl_accountingperiode, periode_code, periode_status, isworkday
FROM transaction.accountingday WHERE datevalue = $1;                                -- $1 = datetime 00:00

-- CL.2 (closing/service.py:149-154 read_calendar)
SELECT datevalue, isworkday FROM transaction.accountingday
WHERE datevalue >= $1 ORDER BY datevalue;
```

Validasi Tutup Buku `validate_close` (`authorization.py:163-180`, dipakai guard + `_prepare_close_run`): `CL.0` (tanggal ada di kalender) → `process_date > hari_aktif − 1 hari` (`last_closed_date`) → `process_date ≤ today (WIB)` → `CL.2` + `plan_chunks` (butuh hari kerja setelah `process_date`).

<a id="h-close-sql"></a>
### H.CLOSE-SQL — langkah Tutup Buku S1–S6 & snapshot (`closing/authorization.py:297-538`)

Urutan dalam satu chunk (`close_chunk_sql` :529-538): `S1a` → `S1b` → `S2` → `S3` → `S4` → `SNAP.1` → `SNAP.2` → `SNAP.3` → `SAD.1`–`SAD.9`. Semua dieksekusi `conn.execute(sql, …, timeout=600)` (`_exec` :499-500). Bind tanggal = `datetime` 00:00 (`ts()`).

```sql
-- S1a (authorization.py:308-313) prepareAccountInstance — tanda saldo akun A/X = -1
UPDATE transaction.accountinstance a SET balance_sign = -1
WHERE EXISTS (SELECT 1 FROM transaction.account
              WHERE account_code = a.account_code AND account_type IN ('A', 'X'))
  AND balance_sign IS NULL;

-- S1b (authorization.py:314-319) akun L/E/I = +1
UPDATE transaction.accountinstance a SET balance_sign = 1
WHERE EXISTS (SELECT 1 FROM transaction.account
              WHERE account_code = a.account_code AND account_type IN ('L', 'E', 'I'))
  AND balance_sign IS NULL;

-- S2 (authorization.py:322-351) insertDailyBalance — $1 = c_start, $2 = c_end ({_DB_COLS} diperluas)
INSERT INTO transaction.dailybalance (dailybalance_id, accountinstance_id, datevalue, fl_accountingyear, fl_accountingperiode, periode_code, debit, debit_ekuiv, credit, credit_ekuiv, balance, balance_ekuiv, balancecumulative, balancecumulative_ekuiv, balance_ratarata, balance_ratarata_ekuiv, balance_harilalu, balance_harilalu_ekuiv, trial_balance, trial_balance_ekuiv)
SELECT nextval('transaction.seq_dailybalance'), q.accountinstance_id, q.journal_date,
  d.fl_accountingyear, d.fl_accountingperiode, d.periode_code,
  q.debit, q.debit_ekuiv,
  q.credit, q.credit_ekuiv,
  q.balance, q.balance_ekuiv,
  COALESCE(q.lastbalance, 0.0) + SUM(q.balance) OVER (PARTITION BY q.accountinstance_id ORDER BY q.journal_date),
  COALESCE(q.lastbalance_ekuiv, 0.0) + SUM(q.balance_ekuiv) OVER (PARTITION BY q.accountinstance_id ORDER BY q.journal_date),
  0.0, 0.0,
  0.0, 0.0,
  q.balance, q.balance_ekuiv
FROM transaction.accountingday d, (
  SELECT i.accountinstance_id, j.journal_date,
    a.balance AS lastbalance, a.balance_ekuiv AS lastbalance_ekuiv,
    SUM(i.amount_debit) AS debit, SUM(i.amount_debit * i.nilai_kurs) AS debit_ekuiv,
    SUM(i.amount_credit) AS credit, SUM(i.amount_credit * i.nilai_kurs) AS credit_ekuiv,
    SUM((i.amount_credit - i.amount_debit) * a.balance_sign) AS balance,
    SUM((i.amount_credit - i.amount_debit) * a.balance_sign * i.nilai_kurs) AS balance_ekuiv
  FROM transaction.journalitem i
       INNER JOIN transaction.journal j ON i.fl_journal = j.journal_no
       INNER JOIN transaction.accountinstance a ON i.accountinstance_id = a.accountinstance_id
  WHERE j.journal_date >= $1
    AND j.journal_date <= $2
    AND NOT EXISTS (SELECT 1 FROM transaction.accountinstance c
                    WHERE c.fl_cpa_accountinstance = i.accountinstance_id)
  GROUP BY i.accountinstance_id, j.journal_date, a.balance, a.balance_ekuiv
  ) q
WHERE d.datevalue = q.journal_date;

-- S3 (authorization.py:355-407) insertCPADailyBalance DIGABUNG dengan jurnal langsung ke instance CPA — $1/$2 sama
INSERT INTO transaction.dailybalance (dailybalance_id, accountinstance_id, datevalue, fl_accountingyear, fl_accountingperiode, periode_code, debit, debit_ekuiv, credit, credit_ekuiv, balance, balance_ekuiv, balancecumulative, balancecumulative_ekuiv, balance_ratarata, balance_ratarata_ekuiv, balance_harilalu, balance_harilalu_ekuiv, trial_balance, trial_balance_ekuiv)
SELECT nextval('transaction.seq_dailybalance'), db.cpa_id,
  db.datevalue, db.fl_accountingyear, db.fl_accountingperiode, db.periode_code,
  db.debit, db.debit_ekuiv, db.credit, db.credit_ekuiv, db.balance, db.balance_ekuiv,
  COALESCE(db.lastbalance, 0.0) + SUM(db.balance) OVER (PARTITION BY db.cpa_id ORDER BY db.datevalue),
  COALESCE(db.lastbalance_ekuiv, 0.0) + SUM(db.balance_ekuiv) OVER (PARTITION BY db.cpa_id ORDER BY db.datevalue),
  db.balance_ratarata, db.balance_ratarata_ekuiv,
  0.0, 0.0,
  db.balance, db.balance_ekuiv
FROM (
  SELECT src.cpa_id, src.datevalue,
    d.periode_code, d.fl_accountingperiode, d.fl_accountingyear,
    aicpa.balance AS lastbalance, aicpa.balance_ekuiv AS lastbalance_ekuiv,
    SUM(src.debit) AS debit, SUM(src.debit_ekuiv) AS debit_ekuiv,
    SUM(src.credit) AS credit, SUM(src.credit_ekuiv) AS credit_ekuiv,
    SUM(src.balance) AS balance, SUM(src.balance_ekuiv) AS balance_ekuiv,
    SUM(src.balance_ratarata) AS balance_ratarata, SUM(src.balance_ratarata_ekuiv) AS balance_ratarata_ekuiv
  FROM (
    -- (a) peserta CPA (akun I/X) — CloseDay.py:287-311
    SELECT ai.fl_cpa_accountinstance AS cpa_id, d1.datevalue,
      d1.debit, d1.debit_ekuiv, d1.credit, d1.credit_ekuiv,
      d1.balance * ai.balance_sign AS balance,
      d1.balance_ekuiv * ai.balance_sign AS balance_ekuiv,
      d1.balance_ratarata * ai.balance_sign AS balance_ratarata,
      d1.balance_ratarata_ekuiv * ai.balance_sign AS balance_ratarata_ekuiv
    FROM transaction.dailybalance d1
      INNER JOIN transaction.accountinstance ai
        ON d1.accountinstance_id = ai.accountinstance_id AND ai.fl_cpa_accountinstance IS NOT NULL
    WHERE d1.datevalue >= $1
      AND d1.datevalue <= $2
    UNION ALL
    -- (b) jurnal langsung ke instance CPA (rumus S2 dengan balance_sign instance CPA)
    SELECT i.accountinstance_id AS cpa_id, j.journal_date AS datevalue,
      i.amount_debit, i.amount_debit * i.nilai_kurs,
      i.amount_credit, i.amount_credit * i.nilai_kurs,
      (i.amount_credit - i.amount_debit) * acpa.balance_sign,
      (i.amount_credit - i.amount_debit) * acpa.balance_sign * i.nilai_kurs,
      0.0, 0.0
    FROM transaction.journalitem i
      INNER JOIN transaction.journal j ON i.fl_journal = j.journal_no
      INNER JOIN transaction.accountinstance acpa ON acpa.accountinstance_id = i.accountinstance_id
    WHERE j.journal_date >= $1
      AND j.journal_date <= $2
      AND EXISTS (SELECT 1 FROM transaction.accountinstance c
                  WHERE c.fl_cpa_accountinstance = i.accountinstance_id)
  ) src
  INNER JOIN transaction.accountingday d ON d.datevalue = src.datevalue
  INNER JOIN transaction.accountinstance aicpa ON aicpa.accountinstance_id = src.cpa_id
  GROUP BY src.cpa_id, src.datevalue, d.periode_code, d.fl_accountingperiode, d.fl_accountingyear,
           aicpa.balance, aicpa.balance_ekuiv
) db;

-- S4 (authorization.py:410-418) updateDailyBalance + CPA
UPDATE transaction.dailybalance db
SET trial_balance = db.balancecumulative
  , trial_balance_ekuiv = db.balancecumulative_ekuiv
  , balance_harilalu = db.balancecumulative - db.balance
  , balance_harilalu_ekuiv = db.balancecumulative_ekuiv - db.balance_ekuiv
WHERE datevalue >= $1 AND datevalue <= $2;

-- SNAP.1 (authorization.py:421) S5 / D2
DELETE FROM transaction.snapshot_accountinstance;

-- SNAP.2 (authorization.py:422-457) S5 / D3 — $1 = tanggal snapshot (c_end pada Tutup Buku; process_date − 1 pada BackDate)
INSERT INTO transaction.snapshot_accountinstance (
  accountinstance_id, dailybalance_id, balance, balance_ekuiv,
  balance_harilalu, balance_harilalu_ekuiv,
  balance_ratarata, balance_ratarata_ekuiv,
  balancecumulative, balancecumulative_ekuiv,
  trial_balance, trial_balance_ekuiv)
SELECT
  ai.accountinstance_id, dbl.dailybalance_id,
  CASE WHEN dbl.balance IS NULL THEN 0.0 ELSE dbl.balance END,
  CASE WHEN dbl.balance_ekuiv IS NULL THEN 0.0 ELSE dbl.balance_ekuiv END,
  CASE WHEN dbl.balance_harilalu IS NULL THEN 0.0 ELSE dbl.balance_harilalu END,
  CASE WHEN dbl.balance_harilalu_ekuiv IS NULL THEN 0.0 ELSE dbl.balance_harilalu_ekuiv END,
  CASE WHEN dbl.balance_ratarata IS NULL THEN 0.0 ELSE dbl.balance_ratarata END,
  CASE WHEN dbl.balance_ratarata_ekuiv IS NULL THEN 0.0 ELSE dbl.balance_ratarata_ekuiv END,
  CASE WHEN dbl.balancecumulative IS NULL THEN 0.0 ELSE dbl.balancecumulative END,
  CASE WHEN dbl.balancecumulative_ekuiv IS NULL THEN 0.0 ELSE dbl.balancecumulative_ekuiv END,
  CASE WHEN dbl.trial_balance IS NULL THEN 0.0 ELSE dbl.trial_balance END,
  CASE WHEN dbl.trial_balance_ekuiv IS NULL THEN 0.0 ELSE dbl.trial_balance_ekuiv END
FROM transaction.accountinstance ai
  LEFT OUTER JOIN (
    SELECT d1.accountinstance_id, d1.dailybalance_id,
      d1.balance, d1.balance_ekuiv,
      d1.balance_harilalu, d1.balance_harilalu_ekuiv,
      d1.balance_ratarata, d1.balance_ratarata_ekuiv,
      d1.balancecumulative, d1.balancecumulative_ekuiv,
      d1.trial_balance, d1.trial_balance_ekuiv
    FROM transaction.dailybalance d1,
      (SELECT accountinstance_id, MAX(datevalue) AS maxdate
       FROM transaction.dailybalance WHERE datevalue <= $1
       GROUP BY accountinstance_id) d2
    WHERE d1.accountinstance_id = d2.accountinstance_id
      AND d1.datevalue = d2.maxdate) dbl
  ON ai.accountinstance_id = dbl.accountinstance_id
ORDER BY ai.accountinstance_id;

-- SNAP.3 (authorization.py:458-474) S5 / D4 — terapkan snapshot ke accountinstance
UPDATE transaction.accountinstance ai SET
    dailybalance_id = q.dailybalance_id, dailyprojectbalance_id = NULL,
    periodebalance_id = NULL, periodeprojectbalance_id = NULL,
    balance = q.balancecumulative, balance_ekuiv = q.balancecumulative_ekuiv,
    balance_harilalu = q.balance_harilalu, balance_harilalu_ekuiv = q.balance_harilalu_ekuiv,
    balance_ratarata = q.balance_ratarata, balance_ratarata_ekuiv = q.balance_ratarata_ekuiv,
    trial_balance = q.trial_balance, trial_balance_ekuiv = q.trial_balance_ekuiv
FROM transaction.snapshot_accountinstance q
WHERE ai.accountinstance_id = q.accountinstance_id;

-- SAD.1–SAD.3 (authorization.py:477-481) set_active_day(next_day) — $1 = next_day (datetime 00:00)
UPDATE transaction.accountingday SET periode_status = 'C' WHERE datevalue < $1;
UPDATE transaction.accountingday SET periode_status = 'O' WHERE datevalue > $1 AND isworkday = 'T';
UPDATE transaction.accountingday SET periode_status = 'A' WHERE datevalue = $1;

-- SAD.4–SAD.5 (authorization.py:482-487) $1 = next_day.year*12 + next_day.month
UPDATE transaction.accountingperiode SET periode_status = 'C'
WHERE CAST(fl_accountingyear AS INTEGER) * 12 + periode_code < $1;
UPDATE transaction.accountingperiode SET periode_status = 'O'
WHERE CAST(fl_accountingyear AS INTEGER) * 12 + periode_code > $1;

-- SAD.6 (authorization.py:488-491) $1 = str(next_day.year), $2 = next_day.month
UPDATE transaction.accountingperiode SET periode_status = 'A'
WHERE fl_accountingyear = $1 AND periode_code = $2;

-- SAD.7–SAD.9 (authorization.py:492-496) $1 = str(next_day.year)
UPDATE transaction.accountingyear SET periode_status = 'C' WHERE periode_code < $1;
UPDATE transaction.accountingyear SET periode_status = 'O' WHERE periode_code > $1;
UPDATE transaction.accountingyear SET periode_status = 'A' WHERE periode_code = $1;
```

> Blok `S2`, `S3`, `SNAP.2` disalin verbatim dari konstanta `SQL_S2_INSERT`, `SQL_S3_INSERT_CPA`, `SQL_SNAPSHOT_INSERT` (placeholder `{_DB_COLS}` pada S2/S3 diperluas ke daftar kolom `authorization.py:297-305`).

<a id="h-precheck"></a>
### H.PRECHECK — `precheck_close(conn, from_date, process_date)` (`closing/precheck.py:171-410`)

Dipakai di guard Tutup Buku (seluruh rentang `[hari aktif, process_date]`) dan di setiap chunk dispatcher (`[c_start, c_end]`, S0d). Hanya SELECT. Isu bertingkat `error` memblokir (`has_errors`); `info` diabaikan. Bind: `start = ts(from_date)`, `end_excl = ts(process_date + 1 hari)`, `end_incl = ts(process_date)`; setiap query memakai `timeout=600`.

| Label | Kode isu | Sumber | Severity | Isi singkat |
|---|---|---|---|---|
| PC.1 | `JOURNAL_NOT_POSTED` | `:179-187` | error | `transaction.journal` di rentang dengan `COALESCE(is_posted,'F') <> 'T'` |
| PC.2 | `TXN_WITHOUT_JOURNAL` | `:194-209` | error | `transaction.transaction` (`actualdate` di rentang, `flag_omit_journal <> 'T'`, punya `transactionitem`) tanpa pasangan `journal`+`journalitem` (`j.journal_no = t.journalno`) |
| PC.3 | `ITEM_WITHOUT_INSTANCE` / `ITEM_WITHOUT_RATE` / `ITEM_INSTANCE_MISMATCH` / `CPA_PARTICIPANT_MISSING` | agregat `:220-236`, sampel `:257-268` | error | Agregat `COUNT(*) FILTER` atas `journalitem` ⟕ `accountinstance` ⟕ `account`; sampel dijalankan hanya untuk cek yang `n > 0` |
| PC.4 | `JOURNAL_OFF_CALENDAR` | `:273-283` | error | jurnal ber-jam atau tanggalnya tidak ada di `accountingday` |
| PC.5 | `NEXT_YEAR_MISSING` | `:290-302` | error | hari kerja pertama `> process_date` (`accountingday`) tidak ada |
| PC.6 | `JOURNAL_ON_SKIPPED_HOLIDAY` | `:306-321` | error | (hanya bila hari kerja berikut > `process_date + 1`) jurnal pada hari libur yang terlewati |
| PC.7 | `DAILYBALANCE_EXISTS` | `:324-336` | error | `COUNT(*)` `dailybalance` dengan `datevalue >= start` |
| PC.8 | `PENDING_POSTING_SUBMISSION` | `:339-367` | error | `SELECT s.id, s.entity_type, s.status, s.payload FROM otorisasi.submission s WHERE s.status IN ('PENDING','PROCESSING') AND s.entity_type = ANY(CAST($1 AS TEXT[])) ORDER BY s.id` (`$1` = kunci registry `POSTING_ENTITY_DATE`, `:112-133`), lalu `blocking_submission` (`:136-148`): `PROCESSING` selalu blokir; `PENDING` blokir bila tanggal terkecil ≤ `process_date` atau tak dapat ditentukan (fail-closed) |
| PC.9 | `PENDING_UPLOAD_BATCH` | `:370-383` | error | `transaction.batchupload` berstatus `'Q'`, atau `'P'` dengan `batchuploaditem` bertanggal `< end_excl`/`NULL` |
| PC.10 | `PENDING_DAY_UPDATE` | `:386-398` | error | `otorisasi.submission` `accounting_day_update` PENDING/PROCESSING dengan `payload->>'date'` di `[from_date, process_date]` |
| PC.11 | `INSTANCE_SIGN_NULL` | `:401-408` | **info** | `COUNT(*)` `accountinstance` dengan `balance_sign IS NULL` (akan diisi S1) |

SQL (disalin dari literal Python di `precheck.py`; spasi/baris dirapatkan, `{_JOURNAL_RANGE}` = `j.journal_date >= $1 AND j.journal_date < $2` dan `{SAMPLE_LIMIT}` = 20 sudah diperluas):

```sql
-- PC.1 (closing/precheck.py:181) $1 = start, $2 = end_excl
SELECT j.journal_no, CAST(CAST(j.journal_date AS DATE) AS TEXT) AS date, COUNT(*) OVER () AS total FROM transaction.journal j WHERE j.journal_date >= $1 AND j.journal_date < $2 AND COALESCE(j.is_posted, 'F') <> 'T' ORDER BY j.journal_date, j.journal_no LIMIT 20;

-- PC.2 (closing/precheck.py:196) $1 = start, $2 = end_incl (00:00 process_date)
SELECT t.transactionid AS transaction_id, t.transactionno AS transaction_no, CAST(CAST(t.actualdate AS DATE) AS TEXT) AS date, t.transactioncode AS transaction_code, COUNT(*) OVER () AS total FROM transaction.transaction t WHERE t.actualdate >= $1 AND t.actualdate <= $2 AND COALESCE(t.flag_omit_journal, 'F') <> 'T' AND EXISTS (SELECT 1 FROM transaction.transactionitem ti WHERE ti.transactionid = t.transactionid) AND NOT EXISTS ( SELECT 1 FROM transaction.journal j JOIN transaction.journalitem ji ON j.journal_no = ji.fl_journal WHERE j.journal_date >= $1 AND j.journal_date <= $2 AND j.journal_no = t.journalno) ORDER BY t.actualdate, t.transactionid LIMIT 20;

-- PC.3 (closing/precheck.py:222) agregat; $1 = start, $2 = end_excl
SELECT COUNT(*) FILTER (WHERE ai.accountinstance_id IS NULL) AS no_instance, COUNT(*) FILTER (WHERE i.nilai_kurs IS NULL) AS no_rate, COUNT(*) FILTER (WHERE ai.accountinstance_id IS NOT NULL AND ( ai.account_code IS DISTINCT FROM i.fl_account OR ai.branch_code IS DISTINCT FROM i.branch_code)) AS mismatch, COUNT(*) FILTER (WHERE a.account_type IN ('I', 'X') AND ai.accountinstance_id IS NOT NULL AND ai.fl_cpa_accountinstance IS NULL) AS cpa_missing FROM transaction.journalitem i JOIN transaction.journal j ON i.fl_journal = j.journal_no LEFT JOIN transaction.accountinstance ai ON ai.accountinstance_id = i.accountinstance_id LEFT JOIN transaction.account a ON a.account_code = ai.account_code WHERE j.journal_date >= $1 AND j.journal_date < $2;

-- PC.3.s (closing/precheck.py:259) sampel per cek yang n > 0; <cond> = kondisi konstanta tiap cek (ITEM_WITHOUT_INSTANCE: ai.accountinstance_id IS NULL · ITEM_WITHOUT_RATE: i.nilai_kurs IS NULL · ITEM_INSTANCE_MISMATCH: ai.accountinstance_id IS NOT NULL AND (ai.account_code IS DISTINCT FROM i.fl_account OR ai.branch_code IS DISTINCT FROM i.branch_code) · CPA_PARTICIPANT_MISSING: a.account_type IN ('I', 'X') AND ai.accountinstance_id IS NOT NULL AND ai.fl_cpa_accountinstance IS NULL); $1 = start, $2 = end_excl
SELECT i.fl_journal AS journal_no, i.journalitem_no AS item_no, i.fl_account AS account_code, i.branch_code, CAST(CAST(j.journal_date AS DATE) AS TEXT) AS date FROM transaction.journalitem i JOIN transaction.journal j ON i.fl_journal = j.journal_no LEFT JOIN transaction.accountinstance ai ON ai.accountinstance_id = i.accountinstance_id LEFT JOIN transaction.account a ON a.account_code = ai.account_code WHERE j.journal_date >= $1 AND j.journal_date < $2 AND <cond> ORDER BY j.journal_date, i.fl_journal, i.journalitem_no LIMIT 20;

-- PC.4 (closing/precheck.py:275) $1 = start, $2 = end_excl
SELECT j.journal_no, CAST(j.journal_date AS TEXT) AS date, COUNT(*) OVER () AS total FROM transaction.journal j WHERE j.journal_date >= $1 AND j.journal_date < $2 AND EXISTS (SELECT 1 FROM transaction.journalitem i WHERE i.fl_journal = j.journal_no) AND (j.journal_date <> date_trunc('day', j.journal_date) OR NOT EXISTS (SELECT 1 FROM transaction.accountingday d WHERE d.datevalue = j.journal_date)) ORDER BY j.journal_date, j.journal_no LIMIT 20;

-- PC.5 (closing/precheck.py:292) $1 = ts(process_date)
SELECT datevalue FROM transaction.accountingday WHERE datevalue > $1 AND isworkday = 'T' ORDER BY datevalue LIMIT 1;

-- PC.6 (closing/precheck.py:308) $1 = end_excl, $2 = ts(hari kerja berikut)
SELECT j.journal_no, CAST(CAST(j.journal_date AS DATE) AS TEXT) AS date, COUNT(*) OVER () AS total FROM transaction.journal j WHERE j.journal_date >= $1 AND j.journal_date < $2 AND EXISTS (SELECT 1 FROM transaction.journalitem i WHERE i.fl_journal = j.journal_no) ORDER BY j.journal_date, j.journal_no LIMIT 20;

-- PC.7 (closing/precheck.py:326) $1 = start
SELECT COUNT(*) AS n, CAST(CAST(MIN(datevalue) AS DATE) AS TEXT) AS min_date FROM transaction.dailybalance WHERE datevalue >= $1;

-- PC.8 (closing/precheck.py:341) $1 = sorted(POSTING_ENTITY_DATE) (daftar entity_type posting)
SELECT s.id, s.entity_type, s.status, s.payload FROM otorisasi.submission s WHERE s.status IN ('PENDING', 'PROCESSING') AND s.entity_type = ANY(CAST($1 AS TEXT[])) ORDER BY s.id;

-- PC.9 (closing/precheck.py:372) $1 = end_excl
SELECT b.batchid AS batch_id, b.authstatus AS status, COUNT(*) OVER () AS total FROM transaction.batchupload b WHERE b.authstatus = 'Q' OR (b.authstatus = 'P' AND EXISTS ( SELECT 1 FROM transaction.batchuploaditem bi WHERE bi.batchid = b.batchid AND (bi.transactiondate IS NULL OR bi.transactiondate < $1))) ORDER BY b.batchid LIMIT 20;

-- PC.10 (closing/precheck.py:388) $1 = from_date ISO, $2 = process_date ISO
SELECT s.id AS submission_id, s.status, s.payload->>'date' AS date, COUNT(*) OVER () AS total FROM otorisasi.submission s WHERE s.entity_type = 'accounting_day_update' AND s.status IN ('PENDING', 'PROCESSING') AND s.payload->>'date' >= $1 AND s.payload->>'date' <= $2 ORDER BY s.id LIMIT 20;

-- PC.11 (closing/precheck.py:402) tanpa bind
SELECT COUNT(*) AS n FROM transaction.accountinstance WHERE balance_sign IS NULL;

```

PC.8 diikuti logika Python `blocking_submission` (tanpa SQL) dan PC.5 diikuti PC.6 hanya bila hari kerja berikutnya > `process_date + 1`.

---

## Ringkasan lintas entity

### Tabel yang ditulis (INSERT/UPDATE/DELETE) per entity

| Tabel | bank | budget_owner | coa | cash_branch | petty_cash | budget_import | budget | budget_update | budget_delete | acct_year | acct_day | close_day | backdate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `transaction.financialaccount` | I/U/D | | | I/U/D | I/U/D | | | | | | | | |
| `transaction.cashaccount` | I/U/D | | | I/U/D | I/U/D | | | | | | | | |
| `transaction.budgetowner` | | I/U/D | | | | | | | | | | | |
| `transaction.budgetownerhierarchy` | | I/D | | | | | | | | | | | |
| `transaction.account` | | | I/U/D | | | | | | | | | | |
| `transaction.accounthierarchy` | | | I/D | | | | | | | | | | |
| `transaction.accountinstance` | | | I/U/D | | | | | | | | | U | U |
| `transaction.budgetitem` | | | | | | I | I | U | | | | | |
| `transaction.budget` | | | | | | I | I | U | D | | | | |
| `transaction.budgetperiod` | | | | | | | | | | I | | | |
| `transaction.accountingyear` | | | | | | | | | | I | | U | U |
| `transaction.accountingperiode` | | | | | | | | | | I | | U | U |
| `transaction.accountingday` | | | | | | | | | | I | U | U | U |
| `transaction.dailybalance` | | | | | | | | | | | | I/U | D |
| `transaction.dailyprojectbalance` | | | | | | | | | | | | | D |
| `transaction.snapshot_accountinstance` | | | | | | | | | | | | I/D | I/D |
| `transaction.accounting_close_run` | | | | | | | | | | | | I/U | I/U |
| `otorisasi.submission` (heartbeat saja) | | | | | | | | | | | | U | |

### Perbandingan batas transaksi

| Entity | Transaksi | Lock |
|---|---|---|
| `bank`, `budget_owner`, `budget_update`, `budget_delete`, `budget_import`, `accounting_*` (periode) | satu transaksi atomik | `FOR UPDATE` baris target / advisory per objek (`acc_period:*`); `bank`/`budget_owner` tanpa lock saat create |
| `coa` | satu transaksi | advisory global `coa:tree` + `FOR UPDATE` |
| `cash_branch`, `petty_cash` | satu transaksi | advisory per kunci (`cash:*`) + `FOR UPDATE` |
| `budget` | **dua tahap** (validasi di koneksi lain, lalu transaksi penulisan) | tidak ada |
| `accounting_close_day` | **banyak transaksi** (prepare + satu per chunk + penutup run) | kunci K exclusive per chunk |
| `accounting_backdate` | satu transaksi (+ pencatat gagal terpisah) | kunci K exclusive |

## Catatan review lintas dokumen (kode sekarang vs TSD yang ada)

**`finance/12-master-data.md` (dibuat 2026-12-07 — USANG sebagian):**

1. Header (baris 10) dan Ringkasan #1–#2: `coa`/`kas` "terdaftar di `entity_config`, TIDAK ada dispatcher" ⇒ **sekarang** ada dispatcher `coa`, `cash_branch`, `petty_cash` (`service.py:204, 208, 209`) dan entity `kas` generik sudah tidak ada (dipecah). Sumber: `docs/todos/2026-12-18-002-coa-kas-dispatcher/`.
2. Header & Cell A4.5/B5.4/B3.1: "Kas Kecil tidak lewat otorisasi (tulis langsung)" ⇒ **sekarang** wajib `save-and-submit` entity `petty_cash`; BFF petty-cash read-only (`bff-api …/finance/master.py:207`); validasi pindah ke `cash_authz.validate_against_db`.
3. Cell B3 "Fakta penting" (baris 394): "tidak ada pre-validasi saat submit; `_HOLD_GUARD_PROVIDERS` tidak memuat entity ini" ⇒ benar **hanya** untuk `bank` & `budget_owner`; `coa`, `cash_branch`, `petty_cash` kini punya guard (422/409) — `service.py:248-251`.
4. Cell B5.8 "COA & Kas — approve tanpa dispatcher": tidak berlaku lagi; digantikan [coa](#coa), [cash_branch](#cash_branch), [petty_cash](#petty_cash) di dokumen ini. Mesin kini juga fail-closed bila dispatcher tidak ada (`NO_DISPATCHER_MESSAGE`, `service.py:36-40`).
5. `Pemetaan entity_type → menu_key` (Cell B1): tambahkan `cash_branch→finance.cash`, `petty_cash→finance.petty_cash`; hapus `kas`. Tambahkan `_GLOBAL_ONLY_ENTITIES` untuk `coa` dan `_MASTER_ACCOUNT_ENTITIES` (blok `POST /submission/`).
6. Layar Kas ("data dummy") — `CashListView.vue` pada saat TSD ditulis; ⚠ belum diverifikasi apakah sudah diganti (di luar lingkup dokumen ini).
7. Semua rujukan `file:baris` untuk `bank/service.py`, `parameter/service.py` bergeser; isi alur dispatcher **bank** dan **budget_owner** tidak berubah.

**`finance/13-budget.md`:**

1. Rujukan baris `budget/service.py` bergeser (mis. import `:742-878` → `:776-912`, edit `:541-630` → `:575-664`, hapus `:657-684` → `:691-718`, hold guard `:1067-1151` → `:1101-1186`).
2. Cell B5 mendokumentasikan INSERT `budget`/`budgetitem` lewat jalur **import**; dispatcher `budget` (tambah tunggal) memakai SQL yang sama persis (BG.4–BG.6) tetapi dengan **validasi berlapis** (`_validate_new`) dan tanpa SAVEPOINT. Tambahkan cross-reference.
3. Catatan ⚠ DDL (`NOT NULL` tanpa default `budgetid`/`itemid`/`budgetitemname`) dan ketiadaan `entity_config` anggaran di DB dev: **belum diverifikasi ulang** di sini (tidak query DB). Data dictionary masih menunjukkan kolom tersebut tanpa default.

**Bug/risiko yang terlihat (ringkas, semuanya ⚠ perlu verifikasi data/skema):**

| # | Entity | Risiko |
|---|---|---|
| 1 | `bank` | Delete tidak cek saldo (≠ `cash_authz`); create tanpa validasi bank/valuta/GL/kode unik; `nextval('seq_bankcash')` tanpa schema |
| 2 | `budget_owner` | Cek duplikat kode tidak atomik; `userpengubah`/`terminalubah` berisi maker/cabang |
| 3 | `coa` | Sumber cabang `enterprise.cabang` ≠ `transaction.branch` (kas); instance CPA bisa `NULL` diam-diam |
| 4 | `petty_cash` | Edit tanpa `holder_username`/`fund_category` menimpa ke `NULL` |
| 5 | `budget_import`/`budget` | `isopen` periode hanya dicek saat submit (import); DDL PK/NOT NULL tanpa default (perlu verifikasi); `float` untuk nominal; `budget` dua-tahap tanpa lock |
| 6 | `budget_update` | Anak bulanan & `budgetitemcode` tidak ikut diperbarui; periode tak dicek ulang |
| 7 | `budget_delete` | `budgetitem` (GRP + rincian) menjadi yatim |
| 8 | `accounting_close_day` | Commit per chunk ⇒ parsial yang disengaja (resume); saklar default mati; SQL besar tanpa batas baris |
| 9 | `accounting_backdate` | Destruktif (hapus `dailybalance`); ringkasan jumlah baris di guard bisa basi saat approve |
| 10 | umum | Entity `budget*` tak ada di BFF `_ENTITY_MENU` ⇒ daftar otorisasi bagi approver (filter menu-view) perlu diverifikasi |
