# Gap Migrasi Legacy `personalia` (Administrasi & Umum + HR) → isf-app

**Tanggal:** 2026-12-06 · **Portal:** zakat (`mziss_laz_dev`, `isf_auth_zakat_dev`) · **Status:** FASE A SELESAI · K1–K10 DISETUJUI · FASE B GELOMBANG 1 (GRUP 1, 2, 9) DI `dev` (SQL BELUM APPLY) · GELOMBANG 1–3 AKTIF DI DEV (SQL APPLIED, E2E LIVE LULUS) · GELOMBANG 4 (GRUP 6–8) BERJALAN  
**Handoff / Checkpoint Claude Code:** [CHECKPOINT.md](CHECKPOINT.md)

Sumber legacy: `docs/legacy-apps/personalia/menus/personalia.mnu` (menu utama, 173 `.dfr`/`.svr`) + `menus/popupmenus/` + `menus/Backup/personalia.mnu` (audit fitur orphaned).
Pembanding: `apps_zakat/{web-vue,bff-api,api-python,report-api}/` (`generalaffair/document/`) dan schema `personalia` (88 tabel) di `mziss_laz_dev`.

---

## 1. Sudah Dimigrasi vs Tidak Dimigrasi

### Sudah Dimigrasi (Domain `generalaffair`)
| Menu Legacy | Project Baru (`apps_zakat/`) | Catatan |
|---|---|---|
| Parameter › Jenis Dokumen (`dokumen/qJenisDokumen`) | `/generalaffair/parameter/document-type` | CRUD penuh (`JenisDokumenView.vue`) |
| Manajemen Dokumen › Dokumen Masuk (`dokumen/qDokumenMasuk`) | `/generalaffair/document/incoming` | CRUD + disposisi (`personalia.disposisi`) |
| Manajemen Dokumen › Dokumen Keluar (`dokumen/qDokumenKeluar`) | `/generalaffair/document/outgoing` | CRUD penuh |
| Laporan › Laporan Dokumen Masuk & Keluar | `/generalaffair/report/{incoming,outgoing}-document` | Preview + export `.xlsx` (`report-api`) |

### Ditolak / Tidak Dimigrasi
- **Tools › Script Exec (`tools/fScriptTest`)** — eksekusi skrip Python arbitrer (RCE langsung); **wajib ditolak** dan tidak dimigrasi ke `isf-app`.
- **File duplikat/orphan legacy** — `MnuKanwil2`, `fAddKanwil`, `fKanwil`, `fAddAnggotaIslam`, `fAddAnggotaWartawan`, `fStockOpnameATK`/`QStockOpnameATK`, `MnuPemakaianATK`, `pMnuInventoryUnit`, `tools/fScriptTest`.
- **Kesehatan & Reimburse (`healthplafond`, `healthreimbursement`, `reimbursementrealization`)** — sudah *orphaned* (dihapus dari `menus/personalia.mnu` aktif, hanya tersisa di `Backup/`); direkomendasikan ditunda (`K6`).

---

## 2. Belum Dimigrasi — 9 Grup Kerja (Prioritas & Pembagian 2 Domain)

Keputusan arsitektur: migrasi dipisah menjadi **2 domain**:
- **`generalaffair`** (*Administrasi & Umum* — melanjutkan modul eksisting): **Grup 1 (Prioritas 1)**, **Grup 2 (Prioritas 2)**, **Grup 3**.
- **`hr`** (*HR & Kepegawaian* — domain baru): **Grup 4–8**, serta fondasi & otorisasi lintas domain **Grup 9**.

| Prioritas | Grup | Domain | Status Fase B | Cakupan Legacy | Kompleksitas | Workflow | Data `mziss_laz_dev` | Folder Analisis |
|---|---|---|---|---|---|---|---|---|
| **P1** | **1** | `generalaffair` | **AKTIF di dev** | **Aset Tetap & Depresiasi**: Jenis Asset + 9 GL Interface, List/Mutasi/Hapus Aset, Proses Depresiasi + Jurnal `GT`, Laporan Daftar Aset | **Tinggi** | CRUD + Otorisasi (`O1`/`O2`) + 1 Report + GL `GT` | `fixedasset` 187, `fixedassettype` 23, `assettransaction` 6.891, `depreciationprocesslog` 33 | [002-ga-fixed-asset-depreciation](../2026-12-06-002-ga-fixed-asset-depreciation/) |
| **P2** | **2** | `generalaffair` | **AKTIF di dev** | **Hubungan Eksternal**: Perwakilan BPZIS & Kanwil, BAZNAS/FOZ/FORSIMTA, Kantor Berita & Wartawan | **Sedang** | CRUD Master–Detail (STI) | `regionarea` 4, `regionrepresentation` 2, `externalorganization` 6, `externalcontact` 4, `individu` 55 (shared) | [003-ga-external-relations](../2026-12-06-003-ga-external-relations/) |
| **3** | **3** | `generalaffair` | **AKTIF di dev** | **Inventaris ATK + 5 Laporan**: Satuan Unit, Daftar ATK & Stok Cabang, Penerimaan/Retur/Pemakaian/Hilang-Rusak/Stock Opname, 5 Laporan ATK | **Tinggi** | CRUD + Mutasi Stok + 5 Report | `inventory` 78, `inventoryunit` 36, `inventorystock` 148 (78 `NULL`), `inventorytransaction` 51, items 195 | [004-ga-atk-inventory](../2026-12-06-004-ga-atk-inventory/) |
| **4** | **9** | `hr` + `ga` | **AKTIF di dev** | **Fondasi Domain `hr`, Otorisasi HR/GA & Role Parity**: `domains.ts`, `RoleMenuView.vue`, `_ENTITY_APPROVER_MENU` (`ADR-0002`), role `MGR/GM/DIR/STAFF`, pembatasan `SPVGA` | **Sedang–Tinggi** | Arsitektur & Otorisasi | `otorisasi.entity_config` 0 HR/GA; 1 pending legacy `HR002`; 4 role baru belum di DB | [010-hr-ga-authorization-parity](../2026-12-06-010-hr-ga-authorization-parity/) |
| **5** | **4** | `hr` | **AKTIF di dev** | **Parameter Organisasi & Master HR**: Bidang Kerja, Level Jabatan (+ Job Desk), Jabatan–Bidang Kerja, Jam Kerja, Kode Absensi, Pemetaan Login Karyawan | **Sedang** | CRUD + Upload Job Desk | `workunit` 28, `position` 2, `workunitposition` 9, `parameterglobal` 11, `attendancesymbols` 49, `logincorporate` 2 (yatim) | [005-hr-org-master-parameter](../2026-12-06-005-hr-org-master-parameter/) |
| **6** | **5** | `hr` | **AKTIF di dev** | **Data Karyawan, Karier, Pelatihan & Prestasi**: Master Karyawan (`HR001`/`HR002`), Penempatan, Grade, Kontrak, Aktif/Nonaktif, Pelatihan, Prestasi, Laporan Daftar Karyawan | **Tinggi** | CRUD + Otorisasi (`HR001`/`HR002`) + 1 Report | `employee` 49, `careerhistory` 54, `rankhistory` 58, `contracthistory` 4, `training` 104, `employeetraining` 109 (5 orphan) | [006-hr-employee-career](../2026-12-06-006-hr-employee-career/) |
| **7** | **6** | `hr` | **SIAP GELOMBANG 4** | **Kehadiran & Cuti Kerja**: Absensi Karyawan/Manual HRD/Import Excel/Peragaan, Rekap Absensi, Plafond & Ganti Tahun Cuti, Pengajuan/Tinjauan/Aktivasi/Histori Cuti (`R/M/P`) | **Tinggi** | CRUD + Import Excel + Approval 2-Tahap + 1 Report | `attendance` 5.060, `offwork` 26 (`R` 24, `P` 2, `M` 0), `offworkplafond` 30 (tahun `2020`) | [007-hr-attendance-leave](../2026-12-06-007-hr-attendance-leave/) |
| **8** | **7** | `hr` | **SIAP GELOMBANG 4** | **Penggajian & Kesehatan/Reimburse**: Grup/Item/Rencana Gaji (`HR005–HR011`), Variabel Gaji, Buat Slip & Riwayat Gaji, Rekap Gaji, *(audit Kesehatan/Reimburse orphaned)* | **Tinggi** | CRUD + Otorisasi + Formula AST + 1 Report | `salaryhistory` 97 (`2013–2025`), `salaryitemhistory` 1.163 (12 orphan), `salaryscheme` 1; `healthplafond` 3 (orphan) | [008-hr-payroll-reimbursement](../2026-12-06-008-hr-payroll-reimbursement/) |
| **9** | **8** | `hr` | **SIAP GELOMBANG 4** | **Penilaian Kinerja (PA), PPK & Sasaran Kerja**: Ukuran Kinerja & Bobot Unit, Download/Upload Target & Pencapaian, PPK, Input/Approval/Upload File Legal PA | **Tinggi** | CRUD + Upload/Download + Approval PA | `performanceparameter` 44, `performanceworkunitparameter` 464 (384 orphan), `performanceappraisal` 0, `performanceitem` 238 (orphan), `targetachievement` 8 | [009-hr-performance-development](../2026-12-06-009-hr-performance-development/) |

---

## 3. Temuan Lintas Grup

1. **Integrasi GL lintas app ke `core/` hanya ada di Aset Tetap (Grup 1)**:
   - `fDepreciation_data.py` → `InventoryScp.py:SendTransaction()` memanggil `ExternalTransaction.CreateTransaction` (`transaction_code='GT'`, `subsystemcode='ADM'`) di `docs/legacy-apps/core/`, menulis `transaction.{transaction, transactionitem, externaltransaction, transhistoryofchanges, transactionbatch, journalblock, journal, journalitem}` dengan **`accountinstance_id`** (`transaction.accountinstance`) dan cek **`transaction.accountingday` (`periode_status='A'`)**.
   - Modul `finance/transaction/general/service.py` saat ini menulis `GT` **tanpa** mengisi `accountinstance_id` (padahal `report-api` Trial Balance memakainya), `isposted='T'`, `transactionbatch`, maupun cek `accountingday`. Sementara modul Tutup Buku penuh (`CloseDay` / `dailybalance` di `core/`) memang belum dimigrasi dan tetap butuh analisis `core/` terpisah.
   - **Penggajian (Grup 7)** dan **ATK (Grup 3)** **tidak** menulis jurnal GL maupun ke `transaction.*` (murni internal `personalia.*`).
2. **Temuan Keamanan Kritis `SPVGA` di `isf_auth_zakat_dev` (Grup 9)**:
   - Saat ini `SPVGA` memegang `finance.monitoring.authorization` penuh `{detail, edit, hapus, tambah, view}` — artinya role GA bisa menyetujui transaksi keuangan. Wajib dibatasi via per-entity gate (`_ENTITY_APPROVER_MENU`, pola **ADR-0002**) dan mencabut aksi `edit/tambah/hapus/detail` pada `finance.monitoring.authorization` bersamaan seed gate baru.
3. **Role Parity & UI `RoleMenuView.vue` (Grup 4, 5, 6, 8, 9)**:
   - 15 role sudah ada di `isf_auth_zakat_dev` (`ADM`, `GA`, `SPVGA`, `SPVADM`, `SPVKEU`, `QAC`, dll.), tetapi **`MGR`, `GM`, `DIR`, `STAFF` belum ada (`0` baris)** di `enterprise.peran` maupun `isf_auth.role_menu_permission`.
   - `appadmin/service.py:178-179` menyaring `list_role_menu_permission` dengan `EXISTS (enterprise.listperanuser)` sehingga role baru tanpa user tak tampil di UI; `RoleMenuView.vue` juga butuh `'hr'` di `DOMAIN_LABELS` & `DOMAIN_ORDER`.
4. **Shared `personalia.individu` & Strategi Sequence ID**:
   - `personalia.individu` (55 baris) dipakai bersama **Hubungan Eksternal (Grup 2)**, **Karyawan (Grup 5)**, dan `account_manager` — wajib proyeksi kolom eksplisit (larang `SELECT *` agar KTP/rekening tidak bocor ke endpoint kontak) dan guard relasi sebelum nonaktif/hapus.
   - Seluruh `personalia.seq_*` sinkron dengan `MAX(pk)`, sedangkan `personalia.id_gen` tertinggal di banyak tabel (`INDIVIDU`, `CAREERHISTORY`, `RANKHISTORY`, `ACHIEVEMENT`, `FAMILY`, dll.) dan hampir tidak ada FK/UNIQUE constraint di Postgres — direkomendasikan pakai `nextval('personalia.seq_*')` / advisory lock alih-alih `id_gen`.
5. **Anomali Data Dev (`mziss_laz_dev`) & Kerentanan Legacy yang Wajib Ditutup**:
   - Seluruh data karyawan/aset/transaksi di dev masih memakai `branchcode='001'` (`personalia.branch` kosong 0 baris) — semua endpoint baru wajib tetap menegakkan `resolve_branch`/`branch_scope` lewat `branchcode`/`individu.branchcode`.
   - Celah `HIGH` di legacy yang ditutup di `specs.md`: blokir akses PII karyawan di-comment-out (`STAFF`, Grup 5), `eval()` rumus gaji (Grup 7 → AST whitelist), path traversal upload/download (Grup 4/6/8 → `read_upload` + `Path.resolve()`), self-approval cuti/PA/depresiasi (Grup 1/6/8), `UPDATE offworkplafond` tanpa `WHERE` (Grup 6), bug tanggal `d > 15` depresiasi (Grup 1), bug swap `R`/`T` Rekap ATK & 78 baris `inventorystock` `branchcode IS NULL` (Grup 3).

---

## 4. Keputusan Terbuka & Status Persetujuan (`K1–K10`)

> **Disetujui penuh oleh user (2026-12-06):** seluruh opsi **rekomendasi** `K1–K10` diterima sebagai acuan Fase B. Verifikasi prasyarat Grup 1 di `mziss_laz_dev` mengonfirmasi **0** duplikat historis `(deprassetid, CAST(deprperiode AS DATE))` pada `personalia.assettransactionitem WHERE assettransitemtype = 'D'`.

| # | Topik | Grup | Opsi Rekomendasi | Alternatif |
|---|---|---|---|---|
| **K1** | Otorisasi Aset Tetap & Depresiasi | 1 | **Hybrid**: registrasi aset langsung; proses depresiasi & hapus/ubah nilai aset lewat `otorisasi` (`ga_asset_*`, approver `SPVGA`) | Semua via `otorisasi`, atau semua eksekusi langsung tanpa maker-checker |
| **K2** | Posting GL `GT` Depresiasi & Bug `d > 15` | 1 | Tulis jurnal `GT` lengkap dengan `accountinstance_id` + cek `accountingday`, pisahkan `CloseDay`/`dailybalance` ke analisis `core/`; perbaiki bug `d > 15` & tolak umur `0` | Tulis pola `general/service.py` minimal tanpa `accountinstance_id`, atau ikuti bug legacy |
| **K3** | Otorisasi ATK & Perbaikan Stok | 3 | **Direct write teraudit** (`FOR UPDATE`, `qty > 0`, Stock Opname *immutable*); bersihkan 78 baris `inventorystock` `NULL` + `UNIQUE (invid, branchcode)`; perbaiki swap `R`/`T` di Rekap ATK | Aktifkan `save-and-submit` otorisasi untuk Stock Opname/Master ATK; biarkan tanpa constraint DB |
| **K4** | Otorisasi Karyawan (`HR001/002`) & Penggajian (`HR005–011`) | 5, 7, 9 | Aktifkan `save-and-submit` + `_ENTITY_APPROVER_MENU` (`hr.approval.employee`, `hr.approval.payroll_param`, `hr.approval.salary_slip`, approver `SPVGA`, **cabut** hak finance `SPVGA`), plus guard `HR` & AST formula parser | CRUD langsung teraudit (tanpa `otorisasi`) atau tetap pakai `SPVADM` juga |
| **K5** | Role Baru (`MGR/GM/DIR/STAFF`) & Self-Service (ESS) | 4, 5, 6, 7, 8, 9 | Tambah 4 role ke `enterprise.peran` & `isf_auth` + hapus filter `listperanuser` di `RoleMenuView`; buka ESS bertahap (masking PII di list karyawan, `STAFF` absen hari ini via jam server, ajukan cuti, baca slip sendiri setelah mapping user↔employee siap, PA atasan → persetujuan karyawan 1x final) | Tunda ESS (`MGR/GM/DIR/STAFF`) di gelombang awal; migrasi untuk `ADM/GA/SPVGA/SPVKEU/QAC` saja dulu |
| **K6** | Nasib Modul Kesehatan & Reimburse (*Orphaned*) | 7 | **Tunda** migrasi Kesehatan/Reimburse (sudah dihapus dari `personalia.mnu` aktif & dialog edit hilang) | Hidupkan kembali penuh (plafond + klaim 90% + otorisasi) di Fase B |
| **K7** | Penempatan Pemetaan Login ↔ Karyawan (`fLoginCorpAssign`) | 4, 6 | Kelola sebagai field opsional `employee_id` di `appadmin/users` (tetap sinkron ke `personalia.logincorporate`, guard C3/C7, khusus `ADM`) | Buat halaman terpisah `/hr/master/login-mappings` |
| **K8** | Workflow Cuti & Storage Dokumen HR | 4, 6, 8 | Cuti 2-tahap (`Review` → `Aktivasi`, `maker != approver/activator`, `FOR UPDATE`, status ditolak `'T'` bukan hard-delete); Job Desk & dokumen PA/PPK/Target disimpan di disk terkanonik (`read_upload` + `Path.resolve()`) | Gabung cuti 1 tahap / pindah ke `otorisasi`; simpan file di `BYTEA` / S3 |
| **K9** | Strategi ID & Anomali Data Dev | 2–8 | Pakai `nextval('personalia.seq_*')` / advisory lock di app (tanpa tergantung `id_gen` yang tertinggal); query pakai `INNER JOIN` aman; bersihkan orphan dev kritis (384 `performanceworkunitparameter`, 238 `performanceitem`, duplikat `targetachievement`, 78 `inventorystock` `NULL`) sebelum/saat migrasi | Sinkronkan seluruh `personalia.id_gen` via migration & biarkan orphan tanpa cleanup |
| **K10** | Cetak Dokumen RTF/XLS Legacy & `ADR-0003` | 5, 7, 8, 9 | Ganti cetak RTF `.doc` (Kartu Karyawan, Pelatihan, Slip Gaji, PA) dengan print HTML Vue aman + export `.xlsx` (`safe_cell()`); buat `docs/adr/0003-otorisasi-hr-ga-dan-domain-hr.md` saat Fase B mulai | Generate PDF server-side (WeasyPrint/ReportLab) untuk slip gaji & PA |

### Keputusan Detail Gelombang 2 (disetujui user 2026-12-06)

- **Grup 3 (ATK, `004` §7)** — seluruh Opsi A: (#1) 4 transaksi mutasi hanya boleh di-edit bila `transaction_date` tidak mendahului Stock Opname terakhir cabang (lock `FOR UPDATE`, stok ≥ 0), Stock Opname *immutable*, tanpa DELETE fisik; (#2/#3) sesuai K3; (#4) perbaiki swap `R`/`T`, acuan stok awal = opname terakhir + batas `transactionid` (tanpa double-count) + banner periode efektif; (#5) `transactionno` auto via `personalia.custom_idgen` (`TRANSACTION`, `FOR UPDATE`/advisory lock) read-only di UI, label `"No. PO / Invoice"`; (#6) tabel kosong `invreceivetransaction`/`normalinv*` arsip read-only; (#7) `resolve_branch` seragam termasuk 5 laporan; (#8) Master ATK + stok cabang satu halaman (`generalaffair.parameter.stationery-item`). `sort_order` menu ATK: **1014–1025**.
- **Grup 4 (HR Org Master, `005` §7)** — O1/O2 = K7 (`employee_id` di `appadmin/users`, mutasi khusus `ADM`), O3 = K8, O5 = domain `hr` Grup 9; **O4** blokir nonaktif (409) bila ada child unit/karyawan aktif; **O6** input `HH:MM`, simpan `HH.MM` di `parameterglobal`; **O7** assignment manual (tanpa sync cartesian). `sort_order` menu HR: **1101–1106**.
- **Storage Job Desk (K8)** — helper `read_upload` belum ada (dibuat di Grup 4, reusable Grup 6/8); file disimpan di **named volume compose** baru (`JOBDESK_REPO_DIR`, mis. `isf-zakat-hr-files` → `/data/hr-files`) di `docker-compose.zakat.yml` + `infra/.env.example` (container perlu di-recreate saat aktivasi).
- **K7 lintas DB** — mapping user↔employee menulis `isf_auth` + `personalia.logincorporate` (non-atomik): wajib urutan tulis + kompensasi bila langkah kedua gagal, dan diuji.

---

## 5. Usulan Urutan Gelombang Build (Fase B)

Mengikuti prioritas user (**P1 Aset Tetap → P2 Hubungan Eksternal → sisa**) dan ketergantungan teknis:

| Gelombang | Grup | Status | Fokus Build (`/nuwis-migrate` per worktree) | Prasyarat |
|---|---|---|---|---|
| **Gelombang 1 (Prioritas Utama + Fondasi)** | **Grup 1 (P1)** ∥ **Grup 2 (P2)** ∥ **Grup 9** | **AKTIF di dev** | Aset Tetap & Depresiasi (`generalaffair`), Hubungan Eksternal (`generalaffair`), Fondasi Domain `hr` + Gate Otorisasi HR/GA + Role Parity | Konfirmasi `K1–K10` |
| **Gelombang 2 (`generalaffair` selesai + `hr` inti)** | **Grup 3** ∥ **Grup 4** | **AKTIF di dev** | Inventaris ATK + 5 Laporan (`generalaffair`), Parameter Organisasi & Master HR (`hr`) | Fondasi `hr` (Grup 9) |
| **Gelombang 3 (`hr` transaksi & karyawan)** | **Grup 5** | **AKTIF di dev** | Data Karyawan, Karier, Pelatihan, Prestasi & Laporan (`hr`) | Grup 4 (`workunit`, `position`, `logincorporate`) + Grup 9 (`hr_employee`) |
| **Gelombang 4 (`hr` operasional & evaluasi)** | **Grup 6** ∥ **Grup 7** ∥ **Grup 8** | **SIAP** | Kehadiran & Cuti, Penggajian (AST formula), Penilaian Kinerja PA/PPK/Target (`hr`) | Grup 4 & Grup 5 (`employee`, `workunit`, `logincorporate`) |

---

## 6. Progres & Verifikasi Fase B Gelombang 1 (Grup 9, Grup 2, Grup 1)

**Status:** **MERGED KE `dev` & TERVERIFIKASI** (belum di-apply ke DB dev, container belum di-restart, belum di-push).

### Commit Integrasi di `dev`
- `8a106f1` — `[PERSONALIA-MIGRATION] merge(hr-authz): Gelombang 1 Grup 9 fondasi domain hr & otorisasi HR/GA` (`docs/adr/0003-otorisasi-hr-ga-dan-domain-hr.md`)
- `b6b9e6d` — `[PERSONALIA-MIGRATION] merge(ga-external-relations): Gelombang 1 Grup 2 Hubungan Eksternal`
- `8e5b27b` — `[PERSONALIA-MIGRATION] merge(ga-fixed-asset): Gelombang 1 Grup 1 Aset Tetap & Depresiasi`
- `0ff8341` — `[PERSONALIA-MIGRATION] fix(wave1-integration): selaraskan ADR-0004, seed SPVGA-only K8, sort_order GA, dan test gate` (`docs/adr/0004-otorisasi-generalaffair-asset.md`)
- `6a1e0b9` — `[PERSONALIA-MIGRATION] fix(security): persist guard-recomputed payload pada submit_for_auth dan blokir draft langsung aset GA`
- `8433dae` — `[PERSONALIA-MIGRATION] fix(wave1-integration): sesuaikan pola SQL scope_guard FIXED_ASSET & mock tx test`

### Security Review & Full Regression (`dev` @ `8433dae`)
- **Security review (`nuwis-security-reviewer`, `b20640d..HEAD`)**: **0 HIGH, 1 MEDIUM** (`B12`/`B17`: jalur 2-langkah draft+submit tidak mem-persist hasil hitung `_submit_guard` di `repo.submit_submission`, plus BFF mengizinkan `POST/PUT /submission/` langsung untuk entity aset GA) — **diperbaiki di `6a1e0b9`**.
- **`api-python` full pytest (`docker run --rm`)**: **938 passed, 16 skipped, 0 failed**.
- **`report-api` full pytest (`docker run --rm`)**: **199 passed, 0 failed**.
- **`bff-api` pytest (`test_hr_authorization_gate`, `test_ga_external_relations`, `test_ga_fixed_asset`, `test_donor_authorization`, `test_collection_target_bff`, `test_monitoring_dispatch_fields`)**: **60 passed, 0 failed**.
- **`web-vue` (`npx vue-tsc --noEmit`)**: **exit 0 (0 error)**.
- **`codemod-visual-tokens.mjs --check` pada seluruh file Vue Gelombang 1**: **`cek: 0 file`** (exit 0).
- **E2E scripts (`bash -n`)**: `testing/api-e2e/e2e-hr-ga-authorization.sh`, `testing/api-e2e/e2e-ga-external-relations.sh`, `testing/api-e2e/e2e-ga-fixed-asset.sh` **exit 0**; zero changes di `apps_wakaf/`, `infra/.env`, `docs/legacy-apps/`.

### Urutan Apply ke Environment Dev Portal Zakat (Menunggu Konfirmasi User)
1. **Restart container Zakat**: `isf-zakat-api-python`, `isf-zakat-report-api`, `isf-zakat-bff-api`, `isf-zakat-web-vue`.
2. **Apply ke Business DB (`mziss_laz_dev`)**:
   1. `infra/db/migrations/seed/seed-roles-hr-parity.sql`
   2. `infra/db/migrations/personalia/001_asset_depreciation_guards.sql`
   3. `infra/db/migrations/dwh/v_ga_fixed_asset.sql`
   4. `infra/db/migrations/seed/seed-entity-config-ga-asset.sql`
3. **Apply ke Auth DB (`isf_auth_zakat_dev`)**:
   1. `infra/db/migrations/seed/seed-menu-hr-otorisasi.sql`
   2. `infra/db/migrations/seed/seed-menu-ga-external-relations.sql`
   3. `infra/db/migrations/seed/seed-menu-ga-fixed-asset.sql`
4. **Verifikasi live**: logout + login ulang user uji (refresh snapshot `menus[]`), lalu jalankan `testing/api-e2e/e2e-hr-ga-authorization.sh`, `testing/api-e2e/e2e-ga-external-relations.sh`, dan `testing/api-e2e/e2e-ga-fixed-asset.sh`.

---

## 7. Progres & Verifikasi Fase B Gelombang 2 (Grup 3, Grup 4)

**Status:** **MERGED KE `dev` & TERVERIFIKASI** (SQL belum di-apply, container belum di-recreate, belum di-push).

### Commit Integrasi di `dev`
- `20285d3` — docs: kunci keputusan detail Gelombang 2 (README §4)
- `35a573b` — `merge(ga-atk-inventory)`: Grup 3 Inventaris ATK + 5 Laporan (`generalaffair/stationery`, 12 menu `sort_order` 1014–1025)
- `82fdf98` — `merge(hr-org-master)`: Grup 4 Parameter Organisasi & Master HR (`hr/master`, `hr/parameter`, `employee_id` di `appadmin/users`, `app/core/uploads.py`, volume `isf-zakat-hr-files`; 5 menu `sort_order` 1101–1105). Konflik `api-python/app/main.py` diselesaikan; migrasi HR di-rename `003_hr_org_master_indexes.sql`.
- `30e5c4c` — `fix(ga-atk-security)`: tolak transaksi/opname bertanggal mundur sebelum opname terakhir (409 `OPNAME_LOCKED`) + urutan lock stok anti-deadlock.

### Security Review & Full Regression (`dev` @ `30e5c4c`)
- **Security review (`nuwis-security-reviewer`, `20285d3..HEAD`)**: **0 HIGH, 1 MEDIUM** (B14/B15 POST ATK bertanggal mundur sebelum opname) — **diperbaiki di `30e5c4c`**. Authz BFF, branch scope ATK, IDOR, SQLi, upload/download Job Desk (ext+magic+10 MB, uuid, `resolve()`+`is_relative_to`), guard ADM/self-change pemetaan login, kompensasi lintas DB, `safe_cell()` xlsx: lolos.
- **`api-python`**: **1036 passed, 16 skipped** (+10 test perbaikan ATK; suite ATK 58 passed). **`report-api`**: **219 passed**.
- **`bff-api` full**: 786 passed, **77 error identik dengan baseline `20285d3`** (`socket.gaierror` DNS host DB di container sekali pakai — lingkungan, bukan regresi).
- **`vue-tsc`**: exit 0 · **visual tokens**: `cek: 0 file` · **`bash -n`** `testing/api-e2e/e2e-ga-atk-inventory.sh`, `testing/api-e2e/e2e-hr-org-master.sh`: OK · 0 perubahan di `apps_wakaf/`, `infra/.env`, `docs/legacy-apps/`.

### Urutan Apply ke Environment Dev (Menunggu Konfirmasi User)
1. **`mziss_laz_dev`**: `personalia/002_inventorystock_integrity.sql` (RAISE bila duplikat; hapus 78 baris `NULL`) → `dwh/v_ga_atk_{receipt,return,usage,disposal,mutation}.sql` → `personalia/003_hr_org_master_indexes.sql` (cek `uq_logincorporate_employeeid`).
2. **`isf_auth_zakat_dev`**: `seed/seed-menu-ga-atk-inventory.sql`, `seed/seed-menu-hr-org-master.sql` (logout + login).
3. **Recreate** `isf-zakat-api-python` (volume `isf-zakat-hr-files` + `JOBDESK_REPO_DIR`; pastikan user container bisa menulis `/data/hr-files`), restart `report-api`, `bff-api`, `web-vue`.
4. E2E live: `testing/api-e2e/e2e-ga-atk-inventory.sh`, `testing/api-e2e/e2e-hr-org-master.sh` (butuh user single-branch & `QAC` di dev).

### Temuan Terbuka Gelombang 2
- ATK: UNIQUE `invunitcode`/`invcode` + backfill `inventoryunit.status` (31 `NULL`) dari specs §4.1 belum dibuat — butuh keputusan.
- ATK: format `transactionno` (`{YYYY}{M}.{cabang}.{0000001}`) disimpulkan dari data dev (`InventoryScp.py` tidak ditemukan) — verifikasi vs legacy.
- HR: kompensasi lintas DB pemetaan login best-effort (gagal ganda → `MAPPING_SYNC_FAILED` + log CRITICAL, cek manual).
- Panduan operator (`/nuwis-userguide`) & parity check (`/nuwis-verify`) Grup 3/4 belum dijalankan.

---

## 8. Aktivasi Dev Gelombang 1 + 2 & Tindak Lanjut (2026-12-06, disetujui user)

### Perbaikan pra/pasca-aktivasi di `dev`
- `f5e696e` — `fix(ga-atk-parity)`: `transactionno` dari **tanggal input** (parity `InventoryScp.py:GenerateTransactionNo`); duplikat master satuan/ATK = **kode + nama** (data legacy memakai kode sebagai kode kategori: 11× `PCS`, `BLPN` 4 item, `KRTS` 5 item — cek kode saja memblokir edit item legacy); migrasi `personalia/004_inventoryunit_status_default.sql` (backfill `status` NULL→`'A'` + `DEFAULT 'A'`, tanpa `NOT NULL`). **UNIQUE `invunitcode`/`invcode` sengaja tidak dibuat.**
- `b04ac14` — `fix(seed-roles)`: deskripsi role HR dipendekkan (≤ 50, `enterprise.peran.deskripsi varchar(50)`).
- `3860827` — `fix(hr-attendance-codes)`: 16/49 kode absensi legacy (`*` 1.365 baris, `?` 144, `I/PC`, `H, I/DT`, …) tidak bisa dikelola karena regex path; endpoint detail/ubah/hapus jadi `/attendance-codes/detail?symbol=…` (BFF + api-python + FE).
- `38db07d` — `fix(e2e)`: script ATK (kode ≤ 10 karakter, duplikat kode+nama) & otorisasi HR/GA (`data.user.menus`).

### Apply SQL (selesai, `ON_ERROR_STOP`, per file atomik)
- **`mziss_laz_dev`**: `seed-roles-hr-parity` → `personalia/001` → `dwh/v_ga_fixed_asset` → `seed-entity-config-ga-asset` → `personalia/002` → `dwh/v_ga_atk_{receipt,return,usage,disposal,mutation}` → `personalia/003` → `personalia/004`.
- **`isf_auth_zakat_dev`**: `seed-menu-hr-otorisasi` → `seed-menu-ga-external-relations` → `seed-menu-ga-fixed-asset` → `seed-menu-ga-atk-inventory` → `seed-menu-hr-org-master`.
- Verifikasi: role `MGR/GM/DIR/STAFF` ada; `entity_config` `ga_asset_{depreciation,mutation}`; `inventorystock` NULL = 0 + `uq_inventorystock_invid_branchcode`; `uq_asset_tx_item_depr_period`, `uq_logincorporate_employeeid`; 6 view `dwh.v_ga_*`; menu GA 25 / HR 7 tanpa bentrok `sort_order`; **`SPVGA` di `finance.monitoring.authorization` tinggal `view`**.

### Container (project `isf-zakat`, prod `isf-app_zakat-*` tidak disentuh)
- `isf-zakat-api-python` di-recreate (volume `isf-zakat-hr-files` → `/data/hr-files`, `JOBDESK_REPO_DIR`, writable); `report-api`, `bff-api`, `web-vue` di-restart; semua healthy.

### E2E live (user uji dev `GATEST`=GA, `SPVGATEST`=SPVGA, `QACTEST`=QAC dibuat hanya di DB dev; `ADMTEST`=ADM)
| Script | Hasil |
|---|---|
| `e2e-hr-org-master.sh` | **PASS (44 cek)** — termasuk kode legacy `*`/`I/PC` (detail 200, hapus terpakai 409) |
| `e2e-ga-atk-inventory.sh` | **PASS** |
| `e2e-ga-external-relations.sh` | **PASS** |
| `e2e-ga-fixed-asset.sh` | **PASS** |
| `e2e-hr-ga-authorization.sh` | **PASS=13 FAIL=0 SKIP=4** (SKIP: login `ADMIN` dev, butuh `FIN_SUB_ID`/`HR_SUB_ID` pending) |

Regresi pasca-perbaikan: api-python **1047 passed**, report-api **219 passed**, bff-api suite HR/GA **56 passed**, `vue-tsc` exit 0.

### Masih terbuka
- 1 pending legacy `HR002` di `enterprise.otorentri` — tangani di Grup 5 sebelum cut-over.
- Produksi (`mziss_laz`, `isf_auth_zakat`) **belum** di-apply — butuh persetujuan terpisah.
- Data uji E2E tertinggal di dev (unit/item ATK `E2E*`/`U*`, termasuk satuan `Dup` id 38 dari run awal).

---

## 9. Fase B Gelombang 3 — Grup 5 Data Karyawan, Karier, Pelatihan & Prestasi

**Status:** **MERGED KE `dev` & AKTIF DI DEV** (belum di-push; produksi belum di-apply).

### Keputusan
D1 = K4 (`hr_employee` save-and-submit, approver **SPVGA saja**), D2 = K5 (tier PII di API/BFF: `STAFF` diri via `logincorporate`, `MGR/GM/DIR` bawahan langsung via `employee.supervisorid` tanpa gaji/NIK/rekening/agama/status nikah, fail-closed tanpa mapping), D3 `individu.branchcode`, D4 = K9, D5 Opsi A (toleransi orphan, hapus child di Edit), D6 = K10. `sort_order` 1111–1115.

### Commit
- `09c6841`, `27c3072`, `3b22581` (branch `feat/hr-employee-career`) → merge `4165a46`. `3b22581` menutup **HIGH** (self review): payload submission `hr_employee` (NIK/gaji/rekening) terbaca role yang hanya punya `hr.employees:view` → kini butuh `tambah`/`edit` atau menu approver (`_ENTITY_VIEW_NEEDS_WRITE`).
- `fix(hr-pii)` — agama, status nikah, tanggungan, riwayat aktif disembunyikan dari tier atasan (N1 review independen).

### Verifikasi
- **Security review independen (`nuwis-security-reviewer`, `5845cc9..HEAD`)**: **0 HIGH, 0 MEDIUM**. Catatan: N1 ditindaklanjuti; N2 grade/penempatan/kontrak/pelatihan/prestasi/foto = tulis langsung (sesuai D1); N3 `employeetraining.trainingid` = PK (1:1, hapus aman — diverifikasi di dev); N4 laporan memuat HP pribadi untuk role HR (parity).
- **api-python 1184 passed**, **report-api 231 passed**, **bff-api 930 passed** (+77 error lingkungan `socket.gaierror`, jumlah sama dengan baseline), `vue-tsc` 0, visual tokens 0.
- **Apply dev**: `dwh/v_hr_employee_list.sql` (49 baris), `seed-entity-config-hr-employee.sql` → `mziss_laz_dev`; `seed-menu-hr-employee-career.sql` → `isf_auth_zakat_dev`; 4 container di-restart (healthy).
- **E2E live `testing/api-e2e/e2e-hr-employee-career.sh`: PASS (71 cek)**; SKIP uji lintas cabang (data dev hanya cabang 001).

### Terbuka
- Label enum pendidikan/agama/pernikahan (`web-vue/src/modules/hr/types/employee.ts`) perlu konfirmasi bisnis.
- Foto karyawan diunggah langsung (bukan maker-checker) — keputusan builder di luar spec.
- Pending legacy `HR002` (`enterprise.otorentri`, 1 baris): tidak di-dispatch otomatis; usul — input ulang lewat form Ubah Karyawan baru, lalu operator DB menandai baris legacy selesai.
- Data uji E2E di dev (karyawan `E2E…`).

---

## 10. Keputusan & Koordinasi Gelombang 4 (disetujui user 2026-12-06)

- **Grup 6 (`007`)**: O1/O5 = K5, O2 = K7, O3/O4 = K8, O8 perbaikan `WHERE` year-rollover + `scope_branch`; **O6** import Excel format single-employee legacy + `preview_token`; **O7** nominal lembur/makan malam dipisah dari metrik jam; **O9** `QAC` tetap view `hr.report.attendance-recap`; **O10** aktivasi cuti `ON CONFLICT DO NOTHING`.
- **Grup 7 (`008`)**: K1 = K6 (tunda Kesehatan/Reimburse), K2 = K4 (otorisasi `hr_payroll_param` & `hr_salary_slip`, approver SPVGA via `hr.approval.payroll_param` / `hr.approval.salary_slip`), K3 = K5, K4 tanpa GL (temuan §3.1), K5 AST whitelist (tanpa `eval`), K6 = K9 (`INNER JOIN`, orphan read-only).
- **Grup 8 (`009`)**: **O1** penilai = atasan langsung/berjenjang atau HR Admin, tolak self-appraisal; O2 = K5 (persetujuan karyawan 1× final); **O3** upload `.doc/.docx/.xls/.xlsx/.pdf` + template `.xlsx` (`safe_cell()`); O4 = K8 (volume `isf-zakat-hr-files`, subfolder); O5 = K9 cleanup orphan; O6 = K10; O7 = K5; **O8** `last_salary` disembunyikan dari Target/PA.
- **Eksekusi**: 3 worktree paralel. Pembagian anti-bentrok: `sort_order` G6 **1121–1139**, G7 **1141–1159** (+ `hr.approval.salary_slip` 512), G8 **1161–1179**; migrasi `personalia/` G6 **005**, G7 **006**, G8 **007**; file HR di volume `/data/hr-files` subfolder per modul (`attendance/`, `performance/`).

---

## 11. Fase B Gelombang 4 — Grup 6 Kehadiran & Cuti, Grup 7 Penggajian, Grup 8 Kinerja

**Status:** **MERGED KE `dev` & AKTIF DI DEV** (belum di-push; produksi belum di-apply).

### Commit
- Merge `b4d5ecb` (Grup 6, `feat/hr-attendance-leave`), `6c53801` (Grup 7, `feat/hr-payroll` — dikerjakan lewat 4 sub-worktree db/api/bff/ui, kontrak `docs/todos/2026-12-06-008-hr-payroll-reimbursement/contract.md`), `17aa47f` (Grup 8, `feat/hr-performance`). Konflik hanya di file append (`main.py` ×3, `hr/{menu,routes}.ts`, `menu-keys.ts`) — diselesaikan gabungan.
- `46d4ae4` fix N1 (upload Target/PPK/legal PA diteruskan BFF sebagai **PUT**; sebelumnya POST → 405, tak tertangkap karena tes memock proxy). `1845081` fix N4 (satu kunci advisory `attendanceid` untuk attendance & leave; basis kunci ID Grup 8 → `8_008_000`). `ff40a41` ekspektasi E2E diselaraskan dengan perilaku live.

### Verifikasi
- **Security review gabungan (`nuwis-security-reviewer`, `de0d41d..HEAD`)**: **0 HIGH, 0 MEDIUM** (Grup 7 juga direview terpisah oleh sub-agennya: PASS). Catatan: **N1** & **N4** diperbaiki (di atas); **N2** slot `*_legal` Target/PPK dapat ditimpa pemilik/atasan (seed menyebut disengaja — perlu konfirmasi bisnis); **N3** `.doc/.xls` OLE2 hanya dicek magic bytes (hardening opsional, preseden Job Desk); **N5** zip-bomb via header = hard exclusion DoS.
- **api-python 1651 passed / 16 skipped**, **report-api 278 passed**, **bff-api 1266 passed** (+77 error lingkungan `socket.gaierror`, sama dengan baseline), `vue-tsc` 0.
- **Apply dev** (`ON_ERROR_STOP`): `mziss_laz_dev` ← `personalia/005`, `dwh/v_hr_attendance_recap`, `personalia/006`, `dwh/v_hr_payroll_recap`, `seed-entity-config-hr-payroll`, `personalia/007` (backup `zz_bak_20261206_{performanceitem,performanceworkunitparameter,targetachievement}` lalu hapus 238 + 384 orphan + 3 duplikat), `dwh/v_hr_performance_appraisal`; `isf_auth_zakat_dev` ← `seed-menu-hr-{attendance-leave,payroll,performance}` (24 menu). Unique index `uq_attendance_employee_date`, `uq_salaryhistory_submission_id`, `uq_performanceappraisal_employee_year` terbentuk. 4 container di-restart (healthy).
- **E2E live**: `e2e-hr-attendance-leave.sh` PASS 51 (read-only) / 52 (`E2E_MUTATE=1`), SKIP 3; `e2e-hr-payroll.sh` PASS 66, SKIP 1; `e2e-hr-performance.sh` PASS 30, SKIP 6; upload sukses N1 diverifikasi manual (PUT `target_legal` → 200). Regresi E2E lama: `hr-org-master`, `hr-ga-authorization`, `ga-external-relations`, `hr-employee-career` PASS; `ga-atk-inventory` & `ga-fixed-asset` gagal karena **state hari yang sama** (opname bertanggal hari ini dari run sebelumnya → `OPNAME_LOCKED`; submission depresiasi #37 masih PENDING → hold guard 409) — bukan regresi (kode `generalaffair` tidak berubah di Gelombang 4).
- SKIP tersisa = belum ada user dev `STAFF`/`MGR` yang ter-map `personalia.logincorporate` (uji ESS/own-only), dan prasyarat data opsional (`WORK_UNIT_ID`, `TARGET_EMP_ID`, `APPR_EMP_ID`, `SELF_EMP_ID`).

### Terbuka
- **Keputusan bisnis (diputuskan user 2026-12-06, sudah diterapkan & aktif di dev)**: (a) `ADMIN` mendapat izin menu Grup 6 sama dengan `ADM` (`seed-menu-hr-attendance-leave.sql`, 24 baris); (b) slot `*_legal` Target/Pencapaian/PPK **hanya HR** (tier `full`) — api-python `require_legal_writer` → 403 sebelum menyentuh DB/disk, UI menyembunyikan slot legal di modal unggah untuk non-HR (menutup N2); (c) HR/ADM tanpa `edit` `hr.performance.appraisal-reviews` — **K5 dikonfirmasi**.
- **Gap fungsional**: tab PA/PPK/Target di Detail Karyawan (Grup 5) belum dibuat; `ENTITY_APPROVER_MENU` FE belum memuat `hr_employee`; `application_date` cuti dari klien belum divalidasi terhadap tanggal server; index `personalia.attendance(attendancedate)` disarankan untuk rekap tanpa filter cabang; Kesehatan/Reimburse ditunda (K1 = K6).
- **Produksi**: `personalia/005` hanya NOTICE (tanpa unique index) bila ada duplikat absensi → cek duplikat dulu; `personalia/007` menghapus orphan/duplikat (dengan backup) → inspeksi ulang jumlah baris di `mziss_laz` sebelum apply; endpoint rekap gaji bergantung pada seed menu (jangan beri `hr.report.payroll-recap` ke `STAFF`).
- **Data uji di dev**: slip & skema `E2E` tahun berjalan + 1 (terkunci), absensi manual `E2E uji`, file `target_legal` + `target_date` baris target lama `23021975/2013` tertimpa uji upload, tabel `zz_bak_20261206_*`. Skrip E2E ATK & aset tidak idempoten di hari yang sama.
