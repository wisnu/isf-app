# Plan #21 — Sesi per perangkat + passkey (Zakat)

Specs: `specs-21-passkey-sesi-perangkat.md`. Worker Codex via `hc` (2 worktree paralel) + integrasi oleh orkestrator.

## A. BFF (worker `pwa-pk-bff`, branch `feat/pwa-pk-bff`)
- [ ] Migrasi `add-user-session-and-passkey.sql` (+ skema test di `tests/conftest.py`)
- [ ] `ServerSessionMiddleware` + store Postgres/Memory, rotasi di `establish_session`, cookie `isf_sid`, cleanup task
- [ ] `/api/auth/sessions` (list, revoke satu, revoke-others) + push `session_id`
- [ ] Passkey: config, login options/verify (admission bersama), register options/verify (sesi segar/password), list/delete
- [ ] pytest baru + suite penuh tidak turun; `testing/api-e2e/e2e-sessions-passkey.sh`

## B. Web (worker `pwa-pk-web`, branch `feat/pwa-pk-web`)
- [ ] `webauthn.ts`, `usePasskey.ts`, tombol login passkey, tawaran pasca-login (antrean sebelum push)
- [ ] Halaman `/profile/security` (passkey + perangkat) + item avatar menu
- [ ] UI E2E `security-devices.mjs`, `passkey-login.mjs` (virtual authenticator)

## C. Integrasi (orkestrator)
- [ ] Merge ke `feat/pwa-pk-int`, terapkan migrasi ke `isf_auth_zakat_dev`, `WEBAUTHN_ORIGINS` dev di `infra/.env`,
      rebuild image bff-api (dependensi `webauthn`), restart dev bff-api
- [ ] pytest penuh vs baseline, vue-tsc, build, E2E API + UI (preview build)
- [ ] `/nuwis-security` (S1–S10), addendum ADR-0006, merge ke dev, uji manual user (HP), tutup #21

## Checklist deploy prod (butuh persetujuan user)
- [ ] Migrasi auth DB prod; env `WEBAUTHN_ORIGINS=https://<domain prod>`; rebuild bff-api; umumkan login ulang sekali
