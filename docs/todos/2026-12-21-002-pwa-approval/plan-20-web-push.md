# Plan — PWA Gelombang 4: Web Push (#20), Portal Zakat

Specs: [specs-20-web-push.md](specs-20-web-push.md). Tag commit: `[PWA]`.

## Eksekusi

Dua worker **Codex** paralel via herdr (`hc`), worktree sendiri dari `dev`:

| Worker | Branch | Bagian | File utama |
|---|---|---|---|
| `pwa-push-bff` | `feat/pwa-push-bff` | J + K | migrasi `isf_auth/add-push-subscription.sql`, `bff-api` (config, `modules/core/push.py`, `services/push_notifier.py`, refactor visibilitas `modules/finance/monitoring.py`, logout, `main.py`, `pyproject.toml`), `tests/test_push.py`, `testing/api-e2e/e2e-push-approval.sh` |
| `pwa-push-web` | `feat/pwa-push-web` | L | `public/push-sw.js`, `vite.config.ts`, `nginx.conf`, `usePushNotifications.ts`, kartu opt-in di profil, logout, `scenarios/push-optin.mjs` |

Kontrak antar-worker: endpoint `/api/push/*` + payload push di specs K2/K4.

## Orkestrator (tidak didelegasikan)

- [ ] Generate kunci VAPID → `infra/.env` (tanpa menampilkan private key); teruskan `VAPID_*` + `PUSH_POLL_SECONDS` di `infra/docker-compose.zakat.yml` (bff-api)
- [ ] Terapkan migrasi ke `isf_auth_zakat_dev`
- [ ] Rebuild image dev bff-api (dependency `pywebpush`) + restart `isf-zakat-bff-api`, `npm`-tidak berubah
- [ ] pytest BFF (docker run worktree), `vue-tsc` + `vite build`, UI E2E `push-optin` + regresi
- [ ] Uji manual end-to-end di dev: aktifkan notifikasi di Chrome, buat submission PENDING (user inputer), terima push, klik → Otorisasi
- [ ] `/nuwis-security` (P1–P7)
- [ ] Merge ke `dev`, tutup #20

## Checklist worker

- [ ] J migrasi idempoten
- [ ] K1 config + dependency
- [ ] K2 endpoint `/api/push/*`
- [ ] K3 logout menghapus subscription
- [ ] K4 poller (advisory lock, fungsi visibilitas bersama, 404/410)
- [ ] K5 pytest + api-e2e
- [ ] L1 handler SW + nginx no-cache
- [ ] L2 composable
- [ ] L3 kartu opt-in profil
- [ ] L4 unsubscribe lokal saat logout
- [ ] L5 UI E2E opt-in
