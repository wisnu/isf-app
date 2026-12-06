# MIGRATION_ANALYSIS — Grup 5: Data Karyawan, Karier, Pelatihan & Prestasi (`hr`)

```text
==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/personalia/
PORTAL:  zakat (mziss_laz_dev / mziss_laz — JANGAN sentuh portal wakaf)
SCOPE:   Data Karyawan, Penempatan/Karier, Grade, Kontrak, Aktivasi, Pelatihan, Prestasi & Laporan Daftar Karyawan
TANGGAL: 2026-12-06
```

---

## ── FITUR LIST ──────────────────────────────────────────────────

Sumber menu utama: `docs/legacy-apps/personalia/menus/personalia.mnu`
Sumber context menu: `docs/legacy-apps/personalia/menus/popupmenus/karyawan/`

1. **Peragaan Karyawan (Daftar & Pusat Aksi Karyawan)**
   - **Legacy Menu**: `Karyawan › Karyawan › Peragaan Karyawan` (`ShowQueryClick2`)
   - **ROLES (Legacy `AllowedGroups`)**: `ADM`, `GA`, `SPVGA`, `MGR`, `GM`, `DIR`, `STAFF`
     - *Catatan Mapping Role*: `ADM`→`ADM`/`ADMIN`, `GA`→`GA`, `SPVGA`→`SPVGA`. Sedangkan **`MGR`, `GM`, `DIR`, `STAFF` BELUM ADA di `enterprise.peran` maupun `isf_auth.role_menu_permission`** → tandai **AMBIGU / butuh keputusan D2**.
   - **DIALOG**: `dialogs/karyawan/fQueryPersonalEmployee.*` + context menu `MnuPersonalEmployee.mnu/.py`
   - **MENU_KEY_KANDIDAT**: `hr.employees` (aksi: `view`, `tambah`, `edit`, `hapus`)

2. **Tambah Karyawan (Otorisasi `HR001`)**
   - **Legacy Menu**: `Karyawan › Karyawan › Tambah Karyawan` & `MnuPersonalEmployee › Tambah Karyawan Baru...`
   - **ROLES (Legacy)**: Menu utama `ADM`; Popup menu `ADM;GA;SPVGA` (inkonsisten!); Approver otorisasi di `_data.py`: `SPVGA`
   - **DIALOG**: `dialogs/karyawan/fAddPersonalEmployee.*`
   - **MENU_KEY_KANDIDAT**: `hr.employees` (`tambah`) + `hr.approval.employee` (jika memakai otorisasi)

3. **Lihat Detail Data Karyawan & Cetak Kartu Karyawan**
   - **Legacy Menu**: `MnuPersonalEmployee › Lihat data Karyawan...`
   - **ROLES (Legacy)**: `ADM;GA;SPVGA;MGR;GM;DIR;STAFF`
   - **DIALOG**: `dialogs/karyawan/fViewPersonalEmployee2.*` (aktif; `fViewPersonalEmployee.*` adalah versi lama/duplikat tidak terpanggil)
   - **SCRIPT**: `scripts/KartuKaryawan.py → CetakKartu`, `scripts/Pelatihan.py → PelatihanKaryawan`
   - **MENU_KEY_KANDIDAT**: `hr.employees` (`view` / detail)

4. **Ubah Data Karyawan (Otorisasi `HR002`)**
   - **Legacy Menu**: `MnuPersonalEmployee › Ubah Data Karyawan...` (diblokir di client jika `IsActive == 'F'`)
   - **ROLES (Legacy)**: `ADM;GA;SPVGA`; Approver otorisasi di `_data.py`: `SPVGA`
   - **DIALOG**: `dialogs/karyawan/fEditPersonalEmlpoyee.*` (perhatikan typo nama file legacy `Emlpoyee`)
   - **MENU_KEY_KANDIDAT**: `hr.employees` (`edit`) + `hr.approval.employee`

5. **Penempatan & Riwayat Karir Karyawan (Mutasi Unit Kerja / Jabatan)**
   - **Legacy Menu**: `Karyawan › Karyawan › Penempatan Karyawan` & `MnuPersonalEmployee › Penempatan Karyawan`
   - **ROLES (Legacy)**: `ADM;GA;SPVGA`
   - **DIALOG**: `dialogs/karyawan/fAssignKruUnitKerja.*` + popup `MnuAssignKru.mnu/.py` → `fEditAssignKru.*`
   - **MENU_KEY_KANDIDAT**: `hr.placements` (atau sub-fitur pada detail karyawan)

6. **Perubahan Grade Karyawan**
   - **Legacy Menu**: `MnuPersonalEmployee › Perubahan Grade Karyawan`
   - **ROLES (Legacy)**: `ADM;GA;SPVGA`
   - **DIALOG**: `dialogs/karyawan/fGradeChanges.*` + popup `MnuGradeChanges.mnu/.py` → `fEditGradeDate.*`
   - **MENU_KEY_KANDIDAT**: `hr.grades` (atau sub-fitur manajemen karier karyawan)

7. **Kontrak Kerja Karyawan**
   - **Legacy Menu**: `MnuPersonalEmployee › Kontrak Kerja`
   - **ROLES (Legacy)**: `ADM;GA;SPVGA`
   - **DIALOG**: `dialogs/karyawan/fAddKontrak.*`
   - **MENU_KEY_KANDIDAT**: `hr.contracts` (atau sub-fitur manajemen karier karyawan)

8. **Aktivasi & Non-Aktivasi Karyawan**
   - **Legacy Menu**: `MnuPersonalEmployee › Non Aktifkan..` (`ADM;GA;SPVGA`) & `Aktifkan..` (**tanpa `AllowedGroups`!** — bug legacy)
   - **ROLES (Legacy)**: `ADM;GA;SPVGA` (untuk `Aktifkan..` terbuka ke semua grup yang bisa membuka `MnuPersonalEmployee`!)
   - **DIALOG**: `dialogs/karyawan/fNonActiveEmployee.*` & `dialogs/karyawan/fActiveEmployee.*`
   - **MENU_KEY_KANDIDAT**: `hr.employees` (`edit`)

9. **Pelatihan Karyawan & Cetak Kartu Pelatihan**
   - **Legacy Menu**: `Karyawan › Karyawan › Pelatihan Karyawan` & `MnuPersonalEmployee › Pelatihan Karyawan`
   - **ROLES (Legacy)**: `ADM;GA;SPVGA`
   - **DIALOG**: `dialogs/karyawan/fAddPelatihan.*` + popup `MnuPelatihan.mnu/.py` → `fEditPelatihan.*` (+ `MnuCetakPelatihan.mnu/.py` di view detail)
   - **SCRIPT**: `scripts/Pelatihan.py → PelatihanKaryawan`
   - **MENU_KEY_KANDIDAT**: `hr.trainings`

10. **Prestasi Karyawan**
    - **Legacy Menu**: `Karyawan › Karyawan › Prestasi Karyawan` & `MnuPersonalEmployee › Prestasi Karyawan`
    - **ROLES (Legacy)**: `ADM;GA;SPVGA`
    - **DIALOG**: `dialogs/karyawan/fAddPrestasi.*` + popup `MnuPrestasi.mnu/.py` → `fEditPrestasi.*`
    - **MENU_KEY_KANDIDAT**: `hr.achievements`

11. **Laporan Daftar Karyawan**
    - **Legacy Menu**: `Laporan › Laporan Daftar Karyawan`
    - **ROLES (Legacy)**: `ADM;GA;SPVGA`
    - **DIALOG**: `dialogs/Laporan/fDaftarKaryawan.*`
    - **MENU_KEY_KANDIDAT**: `hr.report.employee-list`

> **Batas Cakupan**: `MnuPersonalEmployee` juga memanggil `TargetClick` (`fSasaranPencapaian`) dan mendefinisikan `PerformanceClick` (`fPerformanceAppraisalNew`), sementara `fViewPersonalEmployee2` memuat tab Absensi, Penilaian Kinerja (PA), PPK, Target Pencapaian, Riwayat Gaji, dan Riwayat Cuti. Pengelolaan transaksi modul-modul tersebut (PA/PPK/Target/Absensi/Cuti/Penggajian) **di luar Grup 5**; di Grup 5 hanya dicatat batas integrasinya.

---

## ── FORM FIELDS (per dialog) ────────────────────────────────────

### 1. `dialogs/karyawan/fQueryPersonalEmployee.*`
- **Filter UI**:
  - `Field` : String [Optional] — Pencarian Berdasarkan (`EmployeeId`, `LIndividu.IndividuName`, `LIndividu.Gender`, `LIndividu.PhoneNumber`, `LIndividu.AddressStreet`, `WorkUnitId`, `PositionId`, `EmployeeStatus`)
  - `isian` : String [Optional] — Kata kunci (ecUpperCase)
- **Kolom Grid `qEmp`**:
  - `Employee.EmployeeId` (NIP), `Employee.IndividuName` (Nama), `Employee.Gender`, `Employee.PhoneNumber`, `Employee.AddressStreet`, `Employee.Rank` (Grade), `Employee.WorkUnitId`, `Employee.PositionId`, `Employee.EmployeeStatus`, `Employee.EmployeeEntryDate`, `Employee.IndividuStatus`
- **HIDDEN (Session state)**: `peran`, `empid`, `IsAdmin`

### 2. `dialogs/karyawan/fAddPersonalEmployee.*` & `dialogs/karyawan/fEditPersonalEmlpoyee.*`
- **SECTIONS (Tabs di `.dfr`)**:
  1. **Data Pribadi** (`panel1`, `panel2`, serta `panel3` pada Form Edit)
  2. **Data Keluarga** (`gKeluarga` → `uiFamily`)
  3. **Data Pendidikan** (`gFormalEdu` → `uiFormal`, `gNonformalEdu` → `uiNonformal`)
  4. **Data Riwayat** (`gWork` → `uiWork`, `gOrg` → `uiOrg`)
  5. **Training Dan Seminar** (`gTraining` → `uiTraining`)
  6. **Photo Karyawan** (`gambar` → `uipart1`, `img1`/`Photo1`, `img2`/`Photo2` hidden, `img3`/`Photo3` hidden)
- **FIELDS — Data Karyawan & Pribadi**:
  - `EmpID` / `EmployeeId` : String(20) [Required on Add, ReadOnly on Edit] — No. Karyawan / NIP
  - `IndividuName` : String(50) [Required] — Nama
  - `InitialName` : String(3) [Required] — Inisial Nama
  - `Gender` : String(1) [Optional] — Jenis Kelamin (`L`/`P`)
  - `BirthPlace` : String(50) [Optional] — Tempat Lahir
  - `BirthDate` : Date [Optional] — Tanggal Lahir
  - `IdentityType` : String(1) [Optional] — Tipe Identitas (`K`=KTP, `S`=SIM, `F`=KK, `P`=Passport)
  - `IdentityNumber` : String(30) [Optional] — No Identitas (PII sensitif)
  - `Dependent` : Integer [Optional] — Jumlah Tanggungan
  - `LSupervisior` / `LSupervisor` (`SupervisorId`) : String(20) [Optional] — Atasan Langsung (FK ke `Employee`)
  - `EmpStatus` / `EmployeeStatus` : String(1) [Required] — Status Karyawan (`M`=Magang, `K`=Kontrak, `T`=Tetap, `S`=Staff Ahli)
  - `EmployeeEntryDate` : Date [Required] — Tanggal Mulai Kerja
  - `Rank` : Integer [Optional on Add, ReadOnly on Edit] — Grade
  - `RankEffectiveDate` : Date [Optional, Add only] — Tanggal Efektif Grade
  - `LWorkUnitPosition` (`WorkUnitId`, `PositionId`) : String(50) [Required on Add, ReadOnly on Edit] — Penempatan Awal
  - `TglPenempatan` : Date [Optional, Add only] — Tanggal Penempatan
  - `PhoneNumber` : String(20) [Optional] — No. Telepon
  - `MobileNumberPersonal` : String(40) [Required on Add, Optional on Edit] — No. HP Pribadi
  - `MobileNumberCorporate` : String(40) [Optional] — No. HP Korporat
  - `EmailPersonal` : String(60) [Optional] — Email Pribadi
  - `EmailCorporate` : String(60) [Optional] — Email Korporat (default UI di Add: `'bpzis@bankmandiri.co.id'`)
  - `FormalEducation` : Integer [Optional] — Pendidikan Terakhir (`0`..`8`)
  - `Marital` : String(2) [Optional] — Status Pernikahan (`TK`, `K0`, `KN`)
  - `Religion` : Integer [Optional] — Agama (`1`..`6`)
  - `AddressStreet` : String(200) [Optional] — Alamat
  - `AddressKelurahan` : String(50) [Optional] — Kelurahan
  - `AddressKecamatan` : String(50) [Optional] — Kecamatan
  - `AddressCity` : String(50) [Optional] — Kota
  - `AddressPostalCode` : String(10) [Optional] — Kode Pos
  - `AccountNo` : String(20) [Optional] — No. Rekening (PII finansial)
  - `BasicSalary` : Double [Required on Add, Optional on Edit] — Gaji Pokok (sensitif!)
  - `AttendanceId` : String(20) [Optional, unik bila diisi] — Kode Absensi
  - `Photo1`, `Photo2`, `Photo3` : String(200) [Hidden] — Nama file foto profil, TTD, paraf (`.jpg`)
- **FIELDS — Multi-row Child Grids**:
  - `uiFamily`: `Relationships` (1=Suami/Istri, 2=Anak, 3=Ayah, 4=Ibu, 5=Kakak, 6=Adik), `Gender` (L/P), `FamilyName` (100), `BirthPlace` (60), `BirthDate` (Date), `Education` (0..8), `WorkSector` (100)
  - `uiFormal`: `EduYear` (4), `EducationName` (Integer 0..8; grid caption 0..6), `EduInstitution` (100)
  - `uiNonformal`: `EduYear` (4), `EducationName` (String 100), `EduInstitution` (100)
  - `uiWork`: `WorkYear` (4), `WorkInstitution` (100), `WorkPosition` (100), `WorkJobDesk` (200)
  - `uiOrg`: `OrgYear` (4), `OrgInstitution` (100), `OrgPosition` (100), `OrgJobDesk` (200)
  - `uiTraining` (`TrainingSeminar`): `Year` (4), `Materi` (100), `Institution` (100), `Status` (100)

### 3. `dialogs/karyawan/fViewPersonalEmployee2.*`
- Seluruh field read-only dari `fEditPersonalEmlpoyee.*` + `IsActive`, `NonActiveDate`, `NonActiveDescription` (tampil bila `IsActive == 'F'`).
- **12 Tab Utama (`multipages2`)**: `Profil Karyawan` (berisi 6 sub-tab pribadi/keluarga/pendidikan/riwayat/seminar/foto), `Absensi`, `Riwayat Karir`, `Riwayat Grade`, `Penilaian Karyawan`, `PPK`, `Target Pencapaian`, `Pelatihan Karyawan`, `Riwayat Prestasi`, `Riwayat Kontrak Kerja`, `Riwayat Gaji`, `Riwayat Cuti`.
- Aksi tambahan: `&Cetak Kartu Karyawan`, download file legal PA/PPK/Target/Achieve (`DLFile`), dan context menu `MnuCetakPelatihan`.

### 4. `dialogs/karyawan/fAssignKruUnitKerja.*` & `fEditAssignKru.*`
- `LEmployee` (`EmployeeId`, `IndividuName`, `CareerHistoryId`) : String [Required] — Karyawan aktif (`IsActive='T'`)
- `LWorkUnitPosition` (`WorkUnitId`, `PositionId`) : String [Required] — Jabatan Unit Kerja
- `UnitKerja` : String(100) [ReadOnly/Auto-fill] — Nama Unit Kerja
- `Jabatan` : String(100) [ReadOnly/Auto-fill] — Jabatan
- `tanggal` / `EffectiveDate` : Date [Required] — Tanggal Efektif Penempatan
- `TglSkrg` : Date [Hidden] — Tanggal penempatan terakhir (untuk validasi `tanggal > TglSkrg`)
- `fEditAssignKru`: hanya edit `EffectiveDate` untuk `CareerHistoryId` terpilih.

### 5. `dialogs/karyawan/fGradeChanges.*` & `fEditGradeDate.*`
- `EmployeeId` : String(20) [ReadOnly] — No. Karyawan
- `LIndividu.IndividuName` : String(50) [ReadOnly] — Nama Karyawan
- `Rank` : Integer [Required] — Grade baru
- `tanggal` / `RankEffectiveDate` : Date [Required] — Tanggal Efektif Grade
- `RankHistoryId` : Integer [Hidden] — Penjaga tidak boleh hapus riwayat grade aktif (`HistId == RankHistoryId`)
- `fEditGradeDate`: hanya edit `RankEffectiveDate` untuk `RankHistoryId` terpilih.

### 6. `dialogs/karyawan/fAddKontrak.*`
- `EmployeeId`, `LIndividu.IndividuName`, `EmployeeStatus` [ReadOnly]
- `ContractNo` : String(100) [Required, PK tabel] — Nomor Kontrak
- `InitialContractPeriod` : Date [Optional/Required bisnis] — Awal Kontrak
- `EndContractPeriod` : Date [Optional/Required bisnis] — Akhir Kontrak
- `Description` : String(100) [Optional] — Keterangan

### 7. `dialogs/karyawan/fActiveEmployee.*` & `fNonActiveEmployee.*`
- Header Karyawan [ReadOnly]: `EmployeeId`, `LIndividu`, `LWorkUnitPosition`, `Rank`, `LSupervisor`, `EmployeeStatus`, `EmployeeEntryDate`, `IsActive`
- Input:
  - `NonActiveDate` : Date [Required] — dipakai ganda sebagai Tanggal Non-Aktif (`fNonActiveEmployee`) maupun Tanggal Aktif Kembali (`fActiveEmployee` → `ChangeDate`)
  - `NonActiveDescription` : String(100) [Required di `fNonActiveEmployee`, tidak disimpan di `fActiveEmployee`]

### 8. `dialogs/karyawan/fAddPelatihan.*` & `fEditPelatihan.*`
- `LEmployee` (`EmployeeId`, `IndividuName`) : String [Required] — Karyawan aktif (`IsActive='T'`)
- `TrainingDate` : Date — Tanggal Mulai Pelaksanaan
- `TrainingDateEnd` : Date — Tanggal Akhir (`s.d.`)
- `TrainingLocation` : String(100) — Tempat
- `Materi` : String(100) — Materi
- `TrainingValue` : Double (disimpan ke `varchar(20)` di DB!) — Biaya Training (IDR)
- `Certificate` : String(30) — Sertifikat
- `Institution` : String(100) — Lembaga Penyelenggara
- HIDDEN: `IndividuId`, `namakru`, `InitialName` (`'999'` sentinel untuk mode cetak dari `fAddPelatihan`)
- `fEditPelatihan`: edit semua field pelatihan kecuali karyawan.

### 9. `dialogs/karyawan/fAddPrestasi.*` & `fEditPrestasi.*`
- `LEmployee` (`EmployeeId`, `IndividuName`) : String [Required] — Karyawan aktif (`IsActive='T'`)
- `AchievementName` : String(100) — Nama Penghargaan
- `AchievementDate` : Date — Tanggal Penghargaan
- `Institution` : String(100) — Lembaga
- `fEditPrestasi`: edit `AchievementName`, `AchievementDate`, `Institution`.

### 10. `dialogs/Laporan/fDaftarKaryawan.*`
- `IsAllWorkUnit` : Boolean (`'T'`/`'F'`, default `'F'`) — Seluruh Unit Kerja
- `LWorkUnit` (`WorkUnitId`) : String(50) — Unit Kerja (wajib jika `IsAllWorkUnit='F'`)
- `IsAllPosition`, `LPosition` : Hidden (`IsAllPosition='T'` hardcoded di `Show()`)
- `IsAllEmployeeStatus` : Boolean (`'T'`/`'F'`, default `'F'`) — Seluruh Status Karyawan
- `EmployeeStatus` : String(1) (`K`, `M`, `S`, `T`) — wajib jika `IsAllEmployeeStatus='F'`

---

## ── UI FLOW ─────────────────────────────────────────────────────

- **ON OPEN**:
  - `fQueryPersonalEmployee_data.py:FormSetDataEx`: membaca `SecurityContext.GetUserInfo()[7]` (`peran`) & `InitUser`, query `personalia.logincorporate` untuk `empid`, lalu `fQueryPersonalEmployee_intr.py:ShowFixedAssetData()` memuat OQL `Employee` ke grid `qEmp`.
  - `fAddPersonalEmployee_data.py:FormSetDataEx`: cek `otorisasi.loadDataOtorisasi(...)` bila dibuka dari daftar otorisasi.
  - `fEditPersonalEmlpoyee_data.py:formSetDataEx`: muat `uiEmp`, `uipart` (`Individu`), dan query manual `FormalEducation`, `NonformalEducation`, `TrainingSeminar`; client `LoadImage()` memanggil `GetImg`.
  - `fAssignKruUnitKerja_data.py:formSetDataEx` / `fGradeChanges_data.py:formSetDataEx`: isi karyawan, penempatan/grade terakhir, serta grid riwayat karir/grade.
  - `fDaftarKaryawan_intr.py:Show`: set default `IsAllWorkUnit='F'`, `IsAllEmployeeStatus='F'`, `IsAllPosition='T'`.
- **ON SAVE & ExecuteScript / CallServerMethod**:
  - `fAddPersonalEmployee`: `EmpIDOnExit` → `CallServerMethod("cek")` (cek duplikat `EmployeeId`); `bSimpanClick` → `CekInput()` → attach stream foto → `CallServerMethod("save")` → masuk **otorisasi `HR001`** (`SPVGA`).
  - `fEditPersonalEmlpoyee`: `bSimpanClick` → `CekInput()` → `CallServerMethod("save")` → masuk **otorisasi `HR002`** (`SPVGA`).
  - `fViewPersonalEmployee2`: `bCetakKartu` → `ExecuteScript('KartuKaryawan.CetakKartu', param)`; `CetakClick` (`MnuCetakPelatihan`) → `ExecuteScript('Pelatihan.PelatihanKaryawan', param)`; download legal file → `CallServerMethod('DLFile', param)`.
  - `fAssignKruUnitKerja`: `UnitKerjaAL` → `CallServerMethod("TampilUnitKerja")`; `bSimpanClick` → `CallServerMethod("Simpan")`; `DeleteAssign` → `CallServerMethod("Hapus")`.
  - `fEditAssignKru` / `fEditGradeDate` / `fEditPelatihan` / `fEditPrestasi`: `bProsesClick` → `CallServerMethod("Proses")`.
  - `fGradeChanges` / `fAddPelatihan` / `fAddPrestasi`: `bSimpanClick` → `CallServerMethod("Simpan")`; hapus via `CallServerMethod("Hapus")`.
  - `fAddPelatihan`: `bCetakClick` → `ExecuteScript('Pelatihan.PelatihanKaryawan', param)`.
  - `fAddKontrak` / `fActiveEmployee` / `fNonActiveEmployee`: `bSimpanClick`/`bProsesClick` → `CallServerMethod("Simpan")`.
  - `fDaftarKaryawan`: `bExcelClick` → `FilterValid()` → `CallServerMethod("GenerateFile")` → stream `ListEmployee.xls` dari template `tplReportEmployee`.

---

## ── SAVE LOGIC ──────────────────────────────────────────────────

1. **Tambah Karyawan (`dialogs/karyawan/fAddPersonalEmployee_data.py`)**:
   - `save()`: Membungkus packet data & foto ke `enterprise/api/otorisasi.storeDataPacket` dengan `kode_entri='HR001'`, `id_peran='SPVGA'`, `nama_tabel='Individu'`.
   - `authorize()`: Dalam transaksi, membuat `Individu` (`IndividuStatus='A'`, `OnCreate` set `BranchCode` dari `SecurityContext.GetUserInfo()[4]`), `Employee` (`IsActive='T'`, validasi unik `AttendanceId`), `CareerHistory` awal (set `Employee.CareerHistoryId`), `RankHistory` awal (set `Employee.RankHistoryId`), menyimpan file foto `Photo1..3` ke repository (`{EmpID}_Profil.jpg`, `_TandaTangan.jpg`, `_Paraf.jpg`), serta insert child `Family`, `TrainingSeminar`, `WorkExperience`, `OrganizationExperience`, `FormalEducation`, `NonformalEducation`.
2. **Ubah Karyawan (`dialogs/karyawan/fEditPersonalEmlpoyee_data.py`)**:
   - `save()`: Submit ke otorisasi `kode_entri='HR002'`, `id_peran='SPVGA'`.
   - `authorize()`: Update `Individu` & `Employee` (kecuali `Rank`, `WorkUnitId`, `PositionId` yang read-only), cek unik `AttendanceId` bila berubah, update foto jika path baru lokal, lalu upsert (create jika PK=0, get+update jika PK>0) untuk `Family`, `FormalEducation`, `NonformalEducation`, `TrainingSeminar`, `WorkExperience`, `OrganizationExperience`. *Catatan: tidak ada mekanisme hapus baris child grid di legacy.*
3. **Penempatan Karyawan (`dialogs/karyawan/fAssignKruUnitKerja_data.py` & `fEditAssignKru_data.py`)**:
   - `Simpan()`: Jika `WorkUnitId` atau `PositionId` berubah dari kondisi `Employee` saat ini, create `CareerHistory`, update `Employee.CareerHistoryId`, `WorkUnitId`, `PositionId`. Jika tidak berubah, set `Peringatan='Jabatan Dan Unit Kerja Tidak Berubah !!'`.
   - `Hapus()`: Hapus `CareerHistory` by `HistId` (client melarang hapus jika `HistId == CareerHistoryId` aktif).
   - `fEditAssignKru_data.py:Proses()`: Hanya mengubah `CareerHistory.EffectiveDate`.
4. **Perubahan Grade (`dialogs/karyawan/fGradeChanges_data.py` & `fEditGradeDate_data.py`)**:
   - `Simpan()`: Jika `Rank` berubah, create `RankHistory`, update `Employee.RankHistoryId` dan `Employee.Rank`.
   - `Hapus()`: Hapus `RankHistory` by `HistId` (client melarang hapus `RankHistoryId` aktif).
   - `fEditGradeDate_data.py:Proses()`: Hanya mengubah `RankHistory.RankEffectiveDate`.
5. **Kontrak Kerja (`dialogs/karyawan/fAddKontrak_data.py`)**:
   - `Simpan()`: Create `ContractHistory` langsung (`EmployeeId`, `ContractNo`, `InitialContractPeriod`, `EndContractPeriod`, `Description`). Tidak ada edit/hapus.
6. **Aktivasi & Non-Aktivasi (`dialogs/karyawan/fNonActiveEmployee_data.py` & `fActiveEmployee_data.py`)**:
   - `fNonActiveEmployee_data.py:Simpan()`: Set `Employee.IsActive='F'`, `NonActiveDate`, `NonActiveDescription`; set `Individu.IndividuStatus='N'`; insert `EmployeeActiveHistory(ActiveStatus='F', ChangeDate=rec.NonActiveDate, Description=rec.NonActiveDescription)`.
   - `fActiveEmployee_data.py:Simpan()`: Set `Employee.IsActive='T'`, `NonActiveDate=None`, `NonActiveDescription=''`; set `Individu.IndividuStatus='A'`; insert `EmployeeActiveHistory(ActiveStatus='T', ChangeDate=rec.NonActiveDate)`.
7. **Pelatihan (`dialogs/karyawan/fAddPelatihan_data.py` & `fEditPelatihan_data.py`)**:
   - `Simpan()`: Create `EmployeeTraining` (`TrainingType='E'` via STI inheritance).
   - `Proses()`: Update semua field `EmployeeTraining` kecuali `EmployeeId`/`IndividuId`.
   - `Hapus()`: Delete `EmployeeTraining`.
   - `scripts/Pelatihan.py:PelatihanKaryawan()`: Render RTF `tplkartupelatihan` menjadi `kartupelatihan.doc`.
8. **Prestasi (`dialogs/karyawan/fAddPrestasi_data.py` & `fEditPrestasi_data.py`)**:
   - `Simpan()`, `Proses()`, `Hapus()`: CRUD langsung pada `Achievement`.
9. **Laporan Daftar Karyawan (`dialogs/Laporan/fDaftarKaryawan_data.py`)**:
   - `GenerateFile()`: OQL pada `Employee` join `Individu` & `WorkUnitPosition` dengan filter `WorkUnitId`, `PositionId` (selalu all), `EmployeeStatus` → isi template Excel `tplReportEmployee` → stream `ListEmployee.xls`.

---

## ── SCHEMA DB (Aktual `mziss_laz_dev`) ──────────────────────────

> Hasil inspeksi read-only terhadap `mziss_laz_dev` (16 tabel target HR + tabel referensi terkait). Seluruh kolom PK integer **tidak memiliki `DEFAULT`**.

| Tabel | Baris | PK (Tipe) | Kolom Kunci & Catatan Aktual DB |
|---|---:|---|---|
| `personalia.individu` | **55** | `individuid` (`int4`) | **Tabel bersama** dengan Grup 2 (`regionrepresentation` / `externalcontact`) dan modul `fundraising/account_manager`. 31 kolom PII/profil (`individuname`, `address*`, `branchcode`, `individutype`, `individustatus`, `birthdate`, `birthplace`, `gender`, `formaleducation`, `marital`, `religion`, `identitytype`, `identitynumber`, `phonenumber`, `initialname`, `mobilenumberpersonal`, `mobilenumbercorporate`, `emailpersonal`, `emailcorporate`, `photo1..3`, `dependent`, `accountno`). Seluruh 55 baris dev memiliki `branchcode='001'`, `individutype=NULL`, `individustatus IN ('A','N',NULL)`. |
| `personalia.employee` | **49** | `employeeid` (`varchar(20)`) | 100% (49/49) memiliki `individuid` valid ke `individu`. Kolom: `supervisorid`, `individuid`, `performanceappraisalid`, `targetachievementid`, `workunitid`, `positionid`, `employeestatus` (`K`,`M`,`S`,`T`), `employeeentrydate`, `rank`, `salaryhistoryid`, `careerhistoryid`, `rankhistoryid`, `edpid`, `isactive` (`T`,`F`), `nonactivedescription`, `nonactivedate`, `basicsalary` (`float8`), `attendanceid`. |
| `personalia.family` | **4** | `familyid` (`int4`) | `individuid`, `gender`, `familyname`, `birthdate`, `birthplace`, `relationships`, `education`, `worksector` |
| `personalia.education` | **0** | `educationid` (`int4`) | Parent STI (`individuid`, `eduyear`, `eduinstitution`, `educationtype`). **Anomali DB dev**: 0 baris di `education`, namun ada **3 baris orphan di `formaleducation`**. |
| `personalia.formaleducation` | **3** | `educationid` (`int4`) | Child STI (`educationname` `int4` — enum `eeducation`). 3 baris orphan tanpa parent di `education`. |
| `personalia.nonformaleducation` | **0** | `educationid` (`int4`) | Child STI (`educationname` `varchar(100)`). |
| `personalia.workexperience` | **0** | `workexperienceid` (`int4`) | `individuid`, `workyear(4)`, `workinstitution`, `workposition`, `workjobdesk` |
| `personalia.organizationexperience` | **0** | `organizationexperienceid` (`int4`) | `individuid`, `orgyear(4)`, `orginstitution`, `orgposition`, `orgjobdesk` |
| `personalia.careerhistory` | **54** | `careerhistoryid` (`int4`) | `employeeid`, `workunitid`, `positionid`, `effectivedate` |
| `personalia.rankhistory` | **58** | `rankhistoryid` (`int4`) | `employeeid`, `rank`, `rankeffectivedate` |
| `personalia.contracthistory` | **4** | `contractno` (`varchar(100)`) | `employeeid`, `contractno` (PK string!), `initialcontractperiod`, `endcontractperiod`, `description` |
| `personalia.employeeactivehistory` | **22** | `historyid` (`int4`) | `employeeid`, `activestatus`, `description`, `changedate` |
| `personalia.training` | **104** | `trainingid` (`int4`) | Parent STI (`individuid`, `materi`, `institution`, `trainingtype`). Semua 104 baris di dev bertipe `trainingtype='E'`. |
| `personalia.employeetraining` | **109** | `trainingid` (`int4`) | Child STI (`trainingdate`, `trainingvalue varchar(20)`, `certificate`, `traininglocation`, `employeeid`, `trainingdateend`). *Anomali DB dev*: 109 baris vs 104 di `training` (5 baris orphan tanpa parent `training`). |
| `personalia.trainingseminar` | **0** | `trainingid` (`int4`) | Child STI (`status`, `year(4)`). |
| `personalia.achievement` | **3** | `achievementid` (`int4`) | `employeeid`, `achievementname`, `achievementid`, `institution`, `achievementdate` |

**Tabel Referensi & Generator ID**:
- Tidak ada constraint `FOREIGN KEY` di PostgreSQL untuk seluruh 16 tabel di atas (hanya `PRIMARY KEY`), sehingga integritas relasi dijaga di layer aplikasi.
- Referensi penempatan: `personalia.workunit` (28 baris), `personalia.position` (2 baris), `personalia.workunitposition` (9 baris), `personalia.logincorporate` (2 baris), `personalia.branch` (**0 baris** — referensi cabang di `isf-app` memakai `enterprise.cabang` / `enterprise.branch`).
- **Sinkronisasi `id_gen` vs `seq_*` vs `MAX(pk)`** (kritis):
  - `INDIVIDU`: `id_gen=48`, `seq_individu=55`, `MAX=55` (`id_gen` tertinggal!)
  - `CAREERHISTORY`: `id_gen=86`, `seq_careerhistory=204`, `MAX=204` (`id_gen` tertinggal!)
  - `RANKHISTORY`: `id_gen=69`, `seq_rankhistory=123`, `MAX=123` (`id_gen` tertinggal!)
  - `ACHIEVEMENT`: `id_gen=11`, `seq_achievement=14`, `MAX=14` (`id_gen` tertinggal!)
  - `FAMILY`: `id_gen=147`, `seq_family=148`, `MAX=148` (`id_gen` tertinggal!)
  - `TRAINING`: `id_gen=297`, `seq_training=107`, `MAX=107`
  - `EMPLOYEEACTIVEHISTORY`: tidak ada di `id_gen`, `seq_employeeactivehistory=28`, `MAX=28`
  - `ORGANIZATIONEXPERIENCE`, `WORKEXPERIENCE`: ada di `id_gen` (`77`, `108`), `seq_*` bernilai `NULL`, `MAX=0`.

---

## ── DISCRIMINATORS ──────────────────────────────────────────────

- `personalia.education.educationtype = 'F'` → `FormalEducation` (`personalia.formaleducation`)
- `personalia.education.educationtype = 'N'` → `NonformalEducation` (`personalia.nonformaleducation`)
- `personalia.training.trainingtype = 'E'` → `EmployeeTraining` (`personalia.employeetraining`, pelatihan karyawan)
- `personalia.training.trainingtype = 'S'` → `TrainingSeminar` (`personalia.trainingseminar`, riwayat seminar di profil karyawan)
- `personalia.employee.isactive` → `'T'` (Aktif) / `'F'` (Non-Aktif)
- `personalia.employee.employeestatus` → `'T'` (Tetap), `'K'` (Kontrak), `'M'` (Magang), `'S'` (Staff Ahli)
- `personalia.individu.individustatus` → `'A'` (Aktif) / `'N'` (Non-Aktif) — **shared dengan Grup 2 Hubungan Eksternal**
- `personalia.employeeactivehistory.activestatus` → `'T'` (Aktivasi) / `'F'` (Non-Aktivasi)
- `otorisasi` legacy `kode_entri` → `'HR001'` (Tambah Karyawan), `'HR002'` (Ubah Karyawan)

---

## ── TEMUAN KEAMANAN LEGACY (WAJIB DIPERBAIKI DI ISF-APP) ────────

1. **[HIGH] Kebocoran PII Seluruh Karyawan ke Role `STAFF` (dan `MGR/GM/DIR`)**:
   - Di `fQueryPersonalEmployee_intr.py:21-31`, blok pembatasan berbasis role (`STAFF` hanya melihat `EmployeeId = empid`, `MGR/GM/DIR` hanya melihat diri + bawahan `SupervisorId = empid`) **di-comment-out**. Akibatnya setiap user `STAFF` dapat melihat daftar semua karyawan dan membuka `fViewPersonalEmployee2` yang menampilkan PII sensitif (`identitynumber`/KTP, `accountno`/rekening bank, `basicsalary`/gaji pokok, no. HP pribadi, alamat lengkap, riwayat gaji, dan data keluarga).
2. **[HIGH] OQL & SQL Injection**:
   - `fQueryPersonalEmployee_intr.py:35`: `AddParam = "[%s LLIKE'%s']" % (field, textcari)` (interpolasi langsung input user).
   - `fQueryPersonalEmployee_data.py:9`, `fEditPersonalEmlpoyee_data.py:31-58`, `fViewPersonalEmployee2_data.py:27-52`, `KartuKaryawan.py:64,78,95,101`: string formatting `%` ke SQL tanpa parameterisasi.
3. **[HIGH] Missing Authorization (`AllowedGroups` kosong)**:
   - `MnuPersonalEmployee.mnu:58-61`: menu `Aktifkan..` tidak memiliki `AllowedGroups` sehingga user dengan akses popup menu (termasuk `STAFF` jika dapat membuka form) tidak dibatasi di menu definition.
4. **[MEDIUM] Validasi Bisnis & Integritas Hanya di Client / Tidak Lengkap**:
   - `fAddKontrak_intr.py:18`: cek `EmployeeStatus != 'K'` hanya di client, tidak divalidasi di `fAddKontrak_data.py:Simpan`.
   - `fAssignKruUnitKerja_intr.py:47`: cek `tanggal <= TglSkrg` hanya di client; `Hapus` riwayat karir/grade aktif hanya dicek di client.
   - `MnuPersonalEmployee.py:19,33,112,124,137,150`: blokir aksi pada karyawan `IsActive == 'F'` hanya di popup client, tidak dicek di `_data.py`.
   - `fEditPersonalEmlpoyee_data.py:79-93`: `GetImg` menggunakan `oFileHelper` tanpa menginisialisasinya (runtime error).
   - **Shared `personalia.individu`**: Belum ada guard agar mutasi/penonaktifan `individu` tidak bentrok dengan data kontak Grup 2 Hubungan Eksternal (`regionrepresentation`, `externalcontact`).
5. **[MEDIUM] Formula/RTF Injection & Path Traversal File**:
   - `fDaftarKaryawan_data.py:88-98`: menulis nilai sel Excel tanpa sanitasi karakter awalan `= + - @`.
   - `Pelatihan.py:65-67` & `KartuKaryawan.py:60-114`: interpolasi langsung string RTF/HTML tanpa escaping.
   - `fViewPersonalEmployee2_data.py:116-120`: `RepoDir + FileName` dari parameter packet tanpa sanitasi path traversal.

---

## ── KOMPLEKSITAS ────────────────────────────────────────────────

- **LEVEL**: **TINGGI**
- **ALASAN**: >15 dialog saling terkait, 16 tabel DB (`mziss_laz_dev`) termasuk 2 hierarki STI (`education`, `training`), tabel shared `personalia.individu` (dipakai bersama Grup 2 & modul `account_manager`), workflow otorisasi maker-checker (`HR001`/`HR002`), manajemen file foto (profil/TTD/paraf), export Excel laporan, serta kontrol akses PII ketat per role (`STAFF` vs atasan vs HR). *(Rekomendasi model saat fase implementasi: `inherit`/`pro` untuk logic otorisasi & PII scoping).*
- **WORKFLOW**: Master/CRUD + Otorisasi Maker-Checker (`HR001`/`HR002`) + Sub-history (Career/Grade/Contract/Training/Achievement) + Report/Export

---

## ── HANDOFF ─────────────────────────────────────────────────────

- `→ nuwis-seed-gen`:
  - `MENU_KEY`: `hr.employees`, `hr.placements`, `hr.trainings`, `hr.achievements`, `hr.report.employee-list` (+ `hr.approval.employee` jika Keputusan D1 = otorisasi).
  - `ROLES`: konfirmasi Keputusan D2 sebelum seed (`ADM`, `ADMIN`, `GA`, `SPVGA`, serta keputusan apakah role `MGR`, `GM`, `DIR`, `STAFF` dibuat/diseed).
- `→ nuwis-db-migrator`:
  - `DWH_VIEWS`: `dwh.v_hr_employee_list` (join `employee` + `individu` + `workunit` + `position`, tanpa kolom gaji/KTP/rekening).
  - `MIGRATIONS`: hanya jika D3/D4/D5 memerlukan sinkronisasi `id_gen` atau tabel mapping user–employee modern. Gunakan `CAST(x AS type)`, bukan `::`.
- `→ nuwis-python-builder`:
  - `ENDPOINTS`: CRUD karyawan (`/api/hr/employees`), child profile (`family`, `formal-education`, `nonformal-education`, `work-experience`, `organization-experience`, `training-seminars`), penempatan (`/placements`), grade (`/grades`), kontrak (`/contracts`), aktivasi/non-aktivasi (`/activate`, `/deactivate`), pelatihan (`/trainings`), prestasi (`/achievements`), serta lookup (`work-units`, `positions`, `supervisors`).
  - `DISCRIMINATORS`: `educationtype IN ('F','N')`, `trainingtype IN ('E','S')`, `isactive IN ('T','F')`, `employeestatus IN ('T','K','M','S')`, `individustatus IN ('A','N')`, `activestatus IN ('T','F')`.
  - **WAJIB**: Proyeksi kolom eksplisit pada `personalia.individu` (larang `SELECT *`), masking/pembatasan field PII (`identity_number`, `account_no`, `basic_salary`, kontak pribadi, keluarga) untuk role non-HR (`STAFF`/`MGR`/`GM`/`DIR`), serta guard relasi `individu` bersama Grup 2.
- `→ nuwis-ui-builder`:
  - `PAGE_TYPE`: List + Detail/Tab + Form Multi-section + Modal Sub-history + Report Page (no fetch on mount).
  - `FIELDS` & `FILTERS`: mengacu pada `specs.md` dan daftar field per dialog di atas.

```text
==== END MIGRATION_ANALYSIS ====
```
