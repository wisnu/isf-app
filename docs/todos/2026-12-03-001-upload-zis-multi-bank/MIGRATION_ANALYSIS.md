==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/core/
PORTAL:  zakat
SCOPE:   Upload ZIS Multi Bank (fFundCollectionUploadMulti + fFundCollectionUploadList + fFundCollectionUploadMultiView)
TANGGAL: 2026-12-03

── FITUR LIST ──────────────────────────────────────────────────
  1. Upload Data Penerimaan ZIS Multi Bank
     ROLES:              ACC
     DIALOG:             dialogs/Transaksi/fFundCollectionUploadMulti.*
     LEGACY_MENU:        Transaksi.mnu (Name='TR0037C', AllowedGroups='ACC', StringTag='Transaksi/fFundCollectionUploadMulti')
     MENU_KEY_KANDIDAT:  finance.upload.zis_multi_bank

  2. Daftar Upload Data Penerimaan ZIS Multi Bank
     ROLES:              ADMIN, SPVKEU, KEU, ACC, SPVACC
     DIALOG:             dialogs/Transaksi/fFundCollectionUploadList.*
     LEGACY_MENU:        Transaksi.mnu (Name='TR0016A', parent AllowedGroups='ADM;SPVKEU;KEU;ACC;SPVACC', StringTag='Transaksi/fFundCollectionUploadList')
     MENU_KEY_KANDIDAT:  finance.upload.zis_multi_bank_list

  3. Detail & Hapus Batch Upload ZIS Multi Bank (Sub-dialog dari List)
     ROLES:              ACC, SPVKEU (dari List, otorisasi hapus ke SPVKEU)
     DIALOG:             dialogs/Transaksi/fFundCollectionUploadMultiView.*
     MENU_KEY_KANDIDAT:  (sub-halaman di bawah finance.upload.zis_multi_bank_list)

── FORM FIELDS (per dialog) ────────────────────────────────────
DIALOG: dialogs/Transaksi/fFundCollectionUploadMulti

uipTransaction (SingleRow — Header):
  FIELDS:
    - FileLocation : String (varchar 400) [Required, ReadOnly] — Lokasi File (diisi otomatis setelah pilih file)
    - Description  : String (varchar 100) [Required, UpperCase] — Keterangan
  SECTIONS: pTransaction (input file, template, keterangan), pInfo (summary), mpData (2 tab: pgDataUpload & pgDataInvalid), pAction (Proses Transaksi, Batal)
  READ_ONLY: FileLocation, TotalRecord, TotalRecordInvalid, TotalAmount, seluruh kolom grid gTransactionItem & gInvalid
  HIDDEN (auto-fill di FormSetDataEx / diwariskan dari fFundCollectionUploadBank namun Hidden=true di .dfr):
    - BranchCode (varchar 10) — dari session user (`config.SecurityContext.GetUserInfo()[4]`)
    - Inputer (varchar 20) — dari session user (`config.SecurityContext.UserId`)
    - TransactionDate (timestamp) — `int(config.Now())`
    - ActualDate (timestamp) — `int(config.Now())`
    - FloatTransactionDate (double) — `int(config.Now())`
    - Amount (double) — `0.0`
    - ReceivedFrom (varchar 30) — `Inputer`
    - Legacy unused inherited fields (Hidden=true di .dfr): TransactionNo, LBatch, LBank, LEmployee, TransactionType, FundEntity, ReferenceNo, BudgetId, BudgetCode, BudgetOwner, PeriodId, ShowMode, InvestmentAccountNo, DefaultProductId, DefaultProductName, DefaultDonorId, DefaultDonorName

uipInfo (SingleRow — Summary):
  - TotalRecord        : Integer [ReadOnly] — Total Data
  - TotalRecordInvalid : Integer [ReadOnly] — Total Data Invalid
  - TotalAmount        : Currency/double [ReadOnly] — Total Nominal

uipTransactionItem (MultiRow — Tab 1: pgDataUpload / gTransactionItem):
  - No                : Integer — No
  - NomorRekening     : String (varchar 20) — Nomor Rekening
  - Tanggal           : Date/timestamp — Tgl Transaksi
  - Description       : String (varchar 500) — Keterangan Transaksi
  - Nominal           : Currency/double — Nominal Transaksi
  - DonorNameFromDesc : String (varchar 200) — Nama Donatur (hasil ekstrak regex dari Description)
  - IsDonorRegistered : String (varchar 1, F=Tidak Terdaftar, T=Terdaftar) — Status Nama Donatur
  - DonorId           : Integer [Hidden] — ID Donatur (matched atau DEF_DONOR)
  - ZakatProfesi      : Currency/double — Zakat Profesi
  - ZakatMaal         : Currency/double — Zakat Maal
  - ZakatFitrah       : Currency/double — Zakat Fitrah
  - ZakatPerusahaan   : Currency/double — Zakat Perusahaan
  - Infaq             : Currency/double — Infaq Tidak Terikat
  - InfaqTerikat      : Currency/double — Infaq Terikat
  - DPU               : Currency/double — DPU
  - AnakYatim         : Currency/double — Anak Yatim
  - AnakAsuh          : Currency/double — Anak Asuh
  - TitipanWakaf      : Currency/double — Titipan Wakaf
  - TitipanQurban     : Currency/double — Titipan Qurban
  - Qurban            : Currency/double — Qurban
  - NonHalal          : Currency/double — Non Halal
  - Fidyah            : Currency/double — Fidyah
  - ProcessMessage    : String (varchar 100) — Keterangan Proses Upload (`'Valid'` atau pesan error)
  - ReferenceNo       : String (varchar 30) [Hidden] — Nomor Referensi

uipItemInvalid (MultiRow — Tab 2: pgDataInvalid / gInvalid):
  - No             : Integer — No
  - InvalidMessage : String (varchar 200) — Keterangan Validasi

DIALOG: dialogs/Transaksi/fFundCollectionUploadList
  FILTER (uipFilter):
    - BranchCode : String (varchar 10) [Hidden/Session]
    - BeginDate  : Date — default `Now - 60 hari`
    - EndDate    : Date — default `Now`
  COLUMNS (qUploadBatch):
    - UploadDate, UploadUser, TotalRecord, TotalAmount, BatchUploadTypeDesc ('Upload Multi Bank' untuk 'M' / 'Upload Bank' untuk 'B'), AccountNo, BankAccountNo, AccountName, Description
  ACTIONS:
    - bApplyFilterOnClick (`ShowList` → `queryData`)
    - ViewTransaksiDetail (`fFundCollectionUploadMultiView`, mode=1 untuk `BatchUploadType == 'M'`)
    - DeleteTransaction (`fFundCollectionUploadMultiView`, mode=2 untuk `BatchUploadType == 'M'`)

DIALOG: dialogs/Transaksi/fFundCollectionUploadMultiView
  HEADER (uipTransaction):
    - UploadDate, UploadUser, Description, BatchId, UserId (dari session)
  ITEMS (uipTransactionItem):
    - No, Tanggal, Nominal, Description, TransactionNo, DonorNameFromDesc, IsDonorRegistered ('0'=Default, '1'=Terdaftar, '2'=Baru), 14 kolom amount produk
  ACTIONS:
    - Mode 1 (View): read-only detail
    - Mode 2 (Delete): `bHapusClick` → konfirmasi → `CallServerMethod('save', ...)`

── FORMAT EXCEL & PARSING (tplUploadMultiBank.xls) ─────────────
Sumber: `fFundCollectionUploadMulti_data.py:FormSetDataEx` & `GetTemplate` (`docs/legacy-apps/core/templates/tplUploadMultiBank.xls`)
- Header pada Baris 1; data dibaca mulai **Baris 2** (`row = 2`).
- Berhenti membaca ketika **2 baris berturut-turut** memiliki kolom 1 (`NomorRekening`) kosong (`''` / `None`).
- Mapping 19 kolom (1-based):
  1. `NomorRekening` (AccountNo bank di `cashaccount.bankaccountno`)
  2. `Tanggal` (format `DD/MM/YYYY`)
  3. `Description` (Keterangan; newline dihapus, strip; fallback `ProductName` bila kosong)
  4. `ReferenceNo` (Nomor referensi)
  5. `TotalKredit` (Nominal; hanya baris dengan `fCreditAmount > 0.0` yang diproses)
  6. `ZakatProfesi`
  7. `ZakatMaal`
  8. `ZakatFitrah`
  9. `ZakatPerusahaan`
  10. `Infaq`
  11. `InfaqTerikat`
  12. `DPU`
  13. `AnakYatim`
  14. `AnakAsuh`
  15. `TitipanWakaf`
  16. `TitipanQurban`
  17. `Qurban`
  18. `NonHalal`
  19. `Fidyah`

── UI FLOW ─────────────────────────────────────────────────────
ON OPEN:
  - `fFundCollectionUploadMulti_data.py:FormSetDataEx` (saat `DatasetCount == 0`):
    set `Inputer`, `BranchCode`, `TransactionDate`, `ActualDate`, `FloatTransactionDate`, `Amount=0.0`, `ReceivedFrom=Inputer`.
  - `fFundCollectionUploadList_data.py:FormSetDataEx`:
    set `BranchCode`, `BeginDate = Now - 60`, `EndDate = Now`.

ON DOWNLOAD TEMPLATE:
  - `fFundCollectionUploadMulti_intr.py:TemplateDownloadClick` → `CallServerMethod('GetTemplate')` → `PrintHelper.LoadExcelTemplate('tplUploadMultiBank')` → `UploadMultiBank.xls`.

ON UPLOAD / PARSE FILE:
  - `fFundCollectionUploadMulti_intr.py:bCariFileClick` → `SetDataWithParameters` memanggil `FormSetDataEx`:
    1. Ambil `DEF_DONOR` dari `ParameterGlobal` (`GetDefaultDonor`).
    2. Load daftar pattern regex `GetListSearchPattern()` dan seluruh `fund.donor JOIN fund.individualdonor` (`GetListDonor`).
    3. Iterasi baris mulai row 2 untuk `fCreditAmount > 0.0`:
       - Parse tanggal `DD/MM/YYYY` + cek periode tutup buku (`periodHelper.CheckDatePermit`).
       - Cek duplikat di `BatchUploadItem` by `(TransactionDate, Description, Amount, ReferenceNo)` → `"Data sudah pernah di upload"`.
       - Hitung `TotalDetail = sum(14 kolom produk)`. Jika `TotalDetail != fCreditAmount` → `"Data Nominal tidak sesuai dengan detail dana"`.
       - Catat setiap baris invalid ke `uipItemInvalid` dan inkremen `TotalRecordInvalid`.
       - Ekstrak `DonorNameFromDesc` dari `Description.upper()` menggunakan 5 regex berurutan:
         1) `DARI\s+(?P<NAMA>\D+)\s+TRANSFER`
         2) `TRANSFER\s+DARI\s+(?P<NAMA>\D+)`
         3) `TRANSFER\s+SMS\s+DARI\s+(?P<NAMA>\D+)`
         4) `TRF\s+DARI\s+(?P<NAMA>\D+)`
         5) `TRF\s+DARI\s+-\s+(?P<NAMA>\D+)` *(Catatan implementasi: taruh pattern dengan `-\s+` sebelum pattern tanpa `-` agar tanda `-` tidak ikut masuk ke nama)*
       - Jika `DonorName` cocok di `LsDonors` → `DonorId = LsDonors[DonorName]`, `IsDonorRegistered = 'T'`; else `DonorId = DefaultDonorId`, `IsDonorRegistered = 'F'`.
    4. Isi `uipInfo`: `TotalAmount`, `TotalRecord`, `TotalRecordInvalid`.

ON SAVE (SUBMIT):
  - Validasi client (`fFundCollectionUploadMulti_intr.py:IsRequiredComplete` & `bProsesClick`):
    1. `Description` wajib diisi (tidak kosong).
    2. `TotalItem > 0` (harus ada minimal 1 baris transaksi).
    3. Setiap baris harus `ProcessMessage == 'Valid'` (strict: jika ada baris invalid, proses ditolak).
  - Panggil `CallServerMethod('save', ...)` → `fFundCollectionUploadMulti_data.py:save`.

── SAVE & AUTHORIZE LOGIC ──────────────────────────────────────
1) SUBMIT UPLOAD (`fFundCollectionUploadMulti_data.py:save`):
   - Memanggil `app.rexecscript("enterprise", "api/otorisasi.storeDataPacket", ph)` dengan:
     - `kode_entri = 'TRANS046'`
     - `keterangan = 'Upload Data Transaksi Penghimpunan ZIS Multi Bank'`
     - `id_peran = 'SPVKEU'`
     - `nama_tabel = 'BatchUpload'`
     - `tipe_key = 1`, `key_string = filename`

2) AUTHORIZE UPLOAD (`fFundCollectionUploadMulti_data.py:authorize`):
   ALUR:
   1. Prepare `TransactionBatch` per tanggal transaksi unik (`BatchHelper.GetBatchUser(recItem.Tanggal)`).
   2. Buat `BatchUploadMulti` (`transaction.batchupload`, classifier `batchuploadtype = 'M'`), set `Description`, `FileName`.
   3. Resolve 14 `ProductAccount` dengan `CurrencyCode='IDR'` (`GetProductAccountById`, legacy hardcode `'001'`, di ISF-app gunakan `branch_code` session/akun):
      - `ZakatProfesi`: `518` | `ZakatMaal`: `5` | `ZakatFitrah`: `141` | `ZakatPerusahaan`: `575`
      - `Infaq`: `95` | `InfaqTerikat`: `572` | `DPU`: `145` | `AnakYatim`: `143`
      - `AnakAsuh`: `142` | `TitipanWakaf`: `12` | `TitipanQurban`: `574` | `Qurban`: `144`
      - `NonHalal`: `516` | `Fidyah`: `569`
      - Ambil `FundEntity` via `MAPEntity = {'Z': 1, 'T': 2, 'I': 2, 'W': 3, 'A': 4, 'N': 5}` dan `PercentageOfAmil`.
   4. Untuk setiap item:
      - Buat `BatchUploadItem` (`ValidationStatus='F'`, isi 14 kolom amount, `ReferenceNo`, `BankAccountNo`).
      - Lookup `BankCash` (`transaction.cashaccount` by `BankAccountNo`); jika tidak ada → raise error `'Nomor Rekening Bank {0} tidak terdaftar di sistem'`. Set `AccountNo = cash_account.AccountNo`.
      - Jika `IsDonorRegistered == 'F'` dan `DonorNameFromDesc != ''` → tandai `IsCreateNewDonor = 'T'` dan masukkan ke `dcNewDonor` dengan `JoinDate` paling awal.
   5. Panggil `GenerateNewDonor` → `fund/scripts/services/create_nonemployee_individualdonor.py`:
      - Buat `IndividualDonor` (`fund.donor` + `fund.individualdonor`) dengan `IsInternalEmployee='F'`, `DonorGroup='N'`, `DonorType='I'`, `Input_User='AUTOREG'`.
   6. Loop setiap `oBatchUploadItem`:
      - Buat `oTran = oBatch.NewTransaction('SDMULTI')`: `Inputer`, `BranchCode`, `ReferenceNo`, `Description`, `DonorNo`, `DonorName`, `ChannelCode='A'`, `DonorId`, `ActualDate=TransactionDate`, `Amount`.
      - Untuk setiap dari 14 produk yang `> 0.0` (`CreateProductTransaction`):
        - `CreateDonorTransactionItem` → `TransactionItem` (`MutationType='C'`, `TransactionItemType='A'`, `JournalCode='10'`) + `AccountTransactionItem` (`AccountTIType='D'`, `FundEntity`, `PercentageOfAmil`, `DonorId`, `RC_Code='DON01'|'DON02'`, `IsUpdateBalance='T'`).
        - Update `FinancialAccount.Balance` (+ amount) & `DonorTotalFund` (per `FundEntity` DAN `FundEntity = 0`, via `DonaturModule.py:SetTotalFund`).
        - Buat `SponsorTransaction` / `SponsorTransactionProgram` (`oDonor.AddTransaction`).
      - Detail debit bank: `CreateAccountTransactionItem(oBank)` (`AccountTIType='A'`, `SetMutation('D', Amount, 1.0)`, `JournalCode='10'`, `ChannelAccountNo=oBank.AccountNo`, `IsUpdateBalance='T'`), update `FinancialAccount.Balance` (+ amount).
      - `GenerateTransactionNumber(oBank.CashCode)` → format `SDMULTI-{YYYY}-{BranchCode}-{CashCode}-{7-digit}`, `AutoApproval()` (`AuthStatus='T'`, `AuthUser='AUTO APPROVAL'`), `CreateJournal()` (`journal`, `journalitem`, `journalblock`, `IsPosted='T'`, `JournalNo`), buat `TransHistoryOfChanges` (`ChangeType='I'`).
   7. Update `oBatchUpload`: `TotalAmount`, `TotalRecord`, `UploadUser=aInputer`, `BranchCode=aBranchCode`, `AuthorizedUser=SecurityContext.UserId`.

3) SUBMIT HAPUS BATCH (`fFundCollectionUploadMultiView_data.py:save`):
   - Memanggil `enterprise/api/otorisasi.storeDataPacket` dengan:
     - `kode_entri = 'TRANS047'`, `keterangan = 'Hapus Data Transaksi Penghimpunan ZIS Multi Bank'`, `id_peran = 'SPVKEU'`, `nama_tabel = 'BatchUpload'`, `key_string = str(BatchId)`.

4) AUTHORIZE HAPUS / ROLLBACK BATCH (`fFundCollectionUploadMultiView_data.py:authorize`):
   - Eksekusi 16 langkah SQL atomic:
     1. Truncate + isi `tmp_TransactionGroup` (`donorid, fundentity, transactionid, transactionno, transactionitemid, channelaccountno, productaccountno, journalno, amount`) dari `Transaction` (`transactioncode='SDMULTI'`) + `TransactionItem` + `AccountTransactionItem` (`accounttitype='D'`) + `BatchUploadItem` (`batchid`).
     2. `SELECT ... FOR UPDATE NOWAIT` pada `DonorTotalFund` dan `FinancialAccount`.
     3. Kurangi `DonorTotalFund.TotalAmount` per `(donorid, fundentity)` dan untuk `fundentity = 0`.
     4. Kurangi `FinancialAccount.Balance` untuk `channelaccountno` dan `productaccountno`.
     5. Delete `Journal`, `JournalItem`, `JournalBlock`, `Transaction`, `TransactionItem`, `AccountTransactionItem`, `BatchUpload`, `BatchUploadItem`.
     6. Insert `TransHistoryOfChanges` (`ChangeType='D'`, `TransactionNo`, `TransactionId`, `UserId`).

── SCHEMA DB ───────────────────────────────────────────────────
ENTITIES:
  - BatchUpload / BatchUploadMulti → tabel: `transaction.batchupload`
    kolom: `batchid` (PK), `uploaddate`, `uploaduser`, `accountno` (FK CashAccount), `totalamount`, `batchuploadtype` ('M'), `branchcode`, `authorizeduser`, `description`, `totalrecord`, `filename`, `authstatus` ('P'/'A'/'Q'/'F' — tambahan dari 009_upload_penghimpunan.sql)
  - BatchUploadItem → tabel: `transaction.batchuploaditem`
    kolom: `batchitemid` (PK), `batchid` (FK BatchUpload), `transactionid` (FK Transaction), `authstatus`, `authaction`, `amount`, `description`, `transactiondate`, `transactionno`, `referenceno`, `productid`, `donorid`, `validationstatus`, `donornamefromdesc`, `iscreatenewdonor`, `accountno`, `bankaccountno`, serta 14 kolom amount: `amountzakatprofesi`, `amountzakatmaal`, `amountzakatfitrah`, `amountzakatperusahaan`, `amountinfaq`, `amountinfaqterikat`, `amountdpu`, `amountanakyatim`, `amountanakasuh`, `amounttitipanwakaf`, `amounttitipanqurban`, `amountqurban`, `amountnonhalal`, `amountfidyah`
  - Transaction → tabel: `transaction.transaction` (`transactioncode='SDMULTI'`, `channelcode='A'`, `channelaccountno`, `journalno`, `batchid`, `donorid`, `donorname`, `amount`, `actualdate`, `referenceno`, `branchcode`, `inputer`, `authstatus='A'`, `isposted='T'`)
  - TransactionItem → tabel: `transaction.transactionitem` (`mutationtype='C'|'D'`, `transactionitemtype='A'`, `amount`, `refaccountno`, `accountcode`)
  - AccountTransactionItem / DonorTransactionItem → tabel: `transaction.accounttransactionitem` (`accounttitype='D'|'A'`, `accountno`, `fundentity`, `donorid`, `percentageofamil`, `isupdatebalance='T'`)
  - FinancialAccount → tabel: `transaction.financialaccount` (`balance`, `branchcode`, `financialaccounttype='P'`)
  - CashAccount → tabel: `transaction.cashaccount` (`accountno`, `bankaccountno`, `cashcode`)
  - Donor / IndividualDonor / DonorTotalFund → `fund.donor`, `fund.individualdonor`, `fund.donortotalfund` (`fundentity` spesifik + `fundentity=0`)
  - Journal / JournalItem / JournalBlock → `transaction.journal`, `transaction.journalitem`, `transaction.journalblock`
  - TransHistoryOfChanges → `transaction.transhistoryofchanges` (`changetype='I'|'D'`)

RELASI:
  - `BatchUploadItem.batchid` → `BatchUpload.batchid`
  - `BatchUploadItem.transactionid` → `Transaction.transactionid`
  - `AccountTransactionItem.transactionitemid` → `TransactionItem.transactionitemid`
  - `TransactionItem.transactionid` → `Transaction.transactionid`
  - `Transaction.journalno` → `Journal.journal_no`

── DISCRIMINATORS ──────────────────────────────────────────────
  - `batchupload.batchuploadtype` = `'M'` → Batch Upload Multi Bank (membedakan dari `'B'` Bank tunggal / `'C'` Cash)
  - `transaction.transactioncode` = `'SDMULTI'` → Transaksi Penghimpunan Upload Multi Bank
  - `transaction.channelcode` = `'A'` → Channel Rekening Bank/Otomatis
  - `transaction.authstatus` = `'A'` / `isposted` = `'T'` → Auto-approved saat batch diotorisasi
  - `accounttransactionitem.accounttitype` = `'D'` → Sisi kredit item produk penghimpunan (Dana/Donor)
  - `accounttransactionitem.accounttitype` = `'A'` → Sisi debit rekening kas/bank (Asset)
  - `accounttransactionitem.isupdatebalance` = `'T'` → Update saldo `financialaccount`
  - `fund.donortotalfund.fundentity` = `1..5` + `0` → 1=Zakat (`Z`), 2=Infaq/Terkait (`I`/`T`), 3=Wakaf (`W`), 4=Amil (`A`), 5=Non-Halal (`N`), dan `0` = Total keseluruhan donatur
  - `fund.individualdonor` (auto-create) → `isinternalemployee = 'F'`, `donorgroup = 'N'`, `donortype = 'I'`, `input_user = 'AUTOREG'`
  - `journalblock.subsystemcode` = `'CORE'`, `transaction_tag` = `'SDMULTI'`
  (KRITIS — jangan hilangkan saat implementasi)

── KOMPLEKSITAS ────────────────────────────────────────────────
LEVEL:    TINGGI
ALASAN:   3 dialog saling-linked (Upload, List, View/Delete), multi-entity atomic write (10+ tabel transaksi/jurnal/donatur), auto-create donor non-karyawan, rollback delete dengan temporary table + row locking `FOR UPDATE NOWAIT`, dan integrasi otorisasi maker-checker (TRANS046 & TRANS047).
WORKFLOW: Upload/Batch + Approval (Otorisasi Maker-Checker via `otorisasi.submission` + async background dispatcher)

── GAP IMPLEMENTASI EXISTING ("Upload Penghimpunan") VS LEGACY ──
Di codebase `apps_zakat` saat ini sudah ada fitur lama `Upload Penghimpunan` (`/finance/upload/collection` di `apps_zakat/api-python/app/modules/finance/upload/collection/` dan `transaction/_shared/`), namun memiliki beberapa perbedaan & bug pasca-refactor:
  1. `transaction/_shared/commit.py` tidak mengisi `transaction.channelaccountno`, tidak memperbarui `fund.donortotalfund` untuk `fundentity = 0`, tidak melakukan auto-create donor baru, dan tidak menyediakan fitur Hapus/Rollback batch (`TRANS047`).
  2. `UploadCollectionView.vue` mengirim submit ke `otorisasi.submission` dengan `entity_type = 'upload_penghimpunan'`, namun `upload_penghimpunan` tidak terdaftar di `_DISPATCHERS` (`monitoring/authorization/service.py`), sementara approve masih lewat endpoint terpisah di `upload/collection/router.py`.
  3. Beberapa path API/route di `UploadCollectionView.vue`, `UploadCollectionListView.vue`, dan `UploadCollectionDetailView.vue` masih memakai prefix lama (`/api/transaction/upload/...` atau `/api/finance/upload/collection/fund-collection/...`).
Oleh karena itu, sesuai permintaan user, fitur **"Upload ZIS Multi Bank"** dibangun sebagai **fitur tambahan terpisah** dengan arsitektur modern maker-checker `otorisasi.submission` + background dispatcher (mengikuti pola `hc_zis`).

── HANDOFF ─────────────────────────────────────────────────────
→ nuwis-seed-gen:
  MENU_KEY:
    - `finance.upload.zis_multi_bank` | LABEL: `Upload ZIS Multi Bank` | ROLES: `ACC` (atau `ACC, KEU, ADMIN` sesuai konfirmasi)
    - `finance.upload.zis_multi_bank_list` | LABEL: `Daftar Upload ZIS Multi Bank` | ROLES: `ADMIN, SPVKEU, KEU, ACC, SPVACC`
  OTORISASI_ENTITY_CONFIG:
    - `zis_multi_bank_upload` (module=`keuangan`, level_required=1, menu_key=`keuangan.monitoring.otorisasi`)
    - `zis_multi_bank_delete` (module=`keuangan`, level_required=1, menu_key=`keuangan.monitoring.otorisasi`)

→ nuwis-db-migrator:
  DWH_VIEWS: Tidak ada (bukan modul laporan)
  MIGRATIONS: `infra/db/migrations/transaction/013_upload_zis_multi_bank_ensure_cols.sql` (idempotent `ADD COLUMN IF NOT EXISTS` memastikan kolom `amountzakatperusahaan`, `amountinfaqterikat`, `amounttitipanqurban` di `transaction.batchuploaditem` serta `authstatus` di `transaction.batchupload` tersedia)

→ nuwis-python-builder:
  ENDPOINTS (prefix `/api/finance/upload/zis-multi-bank`):
    - `GET  /template` — download template `.xlsx` (19 kolom header kompatibel parse)
    - `POST /parse` — parse `.xls`/`.xlsx`, validasi format tanggal, cek nomor rekening di `cashaccount`, cek duplikat di `batchuploaditem`, cek sum 14 produk = `total_kredit`, ekstrak nama donor via 5 regex + lookup `fund.donor`
    - `POST /submit` — validasi keterangan wajib + semua baris valid, submit ke `otorisasi.submission` (`entity_type='zis_multi_bank_upload'`)
    - `GET  /batches` — list batch `batchuploadtype='M'` (paginated, filter begin/end/search)
    - `GET  /batches/{batch_id}` — detail batch + items (14 produk + `transaction_no` + status donor)
    - `DELETE /batches/{batch_id}` — submit permohonan hapus/rollback ke `otorisasi.submission` (`entity_type='zis_multi_bank_delete'`)
  DISPATCHERS (`monitoring/authorization/service.py`):
    - `zis_multi_bank_upload` → commit batch + item + auto-create donor + transaksi `SDMULTI` + jurnal + history `I`
    - `zis_multi_bank_delete` → atomic rollback via `CREATE TEMP TABLE ... ON COMMIT DROP` + lock `FOR UPDATE NOWAIT` + reverse balance & donortotalfund + delete + history `D`
  DISCRIMINATORS: Salin seluruh bagian DISCRIMINATORS di atas

→ nuwis-ui-builder:
  PAGE_TYPE: Upload Form + List (on-click Tampilkan / paginated) + Detail/Delete
  VIEWS:
    - `apps_zakat/web-vue/src/modules/finance/views/upload/zis-multi-bank/UploadZisMultiBankView.vue`
    - `apps_zakat/web-vue/src/modules/finance/views/upload/zis-multi-bank/UploadZisMultiBankListView.vue`
    - `apps_zakat/web-vue/src/modules/finance/views/upload/zis-multi-bank/UploadZisMultiBankDetailView.vue`
  FIELDS & FILTERS: Sesuai bagian FORM FIELDS (Upload: file, keterangan, summary, tab Data Upload & Data Invalid; List: DateField begin/end default 60 hari + search; Detail: header batch + tabel 14 kolom + tombol Hapus Batch).

==== END MIGRATION_ANALYSIS ====
