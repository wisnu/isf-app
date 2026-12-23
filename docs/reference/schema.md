# Schema Database — isf-app (ZISWAF)

Peta menyeluruh database isf-app: topologi, isi tiap schema, tabel inti per domain, relasi
logis, kode diskriminator, dan lokasi migrasi. Detail per kolom untuk setiap tabel ada di
[`datadictionary/`](datadictionary/README.md). Dokumen ini adalah **peta**, bukan kamus kolom.

> Sumber: introspeksi `pg_catalog` DB dev (2026-12-23) + frekuensi referensi `schema.tabel`
> di kode `api-python`, `report-api`, dan `bff-api`. Jumlah baris adalah estimasi
> (`reltuples`) di `mziss_laz_dev`.

---

## 1. Topologi

Tiap portal punya dua database: **business** (data legacy DAF + schema baru) dan **auth**
(identitas, sesi, RBAC menu).

```mermaid
flowchart LR
  subgraph Zakat
    WZ[web-vue :5173] --> BZ[bff-api :7000]
    BZ --> AZ[api-python :8000]
    BZ --> RZ[report-api :8010]
    BZ --> AUTHZ[(isf_auth_zakat)]
    AZ --> LAZ[(mziss_laz)]
    RZ --> LAZ
  end
  subgraph Wakaf
    WW[web-vue :5174] --> BW[bff-api :7001]
    BW --> AW[api-python]
    BW --> RW[report-api :8011]
    BW --> AUTHW[(isf_auth_wakaf)]
    AW --> WKF[(mziss_wakaf)]
    RW --> WKF
  end
```

| Portal | Business DB (prod) | Business DB (dev) | Auth DB (prod) | Auth DB (dev) |
|---|---|---|---|---|
| Zakat | `mziss_laz` | `mziss_laz_dev` | `isf_auth_zakat` | `isf_auth_zakat_dev` |
| Wakaf | `mziss_wakaf` | `mziss_wakaf` (belum ada salinan `_dev`) | `isf_auth_wakaf` | `isf_auth_wakaf_dev` |

Env var (di `infra/.env`, jangan ditulis ke file lain): `DATABASE_URL_ZAKAT`,
`DATABASE_URL_WAKAF`, `ISF_AUTH_DATABASE_URL_ZAKAT`, `ISF_AUTH_DATABASE_URL_WAKAF`.

Aturan akses:
- Browser hanya bicara ke `bff-api`. Hanya `bff-api` yang membaca/menulis **auth DB**.
- `api-python` membaca/menulis business DB. `report-api` **read-only** ke business DB + `dwh`.

---

## 2. Inventaris Schema

### Business DB

| Schema | Zakat tabel / view | Wakaf tabel / view | Isi | Dipakai kode baru |
|---|---:|---:|---|---|
| `transaction` | 226 / 18 | 226 / 19 | Inti keuangan: transaksi, item, rekening, COA, jurnal, saldo, anggaran, upload batch, produk | **Sangat tinggi** |
| `accounting` | 65 / 6 | 67 / 6 | Modul akuntansi legacy (salinan lama struktur COA/jurnal) | Rendah (COA & jurnal aktif ada di `transaction`) |
| `enterprise` | 76 / 1 | 76 / 1 | Cabang, user legacy, peran, limit transaksi, izin cabang | Tinggi (RBAC cabang & limit) |
| `fund` | 39 / 0 | 39 / 0 | Penghimpunan: donatur, marketer/ZIS AM, target, BSZ | Tinggi |
| `program` | 180 / 7 | 180 / 7 | Penyaluran: mustahiq, customer, produk program, proposal, realisasi, memo | Tinggi |
| `personalia` | 93 / 0 | 88 / 0 | SDM + GA: karyawan, unit kerja, absensi, payroll, aset tetap, ATK, surat/dokumen | Tinggi |
| `otorisasi` | 4 / 0 | 4 / 0 | Maker-checker (schema baru) | **Sangat tinggi** |
| `dwh` | 16 / 51 | 13 / 8 | Datamart + view laporan/dashboard (schema baru) | Tinggi (report-api, dashboard) |
| `dashboard` | 9 / 4 | 9 / 4 | Agregat dashboard legacy | Rendah |
| `migration` | 92 / 0 | 91 / 0 | Tabel staging migrasi legacy | Tidak (arsip) |
| `school` | 102 / 0 | 102 / 0 | Modul sekolah legacy | Tidak |
| `public` | 15 / 1 | 15 / 1 | Sisa objek default | Tidak |

### Auth DB — schema `isf_auth`

16 tabel di zakat dev, 15 di wakaf dev (wakaf belum punya `export_job`). Lihat [§7](#7-auth-db--schema-isf_auth).

---

## 3. Konvensi Penting

1. **Hampir tidak ada foreign key.** Business DB hanya punya 2 FK
   (`otorisasi.approval_log → submission`, `dwh.fact_fundraising_monthly → dim_donor`). Semua
   relasi lain **logis**: dijaga oleh kode, bukan constraint. Relasi di §5 diambil dari pola
   JOIN di kode.
2. **Nama kolom legacy tidak diubah.** Campuran bahasa Indonesia/Inggris, lowercase tanpa
   underscore (`transactiondate`, `kode_cabang`, `no_rekening`). Kode baru **meng-alias di
   SELECT** ke snake_case Inggris (`kode_cabang AS branch_code`); WHERE/ORDER/INSERT tetap
   pakai nama asli. Jangan `ALTER ... RENAME`.
3. **Flag satu karakter** `varchar(1)`: `'T'`/`'F'` (true/false), status `'A'` (aktif) dsb.
   Bukan `boolean`.
4. **ID dari sequence/generator legacy**, bukan `SERIAL`: `transaction.seq_transaction`,
   `seq_transactionitem`, `seq_transactionnumber`, `seq_journalblock`,
   `seq_transhistoryofchanges`; tabel `custom_idgen` / `id_gen` per schema (`fund`,
   `personalia`) untuk nomor berformat.
5. **Tanggal** disimpan `timestamp` tanpa zona. API selalu mengirim ISO `YYYY-MM-DD`
   (`to_char(..., 'YYYY-MM-DD')`), jangan alias ke `DD-MM-YYYY` (merusak ORDER BY).
6. **Cast SQL**: `CAST(x AS type)`, bukan `x::type` (konvensi migrasi & query).
7. **Kode cabang** `varchar(5)` (`branchcode` / `branch_code` / `kode_cabang`), mis. `001`.
   Hampir semua tabel transaksional bercabang dan disaring berdasarkan cabang sesi di BFF.
8. **Schema baru** (`otorisasi`, `dwh`, `isf_auth`) memakai snake_case, `timestamptz`, PK
   `id`, dan FK nyata di `isf_auth`.

---

## 4. Domain & Tabel Inti

Tabel diurutkan berdasarkan seberapa sering dipakai kode baru. PK = primary key.

### 4.1 Keuangan — schema `transaction`

**Transaksi (header → item → item rekening)**

| Tabel | PK | ~Baris | Peran |
|---|---|---:|---|
| `transaction` | *(tanpa PK; unique index `transactionid`, migrasi 020)* | 275 rb | Header transaksi: `transactioncode`, `transactiondate`, `branchcode`, `amount`, `authstatus`, `isposted`, `journalno`, `channelaccountno`, `donorid`, `marketerid`, `batchid`, `hcbatchitemid` |
| `transactionitem` | `transactionitemid` | 820 rb | Baris debit/kredit: `transactionid`, `mutationtype` (D/C), `amount`, `accountcode`, `refaccountno` |
| `accounttransactionitem` | `transactionitemid` (1:1 ke `transactionitem`) | 2,2 jt | Atribut rekening per item: `accountno`, `accounttitype`, `fundentity`, `ashnaf`, `donorid`, `mustahiqid`, `marketerid`, `fundaccountno` |
| `transactiontype` | *(tanpa PK)* | 33 | Master `transactioncode` (lihat §6) |
| `transhistoryofchanges` | — | — | Jejak perubahan transaksi |
| `transactionbatch`, `externaltransaction` | — | — | Batch & transaksi eksternal |

**Rekening (financial account dan turunannya, berbagi `accountno`)**

| Tabel | PK | ~Baris | Peran |
|---|---|---:|---|
| `financialaccount` | `accountno` | 601 | Rekening induk: `accountname`, `balance`, `branchcode`, `financialaccounttype`, `accountcode`, `status` |
| `cashaccount` | `accountno` | 46 | Kas/bank: `cashaccounttype`, `bankname`, `bankaccountno`, `fundcategory`, `isamilaccount` |
| `productaccount` | `accountno` | 474 | Rekening dana per produk: saldo `zakat/infaq/infaqterikat/wakaf/amil/nonhalal` |
| `accountreceivable` | `accountno` | 81 | Piutang/uang muka: `accountreceivabletype`, `employeeid`, `debtorid`, `partnerid` |
| `product` | `productid` | 114 | Produk penghimpunan/penyaluran: `fundcategory`, `accountofcollection`, `accountofdistribution`, `percentageofamilfunds`, hierarki `parentproductid` |
| `bank`, `branch` | — | — | Master bank & cabang (sisi transaksi) |

**COA, jurnal, saldo, periode**

| Tabel | PK | ~Baris | Peran |
|---|---|---:|---|
| `account` | `account_code` | 435 | Chart of Accounts: `account_level`, `is_detail`, `account_type`, `fl_parent_account` |
| `accountinstance` | `accountinstance_id` | 1,8 rb | COA × cabang × valuta (`account_code`, `branch_code`, `currency_code`) + saldo |
| `journal` | `journal_no` | 277 rb | Header jurnal: `journal_date`, `branch_code`, `is_posted`, `journal_type` |
| `journalitem` | `fl_journal, journalitem_no` | 557 rb | Baris jurnal: `fl_account`, `accountinstance_id`, `amount_debit`, `amount_credit` |
| `journalblock` | `id_journalblock` | 275 rb | Link legacy transaksi↔jurnal (**usang**, lihat catatan di §5) |
| `dailybalance` | `dailybalance_id` | 27 rb | Saldo harian per `accountinstance_id` |
| `accountingyear` / `accountingperiode` / `accountingday` | `periode_code` / … / `(periode_code, fl_accountingperiode, fl_accountingyear)` | 17 / – / 6,2 rb | Kalender akuntansi, status buka/tutup, hari kerja/libur |
| `balancesum*` | — | — | Konfigurasi Arus Kas & Perubahan Dana (per portal, lihat seed) |

**Anggaran**

| Tabel | PK | ~Baris | Peran |
|---|---|---:|---|
| `budgetowner` | `ownerid` | 20 | Pemilik anggaran (hierarki `parentownerid`) |
| `budgetownerhierarchy` | — | — | Hierarki tambahan pemilik anggaran |
| `budgetperiod` | `periodid` | 208 | Periode anggaran, `isopen` |
| `budgetitem` | `itemid` | 2,5 rb | Mata anggaran per pemilik (hierarki) |
| `budget` | `budgetid` | 1,2 rb | Nilai anggaran & `realization` per periode × pemilik × item |

**Upload batch**

| Tabel | PK | ~Baris | Peran |
|---|---|---:|---|
| `batchupload` | `batchid` | 2,5 rb | Header upload penghimpunan (`batchuploadtype` B/M, `authstatus` P/Q/A/F) |
| `batchuploaditem` | `batchitemid` | 441 rb | Baris upload + rincian nominal per jenis dana |
| `humancapitalbatch` / `humancapitalbatchitem` | `batchid` / — | 165 / — | Upload ZIS rutin (potongan gaji) |

### 4.2 Organisasi & RBAC legacy — schema `enterprise`

| Tabel | PK | Peran |
|---|---|---|
| `cabang` | `kode_cabang` | Master cabang (`nama_cabang`, `kode_cabang_induk`, `status_aktif`) |
| `userapp` | `id_user` | User legacy; `tipe_akses_cabang` `S`=seluruh / lainnya=tunggal → `branch_access` di sesi |
| `peran` | `id_peran` | Role (ACC, KEU, DIST, ADM, …) |
| `listperanuser` | `id_peran, id_user` | User ↔ role |
| `listcabangdiizinkan` | `id_user, kode_cabang` | Cabang yang boleh diakses user |
| `limittransaksi` | `id_limit_transaksi` | Limit otorisasi per user × `jenis_limit` (dipakai save-and-submit) |

### 4.3 Penghimpunan — schema `fund`

| Tabel | PK | ~Baris | Peran |
|---|---|---:|---|
| `donor` | `donorid` | 73 rb | Donatur (`donorno`, `donortype` I/C, alamat, `branchcode`, `marketerid`) |
| `individualdonor` | `donorid` (1:1) | 73 rb | Atribut donatur individu (PII: identitas, tgl lahir, email, HP) |
| `corporatedonor` | `donorid` (1:1) | 1 | Atribut donatur korporat |
| `donortotalfund` | `totalfundid` | 2,5 rb | Akumulasi per donatur × `fundentity` |
| `marketer` / `marketertarget` | `marketerid` / `targetid` | — | ZIS Account Manager & targetnya |
| `bsz`, `emailbody`, `fieldofwork`, `workarea` | — | — | BSZ, template notifikasi, master referensi |

### 4.4 Penyaluran — schema `program`

| Tabel | PK | ~Baris | Peran |
|---|---|---:|---|
| `customer` | `customerid` | 9,6 rb | Identitas penerima (nama, alamat, cabang) |
| `mustahiq` | `mustahiqid` | 9,5 rb | Mustahiq → `customerid`, `ashnaf`, `mustahiqtype` |
| `mustahiqproduct` | `mustahiqproductid` | 17 rb | Kepesertaan mustahiq di produk program |
| `product` / `productgroup` | `productid` / `productgroupid` | 79 / 5 | Produk program & grupnya |
| `proposal` | `proposalid` | 14 rb | Proposal bantuan |
| `realizationmemo` | `realmemoid` | 5,7 rb | Memo realisasi |
| `realization` (+ `realizationdetail`, `realizationcost`, `realizationreturn`, `realizationmemodetail`) | `realizationid` | 9,7 rb | Realisasi program, link ke `transactionid` & `budgetid` |
| `partner`, `visit`, `visititem`, `worksector`, `costitem` | — | — | Mitra, kunjungan, master |

### 4.5 SDM & Administrasi Umum — schema `personalia`

| Area | Tabel utama |
|---|---|
| Karyawan | `employee` (PK `employeeid`) → `individu` (`individuid`), `workunit`, `position`, `workunitposition`, `careerhistory`, `rankhistory`, `salaryhistory`, `family`, `education`, `training`, `employeetraining` |
| Absensi & cuti | `attendance`, `attendancesymbols`, `offwork`, `offworkplafond` |
| Payroll | `salaryscheme`, `salaryitemscheme`, `salaryitemparameter`, `salaryitemparametergroup`, `transaction`/`transactionitem` (slip gaji — **bukan** `transaction.transaction`) |
| Kinerja | `performanceappraisal`, `performanceparameter`, `performanceworkunitparameter`, `achievement`, `targetachievement`, `employeedevelopmentprogram` |
| Aset tetap | `fixedasset` (PK `deprassetid`), `fixedassettype`, `depreciableasset` |
| ATK / inventori | `inventory`, `inventoryunit`, `inventorystock` |
| Surat & dokumen | `dokumen`, `jenisdokumen`, `dokumenmasuk`, `dokumenkeluar`, `externalcontact`, `externalorganization` |
| Wilayah | `regionarea`, `regionrepresentation` |
| Lain | `logincorporate`, `parameterglobal`, `custom_idgen`, `id_gen` |

---

## 5. Relasi Logis Inti

Tidak ada FK di DB; diagram ini memetakan JOIN yang dipakai kode.

```mermaid
erDiagram
  TRANSACTION ||--o{ TRANSACTIONITEM : "transactionid"
  TRANSACTIONITEM ||--|| ACCOUNTTRANSACTIONITEM : "transactionitemid"
  ACCOUNTTRANSACTIONITEM }o--|| FINANCIALACCOUNT : "accountno"
  TRANSACTION }o--o| FINANCIALACCOUNT : "channelaccountno"
  FINANCIALACCOUNT ||--o| CASHACCOUNT : "accountno"
  FINANCIALACCOUNT ||--o| PRODUCTACCOUNT : "accountno"
  FINANCIALACCOUNT ||--o| ACCOUNTRECEIVABLE : "accountno"
  PRODUCTACCOUNT }o--|| PRODUCT : "productid"
  TRANSACTION }o--o| JOURNAL : "journalno = journal_no"
  JOURNAL ||--o{ JOURNALITEM : "journal_no = fl_journal"
  JOURNALITEM }o--|| ACCOUNTINSTANCE : "accountinstance_id"
  ACCOUNTINSTANCE }o--|| ACCOUNT : "account_code"
  DAILYBALANCE }o--|| ACCOUNTINSTANCE : "accountinstance_id"
  TRANSACTION }o--o| DONOR : "donorid"
  ACCOUNTTRANSACTIONITEM }o--o| MUSTAHIQ : "mustahiqid"
  TRANSACTION }o--o| BATCHUPLOAD : "batchid"
  BATCHUPLOAD ||--o{ BATCHUPLOADITEM : "batchid"
```

```mermaid
erDiagram
  CUSTOMER ||--o{ MUSTAHIQ : "customerid"
  MUSTAHIQ ||--o{ MUSTAHIQPRODUCT : "mustahiqid"
  PROGRAM_PRODUCT ||--o{ MUSTAHIQPRODUCT : "productid"
  PRODUCTGROUP ||--o{ PROGRAM_PRODUCT : "productgroupid"
  MUSTAHIQ ||--o{ PROPOSAL : "mustahiqid"
  REALIZATIONMEMO ||--o{ REALIZATION : "realmemoid"
  REALIZATION }o--o| TRANSACTION : "transactionid"
  REALIZATION }o--o| BUDGET : "budgetid"
  BUDGETOWNER ||--o{ BUDGET : "ownerid"
  BUDGETPERIOD ||--o{ BUDGET : "periodid"
  BUDGETITEM ||--o{ BUDGET : "itemid"
  DONOR ||--o| INDIVIDUALDONOR : "donorid"
  DONOR ||--o| CORPORATEDONOR : "donorid"
  EMPLOYEE }o--|| INDIVIDU : "individuid"
  EMPLOYEE }o--|| WORKUNIT : "workunitid"
  EMPLOYEE }o--|| POSITION : "positionid"
```

Catatan:
- **Transaksi ↔ jurnal**: pakai `journalitem.fl_journal = transaction.journalno` (atau
  `journal.journal_no = transaction.journalno`). `journalblockid` / `transaction.journalblock`
  **usang**; Buku Besar sudah pindah, view Jurnal Harian masih memakainya.
- `journalitem.accountinstance_id` diisi ulang lewat migrasi `017_backfill_journalitem_accountinstance.sql`.
- `accounttransactionitem` dan `transactionitem` berbagi PK `transactionitemid` (1:1, ekstensi).
- `personalia.transaction` adalah transaksi payroll, berbeda dari `transaction.transaction`.

---

## 6. Kode Diskriminator

Nilai **FROZEN**: jangan diterjemahkan atau diganti (dipakai di dispatcher, config, FE).

| Kolom | Nilai |
|---|---|
| `transaction.transactioncode` | `SD001` penghimpunan · `SD002` penghimpunan (reconcile) · `SDMULTI` multi bank · `SDULBA` upload bank · `DD001` penyaluran · `DD002` pengembalian realisasi · `DT`/`DTR` penyaluran/pengembalian antar cabang · `GT`/`GT01` transaksi umum · `TI` transfer internal · `CI`/`CO` penerimaan/pengeluaran amil · `CA` penyerahan uang muka · `CAR`/`CARR` pengembalian uang muka · `CAP`/`CAPR` uang muka penyaluran + LPJ · `EAR`/`PEAR` piutang karyawan + pembayaran · `XAR`/`PXAR` piutang pihak ke-3 + pembayaran · `PAD` pinjaman antar dana · `FA`/`FAI`/`FAIP` aset tetap · `INVC`/`INVP`/`INVS`/`INVSR` invoice & investasi · `DB`/`DS` dinar · `TB` saldo awal |
| `transaction.authstatus` | `T` sudah diotorisasi · `F` belum |
| `transaction.isposted` | `T` / `F` |
| `transactionitem.mutationtype` | `D` debit · `C` kredit |
| `accounttransactionitem.accounttitype` | `D` penghimpunan · `Z` penyaluran · `C` uang muka (dipakai LPJ/pengembalian) · `P` *(21 baris, belum terverifikasi)* · kosong = item non-rekening-dana |
| `fundentity` (`accounttransactionitem`, `donortotalfund`, `fixedasset`) | `1` Zakat · `2` Infaq & Sedekah · `3` Wakaf · `4` Amil · `5` Non-halal/Lainnya (`dwh.dim_fund_type`) |
| `product.fundcategory` / `cashaccount.fundcategory` | `Z` zakat · `I` infaq · `W` wakaf · `A` amil · `N` non-halal · `T` lainnya |
| `financialaccount.financialaccounttype` | `P` rekening produk (`productaccount`) · `R` piutang (`accountreceivable`) · `C` kas/bank (`cashaccount`) |
| `cashaccount.cashaccounttype` | `A` bank · `P` kas kecil · `R` kas besar (cabang) |
| `accountreceivable.accountreceivabletype` | `E` piutang karyawan · `D` piutang non-karyawan · `C` uang muka · `P` *(12 rekening, belum terverifikasi)* |
| `batchupload.batchuploadtype` | `B` ZIS non rutin / upload bank (`SDULBA`) · `M` ZIS multi bank (`SDMULTI`) |
| `batchupload.authstatus` | `P` pending · `Q` processing · `A` authorized · `F` failed |
| `fund.donor.donortype` | `I` individu · `C` korporat |
| `ashnaf` | 8 golongan mustahiq (FROZEN, istilah Islam) |

> Verifikasi makna kode yang belum tercantum di kode sebelum dipakai untuk logika bisnis baru.

---

## 7. Auth DB — schema `isf_auth`

Schema baru dengan FK nyata ke `users`. Hanya diakses `bff-api`.

| Tabel | PK | Isi |
|---|---|---|
| `users` | `id` | `username` (uppercase), `display_name`, `status`, `session_version` |
| `user_credentials` | `user_id` → users | `password_hash` |
| `user_provider_links` | `user_id, provider` → users | Link OAuth (Google) |
| `tenants` | `id` | Tenant/portal |
| `tenant_memberships` | `user_id, tenant_id` → users, tenants | Keanggotaan + `is_default` |
| `menu` | `menu_key` | Registry menu: `label`, `group_label`, `route_path`, `sort_order`, `status` |
| `role_menu_permission` | `id` | Role × `menu_key` × `action` (view/create/edit/delete…) |
| `menu_cache_version` | `id` | Versi cache menu (invalidasi snapshot sesi) |
| `user_session` | `id` → users | Sesi server-side: `token_hash`, `data` jsonb, `auth_method`, `expires_at` |
| `login_failure` | `id` | Rate-limit login gagal |
| `webauthn_user` / `webauthn_credential` | `user_id` / `id` → users | Passkey |
| `push_subscription` / `push_test_rate` | `id` / `user_id` → users | Web push notifikasi |
| `export_job` | `id` (uuid) → users | Antrian export laporan (menu Unduhan) — **hanya zakat** saat ini |
| `audit_log` | `id` | Event audit (`event`, `user_id`, `tenant_id`, `ip`, `payload`) |

Role user diambil dari `enterprise.listperanuser` (business DB); izin menu dari
`isf_auth.role_menu_permission`. `menus[]` adalah snapshot saat login, jadi perubahan baru
berlaku setelah logout + login (atau saat `menu_cache_version` naik).

---

## 8. Maker-Checker — schema `otorisasi`

| Tabel | PK | Isi |
|---|---|---|
| `submission` | `id` | `entity_type`, `module`, `branch_code`, `payload` jsonb, `status` (DRAFT/PENDING/PROCESSING/AUTHORIZED/REJECTED), `submitted_by`, `result_entity_id`, `dispatch_error`, `dispatch_started_at`, `dispatched_at` |
| `approval_log` | `id` → submission | Jejak approve/reject per level + `notes` |
| `entity_config` | `entity_type` | `module`, `level_required`, `label`, `menu_key` |
| `batch_processing` | `batchid` | Heartbeat proses approve batch upload (sweeper) |

Katalog `entity_config` (zakat dev, 35 entity):

| Modul | entity_type |
|---|---|
| keuangan | `penghimpunan`, `penyaluran`, `transaksi_umum`, `amil_income`, `amil_expense`, `uang_muka`, `uang_muka_pengembalian`, `piutang`, `bank`, `cash_branch`, `petty_cash`, `coa`, `budget_owner`, `upload_penghimpunan`, `hc_zis_upload`, `hc_zis_update_date`, `hc_zis_delete`, `zis_multi_bank_upload`, `zis_multi_bank_delete`, `zis_non_routine_upload`, `zis_non_routine_delete`, `accounting_year_create`, `accounting_day_update`, `accounting_close_day`, `accounting_backdate` |
| penghimpunan | `donor_individual`, `donor_corporate`, `collection_target`, `zisam_internal`, `zisam_external` |
| hr | `hr_employee`, `hr_payroll_param`, `hr_salary_slip` |
| generalaffair | `ga_asset_depreciation`, `ga_asset_mutation` |

Wakaf hanya `budget_owner`. Lifecycle, sweeper, dan recovery manual:
[`architecture/authorization.md`](architecture/authorization.md) dan `CLAUDE.md`.

---

## 9. Datamart — schema `dwh`

Dibaca `report-api` dan dashboard. View `v_*` portal-neutral; file sumbernya di
`infra/db/migrations/dwh/v_*.sql` dan diterapkan ke kedua DB bila laporannya aktif di portal tsb.

**Tabel (zakat):** `dim_branch`, `dim_donor`, `dim_fund_type`, `fact_fundraising_monthly`,
`dm_account_balance`, `dm_asnaf_monthly`, `dm_authorization_summary`, `dm_budget_realization`,
`dm_dist_monthly`, `dm_donor_monthly`, `dm_fund_monthly`, `dm_program_memo`,
`agg_collection_daily` (+ `_meta`), `etl_log`, `etl_watermark`.

**View (zakat, 51)** dikelompokkan:

| Kelompok | View |
|---|---|
| Akuntansi & kas | `v_journal_daily`, `v_general_ledger`, `v_general_transaction`, `v_daily_balance`, `v_cash_mutation`, `v_cash_summary_src`, `v_aruskas_item_account`, `v_amil_cashin`, `v_amil_cashout`, `v_upz_trx` |
| Piutang & uang muka | `v_ar_account`, `v_cashadvance_trx`, `v_piutang_karyawan`, `v_piutang_non_karyawan` |
| Anggaran | `v_budget_summary`, `v_budget_transaction` |
| Penghimpunan | `v_collection`, `v_fund_collection_by_product`, `v_fund_collection_target`, `v_fund_donor`, `v_fund_donor_transaction`, `v_fund_marketer`, `v_fund_marketer_target`, `v_hc_batch_item`, `v_hc_passed_report`, `v_export_penghimpunan_hc_batch`, `v_export_penghimpunan_website` |
| Penyaluran | `v_distribution`, `v_proposal_masuk`, `v_program_realization`, `v_realization_memo`, `v_realization_return`, `v_report_mustahiq_list`, `v_report_realization_*` (4) |
| Dashboard | `v_dashboard_ashnaf_monthly`, `v_dashboard_budget_yearly`, `v_dashboard_dist_monthly`, `v_dashboard_fund_monthly` |
| SDM & GA | `v_hr_attendance_recap`, `v_hr_employee_list`, `v_hr_payroll_recap`, `v_hr_performance_appraisal`, `v_ga_fixed_asset`, `v_ga_atk_*` (5) |

**Wakaf:** tabel masih bernama lama (`dim_cabang`, `dim_donatur`, `fact_penerimaan_monthly`,
`saldo_rekening`, `anggaran_realisasi`, …; schema `datamart` di-rename ke `dwh` 2026-06-01)
dan baru 8 view (`v_cash_mutation`, `v_cash_summary_src`, `v_general_transaction`,
`v_journal_daily`, `v_dashboard_*`).

---

## 10. Migrasi & Seed

Tidak ada tool migrasi (Flyway/Alembic) yang dijalankan otomatis; file SQL diterapkan manual
per DB. Riwayat awal hilang (NTFS, 2026-05-27); snapshot final state ada di
`recovered-schema-*.sql`. Lihat [`infra/db/migrations/README.md`](../../infra/db/migrations/README.md).

| Folder `infra/db/migrations/` | Target | Isi |
|---|---|---|
| `isf_auth/` | auth DB | `recovered-schema-{zakat,wakaf}.sql` + `add-*.sql` inkremental (permission, session/passkey, push, export_job, menu cache) + `seed-menu-and-rolemenu.sql` |
| `otorisasi/` | business DB | `001`–`008` (wakaf: lewati `007`); lihat README di folder |
| `transaction/` | business DB | `009`–`020` + perubahan kolom/index |
| `fund/` | business DB | `V001`, `V002` |
| `personalia/` | business DB | `001`–`007` (guard aset, stok, payroll, absensi, kinerja) |
| `program/` | business DB | `001` index laporan realisasi |
| `dwh/` | business DB | `v_*.sql` view laporan + snapshot schema dwh |
| `seed/` | auth / business | Menu + role_menu per fitur, `entity_config` per entity, `balancesum-config-{zakat,wakaf}.sql` (**jangan** silang portal) |

Aturan: seed/eksperimen dev hanya ke DB `_dev`; jangan jalankan ulang seed backfill di prod.

---

## 11. Perbedaan Zakat vs Wakaf

| Aspek | Zakat | Wakaf |
|---|---|---|
| `otorisasi.entity_config` | 35 entity | 1 (`budget_owner`) |
| `dwh` | 16 tabel (nama Inggris) / 51 view | 13 tabel (nama Indonesia lama) / 8 view |
| `isf_auth.export_job` | ada | belum |
| `personalia` | 93 tabel (migrasi HR/GA diterapkan) | 88 tabel |
| `accounting` | 65 tabel | 67 tabel |
| Config Arus Kas | 31 item AK_MUT | 6 item, COA berbeda |
| DB dev bisnis | `mziss_laz_dev` | `mziss_wakaf` (dipakai langsung) |

---

## 12. Temuan Saat Menyusun (perlu tindak lanjut)

1. `otorisasi.entity_config` zakat: `zis_multi_bank_upload` dan `zis_multi_bank_delete` masih
   memakai `menu_key = 'keuangan.monitoring.otorisasi'` (key lama sebelum migrasi ke Inggris);
   entity lain memakai `finance.monitoring.authorization`.
2. Wakaf dev belum punya `isf_auth.export_job`, padahal migrasi incremental #52 memuatnya.
3. `transaction.transaction` dan `transaction.transactiontype` tidak punya PK (hanya unique
   index untuk `transactionid`).
4. Wakaf belum punya salinan business DB `_dev`; eksperimen dev wakaf mengenai `mziss_wakaf`.

---

## Cara Memperbarui Dokumen Ini

```bash
# Jumlah tabel/view per schema (DSN dibaca runtime dari infra/.env, jangan di-echo)
bash -c 'set -a && source infra/.env && set +a && psql "${DATABASE_URL_ZAKAT/host.containers.internal/localhost}" -c "
select n.nspname, count(*) filter (where c.relkind in (''r'',''p'')) tables,
       count(*) filter (where c.relkind=''v'') views
from pg_class c join pg_namespace n on n.oid=c.relnamespace
where n.nspname not like ''pg_%'' and n.nspname<>''information_schema''
group by 1 order by 1;"'
```

Detail kolom: regenerasi `datadictionary/` (lihat README di folder tersebut).
