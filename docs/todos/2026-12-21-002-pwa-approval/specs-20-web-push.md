# Specs — PWA Gelombang 4: Web Push ke approver (#20)

**Portal:** Zakat dulu, mirror Wakaf bersama gelombang lain
**Layer:** auth DB (migrasi) + bff-api + web-vue (+ env compose dev). **api-python tidak diubah.**
**Analisis:** [README.md](README.md) · **Issue:** #20 (induk #17) · Bergantung: #18 (SW), #19 (deep link `?id=`)

## Keputusan (user, 2026-12-22)

1. Kanal: **Web Push** (VAPID), bukan WhatsApp/Telegram/email.
2. Trigger: **poller di BFF** (bukan hook di api-python). Semua jalur ke `PENDING` (save-and-submit di atas limit,
   dispatcher gagal → PENDING, sweeper, level berikutnya) tertangkap tanpa menyentuh jalur submit/approve;
   kegagalan push tidak pernah mengganggu transaksi. Latensi ≤ interval poll (default 60 detik).
3. Kunci VAPID di `infra/.env` (di-generate orkestrator), diteruskan ke container lewat compose. Prod: set manual di EasyPanel.
4. Migrasi auth DB diterapkan ke `isf_auth_zakat_dev` saja oleh orkestrator.

## Invariant keamanan (wajib)

- P1 **Tanpa PII/nominal** di payload push: hanya "Ada N submission menunggu otorisasi" + URL path internal.
- P2 Private key VAPID **hanya** dari env; tidak pernah di-log, di-commit, atau dikirim ke browser (yang dikirim hanya public key).
- P3 Subscribe/unsubscribe hanya untuk user login (session + CSRF `X-Requested-With` sesuai middleware yang ada);
  subscription terikat `user_id` session, tidak bisa mendaftarkan untuk user lain; endpoint harus `https://`.
- P4 Fan-out memakai **logika visibilitas yang sama** dengan `GET /api/finance/monitoring/authorization/pending/`
  (menu `finance.monitoring.authorization` aksi `edit` + `_hidden_entity_types` / `_ENTITY_APPROVER_MENU` + cabang
  `branch_access`/`primary_branch`). Refactor ke fungsi murni bersama — **bukan** salinan logika.
- P5 Submission milik sendiri (`submitted_by == user_id`) tidak dihitung.
- P6 Endpoint push 404/410 → subscription dihapus. **Logout per perangkat** (keputusan user 2026-12-22): logout menghapus
  subscription **perangkat itu saja** (FE mengirim `push_endpoint` di body logout); perangkat lain user tetap menerima.
  User tidak ditemukan / nonaktif di identity atau hak approve dicabut → subscription dihapus / tidak dikirimi.
- P7 Log tanpa endpoint lengkap (cukup host + id subscription) dan tanpa keys.

## J. Auth DB — `infra/db/migrations/isf_auth/add-push-subscription.sql`

```sql
CREATE TABLE IF NOT EXISTS isf_auth.push_subscription (
  id               BIGSERIAL PRIMARY KEY,
  user_id          TEXT NOT NULL REFERENCES isf_auth.users(id) ON DELETE CASCADE,
  endpoint         TEXT NOT NULL UNIQUE,
  p256dh           TEXT NOT NULL,
  auth             TEXT NOT NULL,
  user_agent       VARCHAR(300),
  last_seen_max_id BIGINT,          -- id submission PENDING terbesar yang sudah dinotifikasi ke subscription ini
  created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  last_used_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_push_subscription_user ON isf_auth.push_subscription(user_id);
```
Idempoten; berlaku untuk `isf_auth_zakat[_dev]` dan `isf_auth_wakaf`. Cek tipe `isf_auth.users.id` di schema nyata
(`recovered-schema-zakat.sql`) dan sesuaikan FK.

## K. BFF (`apps_zakat/bff-api`)

### K1. Config (`app/shared/config.py`)
`vapid_public_key: str = ""`, `vapid_private_key: str = ""`, `vapid_subject: str = ""` (mis. `mailto:...`),
`push_poll_seconds: int = 60`. Push **aktif** hanya bila ketiga VAPID terisi; bila tidak, endpoint config melaporkan
`enabled: false` dan poller tidak berjalan. Dependency baru `pywebpush` di `pyproject.toml`.

### K2. Endpoint (`app/modules/core/push.py`, prefix `/api/push`, semua butuh login)
| Method | Path | Body | Respon `data` |
|---|---|---|---|
| GET | `/config` | – | `{ enabled: bool, public_key: str \| null, eligible: bool }` |
| POST | `/subscription` | `{ endpoint, keys: { p256dh, auth } }` | `{ subscribed: true }` (upsert by endpoint; pindah pemilik → ganti `user_id`, reset `last_seen_max_id`) |
| DELETE | `/subscription` | `{ endpoint }` | `{ subscribed: false }` (hanya milik user session) |
| POST | `/test` | – | `{ sent: n }` kirim "Notifikasi aktif" ke subscription milik user; rate limit 1×/30 detik/user (429) |

`eligible` = user punya hak melihat antrean otorisasi (P4: `monitoring:edit` atau minimal satu entity bergate yang terlihat).
POST `/subscription` saat `!enabled` → 503 `PUSH_DISABLED`; saat `!eligible` → 403 `MENU_DENIED`. Validasi pydantic:
endpoint `https://`, panjang ≤ 1000; keys base64url ≤ 200. Error envelope standar BFF.

### K3. Logout (per perangkat)
`POST /api/auth/logout` menerima body opsional `{ push_endpoint }` dan menghapus `push_subscription` dengan endpoint itu
milik user session (best effort, tidak menggagalkan logout). Tanpa body → subscription tidak disentuh.

### K4. Poller (`app/services/push_notifier.py`, dijalankan dari `lifespan` sebagai `asyncio.create_task`, dibatalkan saat shutdown)
Tiap `push_poll_seconds`:
1. `pg_try_advisory_lock(<konstanta>)` pada satu koneksi pool auth; gagal → lewati tick (aman bila BFF multi-instance).
2. Ambil `DISTINCT user_id` yang punya subscription.
3. Per user: profil via `IdentityClient.fetch_profile(user_id)` (roles, primary_branch, branch_access; tangani
   `IdentityUserNotFound` → hapus subscription user), menu via `get_menus_for_roles(roles, db)`, visibilitas via fungsi murni P4.
4. Panggil api-python `/api/finance/monitoring/authorization/submissions/` dengan `status=PENDING` + parameter cabang/visibilitas
   yang sama dengan `list_pending`, `page_size=200`; buang baris `submitted_by == user_id`. Hasil: `count`, `max_id`, `ids`.
5. Per subscription user: bila `max_id` ada dan `> (last_seen_max_id or 0)` → kirim push; set `last_seen_max_id = max_id`,
   `last_used_at = NOW()`. Bila `count == 0` jangan kirim (tetap perbarui `last_seen_max_id` bila perlu).
6. Payload JSON: `{ "title": "Otorisasi", "body": "Ada {count} submission menunggu otorisasi", "url": <url>, "tag": "authz-pending" }`
   dengan `url` = `/finance/monitoring/authorization?id={id}` bila hanya **satu** submission baru, selain itu
   `/finance/monitoring/authorization`. TTL 3600 detik, `urgency: normal`.
7. `pywebpush.webpush` dijalankan via `asyncio.to_thread`; `WebPushException` 404/410 → hapus subscription; error lain → log
   (P7) dan lanjut. Exception apa pun di tick tidak boleh mematikan loop.

### K5. Test
- pytest `tests/test_push.py`: config enabled/disabled, subscribe/unsubscribe (owner only, https only), CSRF wajib,
  rate limit `/test`, logout menghapus subscription, fungsi visibilitas murni = hasil `_visibility` lama untuk beberapa kombinasi menu,
  perhitungan push baru (`last_seen_max_id`, submission sendiri dibuang, single-id URL), payload tanpa PII, 410 → hapus.
  Mock pywebpush & api-python; ikuti pola `tests/conftest.py`.
- `testing/api-e2e/e2e-push-approval.sh`: login dev user → GET config → POST subscription (endpoint palsu https) → DELETE;
  tanpa CSRF → 403; tanpa login → 401. Kredensial dari env, bukan hardcode.

## L. web-vue (`apps_zakat/web-vue`)

- L1 `public/push-sw.js` (diimpor Workbox: `workbox.importScripts: ['push-sw.js']` di `vite.config.ts`):
  `push` → `showNotification(title, { body, tag, renotify: true, icon: '/pwa-192x192.png', badge: '/pwa-64x64.png', data: { url } })`;
  `notificationclick` → tutup, fokus tab app yang ada lalu `navigate(url)` atau `clients.openWindow(url)`. `url` hanya diterima
  bila path internal (berawalan `/`, bukan `//`) — selain itu pakai `/finance/monitoring/authorization`.
  Tambahkan `push-sw.js` ke nginx `no-cache` (sama seperti `sw.js`).
- L2 `shared/composables/usePushNotifications.ts`: `supported` (SW + PushManager + Notification), `permission`, `subscribed`,
  `enabled`/`eligible` dari `GET /api/push/config`, `subscribe()` (minta izin hanya dari klik user → `pushManager.subscribe({ userVisibleOnly: true, applicationServerKey })` → POST),
  `unsubscribe()` (DELETE lalu `subscription.unsubscribe()`), `sendTest()`. Semua via `shared/api/client.ts`.
  Async feedback (loading + toast sukses/gagal) di UI.
- L3 UI opt-in (revisi 2026-12-22, permintaan user): **dialog setelah login** "Aktifkan notifikasi otorisasi?" (Aktifkan / Nanti;
  Nanti/tutup = tidak ditawarkan lagi 7 hari per user per perangkat) + item **"Notifikasi Otorisasi"** di dropdown avatar header
  (pengaturan: status, Aktifkan/Nonaktifkan, Kirim tes). Komponen `PushNotificationsDialog` + `PushNotificationsPanel`, state
  `push-prompt.store.ts`. Bila perangkat pernah opt-in (penanda `localStorage` per username, tanpa data lain) dan izin `granted`
  → aktif ulang otomatis setelah login tanpa dialog. Tampil hanya bila `eligible`. Status: tidak didukung / iOS belum di-install ("Pasang aplikasi ke
  Layar Utama dulu" bila iOS dan bukan `display-mode: standalone`) / izin diblokir (petunjuk buka pengaturan browser) /
  aktif (tombol Nonaktifkan + Kirim tes) / nonaktif (tombol Aktifkan).
- L4 Logout (auth store): kirim `push_endpoint` perangkat ini di body logout, lalu `subscription.unsubscribe()` lokal (best effort).
- L5 UI E2E `testing/ui-e2e/scenarios/push-optin.mjs` (read-only, mock `/api/push/**` dengan `page.route`, user `hadi` atau `adm`):
  kartu tampil untuk eligible, tersembunyi untuk `eligible:false`; `enabled:false` → pesan nonaktif. (Pengiriman push nyata diuji manual.)

## Non-goal

Notifikasi ke inputer (status disetujui/ditolak), ringkasan dashboard, WhatsApp/email, mengganti DUMMY `notification.store.ts`.

## Kriteria Selesai

- Approver yang opt-in menerima push ≤ ~1 menit setelah submission baru PENDING yang boleh ia approve; klik membuka Otorisasi
  (detail bila satu submission)
- Inputer tidak menerima push untuk submission sendiri; user di luar cabang/menu tidak menerima
- pytest BFF lulus, `e2e-push-approval.sh` lulus, UI E2E `push-optin` lulus, `vue-tsc` + `vite build` lulus
- `/nuwis-security` lulus (P1–P7)


## M. Pengerasan setelah security review (2026-12-22)
- Endpoint subscription hanya diterima bila `https://` ke host di allowlist `PUSH_ALLOWED_HOSTS` (default FCM, Apple,
  Mozilla, Windows; `*.` = subdomain), port 443, bukan IP literal; dicek saat subscribe (422) **dan** saat kirim (`PushSession`).
- Maksimal `PUSH_MAX_DEVICES_PER_USER` (default 10) subscription per user; endpoint baru di atas batas → 422 `PUSH_DEVICE_LIMIT`.
- Poller mengunci semua subscription user (FOR UPDATE) lalu mengirim paralel maksimal 5, hasil (watermark / hapus 404-410)
  dicatat berurutan.
