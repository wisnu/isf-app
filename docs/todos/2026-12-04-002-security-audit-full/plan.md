# Plan: Perbaikan Hasil Security Audit Penuh (`/nuwis-security --full`)
**Dibuat**: 2026-12-04
**Sumber**: audit `nuwis-security-reviewer` × 4 (BFF zakat, api-python zakat, web-vue + report-api + infra, portal wakaf)
**Branch**: `fix/security-audit-full` (dari `dev`)
**Terkait**: [`../2026-12-04-001-security-hardening/plan.md`](../2026-12-04-001-security-hardening/plan.md) (S1–S16; ID di sini H/M/L agar tidak bentrok)
**Status**: H1–H5, M1–M7, seluruh LOW (termasuk L-g/L-k/L-m sebagai fitur baru, L-o) SELESAI di `dev`; migrasi M2 + L-n di `mziss_laz_dev`; dashboard + otorisasi wakaf aktif di dev; prod belum

## Cara melanjutkan

1. Kerjakan sesuai urutan prioritas (Tahap 1 → 4). Centang `[x]` hanya bila kriteria selesai terpenuhi dan test lulus.
2. Commit: `[SECURITY] fix(<scope>): ...` + hash di kolom Log progres.
3. Verifikasi: perintah di §Verifikasi plan S1–S16 (pytest api-python, BFF, vue-tsc).

---

## Tahap 1 — Infra: session secret server dev publik

- [x] **H1** Cookie session bisa dipalsukan di `isf-zakat.ekyqmp.easypanel.host`: `SESSION_SECRET` jatuh ke default
  ter-commit (`infra/docker-compose.zakat.yml:96`), `APP_ENV=development` mematikan guard secret lemah,
  `INTERNAL_API_TOKEN` kosong.
  - Isi `SESSION_SECRET_ZAKAT/WAKAF` + `INTERNAL_API_TOKEN_ZAKAT/WAKAF` acak di `infra/.env` (tidak ditampilkan).
  - Overlay `docker-compose.zakat.easypanel.yml`: `APP_ENV: production` + `${VAR:?}` untuk secret & token di
    api-python, report-api, bff-api.
  - Restart stack dev zakat (bukan `isf-app_zakat-*`).
  - Kriteria: container dev start dengan `APP_ENV=production`; login di URL dev berhasil; api-python/report-api
    menolak request tanpa `X-Internal-Token` (401).

## Tahap 2 — Integritas keuangan & maker-checker (api-python zakat)

- [x] **H2** Limit otorisasi ZIS Multi Bank: extractor menjumlah `rows[*].amount`, dispatcher memposting Σ field produk.
  - Extractor = Σ field produk per baris; `submit_upload` + awal `create_from_payload` wajib `|amount − Σ produk| < 0.005`,
    produk negatif/non-finite ditolak, `is_valid` dari client diabaikan.
  - File: `finance/monitoring/authorization/service.py:365`, `finance/upload/zis_multi_bank/{service,commit,schema}.py`.
  - Kriteria: test `amount=1, zakat_maal=5e9` → 422 / tidak bypass.
- [x] **H3** `DELETE /api/fundraising/donation-confirm/{id}` hard-delete transaksi apa pun.
  - Batasi `transactioncode IN ('SD001','SD002')`, tolak `authstatus='A'` / `isposted='T'`, `FOR UPDATE`, `require_actor`.
  - File: `fundraising/donation_confirm_service.py:165-226`.
  - Kriteria: test transaksi AUTHORIZED / transactioncode lain → ditolak.
- [x] **H4** Batch upload penghimpunan bisa di-approve pembuatnya (self-approve) + `inputer` tertimpa approver.
  - Tolak 403 bila `uploaduser == authorized_user` (normalisasi upper/trim); `inputer` transaksi = `uploaduser`.
  - File: `finance/upload/collection/router.py:102-120`, `.../commit.py approve_batch`.
  - Keputusan: self-approve dilarang (selaras jalur otorisasi).
- [x] **M7** `dispatch_error` memuat `str(exc)` mentah → `type(exc).__name__` (`authorization/service.py:178`).

## Tahap 3 — Kebocoran data lintas cabang

- [x] **H5** `/cash-mutation` + `/export.xlsx` tanpa `_resolve_branch` (zakat `bff-api/.../finance/reports.py:208-235`, wakaf `:191-217`).
  - BFF: `_resolve_branch` → teruskan `branch`; report-api: filter `branch_code` di `_cash_where`,
    `_cash_begin_balance`, `cash_mutation_*`, `cash_account_label`.
  - `/dashboard/keuangan/rekening` di-scope ke cabang user single.
  - Kriteria: user single-branch + rekening cabang lain → 403 / kosong. Zakat + wakaf.
- [x] **M2** 5 laporan penyaluran tanpa scope cabang (PII mustahiq): `proposal-incoming`, `mustahiq-list`,
  `realization-regular`, `realization-receivable`, `realization-return` (+ export) — `bff-api/.../distribution/reports.py`.
  - DWH view + report-api terima `branch`; BFF `_resolve_branch`.
  - [x] **Terapkan** `infra/db/migrations/dwh/v_distribution_reports_branch.sql` ke `mziss_laz_dev` (2026-12-04, diterapkan) (sudah diuji dalam
    transaksi + ROLLBACK: lolos), lalu prod saat deploy (sebelum/bersamaan report-api baru). Tanpa migrasi user
    single-branch error di mustahiq-list / realization-regular / realization-return.
  - [ ] Tindak lanjut UX: filter cabang di halaman Vue laporan penyaluran (saat ini BFF mengunci single ke primary_branch).
- [x] **M3** List batch upload penghimpunan tidak ter-scope cabang (BFF `finance/upload.py:76-91`, api-python
  `upload/collection/router.py:81-90` + `repository.list_batches`).

## Tahap 4 — Auth, admin, export, wakaf

- [x] **M1** Eskalasi hak admin (zakat + wakaf `appadmin/admin.py`): tolak ubah roles/branches/branch_access/status
  untuk diri sendiri; role `ADM` hanya bisa diberikan oleh pemegang `ADM`; reset password user ber-role lebih tinggi
  ditolak; `put_role_menu_permission` tidak boleh untuk role milik sendiri; audit `create_user`,
  `update_user_roles`, `update_user_branches`, `reset_user_password`.
- [x] **M4** Callback Google membuat session sebelum cek tenant (zakat + wakaf `core/auth_google.py`): tanpa membership →
  jangan `establish_session`, redirect `sso_error=no_tenant`, audit `login_blocked_no_tenant`.
- [x] **M5** Formula injection export xlsx: helper `safe_cell()` (prefix `'` untuk string berawalan `= + - @ \t \r`)
  di report-api zakat + wakaf dan export api-python zakat.
- [x] **M6** Budget owner wakaf: pelaku dari session (`require_actor`, bukan `'system'`), tulis multi-statement dalam
  transaksi, audit log. Keputusan maker-checker penuh untuk wakaf → ADR terpisah (belum dikerjakan).

## LOW (backlog, dikerjakan bila sempat)

- [x] L-a `transaction_history/delete.py`: `FOR UPDATE` + cek ulang status dalam transaksi (double-click → saldo terbalik 2×).
- [x] L-b Logout naikkan `session_version` (cookie curian tak berlaku setelah logout).
- [x] L-c Seed `admin123/finance123` hanya bila `SEED_DEV_USERS=1`.
- [x] L-d Google: wajibkan `email_verified`; allowlist + `quote()` + batas panjang `error` callback.
- [x] L-e `quote(x, safe="")` untuk path param di URL internal BFF (appadmin, master).
- [x] L-f Rate limit verifikasi password lama di `/auth/change-password`; bcrypt dummy untuk user tak dikenal.
- [x] L-g / L-k **Keputusan user 2026-12-04**: buat menu baru **Dashboard Konsolidasi** (hanya user pusat / all-access);
  dashboard biasa difilter per cabang sesuai user (KPI, total, tren). Selesai zakat + wakaf (todo `2026-12-04-005-dashboard-consolidation`); aktif di dev, E2E wakaf 46/0.
- [x] L-h FE: validasi `route.query.redirect` (string, awalan `/`, bukan `//`).
- [x] L-j Wakaf FE `ReportCashDailyView.vue` memanggil `/api/report/*` sedangkan BFF `/api/finance/report/*` (path mismatch lama).
- [x] L-l Wakaf api-python `JSONResponse(503, content=...)` argumen posisional terbalik (bug lama).
- [x] L-m **Keputusan user 2026-12-04**: maker-checker penuh budget owner wakaf — selesai di branch `feat/wakaf-maker-checker` (todo `2026-12-04-006-wakaf-budget-owner-maker-checker`, ADR-0001). Migrasi/seed wakaf aktif di dev (E2E 50/0); deploy prod belum.
- [x] L-n Performa: `dwh.v_report_realization_regular` ~30–38 dtk (dengan/tanpa filter cabang) → BFF `ReadTimeout`. Masalah lama, bukan akibat M2; perlu index/materialized view.
- [x] L-i Transisi submission tidak atomik (`authorization/repo.py update_payload/delete/submit`).
- [x] L-o Flaky report-api: `tests/test_export_offload.py::test_concurrent_exports_do_not_block_health` (rasio waktu, gagal di host sibuk). Assertion kebenaran tetap wajib tiap percobaan; hanya pengukuran waktu diulang ≤3× dengan baseline baru (zakat + wakaf). 25 run berurutan + 4 run paralel lulus.

## Deploy prod (urutan)

1. `infra/db/migrations/dwh/v_distribution_reports_branch.sql` → `mziss_laz`
2. `infra/db/migrations/dwh/v_report_realization_regular_perf.sql` → `mziss_laz` (setelah no. 1)
3. `infra/db/migrations/program/001_realization_report_indexes.sql` → `mziss_laz` (tanpa single-transaction)
4. EasyPanel env: `SESSION_SECRET_ZAKAT`, `INTERNAL_API_TOKEN_ZAKAT` terisi (compose prod mewajibkan); `SEED_DEV_USERS` tidak di-set
5. Deploy kode; semua user login ulang (secret baru) — logout kini mengakhiri session di semua perangkat

## Log progres

| Tanggal | Item | Commit | Catatan |
|---|---|---|---|
| 2026-12-04 | H1 | `7feefe6` | Overlay easypanel `APP_ENV=production` + secret/token wajib; `infra/.env` diisi; stack dev zakat di-restart; uji 401 tanpa token, login publik OK |
| 2026-12-04 | Agents/skill | `df44b93` | Ketentuan keamanan di 13 agent nuwis + checklist A11–A12, B12–B16, C6–C9, E5–E6; rule herdr |
| 2026-12-04 | H2, H4, M7, M3 | merge `fix/sec-h2-h4-upload` | Extractor Σ produk + validasi server; self-approve batch 403; dispatch_error nama kelas; list batch di-scope |
| 2026-12-04 | H3, M5 | merge `fix/sec-h3-m5-delete-xlsx` | Delete donasi: diskriminator + 409 terotorisasi + FOR UPDATE + history; `safe_cell` di semua export (zakat+wakaf) |
| 2026-12-04 | H5 | merge `fix/sec-h5-cash-mutation` | cash-mutation + dashboard rekening di-scope cabang (zakat+wakaf), FE kirim `branch` |
| 2026-12-04 | M2 | merge `fix/sec-m2-dist-reports` | 5 laporan penyaluran di-scope; migrasi DWH baru (belum diterapkan) |
| 2026-12-04 | M1, M4 | merge `fix/sec-m1-m4-auth-admin` + `53169c5` | Guard self-change/ADM + audit admin; Google tanpa tenant tidak dapat session (zakat+wakaf) |
| 2026-12-04 | M6 | merge `fix/sec-m6-wakaf-budget-owner` | Actor dari session, transaksi, audit (tanpa maker-checker) |
| 2026-12-04 | Test gabungan | — | api-python zakat 640/16 skip, report-api zakat 98, BFF zakat (DB) 561 lulus, api-python wakaf 102, report-api wakaf 60, BFF wakaf (DB) 168, vue-tsc zakat 0 error |
| 2026-12-04 | Migrasi M2 dev + uji publik | — | View diterapkan ke `mziss_laz_dev`; RAIS: cash-mutation cabang 002 → 403, 001 → 200; HADI: mustahiq-list/realization-return OK; realization-regular timeout (masalah performa lama, L-n) |
| 2026-12-04 | LOW L-a, L-i, L-l | merge `fix/sec-l1-api-atomic` | Hapus histori di bawah FOR UPDATE + non-SPV hanya miliknya; transisi submission atomik; JSONResponse 503 |
| 2026-12-04 | LOW L-b, L-c, L-d, L-f | merge `fix/sec-l2-bff-auth` | Logout bump session_version (semua perangkat); seed butuh `SEED_DEV_USERS`; Google `email_verified` + allowlist error; rate limit ganti password + bcrypt dummy |
| 2026-12-04 | LOW L-e | merge `fix/sec-l3-bff-quote` | `seg()` untuk path param str + validasi `branch_code` |
| 2026-12-04 | LOW L-h, L-j | merge `fix/sec-l4-fe-redirect` | `safeRedirect`; 5 laporan wakaf ke `/api/finance/report/*` |
| 2026-12-04 | L-n perf | merge `fix/sec-l5-perf-view` | View tanpa subquery berkorelasi (identik: 4695 baris, EXCEPT ALL 0) + 4 index; diterapkan ke `mziss_laz_dev`: 30–38 dtk → 63 ms |
| 2026-12-04 | Test gabungan LOW | — | api-python zakat 650, report-api zakat 98, api-python wakaf 103, report-api wakaf 60 (flaky 1/12, L-o), BFF zakat (DB) 594, BFF wakaf (DB) 201, vue-tsc zakat+wakaf 0 |
