# Fund Donor Extras (grup 3b / 010) — Status Implementasi

**Tanggal:** 2026-12-04 · **Portal:** zakat · **Branch:** `feat/fund-donor-extras` · **Status:** BUILD SELESAI (belum di-apply / belum merge)

Sumber: [MIGRATION_ANALYSIS.md](./MIGRATION_ANALYSIS.md) · [specs.md](./specs.md) · [plan.md](./plan.md) · [SUMMARY.md](./SUMMARY.md) · keputusan K1–K5 di `../2026-12-04-013-fund-legacy-gap/README.md`.

## Paket

| Paket | Isi | Status |
|---|---|---|
| B | Konfirmasi Donasi: detail, ganti donatur (kontrak `items/{item_id}/donor` + `new_donor_id`, header ikut diubah), kwitansi (JSON + halaman cetak), hapus (blok non-`F`), cek `SPVFUND` dibuang | ✅ kode + pytest |
| A | Generate NPWZ — aksi baris di daftar donatur individu & korporat; `force` hanya SPVPHP/ADM | ✅ kode + pytest |
| C | Histori Transaksi Donatur (`/fundraising/donors/history`, deeplink `?donor_id=`), export xlsx, cetak | ✅ kode + pytest |
| D | Non Aktivasi Donatur (preview + `expected_count` + proses massal SPVPHP/ADM, tulis `migration.*`) | ✅ kode + pytest |

Endpoint create/update donatur **tidak diubah** (grup 011).

## Keputusan yang diambil (opsi rekomendasi specs)

D1 regenerate NPWZ = 409 `NPWZ_EXISTS` kecuali `force` (SPVPHP/ADM) · D2 halaman histori dibangun, `fHistoryDonor` diserahkan ke 009 ·
D3 = MVP-A (transaksi terotorisasi/diposting: ganti donatur 409; hapus diarahkan ke Histori Transaksi finance) ·
D4 = Opsi A (semantik kandidat legacy tidak diubah; tanpa filter autodebet; role ADM+SPVPHP) · D5 donor id=1 ditolak sebagai target ·
D6 `donortotalfund` hanya disesuaikan bila barisnya ada · D7 'Ubah Transaksi' penuh tidak dimigrasi ·
D8 kwitansi HTML `window.print`, lembaga dari `transaction.parameterglobal.COMPNAME`, Terbilang = `app/shared/terbilang.py`, boleh cetak saat `authstatus='F'` · D9 role mengikuti seed (K1).

## Apply (oleh user, setelah review)

1. `psql -d isf_auth_zakat -f infra/db/migrations/seed/seed-menu-fundraising-donor-extras.sql` (tidak ada migrasi DB bisnis).
2. Restart `api-python bff-api web-vue` (zakat) → user logout + login.
3. `bash -n` sudah lolos untuk `testing/api-e2e/e2e-fund-donor-extras.sh`; jalankan dengan variabel `DONOR_ID`/`TX_ID`… (lihat header skrip). Jangan aktifkan `WRITE_INACTIVATION` dengan cutoff default di DB dev (±10,5 rb donor).

## Sisa / catatan

- `DonorDetailView.vue` kosong hanya ada di **wakaf** (zakat tidak punya) → tidak dihapus (portal wakaf di luar scope).
- Tahap 2 D3-B (entity otorisasi `donation_donor_change`) belum dibangun.
- Panduan operator (`/nuwis-userguide`) belum dibuat.
