# specs — fund-parameter-master (Kantor Wilayah & Bidang Pekerjaan Donatur)

Portal: **zakat** saja (`mziss_laz`, schema `fund`). Workflow: **CRUD langsung** (tanpa maker-checker — legacy tidak memakai otorisasi).
Rujukan: `MIGRATION_ANALYSIS.md` (folder ini).

## 1. Yang sudah ada / dipakai ulang (tidak diduplikasi)

| Aset | Lokasi | Pakai ulang? |
|---|---|---|
| Lookup read-only `GET /api/fundraising/donors/lookup/work-areas` & `/lookup/field-of-work` | api-python `fundraising/donors/router.py:65-80`, `service.py:207-232`; BFF `fundraising/donors.py:60-74` | **Dibiarkan apa adanya** (dipakai form donor). Tabel sama (`fund.workarea`, `fund.fieldofwork`). Endpoint CRUD baru di path BERBEDA (`/parameter/...`) agar kontrak lookup tak berubah. |
| `distribution/parameter/work_sector/*` (router/service/schema), BFF `distribution/parameter.py`, `WorkSectorView.vue` | api-python, bff-api, web-vue | **Hanya pola** (list+search+paging, modal, delete). BUKAN tabel yang sama: `program.worksector` ≠ `fund.fieldofwork`. Jangan menambah endpoint ke modul distribution. |
| `fundraisingMenu` (web-vue `modules/fundraising/menu.ts`), `fundraisingRoutes`, `MENU_KEYS` | web-vue | Tambah grup "Parameter" + 2 route + 2 key |
| `require_menu(key)` (aksi otomatis dari method: GET→view, POST→tambah, PUT→edit, DELETE→hapus) | bff-api `services/auth.py:359` | Dipakai di semua route BFF baru |
| `shared/components`: Modal, Input, Button, TablePagination, Alert; `useToast` | web-vue | Dipakai |
| Tidak ada tabel/endpoint CRUD untuk 2 master ini sebelumnya | — | Baru |

## 2. Arsitektur

```mermaid
flowchart LR
  UI[web-vue<br/>WorkAreaView / FieldOfWorkView] -->|GET/POST/PUT/DELETE| BFF[bff-api :7000<br/>require_menu + audit_log]
  BFF -->|proxy| API[api-python :8000<br/>fundraising/parameter]
  API --> DB[(mziss_laz<br/>fund.workarea<br/>fund.fieldofwork)]
  API -. cek in-use .-> IND[(fund.individualdonor)]
  DONORFORM[Form Donor Individu] -->|lookup (tetap)| LK[/lookup/work-areas<br/>/lookup/field-of-work/]
  LK --> DB
```

```mermaid
sequenceDiagram
  participant U as ADM
  participant V as web-vue
  participant B as BFF
  participant A as api-python
  participant D as DB
  U->>V: Hapus "Wilayah X"
  V->>B: DELETE /api/fundraising/parameter/work-areas/11
  B->>B: require_menu(work-area) → aksi hapus (ADM)
  B->>A: DELETE ...
  A->>D: SELECT 1 FROM fund.individualdonor WHERE workareaid=11 OR workareaidinitial=11 LIMIT 1
  alt dipakai
    A-->>V: 409 IN_USE "tidak dapat dihapus, dipakai donatur individu"
  else bebas
    A->>D: DELETE FROM fund.workarea WHERE workareaid=11
    A-->>V: 200
  end
```

## 3. Menu key (registry `shared/constants/menu-keys.ts`, blok "Fundraising")

| menu_key (usulan) | Label | Route (English kebab) | Route name |
|---|---|---|---|
| `fundraising.parameter.work-area` | Kantor Wilayah Bank Mandiri | `/fundraising/parameter/work-area` | `fundraising-parameter-work-area` |
| `fundraising.parameter.field-of-work` | Bidang Pekerjaan Donatur | `/fundraising/parameter/field-of-work` | `fundraising-parameter-field-of-work` |

Sidebar: grup baru **"Parameter"** (icon `Settings2`/lucide) di `fundraisingMenu.groups`, tiap item `menu_key`.
Seed (`isf_auth.menu` + `isf_auth.role_menu_permission(role_id, menu_key, action)`; contoh pola `seed-menu-data-donatur.sql`):

| Role | work-area & field-of-work |
|---|---|
| ADM | view, tambah, edit, hapus |
| PHP, SPVPHP, SPVADM | view saja (parity: popup CRUD legacy hanya `ADM`) |

UI: tombol Tambah/Ubah/Hapus ditampilkan `v-if` bila `auth.menus` memberi aksi terkait (bukan CSS hide); tetap diblok BFF.

## 4. Endpoint contract

Semua JSON field English snake_case; alias di SELECT (kolom DB tak diubah). Respons mengikuti envelope `{data, meta}` / `{data, pagination, meta}` / `{error}`.

### 4.1 api-python — prefix `/api/fundraising/parameter` (module baru `app/modules/fundraising/parameter/{work_area,field_of_work}/{router,service,schema}.py`)

**Work area** — `/work-areas`

| Method | Path | Body / Query | Logika |
|---|---|---|---|
| GET | `/work-areas` | `search?`(max 100), `page=1`, `page_size=25 (≤500)` | `SELECT workareaid AS work_area_id, workareacode AS code, workareaname AS name FROM fund.workarea [WHERE LOWER(name) LIKE …] ORDER BY workareaname` + `COUNT` → `{rows, pagination}` (parity urut legacy) |
| GET | `/work-areas/{id}` | — | 404 bila tak ada |
| POST | `/work-areas` | `{name}` (trim, 1–100) | cek duplikat (case-insens., trim) → 409/422; ID baru (§5); `INSERT (workareaid, workareaname)`; `workareacode` dibiarkan NULL (parity) → `{work_area_id}` 201 |
| PUT | `/work-areas/{id}` | `{name}` | 404; cek duplikat selain dirinya; `UPDATE fund.workarea SET workareaname=$1` (code TIDAK disentuh) |
| DELETE | `/work-areas/{id}` | — | 404; tolak bila `EXISTS(fund.individualdonor WHERE workareaid=$1 OR workareaidinitial=$1)` (id≠0) → 409 `IN_USE`; else `DELETE` |

**Field of work** — `/field-of-work`

| Method | Path | Body | Logika |
|---|---|---|---|
| GET | `/field-of-work` | `search?`, `page`, `page_size` | `SELECT fworkid AS field_of_work_id, fworkcode AS code, fworkname AS name, fnpwzcode AS npwz_code FROM fund.fieldofwork ORDER BY fworkname` (legacy tanpa order; urut nama = perbaikan kecil) |
| GET | `/field-of-work/{id}` | — | 404 |
| POST | `/field-of-work` | `{name}` (trim, 1–60) | duplikat check; ID baru; `INSERT (fworkid, fworkname)` (fnpwzcode/fworkcode NULL, parity) |
| PUT | `/field-of-work/{id}` | `{name}` | `UPDATE … SET fworkname` saja — **fnpwzcode dipertahankan** |
| DELETE | `/field-of-work/{id}` | — | tolak bila `EXISTS(fund.individualdonor WHERE fworkid=$1)` → 409 `IN_USE` |

Transaksi: create/update/delete dalam satu `async with conn.transaction()` (asyncpg). Pakai `CAST(x AS type)` bukan `::`. Semua SQL parameterized. Error pesan Indonesia lewat `safe_error`/`HTTPException(detail=…)`; jangan bocorkan pesan DB mentah.

### 4.2 BFF — `apps_zakat/bff-api/app/modules/fundraising/parameter.py` (router baru, didaftarkan di `main.py` seperti `dist_param_work_sector_router`)

Prefix `/api/fundraising/parameter/{work-areas|field-of-work}`; tiap route `Depends(require_menu(_MENU_WORK_AREA))` / `_MENU_FIELD_OF_WORK`
→ proxy `get_api_python` / `post_api_python(method=PUT|DELETE)`; body lewat `session_json`. Tidak ada `branch` (master global, tanpa `branch_id`).
Audit: catat `create/update/delete` (user, entity `work_area`/`field_of_work`, id, nama) ke `isf_auth.audit_log` memakai mekanisme yang dipakai `require_menu` (`menu_denied`) — **legacy tak punya audit (kontrol baru wajib)**. Jangan log data sensitif (tidak ada PII di master ini).

### 4.3 Frontend

- `modules/fundraising/views/parameter/WorkAreaView.vue` & `FieldOfWorkView.vue` (`<script setup lang="ts">`).
- Layout 3-bagian: toolbar (search + Tambah) → `Paginator`/`TablePagination` DI ATAS ("Showing X–Y of Z records", 25/halaman) → DataTable (lazy, tanpa paginator bawaan).
- Kolom: WorkArea → Kode (read-only), Nama, Aksi(Ubah/Hapus). FieldOfWork → Nama, Kode NPWZ (read-only), Aksi.
- Modal tambah/ubah (`Modal.vue`, `Input.vue`): satu field Nama (required, maxlength 100/60); validasi client trim-kosong → "Nama Kantor Wilayah harus diisi" / "Nama Bidang Pekerjaan harus diisi".
- Hapus: konfirmasi lewat `Modal` (bukan `confirm()`); error 409 → toast pesan "tidak dapat dihapus, karena telah digunakan oleh data donatur individu".
- Async feedback: `loading` + toast sukses/gagal + `finally`. Pakai `shared/api/client.ts` (`GET/POST/PUT/DELETE`).
- Setelah ubah/hapus master, cache dropdown lookup di form donor (jika ada) di-refresh saat form dibuka (tak ada cache global → tak perlu aksi khusus; verifikasi di plan).

## 5. ID generation (butuh keputusan — lihat SUMMARY)

Kolom PK tanpa DEFAULT. State dev: `seq_workarea.last_value=12` < MAX(id)=13 ⇒ `nextval` = 13 → tabrakan PK. `id_gen FIELDOFWORK=12` < MAX 15.
**Rekomendasi:** dalam transaksi ambil `pg_advisory_xact_lock(<konstanta per tabel>)` lalu `SELECT COALESCE(MAX(id),0)+1`. Tanpa migrasi, aman paralel sesama isf-app. (Alternatif: migration `setval` ke `GREATEST(MAX,last)` + `nextval`; tapi menyisakan risiko bila legacy DAF masih menulis lewat id_gen.)

## 6. Keamanan (checklist ringkas)

- Authz di BFF per aksi (`require_menu`); ADM-only untuk tulis. api-python tidak terekspos ke browser.
- Tanpa branch scope (master global) — dinyatakan eksplisit; tidak ada IDOR lintas-cabang karena data tak ber-cabang.
- SQL parameterized (asyncpg `$n`); `search` di-LIKE-kan dengan param, escape `%`/`_`.
- Batas panjang & trim di Pydantic (`constr`) — legacy tak ada.
- Delete guard in-use (lebih ketat dari legacy: `workareaidinitial` ikut dicek) — mencegah orphan karena tak ada FK.
- Audit_log create/update/delete (kontrol baru).
- Tidak ada secret/DSN di dokumen ini.

## 7. Di luar lingkup / dicatat

- `fPropinsi`/`fTbhPropinsi`/`fEditPropinsi` & `fFieldOfWork`: hanya terhubung dari `menus/BCK/Transaksi.mnu` (backup, bukan menu aktif) → tidak dimigrasi; lookup provinsi read-only sudah ada.
- Tabel `transaction.workarea/fieldofwork` & `program.individualdonor.fworkid`: tidak dipakai/dicek (0 baris terpakai).
- Kolom `workareacode`/`fworkcode`/`fnpwzcode`: tidak diedit di legacy; baru hanya ditampilkan read-only (opsi edit = keputusan user).
