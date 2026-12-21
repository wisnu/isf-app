# Plan — Hardening autentikasi FastAPI dan estimasi effort

**Status**: belum diimplementasikan
**Portal**: Zakat dan Wakaf
**Referensi**: [ADR-0006](../../adr/0006-auth-hardening-fastapi.md), [specs.md](specs.md), [audit](../2026-12-19-001-auth-security-better-auth/analysis.md)

## Estimasi

Satuan person-day (PD) adalah satu hari kerja engineer penuh. Rentang perencanaan awal berdasarkan baseline repo untuk kedua portal, termasuk mirroring dan regression. Belum ada implementasi/benchmark untuk mengkalibrasi estimasi.

| Fase | Effort |
|---|---:|
| P0 — Remediasi audit dan mapping Google/identity | 3–5 PD |
| P1 — Server-side session PostgreSQL, token lifecycle dan konteks BFF | 4–6 PD |
| P1 — UI pengelolaan perangkat dan revoke individual | 2–3 PD |
| P1 — MFA TOTP, enrollment, recovery code dan challenge kedua provider | 5–8 PD |
| QA, deployment, parity Wakaf/Zakat dan security review | 2–3 PD |
| **Total prioritas utama** | **16–25 PD** |
| P2 — Passkey/WebAuthn | 4–7 PD |
| P2 — Password recovery mandiri | 3–5 PD |
| **Total jika seluruh fase dilakukan** | **23–37 PD** |

Perkiraan prioritas utama sekitar 3–5 minggu untuk satu engineer, atau 2–4 minggu untuk dua engineer dengan pembagian layer dan test. Angka tidak meliputi waktu menunggu kebijakan MFA/recovery lembaga, provisioning email/Google atau maintenance window production. Keputusan opsi 0 tidak mengharuskan seluruh P2 dikerjakan sekaligus.

## P0 — Remediasi terlebih dahulu

- [ ] Zakat dan Wakaf: verifikasi/fix temuan H1 (secret dan deployment development), M1 (membership per request) dan M2 (status identity bisnis).
- [ ] Perbaiki binding Google subject ke auth/enterprise ID kanonik, cek admission dan verified email, uji perubahan/reuse email, inactive user, membership hilang dan collision.
- [ ] Perkuat audit callback, error handling, guard admin dan revocation/invalidation untuk perubahan akses. Uji multi-worker dan partial failure.
- [ ] Test regression `test_auth`, `test_google_oauth`, `test_google_no_tenant`, `test_tenants`, `test_session_security`, `test_admin_privilege_guard`. Review security diff sebelum lanjut.

## P1 — DB dan BFF (server-side session)

- [ ] Buat migration SQL terversi di `infra/db/migrations/isf_auth/` untuk schema session serta indeks/cleanup; jalankan secara terpisah per portal pada fase implementasi.
- [ ] BFF `app/services/auth_db.py`, `app/services/auth.py`, `app/services/session_ctx.py`, `app/main.py` dan router core: opaque token, digest lookup, idle/absolute expiry, sesi per-device, tenant active, revoke satu/semua.
- [ ] Migrasi `request.session` consumers dan fixture test ke server-validated context, pertahankan `require_menu`, `resolve_branch`, `branch_scope`, actor ID, identity profile dan role-menu cache invalidation.
- [ ] Ubah admin lifecycle dan password change/reset supaya update credential dan revoke aman terhadap partial failure/concurrency; uji replay cookie sesudah logout/reset/status/roles/tenant berubah.

## P1 — MFA dan UI perangkat

- [ ] Review library Python dan dependency advisories, pin versi setelah test. Migration faktor/challenge/recovery dan key management enkripsi;
- [ ] BFF enrollment, TOTP verify, anti-replay, rate limit, recovery/disable, verified MFA pada tiap auth method dan admission sebelum final session.
- [ ] Konfirmasi daftar role/action wajib MFA, step-up actions, jalur pemulihan admin dan rollout enrollment per portal.
- [ ] Vue profile/MFA view, challenge login password+Google, `auth.store.ts`, daftar perangkat/revoke, admin reset MFA bila disepakati. Error/response envelope dan router guard tetap terintegrasi.
- [ ] Update kontrak API jika berubah dan audit metadata tanpa OTP, recovery code, token, password atau PII berlebih.

## Verifikasi dan rollout

- [ ] Tambah regression test khusus temuan audit dan session lifecycle/MFA jika coverage existing tidak mencukupi. Test multi-worker, expiration/concurrency, MFA replay, recovery code sekali pakai, SSO bypass, rate limiting, privilege escalation, CSRF dan isolation portal.
- [ ] Uji business API `require_menu` action, branch single/all, identity actor existing, limit dan maker-checker; user unauthenticated atau challenge-only tidak dapat mengakses menu/tenant yang dilarang.
- [ ] Uji E2E login, Google, `/me`, logout, change password, tenant switch, admin status/reset, MFA setup/verify/recovery, list/revoke perangkat. Tambahkan skenario `testing/api-e2e/` dan `testing/ui-e2e/` saat implementasi.
- [ ] Bandingkan latency p50/p95 dan load PostgreSQL sebelum/sesudah server-side sessions pada staging, tuning pooling/index/cleanup bila diperlukan.
- [ ] Security review kedua portal sesuai checklist nuwis. Deploy Zakat staging dulu, cutover terkoordinasi dengan login ulang; ulangi secara independen untuk Wakaf setelah lulus. Periksa konfigurasi production dan log runtime sebelum menyatakan PASS.

## P2 — Opsional setelah prioritas utama

- [ ] Desain/scope passkey WebAuthn per portal dan pengujian recovery; review dependency dan browser support.
- [ ] Desain password recovery mandiri melalui verified channel, challenge expiry/one-time, rate limit, audit, revoke dan kontrol user tanpa email. Jangan memakai email dummy sebagai recovery.

## Pendorong evaluasi ulang arsitektur

Kebutuhan SSO lintas aplikasi, federasi direktori enterprise, administrator IAM terpusat atau biaya maintenance autentikasi yang meningkat menjadi alasan memulai evaluasi IdP OIDC seperti Keycloak/Zitadel. Alternatif Better Auth dan effort migrasinya terdokumentasi di [rancangan sebelumnya](../2026-12-19-001-auth-security-better-auth/plan.md).
