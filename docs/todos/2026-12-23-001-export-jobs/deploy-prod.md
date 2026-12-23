# Deploy produksi — Export di belakang layar (#52 Fase 2)

Konfigurasi (service **bff-api**, EasyPanel → Environment):

| Env | Default | Keterangan |
|---|---|---|
| `EXPORT_RETENTION_HOURS` | `24` | Lama file disimpan (jam), valid 1–168. Di luar rentang/bukan angka → 24 + warning saat startup. Hanya berlaku untuk export baru. |
| `EXPORT_MAX_ACTIVE_PER_USER` | `2` | Maks export aktif (antri/berjalan) per pengguna; selebihnya 429 `TOO_MANY_JOBS`. |

Langkah:
1. Terapkan migrasi `isf_auth.export_job` ke auth DB produksi (sebelum kode).
2. Pastikan volume `/data/exports` (`EXPORT_DIR`) terpasang di container bff-api.
3. (Opsional) Set kedua env di atas di EasyPanel → bff-api → Environment.
4. Deploy bff-api, lalu web-vue. FE membaca nilai efektif dari `GET /api/exports/config`.
5. Ubah retensi kemudian: ubah env → deploy ulang bff-api (job lama tidak berubah).
