# Grup 009 — Target Penghimpunan + 8 Laporan (build)

**Status:** BUILD BERJALAN · branch `feat/fund-reports` · portal zakat · 2026-12-04

## Keputusan builder (K1–K5 + rekomendasi specs)

| # | Topik | Pilihan |
|---|---|---|
| K1 | Role seed | ADM / PHP / SPVPHP / SPVADM (kode legacy) |
| K3 | Target | Ubah via otorisasi `collection_target` (save-and-submit), approver SPVADM lewat menu izin baru `fundraising.approval.target` (gate dua arah `_ENTITY_APPROVER_MENU`, K6) |
| Q1 | Buat periode baru | Tidak ada fitur "tambah periode" di API/UI (legacy "ubah saja"). Disediakan seed opsional periode tahun berjalan (file SQL terpisah, tidak diapply) |
| Q2 | Realisasi B4 | Per tahun target (`year(actualdate)=year`), bukan all-time |
| Q3 | authstatus | Laporan transaksi hanya `authstatus='T'` (terposting); view menyimpan kolom authstatus. B2/B3 jumlah `amount` mentah (paritas); B4/B8 `signed_amount` |
| Q4 | Batas ekspor | Filter wajib (rentang tanggal ≤ 366 hari untuk B2/B3/B6), CAP ekspor 100.000 baris + workbook write-only; lebih dari itu 422 `REPORT_TOO_LARGE` |
| Q5 | Kode role | K1 |
| Q6 | AllowedGroups kosong | Warisan parent: ADM, PHP, SPVPHP (target juga SPVADM view) |
| Q7 | B7 filter tgl gabung | Diterapkan pada `marketer.joindate` bila kolom ada |
| Q8 | Scope cabang | user `single` dikunci ke cabangnya (`_resolve_branch`); B4/B8: UI menampilkan catatan "realisasi mengikuti cabang, target global" |
| Q9 | Top N | Parameter opsional `limit` (1–1000), default semua |
| Sort order seed | 440 target, 441 approval.target, 442–449 laporan | |
