==== MIGRATION_ANALYSIS ====

MODUL:   docs/legacy-apps/fund/
PORTAL:  zakat (wakaf: tidak ada padanan — di luar lingkup)
SCOPE:   Penghimpunan › Kegiatan › Target Penghimpunan (ubah + lihat) + 8 Laporan (donatur, top donatur, transaksi per donatur, target penghimpunan, upload HC, rekap HC, data ZIS Account Manager, target ZIS Account Manager)
TANGGAL: 2026-12-04
SUMBER:  `menus/Penghimpunan.mnu`, `menus/popupmenus/parameter/pCollTarget.{mnu,py}`, `pMnuTargetParameter.{mnu,py}`, `dialogs/Parameter/{fDaftarTargetPenghimpunan,fTargetPenghimpunan,fEditPenghimpunan}`, `dialogs/Laporan/*`, `app.mdt`, `default.mcf`
DB DEV:  `mziss_laz_dev` (SELECT read-only; angka baris di bawah dari DB ini)

> Catatan model: modul ini punya satu query dengan >5 JOIN (LapDataDonatur: 1 tabel utama + 9 LEFT JOIN)
> dan 9 dialog. Model `opus` direkomendasikan bila analisis ini perlu diulang/diperdalam.

── FITUR LIST ──────────────────────────────────────────────────

Item `AllowedGroups` kosong pada MenuItem = (diasumsikan) mewarisi grup parent. Asumsi ini TIDAK diverifikasi
di runtime DAF — lihat KEPUTUSAN #6 di SUMMARY.md.

  A1. Target Penghimpunan (daftar periode + ubah/lihat detail)
     MENU:            Kegiatan › Target Penghimpunan (`menus/Penghimpunan.mnu`, OnClick=ShowQueryClick)
     ROLES (legacy):  ADM;PHP;SPVPHP;SPVADM  (menu)
                      popup "Ubah Detail..." → ADM saja (`pCollTarget.mnu`, EditClick)
                      popup "Lihat Detail..." → ADM;PHP;SPVADM;SPVPHP (ViewClick)
                      approver otorisasi → peran `SPVADM` (`fTargetPenghimpunan_data.py:save` → recOtor.id_peran)
     ROLES isf-app:   ADM, PHP, SPVPHP, SPVADM — kode legacy DIPERTAHANKAN (lihat catatan AMBIGU role di bawah)
     DIALOG:          dialogs/Parameter/fDaftarTargetPenghimpunan.*, fTargetPenghimpunan.*, fEditPenghimpunan.*
     MENU_KEY_KANDIDAT: fundraising.target.collection

  B1. Laporan Data Donatur
     ROLES (legacy):  ADM;PHP;SPVPHP
     DIALOG:          dialogs/Laporan/LapDataDonatur.*
     MENU_KEY_KANDIDAT: fundraising.report.donor-data

  B2. Laporan Top Donatur
     ROLES (legacy):  ADM;PHP;SPVPHP
     DIALOG:          dialogs/Laporan/fLapTopDonatur.*
     MENU_KEY_KANDIDAT: fundraising.report.top-donor

  B3. Laporan Transaksi Per Donatur
     ROLES (legacy):  ADM;PHP;SPVPHP
     DIALOG:          dialogs/Laporan/LapTransaksiAllDonatur.*  (FormClassName='LapTransaksiPerDonatur')
     CATATAN:         `dialogs/Laporan/LapTransaksiPerDonatur.*` TIDAK dipakai menu — isinya form pencari donor
                      (FindData/FillDataView), bukan laporan. Abaikan.
     MENU_KEY_KANDIDAT: fundraising.report.donor-transaction

  B4. Laporan Target Penghimpunan
     ROLES (legacy):  (kosong → warisan parent Laporan: ADM;PHP;SPVPHP)
     DIALOG:          dialogs/Laporan/fLapTargetPenghimpunan.*  (FormClassName='LapTargetPenghimpunan')
     MENU_KEY_KANDIDAT: fundraising.report.collection-target

  B5. Laporan Upload Data Human Capital
     ROLES (legacy):  (kosong → warisan parent: ADM;PHP;SPVPHP)
     DIALOG:          dialogs/Laporan/fLaporanUploadHC.*
     MENU_KEY_KANDIDAT: fundraising.report.hc-upload

  B6. Laporan Rekap Data Human Capital
     ROLES (legacy):  (kosong → warisan parent: ADM;PHP;SPVPHP)
     DIALOG:          dialogs/Laporan/fLaporanUploadHCRekap.*  (FormClassName='fLaporanUploadHC', fungsi server `ReportBatchHC` di `_data.py` BERBEDA dari B5)
     MENU_KEY_KANDIDAT: fundraising.report.hc-recap

  B7. Laporan Data ZIS Account Manager
     ROLES (legacy):  ADM;PHP;SPVPHP
     DIALOG:          dialogs/Laporan/LapDataZIS.*  (FormClassName='LapDataDonatur' — nama class salah-salin, abaikan)
     MENU_KEY_KANDIDAT: fundraising.report.marketer-data   [grup 008 / marketer]

  B8. Laporan Target ZIS Account Manager
     ROLES (legacy):  (kosong → warisan parent: ADM;PHP;SPVPHP)
     DIALOG:          dialogs/Laporan/fLapTargetMarketer.*  (FormClassName='LapTargetMarketer')
     MENU_KEY_KANDIDAT: fundraising.report.marketer-target   [grup 008 / marketer]

MENU AMBIGU / DIABAIKAN:
  - Item `Caption='-'` (separator) dan item tanpa Caption `AllowedGroups='ADM;SPVPHP;SPVADM'` di Kegiatan: diabaikan.
  - `Laporan Transaksi Per Donatur` StringTag mengarah ke `LapTransaksiAllDonatur` (bukan `LapTransaksiPerDonatur`) — dikonfirmasi dari .mnu baris StringTag.

AMBIGU — kode role:
  Tabel mapping role di brief hanya mengenal ADM→ADMIN, ACC, KEU, SPVKEU, DIST, ... FUND, UPZ.
  Kode `PHP`, `SPVPHP`, `SPVADM` TIDAK ada di tabel mapping → ditandai AMBIGU → LAPORKAN ke nuwis-architect.
  Fakta dari DB auth dev (`isf_auth_zakat.isf_auth.role_menu_permission`, role_id): ACC, ADM, ADMIN, DIST, GA, KEU, MIGRASI, PHP, QAC,
  SPVACC, SPVADM, SPVDIST, SPVGA, SPVKEU, SPVPHP.  Seed fundraising yang ada (`seed-menu-data-donatur.sql`,
  `menu-fundraising-donation-confirm.sql`) memakai ADM/PHP/SPVPHP apa adanya, BUKAN ADMIN.
  → Usulan: ikuti seed fundraising yang sudah ada (ADM/PHP/SPVPHP/SPVADM). Perlu konfirmasi (SUMMARY #5).

── FORM FIELDS (per dialog) ────────────────────────────────────

### A. TARGET PENGHIMPUNAN

DIALOG: Parameter/fDaftarTargetPenghimpunan  (daftar periode)
  Sumber: `fDaftarTargetPenghimpunan.dfr` qCollTargetPeriod OQL `select from CollTargetPeriod (PeriodId, Periode_Code, PeriodValue, PeriodAmount, self) order by Periode_Code`
  KOLOM GRID:
  - Periode_Code  : String(4)  [-] — Tahun Target
  - PeriodAmount  : Currency   [-] — Target Penghimpunan (total, = SUM target per produk, di-set saat authorize)
  POPUP: pCollTarget.mnu → "Ubah Detail..." (ADM) / "Lihat Detail..." (ADM;PHP;SPVADM;SPVPHP)
  `NewClick` ada di `pCollTarget.py` tetapi TIDAK ada item menu "Baru" dan `ShowFormNewData`→`FormShow('New')` melempar
  'Mode Form Tidak Dikenal' (`fTargetPenghimpunan_intr.py:FormShow`). ⇒ Legacy TIDAK bisa membuat periode baru dari UI.
  `fDaftarTargetPenghimpunan_data.py:GetDataBank` (query `Bank`) = sisa salin, tidak dipanggil dari dfr → abaikan.
  `pMnuTargetParameter.mnu` ("Ubah" → `Ubah()`): popup pada grid produk di fTargetPenghimpunan (ubah target satu produk).

DIALOG: Parameter/fTargetPenghimpunan  (detail periode: mode Edit / View)
  uipCollTargetPeriod (header, imSingleRow) — `fTargetPenghimpunan.svr`:
  - PeriodId     : Integer  [Required*] — (key, hidden; dari baris terpilih)
  - PeriodValue  : Integer  [Optional]  — Tahun Target (read-only)
  - ProductId    : Integer  [Optional]  — (buffer edit satu baris)
  - ProductName  : String(200) [Optional] — Program (read-only)
  - TargetAmount : Currency [Optional]  — Target Penghimpunan (buffer edit satu baris)
  uipCollTarget (grid, imMultiRow, `gTargetPenghimpunan`):
  - ProductId    : Integer  [Required*] — (key, hidden)
  - ProductName  : String(100) [Optional] — Program (read-only)
  - TargetAmount : Currency [Optional→0.0] — Target Penghimpunan (read-only di grid; diubah via panel pListData + tombol "Update Data")
SECTIONS:     pPeriod (header "Ubah Target Penghimpunan" / "Data Target Penghimpunan"), pListData (panel edit satu baris: Nama Produk + Target + "Update Data"),
              gTargetPenghimpunan "List Target Penghimpunan", pAction (Simpan / Tutup). Petunjuk: "Double Click pada 'List Target Penghimpunan' untuk melakukan perubahan data target penghimpunan".
READ_ONLY:    PeriodValue (Tahun), ProductName; di mode View: seluruh form (grid ReadOnly, Simpan disembunyikan, pListData disembunyikan).
              Mode authorize (`defineAuthorizeOperation`): semua read-only, tombol disembunyikan.
HIDDEN:       PeriodId, ProductId (tersimpan di payload otorisasi).

DIALOG: Parameter/fEditPenghimpunan  (popup ubah satu produk — SISA/DEAD CODE)
  uipart: ProductName String(20), Target Integer, PeriodId Integer, TargetId Integer.
  `fTargetPenghimpunan_intr.py:Ubah()` membuka form ini lalu hanya membaca `frm.uipart.Target`; `bProsesClick` hanya menutup form
  (CallServerMethod("Proses") di-comment) sehingga `_data.py:Proses` (tulis langsung `CollTarget.TargetAmount`, TANPA otorisasi) TIDAK pernah terpanggil dari tombol.
  Query `formSetDataEx` juga rusak (mengambil `PeriodId`/`TargetId` dari `sSQL.PeriodId` yang bukan kolom hasil join → None).
  ⇒ Jalur ubah per-produk lewat popup ini TIDAK dimigrasi; cukup edit inline di halaman detail.

### B. LAPORAN — filter, kolom, query

Konvensi legacy semua laporan: tombol Export ke Excel/Cetak → `CallServerMethod(...)` → file `.xls` dari template (`PrintHelper.LoadExcelTemplate('tpl…')`) → `PrintLib.doProcess` mengunduh.
Tidak ada preview di layar. Tanggal legacy = integer `config.Now()`, kondisi `< end+1`.

────────────────────────────────────────────────────────────────
B1. DIALOG: Laporan/LapDataDonatur   (`LapDataDonatur_data.py:GenerateFile`, template `tplDonorList`, file `DataDonatur.xls`)
FILTER (uipFilter, `LapDataDonatur.svr`):
  - IsAllDonorType : String(1) [Optional] — "Seluruh Jenis Donatur" ('T' = semua, 'F' = pilih jenis). Default saat Show(): 'F'
  - jenisdonatur   : String(20) [Optional] — Jenis Donatur: 'C' Korporat / 'I' Individu. Default 'C' (FormSetDataEx)
  - IsAllDate      : String(1) [Optional] — "Seluruh Tanggal Gabung" ('T' semua). Default 'T'
  - joindatea      : Date [Optional] — Tanggal Gabung (dari). Default hari ini
  - joindateb      : Date [Optional] — s/d. Default hari ini
  (`CheckClick`: centang "Seluruh…" menyembunyikan kontrol rentang.)
HEADER EXCEL: "JENIS DONATUR : KORPORAT|INDIVIDU|Korporat dan Individu"; "TANGGAL BERGABUNG : dd-mm-yyyy [s/d dd-mm-yyyy] | Seluruhnya"
KOLOM EXCEL (urut `LsFieldNames`, mulai baris 7, kolom A = nomor urut):
  donorno, donortype(Donatur Individu/Donatur Korporat), WorkIdentityNumber, donorname, addressstreet, addresskelurahan, addresskecamatan,
  addresscity, phonenumber, mobilephone, fax, email, gender, joindate, maritalstate, birthplace, birthdate, NPWP, NPWZ, donorgroup, status,
  isinternalemployee, workareanameinitial, workareaname, workunit, workbusinessarea, workposition, fworkname, economicsector,
  corporatename, jobposition, officeaddress, officekelurahan, officekecamatan, officecity, officephonenumber   (36 kolom data)
QUERY (ringkas; sumber: `LapDataDonatur_data.py:GenerateFile`):
  FROM donor d LEFT JOIN individualdonor i ON d.donorid=i.donorid
    LEFT JOIN enum_varchar jk (eGender × i.gender) / e (eStatusKaryawanMandiri × i.isinternalemployee) / m (eMaritalState × i.maritalstate)
              / st (eStatus × d.status) / g (eDonorGroup × d.donorgroup) / es (eEconomicSector × d.economicsector)
    LEFT JOIN workarea wi (i.workareaidinitial) / w (i.workareaid)  LEFT JOIN fieldofwork f (i.fworkid)
  WHERE d.donorid IS NOT NULL [AND d.donortype=:jenis] [AND d.joindate>=:a AND d.joindate<:b+1]
        AND d.branchcode=<cabang user> AND d.donorid <> 1       ORDER BY donorname
  Catatan: kolom korporat (`corporatedonor`) TIDAK di-JOIN — donor korporat hanya terisi kolom `donor.*`; kolom `i.corporatename/officeaddress/…` ada di `individualdonor`.
  Perhatian: `donorid <> 1` di-HARDCODE (bukan `DEF_DONOR` seperti Top Donatur).
VOLUME (dev): fund.donor = 73.246 baris, semua branchcode='001' (donortype I:73.245 N/R, C:1) → tanpa filter ≈ 73 rb baris.

────────────────────────────────────────────────────────────────
B2. DIALOG: Laporan/fLapTopDonatur   (`fLapTopDonatur_data.py:PrintTopDonatur`, template `tplTopDonatur` sheet 'Detail', file `TopDonatur.xls`)
FILTER: TglAwal Date [Required] — Periode Tanggal; TglAkhir Date [Required] — s/d.  Default hari ini. (Tanpa validasi client — awal>akhir tidak dicek.)
KOLOM: DonorNo, DonorName, DonorType (Donatur Individu/Donatur Korporat), WorkIdentityNumber (NIP), TotalDonasi
QUERY (`GenerateReportDataset`):
  SELECT d.donorno, d.donorname, CASE donortype…, di.WorkIdentityNumber, SUM(ti.amount) AS TotalDonasi
  FROM transaction t, transactionitem ti, accounttransactionitem ati, donor d
       LEFT JOIN individualdonor di ON d.donorid=di.donorid  LEFT JOIN corporatedonor dc ON d.donorid=dc.donorid   (dc tidak dipakai)
  WHERE t.transactionid=ti.transactionid AND ti.transactionitemid=ati.transactionitemid AND ati.donorid=d.donorid
        AND t.actualdate>=:begin AND t.actualdate<:end+1 AND d.branchcode=<cabang user> AND d.donorid <> <DEF_DONOR>
  GROUP BY d.donorno, d.donorname, donortype, di.WorkIdentityNumber ORDER BY TotalDonasi DESC
  `DEF_DONOR` = `transaction.parameterglobal` kode_parameter='DEF_DONOR' (nilai_parameter=1 di dev).
  Perhatian: SUM(ti.amount) TANPA tanda mutasi (mutationtype) dan TANPA `authstatus` filter, tanpa `accounttitype` filter (di DB dev `ati.donorid` hanya terisi pada accounttitype='D', jadi ekuivalen).
  Tidak ada batas "Top N" — semua donatur diurut turun.

────────────────────────────────────────────────────────────────
B3. DIALOG: Laporan/LapTransaksiAllDonatur  (class LapTransaksiPerDonatur; `_data.py:PrintHistTransaction`, template `tplDonorTransHistory` sheet 'Detail' + 'Rekap', file `DonorTranHistory.xls`)
FILTER:
  - TglAwal    : Date   [Required] — Periode Tanggal (client: tidak boleh kosong)
  - TglAkhir   : Date   [Required] — s/d (client: tidak boleh kosong; awal ≤ akhir)
  - FilterDonor: String(1) [Required] — Filter Donatur: 'A' semua / 'S' satu donatur. Default 'A'
  - LDonor.DonorNo/DonorId/DonorName : lookup Donor — Pilih Donatur (wajib bila 'S': "Data Donatur belum dipilih")
VALIDASI CLIENT (`LapTransaksiPerDonatur_intr.py:CheckInput`): tgl awal/akhir wajib, awal ≤ akhir, donor wajib bila FilterDonor='S'.
KOLOM Detail: DonorNo, DonorName, NIP (WorkIdentityNumber), Tanggal (dd-mm-yyyy), Jumlah (Amount), Nama Akun (LFinancialAccount.AccountName), Jenis ('Rutin' bila donorgroup='R' else 'Non Rutin').
  DonorNo/Name/NIP hanya dicetak pada baris pertama tiap donor. Footer: Total Donasi Rutin, Total Donasi Non Rutin, Total Donasi.
KOLOM Rekap: DonorNo, DonorName, NIP, Total (per donor).
QUERY (OQL `SELECT FROM transaction.DonorTransactionItem` = tabel `ACCOUNTTRANSACTIONITEM`, `app.mdt` TypeName='DonorTransactionItem'):
  kolom: TransactionItemId, LTransaction.{ActualDate, TransactionCode, ReferenceNo, Description, Inputer, TransactionNo}, MutationType, Amount,
         LFinancialAccount.AccountName, LDonor.{DonorName, DonorNo}
  WHERE LTransaction.ActualDate>=:begin AND <:end+1 [AND DonorId=<donor terpilih>]   ORDER BY DonorNo, ActualDate, TransactionItemId
  + lookup seluruh donor (`GetListEmployee`: Donor LEFT JOIN individualdonor, corporatedonor) untuk NIP & DonorGroup.
  Perhatian: TIDAK ada filter cabang (donor cabang manapun tampil) — celah keamanan legacy. Amount tanpa tanda mutasi.
  Bug latent: `LsEmployee[ds.DonorNo]` → KeyError bila donor tak ada di daftar (tidak mungkin pada data normal).

────────────────────────────────────────────────────────────────
B4. DIALOG: Laporan/fLapTargetPenghimpunan   (`fLapTargetPenghimpunan_data.py:PrintTargetPenghimpunan`, template `tplTargetPenghimpunan`, file `TargetPenghimpunan.xls`)
FILTER: YearPeriod Integer [Required] — Tahun Target (dfr: kontrol "Tahun Target" bertipe integer; kontrol jenisdonatur/joindatea/joindateb/LPeriode di .svr adalah SISA salinan — tidak dipakai server).
VALIDASI SERVER: periode untuk `PeriodValue = YearPeriod` harus ada → else "Belum ada data target penghimpunan untuk tahun {X}".
KOLOM: No, Program (productname), Target (targetamount), Realisasi (realizationamount); baris TOTAL. Sel B2 = Periode_Code.
QUERY:
  SELECT p.productname, c.targetamount,
         SUM(CASE WHEN t.mutationtype='D' THEN -t.amount ELSE t.amount END) AS realizationamount
  FROM transaction.product p, COLLTARGET c
       LEFT JOIN (SELECT ti.mutationtype, ti.amount, pa.productid
                  FROM transaction t, transactionitem ti, accounttransactionitem ati, productaccount pa
                  WHERE t.transactionid=ti.transactionid AND ti.transactionitemid=ati.transactionitemid
                        AND ati.accountno=pa.accountno AND ati.accounttitype='D') t ON t.productid=c.productid
  WHERE p.productid=c.productid AND c.periodid=:periodid GROUP BY p.productname, c.targetamount
  ⚠ Realisasi legacy = AKUMULASI SEMUA WAKTU (subquery tanpa filter tanggal/tahun, tanpa cabang) dibandingkan dengan target TAHUNAN
    — kemungkinan bug legacy. Bandingkan B8 yang memfilter `extract(year from t.actualdate)={Year}`. → KEPUTUSAN #2.
  ⚠ Hanya produk yang sudah punya baris COLLTARGET untuk periode itu yang muncul.
  Discriminator: accounttitype='D'; mutationtype 'D' = pengurang (refund/koreksi).

────────────────────────────────────────────────────────────────
B5. DIALOG: Laporan/fLaporanUploadHC   (`fLaporanUploadHC_data.py:ReportBatchHC`, template `tplHumanCapitalBatch`, file `UploadHC.xls`; 4 sheet)
FILTER: LHumanCapitalBatch (BatchId, BatchPeriodDesc) [Required] — Batch Upload (lookup `transaction@lookupBatchHC`; dropdown batch HC).
        (jenisdonatur/joindatea/joindateb di .svr = sisa salinan, tidak dipakai.)
SHEET 1 'DataDonasi' (header B2/A2 = BatchPeriodDesc): per `humancapitalbatchitem` (BatchId) JOIN `donor`:
  DonorNo, EmployeeNumber, DonorName, AmountZakat, AmountInfaq, AmountAnakAsuh, AmountAnakYatim, AmountWakaf, AmountQurban (coalesce 0) + baris TOTAL DONASI.
SHEET 2 'DonaturBaru': item dengan `IsCreateEmployeeData='T'` → DonorNo, EmployeeNumber, DonorName (dedupe per DonorNo).
SHEET 3 'DonaturResign': item dengan SALAH SATU amount < 0 → DonorNo, EmployeeNumber, DonorName (dedupe per DonorNo; amount negatif = donatur resign/pembatalan).
SHEET 4 'DonaturBelumSI': `humancapitalpassedreport` (BatchId) JOIN donor JOIN individualdonor → DonorNo, WorkIdentityNumber, DonorName,
  + komitmen (DonorCommitment.CommitmentAmount) per akun HARDCODE: Zakat=`BANK0001`, Infaq=`BANK0003`, AnakAsuh=`BANK0005`, AnakYatim=`BANK0006`, Wakaf=`BANK0009`, Qurban=`BANK0017`  (DISCRIMINATOR).
  Verifikasi DB dev: `fund.donorcommitment.accountno` BANK0001 ZAKAT (11.455), BANK0003 INFAQ/SHADAQOH, BANK0005 ANAK ASUH, BANK0006 ANAK YATIM, BANK0009 (wakaf; nama akun kosong di financialaccount), BANK0017 QURBAN.
  Tidak ada filter cabang.
VOLUME dev: humancapitalbatch=165, humancapitalbatchitem=807.989 (≈4,9 rb/batch), humancapitalpassedreport=350.477.

────────────────────────────────────────────────────────────────
B6. DIALOG: Laporan/fLaporanUploadHCRekap   (`fLaporanUploadHCRekap_data.py:ReportBatchHC`, template `tplHumanCapitalRekap`, file `UploadHC.xls`; 1 sheet 'DataDonasi')
FILTER: BeginDate Date [Required] — Periode; EndDate Date [Required] — s/d. Default hari ini (FormSetDataEx). Tanpa validasi client.
  (Lookup batch & field lain di dfr/.svr = sisa; `LBatchOnExit` di intr tidak dipakai.)
KOLOM: DonorNo, EmployeeNumber, DonorName, Zakat, Infaq, AnakAsuh, AnakYatim, Wakaf, Qurban (SUM per donor) + baris TOTAL DONASI.
  Header A2: "Periode dd-mm-yyyy s/d dd-mm-yyyy".
QUERY:
  SELECT bi.donorid, d.donorno, d.donorname, bi.employeenumber, SUM(coalesce(bi.amountzakat,0)) …(6 kolom)
  FROM humancapitalbatch b JOIN humancapitalbatchitem bi ON b.batchid=bi.batchid JOIN donor d ON bi.donorid=d.donorid
  WHERE b.transactiondate >= :begin AND b.transactiondate <= :end GROUP BY bi.donorid, d.donorno, d.donorname, bi.employeenumber
  ⚠ `<= :end` pada kolom timestamp (batch transactiondate di dev bertanggal 00:00:00) — benar bila batch selalu tengah malam; di implementasi baru
    pakai `< :end + 1 day` agar aman. Kode DonaturBaru/Resign/BelumSI sheet di-comment (hanya DataDonasi).
  Tanpa filter cabang.

────────────────────────────────────────────────────────────────
B7. DIALOG: Laporan/LapDataZIS   (`LapDataZIS_data.py:GenerateFile`, template `template_all`, file `ListMarketer.xls`)
FILTER: jenisdonatur String [Required] — "Jenis ZIS Account Manager": 'E' Eksternal / 'I' Internal (default 'I'; nama field legacy 'jenisdonatur' menyesatkan).
        joindatea/joindateb Date — Tanggal Gabung/Sampai (default hari ini). ⚠ TIDAK dipakai pada query — hanya dicetak di header "PERIODE : mm/dd/yyyy s.d mm/dd/yyyy".
KOLOM: NO, KODE MARKETER (marketercode), NAMA MARKETER (marketername), ALAMAT (marketeraddress). Kolom 5–8 header kosong (alamat kelurahan/kec/kota/HP di-comment).
QUERY: `SELECT * FROM marketer WHERE marketertype='<E|I>'` (tanpa filter cabang/tanggal; injeksi string — pakai bind param).
Tabel: `fund.marketer` (kolom: marketerid, marketercode, marketername, marketertype, marketeraddress, marketermobilephone, branchcode, cpname, supervisiorid, cpphonenumber, jenismarketer, joindate, employeeid, status, statusedit). DEV: 0 baris.
Dependensi: master marketer (grup 008).

────────────────────────────────────────────────────────────────
B8. DIALOG: Laporan/fLapTargetMarketer   (`fLapTargetMarketer_data.py:PrintTargetMarketer`, template `tplTargetMarketer`, file `TargetMarketer.xls`)
FILTER: Tahun Integer [Required] — Tahun (tanpa validasi client).
KOLOM: No, Nama (marketername), Jenis (E→'Eksternal', I→'Internal'; nilai lain → KeyError legacy), Target (mt.targetamount), Realisasi; baris TOTAL. Sel B2 = Tahun.
QUERY:
  SELECT m.marketerid, m.marketername, m.marketertype, mt.targetamount, t.realizationamount
  FROM marketer m LEFT JOIN marketertarget mt ON m.marketerid=mt.marketerid AND mt.year=:Tahun
   LEFT JOIN (SELECT t.marketerid, SUM(CASE WHEN ti.mutationtype='D' THEN -ti.amount ELSE ti.amount END) AS realizationamount
              FROM transaction t, transactionitem ti, accounttransactionitem ati
              WHERE t.transactionid=ti.transactionid AND ti.transactionitemid=ati.transactionitemid
                    AND ati.accounttitype='D' AND extract(year from t.actualdate)=:Tahun GROUP BY t.marketerid) t ON t.marketerid=m.marketerid
  ORDER BY m.marketertype DESC, m.marketername ASC
Tabel: `fund.marketertarget` (targetid PK, marketerid, year, targetamount, realizationamount[kolom tersimpan, tidak dipakai laporan]) — DEV: 0 baris.
⚠ DEV: `transaction.transaction.marketerid` NULL di SEMUA 274.851 baris dan `accounttransactionitem.marketerid` kosong → realisasi marketer = 0 sampai alur penghimpunan mengisi marketer.
Dependensi: grup 008 (CRUD marketer + marketertarget, dan isi `marketerid` pada transaksi penghimpunan).

── UI FLOW ─────────────────────────────────────────────────────

ON OPEN (A — Target Penghimpunan):
  - Daftar: grid CollTargetPeriod urut Periode_Code (WindowSize 20); popup "Ubah Detail" (ADM) / "Lihat Detail".
  - Detail (`fTargetPenghimpunan_data.py:FormSetDataEx`): baca `CollTargetPeriod` by PeriodId; isi uipCollTarget dari
    `SELECT P.ProductId, P.ProductName, C.TargetAmount FROM transaction.Product P LEFT OUTER JOIN CollTarget C ON P.PRODUCTID=C.PRODUCTID WHERE P.ProductType IN ('C','Z') AND P.IsDetail='T'`
    ⚠ LEFT JOIN TIDAK membatasi `C.PeriodId = :PeriodId` → bila ada >1 periode, produk muncul berulang / target periode lain bocor. Di dev hanya 1 periode (2013) sehingga tidak terlihat. Implementasi baru WAJIB `AND c.periodid = :period_id`.
    TargetAmount NULL → 0.0.
ON OPEN (B — laporan): default filter dari FormSetDataEx masing-masing (tanggal = hari ini; B3 FilterDonor='A'; B1 jenis 'C'/semua tanggal; B7 jenis 'I').
ON SAVE (A):
  - Validasi client: tidak boleh 0 baris ("Tidak Ada Data yang dapat disimpan"); `gridBeforePost`/`CheckInput`: TargetAmount < 0 ditolak ("Nilai Target tidak boleh negatif. Silahkan perbaiki data untuk program X"); NULL → 0.0; grid tak bisa hapus/tambah baris.
  - `CallServerMethod('save')` → pesan sukses "Data Berhasil Disimpan. Silahkan di otorisasi".
  - ExecuteScript calls: `app.rexecscript("enterprise", "api/otorisasi.storeDataPacket", ph)` (tidak ada ExecuteScript lain). Tidak ada CallServerMethod('SimpanData').
ON EXPORT (B): CallServerMethod ke fungsi `GenerateFile|PrintTopDonatur|PrintHistTransaction|PrintTargetPenghimpunan|ReportBatchHC|PrintTargetMarketer` → file xls. Tidak ada ExecuteScript.

── SAVE LOGIC ──────────────────────────────────────────────────

ENTRY:   dialogs/Parameter/fTargetPenghimpunan_data.py → `save(config, params, returns)` (maker) dan `authorize(config, params, returns)` (checker), `reject` = no-op
ALUR (maker — `save`):
  1. `config.BeginTransaction()`
  2. `recOtor = otorisasi.prepareParameterOtorisasi(params)`: kode_entri='FUND011', keterangan='Ubah Target Penghimpunan {PeriodValue}', info1=PeriodValue,
     tipe_target=0, id_peran='SPVADM', nama_tabel='CollTarget', tipe_key=2, key_int=PeriodId
  3. `app.rexecscript("enterprise","api/otorisasi.storeDataPacket", ph)` — seluruh packet (uipCollTargetPeriod + uipCollTarget) disimpan di antrian otorisasi; CollTarget BELUM berubah.
  4. `config.Commit()`; error → `Rollback()` + `Is_Error/Error_Message` ke client.
ALUR (checker — `authorize`, dipanggil framework setelah SPVADM approve):
  1. Untuk tiap baris uipCollTarget: `GetObjectByNames('CollTarget', {ProductId, PeriodId})`; bila null → `CreatePObject('CollTarget')` set PeriodId/ProductId (INSERT); set `TargetAmount = recTarget.TargetAmount or 0.0`.
  2. Akumulasi TotalAmount.
  3. `CollTargetPeriod.PeriodAmount = TotalAmount`; bila period null → raise 'Data Periode Target tidak ditemukan'.
  4. Tidak ada CreateJournal / jurnal akuntansi. Commit/rollback ditangani framework otorisasi.
  Idempotensi: upsert per (ProductId, PeriodId) → aman diulang.
  Tidak ada limit transaksi; tidak ada cek self-approval di kode ini (diurus framework `enterprise api/otorisasi`).
Laporan: read-only; tidak ada Save().

── SCHEMA DB ───────────────────────────────────────────────────

(Skema di DB dev: schema `fund` untuk tabel parameter/donor/marketer; schema `transaction` untuk transaksi/produk/HC. `transaction.donor`/`transaction.marketer`/`transaction.individualdonor` adalah view/stub — gunakan `fund.*`. `default.mcf`: CollTarget & CollTargetPeriod → liblist `mparam`.)

ENTITIES:
  - CollTargetPeriod → fund.colltargetperiod  (PK periodid)   [DEV: 1 baris: periodid=1, periodvalue=2013, periode_code='2013', periodamount=0.00]
    kolom: periodid int, periodvalue int, periode_code varchar(4), periodamount numeric
  - CollTarget → fund.colltarget  (PK targetid; TANPA default/sequence; TANPA unique(periodid,productid))   [DEV: 16 baris, semua periodid=1, target 0.00; 16 = jumlah produk detail tipe C/Z]
    kolom: targetid int, productid int, periodid int, targetamount numeric, branchcode varchar(5) (tidak pernah diisi legacy)
  - Marketer → fund.marketer  [0 baris]   kolom: lihat B7
  - MarketerTarget → fund.marketertarget (PK targetid) [0 baris]  kolom: targetid, marketerid, year, targetamount, realizationamount
  - Donor → fund.donor [73.246]  kolom utama: donorid, donorno, donorname, donortype, donorgroup, status, joindate, branchcode, marketerid, economicsector, npwp, npwz, address*, phonenumber, fax, input_user, input_date, nonactivedate
  - IndividualDonor → fund.individualdonor [73.245]  (donorid; gender, birthplace, birthdate, maritalstate, mobilephone, email, workidentitynumber, workunit, workbusinessarea, workposition, workareaid, workareaidinitial, fworkid, isinternalemployee, corporatename, jobposition, office*)
  - CorporateDonor → fund.corporatedonor [1]  (tidak dipakai laporan)
  - Enum label → fund.enum_varchar (enum_name, enum_value, enum_description): eGender L/P, eStatusKaryawanMandiri F/T, eMaritalState B/K/S, eStatus A/N, eDonorGroup N/R, eEconomicSector (9 nilai)
  - WorkArea → fund.workarea ; FieldOfWork → fund.fieldofwork
  - DonorCommitment → fund.donorcommitment [25.155]  (donorid, accountno, commitmentamount …)
  - Product → transaction.product (productid, productname, producttype 'C'|'Z', isdetail 'T', …) [16 produk detail C/Z]
  - ProductAccount → transaction.productaccount (accountno → productid; 1:1 terverifikasi: tidak ada accountno ganda)
  - Transaction → transaction.transaction (transactionid, actualdate, donorid, marketerid[NULL semua di dev], branchcode, authstatus ['T' 274.790 / 'F' 61], inputer, transactioncode…)
  - TransactionItem → transaction.transactionitem (transactionitemid, transactionid, branchcode, mutationtype, amount, ekuivalenamount…)
  - AccountTransactionItem (=DonorTransactionItem) → transaction.accounttransactionitem (transactionitemid, accountno, accounttitype, donorid, marketerid, fundentity…)
      accounttitype di dev: 'D' (donorid terisi, 948.224), 'Z', 'C', 'P', NULL → donorid hanya pada 'D'.
  - HumanCapitalBatch → transaction.humancapitalbatch (batchid, batchperioddesc, description, uploaddate, uploaduserid, transactiondate, namafile) [165]
  - HumanCapitalBatchItem → transaction.humancapitalbatchitem (batchitemid, batchid, transactionid, donorid, employeenumber, name, amountzakat/infaq/anakasuh/anakyatim/wakaf/qurban, iscreateemployeedata, workareaname, mobilephone, smslog_*) [807.989]
  - HumanCapitalPassedReport → transaction.humancapitalpassedreport (reportid, batchid, employeenumber, donorid) [350.477]
  - ParameterGlobal → transaction.parameterglobal (kode_parameter 'DEF_DONOR' → nilai_parameter=1)
RELASI:
  - CollTarget.PeriodId → CollTargetPeriod.PeriodId ; CollTarget.ProductId → Product.ProductId   (FK tidak dideklarasikan di DB — hanya PK)
  - MarketerTarget.MarketerId → Marketer.MarketerId ; Donor.MarketerId → Marketer ; Transaction.MarketerId → Marketer
  - AccountTransactionItem.AccountNo → ProductAccount.AccountNo → Product ; AccountTransactionItem.DonorId → Donor
  - HumanCapitalBatchItem.BatchId → HumanCapitalBatch ; .DonorId → Donor ; .TransactionId → Transaction
  - IndividualDonor.DonorId → Donor ; DonorCommitment.DonorId → Donor

Tabel HC (`transaction.humancapitalbatch*`) SUDAH dipakai modul upload ZIS-HC yang ada
(`apps_zakat/api-python/app/modules/finance/upload/hc_zis/commit.py`: INSERT humancapitalbatch/batchitem, DELETE batch + passedreport, UPDATE tanggal) —
TIDAK perlu migrasi tabel baru; laporan hanya membaca tabel yang sama. View DWH yang ada `dwh.v_export_penghimpunan_hc_batch` hanya memuat TOTAL gabungan
(zakat+infaq+…) — tidak cukup untuk B5/B6 (butuh 6 kolom amount terpisah, employeenumber, iscreateemployeedata).

── DISCRIMINATORS ──────────────────────────────────────────────

  - accounttransactionitem.accounttitype = 'D' → Penghimpunan (dana masuk); dipakai realisasi target (B4, B8) & = baris ber-donorid (B2, B3)
  - transactionitem.mutationtype = 'D' → pengurang (angka negatif pada realisasi B4/B8); 'C' → penambah
  - product.producttype IN ('C','Z') AND product.isdetail = 'T' → daftar produk target (C = produk penghimpunan non-zakat/umum, Z = zakat)
  - donor.donortype = 'I' Individu | 'C' Korporat
  - donor.donorgroup = 'R' Rutin | 'N' Non Rutin  (kolom "Jenis" B3: 'R' → "Rutin", selain itu "Non Rutin")
  - donor.status = 'A' Active | 'N' NonActive (enum eStatus)
  - individualdonor.isinternalemployee = 'T' Karyawan Mandiri | 'F' bukan (enum eStatusKaryawanMandiri)
  - marketer.marketertype = 'E' Eksternal | 'I' Internal (B7, B8; nilai lain = error legacy)
  - parameterglobal.kode_parameter = 'DEF_DONOR' → donorid donatur default ("Hamba Allah", =1) dikecualikan dari Top Donatur (B2) dan, hardcode `donorid <> 1`, dari Data Donatur (B1)
  - humancapitalbatchitem.iscreateemployeedata = 'T' → donatur baru (sheet DonaturBaru)
  - humancapitalbatchitem.amount* < 0 (salah satu) → donatur resign (sheet DonaturResign)
  - donorcommitment.accountno: BANK0001 Zakat, BANK0003 Infaq, BANK0005 Anak Asuh, BANK0006 Anak Yatim, BANK0009 Wakaf, BANK0017 Qurban (sheet DonaturBelumSI)
  - transaction.authstatus: 'T' = sudah diposting, 'F' = belum (Konfirmasi Donasi). Legacy laporan TIDAK memfilter authstatus — LIHAT KEPUTUSAN #3.
  - otorisasi legacy: kode_entri='FUND011', id_peran='SPVADM', nama_tabel='CollTarget', tipe_key=2 (key_int=PeriodId)
  - Tahun periode: colltargetperiod.periodvalue (integer) dibandingkan `extract(year from transaction.actualdate)` (B8; B4 legacy tidak memfilter)

── KONTROL KEAMANAN LEGACY (wajib dicatat) ─────────────────────

  | Aspek | Legacy | Implementasi baru wajib |
  |---|---|---|
  | Filter cabang | B1, B2: `d.branchcode = userInfo[4]` (cabang login). B3, B4, B5, B6, B7, B8: TIDAK ada filter cabang. Target (A): global, `colltarget.branchcode` tak dipakai | BFF `_resolve_branch` untuk SEMUA laporan; `branch_code` di view DWH; user single-branch terkunci ke `primary_branch` (403 BRANCH_DENIED bila minta cabang lain) |
  | Otorisasi menu | AllowedGroups pada .mnu | `require_menu(menu_key)` di BFF per endpoint (+ aksi `edit` untuk ubah target) |
  | Maker-checker target | Ya: FUND011, approver SPVADM, tanpa limit nominal | `save-and-submit` entity baru (maker ≠ checker dijaga framework otorisasi); approve via `finance.monitoring.authorization` |
  | Siapa boleh ubah | Popup "Ubah Detail" hanya ADM; lihat ADM/PHP/SPVADM/SPVPHP | sub-key aksi `edit` untuk ADM; `view` untuk keempat role |
  | Siapa boleh hapus/batal | Tidak ada hapus (grid `gridBeforeDelete` menolak) | tidak ada endpoint DELETE |
  | Kolom pelaku | `colltarget` tidak punya kolom userinput/userpengubah; jejak hanya di antrian otorisasi | `inputer_id` dari BFF session ke payload submission (jejak di `otorisasi.submission`); jangan percaya field inputer dari body |
  | Data sensitif | Laporan donor memuat PII (alamat, HP, NPWP/NPWZ, tgl lahir, NIP) tanpa log akses | scope cabang + menu; sanitasi sel xlsx `safe_cell` (formula injection pada donorname dll.); JANGAN log nama/NIP/NPWP donor di log/audit_log |
  | Injeksi | B7 membangun SQL dengan string-format; B1 string-format tanggal/jenis | bind parameter asyncpg ($n), allowlist `donor_type ∈ {I,C}`, `marketer_type ∈ {E,I}` |
  | Batas hasil | Tidak ada | CAP baris (pola `CAP=50_000`, 422 `REPORT_TOO_LARGE`) — B1 dan B3 bisa melampaui (73 rb donor) → lihat KEPUTUSAN #4 |

── KOMPLEKSITAS ────────────────────────────────────────────────

LEVEL:    SEDANG
ALASAN:   A: 2 entitas (colltarget, colltargetperiod), satu entity_type otorisasi baru, tanpa jurnal — rendah-sedang. B: 8 laporan read-only,
          query paling berat B1 (1 tabel + 9 LEFT JOIN, 73 rb baris), B3 (join transaksi–item–akun + lookup donor, ~950 rb baris 'D' total),
          B5 (4 sheet dari 3 tabel, hardcode akun komitmen). Tidak ada jurnal akuntansi bertingkat. Bug/ambiguitas legacy B4 (realisasi tak terfilter tahun),
          B7 (filter tanggal tak berfungsi), join LEFT JOIN target tanpa periode (A) perlu keputusan. Ketergantungan data ke grup 008 untuk B7/B8.
WORKFLOW: A = Approval (maker-checker, bentuk CRUD "ubah saja", tanpa tambah/hapus). B1–B8 = Laporan.

── HANDOFF ─────────────────────────────────────────────────────

→ nuwis-seed-gen:
  MENU_KEY (menu, `isf_auth.menu`):
    fundraising.target.collection        / "Target Penghimpunan"                    / group_label 'Penghimpunan / Kegiatan' / route /fundraising/targets/collection  / ROLES: view=ADM,PHP,SPVPHP,SPVADM ; edit=ADM
    fundraising.report.donor-data        / "Laporan Data Donatur"                   / 'Penghimpunan / Laporan' / ROLES: view=ADM,PHP,SPVPHP
    fundraising.report.top-donor         / "Laporan Top Donatur"                    / ROLES: view=ADM,PHP,SPVPHP
    fundraising.report.donor-transaction / "Laporan Transaksi Per Donatur"          / ROLES: view=ADM,PHP,SPVPHP
    fundraising.report.collection-target / "Laporan Target Penghimpunan"            / ROLES: view=ADM,PHP,SPVPHP (warisan parent — konfirmasi)
    fundraising.report.hc-upload         / "Laporan Upload Data Human Capital"      / ROLES: view=ADM,PHP,SPVPHP (warisan parent)
    fundraising.report.hc-recap          / "Laporan Rekap Data Human Capital"       / ROLES: view=ADM,PHP,SPVPHP (warisan parent)
    fundraising.report.marketer-data     / "Laporan Data ZIS Account Manager"       / ROLES: view=ADM,PHP,SPVPHP   [seed menunggu 008]
    fundraising.report.marketer-target   / "Laporan Target ZIS Account Manager"     / ROLES: view=ADM,PHP,SPVPHP (warisan parent) [seed menunggu 008]
  Plus: baris `otorisasi.entity_config` (mziss_laz): entity_type='collection_target', module='penghimpunan', level_required=1, label='Target Penghimpunan', menu_key='finance.monitoring.authorization'
  Plus: `role_menu_permission` SPVADM → `finance.monitoring.authorization` aksi `edit` (approver) — verifikasi sudah ada.
  Aksi seed pakai kosakata yang ada: view / tambah / edit / hapus / detail.

→ nuwis-db-migrator:
  DWH_VIEWS (apply ke mziss_laz & wakaf TIDAK perlu — hanya zakat; semua view portal-neutral bila skema ada):
    dwh.v_fund_donor            — donorid, donor_no, donor_name, donor_type, donor_type_label, donor_group, status/status_label, join_date, branch_code, npwp, npwz, address_street/kelurahan/kecamatan/city, phone_number, fax,
                                  nik/work_identity_number, mobile_phone, email, gender_label, marital_label, birth_place, birth_date, is_internal_employee_label, work_area_initial_name, work_area_name,
                                  work_unit, work_business_area, work_position, field_of_work_name, economic_sector_label, corporate_name, job_position, office_address/kelurahan/kecamatan/city, office_phone_number, is_default_donor (donorid = DEF_DONOR)
    dwh.v_fund_donor_transaction — transactionitemid, actualdate, branch_code (cabang donor, d.branchcode), donor_id, donor_no, donor_name, donor_type, donor_group, work_identity_number,
                                  transaction_code, transaction_no, reference_no, description, inputer, account_no, account_name, mutation_type, amount (mentah legacy), signed_amount, authstatus
                                  (accounttitype='D' AND donorid IS NOT NULL)
    dwh.v_fund_collection_by_product — transactionitemid, actualdate, year, branch_code, product_id, product_name, product_type, marketer_id, mutation_type, signed_amount, authstatus (accounttitype='D' via productaccount)
    dwh.v_fund_collection_target — period_id, period_year, period_code, product_id, product_name, target_amount  (product C/Z detail LEFT JOIN colltarget PER PERIODE → perbaikan bug join)
    dwh.v_hc_batch_item         — batchitemid, batch_id, batch_period_desc, batch_date (transactiondate), donor_id, donor_no, donor_name, employee_number, amount_zakat/infaq/anak_asuh/anak_yatim/wakaf/qurban, is_create_employee_data, branch_code (donor)
    dwh.v_hc_passed_report      — batch_id, donor_id, donor_no, donor_name, work_identity_number, commitment_zakat/infaq/anak_asuh/anak_yatim/wakaf/qurban (komitmen akun BANK0001/3/5/6/9/17), branch_code
    dwh.v_fund_marketer_target  — marketer_id, marketer_code, marketer_name, marketer_type, branch_code, year, target_amount, realization_amount   [grup 008]; marketer master dibaca langsung bila belum ada view
  MIGRATIONS (skema bisnis, folder infra/db/migrations/fund/):
    1) `fund.colltarget`: sequence/default untuk `targetid` (setval ke MAX+1) + UNIQUE INDEX (periodid, productid)  — wajib sebelum dispatcher INSERT (legacy memakai AutoPrimaryKey).
    2) (opsional, KEPUTUSAN #1) INSERT periode tahun berjalan `fund.colltargetperiod` — di dev hanya periode 2013.
  Tidak ada tabel baru; tabel HC tidak diubah.

→ nuwis-python-builder:
  ENDPOINTS (api-python — Target, maker-checker):
    GET  /api/fundraising/collection-targets/periods               — daftar periode {period_id, period_year, period_code, total_target}
    GET  /api/fundraising/collection-targets/periods/{period_id}   — detail: header + items [{product_id, product_name, target_amount}] (LEFT JOIN colltarget ON productid AND periodid; product C/Z detail)
    (tulis)  entity_type 'collection_target' lewat POST /api/finance/monitoring/authorization/save-and-submit/ ; dispatcher `collection_target_service.create_from_payload`:
       upsert (productid, periodid) → colltarget.targetamount ; set colltargetperiod.periodamount = SUM ; validator: amount ≥ 0, period ada, product ∈ {C/Z detail}, product_id unik; asyncpg transaction.
  ENDPOINTS (report-api, semua GET, filter `branch` hasil _resolve_branch):
    GET /api/fundraising/report/donor-data[/export.xlsx]          donor_type? (I|C), join_date_from?, join_date_to?, page,page_size
    GET /api/fundraising/report/top-donor[/export.xlsx]           date_from, date_to
    GET /api/fundraising/report/donor-transaction[/export.xlsx]   date_from, date_to, donor_id? (null = semua)        + GET /lookup/donors?q=
    GET /api/fundraising/report/collection-target[/export.xlsx]   year
    GET /api/fundraising/report/hc-upload[/export.xlsx]           batch_id (4 sheet)                                   + GET /lookup/hc-batches
    GET /api/fundraising/report/hc-recap[/export.xlsx]            date_from, date_to
    GET /api/fundraising/report/marketer-data[/export.xlsx]       marketer_type (I|E), (join_date_from/to opsional — KEPUTUSAN #7)   [008]
    GET /api/fundraising/report/marketer-target[/export.xlsx]     year                                                  [008]
  DISCRIMINATORS: lihat bagian DISCRIMINATORS di atas (accounttitype='D'; mutationtype D/C; producttype C/Z + isdetail 'T'; donortype I/C; donorgroup R/N; marketertype E/I; DEF_DONOR; iscreateemployeedata 'T'; BANK0001/3/5/6/9/17).

→ nuwis-bff-builder:
  `bff-api/app/modules/fundraising/reports.py` (baru) — prefix `/api/fundraising/report`, `require_menu('fundraising.report.<key>')`, `current_user_id_or_401`, `_resolve_branch`, `get_report_api` (JSON) & `stream_report_export` (xlsx) — salin pola `modules/distribution/reports.py`.
  `bff-api/app/modules/fundraising/collection_target.py` (baru) — GET periods/detail (`require_menu('fundraising.target.collection')`), POST submit → forward ke `save-and-submit` dengan `inputer_id` dari session; tambahkan `'collection_target': 'fundraising.target.collection'` ke `_ENTITY_MENU` di `modules/finance/monitoring.py`.

→ nuwis-ui-builder:
  PAGE_TYPE: Target = list + form (detail edit inline) + submit ke Otorisasi ; Laporan ×8 = laporan (no auto-load, tombol "Tampilkan", export disabled sebelum ada data)
  FIELDS (copy dari FORM FIELDS di atas; nama JSON English snake_case):
    Target: period_year (ro), items[product_id (hidden), product_name (ro), target_amount (Currency ≥ 0)]
    donor-data: donor_type (Semua/Individu/Korporat), join_date_from, join_date_to (DateField; kosong = seluruh tanggal)
    top-donor: date_from, date_to ; donor-transaction: date_from, date_to, donor_scope (all|single) + donor (SearchSelect, wajib bila single)
    collection-target: year ; hc-upload: batch (SearchSelect) ; hc-recap: date_from, date_to ; marketer-data: marketer_type ; marketer-target: year
  FILTERS: sama seperti FIELDS laporan di atas; validasi client: tanggal wajib & awal ≤ akhir (B3 legacy), donor wajib bila single.

==== END MIGRATION_ANALYSIS ====
