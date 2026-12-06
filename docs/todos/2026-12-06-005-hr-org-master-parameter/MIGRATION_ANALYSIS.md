==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/personalia/
PORTAL:  zakat (mziss_laz / isf_auth_zakat; tidak ada modul personalia di wakaf)
SCOPE:   Grup 4 — Parameter Organisasi & Master HR (Bidang Kerja, Level Jabatan, Jabatan Unit Kerja, Jam Kerja, Kode Absensi, Pemetaan Login Karyawan)
TANGGAL: 2026-12-06

── FITUR LIST ──────────────────────────────────────────────────
  1. Bidang Kerja (`Parameter › Bidang Kerja`)
     - `List Bidang Kerja`: `dialogs/master/QryUnitKerja.*` + popup `menus/popupmenus/master/pMnuQUnitKerja.*`
     - `Tambah Bidang Kerja`: `dialogs/master/fUnitKerjaNew.*`
     - `Ubah Bidang Kerja` (popup): `dialogs/master/fUnitKerjaEdit.*`
     - `Lihat Detail Unit Kerja` (popup): `dialogs/master/fUnitKerjaView.*`
     - `Nonaktifkan Unit Kerja` (popup): `dialogs/master/fNonaktifkan.*`
     - `Aktifkan Unit Kerja` (popup): `QryUnitKerja_intr.py:Aktifkan` → `QryUnitKerja_data.py:Aktif`
     ROLES:
       - List & Detail: `ADM, GA, SPVGA, SPVADM` (`AllowedGroups='ADM;GA;SPVGA;SPVADM'` di `personalia.mnu`; `ViewClick` di popup tanpa `AllowedGroups`)
       - Tambah / Ubah / Nonaktifkan / Aktifkan: `ADM` (`AllowedGroups='ADM'`)
     MENU_KEY_KANDIDAT: `hr.master.work-unit`

  2. Level Jabatan (`Parameter › Level Jabatan`)
     - `List Level Jabatan`: `dialogs/master/QryPosition.*` + popup `menus/popupmenus/master/pMnuQPosition.*`
     - `Tambah Level Jabatan`: `dialogs/master/fPositionNew.*`
     - `Ubah Jabatan` (popup): `dialogs/master/fPositionEdit.*`
     - `Lihat Detail Jabatan` (popup): `dialogs/master/fPositionView.*`
     - `Nonaktifkan Jabatan` (popup): `dialogs/master/fNonaktifkanJabatan.*`
     - `Aktifkan Jabatan` (popup): `QryPosition_intr.py:Aktifkan` → `QryPosition_data.py:Aktif`
     - `Download Job Desk` (popup): `QryPosition_intr.py:JobDeskOpen` → `QryPosition_data.py:DownJobDesk`
     ROLES:
       - List, Detail, Download Job Desk: `ADM, GA, SPVGA, SPVADM`
       - Tambah / Ubah / Nonaktifkan / Aktifkan: `ADM`
     MENU_KEY_KANDIDAT: `hr.master.position`

  3. Level Jabatan Bidang Kerja (`Parameter › Level Jabatan › List/Assign Level Jabatan Bidang Kerja`)
     - `List Level Jabatan Bidang Kerja`: `dialogs/master/QryPosUnitKerja.*` + popup `menus/popupmenus/master/pMnuQPosUnitKerja.*`
     - `Assign Level Jabatan ke Bidang Kerja`: `dialogs/master/fPosUnitKerjaNew.*`
     - `Lihat Detail Jabatan Unit Kerja` (popup): `dialogs/master/fPosUnitKerjaView.*`
     - `Edit File Job Desk` (popup): `dialogs/master/fPosUnitKerjaEdit.*`
     - `Download Job Desk` (popup): `QryPosUnitKerja_intr.py:JobDeskOpen` → `QryPosUnitKerja_data.py:DownJobDesk`
     - `Hapus` (method ada di `pMnuQPosUnitKerja.py:DeleteClick`, tidak muncul di `pMnuQPosUnitKerja.mnu`, tapi implementasinya ada di `QryPosUnitKerja_data.py:Proses`)
     ROLES:
       - List: `ADM, GA, SPVGA, SPVADM`; Assign di menu utama: `ADM`
       - **CATATAN**: `pMnuQPosUnitKerja.mnu` **tidak memiliki `AllowedGroups`** pada seluruh item popup (Add/View/Edit/Download)
     MENU_KEY_KANDIDAT: `hr.master.work-unit-position`

  4. Jam Kerja (`Parameter › Jam Kerja`)
     - `Jam Kerja`: `dialogs/parameter/fWaktuKehadiran2.*` (form langsung ubah `BEGINTIME` & `ENDTIME`)
     - Dialog terkait di folder parameter (tidak langsung di-link `personalia.mnu`): `fWaktuKehadiran.*` (versi sebelumnya dengan `DBMaskEdit` `EditMask='99.99'`), `fPeragaanParamKehadiran.*` + popup `pMnuKehadiran.*` (tanpa `AllowedGroups`) → `fEditParamKehadiran.*`
     ROLES: `ADM, GA, SPVGA, SPVADM` (`AllowedGroups='ADM;GA;SPVGA;SPVADM'`)
     MENU_KEY_KANDIDAT: `hr.parameter.work-hours`

  5. Kode Absensi (`Parameter › Kode Absensi`)
     - `Kode Absensi`: `dialogs/parameter/QKodeAbsensi.*` + popup `menus/popupmenus/parameter/pMnuKodeAbsensi.*`
     - `fKodeAbsensi.*` (single dialog multi-mode: `New`, `Edit`, `View`, `Delete`)
     ROLES: `ADM, GA, SPVGA` (`AllowedGroups='ADM;GA;SPVGA'` pada menu utama dan seluruh item `pMnuKodeAbsensi.mnu`)
     MENU_KEY_KANDIDAT: `hr.parameter.attendance-code`

  6. Pengelolaan Pemetaan Login Karyawan (`Parameter › Pengelolaan Pemetaan Login Karyawan`)
     - `Peragaan`: `dialogs/master/fPeragaanLogin.*` + popup `menus/popupmenus/master/pMnuLogin.*`
     - `Register`: `dialogs/master/fLoginCorpAssign.*` (serta varian tak terhubung `fLoginCorpAssign2.*`)
     - `Hapus` (popup): `fPeragaanLogin_intr.py:Hapus` → `fPeragaanLogin_data.py:Proses`
     ROLES:
       - **AMBIGU / TEMUAN KEAMANAN**: Baik menu induk `Pengelolaan Pemetaan Login Karyawan`, submenu `Peragaan` & `Register` di `personalia.mnu` (baris 155–166), maupun `pMnuLogin.mnu` **tidak memiliki `AllowedGroups` sama sekali** (hanya mewarisi `AllowedGroups` root menu `ADM;GA;SPVGA;MGR;GM;DIR;STAFF` via `DenyThenAllow=true` — artinya semua staf berpotensi membuka dialog jika tidak dibatasi). Kandidat role modern: `ADM` (dan `SPVADM` read-only) — lihat Keputusan O1 & O2 di `specs.md`.
     MENU_KEY_KANDIDAT: `hr.master.login-mapping` (atau dikonsolidasi ke `appadmin.users` sesuai O1)

── FORM FIELDS (per dialog) ────────────────────────────────────
DIALOG: dialogs/master/QryUnitKerja.*
  Filter (`uipart1`):
  - `Field` : String [Optional] — Pencarian Berdasarkan (`WorkUnitId` | `Description` | `ParentId` | `Status`)
  - `isian` : String [Optional, ecUpperCase] — Kata kunci pencarian
  Grid Columns: `WorkUnitId`, `Description`, `ParentId`, `Status $`, `NonactiveDate`.

DIALOG: dialogs/master/fUnitKerjaNew.* & fUnitKerjaEdit.*
  FIELDS:
  - `WorkUnitId` : String(50) [Required; PK; Disabled pada Edit] — Kode Unit Kerja (`ecUpperCase`)
  - `Description` : String(200 di DB, 50 di .mdt) [Required] — Nama Unit Kerja (`ecUpperCase`)
  - `LParent` (`ParentId`) : Link→WorkUnit (`status = 'A'`) [Optional] — Unit Kerja Induk
  SECTIONS: `field`, `nav`. READ_ONLY: `WorkUnitId` (Edit saja). HIDDEN: -.

DIALOG: dialogs/master/fUnitKerjaView.*
  FIELDS (ReadOnly): `WorkUnitId`, `Description`, `LParent.WorkUnitId/Description`, `Status`, `NonactiveDate`, plus grid `uipposition` (`Ls_WorkUnitPosition` → `PositionId`, `Description`, `JobDescription`).

DIALOG: dialogs/master/fNonaktifkan.*
  FIELDS:
  - `WorkUnitId`, `Description`, `LParent` : ReadOnly preview
  - `NonactiveDate` : Date/Timestamp [Required] — Tanggal Nonaktif (Status otomatis di-set `'N'`)

DIALOG: dialogs/master/QryPosition.*
  Filter (`uipart1`): `Field` (`PositionId` | `Description` | `Status`), `isian` (`ecUpperCase`).
  Grid Columns: `PositionId`, `Description`, `Status $`, `JobDescription`, `NonactiveDate`.

DIALOG: dialogs/master/fPositionNew.* & fPositionEdit.*
  FIELDS:
  - `PositionId` : String(50) [Required; PK; Disabled pada Edit] — Kode Jabatan (`ecUpperCase`)
  - `Description` : String(200 di DB, 50 di .mdt) [Required] — Nama Jabatan (`ecUpperCase`)
  - `JobDescription` : String(500) [Optional; upload file `*.doc` via `BrowseClick` + StreamWrapper] — File Job Desk Umum
  HIDDEN: `temp_file` (pada `fPositionEdit`, menyimpan nama file lama untuk deteksi perubahan).

DIALOG: dialogs/master/fPositionView.*
  FIELDS (ReadOnly): `PositionId`, `Description`, `JobDescription`, plus grid `uipworkunit` (`Ls_WorkUnitPosition` → `WorkUnitId`, `Description`, `ParentId`).

DIALOG: dialogs/master/fNonaktifkanJabatan.*
  FIELDS: `PositionId`, `Description` (ReadOnly), `NonactiveDate` : Date [Required] — Tanggal Nonaktif.

DIALOG: dialogs/master/QryPosUnitKerja.*
  Filter (`uipart1`): `Field` (`LPosition.Description` | `LWorkUnit.Description` | `LWorkUnit.ParentId`), `isian`.
  Grid Columns: `LPosition.Description` (Jabatan), `LWorkUnit.Description` (Unit Kerja), `LWorkUnit.ParentId` (Unit Kerja Induk), `JobDeskFile` (File Job Desk Khusus).

DIALOG: dialogs/master/fPosUnitKerjaNew.* & fPosUnitKerjaEdit.*
  FIELDS:
  - `LWorkUnit` (`WorkUnitId`) : Link→WorkUnit `[Status='A']` [Required; Disabled pada Edit] — Unit Kerja
  - `LPosition` (`PositionId`) : Link→Position `[Status='A']` [Required; Disabled pada Edit] — Jabatan
  - `JobDeskFile` : String(100) [Optional; upload file `*.doc` via `BrowseClick` + StreamWrapper] — File Job Desk
  HIDDEN: `temp_file` (pada `fPosUnitKerjaEdit`).

DIALOG: dialogs/master/fPosUnitKerjaView.*
  FIELDS (ReadOnly): `WorkUnitId`, `PositionId`, `namaw` (`LWorkUnit.Description`), `namap` (`LPosition.Description`). (`LWorkUnit` & `LPosition` link hidden).

DIALOG: dialogs/parameter/fWaktuKehadiran2.* (dan `fWaktuKehadiran.*`, `fPeragaanParamKehadiran.*`, `fEditParamKehadiran.*`)
  FIELDS (`uipK` pada `fWaktuKehadiran2`):
  - `JamMasuk` : String(20) [Required secara bisnis] — Jam Masuk (format `<jam>.<menit>`, contoh `08.00`; disimpan ke `ParameterGlobal` key `BEGINTIME`)
  - `JamPulang` : String(20) [Required secara bisnis] — Jam Pulang (format `<jam>.<menit>`, contoh `17.00`; disimpan ke `ParameterGlobal` key `ENDTIME`)
  Catatan: `fWaktuKehadiran.dfr` memakai `DBMaskEdit` dengan `EditMask='99.99'`, sedangkan `fWaktuKehadiran2.dfr` memakai `DBEdit` biasa (tidak ada validasi regex di `_intr.py` maupun `_data.py`).

DIALOG: dialogs/parameter/QKodeAbsensi.* & fKodeAbsensi.*
  Filter (`uipFilter`): `keyword` : String(20) [Optional].
  FIELDS (`uipRA` pada `fKodeAbsensi`):
  - `AttendanceSymbol` : String(10) [Required; PK; Disabled pada Edit/View/Delete] — Kode Absensi (`ecUpperCase`)
  - `SymbolDescription` : String(100) [Required] — Keterangan Absensi (`ecUpperCase`)
  - `AttendanceStatus` : String(1) [Required; Enum `eAttendaceStatus`: `H`=Hadir, `I`=Izin, `A`=Tanpa Keterangan, `C`=Cuti, `T`=Tidak Efektif, `S`=Sakit] — Status Absensi
  HIDDEN: `mode` (`New` | `Edit` | `View` | `Delete`).

DIALOG: dialogs/master/fPeragaanLogin.*
  OQL: `SELECT FROM LoginCorporate [LEmployee.IsActive = 'T'] (self, Login, LEmployee.LIndividu.IndividuName)`.
  Grid Columns: `Nama Karyawan`, `ID Login`. (DirectDisplay=true, tanpa panel filter).

DIALOG: dialogs/master/fLoginCorpAssign.* (dan `fLoginCorpAssign2.*`)
  FIELDS (`uipK`):
  - `LEmployee` (`EmployeeId`) : Link→Employee (`EmployeeId`, `LIndividu.IndividuName`) [Required] — Karyawan
  - `Login` : String(20) [Required] — Login ID
  - `nuflag` : Integer(1) [Terlihat di panel `fLoginCorpAssign.dfr`, seharusnya field kontrol internal update=1/insert=0]
  **BUG LEGACY**: Di `fLoginCorpAssign_intr.py`, tombol Simpan memanggil `bSimpanClick` (yang tidak memvalidasi field, berbeda dengan dead method `jangan()`), lalu `fLoginCorpAssign_data.py:Simpan` baris 10 melempar `raise Exception, recParam.nuflag` (dan di `fLoginCorpAssign2_data.py:10` melempar `raise Exception, 'aaaaaaa'`), sehingga form save legacy dalam kondisi **rusak/debug leftover** dan juga variabel `update` di baris 12 tidak pernah didefinisikan!

── UI FLOW ─────────────────────────────────────────────────────
ON OPEN:
  - `QryUnitKerja`, `QryPosition`, `QKodeAbsensi`, `fPeragaanLogin`: `DirectDisplay=true` langsung menjalankan OQL list; `QryPosUnitKerja`: baru menampilkan data saat `Show()` memanggil `ShowFixedAssetData()`.
  - `fWaktuKehadiran2`: `formSetDataEx` membaca 2 record `ParameterGlobal` (`BEGINTIME` & `ENDTIME`) dan mengisikannya ke `uipK.JamMasuk` & `uipK.JamPulang`.
  - `fUnitKerjaEdit`, `fNonaktifkan`, `fPositionEdit`, `fNonaktifkanJabatan`, `fPosUnitKerjaEdit`, `fKodeAbsensi` (Edit/View/Delete): `formSetDataEx` memuat record via `uideflist.SetData(..., key)`.
  - `fLoginCorpAssign`: `OnAfterLookup` pada `LEmployee` memanggil `CallServerMethod('CekID', {'Id': employee_id})` untuk mengecek apakah karyawan sudah punya row di `logincorporate` lalu mengisi `Login` & `nuflag`.
ON SAVE / AKSI:
  - Seluruh dialog menggunakan `CallServerMethod` (tidak ada `ExecuteScript` pada modul-modul ini).
  - Upload Job Desk (`fPositionNew/Edit`, `fPosUnitKerjaNew/Edit`): client membaca file `*.doc` ke `StreamWrapper`, server menyimpan ke `REPODIR\JobDesk\...` via `FileHelper.SaveStreamWrapperToFile()`.
  - Download Job Desk (`QryPosition`, `QryPosUnitKerja`): `CallServerMethod('DownJobDesk')` memuat file dari disk ke `StreamWrapper` (`application/msword`), client menulis temp `.doc` dan membuka via `ShellExecuteFile`.

── SAVE LOGIC ──────────────────────────────────────────────────
1. Unit Kerja:
   - `fUnitKerjaNew_data.py:Simpan`: `CreatePObject('WorkUnit')`, set `WorkUnitId`, `Description`, `Status='A'`, `ParentId`. (`SyncWorkUnitPosition()` di-comment out).
   - `fUnitKerjaEdit_data.py:Simpan`: `GetObject('WorkUnit', key)`, update `Description` & `ParentId`. *Bug*: `except:` rollback tanpa return error ke client.
   - `fNonaktifkan_data.py:Simpan`: set `Status='N'`, `NonactiveDate`. *Bug*: `except:` rollback tanpa return error; tidak cek apakah masih ada child `WorkUnit` atau `Employee` aktif.
   - `QryUnitKerja_data.py:Aktif`: set `Status='A'`, `NonactiveDate=None`.
2. Level Jabatan:
   - `fPositionNew_data.py:Simpan`: `CreatePObject('Position')`, set `PositionId`, `Description`, `Status='A'`; jika ada stream, simpan `REPODIR\JobDesk\{PositionId}_jobdesk.doc` dan set `JobDescription`.
   - `fPositionEdit_data.py:Simpan`: update `Description`, dan jika file berubah simpan ulang `{PositionId}_jobdesk.doc`.
   - `fNonaktifkanJabatan_data.py:Simpan`: set `Status='N'`, `NonactiveDate`.
   - `QryPosition_data.py:Aktif`: set `Status='A'`, `NonactiveDate=None`.
   - `QryPosition_data.py:DownJobDesk`: `FileHelper.GetJobDeskRepository() + FileName` → `StreamWrapper`.
3. Jabatan Unit Kerja:
   - `fPosUnitKerjaNew_data.py:Simpan`: `CreatePObject('WorkUnitPosition')`, set `PositionId`, `WorkUnitId`, opsional simpan `UnitKerja_{PositionId}_{WorkUnitId}_JobDesk.doc`.
   - `fPosUnitKerjaEdit_data.py:Simpan`: update `JobDeskFile` untuk komposit `(WorkUnitId, PositionId)`.
   - `QryPosUnitKerja_data.py:Proses`: cek `workunit where parentid=...` dan `workunitposition where workunitid=...` lalu `oPeran.Delete()` (logika ceknya campur aduk dengan cek hapus `WorkUnit`, tidak cek `employee` / `careerhistory`).
   - `Organization.py:WorkUnit.SyncWorkUnitPosition` & `Position.SyncWorkUnitPosition`: query cartesian `INSERT INTO workunitposition SELECT workunitid, positionid FROM workunit, position WHERE NOT EXISTS ...` (tidak aktif dipanggil karena sudah di-comment).
4. Jam Kerja:
   - `fWaktuKehadiran2_data.py:Simpan`: update `ParameterGlobal('BEGINTIME').Nilai_Parameter_String` dan `ParameterGlobal('ENDTIME').Nilai_Parameter_String`. Konsumsi utama di `scripts/Kehadiran.py:151-156` yang mem-parse `nilai_parameter_string.split('.')` menjadi jam & menit (`EncodeTime`).
5. Kode Absensi:
   - `fKodeAbsensi_data.py:Simpan`:
     - `New`: cek duplikat `AttendanceSymbols(AttendanceSymbol)`, buat baru dengan `AttendanceSymbol`, `SymbolDescription`, `AttendanceStatus`.
     - `Edit`: update `SymbolDescription`, `AttendanceStatus`.
     - `Delete`: `oAttendance.Delete()` → memicu `script_modules/Personal.py:AttendanceSymbols.OnDelete()` yang mengecek `SELECT count(1) FROM attendance WHERE attendancesymbol='%s'` — jika > 0, lempar exception.
   - `QKodeAbsensi_data.py`: **DEAD / COPY-PASTE BUG** — berisi fungsi `Aktif`/`NonAktif` milik `InventoryUnit`, dan `QKodeAbsensi.dfr` kolom query-nya masih menunjuk `InventoryUnit.InvUnitCode/InvUnitName/Status`, sedangkan `QKodeAbsensi_intr.py:50` memfilter `[InvUnitName Like '%s']`!
6. Pemetaan Login Karyawan:
   - `fPeragaanLogin_data.py:Proses`: `config.AccessPObject(recParam.key).Delete()` (hard delete row di `personalia.logincorporate`).
   - `fLoginCorpAssign_data.py:CekID`: `SELECT login FROM logincorporate WHERE employeeid='%s'`.
   - `fLoginCorpAssign_data.py:Simpan`: **BROKEN** (debug `raise Exception` + variabel `update` undefined).
   - Konsumsi `logincorporate` di modul karyawan lain (`fAddAttendance`, `fPeragaanAttendance`, `fOffWorkNew`, `QryUnApprovedOffWork`, `QryHistoryOffWork`, `fPerformanceAppraisal*`, `fTargetAchivment`, `fDownloadTarget`, `fDownloadAchievement`, `fWorkAchievement*`, `fPPK`, `fQueryPersonalEmployee`, `fPeragaanReimburse*`, `fPeragaanSalaryHistory`, `QryPlafondCuti`, `QryPlafondKesehatan`): semuanya mengeksekusi query `SELECT employeeid FROM logincorporate WHERE upper(login)='%s'` menggunakan `SecurityContext.UserID.upper()`.
   - `Corporate.py`: Legacy auth engine berkomunikasi via TCP socket ke Corporate Server (`DEFAULT_CORPORATE_PORT=2190`) dengan fungsi `LOGIN`, `CHPASS`, `AKSES`, `DUALCONTROL`, `OVERRIDE`, `USER`, `KARYAWAN`, dll. Pada arsitektur isf-app baru, autentikasi & sesi sudah sepenuhnya digantikan oleh `isf_auth` (`bff-api/app/services/auth.py`).

── SCHEMA DB AKTUAL (`mziss_laz_dev` & `isf_auth_zakat_dev`) ──
Inspeksi read-only pada 2026-12-06:
1. `personalia.workunit` (**28 baris**: 22 aktif `'A'`, 6 nonaktif `'N'`; 8 punya `parentid`, 20 root)
   - Kolom: `workunitid VARCHAR(50) NOT NULL PK`, `description VARCHAR(200)`, `parentid VARCHAR(50)`, `status VARCHAR(1)`, `nonactivedate TIMESTAMP`.
   - Constraint: hanya PK `workunit_pkey`; **belum ada FK self-referencing** `parentid → workunit(workunitid)`.
   - Referensi aktif di DB dev: dipakai di `employee` (9 unit), `workunitposition` (9 unit), `dokumenkeluar` (26 unit), `parentid` (5 unit).
2. `personalia.position` (**2 baris**: 2 aktif `'A'`, 0 dengan `jobdescription`)
   - Kolom: `positionid VARCHAR(50) NOT NULL PK`, `description VARCHAR(200)`, `jobdescription VARCHAR(500)`, `status VARCHAR(1)`, `nonactivedate TIMESTAMP`.
   - Constraint: hanya PK `position_pkey`.
3. `personalia.workunitposition` (**9 baris**: 0 dengan `jobdeskfile`, 0 orphan)
   - Kolom: `workunitid VARCHAR(50) NOT NULL`, `positionid VARCHAR(50) NOT NULL`, `jobdeskfile VARCHAR(100)`.
   - Constraint: composite PK `workunitposition_pkey (workunitid, positionid)`; **belum ada FK** ke `workunit` / `position`.
4. `personalia.parameterglobal` (**11 baris**)
   - Kolom: `kode_parameter VARCHAR(10) NOT NULL PK`, `tipe_parameter VARCHAR(1)`, `nilai_parameter DOUBLE PRECISION`, `deskripsi VARCHAR(60)`, `is_parameter_system VARCHAR(1)`, `nilai_parameter_tanggal TIMESTAMP`, `nilai_parameter_string VARCHAR(30)`, `tag VARCHAR(15)`, `default_code VARCHAR(30)`.
   - Row Jam Kerja: `BEGINTIME` (`tipe_parameter='H'`, `nilai_parameter_string='08.00'`) dan `ENDTIME` (`tipe_parameter='H'`, `nilai_parameter_string='17.00'`). Parameter lain (`tipe_parameter='G'` dll.) adalah parameter penggajian/template (`TPLPATH`).
5. `personalia.attendancesymbols` (**49 baris**: `H`=3, `I`=29, `A`=2, `C`=8, `T`=3, `S`=4)
   - Kolom: `attendancesymbol VARCHAR(10) NOT NULL PK`, `symboldescription VARCHAR(100)`, `attendancestatus VARCHAR(1)`.
   - Referensi di `personalia.attendance`: 4.789 baris absensi mereferensikan kode-kode ini (`H`: 2.501, `T`: 1.614, `A`: 523, `I`: 104, `S`: 43, `C`: 4).
6. `personalia.logincorporate` (**2 baris**; **anomali dev**: 0 cocok ke `personalia.employee`, hanya 1 cocok ke `enterprise.userapp`)
   - Kolom: `login VARCHAR(20) NOT NULL PK`, `employeeid VARCHAR(20)`.
   - **Tidak ada FK** ke `personalia.employee(employeeid)` maupun relasi ke `enterprise.userapp` / `isf_auth.users`.
   - Catatan relasi auth baru (`isf_auth_zakat_dev`): `isf_auth.users` memiliki **92 user** (41 aktif, semua `id` uppercase `VARCHAR(20)`) dan `enterprise.userapp` memiliki **88 user**; `personalia.employee` memiliki **49 karyawan** (27 aktif `'T'`, seluruhnya memiliki `workunitid` & `positionid` valid di `workunitposition`).

── DISCRIMINATORS ──────────────────────────────────────────────
- `personalia.workunit.status`: `'A'` = Aktif, `'N'` = Nonaktif
- `personalia.position.status`: `'A'` = Aktif, `'N'` = Nonaktif
- `personalia.parameterglobal`: `tipe_parameter = 'H'` (`kode_parameter IN ('BEGINTIME', 'ENDTIME')`) → Parameter Jam Kerja (`nilai_parameter_string` berformat `HH.MM`, mis. `'08.00'`, `'17.00'`)
- `personalia.attendancesymbols.attendancestatus`:
  - `'H'` = Hadir
  - `'I'` = Izin
  - `'A'` = Tanpa Keterangan
  - `'C'` = Cuti
  - `'T'` = Tidak Efektif
  - `'S'` = Sakit
- `personalia.employee.isactive`: `'T'` = Karyawan aktif (filter pada lookup pemetaan login karyawan)

── TEMUAN KEAMANAN & BUG LEGACY ────────────────────────────────
1. **[KRITIS — AuthZ Bypass / Privilege Escalation] Pemetaan Login Karyawan tanpa otorisasi memadai**:
   - `personalia.mnu` baris 155–166 (`fPeragaanLogin`, `fLoginCorpAssign`) dan `pMnuLogin.mnu` tidak memiliki `AllowedGroups`, sehingga mewarisi role root termasuk `STAFF`.
   - Tidak ada proteksi agar non-`ADM` tidak bisa memetakan login miliknya sendiri ke `EmployeeId` pejabat/atasan lain (yang di modul HR dipakai untuk menentukan identitas karyawan pada cuti, PA, absensi, reimbursement) maupun mengubah pemetaan milik akun `ADM` (checklist C3/C7).
2. **[KRITIS — AuthZ Popup Hilang] `pMnuQPosUnitKerja.mnu` & `pMnuKehadiran.mnu`**:
   - Tidak memiliki `AllowedGroups`, sementara aksi edit/add seharusnya terbatas (`ADM` / `ADM;GA;SPVGA;SPVADM`).
3. **[HIGH — SQL Injection] String interpolation SQL**:
   - `QryPosUnitKerja_data.py:15,18` (`parentid='%s'`, `workunitid='%s'`)
   - `Personal.py:71` (`AttendanceSymbols.OnDelete`: `attendancesymbol='%s'`)
   - `fLoginCorpAssign_data.py:29` & `fLoginCorpAssign2_data.py:30` (`employeeid='%s'`)
   - `QKodeAbsensi_data.py:38` (`InvUnitId=%s`)
   - Seluruh OQL pencarian di `QryUnitKerja_intr.py:55`, `QryPosition_intr.py:79`, `QryPosUnitKerja_intr.py:72`, `QKodeAbsensi_intr.py:50` (`[%s LLIKE'%s']`).
4. **[HIGH — Unrestricted File Upload / Path Traversal] Upload & Download Job Desk**:
   - `fPositionNew_data.py:27`, `fPositionEdit_data.py:31`, `fPosUnitKerjaNew_data.py:27`, `fPosUnitKerjaEdit_data.py:33`, `QryPosition_data.py:17`, `QryPosUnitKerja_data.py:51`: `FileName` langsung dikonkat ke `JobDeskRepo + FileName` tanpa sanitasi path (`../`) saat download, dan upload hanya mengandalkan filter dialog client `*.doc` tanpa verifikasi magic bytes / ukuran file di server (checklist A8/A9).
5. **[MEDIUM — Audit & Actor Hilang] Tidak ada kolom audit pelaku**:
   - Tabel `workunit`, `position`, `workunitposition`, `parameterglobal`, `attendancesymbols`, `logincorporate` tidak mencatat `created_by/updated_by` dan waktu perubahan.
6. **[MEDIUM — Silent Failure & Broken Code Legacy]**:
   - `fLoginCorpAssign_data.py:10` & `fLoginCorpAssign2_data.py:10` berisi `raise Exception` sisa debugging; `fUnitKerjaEdit_data.py:20`, `fNonaktifkan_data.py:20`, `fNonaktifkanJabatan_data.py:20`, `fWaktuKehadiran2_data.py:29`, `fEditParamKehadiran_data.py:19` menangkap `except:` dan melakukan rollback tanpa melaporkan error ke caller.
   - `QKodeAbsensi.dfr` & `QKodeAbsensi_data.py` masih mengandung definisi kolom & script `InventoryUnit` yang salah salin.
   - `Corporate.py` memakai `eval()` atas socket response TCP lokal (tidak dimigrasi; digantikan oleh session `bff-api` + `isf_auth`).

── KOMPLEKSITAS ────────────────────────────────────────────────
LEVEL:    RENDAH–SEDANG (secara keseluruhan SEDANG karena 6 sub-modul + integrasi file upload JobDesk + arsitektur pemetaan `logincorporate` ↔ `isf_auth.users` + inisiasi domain baru `hr`)
ALASAN:   6 tabel master/parameter (`workunit`, `position`, `workunitposition`, `parameterglobal`, `attendancesymbols`, `logincorporate`), tanpa jurnal akuntansi/posting GL, tanpa maker-checker `otorisasi`. Kompleksitas utama ada pada: (a) pembukaan domain baru `hr` di `web-vue` (`domains.ts`, `RoleMenuView.vue`), (b) upload/download file Job Desk yang aman, dan (c) desain sinkronisasi & guard eskalasi hak pada pemetaan `employee ↔ isf_auth.users`.
WORKFLOW: Master + CRUD + Parameter Config + File Upload/Download

── HANDOFF ─────────────────────────────────────────────────────
→ nuwis-seed-gen:
  MENU_KEY / LABEL / ROLES (setelah konfirmasi O1, O2, O5):
  - `hr.master.work-unit` / `Bidang Kerja` / `ADM` (penuh), `GA;SPVGA;SPVADM` (`view,detail`)
  - `hr.master.position` / `Level Jabatan` / `ADM` (penuh), `GA;SPVGA;SPVADM` (`view,detail`)
  - `hr.master.work-unit-position` / `Jabatan Bidang Kerja` / `ADM` (penuh), `GA;SPVGA;SPVADM` (`view,detail`)
  - `hr.master.login-mapping` / `Pemetaan Login Karyawan` / `ADM` (penuh), `SPVADM` (`view`) [atau digabung ke `appadmin.users` jika O1 dipilih]
  - `hr.parameter.work-hours` / `Jam Kerja` / `ADM;GA;SPVGA;SPVADM` (`view,edit`)
  - `hr.parameter.attendance-code` / `Kode Absensi` / `ADM;GA;SPVGA` (`view,tambah,detail,edit,hapus`)

→ nuwis-db-migrator:
  MIGRATIONS (opsional/disarankan setelah konfirmasi):
  - Index/FK ringan & `updated_at`/`updated_by` jika disetujui, plus pembersihan 2 baris yatim `personalia.logincorporate` di `mziss_laz_dev`.
  - Tidak ada DWH view (bukan fitur laporan).

→ nuwis-python-builder (model: flash):
  ENDPOINTS di `apps_zakat/api-python/app/modules/hr/`:
  - `/api/hr/master/work-units*` (CRUD + activate/deactivate + hierarchy guard + detail with positions)
  - `/api/hr/master/positions*` (CRUD + activate/deactivate + jobdesk upload/download + detail with work units)
  - `/api/hr/master/work-unit-positions*` (CRUD + jobdesk upload/download + lookup active work-units & positions)
  - `/api/hr/master/login-mappings*` (list join `employee+individu+userapp`, assign/update/delete dengan validasi user & karyawan aktif + guard C3/C7; atau endpoint di `appadmin/user` sesuai O1)
  - `/api/hr/parameter/work-hours` (`GET`/`PUT` `BEGINTIME` & `ENDTIME` di `personalia.parameterglobal`)
  - `/api/hr/parameter/attendance-codes*` (CRUD `personalia.attendancesymbols` + cek referensial `personalia.attendance` saat delete)
  DISCRIMINATORS: `status IN ('A','N')`, `tipe_parameter='H'` (`BEGINTIME`/`ENDTIME`), `attendancestatus IN ('H','I','A','C','T','S')`, `employee.isactive='T'`.

→ nuwis-bff-builder (model: flash):
  Proxy `/api/hr/master/*` & `/api/hr/parameter/*` dengan `require_menu`, `session_json` / `session_user_id`, `read_upload` (JobDesk), guard C3/C7 untuk login-mapping, dan `audit.log` metadata.

→ nuwis-ui-builder (model: flash):
  PAGE_TYPE: list + modal/drawer form + detail + parameter form.
  Daftarkan domain `hr` di `domains.ts`, `menu-keys.ts`, `router/index.ts`, `RoleMenuView.vue`.
  Pagination di atas (`TablePagination`, default 25 rows), konvensi token visual (`--check`).

==== END MIGRATION_ANALYSIS ====
