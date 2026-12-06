# MIGRATION ANALYSIS — Grup 9: Otorisasi HR/GA, Fondasi Domain `hr` & Role Parity

**Modul Legacy:** `docs/legacy-apps/personalia/` + `docs/legacy-apps/enterprise/` (monitoringAdministration & api/otorisasi)  
**Portal:** `zakat` (`mziss_laz`, `isf_auth_zakat`)  
**Domain Target:** `hr` (baru) & `generalaffair` (GA), terintegrasi ke `finance/monitoring/authorization` (`otorisasi`)  
**Tanggal:** 2026-12-06  
**Mode:** Fase A — DOCS ONLY (tidak ada perubahan kode aplikasi, file legacy, atau DB)

---

## 1. Mekanisme Otorisasi Legacy `personalia`

### 1.1 Entry Menu di `personalia.mnu` & `personalia.py`

| Menu Legacy (`menus/personalia.mnu`) | Handler (`menus/personalia.py`) | `AllowedGroups` | Form Target (`enterprise`) |
|---|---|---|---|
| `Otorisasi Data › List Data Belum Otorisasi` | `mnuBelumOtorisasiClick` | `GA;ADM` | `enterprise://monitoringAdministration/fListBelumOtorisasi` (`initParameters("core", "HR")`) |
| `Otorisasi Data › Otorisasi Data` | `mnuOtorisasiClick` | `SPVGA;SPVADM` | `enterprise://monitoringAdministration/fListOtorisasi` (`initParameters("core", "HR")`) |
| `Auditrail › Histori Otorisasi Data` | `HistoriOtorisasiClick` | `ADM;SPVGA` | `enterprise://monitoringAdministration/fListOtorisasiHistori` (`initParameters("core", "HR")`) |

**Cara kerja runtime legacy (`enterprise/scripts/api/otorisasi.py`, `fListOtorisasi_data.py`, `fOtorisasi_data.py`):**
1. Dialog pembuat (`_data.py:save()`) memanggil `otorisasi.prepareParameterOtorisasi(params)`, mengisi metadata `recOtor` (`kode_entri = 'HR001'..'HR011'`, `tipe_target = 0`, `id_peran = 'SPVGA'`, `nama_tabel`, `tipe_key`, `key_string`), lalu memanggil `app.rexecscript("enterprise", "api/otorisasi.storeDataPacket", ph)`.
2. `storeDataPacket` memvalidasi `enterprise.otorparameter` (`subsystem_code = 'HR'`), mengecek duplikat pending via `CheckExistList`, dan menyimpan XML/serialized packet ke `enterprise.otorentri` (`OtorEntri`).
3. Approver membuka `fListOtorisasi` (filter `a.subsystem_code = 'HR'`, `e.id_peran = lp.id_peran`, `lp.id_user = InitUser`, `e.kode_cabang = kode_cabang`).
4. Saat `fOtorisasi.bAuthorizeOnClick` / `bRejectOnClick` ditekan → `fOtorisasi_data.py:processData()` memanggil `oOtorisasi.Authorize()` atau `oOtorisasi.Reject()`, yang memanggil `method_id_save` (`authorize`) atau `method_id_reject` (`reject`) pada dialog `remote_form_id`.

---

## 2. Inventaris Lengkap Entitas `personalia` (Otorisasi Terpusat vs Approval Khusus vs CRUD Langsung)

### 2.1 Entitas yang Memakai Otorisasi Terpusat (`core/HR` — `HR001`..`HR011`)

Seluruh 11 entri di `enterprise.otorparameter` (`subsystem_code = 'HR'`) ditemukan dan ditelusuri di `docs/legacy-apps/personalia/`:

| Kode | Nama Entri (`enterprise.otorparameter`) | Dialog & Method | Tabel Target | `id_peran` Target | Status Runtime Legacy & DB Dev (`mziss_laz_dev`) |
|---|---|---|---|---|---|
| `HR001` | Tambah Data Karyawan | `dialogs/karyawan/fAddPersonalEmployee_data.py` (`save`/`authorize`) | `individu`, `employee`, `careerhistory`, `rankhistory`, `family`, `trainingseminar`, `workexperience`, `organizationexperience`, `formaleducation`, `nonformaleducation` | `SPVGA` | **AKTIF** (`otorentrihistori`: `T=10`, `F=1`) |
| `HR002` | Ubah Data Karyawan | `dialogs/karyawan/fEditPersonalEmlpoyee_data.py` (`save`/`authorize`) | `individu`, `employee`, sub-tabel profil (`family`, `formaleducation`, `nonformaleducation`, `trainingseminar`, `workexperience`, `organizationexperience`) | `SPVGA` | **AKTIF** (`otorentri`: **1 pending** `id=1576620`; `otorentrihistori`: `T=3`) |
| `HR003` | Tambah Data Alat Tulis Kantor | `dialogs/parameter/fInventory_data.py` (`save`) | `inventory`, `inventorystock` (`invtype='N'`) | `SPVGA` | **DEAD CODE** — `fInventory_intr.py:60` memanggil `CallServerMethod("simpan", ph)` langsung (melewati `save()`). `otorentri`/`histori`: 0 baris |
| `HR004` | Ubah Data Alat Tulis Kantor | `dialogs/parameter/fInventory_data.py` (`save`) | `inventory` (`invtype='N'`) | `SPVGA` | **DEAD CODE** — bypass sama seperti `HR003` (0 baris riwayat) |
| `HR005` | Tambah Item Parameter Group | `dialogs/karyawan/fAddSalaryItemParameterGroup_data.py` | `salaryitemparametergroup` | `SPVGA` | Terdaftar (0 baris di `otorentri`/`histori` dev) |
| `HR006` | Ubah Item Parameter Group | `dialogs/karyawan/fEditSalaryItemParameterGroup_data.py` | `salaryitemparametergroup` | `SPVGA` | Terdaftar (0 baris di `otorentri`/`histori` dev) |
| `HR007` | Hapus Item Parameter Group *(label DB typo: "Ubah...")* | `dialogs/karyawan/fDeleteSalaryItemParameterGroup_data.py` | `salaryitemparametergroup` | `SPVGA` | Terdaftar; cek anak `salaryitemparameter` sebelum masuk `storeDataPacket` (0 baris dev) |
| `HR008` | Tambah Item Parameter Penggajian | `dialogs/karyawan/fAddSalaryItemParameter_data.py` | `salaryitemparameter` | `SPVGA` | Terdaftar (0 baris dev) |
| `HR009` | Ubah Item Parameter Penggajian | `dialogs/karyawan/fEditSalaryItemParameter_data.py` | `salaryitemparameter` | `SPVGA` | Terdaftar (0 baris dev) |
| `HR010` | Hapus Item Parameter Penggajian | `dialogs/karyawan/fDeleteSalaryItemParameter_data.py` | `salaryitemparameter` | `SPVGA` | Terdaftar (0 baris dev). Catatan: Aktif/Nonaktif di `fPeragaanItemParameter_data.py` langsung tanpa otorisasi |
| `HR011` | Tambah Rencana Penggajian | `dialogs/karyawan/fAddSalaryScheme_data.py` | `salaryscheme`, `salaryitemscheme` | `SPVGA` | Terdaftar (0 baris dev). **Inkonsistensi legacy:** `fEditSalaryScheme_data.py` (`Simpan`) serta `hapus`/`Aktif`/`NonAktif` di `fPeragaanSalaryScheme_data.py` menulis **langsung** tanpa otorisasi |

### 2.2 Approval / Mekanisme Khusus di Luar `enterprise.otorentri`

| Modul | Mekanisme Legacy | Dialog & File Sumber | Tabel & Status | Role Legacy (`AllowedGroups`) | Cakupan Grup |
|---|---|---|---|---|---|
| **Cuti Kerja (`offwork`)** | Workflow 2 tahap custom: Pengajuan (`B`/`B`) → Tinjauan (`ApplicationStatus='S'`, hard-delete jika ditolak `'T'`) → Aktivasi (`OffWorkStatus='A'`, potong `offworkplafond`, auto-insert `attendance`) | `fOffWorkNew_data.py`, `QryUnApprovedOffWork` + `fViewOffWork_data.py`, `QryApprovedOffWork` + `fAktifOffWork_data.py` | `offwork`, `offworkregular`, `offworkmaternity`, `offworkpermit`, `offworkplafond`, `attendance` | Pengajuan: `ADM;GA;SPVGA;MGR;GM;DIR;STAFF`; Review & Aktivasi: `ADM;GA;SPVGA` | Grup 6 (`2026-12-06-007`) — tetap workflow khusus HR, bukan `otorisasi` |
| **Penilaian Kinerja (PA)** | Persetujuan/tanggapan karyawan atas PA yang diinput penilai (`EmployeeOpinion`, `OpinionAnnotation`), bukan maker-checker admin; plus upload file legal PDF (`FileLegalPA`) | `fPerformanceAppraisalNew_data.py`, `fPerformanceAppraisalApproval_data.py`, `fPerformanceAppraisalApproval2_data.py`, `fUploadFilePA_data.py` | `performanceappraisal`, `performanceitem`, `employee.performanceappraisalid` | Input PA: `ADM;GA;SPVGA;MGR;GM;DIR`; Tinjauan & Upload Legal PA: `ADM;GA;SPVGA;MGR;GM;DIR;STAFF` | Grup 8 (akan datang) |
| **Reimburse Kesehatan** | Flag approval internal `IsAuthorized = 'F' → 'T'` + update `healthplafond` (`Realization`, `FinalBalance`) atau delete jika ditolak | `fAddHealthReimburse_data.py`, `fOtorReimburse_data.py`, `fEditHealthReimburse_data.py`, `fPeragaanReimburse_data.py`, `fPeragaanReimburse2_data.py` | `reimbursementrealization` (1 baris dev), `healthplafond` (3 baris dev) | Hanya ada di `menus/Backup/personalia.mnu` (`ADM;GA;SPVGA;KEU`) & popup `MnuOtorReimburse.mnu` (`ADM;ADMPER;HRD` — usang); **tidak ada di `personalia.mnu` aktif** | Di luar menu aktif; bila dimigrasi di Grup 8+, kandidat kuat `otorisasi` atau workflow HR |
| **Depresiasi Aset Tetap** | Posting lintas aplikasi ke `docs/legacy-apps/core/` (`ExternalTransaction.CreateTransaction` + `AutoApproval` via `oTran.AuthUser = SecurityContext.UserId`, self-approved) | `dialogs/Asset/fDepreciation_data.py`, `script_modules/InventoryScp.py:SendTransaction` | `depreciableasset`, `depreciationprocesslog`, `assettransaction*`, `transaction.*` | `ADM;GA;SPVGA` | Grup 1 (`2026-12-06-002`) — kandidat `otorisasi` (O1/O2 di Grup 1) |

### 2.3 Fitur `personalia` dengan CRUD Langsung (Tanpa Otorisasi)

| Kelompok | Fitur / Dialog Legacy | Tabel Target | Domain ISF-App | Catatan |
|---|---|---|---|---|
| **GA — Aset Tetap** (Grup 1) | `fFixedAssetType`, `fFixedAsset`, `fEditFixedAsset` (termasuk penghapusan) | `fixedassettype`, `glinterfacecontainer/member`, `fixedasset`, `depreciableasset`, `assettransaction*` | `generalaffair` | Di Grup 1 (O2) direkomendasikan hybrid: hapus/ubah nilai via `otorisasi` |
| **GA — Hubungan Eksternal** (Grup 2) | `fRegionArea`, `fRegionRepresentation`, `fAddOrgExt`, `fEditAnggotaIslam`, `fAddWartawan`, `fJournalist` | `regionarea`, `regionrepresentation`, `externalorganization`, `externalcontact`, `individu` | `generalaffair` | CRUD langsung + guard relasi `individu` |
| **GA — ATK** (Grup 3) | `fInventoryUnit`, `fInventory` (runtime langsung walau ada dead `HR003`/`HR004`), `fReceivedATK`, `fReturATK`, `fUsageATK`, `fDisposeATK`, `fStockOpname` | `inventoryunit`, `inventory`, `inventorystock`, `transaction`, `inventorytransaction*` | `generalaffair` | Di Grup 3 (O2) direkomendasikan direct write + `FOR UPDATE` (opsi B: opname via `otorisasi`) |
| **HR — Org & Parameter** (Grup 4) | `fUnitKerja*`, `fPosition*`, `fPosUnitKerja*`, `fWaktuKehadiran2`, `fKodeAbsensi`, `fLoginCorpAssign` | `workunit`, `position`, `workunitposition`, `parameterglobal`, `attendancesymbols`, `logincorporate` | `hr` | CRUD langsung + upload Job Desk |
| **HR — Karier/Status/Training** (Grup 5) | `fActiveEmployee`, `fNonActiveEmployee`, `fAssignKruUnitKerja`, `fGradeChanges`, `fAddKontrak`, `fAddPelatihan`, `fAddPrestasi` | `employee`, `employeeactivehistory`, `careerhistory`, `rankhistory`, `contracthistory`, `training`, `employeetraining`, `achievement` | `hr` | Aktif/nonaktif langsung; tambah/ubah profil utama lewat `HR001`/`HR002` |
| **HR — Absensi & Plafond** (Grup 6) | `fAddAttendance`, `fEditAttendance`, `fImportAttendance`, `fAddPlafondCuti`, `fEditPlafondCuti`, `fGantiTahunCuti` | `attendance`, `offworkplafond` | `hr` | CRUD langsung |
| **HR — Target, PPK, Gaji** (Grup 8+) | `fTargetAchivment`, `fWorkAchievemen2`, `fPPK`, `fAddSalaryHistory`, `fEditSalaryHistory2`, `fRekapGajiNew`, `fAddParamGajiPokok`, `fPeragaanBaseSalary` | `targetachievement`, `employeedevelopmentprogram`, `salaryhistory`, `salaryitemhistory`, `parameterglobal` | `hr` | Slip gaji & rekap di legacy langsung tanpa otorisasi (`ADM;SPVKEU;SPVGA`) |

---

## 3. Mapping Role Legacy (`personalia.mnu`) vs DB Aktual (`mziss_laz_dev` & `isf_auth_zakat_dev`)

### 3.1 Audit DB Aktual (Read-Only, 2026-12-06)

- **`mziss_laz_dev` (`otorisasi.entity_config`)**: 23 entitas aktif (`keuangan`: 18, `penghimpunan`: 5). **Belum ada entitas `hr` maupun `generalaffair`**.
- **`mziss_laz_dev` (`otorisasi.submission`)**: 10 baris seluruhnya `module = 'penghimpunan'` (`collection_target` 2 `AUTHORIZED`, `donor_corporate` 1 `PENDING`, `donor_individual` 1 `AUTHORIZED` + 1 `REJECTED`, `zisam_external` 4 `AUTHORIZED`, `zisam_internal` 1 `AUTHORIZED`).
- **`mziss_laz_dev` (`enterprise.peran`)**: 15 peran (`ACC`, `ADM`, `DIST`, `GA`, `IMZ`, `KEU`, `MIGRASI`, `PHP`, `QAC`, `SPVACC`, `SPVADM`, `SPVDIST`, `SPVGA`, `SPVKEU`, `SPVPHP`). Di `enterprise.listperanuser` ada 16 `id_peran` (termasuk `SPVDM` 1 user yang tidak ada di `enterprise.peran`).
- **`isf_auth_zakat_dev` (`isf_auth.role_menu_permission`)**: 15 `role_id` (`ACC`, `ADM`, `ADMIN`, `DIST`, `GA`, `KEU`, `MIGRASI`, `PHP`, `QAC`, `SPVACC`, `SPVADM`, `SPVDIST`, `SPVGA`, `SPVKEU`, `SPVPHP`).
- **Temuan Kritis Hak `SPVGA` di `isf_auth_zakat_dev`**:
  - `SPVGA` saat ini memiliki `finance.monitoring.authorization` dengan aksi **penuh** `{detail, edit, hapus, tambah, view}`, sehingga secara teknis bisa menyetujui/menolak seluruh entitas keuangan (`penghimpunan`, `penyaluran`, `bank`, `budget`, dll.) — melanggar prinsip least privilege (sama seperti temuan `SPVPHP` pada Grup 011).
  - `SPVGA` **belum** memiliki `finance.monitoring.history` (padahal di legacy `AllowedGroups='ADM;SPVGA'`).
  - `GA` memiliki 30 izin (`dashboard.overview` + 5 menu `generalaffair.*`), **belum** memiliki akses melihat status pengajuan (`List Data Belum Otorisasi`).

### 3.2 Tabel Role Parity Legacy → ISF-App

| Role Legacy (`personalia.mnu`) | Ada di `enterprise.peran`? | Ada di `isf_auth_zakat_dev`? | User di `listperanuser` | Hak Menu di `personalia.mnu` | Gap & Tindakan di ISF-App |
|---|---|---|---|---|---|
| `ADM` | ✅ | ✅ (386 perms) | 23 | Semua parameter, karyawan, GA, dokumen, `List Data Belum Otorisasi`, `Histori Otorisasi`, Tools | Sudah ada. Tambahkan izin menu `hr.*` sesuai peran |
| `GA` | ✅ | ✅ (30 perms) | 14 | GA (aset, ATK, hub. eksternal, dokumen), karyawan operasional, `List Data Belum Otorisasi`, laporan | Sudah ada. Tambahkan izin `hr.*` operasional & GA (aset/ATK/hub. eksternal) + pantau pengajuan sendiri (`my-submissions`) |
| `SPVGA` | ✅ | ✅ (35 perms) | 9 | Supervisor GA/HR, `Otorisasi Data` (`HR001`–`HR011`), `Histori Otorisasi`, laporan | **WAJIB CABUT** `edit/tambah/hapus/detail` pada `finance.monitoring.authorization` (sisakan `view`); beri `hr.approval.*` + `finance.monitoring.history` (`view, detail`) |
| `SPVADM` | ✅ | ✅ (102 perms) | 7 | Parameter master, `Otorisasi Data` (di `.mnu`) | Sudah ada; **keputusan terbuka** apakah `SPVADM` juga diberi `hr.approval.*` atau hanya `SPVGA` (karena seluruh `HR001`–`HR011` hardcode `id_peran='SPVGA'`) |
| `SPVKEU` | ✅ | ✅ (246 perms) | 12 | `Karyawan › Penggajian` (`fAddSalaryHistory`, `fRekapGajiNew`, `fPeragaanSalaryHistory`) | Sudah ada; tetap **ditolak** dari `hr.approval.*` (kecuali kelak penggajian) |
| `SPVACC` | ✅ | ✅ (181 perms) | 11 | Tidak ada di `personalia.mnu` (role finance) | **WAJIB DIBLOKIR** dari approve/view submission HR/GA yang memuat PII lewat `_ENTITY_APPROVER_MENU` |
| `QAC` | ✅ | ✅ (135 perms) | 9 | Laporan (ATK, Dokumen Masuk/Keluar, Rekap Absensi) | Sudah ada; beri akses `view` laporan GA/HR terkait |
| `MGR` | ❌ | ❌ | 0 | `Karyawan` (view karyawan, PA, target/PPK, absensi manual, pengajuan cuti) | **BARU (WAJIB SEED)** di `enterprise.peran` + `isf_auth.role_menu_permission` |
| `GM` | ❌ | ❌ | 0 | `Karyawan` (view karyawan, PA, target/PPK, pengajuan cuti) | **BARU (WAJIB SEED)** di `enterprise.peran` + `isf_auth.role_menu_permission` |
| `DIR` | ❌ | ❌ | 0 | `Karyawan` (view karyawan, PA, target/PPK, pengajuan cuti) | **BARU (WAJIB SEED)** di `enterprise.peran` + `isf_auth.role_menu_permission` |
| `STAFF` | ❌ | ❌ | 0 | Self-service (`Peragaan Karyawan` terbatas, PA approval/upload, Target/PPK, `Pengajuan/History Cuti`) | **BARU (WAJIB SEED)** di `enterprise.peran` + `isf_auth.role_menu_permission` (dengan isolasi self-service + masking PII) |
| `ADMPER`, `HRD`, `SVPGA` | ❌ | ❌ | 0 | Hanya muncul di popup/backup lama (`MnuOtorReimburse.mnu`, `fPeragaanReimburse2_data.py`, typo `fTargetAchivment_data.py:38`) | **Usang / Typo** — jangan dibuat role baru; map ke `ADM`/`SPVGA` |

> **Temuan Teknis Penting (`appadmin/service.py:178-179`):** `list_role_menu_permission` hanya menampilkan role dari `enterprise.peran` yang memiliki minimal 1 baris di `enterprise.listperanuser` (`AND EXISTS (SELECT 1 FROM enterprise.listperanuser WHERE id_peran = p.id_peran)`). Role baru (`MGR`, `GM`, `DIR`, `STAFF`) baru muncul di UI *Mapping Role-Menu* setelah ada user yang di-assign ke role tersebut (atau di-seed bersama dev user / perbaikan query UI).

---

## 4. Celah Keamanan Legacy

1. **Privilege Escalation `SPVGA` di `isf_auth_zakat_dev` (HIGH):** `SPVGA` memegang `finance.monitoring.authorization:edit` penuh sehingga dapat mengotorisasi transaksi keuangan (`penghimpunan`, `penyaluran`, `bank`, `budget`) tanpa wewenang.
2. **Tidak Ada Gate Approver Per-Entity di Core Legacy & Potensi Kebocoran PII (HIGH):** `enterprise.otorentri` memakai `id_peran = 'SPVGA'`, namun di `isf-app` saat ini `_ENTITY_APPROVER_MENU` baru mencakup entity `fundraising`. Tanpa gate per-entity untuk HR/GA, `SPVACC`/`SPVKEU` dapat menyetujui dan membaca payload karyawan (KTP, rekening, gaji pokok, keluarga).
3. **Bypass Otorisasi & Inkonsistensi Legacy (HIGH):**
   - `HR003`/`HR004` (`fInventory_data.py`) adalah dead code; `fInventory_intr.py:60` memanggil `simpan` langsung.
   - `SalaryScheme`: create lewat `HR011`, tetapi edit (`fEditSalaryScheme_data.py`), hapus, aktif/nonaktif langsung tanpa otorisasi.
   - `fAuthorize` (`fOtorisasi.py` / `Otorisasi`) tidak melarang `user_input == user_otorisasi` (self-approve) jika user memiliki dua peran (`ADM` + `SPVGA`).
4. **Transaction & Atomicity Bug di Legacy `authorize()` (HIGH):** `fAddPersonalEmployee_data.py:22`, `fAddSalaryItemParameterGroup_data.py:21`, `fAddSalaryItemParameter_data.py:21`, `fAddSalaryScheme_data.py:39` memanggil `config.BeginTransaction()` di dalam `authorize()` tanpa `Commit()`/`Rollback()`, serta tidak mengunci baris target (`FOR UPDATE`).
5. **SQL Injection & Filter Cabang Lemah (HIGH):**
   - `enterprise/scripts/api/otorisasi.py:156-164` (`CheckExistList`), `fListOtorisasi_data.py:65-75`, `fListBelumOtorisasi_data.py:62-72`, `fListOtorisasiHistori_data.py:87-99` memakai interpolasi string SQL (`kode_cabang`, `nama_tabel`, `key_string`) dan tidak membatasi user single-branch dengan ketat.
   - `fEditPersonalEmlpoyee_data.py` & semua dialog HR/gaji/reimburse tidak mengecek `branchcode` dari session.
6. **Menu Tanpa `AllowedGroups` di `personalia.mnu` & Popup (HIGH):**
   - `Pengelolaan Pemetaan Login Karyawan` (`fPeragaanLogin`, `fLoginCorpAssign`), `Kehadiran › Absensi Karyawan` (`fAddAttendance`), serta `pMnuGrupParameter.mnu`, `pMnuItemParameter.mnu`, `pMnuRencanaGaji.mnu` tidak memiliki `AllowedGroups` — bergantung semata pada menu induk atau terbuka penuh.
7. **Kebocoran PII di `fQueryPersonalEmployee_intr.py` (HIGH):** Filter pembatasan role `STAFF` dan `MGR/GM/DIR` di-comment-out sehingga seluruh `STAFF` dapat melihat data KTP, rekening, gaji, dan keluarga seluruh karyawan (dilaporkan juga di Grup 5).
8. **Payload Packet Replay / Tanpa Validasi Ulang Server (MEDIUM):** `storeDataPacket` menyimpan serialized packet mentah dari client lalu `authorize()` langsung mem-persist nilai packet tanpa validasi ulang di server dan tanpa snapshot pembanding dari DB aktual.
9. **Pending Legacy `HR002` di `mziss_laz_dev`:** Terdapat 1 entri `HR002` di `enterprise.otorentri` (`id_otorisasi=1576620`, `user_input='NIFAH'`, `kode_cabang='001'`, `2024-12-16`) dengan payload biner legacy DAF yang tidak kompatibel dengan JSONB `otorisasi.submission` — harus diselesaikan/ditolak di legacy sebelum cut-over (sama seperti keputusan D6 ADR-0002).
