# Specs — Hardening autentikasi FastAPI

**Portal**: Zakat dan Wakaf
**Domain**: `auth`, `tenants`, `appadmin.users`
**Status**: rancangan implementasi berdasarkan [ADR-0006](../../adr/0006-auth-hardening-fastapi.md). Detail policy rollout MFA dan recovery akan dikonfirmasi pada implementasi.

## 1. Arsitektur

```mermaid
flowchart TD
    V[Vue SPA] -->|Opaque HttpOnly cookie + CSRF| B[FastAPI BFF]
    B -->|Password / Google / MFA| AU[Auth services Python]
    AU --> G[Google OIDC]
    AU --> A[(Existing PostgreSQL auth DB)]
    B -->|RBAC, tenant, scope cabang, actor| P[api-python / report-api]
    P --> D[(Existing business DB)]
    P -->|Identity profile| B
```

Setiap portal tetap mempunyai empat service existing. PostgreSQL auth masing-masing menjadi tempat penyimpanan session, challenge MFA, dan credential/faktor. Business identity, branch scope, role-menu/action, limit transaksi dan maker-checker tetap mengikuti model sekarang. Gunakan library terawat untuk protokol seperti PyOTP (TOTP), Authlib (OIDC bila refactor dibutuhkan) dan `webauthn` (fase passkey). Versi dan kompatibilitas Python diverifikasi sebelum pemasangan; pemilihan algoritme/enkripsi faktor memakai primitive library yang direview.

## 2. Tahap 0 — Remediasi audit

- H1: hilangkan secret fallback dari deployment yang bisa dijangkau jaringan, bind stack lokal yang sesuai ke loopback atau konfigurasi jaringan terbatas, wajibkan secret kuat unik untuk stack bersama. Verifikasi kedua portal dan akses internal API.
- M1: validasi membership dan tenant aktif dalam `current_user_id_or_401`; revokasi ketika membership dicabut; fail-closed ketika DB gagal.
- M2: validasi `status` profil enterprise pada login dan refresh; penolakan ketika status auth dan enterprise tidak konsisten. Perubahan status melalui admin harus memblokir sesi segera, termasuk worker berbeda dan kegagalan parsial.
- Identity binding: gunakan immutable Google subject + issuer yang terikat satu akun auth dan enterprise identity kanonik. Email terbaru bukan dasar pergantian identity bisnis pada callback. Admission sebelum membuat/menautkan akun yang memberi akses, verified email, allowlist dan uji perubahan email/subject. Untuk account existing yang tidak dapat dipetakan secara unik, lakukan rekonsiliasi administratif.
- Pertahankan CSRF, rate limit per akun/IP, audit metadata, dan review log callback OAuth supaya query code/state/PKCE/secret tidak terekam. Verifikasi policy admin delegasi, larangan self-change, ADM dan invalidasi lintas worker.

## 3. Tahap 1 — Server-side session dan perangkat

### Alur

```mermaid
sequenceDiagram
    participant V as Vue
    participant B as FastAPI BFF
    participant A as isf_auth DB
    participant I as Identity API
    V->>B: Login password atau callback Google
    B->>A: Verifikasi auth user, credential/provider, membership
    B->>I: Profil enterprise dan admission
    opt MFA diwajibkan
        B-->>V: Challenge sementara
        V->>B: Verify TOTP atau recovery code
        B->>A: Consume challenge dan cek ulang admission
    end
    B->>A: Buat session dengan token acak baru
    B-->>V: HttpOnly Set-Cookie dan profil existing
    V->>B: Request bisnis
    B->>A: Lookup token hash, cek expiry/status/tenant/revocation
    B->>B: Auth context, require_menu, branch_scope
    B-->>V: Respons API
```

- Token session acak kriptografis ≥ 32 byte, hanya digest disimpan pada DB; cookie opaque HttpOnly, Secure pada HTTPS production, SameSite=Lax, host-only, prefix/nama unik setiap portal. State cookie Starlette lama tidak dapat memberikan identitas pada mode baru.
- Setiap request terproteksi mengecek session row dan auth user aktif, session_version existing bila dipertahankan sebagai invalidasi domain, membership dan enterprise identity. Idle 30 menit, absolute 8 jam (default existing); timestamp dibentuk DB/server, atomik dan monotonik, update aktivitas tidak menghidupkan kembali session revoked/expired. Profil/menu tetap cache terkontrol; pencabutan role/status/tenant harus invalid lintas worker. Jangan memakai cache lokal sebagai otoritas status sesi.
- Rotasi token setelah login lengkap atau perubahan tingkat assurance. Session baru hanya diterbitkan setelah admission dan MFA policy terpenuhi. `/api/auth/logout` mempertahankan perilaku logout semua sesi existing, dengan kegagalan revoke dilaporkan secara benar. Tambahkan revoke satu sesi melalui UI perangkat, serta clear cookie jika current session dicabut. Change/reset password dan force-logout admin mencabut semua sesi secara konsisten. Revoke status/membership/role sesuai guard domain.
- Konsumen `request.session` harus tetap mendapat konteks server setelah token divalidasi. Rancangan migrasi adalah helper `session_ctx`/request-local context dan adapter compatibility bila perlu, tanpa membaca hak akses dari cookie. Inventaris direct access 34 file app Zakat dan 9 Wakaf pada baseline; test yang membuat session synthetic ikut disesuaikan. Pertahankan ID actor auth existing dan identity enterprise kanonik sesuai kontrak downstream.
- Simpan metadata user-agent dan IP sesuai kebutuhan audit dengan retensi yang disepakati. Session list hanya mengembalikan ID publik yang berbeda dari token, label perangkat, waktu login/aktivitas dan current-session flag. Cleanup session/challenge expired dengan job atau mekanisme periodik yang aman lintas worker. [OWASP Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).

### Model data usulan (schema `isf_auth` existing)

| Tabel | Field utama |
|---|---|
| `sessions` | `id`, `token_hash` unique, `user_id` FK, `active_tenant_id`, `identity_key` kanonik, `created_at`, `last_seen_at`, `expires_at`, `revoked_at`, `session_version`, `auth_method`, `mfa_verified_at`, metadata perangkat terbatas |
| `mfa_factors` | ID, `user_id`, type (`totp`), encrypted secret, key version, enrollment status, `last_used_step`, created/verified/disabled timestamp |
| `mfa_challenges` | digest token challenge, `user_id`, intended tenant/method, purpose, attempt count, expires/consumed timestamp |
| `mfa_recovery_codes` | `user_id`, code digest, consumed timestamp, batch/issued timestamp |

Nama dan DDL final mengikuti migration review. FK/index untuk session lookup, active sessions per user dan cleanup expiration; uniqueness sesuai jenis faktor; consume challenge dan recovery code atomik. Password hash tetap di `user_credentials`, mapping Google tetap di provider links dengan binding kanonik. Secret MFA dienkripsi at rest dengan key yang dikelola terpisah dari DB, rotasi key terencana; recovery code acak disimpan digest saja dan ditampilkan satu kali. Tidak menambahkan database baru.

## 4. Tahap 2 — MFA TOTP

- Pengguna ADM dan role approval/sensitif merupakan kandidat utama mandatory enrollment. Daftar role/action final diambil dari matriks izin aktual masing-masing portal. Rollout bertahap dengan akses terbatas untuk enrollment; akun tanpa MFA yang diwajibkan tidak dapat melewati gate bisnis lewat `/me`, Google callback, refresh, atau endpoint lain.
- Enrollment meminta autentikasi baru sesuai metode login dan konfirmasi TOTP sebelum diaktifkan. Passwordless Google melakukan reauthentication yang terverifikasi. Jangan menjadikan sekadar email yang terverifikasi atau token Google sebagai bukti faktor kedua aplikasi tanpa kebijakan assurance eksplisit. Pengguna MFA dapat login password maupun Google, keduanya meminta challenge jika diwajibkan.
- Challenge token jangka pendek (usulan 5 menit), sekali pakai, terikat akun dan purpose, rate limit per akun/IP, jumlah percobaan terbatas. Gunakan TOTP standard dan simpan time step terakhir secara atomik untuk mencegah replay. QR TOTP dirender lokal, seed dan backup code tidak pernah masuk log.
- Recovery code satu kali pakai, diganti setelah regenerasi dengan step-up. Disable/re-enroll meminta faktor existing atau recovery administratif yang diaudit dengan identitas pemohon diverifikasi, revoke sesi lama. MFA reset melalui admin perlu guard ADM/delegasi dan policy yang disepakati agar tidak melemahkan MFA wajib. [OWASP MFA](https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html).

## 5. Endpoint BFF usulan

| Endpoint | Fungsi |
|---|---|
| `GET /api/auth/providers` | Capability provider existing + MFA jika relevan |
| `POST /api/auth/login`, `GET /api/auth/google/start`, `GET /api/auth/google/callback` | Kontrak awal tetap; jika MFA dibutuhkan kembalikan challenge melalui cookie sementara dan state UI, belum memberi `user` authenticated |
| `GET /api/auth/me`, `POST /api/auth/refresh-profile` | Profil/role/menu/tenant after session validation |
| `POST /api/auth/logout`, `POST /api/auth/change-password` | Cabut semua sesi; change password memerlukan current credential/step-up sesuai policy |
| `GET /api/tenants`, `POST /api/tenants/switch` | Cek membership setiap proses, simpan tenant aktif di session row |
| `GET /api/auth/sessions`, `POST /api/auth/sessions/{id}/revoke` | List/revoke sesi milik diri sendiri; no token exposure; id publik bukan token |
| `GET /api/auth/mfa/status`, `POST /api/auth/mfa/enroll`, `POST /api/auth/mfa/confirm` | Enrollment dan status faktor personal |
| `POST /api/auth/mfa/verify` | Challenge TOTP/recovery sekali pakai dengan rate limit, admission sebelum sesi diberikan |
| `POST /api/auth/mfa/disable`, `POST /api/auth/mfa/recovery-codes` | Step-up dan policy mandatory MFA, audit/revoke bila faktor diubah |
| `/api/appadmin/users/*` | Guard admin existing, revoke lifecycle; tambahan reset MFA administratif jika policy disetujui |

Gunakan envelope API existing dan `X-Requested-With` untuk mutasi. Endpoint personal tetap memerlukan autentikasi lengkap kecuali endpoint challenge/enrollment terbatas yang secara eksplisit mengizinkan state pra-sesi. State tersebut tidak boleh melewati `require_menu`. Tidak ada menu bisnis baru; `UserMenu`/profile untuk pengaturan perangkat dan MFA. Actions admin tetap memakai menu/action existing dan guard ADM. Pinia hanya menyimpan state user/UI, tidak menyimpan token session, token challenge, atau faktor MFA di storage browser. BFF tetap menegakkan branch scope, actor, maker-checker, extractor nominal limit, izin export/PII di semua operasi bisnis.

## 6. Tahap lanjutan

Passkey/WebAuthn (origin dan RP ID per portal, registration/challenge verification, credential ownership, user verification, recovery/lost-device policy) dan self-service password recovery (channel yang benar-benar terverifikasi, token random sekali pakai, expiry, rate limit, response generik, revoke sesi setelah password reset). Pertahankan reset administratif untuk akun tanpa channel terverifikasi. Tahapan ini membutuhkan desain detail dan uji sebelum implementasi. [OWASP Forgot Password](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html).

## 7. Cutover

Migration additive per portal dan test staging. Saat mengganti session authority, paksa login ulang, expire cookie lama dan bump version bila dibutuhkan. Single mode per portal, semua replica diganti secara terkoordinasi. Rollback ke versi aplikasi yang aman harus mencabut semua sesi dan merotasi secret legacy sebelum mengaktifkan format sesi lama untuk login baru; cookie lama tidak direaktivasi. MFA wajib yang sudah efektif harus tetap dipenuhi setelah rollback atau akses role terkait diblokir sampai aman. Tidak ada migrasi credential/role-menu ke library/service lain.
