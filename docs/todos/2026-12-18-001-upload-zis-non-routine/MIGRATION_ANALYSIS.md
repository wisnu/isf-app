# MIGRATION_ANALYSIS — Upload Data Penerimaan ZIS Non Rutin

> Catatan model: modul ini memuat jurnal akuntansi bertingkat (SDULBA: bank D + produk C + SetTotalFund + rollback via
> otorisasi) dan 3 dialog saling-linked. Review ulang oleh model `opus` direkomendasikan sebelum implementasi commit/rollback.
> Catatan path: `docs/legacy-apps/` tidak ada di worktree (tidak ter-track); dibaca read-only dari
> `/home/ubuntu/workshop/isf-app/docs/legacy-apps/core/`. Di legacy, file dialog **datar** (`dialogs/Transaksi/fX_intr.py`,
> `fX_data.py`, `fX.svr`, `fX.dfr`), bukan subfolder. Semua `file:line` di bawah relatif terhadap `core/dialogs/Transaksi/`.

```
==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/core/
PORTAL:  zakat
SCOPE:   Upload Data Penerimaan ZIS Non Rutin (single-bank, 1 produk default) + List/Hapus batch
TANGGAL: 2026-12-18
```

## 1. Ringkasan Alur

```
[Form Upload] fFundCollectionUploadBank (menu "Upload Data Penerimaan ZIS Non Rutin", ACC)
   pilih Bank -> GetBankDefaultInfo (produk default + donatur default)
   Cari File  -> FormSetDataEx(parse xls/csv per bank) -> preview grid + validasi per baris
   Proses Transaksi -> IsRequiredComplete (client) -> save()
        save(): otorisasi.storeDataPacket  kode_entri=TRANS042, id_peran=SPVKEU, tabel BatchUpload   (BELUM ada INSERT ke tabel bisnis)
   -> antrian Otorisasi (SPVKEU)
   Supervisor setuju -> authorize(): buat donor baru, BatchUploadBank(B), BatchUploadItem, Transaction SDULBA + jurnal per baris
[List] fFundCollectionUploadList (menu "List Upload Data Penerimaan ZIS Non Rutin") -> daftar batch (B & M) yang SUDAH ter-authorize
   -> View (fFundCollectionUploadView, type B)  | MultiView (type M)
   -> Hapus -> save(): otorisasi TRANS045 (SPVKEU) -> authorize(): rollback SQL (hapus transaksi+jurnal, kurangi saldo)
```

Keterkaitan: `Bank` = form upload; `List` = daftar batch (shared dengan Multi Bank via `BatchUploadType`); `View` = detail + hapus
batch **type B** (Non Rutin). `MultiView` = padanan untuk type M (sudah dimigrasi sebagai `zis_multi_bank`).

## 2. FITUR LIST

| # | Caption (legacy) | Menu Name | ROLES (legacy → isf-app) | DIALOG | MENU_KEY_KANDIDAT |
|---|---|---|---|---|---|
| 1 | Upload Data Penerimaan ZIS Non Rutin | `TR0037B` (duplikat dgn Rutin) — `Transaksi.mnu` ±L214-218 | `ACC` → ACC | `dialogs/Transaksi/fFundCollectionUploadBank.*` | `finance.upload.zis_non_routine` |
| 2 | List Upload Data Penerimaan ZIS Non Rutin | `TR0016A` — `Transaksi.mnu` ±L311-315 | **TIDAK ADA `AllowedGroups`** → mewarisi parent "Transaksi" `ADM;SPVKEU;KEU;ACC;SPVACC` — **AMBIGU** (lihat Pertanyaan #2) | `fFundCollectionUploadList.*` → `fFundCollectionUploadView.*` | `finance.upload.zis_non_routine_list` |
| 3 | (aksi) Hapus batch Non Rutin | — (context menu `popupmenus/transaksi/pListUploadFundTrans`, `List_intr.py:34 DeleteTransaction` → `View.Show(2)`) | otorisasi SPVKEU | `fFundCollectionUploadView.*` | aksi `delete` pada `finance.upload.zis_non_routine_list` |

Tidak ada MenuItem yang tak dikenal. Kode role semuanya ada di tabel mapping (ACC, KEU, SPVKEU, ADM, SPVACC — **SPVACC tidak ada di tabel mapping role, tandai AMBIGU → laporkan ke nuwis-architect**).

## 3. FORM FIELDS

### Dialog: `Transaksi/fFundCollectionUploadBank` (uipTransaction/uipTransactionItem/uipInfo — `.svr`, `.dfr`)

Header (yang tampil di screenshot — `.dfr:130-460`):

| Field | Tipe | Required | Caption / Perilaku |
|---|---|---|---|
| `LBank.AccountNo` (+`AccountName`,`BankAccountNo`,`LBank.BankName`,`BankCode`) | lookup `BankCash` | Required (`_intr.py:160-164`) | "Bank" — lookup rekening bank (2 baris kode+nama). Setelah pilih → `GetBankDefaultInfo` (`_intr.py:90-104`, `_data.py:444-485`) |
| `DefaultProductName` (+`DefaultProductId`) | String (ReadOnly) | Required — harus terisi (`_intr.py:166-168`) | "Nama Produk Default" = `cashaccount.productid` → `product.productname` |
| `DefaultDonorName` (+`DefaultDonorId`) | String (ReadOnly) | auto | "Nama Donatur Default" = `ParameterGlobal.DEF_DONOR` → `VDonor` (dev: id 1) |
| `FileLocation` | String(400) ReadOnly | Required (lewat "Cari File") | "Lokasi File" + tombol "Cari File" (`_intr.py:54-87`) |
| `Description` | String(100) | **Required** (`_intr.py:170-172`) | "Keterangan" — header batch |

Field `.svr` lain (BranchCode, Inputer, TransactionDate, ActualDate, Amount, ReceivedFrom, BudgetCode, InvestmentAccountNo, TransactionType, FundEntity, LEmployee.*, LBatch.*…) = **sisa clone dari form kas masuk, tidak ditampilkan / tidak dipakai** di jalur Non Rutin; hanya `Inputer`, `BranchCode`, `TransactionDate` diisi default (`_data.py:26-36`). Jangan dimigrasi.

Grid "List Transaksi" `uipTransactionItem` (`.svr:174-213`):

| Field | Tipe | Caption |
|---|---|---|
| `No` | integer | No |
| `NomorRekening` | varchar(20) | Nomor Rekening (= `BankAccountNo` bank terpilih, bukan dari file) |
| `Tanggal` | timestamp | Tgl Transaksi |
| `Description` | varchar(500) | Keterangan Transaksi |
| `Nominal` | double | Nominal Transaksi |
| `DonorNameFromDesc` | varchar(200) | Nama Donatur (hasil ekstraksi regex) |
| `IsDonorRegistered` | varchar(1) T/F | Status Nama Donatur |
| `ProcessMessage` | varchar(100) | Keterangan Proses Upload |
| `DonorId` | integer (hidden) | — |

Footer `uipInfo`: `TotalRecord` ("Total Data"), `TotalAmount` ("Total Nominal"). Tombol: **Proses Transaksi**, **Batal**, **Download Template** (`_intr.py:34-52`, `_data.py:487-514 GetTemplate` → template Excel `tplUploadCollBank`, **biner, tidak terbaca — perlu minta file ke user**).
Hint kuning (3 baris, `.dfr:419-447`): pilih rekening bank; pilih file via 'Cari File'; lengkapi keterangan.

SECTIONS: tidak ada tab; satu panel `pTransaction` (header) + grid + `pInfo` + `pAction`.
READ_ONLY: DefaultProductName, DefaultDonorName, FileLocation, TransactionNo/Date.
HIDDEN (tersimpan): `Inputer` (=`UserId`), `BranchCode` (=`GetUserInfo()[4]`), `DefaultProductId`, `DonorId` per baris.

### Dialog: `fFundCollectionUploadList`
Filter: `BeginDate`, `EndDate` (default Now-60 s/d Now — `List_data.py:18-19`), "Apply Filter". `BranchCode` ada di `uipFilter` **tetapi TIDAK dipakai di WHERE** (lihat §10 keamanan).
Kolom (`List_data.py:101-176`): Tanggal Upload, User Upload, Jumlah Item, Total Nilai Transaksi, Jenis Upload (`B`=Upload Bank / `M`=Upload Multi Bank), Kode Rekening, Nomor Rekening (muncul 2×), Nama Rekening, Keterangan.

### Dialog: `fFundCollectionUploadView` (detail batch type B)
Header: Bank, Nama Rekening, No Rek, Tgl Upload, User Upload, Keterangan; grid: No, Tgl Transaksi, Keterangan, Nominal, **Nomor Transaksi**, Status Donatur (`0`=donatur default, `1`=terdaftar, `2`=baru dibuat), Nama Donatur; footer Total Data/Nominal. Tombol "Hapus Transaksi" hanya bila `Show(mode=2)` (`View_intr.py:33-35`).

## 4. FILE FORMAT UPLOAD (`Bank_data.py:21-390`) — dispatch per **kode bank**, bukan per nama kolom

Ekstensi dialog: `.xls` / `.csv` (`_intr.py:56`). Parser dipilih berdasar `LBank.BankCode`:

| BankCode (tabel `transaction.bank`) | Format | Baris mulai | Kolom dibaca | Filter baris | Tanggal | Nominal |
|---|---|---|---|---|---|---|
| `001` Bank Mandiri (`_data.py:55-154`) | XLS (pyFlexcel) | **baris 2** (row 1 = header); loop sampai sel kol-1 kosong **2 baris berturut-turut** | kol1 tgl(tak dipakai), **kol2 = value date (`d/m/Y`)** = TransactionDate, kol3 = Description, kol4 = ref (dibaca tapi **tak disimpan**), kol5 = Debit, kol6 = Kredit | hanya `Kredit > 0` | `split("/")` → d,m,y; `EncodeDate` | `float(str.replace(",",""))` |
| `002` Bank Syariah Indonesia `.xls` (`:156-266`) | XLS | **baris 13**; stop bila kol-1 kosong 2 baris | kol1 tgl `YYYY-MM-DD…`(`[:10]`, strip `-`), kol2 ref, kol3 Description, kol5 nominal, kol6 DB, kol7 **'CR'** | hanya kol7 == `CR` | `struct.unpack('4s2s2s')` YYYYMMDD | str → hapus `,`; bisa numerik |
| `002` BSI `.csv` (`:268-388`) | CSV (split `,` naif) | skip baris 1-11; mulai **baris 12**; stop bila `len(split)<=1` | [0] ref, [1] tgl `YYYYMMDD`, [3] mnemonic, [4] nominal, [6] Description | hanya mnemonic == **'K'** (kredit) | `YYYYMMDD` | `float(lsData[4])` |
| bank lain (003 Taspen, 004 LinkAja, 005 Permata, 006 Nano …) | **tidak ada cabang** → tidak ada baris dibaca, tanpa pesan error ("Tidak ada data transaksi yang dapat diproses") | — | — | — | — | — |

Perbandingan **vs "bank statement parser"**: legacy Non Rutin *adalah* parser mutasi rekening koran mentah (format bank apa adanya), bukan template terstandar. Multi Bank legacy (`fFundCollectionUploadMulti_data.py:87-140`) memakai **template tunggal** `tplUploadCollMulti`: kol1=No rekening, kol2=tgl `d/m/Y`, kol3=desc, kol4=ref, kol5=TotalKredit, kol6-19 = 14 produk. Non Rutin tidak punya kolom produk (produk = default bank).

Batas: tidak ada limit ukuran/baris, tidak ada validasi ekstensi di server (hanya filter dialog client).

Mapping field setelah parse (semua jalur sama): `Tanggal`=tgl; `NomorRekening`=`BankAccountNo` terpilih; `Description` (newline dihapus, strip; **jika kosong → `ProductName`**); `Nominal`; `DonorId`=donor default; `IsDonorRegistered`='F'.

## 5. DONATUR & PRODUK DEFAULT

- **Produk default** (`_data.py:444-485 GetBankDefaultInfo`; `script_modules/FinancialAccount.py:108-125 GetDefaultProductAccount`): `transaction.cashaccount.productid` → `transaction.product`; rekening produk = `productaccount(productid, branchcode=cabang inputer, currency=IDR)`. Bila `productid` kosong → error "Bank yang dipilih belum memiliki produk default". Dev DB: 41 dari 46 `cashaccount` punya `productid`. Tidak ada fallback ke cabang '001' di legacy (kode baru `_resolve_product_account` Multi Bank punya fallback '001' — keputusan, lihat Pertanyaan #6).
- **Donatur default**: `transaction.parameterglobal` `kode_parameter='DEF_DONOR'` → `nilai_parameter` (dev = `1`) → `VDonor`. `BankCash.DefaultDonorId` **dikomentari/tidak dipakai** (`_data.py:463-464`).
- **Pencocokan nama donatur → "Status Nama Donatur"** (`_data.py:393-402, 136-145, 416-442`):
  - Regex berurutan pada `Description.upper()` (urutan legacy, first-match, `break` setelah match pertama):
    1. `DARI\s+(?P<NAMA>\D+)\s+TRANSFER`
    2. `TRANSFER\s+DARI\s+(?P<NAMA>\D+)`
    3. `TRANSFER\s+SMS\s+DARI\s+(?P<NAMA>\D+)`
    4. `TRF\s+DARI\s+(?P<NAMA>\D+)`
    5. `TRF\s+DARI\s+-\s+(?P<NAMA>\D+)` ← **tak pernah tercapai** (pola 4 menang & `\D+` menelan `- `) → bug legacy; modul `zis_multi_bank/parse.py:17-23` sudah memperbaiki urutan.
  - `NAMA = match.group('NAMA').strip()` → `DonorNameFromDesc`.
  - Lookup exact (case-sensitive) ke dict `{DonorName.replace('"','').strip(): …}` dari `fund.Donor JOIN fund.IndividualDonor` (tanpa filter status, **semua** donor individu). Ada → `DonorId` donor tsb, `IsDonorRegistered='T'`. Tak ada → tetap donor default, `IsDonorRegistered='F'`, `DonorNameFromDesc` terisi → nama akan dibuat sebagai **donatur baru** saat authorize.
  - Tak ada pola cocok → `DonorNameFromDesc=''`, donor default (tidak buat donor baru).
  - UI: T = "terdaftar", F + nama = "baru" (akan dibuat), F tanpa nama = "default".

## 6. VALIDASI & "Keterangan Proses Upload" (`ProcessMessage`)

Per baris (`_data.py`, ketiga cabang):
| Kondisi | `ProcessMessage` | Sumber |
|---|---|---|
| default | `Valid` | `:98,206,326` |
| `PeriodHelper.CheckDatePermit(tgl)` gagal (periode ditutup/di luar izin) | teks exception | `:104-106,211-214,331-334` |
| ada `BatchUploadItem` dgn `(TransactionDate, Description, Amount)` sama — **global, semua batch, semua bank/type, tanpa ReferenceNo** | `Data sudah pernah di upload` | `:113-120` |
| error parse (angka/tanggal salah) pada BSI/CSV | exception → seluruh proses dibatalkan (`ConRead('Err')` lalu raise), **bukan** per baris | `:257-260,378-382` |
(Mandiri: tidak ada try/except → `split("/")`/`float('None')` di debit kosong akan meledak tanpa pesan baris; **risiko legacy**.)
Catatan: bila pesan periode & duplikat sama-sama terjadi, duplikat menimpa pesan periode (1 pesan/baris).

Client-side saat "Proses Transaksi" (`_intr.py:156-193 IsRequiredComplete`), urut:
1. Bank belum dipilih → "Peringatan. Anda belum memilih Bank Transaksi"
2. `DefaultProductName` kosong → "Produk untuk bank yang dipilih belum di setting. Silahkan setting produk pada parameter bank"
3. `Description` kosong → "Keterangan belum diinput. Silahkan input data keterangan"
4. 0 baris → "Tidak ada data transaksi yang dapat diproses. Silahkan pilih file…"
5. Per baris: `NomorRekening != BankAccountNo` → "Transaksi Nomor N, Nomor Rekening yang di upload tidak sesuai dengan bank yang dipilih" (**tak pernah terjadi** — `NomorRekening` diisi dari bank terpilih, bukan file; validasi mati)
6. Per baris `ProcessMessage != 'Valid'` → "Transaksi Nomor N tidak valid, {pesan}" → seluruh batch diblok (all-or-nothing; tidak ada "lewati baris invalid").
Server `save()` **tidak** memvalidasi apa pun (hanya menyimpan packet ke otorisasi) → **tidak ada validasi server-side di legacy** (implementasi baru wajib menambah; checklist B6/B12).
Setelah sukses: "Data berhasil disimpan. Silahkan diotorisasi".

## 7. SAVE LOGIC

### 7a. SIMPAN (`Bank_data.py:762-797 save`) — hanya enqueue otorisasi
```
ENTRY: fFundCollectionUploadBank_data.py → save()
 1. config.BeginTransaction()
 2. otorisasi.prepareParameterOtorisasi(params); kode_entri='TRANS042'; keterangan='Upload Data Transaksi Penghimpunan ZIS Non Rutin'
    id_peran='SPVKEU'; nama_tabel='BatchUpload'; tipe_key=1; key_string=nama file (split '\\')[-1]
 3. app.rexecscript('enterprise','api/otorisasi.storeDataPacket', packet)   # seluruh packet (header+item+info) diserialisasi
 4. Commit / Rollback → returns Is_Error/Error_Message
```
Tidak ada INSERT ke tabel bisnis pada tahap ini. Tidak ada limit transaksi/batas nominal; tidak ada cek duplikat file (key_string = nama file tanpa unique check).

### 7b. AUTHORIZE / EXECUTE (`Bank_data.py:546-760 authorize`) — dieksekusi saat SPVKEU menyetujui
```
 1. Prepare batch per tanggal: BatchHelper.GetBatchUser(tgl) -> TransactionBatch (1 per tanggal unik)           [:561-573]
 2. oBank = BankCash(AccountNo); oProductAccount = oBank.GetDefaultProductAccount(BranchCode inputer)           [:582-584]
    oDonorDefault = DEF_DONOR                                                                                    [:585]
 3. oBatchUpload = CreatePObject('BatchUploadBank')  (BatchUploadType='B'): AccountNo, BranchCode, Description  [:590-593]
 4. Per baris: BatchUploadItem{BatchId, TransactionDate, Amount, Description(backtick dibuang), ValidationStatus='F',
    DonorId, DonorNameFromDesc, ProductId=DefaultProductId, IsCreateNewDonor='T' bila (IsDonorRegistered='F' & nama!='') }
    nama donor baru di-dedup dalam dict; JoinDate = tanggal transaksi terawal                                    [:603-642]
 5. GenerateNewDonor -> rexecscript('fund','services/create_nonemployee_individualdonor') -> {nama: DonorId}      [:519-544,647]
 6. Per baris -> Transaction via oBatch.NewTransaction('SDULBA'):                                                 [:656-754]
      Inputer=aInputer, BranchCode=aBranchCode, ReferenceNo='' (kosong), Description, DonorNo/Name/Id, ChannelCode='A',
      ActualDate=tgl, Amount
      KREDIT: CreateDonorTransactionItem(productAccount, donor) SetMutation(Amount, rate 1.0); SetJournalParameter('10');
              SetCollectionEntity(FundEntity); PercentageOfAmil = product.PercentageOfAmilFunds; donor.AddTransaction (DonorTotalFund)
      DEBET : CreateAccountTransactionItem(oBank) SetMutation('D', Amount); SetJournalParameter('10')
      GenerateTransactionNumber(oBank.CashCode); AutoApproval(); CreateJournal(); TransHistoryOfChanges ChangeType='I'
      BatchUploadItem.TransactionId/TransactionNo diisi
 7. Header: TotalAmount, TotalRecord, UploadUser=aInputer, BranchCode=aBranchCode, AuthorizedUser=UserId (supervisor)   [:756-760]
 8. Commit/rollback: framework otorisasi (di luar fungsi) — tidak eksplisit di kode ini
```
FundEntity = `MAPEntity[product.FundCategory or 'I']` dengan `{'Z':1,'T':2,'I':2,'W':3,'A':4,'N':5}` (`:12`). `JournalCode='10'` hardcode (tabel `dictJournalCode` semua '10', blok if/else dikomentari).

### 7c. HAPUS (`View_data.py:155-190 save`, `:99-153 authorize`, `:226-347 SQL_RESOURCES`)
- Request: otorisasi `TRANS045` "Hapus Data Transaksi Penghimpunan ZIS Non Rutin", `id_peran='SPVKEU'`, `nama_tabel='BatchUpload'`.
- Authorize = SQL flow 16 langkah: isi `tmp_TransactionGroup` (transaksi SDULBA dalam batch, hanya `accounttitype='D'`) → `SELECT … FOR UPDATE NOWAIT` pada `DonorTotalFund` & `FinancialAccount` → `DonorTotalFund.totalamount -= amount` (per fundentity **dan** fundentity=0) → `FinancialAccount.balance -= amount` (bank/channelaccountno **dan** rekening produk) → DELETE Journal/JournalItem/JournalBlock/Transaction/TransactionItem/AccountTransactionItem/BatchUpload/BatchUploadItem → INSERT `TransHistoryOfChanges` ChangeType='D'.
- **Tidak ada guard** terhadap batch yang sudah direkonsiliasi / dipakai periode tertutup / transaksi sudah di-cancel (lihat §10).

## 8. SCHEMA DB (`app.mdt` + `\d` di `mziss_laz_dev`, read-only)

ENTITIES:
- `BatchUpload` → `transaction.batchupload` (`app.mdt:10502`): `batchid, accountno, transactionid, uploaduser, uploaddate, totalamount, batchuploadtype, branchcode, authorizeduser, description, totalrecord, filename, authstatus(default 'P')`. Subclass `BatchUploadBank` (classifier `'B'`, `app.mdt:10784-10796`) & `BatchUploadMulti` (`'M'`).
- `BatchUploadItem` → `transaction.batchuploaditem`: `batchitemid, batchid, transactionid, transactionno, amount, transactiondate, description, authstatus, authaction, validationstatus, donorid, productid, referenceno, donornamefromdesc, iscreatenewdonor, bankaccountno, accountno, amount<14 produk>`. Non Rutin hanya memakai `amount, transactiondate, description, validationstatus, donorid, donornamefromdesc, iscreatenewdonor, productid, transactionid, transactionno` (kolom produk/bankaccountno/referenceno NULL).
- `Transaction` (`transaction.transaction`, `transactioncode='SDULBA'`, `channelcode='A'`, `channelaccountno`=rekening bank, `batchid`), `TransactionItem`, `AccountTransactionItem`, `Journal/JournalItem/JournalBlock`, `DonorTotalFund`, `FinancialAccount`, `TransHistoryOfChanges`.
- `fund.donor`, `fund.individualdonor` (donor baru), `fund.custom_idgen` (DONOR no).
- `transaction.cashaccount` (`productid`, `cashcode`, `bankcode`, `bankaccountno`), `transaction.parameterglobal` (`DEF_DONOR`), `transaction.bank`.
RELASI: `batchuploaditem.batchid → batchupload.batchid`; `batchuploaditem.transactionid → transaction.transactionid`; `batchupload.accountno → financialaccount/cashaccount.accountno`; `cashaccount.productid → product.productid`; `productaccount(productid, branchcode)` → `financialaccount.accountno`.

Data dev: `batchupload` type B = **1990** batch (2013-12-17 s/d 2026-01-05, semua `authstatus='A'`, `filename` kosong pada sampel terbaru); type M = 494. Transaksi `SDULBA` = 57.669 baris. Tidak ada batch `authstatus='P'` (batch menunggu otorisasi hidup di tabel otorisasi, bukan batchupload).

## 9. DISCRIMINATORS (KRITIS)

| Kolom | Nilai | Arti |
|---|---|---|
| `transaction.batchupload.batchuploadtype` | **`'B'`** | **Upload Bank = Non Rutin** (list: "Upload Bank") |
| `batchupload.batchuploadtype` | `'M'` | Multi Bank (jangan tercampur — `list_batches` Multi Bank hardcode `'M'`) |
| `transaction.transactioncode` | **`'SDULBA'`** | transaksi hasil Non Rutin (Multi Bank = `'SDMULTI'`, Rutin HC = lihat modul hc_zis, penghimpunan manual `'SD001'`) |
| `batchupload.authstatus` / `batchuploaditem.authstatus` | `'A'` | sudah ter-authorize/posted (isf-app: commit langsung `'A'`; otorisasi.submission yg menahan) |
| `batchuploaditem.validationstatus` | legacy Non Rutin `'F'`; modul Multi Bank baru `'T'` | **inkonsisten** — tentukan satu (Pertanyaan #8) |
| `batchuploaditem.iscreatenewdonor` | `'T'`/`'F'` | donor baru dibuat dari nama hasil ekstraksi |
| `accounttransactionitem.accounttitype` | `'D'` item produk (penghimpunan) / `'A'` item bank | dipakai filter rollback |
| `transactionitem.parameterjournalid` | `'10'` | kode jurnal hardcode semua sisi |
| `transaction.channelcode` | `'A'` | channel auto/upload |
| `fundentity` | map `Z→1,T→2,I→2,W→3,A→4,N→5` (default `'I'`→2); `fundentity=0` = total donor | `DonorTotalFund` diupdate 2 baris: entitas spesifik + 0 |
| otorisasi `kode_entri` | `TRANS042` upload, `TRANS045` hapus (Multi Bank = TRANS046/047) | kode legacy; isf-app pakai `entity_type` |
| `parameterglobal.kode_parameter` | `DEF_DONOR` | donor default |
| `bank.bankcode` | `001` Mandiri, `002` BSI | dispatch format parser |

## 10. LOGIKA KEAMANAN LEGACY (untuk implementasi baru)

| Kontrol | Legacy | Implementasi baru wajib |
|---|---|---|
| Maker-checker | ✅ TRANS042/045, peran `SPVKEU` | `save_and_submit` + approve; hapus juga via submission |
| Filter cabang list | ❌ `BranchCode` filter ada di UI tapi **tidak** di WHERE (`List_data.py:94-96`) → semua cabang terlihat | **wajib** `branch_scope` + `add_branch_filter` (checklist A3/A11) |
| Cabang posting | dari `GetUserInfo()[4]` client packet (dapat dimanipulasi) | `_resolve_branch()` dari session; jangan percaya payload |
| Pelaku | `Inputer`=UserId (dari client packet), `UploadUser`, `AuthorizedUser`=supervisor | `inputer_id` dari session BFF; `authorized_user` dari approver |
| Validasi server | ❌ tidak ada di `save()` (semua di client) | revalidasi server penuh: rekening bank, periode, duplikat, nominal >0, desc wajib, total = Σ item |
| Limit nominal | ❌ tidak ada | otorisasi `save_and_submit` cek limit SDULBA (lihat Pertanyaan #5) |
| Siapa boleh hapus | siapa pun yang membuka List + `Show(2)`; tetap butuh SPVKEU | sub-key `delete` + maker-checker + cek konflik hapus ganda (seperti `has_pending_delete_submission`) |
| Duplikat | global tanpa bank/ref | tentukan key duplikat (Pertanyaan #4) |
| Guard hapus | ❌ tak cek rekon/periode tutup | cek `assert_posting_date_open` untuk tgl transaksi batch saat delete |
| Kredensial | — | tidak ada DSN/credential di sumber legacy yang dibaca |

## 11. PEMBANDING isf-app (kode baru)

| Aspek | ZIS Rutin `hc_zis` | **ZIS Multi Bank `zis_multi_bank`** | Upload Penghimpunan `collection` |
|---|---|---|---|
| Legacy | `fUploadHCTrans` | `fFundCollectionUploadMulti` | (flow draft/approve baru, bukan legacy murni) |
| Router | `/finance/upload/hc-zis` | `/finance/upload/zis-multi-bank` (`router.py`) | `/finance/upload/fund-collection` (`transaction/_shared`) |
| Alur | parse → submit → otorisasi.submission → dispatcher | parse → `POST /submit` → `otorisasi_svc.save_and_submit('zis_multi_bank_upload')` → dispatcher `commit.create_from_payload` (`:181-488`) | draft batch `authstatus='P'` → `/batches/{id}/approve` (`commit.approve_batch_background`) |
| Hapus | `hc_zis_delete` | `zis_multi_bank_delete` → `commit.delete_from_payload` (`:490+`, `FOR UPDATE NOWAIT`) | — |
| Discriminator | tabel `humancapitalbatch*`, `'R'` | `batchuploadtype='M'`, `SDMULTI` | **insert `batchuploadtype='M'`** (`_shared/repository.py:42`) ⚠ |
| TX code limit | — | `ENTITY_TRANSACTION_CODE['zis_multi_bank_upload']='SDMULTI'` (`authorization/service.py:451`) | `'upload_penghimpunan':'SDULBA'` **sudah terdaftar** (`:450`) tapi tidak ada dispatcher `upload_penghimpunan` — placeholder |

### Legacy Bank (Non Rutin) vs Multi — seberapa mirip?

| Aspek | Non Rutin (`Bank`) | Multi Bank (`Multi`) | Reuse? |
|---|---|---|---|
| File | statement bank mentah, format per bank (001/002) | template tunggal 19 kolom | **Beda** — butuh parser baru |
| Rekening | 1 bank dipilih di form | per baris (kol1) | **Beda** (pilih bank di UI) |
| Produk | 1 produk default bank (`cashaccount.productid`) | 14 kolom → 14 produk hardcode (id 518,5,141,…) | **Beda** (1 sisi kredit/baris) |
| Donatur | regex nama + default donor + buat baru | **identik** (`GetListSearchPattern`, `GetDefaultDonor`, `GenerateNewDonor`) | **Reuse penuh** (`DONOR_PATTERNS`, `extract_donor_name`, `get_individual_donor_map`, `_create_nonemployee_individual_donor`, `_upsert_donor_total_fund`) |
| Validasi | periode + duplikat | periode + duplikat(+ref) + rekening terdaftar + total=Σ produk | Reuse periode & dup |
| Transaksi | `SDULBA`, ref `''` | `SDMULTI`, ref dari file | Beda kode; logika posting sama |
| Header batch | `BatchUploadBank` `'B'`, `accountno` terisi | `BatchUploadMulti` `'M'`, `accountno` NULL, `filename` | Beda discriminator |
| Otorisasi | TRANS042/045 | TRANS046/047 | Pola identik |
| List/View | List bersama (B & M) | List bersama | List legacy satu; isf-app Multi Bank sudah punya list `'M'` |

**Kesimpulan**: Non Rutin ≈ Multi Bank **dengan 1 rekening & 1 produk**, kecuali parser (bank-specific). ~70% reuse pada commit/donor/validasi/otorisasi/list/hapus.

## 12. REKOMENDASI

- **Naming** (English): slug `zis-non-routine`; folder api `.../finance/upload/zis_non_routine/` (`router.py, schema.py, service.py, repository.py, parse.py, commit.py, template.py`); URL `/finance/upload/zis-non-routine` (+ `/list`, `/:id`); API `/api/finance/upload/zis-non-routine/{template,banks,parse,submit,batches,batches/{id}}`; `entity_type`: `zis_non_routine_upload` & `zis_non_routine_delete`; menu key `finance.upload.zis_non_routine` & `finance.upload.zis_non_routine_list`; Vue `views/upload/zis-non-routine/UploadZisNonRoutineView.vue`, `UploadZisNonRoutineListView.vue`, `UploadZisNonRoutineDetailView.vue`; route names `finance-upload-zis-non-routine[-list|-detail]`. Kolom JSON: `bank_account_no`, `transaction_date`, `description`, `amount`, `donor_name_from_desc`, `is_donor_registered`, `donor_id`, `process_message`. `transactioncode 'SDULBA'` & nilai Islami tidak diterjemahkan.
- **Reuse vs baru**: modul **baru** `zis_non_routine/` yang **meng-import helper** dari `zis_multi_bank` (refactor kecil: pindahkan `DONOR_PATTERNS`/`extract_donor_name`, `_create_nonemployee_individual_donor`, `_upsert_donor_total_fund`, `_get_default_donor`, `_next_donor_no`, `get_individual_donor_map`, `get_default_donor_id` ke `upload/_shared/` agar tidak duplikat). **Jangan** menumpang endpoint Multi Bank (parser, discriminator, tx code, produk berbeda). Daftar list/hapus: `batchuploadtype='B'` (query list baru; jangan ubah list Multi Bank).
- **Workflow type**: **Approval batch** (maker-checker; entity_type baru didaftarkan di `authorization/service.py:_register_defaults`, `ENTITY_TRANSACTION_CODE` → `SDULBA`, `ENTITY_AMOUNT_EXTRACTOR` → Σ `rows[*].amount` **dihitung ulang server**, + seed `otorisasi.entity_config` + renderer payload drawer + `needs` `SubmissionHistoryView`/`AuthorizationView` label).
- **Kompleksitas**: **TINGGI** — posting jurnal bertingkat + rollback `FOR UPDATE NOWAIT`, 3 parser bank, donor auto-create, 10+ tabel. (Reuse menurunkan ke SEDANG dari sisi kode baru.)
- **UX — konsisten dengan Upload ZIS Rutin/Multi Bank** (`UploadZisRoutineView.vue`, `UploadZisRoutineListView.vue`; referensi lebih lengkap: `zis-multi-bank/*`):
  - `PageHeader` (title + subtitle); `Alert` untuk error; fase `phase: 'idle'|'preview'|'submitted'` (`shallowRef`).
  - Card form header slate-800 + judul uppercase + tombol "Download Template" di kanan (pola Multi Bank); input: `SearchSelect` Bank (menampilkan kode+nama+no rek), field readonly Produk Default & Donatur Default (terisi dari `GET /banks/{account_no}/defaults`), `<input type=file accept=.xls,.xlsx,.csv>`, `Input` Keterangan (uppercase, maxlength 200, wajib), hint 3 poin sebagai `Alert` info.
  - Tombol "Baca & Validasi File"; ringkasan 3 kartu (Total Data / Total Invalid / Total Nominal); tab "Data Upload (n)" & "Data Invalid (n)"; **`TablePagination` di atas tabel** (25/50/100), tabel `data-table`: No, Status(Valid/Invalid badge), Tgl (`dmy()`), Keterangan, Nominal (kanan, `tabular-nums`), Nama Donatur, Status Donatur (badge biru terdaftar / amber baru / abu default), Keterangan Proses Upload.
  - Tombol "Proses Transaksi" (emerald) disabled bila ada baris invalid / total 0; toast sukses/gagal; state `submitted` (hijau) menampilkan Submission ID + status + tombol "Lihat Daftar Upload ZIS Non Rutin"/"Upload File Lain".
  - List: toolbar filter `DateField` Dari/Sampai + search + "Tampilkan" (**tanpa auto-load**, empty-state prompt), `TablePagination` di atas, kolom ID, Tgl Upload, User, File, **Bank/Rekening**, Keterangan, Jumlah Item, Total Nominal, Status; aksi Lihat Detail (Eye) & Hapus (`Modal` konfirmasi "Ajukan Hapus", `v-if` by auth store). Detail view: header batch + tabel item + No Transaksi.
  - ⚠ Catatan temuan: `UploadZisRoutineView.vue` memanggil `/api/transaction/upload/hc-zis/parse` & `/api/finance/upload/collection/hc-zis/submit` sedangkan BFF mengekspos `/api/finance/upload/hc-zis/{parse,submit}` — kemungkinan path tidak sinkron (di luar scope, mohon diverifikasi); untuk Non Rutin **ikuti pola Multi Bank** (path sudah sinkron).

## 13. HANDOFF

→ **nuwis-seed-gen**
```
MENU_KEY: finance.upload.zis_non_routine        / LABEL: Upload ZIS Non Rutin        / ROLES: ACC (view,tambah); KEU,ADM mengikuti pola seed Multi Bank (konfirmasi)
MENU_KEY: finance.upload.zis_non_routine_list   / LABEL: Daftar Upload ZIS Non Rutin / ROLES: ACC,KEU,SPVKEU,ADM,SPVACC? (AMBIGU — legacy tanpa AllowedGroups; hapus = submit; approve via finance.monitoring.authorization)
SEED: otorisasi.entity_config  ('zis_non_routine_upload','keuangan',1,'Upload ZIS Non Rutin','keuangan.monitoring.otorisasi'),
                               ('zis_non_routine_delete','keuangan',1,'Hapus Upload ZIS Non Rutin','keuangan.monitoring.otorisasi')   # pola seed-otorisasi-zis-multi-bank-config.sql
POLA : infra/db/migrations/seed/seed-menu-upload-zis-multi-bank.sql  (portal ZAKAT saja; tulis ke *_dev dulu)
```

→ **nuwis-db-migrator**
```
DWH_VIEWS: tidak ada (bukan laporan)
MIGRATIONS: kemungkinan TIDAK ADA tabel baru (batchupload/batchuploaditem sudah ada; kolom Multi Bank sudah via 013_upload_zis_multi_bank_ensure_cols.sql).
 Opsional: indeks (batchuploadtype, uploaddate) sudah ada; pertimbangkan index batchuploaditem(transactiondate, amount) untuk cek duplikat global bila tabel membesar (full-scan saat ini di get_existing_batch_item_keys Multi Bank).
 Cek bahwa cashaccount.productid terisi untuk rekening yang akan dipakai (data, bukan DDL).
```

→ **nuwis-python-builder**
```
ENDPOINTS (prefix /finance/upload/zis-non-routine di api-python; BFF /api/finance/upload/zis-non-routine):
  GET  /banks                      daftar rekening bank (cashaccount JOIN bank; bankcode, bankaccountno, accountname, productid) filter cabang/scope; hanya bank dgn parser yang didukung
  GET  /banks/{account_no}/defaults produk default (cashaccount.productid→product) + donor default (DEF_DONOR); 422 bila produk belum diset
  GET  /template                   template xlsx (per bank, atau generik) — format dikonfirmasi user
  POST /parse                      multipart file + account_no (+ bank_code dari DB, bukan dari client) → rows + summary + invalid
  POST /submit                     validasi ketat server → otorisasi_svc.save_and_submit('zis_non_routine_upload', module='keuangan', payload{filename, description, bank_account_no(account_no), product_id, rows, total_amount})
  GET  /batches                    list type B, filter begin/end/search + branch scope, pagination 25
  GET  /batches/{id}               header + items (+ transaction_no, donor_status 0/1/2)
  DELETE /batches/{id}             submit zis_non_routine_delete (409 bila ada pending delete; 404 lintas cabang)
DISPATCHER create_from_payload (entity zis_non_routine_upload):
  asersi periode semua tanggal → default donor → INSERT batchupload('B', accountno=bank, authstatus='A', authorizeduser=approver, uploaduser=maker)
  → buat donor baru (JoinDate=tgl terawal) → per baris: INSERT batchuploaditem(validationstatus, donorid, donornamefromdesc, iscreatenewdonor, productid)
  → nextval seq transactionnumber → transactionno (pola SDULBA — cek format lama dari data prod) → INSERT transaction('SDULBA', channelcode 'A', channelaccountno=bank, batchid, isposted 'T', authstatus 'T')
  → transactionitem C (rekening produk, fundentity) + accounttransactionitem('D') + balance produk + DonorTotalFund (spesifik & 0)
  → transactionitem D bank + accounttransactionitem('A') + balance bank → journalblock + write_journal(journal_type 'SDULBA', kode '10') → link item→transaction → transhistoryofchanges 'I'
  Semua dalam satu transaksi asyncpg (pola Multi Bank commit.py:181-488).
DISPATCHER delete_from_payload: pola zis_multi_bank commit.delete_from_payload (:490+) dengan batchuploadtype='B' & transactioncode='SDULBA'; FOR UPDATE NOWAIT; assert periode terbuka (tambahan).
PARSER: 3 format (Mandiri xls, BSI xls, BSI csv) per tabel §4 — pakai openpyxl/xlrd + csv module (bukan split naif); tanggal → ISO; nominal Decimal; kredit saja; kolom/ baris mulai dikonfirmasi dgn sampel file asli.
DISCRIMINATORS: batchuploadtype='B'; transactioncode='SDULBA'; channelcode='A'; parameterjournalid/journal code '10'; fundentity map Z1 T2 I2 W3 A4 N5 (+0 total donor); accounttitype 'D' (produk) & 'A' (bank); DEF_DONOR; validationstatus (putuskan); authstatus 'A'.
KEAMANAN: branch dari session (_resolve_branch), inputer_id dari session, scope_branch pada get/delete/list, validasi ulang server (nominal>0, Σ=total, tanggal, desc wajib, rekening terdaftar & di cabang user, produk default ada, periode terbuka, duplikat), extractor amount dihitung ulang server, tidak percaya is_valid dari client.
```

→ **nuwis-ui-builder**
```
PAGE_TYPE: form (upload+preview+submit) + list (approval batch/hapus) + detail
FIELDS (form): bank_account_no (SearchSelect, wajib), default_product_name (RO), default_donor_name (RO), file (.xls/.xlsx/.csv, wajib), description (wajib, upper, ≤200)
GRID: row_no, transaction_date, description, amount, donor_name_from_desc, is_donor_registered, process_message (+ status valid/invalid)
FOOTER: total_record, total_amount
FILTERS (list): begin, end (DateField), search (file/keterangan); tombol Tampilkan (no auto-load); pagination atas 25
ACTIONS: Download Template, Baca & Validasi, Proses Transaksi (→ otorisasi), Reset; list: Lihat Detail, Hapus (Modal)
```

## 14. PERTANYAAN TERBUKA UNTUK USER

1. **Format file**: apakah masih dipakai upload mutasi mentah **Mandiri (xls)** & **BSI (xls/csv)** persis seperti legacy? Bank lain (Taspen/LinkAja/Permata/Nano) di legacy diam-diam tidak terbaca — didukung atau ditolak dengan pesan jelas? Mohon **file sampel asli** tiap bank (header, baris mulai, locale angka) + template `tplUploadCollBank` (biner, tidak bisa dibaca dari repo). Jika memungkinkan, standarkan menjadi **satu template** (tgl, keterangan, nominal) — lebih aman & lebih sederhana; masih perlu konfirmasi.
2. **Hak akses List**: menu List Non Rutin legacy **tanpa `AllowedGroups`** (mewarisi parent). Role mana yang boleh melihat/menghapus? Apakah `SPVACC` (tak ada di tabel mapping) perlu dibuat/diabaikan? Siapa yang meng-approve (legacy `SPVKEU`; isf-app: sub-key `finance.monitoring.authorization`)?
3. **Kolom tanggal Mandiri**: legacy memakai **kolom 2 (value date)** sebagai tanggal transaksi dan mengabaikan kolom 1 — benar/disengaja?
4. **Duplikat**: key legacy `(tgl, keterangan, nominal)` global lintas bank & batch; keterangan kosong diganti nama produk sehingga dua setoran sama nominal/hari ditandai duplikat. Pertahankan, atau pakai `(rekening, tgl, keterangan, nominal, no ref)` seperti Multi Bank baru?
5. **Limit otorisasi**: SDULBA sudah ada di `ENTITY_TRANSACTION_CODE` — apakah ada baris limit (`transactioncode='SDULBA'`) sehingga batch ≤ limit auto-AUTHORIZED tanpa supervisor? Legacy selalu menunggu SPVKEU. Perlu selalu PENDING?
6. **Produk default per cabang**: legacy mensyaratkan `productaccount` untuk cabang inputer tanpa fallback; kode Multi Bank baru fallback ke cabang `001`. Pakai yang mana? Dan 5 dari 46 rekening dev tanpa `productid` — dianggap error (seperti legacy)?
7. **Donatur baru**: auto-create donatur individu non-karyawan dari nama regex tetap diinginkan (risiko duplikat/typo, case-sensitive match)? Boleh dinormalisasi `UPPER` + abaikan status `N` seperti modul Multi Bank?
8. **`validationstatus`**: legacy Non Rutin menyimpan `'F'`, Multi Bank baru `'T'`. Ada konsumen yang membaca kolom ini (laporan/DWH)?
9. **Migrasi data/batch lama**: 1990 batch type B (2013–2026-01) tetap dapat di-list/dihapus di UI baru? (rollback batch lama berisiko; bolehkan hapus hanya batch yang dibuat di isf-app / tanggal ≥ X?)
10. **Penomoran transaksi**: format `transactionno` SDULBA di data produksi (contoh `SDULBA-…`?) perlu dicek terhadap `GenerateTransactionNumber(CashCode)` agar sequence tidak bentrok — mohon konfirmasi format yang dipakai laporan.
11. **Modul `collection` (`/upload/fund-collection`)** insert batch dengan `batchuploadtype='M'` + `authstatus='P'` (bukan 'B'): apakah itu jalur lama yang akan dipensiunkan? Bisa mengotori list Multi Bank (`'M'`).
12. **Hapus batch**: perlu guard tambahan (periode tertutup / sudah rekon bank) yang tidak ada di legacy?
13. **Template & bahasa UI**: label menu "Upload ZIS Non Rutin" cukup, atau pertahankan "Upload Data Penerimaan ZIS Non Rutin"?

==== END MIGRATION_ANALYSIS ====
