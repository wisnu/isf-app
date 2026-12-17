# 012 — Fund Gateway SMS & Email: status implementasi

**Keputusan K4: Opsi A saja** (template + log read-only; tanpa pengiriman). Portal zakat. Branch `feat/fund-gateway`.

| Layer | Status |
|---|---|
| DB | tanpa migrasi (tabel legacy, tanpa ALTER) |
| api-python | selesai — `modules/fundraising/notification/` (template GET/PUT, pengirim email GET, SMS log + log dihapus) |
| BFF | selesai — `modules/fundraising/notification.py` |
| Seed | ditulis, **belum di-apply** — `seed/menu-fundraising-notification.sql` |
| UI | selesai — grup sidebar "Notifikasi", 3 view |
| Test | pytest 17+7, vue-tsc bersih, `testing/api-e2e/e2e-fund-gateway-sms-email.sh` (belum dijalankan ke stack) |
| Validator / Security | PASS / PASS (tanpa HIGH) |

## Keputusan builder
- Pengaturan Pengirim Email read-only, hanya alamat pengirim; password tidak pernah dibaca/ditampilkan.
- Nomor HP log di-mask; scope cabang via `donor.branchcode`; rentang tanggal ≤366 hari.
- Export xlsx & hapus log tidak dibangun.

## Sisa
Opsi B/C (generator, outbox, provider, scheduler) ditunda sesuai K4. Apply seed lalu restart & jalankan e2e.
