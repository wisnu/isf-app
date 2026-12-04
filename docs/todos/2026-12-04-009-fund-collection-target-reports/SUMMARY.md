# SUMMARY — fund-collection-target-and-reports (analisis)

Dokumen: `MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md` (folder ini). Tidak ada kode/DB yang diubah.
Catatan model: ada query dengan >5 JOIN (LapDataDonatur: 9 LEFT JOIN) dan 9 dialog → model `opus` direkomendasikan bila analisis diulang/diperdalam.

## Kompleksitas
**SEDANG.** 1 fitur approval (Target Penghimpunan; 2 tabel, tanpa jurnal) + 8 laporan read-only (query terberat: Data Donatur 73 rb baris; Top Donatur / Per Donatur
bergantung ~950 rb baris transaksi donor; Upload HC 4 sheet dari 808 rb baris item). Tabel tidak baru; DWH view baru ×6–7; 1 migrasi kecil (`colltarget` sequence + unique).

## Rekomendasi workflow
- **Target Penghimpunan → Approval** (bentuk "ubah saja": tanpa tambah/hapus). Legacy memakai otorisasi (FUND011, approver SPVADM) → pakai `save-and-submit` entity baru `collection_target`; dispatcher upsert + SUM.
- **8 Laporan → Laporan** via report-api (5-step), preview paged + export xlsx, no auto-load. Dua laporan (marketer) menunggu grup 008.

## Keputusan yang butuh user
1. **Buat periode baru?** Legacy tidak bisa (menu hanya Ubah/Lihat; `NewClick` rusak). Dev hanya punya periode 2013 → laporan B4 tahun berjalan akan "tidak ada data". Tambah fitur "Tambah Periode" / seed tahunan, atau migrasi apa adanya?
2. **Realisasi Laporan Target Penghimpunan (B4):** legacy menghitung realisasi SEMUA WAKTU vs target tahunan (bug?). Disarankan filter `year(actualdate)=tahun target` (seperti B8). Ikuti legacy atau perbaiki? (Angka akan berbeda.)
3. **Filter `authstatus`:** legacy tidak memfilter (`'T'` diposting, `'F'` belum — 61 baris F di dev). Parity (tanpa filter) atau hanya `'T'`? Juga tanda mutasi: legacy Top/Per-Donatur menjumlah `amount` mentah tanpa kurangi mutasi 'D'; B4/B8 memakai tanda.
4. **Batas ekspor:** B1 (73 rb) dan B3 (rentang besar) melebihi `CAP=50.000` pola distribusi. Naikkan CAP khusus + workbook write-only, wajibkan filter, atau 422 saja?
5. **Kode role:** `PHP`, `SPVPHP`, `SPVADM` tidak ada di tabel mapping brief (AMBIGU → lapor nuwis-architect). DB & seed fundraising yang ada memakai ADM/PHP/SPVPHP (dan `ADMIN` juga ada). Usul: pertahankan kode legacy seperti seed yang sudah ada. Setuju?
6. **AllowedGroups kosong** pada 5 item Laporan (Target Penghimpunan, Upload HC, Rekap HC, Target Marketer) → diasumsikan warisan parent (ADM;PHP;SPVPHP). Konfirmasi asumsi ini.
7. **Data ZIS Account Manager (B7):** filter tanggal gabung legacy tidak dipakai (hanya header). Terapkan filter pada `marketer.joindate` (kolom ada) atau buang filter tanggal dari UI?
8. **Scope cabang untuk target & laporan tanpa filter cabang di legacy** (B3–B8, Target global; `colltarget.branchcode` tak terpakai): kunci user single-branch ke cabangnya (rekomendasi keamanan) — untuk B4 ini membandingkan realisasi cabang dengan target global (menyesatkan). Terima, atau B4/B8 khusus user cabang 'all'?
9. **Batas "Top N"** Top Donatur: legacy menampilkan semua donatur; tambah opsi `limit`?

## Ketergantungan ke grup lain
- **Grup 008 (marketer):** B7 & B8 butuh master `fund.marketer` (0 baris di dev) dan `fund.marketertarget` (0 baris); realisasi butuh `transaction.marketerid` terisi (NULL di semua 274.851 transaksi dev) → alur penghimpunan/ konfirmasi donasi harus mengisi marketer. Seed menu B7/B8 sebaiknya menyusul 008.
- **Donor (grup 007 donor / modul `fundraising/donors` yang ada):** B1–B3 memakai `fund.donor` + `individualdonor`; lookup donor B3 sebaiknya satu implementasi dengan modul donor.
- **Otorisasi:** entity baru `collection_target` di registry/`_ENTITY_MENU`/`entity_config` (infra otorisasi yang ada; tidak perlu core baru).
- **Upload HC (finance/upload/hc_zis):** tabel `transaction.humancapitalbatch*` sudah ada & dipakai; laporan hanya membaca — tidak ada perubahan di modul upload.
- Induk: `docs/todos/2026-12-04-013-fund-legacy-gap/` (peta gap grup 007–012).

## Temuan legacy penting (ringkas)
- Target: LEFT JOIN produk–target tidak dibatasi periode (bocor lintas periode bila >1 periode); popup `fEditPenghimpunan` dead code (tulis langsung tanpa otorisasi, tak pernah dipanggil).
- B3/B4–B8 tanpa filter cabang; B7 SQL string-format (rentan injeksi); `donorid <> 1` hardcode di B1 vs `DEF_DONOR` di B2.
- Laporan HC DonaturBelumSI memakai kode akun hardcode BANK0001/3/5/6/9/17.
