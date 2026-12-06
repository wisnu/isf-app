==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/personalia/
PORTAL:  zakat (`mziss_laz_dev` / `mziss_laz`, `isf_auth_zakat_dev` / `isf_auth_zakat`)
SCOPE:   Grup 7 — Penggajian (Payroll) & Kesehatan/Reimburse (`hr`)
TANGGAL: 2026-12-06

> **Catatan Model**: Cakupan mencakup **22 dialog/sub-dialog** (12 Penggajian aktif + 10 Kesehatan/Reimburse *orphaned*), 6 backend scripts, formula engine penggajian (`ParameterHitunganGaji.py:Rumus` memakai `eval()`), 2 generator laporan Excel/slip gaji, otorisasi parameter `HR005`–`HR011`, serta validasi saldo plafond kesehatan (`HealthPlafond` ↔ `ReimbursementRealization`). Kompleksitas **TINGGI** — rekomendasi model implementasi & security review: `inherit` / `pro`.
> **Catatan Role Aktual di DB**: Di `mziss_laz_dev` (`enterprise.peran`) dan `isf_auth_zakat_dev` (`isf_auth.role_menu_permission`), role yang tersedia adalah 15 role: `ACC`, `ADM`, `ADMIN`, `DIST`, `GA`, `KEU`, `MIGRASI`, `PHP`, `QAC`, `SPVACC`, `SPVADM`, `SPVDIST`, `SPVGA`, `SPVKEU`, `SPVPHP`. Role legacy `MGR`, `GM`, `DIR`, `STAFF`, `ADMPER`, `HRD` **belum ada** di `enterprise.peran` / `isf_auth` (**AMBIGU** — butuh keputusan pemetaan).
> **Status Kesehatan & Reimburse**: Seluruh menu Kesehatan/Reimburse **telah dihapus (*orphaned*)** dari menu aktif `menus/personalia.mnu`, tetapi pernah aktif di `menus/Backup/personalia.mnu` (kecuali master `HealthReimbursement` yang bahkan tidak tercantum di `Backup/personalia.mnu`), dan masih memiliki seluruh file dialog/popup/script serta 3 tabel DB.

── FITUR LIST ──────────────────────────────────────────────────

### A. Penggajian — Parameter & Skema (Aktif di `menus/personalia.mnu`)

1. **Grup Parameter Komponen Gaji & Tunjangan** (`Parameter › Komponen Gaji & Tunjangan › Grup Parameter...`)
   - **Peragaan**: `AllowedGroups='ADM;GA;SPVGA;SPVADM'` → `ADM, GA, SPVGA, SPVADM` (`dialogs/karyawan/fPeragaanGrupParameter.*`)
   - **Tambah**: `AllowedGroups='ADM'` (`HR005`, approver `SPVGA`) → `ADM` (`dialogs/karyawan/fAddSalaryItemParameterGroup.*`)
   - **Popup `pMnuGrupParameter.mnu`**: `Tambah...`, `Ubah..` (`fEditSalaryItemParameterGroup`, `HR006`, approver `SPVGA`), `Hapus` (`fDeleteSalaryItemParameterGroup`, `HR007`, approver `SPVGA`) — **TIDAK punya `AllowedGroups`** di popup!
   - `MENU_KEY_KANDIDAT`: `hr.payroll.parameter-groups`

2. **Item Komponen Gaji & Tunjangan** (`Parameter › Komponen Gaji & Tunjangan › Item Komponen...`)
   - **Peragaan**: `AllowedGroups='ADM;GA;SPVGA;SPVADM'` → `ADM, GA, SPVGA, SPVADM` (`dialogs/karyawan/fPeragaanItemParameter.*`)
   - **Tambah**: `AllowedGroups='ADM'` (`HR008`, approver `SPVGA`) → `ADM` (`dialogs/karyawan/fAddSalaryItemParameter.*`)
   - **Popup `pMnuItemParameter.mnu`**: `Tambah...`, `Ubah..` (`fEditSalaryItemParameter`, `HR009`), `Hapus..` (`fDeleteSalaryItemParameter`, `HR010`), `Aktifkan..`, `NonAktifkan` — **TIDAK punya `AllowedGroups`** di popup; tombol `Aktifkan/NonAktifkan` & `DeleteClick2` langsung memutasi DB tanpa `otorisasi`!
   - `MENU_KEY_KANDIDAT`: `hr.payroll.parameters`

3. **Rencana Gaji & Tunjangan** (`Parameter › Komponen Gaji & Tunjangan › Rencana Gaji & Tunjangan`)
   - **Peragaan**: `AllowedGroups='ADM;GA;SPVGA;SPVADM'` → `ADM, GA, SPVGA, SPVADM` (`dialogs/karyawan/fPeragaanSalaryScheme.*`)
   - **Tambah**: `AllowedGroups='ADM'` (`HR011`, approver `SPVGA`) → `ADM` (`dialogs/karyawan/fAddSalaryScheme.*`)
   - **Popup `pMnuRencanaGaji.mnu`**: `Tambah...`, `Ubah..` (`fEditSalaryScheme`), `Lihat..` (`fViewSalaryScheme`), `Hapus..`, `Aktifkan..`, `NonAktifkan` — **TIDAK punya `AllowedGroups`**; `Edit`, `Hapus`, `Aktifkan`, `NonAktifkan` memutasi DB langsung tanpa `otorisasi`!
   - `MENU_KEY_KANDIDAT`: `hr.payroll.schemes`

4. **Variable Penggajian** (`Parameter › Komponen Gaji & Tunjangan › Variable Penggajian`)
   - **Peragaan**: `AllowedGroups='ADM;GA;SPVGA;SPVADM'` (`dialogs/parameter/fPeragaanBaseSalary.*`, filter `ParameterGlobal[tipe_parameter='G']`)
   - **Popup `pMnuGajiPokok.mnu`**: `Tambah...` (`fAddParamGajiPokok`), `Ubah..` (`fEditParamGajiPokok`) — **TIDAK punya `AllowedGroups`** dan tanpa `otorisasi`! (`DeleteClick` ada di `.py` tapi tidak dipetakan di `.mnu`).
   - `MENU_KEY_KANDIDAT`: `hr.payroll.variables`

### B. Penggajian — Transaksi & Laporan (Aktif di `menus/personalia.mnu`)

5. **Buat Slip Gaji** (`Karyawan › Penggajian › Buat Slip Gaji`)
   - **ROLES_LEGACY**: `ADM;SPVKEU;SPVGA` → `ADM, SPVKEU, SPVGA`
   - **DIALOG**: `dialogs/karyawan/fAddSalaryHistory.*` (+ `scripts/Penggajian.py`, `scripts/ParameterHitunganGaji.py`, `scripts/CetakSlip.py`)
   - **MENU_KEY_KANDIDAT**: `hr.payroll.slips` (aksi `tambah`)

6. **Riwayat Penggajian & Edit/Cetak Slip** (`Karyawan › Penggajian › Riwayat Penggajian`)
   - **ROLES_LEGACY**: `ADM;SPVKEU;SPVGA` di `personalia.mnu`; di `pMnuRiwayatGaji.mnu` justru `GA;SPVGA` (`ADM` & `SPVKEU` tidak tercantum di popup!); di `menus/Backup/personalia.mnu` pernah membuka `MGR;GM;DIR;STAFF` (di `fPeragaanSalaryHistory_intr.py:20-24`, filter pembatasan role di-comment-out!); tab read-only juga ada di `fViewPersonalEmployee2` via `pMnuHG.mnu` (**tanpa `AllowedGroups`**).
   - **DIALOG**: `dialogs/karyawan/fPeragaanSalaryHistory.*` + `pMnuRiwayatGaji.*` / `pMnuHG.*` → `fAddSalaryHistory.*`, `fEditSalaryHistory2.*`, `fViewSalaryHistory2.*`
   - **MENU_KEY_KANDIDAT**: `hr.payroll.slips` (`view, detail, edit`)

7. **Buat Rekap Gaji / Laporan Rekap Gaji Karyawan**
   - Muncul di **2 lokasi** di `menus/personalia.mnu` menunjuk dialog yang sama (`karyawan/fRekapGajiNew`):
     - `Karyawan › Penggajian › Buat Rekap Gaji`: `AllowedGroups='ADM;SPVKEU;SPVGA'`
     - `Laporan › Laporan Rekap Gaji Karyawan`: `AllowedGroups='ADM;GA;SPVGA'`
   - **DIALOG**: `dialogs/karyawan/fRekapGajiNew.*` (template `templates/RekapGaji.xls`)
   - **MENU_KEY_KANDIDAT**: `hr.report.payroll-recap` (`ADM, GA, SPVGA, SPVKEU`)

### C. Kesehatan & Reimburse (*ORPHANED* dari `menus/personalia.mnu`)

8. **Master Tunjangan Kesehatan** *(Orphaned — tidak ada di `personalia.mnu` maupun `Backup/personalia.mnu`)*
   - **ROLES_LEGACY**: Tidak ada di `.mnu`; popup `pMnuQTunjKesehatan.mnu` **tanpa `AllowedGroups`**
   - **DIALOG**: `dialogs/master/fPergaanTunjanganKesehatan.*`, `fAddTunjKesehatan.*`, `fEditTunjKesehatan.*`
   - **MENU_KEY_KANDIDAT**: `hr.health-reimbursement.allowances` (bila diaktifkan kembali)

9. **Plafond Kesehatan & Ganti Tahun** *(Orphaned — ada di `Backup/personalia.mnu`, dihapus dari `personalia.mnu`)*
   - **ROLES_LEGACY (Backup `.mnu`)**: Peragaan `ADM;GA;SPVGA;MGR;GM;DIR;STAFF;KEU`; Ganti Tahun `ADM;GA;SPVGA;KEU`; popup `pMnuPlafondKesehatan.mnu` memakai kode legacy `ADM;ADMPER;HRD` (**AMBIGU**) & `MGR;GM;DIR;STAFF`
   - **DIALOG**: `dialogs/parameter/QryPlafondKesehatan.*`, `fAddPlafondKesehatan.*`, `fPeragaanPlafondKesehatan.*`, `fGantiTahunKesehatan.*` (+ `scripts/PlafondKesehatan.py`); `pMnuPlafondKesehatan.py:EditClick` merujuk `parameter/fEditPlafondKesehatan` yang **file-nya tidak ada**!
   - **MENU_KEY_KANDIDAT**: `hr.health-reimbursement.plafonds`

10. **Reimburse Kesehatan & Otorisasi** *(Orphaned — ada di `Backup/personalia.mnu`, dihapus dari `personalia.mnu`)*
    - **ROLES_LEGACY (Backup `.mnu`)**: Permohonan/Otorisasi `ADM;GA;SPVGA;KEU`; Riwayat `ADM;GA;SPVGA;MGR;GM;DIR;STAFF;KEU`; popup `pMnuReimburse.mnu` & `MnuOtorReimburse.mnu` memakai `ADM;ADMPER;HRD` (**AMBIGU**)
    - **DIALOG**: `dialogs/karyawan/fAddHealthReimburse.*`, `fOtorReimburse.*`, `fPeragaanReimburse.*`, `fEditHealthReimburse.*`, `fPeragaanReimburse2.*` (+ `scripts/Reimburse.py`)
    - **MENU_KEY_KANDIDAT**: `hr.health-reimbursement.claims` & `hr.health-reimbursement.authorization`

── FORM FIELDS (per dialog) ────────────────────────────────────

### 1. `karyawan/fAddSalaryItemParameterGroup` / `fEditSalaryItemParameterGroup` / `fDeleteSalaryItemParameterGroup`
- **Class**: `SalaryItemParameterGroup`
- **FIELDS**:
  - `ParameterGroupId` : `String(20)` [Required, PK] — ID Grup Parameter (`ReadOnly` saat Edit/Delete)
  - `Description` : `String(200)` [Optional] — Keterangan
- **SECTIONS**: `panel1` + `pAction`

### 2. `karyawan/fAddSalaryItemParameter` / `fEditSalaryItemParameter` / `fDeleteSalaryItemParameter`
- **Class**: `SalaryItemParameter`
- **FIELDS**:
  - `LParameterGroup` (`ParameterGroupId`) : `String(20)` [Required, Lookup `SalaryItemParameterGroup`] — Group Parameter
  - `ParameterName` : `String(100)` [Required] — Nama Parameter
  - `Description` : `String(200)` [Required secara fungsional] — Keterangan (`* M=Masukan, P=Potongan, M;P = Masukan dan Potongan`)
  - `SalaryItemTypeDefault` : `String(1)` [Optional, Enum `eSalaryItemType`: `F=Fixed`, `P=Percentage`, `R=Formula`] — Tipe Item Gaji Default
  - `ItemValueDefault` : `Currency/Double` [Optional] — Nilai Item Default
  - `SalaryItemPeriod` : `String(1)` [Optional, Enum `eSalaryItemPeriod`: `H=Harian`, `B=Bulanan`, `I=Insidental`] — Periode Item
  - `FormulaDefault` : `String(100)` [Optional] — Rumus Default
  - `IsActive` : `String(1)` [Required, Enum `FTBoolean`: `T`/`F`] — Apakah Aktif??
- **SECTIONS**: `ItemParameterGaji` + `pAction` + `panel1` (catatan variabel rumus)

### 3. `karyawan/fAddSalaryScheme` / `fEditSalaryScheme` / `fViewSalaryScheme`
- **Master `uipScheme`** (`SalaryScheme`):
  - `SalarySchemeName` : `String(50)` [Required] — Nama Rencana Gaji
  - `LPosition` (`PositionId`) : `String(50)` [Required, Lookup `Position`; `Enabled=false` saat Edit] — Jabatan
  - `IsActive` : `String(1)` [Required, `T`/`F`] — Apakah Aktif
- **Grid `uipItem`/`uipGrid`** (`SalaryItemScheme`):
  - `SalaryItemSchemeId` : `Integer` [Hidden saat Edit]
  - `SalaryItemSchemeName` : `String(50)` — Nama Item
  - `Description` : `String(200)` — Keterangan (`M`/`P`/`M;P`)
  - `SalaryItemType` : `String(1)` (`F`/`P`/`R`) — Tipe Item
  - `ItemValue` : `Double` — Nilai Item
  - `Formula` : `String(100)` — Formula / Rumus
  - `IsActive` : `String(1)` (`T=true`/`F=false`) — Pilih

### 4. `parameter/fAddParamGajiPokok` / `fEditParamGajiPokok` (`ParameterGlobal`)
- **FIELDS**:
  - `kode_parameter` : `String(10)` [Required, PK] — Kode (`ReadOnly` saat Edit)
  - `nilai_parameter` : `Double` [Required] — Nilai Gaji Pokok / Variabel
  - `deskripsi` : `String(60)` [Optional] — Keterangan
- **HIDDEN / HARDCODED**: `tipe_parameter = 'G'` (discriminator untuk variabel penggajian di `ParameterGlobal`).

### 5. `karyawan/fAddSalaryHistory` / `fEditSalaryHistory2` / `fViewSalaryHistory2`
- **Master `uipart`** (`SalaryHistory`):
  - `LEmployee` (`EmployeeId`) : `String(20)` [Required, Lookup `Employee[IsActive='T']`; `Enabled=false` saat Edit/View] — Pilih Karyawan
  - `Position` : `String(50)` [ReadOnly, auto-fill `LEmployee.PositionId`] — Jabatan
  - `WorkUnit` : `String(50)` [ReadOnly, auto-fill `LEmployee.WorkUnitId`] — Unit Kerja
  - `MonthPeriod` : `Integer` [Required, Enum `eMonthPeriod` 1..12; `Enabled=false` saat Edit/View] — Periode Bulan
  - `YearPeriod` : `String(4)` [Required; `ReadOnly=true` saat Edit/View] — Tahun
  - `LSalaryScheme` (`SalarySchemeId`) : `Integer` [Required, Lookup `SalaryScheme[PositionId=:Position and IsActive='T']`; `Enabled=false` saat Edit/View] — Rencana Gaji
  - `SalaryValue` : `Double` [Auto-computed `totalgaji - totalpotongan`, namun di `fAddSalaryHistory.dfr` **tidak `ReadOnly`**!] — Total Gaji
  - `Description` : `String(200)` [Optional] — Keterangan
- **HIDDEN (`uipart`)**: `EmpID`, `tipe`, `bulan`, `tahun` (di `fAddSalaryHistory`). `SalaryReceivedDate` diset server `int(config.Now())` saat simpan.
- **Tab `Pendapatan` (`uipScheme`)**: `Nomor`, `SalaryItemSchemeName`, `ItemValue` (editable!), `IsActive` (`T`/`F`), `SalaryItemSchemeId` [Hidden], `Description` [Hidden], `SalaryItemId` [Hidden].
- **Tab `Potongan` (`uiPotongan`)**: `Nomor`, `NamaItem`, `Nilai` (editable!), `IsActive` [Hidden], `SalaryItemSchemeId` [Hidden], `Description` [Hidden], `SalaryItemId` [Hidden].

### 6. `karyawan/fRekapGajiNew`
- **Filter `uipart1`**: `Bulan` (`Integer` 1..12), `Tahun` (`String(4)`), `IsAdmin` (`Integer`, Hidden — tidak pernah diisi di `_data.py`!).
- **Grid `uipart`**: `EmployeeId` [Hidden], `SalaryHistoryId` [Hidden], `SalarySchemeId` [Hidden], `Nama`, `Grade` *(caption UI: `'Unit Kerja'`, diisi `Position.Description`!)*, `GP`, `TKehadiran`, `TKinerja` [Hidden], `TDPLK`, `TJabatan` *(caption UI: `'Uang Makan'`)*, `TPulsa`, `TLembur`, `TJamsostek`, `GajiKotor`, `Zakat` *(caption UI: `'Pot. Dana Pensiun'`)*, `Jamsostek`, `Jml`, `Gaji` *(Gaji Bersih)*.

### 7. Dialog Kesehatan & Reimburse (*Orphaned*)
- **`master/fAddTunjKesehatan` / `fEditTunjKesehatan`** (`HealthReimbursement`): `ReimbursementType` (`RJ`/`RI`), `Rank` (`Integer`), `MaritalStatus` (`TK`/`K0`/`KN`), `ReimbursementValue` (`Double`), `Description` (`String(100)`).
- **`parameter/fAddPlafondKesehatan`** (`HealthPlafond`): `LEmployee` (`EmployeeId`), `CurrentYear` (`String(4)`), `Rank` [ReadOnly], `MaritalStatus` [ReadOnly], `OutPatientPlafond` [ReadOnly], `InPatientPlafond` [ReadOnly], `TotalPlafond` [ReadOnly], `Realization` (`Double`, triggers `onRealisasiExit`), `FinalBalance` [ReadOnly].
- **`parameter/fGantiTahunKesehatan`**: label konfirmasi saja (`Tahun` Hidden, tidak dipakai; tahun diambil dari `currentyear + 1`).
- **`parameter/fPeragaanPlafondKesehatan`**: filter `Bulan`, `Tahun`, `IsAllEmployee`, `LEmployee`; 2 tab hasil (`Realisasi`, `Plafond`) + tombol `Cetak Excel`.
- **`karyawan/fAddHealthReimburse` / `fEditHealthReimburse`** (`ReimbursementRealization`):
  - Panel atas (`uiplafond` ReadOnly): `LEmployee`, `OutPatientPlafond`, `InPatientPlafond`, `TotalPlafond`, `Realization`, `FinalBalance` (Saldo Awal).
  - Panel bawah (`uipart`): `ReimbursementDate` (`Date/Timestamp`), `Nominal` (`Double`, `onExit` mengalikan `0.9`!), `FinalBalance` [ReadOnly], `RealizationValue` [Hidden saat Add, ReadOnly/editable bug saat Edit], `BeginBalance` (tampil saat Edit), `TempNominal` [Hidden], `Jenis` [Hidden].
- **`karyawan/fOtorReimburse`**: filter `TglAwal`, `TglAkhir`, `IsAllEmployee`, `LEmployee`; 2 tab (`Belum Otorisasi` dengan kolom editable `Klaim`: `O=Otorisasi`/`T=Tolak`, `Sudah Otorisasi`).
- **`karyawan/fPeragaanReimburse` & `fPeragaanReimburse2`**: list pengajuan pending (`IsAuthorized='F'`) dan riwayat approved (`IsAuthorized='T'`) + Cetak Excel.

── UI FLOW ─────────────────────────────────────────────────────

- **Parameter Gaji (Group & Item & Scheme Create)**:
  - ON OPEN: `fAddSalaryScheme_data.py:formSetDataEx` memuat semua `SalaryItemParameter WHERE isactive='T'` ke grid `uipItem`.
  - ON SAVE: `CallServerMethod("save")` memanggil `app.rexecscript("enterprise", "api/otorisasi.storeDataPacket")` dengan `kode_entri='HR005'..'HR011'` dan `id_peran='SPVGA'`.
  - Saat Supervisor `SPVGA` menyetujui di `fListOtorisasi`, framework memanggil `authorize(config, parameter, returnpacket)`.
  - **Anomali**: `fEditSalaryScheme`, `fPeragaanSalaryScheme` (`Hapus/Aktif/NonAktif`), `fPeragaanItemParameter` (`hapus/Aktif/NonAktif`), dan `fAddParamGajiPokok`/`fEditParamGajiPokok` langsung memanggil `Simpan`/`Proses` tanpa melalui `otorisasi`.
- **Buat Slip Gaji (`fAddSalaryHistory`)**:
  - ON OPEN: form kosong; user memilih `LEmployee` (`onAfterEmp` auto-fill `Position`, `WorkUnit`, `EmpID`), mengisi `MonthPeriod` & `YearPeriod`, lalu memilih `LSalaryScheme` (terfilter `PositionId = :Position AND IsActive='T'`).
  - `onAfterRencana` → `TampilGaji()` → `ExecuteScript('Penggajian.GetItem', data)` → mengisi tab `Pendapatan` (item mengandung `'M'`) & tab `Potongan` (item mengandung `'P'`, item `'M;P'` masuk keduanya!) serta menghitung `SalaryValue = totalgaji - totalpotongan`.
  - User dapat mengedit nominal item atau centang `IsActive`, lalu klik `&Refresh` (`ExecuteScript('Penggajian.GetRefresh', data)`) atau `&Cetak` (`ExecuteScript('CetakSlip.CetakSlipGaji2', param)`).
  - ON SAVE: `CallServerMethod("Simpan", ph)` langsung menulis ke `SALARYHISTORY`, `SALARYITEMHISTORY`, dan update `EMPLOYEE.SALARYHISTORYID` **tanpa otorisasi**.
- **Rekap Gaji (`fRekapGajiNew`)**:
  - ON OPEN: `formSetDataEx` langsung menjalankan `GenerateData` untuk **bulan & tahun berjalan** (auto-fetch on mount!).
  - `&Proses` memanggil ulang `SetDataWithParameters`; `&Cetak Excel` memanggil `CallServerMethod('CetakRekap', param)` (template `RekapGaji.xls`).
- **Health & Reimbursement (*Orphaned*)**:
  - `QryPlafondKesehatan` → klik kanan `Refresh..` (`RefreshPlafond`) atau `Tambah Plafond..`; tombol `Cetak Plafond` membuka `fPeragaanPlafondKesehatan`.
  - `fAddHealthReimburse`: pilih karyawan → load `HealthPlafond`; keluar field `Nominal` → `onExit` langsung menghitung `nominal = int(float(Nominal)*0.9)` di client!
  - `fOtorReimburse` / `fPeragaanReimburse` → `fEditHealthReimburse`: `Jenis=1` (ubah), `Jenis=2` (otorisasi + update `HealthPlafond`), `Jenis=3` (tolak = hard-delete!).

── SAVE LOGIC & RUMUS KOMPONEN GAJI ─────────────────────────────

### 1. Engine Rumus Penggajian (`scripts/Penggajian.py` & `scripts/ParameterHitunganGaji.py`)
- Entry point: `scripts/Penggajian.py:GetItem` memanggil `ParameterHitunganGaji.py:ParameterPenggajian(config, EmpID, bulan)` lalu loop setiap baris `salaryitemscheme WHERE salaryschemeid=$1 AND isactive='T'`: jika `Formula not in ('', None)` → panggil `ParameterHitunganGaji.py:Rumus(res.Formula, PRList, 0)`, else pakai `res.ItemValue`.
- **Variabel yang dihitung di `ParameterPenggajian` (`ParameterHitunganGaji.py:5-144`)**:
  - `GP`: `Employee.BasicSalary`
  - `bk`: `int((EncodeTgl([tahun, bulan, '10']) - EmployeeEntryDate) / 30)` (bulan kerja pada tgl 10 bulan slip)
  - `tk`: `float(mk / 12)`
  - `mk`: `float(min(bk, 12))` (cap 12 bulan)
  - `HE`: `COUNT(*) FROM attendance WHERE employeeid=$1 AND attendancedate BETWEEN $awal AND $akhir AND attendancestatus='H'`
  - `HTE`: sama dengan `attendancestatus IN ('H','T')`
  - `Rk`: `Employee.Rank or 1`
  - `Rb`: string `'000'` *(substitusi ribuan, mis. `40Rb` → `40000`; label `.dfr` salah tulis `Rp`)*
  - `OT1..OT5`, `OTT`: `SUM(overtime1..5)` & `SUM(totalovertime)` dari `attendance` pada periode bulan slip
  - `UML`: `COUNT(1) FROM attendance WHERE EXTRACT(hour FROM ReturnTime) >= 20 AND employeeid=$1 AND attendancedate BETWEEN ...` (uang makan lembur)
  - `SPK`: `Employee.LIndividu.Marital` (`TK`, `K0`, `KN`)
  - `KS`: `Employee.EmployeeStatus` (`T`, `K`, `M`, `S`)
  - `JBT`: `Employee.PositionId`
  - *Dikomentari/nonaktif di legacy*: `Cuti` (`offworkplafond`), `reimburse` (`reimbursementrealization`), `PLAFOND` (`healthplafond * 0.3` bonus awal tahun jika 0 klaim), `ggros` (`GGros`).
- **Evaluator `Rumus(Rumus, Parameter, Jenis)` (`ParameterHitunganGaji.py:146-218`)**:
  1. Mengganti token variabel (`GP`, `HE`, `mk`, `OT1..5`, `OTT`, `Rb`, `Rk`, `HTE`, `UML`, `SPK`, `JBT`, `KS`, dll.) menjadi placeholder `%(KEY)s`.
  2. Memecah berdasarkan `;` menjadi cabang kondisi `kondisi:ekspresi` (atau ekspresi tunggal jika tanpa `;`).
  3. Untuk setiap cabang: cek operator `=`, `<`, atau `>` dengan substitusi `Parameter` (`% Parameter`); cabang terakhir yang bernilai True menimpa variabel `Formula`. *(Bug `<` dan `>` memanggil `eval()` sebelum perbandingan float!)*.
  4. Jika `Jenis == 0`: mengeksekusi **`Nilai = int(eval(Formula % Parameter))`** → **RCE jika `Formula` dimodifikasi pihak tak berwenang!**
- **Bug di `Penggajian.py:GetRefresh` (`Penggajian.py:80-100`)**:
  - Baris `potongan` yang memiliki `'M'` di `Description` (item `'M;P'`) dilewati saat refresh (`if 'M' not in resp.Description`), dan baris dummy summary `'Jumlah Penghasilan'` dari `uipScheme` hanya mengecualikan `'TOTAL PENDAPATAN'` (berisiko ikut terbawa saat `Add` karena caption-nya `'Jumlah Penghasilan'`, meski tersaring `IsActive == 'T'` saat `Simpan`).

### 2. Simpan & Cetak Slip (`fAddSalaryHistory_data.py`, `fEditSalaryHistory2_data.py`, `scripts/CetakSlip.py`)
- `fAddSalaryHistory_data.py:Simpan`:
  1. `CekHisGaji(EmpId, bulan, tahun)`: cek duplikat `(employeeid, monthperiod, yearperiod)` di `SalaryHistory`.
  2. Insert `SalaryHistory` (`SalaryReceivedDate = int(config.Now())`, `Position`, `WorkUnit`, `MonthPeriod`, `YearPeriod`, `SalarySchemeId`, `SalaryValue`, `Description`).
  3. Loop `uipScheme` (`WHERE IsActive == 'T'`) → insert `SalaryItemHistory`.
  4. Loop `uiPotongan` (`WHERE Description == 'P'` saja! **Item `'M;P'` hanya disimpan 1 baris di `SalaryItemHistory` dari loop `uipScheme`, TIDAK diduplikasi**, lalu saat `Edit`/`View` & `Rekap` dibaca ulang sebagai pendapatan sekaligus potongan).
  5. Update `Employee.SalaryHistoryId = tambah.SalaryHistoryId`.
- `fEditSalaryHistory2_data.py:Simpan`: `oSalaryHistory.Ls_SalaryItemHistory.DeleteAllPObjs()` lalu insert ulang `SalaryItemHistory` dan update `SalaryValue`. (Tidak menyentuh `Employee.SalaryHistoryId`).
- `scripts/CetakSlip.py`:
  - `CetakSlipGaji` (RTF `tplSlipGaji`) tampak tidak dipanggil UI; `fAddSalaryHistory` & `fViewSalaryHistory2` memanggil `CetakSlipGaji2` (Excel `tmpltgaji.xls`).
  - **Bug di `CetakSlipGaji2` (`CetakSlip.py:199-205`)**: `total` dan `potongan` dihitung **di luar loop** hanya menambahkan elemen terakhir (`total += dapat; potongan += nilai`), bukan menjumlah seluruh baris!
  - `GenerateSlip` (`CetakSlip.py:101-107`): referensi ke `HealthPlafond` dikomentari (`RJ=0`, `RI=0`, `SALDO=0`).

### 3. Rekap Gaji (`fRekapGajiNew_data.py`)
- Query `SELECT salaryhistoryid, employeeid FROM salaryhistory WHERE monthperiod=$1 AND yearperiod=$2` (tanpa filter cabang!).
- `ItemGaji(config, HistId)` memetakan nama item **hardcoded** (`Gaji Pokok`, `Tunjangan Kehadiran`, `Jamsostek`, `Dana Pensiun`, `Uang Makan`, `Bantuan Pulsa`, `Upah Lembur`/`*Lembur*`, `Potongan QH`).
- **Bug Kalkulasi Legacy**:
  1. `fRekapGajiNew_data.py:53,55`: `item.Zakat = IG['Potongan QH']` lalu ditimpa `item.Zakat = IG['Dana Pensiun']`.
  2. `fRekapGajiNew_data.py:54,207`: `GajiKotor` ikut menjumlahkan `IG['Potongan QH']` ke penghasilan kotor lalu mengurangkannya di `Jml`.
  3. `CetakRekap` (`fRekapGajiNew_data.py:93-105`): `Jumlah1` dan `JumlahPenghasilan` di Excel lupa memasukkan `IG['Gaji Pokok']`, dan `HE` dihitung dengan pembagi hardcoded `40000` (`IG['Tunjangan Kehadiran']/40000`).
  4. `Setujui(config)` (`fRekapGajiNew_data.py:216-228`): mencari penandatangan secara global (`workunitid IN ('KEU','GM','ADM')`) tanpa filter cabang maupun status aktif karyawan.

### 4. Kesehatan & Reimburse (*Orphaned*)
- `QryPlafondKesehatan_data.py:RefreshPlafond` & `fGantiTahunKesehatan_data.py:Proses`:
  - Membaca karyawan aktif dengan masa kerja `int((Now - EmployeeEntryDate)/91) > 1` (> ~6 bulan).
  - Lookup tarif `HealthReimbursement` by `(Employee.Rank, Employee.LIndividu.Marital)` untuk `'RJ'` & `'RI'`.
  - `fGantiTahunKesehatan` menaikkan `tahun = int(currentyear) + 1` dari record pertama dan me-reset seluruh `HealthPlafond` (`Realization=0`, `FinalBalance=RJ+RI`) **tanpa cek double-rollover**.
- `fAddHealthReimburse_intr.py:onExit` & `fAddHealthReimburse_data.py:Simpan`:
  - **Aturan 90%**: client mengalikan nominal klaim `int(float(Nominal) * 0.9)`, lalu menghitung `FinalBalance = HealthPlafond.FinalBalance - nominal`.
  - Server memeriksa `FinalBalance >= 0`, tidak ada klaim di tanggal `>= ReimbursementDate` (`CekReimburse`), dan tidak ada klaim berstatus `IsAuthorized = 'F'`. Insert ke `ReimbursementRealization` (`IsAuthorized = 'F'`).
- `fEditHealthReimburse_data.py:Simpan` & `fOtorReimburse_data.py:Proses`:
  - Approve (`Jenis=2` atau `Klaim='O'`): set `ReimbursementRealization.IsAuthorized = 'T'` dan update `HealthPlafond.Realization` & `HealthPlafond.FinalBalance` (menimpa dengan snapshot yang dihitung saat form pengajuan — **tanpa `FOR UPDATE`**!).
  - Reject (`Jenis=3` atau `Klaim='T'`): **hard-delete** baris `ReimbursementRealization` (`oPeran.Delete()`).

### 5. Integrasi ke `core/` (`transaction.*`) / General Ledger
- **TIDAK ADA integrasi ke `core/` (`transaction.*`) atau posting jurnal GL.**
- Hasil verifikasi seluruh `docs/legacy-apps/personalia/` dan `docs/legacy-apps/core/`:
  - Tidak ada pemanggilan `CreateJournal`, `transaction.ExternalTransaction`, maupun `INSERT` ke tabel `transaction.*` dari modul Penggajian maupun Kesehatan/Reimburse.
  - Pencarian `ReimburseAmount` di `docs/legacy-apps/core/` (`transaction.cashadvancereturninfo`) adalah fitur pengembalian/reimburse **Uang Muka Kegiatan** (keuangan), bukan klaim kesehatan HR.
  - COA `530101 GAJI PEGAWAI` & `110111 REKENING PENAMPUNGAN GAJI` di `core/` dicatat manual melalui modul transaksi keuangan, terpisah dari `personalia.*`.

── SCHEMA DB AKTUAL (`mziss_laz_dev`, read-only) ────────────────

| Tabel (`personalia.*`) | Baris | PK / Sequence (`last_value` vs `MAX(pk)`) | `id_gen` | Catatan Integritas & Anomali Dev |
|---|---:|---|---|---|
| `salaryitemparametergroup` | 2 | PK `parametergroupid` (`varchar(20)`) | — | `Staff`, `Umum` (tanpa FK) |
| `salaryitemparameter` | 12 | PK `salaryitemparameterid` (`seq=32`, `max=32`) | 19 *(tertinggal)* | Seluruh 12 item milik grup `'Staff'`, `isactive='T'` |
| `salaryscheme` | 1 | PK `salaryschemeid` (`seq=28`, `max=28`) | 11 *(tertinggal)* | 1 skema aktif (`positionid='STAFF'`) |
| `salaryitemscheme` | 12 | PK `salaryitemschemeid` (`seq=342`, `max=342`) | 160 *(tertinggal)* | 12/12 cocok ke `salaryschemeid=28` |
| `salaryhistory` | 97 | PK `salaryhistoryid` (`seq=138`, `max=138`) | 11 *(tertinggal)* | 97/97 valid ke `employee` & `salaryscheme`; **0** duplikat `(employeeid, monthperiod, yearperiod)`; tahun `2013`–`2025`; seluruhnya cabang `'001'` & posisi `'STAFF'` |
| `salaryitemhistory` | 1.163 | PK `salaryitemid` (`seq=1507`, `max=1507`) | 107 *(tertinggal)* | 1.163/1.163 valid ke `salaryitemscheme`, namun **12 baris orphan** terhadap `salaryhistory` (`valid=1.151`) |
| `healthreimbursement` | 9 | PK `(rank, reimbursementtype, maritalstatus)` | — | Tarif grade 2 (`RJ`) dan grade 3 (`RJ`, `RI`) untuk `TK/K0/KN` |
| `healthplafond` | 3 | PK `employeeid` (`varchar(20)`) | — | Seluruhnya `currentyear='2013'`; **3/3 orphan** (tidak cocok ke `employee` aktif/nonaktif saat ini) |
| `reimbursementrealization` | 1 | PK `reimbursementrealizationid` (`seq=162`, `max=161`) | 162 | 1 baris tahun `2013` (`isauthorized='T'`); **1/1 orphan** terhadap `employee` |
| `parameterglobal` | 11 | PK `kode_parameter` (`varchar(10)`) | — | 8 baris `tipe_parameter='G'` (`009050775`, `GP`, `KEHADIRAN`, `LEMBUR`, `Lembur1`, `Lembur19`, `Lembur24`, `Transport`), 2 baris `'H'`, 1 baris kosong (`TPLPATH`) |

- **Konteks pendukung**: `employee` = 49 baris (48 memiliki `basicsalary > 0`, 10 memiliki `salaryhistoryid` terakhir yang valid; seluruh 49 ber-`positionid='STAFF'`); **0 database FK constraint** dan **0 trigger** pada seluruh tabel gaji/kesehatan; `enterprise.otorparameter` mendaftarkan `HR005`–`HR011` (`0` histori approval di `enterprise.otorentrihistori`).

── DISCRIMINATORS ──────────────────────────────────────────────

- `personalia.parameterglobal.tipe_parameter = 'G'` → Variabel penggajian (dipisahkan dari `'H'` jam kerja)
- `personalia.salaryitemparameter.description` & `salaryitemscheme.description` & `salaryitemhistory.description`:
  - `'M'` → Komponen **Masukan** (Pendapatan)
  - `'P'` → Komponen **Potongan**
  - `'M;P'` → Komponen **Masukan sekaligus Potongan** (tampil di kedua tab, disimpan 1 baris di `salaryitemhistory`, dan dijumlah sebagai pendapatan sekaligus potongan)
- `personalia.salaryitemparameter.salaryitemtypedefault` & `salaryitemscheme.salaryitemtype`: `'F'` (Fixed), `'P'` (Percentage), `'R'` (Formula)
- `personalia.salaryitemparameter.salaryitemperiod`: `'H'` (Harian), `'B'` (Bulanan), `'I'` (Insidental)
- `personalia.salaryitemparameter.isactive` & `salaryscheme.isactive` & `salaryitemscheme.isactive`: `'T'` (Aktif) / `'F'` (Nonaktif)
- `personalia.healthreimbursement.reimbursementtype`: `'RJ'` (Rawat Jalan) / `'RI'` (Rawat Inap)
- `personalia.healthreimbursement.maritalstatus`: `'TK'` (Tidak Kawin), `'K0'` (Kawin belum punya anak), `'KN'` (Kawin punya anak)
- `personalia.reimbursementrealization.isauthorized`: `'F'` (Menunggu otorisasi) / `'T'` (Sudah diotorisasi)

── TEMUAN KEAMANAN LEGACY ───────────────────────────────────────

1. **RCE / Arbitrary Code Evaluation (`eval()`) pada Formula Gaji (`B10` — CRITICAL)**: `scripts/ParameterHitunganGaji.py:199,200,207,208,216` menjalankan `eval()` langsung atas string `salaryitemscheme.formula` yang dapat diedit user melalui `fEditSalaryScheme` (tanpa otorisasi!). Wajib diganti AST/parser ekspresi aman di `isf-app`.
2. **Kebocoran PII & Nominal Gaji (`F6/A1/A2` — HIGH)**:
   - `fPeragaanSalaryHistory_intr.py:20-24` men-comment-out pengecekan role `'HRD'`/`'ADM'` sehingga seluruh pemegang menu melihat gaji seluruh karyawan; `pMnuHG.mnu` di detail karyawan tidak punya `AllowedGroups`.
   - `fAddSalaryHistory.dfr` membiarkan `SalaryValue` dapat di-edit manual tanpa read-only/recompute server.
   - Modul kesehatan menampilkan `AccountNo` dan nominal klaim/plafond tanpa filter kepemilikan pada `fPeragaanReimburse`, `QryPlafondKesehatan` (popup `MnuOtorReimburse` / `pMnuReimburse` / `pMnuPlafondKesehatan` memakai role tidak dikenal `ADMPER`/`HRD`), dan `fPeragaanPlafondKesehatan`.
3. **Bypass Otorisasi & Maker-Checker (`B6/B7/B13/B15`)**:
   - `pMnuGrupParameter.mnu`, `pMnuItemParameter.mnu`, `pMnuRencanaGaji.mnu`, `pMnuGajiPokok.mnu`, `pMnuQTunjKesehatan.mnu` tidak memiliki `AllowedGroups`.
   - `HR005`–`HR011` hanya menjaga Create/Edit/Delete Group & Item dan Create Scheme; `fEditSalaryScheme`, `NonAktif`/`Aktif`/`DeleteClick2`, `fAddParamGajiPokok`/`fEditParamGajiPokok`, serta **semua transaksi Slip Gaji (`fAddSalaryHistory`, `fEditSalaryHistory2`)** memutasi DB langsung tanpa otorisasi & tanpa cek `maker != approver`.
   - Di Reimburse Kesehatan (`fOtorReimburse`, `fEditHealthReimburse`), tidak ada cek `maker != approver`, nominal 90% dan `FinalBalance` dihitung di client (`fAddHealthReimburse_intr.py:24-28`), tidak ada `SELECT ... FOR UPDATE` saat memotong `HealthPlafond` (rawan race condition/saldo negatif), dan penolakan melakukan hard-delete (`oPeran.Delete()`).
4. **Tidak Ada Isolasi Cabang (`A3/A4/A11/B3`)**: Seluruh query SQL/OQL `SalaryHistory`, `fRekapGajiNew`, `HealthPlafond`, `ReimbursementRealization` tidak memfilter `individu.branchcode`.
5. **SQL/OQL Injection, Export & Path File Tidak Aman (`B1/B16/F2/F7`)**: Interpolasi string di seluruh query SQL/OQL (`Penggajian.py`, `ParameterHitunganGaji.py`, `fRekapGajiNew_data.py`, `Reimburse.py`, `PlafondKesehatan.py`), write file ke nama statis (`gaji.xls`, `rekapgaji.xls`, `Slip.doc`, `reimburse.xls`, `plafond.xls`), potensi Excel/RTF formula injection, serta error message mengembalikan `str(sys.exc_info()[1])` / `raise` mentah atau menelan exception (`fAddParamGajiPokok_data.py`, `fEditParamGajiPokok_data.py`).

── KOMPLEKSITAS ────────────────────────────────────────────────

LEVEL:    TINGGI
ALASAN:   9 tabel DB (6 Penggajian + 3 Kesehatan) + `parameterglobal`, 22 dialog/sub-dialog, evaluator formula dinamis (wajib parser aman tanpa `eval()`), kalkulasi slip multi-item (`M`, `P`, `M;P`) yang bergantung pada data `attendance` & `employee`, maker-checker sensitif untuk parameter/slip/reimburse, proteksi ketat PII & nominal gaji, serta penentuan nasib sub-modul Kesehatan/Reimburse yang *orphaned*.
WORKFLOW: Custom (Master Parameter & Skema + Kalkulasi Slip Gaji + Rekap/Export + *Conditional* Health Reimbursement Workflow)

── HANDOFF ─────────────────────────────────────────────────────

→ `nuwis-seed-gen`:
  MENU_KEY: `hr.payroll.parameter-groups`, `hr.payroll.parameters`, `hr.payroll.schemes`, `hr.payroll.variables`, `hr.payroll.slips`, `hr.report.payroll-recap` (+ opsional `hr.payroll.approval` bila slip lewat otorisasi, serta `hr.health-reimbursement.*` bila Keputusan Terbuka #1 mengaktifkan modul Kesehatan)
  ROLES:    `ADM`/`ADMIN`, `SPVKEU`, `SPVGA`, `GA`, `SPVADM` (+ `KEU` untuk kesehatan; + `STAFF` read-only own slip bila disetujui)

→ `nuwis-db-migrator`:
  DWH_VIEWS:  `dwh.v_hr_payroll_recap` (`infra/db/migrations/dwh/v_hr_payroll_recap.sql`, wajib `CAST()`, tanpa `::`)
  MIGRATIONS: Index unik `personalia.salaryhistory (employeeid, monthperiod, yearperiod)`, kolom audit/status otorisasi & soft-reject pada `salaryhistory` / `reimbursementrealization` (sesuai keputusan maker-checker), normalisasi `seq_*` (`nextval`) — portal Zakat saja (`mziss_laz`).

→ `nuwis-python-builder`:
  ENDPOINTS: `/hr/payroll/*` (groups, parameters, schemes, variables, slips, calculate-preview, print-data), `/hr/report/payroll-recap` (+ `/export.xlsx` di `report-api`), serta `/hr/health-reimbursement/*` (allowances, plafonds, year-rollover, claims, authorize/reject, export — sesuai keputusan #1).
  DISCRIMINATORS: `parameterglobal.tipe_parameter='G'`, `description IN ('M','P','M;P')`, `salaryitemtype IN ('F','P','R')`, `salaryitemperiod IN ('H','B','I')`, `isactive IN ('T','F')`, `reimbursementtype IN ('RJ','RI')`, `maritalstatus IN ('TK','K0','KN')`, `isauthorized IN ('T','F')`.

→ `nuwis-ui-builder`:
  PAGE_TYPE: Master/Parameter tabs + Slip Form (Pendapatan/Potongan + preview kalkulasi & print HTML aman) + Riwayat List + Laporan Rekap (no fetch on mount) + *(kondisional)* Plafond & Klaim Kesehatan.

==== END MIGRATION_ANALYSIS ====
