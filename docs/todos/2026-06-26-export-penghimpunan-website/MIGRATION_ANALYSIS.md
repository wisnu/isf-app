==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/fund/
PORTAL:  zakat
SCOPE:   Export Data Penghimpunan Untuk Website (dua varian)
TANGGAL: 2026-06-26

── FITUR LIST ──────────────────────────────────────────────────
  1. Export Data Penghimpunan Untuk Website (versi lama / HC Batch)
     ROLES:           ADM, PHP, SPVPHP
     DIALOG:          dialogs/Laporan/fExportDonorTransaction.*
     MENU_KEY_KANDIDAT: fundraising.report.export-penghimpunan-website
     SUMBER MENU:     Penghimpunan.mnu → Kegiatan > "Export Data Penghimpunan Untuk Website"
                      StringTag='Laporan/fExportDonorTransaction'
                      OnClick='ShowFormClick'

  2. Export Data Penghimpunan Untuk Website (New) — versi date-range
     ROLES:           ADM, PHP, SPVPHP
     DIALOG:          dialogs/Laporan/fExportDonorTranWeb.*
     MENU_KEY_KANDIDAT: fundraising.report.export-penghimpunan-website-new
     SUMBER MENU:     Penghimpunan.mnu → Kegiatan > "Export Data Penghimpunan Untuk Website(New)"
                      StringTag='Laporan/fExportDonorTranWeb'
                      OnClick='ShowFormClick'

── FORM FIELDS (per dialog) ────────────────────────────────────

DIALOG: dialogs/Laporan/fExportDonorTransaction
FIELDS (uipFilter — semua CustomLoadedField dari .svr):
  - mode              : varchar(20)   [Hidden]  — internal mode flag
  - ID                : varchar(20)   [Hidden]  — internal record ID
  - UserPengubah      : varchar(20)   [Hidden]  — auto-filled oleh framework
  - TglUbah           : timestamp     [Hidden]  — auto-filled oleh framework
  - TerminalUbah      : varchar(30)   [Hidden]  — auto-filled oleh framework
  - ViewType          : varchar(1)    [Hidden]  — internal view type
  - TempData          : varchar(30)   [Hidden]  — internal temp
  - TglAwal           : timestamp     [Hidden]  — Periode Tanggal (HIDDEN di .dfr — tidak dipakai di varian ini)
  - TglAkhir          : timestamp     [Hidden]  — s/d (HIDDEN di .dfr — tidak dipakai di varian ini)
  - LHumanCapitalBatch.BatchId         : transaction.INTEGER  — filter utama (wajib dipilih)
  - LHumanCapitalBatch.BatchPeriodDesc : transaction.VARCHAR  — label periode upload
  - LHumanCapitalBatch.TransactionDate : transaction.TIMESTAMP — tanggal transaksi batch
  - LHumanCapitalBatch.Description     : transaction.VARCHAR  — deskripsi batch HC

FILTER AKTIF (terlihat di UI):
  - LHumanCapitalBatch (Lookup: "Periode Upload") — WAJIB, validasi di _intr.py baris 16-19

SECTIONS: Panel pTransFilter (single panel, tidak ada tab)
READ_ONLY: semua field auto-fill — UserPengubah, TglUbah, TerminalUbah dari session
HIDDEN:    mode, ID, UserPengubah, TglUbah, TerminalUbah, ViewType, TempData, TglAwal, TglAkhir

---

DIALOG: dialogs/Laporan/fExportDonorTranWeb
FIELDS (uipFilter — sama dengan varian lama kecuali visibilitas):
  - mode              : varchar(20)   [Hidden]  — internal
  - ID                : varchar(20)   [Hidden]  — internal
  - UserPengubah      : varchar(20)   [Hidden]  — auto-filled
  - TglUbah           : timestamp     [Hidden]  — auto-filled
  - TerminalUbah      : varchar(30)   [Hidden]  — auto-filled
  - ViewType          : varchar(1)    [Hidden]  — internal
  - TempData          : varchar(30)   [Hidden]  — internal
  - TglAwal           : timestamp     [VISIBLE] — ControlCaption='Periode Tanggal' — filter date mulai
  - TglAkhir          : timestamp     [VISIBLE] — ControlCaption='s/d' — filter date akhir
  - LHumanCapitalBatch : [HIDDEN di .dfr] — tidak dipakai di varian New

FILTER AKTIF (terlihat di UI):
  - TglAwal  (DBDateEdit) — tanggal mulai periode
  - TglAkhir (DBDateEdit) — tanggal akhir periode

SECTIONS: Panel pTransFilter (single panel, tidak ada tab)
READ_ONLY: UserPengubah, TglUbah, TerminalUbah dari session
HIDDEN:    mode, ID, UserPengubah, TglUbah, TerminalUbah, ViewType, TempData, LHumanCapitalBatch

── UI FLOW ─────────────────────────────────────────────────────

=== Varian 1: fExportDonorTransaction ===
ON OPEN:
  - FormSetDataEx dipanggil → TglAwal = config.Now(), TglAkhir = config.Now() (unused)
  - Dropdown "Periode Upload" di-load via OQL:
      SELECT FROM transaction.HumanCapitalBatch (BatchPeriodDesc, TransactionDate, BatchId, Description)
      ORDER BY BatchId
  - User wajib memilih satu batch HC dari dropdown

ON SAVE / EXPORT:
  - Klik tombol "Export Excel" → bExportClick
  - Validasi: BatchId harus dipilih (bukan 0 atau None), jika tidak → ShowMessage lalu return
  - CallServerMethod('PrintHistTransaction', {BeginDate, EndDate, BatchId})
  - Server mengeksekusi query JOIN 4 tabel → tulis ke Excel template 'tplDonorTransactionList'
  - File di-stream ke client sebagai download: 'DonationList.xls'

=== Varian 2: fExportDonorTranWeb ===
ON OPEN:
  - FormSetDataEx dipanggil → TglAwal = config.Now(), TglAkhir = config.Now()
  - Dua field tanggal (DBDateEdit) terisi dengan tanggal hari ini sebagai default

ON SAVE / EXPORT:
  - Klik tombol "Export Excel" → bExportClick
  - TIDAK ada validasi tanggal (berbeda dari varian lama)
  - CallServerMethod('ExportHistTransaction', {BeginDate, EndDate})
  - Server mengeksekusi query JOIN 5 tabel → tulis ke Excel template 'tplDonorTransWeb'
  - File di-stream ke client sebagai download: 'DonorTransactionList.xls'

── SAVE LOGIC ──────────────────────────────────────────────────

=== Varian 1: PrintHistTransaction ===
ENTRY:   dialogs/Laporan/fExportDonorTransaction_data.py → PrintHistTransaction(config, params, returns)
ALUR:
  1. Ambil BatchId dari params.FirstRecord
  2. GetObject('transaction.HumanCapitalBatch', BatchId) → untuk mengambil BatchPeriodDesc
  3. Query SQL raw JOIN 4 tabel:
       HUMANCAPITALBATCH B
       JOIN HUMANCAPITALBATCHITEM BI ON B.BATCHID = BI.BATCHID AND B.BATCHID = {BatchId}
       JOIN DONOR D ON BI.DONORID = D.DONORID
       JOIN INDIVIDUALDONOR DI ON DI.DONORID = D.DONORID
  4. Buka template Excel 'tplDonorTransactionList' → worksheet 'Detail'
  5. SetCellValue row 2 col 1 = BatchPeriodDesc (header)
  6. Iterasi result dari row 5:
       Col 1: EmployeeNumber
       Col 2: DonorName
       Col 3: BirthDate (format DD/MM/YYYY)
       Col 4: Email
       Col 5: TransactionDate (format YYYYMM)
       Col 6: AmountZakat
       Col 7: AmountInfaq
       Col 8: AmountAnakAsuh
       Col 9: AmountAnakYatim
  7. SaveAs ke 'DonationList.xls'
  8. Stream file ke returns (AddStreamWrapper)
  NOTE: ada fungsi PrintHistTransaction_ (deprecated, dengan underscore) yang menggunakan
        OQL pada DonorTransactionItem — tidak dipakai oleh _intr.py versi aktif.

=== Varian 2: ExportHistTransaction ===
ENTRY:   dialogs/Laporan/fExportDonorTranWeb_data.py → ExportHistTransaction(config, params, returns)
ALUR:
  1. Ambil BeginDate dan EndDate dari params.FirstRecord (dikonversi ke int)
  2. Query SQL raw JOIN 5 tabel (lebih kompleks):
       TRANSACTION t
       INNER JOIN TRANSACTIONITEM ti ON t.transactionid = ti.transactionid
       INNER JOIN ACCOUNTTRANSACTIONITEM ati ON ati.transactionitemid = ti.transactionitemid
       INNER JOIN PRODUCTACCOUNT pa ON pa.accountno = ati.accountno
       INNER JOIN PRODUCT p ON p.productid = pa.productid
       INNER JOIN DONOR d ON d.donorid = t.donorid
       LEFT JOIN INDIVIDUALDONOR di ON di.donorid = d.donorid
       LEFT JOIN WORKAREA wa ON wa.WorkAreaId = di.WorkAreaId
     WHERE t.actualdate >= {BeginDate} AND t.actualdate < {EndDate+1}
  3. Buka template Excel 'tplDonorTransWeb' → worksheet 'Detail'
  4. SetCellValue row 2 col 1 = strPeriod (range tanggal)
  5. Iterasi result dari row 5, 32 kolom per baris:
       Col 1:  'null' (placeholder)
       Col 2:  ActualDate (datetime)
       Col 3:  '' (pa — placeholder)
       Col 4:  '' (psubarea — placeholder)
       Col 5:  '' (busa — placeholder)
       Col 6:  WorkBusinessArea
       Col 7:  '' (cost_ctr — placeholder)
       Col 8:  WorkIdentityNumber (NIP karyawan)
       Col 9:  '' (pernr — placeholder)
       Col 10: DonorName
       Col 11: '' (work_contract — placeholder)
       Col 12: BirthPlace
       Col 13: WorkAreaName
       Col 14: MobilePhone
       Col 15: BirthDate (datetime)
       Col 16: gender_key (CASE: 'P'→'Female', else→'Male')
       Col 17: marital_status_key (CASE: 'K'→'Marrd.', 'B'→'Single', 'S'→'Divc.', else→' ')
       Col 18: WorkPosition
       Col 19: WorkUnit
       Col 20: nominal_zakat
       Col 21: nominal_infak_sedekah
       Col 22: nominal_anak_asuh
       Col 23: nominal_anak_yatim
       Col 24: nominal_dpu
       Col 25: nominal_wakaf
       Col 26: nominal_qurban
       Col 27: nominal_fitrah
       Col 28: currencycode
       Col 29: 0 (placeholder)
       Col 30: email
       Col 31: st_karyawan (CASE: IsInternalEmployee='T'→'ya', else→'tidak')
       Col 32: productid
  6. SaveAs ke 'DonorTransactionList.xls'
  7. Stream file ke returns

── SCHEMA DB ───────────────────────────────────────────────────

ENTITIES (semua dalam schema transaction / fund, PostgreSQL):

=== Varian 1 — tabel yang diquery ===
  - HumanCapitalBatch → tabel: transaction.HUMANCAPITALBATCH
    kolom: batchid (PK), description, batchperioddesc, uploaddate, uploaduserid, transactiondate
  - HumanCapitalBatchItem → tabel: transaction.HUMANCAPITALBATCHITEM
    kolom: batchitemid (PK), description, batchid (FK), transactionid, businessareacode,
           businessareadescription, employeenumber, name, birthdate, birthplace, gender,
           maritalstatus, position, organizationalunit, amountzakat, amountinfaq,
           amountanakyatim, amountanakasuh, iscreateemployeedata, donorid, workareaname,
           mobilephone, amountqurban, amountwakaf
  - Donor → tabel: fund.DONOR
    kolom: donorid (PK), donorno, donorname, ...
  - IndividualDonor → tabel: fund.INDIVIDUALDONOR
    kolom: donorid (PK/FK→DONOR), email, birthdate, ...

=== Varian 2 — tabel yang diquery ===
  - Transaction → tabel: transaction.TRANSACTION
    kolom: transactionid (PK), donorid (FK), actualdate, transactioncode, ...
  - TransactionItem → tabel: transaction.TRANSACTIONITEM
    kolom: transactionitemid (PK), transactionid (FK), amount, currencycode, ...
  - AccountTransactionItem → tabel: transaction.ACCOUNTTRANSACTIONITEM
    kolom: transactionitemid (FK), accountno (FK→PRODUCTACCOUNT), ...
  - ProductAccount → tabel: transaction.PRODUCTACCOUNT
    kolom: accountno (PK), productid (FK→PRODUCT), productcode, ...
  - Product → tabel: transaction.PRODUCT
    kolom: productid (PK), productname, description, productcode, ...
  - Donor → tabel: fund.DONOR
    kolom: donorid (PK), donorno, donorname, ...
  - IndividualDonor → tabel: fund.INDIVIDUALDONOR
    kolom: donorid (PK/FK→DONOR), gender, birthplace, birthdate, email, mobilephone,
           isinternalemployee, workareaid (FK→WORKAREA), workidentitynumber, statusrumah,
           workbusinessarea, workposition, workunit, ...
  - WorkArea → tabel: fund.WORKAREA
    kolom: workareaid (PK), workareaname, ...

RELASI:
  - HumanCapitalBatchItem.batchid → HumanCapitalBatch (FK)
  - HumanCapitalBatchItem.donorid → Donor (FK)
  - IndividualDonor.donorid → Donor (FK, inheritance)
  - IndividualDonor.workareaid → WorkArea (FK)
  - Transaction.donorid → Donor (FK)
  - TransactionItem.transactionid → Transaction (FK)
  - AccountTransactionItem.transactionitemid → TransactionItem (FK)
  - AccountTransactionItem.accountno → ProductAccount (FK)
  - ProductAccount.productid → Product (FK)

── DISCRIMINATORS ──────────────────────────────────────────────
KRITIS — jangan hilangkan saat implementasi:

  Varian 2 menggunakan productcode untuk pivot nominal per jenis ZIS:
  - productcode IN ('0101', '0103') → nominal_zakat
    (0101 = Zakat Penghasilan, 0103 = Zakat Mal/lainnya — konfirmasi ke data produk)
  - productcode IN ('0102')         → nominal_fitrah (Zakat Fitrah)
  - productcode IN ('02021')        → nominal_infak_sedekah
  - productcode IN ('02011')        → nominal_anak_asuh
  - productcode IN ('02012')        → nominal_anak_yatim
  - productcode IN ('02014')        → nominal_dpu (Dana Peduli Ummat)
  - productcode IN ('0301')         → nominal_wakaf
  - productcode IN ('02013', '0401') → nominal_qurban
    (dua kode berbeda = satu nominal qurban — KRITIS, jangan pisahkan)

  IndividualDonor.gender discriminator:
  - 'P' → Female / Perempuan
  - lainnya → Male / Laki-Laki (bukan 'L' eksplisit — gunakan default)

  IndividualDonor.maritalstate discriminator:
  - 'K' → 'Marrd.' (Kawin)
  - 'B' → 'Single' (Belum Kawin)
  - 'S' → 'Divc.'  (Cerai)
  - '' / NULL → ' ' (spasi — export tetap hasilkan kolom)

  IndividualDonor.isinternalemployee discriminator:
  - 'T' → 'ya' (karyawan internal)
  - lainnya → 'tidak'

── PERBEDAAN VARIAN LAMA vs NEW ────────────────────────────────

| Aspek               | Varian Lama (fExportDonorTransaction)      | Varian New (fExportDonorTranWeb)           |
|---------------------|--------------------------------------------|--------------------------------------------|
| Filter utama        | BatchId (pilih dari dropdown HC Batch)     | TglAwal + TglAkhir (date range)           |
| Validasi filter      | Wajib pilih BatchId, gagal jika kosong     | Tidak ada validasi — date default = today  |
| Server method        | PrintHistTransaction                       | ExportHistTransaction                      |
| Excel template       | tplDonorTransactionList                    | tplDonorTransWeb                           |
| Output filename      | DonationList.xls                           | DonorTransactionList.xls                  |
| Sumber data          | HUMANCAPITALBATCH + HUMANCAPITALBATCHITEM  | TRANSACTION + TRANSACTIONITEM (5 tabel)    |
| Jumlah kolom Excel   | 9 kolom                                    | 32 kolom                                   |
| Pivot produk ZIS     | Tidak ada (AmountZakat/Infaq dari batch)   | Ya — CASE per productcode                 |
| Data karyawan        | EmployeeNumber dari batch item             | WorkIdentityNumber dari IndividualDonor    |
| WorkArea             | WorkAreaName sudah ada di batch item       | JOIN ke WORKAREA dari IndividualDonor      |
| Placeholder kolom    | Tidak ada                                  | 7 kolom 'null'/'' (pa, psubarea, dll)      |

── KOMPLEKSITAS ────────────────────────────────────────────────
LEVEL:    SEDANG
ALASAN:
  - Varian 1: 4 tabel JOIN sederhana via HumanCapitalBatch, query non-kompleks
  - Varian 2: 5 tabel INNER/LEFT JOIN, pivot per productcode (8 kondisi CASE),
    32 kolom output, 7 kolom placeholder (kemungkinan relikt SAP HC interface)
  - Tidak ada jurnal akuntansi — murni export data
  - Tidak ada operasi tulis (SELECT-only)
WORKFLOW: Laporan (export data ke Excel — BUKAN CRUD, BUKAN Approval)

── HANDOFF ─────────────────────────────────────────────────────

→ nuwis-seed-gen:
  MENU_KEY: fundraising.report.export-penghimpunan-website
  LABEL:    Export Penghimpunan Website (HC Batch)
  ROLES:    ADM, PHP, SPVPHP

  MENU_KEY: fundraising.report.export-penghimpunan-website-new
  LABEL:    Export Penghimpunan Website (Date Range)
  ROLES:    ADM, PHP, SPVPHP

→ nuwis-db-migrator:
  DWH_VIEWS:
    Varian 1 — kandidat view: dwh.v_export_penghimpunan_hc_batch
      kolom: batchid, batchperioddesc, transactiondate, employeenumber, donorname,
             birthdate, email, transactiondate_yyyymm, amountzakat, amountinfaq,
             amountanakasuh, amountanakyatim
      tabel sumber: transaction.humancapitalbatch, transaction.humancapitalbatchitem,
                    fund.donor, fund.individualdonor

    Varian 2 — kandidat view: dwh.v_export_penghimpunan_website
      kolom: actualdate, workbusinessarea, workidentitynumber, donorname,
             birthplace, workareaname, mobilephone, birthdate, gender_key, marital_status_key,
             workposition, workunit, nominal_zakat, nominal_infak_sedekah, nominal_anak_asuh,
             nominal_anak_yatim, nominal_dpu, nominal_wakaf, nominal_qurban, nominal_fitrah,
             currencycode, email, st_karyawan, productid
      tabel sumber: transaction.transaction, transaction.transactionitem,
                    transaction.accounttransactionitem, transaction.productaccount,
                    transaction.product, fund.donor, fund.individualdonor, fund.workarea
  MIGRATIONS: tidak ada tabel baru — read-only ke tabel yang sudah ada

→ nuwis-python-builder:
  ENDPOINTS:
    GET /api/fundraising/export-penghimpunan-website/hc-batch?batch_id={id}
      → query humancapitalbatch + humancapitalbatchitem + donor + individualdonor
      → stream response Excel
      → validasi: batch_id wajib, 400 jika kosong

    GET /api/fundraising/export-penghimpunan-website?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD
      → query transaction JOIN 7 tabel
      → CASE pivot per productcode untuk nominal ZIS
      → stream response Excel
      → validasi: date_from dan date_to wajib (isf-app: date.today() sebagai default)

  DISCRIMINATORS (copy dari bagian DISCRIMINATORS):
    - productcode IN ('0101', '0103') → nominal_zakat
    - productcode IN ('0102')         → nominal_fitrah
    - productcode IN ('02021')        → nominal_infak_sedekah
    - productcode IN ('02011')        → nominal_anak_asuh
    - productcode IN ('02012')        → nominal_anak_yatim
    - productcode IN ('02014')        → nominal_dpu
    - productcode IN ('0301')         → nominal_wakaf
    - productcode IN ('02013', '0401') → nominal_qurban
    - gender: 'P'→'Female', else→'Male'
    - maritalstate: 'K'→'Marrd.', 'B'→'Single', 'S'→'Divc.', else→' '
    - isinternalemployee: 'T'→'ya', else→'tidak'

→ nuwis-ui-builder:
  PAGE_TYPE: laporan (export-only — tidak ada tampilan preview tabel)
  FIELDS per varian:

  Halaman 1 (hc-batch):
    - batch_id: dropdown/SearchSelect — pilih dari list HumanCapitalBatch
      (label: "Periode Upload", wajib dipilih sebelum export)
    - Tombol "Export Excel" — trigger download

  Halaman 2 (date-range):
    - date_from: DateField.vue — label "Periode Tanggal", default today
    - date_to: DateField.vue — label "s/d", default today
    - Tombol "Export Excel" — trigger download

  FILTERS: lihat FIELDS di atas (filter = satu-satunya interaksi user)
  EXPORT: gunakan downloadBlob() dari shared/utils/download.ts
  UX NOTE: tidak ada preview data — langsung download saat klik tombol
           sesuai Rule #7 Report Pages (no auto-load, tapi di sini tidak ada tabel sama sekali)

==== END MIGRATION_ANALYSIS ====
