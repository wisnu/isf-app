# SUMMARY — fund-donor-extras (grup 3b)

**Tanggal**: 2026-12-04 · **Fase**: A (analisis saja; tidak ada kode/DB yang diubah) · Detail: `MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md`

## Kompleksitas & workflow
| Fitur | Level | Workflow |
|---|---|---|
| 1. Generate NPWZ | RENDAH | CRUD (aksi baris) |
| 2. Histori/konfirmasi transaksi donatur (detail · ubah · hapus · kwitansi) | SEDANG | CRUD (perbaikan fitur yang ada) |
| 2b. Histori per donatur | SEDANG | Laporan |
| 3. Non Aktivasi Muzakki Autodebet | SEDANG | Laporan + aksi massal (Custom) |
Model `sonnet` cukup (≤5 dialog, tanpa jurnal bertingkat).

## Temuan terpenting
1. **Generate NPWZ & `fDonaturTransHistory` tidak terjangkau dari menu aktif legacy** (`Penghimpunan.mnu`); hanya ada di `menus/BCK/Transaksi.mnu` / handler tanpa item menu. Popup `pHistoriTransaksi*` = konteks-menu grid "Konfirmasi Transaksi Donasi" (inferensi dari nama handler).
2. **`fHistoryDonor` bukan histori transaksi** — daftar donatur baru per tanggal gabung → serahkan ke grup 009.
3. **Fitur "histori transaksi" sebagian besar sudah ada** di `/fundraising/donation-confirm`, tetapi: **Edit Donatur rusak** (kontrak FE↔BE tak cocok, tipe kolom salah, header transaksi & total donatur tak diupdate), **Kwitansi = 501**, cek role `SPVFUND` tak selaras seed (`PHP/SPVPHP`).
4. **NPWZ**: format `{kode pekerjaan (0→B) | B1/B2 korporat}.{seq6 per sektor usaha}.{sektor}.{KPP}.{PKPP}`; counter `fund.custom_idgen('DONOR.EconomicSector', sektor)`. Legacy bisa meregenerate diam-diam & crash pada NULL. Dev: 0 NPWZ terisi, hanya 25 donor eligible, 4 dari 11 bidang pekerjaan tanpa `fnpwzcode`.
5. **Non aktivasi**: nama "Autodebet" menyesatkan — kandidat = semua donatur individu aktif non-karyawan (kecuali id 1) dgn donasi terakhir ≤ batas tanggal. Dev: **10.572 kandidat**. Server mengabaikan daftar di grid dan menghitung ulang; handler klien punya bug (variabel tak terdefinisi). Menulis ke `migration.uploadbatch` + `tmp_donorinactivated` (35.710 baris historis, 6 batch).
6. **`DonorDetailView.vue` = file kosong 0 byte**, tak di-route → rekomendasi hapus; ganti halaman histori ber-deeplink.

## Rekomendasi maker-checker (ringkas; detail specs §6)
- Hapus/ganti donatur pada transaksi **belum otorisasi & belum posting**: langsung + audit (`transhistoryofchanges` `D`/`E`).
- Transaksi **sudah otorisasi/posting**: hapus → lewat **Histori Transaksi** (jalur 2 yang sudah ada); ganti donatur → **MVP diblokir**, tahap 2 entity otorisasi baru `donation_donor_change`.
- Non aktivasi massal: SPVPHP/ADM saja + preview + `expected_count` + audit (Opsi A); opsi B via `otorisasi.submission`.
- NPWZ: langsung + audit; regenerate (`force`) hanya SPV/ADM.

## Keputusan yang dibutuhkan dari user (specs §9)
D1 NPWZ masih dipakai? & kebijakan regenerate · D2 bangun histori per donatur (legacy tersembunyi)? hapus `DonorDetailView.vue`? · D3 ganti donatur/hapus pada transaksi ter-otorisasi (A blok / B otorisasi) · D4 role & mode non aktivasi, filter "autodebet" · D5 donor anonim id=1 sebagai target ganti donatur · D6 pemeliharaan `fund.donortotalfund` pada input manual · D7 "Ubah Transaksi" penuh tidak dimigrasi · D8 format kwitansi/terbilang/penanda tangan (butuh contoh kwitansi) · D9 kode role `PHP/SPVPHP/BIG/SPVFUND` (AMBIGU → nuwis-architect).

## Ketergantungan ke grup lain
- **007** (master bidang pekerjaan): `fnpwzcode` perlu dapat diatur agar semua pekerjaan bisa generate NPWZ.
- **009** (laporan): "Laporan Data Donatur" (`fHistoryDonor`) & "Laporan Transaksi Per Donatur" beririsan dengan histori donatur.
- **011** (otorisasi FUND parity): kebijakan maker-checker donatur menentukan jalur NPWZ/non aktivasi.
- Finance `transaction-history` dipakai sebagai tujuan hapus transaksi ter-otorisasi/detail jurnal.

## Urutan build yang disarankan
B (perbaiki konfirmasi donasi) → A (NPWZ) → C (histori) → D (non aktivasi). Tidak perlu migrasi DB baru.

## Belum terverifikasi
Semantik `customidgenAPI` (tak ada di repo) · dialog core `transaksi/fTransactionHistoryView` · template RTF kwitansi/histori (tidak ada di repo).
