==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/personalia/
PORTAL:  zakat (`mziss_laz_dev` / `mziss_laz`, `isf_auth_zakat_dev` / `isf_auth_zakat`)
SCOPE:   Grup 6 — Kehadiran (Absensi) & Cuti Kerja (`hr`)
TANGGAL: 2026-12-06

> **Catatan Model**: Cakupan terdiri dari **16 dialog/sub-dialog** (5 Kehadiran, 11 Cuti Kerja) dengan inheritance 3 subtype (`OffWorkRegular`, `OffWorkMaternity`, `OffWorkPermit`), state machine approval–aktivasi + pemotongan plafond cuti + auto-generate baris absensi, serta parser import Excel absensi. Kompleksitas tergolong **TINGGI** (rekomendasi model implementasi/review lanjutan: `inherit` / `pro`).
> **Catatan Role Aktual di DB**: Di `mziss_laz_dev` (`enterprise.peran`) dan `isf_auth_zakat_dev` (`isf_auth.role_menu_permission`), baru tersedia 15 role: `ACC`, `ADM`, `ADMIN`, `DIST`, `GA`, `KEU`, `MIGRASI`, `PHP`, `QAC`, `SPVACC`, `SPVADM`, `SPVDIST`, `SPVGA`, `SPVKEU`, `SPVPHP`. Role legacy `STAFF`, `MGR`, `GM`, `DIR`, `HRD`, `ADMPER` **belum ada** di `enterprise.peran` / `isf_auth` — perlu keputusan pemetaan / pembuatan role baru.

── FITUR LIST ──────────────────────────────────────────────────

### A. Submodul Kehadiran (Absensi)

1. **Absensi Karyawan** (`Karyawan › Kehadiran › Absensi Karyawan`)
   ROLES_LEGACY:       *(kosong di child `MenuItem`; mewarisi parent `Kehadiran`: `ADM;GA;SPVGA`, sedangkan kode `_data.py` mengasumsikan semua user karyawan dapat mengakses sebagai self-service `IsAdmin=0`)*
   ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, STAFF` (self-service untuk karyawan login)
   DIALOG:             `dialogs/karyawan/fAddAttendance.*`
   MENU_KEY_KANDIDAT:  `hr.attendance.clock`

2. **Absensi Manual HRD** (`Karyawan › Kehadiran › Absensi Manual HRD`)
   ROLES_LEGACY:       `ADM;GA;SPVGA;MGR` (`MGR` belum ada di `isf_auth` — **AMBIGU / butuh keputusan**)
   ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA` (+ `MGR` jika role dibuat)
   DIALOG:             `dialogs/karyawan/fEditAttendance.*`
   MENU_KEY_KANDIDAT:  `hr.attendance.manual`

3. **Import Absensi Dari File** (`Karyawan › Kehadiran › Import Absensi Dari File`)
   ROLES_LEGACY:       `ADM;GA;SPVGA`
   ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA`
   DIALOG:             `dialogs/karyawan/fImportAttendance.*` (juga memanggil/duplikat fungsi dari `scripts/Kehadiran.py`)
   MENU_KEY_KANDIDAT:  `hr.attendance.import`

4. **Peragaan Kehadiran** (`Karyawan › Kehadiran › Peragaan`)
   ROLES_LEGACY:       `ADM;GA;SPVGA` (di `fPeragaanAttendance_data.py:29` mengecek `'GA' in peran or 'SPVGA' in peran` → admin melihat semua karyawan, non-admin hanya diri sendiri)
   ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, STAFF` (dengan scope kepemilikan data)
   DIALOG:             `dialogs/karyawan/fPeragaanAttendance.*` + popup `menus/popupmenus/karyawan/MnuAttendance.*` (`AllowedGroups='ADM;ADMPER;HRD'` → buka `fEditAttendance`)
   MENU_KEY_KANDIDAT:  `hr.attendance.list`

5. **Laporan Rekapitulasi Absensi Karyawan** (`Laporan › Laporan Rekapitulasi Absensi Karyawan`)
   ROLES_LEGACY:       `ADM;GA;SPVGA;QAC`
   ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, QAC`
   DIALOG:             `dialogs/Laporan/fLapRekapAbsensi.*`
   MENU_KEY_KANDIDAT:  `hr.report.attendance-recap`

### B. Submodul Cuti Kerja

6. **Plafond Cuti Karyawan** (`Karyawan › Cuti Kerja › Plafond Cuti Karyawan`)
   ROLES_LEGACY:       `ADM;GA;SPVGA` (popup `pMnuPlafondCuti.mnu` juga `ADM;SPVGA;GA`; `QryPlafondCuti_intr.py:45` mengecek `'HRD' in peran or 'ADM' in peran`)
   ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA`
   DIALOG:             `dialogs/parameter/QryPlafondCuti.*` + popup `menus/popupmenus/parameter/pMnuPlafondCuti.*` → `dialogs/parameter/fAddPlafondCuti.*`, `dialogs/parameter/fEditPlafondCuti.*`
   MENU_KEY_KANDIDAT:  `hr.leave.quota`

7. **Ganti Tahun Plafond Cuti** (`Karyawan › Cuti Kerja › Ganti Tahun Plafond Cuti`)
   ROLES_LEGACY:       `ADM;GA;SPVGA`
   ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA` (direkomendasikan hanya `ADM, SPVGA` atau aksi di `hr.leave.quota`)
   DIALOG:             `dialogs/parameter/fGantiTahunCuti.*`
   MENU_KEY_KANDIDAT:  `hr.leave.year-rollover` (atau aksi pada `hr.leave.quota`)

8. **Pengajuan Cuti Kerja** (`Karyawan › Cuti Kerja › Pengajuan Cuti Kerja`)
   ROLES_LEGACY:       `ADM;GA;SPVGA;MGR;GM;DIR;STAFF` (`MGR`, `GM`, `DIR`, `STAFF` belum ada di `isf_auth`)
   ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, STAFF` (+ `MGR/GM/DIR` jika role dibuat)
   DIALOG:             `dialogs/karyawan/fOffWorkNew.*`
   MENU_KEY_KANDIDAT:  `hr.leave.request`

9. **Tinjauan Pengajuan Cuti Kerja** (`Karyawan › Cuti Kerja › Tinjauan Pengajuan Cuti Kerja`)
   ROLES_LEGACY:       `ADM;GA;SPVGA` (di `QryUnApprovedOffWork_intr.py:31`: `'HRD' in peran or 'ADM' in peran` melihat semua, selainnya filter `LEmployee.SupervisorId = empid`)
   ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA` (+ atasan langsung `MGR/GM/DIR` jika diaktifkan)
   DIALOG:             `dialogs/karyawan/QryUnApprovedOffWork.*` + popup `menus/popupmenus/karyawan/MnuUnAuthOffWork.*` → `dialogs/karyawan/fViewOffWork.*`
   MENU_KEY_KANDIDAT:  `hr.leave.review`

10. **Aktivasi Cuti Kerja** (`Karyawan › Cuti Kerja › Aktivasi Cuti Kerja`)
    ROLES_LEGACY:       `ADM;GA;SPVGA`
    ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA` (direkomendasikan `GA, SPVGA` dengan kontrol `maker != activator`)
    DIALOG:             `dialogs/karyawan/QryApprovedOffWork.*` + popup `menus/popupmenus/karyawan/MnuAuthOffWork.*` → `dialogs/karyawan/fAktifOffWork.*`
    MENU_KEY_KANDIDAT:  `hr.leave.activation`

11. **History Cuti Kerja** (`Karyawan › Cuti Kerja › History Cuti Kerja`)
    ROLES_LEGACY:       `ADM;GA;SPVGA;MGR;GM;DIR;STAFF` (di `QryHistoryOffWork_intr.py:19`: non-HRD/ADM hanya melihat cuti milik sendiri)
    ROLES_ISF_KANDIDAT: `ADM, GA, SPVGA, STAFF` (+ `MGR/GM/DIR` jika role dibuat)
    DIALOG:             `dialogs/karyawan/QryHistoryOffWork.*` + popup `menus/popupmenus/karyawan/MnuHistOffWork.*` & `pMnuHCuti.*` → `dialogs/karyawan/fLihatOffWork.*`
    MENU_KEY_KANDIDAT:  `hr.leave.history`

> **Referensi Parameter Terkait (di luar cakupan CRUD menu utama, dibaca sebagai dependency)**:
> - `Parameter › Jam Kerja` (`dialogs/parameter/fWaktuKehadiran2.*`): membaca/mengubah `personalia.parameterglobal` untuk `BEGINTIME` (jam masuk kerja) dan `ENDTIME` (jam pulang kerja).
> - `Parameter › Kode Absensi` (`dialogs/parameter/QKodeAbsensi.*`, `fKodeAbsensi.*`): mengelola tabel `personalia.attendancesymbols` (49 kode absensi: `H`, `I/DT`, `I/PC`, `SD`, `CT`, `DL`, `M`, dll.).

── FORM FIELDS (per dialog) ────────────────────────────────────

### 1. `dialogs/karyawan/fAddAttendance` (Absensi Karyawan — Self-Service / Clock-In & Out)
FIELDS:
  - `LEmployee` (`EmployeeId`, `IndividuName`) : Link/String [Required] — Pilih Karyawan
  - `AttendanceDate` : Date [Required] — Tanggal
  - `AttendanceStatus` : String(1) enum (`H=Hadir`, `I=Izin`, `A=Tanpa Keterangan`, `C=Cuti`, `S=Sakit`, `T=Tidak Efektif`) [Required] — Status Kehadiran
  - `JenisAbsen` : String(20) enum (`D=Datang`, `P=Pulang`) [Required jika `H`] — Absen Untuk?
  - `Jam` : Integer(2) [Required jika `IsAdmin=1 & H`, range 0–24] — Jam
  - `Menit` : Integer(2) [Required jika `IsAdmin=1 & H`, range 0–60] — Menit
  - `Description` : String(100) [Optional] — Keterangan
SECTIONS: `panel1`
READ_ONLY / DISABLED saat `IsAdmin == 0` (`fAddAttendance_intr.py:8-14`): `LEmployee`, `AttendanceStatus` (terkunci `'H'`), kontrol `Jam`, `Menit`, `label1` disembunyikan (pakai jam server `config.Now()`).
HIDDEN: `IsAdmin` (integer), `nama` (varchar).

### 2. `dialogs/karyawan/fEditAttendance` (Absensi Manual HRD — Create & Edit)
FIELDS:
  - `LEmployee` (`EmployeeId`, `IndividuName`) : Link/String [Required] — Pilih Karyawan
  - `AttendanceDate` : Date [Required] — Tanggal
  - `AttendanceStatus` : String(1) enum (`H`, `T`, `I`, `A`, `C`, `S`) [Required] — Status Kehadiran
  - `ArrivalStatus` : String(2) enum (`NO=Normal`, `TD=Terlambat Dengan Izin`, `TT=Terlambat Tanpa Izin`) [Optional/Visible jika `H` atau `T`] — Status Kedatangan
  - `JamMasuk` : Integer [Required jika `H`, 0–24] — Jam Masuk
  - `MenitMasuk` : Integer [Required jika `H`, 0–60] — Menit Masuk
  - `JamPulang` : Integer [Required jika `H`, 0–24] — Jam Pulang
  - `MenitPulang` : Integer [Required jika `H`, 0–60] — Menit Pulang
  - `Description` : String(100) [Optional] — Keterangan
SECTIONS: `panel1` (karyawan, tanggal, status), `panel2` (jam masuk/pulang & status kedatangan; disembunyikan bila status bukan `H`/`T`), `panel3` (keterangan & tombol Simpan/Update).
READ_ONLY saat mode Edit (`Show()`): `LEmployee`, `AttendanceDate` disabled.
HIDDEN: `AttendanceId`, `ArriveTime`, `ReturnTime`, `Overtime1..Overtime5`, `nama`, `Status` (`'N'`/`'U'`).

### 3. `dialogs/karyawan/fImportAttendance` (Import Absensi Dari File Excel)
FIELDS:
  - `uipData.NamaFile` : String(200) [Required] — Nama File (`.xls`)
  - Grid Preview `uipart`: `Nomor`, `AttendanceDate`, `Nama`, `JamDatang`, `TelatJam`, `TelatMenit`, `JamPulang`, `PulangCepatJam`, `PulangCepatMenit`, `IstirahatKeluar`, `IstirahatKembali`, `LemburJam`, `LemburMenit`, `StatusHadir` (`H/I/S/?/C/T/L`), `Simbol` (`Kode Ket`), `Keterangan`
  - Grid Hasil `uisukses` & `uigagal`: `Nomor`, `Hari`, `AttendanceDate`, `Nama`, `StatusHadir`, `JamDatang`, `JamPulang`, `Ket`
SECTIONS: `filter` (Browse + Upload), `multipages1` (Tab 0: Data Preview, Tab 1: Data Berhasil Diimport, Tab 2: Data Gagal Diimport), `tutup` (Proses / Batalkan / Tutup).
HIDDEN: `uipData.IsAdmin`, `uipart.employeeId`, `uipart.Hari`, `uipart.StatusDatang`, `uipart.LemburMulai`, `uipart.LemburSelesai`, `uipart.Lembur1..5`, `uipart.TotalLembur`, `uipart.JumlahTelatJam`, `uipart.JumlahTelatMenit`.

### 4. `dialogs/karyawan/fPeragaanAttendance` (Peragaan Kehadiran)
FIELDS (Filter `uipart1`):
  - `TglAwal` : Date [Required] — Periode Tanggal Awal (default: tgl 1 bulan berjalan)
  - `TglAkhir` : Date [Required] — s.d. Tanggal Akhir (default: hari ini)
  - `IsAllEmployee` : Boolean (`T`/`F`) [Optional] — Tampilkan Semua Karyawan (catatan: di `fPeragaanAttendance_intr.py:14`, `Show()` selalu memaksa `IsAllEmployee = 'F'` saat tampil!)
  - `LEmployee` (`EmployeeId`, `IndividuName`) : Link/String [Required jika `IsAllEmployee='F'`] — Pilih Karyawan
FIELDS (Tab 1 `uipAbsen` — Rekap Absensi, **tab tersembunyi `TabVisible=false` di `.dfr`!**):
  - `NamaKaryawan`, `Sakit` (`S`), `Ijin` (`I`), `Cuti` (`C`), `Absen` (`A`), `JmlHadir` (`H+T`), `TunjHadir`, `Nominal`, `Lembur1` (Jam Lembur), `UpahLembur`, `Nilai1`, `Hari` (hari pulang > 20:00), `MakanMalam`, `totmakan`, `Total`
FIELDS (Tab 2 `uipart` — Detail Absensi, `ContextMenuName='popupmenus/karyawan/MnuAttendance'`):
  - `AttendanceDate`, `Nama`, `JamDatang`, `JamPulang`, `TotalLembur`, `Symbol`, `Ket` (dari `AttendanceSymbols.SymbolDescription`)
HIDDEN: `uipart1.IsAdmin`, `uipart1.Nama`, `uipart.AttendanceId`, `uipart.StatusHadir`, `uipart.StatusDatang`, `uipart.Lembur1..5`, `uipart.LemburMulai`, `uipart.LemburSelesai`.

### 5. `dialogs/Laporan/fLapRekapAbsensi` (Laporan Rekapitulasi Absensi)
FIELDS (`uipK`):
  - `tglawal` : Date [Required] — Periode Awal (default: hari ini)
  - `tglakhir` : Date [Required] — s.d. Tanggal Akhir (default: hari ini)
SECTIONS: `pData`, `panel2` (tombol `Cetak Laporan` & `Batal`).

### 6. `dialogs/parameter/QryPlafondCuti`, `fAddPlafondCuti`, `fEditPlafondCuti`, `fGantiTahunCuti`
- **`QryPlafondCuti`**: Filter `Field` (`EmployeeId`, `LEmployee.LIndividu.IndividuName`, `IsPreviousallowanceTaken`, `IsCurrentallowanceTaken`) + `isian` (uppercase). Kolom query (`OffWorkPlafond WHERE LEmployee.IsActive='T'`): `EmployeeId` (NIK), `IndividuName`, `CurrentYear`, `Rank` (Grade), `EmployeeEntryDate`, `IsCutiBesar` (`T=Cuti Tahunan`, `B=Cuti Besar`), `Allowance` (`%`), `PreviousAllowanceDate`, `CurrentAllowanceDate`, `PreviousYearPlafond`, `CurrentYearPlafond`. Popup `pMnuPlafondCuti`: Tambah, Ubah, Reset Cuti Tahun Sebelumnya (Semua), Refresh.
- **`fAddPlafondCuti`**: `LEmployee` [Required, aktif], `CurrentYear` [ReadOnly, auto tahun berjalan], `CurrentYearPlafond` [Required, integer].
- **`fEditPlafondCuti`**: `LEmployee` [ReadOnly], `CurrentYear` [ReadOnly], `PreviousYearPlafond`, `IsPreviousAllowanceTaken` (`F`/`T`), `PreviousAllowanceDate`, `CurrentYearPlafond`, `IsCurrentAllowanceTaken` (`F`/`T`), `CurrentAllowanceDate`, `IsCutiBesar` [ReadOnly], `CutiBesarBegin` [ReadOnly].
- **`fGantiTahunCuti`**: Konfirmasi proses tutup tahun cuti (tanpa input visible; `Tahun` hidden). Menjelaskan aturan: plafond tahun ini di-reset ke 12 hari (atau 25 jika kelipatan 5 tahun masa kerja / cuti besar), sisa tahun ini dipindah ke `PreviousYearPlafond`.

### 7. `dialogs/karyawan/fOffWorkNew`, `fViewOffWork`, `fAktifOffWork`, `fLihatOffWork` & `Qry*OffWork`
Semua 4 form detail cuti berbagi struktur master + 3 tab subtype (`multipages1`):
- **Header (`uipart` — `OffWork`)**:
  - `LEmployee` (`EmployeeId`, `IndividuName`) [Required] — Pemohon Cuti Kerja (terkunci jika `IsAdmin == 0`)
  - `tglkerja` (`EmployeeEntryDate`) [ReadOnly] — Tanggal Masuk Kerja
  - `jabatan` (`Position.Description`) [ReadOnly] — Jabatan
  - `OffWorkAddress` [Required] — Alamat Selama Cuti
  - `ApplicationDate` [Required] — Tanggal Pengajuan
  - Panel Saldo (kuning, ReadOnly): `SisaCuti` (`PreviousYearPlafond`), `HakCuti` (`CurrentYearPlafond`), `JmlCuti` (`HakCuti + SisaCuti`)
- **Tab 1 — `uiregular` (`OffWorkRegular`, Cuti Tahunan / Cuti Besar)**:
  - `OffWorkYear` : String(4) [Required, validasi harus `TahunIni` atau `TahunIni - 1` yang masih punya hak] — Tahun Cuti
  - `IntervalDay` : Integer [Required] — Jumlah Cuti (Hari)
  - `OffWorkBegin` : Date [Required] — Periode Tanggal Cuti Awal
  - `OffWorkEnd` : Date [Required, >= `OffWorkBegin`] — s.d.
  - `ComeBackWorkDate` : Date [Required] — Tanggal Kembali Bekerja
  - `IsAllowanceTaken` : String(1) (`F=Tidak`, `T=Ya`) [Required; otomatis terkunci `'F'` jika tunjangan tahun tersebut sudah diambil] — Apakah Mengambil Tunjangan
  - `TglTunjangan` : Date [Required jika `IsAllowanceTaken='T'` **hanya di `fAktifOffWork`**] — Tanggal Pengambilan Tunjangan
  - `catatan` (`Note`) : String(200) [ReadOnly di UI] — Catatan
- **Tab 2 — `uimaternity` (`OffWorkMaternity`, Cuti Bersalin)**:
  - `MaternityType` : String(1) (`M=Melahirkan`, `K=Keguguran`) [Required] — Jenis Persalinan
  - `Children` : Integer [Required] — Anak Ke
  - `OffWorkBegin` : Date [Required] — Tanggal Mulai Cuti
  - `MaternityEstimateDate` : Date [Required] — Tanggal Perkiraan Persalinan
  - `OffWorkEnd` : Date [Required, >= `OffWorkBegin`] — Tanggal Berakhir Cuti
  - `ComeBackWorkDate` : Date [Required] — Tanggal Kembali Kerja
- **Tab 3 — `uipermit` (`OffWorkPermit`, Izin Tidak Masuk Kerja)**:
  - `PermitDescription` : Integer (`0=Pernikahan Karyawan`, `1=Pernikahan Anak`, `2=Kematian`, `3=Musibah`, `4=Istri Melahirkan`, `5=Khitanan Anak`, `6=Ibadah Haji`, `7=Ibadah Umroh`, `8=Lainnya`) [Required] — Alasan Izin
  - `Description` : String(100) [Visible jika index `2, 3, 8`] — Keterangan tambahan
  - `OffWorkBegin` : Date [Required] — Tanggal Mulai Izin
  - `OffWorkEnd` : Date [Required, >= `OffWorkBegin`] — Tanggal Berakhir Izin
  - `IntervalDay` : Integer [Required] — Jumlah Hari Izin
  - `ComeBackWorkDate` : Date [Required] — Tanggal Bekerja Kembali
- **Daftar Query Cuti** (`QryUnApprovedOffWork`, `QryApprovedOffWork`, `QryHistoryOffWork`):
  - Filter: `Field` (`EmployeeId` / `IndividuName`) + `isian`.
  - Kolom: `EmployeeId`, `IndividuName`, `OffWorkBegin`, `OffWorkEnd`, `IntervalDay`, `ComeBackWorkDate`.

── UI FLOW ─────────────────────────────────────────────────────

1. **Absensi Harian (`fAddAttendance`)**:
   - `ON OPEN`: `FormSetDataEx` cari `employeeid` dari `logincorporate WHERE upper(login) = UserLogin`; jika tidak ada → error `"Anda tidak terdaftar sebagai karyawan Mandiri"`. Set default `AttendanceStatus = 'H'`, `AttendanceDate = Now()`, `IsAdmin = 0` (komentar cek `ADM`/`HRD` dimatikan di kode!).
   - `ON SAVE`: validasi client `CekInput()`, commit buffer, panggil `CallServerMethod('Simpan', ph)`.

2. **Absensi Manual HRD (`fEditAttendance`)**:
   - `ON OPEN`: Dari menu langsung = mode New (`Status='N'`). Dari popup `MnuAttendance.EditClick` di `fPeragaanAttendance` = kirim `PObj:ATTENDANCE#ATTENDANCEID=...`, `OnSetData` decode `ArriveTime`/`ReturnTime` ke `JamMasuk/MenitMasuk/JamPulang/MenitPulang`, kunci `LEmployee` & `AttendanceDate`, tampilkan tombol `Update` (`Status='U'`).
   - `ON SAVE`: `bNewClick`/`bUpdateClick` → `CekInput()` → `CallServerMethod('Simpan', ph)`.

3. **Import File Absensi (`fImportAttendance`)**:
   - **Langkah 1 (Upload & Parse Preview)**: User pilih file `.xls` (`BrowseClick`), klik `Upload` (`UploadClick` di `fImportAttendance_intr.py:21-47`). Stream dikirim via `FormObject.SetDataWithParameters(param)` yang memicu `FormOnSetDataEx` di `fImportAttendance_data.py:35` (catatan: ada `return` di baris 47 sehingga panggilan `ExecuteScript('Kehadiran.UploadAttendance', ph)` di baris 53 menjadi dead code). Server membuka Excel memakai `pyFlexcel`, membaca **1 karyawan per file** dari sel `(7, 2)` (`AttendanceId` / NIP mesin absensi), lalu iterasi baris `12` ke bawah hingga `'TOTAL'` atau kosong, memvalidasi setiap `Kode Ket` terhadap `AttendanceSymbols`, menghitung total telat & total lembur, dan mengisi grid preview `uipart` + baris `'TOTAL'`.
   - **Langkah 2 (Commit ke DB)**: User klik `Proses` (`ProcessClick`) → konfirmasi → `CallServerMethod('ProcessAttendance', ph)`. Server mengiterasi record `uipart` dari packet client, cek duplikat `(employeeid, attendancedate)`, insert baris baru ke `personalia.attendance`, dan membagi hasil ke tab `uisukses` dan `uigagal`.

4. **Peragaan & Laporan Absensi (`fPeragaanAttendance`, `fLapRekapAbsensi`)**:
   - `fPeragaanAttendance`: On open langsung query `attendance` untuk tanggal 1 s.d. hari ini (untuk `GA`/`SPVGA` semua karyawan; selainnya hanya karyawan login). Tombol `Tampilkan` me-refresh via `SetDataWithParameters`. Tombol `Cetak Excel` memanggil `CallServerMethod('CetakAbsen')` → template `tplAbsensi`.
   - `fLapRekapAbsensi`: Input `tglawal`, `tglakhir` → `Cetak Laporan` memanggil `CallServerMethod('GenerateFile')` → query agregat `H/C/I/S/T/A` per karyawan ke template `tplRekapAbsensi`.

5. **Workflow Cuti Kerja (3 Tahap)**:
   - **Tahap 1 — Pengajuan (`fOffWorkNew`)**:
     - `ON OPEN`: `GA`/`SPVGA` mendapat `IsAdmin=1` (bisa pilih pemohon lewat lookup `LEmployee` + `KaryawanAL`); role lain (`STAFF`/`MGR`/`GM`/`DIR`) terkunci ke `employeeid` hasil lookup `logincorporate`. Memuat sisa plafond dari `offworkplafond`. Jika `HakCuti + SisaCuti == 0`, `multipages1` disembunyikan (`CekCuti`).
     - `ON SAVE`: `ProsesCuti(Jenis)` mengirim packet ke `fOffWorkNew_data.py:ProsesCuti` → buat `OffWorkRegular`/`OffWorkMaternity`/`OffWorkPermit` dengan `ApplicationStatus = 'B'` dan `OffWorkStatus = 'B'`.
   - **Tahap 2 — Tinjauan (`QryUnApprovedOffWork` → `MnuUnAuthOffWork` → `fViewOffWork`)**:
     - `QryUnApprovedOffWork` menampilkan pengajuan `ApplicationStatus='B' AND OffWorkStatus='B'`. Catatan: pada `.dfr` `DirectDisplay=true` menampilkan semua data tanpa filter; saat tombol `Cari` diklik (`ShowFixedAssetData`), jika peran bukan `HRD`/`ADM` memfilter `LEmployee.SupervisorId = empid`.
     - Klik kanan → `Lihat Detail Permohonan Cuti` membuka `fViewOffWork`. Reviewer dapat mengubah field cuti lalu klik **Setujui** (`Setuju='S'` → `ApplicationStatus='S'`, `UserApprover`, `DateApprover`, `TerminalApprover`) atau **Tolak** (`Setuju='T'` → **hard-delete** record cuti dari DB!).
   - **Tahap 3 — Aktivasi (`QryApprovedOffWork` → `MnuAuthOffWork` → `fAktifOffWork`)**:
     - `QryApprovedOffWork` menampilkan `ApplicationStatus='S' AND OffWorkStatus='B'`.
     - Klik kanan → `Aktifkan Permohonan Cuti` membuka `fAktifOffWork`. Tombol **Aktivasi Cuti** memanggil `fAktifOffWork_data.py:ProsesCuti`: set `OffWorkStatus = 'A'`, `UserProceed`, `DateProceed`, `TerminalProceed`; memotong `offworkplafond` (untuk Regular & Permit selain Umroh); serta men-generate baris di `personalia.attendance` (`'C'` atau `'I'`) untuk tiap hari kerja (Senin–Jumat).
     - *(Anomali legacy)*: `QryApprovedOffWork_intr.py:6-15` juga memiliki method `Aktifkan(key)` → `QryApprovedOffWork_data.py:Aktif` yang hanya set `OffWorkStatus='A'` tanpa memotong plafond maupun insert `attendance` (tidak terhubung di `.mnu` popup, tetapi ada di `_data.py`).
   - **History (`QryHistoryOffWork` → `MnuHistOffWork` / `pMnuHCuti` → `fLihatOffWork`)**:
     - Menampilkan `ApplicationStatus='S' AND OffWorkStatus IN ('A', 'K')` (read-only).

── SAVE LOGIC ──────────────────────────────────────────────────

1. **`dialogs/karyawan/fAddAttendance_data.py` → `Simpan`**
   - Cek duplikat via `CekAbsensi`: query `attendance` untuk `(employeeid, attendancedate)`.
   - Jika belum ada (`JenisAbsen='D'` atau status non-`H`): hitung keterlambatan vs `ParameterGlobal('BEGINTIME')`; jika lewat → `ArrivalStatus='TT'`, `AttendanceStatus='T'` (**bug**: jika `hari in (5,6)` atau `selisihMulai >= 0`, `statuskehadiran` tidak di-assign sehingga bisa `UnboundLocalError` di beberapa jalur, atau status diisi dari form!). Hitung lembur datang khusus posisi `'DRV'/'SPR'/'Driver'` (>45m=+1, 20–45m=+0.5, <20m=floor). `CreatePObject('Attendance')`.
   - Jika sudah ada absen datang & `JenisAbsen='P'`: bandingkan vs `ParameterGlobal('ENDTIME')`. Jika `AD < ENDTIME` → `AttendanceStatus='T'`. Jika >= `ENDTIME`: driver pakai `HitungLemburSupir`, non-driver pakai `HitungLemburKru` (pulang ≥ 19:00 → `Overtime1=1`; ≥ 23:00 → `Overtime2=1`; **bug**: baris 255 hardcode `totallembur = 1`). Update `ReturnTime`, `ReturnUserInput`, `Overtime*`, `AttendanceStatus`.

2. **`dialogs/karyawan/fEditAttendance_data.py` → `Simpan`**
   - Mode `'U'` update `Attendance` existing; mode `'N'` cek duplikat (**bug baris 74**: `tgl` adalah tuple hasil `DecodeDate` tetapi diinterpolasi ke `'... attendancedate=%s'`).
   - Jika status bukan `'H'/'T'`: nolkan `ArriveTime`, `ReturnTime`, semua `Overtime*`, `ArrivalStatus`.
   - Jika `'H'/'T'`: hitung `OTSore = DecodeTime(ParamJamPulang - JamBalik)[0]` dan `OTPagi = DecodeTime(JamMulai - JamDatang)[0]` (**bug logika**: pengurangan terbalik & tidak cek negatif, berpotensi overflow jam atau salah hitung lembur!).

3. **`dialogs/karyawan/fImportAttendance_data.py` → `FormOnSetDataEx` & `ProcessAttendance`**
   - `FormOnSetDataEx`: simpan stream ke `UserHomeDirectory + 'absensi.xls'`, buka via `pyFlexcel`, lookup karyawan tunggal via `Employee.AttendanceId = cell(7,2)`, lookup tiap simbol via `AttendanceSymbols`, validasi tanggal kalender.
   - `ProcessAttendance`: dalam 1 transaksi, loop record packet dari client → cek `CekTabelAttendance` → jika belum ada, `CreatePObject('Attendance')` dengan `AttendanceStatus`, `AttendanceSymbol`, `StatusEnum`, `ArriveOvertime = JumlahTelatJam` (**catatan semantik**: kolom `arriveovertime` dan `arriveovertimeminute` di DB ternyata dipakai menyimpan **keterlambatan jam & menit**, bukan lembur datang!), `ArrivalStatus='NO'` jika `'H'`, `ArriveTime`, `ReturnTime`, `TotalOvertime`, `Description='Import File HRD'`.

4. **`dialogs/parameter/QryPlafondCuti_data.py` → `Reset`, `RefreshPlafond`; `fAddPlafondCuti_data.py` → `Simpan`; `fEditPlafondCuti_data.py` → `Simpan`; `fGantiTahunCuti_data.py` → `Proses`**
   - `Reset`: `UPDATE offworkplafond SET previousyearplafond=0, ispreviousallowancetaken='T'` (massal untuk semua karyawan).
   - `RefreshPlafond`: tambah `offworkplafond` untuk karyawan aktif yang belum punya record dengan masa kerja 1–2 tahun (jatah prorata `12 - bulan_masuk`).
   - `fAddPlafondCuti.Simpan`: `CreatePObject('OffWorkPlafond')`, set `IsCutiBesar='T'`, typo atribut `simpan.Allownce = '50'` (sehingga kolom `allowance` bisa `NULL`).
   - `fEditPlafondCuti.Simpan`: `UPDATE offworkplafond SET previousyearplafond=..., currentyearplafond=..., ... WHERE employeeid=...` via string interpolation.
   - `fGantiTahunCuti.Proses`: iterasi karyawan aktif; jika sudah ada row `offworkplafond` → pindahkan `currentyearplafond` ke `previousyearplafond`, reset `currentyearplafond` ke `25` (cuti besar tiap kelipatan 5 tahun, `allowance='200'`, `iscutibesar='B'`) atau `12` (`allowance='50'`, `iscutibesar='T'`). **BUG KRITIS baris 38–44**: query `UPDATE offworkplafond SET ...` **TIDAK MEMILIKI klausa `WHERE employeeid = ...`**, sehingga setiap iterasi menimpa seluruh tabel!

5. **`dialogs/karyawan/fOffWorkNew_data.py` → `ProsesCuti`**
   - Buat object `OffWorkRegular` / `OffWorkMaternity` / `OffWorkPermit`, set `OffWorkStatus='B'`, `ApplicationStatus='B'`, `UserInput`, `DateInput`, `TerminalInput`, `Commit()`. Catatan: belum memvalidasi apakah tanggal cuti overlap dengan cuti lain atau melebihi saldo (hanya cek saldo UI `JmlCuti > 0` saat buka form!).

6. **`dialogs/karyawan/fViewOffWork_data.py` → `ProsesCuti`**
   - Jika `Setuju == 'T'` (Tolak): memanggil `oPeran.Delete()` — **menghapus permanen** baris cuti (tidak menyimpan status `'T'` atau jejak audit penolakan!).
   - Jika `Setuju == 'S'` (Setujui): update field pengajuan (termasuk perubahan dari reviewer), set `ApplicationStatus='S'`, `UserApprover`, `DateApprover`, `TerminalApprover`.

7. **`dialogs/karyawan/fAktifOffWork_data.py` → `ProsesCuti` + `InputKehadiren`**
   - Untuk `Jenis == 1` (`OffWorkRegular`): cek `interval <= JmlCuti`. Potong `CurrentYearPlafond` (jika `OffWorkYear == TahunIni`) atau `PreviousYearPlafond` (jika tahun lalu), limpahkan kelebihan ke tahun lain (**bug baris 103**: `interval = recParam.HakCuti` salah variabel, seharusnya `recParam.SisaCuti`!). Jika `IsAllowanceTaken == 'T'`, tandai `IsCurrentAllowanceTaken='T'` / `IsPreviousAllowanceTaken='T'` + tanggal tunjangan.
   - Untuk `Jenis == 2` (`OffWorkMaternity`): tidak memotong `offworkplafond` (`update = 0`).
   - Untuk `Jenis == 3` (`OffWorkPermit`): jika `PermitDescription == 7` (Ibadah Umroh), tidak memotong plafond (`update = 0`); selainnya cek `IntervalDay <= HakCuti` lalu potong `CurrentYearPlafond`.
   - Set `OffWorkStatus = 'A'`, `UserProceed`, `DateProceed`, `TerminalProceed`.
   - Panggil `InputKehadiren`: loop tanggal `OffWorkBegin..OffWorkEnd`, lewati Sabtu/Minggu (`weekday() in (5,6)`), ambil ID dari `id_gen('ATTENDANCE')`, `INSERT INTO Attendance` dengan `AttendanceStatus = 'C'` (Regular/Maternity) atau `'I'` (Permit) — **catatan**: tidak cek apakah di tanggal tsb sudah ada record di `attendance` dan tidak mengisi `attendancesymbol`.

── SCHEMA DB (Aktual di `mziss_laz_dev`) ──────────────────────

ENTITIES (`schema: personalia`, inspeksi 2026-12-06):

1. `Attendance` → tabel: `personalia.attendance` (**5.060 baris**)
   - PK: `attendanceid` (`integer NOT NULL`, `attendance_pkey`, sequence `personalia.seq_attendance` = `7338`, sinkron `MAX=7338`)
   - Kolom: `attendancedate` (`timestamp`), `attendancestatus` (`varchar`), `arrivalstatus` (`varchar`), `description` (`varchar`), `arrivetime` (`time without time zone`), `returntime` (`time without time zone`), `arriveovertime` (`double precision`), `returnovertime` (`double precision`), `overtime1..overtime5` (`double precision`), `totalovertime` (`double precision`), `arrivaluserinput` (`varchar`), `arrivalterminalinput` (`varchar`), `returnuserinput` (`varchar`), `returnterminalinput` (`varchar`), `employeeid` (`varchar`), `attendancesymbol` (`varchar`), `statusenum` (`varchar`), `arriveovertimeminute` (`integer`).
   - Duplikat `(employeeid, attendancedate)`: **0** di dev!

2. `OffWork` → tabel: `personalia.offwork` (**26 baris**)
   - PK: `offworkid` (`integer NOT NULL`, `offwork_pkey`, sequence `personalia.seq_offwork` = `55`, sinkron `MAX=55`)
   - Kolom: `applicationdate` (`timestamp`), `offworkbegin` (`timestamp`), `offworkend` (`timestamp`), `intervalday` (`integer`), `applicationstatus` (`varchar`), `offworkstatus` (`varchar`), `userinput` (`varchar`), `dateinput` (`timestamp`), `terminalinput` (`varchar`), `userapprover` (`varchar`), `dateapprover` (`timestamp`), `terminalapprover` (`varchar`), `userproceed` (`varchar`), `dateproceed` (`timestamp`), `terminalproceed` (`varchar`), `employeeid` (`varchar`), `comebackworkdate` (`timestamp`), `offworktype` (`varchar`), `offworkaddress` (`varchar`).

3. `OffWorkRegular` → tabel: `personalia.offworkregular` (**24 baris**)
   - PK: `offworkid` (`integer NOT NULL`, `offworkregular_pkey`)
   - Kolom: `isallowancetaken` (`varchar`), `offworkyear` (`varchar`), `note` (`varchar`).

4. `OffWorkPermit` → tabel: `personalia.offworkpermit` (**2 baris**)
   - PK: `offworkid` (`integer NOT NULL`, `offworkpermit_pkey`)
   - Kolom: `permitdescription` (`integer`), `description` (`varchar`).

5. `OffWorkMaternity` → tabel: `personalia.offworkmaternity` (**0 baris**)
   - PK: `offworkid` (`integer NOT NULL`, `offworkmaternity_pkey`)
   - Kolom: `maternitytype` (`varchar`), `children` (`integer`), `maternityestimatedate` (`timestamp`).

6. `OffWorkPlafond` → tabel: `personalia.offworkplafond` (**30 baris**, seluruhnya `currentyear='2020'`)
   - PK: `employeeid` (`varchar NOT NULL`, `offworkplafond_pkey`)
   - Kolom: `previousyearplafond` (`integer`), `currentyearplafond` (`integer`), `cutibesarbegin` (`timestamp`), `currentyear` (`varchar`), `iscurrentallowancetaken` (`varchar`), `ispreviousallowancetaken` (`varchar`), `empid` (`varchar`), `iscutibesar` (`varchar`), `allowance` (`varchar`), `currentallowancedate` (`timestamp`), `previousallowancedate` (`timestamp`).

7. Tabel Pendukung:
   - `personalia.employee` (**49 baris total, 27 aktif `isactive='T'`**): PK `employeeid`, `supervisorid`, `individuid`, `workunitid`, `positionid`, `employeestatus`, `employeeentrydate`, `rank`, `isactive`, `attendanceid` (NIP mesin absensi).
   - `personalia.individu`: PK `individuid`, `individuname`, **`branchcode`** (seluruh 49 employee di dev saat ini ber-`branchcode = '001'`), serta kolom PII (`identitynumber`, `birthdate`, `phonenumber`, `mobilenumber*`, `email*`, `address*`, `accountno`).
   - `personalia.attendancesymbols` (**49 baris**): `attendancesymbol` (PK), `symboldescription`, `attendancestatus`.
   - `personalia.parameterglobal` (**11 baris**): termasuk `BEGINTIME`, `ENDTIME`, `KEHADIRAN`, `LEMBUR`, `Lembur1`, `Lembur19`, `Lembur24`.
   - `personalia.logincorporate` (**2 baris**): `login` (PK) → `employeeid`.

RELASI (seluruhnya FK logis di kode, **tidak ada FK DB constraint** di PostgreSQL):
  - `attendance.employeeid` → `employee.employeeid`
  - `attendance.attendancesymbol` → `attendancesymbols.attendancesymbol`
  - `offwork.employeeid` → `employee.employeeid`
  - `offworkregular.offworkid` / `offworkpermit.offworkid` / `offworkmaternity.offworkid` → `offwork.offworkid` (1:1 subtype)
  - `offworkplafond.employeeid` (& `empid`) → `employee.employeeid`
  - `employee.individuid` → `individu.individuid` (`individu.branchcode` → `transaction.branchlocation.branch_code`)
  - `employee.supervisorid` → `employee.employeeid` (self-referencing atasan langsung)
  - `logincorporate.employeeid` → `employee.employeeid`

── DISCRIMINATORS ──────────────────────────────────────────────
(KRITIS — wajib dipertahankan konsisten di SQL & dispatcher)

1. **`personalia.offwork.offworktype`** (Class inheritance classifier di `personalia.mdt`):
   - `'R'` → `OffWorkRegular` (Cuti Tahunan / Cuti Besar; 24 baris di dev)
   - `'P'` → `OffWorkPermit` (Izin Tidak Masuk Kerja; 2 baris di dev)
   - `'M'` → `OffWorkMaternity` (Cuti Bersalin; 0 baris di dev)
2. **`personalia.offwork.applicationstatus`**:
   - `'B'` → Belum Disetujui (menunggu review)
   - `'S'` → Disetujui (26 baris di dev)
   - `'T'` → Tidak Disetujui / Ditolak (legacy justru hard-delete; versi baru wajib simpan `'T'`)
3. **`personalia.offwork.offworkstatus`**:
   - `'B'` → Belum Berlaku / Belum Diaktifkan (4 baris `'R'` di dev berstatus `S/B`)
   - `'A'` → Aktif (sudah potong plafond & masuk `attendance`; 20 `'R'` + 2 `'P'` di dev berstatus `S/A`)
   - `'K'` → Kadaluarsa (dibatalkan/hangus)
4. **`personalia.offworkplafond.iscutibesar`**:
   - `'T'` → Cuti Tahunan (plafond awal 12 hari, tunjangan `'50'`)
   - `'B'` → Cuti Besar (kelipatan 5 tahun kerja, plafond awal 25 hari, tunjangan `'200'`)
5. **`personalia.offworkregular.isallowancetaken` & `offworkplafond.is{current|previous}allowancetaken`**:
   - `'T'` (Ya) / `'F'` (Tidak)
6. **`personalia.offworkmaternity.maternitytype`**:
   - `'M'` (Melahirkan) / `'K'` (Keguguran)
7. **`personalia.offworkpermit.permitdescription`** (integer `0..8`):
   - `0` Pernikahan Karyawan, `1` Pernikahan Anak, `2` Kematian, `3` Musibah, `4` Istri Melahirkan, `5` Khitanan Anak, `6` Ibadah Haji, **`7` Ibadah Umroh (tidak memotong `offworkplafond`)**, `8` Lainnya.
8. **`personalia.attendance.attendancestatus`** (`eAttendaceStatus`):
   - `'H'` Hadir, `'I'` Izin, `'S'` Sakit, `'A'` Tanpa Keterangan, `'C'` Cuti, `'T'` Tidak Efektif.
9. **`personalia.attendance.arrivalstatus`** (`eArrivalStatus`):
   - `'NO'` Normal, `'TD'` Terlambat Dengan Izin, `'TT'` Terlambat Tanpa Izin.

── TEMUAN KEAMANAN LEGACY (Wajib Ditangani di Implementasi Baru) ──

1. **Menu `fAddAttendance` tanpa `AllowedGroups` & Bypass Role Mapping (`personalia.mnu:285-288`, `fAddAttendance_data.py:18-21`)**:
   - Submenu `Absensi Karyawan` tidak mendeklarasikan `AllowedGroups` (mewarisi parent `ADM;GA;SPVGA`), sementara `fAddAttendance_data.py` mengomentari cek admin dan memperlakukan semua login sebagai self-service (`IsAdmin=0`), namun menolak user yang tidak ada di `logincorporate` (hanya 2 baris di dev). Implementasi baru wajib memisahkan menu/aksi self-service (`STAFF` hanya bisa absen untuk `employee_id` milik session sendiri) vs HR/GA (`ADM`/`GA`/`SPVGA`).
2. **Self-Approval Cuti & Pengubahan Data Saat Approval/Aktivasi (`fViewOffWork_data.py:55-115`, `fAktifOffWork_data.py:63-152`)**:
   - Tidak ada pengecekan `UserApprover != UserInput` maupun `UserProceed != UserInput` — user HR/GA atau pemohon dengan akses menu bisa menyetujui dan mengaktifkan pengajuannya sendiri, bahkan mengubah `IntervalDay`, `OffWorkBegin`, `OffWorkEnd`, dan `IsAllowanceTaken` saat review/aktivasi. Implementasi baru wajib melarang `maker == approver` dan mengunci mutasi saldo cuti agar dihitung/divalidasi server-side.
3. **Tidak Ada Isolasi Cabang (`branchcode`) di Seluruh Modul**:
   - `attendance`, `offwork`, dan `offworkplafond` tidak memiliki kolom `branch_code`; cabang karyawan hanya ada di `personalia.individu.branchcode`. Seluruh query list, review, aktivasi, edit manual, import, dan laporan di legacy membaca seluruh karyawan lintas cabang tanpa filter. Implementasi baru wajib menegakkan `resolve_branch` & `branch_scope` melalui join `personalia.individu.branchcode`.
4. **Upload File Absensi Tidak Aman (`fImportAttendance_data.py:59-60`, `281-344`, `scripts/Kehadiran.py:164-165`)**:
   - File disimpan ke path statis `UserHomeDirectory + 'absensi.xls'` (rawan race condition/overwrite), tanpa batas ukuran, tanpa validasi MIME/magic bytes, dan tahap commit (`ProcessAttendance`) mempercayai langsung daftar baris hasil kirim balik dari packet client (`uipart`) tanpa parsing ulang/validasi server. Implementasi baru wajib memakai `read_upload(file, allowed_ext=EXCEL_EXT)` dan memproses/menyimpan preview token atau re-parse server-side di dalam BFF/API.
5. **Race Condition & Double-Deduction Saldo Cuti (`fAktifOffWork_data.py:76-152`, `fGantiTahunCuti_data.py:38-44`)**:
   - Aktivasi cuti dan pengurangan `offworkplafond` tidak memakai `SELECT ... FOR UPDATE` dan tidak melakukan klaim status atomik (`WHERE offworkstatus='B'`). Double-click dapat memotong saldo cuti dua kali. Selain itu `QryApprovedOffWork_data.py:Aktif` menyediakan jalur shortcut aktivasi tanpa potong saldo sama sekali. `fGantiTahunCuti` memiliki bug `UPDATE` tanpa `WHERE` yang merusak semua saldo.
6. **SQL Injection & OQL Injection**:
   - Semua query (`fAddAttendance_data.py:24,183`, `fEditAttendance_data.py:74`, `fPeragaanAttendance_data.py:75,112,133,145,241`, `fLapRekapAbsensi_data.py:49`, `Qry*OffWork_intr.py`, `fAktifOffWork_data.py:145`) menggunakan string interpolation `%s`. Implementasi baru wajib 100% asyncpg `$1..$n`.
7. **PII & Info Disclosure (`fOffWorkNew_data.py:164`, `*_data.py`)**:
   - `GenerateTarget` mengakses `AccountNo` (rekening bank karyawan), seluruh error mengembalikan `str(sys.exc_info()[1])` mentah, dan query absensi/cuti tidak membatasi kolom PII. Implementasi baru wajib membuang `AccountNo`/`identitynumber` dari response & log, memakai `safe_error(e)`, dan `safe_cell()` pada export Excel.

── KOMPLEKSITAS ────────────────────────────────────────────────

LEVEL:    TINGGI
ALASAN:   16 dialog legacy, inheritance 3 subtype cuti (`R/M/P`), workflow 3-tahap (Submit → Approve/Reject → Activate + potong plafond + generate attendance), parser import Excel + rumus telat/lembur, pemisahan akses self-service (`STAFF`) vs atasan (`supervisorid`) vs HR/GA (`ADM/GA/SPVGA`), serta beberapa bug kritis legacy yang harus diperbaiki.
WORKFLOW: Hybrid (CRUD + Upload Import + Multi-stage Approval/Activation + Laporan Rekap)

── HANDOFF ─────────────────────────────────────────────────────

→ **nuwis-seed-gen**:
  MENU_KEYS (`hr.*`):
  - `hr.attendance.clock` (Absensi Harian — `ADM, GA, SPVGA, STAFF`)
  - `hr.attendance.manual` (Absensi Manual HRD — `ADM, GA, SPVGA`)
  - `hr.attendance.import` (Import Absensi — `ADM, GA, SPVGA`)
  - `hr.attendance.list` (Peragaan Kehadiran — `ADM, GA, SPVGA, STAFF`)
  - `hr.leave.quota` (Plafond & Ganti Tahun Cuti — `ADM, GA, SPVGA`)
  - `hr.leave.request` (Pengajuan Cuti Kerja — `ADM, GA, SPVGA, STAFF`)
  - `hr.leave.review` (Tinjauan Pengajuan Cuti — `ADM, GA, SPVGA`)
  - `hr.leave.activation` (Aktivasi Cuti Kerja — `ADM, GA, SPVGA`)
  - `hr.leave.history` (Riwayat Cuti Kerja — `ADM, GA, SPVGA, STAFF`)
  - `hr.report.attendance-recap` (Laporan Rekapitulasi Absensi — `ADM, GA, SPVGA, QAC`)
  *(Catatan: role `STAFF`, `MGR`, `GM`, `DIR` butuh keputusan O1 di `specs.md` sebelum seed role baru dibuat.)*

→ **nuwis-db-migrator**:
  DWH_VIEWS: `dwh.v_hr_attendance_recap` (agregasi `personalia.attendance` join `employee`, `individu`, `workunit`, `position`, `transaction.branchlocation`)
  MIGRATIONS (`zakat` only):
  - Unique partial/functional index `personalia.attendance(employeeid, CAST(attendancedate AS DATE))` (sudah terverifikasi 0 duplikat di `mziss_laz_dev`)
  - Index/kolom pendukung rejection reason / `updated_at` pada `personalia.offwork` (atau gunakan kolom status `'T'` + catatan penolakan), serta sinkronisasi `seq_attendance` & `seq_offwork` saat insert.

→ **nuwis-python-builder**:
  ENDPOINTS (prefix `/hr`):
  - Attendance: `GET /hr/attendance`, `GET /hr/attendance/my`, `POST /hr/attendance/clock`, `POST /hr/attendance/manual`, `PUT /hr/attendance/{attendance_id}`, `POST /hr/attendance/import/preview`, `POST /hr/attendance/import/commit`, lookups (`employees`, `symbols`, `work-hours`)
  - Leave & Quota: `GET/POST/PUT /hr/leave/quotas`, `POST /hr/leave/quotas/reset-previous`, `POST /hr/leave/quotas/sync-missing`, `POST /hr/leave/quotas/year-rollover`, `GET/POST /hr/leave/requests`, `GET /hr/leave/requests/{id}`, `POST /hr/leave/requests/{id}/review`, `POST /hr/leave/requests/{id}/activate`, `POST /hr/leave/requests/{id}/cancel`
  - Report (`report-api`): `GET /hr/report/attendance-recap`, `GET /hr/report/attendance-recap/export.xlsx`
  DISCRIMINATORS: pertahankan semua discriminator `offworktype` (`'R'|'M'|'P'`), `applicationstatus` (`'B'|'S'|'T'`), `offworkstatus` (`'B'|'A'|'K'`), `iscutibesar` (`'B'|'T'`), `isallowancetaken` (`'T'|'F'`), `maternitytype` (`'M'|'K'`), `permitdescription` (`0..8`), `attendancestatus` (`'H'|'I'|'S'|'A'|'C'|'T'`), `arrivalstatus` (`'NO'|'TD'|'TT'`).

→ **nuwis-ui-builder**:
  PAGES (`apps_zakat/web-vue/src/modules/hr/`):
  - `AttendanceClockView.vue` (self-service absen datang/pulang + ringkasan hari ini)
  - `AttendanceListView.vue` (peragaan detail & rekap absensi, filter tanggal/karyawan/status/cabang, modal manual/edit HRD)
  - `AttendanceImportView.vue` (upload Excel `.xls`/`.xlsx`, preview tabel, commit + ringkasan sukses/gagal)
  - `LeaveQuotaView.vue` (daftar plafond, tambah/edit modal, sync karyawan baru, reset tahun lalu, modal ganti tahun cuti)
  - `LeaveRequestView.vue` (pengajuan cuti 3 tab: Tahunan/Besar, Bersalin, Izin + panel saldo cuti)
  - `LeaveReviewView.vue` (tinjauan pengajuan `B/B` + modal detail Setujui/Tolak dengan alasan)
  - `LeaveActivationView.vue` (aktivasi pengajuan `S/B` + input tgl tunjangan + cek saldo)
  - `LeaveHistoryView.vue` (riwayat cuti `S/A|K` & ditolak `T`, modal detail read-only)
  - `AttendanceRecapReportView.vue` (laporan rekapitulasi absensi — no fetch on mount + Export Excel)

==== END MIGRATION_ANALYSIS ====
