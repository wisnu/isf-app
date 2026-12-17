# TSD Fund / Penghimpunan — Parameter: Kantor Wilayah & Bidang Pekerjaan (fund.workarea · fund.fieldofwork · tulis langsung)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Fund / Penghimpunan (`fundraising`) · review DB & alur proses |
| Fungsi | CRUD master parameter donatur: **Kantor Wilayah Bank Mandiri** (`fund.workarea`) dan **Bidang Pekerjaan Donatur** (`fund.fieldofwork`, + kode NPWZ 1–3 digit). Master global (tanpa cabang) |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `fundraising.parameter.work-area`, `fundraising.parameter.field-of-work` (aksi `view` / `tambah` / `edit` / `hapus`) — `menu-keys.ts:124-125` |
| entity_type | – (**tanpa otorisasi**; tulis langsung ke `fund.*`) |
| Kode transaksi | – |
| Tabel yang ditulis | `fund.workarea` (I/U/D), `fund.fieldofwork` (I/U/D); audit `isf_auth.audit_log` (DB auth). Dibaca saat hapus: `fund.individualdonor` |
| File acuan FE | `web-vue/src/modules/fundraising/views/parameter/{WorkAreaView,FieldOfWorkView}.vue`, `routes.ts:144-155` |
| File acuan BFF | `bff-api/app/modules/fundraising/parameter.py` |
| File acuan api-python | `api-python/app/modules/fundraising/parameter/{common.py, work_area/{router,service,schema}.py, field_of_work/{router,service,schema}.py}` |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Modul ini **tidak** lewat maker-checker
> ([../finance/00-authorization.md](../finance/00-authorization.md) tidak berlaku); Cell B4 = "Transaksi DB & urutan tulis".
> Kedua master memakai pola identik; perbedaan hanya nama tabel/kolom, batas panjang, dan kolom `fnpwzcode` pada Bidang Pekerjaan.

Ringkasan:

1. Dua layar CRUD sejenis (daftar + modal Tambah/Ubah/Hapus). Pencarian nama (debounce 300 ms), pagination di atas tabel (default 25).
2. BFF memetakan HTTP method → aksi menu (GET `view`, POST `tambah`, PUT `edit`, DELETE `hapus`) dan mencatat **audit** setiap tulis yang sukses (`fund_work_area_*` / `fund_field_of_work_*`).
3. Tabel legacy **tanpa DEFAULT/IDENTITY pada PK** dan sequence tidak sinkron → ID baru = `MAX(id)+1` di bawah `pg_advisory_xact_lock` per tabel; nama unik (case-insensitive, trim).
4. Hapus ditolak (409 `IN_USE`) bila dipakai `fund.individualdonor`. Ubah **tidak** menyentuh kode (`workareacode`/`fworkcode`); `fnpwzcode` hanya berubah bila field `npwz_code` dikirim.
5. Seed hak: `view` untuk ADM, PHP, SPVPHP, SPVADM; `tambah/edit/hapus` hanya ADM (`infra/db/migrations/seed/seed-menu-fundraising-parameter.sql:26-32`).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route /fundraising/parameter/{work-area|field-of-work}"]
        A2["A2 Daftar + modal Tambah/Ubah/Hapus"]
        A3["A3 GET list (search · page)"]
        A4["A4 Simpan (POST/PUT)"]
        A5["A5 Hapus (DELETE)"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["B1 _make_router: require_menu(menu_key) · aksi dari method<br/>session_json · _audit setelah sukses"]
    end
    subgraph API["api-python"]
        B2["B2 WorkAreaBody / FieldOfWorkBody"]
        B3["B3 _assert_unique · not_found · in_use"]
        B4["B4 transaksi + advisory lock: next_id · INSERT/UPDATE/DELETE"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        T[("fund.workarea · fund.fieldofwork")]
        U[("fund.individualdonor (cek pemakaian)")]
    end
    A2 --> A3 --> B1
    A3 --> A4 --> B1
    A2 --> A5 --> B1
    B1 --> B2 --> B3 --> B4
    B3 -. SELECT .-> U
    B4 --> T
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3–A5 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan (tambah/ubah) | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Hapus & aksi lain | FE | A2 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4, A5 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis (B4.1–B4.4) | SIMPAN | B3 | B6 |
| [B5](#cell-b5) | Query baca | Referensi | A3 | – |
| [B6](#cell-b6) | Hasil & error | HASIL | B3, B4 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` |
|---|---|---|---|
| `/fundraising/parameter/work-area` | `fundraising-parameter-work-area` | `WorkAreaView.vue` | `fundraising.parameter.work-area` |
| `/fundraising/parameter/field-of-work` | `fundraising-parameter-field-of-work` | `FieldOfWorkView.vue` | `fundraising.parameter.field-of-work` |

Rujukan: `web-vue/src/modules/fundraising/routes.ts:144-155`; sidebar "Parameter" `menu.ts:74-79` ("Kantor Wilayah Bank Mandiri", "Bidang Pekerjaan Donatur").

Gating (`usePermission(MENU_KEY)` → `canAdd/canEdit/canDelete`): tombol "Tambah" `v-if="canAdd"` (`WorkAreaView.vue:154`); ikon Ubah `canEdit` (`:213`), Hapus `canDelete` (`:216`); kolom Aksi tampil bila `canEdit || canDelete` (`:198`). Seed memberi `tambah/edit/hapus` hanya ke ADM; BFF tetap 403 `MENU_DENIED` untuk role lain.

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)–[A5](#cell-a5)

Toolbar: kotak cari (debounce 300 ms, tombol hapus teks), pagination **di atas** tabel (`TablePagination`; default 25, "Showing X–Y of Z records"), tabel (kode, nama, [kode NPWZ pada Bidang Pekerjaan], aksi), modal tunggal (`Modal`) dengan mode `create | edit | delete`.

| Layar | Field | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|---|
| Kantor Wilayah | Nama | `nameInput` | string | ya | "Nama Kantor Wilayah harus diisi" (kosong setelah trim; `WorkAreaView.vue:108`) | `Input` |
| Bidang Pekerjaan | Nama | `nameInput` | string | ya | "Nama Bidang Pekerjaan harus diisi" (`FieldOfWorkView.vue:112`) | `Input` |
| Bidang Pekerjaan | Kode NPWZ | `npwzInput` | string 0–3 digit | tidak | regex `^\d{0,3}$` → "Kode NPWZ maksimal 3 digit angka" (`:114`) | `Input` |

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk |
|---|---|---|
| mount & tiap perubahan `searchInput` (debounce 300 ms), page, page-size (`loadData`) | `GET /api/fundraising/parameter/work-areas?page=&page_size=&search=` · `GET /api/fundraising/parameter/field-of-work?…` | isi tabel (auto-load; bukan halaman laporan) |

Tidak ada lookup tambahan. Error → toast + `errorMsg`; `loading` direset di `finally`.

<a id="cell-a4"></a>
### Cell A4 · Simpan (tambah/ubah)

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
async def saveForm():                                          # FieldOfWorkView.vue:110-135  (WorkAreaView.vue:106-)
    name = nameInput.strip(); 
    if not name: modalError = 'Nama … harus diisi'; return
    npwz = npwzInput.strip()                                   # hanya Bidang Pekerjaan
    if not re.fullmatch(r'\d{0,3}', npwz): modalError = 'Kode NPWZ maksimal 3 digit angka'; return
    modalLoading = True
    try:
        if mode == 'create': POST BASE {name, npwz_code: npwz};   toast.success('… berhasil ditambahkan.')
        else:
            changed = npwz != (row.npwz_code or '')            # npwz_code HANYA dikirim bila berubah
            PUT BASE/{id}  ({name, npwz_code: npwz} if changed else {name});  toast.success('… berhasil diperbarui.')
        closeModal(); loadData()
    except ApiError as e: modalError = e.message; toast.error(e.message)     # 409 DUPLICATE_NAME / 404 / 422 / 403
    finally: modalLoading = False
```

Contoh payload: Kantor Wilayah `{ "name": "KANWIL JAKARTA I" }`; Bidang Pekerjaan `{ "name": "PEGAWAI SWASTA", "npwz_code": "012" }` (edit nama saja: `{ "name": "PEGAWAI SWASTA" }`).

<a id="cell-a5"></a>
### Cell A5 · Hapus & aksi lain

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1)

- **Hapus**: ikon → modal ("Data berikut akan dihapus permanen:") → `DELETE BASE/{id}` (`FieldOfWorkView.vue:137-150`) → toast "… berhasil dihapus." → `loadData()`. Error 409 `IN_USE` ("… tidak dapat dihapus, karena telah digunakan oleh data donatur individu") ditampilkan di modal + toast.
- Tidak ada ekspor/cetak, tidak ada otorisasi/revisi.

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4), [A5](#cell-a5) · Lanjut: [B2](#cell-b2)

`parameter.py` membuat dua router dengan `_make_router` (`:49-96`; `work_area_router` `:99-101`, `field_of_work_router` `:102-104`):

| Master | Prefix BFF | Menu | Prefix api-python |
|---|---|---|---|
| Kantor Wilayah | `/api/fundraising/parameter/work-areas` | `fundraising.parameter.work-area` | `/fundraising/parameter/work-areas` |
| Bidang Pekerjaan | `/api/fundraising/parameter/field-of-work` | `fundraising.parameter.field-of-work` | `/fundraising/parameter/field-of-work` |

| Method · path | Aksi (`require_menu(menu_key)` tanpa `action`) | Perilaku |
|---|---|---|
| `GET ""` | `view` | teruskan `page`, `page_size` (≤ 500), `search` (≤ 100) |
| `GET /{item_id}` | `view` | – |
| `POST ""` (201) | `tambah` | `session_json(request, branch_field=None)` → `POST` api-python; sukses (`< 300`) → audit `fund_{entity}_created` |
| `PUT /{item_id}` | `edit` | idem → audit `fund_{entity}_updated` |
| `DELETE /{item_id}` | `hapus` | `DELETE` api-python (`json_body={}`) → audit `fund_{entity}_deleted` |

`entity` ∈ {`work_area`, `field_of_work`}. `_audit` best-effort (gagal tidak membatalkan operasi yang sudah commit); payload audit hanya `{entity, entity_id, name}` (tanpa PII) — `parameter.py:24-37`. Master **global**: tidak ada `scope_branch`/`branch_code`.

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

| Model | Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|---|
| `WorkAreaBody` (`work_area/schema.py`) | `name` | str | ya | – | trim; `min_length=1`, `max_length=100` |
| `FieldOfWorkBody` (`field_of_work/schema.py`) | `name` | str | ya | – | trim; `min_length=1`, `max_length=60` |
| idem | `npwz_code` | `str\|None` | tidak | `None` | trim; `max_length=3`, pola `^[0-9]{0,3}$`. **Tidak dikirim → nilai lama dipertahankan** (`model_fields_set`); `''`/`null` → dikosongkan (`NULL`) |

Query list: `search` ≤ 100, `page ≥ 1`, `page_size` 1–500 (`router.py:25-35`).

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

Error bisnis = `ParameterError(status, code, message)` → `error_response` (`common.py:20-43`): `not_found` 404 `NOT_FOUND`, `duplicate` 409 `DUPLICATE_NAME`, `in_use` 409 `IN_USE`.

```python
async def _assert_unique(conn, name, exclude_id):              # work_area/service.py:54-61 · field_of_work/service.py:57-64
    row = sql("B3.a")                                          # nama sama (LOWER(TRIM)) selain id sendiri
    if row: raise duplicate(f'Kantor wilayah "{name}" sudah ada')            # fieldofwork: f'Bidang pekerjaan "{name}" sudah ada'

async def delete_*(id):
    ...
    if not sql("B3.b"): raise not_found('Kantor wilayah tidak ditemukan')    # fieldofwork: 'Bidang pekerjaan tidak ditemukan'
    if sql("B3.c"):
        raise in_use('Kantor wilayah tidak dapat dihapus, karena telah digunakan oleh data donatur individu')
        # fieldofwork: 'Bidang pekerjaan tidak dapat dihapus, karena telah digunakan oleh data donatur individu'
```

```sql
-- B3.a  work_area   ($1 = name, $2 = exclude_id / NULL)
SELECT workareaid FROM fund.workarea
WHERE LOWER(TRIM(workareaname)) = LOWER($1) AND workareaid <> COALESCE($2, -1) LIMIT 1;
-- B3.a  field_of_work
SELECT fworkid FROM fund.fieldofwork
WHERE LOWER(TRIM(fworkname)) = LOWER($1) AND fworkid <> COALESCE($2, -1) LIMIT 1;

-- B3.b  keberadaan   ($1 = id)
SELECT workareaid FROM fund.workarea WHERE workareaid = $1;
SELECT fworkid FROM fund.fieldofwork WHERE fworkid = $1;

-- B3.c  pemakaian   ($1 = id)   — HANYA fund.individualdonor
SELECT 1 AS x FROM fund.individualdonor WHERE workareaid = $1 OR workareaidinitial = $1 LIMIT 1;   -- work_area
SELECT 1 AS x FROM fund.individualdonor WHERE fworkid = $1 LIMIT 1;                                -- field_of_work
```

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B6](#cell-b6)

Semua operasi tulis berada dalam `async with transaction() as conn:` dan **diawali advisory lock** per tabel (`LOCK_WORK_AREA = 7_001_001`, `LOCK_FIELD_OF_WORK = 7_001_002`, `common.py:16-17`) — dilepas otomatis saat commit/rollback.

```python
async def create_*(body):                                              # work_area/service.py:64-73 · field_of_work/service.py:67-77
    async with transaction() as conn:
        new_id = next_id(conn, lock_key=LOCK_*, table=..., id_column=...)   # B4.1: lock + MAX+1
        _assert_unique(conn, body.name, None)                               # B3.a (SETELAH lock → serial terhadap request paralel)
        sql("B4.2")                                                         # INSERT
    return new_id

async def update_*(id, body):                                          # :76-88 · :80-98
    async with transaction() as conn:
        sql("B4.0")                                                         # pg_advisory_xact_lock($1)
        if not sql("B3.b"): raise not_found(...)
        _assert_unique(conn, body.name, id)
        if field_of_work and 'npwz_code' in body.model_fields_set: sql("B4.3a")   # UPDATE nama + fnpwzcode
        else: sql("B4.3b")                                                          # UPDATE nama saja (fnpwzcode & kode dipertahankan)

async def delete_*(id):                                                # :91-105 · :101-114
    async with transaction() as conn:
        sql("B4.0"); B3.b; B3.c
        sql("B4.4")                                                         # DELETE
```

#### Cell B4.1 · ID baru (`next_id`)

```sql
-- B4.0 / B4.1.a   common.py:60   ($1 = 7001001 | 7001002)
SELECT pg_advisory_xact_lock($1);
-- B4.1.b          common.py:61   ({id_column}/{table} konstanta kode: workareaid|fworkid / fund.workarea|fund.fieldofwork)
SELECT COALESCE(MAX({id_column}), 0) + 1 FROM {table};
```

| Kolom | Nilai | Asal |
|---|---|---|
| `workareaid` / `fworkid` | `MAX(id)+1` | agregat tabel itu sendiri di bawah lock (PK tanpa DEFAULT — diverifikasi di DB dev) |

#### Cell B4.2 · INSERT

```sql
-- B4.2  work_area  (work_area/service.py:69-72)   ($1 = new_id, $2 = name)
INSERT INTO fund.workarea (workareaid, workareaname) VALUES ($1, $2);
-- B4.2  field_of_work  (field_of_work/service.py:73-76)   ($1 = new_id, $2 = name, $3 = npwz_code or NULL)
INSERT INTO fund.fieldofwork (fworkid, fworkname, fnpwzcode) VALUES ($1, $2, $3);
```

| Tabel · kolom | Nilai | Asal |
|---|---|---|
| `fund.workarea.workareaid` / `fund.fieldofwork.fworkid` | `new_id` | B4.1 |
| `fund.workarea.workareaname` / `fund.fieldofwork.fworkname` | `body.name` (trim) | payload |
| `fund.fieldofwork.fnpwzcode` | `body.npwz_code or NULL` | payload (`''` → `NULL`) |
| `fund.workarea.workareacode` / `fund.fieldofwork.fworkcode` | – (tidak diisi → `NULL`; default kolom `NULL::varchar`) | – |

#### Cell B4.3 · UPDATE

```sql
-- B4.3  work_area   ($1 = name, $2 = id)       work_area/service.py:86-89  — workareacode TIDAK disentuh (parity legacy)
UPDATE fund.workarea SET workareaname = $1 WHERE workareaid = $2;
-- B4.3a field_of_work, npwz_code dikirim   ($1 = name, $2 = npwz_code or NULL, $3 = id)   field_of_work/service.py:89-93
UPDATE fund.fieldofwork SET fworkname = $1, fnpwzcode = $2 WHERE fworkid = $3;
-- B4.3b field_of_work, npwz_code tidak dikirim   ($1 = name, $2 = id)   :95-99
UPDATE fund.fieldofwork SET fworkname = $1 WHERE fworkid = $2;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `…name` | `body.name` | payload |
| `fnpwzcode` | `body.npwz_code or NULL` (B4.3a) / dipertahankan (B4.3b) | payload / tidak diubah |
| `workareacode`, `fworkcode` | tidak diubah | – |

#### Cell B4.4 · DELETE

```sql
-- B4.4   ($1 = id)   work_area/service.py:105 · field_of_work/service.py:114
DELETE FROM fund.workarea WHERE workareaid = $1;
DELETE FROM fund.fieldofwork WHERE fworkid = $1;
```

> Output: 1 baris tabel master (I/U/D); audit BFF 1 baris `isf_auth.audit_log` sesudah commit (di DB auth, di luar transaksi bisnis).

<a id="cell-b5"></a>
### Cell B5 · Query baca

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3)

```sql
-- B5.a  list work_area   work_area/service.py:23-46   ($1 = '%lower(search)%' bila ada search; ESCAPE '\')
SELECT CAST(COUNT(*) AS INTEGER) AS c FROM fund.workarea [WHERE LOWER(COALESCE(workareaname, '')) LIKE $1 ESCAPE '\'];
SELECT workareaid AS work_area_id, workareacode AS code, workareaname AS name FROM fund.workarea
[WHERE …] ORDER BY workareaname, workareaid LIMIT $n OFFSET $m;
-- B5.b  list field_of_work   field_of_work/service.py:26-49
SELECT fworkid AS field_of_work_id, fworkcode AS code, fworkname AS name, fnpwzcode AS npwz_code FROM fund.fieldofwork
[WHERE LOWER(COALESCE(fworkname, '')) LIKE $1 ESCAPE '\'] ORDER BY fworkname, fworkid LIMIT $n OFFSET $m;
-- B5.c  detail by id: SELECT yang sama + WHERE workareaid|fworkid = $1
```

Karakter `\ % _` pada pencarian di-escape (`escape_like`, `common.py:46-48`). `total_pages = ceil(total/page_size)` atau 0 bila total 0 (`common.py:51-52`).

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: B3, B4

| Kondisi | HTTP / kode | Data DB |
|---|---|---|
| Tanpa menu/aksi | 403 `MENU_DENIED` (BFF) | – |
| DB down | 503 `DB_UNAVAILABLE` | – |
| Nama kosong / > batas / `npwz_code` bukan 0–3 digit | 422 (validasi pydantic/FastAPI) | – |
| Nama duplikat (case-insensitive, trim) | 409 `DUPLICATE_NAME` | – (rollback; `id` MAX+1 tidak terpakai) |
| ID tidak ada (ubah/hapus/detail) | 404 `NOT_FOUND` | – |
| Hapus saat dipakai donatur individu | 409 `IN_USE` | – |
| Tambah sukses | 201 `{work_area_id|field_of_work_id, name}` | 1 I + audit |
| Ubah sukses | 200 `{id, name}` | 1 U + audit |
| Hapus sukses | 200 `{id}` | 1 D + audit |

---

## Matriks skenario → data terbentuk

| Skenario | `fund.workarea` / `fund.fieldofwork` | `isf_auth.audit_log` |
|---|---|---|
| Tambah nama baru | 1 I (`id=MAX+1`, kode `NULL`) | 1 I `fund_*_created` |
| Tambah nama yang sudah ada (beda huruf/spasi) | – (409) | – |
| Ubah nama (Kantor Wilayah) | 1 U (`workareaname`) | 1 I `fund_work_area_updated` |
| Ubah Bidang Pekerjaan, `npwz_code` dikirim | 1 U (`fworkname`, `fnpwzcode`) | 1 I |
| Ubah Bidang Pekerjaan, tanpa `npwz_code` | 1 U (`fworkname` saja) | 1 I |
| Hapus, tak dipakai `fund.individualdonor` | 1 D | 1 I `fund_*_deleted` |
| Hapus, dipakai | – (409 `IN_USE`) | – |
| Dua POST paralel dengan nama sama | 1 I (yang kedua 409 karena lock + `_assert_unique` sesudah lock) | 1 I |

## Keterlacakan

| Langkah | Cell | File:baris | SQL label |
|---|---|---|---|
| Muat daftar | A3 | `FieldOfWorkView.vue:49-65` (`loadData`), `WorkAreaView.vue:48-65` | B5.a–c |
| Simpan | A4 | `FieldOfWorkView.vue:110-135`, `WorkAreaView.vue:106-` | – |
| Hapus | A5 | `FieldOfWorkView.vue:137-150`, `WorkAreaView.vue:129-140` | – |
| BFF CRUD + audit | B1 | `bff-api/…/parameter.py:24-104` | – |
| Model | B2 | `work_area/schema.py`, `field_of_work/schema.py` | – |
| Unik / ada / dipakai | B3 | `work_area/service.py:54-61,91-105`, `field_of_work/service.py:57-64,101-114` | B3.a–c |
| ID + lock | B4.1 | `parameter/common.py:55-62` | B4.0, B4.1 |
| INSERT / UPDATE / DELETE | B4.2–B4.4 | `work_area/service.py:64-105`, `field_of_work/service.py:67-114` | B4.2–B4.4 |
| Seed hak | – | `infra/db/migrations/seed/seed-menu-fundraising-parameter.sql:26-32` | – |
| E2E | – | `/testing/api-e2e/e2e-fund-parameter-master.sh` | – |

## Catatan review

1. ⚠ **Pemeriksaan "dipakai" hanya ke `fund.individualdonor`** (B3.c). Kolom yang sama (`workareaid`, `workareaidinitial`, `fworkid`) juga ada di `transaction.individualdonor`, `program.individualdonor`, `transaction.workarea`/`transaction.fieldofwork` dan `fund.tmp_area` (semuanya **BASE TABLE**, hasil `information_schema` DB dev). Menghapus master yang masih dirujuk tabel-tabel itu tidak ditolak (tidak ada FK; `fund.*` hanya PK). Apakah tabel di schema `transaction`/`program` merupakan salinan/legacy yang masih dibaca modul lain **tidak diverifikasi**.
2. ⚠ **`MAX+1` bergantung pada advisory lock dalam proses api-python yang sama kunci** (`7001001/7001002`); jalur legacy atau skrip yang menulis tabel ini tanpa lock bisa menghasilkan ID bentrok (PK akan menolak; tidak ada retry). Sequence tabel tidak dipakai (dokumentasi `common.py:3-5`).
3. ⚠ **Kode master tidak pernah diisi/diubah**: `workareacode` / `fworkcode` tetap `NULL` untuk baris baru (INSERT tidak mengisinya) dan tidak bisa diubah dari UI. Kolom "Kode" di tabel FE akan kosong untuk data baru. Dokumen sumber (`field_of_work/schema.py` docstring) menyebut 4 dari 11 bidang pekerjaan tanpa kode NPWZ sehingga NPWZ donor tidak dapat dibuat — pengisian `npwz_code` adalah satu-satunya jalur perbaikan.
4. ⚠ **Keunikan nama hanya di level aplikasi** (B3.a, di bawah lock). Tidak ada unique constraint DB pada nama (hanya PK). Penulisan di luar jalur ini bisa menghasilkan duplikat.
5. ⚠ **Hapus: cek keberadaan & pemakaian lalu DELETE dalam satu transaksi tetapi tanpa `FOR UPDATE` pada donor** — donor individu yang menunjuk master tepat setelah cek (B3.c) dan sebelum commit tidak terkunci; jendela sempit (tidak ada FK sebagai pengaman).
6. ⚠ **`npwz_code` kosong pada tambah dikirim `''` oleh FE** (`{name, npwz_code: npwz}`), BE menyimpannya sebagai `NULL` (`body.npwz_code or None`); pada ubah, FE hanya mengirim `npwz_code` bila berubah — mengosongkan field yang sebelumnya berisi akan mengirim `''` → `NULL` (sengaja; perilaku `model_fields_set`).
7. ⚠ **Audit hanya berhasil-lalu-log** (`_audit` menelan exception): kegagalan DB auth membuat perubahan master tanpa jejak audit.
8. ⚠ **Hak tulis hanya ADM berdasarkan seed**, bukan kode: BFF hanya menegakkan aksi per menu (`tambah/edit/hapus`); bila seed `role_menu` di-apply ulang atau diubah, kontrol berubah. Seed `view` juga diberikan ke PHP, SPVPHP, SPVADM.
9. Master bersifat global per DB (tanpa `branch_code`): perubahan satu cabang berlaku untuk semua cabang.
