# Parity GL — journalitem isf-app (P1) vs legacy DAF

Tanggal: 2026-12-09 · Portal: zakat · Data pembanding: `mziss_laz_dev`, transaksi `actualdate` 2026.

## Metode

1. **Mesin yang diuji = mesin yang dipakai semua jalur posting** (`app/shared/accounting/`):
   resolver GL (`gl_for_cash_account`, `gl_for_collection`, `gl_for_distribution`, `gl_for_receivable`,
   `gl_for_account`) → `build_lines` (port `Transaction.CreateJournalData`, digerakkan `parameterjournalitem`)
   → `resolve_lines` (validasi akun detail + `accountinstance`, port `GetAcountInstance`).
2. **Parity data (DB dev, tanpa tulis)** — skrip memilih sampel deterministik per kode transaksi 2026
   (`ORDER BY md5(transactionid)`, maks. 500/kode), merekonstruksi `PostingItem` dari `transactionitem` +
   `accounttransactionitem` (fungsi `_repost_posting_items` yang juga dipakai Repost Jurnal), menjalankan
   `build_lines` + `resolve_lines`, lalu membandingkan multiset `(fl_account, branch_code, debit, kredit)` dan
   `accountinstance_id` dengan `journalitem` legacy transaksi yang sama.
   Koneksi asyncpg `transaction(readonly=True)` yang **selalu di-ROLLBACK** (exception di akhir blok); hanya SELECT.
3. **Parity per jalur (capture SQL)** — pytest `tests/finance/test_posting_gl_regression.py`,
   `tests/finance/test_receivable_posting.py`, `tests/generalaffair/test_assets.py` menangkap argumen INSERT
   `journalitem` tiap jalur (fake ledger berisi parameterjournal salinan dev) dan memeriksa akun, D/K, nominal,
   `subaccountcode`, `source_class_id`, `accountinstance_id`, `nilai_kurs=1`, periode jurnal dari tanggal transaksi.

## Hasil parity data (DB dev 2026)

| Kode | Jalur isf-app | Sampel | Identik (akun+cabang+D/K+nominal+instance) | Selisih |
|---|---|---:|---:|---:|
| SD002 | penghimpunan (form) / HC ZIS | 500 | 500 | 0 |
| SDMULTI | upload penghimpunan / ZIS multi bank | 500 | 500 | 0 |
| DD001 | penyaluran | 500 | 500 | 0 |
| DD002 | (retur penyaluran — legacy saja) | 38 | 38 | 0 |
| GT | transaksi umum, depresiasi aset (GA) | 500 | 500 | 0 |
| TI | transfer antar rekening | 500 | 500 | 0 |
| CO | pengeluaran amil | 500 | 500 | 0 |
| CI | penerimaan amil (termasuk kaki `C20`) | 115 | 115 | 0 |
| EAR / PEAR | piutang | 3 / 59 | 3 / 59 | 0 |
| CA / CAR | uang muka / LPJ uang muka | 39 / 39 | 39 / 39 | 0 |

Ringkasan: **3.293 transaksi, 0 selisih, 0 error.** Kode yang tidak muncul di 2026 dev (mis. `SD001`) memakai
mesin & resolver yang sama dengan SD002/SDMULTI (kode jurnal `10`).

## Contoh per jenis (legacy 2026 = hasil mesin baru)

| Kode | Akun | Nama | D | K | subaccountcode | source_class_id | kode jurnal |
|---|---|---|---:|---:|---|---|---|
| SD002 | 420102 | PENERIMAAN DANA RUTIN INFAQ TIDAK TERIKAT | | 20.000 | C02021.001.000 | DonorTransactionItem | 10 |
| | 110105 | MANDIRI … INFAQ/SHADAQOH | 20.000 | | BANK0003 | AccountTransactionItem | 10 |
| SDMULTI | 410103 | PENERIMAAN DANA RUTIN ZAKAT PROFESI | | 1.000 | 0103.001.IDR | DonorTransactionItem | 10 |
| | 110109 | MANDIRI … PENAMPUNGAN ZAKAT (UPZ) | 1.000 | | BANK0007 | AccountTransactionItem | 10 |
| DD001 | 520103 | PENYALURAN DANA INFAQ TERIKAT BINA FISIK | 7.500.000 | | I2BSF001.001.IDR | ZakahDistTransactItem | 10 |
| | 110108 | MANDIRI … ANAK YATIM | | 7.500.000 | BANK0006 | AccountTransactionItem | 10 |
| GT | 210402 | BIAYA ADM BANK | 25.000 | | 210402 | GLTransactionItem | 10 |
| | 110104 | MANDIRI … ZAKAT FITRAH | | 25.000 | BANK0002 | AccountTransactionItem | 10 |
| TI | 110132 | MANDIRI … SEMARANG | 8.400.000 | | BANK0039 | AccountTransactionItem | TI |
| | 110109 | MANDIRI … PENAMPUNGAN ZAKAT (UPZ) | | 8.400.000 | BANK0007 | AccountTransactionItem | TI |
| CO | 530310 | BIAYA KONSUMSI | 50.000 | | 530310 | GLTransactionItem | 10 |
| | 110102 | KAS KECIL | | 50.000 | PC.001.IDR.0015 | AccountTransactionItem | 10 |
| CI | 430201 | BAGIAN AMIL DARI DANA INFAQ TERIKAT | | 302.160,60 | 430201 | GLTransactionItem | 10 |
| | 110108 | MANDIRI … ANAK YATIM (kas sumber) | | 302.160,60 | BANK0006 | AccountTransactionItem | **C20** |
| | 520107 | PENYALURAN DANA INFAQ TERIKAT UNTUK AMIL (`PDG_PORSI_AMIL`) | 302.160,60 | | BANK0006 | AccountTransactionItem | **C20** |
| | 110113 | MANDIRI … REKENING AMIL | 302.160,60 | | BANK0013 | AccountTransactionItem | 10 |
| EAR | 110201 | PIUTANG AMIL (`GLIEMP`) | 1.000.000 | | AR.001.IDR.506201609 | AccountTransactionItem | 10 |
| | 530101 | GAJI PEGAWAI (kanal GL) | | 1.000.000 | 530101 | GLTransactionItem | 10 |
| PEAR | 110201 | PIUTANG AMIL | | 1.000.000 | AR.001.IDR.087781948114 | AccountTransactionItem | 10 |
| | 530101 | GAJI PEGAWAI | 1.000.000 | | 530101 | GLTransactionItem | 10 |
| CAR | 110602 | UANG MUKA KEGIATAN - AMIL (`GLICASHADV`) | | 7.950.000 | CA.001.IDR.900160593 | CAReturnTransactItem | 10 |
| | 110113 | MANDIRI … REKENING AMIL | 1.103.100 | | BANK0013 | AccountTransactionItem | 10 |
| | 5305xx | BIAYA PERJALANAN DINAS (4 akun) | 6.846.900 | | 5305xx | GLTransactionItem | 10 |

## Selisih / catatan yang dijelaskan

1. **Format kolom** (berlaku semua jenis, identik legacy): `kode_kurs='BOOKING'`, `nilai_kurs=1` (IDR),
   `journalitemtype='V'`, `journalitemstatus='P'`, `userid_posting/dateposting/datecreate` terisi,
   `journal.journal_date` = tanggal murni 00:00, `journal.periode_code/fl_accountingperiode/fl_accountingyear`
   dari `accountingday` tanggal transaksi.
2. **Kaki amil `C10/C15`**: legacy **tidak** membuatnya untuk penghimpunan (SD/SDMULTI selalu kode `10`, atau
   `15` lintas cabang); `C10/C15/16` tidak pernah dipakai di data dev (all-time). Mesin baru tetap mendukung
   (`AmilAmount`/`PHPAmount`, butuh `percentage_of_amil`) tetapi tidak ada jalur yang memakainya → tidak ada kaki
   amil yang hilang.
3. **Kaki amil `C20` (penerimaan amil / CI)**: legacy menambah kaki `PDG_PORSI_AMIL` (debit, glinterface produk
   rekening sumber dana) untuk item kas sumber. Kode lama isf-app **tidak** membuat kaki ini (jurnal tak seimbang
   secara GL); sekarang dibuat → identik legacy (115/115). Konsekuensi: `fund_account_no` wajib untuk item kas sumber.
4. **Lintas cabang (kode `15`)**: legacy menambah kaki RAK `1910101` (cabang item). Akun `1910101` (dan `18201`
   untuk `C15`) **tidak ada di COA dev** → legacy maupun isf-app menolak posting
   ("Kode akun GL '1910101' tidak valid / bukan akun detail"). Data 2026 dev tidak punya transaksi `15`.
   Perlu keputusan orkestrator/user bila penghimpunan/penyaluran lintas cabang dibutuhkan (AGENT-REPORT).
5. **CAR (LPJ uang muka)**: legacy membukukan rincian biaya (item GL 5305xx) + kas selisih. Jalur isf-app
   `cash_advance_settlement` hanya mendukung pengembalian penuh (nominal = uang muka) → kini menolak
   nominal ≠ uang muka dengan pesan jelas, bukan memposting jurnal yang berbeda dari legacy. Mesin & resolver
   sudah terbukti identik untuk bentuk lengkap (39/39) bila rincian biaya ditambahkan kelak.
6. **CA / DD002**: tidak ada jalur posting di isf-app (hanya legacy); tercakup oleh uji rekonstruksi.
7. **Pembayaran aset (`payment_type='A'`)** pada penghimpunan/penyaluran: kode GL aset dipakai langsung sebagai
   kaki GL (`GLTransactionItem`, tanpa saldo rekening) — tidak ada contoh di data dev.
