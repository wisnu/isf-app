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
- [x] `/nuwis-security` (P1–P7) — 2026-12-22: PASS P1–P7, 0 HIGH. M1 (DoS poller: subscription tak terbatas +
  kirim serial) **diperbaiki**: allowlist host push resmi + port 443 + tolak IP literal (`PUSH_ALLOWED_HOSTS`, juga di
  `PushSession`), maks 10 perangkat/user (`PUSH_MAX_DEVICES_PER_USER`, 422 `PUSH_DEVICE_LIMIT`), kirim paralel terbatas (5)
  per user. L1 (SSRF blind) tertutup allowlist. L2 (upsert pindah pemilik endpoint) diterima — endpoint = capability rahasia.

## Checklist deploy prod (butuh persetujuan user)
- [x] Generate pasangan VAPID **baru** untuk prod (jangan pakai kunci dev); set `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`,
      `VAPID_SUBJECT=mailto:<email operasional nyata>` di env service bff-api EasyPanel
- [x] Terapkan `infra/db/migrations/isf_auth/add-push-subscription.sql` ke auth DB prod
- [x] Rebuild bff-api (dependensi baru `pywebpush`) + build web-vue
- [x] Pastikan egress HTTPS ke layanan push (fcm.googleapis.com, *.push.apple.com, *.push.services.mozilla.com,
      *.notify.windows.com)
- [x] Setelah deploy: user perlu klik "Muat ulang" pada kartu "Versi baru tersedia" agar service worker baru aktif
- [x] Merge ke `dev`, tutup #20

## Checklist worker

- [x] J migrasi idempoten
- [x] K1 config + dependency
- [x] K2 endpoint `/api/push/*`
- [x] K3 logout menghapus subscription
- [x] K4 poller (advisory lock, fungsi visibilitas bersama, 404/410)
- [x] K5 pytest + api-e2e
- [x] L1 handler SW + nginx no-cache
- [x] L2 composable
- [x] L3 kartu opt-in profil
- [x] L4 unsubscribe lokal saat logout
- [x] L5 UI E2E opt-in
- Deploy prod Zakat 2026-12-22 (main `3777560e`, #39): smoke test PASS, uji user di prod berhasil.
