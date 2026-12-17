# Specs: Hubungan Eksternal (`generalaffair`)

- **Portal**: Zakat (`mziss_laz_dev` / `mziss_laz`, `isf_auth_zakat_dev` / `isf_auth_zakat`)
- **Domain**: `generalaffair`
- **Tipe**: Master / CRUD (Master–Detail tanpa approval maker-checker)
- **Legacy Ref**: `docs/legacy-apps/personalia/` (`menus/personalia.mnu`, `dialogs/hubunganeksternal/`, `script_modules/HubunganEks.py`, `personalia.mdt`)
- **Tanggal**: 2026-12-06

## 1. Konteks

Mengmigrasi kelompok menu **Hubungan Eksternal** dari modul legacy Personalia/GA ke `apps_zakat` agar staf General Affairs dapat mengelola direktori eksternal secara terpusat:
1. **Perwakilan BPZIS & Kanwil** (`personalia.regionarea` + `personalia.regionrepresentation` → `personalia.individu`)
2. **BAZNAS, FOZ & FORSIMTA** (`personalia.externalorganization` `extorgtype='I'` + `personalia.externalcontact` `extorgcontacttype='I'` → `personalia.individu`)
3. **Kantor Berita** (`personalia.externalorganization` `extorgtype='N'` + `personalia.externalcontact` `extorgcontacttype='J'` → `personalia.individu`)

Implementasi ini sekaligus memperbaiki bug legacy (SQL injection OQL/raw SQL, salah lookup kelas pada form edit, typo SQL `DELET`, serta potensi hard-delete tabel bersama `personalia.individu`).

## 2. Yang Dipakai Ulang & Batas Domain

- `apps_zakat/api-python/app/modules/generalaffair/document/` tetap terpisah (hanya sebagai referensi pola struktur modul `generalaffair`).
- `personalia.individu` adalah tabel bersama dengan `apps_zakat/api-python/app/modules/fundraising/account_manager/` (`personalia.employee`). Modul ini **tidak** mengubah schema `personalia.individu` dan **tidak** menyentuh modul HR/karyawan.
- **4 tabel kosong** di `mziss_laz_dev` (`personalia.islamorganization`, `islamorgcontactperson`, `newsagency`, `journalist`) **tidak dipakai**; data mengikuti mapping Single Table Inheritance (`personalia.mdt`).

## 3. Arsitektur & Alur Data

```mermaid
flowchart LR
  UI["web-vue (:5173)<br/>external-relations/*View.vue"] -->|GET/POST/PUT/DELETE<br/>shared/api/client.ts| BFF["bff-api (:7000)<br/>require_menu + session + audit_log (no PII)"]
  BFF -->|internal_client + X-Internal-Token| API["api-python (:8000)<br/>generalaffair/external_relations"]
  API --> DB[("mziss_laz<br/>personalia.regionarea<br/>personalia.regionrepresentation<br/>personalia.externalorganization<br/>personalia.externalcontact<br/>personalia.individu")]
  BFF --> AUTH[("isf_auth_zakat<br/>role_menu_permission<br/>audit_log")]
```

```mermaid
sequenceDiagram
  actor User as Staff GA / ADM / SPVGA
  participant Vue as web-vue (:5173)
  participant BFF as bff-api (:7000)
  participant API as api-python (:8000)
  participant DB as mziss_laz

  User->>Vue: Buka halaman & klik Kelola Kontak
  Vue->>BFF: GET /api/generalaffair/external-relations/islamic-organizations/{id}/contacts
  BFF->>BFF: require_menu(menu_key, "view") + current_user_id_or_401
  BFF->>API: proxy GET /api/generalaffair/external-relations/islamic-organizations/{id}/contacts
  API->>DB: SELECT c.extcontactid, i.individuid, i.individuname, ... WHERE extorgid=$1 AND extcontacttype='O' AND extorgcontacttype='I'
  DB-->>API: rows (kolom eksplisit, tanpa SELECT *)
  API-->>BFF: {data: {organization, contacts}}
  BFF-->>Vue: 200 OK

  User->>Vue: Tambah/Ubah Kontak → Simpan
  Vue->>BFF: POST /api/generalaffair/external-relations/islamic-organizations/{id}/contacts
  BFF->>BFF: require_menu(menu_key, "tambah") + session_json + audit_log(metadata ID saja)
  BFF->>API: proxy POST .../contacts
  API->>DB: TX: INSERT individu + INSERT externalcontact (extcontacttype='O', extorgcontacttype='I')
  DB-->>API: contact_id, individu_id
  API-->>BFF: 201 {data: ...}
  BFF-->>Vue: Toast "Kontak berhasil disimpan"
```

## 4. Menu Key & Permission

Registry di `apps_zakat/web-vue/src/shared/constants/menu-keys.ts`, route di `modules/generalaffair/routes.ts`, sidebar grup baru `Hubungan Eksternal` di `modules/generalaffair/menu.ts`, dan seed di `infra/db/migrations/seed/seed-menu-ga-external-relations.sql` (`isf_auth_zakat_dev` / `isf_auth_zakat` saja).

| `menu_key` | Label | `group_label` | `route_path` | `sort_order` | Roles (`view`/`tambah`/`edit`/`hapus`) |
|---|---|---|---|---|---|
| `generalaffair.external-relations.region` | Perwakilan BPZIS & Kanwil | `Hubungan Eksternal` | `/generalaffair/external-relations/regions` | 1006 | `ADM`, `GA`, `SPVGA` |
| `generalaffair.external-relations.islamic-org` | BAZNAS, FOZ & FORSIMTA | `Hubungan Eksternal` | `/generalaffair/external-relations/islamic-organizations` | 1007 | `ADM`, `GA`, `SPVGA` |
| `generalaffair.external-relations.news-agency` | Kantor Berita | `Hubungan Eksternal` | `/generalaffair/external-relations/news-agencies` | 1008 | `ADM`, `GA`, `SPVGA` |

> **Catatan**: Kolom `isf_auth.menu` aktual: `(menu_key, label, group_label, route_path, sort_order, status)`. Tabel izin: `isf_auth.role_menu_permission (role_id, menu_key, action)`. Hak aksi rinci menunggu konfirmasi **Keputusan D2**.

## 5. Endpoint Contract

Semua field JSON menggunakan **English snake_case**, respons dibungkus envelope `{ "data": ..., "meta": { "request_id": "..." } }` atau `{ "error": { "code": "...", "message": "..." }, "meta": ... }`. Prefix BFF = `/api/generalaffair/external-relations`; prefix api-python = `/generalaffair/external-relations` (ditambah `/api` di `main.py`).

### 5.1 Wilayah & Perwakilan (`generalaffair.external-relations.region`)

| Method | Path | Auth BFF (`require_menu`) | Request Query / Body | Response / Catatan |
|---|---|---|---|---|
| GET | `/regions` | `view` | `search?` (max 100), `page=1`, `page_size=25` (≤200) | `{rows: [{region_area_id, region_area_code, region_area_name, representative_count}], pagination}` |
| GET | `/regions/{region_id}` | `view` | — | Detail wilayah + `representatives[]` (`region_representation_id`, `individu_id`, `name`, `address_street`, `address_kecamatan`, `address_kelurahan`, `address_city`, `phone_number`); 404 jika tidak ada |
| POST | `/regions` | `tambah` | `{region_area_code, region_area_name}` (trim, uppercase opsional, max 10/100) | 201 `{region_area_id, ...}`; 409 jika `region_area_code` duplikat |
| PUT | `/regions/{region_id}` | `edit` | `{region_area_code, region_area_name}` | 200 `{region_area_id, ...}`; 404 / 409 |
| DELETE | `/regions/{region_id}` | `hapus` | — | 409 `IN_USE` jika masih memiliki perwakilan (lihat D4); else 200 `{deleted: true}` |
| GET | `/regions/{region_id}/representatives` | `view` | `search?`, `page=1`, `page_size=25` | Daftar kontak perwakilan wilayah tersebut |
| POST | `/regions/{region_id}/representatives` | `tambah` | `{name, address_street?, address_kecamatan?, address_kelurahan?, address_city?, phone_number?}` | TX: `INSERT personalia.individu` + `INSERT personalia.regionrepresentation`; 201 |
| PUT | `/regions/{region_id}/representatives/{rep_id}` | `edit` | idem | TX: verifikasi `rep_id` milik `region_id` (404 jika mismatch), `UPDATE personalia.individu`; 200 |
| DELETE | `/regions/{region_id}/representatives/{rep_id}` | `hapus` | — | TX: `DELETE regionrepresentation`; `individu` dihapus **hanya jika** tidak direferensi tabel lain (lihat §7 & D4) |

### 5.2 Organisasi Islam (`generalaffair.external-relations.islamic-org`) & Kantor Berita (`generalaffair.external-relations.news-agency`)

Keduanya berbagi skema organisasi (`personalia.externalorganization`) + kontak (`personalia.externalcontact` + `personalia.individu`) yang dibedakan oleh **discriminator hardcoded** di server (tidak boleh dikirim dari client):

- **Organisasi Islam** (`/islamic-organizations` & `/islamic-organizations/{org_id}/contacts`):
  - `extorgtype = 'I'`, `extcontacttype = 'O'`, `extorgcontacttype = 'I'`
- **Kantor Berita** (`/news-agencies` & `/news-agencies/{agency_id}/journalists`):
  - `extorgtype = 'N'`, `extcontacttype = 'O'`, `extorgcontacttype = 'J'`

| Method | Path (pola untuk kedua resource) | Auth BFF | Request Query / Body | Response / Catatan |
|---|---|---|---|---|
| GET | `/{org-resource}` | `view` | `search?` (max 100), `page=1`, `page_size=25` | `{rows: [{ext_org_id, code, name, address, city, description, contact_count}], pagination}` (`WHERE extorgtype = '<I\|N>'`) |
| GET | `/{org-resource}/{org_id}` | `view` | — | Detail organisasi (`WHERE extorgid=$1 AND extorgtype='<I\|N>'`) + daftar kontak (`WHERE extorgid=$1 AND extcontacttype='O' AND extorgcontacttype='<I\|J>'`); 404 bila tipe tidak cocok |
| POST | `/{org-resource}` | `tambah` | `{code?, name, address?, city?, description?}` (`name` wajib 1–150, `code` ≤20, `address`/`city` ≤100, `description` ≤200) | 201 `{ext_org_id, ...}` dengan `extorgtype` hardcoded |
| PUT | `/{org-resource}/{org_id}` | `edit` | idem | Update baris milik `extorgtype` terkait saja; 404 jika tidak ditemukan / beda tipe |
| DELETE | `/{org-resource}/{org_id}` | `hapus` | — | 409 `IN_USE` jika masih punya kontak (lihat D4); else 200 |
| POST | `/{org-resource}/{org_id}/{contacts\|journalists}` | `tambah` | `{name, address_street?, address_kecamatan?, address_kelurahan?, address_city?, phone_number?}` | TX: cek `org_id` bertipe sesuai, `INSERT personalia.individu` + `INSERT personalia.externalcontact` dengan discriminator; 201 |
| PUT | `/{org-resource}/{org_id}/{contacts\|journalists}/{contact_id}` | `edit` | idem | TX: verifikasi `contact_id` milik `org_id` & discriminator sesuai; `UPDATE personalia.individu`; 200 |
| DELETE | `/{org-resource}/{org_id}/{contacts\|journalists}/{contact_id}` | `hapus` | — | TX: `DELETE externalcontact` (dengan `AND extorgid=$2 AND extcontacttype='O' AND extorgcontacttype='<I\|J>'`); guard hapus `individu` |

## 6. Database & Strategi ID

Tidak ada tabel baru (pakai 5 tabel `personalia.*` yang sudah ada di `mziss_laz_dev`). Aturan SQL wajib: `CAST(x AS type)` bukan `::`, semua parameter via `$1..$n`.

| Tabel | PK & Tipe | Kolom Kunci | Discriminator / Catatan |
|---|---|---|---|
| `personalia.regionarea` | `regionareaid` (int4) | `regionareacode`, `regionareaname` | Master wilayah perwakilan |
| `personalia.regionrepresentation` | `regionrepresentionid` (int4) | `individuid`, `regionareaid` | **Typo kolom PK legacy `regionrepresentionid` wajib dipertahankan di SQL** |
| `personalia.externalorganization` | `extorgid` (int4) | `extorgcode`, `extorgname`, `extorgdescription`, `extorgaddress`, `extorgcity`, `extorgtype` | `extorgtype`: `'I'` (Islam) / `'N'` (News) |
| `personalia.externalcontact` | `extcontactid` (int4) | `individuid`, `extcontacttype`, `extorgid`, `extorgcontacttype` | `extcontacttype='O'`; `extorgcontacttype`: `'I'` / `'J'` |
| `personalia.individu` | `individuid` (int4) | `individuname`, `addressstreet`, `addresskecamatan`, `addresskelurahan`, `addresscity`, `phonenumber`, `branchcode` | Tabel bersama HR. Wajib **proyeksi kolom eksplisit**; dilarang `SELECT *` |

**Strategi ID**: Kolom PK tidak memiliki `DEFAULT`. `personalia.id_gen` untuk `INDIVIDU` tertinggal (`last_id=48` < `MAX=55`) dan 4 tabel lainnya tidak ada di `id_gen`, sedangkan `personalia.seq_*` (`seq_regionarea=4`, `seq_regionrepresentation=2`, `seq_externalorganization=6`, `seq_externalcontact=4`, `seq_individu=55`) sinkron dengan `MAX(pk)`. Lihat **Keputusan D1**.

## 7. Keamanan (Checklist A1–F11)

Rujukan: `.agents/skills/nuwis-skill-security-review/SKILL.md`.

| Area | Kontrol Wajib | Penerapan pada Hubungan Eksternal |
|---|---|---|
| **A1, A2, A6** | `Depends(require_menu(menu_key))` pada seluruh route BFF sesuai HTTP method (`GET`→`view`, `POST`→`tambah`, `PUT`→`edit`, `DELETE`→`hapus`); gunakan 3 `menu_key` terpisah tanpa meminjam key modul lain. | `external_relations.py` di BFF |
| **A3, A4, A11, B3** | **Scope cabang**: secara bawaan data Hubungan Eksternal adalah master global (tabel `regionarea` & `externalorganization` tidak punya `branchcode`). Jika opsi **D3 = scoped per cabang**, butuh kolom baru di DB; jika **D3 = global (rekomendasi)**, dokumentasikan eksplisit bahwa tidak ada filter cabang pada master global dan tetap terapkan kepemilikan parent-child (`region_id`/`org_id` ↔ `contact_id`) agar tidak terjadi IDOR lintas entitas. | `api-python` memvalidasi `WHERE contact_id=$1 AND org_id=$2 AND discriminator=...` |
| **A5, B5** | Identitas pelaku mutasi diambil dari session BFF (`current_user_id_or_401` / `session_user_id`), tidak dari payload client. | BFF `external_relations.py` |
| **A7, A9, A10, A12** | Proxy hanya via `get_api_python`/`post_api_python` (`internal_client` + `X-Internal-Token`), path parameter bertipe `int` (tidak ada string path traversal), CSRF `X-Requested-With` aktif untuk POST/PUT/DELETE. | BFF & `shared/api/client.ts` |
| **B1, B2** | Semua parameter (`search`, ID, field form) memakai asyncpg `$1..$n`. `search` untuk `ILIKE` wajib meng-escape `%` dan `_`. `ORDER BY` hanya memakai konstanta atau whitelist dict. | `service.py` |
| **B4, F7** | Error ke client wajib melalui `safe_error(e)` / pesan bisnis `ValueError` berbahasa Indonesia; jangan kembalikan `str(e)` asyncpg atau traceback. | `router.py` & `errors.py` |
| **B6–B9, B12–B14, B17** | Modul ini adalah master direktori non-keuangan (tanpa saldo/jurnal), namun tetap wajib: (1) seluruh mutasi multi-tabel (`individu` + `regionrepresentation`/`externalcontact`) berada dalam `async with conn.transaction()`, (2) hapus `individu` menggunakan guard cek referensi ke `personalia.employee` (dan `regionrepresentation`/`externalcontact` lain) dengan `SELECT ... FOR UPDATE` agar tidak merusak data HR. | `service.py` |
| **B10, B11, B16** | Tidak ada export Excel di cakupan ini; tidak ada pengecualian `internal_auth` di `api-python`. | `api-python` |
| **D1–D4** | Frontend memakai Vue `{{ }}` (tanpa `v-html`), `:href` tidak diisi input URL mentah, semua API lewat `shared/api/client.ts` ke BFF, tanpa secret di `VITE_*`. | `web-vue` |
| **E1–E6** | Tidak ada DSN, password, token, atau PII nyata di `specs.md`, `plan.md`, seed SQL, maupun skrip `testing/api-e2e/e2e-ga-external-relations.sh`. | Semua file & E2E |
| **F1–F6, F9–F11** | **Sanitasi PII Kontak**: (1) Query `personalia.individu` **dilarang `SELECT *`** — hanya pilih `individuid, individuname, addressstreet, addresskecamatan, addresskelurahan, addresscity, phonenumber` (kolom KTP/lahir/rekening/email pribadi tidak diekspos). (2) `AuditWriter.log(...)` di BFF dan `logger.*` **hanya mencatat metadata non-PII** (`menu_key`, `action`, `resource`, `entity_id`, `contact_id`) — **dilarang** mencatat nama, alamat, atau no. HP ke `isf_auth.audit_log` atau stdout log. (3) Jangan simpan data kontak ke `localStorage`/`sessionStorage` dan jangan kirim no. HP/alamat pada URL query string. | BFF `external_relations.py`, `api-python`, `web-vue` |

## 8. Frontend (`web-vue`)

- 3 halaman di `apps_zakat/web-vue/src/modules/generalaffair/views/external-relations/`:
  - `RegionAreaListView.vue` (Wilayah & drawer/modal Perwakilan Kanwil)
  - `IslamicOrgListView.vue` (Organisasi Islam & drawer/modal Contact Person)
  - `NewsAgencyListView.vue` (Kantor Berita & drawer/modal Wartawan)
- Komponen bersama di `modules/generalaffair/components/external-relations/`: `ExternalOrgTableModal.vue` (untuk Islam & News Agency yang identik field-nya) dan `ContactDrawer.vue` (CRUD daftar kontak wilayah/organisasi, termasuk field `address_kecamatan` & `address_kelurahan` yang sebelumnya hanya ada di `fEditAnggotaIslam`).
- Kepatuhan `nuwis-skill-vue-isf`: `<script setup lang="ts">`, satu card menyatu (`rounded-xl border border-border bg-surface`), `TablePagination` **di atas tabel** (default 25 baris), `v-if="auth.hasMenu(MENU_KEYS...)"` untuk tombol mutasi, konfirmasi hapus via `Modal` (bukan `confirm()`), token tema (`bg-surface`, `text-foreground`, `text-muted`, `border-border`, `text-2xs`), lolos `node scripts/codemod-visual-tokens.mjs --check`.

## 9. Keputusan Terbuka (Butuh Konfirmasi Sebelum Fase B)

1. **D1 — Strategi ID Generation**:
   - *Opsi A (Rekomendasi)*: Gunakan `nextval('personalia.seq_*')` dengan sinkronisasi `GREATEST` atau `pg_advisory_xact_lock(<const>) + COALESCE(MAX(pk), 0) + 1` di dalam transaksi (tidak bergantung pada `personalia.id_gen` yang tertinggal pada `INDIVIDU=48` vs `MAX=55`, tanpa migration DDL).
   - *Opsi B*: Buat migration sinkronisasi `personalia.id_gen` dan tetap gunakan `_next_id()` seperti modul `document`.
2. **D2 — Granularitas Permission (`ADM`, `GA`, `SPVGA`)**:
   - *Opsi A (Rekomendasi, parity penuh legacy)*: `ADM`, `GA`, `SPVGA` seluruhnya mendapat `view`, `tambah`, `edit`, `hapus`.
   - *Opsi B*: `GA` & `SPVGA` penuh, atau hanya `SPVGA` & `ADM` yang boleh `hapus`. (Catatan: apakah role `ADMIN` juga perlu disamakan dengan `ADM`?)
3. **D3 — Scope Cabang Data Hubungan Eksternal**:
   - *Opsi A (Rekomendasi, parity legacy)*: Master global (lintas cabang, tanpa filter `branchcode`) karena `regionarea` & `externalorganization` tidak memiliki kolom `branchcode`; pada `individu` isi `branchcode` dari `resolve_branch(request)` untuk jejak asal input.
   - *Opsi B*: Tambah migration kolom `branchcode` pada `regionarea` & `externalorganization` agar setiap cabang terisolasi.
4. **D4 — Perilaku Hapus Master & `personalia.individu`**:
   - *Opsi A (Rekomendasi)*: Tolak `DELETE` Wilayah/Organisasi (`409 IN_USE`) bila masih memiliki perwakilan/kontak; dan saat menghapus kontak, hapus baris `regionrepresentation`/`externalcontact` lalu hapus `personalia.individu` **hanya jika** tidak direferensikan oleh `personalia.employee` atau relasi lain (jika masih dipakai, hapus link kontaknya saja tanpa menghapus `individu`).
   - *Opsi B*: Izinkan hapus Wilayah/Organisasi beserta seluruh kontaknya secara cascade (dengan guard `employee` tetap aktif).
5. **D5 — Validasi Unik & Field Wajib Tambahan (di luar legacy)**:
   - *Opsi A (Rekomendasi)*: Wajibkan `region_area_code` & `region_area_name` unik (case-insensitive) pada Wilayah, serta wajibkan `name` kontak (dan `code` unik jika diisi pada Organisasi Eksternal).
   - *Opsi B*: Parity longgar seperti legacy (hanya cek wajib `name` organisasi dan `code+name` wilayah tanpa cek duplikat).
