==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/personalia/
PORTAL:  zakat (`mziss_laz_dev` / `mziss_laz`, `isf_auth_zakat_dev` / `isf_auth_zakat`)
SCOPE:   Grup 8 — Penilaian Kinerja (PA), Program Pengembangan Karyawan (PPK) & Sasaran Kerja (`hr`)
TANGGAL: 2026-12-06

> **Catatan Model**: Cakupan terdiri dari **17+ dialog/sub-dialog & script** (Parameter Ukuran Kinerja + Bobot Unit Kerja, Download/Upload Sasaran Kerja & Pencapaian, PPK, Input PA dengan pohon agregasi 3-level, Tinjauan/Persetujuan PA + Cetak HTML/XLS, Upload File Legal PA, serta Popup Download Legal di Profil Karyawan). Kompleksitas **TINGGI** (alur multi-file upload/download dengan celah keamanan kritis, kalkulasi tree PA multi-level yang memiliki bug di legacy, serta kontrol hierarki penilai–dinilai).
> **Catatan Role Aktual di DB**: Pada `mziss_laz_dev` (`enterprise.peran`) dan `isf_auth_zakat_dev` (`isf_auth.role_menu_permission`), baru tersedia 15 role: `ACC`, `ADM`, `ADMIN`, `DIST`, `GA`, `KEU`, `MIGRASI`, `PHP`, `QAC`, `SPVACC`, `SPVADM`, `SPVDIST`, `SPVGA`, `SPVKEU`, `SPVPHP`. Role legacy `MGR`, `GM`, `DIR`, `STAFF` (serta pengecekan kode `'HRD'` di `_intr.py`/`_data.py`) **belum ada** di `enterprise.peran` maupun `isf_auth` → **AMBIGU**, butuh keputusan pembuatan/pemetaan role.

── FITUR LIST ──────────────────────────────────────────────────

### A. Parameter Ukuran Kinerja

1. **Informasi Ukuran Kinerja** (`Parameter › Ukuran Kinerja › Informasi Ukuran Kinerja`)
   - ROLES_LEGACY:       `ADM;GA;SPVGA;SPVADM` (popup `pMnuQPerformanceParameter.mnu` **tanpa `AllowedGroups`**)
   - ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, SPVADM` (lihat, detail, edit, aktif/nonaktif, hapus)
   - DIALOG:             `dialogs/master/QryPerformanceParameter.*` + `menus/popupmenus/master/pMnuQPerformanceParameter.*` → `fPerformanceParameterEdit.*`, `fPerformanceParameterView.*`
   - MENU_KEY_KANDIDAT:  `hr.performance.parameters`

2. **Tambah Ukuran Kinerja** (`Parameter › Ukuran Kinerja › Tambah Ukuran Kinerja`)
   - ROLES_LEGACY:       `ADM` (atau dari popup `pMnuQPerformanceParameter` `AddClick`)
   - ROLES_ISF_KANDIDAT: `ADM` (atau aksi `tambah` pada `hr.performance.parameters`)
   - DIALOG:             `dialogs/master/fPerformanceParameterNew.*`
   - MENU_KEY_KANDIDAT:  `hr.performance.parameters` (aksi `tambah`)

3. **Pengelolaan Parameter Kinerja pada Bidang Kerja** (`Parameter › Ukuran Kinerja › Pengelolaan Parameter Kinerja pada Bidang Kerja`)
   - ROLES_LEGACY:       `ADM;GA;SPVGA;SPVADM` (popup `pMnuQParamUnitKerja.mnu` **tanpa `AllowedGroups`**)
   - ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, SPVADM`
   - DIALOG:             `dialogs/master/QParamUnitKerja.*` (dan varian lama `QParameterUnitKerja.*`) + `menus/popupmenus/master/pMnuQParamUnitKerja.*` → `fParameterUnitKerjaAssign.*`
   - MENU_KEY_KANDIDAT:  `hr.performance.unit-weights`

### B. Sasaran Pencapaian (Goal Setting & Achievement)

4. **Download Sasaran Kerja** (`Karyawan › Sasaran Pencapaian › Download Sasaran Kerja`)
   - ROLES_LEGACY:       `ADM;GA;SPVGA;MGR;GM;DIR;STAFF`
   - ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, STAFF` (+ `MGR, GM, DIR` jika role ditambahkan)
   - DIALOG:             `dialogs/karyawan/fDownloadTarget.*` + `scripts/DownloadTarget.py:SasaranKerja` + `templates/tplTarget.rtf`
   - MENU_KEY_KANDIDAT:  `hr.performance.targets` (aksi `view` / `download`)

5. **Upload Sasaran Kerja** (`Karyawan › Sasaran Pencapaian › Upload Sasaran Kerja`)
   - ROLES_LEGACY:       `ADM;GA;SPVGA;MGR;GM;DIR;STAFF`
   - ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, STAFF` (+ `MGR, GM, DIR`)
   - DIALOG:             `dialogs/karyawan/fTargetAchivment.*` (dan tab gabungan `fSasaranPencapaian.*` dari `MnuPersonalEmployee:TargetClick`)
   - MENU_KEY_KANDIDAT:  `hr.performance.targets` (aksi `tambah`/`edit`)

6. **Download Pencapaian Sasaran Kerja** (`Karyawan › Sasaran Pencapaian › Download Pencapaian Sasaran Kerja`)
   - ROLES_LEGACY:       `ADM;GA;SPVGA;MGR;GM;DIR;STAFF`
   - ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, STAFF` (+ `MGR, GM, DIR`)
   - DIALOG:             `dialogs/karyawan/fDownloadAchievement.*` + `dialogs/karyawan/fDownloadAchievement_data.py:DLPencapaian` (juga duplikat di `scripts/DownloadTarget.py:DLPencapaian`)
   - MENU_KEY_KANDIDAT:  `hr.performance.targets` (aksi `view` / `download`)

7. **Upload Pencapaian Sasaran Kerja** (`Karyawan › Sasaran Pencapaian › Upload Pencapaian Sasaran Kerja`)
   - ROLES_LEGACY:       `ADM;GA;SPVGA;MGR;GM;DIR;STAFF`
   - ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, STAFF` (+ `MGR, GM, DIR`)
   - DIALOG:             `dialogs/karyawan/fWorkAchievemen2.*` (catatan: `fWorkAchievement.*` adalah versi lama rusak karena `raise Exception, EmpId` di baris 64) + popup `menus/popupmenus/karyawan/MnuGS.*` di `fViewPersonalEmployee2`
   - MENU_KEY_KANDIDAT:  `hr.performance.targets` (aksi `edit`)

### C. Program Pengembangan Karyawan (PPK / EDP)

8. **Program Pengembangan Karyawan** (`Karyawan › Program Pengembangan Karyawan`)
   - ROLES_LEGACY:       `ADM;GA;SPVGA;MGR;GM;DIR;STAFF`
   - ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, STAFF` (+ `MGR, GM, DIR`)
   - DIALOG:             `dialogs/karyawan/fPPK.*` + `templates/tplPPK.xls` + popup `menus/popupmenus/karyawan/MnuPPK.*` di `fViewPersonalEmployee2`
   - MENU_KEY_KANDIDAT:  `hr.development.plans`

### D. Penilaian Kinerja (PA)

9. **Input Penilaian Karyawan (PA)** (`Karyawan › Penilaian Kinerja › Input Penilaian Karyawan (PA)`)
   - ROLES_LEGACY:       `ADM;GA;SPVGA;MGR;GM;DIR` (non-`STAFF`; juga dipanggil dari `MnuPersonalEmployee.py:PerformanceClick`)
   - ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA` (+ `MGR, GM, DIR` sebagai atasan penilai)
   - DIALOG:             `dialogs/karyawan/fPerformanceAppraisalNew.*`
   - MENU_KEY_KANDIDAT:  `hr.performance.appraisals`

10. **Tinjauan Penilaian Kinerja (PA)** (`Karyawan › Penilaian Kinerja › Tinjauan Penilaian Kinerja (PA)`)
    - ROLES_LEGACY:       `ADM;GA;SPVGA;MGR;GM;DIR;STAFF`
    - ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, STAFF` (+ `MGR, GM, DIR`)
    - DIALOG:             `dialogs/karyawan/fPerformanceAppraisalApproval.*` (dan duplikat `fPerformanceAppraisalApproval2.*`), `dialogs/karyawan/fPerformanceAppraisalView.*` (dipanggil dari popup `MnuPA.*`), `scripts/CetakPA.py`, `templates/{PA.htm,tmplPA.xls}`
    - MENU_KEY_KANDIDAT:  `hr.performance.appraisal-reviews`

11. **Upload File Legal Penilaian Kinerja (PA)** (`Karyawan › Penilaian Kinerja › Upload File Legal Penilaian Kinerja (PA)`)
    - ROLES_LEGACY:       `ADM;GA;SPVGA;MGR;GM;DIR;STAFF`
    - ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, STAFF` (+ `MGR, GM, DIR`)
    - DIALOG:             `dialogs/karyawan/fUploadFilePA.*` + popup `MnuPA:DLClick` → `fViewPersonalEmployee2_data.py:DLFile`
    - MENU_KEY_KANDIDAT:  `hr.performance.legal-files`

── FORM FIELDS (per dialog) ────────────────────────────────────

### 1. `dialogs/master/QryPerformanceParameter` + `fPerformanceParameterNew/Edit/View`
- Query (`QryPerformanceParameter.dfr`): OQL `select from PerformanceParameter (Self, ParameterId, ParameterName, Description, ParentId, LParentParameter.ParameterName as nama, IsActive)`.
- Form `fPerformanceParameterNew/Edit/View`:
  - `ParameterId` : String(20) [Required; `CharCase=ecUpperCase`; `ReadOnly=True` di Edit] — Kode Parameter
  - `ParameterName` : String(100) [Required; `CharCase=ecUpperCase`] — Nama Parameter
  - `LParentParameter` (`ParentId`) : Link→`PerformanceParameter` (`[IsDetailLevel='F']`) [Optional] — Parameter Induk
  - `IsActive` : Enum(`T`/`F`) [Optional, default `'F'` di legacy] — Aktif Status
  - `IsDetailLevel` : Enum(`T`/`F`) [Optional, disabled jika `ParentId` kosong] — Parameter Level Detail
  - `Description` (`desc`) : String(500) [Optional; di `.dfr` `Hidden=true` di binding & `ReadOnly=true` di control `desc` — bug UX legacy] — Deskripsi
- SECTIONS: `fields`, `nav`
- HIDDEN: `Level` (integer, dihitung server via `CountLevel`), `WeightPercentage` (integer, tidak dipakai di form master ini), `ParentId`.

### 2. `dialogs/master/QParamUnitKerja` + `fParameterUnitKerjaAssign`
- `QParamUnitKerja`:
  - `LWorkUnit` : Link→`WorkUnit` [Required] — Pilih Unit Kerja
  - Grid `query1`: `ParameterId`, `ParameterName`, `induk`, `WeightPercentage`, `Level`
  - Grid `uiGrid` (rekap bobot): `level`, `Parameter` (Parameter Induk), `Bobot`, `Sisa` (`100 - Bobot`)
- `fParameterUnitKerjaAssign`:
  - `LPerformance` (`ParameterId`) : Link→`PerformanceParameter` (`[IsActive='T' and IsDetailLevel='F']`) [Required] — Parameter Kinerja
  - `WeightPercentage` : Integer [Required] — Bobot Persentase (`%`)
- HIDDEN: `wu_id`, `Level`, `parent`.

### 3. `dialogs/karyawan/fDownloadTarget` & `fDownloadAchievement`
- `LEmployee` : Link→`Employee` (`[IsActive='T']`) [Required; disabled saat `IsAdmin=0`] — Pilih Karyawan
- `PeriodYear` : String(4) [Required] — Periode Tahun
- READ_ONLY (auto-fill dari `Employee`): `WorkUnit`, `unitkerja`, `PositionId`, `jabatan`, `PositionEffectiveDate`, `Rank`, `RankEffectiveDate`, `LastSalary`.
- HIDDEN: `Evaluator`, `tglkerja`, `nama`, `IsAdmin`.

### 4. `dialogs/karyawan/fTargetAchivment` & `fWorkAchievemen2`
- Sama seperti `fDownloadTarget` + field upload:
  - `TargetFile` (pada `fWorkAchievemen2` tetap bernama `TargetFile` di `.svr`/`.dfr`, namun disimpan ke `AchievementFile` di `_data.py`!) : String(200) [Required; dialog `*.doc`] — File Target / File Pencapaian
  - `TargetLegalFile` (disimpan ke `AchievementLegalFile` di `fWorkAchievemen2_data.py`) : String(200) [Required; dialog `*.pdf`] — File Legal Target / File Legal Pencapaian
  - `TargetDate` (disimpan ke `AchievementDate` di `fWorkAchievemen2_data.py`) : Date [Required] — Tgl Upload File
- READ_ONLY: `WorkUnit`, `PositionId`, `PositionEffectiveDate`, `Rank`, `RankEffectiveDate`, `LastSalary`, `unitkerja`, `jabatan`, `LEmployee` (jika `IsAdmin=0`).
- HIDDEN: `Evaluator`, `IsAdmin`.

### 5. `dialogs/karyawan/fPPK`
- `LEmployee` : Link→`Employee` (`[IsActive='T']`) [Required; disabled jika `IsAdmin=0`] — Karyawan
- `EvaluatorEmployee` + `namaspv` : String(20)/String(100) [ReadOnly, auto-fill `SupervisorId`] — Nama Supervisor
- `PeriodYear` : String(4) [Required] — Tahun
- Tab 1 (`DL`): tombol Download Template PPK
- Tab 2 (`Upload`):
  - `EDPFile` : String(200) [Required; dialog `*.xls`] — File PPK
  - `EDPLegalFile` : String(200) [Required; dialog `*.pdf`] — File Legal PPK
  - `EDPDate` : Date [Required] — Tanggal Upload PPK
- HIDDEN: `nama`, `PPKId`, `IsAdmin`.

### 6. `dialogs/karyawan/fPerformanceAppraisalNew`
- `panel1`: `LEmployee` (Link→`Employee`), `WorkUnit`/`unitkerja`, `Position`/`jabatan`, `Rank`, `EvaluatorEmployee`/`nama` (Supervisor), `AppraisalDate` (Date).
- `panel2`: `InitialPeriod` (Date) s.d. `EndingPeriod` (Date), `RankEffectiveDate` (Date), `PositionEffectiveDate` (Date), `LastSalary` (Double), `AppraisalAnnotation` (String(500)).
- Grid `uipparam`: `ParameterId` (RO), `namaInduk` (RO), `ParameterName` (RO — diisi dari `description`), `Value` (Double, editable `0.0–5.0`), `ParentId` (Hidden), `level` (Hidden).
- HIDDEN: `YearPeriod` (auto dari `EndingPeriod[0]`), `tglkerja`, `karyawan`, `peran`, `Super`, `IsAdmin`, `InputDate`, `InputTerminal`, `InputUser`.

### 7. `dialogs/karyawan/fPerformanceAppraisalApproval` & `fPerformanceAppraisalView`
- `pData`: `LKaryawan` (lookup di Approval; terkunci di View), `Position`/`jabatan`, `WorkUnit`/`unitkerja`, `EvaluatorEmployee`/`nama`, `AppraisalDate`.
- `panel2`: `InitialPeriod`, `EndingPeriod`, `tglkerja`, `RankEffectiveDate`, `PositionEffectiveDate`, `LastSalary`, `AppraisalAnnotation` (ReadOnly).
- Grid `uipparam` (RO): `parent`, `ParameterName`, `skalanilai` (`Value`), `bobot` (`ValueWeightPercentage`), `subtotal`, `nilai` (`PerformanceValueScale`, hidden).
- Grid `uipparam2` (RO): `faktorpenilaian` (Level 0 + `TOTAL NILAI :`), `bobot`, `subtotal`, `total`, `skala`.
- Panel `summary`:
  - `nilaitotal` (`GeneralValueScale`) : Enum(`BS`/`BA`/`CK`/`KR`) [ReadOnly] — Nilai Keseluruhan
  - `persetujuan` (`EmployeeOpinion`) : Enum(`SC=Setuju dengan catatan`, `ST=Setuju`, `TS=Tidak Setuju`) [Editable] — Persetujuan Karyawan
  - `note` (`OpinionAnnotation`) : String(500) [Editable jika `ItemIndex==0` (`SC`)] — Catatan Persetujuan
- HIDDEN: `paid`, `hasiltotal`, `approved`, `userlogin` (di View), `Rank`, `YearPeriod`, `namakru`.

### 8. `dialogs/karyawan/fUploadFilePA`
- Panel `uPA`: `LEmployee` (disabled jika `IsAdmin=0`), `YearPeriod` (`OnExit` memanggil `GetPAID`).
- Panel `detail` (hidden sampai `PAID != 0`): `WorkUnit`, `Position`, `Rank`, `LastSalary`, `EvaluatorEmployee`, `AppraisalAnnotation`, `GeneralValueScale`, `EmployeeOpinion` (semua RO), dan `FileLegalPA` (`*.pdf`, Required).
- HIDDEN: `IsAdmin`, `PerformanceAppraisalId`.

── UI FLOW ─────────────────────────────────────────────────────

1. **Master Parameter & Bobot Unit Kerja**:
   - Admin membuka `QryPerformanceParameter` → klik kanan (`pMnuQPerformanceParameter`) untuk Tambah/Edit/View/Aktif/NonAktif/Hapus. Saat memilih `LParentParameter`, client memanggil `CallServerMethod("CountLevel")` untuk menghitung kedalaman level.
   - Admin membuka `QParamUnitKerja`, memilih `LWorkUnit` → tampil daftar `PerformanceWorkUnitParameter` + grid rekap bobot `CekBobot` per Level (Level 0 & per parent Level 0). Klik kanan `Assign Parameter Kinerja` membuka `fParameterUnitKerjaAssign`.
2. **Download & Upload Sasaran Kerja / Pencapaian**:
   - `fDownloadTarget`: jika role bukan `GA`/`SPVGA`, `LEmployee` dikunci ke user login (via `logincorporate`). Klik Download → `ExecuteScript('DownloadTarget.SasaranKerja')` → render RTF `tplTarget.rtf` menjadi `Target.doc`.
   - `fTargetAchivment`: pilih karyawan & tahun, lampirkan `TargetFile` (`*.doc`) & `TargetLegalFile` (`*.pdf`) + `TargetDate` → `CallServerMethod("Simpan")`.
   - `fDownloadAchievement`: pilih karyawan & tahun → `CallServerMethod('DLPencapaian')` → mengambil `targetfile` dari `TargetAchievement` dan men-stream file dari `Target` repo (sebagai template pencapaian).
   - `fWorkAchievemen2`: pilih karyawan & tahun (wajib sudah pernah upload Target), lampirkan `AchievementFile` (`*.doc`) & `AchievementLegalFile` (`*.pdf`) + `AchievementDate` → `CallServerMethod("Simpan")`.
3. **Program Pengembangan Karyawan (PPK)**:
   - `fPPK`: Tab Download memanggil `CallServerMethod("GenerateFile")` → mengisi cell `(7,1)`, `(7,4)`, `(7,6)` pada `tplPPK.xls`. Tab Upload memanggil `GetTA` (cek apakah `EmployeeId + PeriodYear` sudah ada, konfirmasi overwrite) lalu `Proses1` (upload `EDPFile` `.xls` + `EDPLegalFile` `.pdf`).
4. **Input, Tinjauan/Approval, Cetak & Upload Legal PA**:
   - Input (`fPerformanceAppraisalNew`): saat pilih karyawan (`AfterLookup`), `Paket()` memanggil `GetParam(wuid)` untuk mengambil semua `PerformanceParameter` `IsDetailLevel='T'` yang parent-nya terdaftar di `PerformanceWorkUnitParameter` unit kerja karyawan. Penilai mengisi kolom `Value` (`0.0–5.0`), klik Simpan → `CekInput()` → `CallServerMethod('SimpanData')`.
   - Tinjauan/Approval (`fPerformanceAppraisalApproval` / `fPerformanceAppraisalView`): menampilkan ringkasan skor per faktor Level 1 (`uipparam`), rekap Level 0 + Total (`uipparam2`), dan skala akhir (`GeneralValueScale`). User dapat klik **Cetak** (`ExecuteScript('CetakPA.CetakHasilPA')` → `.xls`, atau `CetakHasilPA2` → HTML `.doc`) atau memilih `persetujuan` (`SC`/`ST`/`TS`) + `note` lalu Simpan (`SimpanData`).
   - Upload File Legal PA (`fUploadFilePA`): isi karyawan & `YearPeriod` → `OnExit` panggil `GetPAID` → tampilkan detail PA → pilih `FileLegalPA` (`*.pdf`) → `GetTA` (cek overwrite) → `Proses1`.
   - Download File Legal (`MnuPA`, `MnuPPK`, `MnuGS` di `fViewPersonalEmployee2`): klik kanan baris di tab PA/PPK/Target karyawan → `CallServerMethod('DLFile')` dengan `{FileName, jenis}`.

── SAVE LOGIC ──────────────────────────────────────────────────

1. `QryPerformanceParameter_data.py`:
   - `Proses`: **BUG** — meng-query tabel `workunit` dan `workunitposition`, bukan `performanceparameter`/`performanceworkunitparameter`!
   - `NonAktif` / `Aktif`: `CreatePObjImplProxy('PerformanceParameter')`, set `IsActive='F'/'T'` (swallow exception di `except:`).
2. `fPerformanceParameterNew_data.py:Simpan` & `fPerformanceParameterEdit_data.py:Simpan`:
   - `helper.CreatePObject('PerformanceParameter')` / `GetObject('PerformanceParameter', key)`, set `ParameterId`, `ParameterName`, `Description`, `ParentId`, `IsActive`, `Level`, `IsDetailLevel`.
3. `fParameterUnitKerjaAssign_data.py:Simpan`:
   - `CekParameterUnit` (cegah duplikat `(WorkUnitId, ParameterId)`), `CekBobot` (pastikan `existing + WeightPercentage <= 100` per `Level=0` atau per `parentid` pada `Level>0`), lalu `CreatePObject('PerformanceWorkUnitParameter')`.
4. `fTargetAchivment_data.py:Simpan` & `fWorkAchievemen2_data.py:Simpan`:
   - `fTargetAchivment_data.py`: `GetObjectByNames('TargetAchievement', {'EmployeeId', 'PeriodYear'})` (upsert), update `Employee.TargetAchievementId`, simpan file fisik ke `REPODIR\Target\{EmpId}_target_{Year}.doc` dan `REPODIR\Target Legal\{EmpId}_targetlegal_{Year}.pdf`.
   - `fWorkAchievemen2_data.py`: query `targetachievementid` by `(EmployeeId, PeriodYear)` (tolak jika belum ada Target), simpan ke `REPODIR\Pencapaian\{EmpId}_pencapaian_{Year}.doc` dan `REPODIR\Pencapaian Legal\{EmpId}_pencapaianlegal_{Year}.pdf`, update `AchievementDate`, `AchievementFile`, `AchievementLegalFile`.
5. `fPPK_data.py:Proses1`:
   - Create atau Update `EmployeeDevelopmentProgram`, update `Employee.EDPId`, simpan ke `REPODIR\PPK\{EmpId}_PPK_{Year}.xls` dan `REPODIR\PPK Legal\{EmpId}_PPKLegal_{Year}.pdf`.
6. `fPerformanceAppraisalNew_data.py:SimpanData`:
   - Cek duplikat `CekStatusAppraisal(EMPID, YearPeriod)` (`count(*) > 0` → raise).
   - Buat header `PerformanceAppraisal` + item daun (`IsDetailLevel='T'`, `Value`, `SubtotalValue = Value`, `PerformanceValueScale = NilaiSkala(Value)`), update `Employee.PerformanceAppraisalId`, commit transaksi pertama.
   - Rekursi `TambahInduk(helper, config, induk, PAID)` (setiap level membuka transaksi baru):
     - Untuk setiap parent: hitung `CekAnak` (`avrg = nilai/jml` jika anak belum berbobot/`bobot==0`, atau `sum(SubtotalValue)` jika anak sudah berbobot), ambil `weightpercentage` dari `PerformanceWorkUnitParameter`, set `Value = round(avrg, 2)`, `ValueWeightPercentage = bobot`, `SubtotalValue = round(value * bobot * 0.01, 2)`, `PerformanceValueScale = NilaiSkala(value)`, lalu `UpdateParent` (`SET parentid = induk1.PerformanceItemId`).
     - Jika tidak ada parent lagi (`len(induk2) == 0`), `UPDATE PerformanceAppraisal SET TotalValue = Total, GeneralValueScale = NilaiSkala(Total)`.
7. `fPerformanceAppraisalApproval_data.py:SimpanData` & `fPerformanceAppraisalView_data.py:SimpanData`:
   - `GetObject('PerformanceAppraisal', key)` → set `EmployeeOpinion = cs_rec.persetujuan`, `OpinionAnnotation = cs_rec.note`.
8. `fUploadFilePA_data.py:Proses1`:
   - `GetObject('PerformanceAppraisal', PerformanceAppraisalId)` → simpan stream ke `REPODIR\PA Legal\{EmpId}_PA_{Year}.pdf` → update `FileLegalPA`.

── SCHEMA DB AKTUAL (`mziss_laz_dev`) ───────────────────────────

Inspeksi read-only `mziss_laz_dev` pada 2026-12-06 menunjukkan seluruh 6 tabel sudah ada di schema `personalia` (semua hanya memiliki PK, **belum ada FK constraint** maupun `DEFAULT` sequence pada PK):

| Tabel | Baris | Kolom Kunci & Tipe Aktual | Anomali / Catatan Dev |
|---|---:|---|---|
| `personalia.performanceparameter` | 44 | `parameterid` PK `varchar`, `parametername`, `description`, `parentid`, `isactive` (`T/F`), `level` (`int`), `isdetaillevel` (`T/F`), `weightpercentage` (`int`, null) | 4 level-0, 13 level-1 (12 non-detail, 1 detail), 27 level-2 (1 non-aktif, 26 detail) |
| `personalia.performanceworkunitparameter` | 464 | `workunitid` PK1 `varchar`, `parameterid` PK2 `varchar`, `weightpercentage` (`int`, 5–100) | 38 `workunitid` berbeda; **384 baris** `workunitid` orphan (tidak ada di `personalia.workunit`); 0 orphan `parameterid` |
| `personalia.performanceappraisal` | 0 | `performanceappraisalid` PK `int`, `employeeid`, `workunit`, `position`, `rank`, `lastsalary` (`float8`), `initialperiod`, `endingperiod`, `yearperiod`, `appraisaldate`, `totalvalue` (`float8`), `generalvaluescale` (`KR/CK/BA/BS`), `appraisalannotation`, `evaluatoremployee`, `employeeopinion` (`ST/SC/TS`), `opinionannotation`, `filelegalpa`, `inputuser`, `inputterminal`, `inputdate` | Tabel kosong (`0` baris), `id_gen`=`4` |
| `personalia.performanceitem` | 238 | `performanceitemid` PK `int`, `performanceappraisalid` `int`, `parameterid` `varchar`, `parentid` `int`, `value` (`float8`), `subtotalvalue` (`float8`), `valueweightpercentage` (`int`), `performancevaluescale` (`varchar`) | **238 baris orphan** (`performanceappraisalid` 3..11 tidak ada di `performanceappraisal`), `id_gen`=`109` (`< max=238+`) |
| `personalia.targetachievement` | 8 | `targetachievementid` PK `int`, `employeeid`, `periodyear`, `evaluatoremployee`, `workunit`, `positionid`, `positioneffectivedate`, `rank`, `rankeffectivedate`, `lastsalary`, `targetfile`, `targetlegalfile`, `targetdate`, `achievementfile`, `achievementlegalfile`, `achievementdate`, `inputuser`, `inputterminal`, `inputdate` | Ada **duplikat `(employeeid, periodyear)`** (3 pasangan ganda dalam 8 baris); `id_gen`=`2` (`< max=9`) |
| `personalia.employeedevelopmentprogram` | 3 | `edpid` PK `int`, `employeeid`, `evaluatoremployee`, `periodyear`, `edpfile`, `edplegalfile`, `edpdate`, `inputdate` | 3 baris; `id_gen`=`9` (`< max=18`) |

Tabel relasi terkait:
- `personalia.employee` (49 baris, 27 aktif; semua di `individu.branchcode = '001'` pada DB dev): punya kolom `performanceappraisalid`, `targetachievementid`, `edpid`, `supervisorid`, `workunitid`, `positionid`.
- `personalia.logincorporate`: hanya 2 baris di dev (anomali mapping login).

── DISCRIMINATORS ──────────────────────────────────────────────

- `performanceparameter.isactive` = `'T'` (Aktif) / `'F'` (Nonaktif)
- `performanceparameter.isdetaillevel` = `'T'` (item indikator yang dinilai langsung 0.0–5.0) / `'F'` (node kategori/faktor induk level 0 & 1)
- `performanceparameter.level` = `0` (Aspek Utama, mis. Hasil Kerja/Cara Kerja/Sifat Pribadi/Budaya), `1` (Sub-aspek/Faktor, di-assign ke `WorkUnit`), `2` (Indikator detail)
- `performanceitem.performancevaluescale` & `performanceappraisal.generalvaluescale`:
  - `'KR'` = Kurang (`value < 2.50`)
  - `'CK'` = Cukup (`2.50 <= value < 3.50`)
  - `'BA'` = Baik (`3.50 <= value < 4.50`)
  - `'BS'` = Baik Sekali (`value >= 4.50`)
- `performanceappraisal.employeeopinion`:
  - `'ST'` = Setuju
  - `'SC'` = Setuju dengan catatan (wajib/boleh mengisi `opinionannotation`)
  - `'TS'` = Tidak setuju
- `fViewPersonalEmployee2_data.py:DLFile` `jenis` = `'TargetLegal'` | `'AchieveLegal'` | `'PerformanceAppraisal'` | `'PPKLegal'`

── TEMUAN KEAMANAN & BUG LEGACY ────────────────────────────────

1. **Upload/Download File PA, Target, Pencapaian & PPK Tidak Aman (HIGH — Path Traversal & Arbitrary File Read/Write)**:
   - `fTargetAchivment_data.py:97-108`, `fWorkAchievemen2_data.py:98-112`, `fPPK_data.py:66-78`, `fUploadFilePA_data.py:44-47`: `EmpId` dan `PeriodYear` / `YearPeriod` disisipkan ke path file (`Repo + '%s_..._%s.pdf' % (EmpId, Tahun)`) tanpa sanitasi `basename` atau whitelist karakter.
   - `fViewPersonalEmployee2_data.py:116` (`DLFile`) & `DownloadTarget.py:104` (`DLPencapaian`): `FileName` dari paket client langsung digabung ke `RepoDir + FileName` tanpa validasi path kanonik (`../` dapat membaca file arbitrer di server).
   - Tidak ada validasi MIME/magic-bytes di server maupun batas ukuran file (`read_upload`).
2. **Approval / Tinjauan PA Tidak Mengontrol Kepemilikan & Hierarki Penilai (HIGH — Authz/Maker-Checker Bypass)**:
   - `fPerformanceAppraisalApproval_data.py:22-26`: lookup `logincorporate` di-comment out sehingga siapa pun dengan menu ini dapat memilih karyawan mana saja dan menimpa `EmployeeOpinion` + `OpinionAnnotation` berulang kali (`approved` hanya dicek di UI `fPerformanceAppraisalView_intr.py:15-18`, bukan di server `SimpanData`!).
   - `fPerformanceAppraisalNew_data.py:SimpanData`: **tidak** memvalidasi apakah pelaku (`InputUser`) adalah atasan langsung (`Employee.SupervisorId`) atau HR admin, dan **tidak** memblokir self-appraisal di server (larangan `empid == emp2` hanya ada di popup `MnuPersonalEmployee.py:76`, dilewati jika dibuka dari menu utama `personalia.mnu`).
3. **Bug Kalkulasi Bobot PA `CekAnak` (`fPerformanceAppraisalNew_data.py:203-204`) (HIGH — Integritas Data Skor PA)**:
   - Query `SELECT a.parentid, b.weightpercentage FROM performanceparameter a, performanceworkunitparameter b WHERE a.parameterid=b.parameterid AND a.parameterid='%s'` **lupa memfilter `b.workunitid`**! Akibatnya bobot unit kerja lain bisa terambil saat menghitung skor PA.
   - Rekursi `TambahInduk` membuka transaksi baru per level (tidak atomik jika gagal di tengah).
4. **SQL Injection & OQL Injection (HIGH)**:
   - Interpolasi string SQL (`'%s'` / `%s`) ditemukan di hampir seluruh file (`QryPerformanceParameter_data.py`, `fPerformanceParameterNew_data.py:33`, `QParamUnitKerja_data.py:44,54,60`, `fParameterUnitKerjaAssign_data.py:49,52,60`, `DownloadTarget.py:119`, `CetakPA.py:198`, `fTargetAchivment_data.py:47`, `fWorkAchievemen2_data.py:74`, `fPPK_data.py:100`, `fPerformanceAppraisalNew_data.py:139,151,179,188,204,212,229`, `fUploadFilePA_data.py:68,96`).
5. **Kontrol Cabang & Akses Data Lintas Cabang / PII Gaji (HIGH/MEDIUM)**:
   - Tidak ada filter `individu.branchcode` di query lookup maupun transaksi.
   - Popup `pMnuQPerformanceParameter.mnu`, `pMnuQParamUnitKerja.mnu`, `MnuPA.mnu`, `MnuPPK.mnu`, `MnuGS.mnu` **tidak memiliki `AllowedGroups`**.
   - Kolom sensitif `LastSalary` (gaji terakhir) selalu ditampilkan dan dicetak ke `PA.doc`/`Target.doc` bahkan untuk non-HR, serta `fTargetAchivment_data.py:38` mengandung typo `'SVPGA'` (bukan `'SPVGA'`).
6. **Formula / HTML / RTF Injection pada Cetak & Export (MEDIUM)**:
   - `CetakPA.py:57,223-260` & `DownloadTarget.py:47`: `AppraisalAnnotation`, `OpinionAnnotation`, nama karyawan, dan `ParameterName` disisipkan mentah ke HTML/RTF/XLS tanpa escaping atau `safe_cell()`.
7. **Bug Lainnya**:
   - `QryPerformanceParameter_data.py:15-24` mengecek `workunit` saat hapus parameter kinerja; `QryPerformanceParameter_data.py:47,59` & `fPerformanceParameterNew_data.py:24` menelan exception saat rollback; `fPerformanceAppraisalApproval_data.py:111-114` menambah baris `TOTAL NILAI :` di dalam loop; `fWorkAchievement_data.py:64` selalu `raise Exception, EmpId`.

── KOMPLEKSITAS ────────────────────────────────────────────────

LEVEL:    TINGGI
ALASAN:   6 entitas (`performanceparameter`, `performanceworkunitparameter`, `performanceappraisal`, `performanceitem`, `targetachievement`, `employeedevelopmentprogram`) + integrasi `employee`/`workunit`/`logincorporate`; kalkulasi skor pohon 3-level; alur upload/download file Office & PDF (8 jenis slot file); alur penilai vs persetujuan karyawan (maker-checker + hierarki); perbaikan banyak bug & celah keamanan legacy.
WORKFLOW: Master + CRUD + Upload/Download Dokumen + Penilaian & Approval Karyawan + Cetak/Export

── HANDOFF ─────────────────────────────────────────────────────

→ `nuwis-seed-gen`:
  - Domain `hr`: `hr.performance.parameters`, `hr.performance.unit-weights`, `hr.performance.targets`, `hr.performance.appraisals`, `hr.performance.appraisal-reviews`, `hr.performance.legal-files`, `hr.development.plans`.
  - Pastikan konsistensi 3 arah (`menu-keys.ts`, `routes.ts`, `seed-menu-hr-performance-development.sql`) + verifikasi kebutuhan role `STAFF`, `MGR`, `GM`, `DIR`.

→ `nuwis-db-migrator`:
  - Migrasi non-destruktif pada `personalia.*`: index pencarian/relasi, `UNIQUE` / `CHECK` / kolom status/audit tambahan bila disetujui (O1–O8), serta sinkronisasi sequence/`id_gen` atau penggunaan `pg_advisory_xact_lock` / sequence baru (O5).

→ `nuwis-python-builder`:
  - Modul `apps_zakat/api-python/app/modules/hr/{performance,development}/`:
    - Perbaiki bug `CekAnak` (`workunitid` wajib di-filter!), hitung seluruh pohon skor PA dalam 1 `conn.transaction()`.
    - Terapkan `ScopeBranch` (`add_branch_filter` via `individu.branchcode`), `require_actor`, `safe_error`, `safe_cell()`, validasi path kanonik di disk repo (`Path.resolve()`), blokir self-appraisal & verifikasi ownership persetujuan PA di server.
  - DISCRIMINATORS: `isactive` (`T/F`), `isdetaillevel` (`T/F`), `level` (`0/1/2`), `performancevaluescale`/`generalvaluescale` (`KR <2.50`, `CK <3.50`, `BA <4.50`, `BS >=4.50`), `employeeopinion` (`ST/SC/TS`).

→ `nuwis-bff-builder`:
  - Route `apps_zakat/bff-api/app/modules/hr/{performance,development}.py` dengan `Depends(require_menu(...))`, `resolve_branch`, `branch_scope`, `session_user_id`, `read_upload` (ekstensi dokumen `.doc/.docx/.xls/.xlsx` & `.pdf` + magic bytes + batas ukuran), `AuditWriter` (metadata saja, tanpa skor/gaji/PII), dan header download aman (`Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`).

→ `nuwis-ui-builder`:
  - Halaman Vue 3 di `apps_zakat/web-vue/src/modules/hr/views/{performance,development}/`: `TablePagination` di atas (default 25), `DateField`, `SearchSelect`, token tema dark-mode (`bg-surface`, `text-foreground`, `border-border`), kontrol role `v-if` via `usePermission()`.

==== END MIGRATION_ANALYSIS ====
