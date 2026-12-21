# Specs — Migrasi autentikasi ke Better Auth

> **Keputusan 2026-12-20:** opsi 0 (hardening FastAPI) diterima. Rancangan dan estimasi Better Auth di bawah disimpan sebagai referensi alternatif yang ditunda. Lihat [ADR-0006](../../adr/0006-auth-hardening-fastapi.md) dan [rencana aktif](../2026-12-20-001-auth-hardening/plan.md).

**Status**: usulan desain untuk PoC, belum diimplementasikan
**Portal**: Zakat dan Wakaf, deployment independen
**Domain**: `auth`, `tenants`, `appadmin.users`
**Referensi**: [audit keamanan dan kelayakan](analysis.md), [arsitektur aktual](../../reference/architecture/architecture.md), [RBAC](../../reference/architecture/rbac-permission-model.md), [estimasi dan rencana implementasi](plan.md).

## 1. Keputusan arsitektur yang diusulkan

Tambahkan service `auth-api` berbasis Node.js LTS, TypeScript, Express dan Better Auth. Buat satu implementasi bersama di `packages/auth-api/` dengan dua instance independen (`auth-api-zakat`, `auth-api-wakaf`). Setiap instance memakai database otentikasi, akun DB, konfigurasi Google, cookie dan secret portal masing-masing. BFF tetap menjadi satu-satunya API publik browser.

**Reuse isf-auth:** database PostgreSQL existing `isf_auth_zakat` dan `isf_auth_wakaf` tetap digunakan. Tidak diperlukan database fisik/logis tambahan; `better_auth` adalah schema tambahan di masing-masing database existing. Schema `isf_auth` tetap dibutuhkan untuk tenant, role-menu, status akun/mapping dan audit. Credential, provider account, serta session beralih ke tabel Better Auth; tabel lama credential/provider menjadi read-only pada cutover. Pada repo isf-app ini implementasi autentikasi existing berada di FastAPI BFF (bukan service `isf-auth` tersendiri dalam compose). Jika ternyata tersedia service isf-auth terpisah di luar repo ini, evaluasi terlebih dahulu apakah Better Auth dapat di-host di service tersebut sehingga tidak perlu menambah service auth lain. Estimasi penambahan Node service berlaku untuk topologi yang ditemukan di repo ini.

```mermaid
flowchart LR
    subgraph NOW[Arsitektur saat ini — per portal]
        V1[Vue] --> B1[FastAPI BFF<br/>Auth + session + RBAC]
        B1 --> A1[(Auth DB)]
        B1 --> G1[Google]
        B1 --> P1[api-python / report-api]
        P1 --> D1[(Business DB)]
    end
    subgraph TARGET[Arsitektur target — per portal]
        V2[Vue] --> B2[FastAPI BFF<br/>Gateway + RBAC]
        B2 -->|API privat| N[Node auth-api<br/>Better Auth]
        N --> G2[Google]
        N --> A2[(Auth DB<br/>better_auth schema)]
        B2 --> A3[(Auth DB<br/>isf_auth schema)]
        A3 -. satu database .- A2
        B2 -->|Internal token| P2[api-python / report-api]
        P2 --> D2[(Business DB)]
    end
```

| Komponen per portal | Saat ini | Target |
|---|---|---|
| web-vue | Login, state Pinia, menu | Kontrak lama + UI MFA/perangkat jika diaktifkan |
| bff-api | AuthN, signed cookie, RBAC, proxy | Validasi sesi Better Auth, request auth context, RBAC, proxy, kompatibilitas API |
| auth-api | — | Node/TS: credential, OAuth, session, MFA, lifecycle akun |
| api-python | Identity bisnis, CRUD admin, sebagian penulisan credential | Identity bisnis, CRUD admin domain, koordinasi lifecycle; credential dimutasi melalui auth-api |
| report-api | Reporting | Kontrak actor/scope tetap |
| PostgreSQL auth | `isf_auth_*`, schema `isf_auth` | Schema existing + `better_auth` dan metadata integrasi, database tetap terpisah per portal |
| Deployment | 4 service/portal | 5 service/portal, total 10 untuk dua portal |

Tidak membutuhkan Redis pada fase awal. PostgreSQL dipakai untuk session, rate limit bersama dan koordinasi lifecycle. Node hanya menambah satu hop pada request terproteksi. Gunakan koneksi HTTP persisten dan validasi satu kali per request BFF. Target performa dijabarkan di plan.

### Alternatif — adopsi Admin, Organization dan Dynamic Access Control

Better Auth juga mempunyai [Admin plugin](https://better-auth.com/docs/plugins/admin) untuk create/list/update user, reset password, ban/unban, pengaturan role dan revocation session. [Organization plugin](https://better-auth.com/docs/plugins/organization) menyediakan organization, membership, active organization, invitation, team, custom permission dan dynamic role per organization yang tersimpan dalam `organizationRole`. Dengan demikian, scope B dapat diperluas menjadi penggantian sebagian besar IAM existing dalam database yang sama.

| Data/kontrol existing | Target jika plugin diadopsi penuh |
|---|---|
| `isf_auth.users` | Better Auth `user` + binding ID enterprise/audit; migrasikan ID lama jika kompatibel, retire registry duplikat setelah seluruh FK/consumer dialihkan |
| `user_credentials`, `user_provider_links` | Better Auth `account` |
| `tenants`, `tenant_memberships` | Better Auth `organization`, `member`; default tenant dan active organization dipetakan per sesi |
| `enterprise.peran`, `enterprise.listperanuser`, `isf_auth.role_menu_permission` | Dynamic organization roles/permissions dan member role, dengan role ID legacy dipertahankan. Migrasikan pembacaan profil identity, CRUD role/user, editor/export matriks permission dan seed; nonaktifkan writer legacy setelah cutover. |
| `isf_auth.menu` | Katalog UI (label, hierarchy, urutan, route, status), tetap di aplikasi |
| `enterprise.userapp`, branch, limit, mapping karyawan, maker-checker | Tetap di business DB; data scope dan otorisasi transaksi ditegakkan FastAPI/API Python |
| `isf_auth.audit_log` | Tetap menjadi audit bisnis dan metadata siklus akun |

```mermaid
flowchart TD
    V[Vue] --> B[FastAPI BFF]
    B -->|Session dan permission per organization| A[Better Auth Admin + Organization]
    A --> DB[(Existing isf_auth DB: user/account/session/organization/member/organizationRole)]
    B -->|Menu metadata dan audit| DB
    B -->|Actor, branch, limit dan transaksi| P[api-python / report-api]
    P --> D[(Business DB)]
```

Gunakan satu organization per tenant existing, dengan ID/slug yang dipetakan secara stabil. Zakat dan Wakaf tetap mempunyai instance dan DB terpisah. Model action existing `view`, `tambah`, `edit`, `hapus`, `detail` dapat digunakan sebagai actions pada resource `menu_key` di access control. Dynamic access control tetap membutuhkan daftar resource/action yang didefinisikan server; validasi bagaimana katalog menu dan deployment fitur baru memperbarui daftar resource tersebut. Pertahankan dependency action terhadap `view`, role inactive, larangan self-escalation serta pembatasan grant/revoke ADM. `require_menu()` tetap menjadi gate request di BFF, dengan permission yang dibaca dari Better Auth secara server-side dalam organization aktif. Menu registry/presentation dan rule cabang, approval amount, maker/checker masih merupakan domain aplikasi. Jangan menggunakan organization team sebagai substitusi scope cabang tanpa desain dan pengujian object-level access.

Admin plugin dapat mengurangi custom lifecycle code dalam auth-api. Batasi operasinya melalui wrapper BFF yang memverifikasi izin actor, target dan scope; disable akses publik terhadap impersonation, remove-user, set-role, create-organization/invitation dan signup yang tidak sesuai kebijakan. Admin role global Better Auth membedakan hak pengelolaan akun, sedangkan role organization menentukan hak bisnis per tenant. Uji multiple role membership, status user/role, tenant revoke, role-menu edit, profile refresh, ekspor matriks serta seluruh caller/seed yang bergantung pada kode role legacy. Kedua tabel role existing tidak boleh menjadi sumber izin independen berdampingan dengan dynamic role target.

**Keputusan usulan**: masukkan Admin/Organization/Dynamic Access Control ke PoC untuk membandingkan reuse fitur library dengan migrasi domain RBAC. Opsi adopsi penuh cocok jika tujuan proyek mencakup konsolidasi user, tenant dan RBAC; rancangan utama di bawah merupakan opsi migrasi core berisiko lebih rendah. Estimasi kedua opsi tersedia di [plan.md](plan.md#7-alternatif-effort-adopsi-iam-penuh).

## 2. Struktur source dan dampak file

```text
packages/auth-api/                     # baru, satu source untuk kedua portal
  package.json + lockfile
  tsconfig.json
  Dockerfile
  src/
    server.ts                          # Express, health/ready, auth handler
    config.ts                          # schema env dan guard production
    auth.ts                            # Better Auth config dan plugin
    admission.ts                       # identity binding dan syarat login
    sessions.ts                        # idle/absolute expiry, tenant, revocation
    credentials.ts                     # bcrypt legacy, password hash/verify
    internal-routes.ts                 # validate/provision/reset/revoke
    audit.ts                           # metadata event, correlation ID
  tests/
apps_{zakat,wakaf}/bff-api/app/
  main.py                              # lifecycle client, ganti SessionMiddleware
  services/better_auth_client.py        # baru, adapter privat + timeout
  services/auth.py                     # current_user_id_or_401, require_menu
  services/session_ctx.py              # actor dan scope dari request auth context
  modules/core/auth.py                 # login, me, logout, refresh, change
  modules/core/auth_google.py          # proxy start/callback dan admission
  modules/core/tenants.py              # tenant aktif server-side
  modules/appadmin/admin.py            # admin guards dan lifecycle
apps_{zakat,wakaf}/api-python/app/modules/appadmin/
  identity/                            # cek status + canonical profile
  user/                                # hilangkan penulisan credential langsung
apps_{zakat,wakaf}/web-vue/src/
  app/stores/auth.store.ts              # pertahankan envelope, dukung challenge
  app/views/LoginView.vue
  app/views/profile/PasswordView.vue
  shared/api/client.ts
  modules/appadmin/components/users/
infra/db/migrations/isf_auth/           # SQL schema, mapping, migration terpisah per portal
infra/docker-compose.{zakat,wakaf}.yml
infra/docker-compose.zakat.easypanel.yml
docker-compose.zakat.prod.yml
```

Nama file baru merupakan rancangan. `rg -l 'request\.session' apps_{portal}/bff-api/app` pada baseline menemukan 34 file aplikasi Zakat dan 9 Wakaf, termasuk auth helper/core. Seluruh konsumen harus diinventarisasi, termasuk test yang mengisi `scope["session"]` langsung. Target akhir memakai `request.state.auth_context` yang dibentuk server, dengan helper `session_user_id`, `resolve_branch`, `branch_scope`, `apply_session` tetap menjadi API domain. Migrasikan direct reads pada finance, fundraising, distribution, GA/HR, dashboard dan admin. Tidak perlu mengganti kontrak business API atau struktur database transaksi. Jangan mengganti ID pelaku downstream dengan ID baru Better Auth.

## 3. Kontrak otentikasi dan request context

### 3.1 Login password / Google

```mermaid
sequenceDiagram
    participant U as Vue SPA
    participant B as FastAPI BFF
    participant N as Auth API
    participant A as PostgreSQL auth
    participant P as Identity API
    U->>B: POST /api/auth/login (username, password)
    B->>B: CSRF dan per-account rate limit
    B->>N: sign-in / trusted internal channel
    N->>A: Verify migrated account + mapping
    N->>P: Check canonical identity (active)
    N->>A: Check active auth user + tenant membership
    alt MFA diperlukan
        N-->>B: Challenge + temporary cookie
        B-->>U: MFA_REQUIRED
        U->>B: Verify factor
        B->>N: Verify challenge + recheck admission
    end
    N->>A: Create server-side session
    N-->>B: Set-Cookie + identity reference
    B->>B: Resolve role/menu/branch/tenant
    B-->>U: Existing login response + Set-Cookie
```

Google start dan callback tetap lewat BFF, diteruskan hanya ke handler auth yang dibutuhkan pada URL publik yang dikonfigurasi. Terapkan verified email, domain/email allowlist dan binding `(issuer, sub)` terhadap ID akun yang sudah diprovision. Default signup maupun linking otomatis dinonaktifkan. Gunakan endpoint callback Better Auth sesuai konfigurasi `basePath`. Bila path berpindah, daftarkan callback baru di Google Console sebelum cutover; path existing dapat diarahkan secara terkontrol selama transisi. Cookie sesi final hanya dikirim jika admission dan kebijakan MFA terpenuhi. Jika library membentuk candidate session lebih dulu, wrapper wajib tidak meneruskan cookie dan mencabut sesi pada penolakan. Uji semantik hook database pada versi yang dipin.

### 3.2 Setiap request bisnis

```mermaid
sequenceDiagram
    participant U as Vue SPA
    participant B as FastAPI BFF
    participant N as Better Auth
    participant A as PostgreSQL auth
    participant P as api-python
    U->>B: Cookie + header CSRF untuk mutasi
    B->>N: POST /internal/session/validate
    N->>A: Validate token, expiry, revocation, session context
    N-->>B: Session ID, auth user ID, tenant, assurance
    B->>A: Verify status, mapping, membership, menu
    B->>P: Fetch canonical profile jika cache expired
    B->>B: Check identity status, require_menu, branch_scope
    B->>P: Business request dengan actor/scope server
    P-->>B: Business response
    B-->>U: Envelope existing
```

`AuthContext` dalam memori request memuat `session_id`, `user_id` (ID auth existing), `identity_key` (ID enterprise kanonik), `active_tenant_id`, `roles`, `branches`, `primary_branch`, `branch_access`, `assurance`. Id Better Auth dipakai secara internal untuk lookup, bukan sebagai actor transaksi. Validation response tidak menyertakan token, hash, OAuth credential, atau secret MFA. Cache profile key adalah `(portal, canonical identity, tenant)` dan expiry maksimum awal 60 detik. Status auth/membership divalidasi setiap request; perubahan status/role/branch melalui admin harus menyebabkan revocation sebelum perubahan akses berlaku atau memblokir pengguna sampai sinkronisasi selesai. Pemeriksaan status identity juga harus fail-closed ketika profil inactive; untuk pencabutan segera dan perubahan eksternal, gunakan pemeriksaan status langsung atau invalidasi versi lintas worker. Uji kebijakan ini pada PoC.

### 3.3 Endpoint publik BFF

| Endpoint | Perubahan semantik |
|---|---|
| `GET /api/auth/providers` | Tetap `{password, google}`; bila MFA tersedia tambahkan capability sesuai kebutuhan UI |
| `POST /api/auth/login` | Payload username/password tetap. Respons sukses tetap `{user, active_tenant_id}` dalam envelope `ok`; jika MFA wajib, response challenge terdokumentasi, state Pinia belum authenticated |
| `GET /api/auth/google/start` | Inisiasi OAuth melalui auth-api, redirect lokal |
| `GET /api/auth/google/callback` | Callback kompatibilitas atau alias selama transisi; callback library diproxy eksplisit jika berbeda |
| `GET /api/auth/me` | Bentuk user existing, sesi divalidasi ke auth-api |
| `POST /api/auth/logout` | Cabut semua sesi seperti kebijakan existing; cabut cookie. Jika revoke gagal, tampilkan kegagalan dan audit, jangan laporkan sukses revocation |
| `POST /api/auth/change-password` | Periksa password lama, rate limit, mutasi credential dan revoke semua sesi secara atomik |
| `POST /api/auth/refresh-profile` | Invalidate cache profil dan refresh authorization |
| `GET /api/tenants`, `POST /api/tenants/switch` | Validate membership, simpan tenant aktif per session di server |
| `GET /api/auth/sessions`, `POST /api/auth/sessions/revoke` (opsional UI perangkat) | Tampilkan metadata milik user, revoke satu sesi berdasarkan ID, tanpa memaparkan token |
| `POST /api/auth/mfa/enroll`, `/verify`, `/disable`, `/recovery` (tahap MFA) | Wrapper endpoint plugin yang diizinkan; step-up untuk perubahan faktor, audit dan pemulihan terkontrol |
| `/api/appadmin/users/*` | Path dan izin existing; lifecycle account/reset/status/force-logout dikoordinasikan ke auth-api |

### 3.4 Endpoint privat auth-api (usulan)

| Endpoint | Pemanggil | Input / output |
|---|---|---|
| `POST /internal/session/validate` | BFF | Cookie terpilih + correlation ID; output session ID, mapped user ID, tenant, assurance dan status |
| `POST /internal/session/switch-tenant` | BFF | Cookie + tenant yang diminta; auth-api validasi membership dan persist |
| `POST /internal/users/provision` | BFF admin | Canonical identity, credential initial, idempotency key |
| `POST /internal/users/reset-password` | BFF admin | Target auth ID, credential baru, actor context, idempotency key |
| `POST /internal/users/revoke-sessions` | BFF admin / lifecycle | Target auth ID, alasan, audit correlation |
| `GET /health`, `GET /ready` | Orchestrator | Liveness / kesiapan database dan migrasi schema, tanpa informasi sensitif |

Endpoint privat dijaga oleh secret service-to-service khusus portal dengan perbandingan konstan, jaringan privat, dan allowlist caller. BFF wajib menegakkan izin admin sebelum memanggilnya. Service internal tidak menerima user ID dari browser sebagai bukti autentikasi. Untuk admission, auth-api dapat membaca membership dan user lewat DB role read-only, serta memanggil endpoint identity API dengan token internal yang terpisah/berscope atau adapter BFF khusus. Pilihan final ditentukan PoC; hubungan ini tidak memanggil kembali validasi session BFF sehingga terhindar dari loop request. Handler OAuth/password library menggunakan base URL publik tetap dan forwarding header/cookie yang dibatasi. Browser tidak diberi catch-all proxy ke Better Auth.

## 4. Model data dan kepemilikan

```mermaid
erDiagram
    ISF_USER ||--o| IDENTITY_BINDING : maps
    AUTH_USER ||--|| IDENTITY_BINDING : maps
    ENTERPRISE_USER ||--o| IDENTITY_BINDING : maps
    AUTH_USER ||--o{ ACCOUNT : authenticates
    AUTH_USER ||--o{ SESSION : has
    SESSION ||--|| SESSION_CONTEXT : extends
    ISF_USER ||--o{ TENANT_MEMBERSHIP : grants
    ENTERPRISE_USER ||--o{ ENTERPRISE_ROLE : grants
```

| Lokasi | Tabel / model | Pemilik tulis |
|---|---|---|
| `better_auth` schema | `user`, `account`, `session`, `verification`, tambahan plugin username/MFA/rate limit | auth-api / Better Auth adapter |
| `better_auth` schema | `identity_binding` (proposed) berisi `better_auth_user_id`, `isf_auth_user_id`, `enterprise_user_id`, mapping unik | auth-api provisioning; FK auth DB jika memungkinkan; enterprise key diverifikasi antar DB |
| `better_auth` schema | `session_context` (proposed) atau custom field session server-only: session ID, active tenant, issued_at, last_seen_at, assurance | auth-api; ikut dibersihkan/dicabut bersama session |
| `isf_auth` schema | `users` (status, ID, display), `tenants`, `tenant_memberships`, `role_menu_permission`, `audit_log`, `menu_cache_version` | Layer admin/domain dan audit existing sesuai tanggung jawab |
| Business DB | `enterprise.userapp`, role, branch, limit, mapping karyawan, journal/transaction | api-python existing |
| `isf_auth` schema legacy | `user_credentials`, `user_provider_links`, `session_version` | Read-only untuk migrasi/rollback terbatas; writer credential dinonaktifkan ketika cutover; version boleh dipertahankan untuk invalidasi akses domain bila diperlukan |

DDL Better Auth dihasilkan berdasarkan versi/library/plugin yang dipin, direview dan disimpan sebagai SQL migration terversi. Konfirmasi dukungan custom schema melalui konfigurasi adapter PostgreSQL/search_path, least privilege DB role dan cross-schema FK. Hindari menjalankan generator DDL pada production saat service start. Tidak perlu mengganti ID lama maupun FK audit/membership. Karena `enterprise.userapp` ada di database terpisah, admission memverifikasi identitas lewat API; tidak ada FK PostgreSQL lintas database.

Inventory wajib membedakan username yang benar-benar email vs username operator, credential hash valid, akun provider-only, status inactive, membership kosong, duplicate email/username dan data JIT orphan. Untuk akun tanpa email, pilih alamat internal unik non-deliverable yang tidak dapat dipakai login email, reset atau implicit linking, atau lakukan provisioning email terverifikasi sesuai kebijakan. Uji plugin username dan validasi email/charset/length pada PoC. Simpan bentuk username legacy yang dibutuhkan identity API dan normalisasi login case-insensitive. Gunakan custom verifier bcrypt untuk hash lama dan satu algoritme hash baru yang dipilih; zero plaintext migration. Rehash pada perubahan password atau proses rehash-at-login yang sudah diverifikasi kompatibel, bukan modifikasi langsung hash tanpa password.

### Lifecycle admin dan konsistensi

Saat ini `api-python/app/modules/appadmin/user/service.py` di kedua portal menulis `user_credentials`. Pada target, create user membentuk domain identity dan membership, lalu auth-api membuat akun/binding credential secara idempoten. Akses disabled/pending sampai semua bagian sukses. API admin hanya mengembalikan sukses jika provisioning lengkap; retry merekonsiliasi record berdasarkan ID kanonik. Reset password hanya auth-api yang menulis account credential dan mencabut sesi. Update role/branch/status/tenant melakukan invalidasi sebelum/bersamaan dengan perubahan serta verifikasi status setiap request. Untuk partial failure di dua DB, simpan status operasi dan proses retry/reconciliation, hindari transaksi lintas DB yang diasumsikan atomik. Audit lifecycle dengan actor ID existing, target ID, event, correlation ID dan hasil; jangan simpan password/hash/token.

## 5. Keamanan sesi dan konfigurasi

- Gunakan database-backed session dan nonaktifkan `session.cookieCache`. Token signed opaque Better Auth menjadi cookie satu-satunya otoritas sesi; token tidak dibaca JavaScript. Pertahankan cookie host-only, HttpOnly, Secure dan SameSite=Lax. Cookie name/prefix berbeda untuk setiap portal, termasuk ketika local dev berada pada host yang sama dan hanya berbeda port.
- Atur TTL maksimum 8 jam tanpa sliding renewal yang bisa memperpanjang melewati batas absolut; cek idle 30 menit menggunakan timestamp aktivitas server-side, bukan timestamp dari browser. Validasi server dilakukan tiap request terproteksi. Pembaruan idle atomik/monotonik dengan penghormatan revocation/expiry; jangan menghidupkan kembali row yang sudah dihapus. PoC mengukur beban write timestamp dan membuktikan expiry di seluruh replica. [Session management](https://better-auth.com/docs/concepts/session-management).
- Terapkan `trustedOrigins` dan `baseURL` eksplisit per portal, disable signup dan auto-link, gunakan Google allowlist dan subject binding, nonaktifkan login email publik/recovery jika alamat belum diverifikasi. Public endpoints di-proxy allowlist exact method/path; token/header internal dari client dibuang. Forward hanya origin, cookie, content-type, user-agent dan verified client IP yang diperlukan, serta correlation ID. Preserve `Set-Cookie` multiple header, jangan auto-follow redirect dari auth-api, validasi tujuan redirect. [Options](https://better-auth.com/docs/reference/options), [Express](https://better-auth.com/docs/integrations/express).
- Pertahankan bcrypt verification untuk migrasi, rate limit existing per account/IP + akun global di PostgreSQL, tambahkan endpoint/IP dan MFA limiter sesuai kebutuhan. Server-side `auth.api` tidak menerima limiter browser secara otomatis. [Username plugin](https://better-auth.com/docs/plugins/username), [Rate limiting](https://better-auth.com/docs/concepts/rate-limit).
- MFA TOTP dan recovery code dalam fase tersendiri. Kebijakan approver/ADM harus dicek untuk password maupun Google. Plugin 2FA tidak boleh diasumsikan otomatis menegakkan MFA untuk seluruh metode login. Untuk MFA wajib, verifikasi assurance sebelum akses domain dan desain step-up per aksi sensitif; pemulihan admin membutuhkan audit dan pembatasan akses. [2FA](https://better-auth.com/docs/plugins/2fa).
- Gate menu existing tetap `require_menu`/`require_any_menu` dengan action yang sesuai, `resolve_branch` dan `branch_scope` tetap berlaku pada semua operasi bisnis. Identitas pelaku berasal dari server. Maker-checker, entity approval limit, export scope/PII dan actor tetap diuji regression sesuai kebijakan existing. Tidak menambah menu bisnis; halaman keamanan akun bersifat personal, endpoint admin tetap memakai menu `appadmin.users` dan action existing plus guard role.

## 6. Deployment dan operasi

| Konfigurasi | Target per portal |
|---|---|
| `AUTH_API_BASE_URL` | `http://auth-api:3000` pada network privat compose, tanpa port publish ke host |
| `BETTER_AUTH_URL` | HTTPS URL publik portal yang diproxy BFF (eksplisit) |
| `BETTER_AUTH_SECRET` | Secret acak unik per portal/environment, dikelola secret manager/EasyPanel |
| `AUTH_SERVICE_TOKEN` | Token khusus BFF → auth-api, required di production; terpisah dari token API bisnis |
| `AUTH_DATABASE_URL` | Existing auth PostgreSQL per portal, DB user dengan izin minimum terhadap schema |
| `GOOGLE_*`, `TRUSTED_ORIGINS` | Pindah pemilik konfigurasi Google ke auth-api, origin whitelist eksplisit |
| `SESSION_*`, `LOGIN_RATE_LIMIT_*` | Nilai lama dipertahankan dalam konfigurasi baru dan divalidasi |

Gunakan container image build dari source bersama, dua instance terisolasi. Tambahkan CI build/test/lockfile audit/security advisory, readiness setelah migration, healthcheck, restart policy dan monitoring latency/error rate serta login/revoke/MFA failure teragregasi tanpa PII. Sesuaikan stack local dan produksi Zakat; siapkan overlay produksi Wakaf bila deployment Wakaf belum mempunyai konfigurasi ekuivalen di repo. Jangan publish Node secara langsung melalui EasyPanel. Secret nyata dan perubahan deployment hanya di lingkungan yang diotorisasi kemudian.

## 7. Kriteria penerimaan desain

- BFF dapat memvalidasi sesi dengan auth-api tanpa menulis credential maupun menerima session yang tidak terikat identity dan tenant.
- Kedua portal lulus regression terhadap akses role-menu, branch scope, maker-checker, actor, `/me`, login, logout, change-password, admin provisioning/reset/disable/force-logout, tenant switch; route tanpa autentikasi ditolak.
- Session revocation berlaku untuk request berikutnya, termasuk replica berbeda; semua sesi lama invalid setelah cutover. Idle dan absolute timeout tetap terpenuhi.
- Tidak terdapat collision identitas, cross-portal cookie acceptance, signup publik, email auto-link, atau jalur login yang melewati MFA apabila kebijakan MFA aktif.
- Migrasi idempoten, data lama dapat direkonsiliasi, backup/rollback tervalidasi; penulisan credential hanya mempunyai satu otoritas aktif.
- Bukti PoC dan baseline kinerja dicatat, versi stabil dipilih setelah pemeriksaan [security advisories](https://github.com/better-auth/better-auth/security/advisories). Keputusan akhir direkam melalui ADR setelah validasi.
