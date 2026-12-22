# Plan — Implementasi dan estimasi effort Better Auth

> **Keputusan 2026-12-20:** opsi 0 (hardening FastAPI) diterima. Rancangan dan estimasi Better Auth di bawah disimpan sebagai referensi alternatif yang ditunda. Lihat [ADR-0006](../../adr/0006-auth-hardening-fastapi.md) dan [rencana aktif](../2026-12-20-001-auth-hardening/plan.md).

**Status**: estimasi awal (belum ada implementasi).
**Portal**: Zakat terlebih dahulu, kemudian Wakaf.
**Spesifikasi**: [specs.md](specs.md).
**Baseline audit**: [analysis.md](analysis.md).
**Satuan**: person-day (PD), 1 PD = 1 hari kerja engineer penuh. Estimasi manual berbasis perubahan layer dan luas integrasi, termasuk review serta test. Belum ada inventaris data production atau benchmark PoC.

## 1. Ringkasan effort

| Scope | Minimum | Maksimum | Hasil |
|---|---:|---:|---|
| Remediasi audit auth (independen dari migrasi) | 3 PD | 5 PD | H1/M1/M2 dan identity binding, regression dua portal |
| PoC Better Auth | 3 PD | 5 PD | Bukti kompatibilitas username, bcrypt, Google, session dan access context |
| Implementasi core + cutover dua portal (setelah PoC) | 20 PD | 30 PD | Login existing, session server-side, admin, migrasi data, deployment, QA |
| **Total core inkl. remediasi dan PoC** | **26 PD** | **40 PD** | Parity penuh Zakat dan Wakaf |
| Tambahan MFA wajib + UI perangkat | 6 PD | 10 PD | Enrollment, challenge, recovery, step-up, revoke per-device, regresi |
| **Total target lengkap** | **32 PD** | **50 PD** | Core dan MFA/UI perangkat |

Core sudah mendukung sesi server-side dengan revocation; scope tambahan mencakup UI pengelolaan perangkat dan MFA sesuai kebijakan. Estimasi tidak memasukkan rewrite BFF ke Node, perubahan data transaksi, SSO lintas portal, dukungan IdP lain, passkey, biaya cloud, biaya layanan eksternal, atau waktu menunggu persetujuan operasional. Implementasi layanan satu source/shared image dengan dua instance memungkinkan reuse antarportal. Estimasi belum mengasumsikan jumlah akun produksi tertentu.

## 2. Breakdown pekerjaan

| ID | Pekerjaan | PD min | PD maks | Dependency |
|---|---|---:|---:|---|
| P0 | Remediasi audit existing, regresi dan konfigurasi dev/production | 3 | 5 | — |
| P1 | PoC Node, PostgreSQL schema, username + legacy bcrypt, Google, hook admission, session expiry/revoke, ukur latency | 3 | 5 | P0 |
| P2 | Auth service production-ready, config, internal API, audit, session lifecycle, shared image | 4 | 6 | P1 |
| P3 | Inventory/mapping DB, migration tooling SQL terversi, dry run, data quality, rollback credential | 3 | 4 | P1 |
| P4 | BFF Zakat adapter, login/SSO, session context, tenant, menu dan direct session consumers | 4 | 6 | P2, P3 |
| P5 | Admin user/role/status/reset/force-logout, hapus dual writer dan reconcile partial failure | 3 | 5 | P2, P3 |
| P6 | UI core, kontrak Pinia, login ulang/error handling | 1 | 2 | P4 |
| P7 | CI/CD, compose both portals, secrets, readiness, monitoring | 1 | 2 | P2 |
| P8 | Wakaf parity adapter/admin/context, migration rehearsal terpisah, QA/security review kedua portal dan cutover | 4 | 5 | P3–P7 |
| | **Subtotal P2–P8** | **20** | **30** | |
| P9 | MFA policy dan server plugin, Google SSO assurance/step-up, TOTP/recovery UI, device session UI, security test kedua portal | 6 | 10 | P1/P2, integrasi core |
| | **Total P0–P9** | **32** | **50** | |

P0 mencakup penguatan yang tetap berguna jika Better Auth kemudian dibatalkan. P1 dipakai sebagai decision gate. P2/P3 dapat dikerjakan paralel setelah PoC, P4/P5/P7 dapat dibagi setelah kontrak internal stabil; P6 mengikuti kontrak UI, P8 membutuhkan hasil integrasi. P9 dapat berjalan paralel dengan sebagian core setelah desain assurance tervalidasi, tetapi tidak diaktifkan hingga E2E login dan pemulihan lulus. Jika MFA wajib sejak hari pertama production, selesaikan P9 sebelum cutover.

## 3. Estimasi kalender

Asumsi minggu kerja 5 hari, dua engineer full-stack/backend dapat membagi pekerjaan dengan keterlibatan review/QA yang sudah masuk person-day.

| Tim | Core (26–40 PD) | Lengkap (32–50 PD) |
|---|---|---|
| 1 engineer | sekitar 6–8 minggu | sekitar 7–10 minggu |
| 2 engineer | sekitar 4–6 minggu | sekitar 5–7 minggu |

Dua engineer tidak membagi seluruh effort dengan dua secara linear karena PoC, integrasi, migration rehearsal dan cutover memiliki dependency berurutan. Jika approval Google Console, data cleansing, kebijakan recovery/MFA atau maintenance window terlambat, waktu kalender dapat bertambah. Setelah P1 kalibrasi estimasi dari data akun nyata yang boleh diperiksa dan temuan kompatibilitas. Perkiraan P1 termasuk perbaikan prototype, bukan jaminan hasil production.

## 4. Implementasi per layer

### P0 — Hardening auth existing

- [ ] Remediasi secret fallback/publish port dev; review Wakaf deployment.
- [ ] Validasi membership dan status enterprise di semua login/session/refresh.
- [ ] Identity binding Google subject ke ID bisnis kanonik, uji collision/perubahan email.
- [ ] Regression test existing logout, session version, password login dan admin kedua portal.

### P1 — PoC / decision gate

- [ ] Jalankan Node auth-api prototype untuk Zakat dengan DB test/sintetis, pin library stabil; review advisory dependency.
- [ ] Verifikasi PostgreSQL schema adapter, custom hash bcrypt legacy, akun tanpa email, username uppercase/trim, account/subject mapping, capability disable signup/link, cookie dan callback Google.
- [ ] Buktikan server-side idle 30 menit/absolute 8 jam/revoke; pengujian pada lebih dari satu instance dan forwarding multiple Set-Cookie.
- [ ] Buktikan kontrak BFF session validation dan actor existing. Uji satu route read dan satu write yang menggunakan `require_menu`/`session_ctx`, role/menu/branch/tenant dan outage auth service.
- [ ] Buktikan kebijakan MFA pada password dan Google atau dokumentasikan gap dan rancangan custom step-up. Jika library tidak bisa memenuhi kontrol esensial, lanjutkan FastAPI hardening dan evaluasi alternatif.
- [ ] Ukur baseline vs PoC dengan request autentikasi dan business representative. Buat ADR pada `docs/adr/NNNN-better-auth-service.md` sesuai penomoran ketika keputusan final dibuat.

### P2/P3 — Auth API dan DB

- [ ] Satu package Node shared, Dockerfile dan dependency lock, internal auth endpoint, rate limit, admission dan audit.
- [ ] Migration schema dari versi Better Auth yang dipin, review role akses database. Simpan SQL dan tooling validasi di `infra/db/migrations/isf_auth/`; jalankan terpisah dengan konfigurasi portal yang sesuai.
- [ ] Dry-run report jumlah user/credential/provider/membership/mapping, collision dan akun invalid. Dapat dijalankan ulang tanpa membuat duplikasi atau menimpa perubahan target yang tidak sah.
- [ ] Implementasikan expiry, tenant context, session revoke, concurrency dan lifecycle provisioning idempoten.

### P4/P5 — BFF dan business API

- [ ] Tambah `better_auth_client.py`, ubah `app/services/auth.py`, `session_ctx.py`, router core, CSRF forwarding dan error handlers.
- [ ] Migrasikan seluruh akses `request.session` ke request auth context/helper, inventaris 34 Zakat + 9 Wakaf file app (termasuk auth core); audit endpoint tanpa gate.
- [ ] Pertahankan `require_menu`, action, branch scope dan actor IDs. Ubah cache identity key dan invalidasi untuk role/branch/status/membership.
- [ ] Ubah `app/modules/appadmin/admin.py` dan `api-python/app/modules/appadmin/user/` agar credential hanya dimutasi auth-api sesudah cutover. Terapkan status pending pada partial provisioning, idempotency, dan replay-safe retry.
- [ ] Uji akses admin delegasi, password reset, force-logout, perubahan status, role, cabang, dan policy self-change. Periksa mutasi legacy/provisioning script yang menulis credential langsung.

### P6/P9 — Vue dan kontrak API

- [ ] Pertahankan shape response dan route existing dari `auth.store.ts`, `LoginView.vue`, `PasswordView.vue`, API client, router guard dan UI admin. Jangan expose token ke Pinia/localStorage.
- [ ] Core: handling invalid session, login ulang saat cutover, error 503 auth service, OAuth callback. Update `packages/api-contract/openapi.yaml` bila kontrak berubah.
- [ ] MFA: dialog challenge, profil keamanan/enrollment, backup code satu kali, step-up, recovery dan daftar/revoke perangkat dengan metadata minimal. Tambahkan test Pinia dan UI E2E.

### P7 — Infrastruktur

- [ ] Tambah service privat `auth-api` di kedua compose lokal dan deployment production yang dipakai; guard secret required, URL, cookie prefix, token internal, DB role terpisah dan origin/proxy configuration.
- [ ] Build image dan CI test untuk package bersama; readiness setelah migration, monitoring auth failure/revoke/latency, redaksi log. Tidak ada port publik auth-api.
- [ ] Koordinasikan callback Google per portal dan secret unik; siapkan rollback deployment dan data.

### P8 — Verifikasi, rollout dan cutover

- [ ] Tambah `testing/api-e2e/e2e-better-auth.sh` dan skenario UI di `testing/ui-e2e/scenarios/` ketika implementasi. Tes kedua portal dengan base URL dan fixture masing-masing; tidak menggunakan credential production dalam source.
- [ ] Jalankan unit/integration tests BFF `test_auth`, `test_session_security`, `test_google_oauth`, `test_admin_privilege_guard`, `test_tenants`, internal auth, branch/menu/maker-checker. Update fixture agar menguji server-validated auth context, bukan hanya session synthetic bypass.
- [ ] Uji expiry, revoke multi-device, cache disable, membership/status revoke, actor, concurrent reset, pending user, spoof header, CSRF, cross-portal cookie, OAuth account linking, rate limits, service outage, migration rerun dan rollback.
- [ ] Uji load staging (ukur p50/p95/p99 latency, throughput, DB connections dan error rate terhadap baseline). Target awal usulan p95 overhead autentikasi ≤ 50 ms pada beban representative di jaringan internal; putuskan target final setelah P1 dan ukur dengan cache cookie disabled. Ambang harus ditetapkan sebelum production cutover.
- [ ] Security review kedua portal dan library advisories; selesaikan temuan high sebelum go-live. Verifikasi snapshot ACL dan role/branch scoping serta maker-checker pada alur finansial.
- [ ] Rehearsal Zakat staging. Backup, freeze writer credential, copy/migrate final, verifikasi counts/mapping, beralih ke Better Auth, revoke cookie lama, login ulang, smoke test. Jika gagal, rollback sesuai prosedur di bawah.
- [ ] Ulangi proses secara independen untuk Wakaf setelah Zakat stabil; jangan reuse seed, dataset atau secret lintas portal.

## 5. Cutover dan rollback

| Langkah | Exit criteria |
|---|---|
| Prepare | Backup bisa direstore, inventory & mapping tervalidasi, migration SQL di review, endpoint callback siap |
| Freeze | Penulisan password/provider account legacy dihentikan, akses admin perubahan credential dibatasi sementara |
| Cutover | Import delta final, checksum/count mapping dan uji hash sukses, ganti seluruh replica portal dengan auth authority baru, sesi legacy dicabut |
| Verify | Login password/Google, `/me`, tenant, akses menu/branch, admin reset, revoke, p95/error rate dan audit smoke lulus |
| Stabilize | Reconciliation tanpa orphan, log bersih, threshold diterima, writer credential legacy tetap mati |
| Rollback jika gagal | Hentikan writer baru, kembalikan credential yang berubah menggunakan prosedur versi/hash kompatibel atau paksa reset terkontrol, restore deployment lama, cabut semua sesi lagi; old cookies tidak direaktivasi |

Untuk rollback window, pilih freeze mutasi credential sementara atau strategi rekonsiliasi yang bisa mengembalikan hash baru ke otoritas lama secara aman. Jika algoritme baru tidak didukung FastAPI lama, belum ada rollback credential langsung; gunakan hash bcrypt kompatibel selama window atau force reset untuk akun terdampak setelah restore. Rencana ini harus diuji di staging. Tidak ada mode fallback autentikasi otomatis saat service gagal.

## 6. Risiko effort dan keputusan terbuka

| Risiko / keputusan | Dampak pada effort | Validasi |
|---|---|---|
| Akun operator tanpa email dan batas username plugin | Bisa memerlukan cleansing, alias internal atau provisioning manual | P1/P3 inventaris dan dry-run |
| Bcrypt lama, format hash dan kebijakan password | Kegagalan login atau rollback hash incompatible | P1 test vector, staging password reset |
| Google email linking/subject dan callback | Potensi identity mismatch atau login gagal | P1 binding test, konfigurasi OAuth per portal |
| Status/role/membership perubahan lintas DB | Revocation dan retry dapat lebih kompleks | P2/P5 failure injection serta konsistensi lifecycle |
| MFA Google/password coverage | Custom assurance/step-up jika plugin tidak mencakup kebutuhan | P1/P9 test semua metode, recovery |
| Latency DB/session validation setiap request | Perlu optimasi pooling, cache identity yang aman, sizing service | P1/P8 benchmarking |
| Gap implementasi Wakaf dan role/branch convention | Tambahan porting test/adapter di luar asumsi reuse | P4/P8 parity inventory |

**Rekomendasi keputusan**: setujui P0 dan PoC P1 (6–10 PD total), lalu putuskan go/no-go. Jika PoC lulus, gunakan rentang 26–40 PD untuk core dua portal termasuk pekerjaan awal, dan 32–50 PD apabila MFA wajib serta UI perangkat masuk scope. Estimasi dihitung untuk arsitektur service terpisah dengan FastAPI BFF yang dipertahankan.


## 7. Alternatif effort adopsi IAM penuh

Jika tujuan migrasi mencakup penggantian registry user, tenant dan RBAC dengan Admin/Organization/Dynamic Access Control Better Auth, estimasi core pada §1 perlu ditambah pekerjaan konsolidasi di bawah. Admin plugin dapat mengurangi pekerjaan custom CRUD lifecycle yang sudah dianggarkan, tetapi pengalihan otoritas permission/role dan migrasi konsumen harus dilakukan menyeluruh. Rentang berikut adalah estimasi **tambahan bersih** awal terhadap opsi core (termasuk reuse plugin, perlu kalibrasi PoC).

| Pekerjaan tambahan (kedua portal) | PD min | PD maks |
|---|---:|---:|
| PoC plugin admin/organization, dynamic permission registry dan mapping multi-role | 2 | 3 |
| Migrasi user/tenant/member/role/permission, reconcile ID dan audit FK, cutover legacy writer | 3 | 5 |
| Adapter BFF/identity, CRUD role/tenant/user, role-menu editor/export, seed dan invalidasi cache | 2 | 4 |
| Regression RBAC lintas portal dan migration rehearsal tambahan | 1 | 2 |
| **Tambahan bersih** | **8** | **14** |

| Estimasi alternatif | PD min | PD maks |
|---|---:|---:|
| Core + konsolidasi IAM | 34 | 54 |
| Core + konsolidasi IAM + MFA/UI perangkat | 40 | 64 |

Jika konsolidasi dipilih, PoC menjadi 5–8 PD (di luar remediasi P0) dan menguji kemampuan organisasi, role dinamis, resource registry, assignment multi-role, revocation/reconciliation dan permission parity. Tidak mengubah pengelolaan data cabang, limit transaksi, maker-checker atau identitas pelaku di business DB. Keputusan implementasi final menunggu hasil PoC dengan matriks izin aktual dan kebijakan produk.
