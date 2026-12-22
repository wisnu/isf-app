# Specs #21 — Sesi server-side per perangkat + login passkey (Portal Zakat)

Issue: #21 (parent #17). Terkait ADR-0006 (`docs/adr/0006-auth-hardening-fastapi.md`) dan
`docs/todos/2026-12-20-001-auth-hardening/` (P1 "server-side session", P2 "passkey").

**Keputusan user (2026-12-22):** cakupan = sesi server-side per perangkat **+** passkey sekaligus; MFA TOTP dan
remediasi P0 audit lainnya tetap di roadmap auth-hardening (issue terpisah). Passkey **opsional untuk semua user**,
ditawarkan setelah login. Password dan Google SSO tetap berlaku. Urutan ini menyimpang dari ADR-0006 (passkey semula P2
setelah MFA): dicatat sebagai addendum ADR-0006.

## A. Invarian keamanan (wajib, diuji)

- **S1 Token opaque.** Cookie hanya berisi token acak ≥ 256 bit (`secrets.token_urlsafe(32)`); DB hanya menyimpan
  `sha256(token)`. Isi sesi (user_id, roles, branch, dst.) **tidak** pernah ada di cookie.
- **S2 Timeout tetap.** Absolut 8 jam, idle 30 menit (setting existing `session_max_age_seconds`,
  `session_idle_timeout_seconds`) — **tidak dilonggarkan**. `session_version` (sv) tetap dicek.
- **S3 Rotasi.** Setiap login sukses (password, Google, passkey) menerbitkan token **baru** dan menghapus baris sesi
  lama browser itu (anti session-fixation). Logout menghapus baris + cookie.
- **S4 Revoke efektif segera.** Baris yang dihapus/dicabut → request berikutnya dengan token itu = 401, di semua worker.
- **S5 Revoke perangkat** (kriteria selesai #21) menghapus sesi perangkat itu **dan** `push_subscription` yang terikat
  ke sesi itu. User hanya bisa melihat & mencabut sesi miliknya sendiri.
- **S6 Passkey = faktor login penuh, admission sama.** Login passkey melewati pemeriksaan yang sama dengan login
  password: user `status='active'`, punya tenant membership, profil identity ada & aktif, rate limit, audit
  `login_success`/`login_failed` dengan `provider: "passkey"`.
- **S7 WebAuthn benar.** `userVerification: "required"`; challenge sekali pakai (disimpan di sesi server, dihapus
  saat verify, kedaluwarsa 5 menit); origin & RP ID diverifikasi terhadap allowlist; `sign_count` dicek (clone
  detection: counter turun → tolak + audit); credential milik user yang benar.
- **S8 Daftar passkey butuh sesi segar.** Registrasi passkey hanya bila login ≤ 10 menit lalu (`iat`) **atau** user
  memasukkan password saat itu. Mencegah sesi curian menanam passkey permanen.
- **S9 Tanpa data sensitif.** Log/audit tidak memuat token, hash token, challenge, public key, attestation, password.
  Respons daftar sesi tidak memuat token/hash.
- **S10 CSRF & cookie.** Semua POST/DELETE baru di bawah CSRF middleware existing. Cookie `isf_sid`: HttpOnly,
  SameSite=Lax, Secure di prod, Path=/, Max-Age = sisa umur absolut.

## B. Data — migrasi `infra/db/migrations/isf_auth/add-user-session-and-passkey.sql`

```sql
CREATE TABLE isf_auth.user_session (
  id            BIGSERIAL PRIMARY KEY,
  token_hash    BYTEA       NOT NULL UNIQUE,            -- sha256(token)
  user_id       VARCHAR(20) REFERENCES isf_auth.users(id) ON DELETE CASCADE,  -- NULL = sesi anonim (OAuth state, challenge)
  data          JSONB       NOT NULL DEFAULT '{}',
  auth_method   VARCHAR(20),                           -- password | google | passkey
  user_agent    VARCHAR(300),
  ip            VARCHAR(64),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  last_seen_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  expires_at    TIMESTAMPTZ NOT NULL                     -- absolut (login +8 jam; anonim +10 menit)
);
CREATE INDEX ON isf_auth.user_session (user_id);
CREATE INDEX ON isf_auth.user_session (expires_at);

CREATE TABLE isf_auth.webauthn_user (           -- user handle WebAuthn: acak, stabil, bukan username/id
  user_id      VARCHAR(20) PRIMARY KEY REFERENCES isf_auth.users(id) ON DELETE CASCADE,
  user_handle  BYTEA       NOT NULL UNIQUE           -- secrets.token_bytes(32)
);

CREATE TABLE isf_auth.webauthn_credential (
  id             BIGSERIAL PRIMARY KEY,
  user_id        VARCHAR(20) NOT NULL REFERENCES isf_auth.users(id) ON DELETE CASCADE,
  credential_id  BYTEA       NOT NULL UNIQUE,
  public_key     BYTEA       NOT NULL,
  sign_count     BIGINT      NOT NULL DEFAULT 0,
  transports     TEXT[],
  rp_id          VARCHAR(255) NOT NULL,
  name           VARCHAR(100) NOT NULL,               -- label perangkat, default dari user-agent
  created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  last_used_at   TIMESTAMPTZ
);
CREATE INDEX ON isf_auth.webauthn_credential (user_id);

ALTER TABLE isf_auth.push_subscription ADD COLUMN session_id BIGINT;   -- tanpa FK: sesi kedaluwarsa wajar ≠ cabut push
```

Batas: maks 10 passkey per user (422 `PASSKEY_LIMIT`). `users.id` = `VARCHAR(20)`. Login verify: credential dicari via
`credential_id`, `userHandle` dari assertion **harus** sama dengan `webauthn_user.user_handle` pemiliknya. Migrasi idempoten
(`IF NOT EXISTS`).

## C. BFF — sesi server-side

- Ganti `starlette SessionMiddleware` dengan `ServerSessionMiddleware` (`app/services/server_session.py`) yang
  mempertahankan kontrak `request.session` (dict) agar ±30 consumer tidak berubah.
  - Request: baca cookie `isf_sid` → lookup `sha256` → baris belum kedaluwarsa (`expires_at > now`) → `scope["session"]`
    = `data`, `request.state.session_id` = id. Token tidak dikenal/kedaluwarsa → sesi kosong.
  - Response: sesi kosong & ada baris → hapus baris + hapus cookie. Sesi berubah / sesi baru tidak kosong → simpan
    (insert dengan token baru, atau update `data`). Bila hanya `last_seen` yang berubah, tulis DB paling sering tiap
    60 detik (kurangi beban); `last_seen_at` ikut diperbarui.
  - Rotasi (S3): `establish_session()` menandai `request.state.rotate_session = True` → middleware menghapus baris lama
    dan menerbitkan token baru; mengisi `user_id`, `auth_method`, `user_agent` (≤300), `ip`, `expires_at = now + max_age`.
  - Cookie lama `isf_session` (signed) diabaikan & dihapus di response → semua user login ulang sekali saat cutover.
  - Store dapat diganti: `PostgresSessionStore` (pool auth) dan `MemorySessionStore` (test tanpa DB) — antarmuka sama.
- `current_user_id_or_401` tetap memeriksa iat/last_seen/sv (S2) — middleware tidak melonggarkan apa pun.
- Cleanup: task periodik (lifespan, tiap 1 jam) `DELETE ... WHERE expires_at < NOW() OR last_seen_at < NOW() - idle`.
- `session_version` bump (ganti password, admin force logout) tetap mematikan semua sesi; boleh juga menghapus baris
  `user_session` user itu.

### C1. Endpoint perangkat (`app/modules/core/sessions.py`, prefix `/api/auth/sessions`, butuh login)

| Method | Path | Hasil |
|---|---|---|
| GET | `/api/auth/sessions` | `[{id, current, auth_method, device, created_at, last_seen_at}]` milik user, sesi aktif saja; `device` = label ringkas dari user-agent (mis. "Chrome · Android") |
| DELETE | `/api/auth/sessions/{id}` | cabut satu sesi milik user (+ `push_subscription.session_id = id`); 404 bila bukan miliknya; bila `current` → efek logout |
| POST | `/api/auth/sessions/revoke-others` | cabut semua sesi user kecuali sesi ini (+ push subscription sesi-sesi itu) |

Audit: `session_revoked` (`payload: {session_id, scope: "one"|"others"}`).

### C2. Push (#20) terikat sesi
`POST /api/push/subscription` menyimpan `session_id = request.state.session_id` (upsert ikut memperbarui).

## D. BFF — passkey (`app/modules/core/passkey.py`, library `webauthn` / py_webauthn, pin `>=2.0`)

Konfigurasi: `WEBAUTHN_ORIGINS` (daftar origin, koma; contoh dev `https://isf-zakat.ekyqmp.easypanel.host,http://localhost:4180`),
`WEBAUTHN_RP_NAME` (default "ISF Zakat"). RP ID = hostname dari header `Origin` request **bila** origin itu ada di
allowlist; selain itu 400. Kosong → passkey nonaktif.

| Method | Path | Auth | Hasil |
|---|---|---|---|
| GET | `/api/auth/passkey/config` | publik | `{enabled}` |
| POST | `/api/auth/passkey/login/options` | publik, rate limit per IP | opsi `navigator.credentials.get` (JSON, base64url), `allowCredentials` kosong (discoverable), UV required; challenge di sesi (anonim) |
| POST | `/api/auth/passkey/login/verify` | publik, rate limit | `{credential}` → verifikasi (S7) → admission (S6) → `establish_session(..., auth_method="passkey")` → respons **sama** dengan `/api/auth/login` (`{user, active_tenant_id}`) |
| POST | `/api/auth/passkey/register/options` | login + sesi segar/`password` (S8) | opsi `navigator.credentials.create`, `excludeCredentials` = passkey user, `residentKey: required`, UV required, `user.id` = `webauthn_user.user_handle` (dibuat sekali), `user.name` = username |
| POST | `/api/auth/passkey/register/verify` | login | `{credential, name?}` → simpan; 422 `PASSKEY_LIMIT` |
| GET | `/api/auth/passkeys` | login | `[{id, name, created_at, last_used_at}]` |
| DELETE | `/api/auth/passkeys/{id}` | login | hapus milik sendiri; 404 bila bukan |

Refactor: ekstrak admission + pembuatan sesi + audit dari `login()` ke helper bersama (password & passkey) tanpa
mengubah perilaku login password (test existing harus tetap lulus). Error login passkey generik
`INVALID_CREDENTIALS` (jangan bedakan "credential tidak dikenal" vs "signature salah").

## E. Web (`apps_zakat/web-vue`)

- `shared/utils/webauthn.ts` — konversi base64url ↔ ArrayBuffer untuk opsi/kredensial (tanpa dependensi npm baru).
- `shared/composables/usePasskey.ts` — `supported` (`PublicKeyCredential` + `isUserVerifyingPlatformAuthenticatorAvailable`),
  `config`, `loginWithPasskey()`, `registerPasskey(name?, password?)`, `listPasskeys()`, `removePasskey(id)`.
- `LoginView.vue` — tombol sekunder **"Masuk dengan passkey"** (ikon Fingerprint/KeyRound) bila didukung & enabled;
  sukses → alur pasca-login yang sama dengan password (auth store). Batal oleh user (`NotAllowedError`) → tanpa toast error.
- **Tawaran setelah login** — dialog "Masuk lebih cepat dengan sidik jari / wajah?" bila: passkey enabled & platform
  authenticator tersedia & belum ada passkey terdaftar dari perangkat ini (penanda `localStorage`
  `isf.passkey.device:<username>`) & tidak di-"Nanti" dalam 30 hari (`isf.passkey.dismissed:<username>`). Tampil
  **sebelum** tawaran notifikasi (#20): App.vue menjalankan antrean pasca-login — passkey dulu, setelah ditutup baru
  `checkPushOnLogin`. Satu dialog pada satu waktu.
- **Halaman "Keamanan & Perangkat"** — route `/profile/security` (name `profile-security`, tanpa menu_key seperti
  `profile-password`), item avatar menu di `layouts/AppHeader.vue` (ikon ShieldCheck) di atas "Notifikasi Otorisasi":
  - Kartu **Passkey**: daftar (nama, dibuat, terakhir dipakai — `dmy()`), Hapus (konfirmasi Modal), Tambah passkey
    (bila sesi tidak segar → minta password di Modal; user Google-only diminta login ulang).
  - Kartu **Perangkat yang login**: daftar sesi (perangkat, metode, terakhir aktif), badge "Perangkat ini", tombol
    "Keluarkan" per sesi + "Keluarkan semua perangkat lain" (konfirmasi Modal). Mengeluarkan sesi ini = logout.
  - Responsif HP (kartu, bukan tabel lebar), toast sukses/gagal, loading per aksi.

## F. Pengujian

- pytest: middleware (token acak, hash, rotasi saat login, hapus saat logout, cookie lama diabaikan, idle/absolut,
  revoke lintas "worker" = dua app instance satu store), sessions endpoints (milik sendiri saja, push ikut terhapus),
  passkey (opsi, verifikasi dengan mock `webauthn.verify_*`, sign_count turun, origin di luar allowlist, sesi tidak
  segar, admission user nonaktif/tanpa tenant, rate limit, limit 10). Suite BFF penuh: jumlah lulus **tidak turun**
  dibanding baseline (737 passed, 31 error pre-existing).
- `testing/api-e2e/e2e-sessions-passkey.sh` — login 2x (dua cookie jar) → list 2 sesi → revoke yang lain → cookie lain 401.
- UI E2E `testing/ui-e2e/scenarios/security-devices.mjs` (daftar sesi + revoke perangkat lain) dan
  `passkey-login.mjs` (Chromium **virtual authenticator** via CDP `WebAuthn.enable` + `addVirtualAuthenticator`:
  daftar passkey → logout → login dengan passkey).

## G. Rollout

Dev dulu (`isf_auth_zakat_dev`), `WEBAUTHN_ORIGINS` dev di `infra/.env`. Prod: migrasi auth DB prod, env
`WEBAUTHN_ORIGINS=https://<domain prod>`, rebuild bff-api (dependensi `webauthn`), umumkan login ulang sekali.
Wakaf menyusul (mirror terpisah).
