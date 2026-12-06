# Specs: Aset Tetap & Depresiasi (`generalaffair`)

**Portal**: zakat (`mziss_laz`, `isf_auth_zakat`)
**Domain**: `generalaffair`
**Tipe**: Master + CRUD + Batch Transaction/Approval + Report
**Legacy Ref**: `docs/legacy-apps/personalia/` (`Asset/*`, `Laporan/fLapAset`, `InventoryScp.py`, `Parameter.py`) + lintas app `docs/legacy-apps/core/scripts/AppInterface/ExternalTransaction.py`
**Rujukan**: `MIGRATION_ANALYSIS.md` (folder ini) · ADR-0001 & ADR-0002 · checklist keamanan A1–F11
**Tanggal**: 2026-12-06

---

## 1. Konteks & Aset yang Dipakai Ulang

Fitur Aset Tetap & Depresiasi mengelola parameter jenis aset beserta pemetaan 9 akun GL (`GLInterfaceMember`), master inventaris aset tetap & aset kelolaan, kalkulasi/eksekusi depresiasi bulanan yang memposting jurnal GL (`GT`), serta Laporan Daftar Aset (tampil & export `.xlsx`).

| Aset Eksisting | Lokasi | Status Penggunaan |
|---|---|---|
| Domain `generalaffair` & pola dokumen | `apps_zakat/{api-python,bff-api,report-api}/app/modules/generalaffair/document*`, `web-vue/src/modules/generalaffair/` | Pakai ulang pola router, `menu.ts`, `routes.ts`, BFF `_resolve_branch`/`branch_scope`, report export `safe_cell()` |
| `scope_guard.py` (`in_scope`, `not_found`) | `apps_zakat/api-python/app/modules/distribution/scope_guard.py` | Tambah entity `FIXED_ASSET` (`personalia.depreciableasset.branchcode`) |
| Pola posting jurnal `GT` (`transaction.*`) | `apps_zakat/api-python/app/modules/finance/transaction/general/service.py` | **Referensi pola** — perlu dilengkapi `accountinstance_id`, `isposted='T'`, `journalitemstatus='P'`, `externaltransaction`, `transactionbatch`, dan cek `accountingday` |
| Engine maker-checker `otorisasi` | `apps_zakat/api-python/app/modules/finance/monitoring/authorization/` + `bff-api/.../monitoring.py` | Dipakai untuk jalur approval depresiasi (dan mutasi aset jika opsi otorisasi dipilih) + `_ENTITY_APPROVER_MENU` (ADR-0002) |
| Lookup COA (`transaction.account`) | `apps_zakat/api-python/app/modules/finance/master/coa/service.py` | Query ulang COA `is_detail='T'` atau endpoint lookup internal domain GA |
| Komponen UI `shared/*` | `TablePagination`, `DateField`, `AmountInput`, `SearchSelect`, `Modal`, `BranchSelect`, `useToast` | Wajib dipakai semua |

---

## 2. Arsitektur & Alur Data

```mermaid
flowchart LR
  UI["web-vue (:5173)<br/>modules/generalaffair/views/assets/*"] -->|GET/POST/PUT + CSRF| BFF["bff-api (:7000)<br/>require_menu + resolve_branch/branch_scope + audit_log"]
  BFF -->|X-Internal-Token| API["api-python (:8000)<br/>modules/generalaffair/assets"]
  BFF -->|X-Internal-Token| RPT["report-api (:8010)<br/>modules/generalaffair/assets"]
  BFF --> AUTHDB[("isf_auth_zakat<br/>menu, role_menu_permission, audit_log")]
  API -->|save_and_submit / dispatch| OTO["otorisasi.submission<br/>(SPVGA gate)"]
  API --> PDB[("mziss_laz<br/>personalia.* + transaction.*")]
  RPT --> DWH[("mziss_laz<br/>dwh.v_ga_fixed_asset")]
```

### Alur Proses Depresiasi (Preview → Submit → Approve → Posting GL)

```mermaid
sequenceDiagram
  actor Maker as GA / ADM
  actor Checker as SPVGA
  participant Vue as web-vue
  participant BFF as bff-api
  participant API as api-python
  participant OTO as otorisasi.submission
  participant DB as mziss_laz (personalia + transaction)

  Maker->>Vue: Pilih tahun proses, klik "Tampilkan Kalkulasi"
  Vue->>BFF: GET /api/generalaffair/assets/depreciation/preview?year=2026
  Note over BFF: resolve_branch(request) -> branch_code
  BFF->>API: proxy GET + branch_code
  API->>DB: Query depreciableasset + fixedasset + fixedassettype + glinterfacemember + accountingday
  DB-->>API: Jadwal penyusutan (dihitung server)
  API-->>Vue: {summary, rows}

  Maker->>Vue: Klik "Proses Depresiasi"
  Vue->>BFF: POST /api/generalaffair/assets/depreciation {year, branch_code?}
  Note over BFF: require_menu(depreciation, tambah), inject user_id & branch_code
  BFF->>API: POST .../depreciation
  Note over API: Hitung ulang jadwal di server, cek COA/accountinstance & tutup buku, hold-guard per (branch, year)
  API->>OTO: save_and_submit(entity_type='ga_asset_depreciation', payload={year, asset_ids, summary})
  OTO-->>Vue: 202 {submission_id, status: 'PENDING'}

  Checker->>Vue: Buka Otorisasi -> Setujui submission
  Vue->>BFF: POST /api/finance/monitoring/authorization/submission/{id}/approve
  Note over BFF: Gate _ENTITY_APPROVER_MENU -> cek generalaffair.approval.asset:edit
  BFF->>API: approve (maker != checker, FOR UPDATE)
  API->>DB: BEGIN TX: lock fixedasset FOR UPDATE, recalc jadwal, update BookValue/Accum/Dates, insert depreciationprocesslog + personalia.transaction/assettransaction + transaction.transaction(GT)/journal/journalitem(accountinstance_id)
  DB-->>API: COMMIT -> core_transactionid + process_id
  API-->>OTO: AUTHORIZED
```

---

## 3. Endpoint Contract

Semua endpoint frontend **hanya** memanggil `bff-api` (`/api/generalaffair/...`). Respons memakai envelope standar `{"data": ..., "meta": {"request_id": "..."}}` atau `{"error": {"code", "message"}, "meta": ...}`. Field JSON dalam English `snake_case`.

### 3.1 Parameter Jenis Aset (`/api/generalaffair/asset-types`)

| Method | Path | Auth (`require_menu`) | Scope Cabang | Ringkasan Logika & Validasi |
|---|---|---|---|---|
| `GET` | `/api/generalaffair/asset-types` | `generalaffair.parameter.asset-type` (`view`) | Global (master tanpa cabang) | Filter `search?`, `parent_type_id?`, paging (`page=1`, `page_size=25`, max 500). Hanya `isdetail = 'T'` join `LParent`. |
| `GET` | `/api/generalaffair/asset-types/groups` | `generalaffair.parameter.asset-type` (`view`) | Global | Daftar grup induk `isdetail = 'F'` (`TANAH`, `BANGUNAN`, `KENDARAAN`, `PERALATAN`) + `fatypecode`. |
| `GET` | `/api/generalaffair/asset-types/lookup/coa` | `generalaffair.parameter.asset-type` (`view`) | Global | Search COA aktif `transaction.account WHERE is_detail = 'T'` (`search`, `limit<=50`). |
| `GET` | `/api/generalaffair/asset-types/{type_id}` | `generalaffair.parameter.asset-type` (`detail`) | Global | Header jenis aset + daftar 9 `gl_interfaces` (`ASSET_T`, `DEPR_T`, `COST_T`, `ASSET_K`, `DEPR_K`, `COST_K_ZA`, `COST_K_IFT`, `COST_K_IFTT`, `COST_K_WA`). |
| `POST` | `/api/generalaffair/asset-types` | `generalaffair.parameter.asset-type` (`tambah`) | Global | Validasi `name` unik (case-insensitive), `parent_type_id` valid (`isdetail='F'`), `depreciation_months >= 0`, tiap `account_code` non-kosong valid di `transaction.account (is_detail='T')`. Set `isdepreciable = 'T' if months > 0 else 'F'`. |
| `PUT` | `/api/generalaffair/asset-types/{type_id}` | `generalaffair.parameter.asset-type` (`edit`) | Global | Update metadata + upsert 9 `GLInterfaceMember` dalam `conn.transaction()`. |

### 3.2 Master & Mutasi Aset Tetap (`/api/generalaffair/assets`)

| Method | Path | Auth (`require_menu`) | Scope Cabang | Ringkasan Logika & Validasi |
|---|---|---|---|---|
| `GET` | `/api/generalaffair/assets` | `generalaffair.asset.list` (`view`) | `resolve_branch` | Filter `search?`, `asset_type_id?`, `category?` (`T\|K`), `status?` (`1\|2`), `branch?` (khusus `all`), `page`, `page_size=25`. |
| `GET` | `/api/generalaffair/assets/lookup/types` | `generalaffair.asset.list` (`view`) | Global | Dropdown `FixedAssetType [IsDetail='T']` + `parent_type_code` (untuk toggle field STNK `03`). |
| `GET` | `/api/generalaffair/assets/{asset_id}` | `generalaffair.asset.list` (`detail`) | `branch_scope` (404 lintas cabang) | Detail lengkap `DepreciableAsset` + `FixedAsset` + riwayat penyusutan (`AssetDepreciationTransItem` urut `deprperiode`). |
| `POST` | `/api/generalaffair/assets` | `generalaffair.asset.list` (`tambah`) | `resolve_branch` | Validasi Pydantic: `register_number` wajib & unik (`DeprAssetType='F'`), `init_value > 0` (`Decimal`, tanpa NaN/inf), `category in ('T','K')`, `fund_entity in (1,2,3,4)` wajib jika `'K'` (null jika `'T'`), `insurance_due_date` wajib jika `is_insured=True`. Perbaiki bug `d > 15`: jika tanggal perolehan > 15, `next_depr_date` = tgl 15 bulan berikutnya (sesuai keputusan O4). |
| `PUT` | `/api/generalaffair/assets/{asset_id}` | `generalaffair.asset.list` (`edit`) | `branch_scope` + hold guard | Update atribut &/atau penghapusan (`status='2'`, wajib `retire_date` & `retire_reason in ('1','2','3','4')`). Jika status `'2'`, set `deprassetstate='N'` agar tidak ikut penyusutan setelah tanggal hapus. (Lihat O2: langsung vs otorisasi). |

### 3.3 Proses Depresiasi Aset (`/api/generalaffair/assets/depreciation`)

| Method | Path | Auth (`require_menu`) | Scope Cabang | Ringkasan Logika & Validasi |
|---|---|---|---|---|
| `GET` | `/api/generalaffair/assets/accounting-years` | `generalaffair.asset.depreciation` (`view`) | Global | Daftar tahun dari `transaction.accountingyear ORDER BY periode_code`. |
| `GET` | `/api/generalaffair/assets/depreciation/preview` | `generalaffair.asset.depreciation` (`view`) | `resolve_branch` | Query param: `year` (int), `branch?`. Menghitung jadwal penyusutan jatuh tempo s.d. `min(31 Des {year}, today, retire_date)` untuk cabang target + cek kesiapan GL interface & `accountinstance` + tutup buku. |
| `POST` | `/api/generalaffair/assets/depreciation` | `generalaffair.asset.depreciation` (`tambah`) | `resolve_branch` | Body hanya `{ "year": 2026, "branch_code"?: "001" }` — **nominal & jadwal TIDAK dikirim client** (dihitung ulang server-side, B12). Jika via otorisasi: `202 {submission_id, status: 'PENDING'}`; dispatcher menjalankan transaksi atomik `FOR UPDATE` + posting GL. |
| `GET` | `/api/generalaffair/assets/depreciation/logs` | `generalaffair.asset.depreciation` (`view`) | `resolve_branch` | Riwayat `depreciationprocesslog` + jumlah item & total nominal transaksi cabang terkait. |

### 3.4 Laporan Daftar Aset (`report-api`, `/api/generalaffair/report/assets`)

| Method | Path | Auth (`require_menu`) | Scope Cabang | Ringkasan Logika & Validasi |
|---|---|---|---|---|
| `GET` | `/api/generalaffair/report/assets` | `generalaffair.report.asset-list` (`view`) | `resolve_branch` | Query params: `asset_type_id?`, `category` (`A\|T\|K`, default `A`), `register_date_from?`, `register_date_to?`, `status?`, `branch?`, `page=1`, `page_size=25`. Baca dari `dwh.v_ga_fixed_asset`. **Tidak dipanggil saat mount**. |
| `GET` | `/api/generalaffair/report/assets/export.xlsx` | `generalaffair.report.asset-list` (`view`) | `resolve_branch` | Stream `.xlsx` (`openpyxl` + `safe_cell()`), filter identik dengan list. |

---

## 4. Database, DWH View & Integrasi GL

1. **Tabel Operasional (`personalia.*`)**: Memakai seluruh tabel legacy eksisting tanpa rename/alter kolom destruktif (lihat rincian 10 tabel pada `MIGRATION_ANALYSIS.md`). Sequence `personalia.seq_*` saat ini sinkron dengan `MAX(pk)`.
2. **Integrasi Jurnal GL ke `transaction.*`** (menggantikan panggilan lintas app `core/ExternalTransaction.CreateTransaction`):
   - Cek periode tutup buku: `SELECT datevalue FROM transaction.accountingday WHERE periode_status = 'A'` (tolak tanggal transaksi `<= LastCloseDate`, serta cek `transaction.accountingyear` bukan `'C'`).
   - Buat/pakai `transaction.transactionbatch` (`batchtag = 'EXT'`, `isposted = 'T'`, `isclosed = 'F'`), `transaction.transaction` (`transactioncode = 'GT'`, `channelcode = '10'`, `authstatus = 'T'`, `isposted = 'T'`, `journalblockid`, `journalno`), `transaction.externaltransaction` (`subsystemcode = 'ADM'`), `transaction.transhistoryofchanges` (`changetype = 'I'`).
   - Buat 2 baris `transaction.transactionitem` (`transactionitemtype = 'G'`, `parameterjournalid = '10'`), `transaction.journalblock`, `transaction.journal` (`journal_type = 'GT'`, `is_posted = 'T'`, `journal_state = 'C'`, `source_app = 'CORE'`, `source_app_class = 'Transaction'`), dan 2 baris `transaction.journalitem` dengan **`accountinstance_id`** dari `transaction.accountinstance (account_code, branch_code, currency_code='IDR')` dan `journalitemstatus = 'P'`, `nilai_kurs = 1.0`, `kode_kurs = 'BOOKING'` (wajib agar muncul di `report-api` Trial Balance & Neraca).
   - Simpan `core_transactionid` kembali ke `personalia.transaction.core_transactionid`.
3. **Migration Guard Baru (`infra/db/migrations/personalia/001_asset_depreciation_guards.sql`)**:
   - Tambah unique partial index anti double-depreciation per aset-periode:
     `CREATE UNIQUE INDEX IF NOT EXISTS uq_asset_tx_item_depr_period ON personalia.assettransactionitem (deprassetid, CAST(deprperiode AS DATE)) WHERE assettransitemtype = 'D';` *(syarat: verifikasi tidak ada duplikat historis di dev & prod sebelum apply — cek lewat query di `plan.md`)*.
4. **DWH View Baru (`infra/db/migrations/dwh/v_ga_fixed_asset.sql`)**:
   - View `dwh.v_ga_fixed_asset` menggabungkan `personalia.depreciableasset` (`deprassettype = 'F'`), `personalia.fixedasset`, `personalia.fixedassettype` (anak & induk), dan `transaction.branchlocation`:
   - Kolom: `deprasset_id`, `register_number`, `asset_name`, `asset_type_id`, `asset_type_name`, `parent_type_code`, `parent_type_name`, `category`, `fund_entity`, `model`, `register_date`, `init_value`, `depreciation_accum_value`, `book_value`, `depreciation_value`, `depreciation_sequence`, `depreciation_state`, `status`, `retire_date`, `retire_reason`, `retire_description`, `is_insured`, `insurance_due_date`, `stnk_due_date`, `description`, `branch_code`, `branch_name`.

---

## 5. Menu Key & Role Permission

| Menu Key | Label UI | Group Sidebar | Route Vue | Roles (`isf_auth.role_menu_permission`) |
|---|---|---|---|---|
| `generalaffair.parameter.asset-type` | Jenis Asset | Parameter | `/generalaffair/parameter/asset-type` | `ADM`, `GA`, `SPVGA` (detail aksi: O3) |
| `generalaffair.asset.list` | Daftar Asset | Aset Tetap | `/generalaffair/asset/list` (+ `/new`, `/:id`, `/:id/edit`) | `ADM`, `GA`, `SPVGA` |
| `generalaffair.asset.depreciation` | Proses Depresiasi Asset | Aset Tetap | `/generalaffair/asset/depreciation` | `ADM`, `GA`, `SPVGA` |
| `generalaffair.report.asset-list` | Laporan Daftar Aset | Laporan | `/generalaffair/report/asset-list` | `ADM`, `GA`, `SPVGA`, `QAC` (O5) |
| `generalaffair.approval.asset` | *(izin approver, tanpa halaman)* | — | — | `SPVGA`, `SPVADM` (jika otorisasi diaktifkan — O1/O2) |

---

## 6. Keamanan (Checklist A1–F11 & Kepatuhan ADR-0001/0002)

| Area | Kontrol Wajib | Implementasi pada Fitur Ini |
|---|---|---|
| **A1/A2 Authz BFF** | `Depends(require_menu(...))` + aksi tepat per method | Semua route BFF memakai `require_menu` (`GET`→`view`/`detail`, `POST`→`tambah`, `PUT`→`edit`). Tidak ada GET yang memutasi data. |
| **A3/A4/A11 Scope Cabang** | `resolve_branch` + `branch_scope` di list, detail, mutasi, depresiasi, report, export | `asset-types` = global (dinyatakan eksplisit). Semua endpoint `assets/*` dan `report/assets*` wajib `resolve_branch` (list, create, preview, process, report, export) dan `branch_scope` (`/{asset_id}`, `PUT /{asset_id}`). |
| **A5/B5 Identitas Pelaku** | `session_json` di BFF + `require_actor` di api-python | `inputuser`, `submitted_by`, `userid` selalu ditimpa `session_user_id(request)`. Tolak request internal tanpa aktor (400). |
| **A6/B17 Gate Approver (ADR-0002)** | `_ENTITY_APPROVER_MENU` | Jika memakai `otorisasi.submission`: daftarkan `ga_asset_depreciation` (dan `ga_asset_mutation` jika dipilih) ke `_ENTITY_APPROVER_MENU` → `generalaffair.approval.asset` agar hanya `SPVGA`/`SPVADM` (bukan `SPVPHP`/`SPVDIST`/`SPVKEU`) yang dapat menyetujui, ditegakkan di `FOR UPDATE` (`deny_entity_type`/`allow_entity_type`). |
| **A7–A10, A12** | `internal_client()`, CSRF, CORS, `quote()` | Semua proxy via `get_api_python`, `post_api_python`, `get_report_api`, `stream_report_export`; tidak ada `Allow-Origin: *` atau bypass CSRF. |
| **B1/B2 SQL Injection** | Parameterized `$1, $2` + `CAST()` | Seluruh filter (`search`, `category`, `status`, tanggal, `branch`) memakai parameter asyncpg; urutan (`ORDER BY`) pakai whitelist konstan; escape `%`/`_` pada `ILIKE`. |
| **B4/F7 Safe Error** | `safe_error(e)` | Tidak pernah mengembalikan `str(e)` mentah/DSN/SQL ke client maupun ke kolom `dispatch_error`. |
| **B6–B9, B12–B15 Maker-Checker & Integritas GL** | `save-and-submit`, `FOR UPDATE`, anti double-posting, validasi server | 1) Proses depresiasi memakai `otorisasi` (`ga_asset_depreciation`), `maker != checker`, tanpa bypass limit kecuali eksplisit dikonfigurasi; 2) Jadwal & nominal depresiasi **wajib dihitung ulang di server** (abaikan nominal client, B12); 3) Hold guard mengunci agar tidak ada 2 submission PENDING bersamaan untuk `(branch_code, year)`; 4) Dispatcher mengunci baris `fixedasset` dengan `FOR UPDATE`, cek ulang `deprassetstate='A'`, `nextdeprdate`, `accountingday`, dan seluruh atomicity (`personalia.*` + `transaction.*`) dalam 1 `conn.transaction()`. |
| **B10/B16 Export XLSX** | `safe_cell()` | Seluruh kolom teks di `export.py` (`register_number`, `asset_name`, `model`, `description`, `asset_type_name`) dibungkus `safe_cell()`. |
| **B11 Internal Auth** | `X-Internal-Token` | Tidak mengecualikan path baru dari middleware internal auth. |
| **D1–D4 Frontend** | Tanpa `v-html`, tanpa `:8000/:8010` langsung | Gunakan `{{ }}`, `shared/api/client.ts`, UI token semantik (`bg-surface`, `text-foreground`), `v-if` berbasis `auth.hasMenu()`. |
| **E1–E6, F1–F11 Secrets & PII** | Tanpa secret/DSN/PII di log, audit_log, URL, E2E | Tidak ada PII sensitif di tabel aset (hanya data inventaris). `audit_log` dan log aplikasi hanya mencatat ID/metadata (`asset_id`, `year`, `branch_code`, `submission_id`), bukan payload penuh atau DSN. |

---

## 7. Keputusan Terbuka (Butuh Konfirmasi User sebelum Implementasi)

| # | Topik | Opsi | Rekomendasi |
|---|---|---|---|
| **O1** | **Otorisasi Proses Depresiasi Asset** | **(a)** Lewat `otorisasi.submission` (maker `GA/ADM`, checker `SPVGA`, `level_required=1`, tanpa bypass limit) · **(b)** Eksekusi langsung oleh `SPVGA` / `GA` seperti legacy | **(a) Maker-checker via `otorisasi`** (memenuhi B6 karena memposting jurnal GL & mengubah buku besar; mencegah self-approval). |
| **O2** | **Otorisasi CRUD Master Aset (`fFixedAsset`, `fEditFixedAsset`) & Jenis Aset (`fFixedAssetType`)** | **(a)** Hybrid: `asset-types` & tambah/ubah metadata non-finansial langsung (+ audit log), sedangkan **penghapusan aset (`status='2'`) & ubah `InitValue`** lewat `otorisasi` · **(b)** Semua tambah/ubah/hapus aset lewat `otorisasi` · **(c)** Semua CRUD master langsung seperti legacy | **(a) Hybrid** (registrasi aset di master hanya mencatat inventaris tanpa jurnal akuntansi; penghapusan/ubah nilai perolehan berdampak ke jadwal depresiasi & nilai buku sehingga butuh approval). |
| **O3** | **Hak Aksi per Role di `role_menu_permission`** | **(a)** `ADM`, `GA`, `SPVGA` semua punya `view/tambah/edit` (parity menu legacy) · **(b)** `GA`/`ADM` `view/tambah/edit`, `SPVGA` hanya `view/detail` + hak approval | **(b)** bila O1=(a) agar pemisahan peran jelas; **(a)** bila butuh fleksibilitas dev/UAT sambil tetap dijaga `maker != checker`. |
| **O4** | **Perbaikan Bug Legacy `SetInitialValue` (`d > 15`) & `FATypeDepreciationTime = 0`** | **(a)** Perbaiki: jika tgl perolehan > 15, `next_depr_date` = tgl 15 bulan berikutnya (dan `last_depr_date = NULL`); tolak `isdepreciable='T'` jika masa manfaat `<= 0` · **(b)** Pertahankan perilaku legacy (`next_depr_date` bulan yang sama) | **(a) Perbaiki** — `lastdeprdate > nextdeprdate` pada aset baru jelas merupakan typo di `InventoryScp.py:416-417`. |
| **O5** | **Akses Laporan Daftar Aset untuk Role `QAC`** | **(a)** Tambahkan `QAC` (konsisten dengan `Laporan Dokumen Masuk/Keluar` di GA) · **(b)** Hanya `ADM;GA;SPVGA` (parity ketat `personalia.mnu`) | **(a) Tambahkan `QAC`** untuk konsistensi audit kualitas laporan domain `generalaffair`. |
| **O6** | **Pemetaan GL `COST_K_WA` (`'NA'` di dev) & COA Kosong** | **(a)** Tolak proses depresiasi (422) bila `account_code` kosong/`'NA'`/`not found` di `transaction.account` (seperti legacy) dan perbaiki data seed GL `COST_K_WA` sebelum UAT · **(b)** Izinkan simpan jenis aset tanpa GL lengkap, validasi saat depresiasi | **(b)** saat input jenis aset (untuk tanah non-depresiasi) + wajib validasi lengkap sebelum depresiasi **(a)**. |
| **O7** | **Scope Halaman `dailybalance` / Tutup Buku (`core/`)** | **(a)** Di Fase B, `ga_asset_depreciation` menulis lengkap ke `transaction.{transaction, transactionitem, journalblock, journal, journalitem}` + `accountinstance_id` + cek `accountingday`/`accountingyear`, sementara batch `CloseDay`/`dailybalance` tetap dianalisis terpisah di modul `core/` · **(b)** Tunda depresiasi sampai modul `Tutup Buku` & `dailybalance` di `core/` dimigrasi | **(a)** — mengikuti pola seluruh modul transaksi `api-python` (`general`, `amil_expense`, `fund_collection`), dan `report-api` sudah mendukung live `journalitem` via `accountinstance_id`. |
| **O8** | **ADR Baru untuk Gate `generalaffair` di `otorisasi`** | **(a)** Buat `docs/adr/0003-otorisasi-generalaffair-asset.md` jika O1/O2 memakai `otorisasi` (memperluas `_ENTITY_APPROVER_MENU` dari ADR-0002) · **(b)** Tidak perlu jika O1=(b) | **(a)** jika O1=(a) disetujui. |
