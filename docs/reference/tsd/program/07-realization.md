# TSD Program — Realisasi Program Rutin & Non Rutin (distribution · realization)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul Program / Penyaluran · review DB & alur proses |
| Fungsi | CRUD **Realisasi Program** (rutin `R` / non rutin `N`) berbasis Memo Penyaluran: header realisasi + detail per program-mustahiq + (opsional) anggaran & mitra. **Tulis langsung** ke schema `program` (tanpa maker-checker) |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`), schema `program` |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `distribution.realization.regular.list` (Rutin) · `distribution.realization.non-regular.list` (Non Rutin). Aksi diturunkan dari HTTP method: GET=`view`, POST=`tambah`, PUT=`edit`, DELETE=`hapus` |
| Tabel utama | `program.realization` (header), `program.realizationdetail`, `program.realizationbudget`, `program.realizationpartner` |
| Tabel dibaca (lookup) | `program.realizationmemo`, `realizationmemodetail`, `mustahiqproduct`, `product`, `mustahiq`, `customer`, `proposal`, `transaction.cashaccount`, `program.realizationreturn` (guard) |
| File acuan FE | `web-vue/src/modules/distribution/views/realization/{Regular,NonRegular}RealizationView.vue` → `components/realization/{RealizationPage,RealizationFormModal,RealizationTable,RealizationDeleteModal}.vue`, `useRealizationForm.ts`, `useRealizationList.ts`, `types.ts`; `modules/distribution/routes.ts:89-100`, `menu.ts:43-44` |
| File acuan BFF | `bff-api/app/modules/distribution/realization.py` (+ `scope.py`), `bff-api/app/services/session_ctx.py` |
| File acuan api-python | `api-python/app/modules/distribution/realization/{router,schema,service}.py`, `distribution/scope_guard.py` |

> Path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Konvensi cell: [TSD Finance §4](../finance/README.md#cara-membaca); index modul: [README](README.md).
> Modul ini **tidak** memakai `otorisasi.submission` (tidak ada DRAFT/PENDING/AUTHORIZED) — setiap `POST/PUT/DELETE` langsung menulis tabel `program.*` dalam satu transaksi DB.

Ringkasan:

1. Operator membuka menu Realisasi Rutin / Non Rutin, memilih periode lalu klik **Tampilkan** (list tidak auto-load), lalu **Tambah**.
2. Di form operator memilih **Memo Penyaluran** (tipe memo harus sama dengan tipe realisasi). Pemilihan memo memanggil `lookup/memo-detail/{memo_id}` dan mengisi grid detail (program–mustahiq–rekening–nominal memo); nominal realisasi default = nominal memo dan boleh diubah.
3. `POST` → BFF (`require_menu` + inject `branch_code` dari session) → api-python `create_realization` — satu transaksi: INSERT `realization`, (UPDATE `employeeid` bila piutang), INSERT N `realizationdetail`, INSERT `realizationbudget`/`realizationpartner` bila ada.
4. `PUT` = **hapus-lalu-insert ulang** semua detail/budget/partner; `DELETE` = hapus detail, budget, partner lalu header. Keduanya ditolak bila realisasi sudah ber-LPJ (`statusreceivables='Y' AND statusreclpj='Y'`) atau sudah memiliki Pengembalian ([08](08-realization-return.md)).
5. **Tidak ada posting keuangan** dari modul ini: kolom `transactionid` tidak diisi (`TODO` di `service.py:459`) dan kode Finance tidak membaca/mengubah `program.realization*` — lihat [Cell B8](#cell-b8).

<a id="peta-alur"></a>
## Peta alur

```mermaid
flowchart TD
    subgraph FE["FE · web-vue (RealizationPage)"]
        L0(["Pilih periode → Tampilkan"]) --> L1["GET list"]
        F0(["Tambah / Edit / Lihat"]) --> M0["GET lookup/memos (debounce 300ms)"]
        M0 --> M1["GET lookup/memo-detail/{memo_id}"]
        M1 --> SV(["Simpan → POST / PUT"])
        D0(["Hapus → konfirmasi"]) --> DL(["DELETE"])
    end
    subgraph BFF["BFF · bff-api (realization.py)"]
        B1["require_menu(menu_key) → aksi dari method"]
        B2["POST: session_json(identity=user_input, force_branch=True)<br/>PUT: session_json (branch hanya jika ada di body)<br/>by-id: scope_branch (single-branch)"]
    end
    subgraph API["api-python (distribution/realization)"]
        R1["router: in_scope(REALIZATION) untuk GET/PUT/DELETE by-id"]
        R2["create_realization / update_realization / delete_realization<br/>async with transaction()"]
    end
    subgraph DB["PostgreSQL · schema program"]
        T1[("realization")]
        T2[("realizationdetail")]
        T3[("realizationbudget")]
        T4[("realizationpartner")]
        G1[("realizationreturn (guard baca)")]
    end
    L1 --> B1 --> R1
    SV --> B1 --> B2 --> R2
    DL --> B1 --> B2 --> R2
    R2 --> T1
    R2 --> T2
    R2 --> T3
    R2 --> T4
    R2 -. "cek COUNT saat PUT/DELETE" .-> G1
```

Tidak ada fase "sebelum/sesudah approve": semua efek DB terjadi pada saat request tulis, atomik per request (`conn.transaction()`).

### Daftar cell

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen (field form) | FE | A1 | A3 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan (create / update) | FE → SIMPAN | A3 | B1 |
| [A5](#cell-a5) | Aksi lain: list/filter, lihat, hapus | FE | A1 | B1 |
| [B1](#cell-b1) | BFF route | SIMPAN | A4/A5 | B2 |
| [B2](#cell-b2) | Model input (pydantic) | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Urutan tulis & batas transaksi (pengganti submission) | SIMPAN | B3 | B5.1 |
| [B5.1](#cell-b5-1) | INSERT `program.realization` | SIMPAN | B4 | B5.2 |
| [B5.2](#cell-b5-2) | INSERT `program.realizationdetail` | SIMPAN | B5.1 | B5.3 |
| [B5.3](#cell-b5-3) | INSERT `program.realizationbudget` | SIMPAN | B5.2 | B5.4 |
| [B5.4](#cell-b5-4) | INSERT `program.realizationpartner` | SIMPAN | B5.3 | B6 |
| [B6](#cell-b6) | UPDATE (hapus + insert ulang) | UBAH | B3 | B7 |
| [B7](#cell-b7) | DELETE | HAPUS | B3 | Bn |
| [B8](#cell-b8) | Kaitan ke Memo, Pengembalian & Finance Penyaluran Dana | Referensi | – | – |
| [Bn](#cell-bn) | Hasil & error | HASIL | B5–B7 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Item | Rutin | Non Rutin | Rujukan |
|---|---|---|---|
| Path | `/distribution/realization/regular` | `/distribution/realization/non-regular` | `web-vue/src/modules/distribution/routes.ts:90,96` |
| Route name | `distribution-realization-regular` | `distribution-realization-non-regular` | `routes.ts:91,97` |
| `meta.menu_key` | `distribution.realization.regular.list` | `distribution.realization.non-regular.list` | `routes.ts:93,99`; registry `shared/constants/menu-keys.ts:83-84` |
| `meta.domain` | `distribution` | `distribution` | idem |
| View | `views/realization/RegularRealizationView.vue` → `<RealizationPage api-prefix="/api/distribution/realization/regular" realization-type="R">` | `NonRegularRealizationView.vue` → `api-prefix=".../non-regular"`, `realization-type="N"` | view `:1-11` |
| Item sidebar | "Realisasi Program Rutin" / "Realisasi Program Non Rutin" | | `modules/distribution/menu.ts:43-44` |

- Guard navigasi memakai `meta.menu_key` (guard global `app/router/guards.ts`); **tidak ada `v-if` per aksi** di komponen — tombol Tambah/Edit/Hapus selalu tampil (`RealizationPage.vue:42-45`, `RealizationTable.vue:91-112`). Penolakan aksi bergantung pada BFF (`MENU_DENIED` 403 → toast error dari `ApiError`).
- Prop `realizationType` (`'R'|'N'`) pada `RealizationPage.vue:19` **tidak dipakai** di logika FE; tipe ditentukan backend dari prefix path (`router.py:143-144`).

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

Struktur 3-bagian (toolbar → pagination → tabel): `RealizationPage.vue`. Form dalam `Modal.vue` size `2xl` (`RealizationFormModal.vue`), mode `create | edit | view`.

**Toolbar/filter list** (`RealizationPage.vue:57-73`, `useRealizationList.ts:33-35`):

| Label | v-model | Tipe | Wajib | Komponen |
|---|---|---|---|---|
| Dari | `filterDateFrom` | ISO `YYYY-MM-DD` | tidak | `DateField` |
| Sampai | `filterDateTo` | ISO | tidak | `DateField` |
| (tombol) Tampilkan | – | – | – | `Button` → `search()` |

**Form realisasi** (`RealizationFormModal.vue`, state `FormState` di `types.ts:79-90`):

| Label | v-model | Tipe | Wajib | Validasi FE (`useRealizationForm.ts`) | Komponen |
|---|---|---|---|---|---|
| Tanggal Realisasi | `form.realization_date` | ISO date | ya | `:161` "Tanggal realisasi harus diisi" | `DateField` (`FormModal:44-45`) |
| Status Piutang | `form.status_receivables` | `'T'`/`'Y'` (default `'T'`) | ya | – | `Select` (`:48-55`) |
| Deskripsi | `form.realization_description` | string | ya | `trim()` kosong → "Deskripsi realisasi harus diisi" (`:163`) | `Input` (`:62-67`) |
| Lokasi | `form.realization_location` | string | ya | `trim()` kosong → "Lokasi realisasi harus diisi" (`:164`) | `Input` (`:69-76`) |
| Cari Memo / Pilih Memo | `memoSearch` → `selectedMemo` → `form.memo_id` | int | ya | `!form.memo_id` → "Memo harus dipilih" (`:162`) | `Input` + daftar tombol (maks 50 baris, `:94`) — **bukan** `SearchSelect` |
| Karyawan PJ Piutang | `form.employee_id` | string (teks bebas, "Nama / ID karyawan") | ya **bila** status = `Y` | `:165-168` "Karyawan PJ Piutang harus diisi jika status piutang = Ya" | `Input` (tampil `v-if status='Y'`, `:117-126`) |
| Grid Detail Realisasi | `form.details[]` | lihat bawah | ≥ 1 baris | `:169` "Pilih memo terlebih dahulu untuk mengisi detail realisasi" | tabel HTML |
| Nominal Realisasi (per baris) | `d.realization_amount` (`v-model.number`) | number, `min=0` | – | hanya atribut HTML `min="0"`; tidak ada cek ≤ nominal memo | `Input type=number` (`:158-162`) |
| (hapus baris) | `removeDetail(_key)` | – | – | – | tombol X (`:165-169`) |

Kolom grid detail (read-only kecuali nominal realisasi): Program (`program_detail_name || product_name`), Mustahiq, Sumber Dana (`account_name || account_no`), Nominal Memo, Nominal Realisasi. Total Memo & Total Realisasi = Σ kolom (`useRealizationForm.ts:149-150`).

Catatan: **tidak ada input FE** untuk `budgets`, `partners`, `detail_description`, `branch_code` — FE selalu mengirim `budgets: null`, `partners: null`, `detail_description: null` (`useRealizationForm.ts:270-276`).

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Kapan | Endpoint BFF | Dipakai untuk | Rujukan FE |
|---|---|---|---|
| Klik Tampilkan / ganti halaman | `GET {prefix}?page&page_size&date_from&date_to` | isi tabel list (tidak auto-load saat mount — `hasLoaded=false`, teks "Klik Tampilkan untuk memuat data") | `useRealizationList.ts:41-61`; `RealizationPage.vue:78` |
| Ketik di "Cari Memo" (debounce 300 ms) | `GET {prefix}/lookup/memos?search=` | daftar memo (nomor, tanggal, nominal, perihal) untuk dipilih | `useRealizationForm.ts:41-47,53-57` |
| Pilih memo (`selectMemo`) | `GET {prefix}/lookup/memo-detail/{memo_id}` | mengisi `form.details` (default `realization_amount = memo_amount`) | `useRealizationForm.ts:122-153` |
| Buka Edit / Lihat | `GET {prefix}/{realization_id}` | isi form dari `RealizationDetail` (header + details + budgets + partners) | `useRealizationForm.ts:71-117` |

- Saat **create**, `lookup/memos` **tidak** dipanggil otomatis — daftar baru terisi setelah operator mengetik pada kolom cari (watch `memoSearch`). `openCreate()` mengosongkan `memoLookup` (`:152-159`).
- Saat Edit/Lihat, `employee_id` **tidak** dimuat ulang dari API (`employee_id: ''`, komentar "API doesn't return this yet", `:176`). Akibatnya edit atas realisasi piutang (`Y`) mewajibkan operator mengetik ulang karyawan (lihat ⚠ di Catatan review).
- `memo_date` pada mode edit/lihat diisi `detail.realization_date` (bukan tanggal memo, `:174`).

<a id="cell-a4"></a>
### Cell A4 · Simpan (create / update)

> 🧭 Tahap: FE → SIMPAN · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def save():                                           # useRealizationForm.ts:160
    if not form.realization_date:  toast.error('Tanggal realisasi harus diisi'); return
    if not form.memo_id:           toast.error('Memo harus dipilih'); return
    if not form.realization_description.strip(): toast.error('Deskripsi realisasi harus diisi'); return
    if not form.realization_location.strip():    toast.error('Lokasi realisasi harus diisi'); return
    if form.status_receivables == 'Y' and not form.employee_id.strip():
        toast.error('Karyawan PJ Piutang harus diisi jika status piutang = Ya'); return
    if len(form.details) == 0:     toast.error('Pilih memo terlebih dahulu ...'); return
    formLoading = True
    try:
        if formMode == 'create': api.post(apiPrefix, body); toast.success('Realisasi berhasil dibuat')
        else:                    api.put(f'{apiPrefix}/{form.realization_id}', body); toast.success('Realisasi berhasil diperbarui')
        showForm = False; onSaved()                  # page=1, load() ulang list
    except e:
        toast.error(e.message if ApiError else 'Gagal menyimpan realisasi')
    finally:
        formLoading = False
```

Contoh payload (`POST /api/distribution/realization/regular`; `PUT .../{id}` identik):

```json
{
  "realization_date": "2026-12-07",
  "description": "Penyaluran bantuan pendidikan tahap 1",
  "location": "Bandung",
  "memo_id": 1234,
  "status_receivables": "T",
  "employee_id": null,
  "details": [
    { "mustahiq_product_id": 5501, "realization_amount": 1500000, "detail_description": null },
    { "mustahiq_product_id": 5502, "realization_amount": 750000,  "detail_description": null }
  ],
  "budgets": null,
  "partners": null
}
```

| Kondisi | Penanganan FE |
|---|---|
| 200/201 | toast sukses, tutup modal, `onSaved()` → `page=1` + `load()` (`RealizationPage.vue:30-33`) |
| 400 `VALIDATION_ERROR` (pesan dari `ValueError`) / 422 / 403 `MENU_DENIED` / `BRANCH_DENIED` / 404 / 500 | satu cabang `catch`: `toast.error(e.message)` bila `ApiError`, selain itu "Gagal menyimpan realisasi". Tidak ada pemetaan field-level |
| 401 | ditangani `shared/api/client.ts` (redirect login) |
| 409 | tidak pernah dikembalikan modul ini |

`loading` = `formLoading` (tombol Simpan disabled, label "Menyimpan..."), di-reset pada `finally`.

<a id="cell-a5"></a>
### Cell A5 · Aksi lain

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1)

| Aksi | Pemicu | Request | Catatan |
|---|---|---|---|
| List + filter + paging | Tampilkan / `TablePagination` | `GET {prefix}` page_size default 25 | `Showing X–Y of Z records` (`RealizationPage.vue:78`); tabel menampilkan Tanggal, Deskripsi, Nomor Memo, Total Realisasi, badge Status Piutang (`Y`=Piutang), badge Status LPJ (`Y`=Ada LPJ) |
| Lihat | ikon mata | `GET {prefix}/{id}` | form read-only |
| Edit | ikon pensil | `GET {prefix}/{id}` lalu `PUT` | tombol Edit **tidak** dinonaktifkan untuk baris ber-LPJ — penolakan baru terjadi di backend ([B3](#cell-b3)) |
| Hapus | ikon tempat sampah → `RealizationDeleteModal` | `DELETE {prefix}/{id}` | konfirmasi menampilkan tanggal, memo, deskripsi, lokasi, total; toast sukses "Realisasi berhasil dihapus"; error → `toast.error(e.message)` (`RealizationDeleteModal.vue:31-45`) |
| Revisi REJECTED | – | – | tidak ada (modul tanpa otorisasi) |
| Cetak/export | – | – | tidak ada pada halaman ini; laporan ada di `/distribution/report/realization-*` (read-only) |

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4)/[A5](#cell-a5) · Lanjut: [B2](#cell-b2)

`bff-api/app/modules/distribution/realization.py` — dua router dari satu factory `_make_routes` (`:142-143`); `api_prefix` = `distribution/realization/{regular|non-regular}`, menu key `_MENU_REGULAR`/`_MENU_NON_REGULAR` (`:21-22`). Setiap endpoint: `Depends(require_menu(menu_key))` (aksi diturunkan dari method, `auth.py` `METHOD_ACTION`) + `current_user_id_or_401`.

| Method + path BFF | Aksi menu | Yang dilakukan BFF | Target api-python |
|---|---|---|---|
| `GET /api/distribution/realization/{regular\|non-regular}/lookup/memos` | `view` | teruskan `search` saja (**tanpa** scope cabang) `:34-47` | `GET /api/distribution/realization/{…}/lookup/memos` |
| `GET .../lookup/memo-detail/{memo_id}` | `view` | `params=branch_scope(request)` → `scope_branch` untuk user single-branch `:49-59` | `GET .../lookup/memo-detail/{memo_id}` |
| `GET ...` (list) | `view` | `_resolve_branch`: `branch_access='all'` → tanpa filter; selain itu `branch_code = primary_branch or ''` ditempel ke query `:61-82` | `GET .../` |
| `GET .../{id}` | `view` | `branch_scope` `:84-94` | `GET .../{id}` |
| `POST ...` | `tambah` | `session_json(request, identity=('user_input',), force_branch=True)` → `user_input` ditimpa user session; `branch_code` di-resolve: all-access = nilai body / `primary_branch` / `'001'`; single = **dikunci** `primary_branch`, branch lain → 403 `BRANCH_DENIED` `:96-106` | `POST .../` |
| `PUT .../{id}` | `edit` | `session_json(request)` (tanpa `force_branch`), path diberi `?scope_branch=` via `scoped_path` `:108-123` | `PUT .../{id}` |
| `DELETE .../{id}` | `hapus` | body `{}`, path `scoped_path` `:125-139` | `DELETE .../{id}` |

Field yang di-inject/ditimpa: `user_input` (POST) dan `branch_code` (POST; PUT **hanya bila key ada di body** — `apply_session`, `session_ctx.py:78-109`). ⚠ `CreateRealizationBody` tidak punya field `user_input` sehingga nilai ini dibuang pydantic (lihat [B2](#cell-b2)).

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`api-python/app/modules/distribution/realization/schema.py`

`RealizationDetailInput` (`:51-54`)

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `mustahiq_product_id` | `int` | ya | – | – |
| `realization_amount` | `float` | ya | – | tidak ada (boleh 0/negatif) |
| `detail_description` | `str \| None` | tidak | `None` | tidak ada batas panjang |

`CreateRealizationBody` (`:57-67`) dan `UpdateRealizationBody` (`:70-80`) — identik

| Field | Tipe | Wajib | Default | Validator |
|---|---|---|---|---|
| `realization_date` | `str` (ISO) | ya | – | diparse `_Date.fromisoformat` di service (format salah → `ValueError` → 400) |
| `description` | `str` | ya | – | `service`: tidak boleh kosong |
| `location` | `str` | ya | – | `service`: tidak boleh kosong |
| `memo_id` | `int` | ya | – | `service`: tidak boleh 0; harus ada & tipe cocok |
| `status_receivables` | `str` | tidak | `'T'` | **tidak** divalidasi ke `{'T','Y'}` |
| `employee_id` | `str \| None` | tidak | `None` | tidak diwajibkan walau status `Y` |
| `branch_code` | `str \| None` | tidak | `None` | – |
| `details` | `list[RealizationDetailInput]` | ya | – | `service`: minimal 1 |
| `budgets` | `list[int] \| None` | tidak | `None` | id ≤ 0 / falsy dilewati |
| `partners` | `list[int] \| None` | tidak | `None` | id ≤ 0 / falsy dilewati |

⚠ Tidak ada field `user_input` di model ini; router memanggil `create_realization(realization_type=…, body=body)` tanpa `user_input` (`router.py:98`) sehingga parameter service `user_input=None` (`service.py:313`).

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

Semua `ValueError` → `400 VALIDATION_ERROR` dengan `safe_error(e)` (`router.py:101-104`); exception lain → `500 INTERNAL_ERROR` dengan pesan generik. `ping()` DB gagal → `503 DB_UNAVAILABLE`.

```python
# create_realization — service.py:310-341
if not body.details:                              tolak(400, 'Realisasi harus memiliki minimal satu detail program')
if not body.memo_id or body.memo_id == 0:         tolak(400, 'Memo ID tidak boleh kosong atau 0')
if not body.description or not body.description.strip(): tolak(400, 'Deskripsi realisasi tidak boleh kosong')
if not body.location   or not body.location.strip():     tolak(400, 'Lokasi realisasi tidak boleh kosong')
total_amount = sum(d.realization_amount for d in body.details)      # float
async with transaction() as conn:
    memo = sql("B3.a")                              # memo ada & tipe = tipe realisasi
    if not memo:                                    tolak(400, 'Memo tidak ditemukan atau tipe tidak sesuai')
```

```sql
-- B3.a  (service.py:331-338, juga :511-518 pada update)
SELECT realmemoid FROM program.realizationmemo
WHERE realmemoid = $1 AND realizationmemotype = $2;
-- $1 = body.memo_id, $2 = 'R' | 'N' (dari prefix router)
```

```python
# update_realization — service.py:465-520 (validasi yang sama + guard keadaan)
existing = sql("B3.b")                              # realisasi ada & tipe sama
if not existing:                                    tolak(400, 'Realisasi tidak ditemukan')
if existing.statusreceivables == 'Y' and existing.statusreclpj == 'Y':
                                                    tolak(400, 'Tidak dapat mengubah realisasi yang sudah memiliki LPJ')
if sql("B3.c").cnt > 0:                             tolak(400, 'Tidak dapat mengubah realisasi yang memiliki data pengembalian')
if not sql("B3.a"):                                 tolak(400, 'Memo tidak ditemukan atau tipe tidak sesuai')

# delete_realization — service.py:651-676 (guard yang sama, pesan 'menghapus')
#   'Tidak dapat menghapus realisasi yang sudah memiliki LPJ'
#   'Tidak dapat menghapus realisasi yang memiliki data pengembalian'
```

```sql
-- B3.b (service.py:486-494 update; :654-662 delete)
SELECT realizationid, statusreceivables, statusreclpj
FROM program.realization
WHERE realizationid = $1 AND realizationtype = $2;

-- B3.c (service.py:503-506 update; :671-674 delete)
SELECT COUNT(*) AS cnt FROM program.realizationreturn WHERE realizationid = $1;
```

Guard cabang (router, **sebelum** service) untuk `GET/PUT/DELETE /{id}` dan `lookup/memo-detail`: `in_scope(REALIZATION, id, scope_branch)` (`router.py:82-83,106-107,120-121`; `scope_guard.py:46-49,107-113`). `scope_branch` kosong (all-access) → tanpa query tambahan; terisi → `SELECT 1 FROM program.realization r WHERE r.realizationid = $1 AND r.branchcode = $2`, tidak ada → `404 NOT_FOUND` "Realisasi tidak ditemukan".

Yang **tidak** divalidasi (fakta dari kode): `realization_amount` negatif atau > nominal memo; kecocokan `mustahiq_product_id` dengan isi memo; duplikat `mustahiq_product_id`; nilai `status_receivables`; `employee_id` wajib saat `Y`; keberadaan `budget_id` / `partner_id`; satu memo dipakai >1 realisasi. Penanganan `lookup/memos` tanpa filter cabang (lihat Catatan).

<a id="cell-b4"></a>
### Cell B4 · Urutan tulis & batas transaksi (pengganti penyimpanan submission)

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5.1](#cell-b5-1)

Modul ini **tidak** menyimpan ke `otorisasi.submission` dan tidak menghitung limit; mekanisme maker-checker umum ada di [../finance/00-authorization.md](../finance/00-authorization.md) dan **tidak berlaku** di sini. Urutan tulis pada `POST`:

| # | Langkah | Tabel | Jenis |
|---|---|---|---|
| 1 | `nextval('program.seq_realization')` | sequence | – |
| 2 | INSERT header ([B5.1](#cell-b5-1)) | `realization` | I |
| 3 | UPDATE `employeeid` (hanya `status_receivables='Y'` **dan** `employee_id` terisi) | `realization` | U |
| 4 | per detail: `nextval('program.seq_realizationdetail')`, SELECT memo detail & mustahiqproduct, INSERT ([B5.2](#cell-b5-2)) | `realizationdetail` | I × N |
| 5 | per budget: `nextval('program.seq_realizationbudget')` + INSERT ([B5.3](#cell-b5-3)) | `realizationbudget` | I × M |
| 6 | per partner: `nextval('program.seq_realizationpartner')` + INSERT ([B5.4](#cell-b5-4)) | `realizationpartner` | I × K |

- **Batas transaksi:** satu `async with transaction() as conn:` (`app/shared/db.py:99-112` → `pool.acquire()` + `conn.transaction()`); exception di mana pun → ROLLBACK seluruh langkah. `realization_id` dikembalikan setelah blok keluar (COMMIT).
- **Lock:** tidak ada `SELECT … FOR UPDATE`; tidak ada unique constraint selain PK (tabel tanpa FK — diverifikasi `\d program.*` di DB dev). Dua request bersamaan tidak saling mengunci.
- **Idempotensi:** tidak ada — POST ulang membuat realisasi baru (sequence baru). Tidak ada nomor dokumen/realisasi; identitas hanya `realizationid`.
- **Audit/otorisasi:** tidak ada `otorisasi.*`, `transhistoryofchanges`, atau jurnal.

<a id="cell-b5-1"></a>
### Cell B5.1 · Header — INSERT `program.realization`

> 🧭 Tahap: SIMPAN · Dari: [B4](#cell-b4) · Lanjut: [B5.2](#cell-b5-2)

```python
realization_id = conn.fetchval("SELECT nextval('program.seq_realization')")
sql("B5.1.a", realization_id, fromisoformat(body.realization_date), body.memo_id, realization_type,
    body.description, user_input, body.location, body.status_receivables or 'T',
    body.branch_code, total_amount)
if body.status_receivables == 'Y' and body.employee_id:
    sql("B5.1.b", body.employee_id, realization_id)
```

```sql
-- B5.1.a  (service.py:344-362)
INSERT INTO program.realization (
    realizationid, realizationdate, realmemoid, realizationtype,
    realizationdescription, realizationinputdate, realizationinputuser,
    realizationlocation, statusreceivables, branchcode, realizationamount
) VALUES ($1, $2, $3, $4, $5, NOW(), $6, $7, $8, $9, $10);

-- B5.1.b  (service.py:366-373)  hanya bila status 'Y' dan employee_id terisi
UPDATE program.realization SET employeeid = $1 WHERE realizationid = $2;
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `realizationid` | `nextval('program.seq_realization')` | sequence |
| `realizationdate` | `date.fromisoformat(body.realization_date)` (kolom `timestamp`, jam 00:00) | payload `realization_date` |
| `realmemoid` | `body.memo_id` | payload `memo_id` |
| `realizationtype` | `'R'` (regular) / `'N'` (non-regular) | konstanta dari prefix router (`router.py:143-144`) |
| `realizationdescription` | `body.description` (kolom `varchar(200)`) | payload `description` — ⚠ tidak ada validasi panjang 200 |
| `realizationinputdate` | `NOW()` | DB |
| `realizationinputuser` | `$6 = user_input` → **`NULL`** | parameter service; router tidak mengirimnya ([B2](#cell-b2)) |
| `realizationlocation` | `body.location` (`varchar(200)`) | payload `location` |
| `statusreceivables` | `body.status_receivables or 'T'` | payload |
| `branchcode` | `body.branch_code` | diisi BFF dari session (POST `force_branch`) |
| `realizationamount` | `Σ details[*].realization_amount` (float → `numeric(30,8)`) | dihitung service (`:327`) |
| `employeeid` | via B5.1.b (`varchar(20)`) | payload `employee_id` |
| *tidak diisi* | `memoamount`, `transactionid`, `budgetid`, `partnerid`, `statusreclpj` | tetap `NULL` |

> Output: 1 baris `program.realization`.

<a id="cell-b5-2"></a>
### Cell B5.2 · Detail — INSERT `program.realizationdetail`

> 🧭 Tahap: SIMPAN · Dari: [B5.1](#cell-b5-1) · Lanjut: [B5.3](#cell-b5-3)

```python
for detail in body.details:                                   # service.py:377
    detail_id   = conn.fetchval("SELECT nextval('program.seq_realizationdetail')")
    memo_detail = sql("B5.2.a", detail.mustahiq_product_id, body.memo_id)
    memo_amount = memo_detail.realmemodetailamount if memo_detail else 0.0     # tidak ada baris → 0.0 (tanpa error)
    mp          = sql("B5.2.b", detail.mustahiq_product_id)
    account_no, ashnaf, fund_product_id = (mp.accountno, mp.ashnaf, mp.productid) if mp else (None, None, None)
    sql("B5.2.c", detail_id, realization_id, detail.mustahiq_product_id, memo_amount,
        detail.realization_amount, detail.detail_description, account_no, body.branch_code, ashnaf, fund_product_id)
```

```sql
-- B5.2.a  (service.py:381-388)
SELECT realmemodetailamount FROM program.realizationmemodetail
WHERE mustahiqproductid = $1 AND realmemoid = $2;

-- B5.2.b  (service.py:392-398)
SELECT accountno, ashnaf, productid FROM program.mustahiqproduct
WHERE mustahiqproductid = $1;

-- B5.2.c  (service.py:403-421)
INSERT INTO program.realizationdetail (
    realizationdetailid, realizationid, mustahiqproductid,
    memoamount, realizationamount, detaildescription,
    accountno, branchcode, ashnaf, fundproductid
) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `realizationdetailid` | `nextval('program.seq_realizationdetail')` | sequence |
| `realizationid` | id header | B5.1 |
| `mustahiqproductid` | `detail.mustahiq_product_id` | payload |
| `memoamount` | `realmemodetailamount` (atau `0.0` bila tidak ada) | lookup B5.2.a (snapshot nominal memo saat simpan) |
| `realizationamount` | `detail.realization_amount` (kolom `double precision`) | payload |
| `detaildescription` | `detail.detail_description` | payload (FE selalu `null`) |
| `accountno` | `mustahiqproduct.accountno` (rekening sumber dana) | lookup B5.2.b |
| `branchcode` | `body.branch_code` | payload (isi BFF) |
| `ashnaf` | `mustahiqproduct.ashnaf` | lookup B5.2.b |
| `fundproductid` | `mustahiqproduct.productid` | lookup B5.2.b |
| *tidak diisi* | `cashaacountno`, `realizationdescription`, `transactionid` | `NULL` |

> Output: N baris `program.realizationdetail` (1 per `details[]`). Tiap iterasi = 2 SELECT + 1 `nextval` + 1 INSERT (N+1 query, tetap dalam satu transaksi).

<a id="cell-b5-3"></a>
### Cell B5.3 · Anggaran — INSERT `program.realizationbudget`

> 🧭 Tahap: SIMPAN · Dari: [B5.2](#cell-b5-2) · Lanjut: [B5.4](#cell-b5-4)

```python
if body.budgets:                                              # FE selalu null → blok ini tidak jalan dari UI
    for budget_id in body.budgets:
        if budget_id and budget_id > 0:
            realbudget_id = conn.fetchval("SELECT nextval('program.seq_realizationbudget')")
            sql("B5.3.a", realbudget_id, realization_id, budget_id)
```

```sql
-- B5.3.a  (service.py:430-438)
INSERT INTO program.realizationbudget (realbudgetid, realizationid, budgetid)
VALUES ($1, $2, $3);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `realbudgetid` | `nextval('program.seq_realizationbudget')` | sequence |
| `realizationid` | id header | B5.1 |
| `budgetid` | `budget_id` (> 0) | payload `budgets[]` (tidak divalidasi ke `transaction.budget`) |
| *tidak diisi* | `productid` | `NULL` |

<a id="cell-b5-4"></a>
### Cell B5.4 · Mitra — INSERT `program.realizationpartner`

> 🧭 Tahap: SIMPAN · Dari: [B5.3](#cell-b5-3) · Lanjut: [B6](#cell-b6)/[Bn](#cell-bn)

```python
if body.partners:                                             # FE selalu null
    for partner_id in body.partners:
        if partner_id and partner_id > 0:
            realpartner_id = conn.fetchval("SELECT nextval('program.seq_realizationpartner')")
            sql("B5.4.a", realpartner_id, realization_id, partner_id)
```

```sql
-- B5.4.a  (service.py:448-456)
INSERT INTO program.realizationpartner (realizationpartnerid, realizationid, partnerid)
VALUES ($1, $2, $3);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `realizationpartnerid` | `nextval('program.seq_realizationpartner')` | sequence |
| `realizationid` | id header | B5.1 |
| `partnerid` | `partner_id` (> 0) | payload `partners[]` (tidak divalidasi ke `program.partner`) |

> Output create: 1 `realization` + N `realizationdetail` + M `realizationbudget` + K `realizationpartner`; respons `201 {"realization_id": <id>}` (dibungkus `ok(...)`).

<a id="cell-b6"></a>
### Cell B6 · UPDATE — header di-UPDATE, anak dihapus lalu di-insert ulang

> 🧭 Tahap: UBAH · Dari: [B3](#cell-b3) · Lanjut: [Bn](#cell-bn)

`update_realization` (`service.py:465-646`), satu transaksi, setelah guard B3.

```python
# urutan pada satu transaksi
sql("B6.a")                  # UPDATE header; bila 'UPDATE 0' → tolak(400, 'Realisasi tidak ditemukan')
sql("B6.b")                  # DELETE realizationdetail WHERE realizationid
for detail in body.details:  # sama dengan B5.2 (nextval + 2 SELECT + INSERT), id detail BARU
    ...
sql("B6.c")                  # DELETE realizationbudget  → INSERT ulang bila body.budgets (B5.3)
sql("B6.d")                  # DELETE realizationpartner → INSERT ulang bila body.partners (B5.4)
```

```sql
-- B6.a  (service.py:522-546)
UPDATE program.realization SET
    realizationdate = $2, realmemoid = $3, realizationdescription = $4,
    realizationlocation = $5, statusreceivables = $6, employeeid = $7,
    branchcode = $8, realizationamount = $9
WHERE realizationid = $1 AND realizationtype = $10;
-- $7 = body.employee_id jika status_receivables == 'Y' else NULL ; $8 = body.branch_code ; $9 = Σ detail

-- B6.b  (service.py:551-554)
DELETE FROM program.realizationdetail WHERE realizationid = $1;
-- B6.c  (service.py:603-606)
DELETE FROM program.realizationbudget WHERE realizationid = $1;
-- B6.d  (service.py:626-629)
DELETE FROM program.realizationpartner WHERE realizationid = $1;
```

| Kolom `realization` | Nilai setelah UPDATE | Catatan |
|---|---|---|
| `realizationdate`, `realmemoid`, `realizationdescription`, `realizationlocation`, `statusreceivables`, `realizationamount` | dari payload / dihitung ulang | – |
| `employeeid` | `body.employee_id` bila `Y`, selain itu `NULL` | FE tidak memuat ulang nilai lama → operator wajib mengetik ulang |
| `branchcode` | **`body.branch_code`** | ⚠ FE tidak mengirim `branch_code`; BFF PUT tidak memaksa branch → hasilnya `NULL` ([Catatan review](#catatan-review)) |
| *tidak disentuh* | `realizationinputdate`, `realizationinputuser`, `statusreclpj`, `transactionid`, … | – |

Konsekuensi: `realizationdetailid` **berganti** setiap PUT (DELETE + INSERT dengan sequence baru), `branchcode` pada detail ikut `body.branch_code`, dan `realizationbudget`/`realizationpartner` lama **hilang** bila payload `budgets`/`partners` kosong/`null` (kondisi FE saat ini).

<a id="cell-b7"></a>
### Cell B7 · DELETE

> 🧭 Tahap: HAPUS · Dari: [B3](#cell-b3) · Lanjut: [Bn](#cell-bn)

`delete_realization` (`service.py:651-695`) — satu transaksi; guard B3.b + B3.c (LPJ & pengembalian); lalu:

```sql
-- B7.a..d  (service.py:679-695) — urutan: anak dulu, header terakhir
DELETE FROM program.realizationdetail  WHERE realizationid = $1;
DELETE FROM program.realizationbudget  WHERE realizationid = $1;
DELETE FROM program.realizationpartner WHERE realizationid = $1;
DELETE FROM program.realization        WHERE realizationid = $1 AND realizationtype = $2;
```

> Output: realisasi + seluruh anaknya terhapus permanen (tidak ada soft-delete/arsip). Respons `200 {"realization_id": <id>}`.

<a id="cell-b8"></a>
### Cell B8 · Kaitan ke Memo, Pengembalian & Finance Penyaluran Dana

> 🧭 Tahap: Referensi

| Relasi | Mekanisme (fakta dari kode) | Rujukan |
|---|---|---|
| **Memo → Realisasi** | `realization.realmemoid` = `realizationmemo.realmemoid`; tipe memo (`realizationmemotype`) harus = tipe realisasi. Nominal memo per program disalin ke `realizationdetail.memoamount`. Dokumen Memo: [06-realization-memo.md](06-realization-memo.md) | `service.py:331-338,381-389` |
| **Realisasi → Pengembalian** | Pengembalian ([08](08-realization-return.md)) membaca `realization` + `realizationdetail`; realisasi **tidak bisa diubah/dihapus** bila sudah punya baris di `realizationreturn` | `service.py:503-508,671-676` |
| **Parameter** | hapus *Rincian Biaya* diblok bila dipakai di `realizationcost` (`parameter/cost_item/service.py:153`); hapus *Program Penyaluran* mengecek `program.realization.productid` & `realizationmemo.productid` — ⚠ kedua kolom tidak ada di DB dev (lihat Catatan) | `parameter/program/service.py:236-242` |
| **Finance → Penyaluran Dana** ([../finance/02-fund-distribution.md](../finance/02-fund-distribution.md)) | **Tidak ada keterkaitan di kode.** `api-python/app/modules/finance/**` tidak mereferensikan `program.realization*`, `realmemoid`, `statusreceivables`, maupun `statusreclpj`; payload `penyaluran` tidak membawa `realization_id`. Kolom `realization.transactionid`, `realizationdetail.transactionid` (dan `realizationreturn(detail).transactionid`) tidak pernah diisi; `# TODO: integrasi CreateRealizationTransaction belum diimplementasi` (`service.py:459`). Realisasi karenanya **tidak** menghasilkan jurnal/mutasi saldo, dan penyaluran Finance **tidak** memperbarui realisasi | pencarian kode 2026-12-07 |
| **Status LPJ** | `statusreclpj` hanya dibaca (guard + badge). Tidak ada kode di repo yang menulis `'Y'`; nilai pada data (45 baris `Y/Y`, 16 `Y/NULL`, 9.666 `T/NULL` di dev) berasal dari data legacy | DB dev read-only |
| **Laporan** | `/distribution/report/realization-*` membaca view DWH (`dwh.v_distribution_reports*`, `v_realization_return`) — read-only | `infra/db/migrations/dwh/` |

<a id="cell-bn"></a>
### Cell Bn · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B5](#cell-b5-1)–[B7](#cell-b7)

| Kondisi | HTTP | Kode `error.code` / pesan | Data DB |
|---|---|---|---|
| Create/Update/Delete sukses | 201 (POST) / 200 (PUT, DELETE) | `{"data":…}` via `ok()`: `{"realization_id": id}` | sesuai cell B5/B6/B7 |
| Validasi body (details kosong, memo 0, deskripsi/lokasi kosong) | 400 | `VALIDATION_ERROR` — pesan [B3](#cell-b3) | tidak ada perubahan |
| Memo tidak ada / tipe tidak cocok | 400 | `VALIDATION_ERROR` "Memo tidak ditemukan atau tipe tidak sesuai" | rollback |
| Realisasi tidak ada (PUT/DELETE, tipe beda) | 400 | `VALIDATION_ERROR` "Realisasi tidak ditemukan" | – |
| Sudah ber-LPJ (`Y`+`Y`) / punya pengembalian | 400 | `VALIDATION_ERROR` "Tidak dapat mengubah/menghapus realisasi …" | – |
| Baris cabang lain (user single-branch) | 404 | `NOT_FOUND` "Realisasi tidak ditemukan" (`scope_guard.not_found`) | – |
| Menu/aksi tidak diizinkan | 403 | `MENU_DENIED` (BFF) | – |
| Branch di body ≠ primary_branch (single) | 403 | `BRANCH_DENIED` (BFF, POST) | – |
| Tanggal ISO tidak valid | 400 | `ValueError` dari `fromisoformat` (pesan mentah) | rollback |
| Error DB tak terduga (mis. teks > 200 char) | 500 | `INTERNAL_ERROR` pesan generik (`safe_error`) | rollback seluruh transaksi |
| DB tidak siap | 503 | `DB_UNAVAILABLE` | – |

---

## Matriks skenario → data terbentuk

| Skenario | `realization` | `realizationdetail` | `realizationbudget` | `realizationpartner` | Catatan |
|---|---|---|---|---|---|
| Create, `status_receivables='T'`, N detail (jalur FE) | +1 (I) | +N | 0 | 0 | `employeeid` NULL |
| Create, `status_receivables='Y'` + `employee_id` | +1 (I) +1 U (`employeeid`) | +N | 0 | 0 | UPDATE terpisah setelah INSERT |
| Create, `status_receivables='Y'` tanpa `employee_id` (API langsung) | +1 | +N | 0 | 0 | tidak ditolak BE; `employeeid` NULL |
| Create dengan `budgets=[a,b]`, `partners=[p]` (API langsung) | +1 | +N | +2 | +1 | id ≤ 0 dilewati |
| `memoamount`: detail tidak ada di memo | – | `memoamount = 0` | – | – | tanpa error |
| Update normal | U ×1 | D semua + I N baru | D semua (+ I bila ada) | D semua (+ I bila ada) | `branchcode` ← `body.branch_code` |
| Update, status awal `Y` (FE) | U (`employeeid` dari input ulang) | idem | **hilang** (FE kirim `budgets:null`) | **hilang** | |
| Update/Delete, `statusreceivables='Y'` & `statusreclpj='Y'` | – | – | – | – | 400 "…sudah memiliki LPJ" |
| Update/Delete, ada `realizationreturn` | – | – | – | – | 400 "…memiliki data pengembalian" |
| Delete normal | D 1 | D N | D M | D K | permanen |
| Rutin vs Non Rutin | `realizationtype='R'`/`'N'` | sama | sama | sama | satu kode; beda prefix router + menu key + tipe memo |

## Keterlacakan

| Langkah | Cell | file:baris | SQL |
|---|---|---|---|
| Route & menu key | A1 | `web-vue/.../routes.ts:90-100`; `menu-keys.ts:83-84` | – |
| Simpan FE | A4 | `useRealizationForm.ts:160-206` | – |
| BFF POST/PUT/DELETE | B1 | `bff-api/.../realization.py:96-139`; `session_ctx.py:78-109` | – |
| Router + scope guard | B3 | `api-python/.../realization/router.py:93-132`; `scope_guard.py:46-49` | `in_scope` |
| Cek memo | B3 | `service.py:331-338` | B3.a |
| Guard LPJ/pengembalian | B3 | `service.py:486-508`, `654-676` | B3.b, B3.c |
| INSERT header | B5.1 | `service.py:342-362` | B5.1.a |
| UPDATE employeeid | B5.1 | `service.py:365-374` | B5.1.b |
| INSERT detail | B5.2 | `service.py:377-421` | B5.2.a–c |
| INSERT budget | B5.3 | `service.py:424-439` | B5.3.a |
| INSERT partner | B5.4 | `service.py:442-457` | B5.4.a |
| UPDATE + re-insert | B6 | `service.py:522-646` | B6.a–d |
| DELETE | B7 | `service.py:679-695` | B7 |

## Catatan review

Fakta dari kode (branch `dev`, 2026-12-07); struktur tabel diverifikasi read-only via `\d program.*` di DB dev.

| # | Temuan | Rujukan |
|---|---|---|
| ⚠1 | **`branchcode` header & detail menjadi `NULL` setelah Edit.** `UpdateRealizationBody.branch_code` default `None`; FE tidak mengirim `branch_code` (`useRealizationForm.ts:173-277`); BFF PUT memakai `session_json(request)` tanpa `force_branch` sehingga branch hanya di-resolve bila key ada di body. UPDATE menulis `branchcode = $8 = NULL` dan INSERT ulang detail memakai `body.branch_code` yang sama. Dampak: baris keluar dari filter cabang (`list` BFF single-branch memakai `r.branchcode = $n`) dan `in_scope` → 404 untuk user single-branch; laporan per cabang tidak memuatnya. Perlu dikonfirmasi pada data. | `service.py:522-546,582-600`; `realization.py:108-123`; `session_ctx.py:100-109` |
| ⚠2 | **`realizationinputuser` selalu `NULL` untuk data baru.** BFF mengisi `user_input`, tetapi `CreateRealizationBody` tidak memiliki field itu dan router tidak meneruskannya. Tidak ada jejak pembuat. (Dev: 0 dari 9.727 baris legacy kosong.) | `schema.py:57-67`; `router.py:98`; `service.py:313,356` |
| ⚠3 | **Edit membuang budget & mitra yang ada.** PUT selalu DELETE `realizationbudget`/`realizationpartner` lalu insert ulang hanya bila payload berisi; FE selalu mengirim `budgets:null`, `partners:null`, dan GET detail tidak dipakai FE untuk mengisi keduanya. | `service.py:603-646`; `useRealizationForm.ts:275-276` |
| ⚠4 | **Edit realisasi piutang: karyawan harus diketik ulang** (`employee_id: ''` saat load; API detail tidak mengembalikan `employeeid`). Bila tidak, FE menolak simpan; bila API dipanggil langsung tanpa `employee_id`, `employeeid` ditimpa `NULL`. | `useRealizationForm.ts:176,165-168`; `service.py:542` |
| ⚠5 | **Validasi bisnis minim di BE:** nominal realisasi boleh negatif/lebih besar dari memo; `mustahiq_product_id` tak harus bagian dari memo (memoamount jatuh ke 0); duplikat program diterima; `status_receivables` bebas nilai; `employee_id` tak wajib saat `Y`; `budgets`/`partners` tak divalidasi; tidak ada batas panjang 200 pada `description`/`location`/`detail_description` (error DB → 500). | `service.py:315-325,381-389` |
| ⚠6 | **Satu memo dapat dipakai banyak realisasi** (tidak ada cek unik/sisa nominal) dan **hapus memo tidak memeriksa realisasi** (`delete_memo` hanya menghapus memo + detailnya) → `realmemoid` menggantung. Tabel tidak punya FK. List realisasi memakai LEFT JOIN (nomor memo kosong), tetapi list/lookup Pengembalian memakai INNER JOIN sehingga baris menghilang. | `service.py:196`; `realization_memo/service.py:371-390`; [08](08-realization-return.md) |
| ⚠7 | **Tidak ada lock dan guard bersifat check-then-act.** Guard "punya pengembalian" (`COUNT`) tanpa `FOR UPDATE`; pembuatan Pengembalian bersamaan dengan PUT/DELETE realisasi dapat lolos (DELETE detail/ubah nominal setelah pengembalian tervalidasi). | `service.py:503-508`; [08 B3](08-realization-return.md) |
| ⚠8 | **Presisi nominal:** header `realizationamount` dihitung `float` lalu disimpan `numeric(30,8)`; detail `realizationamount` bertipe `double precision`. Pengembalian membandingkan Decimal secara **eksak** terhadap hasil `CAST(... AS numeric(30,8))` — selisih representasi float dapat menolak simpan. | `service.py:327,361,415`; `realization_return/service.py:446` |
| ⚠9 | **Tidak ada posting keuangan/jurnal**; `transactionid` tidak pernah diisi (TODO). Hubungan ke Finance Penyaluran Dana hanya konseptual — tidak ada FK, payload, atau pembaruan status. `statusreclpj` tidak pernah ditulis oleh kode baru. | `service.py:459`; Cell B8 |
| ⚠10 | **`lookup/memos` tidak difilter cabang** (BFF tidak meneruskan scope; api-python tanpa `scope_branch`), sedangkan `memo-detail` difilter. User single-branch melihat memo cabang lain di daftar pilih (detail 404). Pembuatan realisasi juga tidak memeriksa cabang memo. | `realization.py:34-47`; `router.py:46-51`; `service.py:48-86` |
| ⚠11 | **Hapus *Program Penyaluran* (modul Parameter)** mengeksekusi `SELECT … FROM program.realization WHERE productid = $1` dan `… program.realizationmemo WHERE productid`; kolom `productid` **tidak ada** pada kedua tabel di DB dev → error SQL (500) sebelum DELETE. Di luar cakupan dokumen ini; dicatat karena menyangkut tabel realisasi. | `parameter/program/service.py:236-242` |
| ⚠12 | **UI:** prop `realizationType` tidak dipakai; tombol aksi tidak ber-`v-if` per role (mengandalkan BFF); `employee_id` berupa teks bebas (bukan lookup karyawan); `budgets`/`partners` ada di API tetapi tidak ada UI-nya. | `RealizationPage.vue:19,43-46`; `RealizationFormModal.vue:117-126` |
| ⚠13 | Setiap penyimpanan detail melakukan 2 SELECT per baris (N+1) — dampak performa kecil, tetap dalam satu transaksi. Pesan `ValueError` memakai f-string tanpa placeholder (`service.py:340,520`) — kosmetik. | `service.py:377-401` |
