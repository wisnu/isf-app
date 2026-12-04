# Runbook Deploy — Security Hardening & Perbaikan (dev → prod)

**Cakupan**: semua perubahan di `dev` dari audit 2026-12-03 s/d `0f9ba76` (2026-12-04).
**Rujukan**: [`plan.md`](plan.md) (checklist + log), [`analysis.md`](analysis.md) (temuan S1–S16).
**Portal**: zakat (prod EasyPanel `isf-app-zakat.ekyqmp.easypanel.host`). Wakaf: langkah bertanda *(wakaf)*.

> ⚠️ **Urutan wajib**: Tahap 1 (DB sebelum kode) → Tahap 2 (env) → Tahap 3 (kode) → Tahap 4 (seed setelah kode)
> → Tahap 5 (verifikasi). Membalik urutan bisa membuat BFF/api-python gagal start, atau approve otorisasi
> berstatus AUTHORIZED **tanpa** menulis data.

---

## 0. Persiapan

- [ ] Jadwalkan jendela deploy di luar jam transaksi. **Semua user akan ter-logout** (session lama ditolak).
- [ ] Backup DB prod: `mziss_laz`, `isf_auth_zakat` (*(wakaf)* `mziss_wakaf`, `isf_auth_wakaf`).
- [ ] Catat submission otorisasi yang sedang `PROCESSING` — jangan deploy saat ada batch besar berjalan:
      ```sql
      SELECT id, entity_type, status, updated_at FROM otorisasi.submission WHERE status = 'PROCESSING';
      SELECT batchid, authstatus FROM transaction.batchupload WHERE authstatus = 'Q';
      ```
- [ ] Siapkan DSN prod di shell **tanpa mencetaknya** (jangan `echo`, jangan simpan di file/history):
      ```bash
      read -rs PROD_BIZ_ZAKAT    # DSN mziss_laz
      read -rs PROD_AUTH_ZAKAT   # DSN isf_auth_zakat
      export PROD_BIZ_ZAKAT PROD_AUTH_ZAKAT
      # (wakaf) PROD_BIZ_WAKAF, PROD_AUTH_WAKAF dengan cara yang sama
      ```
      Semua perintah `psql` di bawah memakai `-v ON_ERROR_STOP=1`. Semua file **idempoten** (aman diulang).

---

## Tahap 1 — Migrasi DB (SEBELUM kode baru)

Kode baru membaca kolom/tabel ini; tanpanya BFF/api-python error saat runtime.

### 1a. Auth DB — `isf_auth_zakat` *(dan wakaf: `isf_auth_wakaf`)*

| # | File | Isi | Tanpa ini |
|---|---|---|---|
| 1 | `infra/db/migrations/seed/backfill-role-menu-actions.sql` | Setiap (role, menu) yang punya `view` mendapat `tambah/edit/hapus/detail` | **Semua endpoint tulis 403** (BFF kini cek aksi per method) |
| 2 | `infra/db/migrations/isf_auth/add-session-version-and-login-failure.sql` | Kolom `users.session_version`, tabel `login_failure` | Login & setiap request terautentikasi error |
| 3 | `infra/db/migrations/isf_auth/add-menu-cache-version.sql` | Tabel versi cache menu (S13) | Tidak error; cache menu kembali TTL 5 menit |

```bash
for f in seed/backfill-role-menu-actions.sql \
         isf_auth/add-session-version-and-login-failure.sql \
         isf_auth/add-menu-cache-version.sql; do
  psql "$PROD_AUTH_ZAKAT" -v ON_ERROR_STOP=1 -f "infra/db/migrations/$f" || break
done
# (wakaf) ulangi dengan "$PROD_AUTH_WAKAF"
```

Verifikasi:
```sql
-- jumlah tiap aksi harus sama dengan jumlah 'view'
SELECT action, COUNT(*) FROM isf_auth.role_menu_permission GROUP BY action ORDER BY action;
SELECT column_name FROM information_schema.columns
 WHERE table_schema='isf_auth' AND table_name='users' AND column_name='session_version';
```

### 1b. Business DB — `mziss_laz`

| # | File | Isi |
|---|---|---|
| 4 | `infra/db/migrations/otorisasi/006_dispatch_idempotency_and_batch_sweeper.sql` | Kolom `submission.dispatch_started_at/dispatched_at`, tabel `otorisasi.batch_processing` (anti posting ganda, sweeper batch) |
| 5 | `infra/db/migrations/transaction/013_upload_zis_multi_bank_ensure_cols.sql` | Kolom upload ZIS Multi Bank (fitur `313002f`) — bila belum pernah dijalankan |

```bash
psql "$PROD_BIZ_ZAKAT" -v ON_ERROR_STOP=1 -f infra/db/migrations/otorisasi/006_dispatch_idempotency_and_batch_sweeper.sql
psql "$PROD_BIZ_ZAKAT" -v ON_ERROR_STOP=1 -f infra/db/migrations/transaction/013_upload_zis_multi_bank_ensure_cols.sql
```

> 006 aditif: kode lama tetap jalan setelah migrasi, jadi aman dijalankan lebih dulu.

---

## Tahap 2 — Environment EasyPanel

| Variabel | Nilai | Wajib | Keterangan |
|---|---|---|---|
| `INTERNAL_API_TOKEN_ZAKAT` | string acak ≥ 16 karakter, mis. `openssl rand -hex 32` | **Ya** | Lihat §Penjelasan. Tanpa ini BFF, api-python, report-api **gagal start** di prod (disengaja) |
| `FORWARDED_ALLOW_IPS` | default `172.16.0.0/12,10.0.0.0/8,127.0.0.1` | Tidak | IP asli user di balik Traefik untuk rate limit login & audit. **Jangan `*`** |
| `DB_SSLMODE` | `prefer` (default) / `require` bila DB beda host | Tidak | Dulu dipaksa `disable` |
| `SESSION_MAX_AGE_SECONDS` | default `28800` (8 jam) | Tidak | Batas umur session |
| `SESSION_IDLE_TIMEOUT_SECONDS` | default `1800` (30 menit) | Tidak | Logout otomatis bila idle |
| `LOGIN_RATE_LIMIT_MAX` / `LOGIN_RATE_LIMIT_USER_MAX` | default `5` / `20` per 15 menit | Tidak | Per (username, IP) / per username |
| `UPLOAD_MAX_BYTES` | default `10485760` (10 MB) | Tidak | Batas upload Excel |

`SESSION_SECRET_ZAKAT` dan `CORS_ORIGIN` sudah ada sebelumnya — tidak berubah.

---

## Tahap 3 — Deploy kode

- [ ] Deploy **web-vue dan bff-api bersamaan** (header CSRF baru `X-Requested-With`: bundle lama di browser akan
      403 saat menyimpan sampai di-reload).
- [ ] Deploy api-python dan report-api (butuh `INTERNAL_API_TOKEN` yang sama dengan BFF).
- [ ] Pastikan keempat service *healthy* (`/health`). Bila BFF/api-python crash saat start: cek log —
      `INTERNAL_API_TOKEN wajib di production` atau `DB_SSLMODE tidak valid`.
- [ ] Cek log api-python: sweeper otorisasi & batch berjalan saat startup (tidak ada error).

---

## Tahap 4 — Seed (SETELAH kode baru jalan)

Seed `entity_config` mendaftarkan entity yang dispatcher-nya hanya ada di kode baru. Bila dijalankan sebelum
kode baru, approve akan **AUTHORIZED tanpa menulis apa pun**.

### 4a. Business DB — `mziss_laz`

| # | File | Isi |
|---|---|---|
| 6 | `infra/db/migrations/seed/seed-entity-config-budget.sql` | Entity `budget`, `budget_update`, `budget_delete` (tambah/edit/hapus anggaran via otorisasi) |
| 7 | `infra/db/migrations/seed/seed-entity-config-budget-import.sql` | Entity `budget_import` (import Excel) |
| 8 | `infra/db/migrations/seed/seed-otorisasi-zis-multi-bank-config.sql` | Entity upload ZIS Multi Bank — bila belum |
| 9 | `infra/db/migrations/otorisasi/007_submission_budget_hold_index.sql` | Index cek hold anggaran (opsional, kapan saja) |

```bash
for f in seed/seed-entity-config-budget.sql seed/seed-entity-config-budget-import.sql \
         seed/seed-otorisasi-zis-multi-bank-config.sql otorisasi/007_submission_budget_hold_index.sql; do
  psql "$PROD_BIZ_ZAKAT" -v ON_ERROR_STOP=1 -f "infra/db/migrations/$f" || break
done
```

### 4b. Auth DB — `isf_auth_zakat`

| # | File | Isi |
|---|---|---|
| 10 | `infra/db/migrations/seed/update-menu-route-path-english.sql` | Route path menu Indonesia → English (path lama tetap di-redirect) |
| 11 | `infra/db/migrations/seed/seed-menu-upload-zis-multi-bank.sql` | Menu upload ZIS Multi Bank — bila belum |
| 12 | `infra/db/migrations/seed/seed-menu-export-penghimpunan-website.sql` | Menu export website (diperbarui ke path English) |

```bash
for f in update-menu-route-path-english.sql seed-menu-upload-zis-multi-bank.sql \
         seed-menu-export-penghimpunan-website.sql; do
  psql "$PROD_AUTH_ZAKAT" -v ON_ERROR_STOP=1 -f "infra/db/migrations/seed/$f" || break
done
```

### 4c. *(wakaf)* Auth DB — `isf_auth_wakaf`

| # | File | Isi |
|---|---|---|
| 13 | `infra/db/migrations/seed/seed-menu-appadmin-wakaf.sql` | Menu admin users/branches/roles + izin ADM & SPVADM |

```bash
psql "$PROD_AUTH_WAKAF" -v ON_ERROR_STOP=1 -f infra/db/migrations/seed/seed-menu-appadmin-wakaf.sql
```

Selesai: `unset PROD_BIZ_ZAKAT PROD_AUTH_ZAKAT PROD_BIZ_WAKAF PROD_AUTH_WAKAF`.

---

## Tahap 5 — Verifikasi pasca-deploy

- [ ] Umumkan: **semua user login ulang** (session lama otomatis 401 → diarahkan ke halaman login).
- [ ] Login user single-branch (mis. RAIS) & all-access (mis. HADI): sidebar tampil, path generalaffair English.
- [ ] Simpan transaksi apa pun (mis. penerimaan amil) → sukses (bukan 403). 403 = backfill (Tahap 1 #1) belum jalan
      atau bundle lama → hard-reload.
- [ ] Halaman Otorisasi menampilkan `PENDING` + `PROCESSING`; approve submission penghimpunan → AUTHORIZED.
- [ ] Tambah/edit/hapus anggaran → submission PENDING; revisi anggaran yang sedang menunggu → ditolak "on hold".
- [ ] Export laporan (xlsx) terunduh; upload Excel > 10 MB ditolak dengan pesan jelas.
- [ ] Dari luar container, `curl` langsung ke api-python/report-api tanpa token → 401 (bila port terekspos).
- [ ] *(wakaf)* Laporan & dashboard wakaf tampil (dulu 404); admin Users/Branches/Roles untuk ADM & SPVADM.

### Tindakan sekali-jalan setelah deploy
- Submission `penghimpunan`/`penyaluran` yang tertahan `PENDING` dengan `dispatch_error` berisi `NameError`
  (bug lama sebelum `14e382e`) **aman di-approve ulang** — dispatcher gagal sebelum menulis apa pun.
- Submission berstatus `PROCESSING` + `dispatch_error` `PERLU_CEK_MANUAL` → ikuti CLAUDE.md "Recovery Manual"
  (per submission, **jangan** reset massal).

---

## Rollback

| Bagian | Cara | Catatan |
|---|---|---|
| Kode | Deploy ulang image/commit sebelumnya | Migrasi Tahap 1 aditif — kode lama tetap jalan di skema baru |
| Backfill izin (#1) | Biarkan | Hanya menambah aksi sesuai `view` yang ada (akses sama dengan sebelum deploy) |
| Seed entity_config (#6–8) | `DELETE FROM otorisasi.entity_config WHERE entity_type IN (...)` **hanya bila** kode lama dipakai lagi dan belum ada submission entity itu | Bila sudah ada submission PENDING, selesaikan/tolak dulu |
| Route path (#10) | Tidak perlu | FE lama dan baru sama-sama menangani path (redirect) |
| Session | Tidak perlu | User cukup login ulang |

---

## Penjelasan: apa gunanya `INTERNAL_API_TOKEN_ZAKAT`?

Shared secret antar-service (temuan **S7**). Browser hanya bicara ke **BFF**; BFF yang memeriksa login, izin menu,
dan cabang, lalu memanggil **api-python** dan **report-api** atas nama user dengan mengirim identitas
(`user_id`, `branch_code`, `is_spv`, `scope_branch`) di query/body.

Masalahnya: api-python & report-api **mempercayai** identitas itu begitu saja. Siapa pun yang bisa menjangkau
port mereka langsung — container lain di jaringan docker/EasyPanel yang sama, port dev yang terbuka, atau
celah SSRF — bisa memanggil `POST .../approve?authorizer_id=SPV...` dan bertindak sebagai user mana pun,
melewati semua pemeriksaan BFF.

Dengan token:
- BFF mengirim header `X-Internal-Token: <token>` di **setiap** panggilan ke api-python/report-api.
- api-python & report-api menolak (401) setiap request tanpa token yang cocok (kecuali `/health`, `/ready`).
- Artinya hanya BFF — yang sudah memverifikasi session — yang bisa memanggil service internal.

Satu nilai dipakai bersama oleh ketiga service per portal (`INTERNAL_API_TOKEN_ZAKAT` → env `INTERNAL_API_TOKEN`
di bff-api, api-python, report-api). Di **dev** sengaja dikosongkan (keputusan 2026-12-04): pemeriksaan
nonaktif, Swagger `/docs` & `curl` langsung ke `:8000/:8010` tetap bisa. Di **prod** wajib; ganti (rotasi)
dengan mengubah nilai lalu me-restart ketiga service bersamaan.
