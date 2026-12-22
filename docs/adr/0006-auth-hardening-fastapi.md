# ADR-0006: Pertahankan autentikasi FastAPI dan perkuat keamanan

**Status**: Accepted
**Tanggal**: 2026-12-20
**Portal**: Zakat dan Wakaf
**Terkait**: [audit autentikasi dan Better Auth](../todos/2026-12-19-001-auth-security-better-auth/analysis.md), [spesifikasi hardening](../todos/2026-12-20-001-auth-hardening/specs.md), [rencana implementasi](../todos/2026-12-20-001-auth-hardening/plan.md)

## Konteks

isf-app telah menggunakan FastAPI BFF sebagai batas autentikasi dan otorisasi, PostgreSQL `isf_auth_zakat` dan `isf_auth_wakaf`, Google SSO, bcrypt, pembatasan percobaan login, audit log, CSRF dan role-menu/action. Audit tanggal 19 Desember 2026 menemukan celah pada konfigurasi development, validasi membership aktif, status identity bisnis serta risiko terkait mapping identity Google. Audit dilakukan pada source code dan memerlukan verifikasi runtime sebelum production dinyatakan aman.

Better Auth mendukung session, MFA, user management, organization dan dynamic RBAC. Adopsinya memerlukan runtime backend Node.js, migrasi akun/credential, dan integrasi tambahan ke FastAPI. Alternatif IdP seperti Keycloak, Zitadel atau Ory relevan jika diperlukan SSO lintas aplikasi atau federasi identitas yang lebih luas. Kebutuhan tersebut belum menjadi scope keputusan sekarang.

## Keputusan

1. Pilih opsi 0: pertahankan implementasi autentikasi FastAPI dan perkuat dengan library Python yang terawat. Pertahankan database auth per portal, ID akun, credential, tenant, role-menu/action, dan audit existing.
2. Prioritaskan remediasi temuan audit di kedua portal, lalu ubah signed-cookie session menjadi token opaque dengan state sesi pada PostgreSQL existing. Pertahankan absolute timeout 8 jam, idle timeout 30 menit, CSRF, dan ability revoke semua sesi.
3. Tambahkan pengelolaan sesi per perangkat, MFA TOTP dengan enrollment/recovery yang aman, serta kebijakan MFA untuk role sensitif. Terapkan kebijakan yang sama pada password dan Google SSO. Usulan tahap awal mewajibkan MFA untuk ADM dan role approval/sensitif sesuai daftar role/action yang ditetapkan saat implementasi.
4. Passkey/WebAuthn dan self-service password recovery ditempatkan pada tahap lanjutan. Password reset administratif tetap memakai guard dan audit existing; otorisasi recovery harus diverifikasi sebelum pembukaan akses mandiri.
5. Evaluasi kembali external IdP bila ada kebutuhan SSO lintas Zakat, Wakaf, dan aplikasi lain, integrasi direktori enterprise, atau beban pemeliharaan auth yang tidak lagi dapat diterima. Better Auth dichatat sebagai alternatif desain yang ditunda.

## Alasan

- Perubahan dapat difokuskan pada jalur keamanan yang menjadi kebutuhan langsung dan memakai infrastruktur PostgreSQL yang sudah tersedia.
- Batas kepercayaan BFF, kontrak Vue, pemetaan aktor transaksi, pemisahan portal, dan maker-checker dapat dipertahankan.
- Penambahan IdP/runtime backend saat ini menyebabkan migrasi dan overhead operasional yang lebih besar daripada remediasi terfokus.

## Konsekuensi

- Tetap membutuhkan engineering dan security review untuk lifecycle MFA, session, recovery, passkey, dan pembaruan dependensi. Library protokol membantu implementasi, sedangkan admission policy, actor mapping, dan recovery tetap tanggung jawab isf-app.
- Memerlukan migration schema tambahan dalam database auth existing untuk session dan faktor MFA serta rollout yang mencabut cookie legacy. Credential bcrypt dan data RBAC tidak perlu dipindahkan ke skema library eksternal.
- Sesi server-side menambah load PostgreSQL. Benchmark, mekanisme cleanup dan pengujian revocation lintas worker menjadi bagian dari penerimaan.
- Rollout dilakukan terpisah untuk Zakat dan Wakaf, dengan regression test kontrak bisnis dan audit keamanan sebelum production.

## Addendum 2026-12-22 — Sesi per perangkat dan passkey lebih dulu (issue #21)

Atas keputusan user, sesi server-side per perangkat (token opaque `isf_sid`, hash SHA-256 di
`isf_auth.user_session`) dan login passkey/WebAuthn (py_webauthn, discoverable credential, UV wajib)
diimplementasikan untuk Portal Zakat **sebelum** MFA TOTP. Timeout 8 jam / 30 menit tidak berubah. Logout dan
"Keluarkan perangkat" mencabut sesi perangkat tertentu; ganti/reset password dan force-logout tetap mencabut semua
sesi, dan pemulihan akun oleh admin juga mencabut semua passkey. MFA TOTP, remediasi P0 lainnya, dan mirror Wakaf
tetap di roadmap ini. Detail: `docs/todos/2026-12-21-002-pwa-approval/specs-21-passkey-sesi-perangkat.md`.
