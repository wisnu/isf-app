# Plan #21 — Sesi per perangkat + passkey (Zakat)

Specs: `specs-21-passkey-sesi-perangkat.md`. Worker Codex via `hc` (2 worktree paralel) + integrasi oleh orkestrator.

## A. BFF (worker `pwa-pk-bff`, branch `feat/pwa-pk-bff`)
- [x] Migrasi `add-user-session-and-passkey.sql` (+ skema test di `tests/conftest.py`)
- [x] `ServerSessionMiddleware` + store Postgres/Memory, rotasi di `establish_session`, cookie `isf_sid`, cleanup task
- [x] `/api/auth/sessions` (list, revoke satu, revoke-others) + push `session_id`
- [x] Passkey: config, login options/verify (admission bersama), register options/verify (sesi segar/password), list/delete
- [x] pytest baru + suite penuh tidak turun; `testing/api-e2e/e2e-sessions-passkey.sh`

## B. Web (worker `pwa-pk-web`, branch `feat/pwa-pk-web`)
- [x] `webauthn.ts`, `usePasskey.ts`, tombol login passkey, tawaran pasca-login (antrean sebelum push)
- [x] Halaman `/profile/security` (passkey + perangkat) + item avatar menu
- [x] UI E2E `security-devices.mjs`, `passkey-login.mjs` (virtual authenticator)

## C. Integrasi (orkestrator)
- [x] Merge ke `feat/pwa-pk-int`, terapkan migrasi ke `isf_auth_zakat_dev`, `WEBAUTHN_ORIGINS` dev di `infra/.env`,
      rebuild image bff-api (dependensi `webauthn`), restart dev bff-api
- [x] pytest penuh vs baseline, vue-tsc, build, E2E API + UI (preview build)
- [x] `/nuwis-security` (S1–S10), addendum ADR-0006, merge ke dev, uji manual user (HP), tutup #21

## Hasil (2026-12-22)
- Integrasi: logout kini hanya mencabut sesi perangkat ini (selaras keputusan push per perangkat); opsi login passkey
  tidak dihitung gagal (IP kantor bersama); cast parameter upsert push; ekspektasi Max-Age test.
- Test: BFF suite penuh dengan DB test (lihat commit); auth/passkey/sesi 139+ lulus; E2E API `e2e-sessions-passkey`,
  `e2e-push-approval` PASS; UI E2E `security-devices`, `passkey-login` (virtual authenticator, backend nyata),
  `login-logout`, `push-optin`, `mobile-shell`, `pwa-installable`, `dashboard-freshness`, `authorization-mobile-*` PASS.
- `/nuwis-security`: 0 HIGH; M1 (DoS sesi anonim) & M2 (passkey bertahan setelah pemulihan akun) **diperbaiki**
  (batas 30 sesi anonim/IP/menit + cleanup 5 menit; force-logout/ubah status/reset password admin mencabut passkey);
  L1 fail-closed tanpa store di prod, L2 hapus baris sesi+push setelah bump sv, L4 REAUTH_REQUIRED di UI — diperbaiki.
  Diterima: L3 hapus passkey tanpa step-up, L5 identity down dihitung gagal, L6 prefix `__Host-`.
- [x] Uji manual user di HP (dev URL) — berhasil 2026-12-22 → #21 ditutup

## Checklist deploy prod (butuh persetujuan user)
- [x] Migrasi auth DB prod; env `WEBAUTHN_ORIGINS=https://<domain prod>`; rebuild bff-api; umumkan login ulang sekali
- Deploy prod Zakat 2026-12-22 (main `3777560e`, #39): smoke test PASS, uji user di prod berhasil.
