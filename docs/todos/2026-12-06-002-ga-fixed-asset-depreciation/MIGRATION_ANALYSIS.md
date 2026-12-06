# MIGRATION_ANALYSIS — Aset Tetap & Depresiasi (`generalaffair`, Portal Zakat)

```
==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/personalia/ (lintas app ke docs/legacy-apps/core/ untuk posting jurnal GL)
PORTAL:  zakat (mziss_laz / isf_auth_zakat)
SCOPE:   generalaffair — Jenis Asset, List/Registrasi/Edit/Detail Asset, Proses Depresiasi Asset, Laporan Daftar Aset
TANGGAL: 2026-12-06
```

---

## ── FITUR LIST ──────────────────────────────────────────────────

Sumber sitemap: `docs/legacy-apps/personalia/menus/personalia.mnu`, `menus/personalia.py`, dan popup menu `menus/popupmenus/asset/*`.

1. **Jenis Asset** (`Parameter › Jenis Asset`)
   - **ROLES (legacy `AllowedGroups`)**: `ADM;GA;SPVGA`
   - **ROLES (isf-app mapping)**: `ADM`, `GA`, `SPVGA` *(Catatan: di `isf_auth_zakat_dev`, `ADM` dan `ADMIN` sama-sama ada; seed GA eksisting memakai `ADM`, `GA`, `SPVGA` — lihat `seed-menu-manajemen-dokumen.sql`)*
   - **DIALOG**:
     - List: `dialogs/Asset/qFixedAssetType.*` (`OnClick='ShowClick'`)
     - Popup (`menus/popupmenus/asset/FixedAssetType.mnu` + `.py`):
       - `Tambah Data Jenis Asset Tetap` (`opmode='T'`) → `dialogs/Asset/fFixedAssetType.*`
       - `Ubah Data Jenis Asset Tetap` (`opmode='E'`) → `dialogs/Asset/fFixedAssetType.*`
       - `Tampilkan Data Jenis Asset Tetap` (`opmode='V'`) → `dialogs/Asset/fFixedAssetType.*`
     - *(Catatan: popup menu **tidak** membatasi `AllowedGroups` per aksi — semua role yang bisa membuka `qFixedAssetType` melihat Tambah/Ubah/Lihat; tidak ada menu Hapus)*
   - **MENU_KEY_KANDIDAT**: `generalaffair.parameter.asset-type`

2. **List Asset (Daftar, Tambah, Ubah/Penghapusan, Detail)** (`Aset dan Alat Tulis Kantor › List Asset`)
   - **ROLES (legacy `AllowedGroups`)**: `ADM;GA;SPVGA`
   - **ROLES (isf-app mapping)**: `ADM`, `GA`, `SPVGA`
   - **DIALOG**:
     - List: `dialogs/Asset/qFixedAsset.*` (`OnClick='ShowClick'`)
     - Popup (`menus/popupmenus/asset/FixedAsset.mnu` + `.py`):
       - `Tambah Asset` (`opmode='T'`) → `dialogs/Asset/fFixedAsset.*`
       - `Ubah Data Asset` → `dialogs/Asset/fEditFixedAsset.*`
       - `Tampilkan Data Asset` (`opmode='V'`) → `dialogs/Asset/fFixedAssetView.*`
     - *(Catatan: tidak ada aksi Hapus di popup menu; penghapusan aset dilakukan melalui `fEditFixedAsset` dengan mengubah `FixedAssetStatus = '2'` / Dihapuskan)*
   - **MENU_KEY_KANDIDAT**: `generalaffair.asset.list`

3. **Proses Depresiasi Asset** (`Aset dan Alat Tulis Kantor › Proses Depresiasi Asset`)
   - **ROLES (legacy `AllowedGroups`)**: `ADM;GA;SPVGA`
   - **ROLES (isf-app mapping)**: `ADM`, `GA`, `SPVGA`
   - **DIALOG**: `dialogs/Asset/fDepreciation.*` (`OnClick='ShowClick2'`)
   - **MENU_KEY_KANDIDAT**: `generalaffair.asset.depreciation`

4. **Laporan Daftar Aset** (`Laporan › Laporan Daftar Aset`)
   - **ROLES (legacy `AllowedGroups`)**: `ADM;GA;SPVGA` *(Parent menu `Laporan` juga mengizinkan `QAC` pada laporan dokumen/ATK; `fLapAset` sendiri hanya `ADM;GA;SPVGA`)*
   - **ROLES (isf-app mapping)**: `ADM`, `GA`, `SPVGA` *(kandidat + `QAC` untuk konsistensi laporan GA — lihat keputusan terbuka)*
   - **DIALOG**: `dialogs/Laporan/fLapAset.*` (`OnClick='ShowClick2'`)
   - **MENU_KEY_KANDIDAT**: `generalaffair.report.asset-list`

5. **Entri terkait di luar cakupan langsung / referensi legacy lain**:
   - `scripts/BatchProcess/DepreciationAsset.py`: script batch legacy lama (`transaction_code='DEPR'`, `CreateExtTransaction.py`), sudah digantikan oleh `Asset/fDepreciation` (`transaction_code='GT'`, `ExternalTransaction.CreateTransaction`).
   - `scripts/Migration/MigrasiAset.py`, `scripts/Tools/S_GenerateAssetGLInterface.py`, `scripts/Tools/S_GenerateMigrationDepreciation.py`, `sqlscripts/Update Asset.sql`: utilitas migrasi/setup awal (2012–2013), bukan menu runtime.
   - `dialogs/Asset/BCK/`: folder backup lama (diabaikan sesuai instruksi).

---

## ── FORM FIELDS (per dialog) ────────────────────────────────────

### Dialog 1: `dialogs/Asset/qFixedAssetType` (List Jenis Asset)
- **Filter (`uipFilter`)**:
  - `keyword` : `String` (`varchar(20)`) [Optional] — Keywords (`FATypeName LIKE ...`)
- **Kolom Grid (`OQL`: `FixedAssetType [IsDetail='T']`)**:
  - `FATypeId` : `Integer` [Hidden key]
  - `FATypeCode` : `String` — Kode Jenis Asset (`Hidden=true` di `.dfr`)
  - `FATypeName` : `String` — Nama Jenis Asset
  - `FATypeDepreciationTime` : `Integer` — Masa Manfaat (bulan)
  - `LParent.FATypeName as ParentName` : `String` — Grup Asset
- **SECTIONS**: `pFilter`, `qFixedAssetType` (Query grid).

### Dialog 2: `dialogs/Asset/fFixedAssetType` (Tambah / Ubah / Lihat Jenis Asset)
- **UIPart `uipAssetType` (`PClassName='FixedAssetType'`)**:
  - `FATypeName` : `String` (`varchar(100)`, `ecUpperCase`) [Required di `_intr.py`] — Nama Jenis Asset
  - `LParent` (`ParentTypeId` → `FixedAssetType [IsDetail='F']`) : `Integer` [Required di `_intr.py`] — Grup Aset (`1=TANAH`, `4=BANGUNAN`, `5=KENDARAAN`, `6=PERALATAN`)
  - `FATypeDepreciationTime` : `Integer` [Optional, default `0` jika kosong di `CekInput`] — Masa Manfaat (bulan)
- **HIDDEN (tetap dikirim/tersimpan)**:
  - `FATypeId` : `Integer` (PK auto)
  - `FATypeCode` : `String` (`varchar(10)`)
  - `FATypeDescription` : `String` (`varchar(100)`)
  - `GLIContainerId` : `Integer` (FK ke `GLInterfaceContainer`)
  - `mode` : `String` (`'T'|'E'|'V'`)
- **Grid `gGLIMember` (`uipGLIMember`, `GLInterfaceMember`)** — 9 baris tetap (`DefaultGLI` di `fFixedAssetType_data.py:5-14`):
  - `GLIMemberCode` [Hidden, ReadOnly]: `ASSET_T`, `DEPR_T`, `COST_T`, `ASSET_K`, `DEPR_K`, `COST_K_ZA`, `COST_K_IFT`, `COST_K_IFTT`, `COST_K_WA`
  - `Description` [ReadOnly]: Deskripsi GL Interface (mis. `GL ASSET TETAP`, `GL BIAYA PENYUSUTAN ASSET KELOLAAN (ZAKAT)`, dst.)
  - `LAccount.account_code` + `LAccount.account_name` (`transaction.account [Is_Detail='T']`) [Optional saat save, wajib saat depresiasi] — Kode & Nama Account
- **SECTIONS**: `pData`, `gGLIMember` ("List GL Interface"), `pAction`.
- **READ_ONLY**: `Description`, `LAccount.account_name` pada grid; seluruh kontrol disabled pada `mode='V'`.

### Dialog 3: `dialogs/Asset/qFixedAsset` (List Asset)
- **Filter (`uipFilter`)**:
  - `keyword` : `String` (`varchar(20)`) [Optional] — Keywords (`DeprAssetName` atau `DeprAssetRegNumber`)
- **Kolom Grid (`OQL`: `FixedAsset`)**:
  - `DeprAssetName` : `String` — Nama Asset
  - `DeprAssetRegNumber` : `String` — Nomor Register Asset
  - `LFixedAssetType.FATypeName` : `String` — Jenis Asset
- **SECTIONS**: `pFilter`, `qFixedAsset`.

### Dialog 4: `dialogs/Asset/fFixedAsset` (Tambah Asset)
- **UIPart `uipAsset` (`PClassName='FixedAsset'`)**:
  - `DeprAssetRegNumber` : `String` (`varchar(20)`, `ecUpperCase`) [Required di server cek duplikat; bug di `_intr.py:107` tidak me-return error] — Nomor Register (* Dapat menggunakan nomor inventaris)
  - `LFixedAssetType` (`FATypeId` → `FixedAssetType [IsDetail='T']`, lookup `asset@lookupAssetTypeByName`) : `Integer` [Required] — Jenis Asset
  - `DeprAssetName` : `String` (`varchar(100)`, `ecUpperCase`) [Required] — Nama Asset
  - `Model` : `String` (`varchar(100)`, `ecUpperCase`) [Optional] — Model / Merk
  - `FixedAssetCategory` : `String` (`eFixedAssetCategory`: `'T'=Aset Tetap`, `'K'=Aset Kelolaan`, default `'T'`) [Required] — Kategori Asset
  - `FundEntity` : `Integer` (`eFundEntity`: `1=Zakat`, `2=Infaq Terikat`, `3=Infaq Tidak Terikat`, `4=Wakaf`) [Required jika `FixedAssetCategory == 'K'`, disabled jika `'T'`] — Jenis Dana
  - `edDescription` → `Description` : `String` (`varchar(300)`) [Optional] — Deskripsi
  - `RegisterDate` : `Date` (`timestamp`) [Required] — Tgl Perolehan / Pembelian
  - `InitValue` : `Currency/Decimal` (`double/numeric`) [Required, `> 0`] — Nilai Perolehan / Pembelian
  - `IsInsured` : `Boolean/Enum` (`eInsurance`: `'F'=Tidak Berasuransi`, `'T'=Berasuransi`, default `'F'`) [Optional] — Status Asuransi
  - `InsuranceDueDate` : `Date` (`timestamp`) [Required jika `IsInsured == 'T'`] — Tanggal Jatuh Tempo
  - `STNKDueDate` : `Date` (`timestamp`) [Optional; tab `pgVehicle` hanya tampil jika `LParent.FATypeCode == '03'` (Kendaraan)] — Tgl Perpanjangan STNK
- **HIDDEN**: `DeprAssetId`, `Description` (di-sync lewat `edDescription`), `BookValue` (server set `= InitValue`), `mode`.
- **SECTIONS**: `pData` (Data Aset), `pPurchase` (Informasi Perolehan / Pembelian), `pInsurance` (Asuransi), `mpAdditionalInfo` / `pgVehicle` (`pInfoKendaraan`: Data Lain).

### Dialog 5: `dialogs/Asset/fEditFixedAsset` (Ubah / Penghapusan Asset)
- Sama dengan `fFixedAsset`, ditambah section **`pMaintenance` ("Status Aset")**:
  - `FixedAssetStatus` : `String` (`eAssetStatus`: `'1'=Tersedia`, `'2'=Dihapuskan`) [Required] — Status Asset
  - `RetireDate` : `Date` (`timestamp`) [Required jika `FixedAssetStatus == '2'`] — Tanggal Penghapusan
  - `RetireReason` : `String` (`eAssetRetire`: `'1'=Dijual`, `'2'=Dihibahkan`, `'3'=Rusak`, `'4'=Hilang`) [Required jika `FixedAssetStatus == '2'`] — Alasan Penghapusan
  - `RetireDescription` : `String` (`varchar(200)`) [Optional] — Keterangan Penghapusan
- **HIDDEN**: `DeprAssetId`, `Description` (pakai `edDescription`), `BookValue`, `FATypeCode`.
- **SECTIONS**: `pData`, `pPurchase`, `pInsurance`, `mpAdditionalInfo/pgVehicle`, `pMaintenance`, `pAction`.

### Dialog 6: `dialogs/Asset/fFixedAssetView` (Detail Asset + Histori Penyusutan)
- **Tab 1 (`mpData` / "Data")**: semua field `fEditFixedAsset` (ReadOnly) + `BookValue` (tampil di `pPurchase` sebagai `Niliai Buku` *[sic]*).
- **Tab 2 (`mpDepreciation` / "Info Penyusutan")**:
  - Header (`pDepreciation`): `LastDeprDate` (Tanggal Proses Terakhir), `NextDeprDate` (Tanggal Proses Berikut), `DepreciationSequence` (Jumlah Proses), `DepreciationAccumValue` (Akumulasi Penyusutan) — semua ReadOnly.
  - Grid (`gDepreciation`, `AssetDepreciationTransItem`): `DeprPeriode` (Periode), `Description` (Keterangan), `Amount` (Nominal Penyusutan) — urut `DeprPeriode`.

### Dialog 7: `dialogs/Asset/fDepreciation` (Form Depresiasi Aset)
- **Filter (`uipData`)**:
  - `ProcessYear` (`cbProcessYear`) : `Integer` [Required] — Tahun Proses (diisi dari `transaction.accountingyear ORDER BY periode_code`, default `CurrentYear`)
  - Hidden/tidak dipakai di UI aktif: `CurrentYear`, `BranchName`, `LastCloseDate`, `ProcessDate`, `ProcessType` (`D`/`A`), `AssetType` (`T`/`N`), tombol `Export Excel` (`Visible=false`).
- **Ringkasan (`pInfo`, ReadOnly)**:
  - `TotalAsset` : `Integer` — Total Aset
  - `TotalTransaction` : `Integer` — Total Transaksi (item aset-bulan)
  - `TotalAmount` : `Currency/Decimal` — Total Penyusutan/Amortisasi
- **Grid Preview (`gDepreciation` / `uipDepreciation`)**:
  - `DataNo` (`Integer`), `ProcessDate` (`Date` — tanggal 15 tiap bulan), `DepreciableAccountNo` (`DeprAssetRegNumber`), `DepreciableName` (`DeprAssetName`), `ModelDescription` (`Model`), `DepreciableSequence` (`Integer` — Penyusutan ke-), `DepreciableValue` (`Decimal` — Nilai Penyusutan), `DepreciableCategory` (`FATypeName`).
  - Hidden di grid: `FundEntity`, `DepreciableAssetId`.
- **SECTIONS**: `pDepreciation`, `pInfo`, `gDepreciation`, `pAction`.

### Dialog 8: `dialogs/Laporan/fLapAset` (Laporan Asset)
- **Filter (`uipFilter`)**:
  - `LJenisaset` (`FATypeId`, lookup `asset@lookupAssetTypeByName`) : `Integer` [Required jika `IsAllJenis == 'F'`] — Jenis Asset
  - `IsAllJenis` : `Boolean` (`'T'|'F'`, default `'T'`) — Seluruh Jenis Asset
  - `KategoriAset` : `String` (`'A'=Aset Tetap & Aset Kelolaan`, `'T'=Aset Tetap`, `'K'=Aset Kelolaan`, default `'A'`) — KategoriAset
  - `RegisterDateStart` : `Date` [Required jika `IsAllRegisterDate == 'F'`] — Tanggal Register awal
  - `RegisterDateEnd` : `Date` [Required jika `IsAllRegisterDate == 'F'`] — Tanggal Register akhir (`s/d`)
  - `IsAllRegisterDate` : `Boolean` (`'T'|'F'`, default `'T'`) — Seluruh Tanggal Register
- **Grid (`gJenis` / `uipK`)**:
  - `Jenis` (`FATypeName`), `Nomor` (`DeprAssetRegNumber`), `Nama` (`DeprAssetName`), `Kategori` (`T=Aset Tetap`, `K=Aset Kelolaan`), `Model`, `RegisterDate`, `InitValue`, `DeprAccumValue` (`DepreciationAccumValue`), `BookValue`, `FixedAssetStatus` (`1=Tersedia`, `2=Dihapuskan`), `Description`.
- **SECTIONS**: `pFilter`, `gJenis`, `panel2`.

---

## ── UI FLOW ─────────────────────────────────────────────────────

1. **`qFixedAssetType` & `fFixedAssetType`**:
   - **ON OPEN (`qFixedAssetType`)**: `DirectDisplay=true` menampilkan semua `FixedAssetType [IsDetail='T']`. Klik `Filter` → `qFixedAssetType_intr.py:DisplayList` filter `FATypeName LIKE`.
   - **ON OPEN (`fFixedAssetType`)**: `FormSetDataEx` memuat `uipAssetType` (jika `E`/`V`) dan selalu mengisi 9 baris `DefaultGLI` ke `uipGLIMember` beserta `LAccount` dari `GLInterfaceMember`.
   - **ON SAVE (`fFixedAssetType`)**: `CekInput()` cek `LParent.FATypeId` dan `FATypeName` → `CallServerMethod("Simpan", ph)`.

2. **`qFixedAsset`, `fFixedAsset`, `fEditFixedAsset`, `fFixedAssetView`**:
   - **ON OPEN (`qFixedAsset`)**: `DirectDisplay=true` menampilkan semua `FixedAsset`. Klik `Filter` → `qFixedAsset_intr.py:DisplayList`.
   - **ON OPEN (`fFixedAsset`)**: mode `'T'` → default `IsInsured='F'`, `FixedAssetCategory='T'`, `FundEntity` disabled, `InsuranceDueDate` disabled, tab `pgVehicle` dikontrol oleh `LTypeOnExit` (`FATypeCode == '03'`).
   - **ON OPEN (`fEditFixedAsset`)**: `FormSetDataEx` load record + `FATypeCode = FixedAsset.LFixedAssetType.LParent.FATypeCode` → menampilkan/menyembunyikan `pgVehicle`, mengaktifkan/menonaktifkan `FundEntity`, `InsuranceDueDate`, dan `Retire*`.
   - **ON OPEN (`fFixedAssetView`)**: `FormSetDataEx` load `uipAsset` + OQL `AssetDepreciationTransItem` untuk tab `Info Penyusutan`.
   - **ON SAVE**: `CekInput()` → `CallServerMethod("Simpan", ph)`.

3. **`fDepreciation`**:
   - **ON OPEN**: `GetAccountingYear` (`CallServerMethod('GetAccountingYear')`) mengisi dropdown tahun dari `transaction.accountingyear`, default `ProcessYear = CurrentYear`. **Tidak langsung kalkulasi saat mount** — user klik tombol *"Tampilkan Kalkukasi Data Depresiasi/ Amortisasi"* (`bShowClick`).
   - **ON PREVIEW (`bShowClick`)**: `SetDataWithParameters({ProcessYear})` memanggil `fDepreciation_data.py:FormSetDataEx` yang menghitung baris depresiasi yang jatuh tempo (`NextDeprDate <= {ProcessYear}-12-31` dan `<= Now` dan `<= RetireDate` dan `sequence < FATypeDepreciationTime`) khusus `d.branchcode = user_branch`.
   - **ON PROCESS (`ProcessClick`)**: konfirmasi dialog → `CallServerMethod("ProcessDepreciation", packet)` mengirim seluruh grid `uipDepreciation` ke server → pesan "Proses Penyusutan Berhasil".

4. **`fLapAset`**:
   - **ON OPEN**: default `IsAllJenis='T'`, `KategoriAset='A'`, `IsAllRegisterDate='T'`, lalu **langsung memanggil `doShowList()`** saat form dibuka (`fLapAset_intr.py:15`). *(Aturan isf-app #5: halaman laporan TIDAK boleh fetch saat mount; hanya saat klik Tampilkan)*.
   - **ON FILTER (`ProsesClick`)**: validasi `IsAllJenis`/`IdJenis` dan rentang tanggal → `SetDataWithParameters(...)` → `fLapAset_data.py:formSetDataEx`.
   - **ON EXPORT (`CetakClick`)**: `CallServerMethod('Cetak', param)` → `fLapAset_data.py:Cetak` memuat template `tmplaset` via `pyFlexcel`, mengisi sel baris per aset, stream file `.xls`.

*(Catatan: Tidak ada pemanggilan `ExecuteScript` di folder `Asset/` maupun `fLapAset`; seluruh komunikasi server memakai `CallServerMethod` dan `SetDataWithParameters`, serta lookup `asset@lookupAssetTypeByName` dari `script_modules/lookups/asset.py`.)*

---

## ── SAVE LOGIC ──────────────────────────────────────────────────

1. **Jenis Asset**: `dialogs/Asset/fFixedAssetType_data.py → Simpan()`
   - Mode `'T'`: `CreatePObject('FixedAssetType')`; Mode `'E'`: `GetObject('FixedAssetType', FATypeId)`.
   - Set `FATypeCode`, `FATypeName`, `FATypeDescription`, `FATypeDepreciationTime`, `ParentTypeId`, `IsDetail='T'`. *(Catatan: `IsDepreciable` TIDAK diset oleh form ini!)*
   - Jika `GLIContainerId` kosong → `CreatePObject('GLInterfaceContainer')` dan tautkan ke `FixedAssetType.GLIContainerId`.
   - Loop 9 item `uipGLIMember`: upsert `GLInterfaceMember` per `(GLIContainerId, GLIMemberCode)` dengan `AccountCode` dan `AccountName`.

2. **Registrasi Asset**: `dialogs/Asset/fFixedAsset_data.py → Simpan()` + `script_modules/InventoryScp.py → FixedAsset`
   - Cek duplikat: `SELECT count(1) FROM DepreciableAsset WHERE upper(DeprAssetRegNumber) = ... AND DeprAssetType = 'F'`.
   - `CreatePObject('FixedAsset')` → `DepreciableAsset.OnCreate()` mengisi `InputUser`, `InputDate`, `BranchCode = UserInfo[4]`, `DepreciationSequence = 0`, `DepreciationAccumValue = 0.0`, `DeprAssetState = 'A'`; `FixedAsset.OnCreate()` mengisi `FixedAssetStatus = 1`.
   - Set semua atribut; `BookValue = recData.InitValue`; `IsParent = 'F'`; `FundEntity` diset bila `FixedAssetCategory == 'K'`.
   - Jika `LFixedAssetType.isdepreciable == 'F'` → `DeprAssetState = 'N'`.
   - Jika `CheckForDepreciation()` (`DeprAssetState == 'A' and BookValue > 0`) → `SetInitialValue()`:
     - `DepreciationValue = round(InitValue / FATypeDepreciationTime, 2)`
     - `NextDeprDate = EncodeDate(y, m, 15)` (hari ke-15 bulan perolehan)
     - *(BUG legacy di `InventoryScp.py:416-417`)*: `if d > 15: self.LastDeprDate = IncMonth(NextDeprDate, 1)` — salah assign ke `LastDeprDate`, seharusnya `NextDeprDate`!

3. **Ubah / Penghapusan Asset**: `dialogs/Asset/fEditFixedAsset_data.py → Simpan()`
   - Cek duplikat `DeprAssetRegNumber` untuk `DeprAssetType = 'F'` dan `DeprAssetId <> id`.
   - Update field `FixedAsset` dan `DepreciableAsset` langsung (tanpa otorisasi).
   - *(BUG legacy)*: `BookValue` di-comment out (`#oFixedAsset.BookValue`) dan `SetInitialValue()` tidak dipanggil ulang jika `InitValue` atau `FATypeId` berubah; `FundEntity` tidak di-NULL-kan saat kategori berubah `'K' → 'T'`.

4. **Proses Depresiasi & Integrasi GL Lintas App**:
   - **Kalkulasi Preview**: `dialogs/Asset/fDepreciation_data.py → FormSetDataEx()`
     - Ambil `LastCloseDate = AccountingDay[Periode_Status='A'].GetDate() - 1` (nilai ini bahkan tidak dipakai di query/loop!).
     - Query `depreciableasset d JOIN fixedasset f`: `d.deprassetstate = 'A'`, `f.nextdeprdate <= '{ProcessYear}-12-31'`, `d.branchcode = user_branch`, `d.deprassettype = 'F'`, `f.fixedassetstatus = '1'`.
     - Loop bulanan per aset (`IncMonth(NextDeprDate, 1)`): syarat `intNextProcessDate <= ProcessDate`, `<= intRetireDate`, `<= Now`, dan `lastsequence < LifeTime`.
     - Nominal (`InventoryScp.py:333-338`, `GetDepreciationValue`): untuk bulan ke-1..`(LifeTime-1)` = `DepreciationValue`; bulan terakhir (`sequence == LifeTime`) = `InitValue - ((LifeTime - 1) * DepreciationValue)` (penyesuaian pembulatan).
   - **Eksekusi & Posting Jurnal**: `dialogs/Asset/fDepreciation_data.py → ProcessDepreciation()`
     1. `CreatePObject('DepreciationProcessLog')` (`ProcessDate`, `ProcessTime`, `UserId`).
     2. Untuk setiap baris di `params.uipDepreciation`:
        - Validasi `DeprAccount = oAsset.GetDeprAccount()` (`DEPR_T` atau `DEPR_K`) dan `DeprCostAccount = oAsset.GetDeprCostAccount()` (`COST_T` atau `COST_K_ZA/IFT/IFTT/WA` sesuai `FundEntity`).
        - `oAsset.Depreciation(ProcessDate)` (`InventoryScp.py:422-439`): increment `DepreciationSequence`, kurangi `BookValue`, tambah `DepreciationAccumValue`, geser `LastDeprDate = DeprDate` dan `NextDeprDate = IncMonth(DeprDate, 1)`, set `DeprAssetState = 'N'` jika `sequence >= LifeTime` atau `BookValue <= DepreciationValue`.
        - `CreatePObject('AssetDepreciationTransaction')` (menulis ke `personalia.transaction` + `personalia.assettransaction` dengan `InputUser = AuthUser = SecurityContext.UserId`).
        - `CreatePObject('AssetDepreciationTransItem')` (menulis ke `personalia.transactionitem` + `personalia.assettransactionitem`).
        - `oTran.SendTransaction()` (`InventoryScp.py:82-112` & `447-527`) → **MEMANGGIL LINTAS APLIKASI ke `docs/legacy-apps/core/`**:
          - `app.rexecscript('transaction', 'AppInterface/ExternalTransaction.CreateTransaction', ph)` dengan `transaction_code='GT'`, `sender_module='ADM'`, `class_name='INVENTORYTRANSACTION'`, `sender_id=oTran.TransactionId`, serta 2 detail GL:
            - **Debit (`D`)**: `account_no = DeprCostAccount`, `account_type = 'GL'`
            - **Credit (`C`)**: `account_no = DeprAccount`, `account_type = 'GL'`
   - **Alur di dalam `docs/legacy-apps/core/`**:
     1. `core/scripts/AppInterface/ExternalTransaction.py:CreateTransaction` cek `actualDate <= LastCloseDate` (tutup buku dari `transaction.accountingday WHERE periode_status='A'`), ambil/buat `TransactionBatch` (`BatchTag='EXT'`), buat `transaction.transaction` (`transactioncode='GT'`), `transaction.externaltransaction` (`subsystemcode='ADM'`), `transaction.transhistoryofchanges`, lalu `GeneralTransaction()` buat 2 `transaction.transactionitem` (`transactionitemtype='G'`, `parameterjournalid='10'`).
     2. `oTran.AutoApproval()` (`core/script_modules/Transaction.py:561`) → set `authstatus='T'`, `authuser='AUTO APPROVAL'`.
     3. `oTran.CreateJournal()` (`core/script_modules/Transaction.py:615`) → `core/scripts/services/transaction_handler.py:doCreateJournalItem` → `core/script_modules/accountingapi.py:JournalBlock.CreateDirectJournalItems` & `JournalItem.SystemAutoPost`:
        - Lookup `transaction.accountinstance` berdasarkan `(branch_code, currency_code, account_code)`.
        - Insert ke `transaction.journal`, `transaction.journalblock`, dan `transaction.journalitem` (`journalitemstatus='P'`, `userid_posting='SYSTEM'`, `accountinstance_id` terisi).
        - `Journal.CheckBalance()` memastikan total debit = total kredit.
     4. Mengembalikan `core_transactionid` yang disimpan ke `personalia.transaction.core_transactionid`.
     - *(Catatan penting dari pemeriksaan kode `core/` dan DB aktual `mziss_laz_dev`: `ExternalTransaction.CreateTransaction` **tidak** memanggil `dailybalance` rollup — perhitungan `dailybalance` dilakukan oleh batch tutup hari `core/scripts/BP/CloseDay.py` yang saat ini belum dimigrasi di `isf-app`; namun `report-api` Trial Balance (`apps_zakat/report-api/app/modules/finance/reports/service.py:530`) membaca `transaction.journalitem` dengan join `ji.accountinstance_id` untuk tanggal `>= today`.)*

---

## ── SCHEMA DB (Aktual `mziss_laz_dev`, 2026-12-06) ─────────────

Semua tabel berada di schema `personalia` (untuk aset) dan schema `transaction` (untuk COA & jurnal live). Schema `accounting.journal` hanya berisi 6 baris (tidak aktif); jurnal aktif ada di `transaction.journal` (277.499 baris).

| Tabel | Jumlah Baris | PK / Sequence (`seq_*`) | Kolom Kunci & Tipe Aktual |
|---|---|---|---|
| `personalia.fixedassettype` | 23 | `fatypeid` (`seq_fixedassettype` = 26 = MAX) | `fatypeid` int4, `fatypecode` varchar(10), `fatypename` varchar(100), `fatypedescription` varchar(100), `parenttypeid` int4, `isdetail` varchar(1), `isdepreciable` varchar(1), `fatypedepreciationtime` int4, `glicontainerid` int4 |
| `personalia.glinterfacecontainer` | 19 | `glicontainerid` (`seq_glinterfacecontainer` = 21 = MAX) | `glicontainerid` int4, `glicontainercode` varchar(30), `glicontainername` varchar(50) |
| `personalia.glinterfacemember` | 171 (9×19) | `glimemberid` (`seq_glinterfacemember` = 279 = MAX) | `glimemberid` int4, `glicontainerid` int4, `glimembercode` varchar(20), `description` varchar(100), `accountcode` varchar(20), `accountname` varchar(100) |
| `personalia.depreciableasset` | 187 | `deprassetid` (`seq_depreciableasset` = 231 = MAX) | `deprassetid` int4, `deprassetregnumber` varchar(20), `registerdate` timestamp, `inputdate` timestamp, `inputuser` varchar(50), `deprassettype` varchar(1), `deprassetname` varchar(100), `branchcode` varchar(5), `depreciationsequence` int4, `deprassetstate` varchar(1), `depreciationaccumvalue` numeric |
| `personalia.fixedasset` | 187 | `deprassetid` (1:1 dgn `depreciableasset`) | `deprassetid` int4, `isparent` varchar(1), `parentid` int4, `fatypeid` int4, `bookvalue` numeric, `initvalue` numeric, `depreciationvalue` numeric, `model` varchar(100), `description` varchar, `lastdeprdate` timestamp, `nextdeprdate` timestamp, `isinsured` varchar(1), `insuranceduedate` timestamp, `stnkduedate` timestamp, `fixedassetcategory` varchar(1), `fundentity` int4, `fixedassetstatus` varchar(1), `retiredate` timestamp, `retirereason` varchar(1), `retiredescription` varchar(200) |
| `personalia.depreciationprocesslog` | 33 | `processid` (`seq_depreciationprocesslog` = 133 = MAX) | `processid` int4, `processdate` timestamp, `userid` varchar(100), `processtime` timestamp |
| `personalia.transaction` | 6.942 | `transactionid` (`seq_transaction` = 25199 = MAX) | `transactionid` int4, `transactiondate` timestamp, `inputdate` timestamp, `editdate` timestamp, `inputuser` varchar(30), `edituser` varchar(30), `transactiontype` varchar(1), `transactionno` varchar(30), `description` varchar(200), `referencenumber` varchar(30), `branchcode` varchar(10), `core_transactionid` int4, `authuser` varchar(50), `authdate` timestamp |
| `personalia.assettransaction` | 6.891 | `transactionid` (1:1) | `transactionid` int4, `assettranstype` varchar(1), `processid` int4 |
| `personalia.transactionitem` | 7.086 | `transactionitemid` (`seq_transactionitem` = 25443 = MAX) | `transactionitemid` int4, `transactionid` int4, `transactionitemtype` varchar(1), `branchcode` varchar(10), `description` varchar(200), `amount` numeric |
| `personalia.assettransactionitem` | 6.891 | `transactionitemid` (1:1) | `transactionitemid` int4, `deprassetid` int4, `assettransitemtype` varchar(1), `deprcostaccount` varchar(20), `depraccount` varchar(20), `deprperiode` timestamp, `deprsequence` int4 |

- **Relasi & Kondisi Data Dev**:
  - Tidak ada Foreign Key constraint di Postgres (`pg_constraint` = 0 referencing rows ke `fixedasset`/`depreciableasset`/`fixedassettype`); semua relasi ditegakkan di aplikasi.
  - Seluruh 187 baris `depreciableasset` di dev ber-`branchcode = '001'` (dari 5 cabang di `transaction.branchlocation`: `001`–`005`; tabel `personalia.branch` kosong `0` baris).
  - Dari 187 aset: 72 aktif (`deprassetstate='A'` & `fixedassetstatus='1'`), 70 jatuh tempo depresiasi `<= 2026-12-31`, 35 dihapuskan (`fixedassetstatus='2'`), 0 memiliki `parentid` / `isparent='T'`.
  - Dari 6.891 baris `assettransaction`: 6.865 memiliki `core_transactionid` (26 baris tanpa `core_transactionid` adalah saldo migrasi 2012-12-31); periode 2024–2025 (1.402 baris) cocok 1:1 dengan `transaction.transaction` (`transactioncode='GT'`, `isposted='T'`, `authstatus='T'`).
  - `transaction.account`: 435 COA (368 `is_detail='T'`). `transaction.accountinstance`: 1.845 baris; seluruh 10 akun GL depresiasi standar (`120201-120203`, `120401-120403`, `510121`, `520106`, `520206`, `530701`) sudah punya `accountinstance_id` di seluruh 5 cabang (`001`–`005`).
  - **Anomali data dev yang ditemukan**:
    1. `personalia.fixedassettype` id 21–26 memiliki `isdepreciable = NULL` (id 24 `MODEM` punya `fatypedepreciationtime = 0`).
    2. `personalia.glinterfacemember`: `COST_K_WA` diisi literal `'NA'` pada sebagian besar jenis aset (bukan kode akun valid di `transaction.account`); `ASSET_T` kosong pada 6 container; `COST_T`/`DEPR_T`/`DEPR_K` kosong pada jenis tanah (`8`, `9`) dan beberapa container lain.
    3. Beberapa baris `fixedasset` memiliki `fundentity = 0` atau kategori `'T'` dengan `fundentity` non-null, serta gejala bug `lastdeprdate > nextdeprdate` saat `depreciationsequence = 0` (contoh `deprassetid` 217, 221, 224).
    4. `transaction.accountingday` aktif di dev = `2026-01-01` (`periode_status='A'`); `transaction.accountingyear` aktif = `2026` (`2025` berstatus `'C'`, `2027`–`2028` `'O'`).

---

## ── DISCRIMINATORS ──────────────────────────────────────────────

*(KRITIS — wajib dipertahankan saat implementasi di `api-python` dan `report-api`)*

1. `personalia.fixedassettype.isdetail`:
   - `'F'` = Grup Asset induk (`1=TANAH`, `4=BANGUNAN`, `5=KENDARAAN`, `6=PERALATAN`; `fatypecode='03'` menampilkan tab STNK kendaraan).
   - `'T'` = Jenis Asset detail (dipilih pada transaksi aset & daftar Jenis Asset).
2. `personalia.fixedassettype.isdepreciable`:
   - `'T'` = disusutkan; `'F'` = tidak disusutkan (mis. Tanah). *Legacy tidak mengisi kolom ini saat create/edit; wajib diisi otomatis/eksplisit (`'T'` bila `fatypedepreciationtime > 0`, `'F'` bila `0`).*
3. `personalia.glinterfacemember.glimembercode` (9 kode tetap):
   - Aset Tetap (`'T'`): `ASSET_T`, `DEPR_T`, `COST_T`
   - Aset Kelolaan (`'K'`): `ASSET_K`, `DEPR_K`, `COST_K_ZA` (Fund 1), `COST_K_IFT` (Fund 2), `COST_K_IFTT` (Fund 3), `COST_K_WA` (Fund 4)
4. `personalia.depreciableasset.deprassettype = 'F'` → membedakan Aset Tetap (`FixedAsset`) dari tipe depreciable lain.
5. `personalia.depreciableasset.deprassetstate`: `'A'` (aktif dapat disusutkan) vs `'N'` (selesai disusutkan / non-depreciable).
6. `personalia.fixedasset.isparent = 'F'`.
7. `personalia.fixedasset.fixedassetcategory`: `'T'` (Aset Tetap) vs `'K'` (Aset Kelolaan — wajib isi `fundentity`).
8. `personalia.fixedasset.fundentity`: `1` (Zakat), `2` (Infaq Terikat), `3` (Infaq Tidak Terikat), `4` (Wakaf).
9. `personalia.fixedasset.fixedassetstatus`: `'1'` (Tersedia) vs `'2'` (Dihapuskan; wajib `retiredate`, `retirereason`).
10. `personalia.fixedasset.retirereason`: `'1'` (Dijual), `'2'` (Dihibahkan), `'3'` (Rusak), `'4'` (Hilang).
11. `personalia.fixedasset.isinsured`: `'T'` (Berasuransi) vs `'F'` (Tidak Berasuransi).
12. `personalia.transaction.transactiontype = 'A'` (Asset Transaction, terpisah dari `'I'` Inventory/ATK).
13. `personalia.assettransaction.assettranstype = 'D'` (Depreciation; `'R'` = Register).
14. `personalia.transactionitem.transactionitemtype = 'A'` & `personalia.assettransactionitem.assettransitemtype = 'D'`.
15. Core posting (`transaction.*`): `transactioncode = 'GT'`, `transactionitemtype = 'G'`, `parameterjournalid = '10'`, `externaltransaction.subsystemcode = 'ADM'`, `journal.journal_type = 'GT'`, `journal.source_app = 'CORE'`, `journal.source_app_class = 'Transaction'`, `journalitem.journalitemstatus = 'P'`.

---

## ── TEMUAN KEAMANAN & BUG LEGACY ────────────────────────────────

1. **Tidak ada filter cabang (`branch_code`) di List/Detail/Edit/Laporan** *(Kritis — Checklist A3/A4/A11, B3)*:
   - `qFixedAsset`, `fEditFixedAsset`, `fFixedAssetView`, dan `fLapAset` tidak memfilter `branchcode` sama sekali — user cabang manapun dapat melihat, mengubah, atau menghapus-statuskan aset cabang lain. Hanya `fDepreciation_data.py:43` yang memfilter `d.branchcode = SecurityContext.GetUserInfo()[4]`.
2. **Tidak ada otorisasi / maker-checker (`otorisasi`) & self-approval depresiasi** *(Kritis — Checklist B6/B7/B13)*:
   - Seluruh mutasi (`fFixedAsset`, `fEditFixedAsset`, `fFixedAssetType`, `fDepreciation`) menulis langsung ke DB.
   - Pada `fDepreciation_data.py:253-254` + `ExternalTransaction.py:226`, user yang sama menyetujui dan langsung memposting jurnal ke GL (`InputUser = AuthUser`, `oTran.AutoApproval()`), tanpa pemisahan maker vs checker (`SPVGA`) dan tanpa cek limit.
3. **Client-trusted payload & tidak ada lock anti double-posting pada depresiasi** *(Kritis — Checklist B8/B12/B15)*:
   - `ProcessDepreciation` (`fDepreciation_data.py:208-269`) mengambil `DepreciableValue`, `ProcessDate`, dan `DepreciableSequence` langsung dari packet yang dikirim client tanpa menghitung ulang dari DB dan tanpa `SELECT ... FOR UPDATE` maupun unique constraint per `(deprassetid, deprperiode)`. Klik paralel dapat memposting jurnal ganda untuk periode yang sama.
4. **Tidak ada pembatasan aksi per role (`AllowedGroups`)** *(Checklist A1/A2)*:
   - Popup `FixedAsset.mnu` dan `FixedAssetType.mnu` tidak mengecek hak Tambah/Ubah vs Lihat; siapa pun yang boleh membuka list dapat menambah atau mengubah aset/mapping GL.
5. **SQL/OQL string interpolation** *(Checklist B1)*:
   - Ditemukan pada `qFixedAssetType_intr.py:16`, `qFixedAsset_intr.py:16`, `fFixedAsset_data.py:31`, `fEditFixedAsset_data.py:31`, `fLapAset_data.py:33-42`.
6. **Bug logic legacy yang TIDAK boleh direplikasi**:
   - `fFixedAsset_intr.py:107`: variabel `IsErr` tidak di-`return`, validasi nomor register kosong lolos di client.
   - `InventoryScp.py:416-417`: `d > 15` mengisi `LastDeprDate` bukan `NextDeprDate`.
   - `InventoryScp.py:411`: `InitValue / LifeTime` tanpa guard `LifeTime <= 0` (`ZeroDivisionError` pada aset non-depreciable atau `FATypeDepreciationTime=0`).
   - `fEditFixedAsset_data.py:49-60`: edit `InitValue`/`FATypeId` tidak memperbarui `BookValue`/`DepreciationValue`, dan ubah `'K' → 'T'` tidak mengosongkan `FundEntity`.
   - `fDepreciation_data.py:26` vs `ExternalTransaction.py:167`: `fDepreciation` menghitung `LastCloseDate` tetapi tidak menolaknya di UI; penolakan tutup buku hanya ada di `core/ExternalTransaction.py:191`.

---

## ── KOMPLEKSITAS ────────────────────────────────────────────────

- **LEVEL**: **TINGGI**
- **ALASAN**: Melibatkan 10 tabel `personalia.*` dengan pewarisan kelas DAF (`DepreciableAsset`/`FixedAsset`, `Transaction`/`AssetTransaction`), mapping 9 akun GL per jenis aset, kalkulasi jadwal penyusutan multi-periode dengan penyesuaian bulan akhir, serta **penulisan transaksi & jurnal akuntansi double-entry lintas aplikasi (`docs/legacy-apps/core/`)** ke `transaction.transaction`, `transaction.transactionitem`, `transaction.journal*`, dan `transaction.accountinstance`. Memerlukan kontrol maker-checker (`otorisasi`), validasi tutup buku, idempotensi, dan penguncian konkurensi (`FOR UPDATE`).
- **WORKFLOW**: **Master + CRUD + Batch Transaction/Approval (`otorisasi`) + Report + Export XLSX**
- **REKOMENDASI MODEL EKSEKUSI**: Gunakan `inherit` / `pro` saat implementasi builder Python (`nuwis-python-builder`) dan security review (`nuwis-security-reviewer`), khususnya pada modul depresiasi + integrasi jurnal GL & otorisasi.

---

## ── HANDOFF ─────────────────────────────────────────────────────

- **→ `nuwis-seed-gen`**:
  - `MENU_KEY`: `generalaffair.parameter.asset-type`, `generalaffair.asset.list`, `generalaffair.asset.depreciation`, `generalaffair.report.asset-list` (+ opsional `generalaffair.approval.asset` untuk gate approver per-entity)
  - `ROLES`: `ADM`, `GA`, `SPVGA` (+ `QAC` untuk laporan sesuai keputusan terbuka; `SPVGA`/`SPVADM` untuk approval)
  - `ENTITY_CONFIG`: baris di `otorisasi.entity_config` jika opsi maker-checker disetujui (`ga_asset_depreciation`, `ga_asset_mutation` atau `ga_asset_retire`).

- **→ `nuwis-db-migrator`**:
  - `DWH_VIEWS`: `infra/db/migrations/dwh/v_ga_fixed_asset.sql` → `dwh.v_ga_fixed_asset` (kolom: `deprasset_id`, `register_number`, `asset_name`, `asset_type_id`, `asset_type_name`, `parent_type_code`, `parent_type_name`, `category`, `fund_entity`, `model`, `register_date`, `init_value`, `depreciation_accum_value`, `book_value`, `status`, `retire_date`, `retire_reason`, `description`, `branch_code`).
  - `MIGRATIONS`: unik index/constraint anti double-depreciation (mis. partial unique index pada `personalia.assettransactionitem (deprassetid, deprperiode) WHERE assettransitemtype = 'D'`, setelah verifikasi kebersihan data existing di dev/prod) + migrasi kolom audit/status bila diperlukan.

- **→ `nuwis-python-builder`**:
  - `ENDPOINTS` (`api-python`, prefix `/api/generalaffair` + `report-api`, prefix `/api/generalaffair/report`):
    - Jenis Aset: `GET/POST/PUT /asset-types`, `GET /asset-types/{id}`, `GET /asset-types/groups`, `GET /asset-types/lookup/coa`
    - Aset Tetap: `GET/POST /assets`, `GET/PUT /assets/{id}`, `GET /assets/depreciation/preview`, `POST /assets/depreciation`, `GET /assets/depreciation/logs`, `GET /assets/accounting-years`
    - Laporan (`report-api`): `GET /report/assets`, `GET /report/assets/export.xlsx`
  - `DISCRIMINATORS`: salin lengkap seluruh 15 item pada bagian `DISCRIMINATORS` di atas (`isdetail`, `isdepreciable`, `glimembercode`, `deprassettype='F'`, `deprassetstate`, `isparent='F'`, `fixedassetcategory`, `fundentity`, `fixedassetstatus`, `retirereason`, `isinsured`, `transactiontype='A'`, `assettranstype='D'`, `transactionitemtype='A'`, `assettransitemtype='D'`, `transactioncode='GT'`).

- **→ `nuwis-ui-builder`**:
  - `PAGE_TYPE`: List+Modal/Form (`AssetTypeView.vue`), List (`FixedAssetListView.vue`), Form/Detail Multi-tab (`FixedAssetFormView.vue`, `FixedAssetDetailView.vue`), Batch Process (`AssetDepreciationView.vue`), Report (`AssetReportView.vue`).
  - `FIELDS` & `FILTERS`: sesuai `FORM FIELDS` di atas, memakai komponen `shared/` (`TablePagination` di atas, `DateField`, `AmountInput`, `SearchSelect`, `Select`, `Modal`, `BranchSelect` untuk user `branch_access='all'`).

==== END MIGRATION_ANALYSIS ====
