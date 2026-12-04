==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/fund/ (+ core/script_modules/Transaction.py, DonaturModule.py untuk logika objek)
PORTAL:  zakat (wakaf: tidak berlaku — modul `fund` hanya ada di portal zakat)
SCOPE:   Fungsi donatur tambahan — (1) Generate NPWZ, (2) Histori transaksi donatur
         (peragaan / ubah / hapus / cetak kwitansi), (3) Non Aktivasi Muzakki Autodebet
TANGGAL: 2026-12-04
MODEL:   sonnet cukup (≤5 dialog, tanpa jurnal bertingkat, JOIN ≤ 5). Catatan: `Transaction.CreateJournal`
         di core tidak dianalisis (di luar scope; sudah dicakup todo `2026-06-26-konfirmasi-donasi`).

> Semua temuan menyebut path file + fungsi. Verifikasi DB = `SELECT` read-only ke `mziss_laz_dev`
> (angka per 2026-12-04). Tidak ada kredensial yang disalin.

---------------------------------------------------------------------------------------------------
## 0. TEMUAN KUNCI (baca dulu)

| # | Temuan | Dampak |
|---|---|---|
| K1 | **Generate NPWZ tidak terjangkau dari menu aktif.** Item popup ada di `menus/popupmenus/donatur/MenuAllDonor.mnu` (`AllowedGroups='ADM;BIG'`) yang dipakai `fAllDonor`; dialog itu hanya dibuka dari **`menus/BCK/Transaksi.mnu`** (`fAllDonorClick`, folder `BCK` = menu cadangan), **bukan** `menus/Penghimpunan.mnu`. Popup list aktif (`MenuDonorIndividu.mnu`, `transaksi/Donor/MenuDonorCorp.mnu`) **tidak punya** item Generate NPWZ, walau handler `GenerateNPWZ` ada di `fIndividualDonor_intr.py` / `fCorporateDonor_intr.py`. | Perlu konfirmasi user: fitur masih dipakai? (lihat Keputusan D1) |
| K2 | **`fDonaturTransHistory` & `fHistoryDonor` tidak ada di `Penghimpunan.mnu`.** `fDonaturTransHistory` hanya di `menus/BCK/Transaksi.mnu` (TR0011, `AllowedGroups='HIDDEN'/'hidden'`) + `FormParam` di `Penghimpunan.py`. `fHistoryDonor` hanya di `BCK/Transaksi.py:514` (`HistoryDonorClick`). | Keduanya "yatim" di menu aktif |
| K3 | **`fHistoryDonor` BUKAN histori transaksi.** Isinya daftar donatur baru per periode `JoinDate` (`_data.py:GetHistDonor`, tabel `Donor`) + Excel `tplHistoryDonatur`. Irisan dengan laporan "Laporan Data Donatur" (grup 009). | Di luar scope donor-extras → serahkan ke grup 009 |
| K4 | **Popup `pHistoriTransaksi*.mnu` tidak direferensi file mana pun** (`grep -rl pHistoriTransaksi` kosong). Pengikatan ke grid disimpulkan dari handler: `ViewTransaksiDetail/EditTransaction/DeleteTransaction/PrintVoucher` hanya didefinisikan di `dialogs/Donatur/fDonaturTransactionConfirm_intr.py` → popup = konteks-menu grid "Konfirmasi Transaksi Donasi". (**Inferensi**, bukan fakta eksplisit.) | Fitur 2 sebagian besar = fitur yang SUDAH ada (`DonationConfirmPage`) |
| K5 | **Bug di implementasi baru** `fundraising/donation_confirm_*`: `Ubah Donatur` rusak (kontrak FE↔BE tak cocok + tipe kolom salah + tidak update header transaksi/saldo donatur); `Kwitansi` masih `NotImplemented` (501). Detail di §2.6. | Harus diperbaiki sebagai bagian fitur 2 |
| K6 | **"Autodebet" hanya nama menu** — SQL kandidat `fDonorInactivated_data.py:GetData` **tidak** memfilter autodebet/komitmen; semua donatur individu aktif non-karyawan dgn transaksi terakhir ≤ batas tanggal. Dev: **10.572 kandidat** untuk batas = hari ini − 3 bulan. | Operasi massal berisiko → kontrol akses & preview wajib |
| K7 | Role legacy `PHP`, `SPVPHP`, `BIG`, `SPVADM` **tidak ada** di tabel mapping role standar agen (ADM, ACC, KEU, … FUND, UPZ). Seed fundraising yang sudah ada (`menu-fundraising-*.sql`, `seed-menu-data-donatur.sql`) memakai `ADM/PHP/SPVPHP`; kode delete memeriksa `SPVFUND`. → **AMBIGU**, lapor ke nuwis-architect (§8). | Konsistensi role |

---------------------------------------------------------------------------------------------------
## FITUR 1 — GENERATE NPWZ

── FITUR LIST ──────────────────────────────────────────────────
  1. Generate NPWZ (popup baris donatur)
     SUMBER MENU:     `menus/popupmenus/donatur/MenuAllDonor.mnu` → MenuItem Caption='Generate NPWZ',
                      OnClick='GenerateNPWZClick', AllowedGroups='ADM;BIG'
     HANDLER:         `menus/popupmenus/donatur/MenuAllDonor.py:GenerateNPWZClick` →
                      `fAllDonor_intr.py:GenerateNPWZ(key, donortype)` → `CallServerMethod('Generate')` →
                      `fAllDonor_data.py:Generate`
     ROLES:           ADM (legacy `BIG` = AMBIGU; usulan: PHP, SPVPHP mengikuti seed donor yang ada)
     DIALOG:          tidak ada form — aksi langsung per baris (popup), hasil error via `Is_Err/Err_Message`
     MENU_KEY_KANDIDAT: `fundraising.donor.individual` & `fundraising.donor.corporate`, action `edit`
                      (tidak perlu key baru; lihat specs §2)

── FORM FIELDS ────────────────────────────────────────────────
Tidak ada form. Parameter server: `key` (PObj key "…DonorId=N"), `donortype` ('Personal'/'I' | 'Korporat'/'C').
Field input untuk NPWZ (harus sudah lengkap di data donatur, diedit di form donor yang sudah ada):
  - FWorkId (individu)         : Integer [wajib utk generate] — Bidang Pekerjaan → `fund.individualdonor.fworkid`
  - Corporation (korporat)     : String(1) — `fund.corporatedonor.corporation` ('C'/'F' → B2; lainnya → B1)
  - NPWP                       : String [wajib] — `fund.donor.npwp`
  - EconomicSector             : String(1) [wajib] — Bidang Usaha, enum `eEconomicSector` 1–9 — `fund.donor.economicsector`
  - NPWZ (hasil)               : String(30) — `fund.donor.npwz`; di form edit legacy juga bisa diketik manual
                                 (`fEditIndividualDonor.dfr` field NPWZ `ReadOnlyControl=false`) dan form baru
                                 `IndividualDonorFormView.vue:321` juga editable.
READ_ONLY: -   HIDDEN: -

── UI FLOW ─────────────────────────────────────────────────────
ON OPEN: -
ON SAVE (klik popup):
  - Tanpa konfirmasi dialog (langsung eksekusi). Setelah sukses `context.Refresh()`.
  - Error ditampilkan: `Exception, 'PERINGATAN : ' + Err_Message`.
  - ExecuteScript: tidak ada (pakai `CallServerMethod('Generate')`, bukan script) → 1 endpoint baru.

── SAVE LOGIC ──────────────────────────────────────────────────
ENTRY:   `fund/dialogs/Donatur/fAllDonor_data.py:Generate` (juga duplikat di `fIndividualDonor_data.py:Generate`
         L≈36 & `fCorporateDonor_data.py`) → `script_modules/DonaturModule.py`:
         `IndividualDonor.GenerateNPWZ` (L101) / `CorporateDonor.GenerateNPWZ` (L150)
ALUR (individu):
  1. `config.BeginTransaction()`; `helper.GetObject('IndividualDonor', donorid)`.
  2. Validasi: `FWorkId==0 or NPWP=='' or EconomicSector==''` → `Exception 'Donor harus melengkapi data Bidang
     Pekerjaan, Bidang Usaha Dan NPWP'`.
     ⚠ Celah legacy: `FWorkId`/`NPWP` bernilai NULL (None) lolos cek lalu crash (`GetObject(None)` / `None.replace`)
     dengan pesan teknis. Baru: perlakukan NULL = kosong.
  3. Nomor urut: `customidgenAPI.custom_idgen(config).PrepareGetID('DONOR.EconomicSector', EconomicSector)` →
     `GetLastID()` → `str(id).zfill(6)` → `Commit()` (**commit terpisah dari transaksi utama** — nomor "terbakar" bila
     transaksi utama rollback). Sumber `customidgenAPI` **tidak ada di repo** → semantik di-infer dari tabel
     `fund.custom_idgen (idname, idcode, last_id, locked)` + pola `_next_donor_no` di
     `donors/service.py:60` (last_id+1, UPDATE) — **perlu verifikasi** terhadap data (lihat §6).
  4. `work = GetObject('FieldOfWork', FWorkId)`; `workcode = work.FNPWZCode.replace('0','B')`
     (`fund.fieldofwork.fnpwzcode`: '04'→'B4', '03'→'B3'; NULL → crash; '' → kode kosong).
  5. `NPWP` dibersihkan: hapus `.`, `-`, spasi. `KPP = NPWP[-6:-3]`, `PKPP = NPWP[-3:]`.
  6. `NPWZ = workcode + '.' + seq6 + '.' + EconomicSector + '.' + KPP + '.' + PKPP`
     contoh: fnpwzcode '04', seq 14, sektor '1', NPWP '01.234.567.8-123.000' → `B4.000014.1.123.000`.
  7. `self.NPWZ = ...` (UPDATE `donor.npwz`); `config.Commit()`; error → `Rollback` + `Is_Err=1`.
ALUR (korporat) — beda hanya langkah 2/4:
  - Validasi `Corporation==0 or NPWP=='' or EconomicSector==''` (⚠ `Corporation` itu varchar → `==0` tak pernah benar;
    praktis hanya NPWP & EconomicSector yang divalidasi; Corporation NULL → kode 'B1').
  - `CorporationCode = 'B2' if Corporation in ('C','F') else 'B1'` (menggantikan kode pekerjaan).
  - Format sama: `B1|B2 . seq6 . EconomicSector . KPP . PKPP`.
TIDAK ADA: cek NPWZ sudah terisi (regenerate diam-diam menimpa + membakar satu nomor urut), cek cabang, cek
  status donor, audit/otorisasi, catat pelaku (`userpengubah`). Bahkan `Status='N'` donor tetap bisa digenerate.

── SCHEMA DB ───────────────────────────────────────────────────
ENTITIES:
  - Donor / IndividualDonor / CorporateDonor → `fund.donor` (donorid, donorno, npwp, npwz, economicsector, status,
    donortype, branchcode, nonactivedate, nonactiveuser…), `fund.individualdonor` (fworkid, isinternalemployee…),
    `fund.corporatedonor` (corporation…) — diverifikasi di DB dev.
  - FieldOfWork → `fund.fieldofwork` (fworkid, fworkcode, fworkname, fnpwzcode varchar(3)).
  - custom_idgen → `fund.custom_idgen` (idname varchar(30), idcode varchar(50), last_id int, locked varchar(1),
    PK (idname,idcode)). Data dev: `DONOR.EconomicSector` → idcode '1'=13, '2'=3, '5'=2, '8'=7 (+ `DONOR`/'P'=74294, 'C'=2).
RELASI: donor.donorid = individualdonor.donorid = corporatedonor.donorid (class-table inheritance);
        individualdonor.fworkid → fieldofwork.fworkid.

── DISCRIMINATORS ──────────────────────────────────────────────
  - `custom_idgen.idname = 'DONOR.EconomicSector'` + `idcode = <economicsector>` → counter NPWZ per sektor usaha (KRITIS).
  - Prefix kode: individu = `fieldofwork.fnpwzcode` dgn '0'→'B'; korporat = `B2` bila corporation ∈ {C,F} selain itu `B1`.
  - `donor.donortype`: 'I' (juga 'Personal') = individu, 'C' (juga 'Korporat') = korporat.
  - Pemisah segmen NPWZ = '.', seq `zfill(6)`.

── DATA DEV (kelayakan) ────────────────────────────────────────
  - donor total 73.246 (I aktif 36.754 + I nonaktif 36.491 + C 1); **NPWZ terisi: 0**; NPWP terisi: 966.
  - Eligible generate (fworkid≠0 & npwp & economicsector terisi): **25** individu.
  - `fieldofwork` 11 baris; `fnpwzcode` kosong untuk id 12 Bankir, 13 Karyawan Swasta, 14 Wiraswasta, 15 TNI-AD
    → generate untuk pekerjaan ini menghasilkan segmen kosong (legacy) → baru harus ditolak 422.
    (Terkait grup 007 fund-parameter-master: CRUD Bidang Pekerjaan.)
  - Korporat hanya 1 donor di dev → uji korporat perlu data seed uji.

── KOMPLEKSITAS ────────────────────────────────────────────────
LEVEL:    RENDAH   ALASAN: 1 endpoint, 3 tabel, tanpa jurnal; risiko ada di counter atomik & validasi.   WORKFLOW: CRUD (aksi baris)

---------------------------------------------------------------------------------------------------
## FITUR 2 — HISTORI TRANSAKSI DONATUR

### 2.1 Inventaris dialog & popup

| Artefak | Fungsi sebenarnya | Terjangkau dari menu aktif? | Status di project baru |
|---|---|---|---|
| `menus/Penghimpunan.mnu` › Kegiatan › "Konfirmasi Transaksi Donasi" (`DonationTransactionClick`, `ADM;PHP;SPVPHP`) → `dialogs/Donatur/fDonaturTransactionConfirm` | Daftar transaksi donasi (SD001/SD002) + aksi per baris | **Ya** | `/fundraising/donation-confirm` (ada; cacat — §2.6) |
| `popupmenus/transaksi/pHistoriTransaksi.mnu` (4 item) & `popupmenus/donatur/pHistoriTransaksi.mnu` & `popupmenus/transaksi/Donor/pHistoriTransaksi.mnu` | Konteks-menu grid di atas: Peragaan Transaksi Detail / Ubah Transaksi / Hapus Transaksi / Cetak Kwitansi (3 salinan identik, handler sama) | Ya (via K4) | sebagian |
| `popupmenus/transaksi/pHistoriTransaksiSpv.mnu` | **hanya 1 item**: Peragaan Transaksi Detail (handler `.py` punya Ubah/Hapus tapi `.mnu` tidak menampilkannya → varian SPV/read-only) | Tidak ada referensi | — |
| `dialogs/Donatur/fViewTransactionDonatur` | Modal read-only satu item donasi (tgl, donor, kas/bank, jumlah, keterangan); dibuka `ViewDonor()` oleh tombol "ViewDetail" | Ya (dari dialog konfirmasi) | belum ada |
| `dialogs/Donatur/fEditTransactionDonatur` | **Ganti donatur** pada satu item transaksi (`SimpanData`) | Ya (tombol Edit) | `Edit Donatur` modal (rusak) |
| `dialogs/Donatur/fDonaturTransHistory` | Histori transaksi per donatur + rentang tanggal + Excel/TXT/RTF | **Tidak** (hanya `BCK/Transaksi.mnu`, HIDDEN) | belum ada |
| `dialogs/Donatur/fHistoryDonor` | Daftar donatur baru per `JoinDate` (BUKAN histori transaksi) | **Tidak** (hanya `BCK/Transaksi.py`) | → grup 009 |

── FITUR LIST ──────────────────────────────────────────────────
  1. Peragaan Transaksi Detail
     ROLES:  ADM, PHP, SPVPHP (menu "Konfirmasi Transaksi Donasi" legacy `ADM;PHP;SPVPHP`)
     DIALOG: `transaksi/fTransactionHistoryView` (dialog CORE, param TransactionId — belum dibaca; di luar `fund`) /
             `Donatur/fViewTransactionDonatur` (per item)
     MENU_KEY_KANDIDAT: fundraising.donation.confirm (action `detail`)
  2. Ubah Transaksi  (popup) / Edit Donatur (tombol `EditTransClick`)
     ROLES: ADM, PHP, SPVPHP   DIALOG: `Donatur/fEditTransactionDonatur`; "Ubah Transaksi" penuh → form input asli
     MENU_KEY_KANDIDAT: fundraising.donation.confirm (action `edit`)
  3. Hapus Transaksi
     ROLES: ADM, PHP, SPVPHP   MENU_KEY_KANDIDAT: fundraising.donation.confirm (action `hapus`) — SUDAH ADA
  4. Cetak Kwitansi
     ROLES: ADM, PHP, SPVPHP   MENU_KEY_KANDIDAT: fundraising.donation.confirm (action `detail`) — endpoint stub
  5. Histori Transaksi per Donatur (`fDonaturTransHistory`)
     ROLES: legacy `HIDDEN` (tidak terjangkau) → usulan PHP, SPVPHP, ADM
     MENU_KEY_KANDIDAT: fundraising.donor.history  (BARU)

### 2.2 Peragaan Transaksi Detail
  - `fDonaturTransactionConfirm_intr.py:ViewTransaksiDetail` → `CreateForm('transaksi/fTransactionHistoryView', ph=TransactionId)`
    (dialog di modul core; tampilan read-only transaksi + jurnal — padanan baru: `finance/inquiry/transaction-history`
    `GET /transactions/{id}` + `TransactionHistoryDetailView.vue`, sudah ada).
  - `fDonaturTransactionConfirm_intr.py:ViewDonor` → `fViewTransactionDonatur` (read-only, semua `panel1_*` Enabled=0).
    FIELDS (`fViewTransactionDonatur.svr`, uipBatch):
      - TransactionDate : Date — Tanggal Transaksi  (⚠ `_data.py:FormSetDataEx` mengisi `config.Now()`, bukan tanggal transaksi — bug legacy; jangan ditiru, pakai `actual_date`)
      - LDonor.DonorNo / DonorName / DonorId : String/Integer — Donatur
      - TransactionItemId : String
      - Amount : Integer(!) — Jumlah (⚠ legacy tipe integer; baru `Decimal`)
      - LKasBank.AccountNo / AccountName : String — Kas/Bank (channel)
      - Description : String(100) — Keterangan
    READ_ONLY: seluruh field. HIDDEN: —.

### 2.3 Ubah Transaksi / Ganti Donatur
  UI (`fEditTransactionDonatur_intr.py:bSaveClick`):
    - Field read-only: TransactionDate, Amount, LKasBank, Description (`Show()` set Enabled=0).
    - Field input: **LDonorNew** (donatur baru, pilih via lookup). DonorNo/DonorName lama read-only.
    - Validasi client: (a) `DonorNoNew == ''` → 'Silahkan pilih dahulu donatur transaksi baru';
      (b) `DonorNo == DonorNoNew` → 'Donor Transaksi Baru tidak boleh sama dengan Donor Transaksi Saat ini'.
    - `CallServerMethod('SimpanData', {TransactionItemId, DonorNo, DonorName, DonorNoNew})`.
  Server (`fEditTransactionDonatur_data.py:SimpanData`) — `config.BeginTransaction()` … `Commit/Rollback`:
    1. `transactionid` ← `transaction.transactionitem` where transactionitemid.
    2. `DonorIdNew, DonorNameNew` ← `donor` where `donorno = DonorNoNew` (**SQL string-format, rentan injeksi** — baru wajib parameterisasi; tidak ada cek donor ditemukan / status aktif).
    3. `transaction.Transaction`: `DonorId = DonorIdNew; DonorNo = DonorNoNew; DonorName = DonorNameNew` (UPDATE `transaction.transaction`).
    4. `transaction.DonorTransactionItem#ChangeDonor(DonorIdNew)` (`core/script_modules/Transaction.py:1347`):
       `OldDonor.DecTotalFund(Amount, GetFundEntity())`; `self.DonorId = new`; `NewDonor.IncTotalFund(Amount, GetFundEntity())`.
       `GetFundEntity()` → **6 jika `LFinancialAccount.LProduct.ProductId == 35` (Qurban, hardcode)** selain itu `FundEntity` item.
       `Donor.SetTotalFund` (`core/.../DonaturModule.py:42`): upsert `DonorTotalFund` (FundEntity=0 = total semua) **dan**
       `DonorTotalFund` per FundEntity → `fund.donortotalfund (totalfundid, donorid, fundentity, totalamount)`.
  Tidak ada: cek cabang (cek cabang hanya di `EditTransaction`, bukan `EditDonor`), cek `AuthStatus`/`IsPosted`, histori perubahan, otorisasi.
  "Ubah Transaksi" (popup) `fDonaturTransactionConfirm_intr.py:EditTransaction`:
    - Cek cabang `uipTran.BranchCode != uipData.BranchCode` → 'Anda tidak dapat mengubah transaksi milik cabang lain'.
    - Cek `AuthStatus=='T'` **dikomentari** (dinonaktifkan).
    - `ExecuteScript('Transaction/S_GetTransactionForm')` (`scripts/Transaction/S_GetTransactionForm.py`): `InboxTransaction[TransactionId].LParameterInbox.NamaForm`
      → membuka **form input asli** transaksi (mode=2 edit). Artinya "Ubah Transaksi" = edit penuh lewat form sumber, bukan ganti donatur.
  Mapping `.dfr`: lihat `fEditTransactionDonatur.dfr` (panel1: TransactionDate, Amount, LKasBank, Description, LDonor, LDonorNew).

### 2.4 Hapus Transaksi
  - `fDonaturTransactionConfirm_intr.py:DeleteTransaction`:
    - Cabang: `uipTran.BranchCode != uipData.BranchCode` → 'Anda tidak dapat menghapus transaksi milik cabang lain'.
    - `AuthStatus=='T' and not uipData.IsSPV` → 'Transaksi ini tidak dapat dihapus karena telah di otorisasi. Silahkan hubungi supervisor cabang anda'.
      ⚠ `IsSPV = SPVMode` dari `Show(SPVMode=0)` dan `DonationTransactionClick` memanggil `form.Show()` tanpa argumen → **IsSPV selalu 0**
      → di menu aktif transaksi terotorisasi **tidak pernah** bisa dihapus lewat layar ini.
    - `ConfirmDialog('Yakin Hapus Transaksi')` → `ExecuteScript('Transaction/S_DeleteTransaction')`.
  - `scripts/Transaction/S_DeleteTransaction.py:DAFScriptMain`: `BeginTransaction` → `GetObject('Transaction', id)` →
    `oTran.Delete()` → `Commit`; error → Rollback + `Is_Err`.
  - `core/script_modules/Transaction.py:Transaction.OnDelete` (L464): hapus `InboxTransaction`; `DeleteTransactionItem()` →
    tiap item `.CancelTransaction()` lalu `Ls_TransactionItem.DeleteAllPObjs()`;
    `DonorTransactionItem.OnDelete` (L1340): `AccountTransactionItem.OnDelete` + `Donor.DecTotalFund(Amount, GetFundEntity())`;
    `TransactionItem.OnDelete`/`CancelTransaction` (L1124/1272) menghapus anak: SponsorTransaction, VolunteerTransaction,
    BudgetTransaction, info LPJ/UangMuka/Memo/DistributionTransferInfo, `TransItemGLInterface`.
    ⚠ `OnDelete` **tidak memanggil `DeleteJournal()`** dan tidak memeriksa `IsPosted` — transaksi yang sudah diposting bisa
    terhapus sementara blok jurnal tertinggal (kecuali ada trigger DB; tidak ditemukan di repo). Baru wajib memblokir/menangani.

### 2.5 Cetak Kwitansi
  - `fDonaturTransactionConfirm_intr.py:PrintVoucher`: cek cabang ('…mencetak kwitansi milik cabang lain') →
    `ExecuteScript('Transaction/S_Kwitansi.Print')` (`scripts/Transaction/S_Kwitansi.py:Print`) → `Transaction.GetKwitansi()`
    (`core/.../Transaction.py:992`): `TransactionCode in (SD001,SD002,SDULBA,CI,PEAR,PXAR,INVP)` →
    `Voucher.GetKwitansiVoucherDebet` (`fund/script_modules/BCK/Voucher.py:477`); `GT` → `…VoucherDK`; lainnya → `…VoucherKredit`.
    Output RTF (template `KwitansiVoucherDebet`, MIME `application/msword`).
  - Field kwitansi (`GetKwitansiVoucherDebet`): NOTRANSAKSI=TransactionNo; RECEIVEDFROM + ALAMAT1/2 = `oTran.GetDataDonor()`
    (alamat dipecah 50 karakter); TERBILANG1/2 (45 kar.; `Tools.S_Convert.Terbilang`, mata uang kode '000'); NAMA_LEMBAGA =
    `ParameterGlobal['COMPNAME']`; USER_CETAK = `PaidTo`; WAKTU_CETAK = now `dd-mm-yyyy hh:nn`; TGL_BAYAR = ActualDate
    `dd mmmm yyyy`; TOTAL; CURRSYMBOL; KETERANGAN=Description; NAMAKAS/KODEAKUN dari item non-'C' (sisi kas/bank:
    `RefAccountName`, `AccountCode`); DETAIL = baris item `MutationType='C'` (line, AccountCode, Description, Amount) + TOTAL AMOUNT.
  - Tidak ada cek `AuthStatus` (legacy boleh cetak transaksi belum otorisasi; UI baru hanya menampilkan tombol bila `auth_status==='T'`).
  - `fDonaturTransactionConfirm_data.py:PrintKwitansi` + tombol `bPrintKwitansiClick` = jalur kedua yang sama (`oTran.GetKwitansi()`).

### 2.6 Histori Transaksi per Donatur (`fDonaturTransHistory`) — tidak terjangkau di menu aktif
  UI (`fDonaturTransHistory_intr.py`): filter `No_Donor` (+ lookup `Donatur/fSearchDonor`, `IdDonorOnExit` → `GetDonorDataByNo`),
  `TglAwal`, `TglAkhir` (default hari ini, `_data.py:FormSetDataEx`); tombol: Lihat (`bViewHistClick` mode 1 grid), Export Excel
  (`bExportClick`, template `tplDonorHistory.xls`), Cetak TXT (`PrintHistori`), Cetak RTF (`PrintRTFHistori` template `LaporanTransaksiDonatur`),
  Cetak Excel (`PrintExcelHistori` — ⚠ kode rusak: `sw` tak terdefinisi).
  Validasi: `TglAwal > TglAkhir` → 'Tanggal Awal tidak boleh lebih besar dari Tanggal Akhir'.
  Server (`fDonaturTransHistory_data.py`):
    - `GetDonorDataByNo(DonorNo)` → `GetObjectByNames('Donor',{DonorNo})`; tidak ada → 'Data Donor tidak ditemukan'; kembali DonorId/No/Name/Phone/Address.
    - `GetHistTransaction(DonorId, BeginDate, EndDate)`: OQL `DonorTransactionItem [DonorId=:DonorId and LTransaction.ActualDate >= :Begin and < :End+1]`
      kolom TransactionNo, TransactionItemId, ActualDate, TransactionCode, BranchCode, MutationType, Amount, ReferenceNo, Description, Inputer
      urut `ActualDate ASC, TransactionItemId ASC`. **Tanpa filter cabang / auth / mutasi** (semua mutation type).
      → padanan SQL baru: `transaction.accounttransactionitem ati ⨝ transactionitem ti ⨝ transaction t` where `ati.donorid=$1`.
    - `PrintHistori` (TXT) & `PrintRTF`: sama tetapi **mengecualikan `FundEntity IN (4,5)`**, label `{1:ZAKAT,2:INFAQ,3:WAKAF}` (4/5 tidak berlabel → entity lain, jangan ubah — FROZEN).
      RTF: header donor (IDDONATUR, NAMA, ALAMAT multi-baris KEL./KEC./kota/kodepos, NPWZ, NPWP), PERIODE, detail (no, tgl, jumlah, fund), SUMMARY = total periode (tanpa 4/5),
      TOTALDONASI = SUM semua `DonorTransactionItem.Amount` donor (⚠ semua entity & mutasi — tidak konsisten dgn SUMMARY), tanda tangan hardcode
      `'DANI BUDIANTO'`/`'MANAGER FUNDRAISING'` + gambar `siggy.jpg` → **jangan disalin**; ambil dari parameter.
    - Excel `tplDonorHistory`: header (donor no, nama, periode "dd mmm yyyy - dd mmm yyyy"), kolom: No, Tanggal, Jumlah, Keterangan, No Transaksi.
  FIELDS filter: No_Donor : String [Required], Nama_Donor : String (RO), TglAwal/TglAkhir : Date [Required, default today].
  Grid hasil (`uipTrans`): TransactionItemId, TransactionDate(ActualDate), TransactionCode, BranchCode, MutationType, Amount, Description.

### 2.7 Cek fitur yang SUDAH ada di project baru (anti-duplikasi)

| Aset | Yang ada | Catatan / cacat |
|---|---|---|
| `fundraising/donation_confirm_{router,service,schema}.py` | `GET ''` (list SD001/SD002, filter tanggal/cabang/donor/nominal), `DELETE /{transaction_id}`, `PUT /{transaction_item_id}/donor`, `POST /{id}/post-journal` (501), `GET /{id}/receipt` (501) | lihat cacat di bawah |
| `bff-api/.../fundraising/donation_confirm.py` | proxy + `branch_scope` + `require_menu('fundraising.donation.confirm')`; delete menyuntik `user_id`, `user_roles`, `user_branch_*` | OK |
| `web-vue/.../fundraising/views/DonationConfirmPage.vue` | list, Hapus, Post Jurnal, Unduh Kwitansi, Edit Donatur (modal) | kontrak edit donor salah, kwitansi 501 |
| `finance/inquiry/transaction_history/` (`router.py`, `delete.py`, `service.py`, `repo.py`) + FE `TransactionHistoryListView/DetailView` | `GET /search` (filter `donor_no`/`donor_name`), `GET /transactions/{id}` (+ jurnal), `POST /transactions/{id}/delete` (2 jalur: `authstatus='F'` hapus langsung + reverse jurnal/saldo/donortotalfund; `'T'` → `authoperationmode='D'` menunggu SPV), `/repost`, export xlsx | Menu finance; non-SPV hanya melihat transaksi inputer sendiri; bukan untuk role PHP |
| `fundraising/donors/*` + `IndividualDonorView/FormView`, `CorporateDonorView/FormView` | CRUD donatur, toggle status per donor (`PATCH …/status` → `UPDATE fund.donor SET status`), field `npwz` editable, lookup field-of-work (`fnpwz_code` sudah ada di `FieldOfWorkLookupItem`) | `toggle_status` tidak mengisi `nonactivedate/nonactiveuser` (legacy `NonAktif` juga tidak) |
| `web-vue/.../fundraising/views/DonorDetailView.vue` | **0 byte**, tidak di-route (`routes.ts` tak memuatnya); hanya muncul di commit refactor `3358eee` | kosong → hapus atau ganti (specs §4) |
| `fundraising/bsz/*` + `BszPrintPage.vue` | pola halaman cetak `window.print()` | pola untuk kwitansi / surat histori |
| `transaction.transhistoryofchanges` | historyid, transactionid, transactionno, newtransactionno, userid, processtime, changetype — data dev: `D`=72.260, `E`=2.552, `I`=377.810 | `E` dapat dipakai untuk catat ganti donatur |

**Cacat implementasi yang ada (diverifikasi dari kode):**
  - **C1 — Edit Donatur rusak.** FE `DonationConfirmPage.vue:confirmEditDonor` `PUT /api/fundraising/donation-confirm/${transaction_id}/donor`
    body `{donor_id, donor_name}`; BE rute `/{transaction_item_id}/donor` memerlukan `UpdateDonorBody{donor_no, donor_name}` (keduanya wajib) →
    `donor_no` hilang ⇒ 422; param path berisi `transaction_id`, bukan `transaction_item_id` (row punya `transaction_item_id`).
    `donation_confirm_service.update_donor`: `UPDATE accounttransactionitem SET donorid = $1` dengan `donor_no` **string** ke kolom `integer` ⇒ DataError;
    tidak mengupdate `transaction.transaction.donorid/donorno/donorname`; tidak menyesuaikan `fund.donortotalfund`; tidak ada cek status/auth/cabang donor baru; tak ada histori.
  - **C2 — Kwitansi 501** (`get_receipt` NotImplementedError) padahal FE menampilkan tombol (hanya bila `auth_status==='T'`) dan mengunduh `.pdf`.
  - **C3 — Hapus tidak membalik `donortotalfund`** (legacy `OnDelete` melakukan `DecTotalFund`); `finance/transaction_history/delete.py` melakukannya (hanya bila posted). Di dev `fund.donortotalfund` = **0 baris** → total donatur dipelihara hanya oleh jalur upload (`finance/upload/*/commit.py`); manual input `fund_collection/service.py` tidak menyentuhnya. Perlu keputusan konsistensi (D6).
  - **C4 — Role tidak konsisten:** `delete_transaction` mensyaratkan role `SPVFUND` untuk `authstatus='T'`, sedangkan seed `menu-fundraising-donation-confirm.sql` memberi aksi ke `PHP/SPVPHP/ADM` → praktis tak ada user yang lolos. `authstatus` legacy bernilai `'T'`/`'F'`; cek `== "A"` di kode tidak pernah benar.
  - **C5 —** `in_scope(TRANSACTION_ITEM…)` dipakai di edit-donor; setelah diperbaiki, donor baru juga wajib dicek in-scope cabang user (IDOR lintas cabang).

── SAVE LOGIC ringkas (target) ─────────────────────────────────
Lihat specs.md §3–§5. Semua operasi tulis dalam satu transaksi asyncpg, `SELECT … FOR UPDATE` pada `transaction.transaction`.

── SCHEMA DB (fitur 2) ─────────────────────────────────────────
ENTITIES:
  - Transaction → `transaction.transaction`: transactionid, transactionno, transactioncode, actualdate, transactiondate, branchcode, authstatus('T'|'F'),
    authoperationmode('D'=antre hapus…), isposted('T'|'F'), journalno, journalblockid, inputer, authuser, authdate, donorid, donorno, donorname,
    channelaccountno, amount, referenceno, description, paidto.
  - TransactionItem → `transaction.transactionitem`: transactionitemid, transactionid, mutationtype('C'|'D'), amount, description, accountcode, refaccountno/name, branchcode.
  - DonorTransactionItem/AccountTransactionItem → `transaction.accounttransactionitem`: transactionitemid(PK), donorid, accounttitype, accountno, fundentity, marketerid, …
  - DonorTotalFund → `fund.donortotalfund`: totalfundid, donorid, fundentity (0=total), totalamount. Sekuens `fund.seq_donortotalfund` (dipakai `upload/zis_multi_bank/commit.py:153`).
  - TransHistoryOfChanges → `transaction.transhistoryofchanges`; sekuens `transaction.seq_transhistoryofchanges`.
  - FinancialAccount → `transaction.financialaccount` (channel / produk).
RELASI: transactionitem.transactionid → transaction; accounttransactionitem.transactionitemid → transactionitem; accounttransactionitem.donorid → fund.donor.

── DISCRIMINATORS (fitur 2) ────────────────────────────────────
  - `transaction.transactioncode IN ('SD001','SD002')` + ada item `mutationtype='C'` → transaksi DONASI (list & delete; KRITIS — sudah dipakai kode baru).
  - `authstatus`: 'F' = belum otorisasi; 'T' = sudah otorisasi (legacy) ; `authoperationmode='D'` + `authstatus='F'` = antre hapus (finance history).
  - `isposted`: 'T' = jurnal sudah diposting.
  - `fundentity`: 1 ZAKAT, 2 INFAQ, 3 WAKAF; 4,5 dikecualikan dari cetak histori; **produk Qurban `ProductId==35` → fundentity efektif 6** untuk `donortotalfund`.
  - `donortotalfund.fundentity = 0` baris total gabungan.
  - `donorid = 1` ('000P0000000' HAMBA ALLAH, donor anonim) — dikecualikan dari non-aktivasi; sebaiknya juga ditolak sebagai target "ganti donatur"? (keputusan D5).

── KOMPLEKSITAS ────────────────────────────────────────────────
LEVEL:    SEDANG   ALASAN: 3–4 tabel inti, perubahan saldo donatur + audit + aturan otorisasi; satu bug existing harus diperbaiki; kwitansi butuh template baru.   WORKFLOW: CRUD + Laporan (histori) + (opsional) Approval

---------------------------------------------------------------------------------------------------
## FITUR 3 — NON AKTIVASI MUZAKKI AUTODEBET

── FITUR LIST ──────────────────────────────────────────────────
  1. Kegiatan › Non Aktivasi Muzakki Autodebet
     SUMBER:  `menus/Penghimpunan.mnu` L169–172: `OnClick='ShowFormClick'`, `StringTag='Donatur/fDonorInactivated'`
              (item tanpa `AllowedGroups` sendiri → mewarisi grup induk "Kegiatan" = `ADM;PHP;SPVPHP`)
     ROLES:   ADM, PHP, SPVPHP (legacy); usulan baru: ADM + SPVPHP saja (operasi massal; Keputusan D4)
     DIALOG:  dialogs/Donatur/fDonorInactivated.*
     MENU_KEY_KANDIDAT: fundraising.donor.inactivation

── FORM FIELDS ────────────────────────────────────────────────
DIALOG: Donatur/fDonorInactivated   (`.svr`: uipPeriode single-row, uipDonorInactivated multi-row)
FIELDS (uipPeriode):
  - TanggalAkhir : Date [Required] — Batas Tanggal Donasi Terakhir (default `IncMonth(Now, -3)`)
  - datenow      : Date [RO/internal] — hari ini (untuk validasi)
  - CountData    : Integer [RO] — Jumlah Data (hasil)
FIELDS (grid uipDonorInactivated, semua RO):
  - lasttransactiondate : Date — Tgl Transaksi Terakhir
  - donorno : String — ID Donatur ; donorname : String — Nama Donatur ; donorid : Integer (hidden/key)
SECTIONS: panel parameter ("Masukkan batas tanggal donasi terakhir, list akan memunculkan donatur yang transaksi terakhirnya <= 'Batas Tanggal Donasi Terakhir'") + tab "List Donatur Non Aktif" + action bar (Tampilkan, Export Excel, Proses Nonaktifasi, Tutup).
READ_ONLY: CountData, grid.   HIDDEN: donorid.

── UI FLOW ─────────────────────────────────────────────────────
ON OPEN: `FormSetDataEx` (tanpa param): `TanggalAkhir = IncMonth(Now,-3)`, `datenow = today`. Grid kosong sampai "Tampilkan" (sejalan rule laporan CLAUDE.md #7).
ON "Tampilkan" (`doShowList`): `TanggalAkhir > datenow` → 'Tanggal Batas tidak bisa lebih dari tanggal hari ini'; `SetDataWithParameters` → `FormSetDataEx` menjalankan `GetData` & mengisi grid + `CountData`.
ON "Export Excel" (`bExcelOnClick`): validasi sama → `GenerateFile` (template `tplDonorInactivated`): A3 = "Tanggal Batas Donasi Akhir dd-mm-yyyy"; baris mulai 6: No, Tgl Transaksi Terakhir, ID Donatur(donorno), Nama Donatur. Kosong → 'Tidak ada data laporan untuk …'.
ON "Proses Nonaktifasi" (`bNonactiveOnClick`): ⚠ referensi variabel `TanggalAkhir` tak terdefinisi di handler (NameError saat runtime — validasi tanggal tak jalan / tombol berpotensi error; **jangan ditiru**) → `ConfirmDialog("Yakin akan menonaktifkan data ini ?")` → `CallServerMethod('ProcessNonaktifasi', form.GetDataPacket())` → `ShowMessage('Data telah berhasil dinon aktifasi')` → refresh list.
ExecuteScript calls: tidak ada (semua `CallServerMethod`: `FormSetDataEx`/`GenerateFile`/`ProcessNonaktifasi`) → 3 endpoint baru (list, export, process).

── SAVE LOGIC ──────────────────────────────────────────────────
ENTRY:   `dialogs/Donatur/fDonorInactivated_data.py:ProcessNonaktifasi`  (kandidat: `GetData`)
KANDIDAT (`GetData`, juga disalin utuh di `ProcessNonaktifasi`):
  ```
  SELECT di.donorid, d.donorno, d.donorname, MAX(t.actualdate) AS lasttransactiondate
  FROM transaction t
    JOIN transactionitem ti          ON t.transactionid = ti.transactionid
    JOIN accounttransactionitem ati  ON ati.transactionitemid = ti.transactionitemid
    JOIN individualdonor di          ON di.donorid = ati.donorid
    JOIN donor d                     ON d.donorid = di.donorid AND COALESCE(d.status,'A') = 'A'
  WHERE ati.donorid IS NOT NULL AND COALESCE(di.isinternalemployee,'F') = 'F'
    AND ti.mutationtype = 'C' AND ati.donorid <> 1
  GROUP BY di.donorid, d.donorno, d.donorname
  HAVING MAX(t.actualdate) <= :TanggalAkhir          -- ORDER BY lasttransactiondate
  ```
  Catatan: hanya donatur INDIVIDU (join `individualdonor`; korporat tak pernah kandidat); hanya yang sudah pernah punya transaksi kredit
  (donatur tanpa transaksi tidak ikut); karyawan internal & donor anonim id=1 dikecualikan; tidak ada filter cabang/autodebet/komitmen.
ALUR `ProcessNonaktifasi` (1 transaksi `BeginTransaction…Commit`, Rollback bila gagal):
  1. `id_batch = nextval(migration.seq_uploadbatch)`.
  2. `INSERT INTO migration.uploadbatch (id_batch, upload_date, user_input) VALUES (id_batch, now(), UPPER(SecurityContext.UserId))`.
  3. `INSERT INTO migration.tmp_donorinactivated (id_batch, donorid, donorname, lasttrxdate)` ← hasil query kandidat (**dihitung ulang di server; daftar di grid/klien diabaikan**).
  4. `UPDATE donor d SET status='N', nonactivedate=now(), nonactiveuser=<user> WHERE EXISTS (… tmp WHERE id_batch=… AND donorid=d.donorid)`.
  5. Commit. Tidak ada jurnal, tidak ada otorisasi, tidak ada pencatatan jumlah baris terdampak, tidak ada batas jumlah.
  Tidak ada cek role di server (hanya `AllowedGroups` menu), tidak ada filter cabang (user cabang mana pun menonaktifkan donatur semua cabang).

── SCHEMA DB ───────────────────────────────────────────────────
ENTITIES:
  - `fund.donor`: status ('A'|'N'), nonactivedate timestamp, nonactiveuser varchar(30) — kolom ada di DB dev; terisi pada 35.710 dari 36.491 donor status 'N'.
  - `migration.uploadbatch`: id_batch numeric PK, upload_date, tplcode, upload_file_name, user_input varchar(20), user_auth, upload_state, verify_date, push_date, user_verify, user_push, kode_cabang. Dev: 4199 batch terakhir (2026-06-09, user ADM, tplcode ACC001 — tabel dipakai bersama modul upload lain; `tplcode` NULL untuk batch non-aktivasi legacy).
  - `migration.tmp_donorinactivated`: (id_batch, donorid) PK, donorname varchar(200), lasttrxdate timestamp — dev: **35.710 baris, 6 batch** (histori pelaksanaan legacy).
  - `fund.individualdonor.isinternalemployee` ('T' = karyawan; dev 12.917 donor).
  - Sekuens `migration.seq_uploadbatch` (dipanggil via `sutil.sequenceNextVal`; **terverifikasi ada** di DB dev: `migration.seq_uploadbatch`; juga `fund.seq_donortotalfund`, `transaction.seq_transhistoryofchanges`).
RELASI: tmp_donorinactivated.id_batch → uploadbatch.id_batch; tmp_donorinactivated.donorid → fund.donor.donorid.

── DISCRIMINATORS ──────────────────────────────────────────────
  - `donor.status = 'A'` (kandidat) → `'N'` (hasil). Kolom `nonactivedate/nonactiveuser` hanya diisi oleh proses massal ini (KRITIS: toggle per donor legacy `NonAktif` tidak mengisinya).
  - `individualdonor.isinternalemployee <> 'T'` (karyawan tak boleh dinonaktifkan massal).
  - `ati.donorid <> 1` (donor anonim HAMBA ALLAH).
  - `ti.mutationtype = 'C'` (hanya transaksi penerimaan menentukan "donasi terakhir").
  - `batas tanggal ≤ hari ini` & default `hari ini − 3 bulan`.

── DATA DEV ────────────────────────────────────────────────────
  Kandidat untuk batas = `current_date − 3 bulan`: **10.572 donatur** (bisa menonaktifkan ~29% donatur aktif sekaligus).

── KOMPLEKSITAS ────────────────────────────────────────────────
LEVEL:    SEDANG   ALASAN: query 5 JOIN + operasi massal tulis ke 3 tabel (1 di schema `migration`), risiko operasional tinggi, bukan kompleksitas akuntansi.   WORKFLOW: Laporan (preview/export) + aksi massal (Custom)

---------------------------------------------------------------------------------------------------
## 6. HAL YANG BELUM TERVERIFIKASI / DIMINTA DIKONFIRMASI SAAT BUILD
  1. Semantik `customidgenAPI.PrepareGetID/GetLastID` (modul tidak ada di repo): apakah nilai yang dikembalikan = `last_id` setelah increment? Cek dgn data: bandingkan `custom_idgen.last_id` vs nomor urut maksimum pada NPWZ legacy (di dev NPWZ kosong → tidak bisa dicek; tanyakan user / lihat DB produksi lama).
  2. (selesai) `migration.seq_uploadbatch` ada di DB dev.
  3. `transaksi/fTransactionHistoryView` (dialog core) belum dibaca — hanya dipakai sebagai referensi padanan; padanan baru = finance transaction-history detail.
  4. Binding popup `pHistoriTransaksi*` → grid `fDonaturTransactionConfirm` (inferensi, K4).
  5. `Voucher.GetDataDonor` / template RTF `KwitansiVoucherDebet` (file template tidak ada di repo) — tata letak kwitansi baru perlu contoh cetak dari user.
  6. Apakah `fund.donortotalfund` seharusnya dipelihara oleh input manual (`fund_collection`)? (C3 / D6).

---------------------------------------------------------------------------------------------------
## 7. KONTROL KEAMANAN LEGACY (catat → wajib ditambahkan di implementasi baru)

| Kontrol | Legacy | Baru (wajib) |
|---|---|---|
| Filter cabang | `EditTransaction/DeleteTransaction/PrintVoucher` membandingkan `BranchCode` baris vs cabang user (klien saja!). `EditDonor`, `ViewDonor`, **Generate NPWZ**, **Non-aktivasi** tidak punya. | `ScopeBranch`/`in_scope` di semua endpoint (server-side); donor baru di "ganti donatur" juga in-scope. |
| Otorisasi/supervisor | Hapus `AuthStatus='T'` butuh `IsSPV` (praktis selalu 0); ganti donatur tanpa cek; NPWZ & non-aktivasi tanpa cek. | Lihat specs §6 (rekomendasi maker-checker). |
| Limit | Tidak ada (non-aktivasi massal tanpa batas jumlah) | `expected_count` guard + batas maksimum opsional. |
| Pelaku | Non-aktivasi: `nonactiveuser`+`uploadbatch.user_input`. Ganti donatur/NPWZ/hapus: tidak mencatat (hapus: tak ada `transhistoryofchanges` di legacy). | `userpengubah` dari session BFF (`inputer_id`), `transhistoryofchanges` (`D`/`E`), audit_log. |
| Validasi server | Klien-only (validasi di `_intr.py`); `SimpanData` ganti donatur memakai SQL string-format. | Semua validasi di service; SQL berparameter (CAST bukan `::`). |
| Hapus/batal | Tanpa cek `IsPosted`, jurnal bisa yatim | Blokir bila `isposted='T'` / `authstatus='T'` (arahkan ke finance transaction-history). |

---------------------------------------------------------------------------------------------------
## 8. ROLE MAPPING (AMBIGU → nuwis-architect)

| Legacy | Dipakai di | Mapping ISF-App | Status |
|---|---|---|---|
| ADM | semua | ADMIN (seed fundraising memakai kode `ADM`) | OK (catatan: seed pakai `ADM`, bukan `ADMIN`) |
| PHP | menu Kegiatan, popup donor individu/korporat | `PHP` (sudah di seed) | **AMBIGU** (tidak di tabel standar) |
| SPVPHP | menu Kegiatan | `SPVPHP` (sudah di seed) | **AMBIGU** |
| BIG | popup `MenuAllDonor` (Generate NPWZ), `MenuDonorCorp` | tak ada di seed | **AMBIGU** — kemungkinan peran lama (data/IT?) |
| SPVADM | parameter | — | AMBIGU (di luar scope) |
| SPVFUND | hanya di kode baru (`delete_transaction`) | tidak ada di seed fundraising | **Tidak konsisten** (C4) |

---------------------------------------------------------------------------------------------------
## HANDOFF

→ nuwis-seed-gen:
  MENU_KEY: fundraising.donor.history     / LABEL: Histori Transaksi Donatur     / ROLES: ADM, PHP, SPVPHP (view, detail=ekspor/cetak)
  MENU_KEY: fundraising.donor.inactivation / LABEL: Non Aktivasi Donatur (Autodebet) / ROLES: ADM, SPVPHP (view, edit=proses) — usulan; legacy ADM;PHP;SPVPHP
  Reuse:   fundraising.donor.individual / fundraising.donor.corporate action `edit` → Generate NPWZ (tanpa key baru)
  Reuse:   fundraising.donation.confirm actions view/hapus/edit/detail (sudah ada; tambah aksi bila perlu)

→ nuwis-db-migrator:
  DWH_VIEWS: tidak perlu (laporan operasional langsung dari tabel `transaction.*`/`fund.*`, bukan dwh.v_*).
  MIGRATIONS: (opsional) kolom audit `fund.donor.npwz_generated_at/by`? — TIDAK wajib (pakai audit_log). Sekuens `migration.seq_uploadbatch` sudah ada. Bila otorisasi dipilih (D3-B/D4-B): seed `otorisasi.entity_config` (data, bukan tabel baru).

→ nuwis-python-builder:
  ENDPOINTS (api-python, prefix `/api/fundraising`):
    POST /donors/individual/{donor_id}/generate-npwz   | POST /donors/corporate/{donor_id}/generate-npwz
    GET  /donors/{donor_id}/transactions?begin&end[&page&page_size]   (+ GET …/transactions/export.xlsx)
    GET  /donation-confirm/{transaction_id}              (detail)
    PUT  /donation-confirm/items/{transaction_item_id}/donor   (perbaiki kontrak — C1)
    GET  /donation-confirm/{transaction_id}/receipt      (implement — C2)
    GET  /donors/inactivation/candidates?cutoff_date      (+ /export.xlsx)
    POST /donors/inactivation/process                      (cutoff_date, expected_count)
  DISCRIMINATORS: lihat bagian DISCRIMINATORS tiap fitur di atas (NPWZ: custom_idgen 'DONOR.EconomicSector'; transactioncode SD001/SD002;
    authstatus T/F; isposted T/F; fundentity 1/2/3 (+4,5 dikecualikan cetak; Qurban product 35 → 6); donor.status A/N; isinternalemployee; donorid=1).

→ nuwis-ui-builder:
  PAGE_TYPE: Generate NPWZ = aksi baris + modal konfirmasi di list donor (form-less);
             Histori Donatur = laporan (tombol "Tampilkan", tanpa auto-load);
             Konfirmasi Donasi = perbaikan (detail drawer, edit donor, cetak kwitansi);
             Non Aktivasi = laporan + aksi massal (preview → konfirmasi).
  FIELDS: lihat tiap fitur. FILTERS: Histori: donor (SearchSelect by donor_no), begin/end (DateField); Non-aktivasi: cutoff_date (DateField, ≤ hari ini).

==== END MIGRATION_ANALYSIS ====
