# Specs: Pengumuman Setelah Login (Announcement)

Portal: zakat (wakaf = pekerjaan lanjutan, lihat "Batasan & gap")
Domain: appadmin.announcement (admin) + `announcement` (endpoint user, tanpa menu key)
Tipe: CRUD (+ modal baca-sekali per user)
Legacy Ref: — (fitur baru)
Slug: `announcement` · Tanggal: 2026-12-24

## Tujuan

Admin menulis pengumuman (info/peringatan/kritis) untuk **semua user** atau **role tertentu**.
Setelah login, user melihat modal berisi pengumuman aktif yang belum dibaca; klik "Mengerti"
mencatat baca per user, sehingga tidak muncul lagi. Tanpa maker-checker.

## Keputusan (final dari user) + keputusan desain

| # | Keputusan |
|---|---|
| 1 | Data di **auth DB** (`isf_auth`; dev `isf_auth_zakat_dev`) karena lintas modul bisnis. Prod `isf_auth_zakat` **tidak** disentuh. |
| 2 | Target: `all` atau `roles` (multi-role). Disimpan di tabel anak `announcement_role`. |
| 3 | Kelola via menu baru **Pengumuman** di Pengaturan Akses (`appadmin.announcement`). Tanpa maker-checker. |
| 4 | **Satu modal, antrean berurutan** (stepper "1 dari N"). Urutan: level `critical` → `warning` → `info`, lalu `start_date` terbaru. "Mengerti" menandai baca item aktif lalu lanjut ke berikutnya; modal menutup setelah antrean habis. Alasan: satu modal per pengumuman bertumpuk membingungkan & sulit diuji; daftar panjang dalam satu modal memaksa scroll sehingga "Mengerti" ambigu (baca yang mana). |
| 5 | Menutup modal (X/Esc/klik luar) **tanpa** "Mengerti" ⇒ tidak dicatat baca; muncul lagi di login berikutnya. Level `critical`: tidak bisa ditutup selain "Mengerti" (tanpa X/Esc/klik luar). |
| 6 | Isi = **plain text** (maks 2000 karakter), dirender `whitespace-pre-line` lewat interpolasi `{{ }}`. **Tanpa** v-html, tanpa renderer markdown, tanpa auto-link (markdown di luar cakupan; bisa ditambah lagi dengan sanitizer terpisah). |
| 7 | Periode memakai **tanggal** (`start_date`, `end_date`), bukan timestamp: `DateField.vue` hanya menghasilkan tanggal ISO. Zona waktu Asia/Jakarta; `end_date` inklusif; `end_date` NULL = tanpa batas akhir. (Menyimpang dari nama `start_at/end_at` di brief — sengaja.) |
| 8 | Mengubah isi **tidak** me-reset status baca. Untuk memberi tahu ulang, admin membuat pengumuman baru. |
| 9 | Hapus: `DELETE` = hapus permanen (baris baca ikut hilang via `ON DELETE CASCADE`). Untuk menyembunyikan tanpa menghapus pakai toggle `is_active`. |
| 10 | Pengumuman tidak terkait cabang (bukan data cabang) ⇒ **tidak ada branch scope**; isolasi hanya tenant + target role. |

## Alur Data

```mermaid
sequenceDiagram
    actor U as User
    participant V as Vue (App.vue + AnnouncementModal)
    participant B as BFF (:7000)
    participant P as api-python (:8000)
    participant D as isf_auth DB

    U->>V: Login berhasil (auth.user & activeTenantId siap)
    V->>B: GET /api/announcements/active
    Note over B: user_id, tenant, roles dari SESSION (bukan query/body)
    B->>P: GET /api/announcements/active?user_id&tenant_id&roles (+X-Internal-Token)
    P->>D: SELECT aktif ∧ periode ∧ tenant ∧ target ∧ belum dibaca
    D-->>P: rows
    P-->>B: {data:[...]}
    B-->>V: {data:[...]}
    alt antrean kosong
        V-->>U: tidak ada modal
    else ada pengumuman
        V-->>U: Modal item 1 dari N (critical dulu)
        U->>V: klik "Mengerti"
        V->>B: POST /api/announcements/{id}/read
        B->>P: POST (user_id/tenant/roles dari session)
        P->>D: cek terlihat oleh user → INSERT announcement_read ON CONFLICT DO NOTHING
        P-->>V: 200 (via BFF)
        V-->>U: item berikutnya / tutup modal
    end
```

## Model Data (auth DB, schema `isf_auth`)

File migrasi: `infra/db/migrations/isf_auth/add-announcement.sql` (pola `add-push-subscription.sql`; idempoten `IF NOT EXISTS`; **tanpa** `::` — pakai `CAST`).

```sql
CREATE TABLE IF NOT EXISTS isf_auth.announcement (
  id          BIGSERIAL PRIMARY KEY,
  tenant_id   VARCHAR(40)  NOT NULL REFERENCES isf_auth.tenants(id),
  title       VARCHAR(120) NOT NULL,
  body        VARCHAR(2000) NOT NULL,            -- plain text
  level       VARCHAR(10)  NOT NULL DEFAULT 'info'
              CHECK (level IN ('info','warning','critical')),
  target_type VARCHAR(10)  NOT NULL DEFAULT 'all'
              CHECK (target_type IN ('all','roles')),
  start_date  DATE NOT NULL DEFAULT CURRENT_DATE,
  end_date    DATE NULL,
  is_active   BOOLEAN NOT NULL DEFAULT TRUE,
  created_by  VARCHAR(20) NOT NULL,
  updated_by  VARCHAR(20),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT ck_announcement_period CHECK (end_date IS NULL OR end_date >= start_date)
);
CREATE INDEX IF NOT EXISTS ix_announcement_tenant_active
  ON isf_auth.announcement (tenant_id, is_active, start_date);

CREATE TABLE IF NOT EXISTS isf_auth.announcement_role (
  announcement_id BIGINT NOT NULL REFERENCES isf_auth.announcement(id) ON DELETE CASCADE,
  role_id         VARCHAR(50) NOT NULL,          -- = id_peran / role_menu_permission.role_id
  PRIMARY KEY (announcement_id, role_id)
);
CREATE INDEX IF NOT EXISTS ix_announcement_role_role ON isf_auth.announcement_role (role_id);

CREATE TABLE IF NOT EXISTS isf_auth.announcement_read (
  announcement_id BIGINT NOT NULL REFERENCES isf_auth.announcement(id) ON DELETE CASCADE,
  user_id         VARCHAR(20) NOT NULL REFERENCES isf_auth.users(id) ON DELETE CASCADE,
  read_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (announcement_id, user_id)
);
CREATE INDEX IF NOT EXISTS ix_announcement_read_user ON isf_auth.announcement_read (user_id);
```

Konsistensi `target_type='roles'` ⇔ ≥1 baris `announcement_role` ditegakkan di service (transaksi tunggal: insert header + ganti set role). `target_type='all'` ⇒ tidak ada baris role.
`role_id` divalidasi di service terhadap `enterprise.peran` (business pool, `status_peran='A'`) — tidak ada FK lintas DB.

State turunan (dihitung server untuk list admin): `inactive` (`is_active=false`) · `scheduled` (`start_date` > hari ini WIB) · `expired` (`end_date` < hari ini WIB) · `live`.

## Endpoint API

Pola akses auth DB mengikuti yang ADA: api-python memakai pool `isf_auth` (`fetch_all_isf_auth`/`get_isf_auth_pool()` di `app/shared/db.py`, seperti `appadmin/role/service.py`); BFF hanya proxy (`get_api_python`/`post_api_python`) dengan `X-Internal-Token`. Envelope respons standar (`ok()`/`err()`).

### Admin (BFF `/api/appadmin/announcements` → api-python `/api/appadmin/announcements`)

BFF: `require_menu("appadmin.announcement")`; aksi diturunkan dari method (GET→view, POST→tambah, PUT/PATCH→edit, DELETE→hapus). `tenant_id` & pelaku (`created_by`/`updated_by`) **disuntik BFF dari session**, field itu di body klien diabaikan.

| Method | Path | Keterangan |
|---|---|---|
| GET | `/` | List paginated (`data: {rows, pagination}` — pola `/appadmin/roles`, karena `api.get` hanya mengembalikan `data`). Query: `page`(1), `limit`(25, maks 100), `keyword` (judul/isi ILIKE), `state` (`live\|scheduled\|expired\|inactive`), `level`. Item: `id,title,level,target_type,role_ids[],start_date,end_date,is_active,state,read_count,created_by,created_at,updated_at`. Hanya baris `tenant_id` session. |
| GET | `/{id}` | Detail (+ `body`). 404 bila beda tenant. |
| POST | `/` | Create. Body: `title,body,level,target_type,role_ids[],start_date,end_date\|null,is_active`. |
| PUT | `/{id}` | Update penuh (field sama). |
| PATCH | `/{id}/status` | Body `{is_active}` (aksi `edit`). |
| DELETE | `/{id}` | Hapus permanen (aksi `hapus`). |
| GET | `/lookup/roles` | Daftar role aktif (`id_peran`, nama) untuk multi-select; menu key sama. |

Validasi (422 `VALIDATION_ERROR`): `title` 1–120 (strip), `body` 1–2000, `level` ∈ enum, `target_type='roles'` ⇒ `role_ids` 1–50 unik & semua ada di `enterprise.peran` aktif; `target_type='all'` ⇒ `role_ids` harus kosong; `end_date >= start_date`.
Audit (BFF `audit.log`, payload **tanpa isi `body`**): `announcement_created|updated|status_changed|deleted` dengan `id,title,level,target_type`.

### User (BFF `/api/announcements/...` → api-python `/api/announcements/...`)

BFF: **tanpa `require_menu`**; wajib login lewat `current_user_id_or_401(request)`. `user_id`, `active_tenant_id`, `roles` dibaca dari `request.session` lalu diteruskan ke api-python sebagai parameter internal. Route user **tidak menerima** `user_id`/`tenant_id`/`roles` dari klien (anti-IDOR).

| Method | Path | Keterangan |
|---|---|---|
| GET | `/active` | Pengumuman aktif belum dibaca untuk user+role+tenant. Respons `data: [{id,title,body,level,start_date,end_date}]`, sudah terurut (critical→warning→info, lalu `start_date` DESC, `id` DESC), maks 20 baris. |
| POST | `/{id}/read` | Tandai baca untuk **user session**. Idempoten (`ON CONFLICT DO NOTHING`). 404 `NOT_FOUND` bila pengumuman tak terlihat user (beda tenant / role tak cocok / nonaktif / di luar periode / tidak ada) — pesan sama untuk semua sebab (tidak membocorkan keberadaan). |

Query aktif (api-python, parameter terikat, tanpa string-concat):

```sql
SELECT a.id, a.title, a.body, a.level, a.start_date, a.end_date
FROM isf_auth.announcement a
WHERE a.tenant_id = $1
  AND a.is_active
  AND a.start_date <= CAST(timezone('Asia/Jakarta', now()) AS date)
  AND (a.end_date IS NULL OR a.end_date >= CAST(timezone('Asia/Jakarta', now()) AS date))
  AND (a.target_type = 'all'
       OR EXISTS (SELECT 1 FROM isf_auth.announcement_role r
                  WHERE r.announcement_id = a.id AND r.role_id = ANY($3::text[])))
  AND NOT EXISTS (SELECT 1 FROM isf_auth.announcement_read x
                  WHERE x.announcement_id = a.id AND x.user_id = $2)
ORDER BY CASE a.level WHEN 'critical' THEN 0 WHEN 'warning' THEN 1 ELSE 2 END,
         a.start_date DESC, a.id DESC
LIMIT 20
```
(`$3::text[]` hanya bila asyncpg butuh cast array; gunakan `CAST($3 AS text[])`.) Role dinormalisasi UPPER/strip di BFF sebelum dikirim; `role_id` disimpan UPPER.
Kondisi "terlihat" yang sama dipakai ulang oleh `POST /{id}/read` (fungsi `_visible_to(conn, id, user, tenant, roles)` agar satu sumber kebenaran).

## DB / DWH
Tabel: `isf_auth.announcement`, `isf_auth.announcement_role`, `isf_auth.announcement_read`. Tidak ada DWH view. Business DB hanya dibaca (`enterprise.peran`) untuk validasi/lookup role.

## Menu Key
Key: `appadmin.announcement`  ← daftarkan di `shared/constants/menu-keys.ts` (sebelah `appadmin.roles*`).
Label: `Pengumuman` (grup "Pengaturan Akses"; `group_label` & `sort_order` salin dari seed appadmin existing)
Route: `/appadmin/announcements`, name `appadmin-announcements`
Roles/aksi: `ADM` → `view, tambah, edit, hapus` (role lain tidak di-seed; ditambah admin lewat Role & Menu).
Endpoint user (`/api/announcements/*`) sengaja **tanpa menu key** — semua user login.

## UI

1. **Halaman admin** `modules/appadmin/views/announcements/AnnouncementsView.vue` (3-part layout tabel: toolbar → `TablePagination` di atas → DataTable lazy, 25/halaman, "Showing X–Y of Z records").
   - Toolbar: search, filter `state` & `level`, tombol "Tambah Pengumuman" (`v-if` menu `tambah`).
   - Kolom: Judul, Level (badge), Target ("Semua" / chip role), Periode (`dmy()`), Status (badge `state`), Dibaca (`read_count`), aksi Edit / Aktif-Nonaktif / Hapus (`v-if` per aksi `auth.menus`).
   - Form di `Modal.vue` (komponen `AnnouncementFormModal.vue` di `.../announcements/components/`): judul, isi (textarea + counter 2000), level (radio/select), target (radio Semua / Role tertentu) + multi-select role (checkbox list dari `lookup/roles`), `DateField` Mulai/Sampai, switch aktif. Preview ringkas memakai teks biasa.
   - Hapus: konfirmasi lewat `Modal.vue` (bukan `confirm()`).
   - Semua async: loading → toast sukses/gagal → `finally` reset loading.
2. **Modal post-login** `src/shared/components/AnnouncementModal.vue` + store `src/app/stores/announcement.store.ts` (queue, `fetchActive()`, `markRead(id)`).
   - **Dipasang di `src/app/App.vue`** di samping `PasskeyRegistrationDialog`/`PushNotificationsDialog`: `<AnnouncementModal v-if="showShell && !passkeyOffer" />`. Fetch dipicu sekali per login oleh `watch(() => auth.user?.username)` (reset queue saat logout) — bukan per navigasi.
   - Koordinasi dengan dialog lain: pengumuman **tidak** boleh tumpang-tindih dengan dialog passkey/push. Builder wajib membaca `usePushPromptStore`/`PushNotificationsDialog.vue` lalu menetapkan gate (usulan: modal pengumuman tampil setelah penawaran passkey selesai dan selama dialog push tidak terbuka; bila ragu, pengumuman menunggu). Perubahan perilaku dialog lama dilarang.
   - Tampilan: `Modal.vue`, ikon Lucide per level (`Info`, `TriangleAlert`, `OctagonAlert`), stepper "N dari M" bila >1, judul `{{ title }}`, isi `<p class="whitespace-pre-line break-words">{{ body }}</p>`, tombol "Mengerti" (loading saat POST). Gagal POST ⇒ toast error, modal tetap, bisa coba lagi. Gagal `fetchActive` ⇒ tidak memblokir aplikasi (tanpa toast; dikomentari sebagai pengecualian sadar aturan #9 karena itu fetch latar saat login).
   - `critical`: `Modal` dengan `closable=false` / tanpa dismiss-on-overlay/Esc.
3. Route di `modules/appadmin/routes.ts` (`meta.menu_key: 'appadmin.announcement'`, tanpa `as MenuKey`), entri sidebar di `modules/appadmin/menu.ts` (grup Role/User atau grup baru "Komunikasi" — ikuti struktur existing), registry di `menu-keys.ts`.
4. Hanya tanggal lewat `DateField.vue`/`dmy()`; ikon Lucide; tanpa inline style; TypeScript + `<script setup>`; klien HTTP hanya `shared/api/client.ts`.

## Keamanan

- **Menu key per aksi**: admin CRUD `appadmin.announcement` (view/tambah/edit/hapus, via method). Endpoint user tanpa menu key tetapi wajib session valid (`current_user_id_or_401`) — termasuk cek `session_version`/idle yang sudah ada.
- **Scope cabang**: tidak berlaku (bukan data cabang) — dicatat eksplisit. **Isolasi tenant**: semua query admin & user memfilter `tenant_id` dari session; `GET/PUT/PATCH/DELETE /{id}` admin pada baris tenant lain ⇒ 404.
- **Anti-IDOR**: `user_id`, `tenant_id`, `roles` HANYA dari session di BFF; skema Pydantic BFF untuk route user tidak punya field tersebut; `POST /{id}/read` tidak punya `user_id` di path/body ⇒ mustahil menandai baca user lain. Pengecekan "terlihat" mencegah menandai pengumuman yang bukan miliknya.
- **api-python tidak terekspos**: hanya bisa dipanggil BFF dengan `X-Internal-Token`; param `user_id/tenant_id/roles` di api-python dianggap tepercaya hanya karena kanal internal itu.
- **Maker-checker**: tidak dipakai (keputusan user); tidak ada extractor nominal limit. Pelaku (`created_by/updated_by`) = session user, bukan body. Perubahan tercatat di `audit_log`.
- **XSS**: judul & isi hanya lewat interpolasi `{{ }}` (escape otomatis) + `whitespace-pre-line`; dilarang `v-html`/`innerHTML`/render markdown. Panjang dibatasi server (120/2000). `security-reviewer` memeriksa tidak ada `v-html` pada file baru.
- **Eskalasi hak**: admin non-ADM dengan izin menu boleh menyiarkan ke semua role — diterima (fungsi komunikasi, bukan hak akses). Tidak mengubah role/izin siapa pun.
- **PII/export**: tidak ada export; `read_count` agregat, tidak membuka daftar nama pembaca. Audit & log **tidak** memuat `body`.
- **Rate/abuse**: `limit` ≤100, `LIMIT 20` di endpoint aktif, `role_ids` ≤50.
- **Logging**: jangan log `body`; error ke user lewat `safe_error` pola existing.

## Strategi Uji

- Pytest api-python (`apps_zakat/api-python/tests/appadmin/test_announcement.py`): fungsi murni turunan `state`, validasi skema (level/target/role_ids/period), urutan prioritas; serta (bila fixture DB tersedia) query aktif per kombinasi: all vs roles, role tak cocok, periode, `is_active`, tenant lain, sudah dibaca.
- E2E `testing/api-e2e/e2e-announcement.sh zakat` (curl, pola `e2e-admin-role-menu.sh`: `_internal-token.sh`, user ADM + user terbatas, cookie jar): 
  1. login ADM; `GET /api/appadmin/announcements` 200 shape (`data`,`pagination`).
  2. user terbatas (tanpa menu) → semua route admin 403 `MENU_DENIED`; tanpa login → 401.
  3. POST create `target_type=all` (201/200) → ambil `id`.
  4. POST create `roles` dengan role valid; dengan role tak dikenal → 422; `target_type=all` + `role_ids` terisi → 422; `end_date<start_date` → 422; `body` 2001 char → 422.
  5. User terbatas `GET /active` memuat pengumuman `all`; **tidak** memuat pengumuman role lain; urutan `critical` lebih dulu.
  6. `POST /{id}/read` → 200; `GET /active` tak lagi memuatnya; POST ulang → 200 idempoten.
  7. `POST /{id}/read` untuk pengumuman role lain / id acak → 404 (user terbatas).
  8. Anti-IDOR: kirim `user_id=ADM` di body/query pada route user → diabaikan (ADM tetap melihat pengumuman itu belum dibaca).
  9. PATCH status nonaktif → hilang dari `/active`; PUT edit; DELETE → 200 lalu GET 404.
  10. XSS payload `<script>alert(1)</script>` disimpan apa adanya & dikembalikan sebagai string (render di UI diverifikasi manual/UI-E2E: tampil sebagai teks).
  11. Cleanup: hapus semua pengumuman uji (judul berprefiks `E2E-`).
- UI manual/Playwright (login via URL https easypanel; lihat memory): modal muncul, stepper, "Mengerti", tidak muncul setelah reload, `critical` tak bisa di-Esc.

## Pengingat rotasi password

Perluasan (Portal Zakat): item sistem di AWAL antrean modal pengumuman yang mengingatkan user mengganti password sebelum kedaluwarsa.

### Keputusan (final dari user)

1. **Sumber**: kolom `isf_auth.user_credentials.password_changed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` (migrasi `infra/db/migrations/isf_auth/add-password-changed-at.sql`, di-`\ir` oleh `legacy-migration/zakat/auth/14`). Masa berlaku & jendela peringatan dari `enterprise.parameterglobal` (business DB): `PWD_EXP` (bawaan 90 hari) dan `WAR_PWD` (bawaan 10 hari); fallback bawaan bila baris tidak ada / NULL / NaN / negatif / `PWD_EXP`=0. `tanggal_password_kadaluarsa` legacy **tidak dipakai** (basi).
2. **Reminder only**: sudah kedaluwarsa pun hanya level `critical`; login tetap jalan, tanpa paksa ganti.
3. **Baseline**: migrasi mengisi baris lama dengan `NOW()` → tidak ada yang langsung diperingatkan setelah deploy.

### Perhitungan

`expires_at = tanggal(password_changed_at, WIB) + PWD_EXP hari`; `days_left = expires_at − hari_ini(WIB)`. Item muncul bila `days_left <= WAR_PWD`.
`days_left > 0` → `warning`; `days_left <= 0` (hari ini / lewat) → `critical`. Teks Bahasa Indonesia, tanggal `DD-MM-YYYY`. User tanpa baris `user_credentials` (mis. login SSO saja) → tanpa item. Gagal membaca kebijakan/kredensial → dilog, antrean pengumuman tetap dikembalikan.

### Penulis password (semua mengisi `password_changed_at = NOW()`)

BFF `auth_db.set_password` (ganti password sendiri), api-python `appadmin/user/service.py` (create & reset oleh admin), `provision_auth_users.py`.

### Kontrak `GET /api/announcements/active`

Setiap item kini punya `kind`:
- `announcement`: `{kind, id:int, title, body, level, start_date, end_date}` (perilaku lama).
- `password_expiry`: `{kind, id:null, level, title, body, days_left:int, expires_at:'YYYY-MM-DD'}`; selalu di posisi pertama, maksimal satu; tidak disimpan → **tidak bisa di-mark-read** (tidak ada rute) dan muncul di setiap login selama dalam jendela.

BFF meneruskan apa adanya (`user_id` tetap dari session).

### UI

Untuk `password_expiry` footer modal: **Ganti Password** (route `profile-password`) dan **Nanti** (buang dari antrean lokal, tanpa POST read). Level `critical` pun boleh ditutup/"Nanti". `markRead` tidak pernah dipanggil dengan id null.

### Uji

Pytest `tests/appadmin/test_announcement.py` (batas tepat `WAR_PWD`, 0, negatif, batas hari WIB, parameter hilang/invalid). E2E `testing/api-e2e/e2e-password-expiry-reminder.sh` (shape `kind`; `E2E_EXPECT_PWD=none|warning|critical` opsional setelah operator mengatur `password_changed_at` user uji di DB dev).

### Gap

Wakaf belum dicakup (mirror: migrasi sama, penulis password wakaf `auth_db.py`/`user/service.py`, modul announcement wakaf belum ada).

## Batasan & gap (dicatat, bukan bug)

- **Wakaf belum dicakup**: mirror menyusul — migrasi `add-announcement.sql` (file sama, apply ke `isf_auth_wakaf_dev`), seed `appadmin.announcement` wakaf (terpisah, jangan cross-apply seed zakat), modul api-python/BFF/UI wakaf (salin pola; BFF `appadmin/admin.py` wakaf berbeda), E2E `wakaf`. Pola bersama BFF/Modal harus identik agar tidak drift.
- Seed hanya ke `isf_auth_zakat_dev`; prod mengikuti prosedur deploy terpisah (jangan ke `isf_auth_zakat` dari sini).
- `role_menu_permission` baru berlaku setelah **logout + login** (snapshot `menus[]`; cache menu BFF — bump versi via mekanisme existing bila perlu).
- Tidak ada notifikasi push/e-mail, lampiran, penjadwalan jam, atau markdown; tidak ada "baca ulang" per user.
- Pengumuman untuk role yang dihapus/dinonaktifkan di kemudian hari tetap tersimpan di `announcement_role` (tak terlihat user mana pun).

## Pertanyaan terbuka → Keputusan final (user, 2026-12-24)

1. **Periode** memakai `DATE` (`start_date`/`end_date`, `end_date` inklusif) — disetujui.
2. **Urutan dialog**: modal pengumuman MENUNGGU penawaran passkey selesai dan TIDAK PERNAH tampil bersamaan dengan dialog Notifikasi Otorisasi (push). Gate di `App.vue`: `showShell && !passkeyOffer && !pushPrompt.open`; fetch pengumuman baru dipicu setelah passkey selesai; bila dialog push terbuka (prompt/settings) modal ditahan dan tampil setelah ditutup. Perilaku dialog lama tidak diubah.
3. **Seed menu**: hanya role `ADM` (`view, tambah, edit, hapus`); role lain ditambah admin via Role & Menu.
