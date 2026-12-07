# TSD HR / Kepegawaian — Master Organisasi (Bidang Kerja, Jabatan, Jabatan per Bidang Kerja) & Lookup

| Item | Nilai |
|---|---|
| Dokumen | TSD · modul HR · review DB & alur proses |
| Fungsi | CRUD master `personalia.workunit`, `personalia.position`, `personalia.workunitposition` (+ berkas jobdesk) dan endpoint lookup HR. **Semua tulis langsung — tanpa maker-checker** |
| Portal Zakat | `apps_zakat/*`, DB `mziss_laz` (dev `mziss_laz_dev`), schema `personalia` |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `hr.master.work-unit`, `hr.master.position`, `hr.master.work-unit-position` (aksi `view`/`detail`/`tambah`/`edit`/`hapus`); lookup: `hr.employees`/`hr.placements`/… (lihat A3) |
| entity_type | – (tidak memakai `otorisasi.submission`; ADR-0003 hanya menempatkan `hr_employee` di jalur otorisasi) |
| Kode transaksi | – |
| File acuan FE | `web-vue/src/modules/hr/views/master/{WorkUnitListView,PositionListView,WorkUnitPositionListView}.vue`, `components/JobdeskControl.vue`, `routes.ts`, `menu.ts` |
| File acuan BFF | `bff-api/app/modules/hr/master.py`, `hr/lookups.py`, `hr/_common.py` |
| File acuan api-python | `api-python/app/modules/hr/master/{work_units,positions,work_unit_positions}/{router,schema,service}.py`, `hr/lookups/*`, `core/uploads.py` |
| ADR | [`docs/adr/0003-otorisasi-hr-ga-dan-domain-hr.md`](../../../adr/0003-otorisasi-hr-ga-dan-domain-hr.md) |

> Path `file:baris` relatif ke `apps_zakat/`. Karena tidak ada otorisasi, dokumen ini tidak memiliki fase ②; rujukan maker-checker umum
> hanya untuk konteks: [../finance/00-authorization.md](../finance/00-authorization.md) ([#cell-b3](../finance/00-authorization.md#cell-b3), [#cell-b5](../finance/00-authorization.md#cell-b5), [#cell-b6](../finance/00-authorization.md#cell-b6), [#cell-b10](../finance/00-authorization.md#cell-b10)).
> Konsumen master ini: karyawan baru ([01-employees.md B3.b](01-employees.md#cell-b3)) dan penempatan ([01-employees.md B8.1](01-employees.md#cell-b8-1)).

Ringkasan:

1. Tiga master global (tanpa kolom cabang, tanpa kolom aktor/`created_by`) dikelola langsung: tambah → `INSERT … status 'A'`; ubah deskripsi; nonaktif/aktif (`status 'N'/'A'`, `nonactivedate`); pasangan unit–jabatan hanya **tambah** dan **hapus** (DELETE fisik).
2. Setiap mutasi berjalan dalam satu transaksi dengan `pg_advisory_xact_lock` per master (8_004_001 unit, 8_004_002 jabatan, 8_004_003 pasangan) + `FOR UPDATE` pada baris yang diubah (kecuali dicatat ⚠).
3. Berkas jobdesk (doc/docx/pdf ≤ 10 MB) disimpan di disk (`settings.jobdesk_repo_dir`) dengan nama uuid; DB hanya menyimpan nama berkas (`position.jobdescription`, `workunitposition.jobdeskfile`).
4. Hak: mutasi hanya `ADM`; `GA`/`SPVGA`/`SPVADM` hanya `view`+`detail` (seed `seed-menu-hr-org-master.sql`).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue/modules/hr/views/master"]
        A2["A2 WorkUnitListView · PositionListView · WorkUnitPositionListView"]
        A4["A4 Tambah / ubah"]
        A5["A5 Nonaktif / aktif · hapus pasangan · jobdesk"]
    end
    subgraph BFF["BFF · hr/master.py"]
        B1["B1 require_menu(key, aksi) · audit_hr · tanpa branch scope"]
    end
    subgraph API["api-python · hr/master/*"]
        B3["B3 validasi + advisory lock + FOR UPDATE"]
        B4["B4 Transaksi tulis langsung"]
    end
    subgraph DB["PostgreSQL · personalia"]
        W[("workunit")]
        P[("position")]
        WP[("workunitposition")]
    end
    D[("disk: jobdesk_repo_dir/&lt;uuid&gt;.ext")]
    A2 --> A4 --> B1 --> B3 --> B4 --> W & P & WP
    A2 --> A5 --> B1
    B4 --> D
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Tambah / ubah | FE → SIMPAN | A2, A3 | B1 |
| [A5](#cell-a5) | Nonaktif / aktif / hapus pasangan / jobdesk | FE → SIMPAN | A2 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4, A5 | B3 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis (B4.1–B4.4) | SIMPAN | B3 | B5 |
| [B5](#cell-b5) | Hasil & error | HASIL | B4 | – |
| [B6](#cell-b6) | Query baca & lookup | Referensi | A2, A3 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route name | Komponen | `meta.menu_key` | Sidebar |
|---|---|---|---|
| `hr-master-work-unit` | `WorkUnitListView.vue` | `hr.master.work-unit` | grup "Master Organisasi" |
| `hr-master-position` | `PositionListView.vue` | `hr.master.position` | idem |
| `hr-master-work-unit-position` | `WorkUnitPositionListView.vue` | `hr.master.work-unit-position` | idem |

Rujukan: `web-vue/src/modules/hr/routes.ts:5-35`, `menu.ts`, `shared/constants/menu-keys.ts:167-176`. Guard route kosmetik (`app/router/guards.ts:25-28`); otoritas sebenarnya di BFF.
Gating tombol memakai `usePermission(menuKey)`: Tambah `canAdd`; Edit `canEdit`; Nonaktifkan/Aktifkan `canEdit`; Detail `canDetail`; Hapus pasangan `canDelete`; Unggah jobdesk `canUpload` (= `canEdit`).

| Role (seed) | work-unit / position / work-unit-position |
|---|---|
| `ADM` | `view, detail, tambah, edit, hapus` |
| `GA`, `SPVGA`, `SPVADM` | `view, detail` |

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

Semua layar: daftar auto-load saat mount (halaman master), pagination **di atas tabel** (`TablePagination`, default 25), debounce pencarian 300 ms (`usePagedList`), filter status A/N. Form tambah/ubah di `Modal`.

| Layar | Field form | v-model | Tipe | Wajib | Validasi FE | Komponen | Key payload |
|---|---|---|---|---|---|---|---|
| Bidang Kerja | Kode | `form.work_unit_id` | string ≤50, disabled saat edit | ya | regex `^[A-Za-z0-9_-]+$` (UPPER) | `Input` | `work_unit_id` |
| | Keterangan | `form.description` | string ≤200 | ya | tidak kosong | `Input` | `description` |
| | Induk | `form.parent_id` | kode | tidak | – | `SearchSelect` (opsi dari `/lookup`) | `parent_id` |
| | Tgl Nonaktif (modal nonaktif) | `nonactiveDate` | ISO, default hari ini | ya | tidak kosong | `DateField` | `nonactive_date` |
| Jabatan | Kode | `form.position_id` | string ≤50, disabled saat edit | ya | idem | `Input` | `position_id` |
| | Keterangan | `form.description` | string ≤200 | ya | – | `Input` | `description` |
| | Jobdesk (di modal detail) | – | file doc/docx/pdf ≤10 MB | tidak | ekstensi & ukuran | `JobdeskControl` | multipart `file` |
| Jabatan per Bidang Kerja | Bidang Kerja | `form.work_unit_id` | kode | ya | – | `SearchSelect` | `work_unit_id` |
| | Jabatan | `form.position_id` | kode | ya | – | `SearchSelect` | `position_id` |

Kolom daftar: Bidang Kerja (kode, keterangan, induk, status, `dmy(nonactive_date)`), Jabatan (kode, keterangan, status, ada jobdesk), Pasangan (unit, jabatan, ada jobdesk).

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk | Rujukan |
|---|---|---|---|
| Mount Daftar/Form | `GET /api/hr/master/{work-units,positions,work-unit-positions}?page&page_size&search&status` | isi tabel | `WorkUnitListView.vue:50` dst. |
| Buka form Bidang Kerja | `GET /api/hr/master/work-units/lookup` | opsi Induk | `WorkUnitListView.vue` |
| Mount `WorkUnitPositionListView` | `GET /api/hr/master/work-units/lookup` + `GET /api/hr/master/positions/lookup` | opsi unit & jabatan | `WorkUnitPositionListView.vue` |
| Klik Detail | `GET /api/hr/master/work-units/{id}` · `…/positions/{id}` | detail + relasi | `WorkUnitListView.vue:162` |

Error GET → toast error. Lookup HR untuk modul karyawan (`/api/hr/lookups/*`) dipakai [01-employees A3](01-employees.md#cell-a3), lihat [B6](#cell-b6).

<a id="cell-a4"></a>
### Cell A4 · Tambah / ubah

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
async def save():                                           # WorkUnitListView.vue:81 (pola sama di PositionListView / WorkUnitPositionListView)
    if not valid(form): formError = '...'; return
    saving = True
    try:
        if editing: api.put(f'{API_BASE}/{id}', {'description': ..., 'parent_id': ...})      # unit
        else:       api.post(API_BASE, {'work_unit_id': ..., 'description': ..., 'parent_id': ...})
        toast.success('Bidang kerja disimpan'); modal.close(); list.reload()
    except Exception as e: formError = e.message; toast.error(e.message)
    finally: saving = False
```

Endpoint & payload (contoh data fiktif):

| Aksi | Method + path (BFF) | Payload |
|---|---|---|
| Tambah unit | `POST /api/hr/master/work-units` | `{"work_unit_id":"IT","description":"Teknologi Informasi","parent_id":null}` |
| Ubah unit | `PUT /api/hr/master/work-units/IT` | `{"description":"Teknologi & Informasi","parent_id":"DIV1"}` |
| Tambah jabatan | `POST /api/hr/master/positions` | `{"position_id":"STAFF","description":"Staf"}` |
| Ubah jabatan | `PUT /api/hr/master/positions/STAFF` | `{"description":"Staf Senior"}` |
| Tambah pasangan | `POST /api/hr/master/work-unit-positions` | `{"work_unit_id":"IT","position_id":"STAFF"}` |

Respons sukses: `{"data":{"work_unit_id":"IT"}}` (create: HTTP 201). Error: 401 → login; 403 `MENU_DENIED`; 409 `DUPLICATE`; 422 `VALIDATION_ERROR` (unit/jabatan nonaktif, induk tak valid, siklus); 404 `NOT_FOUND`. Tombol dikunci `saving`.

<a id="cell-a5"></a>
### Cell A5 · Nonaktif / aktif / hapus pasangan / jobdesk

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1)

| Aksi | Request | Catatan |
|---|---|---|
| Nonaktifkan unit | `PATCH /api/hr/master/work-units/{id}/deactivate` `{"nonactive_date":"2026-12-07"}` | tanggal wajib (`WorkUnitListView.vue:114-132`) |
| Aktifkan unit | `PATCH …/{id}/activate` (tanpa body) | `:145` |
| Nonaktifkan / aktifkan jabatan | `PATCH /api/hr/master/positions/{id}/deactivate` `{"nonactive_date": …}` / `…/activate` | |
| Hapus pasangan | `DELETE /api/hr/master/work-unit-positions/{unit}/{position}` | konfirmasi modal (`WorkUnitPositionListView.vue:98-113`) |
| Unggah jobdesk jabatan | `POST /api/hr/master/positions/{id}/jobdesk` (multipart `file`) | `JobdeskControl` |
| Unggah jobdesk pasangan | `POST /api/hr/master/work-unit-positions/{unit}/{position}/jobdesk` | idem |
| Unduh jobdesk | `GET …/jobdesk` (aksi `detail`) | `downloadBlob` |

Semua: `loading` dikunci, toast sukses/gagal, `finally` mereset loading.

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4), [A5](#cell-a5) · Lanjut: [B3](#cell-b3)

Prefix `/api/hr/master`; `_WU='hr.master.work-unit'`, `_POS='hr.master.position'`, `_WUP='hr.master.work-unit-position'` (`bff-api/app/modules/hr/master.py`). Tabel global → tidak memakai `resolve_branch`/`branch_scope`. `updated_by` diisi dari session (`session_user_id`), bukan dari klien.

| Method + path | Guard `require_menu(key, aksi)` | Target api-python | Audit (`audit_hr`) |
|---|---|---|---|
| `GET /work-units`, `/work-units/lookup` | `_WU`, `view` | `GET /api/hr/master/work-units[/lookup]` | – |
| `GET /work-units/{id}` | `_WU`, `detail` | `GET …/{id}` | – |
| `POST /work-units` | `_WU`, `tambah` | `POST` | `hr_work_unit_created` |
| `PUT /work-units/{id}` | `_WU`, `edit` | `PUT` | `hr_work_unit_updated` |
| `PATCH /work-units/{id}/deactivate` · `/activate` | `_WU`, `edit` | `PATCH` | `hr_work_unit_deactivated` / `_activated` |
| `GET /positions`, `/positions/lookup`, `/positions/{id}` | `_POS`, `view` / `view` / `detail` | `GET` | – |
| `POST /positions` · `PUT /positions/{id}` | `_POS`, `tambah` · `edit` | `POST` · `PUT` | `hr_position_created` · `_updated` |
| `PATCH /positions/{id}/deactivate` · `/activate` | `_POS`, `edit` | `PATCH` | `hr_position_deactivated` / `_activated` |
| `POST /positions/{id}/jobdesk` | `_POS`, `edit` | multipart | `hr_position_jobdesk_uploaded` |
| `GET /positions/{id}/jobdesk` | `_POS`, `detail` | stream | – |
| `GET /work-unit-positions`, `/{unit}/{position}` | `_WUP`, `view` / `detail` | `GET` | – |
| `POST /work-unit-positions` | `_WUP`, `tambah` | `POST` | `hr_work_unit_position_created` |
| `DELETE /work-unit-positions/{unit}/{position}` | `_WUP`, `hapus` | `DELETE` | `hr_work_unit_position_deleted` |
| `POST|GET …/{unit}/{position}/jobdesk` | `_WUP`, `edit` / `detail` | multipart / stream | `hr_work_unit_position_jobdesk_uploaded` |

Path param memakai `IdPath` (`^[A-Za-z0-9_-]{1,50}$`) dan `seg()` untuk meneruskan; audit hanya berisi id/metadata (best-effort, kegagalan ditelan — `_common.py:45-53`). Nama event persis: lihat `master.py` (daftar di atas disarikan dari pola penamaan kode).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

| Model | Field | Tipe | Wajib | Validator |
|---|---|---|---|---|
| `WorkUnitCreate` (`work_units/schema.py:14-`) | `work_unit_id` | str ≤50 | ya | strip + UPPER; `^[A-Za-z0-9_-]{1,50}$` |
| | `description` | str 1–200 | ya | normalisasi spasi; tak boleh kosong |
| | `parent_id` | str ≤50 \| null | tidak | strip + UPPER; kosong → `None` |
| | `updated_by` | str \| null | – | wajib non-kosong lewat `require_actor` |
| `WorkUnitUpdate` | `description`, `parent_id`, `updated_by` | idem | | |
| `DeactivateBody` (`schema.py:64`) | `nonactive_date` | date | ya | – |
| `PositionCreate` (`positions/schema.py:13-14`) | `position_id` ≤50, `description` 1–200 | | ya | UPPER + regex kode |
| `PositionUpdate` | `description` 1–200 | | ya | |
| `AssignBody` (`work_unit_positions/schema.py`) | `work_unit_id`, `position_id` | str | ya | UPPER |

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# Bidang kerja — create (work_units/service.py:119-136)
lock(8_004_001)
if exists(upper(workunitid) == body.work_unit_id): raise 409 DUPLICATE "Kode bidang kerja '…' sudah digunakan."
_check_parent(conn, id, parent_id)           # :103-116 → 422: induk = diri sendiri / tidak ada / nonaktif / membentuk siklus (_creates_cycle :87-101)

# Bidang kerja — update (:139-155): lock; baris ada (404); _check_parent hanya bila parent_id berubah
# Bidang kerja — deactivate (:158-193): lock; SELECT … FOR UPDATE; ALREADY_INACTIVE 409;
#     HAS_ACTIVE_CHILDREN 409 (unit anak status 'A'); HAS_ACTIVE_EMPLOYEES 409 (employee.workunitid & isactive='T')
# Bidang kerja — activate (:196-216): lock; FOR UPDATE; ALREADY_ACTIVE 409; PARENT_INACTIVE 409 bila induk nonaktif

# Jabatan — create (positions/service.py:81-95): lock(8_004_002); duplikat upper(positionid) → 409 DUPLICATE
# Jabatan — update (:98-106): TANPA lock/FOR UPDATE; hanya cek ada (404)
# Jabatan — deactivate (:109-134): lock; FOR UPDATE; ALREADY_INACTIVE; HAS_ACTIVE_EMPLOYEES (employee.positionid & isactive='T')
# Jabatan — activate (:137-155): FOR UPDATE tanpa advisory lock; ALREADY_ACTIVE

# Pasangan — create (work_unit_positions/service.py:76-103): lock(8_004_003); unit & jabatan harus ada DAN status 'A' (422); duplikat pasangan → 409
# Pasangan — delete (:106-141): lock; FOR UPDATE; 404; IN_USE 409 bila ada employee (status apa pun) ATAU careerhistory memakai pasangan tsb
```

```sql
-- B3.a  duplikat unit  work_units/service.py:122-124
SELECT 1 AS x FROM personalia.workunit WHERE upper(workunitid) = $1;                          -- $1 = work_unit_id (UPPER)
-- B3.b  unit aktif memakai pasangan / karyawan  work_units/service.py:169-184
SELECT COUNT(*) AS cnt FROM personalia.workunit WHERE parentid = $1 AND status = 'A';
SELECT COUNT(*) AS cnt FROM personalia.employee WHERE workunitid = $1 AND isactive = 'T';
-- B3.c  jabatan  positions/service.py:120-123
SELECT COUNT(*) AS cnt FROM personalia.employee WHERE positionid = $1 AND isactive = 'T';
-- B3.d  pasangan dipakai  work_unit_positions/service.py:118-129
SELECT COUNT(*) AS cnt FROM personalia.employee WHERE workunitid = $1 AND positionid = $2;
SELECT COUNT(*) AS cnt FROM personalia.careerhistory WHERE workunitid = $1 AND positionid = $2;
```

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5](#cell-b5)

Batas transaksi: satu `async with transaction() as conn` per request mutasi (rollback bila exception). Tidak ada sequence/ID generator — kunci master adalah kode teks dari pengguna. Idempoten: pengulangan create → 409 `DUPLICATE`; activate/deactivate berulang → 409 `ALREADY_*`.

<a id="cell-b4-1"></a>
#### B4.1 · `personalia.workunit`

```sql
-- create  work_units/service.py:128-135
INSERT INTO personalia.workunit (workunitid, description, parentid, status) VALUES ($1, $2, $3, 'A');
-- update  :148-152
UPDATE personalia.workunit SET description = $1, parentid = $2 WHERE workunitid = $3;
-- deactivate  :186-192
UPDATE personalia.workunit SET status = 'N', nonactivedate = CAST($1 AS timestamp) WHERE workunitid = $2;
-- activate  :213-216
UPDATE personalia.workunit SET status = 'A', nonactivedate = NULL WHERE workunitid = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `workunitid` | `body.work_unit_id` (UPPER) | payload |
| `description` | `body.description` (spasi dinormalisasi) | payload |
| `parentid` | `body.parent_id` / NULL | payload |
| `status` | `'A'` (create) / `'N'` (deactivate) / `'A'` (activate) | konstanta |
| `nonactivedate` | `nonactive_date` / NULL (activate) | payload |

<a id="cell-b4-2"></a>
#### B4.2 · `personalia.position`

```sql
-- create  positions/service.py:89-94
INSERT INTO personalia.position (positionid, description, status) VALUES ($1, $2, 'A');
-- update  :103-106
UPDATE personalia.position SET description = $1 WHERE positionid = $2;
-- deactivate  :127-133
UPDATE personalia.position SET status = 'N', nonactivedate = CAST($1 AS timestamp) WHERE positionid = $2;
-- activate  :147-150
UPDATE personalia.position SET status = 'A', nonactivedate = NULL WHERE positionid = $1;
-- jobdesk  :158-171
UPDATE personalia.position SET jobdescription = $1 WHERE positionid = $2;          -- $1 = '<uuid32>.<ext>'
```

Kolom: `positionid`=`body.position_id` (UPPER), `description`=`body.description`, `status` konstanta `'A'/'N'`, `nonactivedate`=`nonactive_date`/NULL, `jobdescription`=nama berkas uuid hasil `uploads.save_file`.

<a id="cell-b4-3"></a>
#### B4.3 · `personalia.workunitposition`

```sql
-- create  work_unit_positions/service.py:97-101
INSERT INTO personalia.workunitposition (workunitid, positionid) VALUES ($1, $2);
-- delete  :134-138
DELETE FROM personalia.workunitposition WHERE workunitid = $1 AND positionid = $2;
-- jobdesk  :154-158
UPDATE personalia.workunitposition SET jobdeskfile = $1 WHERE workunitid = $2 AND positionid = $3;
```

Kolom: `workunitid`, `positionid` = `body.*` (UPPER, sudah lolos cek `status='A'`); `jobdeskfile` = nama berkas uuid. Setelah commit delete: `uploads.delete_stored(jobdesk_repo_dir, row.jobdeskfile)` (hapus berkas, best-effort).

<a id="cell-b4-4"></a>
#### B4.4 · Berkas jobdesk (disk)

```python
# core/uploads.py — ekstensi doc|docx|pdf (xls|xlsx dikenali saat unduh), ≤10 MB, magic bytes harus cocok
data, ext = await uploads.read_upload(file)                  # router: 413/415/422 bila gagal
row = fetch_one(SELECT jobdescription FROM position WHERE positionid = $1)   # TANPA FOR UPDATE / lock (positions/service.py:158-161)
new_name = uploads.save_file(base, data, ext)                 # nama = uuid4().hex + '.' + ext   (berkas ditulis SEBELUM UPDATE)
try:    UPDATE position SET jobdescription = new_name ...
except: uploads.delete_stored(base, new_name); raise          # DB gagal → hapus berkas baru
uploads.delete_stored(base, row.jobdescription)               # hapus berkas lama SETELAH update
```

Unduh: `resolve_stored` hanya menerima nama `^[0-9a-f]{32}\.(doc|docx|xls|xlsx|pdf)$` dan memastikan path berada di bawah `jobdesk_repo_dir`; `download_headers` mengatur `Content-Disposition`.

<a id="cell-b5"></a>
### Cell B5 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B4](#cell-b4)

| Kondisi | Data DB | Respons / HTTP |
|---|---|---|
| Create valid | +1 baris master (`status='A'`) | 201 `{work_unit_id | position_id | …}` |
| Kode sudah ada | tidak ada | 409 `DUPLICATE` |
| Induk tidak valid/siklus/nonaktif | tidak ada | 422 `VALIDATION_ERROR` |
| Nonaktif: ada anak aktif / karyawan aktif | tidak ada | 409 `HAS_ACTIVE_CHILDREN` / `HAS_ACTIVE_EMPLOYEES` |
| Nonaktif/aktif berulang | tidak ada | 409 `ALREADY_INACTIVE` / `ALREADY_ACTIVE` |
| Aktifkan unit dengan induk nonaktif | tidak ada | 409 `PARENT_INACTIVE` |
| Tambah pasangan dgn unit/jabatan nonaktif | tidak ada | 422 |
| Pasangan sudah ada | tidak ada | 409 `DUPLICATE` |
| Hapus pasangan yang dipakai | tidak ada | 409 `IN_USE` |
| Id tidak ada | tidak ada | 404 `NOT_FOUND` |
| `updated_by` kosong | tidak ada | 400 `VALIDATION_ERROR` |
| Jobdesk: tipe/ukuran/magic salah | tidak ada | 413 / 415 / 422 |

<a id="cell-b6"></a>
### Cell B6 · Query baca & lookup

> 🧭 Tahap: Referensi · Dari: [A2](#cell-a2), [A3](#cell-a3)

| Query | Rujukan | Catatan |
|---|---|---|
| Daftar unit/jabatan/pasangan | `*/service.py list_*` | filter status & `search`; **`ILIKE '%term%'` tanpa escape `%`/`_`** (⚠); `ORDER BY` tetap; `LIMIT/OFFSET`; `COUNT(*)` terpisah; `page_size` default 25 (maks 500) |
| Lookup unit / jabatan (master) | `lookup_work_units` (`work_units/service.py:62`), `lookup_positions` (`positions/service.py:59`) | hanya status `'A'` |
| Detail unit / jabatan | `get_work_unit_detail` (:73), `get_position_detail` (:66) | menyertakan daftar relasi (`positions` / `work_units`) |
| Lookup HR untuk karyawan | `hr/lookups/service.py` → `GET /api/hr/lookups/work-units` (aktif, `LIMIT 500`; `include_inactive` ada di api-python tetapi **tidak diteruskan BFF**), `/work-unit-positions` (kedua master aktif, `LIMIT 500`), `/supervisors` (karyawan aktif, scope cabang + tier PII, `SUPERVISOR_LIMIT 50`) | gerbang BFF `lookups.py`: salah satu menu HR `view`; supervisors butuh `hr.employees` `tambah|edit` |

---

## Matriks skenario → data terbentuk

| Skenario | `workunit` | `position` | `workunitposition` | Disk |
|---|---|---|---|---|
| Tambah unit | +1 (`'A'`) | – | – | – |
| Ubah unit | UPDATE `description`,`parentid` | – | – | – |
| Nonaktif / aktif unit | UPDATE `status`,`nonactivedate` | – | – | – |
| Tambah jabatan | – | +1 (`'A'`) | – | – |
| Ubah jabatan | – | UPDATE `description` | – | – |
| Nonaktif / aktif jabatan | – | UPDATE `status`,`nonactivedate` | – | – |
| Unggah jobdesk jabatan | – | UPDATE `jobdescription` | – | +1 berkas, −1 berkas lama |
| Tambah pasangan | – | – | +1 | – |
| Unggah jobdesk pasangan | – | – | UPDATE `jobdeskfile` | +1 berkas, −1 lama |
| Hapus pasangan (tak dipakai) | – | – | −1 | −1 berkas jobdesk |

## Keterlacakan

| Langkah | Cell | File:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| FE simpan unit | A4 | `web-vue/src/modules/hr/views/master/WorkUnitListView.vue:81` | – |
| FE nonaktif/aktif/detail | A5 | `WorkUnitListView.vue:122,145,162` | – |
| FE hapus pasangan | A5 | `WorkUnitPositionListView.vue:98-113` | – |
| BFF master | B1 | `bff-api/app/modules/hr/master.py` | – |
| Validasi unit | B3 | `api-python/app/modules/hr/master/work_units/service.py:87-216` | B3.a, B3.b |
| Validasi jabatan | B3 | `…/positions/service.py:81-155` | B3.c |
| Validasi pasangan | B3 | `…/work_unit_positions/service.py:76-141` | B3.d |
| Tulis unit | B4.1 | `…/work_units/service.py:128,148,186,213` | B4.1 |
| Tulis jabatan | B4.2 | `…/positions/service.py:89,103,127,147,166` | B4.2 |
| Tulis pasangan | B4.3 | `…/work_unit_positions/service.py:97,134,154` | B4.3 |
| Berkas | B4.4 | `api-python/app/core/uploads.py`; `positions/service.py:158-171` | – |

<a id="catatan-review"></a>
## Catatan review

1. ⚠ **Tulis langsung tanpa aktor tersimpan.** Master `workunit`/`position`/`workunitposition` tidak memiliki kolom aktor/created_by/updated_at (dicek read-only di `mziss_laz_dev`); `updated_by` hanya divalidasi `require_actor`. Jejak hanya `audit_hr` (best-effort, `bff-api/.../_common.py:45-53`). Perubahan master memengaruhi validasi karyawan baru & penempatan.
2. ⚠ **Pencarian tidak di-escape.** `ILIKE '%term%'` pada daftar unit/jabatan/pasangan tidak meng-escape `%`/`_`, berbeda dengan daftar karyawan & lookup yang memakai `ESCAPE '\'` (`hr/common.py like_pattern`).
3. ⚠ **Penguncian tidak seragam di jabatan.** `update_position` tanpa advisory lock/`FOR UPDATE` (`positions/service.py:98-106`); `activate_position` hanya `FOR UPDATE` tanpa advisory lock (:137-155); `set_jobdesk` (jabatan & pasangan) membaca nama berkas lama tanpa lock → dua unggahan serentak dapat meninggalkan berkas yatim (hapus lama hanya best-effort setelah commit).
4. ⚠ **Cakupan "sedang dipakai" tidak simetris.** `deactivate_position` hanya menghitung `employee.positionid` aktif (bukan `careerhistory`/`workunitposition`), `deactivate_work_unit` tidak memeriksa `workunitposition`; akibatnya pasangan unit–jabatan dengan salah satu sisi nonaktif tetap ada. Penempatan baru ke pasangan tsb tidak diblok ([01-employees catatan 3](01-employees.md#catatan-review)). Sebaliknya `delete_assignment` memblok bila ada employee **status apa pun** atau riwayat karier.
5. ⚠ **Lookup terpotong diam-diam.** `LIMIT 500` (unit, pasangan) dan 50 (atasan) tanpa indikator di FE; `include_inactive` ada di api-python tetapi tidak diteruskan BFF.
6. ⚠ **Endpoint tanpa konsumen FE:** `GET /work-unit-positions/{unit}/{position}` (detail) tidak dipanggil layar manapun (fakta dari pembacaan FE); `hapus` pasangan adalah DELETE fisik tanpa riwayat.
7. ⚠ **Tak ada FK di DB** (hanya PK; dicek `pg_constraint` dev) — integritas `parentid`, `employee.workunitid/positionid`, `careerhistory.*` sepenuhnya di aplikasi. `_creates_cycle` mencegah siklus induk hanya pada saat create/update via API.
8. ⚠ **Nama event audit** pada tabel B1 disarikan dari pola penamaan; verifikasi ejaan persisnya pada `master.py` sebelum dipakai sebagai kriteria uji.
