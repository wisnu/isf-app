# MIGRATION_ANALYSIS — Inventaris Alat Tulis Kantor (ATK) + 5 Laporan ATK

```
==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/personalia/
PORTAL:  zakat (generalaffair — tidak diterapkan ke wakaf)
SCOPE:   Inventaris Alat Tulis Kantor (ATK): Master Satuan, Master ATK & Stok, 5 Transaksi ATK (Penerimaan, Retur, Pemakaian, Hilang/Rusak, Stock Opname), dan 5 Laporan ATK
TANGGAL: 2026-12-06
```

---

## ── FITUR LIST ──────────────────────────────────────────────────

Sumber sitemap: `docs/legacy-apps/personalia/menus/personalia.mnu` (baris 171–180, 404–489, 540–569), `menus/personalia.py`, serta popup menu di `menus/popupmenus/parameter/` dan `menus/popupmenus/ATK/`.

1. **Parameter › Satuan Unit Alat Tulis Kantor**
   - ROLES: `ADM, GA, SPVGA, SPVADM` (popup `MnuIventoryUnit.mnu`: Tambah/Ubah `ADM, GA`; View `ADM, GA, SPVGA`; Aktifkan/Nonaktifkan `GA, SPVGA`)
   - DIALOG: `dialogs/parameter/QInventoryUnit.*` (`OnClick='ShowClick'`), `dialogs/parameter/fInventoryUnit.*` (via `MnuIventoryUnit.py`)
   - MENU_KEY_KANDIDAT: `generalaffair.parameter.stationery-unit`
   - CATATAN: `menus/popupmenus/parameter/pMnuInventoryUnit.*` adalah dead code rusak (`raise Exception, 'aaaaaaa'`, syntax error kutip ganda).

2. **Parameter › Alat Tulis Kantor** (duplikat di **Aset dan Alat Tulis Kantor › List Alat Tulis Kantor**)
   - ROLES: `ADM, GA, SPVGA, SPVADM` (menu Parameter baris 178) / `ADM, GA, SPVGA` (menu Aset & ATK baris 406)
   - DIALOG: `dialogs/parameter/QATK.*` (`OnClick='ShowClick'`), `dialogs/parameter/fInventory.*` (via `MnuIventory.py`)
   - MENU_KEY_KANDIDAT: `generalaffair.parameter.stationery-item`

3. **Aset dan Alat Tulis Kantor › Penerimaan Alat Tulis Kantor** (List + Input)
   - ROLES: `ADM, GA, SPVGA`
   - DIALOG: `dialogs/ATK/QReceivedATK.*` (`ShowClick`), `dialogs/ATK/fReceivedATK.*` (`InventoryInputClick` / `MnuPenerimaanATK.py`)
   - MENU_KEY_KANDIDAT: `generalaffair.stationery.receipt`

4. **Aset dan Alat Tulis Kantor › Retur Alat Tulis Kantor** (List + Input)
   - ROLES: `ADM, GA, SPVGA`
   - DIALOG: `dialogs/ATK/QReturATK.*` (`ShowClick`), `dialogs/ATK/fReturATK.*` (`InventoryInputClick` / `MnuReturATK.py`)
   - MENU_KEY_KANDIDAT: `generalaffair.stationery.return`

5. **Aset dan Alat Tulis Kantor › Pemakaian Alat Tulis Kantor** (List + Input)
   - ROLES: `ADM, GA, SPVGA`
   - DIALOG: `dialogs/ATK/QUsageATK.*` (`ShowClick`), `dialogs/ATK/fUsageATK.*` (`InventoryInputClick` / `MnuUsageATK.py`)
   - MENU_KEY_KANDIDAT: `generalaffair.stationery.usage`
   - CATATAN: `menus/popupmenus/ATK/MnuPemakaianATK.*` adalah sisa copy-paste `MnuPenerimaanATK` (memanggil `ATK/fReceivedATK`) yang tidak dipakai oleh `QUsageATK.dfr`.

6. **Aset dan Alat Tulis Kantor › Alat Tulis Kantor Hilang/Rusak** (List + Input)
   - ROLES: `ADM, GA, SPVGA`
   - DIALOG: `dialogs/ATK/QDisposeATK.*` (`ShowClick`), `dialogs/ATK/fDisposeATK.*` (`InventoryInputClick` / `MnuRusakATK.py`)
   - MENU_KEY_KANDIDAT: `generalaffair.stationery.disposal`
   - CATATAN: di `personalia.mnu` baris 465, Caption tertulis keliru `'Input Pemakaian Alat Tulis Kantor'`, namun `StringTag='ATK/fDisposeATK'`.

7. **Aset dan Alat Tulis Kantor › Stock Opname Alat Tulis Kantor** (List + Input)
   - ROLES: `ADM, GA, SPVGA`
   - DIALOG: `dialogs/ATK/QStockOpname.*` (`ShowClick`), `dialogs/ATK/fStockOpname.*` (`InventoryInputClick` / `MnuStockOpname.py`)
   - MENU_KEY_KANDIDAT: `generalaffair.stationery.stock-opname`
   - CATATAN: `dialogs/ATK/QStockOpnameATK.*` dan `dialogs/ATK/fStockOpnameATK.*` adalah duplikat yang tidak direferensikan di `.mnu` maupun popup menu.

8. **Laporan › Laporan Daftar Alat Tulis Kantor › Lap.Penerimaan Alat Tulis Kantor**
   - ROLES: `ADM, GA, SPVGA, QAC`
   - DIALOG: `dialogs/Laporan/fLapPernerimaaanATK.*` (`ShowClick`)
   - MENU_KEY_KANDIDAT: `generalaffair.report.stationery-receipt`

9. **Laporan › Laporan Daftar Alat Tulis Kantor › Lap.Retur Alat Tulis Kantor**
   - ROLES: `ADM, GA, SPVGA, QAC`
   - DIALOG: `dialogs/Laporan/fLapReturATK.*` (`ShowClick`)
   - MENU_KEY_KANDIDAT: `generalaffair.report.stationery-return`

10. **Laporan › Laporan Daftar Alat Tulis Kantor › Lap.Pemakaian Alat Tulis Kantor**
    - ROLES: `ADM, GA, SPVGA, QAC`
    - DIALOG: `dialogs/Laporan/fLapUsageATK.*` (`ShowClick`)
    - MENU_KEY_KANDIDAT: `generalaffair.report.stationery-usage`

11. **Laporan › Laporan Daftar Alat Tulis Kantor › Lap.Alat Tulis Kantor Hilang/Rusak**
    - ROLES: `ADM, GA, SPVGA, QAC`
    - DIALOG: `dialogs/Laporan/fLapRusakATK.*` (`ShowClick`)
    - MENU_KEY_KANDIDAT: `generalaffair.report.stationery-disposal`

12. **Laporan › Laporan Daftar Alat Tulis Kantor › Lap Rekap Alat Tulis Kantor**
    - ROLES: `ADM, GA, SPVGA, QAC`
    - DIALOG: `dialogs/Laporan/fLapRekapATK.*` (`ShowFormClick`)
    - MENU_KEY_KANDIDAT: `generalaffair.report.stationery-recap`

> **Catatan Mapping Role:** `ADM` → `ADM` (atau `ADMIN` di sebagian modul baru), `GA`, `SPVGA`, `SPVADM`, dan `QAC` semuanya sudah terdaftar aktif di `isf_auth_zakat_dev` (`isf_auth.role_menu_permission`). `QAC` (Quality Assurance / Audit Compliance) hanya memiliki akses baca pada 5 menu Laporan ATK (sama seperti pola `generalaffair.report.*-document` pada `seed-menu-manajemen-dokumen.sql`).

---

## ── FORM FIELDS (per dialog) ────────────────────────────────────

### 1. Parameter Satuan Unit ATK
- **DIALOG**: `dialogs/parameter/QInventoryUnit.*`
  - FIELDS: `keyword : String [Optional] — Keyword`
  - GRID OQL: `select from InventoryUnit (InvUnitCode, InvUnitName, Status, self)` → kolom `Kode Unit`, `Nama Unit`, `Status`
- **DIALOG**: `dialogs/parameter/fInventoryUnit.*` (`PClassName='InventoryUnit'`)
  - FIELDS:
    - `InvUnitCode : String(10) [Required di CekInput] — Kode Unit`
    - `InvUnitName : String(30) [Required di CekInput] — Nama Unit`
  - HIDDEN: `InvUnitId : Integer`, `pilihan : String(20)`
  - CATATAN: `Status` (`A`/`N`) tidak ada di form edit; diubah lewat popup `Aktifkan`/`NonAktifkan` (`QInventoryUnit_intr.py`).

### 2. Parameter Master ATK
- **DIALOG**: `dialogs/parameter/QATK.*`
  - FIELDS: `keyword : String [Optional] — Keyword`
  - GRID OQL: `select from NormalInventory AS ATK (InvCode, InvName, LInventoryUnit.InvUnitCode AS Satuan, self)`
- **DIALOG**: `dialogs/parameter/fInventory.*` (`PClassName='NormalInventory'`)
  - FIELDS:
    - `InvCode : String(10) [Required di CekInput, UpperCase] — Kode`
    - `InvName : String(100) [Required di CekInput, UpperCase] — Nama ATK`
    - `LInventoryUnit : Link(InventoryUnit) [Optional di UI, FK] — Satuan` (OQL: `select from inventoryunit (InvUnitId, InvUnitCode, InvUnitName, self)`)
  - HIDDEN: `InvId : Integer`, `pilihan : String(20)`

### 3. Penerimaan ATK
- **DIALOG**: `dialogs/ATK/QReceivedATK.*`
  - FILTERS: `BeginDate : Date [Required] — Tanggal Penerimaan`, `EndDate : Date [Required] — s.d`
  - GRID OQL: `InvReceiveTransaction` (`TransactionDate`, `ReceiveBy`, `PONumber`)
- **DIALOG**: `dialogs/ATK/fReceivedATK.*` (`uipTransaction: InvReceiveTransaction`, `uipTransactItem: InvReceiveTransactItem`)
  - HEADER FIELDS (`pData`):
    - `TransactionNo : String(30) [Optional] — No Transaksi`
    - `TransactionDate : Date [Optional] — Tanggal Transaksi`
    - `PONumber : String(50) [Optional] — No Invoice` *(inkonsisten di `.dfr`: `Elements` berlabel `No HP / Tlpn`, `Controls` berlabel `No Invoice`, list `QReceivedATK` berlabel `No Telpn / Hp`)*
    - `ReceiveBy : String(100) [Required di CekInput] — Penerima`
    - `Description : String(200) [Optional] — Keterangan`
    - `BranchCode : String(10)` *(di `UIParts` `Elements` `Hidden=false`, auto-fill di `FormSetDataEx` saat `DatasetCount==0`)*
  - DETAIL GRID (`grid1`):
    - `LInventory.InvId / LInventory.InvName : Link(Inventory)` *(OQL tanpa filter `InvType='N'`)*
    - `Qty : Decimal/Double — Jumlah`
    - `Description : String(200) — Keterangan`
  - HIDDEN: `TransactionId`, `TransactionItemId`, `pilihan`

### 4. Retur ATK (`QReturATK`, `fReturATK`)
- **FILTERS**: `BeginDate`, `EndDate` (`Tanggal Retur`)
- **HEADER**: `BranchCode`, `TransactionNo` *(wajib di `CekInput`, meski pesan error salah tulis `'PENERIMA TIDAK BOLEH KOSONG !!'`)*, `TransactionDate`, `Description`
- **DETAIL GRID**: `LInventory (InvId, InvName)`, `Qty`, `Description`
- **HIDDEN**: `TransactionId`, `pilihan`

### 5. Pemakaian ATK (`QUsageATK`, `fUsageATK`)
- **FILTERS**: `BeginDate`, `EndDate` (`Tanggal Penggunaan`)
- **HEADER**: `BranchCode`, `TransactionNo`, `TransactionDate`, `Description`
- **DETAIL GRID**: `LInventory (InvId, InvName)`, `Qty`, `Description`
- **HIDDEN**: `TransactionId`, `TransactionItemId`, `pilihan` (`CekInput` kosong — selalu return `'N'`)

### 6. ATK Hilang/Rusak (`QDisposeATK`, `fDisposeATK`)
- **FILTERS**: `BeginDate`, `EndDate` (`Tanggal Kehilangan / Rusak`)
- **HEADER**: `BranchCode`, `TransactionNo`, `TransactionDate`, `Description`
- **DETAIL GRID**: `LInventory (InvId, InvName)`, `Qty`, `Description`
- **HIDDEN**: `TransactionId`, `TransactionItemId`, `pilihan` (`CekInput` kosong)

### 7. Stock Opname ATK (`QStockOpname`, `fStockOpname`, serta duplikat `QStockOpnameATK`, `fStockOpnameATK`)
- **FILTERS**: `BeginDate`, `EndDate` (`Tanggal`)
- **HEADER**: `BranchCode`, `TransactionNo`, `TransactionDate`, `Description`
- **DETAIL GRID**: `LInventory (InvId, InvName)`, `Qty` *(jumlah fisik hasil opname)*, `Description`
- **HIDDEN**: `TransactionId`, `TransactionItemId`, `pilihan`, dan di tabel DB disimpan `QtyBefore` (diisi server saat `Simpan`, tidak tampil di grid input/view)

### 8. Lima Dialog Laporan ATK (`dialogs/Laporan/fLap*.svr/.dfr`)
- **4 Laporan Export Langsung** (`fLapPernerimaaanATK`, `fLapReturATK`, `fLapUsageATK`, `fLapRusakATK`):
  - FIELDS: `tglawal : Date [Required] — Tanggal Transaksi`, `tglakhir : Date [Required] — s.d`
  - HIDDEN: `LPenerima : Link(InvReceiveTransaction)` *(tidak terpakai di query SQL)*
  - OUTPUT: Langsung mengunduh `.xls` via `CallServerMethod('GenerateFile', ph)` + `PrintLib.doProcess`. Tidak ada preview grid di UI.
- **1 Laporan dengan Preview Grid + Export** (`fLapRekapATK`):
  - FIELDS (`uipK`): `tglawal : Date [Required]`, `tglakhir : Date [Required]`, `ProcessMessage : String(200) [ReadOnly/Label]`
  - HIDDEN: `LPenerima : Link(InvReceiveTransaction)`
  - GRID (`uipKG`): `NamaATK`, `Satuan`, `StokAwal`, `Penerimaan`, `Retur`, `Pemakaian`, `Hilang`, `StokAkhir` (`InvId` hidden).
  - BUTTONS: `Proses` (`ProsesClick` → `ShowData`) dan `Cetak Laporan` (`PrintLap` → `GenerateFile`).

---

## ── UI FLOW ─────────────────────────────────────────────────────

- **ON OPEN**:
  - `QInventoryUnit` / `QATK`: `DirectDisplay=true` langsung menampilkan seluruh baris tanpa pagination dan tanpa filter cabang/status.
  - `QReceivedATK` / `QReturATK` / `QUsageATK` / `QDisposeATK` / `QStockOpname`: `FormSetDataEx` mengisi `BeginDate = Now`, `EndDate = Now`; OQL awal saat buka form memuat semua data tanpa filter tanggal maupun `BranchCode` (`DirectDisplay=true`), baru terfilter tanggal setelah klik `&Filter` (`DisplayList`).
  - `fReceivedATK` / `fReturATK` / `fUsageATK` / `fDisposeATK` / `fStockOpname`: `FormSetDataEx` saat `DatasetCount == 0` mengisi `BranchCode = config.SecurityContext.GetUserInfo()[4]`. Pada mode `'E'` / `'V'`, memuat header (`uideflist.SetData`) dan detail item lewat raw SQL.
  - `fLapPernerimaaanATK`, `fLapReturATK`, `fLapUsageATK`, `fLapRusakATK`: `FormSetDataEx` mengisi `tglawal = Now`, `tglakhir = Now`.
  - `fLapRekapATK`: `FormSetDataEx` (saat `DatasetCount == 0`) mengisi `tglawal = EncodeDate(y, 1, 1)`, `tglakhir = Now`. `Show()` langsung memanggil `ShowData()` (auto-load pada mount!).
- **ON SAVE / ACTION**:
  - Semua form parameter & transaksi memakai `CallServerMethod('Simpan', ph)` (atau `'simpan'` huruf kecil pada `fInventory_intr.py`), bukan `ExecuteScript`.
  - `QInventoryUnit_intr.py` memanggil `CallServerMethod('Aktif', params)` dan `CallServerMethod('NonAktif', params)`.
  - 5 dialog laporan memanggil `CallServerMethod('GenerateFile', ph)` (dan `fLapRekapATK` juga memanggil `SetDataWithParameters(params)` saat klik `Proses`).

---

## ── SAVE LOGIC ──────────────────────────────────────────────────

### A. Master Satuan Unit (`dialogs/parameter/fInventoryUnit_data.py` & `QInventoryUnit_data.py`)
1. `Simpan(config, parameter, returnpacket)`: `pilihan == 'T'` → `CreatePObject('InventoryUnit')`; `'E'` → `GetObject('InventoryUnit', rec.InvUnitId)`. Set `InvUnitCode`, `InvUnitName`, `Commit()`.
2. `Aktif(config, params, returns)` / `NonAktif(config, params, returns)`: parse `key.split('=')`, pada `NonAktif` cek SQL `SELECT InvUnitId FROM Inventory WHERE InvUnitId=%s` (string interpolation), set `Status='A'` / `'N'`.

### B. Master ATK (`dialogs/parameter/fInventory_data.py` & `script_modules/InventoryScp.py`)
1. **Jalur aktif** `simpan(config, parameter, returnpacket)`:
   - `pilihan == 'E'` → `GetObject('Inventory', rec.InvId)`
   - `pilihan == 'T'` → `CreatePObject('Inventory')` **dan** `CreatePObject('InventoryStock')` dengan `stock.InvId = tambah.InvId`, **`stock.Branch_Code = ...` (BUG typo underscore — kolom di `personalia.mdt` adalah `BranchCode`)**, `stock.Qty = 0.0`.
   - Set `InvCode`, `InvName`, `InvUnitId`, `InvType = 'N'`.
2. **Jalur mati (dead code)** `save(config, params, returns)`: tidak pernah dipanggil `_intr.py`; mengirim paket ke `enterprise:api/otorisasi.storeDataPacket` dengan `kode_entri='HR003'/'HR004'`, `id_peran='SPVGA'`, `nama_tabel='NormalInventory'`.

### C. Transaksi Masuk & Keluar (`fReceivedATK_data.py`, `fReturATK_data.py`, `fUsageATK_data.py`, `fDisposeATK_data.py`, `InventoryScp.py`)
1. `Transaction.OnCreate()` (`InventoryScp.py:47–80`): mengisi `InputDate`, `InputUser`, `BranchCode = UserInfo[4]`, lalu memanggil `GenerateTransactionNo()` menggunakan `customidgenAPI` (`idname='TRANSACTION'`, prefix `"{YYYY}{M}.{BranchCode}"`, suffix 7 digit zero-pad).
2. `Simpan()` di masing-masing `_data.py`:
   - Mode `'T'`: `CreatePObject` (`InvReceiveTransaction` / `InvReturTransaction` / `InvUsageTransaction` / `InvDisposeTransaction`).
   - Mode `'E'`: `GetObject` lalu `oTran.DeleteAllTransactItems()`. `DeleteAllTransactItems()` memanggil `OnDelete()` pada tiap item:
     - `InvReceiveTransactItem.OnDelete()` → `self.LInventoryStock.QtySubstract(self.Qty)` *(melempar error jika stok saat ini sudah terpakai dan `< self.Qty`)*
     - `InvReturTransactItem.OnDelete()`, `InvUsageTransactItem.OnDelete()`, `InvDisposeTransactItem.OnDelete()` → `self.LInventoryStock.QtyAdd(self.Qty)`.
   - Menimpa `oTran.TransactionNo = rec.TransactionNo` (selalu menimpa nomor auto-generated jika kosong/diubah user!), `TransactionDate`, `Description` (+ `PONumber`, `ReceiveBy` untuk Receive).
   - Loop setiap baris `uipTransactItem`:
     - `oInventory = helper.GetObject('Inventory', InvId)`
     - `oInventoryStock = oInventory.GetStock(rec.BranchCode)` → jika belum ada row `(InvId, BranchCode)`, lazy-create `InventoryStock` dengan `Qty = 0.0`.
     - Mutasi stok: `QtyAdd(Qty)` untuk Penerimaan; `QtySubstract(Qty)` untuk Retur/Pemakaian/Hilang-Rusak (gagal jika `qty > self.Qty`, namun **tidak memvalidasi `qty > 0`**).
     - `CreatePObject('Inv*TransactItem')` dengan `TransactionId`, `InvId`, `InvStockId`, `Qty`, `Description`.
   - Tidak ada `CreateJournal()` (modul ATK tidak membuat jurnal akuntansi GL).

### D. Stock Opname (`dialogs/ATK/fStockOpname_data.py` & `fStockOpnameATK_data.py`)
1. Mode `'T'`: `CreatePObject('InvStockOpname')`.
2. Mode `'E'`: `GetObject('InvStockOpname', rec.TransactionId)` dengan baris `#oTran.DeleteAllTransactItems()` **dikomentari (BUG KRITIS)** — item lama tidak dihapus dan stok sebelum edit tidak dipulihkan, sehingga edit menambah baris item baru dan menimpa stok lagi.
3. Loop item:
   - `oInventoryStock = oInventory.GetStock(rec.BranchCode)`
   - `QtyBefore = oInventoryStock.Qty`
   - `oInventoryStock.SetQty(recParam.Qty)` *(langsung menimpa `inventorystock.qty`)*
   - `CreatePObject('InvStockOpnameItem')` dengan `Qty = recParam.Qty`, `QtyBefore = QtyBefore`, `InvStockId`, `InvId`, `Description`.

### E. 5 Laporan ATK (`dialogs/Laporan/fLap*_data.py`)
1. `fLapPernerimaaanATK_data.py`, `fLapReturATK_data.py`, `fLapUsageATK_data.py`, `fLapRusakATK_data.py`:
   - `GenerateFile()` menjalankan SQL string interpolation langsung pada `Transaction` LEFT JOIN `TransactionItem`, `InventoryTransaction`, `InventoryTransactionItem`, `Inventory` dengan `c.InvTransType = 'R'|'T'|'U'|'D'` dan `a.TransactionDate >= '%s' and a.TransactionDate <= '%s'`.
   - Output diisi ke workbook template `template_penerimaan` (`PrintHelper.LoadExcelTemplate`).
   - Bug salin-tempel: `fLapReturATK`, `fLapUsageATK`, `fLapRusakATK` masih memakai `ORDER BY c.ReceiveBy`; `fLapRusakATK` menulis judul kolom `'TANGGAL PEMAKAIAN'` / `'NO PEMAKAIAN'`.
2. `fLapRekapATK_data.py`:
   - Cek apakah ada `InvStockOpname` (`invtranstype = 'S'`) dalam `[tglawal, tglakhir]`. Jika ada, ambil opname terbaru di rentang itu, **mengubah `tglawal` menjadi tanggal opname tersebut**, dan menjadikan `qty` opname sebagai `StokAwal`.
   - Jika tidak ada opname dalam periode, cari opname terakhir sebelum `tglawal` (`< tglawal`), lalu agregasi mutasi dari tanggal opname (atau awal waktu) sampai `< tglawal`. **BUG KRITIS di baris 93–104:** alias `f` (`InvTransType='R'`) di-SUM sebagai `jmlRetur` dan alias `e` (`InvTransType='T'`) di-SUM sebagai `jmlTerima` — **Penerimaan dan Retur tertukar** saat menghitung `StokAwal`!
   - Selanjutnya melakukan loop N+1 per baris `Inventory JOIN InventoryUnit` untuk menghitung `Penerimaan ('R')`, `Retur ('T')`, `Pemakaian ('U')`, `Hilang ('D')` pada periode `[tglawal, tglakhir]`, dan `StokAkhir = StokAwal + terima - retur - pakai - hilang`.
   - `GenerateFile()` menulis tabel `uipKG` ke template `template_rekap_atk` (`RekapATK.xls`).

---

## ── SCHEMA DB (Legacy `.mdt` vs Aktual `mziss_laz_dev`) ────────

Inspeksi `mziss_laz_dev` dilakukan read-only terhadap 12 tabel target + tabel induk `personalia.transaction` & `personalia.transactionitem`:

| Tabel (`personalia.*`) | Row Dev | Kolom Utama (`mziss_laz_dev`) | Catatan Aktual & Mapping `.mdt` |
|---|---|---|---|
| `inventoryunit` | 36 | `invunitid` (PK), `invunitcode`, `invunitname`, `status` | `status`: `'A'`=4, `'N'`=1, `NULL`=31. `seq_inventoryunit` = 36 (`max=36`). |
| `inventory` | 78 | `invid` (PK), `invcode`, `invname`, `invtype`, `invunitid` | Semua 78 baris `invtype = 'N'` (`NormalInventory`). `seq_inventory` = 100 (`max=100`). |
| `inventorystock` | 148 | `invstockid` (PK), `qty` (`double precision`), `invid`, `branchcode` | `'001'`=70 baris (10 nol, 60 >0), `NULL`=78 baris (semua `qty=0` akibat bug `Branch_Code`). `min=0`, `max=5599002`. `seq_inventorystock` = 186. |
| `transaction` | 6.942 | `transactionid` (PK), `transactiondate`, `inputdate`, `editdate`, `inputuser`, `edituser`, `transactiontype`, `transactionno`, `description`, `referencenumber`, `branchcode`, `core_transactionid`, `authuser`, `authdate` | `transactiontype='I'` = **51 baris** (semua `branchcode='001'`), `'A'` = 6.891 baris (aset). `seq_transaction` = 25199. |
| `transactionitem` | 7.086 | `transactionitemid` (PK), `transactionitemtype`, `branchcode`, `description`, `transactionid`, `amount` | `transactionitemtype='I'` = **195 baris**, `'A'` = 6.891 baris. `seq_transactionitem` = 25443. |
| `inventorytransaction` | 51 | `transactionid` (PK), `invtranstype`, `ponumber`, `receiveby` | `invtranstype`: `'R'`=32, `'S'`=2, `'U'`=17 (`'T'`=0, `'D'`=0). 1:1 dengan `transaction` (`transactiontype='I'`). |
| `inventorytransactionitem` | 195 | `transactionitemid` (PK), `qty` (`numeric`), `invtransitemtype`, `invid`, `normalinvtitype`, `innormalinvtitype`, `outnormalinvtitype`, `invintransitemtype`, `invouttransitemtype`, `invstockid`, `qtybefore` | `invtransitemtype`: `'I'`=77, `'O'`=34, `'S'`=84. `invintransitemtype='R'`=77; `invouttransitemtype='U'`=34. `qty` min `0.00`, max `5599000.00`. |
| `invreceivetransaction` | 0 | `transactionid` (PK), `ponumber`, `receiveby` | Tidak terpakai (`.mdt` memetakan `InvReceiveTransaction` ke `INVENTORYTRANSACTION`). |
| `normalinventory` | 0 | `invid` (PK) | Tidak terpakai (`.mdt` memetakan `NormalInventory` ke `INVENTORY`). |
| `normalinvreceive` | 0 | `transactionitemid` (PK) | Tidak terpakai (`.mdt` memetakan `NormalInvReceive` ke `NORMALINVTRANSACTITEM`). |
| `normalinvretur` | 0 | `transactionitemid` (PK) | Tidak terpakai (`.mdt` memetakan `NormalInvRetur` ke `NORMALINVTRANSACTITEM`). |
| `normalinvtransactitem` | 20 | `transactionitemid` (PK), `normalinvtitype`, `innormalinvtitype`, `outnormalinvtitype` | Sisa data historis model lama (`normalinvtitype`: `'I'`=16, `'O'`=3, `NULL`=1). |
| `innormalinvtransactitem` | 0 | `transactionitemid` (PK), `inormalinvtitype` | Tidak terpakai. |
| `outnormalinvtransactitem` | 1 | `transactionitemid` (PK), `outnormalinvtitype` | Sisa 1 baris historis (`outnormalinvtitype` NULL). |

**Fakta integritas skema aktual:**
- **0 Foreign Key constraint** pada seluruh 12 tabel ATK di `mziss_laz_dev`.
- **Tidak ada `UNIQUE` constraint** pada `inventoryunit(invunitcode)`, `inventory(invcode)`, maupun `inventorystock(invid, branchcode)`.
- **ID Generator:** Sequence `personalia.seq_inventory`, `personalia.seq_inventorystock`, `personalia.seq_inventoryunit`, `personalia.seq_transaction`, `personalia.seq_transactionitem` selaras dengan nilai `MAX` saat ini. Nomor transaksi menggunakan `personalia.custom_idgen` (`idname='TRANSACTION'`, 28 baris aktif di dev).

**Relasi Logis:**
- `personalia.inventory.invunitid` → `personalia.inventoryunit.invunitid`
- `personalia.inventorystock.invid` → `personalia.inventory.invid` (+ `branchcode` → `personalia.branch`/`accounting.branchlocation`)
- `personalia.inventorytransaction.transactionid` → `personalia.transaction.transactionid` (1:1)
- `personalia.transactionitem.transactionid` → `personalia.transaction.transactionid` (N:1)
- `personalia.inventorytransactionitem.transactionitemid` → `personalia.transactionitem.transactionitemid` (1:1)
- `personalia.inventorytransactionitem.invid` → `personalia.inventory.invid`
- `personalia.inventorytransactionitem.invstockid` → `personalia.inventorystock.invstockid`

---

## ── DISCRIMINATORS ──────────────────────────────────────────────

*(KRITIS — wajib dipertahankan di query baca, tulis, dan DWH views agar tidak bercampur dengan transaksi Aset `'A'`.)*

| Tabel | Kolom | Nilai | Artinya |
|---|---|---|---|
| `personalia.inventory` | `invtype` | `'N'` | `NormalInventory` — Alat Tulis Kantor (ATK) |
| `personalia.transaction` | `transactiontype` | `'I'` | `InventoryTransaction` (membedakan dari `'A'` = `AssetTransaction`) |
| `personalia.transactionitem` | `transactionitemtype` | `'I'` | `InventoryTransactionItem` (membedakan dari `'A'` = `AssetTransactionItem`) |
| `personalia.inventorytransaction` | `invtranstype` | `'R'` | `InvReceiveTransaction` — Penerimaan ATK |
| `personalia.inventorytransaction` | `invtranstype` | `'T'` | `InvReturTransaction` — Retur ATK |
| `personalia.inventorytransaction` | `invtranstype` | `'U'` | `InvUsageTransaction` — Pemakaian ATK |
| `personalia.inventorytransaction` | `invtranstype` | `'D'` | `InvDisposeTransaction` — ATK Hilang / Rusak |
| `personalia.inventorytransaction` | `invtranstype` | `'S'` | `InvStockOpname` — Stock Opname ATK |
| `personalia.inventorytransactionitem` | `invtransitemtype` | `'I'` | `InventoryInTransactItem` — Mutasi masuk (`InvReceiveTransactItem`) |
| `personalia.inventorytransactionitem` | `invtransitemtype` | `'O'` | `InventoryOutTransactItem` — Mutasi keluar (`Retur`, `Usage`, `Dispose`) |
| `personalia.inventorytransactionitem` | `invtransitemtype` | `'S'` | `InvStockOpnameItem` — Item Stock Opname |
| `personalia.inventorytransactionitem` | `invintransitemtype` | `'R'` | `InvReceiveTransactItem` (khusus item tipe `'I'`) |
| `personalia.inventorytransactionitem` | `invouttransitemtype` | `'R'` | `InvReturTransactItem` (khusus item tipe `'O'`) |
| `personalia.inventorytransactionitem` | `invouttransitemtype` | `'U'` | `InvUsageTransactItem` (khusus item tipe `'O'`) |
| `personalia.inventorytransactionitem` | `invouttransitemtype` | `'D'` | `InvDisposeTransactItem` (khusus item tipe `'O'`) |
| `personalia.inventoryunit` | `status` | `'A'` / `'N'` / `NULL` | Aktif / Non-aktif (31 baris legacy berstatus `NULL` diperlakukan aktif atau perlu backfill `'A'`) |

---

## ── TEMUAN KEAMANAN LEGACY ──────────────────────────────────────

1. **Branch Bypass / Tidak Ada Isolasi Cabang (A3/A11):**
   - Seluruh 5 form list (`QReceivedATK`, `QReturATK`, `QUsageATK`, `QDisposeATK`, `QStockOpname`) dan 5 laporan ATK (`fLap*ATK_data.py`) tidak memfilter `branchcode`.
   - `BranchCode` pada form transaksi (`fReceivedATK` dkk.) bersifat editable di `StoredFieldList` dan dikirim dari client ke `oInventory.GetStock(rec.BranchCode)`, memungkinkan user satu cabang memodifikasi stok cabang lain.
2. **SQL Injection di Script Server & Filter OQL (B1):**
   - Semua 5 `fLap*_data.py`, `FormSetDataEx` di form transaksi, `NonAktif` di `QInventoryUnit_data.py`, dan `DisplayList` di `QInventoryUnit_intr.py`/`QATK_intr.py` menyusun query lewat string interpolation (`%`).
3. **Tidak Ada Otorisasi Server-Side per Aksi (A1/A2) & Bypass Maker-Checker (B6):**
   - `CallServerMethod('Simpan'|'Aktif'|'NonAktif'|'GenerateFile')` tidak memverifikasi role/menu di server; kontrol hanya di menu client.
   - `fInventory_data.py` membiarkan jalur `simpan()` langsung menulis DB sementara jalur `save()` ke `otorisasi` (`SPVGA`) mati.
4. **Integritas Mutasi Stok & Validasi Input (B12/B14/B15):**
   - Tidak ada validasi `qty > 0` (atau `qty >= 0` untuk opname): nilai negatif pada `QtyAdd` mengurangi stok, dan pada `QtySubstract` menambah stok.
   - Tidak ada row locking (`FOR UPDATE`) pada `inventorystock` saat transaksi paralel.
   - Edit Stock Opname (`fStockOpname_data.py`) tidak menghapus item lama dan tidak membalik stok.
   - `TransactionNo` dari input client menimpa nomor otomatis dari `Transaction.OnCreate`.
5. **Formula Injection di Export Excel (B16):**
   - Seluruh 5 `fLap*_data.py` menulis `InvName`, `ReceiveBy`, `TransactionNo` langsung ke sel Excel tanpa sanitasi karakter awalan `=`, `+`, `-`, `@`.

---

## ── KOMPLEKSITAS ────────────────────────────────────────────────

- **LEVEL**: **TINGGI**
- **ALASAN**: Meskipun tidak memiliki jurnal akuntansi GL dan volume data dev masih kecil (78 ATK, 51 transaksi), cakupan modul mencakup **12 fitur** (2 master parameter + 5 modul transaksi mutasi stok multi-tabel + 5 laporan), **hierarki 7 tabel aktif dengan 4 tingkat discriminator**, logika mutasi stok persisten per cabang (`inventorystock`) yang rawan race condition dan anomali data legacy (`78` baris `branchcode IS NULL`, bug edit Stock Opname, bug swap `R`/`T` di Rekap ATK).
- **WORKFLOW**: **Master + CRUD Transaksi Mutasi Stok + Laporan (tanpa GL Journal)**

---

## ── HANDOFF ─────────────────────────────────────────────────────

```
→ nuwis-seed-gen:
  MENU_KEYS:
    - generalaffair.parameter.stationery-unit      (ADM, GA, SPVGA, SPVADM)
    - generalaffair.parameter.stationery-item      (ADM, GA, SPVGA, SPVADM)
    - generalaffair.stationery.receipt             (ADM, GA, SPVGA)
    - generalaffair.stationery.return              (ADM, GA, SPVGA)
    - generalaffair.stationery.usage               (ADM, GA, SPVGA)
    - generalaffair.stationery.disposal            (ADM, GA, SPVGA)
    - generalaffair.stationery.stock-opname        (ADM, GA, SPVGA)
    - generalaffair.report.stationery-receipt      (ADM, GA, SPVGA, QAC)
    - generalaffair.report.stationery-return       (ADM, GA, SPVGA, QAC)
    - generalaffair.report.stationery-usage        (ADM, GA, SPVGA, QAC)
    - generalaffair.report.stationery-disposal     (ADM, GA, SPVGA, QAC)
    - generalaffair.report.stationery-recap        (ADM, GA, SPVGA, QAC)

→ nuwis-db-migrator:
  MIGRATIONS:
    - Backfill personalia.inventoryunit.status NULL → 'A', bersihkan 78 baris yatim
      personalia.inventorystock (branchcode IS NULL AND qty = 0), tambah UNIQUE
      (invid, branchcode) dan indeks query laporan ATK.
  DWH_VIEWS:
    - dwh.v_ga_atk_receipt
    - dwh.v_ga_atk_return
    - dwh.v_ga_atk_usage
    - dwh.v_ga_atk_disposal
    - dwh.v_ga_atk_mutation (basis perhitungan dwh.v_ga_atk_recap / service rekap stok)

→ nuwis-python-builder:
  ENDPOINTS:
    - api-python: CRUD Satuan Unit (+toggle status), CRUD Master ATK (+stok cabang),
      CRUD/Void Transaksi Penerimaan, Retur, Pemakaian, Hilang/Rusak, Stock Opname
      (dengan transaksi atomik + SELECT ... FOR UPDATE pada inventorystock).
    - report-api: 5 endpoint laporan JSON + /export.xlsx (safe_cell, filter branch).
  DISCRIMINATORS:
    - inventory.invtype = 'N'
    - transaction.transactiontype = 'I'
    - transactionitem.transactionitemtype = 'I'
    - inventorytransaction.invtranstype IN ('R','T','U','D','S')
    - inventorytransactionitem.invtransitemtype IN ('I','O','S') + invintransitemtype='R' / invouttransitemtype IN ('R','U','D')

→ nuwis-ui-builder:
  PAGE_TYPE: Master List+Modal (2), Transaksi List+Form Master-Detail (5), Laporan (5)
  KONVENSI: Pagination di atas tabel (25 baris), DateField + dmy(), report no auto-load,
            shared/api/client.ts, theme tokens, English routes & paths.
```

==== END MIGRATION_ANALYSIS ====
