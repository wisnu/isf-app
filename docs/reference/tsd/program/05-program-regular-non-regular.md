# TSD Program — Program Penyaluran Rutin & Non Rutin (`mustahiqproduct` · tipe `R` / `N`)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Program / Penyaluran · untuk review DB & alur proses |
| Fungsi | Program Rutin (`R`) dan Program Non Rutin (`N`) — penetapan program penyaluran per mustahiq (CRUD langsung, tanpa otorisasi) |
| Portal | Zakat (`mziss_laz`, dev `mziss_laz_dev`, schema `program`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `distribution.program.regular` (Rutin) · `distribution.program.non-regular` (Non Rutin) |
| Tabel utama | `program.mustahiqproduct` (kolom pembeda `mustahiqproducttype` = `'R'` / `'N'`) |
| File acuan FE | `web-vue/src/modules/distribution/views/regular-program/RegularProgramView.vue`, `views/non-regular-program/NonRegularProgramView.vue`, `routes.ts:65-76` |
| File acuan BFF | `bff-api/app/modules/distribution/regular_program.py`, `non_regular_program.py`, `scope.py`, `app/services/session_ctx.py` |
| File acuan api-python | `api-python/app/modules/distribution/regular_program/{router,schema,service}.py`, `non_regular_program/{router,schema,service}.py`, `scope_guard.py` |

Program Rutin dan Non Rutin adalah **dua salinan kode yang hampir identik** (FE, BFF, api-python) yang menulis ke **satu tabel yang sama**,
`program.mustahiqproduct`, dibedakan oleh `mustahiqproducttype`. Perbedaan perilakunya hanya tiga:
(1) nilai konstanta tipe (`'R'` vs `'N'`), (2) **`date_end` wajib pada Rutin, opsional pada Non Rutin**, (3) lookup mustahiq pada Non Rutin
mendukung pencarian remote (`@search`), pada Rutin tidak (lihat §Catatan review). Fungsi ini **menulis langsung** ke DB dalam satu
statement per operasi (tidak memakai `otorisasi.submission`, tidak membuat jurnal/saldo). Program menjadi acuan untuk
[06 Memo Penyaluran](06-realization-memo.md) (`realizationmemodetail.mustahiqproductid`), Realisasi (07) dan Monitoring ([09](09-monitoring.md)).

## Peta alur

```mermaid
flowchart LR
    subgraph FE["Front End · web-vue"]
        A1["Route + guard menu_key<br/>[A1]"] --> A3["Lookup produk & mustahiq<br/>[A3]"]
        A3 --> A2["Tabel + modal form<br/>[A2]"]
        A2 --> A4["saveForm → POST / PUT<br/>[A4]"]
        A2 --> A5["openDelete → DELETE<br/>[A5]"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["require_menu(menu_key) → aksi dari method<br/>session_json(force_branch) / scoped_path<br/>[B1]"]
    end
    subgraph API["api-python"]
        B2["Pydantic body<br/>[B2]"] --> B3["Validasi + in_scope()<br/>[B3]"]
        B3 --> B5["service.py (tanpa conn.transaction)<br/>[B5]"]
    end
    subgraph DB["PostgreSQL · schema program"]
        T[("mustahiqproduct<br/>INSERT / UPDATE / DELETE")]
        S[("seq_mustahiqproduct")]
    end
    A4 --> B1 --> B2
    A5 --> B1
    B5 --> S
    B5 --> T
```

Fungsi ini tidak punya fase "sebelum/sesudah approve": setiap request langsung menjadi perubahan permanen pada `program.mustahiqproduct`.

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | [A2](#cell-a2) |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | [A3](#cell-a3) |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | [A4](#cell-a4) |
| [A4](#cell-a4) | Simpan (tambah / ubah) | FE → SIMPAN | A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Aksi lain: list/filter, detail, hapus | FE | A2 | [B1](#cell-b1) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4, A5 | [B2](#cell-b2) |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | [B3](#cell-b3) |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | [B5.1](#cell-b5-1) |
| [B4](#cell-b4) | Urutan tulis (pengganti simpan submission) | Referensi | B3 | [B5](#cell-b5-1) |
| [B5.1](#cell-b5-1)–[B5.3](#cell-b5-3) | INSERT / UPDATE / DELETE `mustahiqproduct` | POSTING | B3 | [B6](#cell-b6) |
| [B6](#cell-b6) | Hasil & error | HASIL | B5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Item | Rutin | Non Rutin |
|---|---|---|
| Path | `/distribution/program/regular` | `/distribution/program/non-regular` |
| Route name | `distribution-program-regular` | `distribution-program-non-regular` |
| `meta.menu_key` | `distribution.program.regular` | `distribution.program.non-regular` |
| `meta.title` | Program Rutin | Program Non Rutin |
| Komponen | `RegularProgramView.vue` | `NonRegularProgramView.vue` |
| Rujukan | `web-vue/src/modules/distribution/routes.ts:65-70` | `routes.ts:71-76` |

Kedua key terdaftar di `web-vue/src/shared/constants/menu-keys.ts:79-80`.

```python
# guard navigasi (app/router/guards.ts:25-27)
if route.meta.menu_key and auth.user and not auth.hasMenu(route.meta.menu_key):
    redirect(name='dashboard', query={'denied': menu_key})

# di dalam view
if auth.hasMenu('<menu_key>'):        # hanya tombol "Tambah" (RegularProgramView.vue:314, NonRegularProgramView.vue:310)
    tampilkan_tombol_tambah()
# tombol Detail / Ubah / Hapus pada baris TIDAK dibungkus v-if  ⚠
```

- `auth.hasMenu(key)` hanya memeriksa **ada/tidaknya** menu pada session (`auth.store.ts:55-57`), **bukan** aksi (`tambah`/`edit`/`hapus`).
  Pemeriksaan aksi baru terjadi di BFF ([B1](#cell-b1)); user yang tidak punya aksi `edit`/`hapus` tetap melihat tombolnya dan menerima `403 MENU_DENIED` saat klik.
- Aksi pada layar: **Tambah** (create), **Ubah** (edit), **Detail** (view), **Hapus** (delete).

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

Satu halaman berstruktur: Toolbar (cari, filter program, filter tanggal) → bar paginasi (di atas) → tabel → tiga modal (Tambah/Ubah, Detail, Hapus). Pemuatan awal terjadi saat mount (halaman master, bukan laporan).

**Kolom tabel** — Rutin: Tgl Mulai · Tgl Selesai · Nama Program · Detail Program · Mustahiq · Nominal · Aksi. Non Rutin: sama, **tanpa kolom Tgl Selesai** dan kolom pertama berjudul "Tgl Program"
(`RegularProgramView.vue:394-401`, `NonRegularProgramView.vue:390-396`). Tanggal ditampilkan lewat `dmy()`.

**Form Tambah/Ubah** (`reactive form`, `RegularProgramView.vue:150-158`):

| Label | `v-model` | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Mustahiq | `form.mustahiq_id` | string → `Number()` | ya | `'Mustahiq wajib dipilih.'` bila kosong | `SearchSelect` (opsi dari [A3](#cell-a3)) |
| Nama Program | `form.product_id` | string → `Number()` | ya | `'Program wajib dipilih.'` | `SearchSelect` |
| Nama Program Detail / Keterangan | `form.program_detail_name` | string (trim) | ya | `'Nama program detail wajib diisi.'` | `Input` |
| Nominal (Rp) | `form.distribution_amount` | number (`step=1000`, `min=0`) | ya | harus angka dan `> 0`: `'Nominal harus diisi dan > 0.'` | `Input type=number` |
| ID Proposal (opsional) | `form.proposal_id` | string → `Number()` / `null` | tidak | – (tanpa cek keberadaan proposal) | `Input type=number` |
| Tanggal Mulai (Rutin) / Tanggal Program (Non Rutin) | `form.date_start` | ISO `YYYY-MM-DD` | ya | `'Tanggal mulai wajib diisi.'` (Rutin) / `'Tanggal program wajib diisi.'` (Non Rutin) | `DateField` |
| Tanggal Selesai | `form.date_end` | ISO `YYYY-MM-DD` | **Rutin: ya · Non Rutin: tidak** | Rutin: `'Tanggal selesai wajib diisi.'` dan `date_end >= date_start` (`'Tanggal selesai harus setelah tanggal mulai.'`); Non Rutin: tidak divalidasi | `DateField` (`:min=date_start`) |

Field `ashnaf` dan `branch_code` **tidak ada di form FE** (lihat [A4](#cell-a4) dan Catatan review).

**Modal Detail** menampilkan semua kolom `ProgramDetail` termasuk `ashnaf` dan `proposal_no` (Rutin: label "ID Proposal"; Non Rutin: "Proposal").
**Modal Hapus** menampilkan ringkasan program (detail, periode/tanggal) dan tombol "Hapus".

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Endpoint BFF | Kapan | Dipakai untuk | Rujukan |
|---|---|---|---|
| `GET /api/distribution/{regular,non-regular}-program/lookup/products` | `onMounted` (paralel dengan lookup mustahiq), sebelum `loadData()` | Opsi filter "Semua Program" dan field Nama Program | Rutin `RegularProgramView.vue:74-81, 303-306`; Non Rutin `NonRegularProgramView.vue:73-80, 299-` |
| `GET /api/distribution/{...}-program/lookup/mustahiq[?search=]` | `onMounted` (tanpa search) | Opsi field Mustahiq. **Non Rutin**: dipanggil ulang tiap pengguna mengetik (`@search="loadMustahiqLookup"`, `NonRegularProgramView.vue:456`); **Rutin**: tidak ada handler `@search` | `RegularProgramView.vue:83-91` / `NonRegularProgramView.vue:82-90` |
| `GET /api/distribution/{...}-program?page&page_size&date_from&date_to&product_id&search` | `loadData()`: setelah lookup, saat filter/pencarian berubah (debounce 300 ms untuk `search`) dan setelah simpan/hapus | Isi tabel | `RegularProgramView.vue:95-117, 119-124` |
| `GET /api/distribution/{...}-program/{program_id}` | Klik Ubah / Detail / Hapus | Isi form edit / modal detail / ringkasan hapus (`fillForm`) | `RegularProgramView.vue:194-237` |

Saat Ubah, bila `mustahiq_id` dari detail belum ada pada `mustahiqOptions`, FE menyisipkannya agar tampil (`fillForm`, `RegularProgramView.vue:178-184`).
Kegagalan lookup diabaikan diam-diam (`catch { /* non-critical */ }`, tanpa toast).

```sql
-- SQL di balik lookup (api-python/.../regular_program/service.py:33-45, 48-82; Non Rutin identik)
-- A3.a produk (semua produk aktif; TIDAK difilter per tipe program)
SELECT p.productid, p.productname
FROM program.product p
WHERE p.status = 'A' OR p.status IS NULL
ORDER BY p.productname;

-- A3.b mustahiq (maks. 100 baris; $1 = scope_branch bila user single-branch, $2 = %search% lower-case)
SELECT m.mustahiqid, c.customername
FROM program.mustahiq m
JOIN program.customer c ON c.customerid = m.customerid
WHERE 1=1
  AND c.branchcode = $1                               -- hanya bila scope_branch terisi
  AND LOWER(COALESCE(c.customername, '')) LIKE $2     -- hanya bila search terisi
ORDER BY c.customername
LIMIT 100;
```

<a id="cell-a4"></a>
### Cell A4 · Simpan (tambah / ubah)

> 🧭 Tahap: FE → SIMPAN · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def saveForm():                                   # RegularProgramView.vue:255-285 / NonRegularProgramView.vue:251-
    err = validateForm()                          # lihat tabel A2
    if err: modalError = err; return              # tidak ada request, tanpa toast
    modalLoading = True
    try:
        payload = {mustahiq_id, product_id, program_detail_name.trim(), distribution_amount,
                   date_start, date_end,          # Non Rutin: date_end = form.date_end or None
                   proposal_id or None}
        if modalMode == 'create':
            POST  /api/distribution/{regular,non-regular}-program      payload
            toast.success('Program Rutin berhasil ditambahkan.')       # Non Rutin: 'Program Non Rutin ...'
        else:
            PUT   /api/distribution/{...}-program/{program_id}         payload
            toast.success('Program Rutin berhasil diperbarui.')
        closeModal(); loadData()
    except ApiError as e:
        modalError = e.message                    # ditampilkan di dalam modal (bukan toast.error)
    finally:
        modalLoading = False
```

Contoh payload Program Rutin (create):

```json
{
  "mustahiq_id": 1234,
  "product_id": 17,
  "program_detail_name": "Beasiswa SD Kelas 3",
  "distribution_amount": 1500000,
  "date_start": "2026-12-01",
  "date_end": "2027-11-30",
  "proposal_id": null
}
```

Contoh payload Non Rutin: sama, tetapi `date_end` boleh `null` (`form.date_end || null`):

```json
{
  "mustahiq_id": 1234,
  "product_id": 17,
  "program_detail_name": "Bantuan Sembako Ramadhan RT 03",
  "distribution_amount": 500000,
  "date_start": "2026-12-10",
  "date_end": null,
  "proposal_id": 88
}
```

Payload **tidak mengandung** `ashnaf` dan `branch_code`. `branch_code` ditambahkan BFF saat create ([B1](#cell-b1)); `ashnaf` tidak pernah dikirim sehingga
tersimpan `NULL` saat create dan **ditimpa `NULL` saat update** ([B5.2](#cell-b5-2)).

Penanganan error: semua `ApiError` ditampilkan sebagai teks `e.message` di dalam modal. `401` ditangani `client.ts` (redirect login);
`403 MENU_DENIED` / `BRANCH_DENIED`, `400 VALIDATION_ERROR` (pesan bisnis), `404 NOT_FOUND`, `422 VALIDATION_ERROR` (Pydantic), dan `500 INTERNAL_ERROR` semuanya hanya muncul sebagai pesan modal.
Tidak ada penanganan khusus `409`.

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1)

| Aksi | Fungsi | Request | Perilaku |
|---|---|---|---|
| List / paging / filter | `loadData()`, `prevPage/nextPage/changePageSize/clearFilters` | `GET …-program?page=&page_size=25&date_from&date_to&product_id&search` | Paginasi di atas tabel (`TablePagination`), default 25. Filter tanggal berlaku pada **`datestart`** (bukan `dateend`). Pencarian `search` mencocokkan nama mustahiq **atau** nama program detail. |
| Detail | `openDetail(row)` | `GET …-program/{id}` | Modal read-only |
| Hapus | `openDelete(row)` → `confirmDelete()` | `GET …-program/{id}` (ringkasan) lalu `DELETE …-program/{id}` | `loading` aktif; sukses → `toast.success('Program Rutin berhasil dihapus.')`, tutup modal, reload; gagal → `modalError`. `finally` mereset `modalLoading` (`RegularProgramView.vue:287-301`) |
| Cetak / export | – | – | Tidak ada |

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4), [A5](#cell-a5) · Lanjut: [B2](#cell-b2)

Dua file BFF identik kecuali prefix dan `_MENU` (`regular_program.py:12-14`, `non_regular_program.py:12-14`).
`require_menu(_MENU)` dipanggil **tanpa argumen `action`**, sehingga aksi diturunkan dari HTTP method (`bff-api/app/services/auth.py:106-119, 359-386`):
GET→`view`, POST→`tambah`, PUT→`edit`, DELETE→`hapus`. Gagal → `403 MENU_DENIED` (+ `audit_log` `menu_denied`).

| Method + path BFF | Aksi RBAC | Pengaturan cabang | Target api-python | Rujukan |
|---|---|---|---|---|
| `GET …/lookup/products` | view | – | `GET /api/distribution/{prefix}/lookup/products` | `regular_program.py:26-35` |
| `GET …/lookup/mustahiq` | view | `params = branch_scope(request)` (+`search`) → `scope_branch` untuk single-branch | `…/lookup/mustahiq` | `:38-51` |
| `GET …` (list) | view | `_resolve_branch()`: `branch_access='all'` → tanpa filter; selain itu `branch_code = primary_branch` (atau `''`) | `GET /api/distribution/{prefix}` | `:56-83`, `:17-21` |
| `GET …/{program_id}` | view | `branch_scope(request)` → `scope_branch` | `GET …/{program_id}` | `:86-96` |
| `POST …` | tambah | `session_json(request, force_branch=True)` → `body['branch_code'] = resolve_branch(request, body.get('branch_code'))` | `POST /api/distribution/{prefix}` | `:101-111` |
| `PUT …/{program_id}` | edit | `session_json(request)` (branch hanya di-resolve bila `branch_code` ada di body); path ditambah `?scope_branch=` lewat `scoped_path()` | `PUT …/{program_id}` | `:114-129` |
| `DELETE …/{program_id}` | hapus | `scoped_path()` | `DELETE …/{program_id}` | `:132-146` |

```python
# resolve_branch (session_ctx.py:56-79)
if session.branch_access == 'all':
    return requested or primary_branch or '001'
if not primary_branch:
    tolak(403, 'BRANCH_DENIED', 'User tidak memiliki cabang utama')
if requested and requested != primary_branch:
    tolak(403, 'BRANCH_DENIED', f"Akses ke cabang '{requested}' tidak diizinkan")
return primary_branch
```

Field yang ditimpa/ditambahkan BFF pada POST: `branch_code` (selalu). Semua key di `IDENTITY_FIELDS` (`created_by`, `user_id`, `inputer`, …) hanya ditimpa
bila ada pada body — body program tidak memuatnya, dan `mustahiqproduct` tidak punya kolom pengguna, sehingga **tidak ada jejak siapa pembuat/pengubah**.

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`schema.py:49-79` (Rutin) dan `non_regular_program/schema.py` (Non Rutin).

| Field | Tipe (Rutin) | Tipe (Non Rutin) | Wajib | Default | Create | Update | Validator |
|---|---|---|---|---|---|---|---|
| `mustahiq_id` | `int` | `int` | ya | – | ✔ | ✔ | hanya tipe |
| `product_id` | `int` | `int` | ya | – | ✔ | ✔ | hanya tipe |
| `program_detail_name` | `str` | `str` | ya | – | ✔ | ✔ | tanpa `max_length` (kolom `varchar(200)`) |
| `distribution_amount` | `float` | `float` | ya | – | ✔ | ✔ | tanpa `gt=0` |
| `date_start` | `str` (ISO) | `str` (ISO) | ya | – | ✔ | ✔ | di-parse `date.fromisoformat` di service |
| `date_end` | `str` | **`str \| None`** | **Rutin: ya · Non Rutin: tidak** | Non Rutin: `None` | ✔ | ✔ | idem |
| `proposal_id` | `int \| None` | idem | tidak | `None` | ✔ | ✔ | – |
| `branch_code` | `str \| None` | idem | tidak | `None` | ✔ | **tidak ada** di `Update…Body` | – |
| `ashnaf` | `str \| None` | idem | tidak | `None` | ✔ | ✔ | tanpa `max_length` (kolom `varchar(1)`) |

Query list (`router.py:55-79`): `date_from`/`date_to` (maks 10 karakter), `product_id` (`gt=0`), `branch_code` (maks 10), `search` (maks 100), `page ≥ 1`, `page_size` 1–500 (default 25).
Respons list: `ok({'rows': [...], 'pagination': {page, page_size, total, total_pages}})` → envelope `{"data": {...}, "meta": {...}}`; `client.ts` membuka `data`.

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B5.1](#cell-b5-1)

Seluruh validasi bisnis di sisi server sangat tipis; sebagian besar mengandalkan FE.

```python
# router.py (semua endpoint)
if not await ping():                                   # DB tidak siap
    return 503 DB_UNAVAILABLE 'Database not ready'

# by-id (GET / PUT / DELETE) — scope_guard.py:107-113
if not await in_scope(MUSTAHIQ_PRODUCT, program_id, scope_branch):
    return 404 NOT_FOUND 'Program rutin tidak ditemukan'          # Non Rutin: 'Program non-rutin tidak ditemukan'

# POST / PUT / DELETE
try:
    ...service...
except ValueError as e:        return 400 VALIDATION_ERROR safe_error(e)    # pesan bisnis (juga "Invalid isoformat string" bila tanggal salah)
except Exception as e:         return 500 INTERNAL_ERROR   safe_error(e)    # pesan generik; detail di log

# service.update/delete
if result == 'UPDATE 0' or result == 'DELETE 0':
    raise ValueError('Program rutin tidak ditemukan')                       # Non Rutin: 'Program non rutin tidak ditemukan'
```

```sql
-- B3.a guard cabang (hanya berjalan bila scope_branch terisi; scope_guard.py:42-45, 107-113)
SELECT 1 FROM program.mustahiqproduct mp
WHERE mp.mustahiqproductid = $1
  AND mp.branchcode = $2;           -- $1 = program_id, $2 = scope_branch
```

Yang **tidak** divalidasi di server: keberadaan `mustahiq_id` / `product_id` / `proposal_id` (tabel tidak punya FK, lihat `\d program.mustahiqproduct`),
kepemilikan cabang `mustahiq_id`, `distribution_amount > 0`, `date_end >= date_start`, panjang string, duplikasi program yang sama.
Pembatasan tersebut hanya ada di FE (modal) dan di lookup (mustahiq dibatasi cabang untuk user single-branch).

<a id="cell-b4"></a>
### Cell B4 · Urutan tulis (tanpa otorisasi)

> 🧭 Tahap: Referensi · Dari: [B3](#cell-b3)

Modul ini **tidak** memakai `otorisasi.submission` (tidak ada limit, tidak ada maker-checker; lihat [Finance 00 · Otorisasi](../finance/00-authorization.md) sebagai pembanding).
Setiap operasi adalah satu atau dua statement pada satu koneksi **tanpa blok `conn.transaction()`**:

| Operasi | Urutan statement | Batas transaksi |
|---|---|---|
| Create | `SELECT nextval('program.seq_mustahiqproduct')` → `INSERT` | autocommit per statement (`pool.acquire()` saja, `service.py:247-278`) |
| Update | satu `UPDATE … WHERE mustahiqproductid=$1 AND mustahiqproducttype='R'/'N'` | autocommit |
| Delete | satu `DELETE … WHERE mustahiqproductid=$1 AND mustahiqproducttype='R'/'N'` | autocommit |

Karena hanya satu tabel dan satu statement penulis per operasi, atomisitas tetap terjaga. Tidak ada `FOR UPDATE`/lock; update paralel pada baris yang sama = *last write wins*.
Posting keuangan atas program terjadi di tempat lain (Realisasi → Finance, lihat [Finance 02](../finance/02-fund-distribution.md)).

<a id="cell-b5-1"></a>
### Cell B5.1 · INSERT `program.mustahiqproduct` (create)

> 🧭 Tahap: POSTING · Dari: [B3](#cell-b3) · Sub: [B5.2](#cell-b5-2) → [B5.3](#cell-b5-3)

```python
def create_program(body, tipe):            # tipe = 'R' (Rutin) / 'N' (Non Rutin); service.py:247-278
    if tipe == 'N':
        date_end = date.fromisoformat(body.date_end) if body.date_end else None   # non_regular_program/service.py:251
    else:
        date_end = date.fromisoformat(body.date_end)                                # wajib
    program_id = sql("B5.1.a")                                                    # nextval
    sql("B5.1.b", program_id, body, date_end, tipe)
    return program_id                                                             # → ok({'program_id': program_id}) HTTP 201
```

```sql
-- B5.1.a
SELECT nextval('program.seq_mustahiqproduct');

-- B5.1.b  (regular_program/service.py:251-277; Non Rutin: literal 'N' dan $7 = date_end opsional)
INSERT INTO program.mustahiqproduct (
    mustahiqproductid, mustahiqid, productid, mustahiqproductname,
    distributionamount, datestart, dateend, proposalid,
    branchcode, ashnaf, mustahiqproducttype
) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, 'R');
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `mustahiqproductid` | `$1` | sequence `program.seq_mustahiqproduct` |
| `mustahiqid` | `$2` | `payload.mustahiq_id` |
| `productid` | `$3` | `payload.product_id` |
| `mustahiqproductname` | `$4` | `payload.program_detail_name` (label FE "Nama Program Detail / Keterangan") |
| `distributionamount` | `$5` (`numeric(30,2)`) | `payload.distribution_amount` (float) |
| `datestart` | `$6` (`timestamp`) | `date.fromisoformat(payload.date_start)` → 00:00:00 |
| `dateend` | `$7` | Rutin: `payload.date_end`; Non Rutin: `payload.date_end` atau `NULL` |
| `proposalid` | `$8` | `payload.proposal_id` (opsional) |
| `branchcode` | `$9` | `payload.branch_code` — diisi BFF dari `resolve_branch` (create) |
| `ashnaf` | `$10` (`varchar(1)`) | `payload.ashnaf` — **tidak dikirim FE → `NULL`** |
| `mustahiqproducttype` | konstanta `'R'` / `'N'` | kode (pembeda Rutin/Non Rutin) |
| `accountno`, `fundproductid`, `startdate`, `totalrecipient`, `status`, `iseligible`, `noteligible*`, `lastfundingperiod`, `pendingfund`, `companionid`, `mustahiqproductgroupid`, `mustahiqext*` | tidak diisi (`NULL`) | – (kolom legacy; lihat Catatan review untuk `accountno`/`ashnaf`) |

> Output (Rutin, contoh §A4): 1 baris `mustahiqproduct` dengan `mustahiqproducttype='R'`, `dateend='2027-11-30'`, `branchcode=<cabang user>`, `ashnaf=NULL`, `accountno=NULL`.
> Output (Non Rutin, `date_end:null`): 1 baris `'N'` dengan `dateend=NULL`.

<a id="cell-b5-2"></a>
### Cell B5.2 · UPDATE `program.mustahiqproduct` (ubah)

> 🧭 Dari: [B5.1](#cell-b5-1) · Lanjut: [B5.3](#cell-b5-3)

```sql
-- B5.2 (regular_program/service.py:286-299; Non Rutin: mustahiqproducttype = 'N', dateend dapat NULL)
UPDATE program.mustahiqproduct SET
    mustahiqid          = $2,
    productid           = $3,
    mustahiqproductname = $4,
    distributionamount  = $5,
    datestart           = $6,
    dateend             = $7,
    proposalid          = $8,
    ashnaf              = $9
WHERE mustahiqproductid = $1
  AND mustahiqproducttype = 'R';
```

| Kolom | Nilai | Asal |
|---|---|---|
| `mustahiqid`, `productid`, `mustahiqproductname`, `distributionamount`, `datestart`, `dateend`, `proposalid` | `$2…$8` | field payload bersangkutan |
| `ashnaf` | `$9` | `payload.ashnaf` → **`NULL` karena FE tidak mengirim** ⚠ (menimpa nilai lama) |
| `branchcode`, `mustahiqproducttype`, `accountno` | tidak diubah | – |

`UPDATE 0` (id tidak ada, atau tipe berbeda — mis. id Non Rutin diakses lewat endpoint Rutin) → `ValueError('Program rutin tidak ditemukan')` → `400 VALIDATION_ERROR`
(catatan: guard `in_scope` tidak memeriksa tipe, jadi baris tipe lain lolos guard lalu gagal di sini dengan 400, bukan 404).

<a id="cell-b5-3"></a>
### Cell B5.3 · DELETE `program.mustahiqproduct` (hapus)

> 🧭 Dari: [B5.2](#cell-b5-2) · Lanjut: [B6](#cell-b6)

```sql
-- B5.3 (regular_program/service.py:319-324; Non Rutin: 'N')
DELETE FROM program.mustahiqproduct
WHERE mustahiqproductid = $1
  AND mustahiqproducttype = 'R';
```

Penghapusan **fisik** dan **tanpa pemeriksaan referensi**: program yang sudah dipakai `program.realizationmemodetail.mustahiqproductid`, `program.realizationdetail.mustahiqproductid`
atau `program.visit.mustahiqproductid` tetap terhapus (tidak ada FK, tidak ada pemeriksaan di kode) ⚠. Tidak ada catatan riwayat perubahan.

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B1](#cell-b1)–[B5](#cell-b5-1)

| Kondisi | Data DB | HTTP / kode | Pesan |
|---|---|---|---|
| Create sukses | +1 baris `mustahiqproduct` | `201`, `{"data":{"program_id":N}}` | – |
| Update / Delete sukses | 1 baris diubah / dihapus | `200`, `{"data":{"program_id":N}}` | – |
| Tanpa role/aksi pada menu | – | `403 MENU_DENIED` (BFF) | `Menu '…' (aksi '…') tidak diizinkan` |
| User single-branch meminta cabang lain (create dengan `branch_code` ≠ primary) | – | `403 BRANCH_DENIED` (BFF) | `Akses ke cabang '…' tidak diizinkan` |
| Program bukan milik cabang user (by-id) | – | `404 NOT_FOUND` | `Program rutin tidak ditemukan` / `Program non-rutin tidak ditemukan` |
| id tidak ada / tipe berbeda (update/delete) | – | `400 VALIDATION_ERROR` | `Program rutin tidak ditemukan` / `Program non rutin tidak ditemukan` |
| Body tidak sesuai skema (tipe salah, field wajib hilang, mis. `date_end` pada Rutin) | – | `422 VALIDATION_ERROR` (handler global) | – |
| Tanggal bukan ISO | – | `400 VALIDATION_ERROR` | pesan `ValueError` (`Invalid isoformat string …`) |
| String melebihi kolom (`mustahiqproductname` > 200, `ashnaf` > 1 karakter) | – | `500 INTERNAL_ERROR` | pesan generik; `asyncpg` error di log |
| DB tidak siap | – | `503 DB_UNAVAILABLE` | `Database not ready` |

---

## Matriks skenario → data terbentuk

| # | Skenario | Cabang if/else | `mustahiqproduct` | Kolom penting hasil |
|---|---|---|---|---|
| 1 | Tambah Program Rutin | tipe `'R'`, `date_end` wajib | +1 baris (INSERT) | `mustahiqproducttype='R'`, `dateend` terisi, `ashnaf=NULL`, `accountno=NULL` |
| 2 | Tambah Non Rutin dengan tanggal selesai | tipe `'N'`, `date_end` ada | +1 baris | `'N'`, `dateend` terisi |
| 3 | Tambah Non Rutin tanpa tanggal selesai | tipe `'N'`, `date_end=None` | +1 baris | `'N'`, `dateend=NULL` |
| 4 | Tambah dengan/ tanpa `proposal_id` | `proposal_id` opsional | +1 baris | `proposalid` terisi / `NULL` |
| 5 | Tambah oleh user single-branch | BFF `resolve_branch` → `primary_branch` | +1 baris | `branchcode=primary_branch` |
| 6 | Tambah oleh user `branch_access='all'` | `requested or primary or '001'` | +1 baris | `branchcode=primary_branch` (atau `'001'`) |
| 7 | Ubah | `UPDATE … type='R'/'N'` | 1 baris diubah | `ashnaf` → `NULL` ⚠; `branchcode` tetap |
| 8 | Ubah id tipe lain / tidak ada | `UPDATE 0` | 0 | `400` |
| 9 | Hapus | `DELETE … type=…` | −1 baris | tanpa cek referensi ⚠ |
| 10 | By-id di luar cabang user single-branch | `in_scope` false | 0 | `404` |

---

## Keterlacakan

| Langkah | Cell | File:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & guard menu | A1 | `web-vue/src/modules/distribution/routes.ts:65-76`; `web-vue/src/app/router/guards.ts:25-27` | – |
| Form & validasi FE | A2 | `…/regular-program/RegularProgramView.vue:150-158, 243-253`; `…/non-regular-program/NonRegularProgramView.vue:241-` | – |
| Lookup produk / mustahiq | A3 | `RegularProgramView.vue:74-91`; `api-python/…/regular_program/service.py:33-82` | A3.a, A3.b |
| Simpan (POST/PUT) | A4 | `RegularProgramView.vue:255-285` | – |
| Hapus | A5 | `RegularProgramView.vue:287-301` | – |
| BFF route + RBAC + cabang | B1 | `bff-api/…/regular_program.py:12-146`; `bff-api/app/services/session_ctx.py:56-154`; `bff-api/app/services/auth.py:106-119, 359-386` | – |
| Model input | B2 | `api-python/…/regular_program/schema.py:49-79`; `non_regular_program/schema.py` | – |
| Validasi & scope guard | B3 | `…/regular_program/router.py:81-139`; `api-python/…/distribution/scope_guard.py:42-45, 107-116` | B3.a |
| INSERT | B5.1 | `…/regular_program/service.py:247-278`; `non_regular_program/service.py:247-` | B5.1.a, B5.1.b |
| UPDATE | B5.2 | `…/regular_program/service.py:283-311` | B5.2 |
| DELETE | B5.3 | `…/regular_program/service.py:316-328` | B5.3 |
| E2E | – | `testing/api-e2e/e2e-program-rutin.sh`, `testing/api-e2e/e2e-program-non-rutin.sh` | – |

---

## Catatan review

1. ⚠ **`ashnaf` ditimpa `NULL` pada setiap Ubah.** `UPDATE … ashnaf = $9` memakai `body.ashnaf`; FE tidak pernah mengirim `ashnaf` (tidak ada field form, `saveForm` payload tanpa `ashnaf`), sehingga default Pydantic `None` menimpa nilai lama.
   Data dev: 417/417 baris `R` dan 16.183/16.337 baris `N` punya `ashnaf` terisi (migrasi legacy). `ashnaf` kemudian disalin ke `program.realizationdetail.ashnaf` saat Realisasi dibuat (`api-python/…/realization/service.py:394-395, 413-420`).
   Rujukan: `regular_program/service.py:296, 308`; `RegularProgramView.vue:262-270`.
2. ⚠ **Program baru tidak punya `accountno` (dan `fundproductid`).** INSERT tidak mengisi `accountno`, padahal Realisasi menyalin `accountno`/`productid` dari `mustahiqproduct` ke `realizationdetail` (`realization/service.py:391-400`).
   Data dev: semua 417 baris `R` dan 16.337 baris `N` memiliki `accountno`, sehingga baris baru dari menu ini akan `NULL` — perlu dikonfirmasi apakah Realisasi/jurnal memerlukan `accountno` terisi.
3. ⚠ **FE gagal membatasi aksi per-role**: hanya tombol Tambah yang di-`v-if` dengan `auth.hasMenu(...)`; Ubah/Hapus/Detail selalu tampil; RBAC `edit`/`hapus` hanya dicek di BFF (`403 MENU_DENIED` muncul sebagai teks error modal).
4. ⚠ **Tanpa validasi referensial & rentang di server**: `mustahiq_id`, `product_id`, `proposal_id` tidak diperiksa keberadaannya; `distribution_amount` tidak dicek `> 0`; `date_end >= date_start` hanya dicek FE (dan hanya pada Rutin). User single-branch yang memanggil API langsung dapat membuat program untuk mustahiq cabang lain
   (lookup dibatasi cabang, create tidak). Panjang string tidak divalidasi → `500` generik (bukan `422`) bila melebihi `varchar(200)` / `varchar(1)`.
5. ⚠ **DELETE tanpa pemeriksaan keterpakaian**: program yang dirujuk `realizationmemodetail`, `realizationdetail` atau `visit` tetap terhapus (tanpa FK) → referensi menggantung. `lookup_products` tidak memfilter tipe/penggunaan produk (semua produk aktif muncul di kedua menu).
6. ⚠ **Tanpa jejak audit**: `mustahiqproduct` tidak punya kolom `created_by/updated_at`; service tidak menulis `transhistoryofchanges`. `branchcode` tidak dapat diubah lewat Ubah.
7. ⚠ **Inkonsistensi Rutin vs Non Rutin**: lookup mustahiq Rutin hanya memuat 100 nama pertama (alfabet) karena `SearchSelect` Rutin tidak memiliki `@search` (Non Rutin memilikinya, `NonRegularProgramView.vue:456`) — mustahiq di luar 100 pertama tidak dapat dipilih pada Program Rutin.
8. ⚠ **Pembeda tipe tidak dijaga pada guard**: `in_scope(MUSTAHIQ_PRODUCT, …)` tidak memfilter `mustahiqproducttype`; id tipe lain lolos guard dan baru ditolak di `UPDATE/DELETE` dengan `400` (bukan `404`). Lainnya (create): tidak ada pemeriksaan duplikasi program yang sama untuk mustahiq yang sama.
9. Tidak ada transaksi eksplisit (`pool.acquire()` tanpa `conn.transaction()`) — aman karena satu tabel dan satu statement penulis per operasi; `nextval` dan `INSERT` tidak atomik (sequence boleh melompat bila INSERT gagal).
