# Plan: Perbaikan Hasil Security Audit Penuh (`/nuwis-security --full`)
**Dibuat**: 2026-12-04
**Sumber**: audit `nuwis-security-reviewer` × 4 (BFF zakat, api-python zakat, web-vue + report-api + infra, portal wakaf)
**Branch**: `fix/security-audit-full` (dari `dev`)
**Terkait**: [`../2026-12-04-001-security-hardening/plan.md`](../2026-12-04-001-security-hardening/plan.md) (S1–S16; ID di sini H/M/L agar tidak bentrok)
**Status**: DIKERJAKAN

## Cara melanjutkan

1. Kerjakan sesuai urutan prioritas (Tahap 1 → 4). Centang `[x]` hanya bila kriteria selesai terpenuhi dan test lulus.
2. Commit: `[SECURITY] fix(<scope>): ...` + hash di kolom Log progres.
3. Verifikasi: perintah di §Verifikasi plan S1–S16 (pytest api-python, BFF, vue-tsc).

---

## Tahap 1 — Infra: session secret server dev publik

- [ ] **H1** Cookie session bisa dipalsukan di `isf-zakat.ekyqmp.easypanel.host`: `SESSION_SECRET` jatuh ke default
  ter-commit (`infra/docker-compose.zakat.yml:96`), `APP_ENV=development` mematikan guard secret lemah,
  `INTERNAL_API_TOKEN` kosong.
  - Isi `SESSION_SECRET_ZAKAT/WAKAF` + `INTERNAL_API_TOKEN_ZAKAT/WAKAF` acak di `infra/.env` (tidak ditampilkan).
  - Overlay `docker-compose.zakat.easypanel.yml`: `APP_ENV: production` + `${VAR:?}` untuk secret & token di
    api-python, report-api, bff-api.
  - Restart stack dev zakat (bukan `isf-app_zakat-*`).
  - Kriteria: container dev start dengan `APP_ENV=production`; login di URL dev berhasil; api-python/report-api
    menolak request tanpa `X-Internal-Token` (401).

## Tahap 2 — Integritas keuangan & maker-checker (api-python zakat)

- [ ] **H2** Limit otorisasi ZIS Multi Bank: extractor menjumlah `rows[*].amount`, dispatcher memposting Σ field produk.
  - Extractor = Σ field produk per baris; `submit_upload` + awal `create_from_payload` wajib `|amount − Σ produk| < 0.005`,
    produk negatif/non-finite ditolak, `is_valid` dari client diabaikan.
  - File: `finance/monitoring/authorization/service.py:365`, `finance/upload/zis_multi_bank/{service,commit,schema}.py`.
  - Kriteria: test `amount=1, zakat_maal=5e9` → 422 / tidak bypass.
- [ ] **H3** `DELETE /api/fundraising/donation-confirm/{id}` hard-delete transaksi apa pun.
  - Batasi `transactioncode IN ('SD001','SD002')`, tolak `authstatus='A'` / `isposted='T'`, `FOR UPDATE`, `require_actor`.
  - File: `fundraising/donation_confirm_service.py:165-226`.
  - Kriteria: test transaksi AUTHORIZED / transactioncode lain → ditolak.
- [ ] **H4** Batch upload penghimpunan bisa di-approve pembuatnya (self-approve) + `inputer` tertimpa approver.
  - Tolak 403 bila `uploaduser == authorized_user` (normalisasi upper/trim); `inputer` transaksi = `uploaduser`.
  - File: `finance/upload/collection/router.py:102-120`, `.../commit.py approve_batch`.
  - Keputusan: self-approve dilarang (selaras jalur otorisasi).
- [ ] **M7** `dispatch_error` memuat `str(exc)` mentah → `type(exc).__name__` (`authorization/service.py:178`).

## Tahap 3 — Kebocoran data lintas cabang

- [ ] **H5** `/cash-mutation` + `/export.xlsx` tanpa `_resolve_branch` (zakat `bff-api/.../finance/reports.py:208-235`, wakaf `:191-217`).
  - BFF: `_resolve_branch` → teruskan `branch`; report-api: filter `branch_code` di `_cash_where`,
    `_cash_begin_balance`, `cash_mutation_*`, `cash_account_label`.
  - `/dashboard/keuangan/rekening` di-scope ke cabang user single.
  - Kriteria: user single-branch + rekening cabang lain → 403 / kosong. Zakat + wakaf.
- [ ] **M2** 5 laporan penyaluran tanpa scope cabang (PII mustahiq): `proposal-incoming`, `mustahiq-list`,
  `realization-regular`, `realization-receivable`, `realization-return` (+ export) — `bff-api/.../distribution/reports.py`.
  - DWH view + report-api terima `branch`; BFF `_resolve_branch`.
- [ ] **M3** List batch upload penghimpunan tidak ter-scope cabang (BFF `finance/upload.py:76-91`, api-python
  `upload/collection/router.py:81-90` + `repository.list_batches`).

## Tahap 4 — Auth, admin, export, wakaf

- [ ] **M1** Eskalasi hak admin (zakat + wakaf `appadmin/admin.py`): tolak ubah roles/branches/branch_access/status
  untuk diri sendiri; role `ADM` hanya bisa diberikan oleh pemegang `ADM`; reset password user ber-role lebih tinggi
  ditolak; `put_role_menu_permission` tidak boleh untuk role milik sendiri; audit `create_user`,
  `update_user_roles`, `update_user_branches`, `reset_user_password`.
- [ ] **M4** Callback Google membuat session sebelum cek tenant (zakat + wakaf `core/auth_google.py`): tanpa membership →
  jangan `establish_session`, redirect `sso_error=no_tenant`, audit `login_blocked_no_tenant`.
- [ ] **M5** Formula injection export xlsx: helper `safe_cell()` (prefix `'` untuk string berawalan `= + - @ \t \r`)
  di report-api zakat + wakaf dan export api-python zakat.
- [ ] **M6** Budget owner wakaf: pelaku dari session (`require_actor`, bukan `'system'`), tulis multi-statement dalam
  transaksi, audit log. Keputusan maker-checker penuh untuk wakaf → ADR terpisah (belum dikerjakan).

## LOW (backlog, dikerjakan bila sempat)

- [ ] L-a `transaction_history/delete.py`: `FOR UPDATE` + cek ulang status dalam transaksi (double-click → saldo terbalik 2×).
- [ ] L-b Logout naikkan `session_version` (cookie curian tak berlaku setelah logout).
- [ ] L-c Seed `admin123/finance123` hanya bila `SEED_DEV_USERS=1`.
- [ ] L-d Google: wajibkan `email_verified`; allowlist + `quote()` + batas panjang `error` callback.
- [ ] L-e `quote(x, safe="")` untuk path param di URL internal BFF (appadmin, master).
- [ ] L-f Rate limit verifikasi password lama di `/auth/change-password`; bcrypt dummy untuk user tak dikenal.
- [ ] L-g Dashboard tidak di-scope cabang — keputusan bisnis (konsolidasi atau per cabang).
- [ ] L-h FE: validasi `route.query.redirect` (string, awalan `/`, bukan `//`).
- [ ] L-i Transisi submission tidak atomik (`authorization/repo.py update_payload/delete/submit`).

## Log progres

| Tanggal | Item | Commit | Catatan |
|---|---|---|---|
