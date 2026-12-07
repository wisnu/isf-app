# TSD Program — Parameter: Jenis Program, Program Penyaluran, Bidang Pekerjaan, Rincian Biaya Realisasi (`program.productgroup` · `product` · `worksector` · `costitem`)

| Item | Nilai |
|---|---|
| Dokumen | TSD Program 01 · master parameter Program / Penyaluran (review DB yang di-INSERT/UPDATE/DELETE & alur proses) |
| Fungsi | Empat master CRUD: **Jenis Program** (`program-type`), **Program Penyaluran** (`program`), **Bidang Pekerjaan** (`work-sector`), **Rincian Biaya Realisasi** (`cost-item`) |
| Portal Zakat | Ya (DB dev `mziss_laz_dev`, prod `mziss_laz`, schema `program`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `distribution.parameter.program-type` · `distribution.parameter.program` · `distribution.parameter.work-sector` · `distribution.parameter.cost-item` — `web-vue/src/shared/constants/menu-keys.ts:94-97`. **Tidak ada sub-key** `.create/.edit/.delete`; aksi diturunkan dari HTTP method (lihat [Cell B1](#cell-b1)) |
| Tabel utama | `program.productgroup` (Jenis Program) · `program.product` (Program Penyaluran) · `program.worksector` · `program.costitem`. Sequence: `program.seq_productgroup`, `seq_product`, `seq_worksector`, `seq_costitem` |
| Otorisasi | **Tidak** memakai `otorisasi.submission` — tulis langsung (INSERT/UPDATE/DELETE) saat request diterima |
| File acuan FE | `web-vue/src/modules/distribution/views/parameter/{ProgramTypeView,DistributionProgramView,WorkSectorView,CostItemView}.vue`, `routes.ts:114-137`, `menu.ts:13-22` |
| File acuan BFF | `bff-api/app/modules/distribution/parameter.py` (4 router, 375 baris) |
| File acuan api-python | `api-python/app/modules/distribution/parameter/{program_type,program,work_sector,cost_item}/{router,schema,service}.py` |

**Ringkasan.**
1. Empat layar identik pola: tabel + pencarian (debounce 300 ms) + Paginator di atas + modal Tambah/Ubah/Hapus (satu halaman, tanpa route terpisah).
2. BFF hanya `require_menu(<menu_key>)` + `current_user_id_or_401` lalu meneruskan ke api-python. **Tidak ada** scoping cabang (master global, tabel tanpa `branchcode`) dan **tidak ada** penimpaan field identitas (tabel tidak punya kolom user/tanggal input).
3. api-python: validasi (kode unik case-insensitive, FK logis) dengan SELECT terpisah → INSERT/UPDATE/DELETE **satu statement per request** (tanpa `conn.transaction()` — satu statement sudah atomik; lihat [Cell B4](#cell-b4)). Tidak ada constraint UNIQUE/FK di DB (hanya PK) sehingga keunikan dijaga **hanya oleh kode**.
4. `Jenis Program` adalah induk `Program Penyaluran` (`product.productgroupid`); `Program Penyaluran` dipakai oleh Program Rutin/Non Rutin & Realisasi ([05](05-program-regular-non-regular.md), [07](07-realization.md)); `Rincian Biaya` dipakai Pengembalian Realisasi ([08](08-realization-return.md)); `Bidang Pekerjaan` dipakai master Mustahiq individu ([02](02-mustahiq.md)).
5. ⚠ Hasil verifikasi ke DB dev: **hapus Program Penyaluran selalu gagal (500)** karena SQL guard memakai kolom yang tidak ada — lihat [Catatan review](#catatan-review).

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue (views/parameter/*.vue)"]
        F1["Mount: GET list (+ GET program-type/lookup khusus Program)"]
        F2["Modal Tambah / Ubah<br/>validasi wajib isi → POST / PUT"]
        F3["Modal Hapus → DELETE"]
    end
    subgraph BFF["BFF · bff-api parameter.py"]
        B1["require_menu(menu_key)<br/>aksi dari method: GET=view POST=tambah PUT=edit DELETE=hapus"]
        B2["session_json(request) — body diteruskan apa adanya<br/>(tanpa force_branch, tanpa scope)"]
    end
    subgraph API["api-python parameter/*/router+service"]
        A1["Pydantic body (CreateUpdate…Body)"]
        A2["Validasi: enum, kode unik, FK induk, guard pemakaian"]
        A3["nextval(seq) → INSERT / UPDATE / DELETE (1 statement)"]
    end
    subgraph DB["PostgreSQL · schema program"]
        D1[("productgroup")]
        D2[("product")]
        D3[("worksector")]
        D4[("costitem")]
    end
    F1 --> B1
    F2 --> B1 --> B2 --> A1 --> A2 --> A3
    F3 --> B1 --> A2
    A3 --> D1
    A3 --> D2
    A3 --> D3
    A3 --> D4
    D1 -. "FK logis productgroupid" .-> D2
```

Tidak ada fase sebelum/sesudah approve (tanpa maker-checker). Satu request = satu perubahan permanen.

| Fase | FE | Data yang terbentuk |
|---|---|---|
| Baca | `loadData()` saat mount & saat cari/ganti halaman | – (SELECT) |
| Simpan | `saveForm()` → POST/PUT | 1 baris INSERT/UPDATE pada tabel master |
| Hapus | `confirmDelete()` → DELETE | 1 baris DELETE (bila lolos guard) |

## Daftar cell

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen (per parameter) | FE | A1 | A3 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan (payload) | FE → SIMPAN | A3 | B1 |
| [A5](#cell-a5) | Aksi lain: list/paging/cari, ubah, hapus | FE | A2 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4/A5 | B2 |
| [B2](#cell-b2) | Model input (pydantic) | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B5 |
| [B4](#cell-b4) | Batas transaksi & urutan tulis | SIMPAN | B3 | B5 |
| [B5.1](#cell-b5-1) | Jenis Program → `productgroup` (I/U/D) | POSTING | B3 | Bn |
| [B5.2](#cell-b5-2) | Program Penyaluran → `product` (I/U/D) | POSTING | B3 | Bn |
| [B5.3](#cell-b5-3) | Bidang Pekerjaan → `worksector` (I/U/D) | POSTING | B3 | Bn |
| [B5.4](#cell-b5-4) | Rincian Biaya → `costitem` (I/U/D) | POSTING | B3 | Bn |
| [Bn](#cell-bn) | Hasil & error | HASIL | B5 | – |

---

# Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 FE · dari: menu sidebar grup **Parameter** · lanjut: [A2](#cell-a2)

| Parameter | Path | Route name | `meta.menu_key` | Komponen | Rujukan |
|---|---|---|---|---|---|
| Jenis Program | `/distribution/parameter/program-type` | `distribution-parameter-program-type` | `distribution.parameter.program-type` | `ProgramTypeView.vue` | `routes.ts:114-119` |
| Program Penyaluran | `/distribution/parameter/program` | `distribution-parameter-program` | `distribution.parameter.program` | `DistributionProgramView.vue` | `routes.ts:120-125` |
| Bidang Pekerjaan | `/distribution/parameter/work-sector` | `distribution-parameter-work-sector` | `distribution.parameter.work-sector` | `WorkSectorView.vue` | `routes.ts:126-131` |
| Rincian Biaya Realisasi | `/distribution/parameter/cost-item` | `distribution-parameter-cost-item` | `distribution.parameter.cost-item` | `CostItemView.vue` | `routes.ts:132-137` |

```python
# guards.ts:25-29 (beforeEach)
if route.meta.menu_key and auth.user and not auth.hasMenu(route.meta.menu_key):
    redirect(name='dashboard', query={'denied': menu_key})      # hasMenu = ada baris menus[] dengan menu_key itu
# auth.hasMenu hanya mengecek KEBERADAAN key (auth.store.ts:55-57), bukan aksi view/tambah/edit/hapus
```

- Sidebar: `menu.ts:13-22` (grup `parameter`, 4 item) difilter oleh `auth.menus` (`menu_key` tiap item).
- **Aksi create/edit/delete**: tombol **Tambah / Ubah / Hapus selalu tampil** untuk siapa pun yang boleh membuka halaman — tidak ada `v-if` berbasis aksi. Enforcement aksi hanya di BFF (`require_menu` menurunkan aksi dari method, [B1](#cell-b1)); user tanpa aksi `tambah/edit/hapus` melihat error `MENU_DENIED` di dalam modal. ⚠ lihat Catatan review #9.
- Menu key terdaftar di registry `MENU_KEYS` (`menu-keys.ts:94-97`) dan dipakai sebagai literal di `routes.ts` (bukan konstanta).

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen (per parameter)

Semua layar memakai komponen: `PageHeader`, `Button`, `Input`, `Select`, `Modal`, `TablePagination` (`@/shared/components/*`), `api`/`ApiError` (`shared/api/client.ts`), `useToast`. Pola layar:

- Header `PageHeader` + tombol **Tambah** (`openCreate`).
- Toolbar: input cari (debounce 300 ms, reset `page=1`).
- Baris pagination **di atas** tabel: teks "`X–Y dari Z data`" + `TablePagination` (prev/next + `update:page-size`). Default `pageSize = 25`.
- Tabel `<table>` biasa (bukan PrimeVue DataTable), kolom **Aksi** berisi ikon Ubah & Hapus.
- Modal Tambah/Ubah (`modalMode` `create|edit`) dan modal Hapus (`delete`). Error validasi/server ditampilkan **di dalam modal** (`modalError`), bukan toast; toast hanya untuk sukses.

#### A2.1 Jenis Program — `ProgramTypeView.vue`

Kolom tabel: Kode · Nama Jenis Program · Deskripsi · Status (badge Aktif/Non Aktif) · Aksi (`:220-224`).

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Rujukan |
|---|---|---|---|---|---|---|
| Kode | `form.code` | string | Ya | `trim()` tidak kosong → "Kode jenis program wajib diisi."; `maxlength=10`; tampil `uppercase` (CSS) | `Input` | `:122,277` |
| Nama Jenis Program | `form.name` | string | Ya | "Nama jenis program wajib diisi."; `maxlength=50` | `Input` | `:123,281` |
| Deskripsi | `form.description` | string | Tidak | `maxlength=200`; dikirim `null` bila kosong | `textarea` | `:285` |
| Status | `form.status` | `'A'`/`'N'` | – (default `'A'`) | – | `Select` | `:289-292` |

#### A2.2 Program Penyaluran — `DistributionProgramView.vue`

Kolom tabel: Kode · Nama Program · Jenis Program (Rutin/Non Rutin) · Grup (nama jenis program) · Jenis Dana · Status · Aksi (`:293-299`).

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Rujukan |
|---|---|---|---|---|---|---|
| Kode Program | `form.code` | string | Ya | "Kode program wajib diisi."; `maxlength=20` | `Input` | `:186,352` |
| Status | `form.status` | `'A'`/`'N'` | – (default `'A'`) | – | `Select` | `:355-360` |
| Nama Program | `form.name` | string | Ya | "Nama program wajib diisi."; `maxlength=100` | `Input` | `:187,364` |
| Grup Program (Jenis Program) | `form.program_group_id` | number | Ya | "Jenis program (group) wajib dipilih." | `SearchSelect` (opsi dari lookup, [A3](#cell-a3)) | `:188,368` |
| Bentuk Program | `form.program_type` | `'R'`/`'N'` (Rutin / Non Rutin) | Ya (default `'R'`) | "Bentuk program wajib dipilih." | `Select` (`PROGRAM_TYPE_OPTIONS`) | `:189` |
| Jenis Dana | `form.fund_category` | `'Z'`/`'I'`/`'W'`/`'A'`/`'N'` (Zakat/Infaq/Wakaf/Amil/Non Halal; default `'Z'`) | Ya | "Jenis dana wajib dipilih." | `Select` (`FUND_CATEGORY_OPTIONS`) | `:190` |
| Keterangan | `form.description` | string | Tidak | `maxlength=200`; `null` bila kosong | `textarea` | `:390` |

Saat **Ubah**, modal menampilkan "Memuat data..." sampai `GET /program/{id}` selesai (`openEdit`, `:160-175`); form diisi dari detail (bukan dari baris tabel) karena `description` tidak ada di list.

#### A2.3 Bidang Pekerjaan — `WorkSectorView.vue`

Kolom tabel: Kode · Nama Bidang Pekerjaan · Aksi (`:204-206`). Status **tidak** ditampilkan di tabel.

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Rujukan |
|---|---|---|---|---|---|---|
| Kode | `form.code` | string | Ya | "Kode bidang pekerjaan wajib diisi."; `maxlength=10` | `Input` | `:114,244` |
| Nama Bidang Pekerjaan | `form.name` | string | Ya | "Nama bidang pekerjaan wajib diisi."; `maxlength=100` | `Input` | `:115,248` |
| Status | `form.status` | `'A'`/`'N'` | – | **tidak ada kontrol di modal** (hanya state & payload, `:119`); create selalu `'A'`, edit mengirim ulang nilai baris | – | `:119,236-262` |

> ⚠ Status Bidang Pekerjaan tidak dapat diubah dari UI (modal hanya Kode & Nama; status juga tidak tampil di tabel).

#### A2.4 Rincian Biaya Realisasi — `CostItemView.vue`

Kolom tabel: Kode · Deskripsi Rincian Biaya · Aksi (`:202-204`).

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen | Rujukan |
|---|---|---|---|---|---|---|
| Kode | `form.code` | string | Ya | "Kode rincian biaya wajib diisi."; `maxlength=3` | `Input` | `:112,242` |
| Deskripsi | `form.description` | string | Ya | "Deskripsi rincian biaya wajib diisi."; `maxlength=200` | `Input` | `:113,246` |

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 FE · dari: [A2](#cell-a2) · lanjut: [A4](#cell-a4)

| Layar | Kapan | Endpoint BFF | Dipakai untuk | Rujukan |
|---|---|---|---|---|
| Semua 4 layar | `onMounted`, tiap ganti halaman / ukuran halaman / pencarian | `GET /api/distribution/parameter/<program-type\|program\|work-sector\|cost-item>?page&page_size[&search]` | Isi tabel + total record | `loadData()` (`ProgramTypeView.vue:51-67`, `DistributionProgramView.vue:93-109`, `WorkSectorView.vue:49-65`, `CostItemView.vue:48-64`) |
| Program Penyaluran | `onMounted` | `GET /api/distribution/parameter/program-type/lookup` | Opsi `SearchSelect` Grup Program (`program_type_id`, `name`) — hanya jenis program aktif | `loadProgramTypeOptions()` `DistributionProgramView.vue:81-91`, dipanggil `:235-238`. Gagal → opsi dikosongkan (catch senyap) |
| Program Penyaluran (Ubah) | klik Ubah | `GET /api/distribution/parameter/program/{program_id}` | Isi form edit (termasuk `description`) | `:167` |

Tidak ada data awal lain. Konstanta enum (`PROGRAM_TYPE_OPTIONS`, `FUND_CATEGORY_OPTIONS`) di-hardcode di FE (`DistributionProgramView.vue:48-61`) dan di BE (`program/schema.py:7-9`).

<a id="cell-a4"></a>
### Cell A4 · Simpan (payload)

> 🧭 FE → SIMPAN · dari: [A3](#cell-a3) · lanjut: [B1](#cell-b1)

```python
def saveForm():
    if kolom wajib kosong: modalError = pesan; return            # validasi FE (A2)
    modalLoading = True; modalError = None
    try:
        payload = {...}                                          # lihat contoh di bawah
        if modalMode == 'create':
            api.post('/api/distribution/parameter/<x>', payload); toast.success('... berhasil ditambahkan.')
        else:
            api.put('/api/distribution/parameter/<x>/{id}', payload); toast.success('... berhasil diperbarui.')
        closeModal(); loadData()                                 # refresh tabel
    except ApiError as e: modalError = e.message                 # tampil di dalam modal
    finally: modalLoading = False                                # tombol "Menyimpan..." nonaktif selama proses
```

Contoh payload (nama field asli):

```json
// POST/PUT /api/distribution/parameter/program-type      (ProgramTypeView.vue:127-132)
{ "code": "BS", "name": "Beasiswa", "description": null, "status": "A" }

// POST/PUT /api/distribution/parameter/program           (DistributionProgramView.vue:194-203)
{ "code": "BSW01", "name": "Beasiswa Sekolah", "description": null,
  "program_type": "R", "program_group_id": 3, "fund_category": "Z", "status": "A" }

// POST/PUT /api/distribution/parameter/work-sector       (WorkSectorView.vue:119)
{ "code": "WS01", "name": "Petani", "status": "A" }

// POST/PUT /api/distribution/parameter/cost-item         (CostItemView.vue:117)
{ "code": "TRN", "description": "Transport" }
```

| Respons / error | Penanganan FE |
|---|---|
| 2xx (`201` untuk POST) | Toast sukses, modal tutup, `loadData()` |
| 400 `VALIDATION_ERROR` (pesan bisnis api-python, mis. kode sudah dipakai) | `modalError = e.message` (inline di modal) |
| 401 `UNAUTHORIZED` | `client.ts:40` memicu `unauthorizedHandler` → ke login |
| 403 `MENU_DENIED` | `modalError` = "Menu '…' (aksi '…') tidak diizinkan" |
| 422 (body tidak lengkap/tipe salah dari Pydantic) | `modalError = e.message` |
| 500 `INTERNAL_ERROR` | `modalError` = pesan generik dari `safe_error` |
| Kegagalan jaringan non-`ApiError` | `modalError = 'Gagal menyimpan data.'` |

Tidak ada status 409 di modul ini (kode duplikat dikembalikan 400).

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 FE · dari: [A2](#cell-a2) · lanjut: [B1](#cell-b1)

| Aksi | Fungsi FE | Endpoint | Catatan |
|---|---|---|---|
| List / paging / cari | `loadData()`, `prevPage/nextPage/changePageSize`, `watch(searchInput)` | `GET .../<x>` | Debounce 300 ms; param `search` dikirim bila tidak kosong |
| Ubah | `openEdit(row)` | Jenis Program, Bidang Pekerjaan, Rincian Biaya: form diisi dari **baris tabel** (tanpa GET); Program Penyaluran: `GET .../program/{id}` | `PUT .../<x>/{id}` saat Simpan |
| Hapus | `openDelete(row)` → modal konfirmasi → `confirmDelete()` | `DELETE .../<x>/{id}` | Toast "… berhasil dihapus."; error (mis. guard pemakaian) tampil di modal (`modalError`) |
| Detail / cetak / export | – | – | Tidak ada |

---

# Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 SIMPAN · dari: [A4](#cell-a4)/[A5](#cell-a5) · lanjut: [B2](#cell-b2)

File: `bff-api/app/modules/distribution/parameter.py`. Setiap handler: `Depends(require_menu(<menu_key>))` → `current_user_id_or_401(request)` → proxy ke api-python → `JSONResponse(status_code=downstream.status_code, content=downstream.json())` (status & body api-python diteruskan apa adanya).

| Parameter | Menu key (const) | Route BFF (prefix `/api/distribution/parameter/…`) | Target api-python (`/api/distribution/parameter/…`) | Baris |
|---|---|---|---|---|
| Jenis Program | `_MENU_PROGRAM_TYPE` (`:12`) | `GET /program-type/lookup` · `GET /program-type` · `GET /program-type/{id}` · `POST` · `PUT /{id}` · `DELETE /{id}` | idem path yang sama | `:20,32,50,63,76,94` |
| Program Penyaluran | `_MENU_PROGRAM` (`:113`) | `GET /program` · `GET /program/{id}` · `POST` · `PUT /{id}` · `DELETE /{id}` | idem | `:121,139,152,165,183` |
| Bidang Pekerjaan | `_MENU_WORK_SECTOR` (`:202`) | `GET /work-sector` · `GET /{id}` · `POST` · `PUT /{id}` · `DELETE /{id}` | idem | `:210,228,241,254,272` |
| Rincian Biaya | `_MENU_COST_ITEM` (`:291`) | `GET /cost-item` · `GET /{id}` · `POST` · `PUT /{id}` · `DELETE /{id}` | idem | `:299,317,330,343,361` |

```python
# require_menu(menu_key)  — action=None  (services/auth.py:359-404)
action = METHOD_ACTION[request.method]        # GET/HEAD/OPTIONS→'view', POST→'tambah', PUT/PATCH→'edit', DELETE→'hapus'
menus  = get_menus_for_roles(session.roles)   # snapshot role_menu_permission
if not menus_allow(menus, menu_key, action):  # ada baris menu_key dengan action itu?
    audit.log('menu_denied', payload={menu_key, action, endpoint})
    raise 403 MENU_DENIED  # "Menu '<key>' (aksi '<aksi>') tidak diizinkan"
```

| Hal | Perilaku |
|---|---|
| Penimpaan field oleh BFF | `session_json(request)` (tanpa argumen lain) → `apply_session`: key di `IDENTITY_FIELDS` (mis. `created_by`) bila ada di body ditimpa user session; `branch_field='branch_code'` hanya di-resolve **jika key ada di body** (`force_branch=False`). Payload parameter tidak memuat field tersebut → body diteruskan **apa adanya** (`session_ctx.py:112-130,81-110`) |
| Scoping cabang | **Tidak ada** (`branch_scope`/`scoped_path` tidak dipakai; tabel master global) |
| DELETE | body `{}` + `method='DELETE'` via `post_api_python` |
| Query list | hanya `search`, `page` (≥1), `page_size` (1–500, default 25) yang diteruskan |
| Pembeda 404 | `GET /{id}` tidak ada → api-python `HTTPException(404, detail=…)` diteruskan |

<a id="cell-b2"></a>
### Cell B2 · Model input (pydantic)

> 🧭 SIMPAN · dari: [B1](#cell-b1) · lanjut: [B3](#cell-b3)

Router api-python (`<x>/router.py`): setiap endpoint diawali `if not await ping(): 503 DB_UNAVAILABLE`.

**`CreateUpdateProgramTypeBody`** (`program_type/schema.py:23-27`) — dipakai POST & PUT:

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `code` | `str` | Ya | – | tidak ada (panjang tidak dicek; kolom DB `varchar(10)`) |
| `name` | `str` | Ya | – | tidak ada (DB `varchar(50)`) |
| `description` | `str \| None` | Tidak | `None` | – (DB `varchar(200)`) |
| `status` | `str \| None` | Tidak | `'A'` | tidak divalidasi `A`/`N` (DB `varchar(1)`) |

**`CreateUpdateDistributionProgramBody`** (`program/schema.py:39-46`):

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `code` | `str` | Ya | – | – (DB `product.productcode varchar(20)`) |
| `name` | `str` | Ya | – | – (DB `productname varchar(100)`) |
| `description` | `str \| None` | Tidak | `None` | – (DB `varchar(200)`) |
| `program_type` | `str` | Ya | – | di service: harus `'R'`/`'N'` |
| `program_group_id` | `int` | Ya | – | di service: harus ada di `productgroup` |
| `fund_category` | `str` | Ya | – | di service: `'Z','I','W','A','N'` |
| `status` | `str \| None` | Tidak | `'A'` | tidak divalidasi |

**`CreateUpdateWorkSectorBody`** (`work_sector/schema.py:21-24`): `code: str` (wajib), `name: str` (wajib), `status: str | None = 'A'`. DB: `workcode varchar(10)`, `workname varchar(100)`, `statusaktif varchar(1)`.

**`CreateUpdateCostItemBody`** (`cost_item/schema.py:16-18`): `code: str` (wajib), `description: str` (wajib). DB: `costitemcode varchar(3)`, `costitemdescription varchar(200)`.

Query list: `search` `max_length=100`, `page ≥ 1`, `page_size` 1–500 (router tiap parameter).

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 SIMPAN · dari: [B2](#cell-b2) · lanjut: [B5.x](#cell-b5-1) (gagal → [Bn](#cell-bn))

Semua pelanggaran = `raise ValueError(<pesan>)` → router: `400 {"error": {"code": "VALIDATION_ERROR", "message": <pesan>}}`.

#### B3.1 Jenis Program (`program_type/service.py`)

```python
# create (:104-110)
existing = sql("B3.1.a", code=body.code)                    # kode unik (case-insensitive)
if existing: tolak(400, 'VALIDATION_ERROR', f'Kode jenis program "{code}" sudah digunakan')

# update (:129-146)
row = sql("B3.1.b", id=program_type_id)
if not row: tolak(400, 'VALIDATION_ERROR', 'Jenis program tidak ditemukan')     # bukan 404
conflict = sql("B3.1.c", code=body.code, id=program_type_id)
if conflict: tolak(400, 'VALIDATION_ERROR', f'Kode jenis program "{code}" sudah digunakan')

# delete (:166-179)
row = sql("B3.1.b", id=program_type_id)
if not row: tolak(400, ..., 'Jenis program tidak ditemukan')
used = sql("B3.1.d", id=program_type_id)
if used: tolak(400, ..., 'Jenis program tidak dapat dihapus karena masih digunakan oleh program penyaluran')
```

```sql
-- B3.1.a  (create)
SELECT productgroupid FROM program.productgroup WHERE LOWER(productgroupcode) = LOWER($1);
-- B3.1.b  (update & delete)
SELECT productgroupid FROM program.productgroup WHERE productgroupid = $1;
-- B3.1.c  (update: bentrok kode dengan baris lain)
SELECT productgroupid FROM program.productgroup
WHERE LOWER(productgroupcode) = LOWER($1) AND productgroupid != $2;
-- B3.1.d  (delete: guard pemakaian — hanya cek product)
SELECT productid FROM program.product WHERE productgroupid = $1 LIMIT 1;
```

> Guard hapus **tidak** mengecek `program.proposal.productgroupid` (kolom itu ada) → ⚠ #4.

#### B3.2 Program Penyaluran (`program/service.py`)

```python
# create (:130-148) ; update (:172-200) memakai urutan cek yang sama (setelah cek 'tidak ditemukan')
if body.program_type not in ('R','N'):            tolak(400, ..., 'Bentuk program harus R (Rutin) atau N (Non Rutin)')
if body.fund_category not in ('Z','I','W','A','N'): tolak(400, ..., 'Jenis dana tidak valid')
dup = sql("B3.2.a", code=body.code)               # update: sql("B3.2.b", code, id) (kode bentrok baris lain)
if dup: tolak(400, ..., f'Kode program "{code}" sudah digunakan')
group_row = sql("B3.2.c", id=body.program_group_id)
if not group_row: tolak(400, ..., 'Jenis program (group) tidak ditemukan')
# update: 'Program penyaluran tidak ditemukan' bila product tidak ada (:176-180)

# delete (:228-246)
if not sql("B3.2.d", id=program_id): tolak(400, ..., 'Program penyaluran tidak ditemukan')
used = sql("B3.2.e", id=program_id)               # ⚠ SQL ini error di DB (kolom productid tidak ada)
if used: tolak(400, ..., 'Program tidak dapat dihapus karena sudah digunakan dalam transaksi realisasi')
```

```sql
-- B3.2.a
SELECT productid FROM program.product WHERE LOWER(productcode) = LOWER($1);
-- B3.2.b (update)
SELECT productid FROM program.product WHERE LOWER(productcode) = LOWER($1) AND productid != $2;
-- B3.2.c
SELECT productgroupname FROM program.productgroup WHERE productgroupid = $1;
-- B3.2.d
SELECT productid FROM program.product WHERE productid = $1;
-- B3.2.e  (guard hapus, :236-245)
SELECT realizationid FROM program.realization WHERE productid = $1
UNION ALL
SELECT realizationmemoid FROM program.realizationmemo WHERE productid = $1
LIMIT 1;
-- ⚠ Hasil prepare() di DB dev: ERROR UndefinedColumnError: column "productid" does not exist
--   (program.realization & program.realizationmemo tidak punya kolom productid)
```

#### B3.3 Bidang Pekerjaan (`work_sector/service.py`)

```python
# create (:95-101): kode unik   → 'Kode bidang pekerjaan "{code}" sudah digunakan'
# update (:118-132): 'Bidang pekerjaan tidak ditemukan' ; bentrok kode (workid != $2)
# delete (:150-156): hanya 'Bidang pekerjaan tidak ditemukan' — TANPA guard pemakaian
```

```sql
-- B3.3.a  create
SELECT workid FROM program.worksector WHERE LOWER(workcode) = LOWER($1);
-- B3.3.b  update & delete
SELECT workid FROM program.worksector WHERE workid = $1;
-- B3.3.c  update bentrok
SELECT workid FROM program.worksector WHERE LOWER(workcode) = LOWER($1) AND workid != $2;
```

#### B3.4 Rincian Biaya (`cost_item/service.py`)

```python
# create (:92-98): kode unik → 'Kode rincian biaya "{code}" sudah digunakan'
# update (:114-128): 'Rincian biaya tidak ditemukan' ; bentrok kode (costitemid != $2)
# delete (:144-157): not found ; guard realizationcost → 'Rincian biaya tidak dapat dihapus karena masih digunakan dalam transaksi realisasi'
```

```sql
-- B3.4.a  create
SELECT costitemid FROM program.costitem WHERE LOWER(costitemcode) = LOWER($1);
-- B3.4.b  update & delete
SELECT costitemid FROM program.costitem WHERE costitemid = $1;
-- B3.4.c  update bentrok
SELECT costitemid FROM program.costitem WHERE LOWER(costitemcode) = LOWER($1) AND costitemid != $2;
-- B3.4.d  delete guard (prepare() di DB dev: OK)
SELECT realizationcostid FROM program.realizationcost WHERE costitemid = $1 LIMIT 1;
```

<a id="cell-b4"></a>
### Cell B4 · Batas transaksi & urutan tulis (pengganti "simpan submission")

> 🧭 SIMPAN · dari: [B3](#cell-b3) · lanjut: [B5.x](#cell-b5-1)

Modul ini **tidak** memakai `otorisasi.submission` (mekanisme maker-checker dijelaskan di [../finance/00-authorization.md](../finance/00-authorization.md) — tidak berlaku di sini) dan tidak memakai limit nominal. Urutan tulis per request:

```python
# create (pola sama untuk 4 parameter)
validasi(B3)                                   # SELECT terpisah via fetch_one (pool, koneksi lain)
async with get_pool().acquire() as conn:       # TANPA conn.transaction()
    new_id = await conn.fetchval("SELECT nextval('program.seq_<x>')")
    await conn.execute("INSERT INTO program.<x> ...")      # 1 statement = autocommit atomik
return new_id

# update  : validasi → async with acquire(): conn.execute("UPDATE ...")        # 1 statement
# delete  : validasi (+guard) → async with acquire(): conn.execute("DELETE ...") # 1 statement
```

| Aspek | Perilaku |
|---|---|
| Batas transaksi | Tidak ada transaksi eksplisit; `nextval` dan `INSERT` adalah dua statement autocommit terpisah (kegagalan INSERT setelah `nextval` menyisakan **lubang nomor ID**, tanpa efek lain) |
| Lock | Tidak ada `FOR UPDATE`; cek-lalu-tulis tidak atomik |
| Keunikan kode | Hanya SELECT `LOWER(code)=LOWER($1)` sebelum INSERT; DB tidak punya UNIQUE (`\d` hanya PK) → dua request bersamaan dapat menyisipkan kode kembar ⚠ #7 |
| Idempotensi | Tidak ada; POST ulang = ditolak "kode sudah digunakan" (jika kode sama) |
| Riwayat/audit | Tidak ada `transhistoryofchanges` / audit tabel; tidak ada kolom user/tanggal input di 4 tabel |
| Status | Tidak ada status alur; `statusaktif`/`status` hanyalah flag Aktif(`A`)/Non Aktif(`N`) |

<a id="cell-b5-1"></a>
### Cell B5.1 · Jenis Program → `program.productgroup`

> 🧭 POSTING · dari: [B3.1](#cell-b3) · lanjut: [Bn](#cell-bn)

```python
def create_program_type(body):
    validasi(B3.1)
    id = nextval('program.seq_productgroup')
    sql("B5.1.a", id, code=body.code.upper(), name=body.name,
        description=body.description or '', status=body.status or 'A')
    return id

def update_program_type(id, body):
    validasi(B3.1)
    sql("B5.1.b", ...)   # TIDAK memperbarui program.product.productgroupname (⚠ #5)

def delete_program_type(id):
    validasi(B3.1)       # guard: product.productgroupid
    sql("B5.1.c", id)
```

```sql
-- B5.1.a  INSERT  (program_type/service.py:113-125)
INSERT INTO program.productgroup
    (productgroupid, productgroupcode, productgroupname, description, statusaktif)
VALUES ($1, $2, $3, $4, $5);
-- B5.1.b  UPDATE  (:150-163)
UPDATE program.productgroup SET
    productgroupcode = $1, productgroupname = $2, description = $3, statusaktif = $4
WHERE productgroupid = $5;
-- B5.1.c  DELETE  (:182-185)
DELETE FROM program.productgroup WHERE productgroupid = $1;
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `productgroupid` | `nextval('program.seq_productgroup')` | sequence (hanya INSERT) |
| `productgroupcode` | `body.code.upper()` | `payload.code` (di-UPPERCASE di BE) |
| `productgroupname` | `body.name` | `payload.name` (apa adanya) |
| `description` | `body.description or ''` | `payload.description` (null → `''`) |
| `statusaktif` | `body.status or 'A'` | `payload.status` |
| `transactionproductid` | **tidak diisi** (NULL) | – |

> Output: 1 baris `program.productgroup`. UPDATE/DELETE menyasar 1 baris `WHERE productgroupid`.

<a id="cell-b5-2"></a>
### Cell B5.2 · Program Penyaluran → `program.product`

> 🧭 POSTING · dari: [B3.2](#cell-b3) · lanjut: [Bn](#cell-bn)

```python
def create_distribution_program(body):
    validasi(B3.2)                        # termasuk group_row.productgroupname
    id = nextval('program.seq_product')
    sql("B5.2.a", id, code=body.code.upper(), name=body.name, description=body.description or '',
        producttype=body.program_type, productgroupid=body.program_group_id,
        productgroupname=group_row['productgroupname'],      # denormalisasi nama grup
        fundcategory=body.fund_category, status=body.status or 'A')

def update_distribution_program(id, body):  validasi(B3.2); sql("B5.2.b", ...)   # nama grup di-refresh dari group_row
def delete_distribution_program(id):         validasi(B3.2); sql("B5.2.c", id)    # ⚠ guard error → tidak pernah sampai ke DELETE
```

```sql
-- B5.2.a  INSERT  (program/service.py:154-170)
INSERT INTO program.product
    (productid, productcode, productname, description, producttype,
     productgroupid, productgroupname, fundcategory, status)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9);
-- B5.2.b  UPDATE  (:205-224)
UPDATE program.product SET
    productcode = $1, productname = $2, description = $3, producttype = $4,
    productgroupid = $5, productgroupname = $6, fundcategory = $7, status = $8
WHERE productid = $9;
-- B5.2.c  DELETE  (:249-252)
DELETE FROM program.product WHERE productid = $1;
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `productid` | `nextval('program.seq_product')` | sequence |
| `productcode` | `body.code.upper()` | `payload.code` |
| `productname` | `body.name` | `payload.name` |
| `description` | `body.description or ''` | `payload.description` |
| `producttype` | `body.program_type` (`R`/`N`) | `payload.program_type` |
| `productgroupid` | `body.program_group_id` | `payload.program_group_id` (diverifikasi ada) |
| `productgroupname` | `group_row['productgroupname']` | lookup `productgroup` saat simpan (snapshot) |
| `fundcategory` | `body.fund_category` | `payload.fund_category` |
| `status` | `body.status or 'A'` | `payload.status` |
| `accountofcollection`, `accountofdistribution`, `percentageofamilfunds`, `closeddate`, `fixedvalue`, `fixedvalueamount`, `parentproductid`, `isdetail`, `level`, `multipackage`, `nishab`, `haul`, `rate`, `isquotafull`, `mustahiqquota`, `currentquotaposition`, `transactionproductid` | **tidak diisi** (NULL) | kolom legacy — ⚠ #6 |

> Output: 1 baris `program.product`.

<a id="cell-b5-3"></a>
### Cell B5.3 · Bidang Pekerjaan → `program.worksector`

> 🧭 POSTING · dari: [B3.3](#cell-b3) · lanjut: [Bn](#cell-bn)

```sql
-- B5.3.a  INSERT  (work_sector/service.py:106-110)
INSERT INTO program.worksector (workid, workcode, workname, statusaktif)
VALUES ($1, $2, $3, $4);
-- B5.3.b  UPDATE  (:136-147)
UPDATE program.worksector SET workcode = $1, workname = $2, statusaktif = $3
WHERE workid = $4;
-- B5.3.c  DELETE  (:159-162)
DELETE FROM program.worksector WHERE workid = $1;
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `workid` | `nextval('program.seq_worksector')` | sequence |
| `workcode` | `body.code.upper()` | `payload.code` |
| `workname` | `body.name.upper()` | `payload.name` (**di-UPPERCASE**, beda dengan Jenis Program) |
| `statusaktif` | `body.status or 'A'` | `payload.status` |

> DELETE dijalankan tanpa guard walau `program.customerpersonal.workid` dan `program.mustahiqpersonal.workid` merujuk tabel ini (hasil `information_schema`) → ⚠ #3.

<a id="cell-b5-4"></a>
### Cell B5.4 · Rincian Biaya → `program.costitem`

> 🧭 POSTING · dari: [B3.4](#cell-b3) · lanjut: [Bn](#cell-bn)

```sql
-- B5.4.a  INSERT  (cost_item/service.py:104-108)
INSERT INTO program.costitem (costitemid, costitemcode, costitemdescription)
VALUES ($1, $2, $3);
-- B5.4.b  UPDATE  (:133-141)
UPDATE program.costitem SET costitemcode = $1, costitemdescription = $2
WHERE costitemid = $3;
-- B5.4.c  DELETE  (:160-163)
DELETE FROM program.costitem WHERE costitemid = $1;
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `costitemid` | `nextval('program.seq_costitem')` | sequence |
| `costitemcode` | `body.code.upper()` | `payload.code` (DB `varchar(3)`) |
| `costitemdescription` | `body.description.upper()` | `payload.description` (**UPPERCASE**) |

<a id="cell-bn"></a>
### Cell Bn · Hasil & error

> 🧭 HASIL · dari: [B3](#cell-b3)/[B5.x](#cell-b5-1)

Envelope sukses: `ok({...})` → `{ "data": {...} }`. `POST` mengembalikan `201 {"data": {"<x>_id": <id>}}`; `PUT`/`DELETE` mengembalikan `200 {"data": {"<x>_id": <id>}}`. `GET list` → `{"data": {"rows": [...], "pagination": {page, page_size, total, total_pages}}}`.

| Kondisi | HTTP | `error.code` | Data DB | Pesan |
|---|---|---|---|---|
| DB tidak siap (`ping()` gagal) | 503 | `DB_UNAVAILABLE` | – | "Database not ready" |
| Kode sudah dipakai (create/update) | 400 | `VALIDATION_ERROR` | tidak berubah | `Kode … "X" sudah digunakan` |
| Data induk/baris tidak ada (update/delete) | 400 | `VALIDATION_ERROR` | tidak berubah | "… tidak ditemukan" (bukan 404) |
| Enum tidak valid (program) | 400 | `VALIDATION_ERROR` | tidak berubah | "Bentuk program harus R…" / "Jenis dana tidak valid" |
| Guard pemakaian (Jenis Program, Rincian Biaya) | 400 | `VALIDATION_ERROR` | tidak dihapus | "… tidak dapat dihapus karena masih digunakan …" |
| Hapus Program Penyaluran | 500 | `INTERNAL_ERROR` | **tidak dihapus** | pesan generik (`safe_error`; guard SQL error) |
| Pelanggaran panjang kolom DB (`value too long`), mis. `code` 11 karakter di `productgroupcode` | 500 | `INTERNAL_ERROR` | tidak berubah | pesan generik |
| `GET /{id}` tidak ada | 404 | – | – | "Jenis program / Program penyaluran / … tidak ditemukan" |
| Menu/aksi tidak diizinkan | 403 | `MENU_DENIED` | – | dari BFF |
| Body tidak valid | 422 | `VALIDATION_ERROR` | – | detail field |

---

## Matriks skenario → data terbentuk

| Skenario | `productgroup` | `product` | `worksector` | `costitem` |
|---|---|---|---|---|
| Tambah Jenis Program (kode baru) | I 1 | – | – | – |
| Ubah Jenis Program (nama berubah) | U 1 | **tidak** ikut diperbarui (`productgroupname` lama tetap) | – | – |
| Hapus Jenis Program tanpa product turunan | D 1 | – | – | – |
| Hapus Jenis Program yang masih punya product | 0 (ditolak 400) | – | – | – |
| Tambah Program Penyaluran | – | I 1 (+ snapshot nama grup) | – | – |
| Ubah Program Penyaluran | – | U 1 (nama grup di-refresh dari `productgroup`) | – | – |
| Hapus Program Penyaluran | – | 0 (500 — guard SQL error) | – | – |
| Tambah/Ubah/Hapus Bidang Pekerjaan | – | – | I/U/D 1 (hapus tanpa guard) | – |
| Tambah/Ubah Rincian Biaya | – | – | – | I/U 1 |
| Hapus Rincian Biaya tak terpakai / terpakai | – | – | – | D 1 / 0 (400) |
| Kode duplikat (semua parameter) | 0 | 0 | 0 | 0 (400) |

## Keterlacakan

| Langkah | Cell | file:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route + guard menu | A1 | `web-vue/src/modules/distribution/routes.ts:114-137`, `web-vue/src/app/router/guards.ts:25-29` | – |
| List/search | A3/A5 | `bff-api/.../parameter.py:32,121,210,299` → `api-python/.../<x>/service.py` `_build_where` + `list_*` | SELECT COUNT + SELECT ... LIMIT/OFFSET |
| Simpan Jenis Program | A4→B5.1 | `ProgramTypeView.vue:121-147` → `parameter.py:63,76` → `program_type/service.py:104-163` | B3.1.a-c, B5.1.a-b |
| Simpan Program Penyaluran | A4→B5.2 | `DistributionProgramView.vue:185-217` → `parameter.py:152,165` → `program/service.py:130-224` | B3.2.a-c, B5.2.a-b |
| Simpan Bidang Pekerjaan | A4→B5.3 | `WorkSectorView.vue:113-134` → `parameter.py:241,254` → `work_sector/service.py:95-147` | B3.3.a-c, B5.3.a-b |
| Simpan Rincian Biaya | A4→B5.4 | `CostItemView.vue:111-132` → `parameter.py:330,343` → `cost_item/service.py:92-141` | B3.4.a-c, B5.4.a-b |
| Hapus (4 parameter) | A5→B5.x | `*View.vue confirmDelete` → `parameter.py:94,183,272,361` → `*/service.py delete_*` | B3.x.d/e, B5.x.c |
| Lookup Jenis Program | A3 | `DistributionProgramView.vue:81-91` → `parameter.py:20` → `program_type/service.py:188-201` | `SELECT productgroupid, productgroupname … WHERE statusaktif='A' OR statusaktif IS NULL` |

<a id="catatan-review"></a>
## Catatan review

Fakta dari kode; butir bertanda **(terverifikasi DB dev)** diuji dengan `prepare()`/SELECT read-only di container `isf-zakat-api-python` (DB `mziss_laz_dev`), tanpa menulis data.

1. ⚠ **Hapus Program Penyaluran selalu gagal (500).** `program/service.py:236-245` memakai `program.realization.productid` dan `program.realizationmemo.productid`, tetapi kedua tabel **tidak punya kolom `productid`** (kolom `realization`: `realizationid, realizationdate, realmemoid, …, partnerid, …`; `realizationmemo`: `realmemoid, realmemonumber, …, dokumenid`). `prepare()` → `UndefinedColumnError: column "productid" does not exist` **(terverifikasi DB dev)**. Akibat: `used` tidak pernah dievaluasi; router menangkap `Exception` → `500 INTERNAL_ERROR` generik; baris tidak pernah terhapus.
2. ⚠ **Guard hapus Program Penyaluran (seandainya diperbaiki) tidak lengkap.** Kolom `productid` dipakai banyak tabel turunan: `program.mustahiqproduct` (Program Rutin/Non Rutin), `program.proposal`, `program.realizationbudget`, `program.realizationmemodetail`, `transaction.batchuploaditem`, `transaction.cashaccount`, dll. (hasil `information_schema.columns`). Hubungan realisasi ke program lewat `mustahiqproduct`/memo detail, bukan langsung.
3. ⚠ **Hapus Bidang Pekerjaan tanpa guard.** `work_sector/service.py:150-162` hanya cek keberadaan; `program.customerpersonal.workid` & `program.mustahiqpersonal.workid` merujuknya (tanpa FK DB) → data Mustahiq individu bisa yatim.
4. ⚠ **Hapus Jenis Program tidak mengecek `program.proposal.productgroupid`** (`program_type/service.py:174-180` hanya `program.product`). Proposal yang tersisa kehilangan induk; `list_proposals`/`get_proposal` memakai `JOIN program.productgroup` sehingga **proposal tersebut hilang dari daftar** (lihat [04-proposal.md](04-proposal.md#catatan-review)).
5. ⚠ **Denormalisasi `product.productgroupname` basi.** `update_program_type` hanya mengubah `productgroup` (`B5.1.b`); `product.productgroupname` (snapshot saat create/update program, `B5.2`) tidak diperbarui. Layar Program memakai `pg.productgroupname` dari JOIN (benar), tetapi konsumen lain yang membaca kolom denormalisasi dapat menampilkan nama lama.
6. ⚠ **Kolom legacy `program.product` tidak diisi** (`accountofcollection`, `accountofdistribution`, `percentageofamilfunds`, `closeddate`, `fixedvalue*`, `parentproductid`, `isdetail`, `level`, `multipackage`, `nishab`, `haul`, `rate`, `isquotafull`, `mustahiqquota`, `currentquotaposition`, `transactionproductid`). Perlu dipastikan tidak ada konsumen (posting keuangan, laporan, DWH) yang mengandalkan `accountofdistribution`/`transactionproductid`; pemakaian tidak diverifikasi dalam dokumen ini.
7. ⚠ **Keunikan kode hanya di kode aplikasi.** `\d program.productgroup|product|worksector|costitem` hanya menunjukkan PK; tidak ada UNIQUE/FK/trigger. Cek-lalu-INSERT tanpa lock/transaksi → race membuat kode kembar; data historis juga bisa memiliki duplikat (productgroup dev: tidak ada duplikat saat diuji).
8. ⚠ **Panjang kolom tidak divalidasi di BE.** Pydantic tidak membatasi `code/name/description` sedangkan DB `varchar(10/50/200/…)`; FE memakai `maxlength` yang cocok, tetapi pemanggil langsung ke BFF (atau perbedaan `maxlength`) menghasilkan `value too long` → 500 generik. Contoh paling sempit: `costitem.costitemcode varchar(3)`.
9. ⚠ **FE tidak membatasi tombol per aksi** (`tambah`/`edit`/`hapus`); enforcement hanya di BFF (`require_menu` → 403 `MENU_DENIED`). Selain itu error simpan/hapus ditampilkan inline di modal, bukan toast (CLAUDE.md aturan #9 meminta toast error). Aturan #1 label "Showing X–Y of Z records" ditulis Bahasa Indonesia ("dari … data").
10. ⚠ **Status tidak divalidasi** (`'A'`/`'N'`) di api-python; nilai >1 karakter memicu `value too long` (500), nilai lain 1 karakter tersimpan apa adanya. Lookup Jenis Program memasukkan `statusaktif IS NULL` sebagai aktif, sedangkan lookup Proposal (`proposal/service.py:419`) memakai `COALESCE(statusaktif,'') = 'A'` (NULL dianggap non-aktif) — tidak konsisten.
11. ⚠ **Normalisasi huruf tidak seragam:** `code` selalu `.upper()`; `worksector.workname` & `costitem.costitemdescription` di-`upper()`, tetapi `productgroupname`, `productname`, `description` disimpan apa adanya.
12. Catatan: `update_*` yang tidak menemukan baris mengembalikan **400** (`ValueError`), sedangkan `GET /{id}` mengembalikan **404**; inkonsistensi kecil untuk klien.
