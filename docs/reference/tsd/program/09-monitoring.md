# TSD Program — Monitoring Program Penyaluran / Kunjungan (`visit` · tipe `P`)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Program / Penyaluran · untuk review DB & alur proses |
| Fungsi | Monitoring Program Penyaluran — pencatatan kunjungan ke mustahiq/program (header + pihak yang bertemu + tujuan/hasil/tindak lanjut); CRUD langsung, tanpa otorisasi |
| Portal | Zakat (`mziss_laz`, dev `mziss_laz_dev`, schema `program`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `distribution.monitoring.list` |
| Tabel utama | `program.visit` (header, `visittype='P'`), `program.visitperson` (`visitpersontype` `A`/`S`), `program.visititem` (`visititemtype` `P`/`R`/`F`) |
| File acuan FE | `web-vue/src/modules/distribution/views/monitoring/MonitoringVisitView.vue`, `components/monitoring/{MonitoringVisitFormDialog,MonitoringVisitMainTab,MonitoringVisitPersonsTable,MonitoringVisitTextList,MonitoringVisitDeleteDialog}.vue`, `useMonitoringVisitForm.ts`, `useMonitoringVisitLookups.ts`, `types.ts`, `routes.ts:101-106` |
| File acuan BFF | `bff-api/app/modules/distribution/monitoring.py`, `scope.py`, `app/services/session_ctx.py` |
| File acuan api-python | `api-python/app/modules/distribution/monitoring/{router,schema,service}.py`, `scope_guard.py` |

Kunjungan mencatat: header (tanggal, lokasi, alamat, mustahiq, program opsional), pihak yang bertemu (Amil/BPZIS = `A`, Mustahiq = `S`), serta tiga daftar teks:
Tujuan (`P`), Hasil (`R`), Tindak Lanjut (`F`). Create/Update/Delete berjalan dalam **satu transaksi DB** (`conn.transaction()`); Update memakai pola
**hapus semua anak lalu sisipkan ulang**. Tidak ada kolom pembuat/cabang pada `program.visit`; cabang kunjungan diturunkan dari program (`mustahiqproduct.branchcode`)
dengan fallback cabang mustahiq. **Temuan utama**: bentuk payload FE tidak cocok dengan skema server (lihat Catatan review #1).

## Peta alur

```mermaid
flowchart LR
    subgraph FE["Front End · web-vue"]
        A1["Route + guard<br/>[A1]"] --> A2["Filter periode + Tampilkan<br/>[A2]"]
        A2 --> A3["Lookup mustahiq / program<br/>[A3]"]
        A3 --> A4["FormDialog → saveVisit<br/>[A4]"]
        A2 --> A5["lihat / ubah / hapus<br/>[A5]"]
    end
    subgraph BFF["BFF · bff-api"]
        B1["require_menu(distribution.monitoring.list)<br/>branch_scope / scoped_path<br/>[B1]"]
    end
    subgraph API["api-python · conn.transaction()"]
        B2["CreateVisitBody / UpdateVisitBody<br/>[B2]"] --> B3["Validasi<br/>[B3]"]
        B3 --> B51["B5.1 visit"] --> B52["B5.2 visitperson"] --> B53["B5.3 visititem"]
    end
    subgraph DB["PostgreSQL · schema program"]
        V[("visit")]
        VP[("visitperson")]
        VI[("visititem")]
        SQ[("seq_visit · seq_visitperson · seq_visititem")]
    end
    A4 --> B1 --> B2
    A5 --> B1
    B51 --> SQ
    B51 --> V
    B52 --> VP
    B53 --> VI
```

Tanpa fase approve; semua perubahan langsung final setelah commit.

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | [A2](#cell-a2) |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | [A3](#cell-a3) |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | [A4](#cell-a4) |
| [A4](#cell-a4) | Simpan kunjungan | FE → SIMPAN | A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Aksi lain: list, lihat, ubah, hapus | FE | A2 | [B1](#cell-b1) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4, A5 | [B2](#cell-b2) |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | [B3](#cell-b3) |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | [B5.1](#cell-b5-1) |
| [B4](#cell-b4) | Urutan tulis (pengganti simpan submission) | Referensi | B3 | [B5.1](#cell-b5-1) |
| [B5.1](#cell-b5-1) | `visit` — INSERT / UPDATE / DELETE | POSTING | B3 | [B5.2](#cell-b5-2) |
| [B5.2](#cell-b5-2) | `visitperson` — INSERT (+ DELETE) | POSTING | B5.1 | [B5.3](#cell-b5-3) |
| [B5.3](#cell-b5-3) | `visititem` — INSERT (+ DELETE) | POSTING | B5.2 | [B6](#cell-b6) |
| [B6](#cell-b6) | Hasil & error | HASIL | B5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Item | Nilai |
|---|---|
| Path / name | `/distribution/monitoring` · `distribution-monitoring` |
| `meta.menu_key` | `distribution.monitoring.list` (`routes.ts:101-106`; terdaftar `menu-keys.ts:85`) |
| Komponen | `MonitoringVisitView.vue` |

```python
# guard navigasi (app/router/guards.ts:25-27)
if not auth.hasMenu('distribution.monitoring.list'): redirect('dashboard', denied=...)
# di view — kontrol akses TIDAK memakai menu/aksi, melainkan nama role hard-coded:
if 'DIST' in auth.user.roles:  tampilkan tombol "Tambah" (View.vue:175) dan ikon "Ubah" (View.vue:245)
tombol "Lihat" (Eye) dan "Hapus" (Trash2) selalu tampil  ⚠   # View.vue:237, 252
```

Aksi RBAC sebenarnya (`tambah`/`edit`/`hapus`) dicek di BFF ([B1](#cell-b1)).

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

Layar berpola laporan: kartu filter (Tanggal Awal, Tanggal Akhir, tombol **Tampilkan Data**) → state kosong "Pilih periode lalu klik …" → setelah dimuat: toolbar (kolom "Cari…" **disabled**, tombol Tambah) → paginasi di atas tabel → tabel
(Tanggal · Mustahiq · Program · Detail Program · Lokasi · Aksi). Data **tidak** dimuat saat mount: `onMounted` hanya mengisi kedua tanggal dengan hari ini; `loadData()` berhenti bila `hasLoaded=false` (`View.vue:47-53`).

**Filter**

| Label | `v-model` | Tipe | Wajib | Komponen |
|---|---|---|---|---|
| Tanggal Awal | `beginDate` | ISO `YYYY-MM-DD` (default hari ini) | ya (server) | `DateField` |
| Tanggal Akhir | `endDate` | ISO (default hari ini) | ya (server) | `DateField` |

**Form (`MonitoringVisitFormDialog.vue`, PrimeVue `Dialog` + `TabView`; mode `create`/`edit`/`view`)**

| Tab | Label | `v-model` | Tipe | Wajib | Validasi FE (`validateForm`, `useMonitoringVisitForm.ts:327-358`) | Komponen |
|---|---|---|---|---|---|---|
| Data Utama | Nama Mustahiq | `form.mustahiq_id` | number\|null | ya | `'Mustahiq harus dipilih'` (null/0) | `SearchSelect remote` |
| Data Utama | Program Penyaluran | `form.mustahiq_product_id` | number\|null | tidak | – (aktif setelah mustahiq dipilih) | `SearchSelect remote` |
| Data Utama | Alamat | `form.visit_address` | string, `maxlength=200` | ya | `'Alamat harus diisi'` | `textarea` (terisi otomatis dari alamat mustahiq saat dipilih) |
| Data Utama | Tempat Pertemuan | `form.visit_location` | string, `maxlength=200` | ya | `'Tempat pertemuan harus diisi'` | `textarea` |
| Data Utama | Tanggal Pelaksanaan | `form.visit_date` | ISO | ya | `'Tanggal pelaksanaan harus diisi'` | `DateField` |
| Pihak Yang Bertemu | Pihak BPZIS | `form.persons_amil` | `PersonItem[]` `{name, unit_field}` | ≥ 1 | `'Minimal 1 pihak BPZIS harus ditambahkan'` | `MonitoringVisitPersonsTable` |
| Pihak Yang Bertemu | Pihak Mustahiq/Yayasan | `form.persons_mustahiq` | `PersonItem[]` | ≥ 1 | `'Minimal 1 pihak mustahiq harus ditambahkan'` | idem |
| Tujuan Kunjungan | – | `form.purposes` | `string[]` | ≥ 1 | `'Minimal 1 tujuan kunjungan harus ditambahkan'` | `MonitoringVisitTextList` |
| Hasil Kunjungan | – | `form.results` | `string[]` | ≥ 1 | `'Minimal 1 hasil kunjungan harus ditambahkan'` | idem |
| Tindak Lanjut | – | `form.followups` | `string[]` | ≥ 1 | `'Minimal 1 tindak lanjut harus ditambahkan'` | idem |

`visit_begin_time` / `visit_end_time` tidak ada di form FE maupun payload. Baris kosong (nama/teks kosong) tidak divalidasi FE.

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Endpoint BFF | Kapan | Dipakai untuk | Rujukan |
|---|---|---|---|
| `GET /api/distribution/monitoring-visits/lookup/mustahiq?search=` | Ketik pada `SearchSelect` Mustahiq (`@search-mustahiq`) | Opsi mustahiq (nama + alamat) | `useMonitoringVisitLookups.ts:393-411` |
| `GET /api/distribution/monitoring-visits/lookup/programs?mustahiq_id=&search=` | Ketik pada `SearchSelect` Program; bila `mustahiq_id` kosong → opsi dikosongkan tanpa request | Opsi program milik mustahiq terpilih | `…Lookups.ts:413-439` |
| `GET /api/distribution/monitoring-visits?begin_date&end_date&page&page_size` | Klik **Tampilkan Data**, ganti halaman/ukuran, dan setelah simpan/hapus | Isi tabel | `View.vue:52-81` |
| `GET /api/distribution/monitoring-visits/{visit_id}` | Klik Lihat / Ubah / Hapus (`getDetail`) | Isi form (edit/view) atau ringkasan hapus | `View.vue:83-120` |

Kegagalan lookup → toast `'Gagal memuat daftar mustahiq'` / `'Gagal memuat daftar program'`; kegagalan detail → toast `'Gagal memuat detail data'`.

```sql
-- lookup_mustahiq (service.py:56-96) — $1 = scope_branch (bila ada), $2 = %search%
SELECT m.mustahiqid, c.customername,
       COALESCE(COALESCE(c.addressstreet,'') || COALESCE(' ' || c.addresskelurahan,'')
                || COALESCE(' ' || c.addresskecamatan,''), '') AS address
FROM program.mustahiq m
JOIN program.customer c ON c.customerid = m.customerid
WHERE c.branchcode = $1                                                   -- bila scope_branch
  AND (LOWER(COALESCE(c.customername,'')) LIKE $2
    OR LOWER(COALESCE(c.addressstreet,'')) LIKE $2)                       -- bila search
ORDER BY c.customername LIMIT 200;

-- lookup_programs (service.py:109-154) — $1 = scope_branch, $2 = mustahiq_id, $3 = %search%
SELECT mp.mustahiqproductid, mp.mustahiqproductname, p.productname, c.customername
FROM program.mustahiqproduct mp
JOIN program.product  p ON p.productid  = mp.productid
JOIN program.mustahiq m ON m.mustahiqid = mp.mustahiqid
JOIN program.customer c ON c.customerid = m.customerid
WHERE mp.branchcode = $1 AND mp.mustahiqid = $2
  AND (LOWER(COALESCE(c.customername,'')) LIKE $3 OR LOWER(COALESCE(p.productname,'')) LIKE $3
    OR LOWER(COALESCE(mp.mustahiqproductname,'')) LIKE $3)                -- tiap klausa hanya bila parameter ada
ORDER BY c.customername, p.productname LIMIT 200;
```

Lookup program mencakup program Rutin **dan** Non Rutin (tidak memfilter `mustahiqproducttype`).

<a id="cell-a4"></a>
### Cell A4 · Simpan kunjungan

> 🧭 Tahap: FE → SIMPAN · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def saveVisit():                                   # FormDialog.vue:83-129
    errors = validateForm()
    if errors:
        toast(severity='error', 'Validasi Gagal', '; '.join(errors)); return
    saving = True
    try:
        payload = buildPayload()                   # useMonitoringVisitForm.ts:360-373 — kirim state form apa adanya
        if mode == 'create': POST /api/distribution/monitoring-visits payload ; toast 'Monitoring kunjungan berhasil ditambahkan'
        elif mode == 'edit': PUT  /api/distribution/monitoring-visits/{detail.visit_id} payload ; toast 'Monitoring kunjungan berhasil disimpan'
        visible = False; emit('saved')             # → loadData()
    except ApiError as e:
        toast(severity='error', 'Gagal', e.message or 'Gagal menyimpan data')
    finally:
        saving = False
```

Payload yang **sebenarnya dikirim FE** (`buildPayload`; bentuk `PersonItem` = `{name, unit_field}`, item teks = `string`):

```json
{
  "mustahiq_id": 1234,
  "mustahiq_product_id": 401,
  "visit_address": "Jl. Mawar No. 5, Kel. X, Kec. Y",
  "visit_location": "Kantor yayasan",
  "visit_date": "2026-12-07",
  "persons_amil":     [ { "name": "Petugas A", "unit_field": "Divisi Penyaluran" } ],
  "persons_mustahiq": [ { "name": "Ketua Yayasan", "unit_field": "Pengurus" } ],
  "purposes":  [ "Monitoring penggunaan dana" ],
  "results":   [ "Dana digunakan sesuai proposal" ],
  "followups": [ "Kunjungan ulang 3 bulan" ]
}
```

Payload yang **diharapkan server** (`schema.py`; juga dipakai `testing/api-e2e/e2e-monitoring-penyaluran.sh`):

```json
{
  "mustahiq_id": 1234,
  "mustahiq_product_id": 401,
  "visit_address": "Jl. Mawar No. 5",
  "visit_location": "Kantor yayasan",
  "visit_date": "2026-12-07",
  "persons_amil":     [ { "visit_person_name": "Petugas A", "visit_person_position": "Divisi Penyaluran" } ],
  "persons_mustahiq": [ { "visit_person_name": "Ketua Yayasan", "visit_person_position": "Pengurus" } ],
  "purposes":  [ { "visit_item_annotation": "Monitoring penggunaan dana" } ],
  "results":   [ { "visit_item_annotation": "Dana digunakan sesuai proposal" } ],
  "followups": [ { "visit_item_annotation": "Kunjungan ulang 3 bulan" } ]
}
```

Kedua bentuk **berbeda** pada nama field orang dan bentuk item teks; tidak ada lapisan konversi di FE (`unit_field` hanya muncul di `types.ts` dan `MonitoringVisitPersonsTable.vue`) maupun di BFF (proxy apa adanya, [B1](#cell-b1)). Akibatnya dugaan kuat `422 VALIDATION_ERROR` pada create/update dari UI ⚠ (lihat Catatan review #1; belum diuji di browser).
Penanganan error: `ApiError.message` ditampilkan sebagai toast; `401` oleh `client.ts`; tidak ada penanganan khusus `409`.

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [B1](#cell-b1)

| Aksi | Fungsi | Request | Perilaku |
|---|---|---|---|
| List / paging | `tampilkan()` (reset page=1, `hasLoaded=true`) → `loadData()` | `GET …?begin_date&end_date&page&page_size=25` | Paginasi di atas tabel (`TablePagination`, `@prev/@next/@update:page-size`); teks "X–Y dari Z data". Kolom pencarian dinonaktifkan |
| Lihat | `openView` → `openWithDetail(row,'view')` | `GET …/{id}` | Dialog read-only (tombol Simpan disembunyikan) |
| Ubah | `openEdit` → `openWithDetail(row,'edit')` | `GET …/{id}` lalu `PUT …/{id}` | `populateForm(detail)` menyalin `persons_*`, `purposes`, `results`, `followups` apa adanya dari respons (objek) — lihat Catatan #2 |
| Hapus | `openDelete(row)` → `MonitoringVisitDeleteDialog.deleteVisit` | `GET …/{id}` (ringkasan) lalu `DELETE …/{id}` | `loading` aktif; sukses toast `'Monitoring kunjungan berhasil dihapus'`, reload; gagal toast `e.message`; `finally` reset loading |
| Cetak / export | – | – | Tidak ada |

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4), [A5](#cell-a5) · Lanjut: [B2](#cell-b2)

`monitoring.py` memakai `_MENU_KEY='distribution.monitoring.list'` (`:17`) dan `require_menu(_MENU_KEY)` **tanpa `action`** → aksi dari method (GET→`view`, POST→`tambah`, PUT→`edit`, DELETE→`hapus`; `auth.py:106-119`).

| Method + path BFF | Aksi RBAC | Pengaturan cabang | Target api-python | Rujukan |
|---|---|---|---|---|
| `GET …/lookup/mustahiq` | view | `branch_scope(request)` (+`search`) | `GET /api/distribution/monitoring-visits/lookup/mustahiq` | `:20-33` |
| `GET …/lookup/programs` | view | `branch_scope(request)` (+`mustahiq_id`, `search`) | `…/lookup/programs` | `:36-52` |
| `GET …` (list) | view | `{**branch_scope(request), page, page_size, begin_date?, end_date?}` | `GET …` | `:55-73` |
| `GET …/{visit_id}` | view | `branch_scope(request)` | `GET …/{visit_id}` | `:76-86` |
| `POST …` | tambah | `session_json(request)` (tanpa `force_branch`; body visit tidak punya `branch_code`) — **tidak ada scope/branch yang ditambahkan** | `POST …` | `:89-99` |
| `PUT …/{visit_id}` | edit | `session_json(request)`; path `scoped_path()` | `PUT …/{visit_id}` | `:102-117` |
| `DELETE …/{visit_id}` | hapus | `scoped_path()` | `DELETE …/{visit_id}` | `:120-134` |

`branch_scope` (`session_ctx.py:138-154`): single-branch → `{"scope_branch": primary_branch}` (403 `BRANCH_DENIED` bila tidak punya cabang utama); `all` → `{}`.
BFF tidak menimpa/menyuntik field apa pun ke body visit (tidak ada field identitas); isi body diteruskan apa adanya. Bila `begin_date`/`end_date` tidak dikirim, BFF tetap meneruskan tanpa keduanya dan api-python menolak `422` (Query wajib).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`schema.py:6-14, 71-100` (`CreateVisitBody` dan `UpdateVisitBody` identik).

| Model | Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|---|
| `PersonInput` | `visit_person_name` | `str` | ya | – | `max_length=100` |
| | `visit_person_position` | `str` | ya | – | `max_length=100` |
| `ItemInput` | `visit_item_annotation` | `str` | ya | – | `max_length=200` |
| `Create/UpdateVisitBody` | `mustahiq_id` | `int` | ya | – | – |
| | `mustahiq_product_id` | `int \| None` | tidak | `None` | – |
| | `visit_address` | `str` | ya | – | `max_length=200` |
| | `visit_location` | `str` | ya | – | `max_length=200` |
| | `visit_date` | `str` (ISO) | ya | – | `date.fromisoformat` di service |
| | `visit_begin_time` / `visit_end_time` | `str \| None` | tidak | `None` | tidak di-parse (lihat Catatan #4) |
| | `persons_amil`, `persons_mustahiq` | `list[PersonInput]` | ya | – | `min_length=1` |
| | `purposes`, `results`, `followups` | `list[ItemInput]` | ya | – | `min_length=1` |

List query: `begin_date`, `end_date` (wajib, maks 10), `page ≥ 1`, `page_size` 1–500 (default 25), `scope_branch`. Respons list `{rows, pagination}`; detail (`VisitDetail`) memuat **nama** (`mustahiq_name`, `program_name`, `mustahiq_product_name`) dan list `persons_amil`, `persons_mustahiq`, `purposes`, `results`, `followups` berupa objek ber-id, tetapi **tanpa `mustahiq_id` dan `mustahiq_product_id`**.

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B5.1](#cell-b5-1)

```python
# router.py — setiap endpoint
if not await ping():  return 503 DB_UNAVAILABLE 'Database not ready'
# by-id (GET / PUT / DELETE) — scope_guard.VISIT
if not await in_scope(VISIT, visit_id, scope_branch):
    return 404 NOT_FOUND 'Kunjungan monitoring tidak ditemukan'
# GET: get_visit() None → HTTPException(404, 'Kunjungan tidak ditemukan')
# list: ValueError (mis. tanggal tidak ISO) → 400 VALIDATION_ERROR ; Exception → 500 INTERNAL_ERROR

# service.create_visit / update_visit (service.py:377-386, 490-499)
if not body.persons_amil:     raise ValueError('Visit harus memiliki minimal satu orang dari BPZIS')
if not body.persons_mustahiq: raise ValueError('Visit harus memiliki minimal satu orang dari mustahiq')
if not body.purposes:         raise ValueError('Visit harus memiliki minimal satu tujuan')
if not body.results:          raise ValueError('Visit harus memiliki minimal satu hasil')
if not body.followups:        raise ValueError('Visit harus memiliki minimal satu tindak lanjut')
# (kelima cek di atas praktis tak terjangkau: Field(min_length=1) sudah menolak lebih dulu dengan 422)

# update_visit / delete_visit
if not sql("B3.b"):  raise ValueError('Visit tidak ditemukan')                          # → 400
```

```sql
-- B3.a  guard cabang by-id (scope_guard.py:64-71; hanya bila scope_branch terisi) — cabang = program, fallback mustahiq
SELECT 1 FROM program.visit v
LEFT JOIN program.mustahiqproduct mp ON mp.mustahiqproductid = v.mustahiqproductid
LEFT JOIN program.mustahiq m          ON m.mustahiqid = v.mustahiqid
LEFT JOIN program.customer c          ON c.customerid = m.customerid
WHERE v.visitid = $1
  AND COALESCE(mp.branchcode, c.branchcode) = $2;

-- B3.b  keberadaan visit bertipe 'P' (service.py:506-509, 622-625)
SELECT visitid FROM program.visit WHERE visitid = $1 AND visittype = 'P';
```

Tidak divalidasi server: keberadaan `mustahiq_id`/`mustahiq_product_id` (tanpa FK), apakah program milik mustahiq tersebut, kepemilikan cabang mustahiq/program (guard hanya untuk by-id, bukan create/update), isi non-kosong tiap nama/teks, format `visit_begin_time`/`visit_end_time`.

<a id="cell-b4"></a>
### Cell B4 · Urutan tulis (tanpa otorisasi)

> 🧭 Tahap: Referensi · Dari: [B3](#cell-b3)

Tidak ada `otorisasi.submission` (lihat [Finance 00](../finance/00-authorization.md) sebagai pembanding). Seluruh operasi berada dalam `async with pool.acquire() as conn: async with conn.transaction():` (rollback bila exception).

| Operasi | Urutan di dalam satu transaksi |
|---|---|
| Create | `nextval(seq_visit)` → INSERT `visit` → INSERT `visitperson` `A` ×n → `S` ×n → INSERT `visititem` `P` ×n → `R` ×n → `F` ×n (satu `nextval` per baris) |
| Update | B3.b → UPDATE `visit` → `DELETE visitperson` → `DELETE visititem` → sisipkan ulang urutan sama dengan Create (id anak **baru**) |
| Delete | B3.b → `DELETE visititem` → `DELETE visitperson` → `DELETE visit` |

Tanpa `FOR UPDATE`; update paralel pada visit yang sama dapat saling menimpa (last-write-wins, dan dapat menyisipkan anak ganda bila berinterleave karena hapus-lalu-sisip tidak dikunci).

<a id="cell-b5-1"></a>
### Cell B5.1 · `program.visit`

> 🧭 Tahap: POSTING · Dari: [B3](#cell-b3) · Lanjut: [B5.2](#cell-b5-2)

```python
def create_visit(body):                        # service.py:375-483
    visit_id = sql("B5.1.a")
    sql("B5.1.b", visit_id, body)              # visittype konstanta 'P'
    ...B5.2, B5.3...
def update_visit(visit_id, body):              # service.py:488-610
    sql("B3.b"); sql("B5.1.c", ...)            # visittype tidak diubah
    ...B5.2.d, B5.3.d, lalu sisip ulang...
def delete_visit(visit_id):                    # service.py:615-632
    sql("B3.b"); sql("B5.3.d"); sql("B5.2.d"); sql("B5.1.d")
```

```sql
-- B5.1.a
SELECT nextval('program.seq_visit');

-- B5.1.b  (service.py:394-409)
INSERT INTO program.visit (
    visitid, visittype, visitdate, visitlocation, visitaddress,
    visitbegintime, visitendtime, mustahiqid, mustahiqproductid
) VALUES ($1, 'P', $2, $3, $4, $5, $6, $7, $8);

-- B5.1.c  (service.py:514-534)
UPDATE program.visit SET
    visitdate = $2, visitlocation = $3, visitaddress = $4,
    visitbegintime = $5, visitendtime = $6,
    mustahiqid = $7, mustahiqproductid = $8
WHERE visitid = $1;

-- B5.1.d  (service.py:632)
DELETE FROM program.visit WHERE visitid = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `visitid` | `$1` | sequence `program.seq_visit` |
| `visittype` | `'P'` | konstanta (jenis kunjungan Program Penyaluran; semua query list/detail menyaring `'P'`) |
| `visitdate` | `$2` (`timestamp`) | `date.fromisoformat(payload.visit_date)` → 00:00:00 |
| `visitlocation` | `$3` | `payload.visit_location` |
| `visitaddress` | `$4` | `payload.visit_address` |
| `visitbegintime` / `visitendtime` | `$5` / `$6` (`timestamp`) | `payload.visit_begin_time` / `visit_end_time` **string mentah** (tidak pernah dikirim FE → `NULL`) |
| `mustahiqid` | `$7` | `payload.mustahiq_id` |
| `mustahiqproductid` | `$8` | `payload.mustahiq_product_id` (opsional) |

> Output (create): 1 baris `visit` (`visittype='P'`). Tabel tidak punya kolom pembuat, cabang, atau waktu input.

<a id="cell-b5-2"></a>
### Cell B5.2 · `program.visitperson`

> 🧭 Dari: [B5.1](#cell-b5-1) · Lanjut: [B5.3](#cell-b5-3)

```python
for tipe, daftar in (('A', body.persons_amil), ('S', body.persons_mustahiq)):   # urutan: A lalu S
    for p in daftar:
        person_id = sql("B5.2.a")
        sql("B5.2.b", person_id, visit_id, p.visit_person_name, p.visit_person_position, tipe)
# update: sql("B5.2.d") hapus semua orang pada visit sebelum sisip ulang
```

```sql
-- B5.2.a
SELECT nextval('program.seq_visitperson');

-- B5.2.b  (service.py:414-424 'A'; 429-439 'S')
INSERT INTO program.visitperson (
    visitpersonid, visitid, visitpersonname, visitpersonposition, visitpersontype
) VALUES ($1, $2, $3, $4, 'A');          -- literal 'S' untuk pihak mustahiq

-- B5.2.d  (update: service.py:537; delete: service.py:631)
DELETE FROM program.visitperson WHERE visitid = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `visitpersonid` | `$1` | sequence `program.seq_visitperson` |
| `visitid` | `$2` | id visit (B5.1.a / path) |
| `visitpersonname` | `$3` | `person.visit_person_name` |
| `visitpersonposition` | `$4` | `person.visit_person_position` (di FE: "Unit Kerja/Bidang") |
| `visitpersontype` | konstanta `'A'` (Amil/BPZIS) / `'S'` (Mustahiq) | daftar sumber |

<a id="cell-b5-3"></a>
### Cell B5.3 · `program.visititem`

> 🧭 Dari: [B5.2](#cell-b5-2) · Lanjut: [B6](#cell-b6)

```python
for tipe, daftar in (('P', body.purposes), ('R', body.results), ('F', body.followups)):
    for item in daftar:
        item_id = sql("B5.3.a")
        sql("B5.3.b", item_id, visit_id, item.visit_item_annotation, tipe)
# update: sql("B5.3.d") hapus semua item visit sebelum sisip ulang
```

```sql
-- B5.3.a
SELECT nextval('program.seq_visititem');

-- B5.3.b  (service.py:443-453 'P'; 457-467 'R'; 471-481 'F')
INSERT INTO program.visititem (
    visititemid, visitid, visititemtype, visititemannotation
) VALUES ($1, $2, 'P', $3);              -- literal 'R' (hasil) / 'F' (tindak lanjut)

-- B5.3.d  (update: service.py:538; delete: service.py:630)
DELETE FROM program.visititem WHERE visitid = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `visititemid` | `$1` | sequence `program.seq_visititem` |
| `visitid` | `$2` | id visit |
| `visititemtype` | `'P'` Tujuan / `'R'` Hasil / `'F'` Tindak Lanjut | konstanta per daftar |
| `visititemannotation` | `$3` (`varchar(200)`) | `item.visit_item_annotation` |

> Output (create dengan 1 pihak A, 1 pihak S, 1 tujuan, 1 hasil, 1 tindak lanjut): 1 `visit` + 2 `visitperson` + 3 `visititem`. Update: header diubah, anak lama dihapus dan dibuat ulang (id baru).

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B1](#cell-b1)–[B5](#cell-b5-3)

| Kondisi | Data DB | HTTP / kode | Pesan |
|---|---|---|---|
| Create sukses | +1 visit, +persons, +items | `201`, `{"data":{"visit_id":N}}` | – |
| Update / Delete sukses | anak diganti / dihapus | `200`, `{"data":{"visit_id":N}}` | – |
| Daftar orang/item kosong, field wajib hilang, nama field salah (termasuk payload FE saat ini) | rollback / tidak ada | `422 VALIDATION_ERROR` (handler global) | – |
| Panjang melebihi batas (`max_length`) | – | `422 VALIDATION_ERROR` | – |
| visit tidak ditemukan / bukan tipe `P` (update/delete) | rollback | `400 VALIDATION_ERROR` | `Visit tidak ditemukan` |
| GET detail tidak ditemukan | – | `404` | `Kunjungan tidak ditemukan` |
| Kunjungan di luar cabang user (by-id) | – | `404 NOT_FOUND` | `Kunjungan monitoring tidak ditemukan` |
| `begin_date`/`end_date` hilang | – | `422` | – |
| Tanggal bukan ISO | – | `400 VALIDATION_ERROR` | `Invalid isoformat string …` |
| `visit_begin_time`/`visit_end_time` terisi string | rollback | `500 INTERNAL_ERROR` (asyncpg menolak `str` untuk `timestamp`) — ⚠ perilaku dari pembacaan kode | pesan generik |
| Tanpa aksi pada menu | – | `403 MENU_DENIED` (BFF) | `Menu '…' (aksi '…') tidak diizinkan` |
| DB tidak siap | – | `503 DB_UNAVAILABLE` | `Database not ready` |

---

## Matriks skenario → data terbentuk

| # | Skenario | Cabang if/else | `visit` | `visitperson` | `visititem` |
|---|---|---|---|---|---|
| 1 | Tambah, program dipilih | `mustahiq_product_id` terisi | +1 (`'P'`) | +nA (`A`) + nS (`S`) | +nP + nR + nF |
| 2 | Tambah tanpa program | `mustahiq_product_id=None` | +1, `mustahiqproductid=NULL` | idem | idem |
| 3 | Ubah | UPDATE header; DELETE anak; INSERT ulang | 1 diubah | −lama +baru | −lama +baru |
| 4 | Hapus | B3.b ada | −1 | −semua | −semua |
| 5 | Daftar anak kosong | `Field(min_length=1)` | 0 | 0 | 0 (`422`) |
| 6 | Payload FE saat ini (`name/unit_field`, `string[]`) | validasi Pydantic gagal | 0 | 0 | 0 (`422`) ⚠ |
| 7 | By-id di luar cabang user single-branch | `in_scope` false | 0 | 0 | 0 (`404`) |
| 8 | Kunjungan tanpa program (list single-branch) | `COALESCE(mp.branchcode, c.branchcode)` | terlihat sesuai cabang mustahiq | – | – |

---

## Keterlacakan

| Langkah | Cell | File:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route & guard | A1 | `web-vue/src/modules/distribution/routes.ts:101-106`; `views/monitoring/MonitoringVisitView.vue:175, 237-258` | – |
| Filter / list | A2/A5 | `…/MonitoringVisitView.vue:47-81`; `api-python/…/monitoring/service.py:168-238` | list (SELECT) |
| Lookup | A3 | `…/useMonitoringVisitLookups.ts:393-439`; `service.py:56-163` | A3 (lookup) |
| Form & validasi FE | A2/A4 | `…/useMonitoringVisitForm.ts:327-373`; `…/MonitoringVisitFormDialog.vue:83-129` | – |
| Hapus FE | A5 | `…/MonitoringVisitDeleteDialog.vue` (`deleteVisit`) | – |
| BFF | B1 | `bff-api/…/monitoring.py:17-134`; `session_ctx.py:138-154` | – |
| Model input | B2 | `api-python/…/monitoring/schema.py:6-14, 71-100` | – |
| Validasi + guard | B3 | `…/monitoring/router.py:83-135`; `service.py:377-386, 506-511, 622-627`; `scope_guard.py:64-71` | B3.a, B3.b |
| `visit` | B5.1 | `service.py:393-409, 514-534, 632` | B5.1.a–d |
| `visitperson` | B5.2 | `service.py:412-439, 537, 541-568, 631` | B5.2.a/b/d |
| `visititem` | B5.3 | `service.py:442-481, 538, 570-610, 630` | B5.3.a/b/d |
| E2E | – | `testing/api-e2e/e2e-monitoring-penyaluran.sh` | – |

---

## Catatan review

1. ⚠ **Bentuk payload FE ≠ skema server (create/update dari UI kemungkinan gagal 422).** FE mengirim orang sebagai `{name, unit_field}` dan item teks sebagai `string`; server mewajibkan `{visit_person_name, visit_person_position}` dan `[{visit_item_annotation}]`.
   Tidak ada adaptor di FE (`useMonitoringVisitForm.ts:360-373` mengirim state apa adanya) maupun BFF (`monitoring.py:89-117`). Skrip E2E memakai bentuk server sehingga lulus lewat curl. Disimpulkan dari kode; belum diuji di browser. Data dev hanya memuat 1 kunjungan.
2. ⚠ **Mode Ubah/Lihat tidak sinkron dengan respons detail.** `GET /{id}` mengembalikan orang sebagai `{visit_person_id, visit_person_name, visit_person_position}` dan item sebagai `{visit_item_id, visit_item_annotation}` sedangkan form mengikat `person.name`/`person.unit_field` dan teks `string` →
   kolom akan tampil kosong / `[object Object]`. Detail juga **tidak mengembalikan `mustahiq_id` dan `mustahiq_product_id`**; `populateForm` mengisinya `undefined`, lolos cek `=== null || === 0`, lalu field hilang dari JSON → server menolak `422` (`mustahiq_id` wajib).
3. ⚠ **Kontrol akses FE memakai nama role hard-coded** (`auth.user.roles.includes('DIST')`) untuk Tambah/Ubah, bukan menu/aksi (`View.vue:175, 245`); tombol Hapus dan Lihat tidak dibatasi. Penegakan sebenarnya hanya di BFF (aksi `tambah`/`edit`/`hapus` per method). User tanpa role `DIST` namun punya aksi di menu tidak melihat tombol Tambah/Ubah.
4. ⚠ **`visit_begin_time` / `visit_end_time` bertipe `str` di model tetapi kolom `timestamp`**: nilai string diteruskan mentah ke asyncpg (`service.py:405-406, 530-531`), yang mensyaratkan `datetime` → `500` bila klien (selain FE, yang tidak mengirimnya) mengisi field ini. Tidak ada UI untuk jam kunjungan.
5. ⚠ **Create/Update tidak dicek cabang**: guard `VISIT` hanya untuk by-id; `POST`/`PUT` tidak memeriksa `mustahiq_id`/`mustahiq_product_id` terhadap cabang user, tidak memeriksa keberadaannya (tanpa FK), dan tidak memeriksa bahwa program milik mustahiq tersebut. Pemanggil API langsung (single-branch) dapat mencatat kunjungan untuk mustahiq/program cabang lain; visit tanpa mustahiq valid tidak muncul di list (INNER JOIN `mustahiq`/`customer`).
6. ⚠ **Update = hapus-lalu-sisip tanpa lock**: id anak berganti pada setiap simpan dan dua update serentak dapat berinterleave (tanpa `FOR UPDATE`). Tidak ada riwayat perubahan (`transhistoryofchanges` tidak ditulis) dan tidak ada kolom pembuat/waktu input pada `visit`.
7. Validasi bisnis di service (`persons_amil`/… kosong) tidak terjangkau karena `Field(min_length=1)` menolak lebih dulu dengan `422` generik (pesan Indonesia di service tidak pernah sampai ke pengguna). Nama/teks kosong (`""`) pada baris tidak ditolak di FE maupun server (tanpa `min_length` per elemen).
8. Kolom pencarian pada toolbar bersifat dekoratif (`disabled`, tanpa handler); list hanya memfilter periode `visitdate` (via `CAST(… AS DATE)`) dan `visittype='P'` — kunjungan bertipe lain (mis. pendampingan) tidak ditampilkan.
