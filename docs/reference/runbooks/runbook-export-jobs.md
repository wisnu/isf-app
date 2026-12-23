# Runbook — Export di belakang layar (#52 Fase 2, portal Zakat)

Export laporan besar (pertama: Buku Besar) dikerjakan bff-api di belakang layar.
State job di `isf_auth.export_job` (auth DB), file di volume container bff-api (`EXPORT_DIR`,
default `/data/exports`), dihapus otomatis setelah masa retensi.

## Konfigurasi (env bff-api)

| Env | Default | Keterangan |
|---|---|---|
| `EXPORT_DIR` | `/data/exports` | Direktori file di container bff-api (harus volume persisten). |
| `EXPORT_RETENTION_HOURS` | `24` | Masa simpan file (jam), bilangan bulat 1–168. Nilai di luar rentang/bukan angka → 24 + warning di log. Berlaku untuk export yang selesai setelah perubahan; `expires_at` job lama tidak berubah. |
| `EXPORT_MAX_ACTIVE_PER_USER` | `2` | Maks export berjalan (QUEUED/RUNNING) per user, 1–20. Lebih → 429 `TOO_MANY_JOBS`. |

Frontend membaca nilai efektif lewat `GET /api/exports/config` (`retention_hours`,
`max_active_per_user`) — jangan hardcode di UI.

## Dev (compose `infra/docker-compose.zakat.yml`)

1. Terapkan migrasi ke auth DB dev (bukan `isf_auth_zakat` produksi):
   `psql "<DSN isf_auth_zakat_dev>" -f infra/db/migrations/isf_auth/add-export-job.sql` (idempoten).
2. Tidak perlu volume baru: `/data/exports` berada di volume `bff-data` (`isf-zakat-bff-data → /data`) yang sudah
   ada. Restart bff-api agar sweeper & runner aktif:
   `cd infra && sudo -n docker compose -f docker-compose.zakat.yml -f docker-compose.zakat.easypanel.yml up -d bff-api`.
3. Uji: `E2E_PASSWORD=... bash testing/api-e2e/e2e-export-jobs.sh`.

## Produksi (EasyPanel, service bff-api Zakat)

Urutan (kode baru tanpa tabel → POST `/api/exports` gagal 500; sweeper hanya mencatat warning):

1. **Migrasi dulu**: jalankan `infra/db/migrations/isf_auth/add-export-job.sql` ke `isf_auth_zakat`
   (idempoten, hanya `CREATE TABLE/INDEX IF NOT EXISTS`). Backup auth DB sebelumnya sesuai prosedur.
2. **Volume**: tidak perlu tambahan — `docker-compose.zakat.prod.yml` sudah memasang `bff-data:/data`
   pada bff-api, dan `/data/exports` berada di dalamnya (persisten antar deploy).
3. **Environment** (opsional, bila ingin selain default): `EXPORT_RETENTION_HOURS=24`,
   `EXPORT_MAX_ACTIVE_PER_USER=2` di EasyPanel → Environment. Keduanya sudah diteruskan oleh daftar
   `environment:` bff-api di `docker-compose.zakat.prod.yml` (daftar eksplisit — env yang tidak tercantum
   di sana TIDAK sampai ke container). `EXPORT_DIR` biarkan default.
4. Deploy kode bff-api + web-vue (halaman `/exports`), lalu cek log bff-api tidak ada
   warning `EXPORT_DIR tidak bisa dibuat` / `Export sweep failed`.
5. Smoke: buat export CSV Buku Besar dari UI → status Selesai → unduh.

## Operasional

- **Sweeper** (startup + tiap 10 menit, advisory lock `203052`, aman multi-instance):
  file + status `EXPIRED` setelah `expires_at`; job QUEUED/RUNNING dengan heartbeat > 5 menit
  (BFF restart) → `FAILED` "Export terhenti karena server dimulai ulang, silakan ulangi";
  file `<uuid>.<xlsx|csv>[.part]` tanpa job hidup (umur > 10 menit) dihapus; baris `EXPIRED`
  > 30 hari dihapus. File lain di `EXPORT_DIR` tidak disentuh.
- Maks 3 job berjalan paralel per proses bff-api (sisanya QUEUED, heartbeat tetap diperbarui).
- Restart bff-api saat job berjalan → job ditandai `FAILED`, user mengulang dari UI.
- Notifikasi web push saat DONE/FAILED ke perangkat user yang berlangganan (bila VAPID aktif).

## Mengubah retensi / batas export

Set `EXPORT_RETENTION_HOURS` (1–168 jam, default 24) dan/atau `EXPORT_MAX_ACTIVE_PER_USER` (1–20, default 2):
dev di `infra/.env` lalu `up -d bff-api`; prod di EasyPanel → Environment lalu Deploy (sudah diteruskan `docker-compose.zakat.prod.yml`).
Nilai di luar rentang → default + warning di log startup. Retensi baru hanya berlaku untuk export yang
selesai setelahnya (`expires_at` job lama tidak berubah). UI membaca nilai efektif dari `GET /api/exports/config`.
