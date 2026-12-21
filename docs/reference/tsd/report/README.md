# TSD — Katalog SQL Laporan & Dashboard

| Item | Nilai |
|---|---|
| Dokumen | TSD Back End · katalog SQL baca (read-only) untuk menu Laporan dan Dashboard |
| Versi / tanggal | 1.0 / 2026-12-21 |
| Sumber kode | branch `dev`: `apps_{zakat,wakaf}/report-api/app/modules/**`, BFF `apps_{portal}/bff-api/app/modules/**`, view `infra/db/migrations/dwh/*.sql` |
| Pasangan | SQL yang **menulis** data ada di TSD modul (`../finance/`, `../program/`, …) dan [katalog dispatcher](../dispatcher/README.md) |

> Alur setiap laporan: web-vue (route + `meta.menu_key`, tombol "Tampilkan") → bff-api (`require_menu`, resolusi cabang,
> `stream_report_api` untuk xlsx) → report-api → SQL ke view `dwh.v_*` / tabel bisnis. Setiap entri memuat menu key, route FE,
> endpoint BFF + scope cabang, endpoint report-api, **seluruh SQL berurutan beserta `file:line`** (data + export xlsx),
> definisi view DWH yang dipakai, tabel sumber, dan catatan review. Scope cabang hanya ditegakkan di BFF; report-api
> mempercayai parameter `branch` yang diterimanya.

## Dokumen

| No | Dokumen | Portal | Cakupan |
|---|---|---|---|
| 01 | [01-finance-accounting-cash.md](01-finance-accounting-cash.md) | Zakat | Jurnal Harian, List Transaksi Umum, Transaksi Kas/Bank Harian, Rekapitulasi Kas/Bank, Monitoring Saldo Bulanan, Trial Balance, Neraca, Arus Kas, Buku Besar, Perubahan Dana (+ Detail); lookup bersama; konfigurasi `balancesum*` |
| 02 | [02-finance-transaction.md](02-finance-transaction.md) | Zakat | Penerimaan/Pengeluaran Amil, Penyaluran, Penghimpunan (+ rekap), Piutang Karyawan/Non-Karyawan, Rekap & List Uang Muka, Piutang Realisasi, Realisasi Memo, List UPZ |
| 03 | [03-program-fundraising.md](03-program-fundraising.md) | Zakat | Laporan program/penyaluran (proposal, mustahiq, realisasi rutin/non-rutin/piutang/pengembalian/per mustahiq) dan penghimpunan (donatur, top donor, transaksi donatur, target, HC upload/rekap, marketer, export HC batch & website) |
| 04 | [04-ga-hr.md](04-ga-hr.md) | Zakat | GA: dokumen masuk/keluar, aset tetap, ATK (penerimaan, retur, pemakaian, penghapusan, rekap). HR: daftar karyawan, rekap absensi, rekap gaji, slip gaji, kartu pelatihan |
| 05 | [05-dashboard.md](05-dashboard.md) | Zakat | Dashboard Keuangan, Dashboard Penghimpunan (report-api), Dashboard Penyaluran/kanban memo (api-python), satu entri per widget |
| 06 | [06-wakaf.md](06-wakaf.md) | Wakaf | 5 laporan mirror zakat (Jurnal Harian, List Transaksi Umum, Kas/Bank Harian, Rekap Kas/Bank, Saldo Bulanan) + dashboard wakaf, beserta perbedaannya terhadap zakat |

Setiap dokumen diakhiri bagian `#view-dwh` (definisi view) dan, untuk 01–04, `#temuan` (ringkasan temuan review).

## Di luar katalog ini

- Inquiry/histori yang dilayani api-python (Histori Transaksi, Inquiry Uang Muka/Piutang, Inquiry Anggaran): lihat
  [`../finance/14-transaction-history.md`](../finance/14-transaction-history.md) dan TSD modul terkait.
- Export XLSX dari layar daftar master/upload di api-python (COA, anggaran, upload): lihat TSD modul masing-masing.
