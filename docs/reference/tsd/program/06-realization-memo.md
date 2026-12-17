# TSD Program — Memo Penyaluran Rutin & Non Rutin (`realizationmemo` · tipe `R` / `N`)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Program / Penyaluran · untuk review DB & alur proses |
| Fungsi | Memo Penyaluran (permintaan pencairan) Rutin dan Non Rutin — header memo + daftar program (detail) bernominal; CRUD langsung, tanpa otorisasi |
| Portal | Zakat (`mziss_laz`, dev `mziss_laz_dev`, schema `program`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `distribution.program.memo-regular` (Rutin) · `distribution.program.memo-non-regular` (Non Rutin) |
| Tabel utama | `program.realizationmemo` (header; pembeda `realizationmemotype` = `'R'`/`'N'`), `program.realizationmemodetail` (detail per program) |
| File acuan FE | `web-vue/src/modules/distribution/views/realization-memo/{RegularMemoView,NonRegularMemoView}.vue`, `components/realization-memo/{MemoPage,MemoTable,MemoFormModal,MemoDeleteModal}.vue`, `useMemoList.ts`, `useMemoForm.ts`, `types.ts`, `routes.ts:77-88` |
| File acuan BFF | `bff-api/app/modules/distribution/realization_memo.py`, `scope.py`, `app/services/session_ctx.py` |
| File acuan api-python | `api-python/app/modules/distribution/realization_memo/{router,schema,service}.py`, `scope_guard.py` |

Memo Penyaluran adalah dokumen internal (nomor, tanggal, perihal, dari, kepada) yang memuat satu atau lebih **program** (`mustahiqproduct`, lihat [05](05-program-regular-non-regular.md))
beserta nominal pencairan per program. Total memo (`realmemoamount`) dihitung server dari jumlah detail. Rutin dan Non Rutin memakai **satu kode bersama**:
FE (`MemoPage` dengan props), BFF (`_make_routes`) dan api-python (`_make_routes`) dipanggil dua kali dengan parameter berbeda — satu-satunya perbedaan data adalah
`realizationmemotype` (`'R'`/`'N'`), menu key, dan prefix URL. Create/Update/Delete berjalan dalam **satu transaksi DB** (`async with transaction()`) yang menulis header + detail secara atomik.
Memo kemudian dipilih pada Realisasi (07), yang memverifikasi memo + tipe-nya dan menyalin nominal detail ke `realizationdetail.memoamount`.

## Peta alur

```mermaid
flowchart LR
    subgraph FE["Front End · web-vue"]
        A1["Route + guard<br/>[A1]"] --> A2["MemoPage: tabel + filter<br/>[A2]"]
        A2 --> A3["lookup programs<br/>[A3]"]
        A3 --> A4["MemoFormModal → save()<br/>[A4]"]
        A2 --> A5["edit / hapus<br/>[A5]"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["require_menu(menu_key) aksi per method<br/>session_json / scoped_path<br/>[B1]"]
    end
    subgraph API["api-python · transaction()"]
        B2["CreateMemoBody / UpdateMemoBody<br/>[B2]"] --> B3["Validasi nomor, detail<br/>[B3]"]
        B3 --> B51["B5.1 header<br/>realizationmemo"]
        B51 --> B52["B5.2 detail<br/>realizationmemodetail"]
    end
    subgraph DB["PostgreSQL · schema program"]
        H[("realizationmemo")]
        D[("realizationmemodetail")]
        SQ[("seq_realizationmemo<br/>seq_realizationmemodetail")]
        MP[("mustahiqproduct (SELECT productid)")]
    end
    A4 --> B1 --> B2
    A5 --> B1
    B51 --> SQ
    B51 --> H
    B52 --> MP
    B52 --> D
```

Tidak ada fase approve: begitu transaksi commit, memo langsung final dan dapat dipilih pada Realisasi.

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | [A2](#cell-a2) |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | [A3](#cell-a3) |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | [A4](#cell-a4) |
| [A4](#cell-a4) | Simpan memo | FE → SIMPAN | A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Aksi lain: list/filter, edit, hapus | FE | A2 | [B1](#cell-b1) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4, A5 | [B2](#cell-b2) |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | [B3](#cell-b3) |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | [B5.1](#cell-b5-1) |
| [B4](#cell-b4) | Urutan tulis (pengganti simpan submission) | Referensi | B3 | [B5.1](#cell-b5-1) |
| [B5.1](#cell-b5-1) | `realizationmemo` — INSERT / UPDATE / DELETE header | POSTING | B3 | [B5.2](#cell-b5-2) |
| [B5.2](#cell-b5-2) | `realizationmemodetail` — INSERT (+ DELETE saat update/hapus) | POSTING | B5.1 | [B6](#cell-b6) |
| [B6](#cell-b6) | Hasil & error | HASIL | B5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Item | Rutin | Non Rutin |
|---|---|---|
| Path | `/distribution/program/memo-regular` | `/distribution/program/memo-non-regular` |
| Route name | `distribution-program-memo-regular` | `distribution-program-memo-non-regular` |
| `meta.menu_key` | `distribution.program.memo-regular` | `distribution.program.memo-non-regular` |
| Komponen | `RegularMemoView.vue` → `MemoPage` | `NonRegularMemoView.vue` → `MemoPage` |
| `apiPrefix` (props) | `/api/distribution/realization-memo/regular` | `/api/distribution/realization-memo/non-regular` |
| Rujukan | `routes.ts:77-82` | `routes.ts:83-88` |

Perbedaan pada props `MemoPage`: `pickerHeading` ("Tambah Program" vs "Tambah Program Non Rutin"), `searchLabel` ("Cari Program Rutin" vs "Cari Program Non Rutin"),
`deleteWarning` (Rutin: "…Semua detail program akan ikut terhapus."; Non Rutin: kalimat pendek tanpa peringatan detail). Keduanya terdaftar di `shared/constants/menu-keys.ts:81-82`.

```python
# guard navigasi (app/router/guards.ts:25-27)
if route.meta.menu_key and not auth.hasMenu(route.meta.menu_key):
    redirect(name='dashboard', query={'denied': menu_key})
# di MemoPage.vue: tombol "Tambah Memo", dan di MemoTable.vue tombol Edit/Hapus
# TIDAK dibungkus v-if apa pun (tidak ada auth.hasMenu / pengecekan aksi)  ⚠
```

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

`MemoPage.vue` memanggil `onMounted(load)` (memuat otomatis saat halaman dibuka) dan terdiri dari: header + tombol **Tambah Memo**, toolbar filter (Dari, Sampai, Cari + tombol **Tampilkan**),
bar hitung rekaman + `TablePagination` (di atas tabel, "Showing X–Y of Z records"), `MemoTable` (kolom Nomor Memo · Tanggal · Perihal · Dari · Kepada · Total Pencairan · Aksi Edit/Hapus), `MemoFormModal`, `MemoDeleteModal`.

**Form memo** (`MemoFormModal.vue`, state `FormState` di `useMemoForm.ts`/`types.ts`):

| Label | `v-model` | Tipe | Wajib | Validasi FE (`save()`, `useMemoForm.ts:133-139`) | Komponen |
|---|---|---|---|---|---|
| Nomor Memo | `form.memo_number` | string (trim) | ya | `'Nomor memo harus diisi'` | `Input` (placeholder `MAI.DPNY/00001/2026`) |
| Tanggal Memo | `form.memo_date` | ISO `YYYY-MM-DD` | ya | `'Tanggal memo harus diisi'` | `DateField` |
| Perihal | `form.memo_subject` | string (trim) | ya | `'Perihal harus diisi'` | `Input` |
| Dari | `form.memo_from` | string (trim) | ya | `'Dari harus diisi'` | `Input` |
| Kepada | `form.memo_to` | string (trim) | ya | `'Kepada harus diisi'` | `Input` |
| Pencarian program | `programSearch` | string | – | debounce 300 ms memicu lookup | `Input` |
| Nominal (picker) | `addAmount` | number (`v-model.number`, `min=0`) | ya saat menambah | `'Nominal harus lebih dari 0'` | `Input type=number` |
| Daftar Program (detail) | `form.details[]` (`mustahiq_product_id`, `amount` + label tampilan) | array | ≥ 1 | `'Tambahkan minimal satu program penyaluran'`; duplikat: `'Program sudah ada dalam daftar'`; program belum dipilih: `'Pilih program terlebih dahulu'` | daftar hasil lookup + tabel detail (nominal per baris editable `Input`) |
| Total Pencairan | `totalAmount` (computed) | Σ `d.amount` | – | hanya tampilan | – |

Validasi `> 0` hanya berlaku saat **menambah** program ke daftar (`addProgramToDetail`, `useMemoForm.ts:107-126`); nominal baris yang kemudian diedit di tabel tidak divalidasi ulang saat simpan.
Nominal awal diisi otomatis dari `distribution_amount` program yang dipilih (`selectProgram`, `useMemoForm.ts:102-105`). `branch_code` dan `user_input` bukan field FE.

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Endpoint BFF | Kapan | Dipakai untuk | Rujukan |
|---|---|---|---|
| `GET {apiPrefix}?page&page_size&search&date_from&date_to` | `onMounted(load)`, klik **Tampilkan**/Enter, ganti halaman, dan setelah simpan/hapus (`@saved`/`@deleted` → `load`) | Isi tabel | `MemoPage.vue:61`; `useMemoList.ts:30-52` |
| `GET {apiPrefix}/lookup/programs[?search=]` | `openCreate()` dan `openEdit()` (`loadPrograms('')`), lalu tiap `programSearch` berubah (debounce 300 ms) | Daftar program yang bisa ditambahkan ke memo (tipe program ikut tipe memo) | `useMemoForm.ts:27-43, 57-66, 93` |
| `GET {apiPrefix}/{memo_id}` | `openEdit(row)` | Mengisi form edit (header + `details[]`) | `useMemoForm.ts:68-100` |

Daftar hasil lookup menyaring program yang sudah ada di `form.details` (`filteredLookup`) dan hanya menampilkan 50 teratas (`slice(0, 50)` di `MemoFormModal.vue`); server membatasi 200 baris. Kegagalan lookup diabaikan (tanpa toast).

```sql
-- lookup_programs (api-python/…/realization_memo/service.py:45-85); $1 = 'R' / 'N' (tipe memo), $2 = %search% lower-case
SELECT mp.mustahiqproductid, mp.mustahiqproductname, p.productname, c.customername,
       CAST(mp.distributionamount AS DOUBLE PRECISION) AS distributionamount
FROM program.mustahiqproduct mp
JOIN program.product  p ON p.productid  = mp.productid
JOIN program.mustahiq m ON m.mustahiqid = mp.mustahiqid
JOIN program.customer c ON c.customerid = m.customerid
WHERE mp.mustahiqproducttype = $1
  AND ( LOWER(COALESCE(c.customername,'')) LIKE $2
     OR LOWER(COALESCE(p.productname,''))  LIKE $2
     OR LOWER(COALESCE(mp.mustahiqproductname,'')) LIKE $2 )   -- hanya bila search terisi
ORDER BY c.customername, p.productname
LIMIT 200;
```

<a id="cell-a4"></a>
### Cell A4 · Simpan memo

> 🧭 Tahap: FE → SIMPAN · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def save():                                          # useMemoForm.ts:133-169
    if not memo_number.strip():  toast.error('Nomor memo harus diisi'); return
    if not memo_subject.strip(): toast.error('Perihal harus diisi'); return
    if not memo_from.strip():    toast.error('Dari harus diisi'); return
    if not memo_to.strip():      toast.error('Kepada harus diisi'); return
    if not memo_date:            toast.error('Tanggal memo harus diisi'); return
    if len(details) == 0:        toast.error('Tambahkan minimal satu program penyaluran'); return
    formLoading = True
    try:
        body = {memo_number, memo_subject, memo_from, memo_to, memo_date,
                details: [{mustahiq_product_id, amount} for d in details]}
        if formMode == 'create':
            POST {apiPrefix}                 body ; toast.success('Memo berhasil dibuat')
        else:
            PUT  {apiPrefix}/{memo_id}       body ; toast.success('Memo berhasil diperbarui')
        showForm = False; onSaved()          # → load()
    except ApiError as e:
        toast.error(e.message or 'Gagal menyimpan memo')
    finally:
        formLoading = False
```

Contoh payload (Rutin, 2 program):

```json
{
  "memo_number": "MAI.DPNY/00001/2026",
  "memo_subject": "Pencairan beasiswa Desember 2026",
  "memo_from": "Divisi Penyaluran",
  "memo_to": "Divisi Keuangan",
  "memo_date": "2026-12-07",
  "details": [
    { "mustahiq_product_id": 401, "amount": 1500000 },
    { "mustahiq_product_id": 402, "amount": 750000 }
  ]
}
```

`branch_code` tidak dikirim FE; BFF menambahkannya pada create ([B1](#cell-b1)). `user_input` tidak ada di payload maupun di model server (lihat Catatan review #1).
Error: semua `ApiError` ditampilkan dengan `toast.error(e.message)`; `401` dialihkan oleh `client.ts`; `403 MENU_DENIED`, `400 VALIDATION_ERROR` (mis. nomor memo sudah ada), `404`, `422`, `500` hanya tampil sebagai pesan toast. Tidak ada penanganan khusus `409`.

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1)

| Aksi | Fungsi | Request | Perilaku |
|---|---|---|---|
| List / paging / filter | `useMemoList.load/goto/search` | `GET {apiPrefix}` | Default `page_size=25` (diselaraskan dengan `pagination.page_size` respons); filter tanggal berlaku pada `realmemodate`; `search` mencocokkan nomor/perihal/dari. Error → `errorMsg` + `toast.error` |
| Edit | `openEdit(row)` | `GET {apiPrefix}/{memo_id}` lalu `PUT` (lihat A4) | Gagal memuat → `toast.error('Gagal memuat detail memo')`, modal ditutup |
| Hapus | `MemoDeleteModal.confirmDelete` | `DELETE {apiPrefix}/{memo_id}` | `deleteLoading` aktif; sukses `toast.success('Memo berhasil dihapus')`, emit `deleted` → reload; gagal `toast.error(e.message ?? 'Gagal menghapus memo')`; `finally` mereset loading (`MemoDeleteModal.vue`) |
| Cetak / export | – | – | Tidak ada |
| Revisi REJECTED | – | – | Tidak berlaku (tidak ada otorisasi) |

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4), [A5](#cell-a5) · Lanjut: [B2](#cell-b2)

`realization_memo.py` mendefinisikan `_make_routes(router, api_prefix, menu_key)` dan memanggilnya untuk Rutin dan Non Rutin (`:133-134`). `require_menu(menu_key)` dipanggil **tanpa `action`**:
aksi turunan method (GET→`view`, POST→`tambah`, PUT→`edit`, DELETE→`hapus`; `bff-api/app/services/auth.py:106-119`).

| Method + path BFF | Aksi RBAC | Pengaturan cabang | Target api-python | Rujukan |
|---|---|---|---|---|
| `GET …/lookup/programs` | view | **tidak ada** (`params` hanya `search`) ⚠ | `GET /api/distribution/realization-memo/{regular\|non-regular}/lookup/programs` | `:34-47` |
| `GET …` (list) | view | `_resolve_branch()`: `all` → tanpa filter; selain itu `branch_code = primary_branch` | `GET …` | `:49-73`, `:25-29` |
| `GET …/{memo_id}` | view | `branch_scope(request)` → `scope_branch` | `GET …/{memo_id}` | `:75-85` |
| `POST …` | tambah | `session_json(request, force_branch=True)` → `body['branch_code']=resolve_branch(...)` | `POST …` | `:87-97` |
| `PUT …/{memo_id}` | edit | `session_json(request)`; path `scoped_path()` (`?scope_branch=`) | `PUT …/{memo_id}` | `:99-114` |
| `DELETE …/{memo_id}` | hapus | `scoped_path()` | `DELETE …/{memo_id}` | `:116-130` |

Aturan `resolve_branch` sama dengan [05 §B1](05-program-regular-non-regular.md#cell-b1) (`session_ctx.py:56-79`): single-branch dikunci ke `primary_branch` (`403 BRANCH_DENIED` bila meminta cabang lain); `all` → `requested or primary or '001'`.
BFF menimpa field `IDENTITY_FIELDS` hanya bila ada pada body; body memo tidak memuatnya dan model server tidak punya `user_input`, sehingga **identitas pembuat tidak sampai ke DB**.

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`schema.py:43-65` (`MemoDetailInput`, `CreateMemoBody`, `UpdateMemoBody`).

| Model | Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|---|
| `MemoDetailInput` | `mustahiq_product_id` | `int` | ya | – | – |
| | `amount` | `float` | ya | – | tanpa `gt=0` |
| `CreateMemoBody` | `memo_number` | `str` | ya | – | tanpa `max_length` (kolom `varchar(100)`) |
| | `memo_subject` | `str` | ya | – | (kolom `varchar(100)`) |
| | `memo_from` | `str` | ya | – | (kolom `varchar(100)`) |
| | `memo_to` | `str` | ya | – | (kolom `varchar(100)`) |
| | `memo_date` | `str` (ISO) | ya | – | `date.fromisoformat` di service |
| | `branch_code` | `str \| None` | tidak | `None` | diisi BFF |
| | `details` | `list[MemoDetailInput]` | ya | – | tanpa `min_length`; dicek di service |
| `UpdateMemoBody` | sama dengan Create **tanpa `branch_code`** | | | | |

Query list: `date_from`/`date_to` (maks 10), `search` (maks 100), `branch_code` (maks 10), `page ≥ 1`, `page_size` 1–500 (default 25). Respons list `{rows, pagination}`; detail = `MemoRow` + `details[]` (`memo_detail_id`, `mustahiq_product_id`, `product_name`, `mustahiq_name`, `program_detail_name`, `amount`).

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B5.1](#cell-b5-1)

```python
# router.py (_make_routes) — setiap endpoint
if not await ping():  return 503 DB_UNAVAILABLE 'Database not ready'
# by-id (GET / PUT / DELETE)
if not await in_scope(REALIZATION_MEMO, memo_id, scope_branch):
    return 404 NOT_FOUND 'Memo realisasi tidak ditemukan'
# GET detail
if get_memo(memo_id, memo_type) is None:  raise HTTPException(404, 'Memo tidak ditemukan')

# service.create_memo / update_memo  (service.py:238-251, 300-316)
if not body.details:
    raise ValueError('Memo harus memiliki minimal satu program penyaluran')          # → 400 VALIDATION_ERROR
total_amount = sum(d.amount for d in body.details)
async with transaction() as conn:
    if existing := sql("B3.a"):                                                       # create
        raise ValueError(f'Nomor memo {body.memo_number} sudah ada di database')     # → 400
    # update:
    if existing := sql("B3.b"):
        raise ValueError(f'Nomor memo {body.memo_number} sudah digunakan')           # → 400
    ...
# service.update_memo — setelah UPDATE header
if result == 'UPDATE 0':  raise ValueError('Memo tidak ditemukan')                    # → 400
# service.delete_memo
if not sql("B3.c"):       raise ValueError('Memo tidak ditemukan')                    # → 400
```

```sql
-- B3.a  cek nomor memo saat create (service.py:245-249) — lintas tipe, lintas cabang
SELECT realmemoid FROM program.realizationmemo WHERE realmemonumber = $1;

-- B3.b  cek nomor memo saat update (service.py:307-314)
SELECT realmemoid FROM program.realizationmemo
WHERE realmemonumber = $1 AND realmemoid <> $2;

-- B3.c  cek keberadaan + tipe saat delete (service.py:373-376)
SELECT realmemoid FROM program.realizationmemo
WHERE realmemoid = $1 AND realizationmemotype = $2;

-- B3.d  guard cabang by-id (scope_guard.py:50-53; hanya bila scope_branch terisi)
SELECT 1 FROM program.realizationmemo rm WHERE rm.realmemoid = $1 AND rm.branchcode = $2;
```

Yang **tidak** divalidasi: keberadaan `mustahiq_product_id` (bila tidak ada, `productid` detail menjadi `NULL`, bukan error), kesesuaian tipe program dengan tipe memo, kesesuaian cabang program dengan cabang memo,
`amount > 0`, duplikasi `mustahiq_product_id` dalam satu memo, batas nominal terhadap `distributionamount` program, panjang string. Pengecekan nomor memo tidak diikuti unique constraint DB (hanya PK) dan tidak di-lock.

<a id="cell-b4"></a>
### Cell B4 · Urutan tulis (tanpa otorisasi)

> 🧭 Tahap: Referensi · Dari: [B3](#cell-b3)

Memo **tidak** melewati `otorisasi.submission` (lihat [Finance 00](../finance/00-authorization.md) sebagai pembanding); tidak ada limit atau maker-checker. Seluruh operasi tulis berada di satu `async with transaction() as conn`
(`app/shared/db.py:100-112`: satu koneksi + `conn.transaction()`; exception → ROLLBACK seluruhnya).

| Operasi | Urutan di dalam satu transaksi |
|---|---|
| Create | B3.a → `nextval(seq_realizationmemo)` → INSERT header → per detail: `SELECT productid` → `nextval(seq_realizationmemodetail)` → INSERT detail |
| Update | B3.b → UPDATE header (tipe disaring) → `DELETE` semua detail memo → per detail: `SELECT productid` → `nextval` → INSERT detail (id detail **baru**) |
| Delete | B3.c → `DELETE` detail → `DELETE` header |

Tidak ada `SELECT … FOR UPDATE`; dua request bersamaan dengan `memo_number` sama dapat sama-sama lolos B3.a lalu menghasilkan nomor ganda (tidak ada unique index).

<a id="cell-b5-1"></a>
### Cell B5.1 · `program.realizationmemo` (header)

> 🧭 Tahap: POSTING · Dari: [B3](#cell-b3) · Lanjut: [B5.2](#cell-b5-2)

```python
def create_memo(memo_type, body, user_input=None):         # service.py:238-295
    ...
    async with transaction() as conn:
        ...B3.a...
        memo_id = sql("B5.1.a")
        sql("B5.1.b", memo_id, body, total_amount, memo_type,
            user_input,           # router memanggil create_memo(memo_type=…, body=…) → user_input = None  ⚠
            body.branch_code)     # dari BFF
        for d in body.details: ...B5.2...

def update_memo(memo_id, memo_type, body):                 # service.py:300-366
    ...
    sql("B5.1.c", ...)            # branchcode / userinput / inputdate / type TIDAK diubah

def delete_memo(memo_id, memo_type):                       # service.py:371-390
    sql("B5.2.c"); sql("B5.1.d")
```

```sql
-- B5.1.a
SELECT nextval('program.seq_realizationmemo');

-- B5.1.b  INSERT header (service.py:254-272)
INSERT INTO program.realizationmemo (
    realmemoid, realmemonumber, realmemosubject, realmemoamount,
    realmemofrom, realmemoto, realizationmemotype,
    realmemodate, inputdate, userinput, branchcode
) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, NOW(), $9, $10);

-- B5.1.c  UPDATE header (service.py:318-340)
UPDATE program.realizationmemo SET
    realmemonumber  = $2,
    realmemosubject = $3,
    realmemoamount  = $4,
    realmemofrom    = $5,
    realmemoto      = $6,
    realmemodate    = $7
WHERE realmemoid = $1
  AND realizationmemotype = $8;

-- B5.1.d  DELETE header (service.py:386-390)
DELETE FROM program.realizationmemo WHERE realmemoid = $1 AND realizationmemotype = $2;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `realmemoid` | `$1` | sequence `program.seq_realizationmemo` |
| `realmemonumber` | `$2` | `payload.memo_number` |
| `realmemosubject` | `$3` | `payload.memo_subject` |
| `realmemoamount` | `$4` (`double precision`) | `sum(d.amount for d in payload.details)` (dihitung server) |
| `realmemofrom` / `realmemoto` | `$5` / `$6` | `payload.memo_from` / `payload.memo_to` |
| `realizationmemotype` | `$7` | konstanta router: `_REGULAR_TYPE='R'` / `_NON_REGULAR_TYPE='N'` (`router.py:38-39`) |
| `realmemodate` | `$8` (`timestamp`) | `date.fromisoformat(payload.memo_date)` |
| `inputdate` | `NOW()` | fungsi DB |
| `userinput` | `$9` | argumen `user_input` = **`None`** (tidak diteruskan router) → `NULL` ⚠ |
| `branchcode` | `$10` | `payload.branch_code` ← BFF `resolve_branch` |
| `dokumenid` | tidak diisi | `NULL` |

> Output: 1 baris header; `realmemoamount` = total nominal detail; `userinput=NULL`; Update tidak mengubah `inputdate`, `userinput`, `branchcode`, `realizationmemotype`.

<a id="cell-b5-2"></a>
### Cell B5.2 · `program.realizationmemodetail` (detail)

> 🧭 Dari: [B5.1](#cell-b5-1) · Lanjut: [B6](#cell-b6)

```python
for detail in body.details:                                  # create: service.py:272-293; update: 345-366
    mp_row = sql("B5.2.a", detail.mustahiq_product_id)       # fetchrow
    product_id = mp_row['productid'] if mp_row else None     # program tak ada → None (tanpa error)
    detail_id  = sql("B5.2.b")                               # nextval per baris
    sql("B5.2.c", detail_id, memo_id, detail.mustahiq_product_id, product_id, detail.amount)

# update: sebelum loop → sql("B5.2.d") hapus SEMUA detail lama memo_id (id detail berganti)
# delete: sql("B5.2.d") lalu header dihapus (B5.1.d)
```

```sql
-- B5.2.a  ambil productid program
SELECT productid FROM program.mustahiqproduct WHERE mustahiqproductid = $1;

-- B5.2.b
SELECT nextval('program.seq_realizationmemodetail');

-- B5.2.c  INSERT detail (service.py:282-293)
INSERT INTO program.realizationmemodetail (
    realmemodetailid, realmemoid, mustahiqproductid, productid, realmemodetailamount
) VALUES ($1, $2, $3, $4, $5);

-- B5.2.d  DELETE detail (update: service.py:342-345; delete: service.py:380-383)
DELETE FROM program.realizationmemodetail WHERE realmemoid = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `realmemodetailid` | `$1` | sequence `program.seq_realizationmemodetail` (satu `nextval` per baris) |
| `realmemoid` | `$2` | `memo_id` header (B5.1.a) |
| `mustahiqproductid` | `$3` | `detail.mustahiq_product_id` |
| `productid` | `$4` | lookup B5.2.a (`mustahiqproduct.productid`); `NULL` bila program tidak ditemukan |
| `realmemodetailamount` | `$5` (`double precision`) | `detail.amount` |

> Output (create, 2 program): 1 header + 2 detail. Output (update): header diubah; **semua detail lama dihapus dan dibuat ulang dengan id baru** (jumlah baris mengikuti `details` baru).
> Output (delete): detail memo dan header terhapus dalam satu transaksi.

Hubungan ke Realisasi (07): `realization.realmemoid` mereferensikan `realizationmemo.realmemoid`; saat Realisasi dibuat, `memoamount` detail Realisasi disalin dari
`realizationmemodetail.realmemodetailamount` berdasarkan `(mustahiqproductid, realmemoid)` (`api-python/…/realization/service.py:380-389`). Memo tidak menyimpan status "sudah direalisasi".

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B1](#cell-b1)–[B5](#cell-b5-1)

| Kondisi | Data DB | HTTP / kode | Pesan |
|---|---|---|---|
| Create sukses | +1 header, +N detail | `201`, `{"data":{"memo_id":N}}` | – |
| Update sukses | header diubah; detail diganti total | `200`, `{"data":{"memo_id":N}}` | – |
| Delete sukses | −1 header, −N detail | `200`, `{"data":{"memo_id":N}}` | – |
| `details` kosong | rollback / tidak ada | `400 VALIDATION_ERROR` | `Memo harus memiliki minimal satu program penyaluran` |
| Nomor memo sudah ada | rollback | `400 VALIDATION_ERROR` | `Nomor memo … sudah ada di database` (create) / `… sudah digunakan` (update) |
| id/tipe memo tidak ditemukan (update/delete/get tipe berbeda) | rollback | `400` (update/delete: `Memo tidak ditemukan`); GET: `404` `Memo tidak ditemukan` | – |
| Memo bukan milik cabang user (by-id) | – | `404 NOT_FOUND` | `Memo realisasi tidak ditemukan` |
| Tanpa aksi pada menu | – | `403 MENU_DENIED` (BFF) | `Menu '…' (aksi '…') tidak diizinkan` |
| Body tidak sesuai skema | – | `422 VALIDATION_ERROR` | – |
| Tanggal bukan ISO | rollback | `400 VALIDATION_ERROR` | `Invalid isoformat string …` |
| String melebihi `varchar(100)` | rollback | `500 INTERNAL_ERROR` | pesan generik |
| DB tidak siap | – | `503 DB_UNAVAILABLE` | `Database not ready` |

---

## Matriks skenario → data terbentuk

| # | Skenario | Cabang if/else | `realizationmemo` | `realizationmemodetail` | Catatan |
|---|---|---|---|---|---|
| 1 | Tambah memo Rutin, 1 program | `memo_type='R'`, 1 detail | +1 (`'R'`) | +1 | total = nominal tunggal |
| 2 | Tambah memo Rutin, N program | loop N detail | +1 | +N | `realmemoamount` = Σ amount |
| 3 | Tambah memo Non Rutin | `memo_type='N'` | +1 (`'N'`) | +N | menu/endpoint terpisah |
| 4 | Program tidak ditemukan | `mp_row is None` | +1 | +1 dengan `productid=NULL` | tanpa error ⚠ |
| 5 | Nomor memo sudah ada | B3.a menemukan baris | 0 | 0 | `400`, rollback |
| 6 | `details` kosong | `not body.details` | 0 | 0 | `400` |
| 7 | Ubah memo | UPDATE header; DELETE detail; INSERT ulang | 1 diubah | −lama, +baru (id baru) | `inputdate`/`userinput`/`branchcode` tetap |
| 8 | Hapus memo | B3.c ada | −1 | −N | tanpa cek Realisasi ⚠ |
| 9 | User single-branch, memo cabang lain | `in_scope` false | 0 | 0 | `404` |
| 10 | Lookup programs (single-branch) | – | – | – | **tidak** difilter cabang ⚠ |

---

## Keterlacakan

| Langkah | Cell | File:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & guard | A1 | `web-vue/src/modules/distribution/routes.ts:77-88`; `web-vue/src/app/router/guards.ts:25-27` | – |
| Halaman, list, filter | A2 | `…/components/realization-memo/MemoPage.vue:61`; `useMemoList.ts:30-52` | – |
| Lookup program | A3 | `…/useMemoForm.ts:27-43`; `api-python/…/realization_memo/service.py:45-85` | A3 (lookup_programs) |
| Form & simpan | A4 | `…/useMemoForm.ts:107-126, 133-169` | – |
| Hapus | A5 | `…/MemoDeleteModal.vue` (`confirmDelete`) | – |
| BFF route | B1 | `bff-api/…/realization_memo.py:32-134`; `bff-api/app/services/session_ctx.py:56-154` | – |
| Model input | B2 | `api-python/…/realization_memo/schema.py:43-65` | – |
| Validasi + guard | B3 | `…/realization_memo/router.py:73-122`; `service.py:238-251, 300-316, 371-379`; `scope_guard.py:50-53` | B3.a–B3.d |
| Header memo | B5.1 | `…/realization_memo/service.py:252-272, 318-340, 386-390` | B5.1.a–B5.1.d |
| Detail memo | B5.2 | `…/realization_memo/service.py:274-293, 342-366, 380-383` | B5.2.a–B5.2.d |
| Transaksi DB | B4 | `api-python/app/shared/db.py:100-112` | – |
| Konsumsi memo oleh Realisasi | – | `api-python/…/realization/service.py:330-340, 380-389` | – |
| E2E | – | `testing/api-e2e/e2e-memo-penyaluran.sh` | – |

---

## Catatan review

1. ⚠ **`userinput` selalu `NULL` untuk memo baru.** `create_memo(..., user_input=None)` menerima argumen, tetapi router memanggil `create_memo(memo_type=memo_type, body=body)` tanpa `user_input`
   (`router.py:89`); `CreateMemoBody` tidak punya field pengguna dan `session_json` hanya menimpa field identitas yang sudah ada pada body. Data dev: seluruh 179 memo `R` dan 5.553 memo `N` hasil migrasi punya `userinput` terisi, sehingga memo baru kehilangan jejak pembuat. `dokumenid` juga tidak pernah diisi.
2. ⚠ **Memo dapat dihapus/diubah walau sudah dipakai Realisasi.** `delete_memo` hanya menghapus detail + header tanpa mengecek `program.realization.realmemoid`; `update_memo` mengganti seluruh detail (id baru, nominal baru) tanpa menyinkronkan `realizationdetail.memoamount`
   yang sudah disalin Realisasi. Realisasi yang ada akan menunjuk memo yang hilang (di sisi daftar, `LEFT JOIN … realizationmemo` menghasilkan nilai kosong, `realization/service.py:196, 232`).
3. ⚠ **Lookup program tidak dibatasi cabang.** `lookup_programs` tidak punya parameter `scope_branch` dan BFF tidak menyertakan `branch_scope` (`realization_memo.py:34-47`), padahal lookup program pada modul Monitoring dan lookup mustahiq pada Program sudah dibatasi cabang (S1).
   User single-branch dapat memilih dan memasukkan program cabang lain ke memo-nya; server pun tidak memeriksa kesesuaian cabang program dengan cabang memo saat `INSERT` detail.
4. ⚠ **Validasi server tipis**: tidak ada pemeriksaan `amount > 0`, duplikasi `mustahiq_product_id` pada satu memo, kesesuaian tipe program (`R`/`N`) dengan tipe memo, atau batas nominal terhadap `distributionamount`; program yang tidak ada menghasilkan `productid=NULL` tanpa error.
   FE hanya memvalidasi `> 0` dan duplikat pada saat menambah (nominal yang diedit lalu tidak divalidasi ulang).
5. ⚠ **Keunikan nomor memo tidak dijamin**: pemeriksaan B3.a/B3.b berupa `SELECT` tanpa lock dan tanpa unique index (hanya PK) — race pada dua simpan serentak dapat menghasilkan nomor ganda. Pemeriksaan juga lintas tipe & lintas cabang (nomor memo Rutin menghalangi nomor sama di Non Rutin dan di cabang lain; pesan "sudah ada di database" membocorkan keberadaan nomor lintas cabang).
6. ⚠ **FE tidak membatasi aksi per-role**: tombol Tambah Memo, Edit, Hapus selalu tampil (tidak ada `auth.hasMenu`); penolakan baru muncul dari BFF (`403 MENU_DENIED`) sebagai toast. Halaman memuat data otomatis saat mount (`onMounted(load)`) walau toolbar menyediakan tombol "Tampilkan" dan teks "Klik Tampilkan untuk memuat data" (`MemoPage.vue:61, 115`) — teks tersebut hanya terlihat sesaat sebelum load pertama selesai.
7. `inputdate` memakai `NOW()` (waktu server DB), `realmemodate` disimpan sebagai `timestamp` 00:00:00. `realmemoamount` dan `realmemodetailamount` bertipe `double precision` (bukan `numeric`) → potensi galat pembulatan pada penjumlahan nominal berkoma; program (`distributionamount`) memakai `numeric(30,2)`.
8. Update memo menghapus lalu membuat ulang detail sehingga `realmemodetailid` berganti pada setiap simpan (sequence terus naik); tidak ada riwayat perubahan memo (`transhistoryofchanges` tidak ditulis).
