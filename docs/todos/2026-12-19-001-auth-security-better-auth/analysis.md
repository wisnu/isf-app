# Analisis keamanan autentikasi dan kelayakan Better Auth

> **Keputusan 2026-12-20:** opsi 0 (hardening FastAPI) diterima. Rancangan dan estimasi Better Auth di bawah disimpan sebagai referensi alternatif yang ditunda. Lihat [ADR-0006](../../adr/0006-auth-hardening-fastapi.md) dan [rencana aktif](../2026-12-20-001-auth-hardening/plan.md).

**Tanggal audit**: 2026-12-19
**Baseline**: branch `dev`, commit `4dccd686`
**Cakupan**: modul autentikasi, sesi, tenant, identity, admin user/role, integrasi frontend dan konfigurasi deployment pada portal Zakat dan Wakaf.
**Metode**: static review jalur login → validasi sesi → gate menu, perbandingan kode kedua portal, checklist C/A10/E/F dari `nuwis-skill-security-review`, serta dokumentasi resmi Better Auth. Tidak dilakukan pengujian aktif, inspeksi database atau konfigurasi efektif server, maupun pemindaian CVE dependensi repo. Nomor baris mengacu pada baseline audit.

## 1. Ringkasan keputusan

**HASIL: FINDINGS — 1 HIGH (bersyarat deployment), 2 MEDIUM.**

Fondasi autentikasi sudah baik dan perbaikan audit 4 Desember terlihat di kode. Status keamanan production belum dapat dinyatakan PASS. Keanggotaan tenant masih dapat berlaku setelah dicabut, status identity bisnis belum diperiksa secara konsisten, dan konfigurasi development membuka BFF dengan secret yang dapat diprediksi bila fallback digunakan. Ada pula risiko lanjutan pada pemetaan identitas SSO dan pengelolaan sesi.

Better Auth **layak secara teknis** untuk memperkuat autentikasi, terutama penyimpanan sesi server-side, pengelolaan perangkat, MFA dan pemeliharaan protokol login. Integrasi memerlukan service TypeScript/Node.js karena BFF dan API saat ini berbasis Python. Rekomendasi adalah memperbaiki temuan segera, kemudian PoC Better Auth sebagai service privat per portal, dengan FastAPI tetap sebagai BFF dan penegak otorisasi bisnis. Keputusan implementasi dan pemilihan versi menunggu hasil PoC.

## 2. Arsitektur saat ini

```mermaid
flowchart TD
    V[Vue SPA] -->|Cookie isf_session + header CSRF| B[FastAPI BFF]
    B -->|bcrypt, session_version, membership, menu| A[(isf_auth_zakat / isf_auth_wakaf)]
    B -->|OAuth code + PKCE| G[Google]
    B -->|X-Internal-Token| P[api-python / report-api]
    P --> D[(mziss_laz / mziss_wakaf)]
    P -->|identity: role, branch| B
```

Password login menggunakan username uppercase/trim dan hash bcrypt. Google login menggunakan subject provider, email terverifikasi, whitelist, dan profil enterprise. BFF menyusun sesi dengan `user_id` auth, `identity_key`, `active_tenant_id`, `roles`, `branches`, `primary_branch`, `branch_access`, `sv`, `iat` dan `last_seen`. Starlette menandatangani cookie sesi, sementara data sesi dapat dibaca pemegang cookie. Menu dibaca dari auth DB dan hak cabang/identitas diterapkan melalui `require_menu`, `require_any_menu` dan `services/session_ctx.py`.

Auth DB terpisah per portal. `enterprise.userapp`, `enterprise.listperanuser`, `enterprise.listcabangdiizinkan`, `isf_auth.role_menu_permission`, dan limit transaksi tetap menentukan otorisasi. Identitas pelaku transaksi harus dipertahankan sesuai kontrak modul downstream.

## 3. Kontrol yang sudah ada

| Kontrol | Hasil pembacaan kode | Bukti (path relatif dari BFF kecuali disebutkan) |
|---|---|---|
| C1 Hash password | bcrypt, dummy hash untuk username yang tidak ditemukan, respons login generik | `app/services/auth_providers/password.py:9–46` |
| C2 Sesi setelah login | State lama dibersihkan; role dan branch berasal dari profil server | `app/services/auth.py:254–278` (Zakat), `212–236` (Wakaf) |
| C2 Lifecycle | Batas absolut 8 jam dan idle 30 menit, status auth dan versi sesi diperiksa setiap request melalui gate | `app/shared/config.py:24–29`, `app/services/auth.py:320–356` (Zakat), `278–314` (Wakaf) |
| C3/C7 Admin | Guard perubahan akun sendiri, role ADM, audit metadata dan revoke saat mutasi user | `app/modules/appadmin/admin.py:285–391, 447–645` |
| C6 Membership login | Password dan Google menolak akun tanpa membership sebelum sesi dibuat | `app/modules/core/auth.py:87–98`, `app/modules/core/auth_google.py:226–253` (Zakat, Wakaf +4 baris pada callback) |
| C8 Revoke | Logout menaikkan session_version; perubahan password juga mencabut sesi | `app/modules/core/auth.py:179–205, 298–309` |
| C9 OAuth | State acak, PKCE S256, verifikasi signature RS256, audience/issuer/expiry, verified email dan validasi redirect lokal | `app/services/auth_providers/google.py:19–117`, `app/modules/core/auth_google.py:33–181` |
| A10 CSRF/CORS | Mutasi API wajib header khusus; origin eksplisit, cookie SameSite=Lax dan Secure ketika production | `app/shared/csrf.py:21–54`, `app/main.py:194–213` (Zakat), `app/main.py:87–106` (Wakaf) |
| Brute force | Counter PostgreSQL lintas worker per akun/IP (5) dan akun global (20), window 15 menit | `app/modules/core/login_rate_limit.py:42–93` |
| C5 Internal auth | Validasi token antar-service dengan `hmac.compare_digest` | Kedua portal `api-python/app/shared/internal_auth.py:64` dan `report-api/app/shared/internal_auth.py:64` |
| F3/F6 Error | Handler validasi membuang input mentah dan respons internal error generik | `app/shared/errors.py:82–135` |
| E5/E6 Production Zakat | Compose production dan EasyPanel mewajibkan secret/token; seed hanya flag eksplisit pada non-production | `docker-compose.zakat.prod.yml:62–78`, `infra/docker-compose.zakat.easypanel.yml:23–37`, BFF `app/main.py:155–171` |

## 4. Temuan keamanan

### H1 — Secret development dapat digunakan untuk pemalsuan sesi jika BFF terjangkau jaringan

- **Severity** HIGH, **confidence** 10/10 untuk jalur kode dengan syarat konfigurasi di bawah; **checklist** E5/C2.
- **Portal** keduanya. `infra/docker-compose.zakat.yml:99–118` dan `infra/docker-compose.wakaf.yml:94–113` mengaktifkan development, memakai fallback secret yang ada di source, serta publish port BFF tanpa bind loopback. `app/main.py:147–159,197–204` (Zakat), `42–53,90–97` (Wakaf) hanya menolak secret lemah ketika production.
- **Skenario** jika stack ini berjalan dengan fallback dan dapat dijangkau pengguna jaringan, penyerang yang mengetahui ID akun aktif serta versi sesinya dapat menandatangani cookie sesi sendiri. `current_user_id_or_401` menerima cookie dengan signature valid dan memeriksa status/versi; role di-refresh melalui identity. Penyerang dapat menyamar sebagai akun yang terdaftar. ID dan versi harus cocok, sehingga jangkauan aktual bergantung data dan deployment. Port yang dipublish perlu diperiksa terhadap firewall. Compose production Zakat sudah mempunyai guard yang lebih baik.
- **Perbaikan** wajibkan secret acak unik per portal di semua stack yang dapat diakses jaringan dan gunakan production mode serta HTTPS. Development lokal bind ke `127.0.0.1` atau jaringan terbatas, tanpa default secret yang dapat digunakan lintas instalasi. Rotasi bila fallback pernah digunakan pada stack bersama dan cabut sesi lama. Verifikasi deployment Wakaf secara khusus karena tidak ditemukan overlay production Wakaf dalam repo.

### M1 — Membership tenant hanya dicek ketika login/switch

- **Severity** MEDIUM, **confidence** 10/10, **checklist** C4/C6.
- **Portal** keduanya. `apps_zakat/bff-api/app/services/auth.py:320–356` dan `apps_wakaf/bff-api/app/services/auth.py:278–314` tidak membaca ulang `get_user_tenants` atau memvalidasi `active_tenant_id` setelah login. `app/modules/core/tenants.py:36–57` hanya memeriksa tenant yang diminta pada switch.
- **Skenario** pengguna login dengan membership valid dan role yang masih aktif. Administrator mencabut membership melalui DB/proses provisioning tanpa mengubah session_version. Pengguna masih dapat melewati `require_menu` bahkan setelah membership terakhir dihapus. Akses bertahan selama sesi valid. Pemisahan DB portal mengurangi dampak lintas portal, tetapi akses portal yang sudah dicabut tetap berlangsung.
- **Perbaikan** jadikan keanggotaan tenant aktif bagian dari validasi sesi, fail-closed jika hilang; setiap mutasi membership harus mencabut sesi secara konsisten. Refresh role/branch/menu terhadap tenant aktif jika kelak terdapat lebih dari satu tenant bisnis dalam satu portal.

### M2 — Status identity bisnis tidak ditegakkan oleh validasi profil

- **Severity** MEDIUM, **confidence** 9/10, **checklist** C3/C6.
- **Portal** keduanya. `apps_{zakat,wakaf}/api-python/app/modules/appadmin/identity/service.py:9–27,58–69` mengembalikan `status` inactive dengan role/menu tetap terisi. BFF `app/services/auth.py:234–246,286–317` (Zakat) dan `192–204,245–275` (Wakaf) mengambil role/cabang tanpa memeriksa status tersebut. Login password/Google juga membentuk sesi dari profil hasil lookup tanpa pemeriksaan status bisnis.
- **Skenario** akun dinonaktifkan di identity enterprise melalui perubahan langsung, migrasi atau sinkronisasi parsial, sedangkan auth DB masih berstatus active. Akun dapat login, atau mempertahankan haknya setelah cache profil refresh. Mutasi status normal melalui admin memperbarui kedua DB sehingga skenario membutuhkan ketidaksinkronan; kondisi ini harus ditangani oleh BFF.
- **Perbaikan** tolak profil selain active pada login dan refresh, clear session dan audit kategori kegagalan. Terapkan revokasi setelah perubahan status pada kedua DB dan uji kegagalan parsial. Tambahkan uji profil inactive dengan credential active di kedua jalur login.

## 5. Risiko desain dan hardening lanjutan

Poin berikut perlu ditangani dalam desain dan pengujian berikutnya, dengan dampak konkret bergantung kondisi akun, log, atau deployment.

| Prioritas | Area | Analisis / tindakan |
|---|---|---|
| P0 | Binding Google identity | `google.py:119–147` mencari akun dari `sub`, tetapi callback `auth_google.py:183–199,243–253` memakai email dari klaim terbaru untuk mengambil profil bisnis. Jika alamat akun Google diubah/reassign dan alamat baru merujuk profil enterprise lain, `user_id` auth dan hak bisnis dapat berbeda. Cache profil juga hanya ber-key `user_id`. Ikat `(issuer, sub)` ke satu identity enterprise kanonik yang diverifikasi; larang auto-link berdasarkan email saja tanpa proses yang membuktikan kepemilikan kedua identitas. Uji perubahan/reuse email, collision username dan login dua provider. JIT provisioning kini berjalan sebelum pemeriksaan tenant dan profil; pindahkan admission check sebelum pemberian akses/link permanen. Validasi `hd` bila kebijakan akses mensyaratkan managed Google Workspace. |
| P1 | Sesi | Cookie signed saat ini menyimpan atribut keamanan/identitas, tanpa ID sesi unik untuk revocation per perangkat. Logout mengakhiri semua sesi dan jika DB gagal logout tetap mengembalikan sukses (`auth.py:185–205`); cookie salinan masih berpotensi valid sampai timeout. Sesi server-side dengan revocation per perangkat, idle dan absolute expiry terpusat memperbaiki masalah ini. |
| P1 | MFA | Tidak ditemukan faktor kedua pada alur password/SSO saat ini. Untuk sistem keuangan, tetapkan MFA wajib bagi ADM, approver dan role dengan akses sensitif; uji setiap jalur login dan recovery agar kebijakan konsisten. |
| P1 | Admin dan izin | Guard ADM dan self-change sudah ada. Hak admin delegasi tetap perlu dibatasi agar user tidak bisa membuat/mengambil alih akun lain dengan role bisnis lebih tinggi dari mandatnya; `admin.py:447–475,542–565,594–621`. Pastikan policy role yang boleh diberikan/reset, step-up, audit status/role/branch serta invalidasi lintas worker. |
| P1 | Audit/log OAuth | Pastikan access log BFF/reverse proxy menyamarkan query `code` dan `state` callback. `auth_google.py:131–137` membatasi panjang provider error di audit tetapi masih menggunakan input error mentah. Hindari logging exception mentah pada boundary auth (`auth.py:196`, `shared/errors.py:121–130`). Konfirmasi efektivitas berdasarkan konfigurasi runtime. |
| P2 | Password | Minimum saat ini 8 karakter; bcrypt memiliki batas input byte. Tetapkan panjang dan kebijakan password yang konsisten untuk login, create, reset, change; dukung passphrase dan pemeriksaan password bocor sesuai kebijakan. Uji UTF-8 dan input panjang tanpa 500. |
| P2 | Cache | Cache menu cek version setiap 5 detik, fallback TTL 300 detik jika pemeriksaan gagal (`services/auth.py:17–69`). Untuk tindakan sensitif, evaluasi fail-closed ketika versi izin tidak dapat dipastikan. |

Tidak ditemukan bypass langsung pada konstruksi SQL auth yang diperiksa (parameter `$n`), validasi CSRF login, perbandingan internal token, atau pengecekan membership awal. Audit ini tidak mencakup seluruh route bisnis, IDOR transaksi, CVE dependensi terpasang, serta kerentanan frontend di luar modul login.

## 6. Better Auth — kecocokan dan batas integrasi

| Kebutuhan | Implementasi sekarang | Opsi Better Auth |
|---|---|---|
| Username/password | Bcrypt dan akun uppercase | Plugin username dan custom `hash`/`verify`; pertahankan normalisasi; kompatibilitas bcrypt diverifikasi dengan hash migrasi. |
| Google | OAuth provider buatan sendiri | Provider Google bawaan; kontrol admission/verified email dan binding subject tetap wajib. |
| Session | Cookie signed + version/TTL | Session DB dengan token opaque dan revokasi; nonaktifkan cookie cache agar pencabutan langsung. |
| MFA | Belum ada | Plugin 2FA (TOTP dan backup code); uji coverage Google SSO dan step-up, jangan mengasumsikan plugin otomatis menantang seluruh metode login. |
| Rate limiting | Per akun dan IP di PostgreSQL | Limiter library dengan storage bersama; pertahankan batas berbasis akun (panggilan server-side `auth.api` tidak terkena limiter client). |
| Tenant/menu/branch/limit/maker-checker | Domain enterprise dan auth DB | Admin dan Organization mendukung user management, tenant dan RBAC dinamis. Opsi core mempertahankan data RBAC existing; opsi konsolidasi IAM memigrasikan tenant/role/permission ke plugin dan mempertahankan gate BFF serta scope bisnis. Lihat alternatif di specs.md. |
| Audit | `isf_auth.audit_log` | Terus gunakan event audit aplikasi dengan ID kanonik dan correlation ID. |

Referensi resmi [username](https://better-auth.com/docs/plugins/username), [email/password](https://better-auth.com/docs/authentication/email-password), [session](https://better-auth.com/docs/concepts/session-management), [2FA](https://better-auth.com/docs/plugins/2fa), [rate limit](https://better-auth.com/docs/concepts/rate-limit).

### Alternatif arsitektur

| Opsi | Kelebihan | Kekurangan | Keputusan usulan |
|---|---|---|---|
| A. Hardening FastAPI saat ini | Perubahan kecil, satu bahasa, cepat remediasi | MFA, session device management dan OAuth perlu terus dipelihara sendiri | Kerjakan sekarang; tetap valid bila PoC gagal |
| B. Better Auth service privat per portal | Session DB, plugin auth, abstraksi OAuth, lifecycle konsisten | Tambahan runtime Node/TS, DB schema, latency validasi, migrasi akun, operasi service | **Direkomendasikan untuk PoC** |
| C. Satu service auth lintas portal | Login terpusat dan kemungkinan SSO antar portal | Blast radius dan kompleksitas tenant bertambah; perubahan isolasi DB dan domain | Evaluasi hanya setelah kebutuhan SSO lintas portal disepakati |

Better Auth menggunakan server JavaScript/TypeScript. Integrasi Express tersedia dan database PostgreSQL didukung. Pin versi stabil yang sudah dipatch dan audit advisories terhadap plugin yang dipakai; proyek ini juga memiliki riwayat isu keamanan account linking dan OAuth. [Express integration](https://better-auth.com/docs/integrations/express), [Database](https://better-auth.com/docs/concepts/database), [Security advisories](https://github.com/better-auth/better-auth/security/advisories).

## 7. Arsitektur target usulan (opsi B)

```mermaid
flowchart TD
    V[Vue SPA] -->|HTTPS same origin| B[FastAPI BFF per portal]
    B -->|Proxy auth allowlist / validasi token via kanal internal| N[Better Auth Node service per portal]
    N -->|Session, account, credential| A[(Auth DB portal, schema Better Auth)]
    N -->|Google OAuth| G[Google]
    B -->|Status, membership, menu| L[(isf_auth portal)]
    B -->|X-Internal-Token| P[api-python / report-api]
    P --> D[(Business DB portal)]
    P -->|Role, branch, identity| B
```

- BFF mempertahankan kontrak `/api/auth/login`, `/me`, `/logout`, `/change-password`, `/refresh-profile`, `/api/tenants/*` dan envelope API untuk Pinia. Endpoint OAuth/MFA baru di-proxy sesuai allowlist. Tidak membuka port Better Auth publik atau menerima identity/role dari header browser.
- Better Auth menjadi sumber kebenaran credential, sesi dan provider account. BFF memvalidasi sesi ke service privat untuk setiap request terproteksi, melakukan mapping ID kanonik → auth user/enterprise identity, cek status keduanya dan membership, lalu menyusun konteks request untuk `require_menu`/`session_ctx`. Context tidak menjadi sesi autentikasi independen yang bisa melewati revoke.
- Gunakan DB session, cookie host-only HttpOnly/Secure/SameSite=Lax, prefix/secret berbeda per portal, `trustedOrigins` eksplisit, proxy headers yang dipercaya, tanpa cookie cache. Proxy harus meneruskan beberapa `Set-Cookie` sebagai header terpisah dan membatasi redirect. Pertahankan CSRF BFF dan kontrol origin library. Terapkan absolute 8 jam dan idle 30 menit secara eksplisit dengan sesi server; default sliding expiry Better Auth perlu disesuaikan. [Session management](https://better-auth.com/docs/concepts/session-management), [Security](https://better-auth.com/docs/reference/security).
- Fail-closed pada kegagalan service auth (503), sesi revoked/expired (401) atau tenant/role dilarang (403 sesuai envelope). Public signup, implicit signup, auto-link, generic admin API, session-field update yang menerima atribut otorisasi, dan plugin tanpa kebutuhan harus diblokir. Gunakan provisioning administratif dan verified email. [Options](https://better-auth.com/docs/reference/options), [OAuth](https://better-auth.com/docs/concepts/oauth).

## 8. Migrasi data dan implementasi bertahap

| Data existing | Target usulan | Ketentuan |
|---|---|---|
| `isf_auth.users` | Better Auth user + mapping ID stabil | Pertahankan ID auth/enterprise dalam mapping unik per portal; status di domain tetap diverifikasi; inventaris akun tanpa email dan collision case-insensitive. Better Auth user membutuhkan email; gunakan strategi provisioning email terverifikasi atau alamat internal unik yang tidak bisa dipakai untuk login/recovery email sampai diverifikasi. |
| `user_credentials.password_hash` | Credential account | Salin hash bcrypt tanpa plaintext; custom verifier mengenali format lama. Tentukan rehash pada login sukses atau password change setelah kompatibilitas diuji; selebihnya reset terkontrol. |
| `user_provider_links` | Account provider Google | Migrasi `external_id` sebagai subject/account ID. Verifikasi collision, email dan identity binding; tidak perlu memindahkan token Google yang tidak digunakan. |
| `tenant_memberships`, role/menu/branch, audit | Existing domain tables | Pertahankan sumber data dan foreign key user ID; mapping harus tahan reset password atau perubahan email. |
| Cookie `isf_session` | Sesi Better Auth baru | Wajib login ulang ketika cutover; cabut cookie lama dan rotasi secret bila diperlukan. |

### Rencana usulan

1. **Fase 0 — remediasi sekarang**. Selesaikan H1, M1, M2 dan binding SSO. Tambahkan regression test untuk dua portal, pastikan deployment menggunakan konfigurasi yang benar. Tidak bergantung pada Better Auth.
2. **Fase 1 — PoC Zakat dev (estimasi 3–5 hari kerja)**. Node service privat + schema baru pada DB auth test, gunakan data sintetis. Uji username, bcrypt, OAuth Google, session validasi, revoke, MFA dan mapping identitas. Ukur latency request dan beban DB. Buat ADR setelah bukti PoC.
3. **Fase 2 — integrasi BFF dan admin (estimasi 1–2 minggu)**. Adapter auth, session context, kompatibilitas Pinia, admin create/reset/status/force-logout dan audit. Hindari dual writer credential; tetapkan pemilik setiap tabel dan koordinasi perubahan antar DB yang dapat di-retry. Review izin endpoint dan schema migration terversi.
4. **Fase 3 — staging dan cutover (estimasi 3–5 hari)**. Migrasi rehearsal, verifikasi row count, collision, mapping dan hash, test E2E serta backup/restore. Pilih maintenance window; hentikan penulisan credential lama, migrasi final, beralih satu otoritas login, revoke sesi lama. Lanjutkan Wakaf setelah hasil Zakat divalidasi dan parity test lulus.
5. **Rollback**. Simpan backup schema/data sebelum migrasi. Selama window rollback, bekukan atau catat perubahan credential/akun di target agar sinkronisasi aman. Kembalikan BFF dan otoritas credential hanya setelah konsistensi data diverifikasi; paksa login ulang. Jangan mengaktifkan dua sumber login independen atau menghidupkan kembali cookie lama yang telah dicabut.

Estimasi merupakan perkiraan rekayasa awal, bergantung inventaris akun dan tingkat kompatibilitas login/Google yang ditemukan saat PoC.

## 9. Kriteria penerimaan dan pengujian

- [ ] H1: secret fallback tidak dapat dipakai pada stack yang diakses jaringan; production menolak start dengan secret lemah; API internal tidak dapat dijangkau langsung dari browser.
- [ ] M1/M2: pencabutan membership, status auth atau status enterprise membuat sesi ditolak; uji partial failure dan cache multi-worker.
- [ ] Login username lama dengan bcrypt, termasuk case/whitespace, akun tanpa email, Unicode dan batas byte; invalid credential tetap respons generik dan rate limited.
- [ ] Google login dengan subject valid, state/PKCE, verified email, whitelist dan membership; perubahan/reuse email, subject collision, account linking tak sah, user disabled, redirect eksternal harus gagal sesuai policy.
- [ ] Sesi idle 30 menit dan maksimum 8 jam; revokasi langsung lintas worker; replay cookie setelah logout, reset password, force logout dan disable gagal; isolasi cookie dua portal berlaku walau host berdekatan.
- [ ] MFA role sensitif pada semua jalur (password, Google dan recovery); step-up untuk operasi admin sensitif; backup code sekali pakai, rate limit, audit tanpa secret.
- [ ] `/api/auth/me` tetap sesuai shape Pinia; tenant switch, menu/action, branch single/all, actor, limit transaksi dan maker-checker tetap bekerja. Uji role tanpa izin mendapat 403 dan user tanpa sesi mendapat 401.
- [ ] CSRF/origin, proxy header spoofing, multiple Set-Cookie, kegagalan auth service, DB failure, retry provisioning dan rollback diuji.
- [ ] Log/response tidak memuat password/hash, session token, Google code/token, secret MFA atau DSN; advisories dependency dan image runtime diperiksa pada versi yang dipin.

Test rujukan yang tersedia di repo (belum dijalankan pada audit ini): `tests/test_auth.py`, `test_auth_db.py`, `test_google_oauth.py`, `test_google_no_tenant.py`, `test_session_security.py`, `test_tenants.py`, `test_admin_privilege_guard.py`, `test_low_logout_revoke.py`, `test_low_change_password_limit.py` di BFF masing-masing portal, beserta test internal auth pada api-python/report-api. Tambahkan regression test yang mencakup temuan dan jalur migrasi di atas saat implementasi.

## 10. Kesimpulan

Lanjutkan hardening yang sudah ada tanpa menunggu penggantian engine autentikasi. Better Auth berpotensi mengurangi pekerjaan pemeliharaan sesi dan faktor kedua, tetapi keputusan production perlu bukti bahwa identity binding, revocation, isolasi portal, admin, dan otorisasi domain dipertahankan end-to-end. Mulai dari PoC per portal dan pertahankan opsi FastAPI yang sudah diperbaiki sebagai fallback arsitektur.

Spesifikasi teknis yang lebih terperinci dan estimasi terbaru tersedia di [specs.md](specs.md) dan [plan.md](plan.md). Estimasi pada plan menggantikan perkiraan fase awal di §8 untuk kebutuhan perencanaan dua portal.
