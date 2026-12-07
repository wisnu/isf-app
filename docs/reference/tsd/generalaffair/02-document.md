# TSD General Affair — Dokumen (Jenis Dokumen · Dokumen Masuk · Dokumen Keluar · Laporan)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul General Affair · review DB & alur proses |
| Fungsi | Register surat/dokumen masuk (dengan disposisi) & keluar, master Jenis Dokumen, laporan periodik — **direct write**, tanpa maker-checker |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`), schema `personalia` |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `generalaffair.parameter.document-type`, `generalaffair.document.incoming`, `generalaffair.document.outgoing`, `generalaffair.report.incoming-document`, `generalaffair.report.outgoing-document` |
| entity_type | **Tidak ada** — tidak terdaftar di registry otorisasi (ADR-0003 O8 mensyaratkan pola otorisasi hanya untuk entitas HR/GA yang *didaftarkan*; dokumen tidak didaftarkan) |
| Tabel utama | `personalia.dokumen`, `dokumenmasuk`, `dokumenkeluar`, `disposisi`, `jenisdokumen`; penomor `personalia.id_gen`, `personalia.custom_idgen` |
| File acuan FE | `web-vue/src/modules/generalaffair/routes.ts:23-28,66-116`, `views/document/{JenisDokumenView,DokumenMasukListView,DokumenMasukFormView,DokumenKeluarListView,DokumenKeluarFormView,LaporanDokumenMasukView,LaporanDokumenKeluarView}.vue` |
| File acuan BFF | `bff-api/app/modules/generalaffair/document.py` |
| File acuan api-python | `api-python/app/modules/generalaffair/document/{router,schema,service}.py`; scope: `app/modules/distribution/scope_guard.py:96-99` |
| File acuan report-api | `report-api/app/modules/generalaffair/document/{router,service}.py` (+ `export.py` xlsx) |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Struktur & notasi mengikuti
> [`../finance/README.md` §4](../finance/README.md#cara-membaca). Karena fitur ini menulis langsung (tanpa `otorisasi.submission`),
> **Cell B4 = "Transaksi DB & urutan tulis"** dan tidak ada fase "sebelum/sesudah approve".

Ringkasan:

1. **Jenis Dokumen** (`personalia.jenisdokumen`): CRUD master kecil (kode, nama). ID dari `personalia.id_gen` (`id_code='JENISDOKUMEN'`).
2. **Dokumen Masuk**: 1 baris `dokumen` (`tipedokumen = NULL`) + 1 baris `dokumenmasuk` + N baris `disposisi`. Nomor register dibangkitkan server
   (`{seq:05d}/{PREFIX}/{bulan romawi}/{tahun}`), tidak diinput user. Edit = UPDATE kedua tabel + **hapus semua disposisi lalu insert ulang**.
3. **Dokumen Keluar**: 1 baris `dokumen` (`tipedokumen = 'K'`) + 1 baris `dokumenkeluar`. Nomor `{PREFIX}[.{WORKUNIT}]/{seq:05d}/{tahun}`.
4. Semua penulisan satu transaksi DB (`conn.transaction()`); ID dialokasikan dengan `SELECT … FOR UPDATE` pada tabel pencacah.
5. **Tidak ada endpoint hapus** dokumen masuk/keluar di BFF/api-python, walau layar FE memiliki tombol hapus (lihat [Catatan review](#catatan-review)).
6. Laporan dokumen masuk/keluar read-only lewat report-api; tidak menulis DB.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route + guard meta.menu_key"]
        A2["A2 Form / List / Laporan"]
        A3["A3 Lookup jenis dokumen · unit kerja"]
        A4["A4 Simpan (POST/PUT)"]
        A5["A5 List · filter · paging"]
        A6["A6 Hapus (BE tidak ada)"]
        A7["A7 Laporan Tampilkan / Export"]
    end
    subgraph BFF["BFF · bff-api  document.py"]
        B1["B1 require_menu(key) aksi=method<br/>_resolve_branch · user_input dari session"]
    end
    subgraph API["api-python  generalaffair/document"]
        B2["B2 Pydantic Create*/Update*Body"]
        B3["B3 Validasi: in_scope · ValueError (jenis dipakai)"]
        B4["B4 conn.transaction()"]
        B5["B5 Tulis tabel: id_gen · custom_idgen · dokumen · dokumenmasuk/keluar · disposisi · jenisdokumen"]
    end
    subgraph RPT["report-api"]
        R1["B7 SELECT laporan (dokumenmasuk/keluar)"]
    end
    subgraph DB["PostgreSQL · mziss_laz · schema personalia"]
        T[("dokumen · dokumenmasuk · dokumenkeluar · disposisi · jenisdokumen · id_gen · custom_idgen")]
    end
    A1 --> A2 --> A3
    A2 --> A4 --> B1 --> B2 --> B3 --> B4 --> B5 --> T
    A2 --> A5 -. GET .-> B1
    A2 --> A7 -. GET .-> R1 --> T
    A6 -. "DELETE /document/{incoming|outgoing}/:id → 405 di BFF" .-> B1
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen (field form) | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Simpan (payload & penanganan error) | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | List, filter, paging, buka edit | FE | A1 | B1 (GET) |
| [A6](#cell-a6) | Hapus | FE | A5 | – (tidak ada BE) |
| [A7](#cell-a7) | Laporan Tampilkan / Export | FE | A1 | B1 (report) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B2 |
| [B2](#cell-b2) | Model input | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Transaksi DB & urutan tulis | SIMPAN | B3 | B5 |
| [B5](#cell-b5) | Tulis tabel (B5.1–B5.6) | SIMPAN | B4 | B6 |
| [B6](#cell-b6) | Hasil & error | HASIL | B5 | – |
| [B7](#cell-b7) | Query baca (list/detail/laporan) | Referensi | A5, A7 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route | Name | Komponen | `meta.menu_key` | Rujukan |
|---|---|---|---|---|
| `/generalaffair/parameter/document-type` | `generalaffair-document-type` | `JenisDokumenView.vue` | `generalaffair.parameter.document-type` | `routes.ts:23-28` |
| `/generalaffair/document/incoming` | `generalaffair-incoming-document-list` | `DokumenMasukListView.vue` | `generalaffair.document.incoming` | `routes.ts:67-72` |
| `/generalaffair/document/incoming/new` | `generalaffair-incoming-document-create` | `DokumenMasukFormView.vue` | idem | `routes.ts:73-78` |
| `/generalaffair/document/incoming/:id/edit` | `generalaffair-incoming-document-edit` | `DokumenMasukFormView.vue` (`:id` = `dokumen_id`) | idem | `routes.ts:79-84` |
| `/generalaffair/document/outgoing` | `generalaffair-outgoing-document-list` | `DokumenKeluarListView.vue` | `generalaffair.document.outgoing` | `routes.ts:86-91` |
| `/generalaffair/document/outgoing/new` | `…-outgoing-document-create` | `DokumenKeluarFormView.vue` | idem | `routes.ts:92-97` |
| `/generalaffair/document/outgoing/:id/edit` | `…-outgoing-document-edit` | `DokumenKeluarFormView.vue` | idem | `routes.ts:98-103` |
| `/generalaffair/report/incoming-document` | `generalaffair-report-incoming-document` | `LaporanDokumenMasukView.vue` | `generalaffair.report.incoming-document` | `routes.ts:105-110` |
| `/generalaffair/report/outgoing-document` | `generalaffair-report-outgoing-document` | `LaporanDokumenKeluarView.vue` | `generalaffair.report.outgoing-document` | `routes.ts:111-116` |

- Path legacy berbahasa Indonesia (`/generalaffair/dokumen-masuk`, `…/dokumen-keluar`, `…/laporan/…`, `…/parameter/jenis-dokumen`) hanya `redirect` ke route di atas (`routes.ts:6-19`).
- Kelima menu key terdaftar di `web-vue/src/shared/constants/menu-keys.ts:98-102`; menu sidebar di `modules/generalaffair/menu.ts:18,38-39,59-60`.
- Route dokumen **tidak** punya `meta.domain`/`meta.title` (berbeda dengan route Hubungan Eksternal `routes.ts:201-206`).

```python
# guard navigasi (lihat ../finance/01-fund-collection.md#cell-a1): app/router/guards.ts
required = to.meta.menu_key
if required and auth.user and not auth.hasMenu(required):
    redirect(name='dashboard', query={'denied': required})     # kosmetik; BFF tetap 403 MENU_DENIED
```

- Gating tombol: `v-if="auth.menus.includes('<menu_key>')"` untuk **Tambah**, **Edit**, **Hapus** sekaligus
  (`JenisDokumenView.vue:211,268,276`; `DokumenMasukListView.vue:182,250,258`; `DokumenKeluarListView.vue:179,251,259`).
  FE **tidak** membedakan aksi `tambah`/`edit`/`hapus` (tidak memakai `usePermission`); pembedaan aksi hanya di BFF ([B1](#cell-b1)).

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

**A2.1 Jenis Dokumen** — `JenisDokumenView.vue`: tabel + modal tambah/ubah + modal hapus (komponen `Modal`, `Input`, `TablePagination`, `PageHeader`).

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Kode Jenis Dokumen | `formData.kode_jenis_dokumen` | string | ya | `.trim()` tidak kosong (`:83-89`, `:105-111`) | `Input` |
| Nama Jenis Dokumen | `formData.nama_jenis_dokumen` | string | ya | idem | `Input` |

**A2.2 Dokumen Masuk** — `DokumenMasukFormView.vue` (tambah & ubah satu komponen; `isEdit = !!route.params.id`, `:48`).

| Label | v-model | Tipe | Wajib | Validasi FE (`:105-126`) | Komponen |
|---|---|---|---|---|---|
| Jenis Dokumen | `formData.id_jenis_dokumen` | number | ya | `!id_jenis_dokumen` → toast "Jenis dokumen wajib dipilih" | `SearchSelect` |
| Nomor Register | `nomor` | string | – | disabled; "Akan digenerate otomatis" | `Input` (disabled) |
| Pengirim | `formData.pengirim` | string | ya | `.trim()` | `Input` |
| Perihal | `formData.perihal` | string | ya | `.trim()` | `Input` |
| Ditujukan Ke | `formData.ditujukan_ke` | string | tidak | – | `Input` |
| No. Surat/Dok Eksternal | `formData.nomor_eksternal_dokumen` | string | tidak | – | `Input` |
| Tanggal Dokumen | `formData.tanggal_dokumen` | ISO `YYYY-MM-DD` | ya | tidak kosong | `DateField` |
| Tanggal Terima | `formData.tanggal_terima` | ISO | ya | tidak kosong | `DateField` |
| Keterangan | `formData.keterangan` | string | tidak | – | `<textarea>` |
| Disposisi[] → Tanggal | `d.tanggal` | ISO | tidak | – | `DateField` |
| Disposisi[] → Disposisi Oleh | `d.disposisi_oleh` | string | tidak | – | `Input` |
| Disposisi[] → Keterangan | `d.keterangan_disposisi` | string | tidak | – | `Input` |

Tombol **Tambah Disposisi** (`addDisposisi`, `:157-163`) dan ikon hapus baris (`removeDisposisi`, `:165-167`) hanya mengubah array di memori.
Tidak ada atribut `maxlength` di field mana pun — batas panjang kolom DB lihat [B2](#cell-b2).

**A2.3 Dokumen Keluar** — `DokumenKeluarFormView.vue` (validasi `:114-140`).

| Label | v-model | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Jenis Dokumen | `id_jenis_dokumen` | number | ya | "Jenis dokumen wajib dipilih" | `SearchSelect` |
| Unit Kerja | `work_unit_id` | string/number (dari `workunitid`) | ya | "Unit kerja wajib dipilih" | `SearchSelect` |
| PIC | `pic` | string | ya | `.trim()` | `Input` |
| Konseptor | `konseptor` | string | tidak | – | `Input` |
| Tanggal Dokumen | `tanggal_dokumen` | ISO | ya | tidak kosong | `DateField` |
| Tanggal Kirim | `tanggal_kirim` | ISO | tidak | – | `DateField` |
| Perihal | `perihal` | string | ya | `.trim()` | `Input` |
| Tujuan | `tujuan` | string | ya | `.trim()` | `Input` |
| Keterangan | `keterangan` | string | tidak | – | `<textarea>` |
| Status Kirim | `status_kirim` | string bebas | tidak | tampil **hanya saat edit** (`v-if="isEdit"`) | `Input` (teks bebas) |

**A2.4 List** — `DokumenMasukListView.vue` / `DokumenKeluarListView.vue`: toolbar (cari, `DateField` Dari/Sampai, `SearchSelect` jenis, tombol Tambah),
paginasi di atas tabel (`TablePagination`), tanggal ditampilkan lewat `dmy()`. **A2.5 Laporan** — `LaporanDokumen{Masuk,Keluar}View.vue` ([A7](#cell-a7)).

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| Endpoint BFF | Kapan | Dipakai untuk | Rujukan FE | Menu check BFF |
|---|---|---|---|---|
| `GET /api/generalaffair/document-types?page=1&page_size=100` | mount form/list/laporan (`loadJenisDokumen`/`loadOptions`) | opsi `SearchSelect` jenis dokumen (maks 100 baris — ⚠ bila jenis > 100 terpotong) | `DokumenMasukFormView.vue:71-78`, `DokumenMasukListView.vue:84-91`, `DokumenKeluarFormView.vue:74-86`, `DokumenKeluarListView.vue:81-88`, `LaporanDokumen*View.vue:53-60` | `generalaffair.parameter.document-type` (aksi `view`) — **user yang hanya punya menu dokumen masuk tetapi tidak punya menu Jenis Dokumen akan 403 → opsi kosong** (error ditelan `catch`) |
| `GET /api/generalaffair/document/work-units` | mount form dokumen keluar | opsi unit kerja | `DokumenKeluarFormView.vue:78` | hanya login (`document.py:111-118`) |
| `GET /api/generalaffair/document/incoming/{id}` | mount form mode edit (`loadDetail`) | isi form edit | `DokumenMasukFormView.vue:80-103` | `generalaffair.document.incoming` `view` |
| `GET /api/generalaffair/document/outgoing/{id}` | mount form keluar mode edit | isi form edit | `DokumenKeluarFormView.vue:88-112` | `generalaffair.document.outgoing` `view` |

<a id="cell-a4"></a>
### Cell A4 · Simpan

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
# DokumenMasukFormView.vue:105-155 (save) — pola sama untuk keluar (:114-170) & jenis (:83-126)
if not valid_required_fields(): toast.warn('Validasi', pesan); return
saving = True                                   # Button :loading
try:
    if isEdit: await api.put(f'/api/generalaffair/document/incoming/{id}', payload); toast.success('Dokumen berhasil diperbarui')
    else:      await api.post('/api/generalaffair/document/incoming', payload);        toast.success('Dokumen berhasil dibuat')
    router.push({name: 'generalaffair-incoming-document-list'})
except ApiError as e: toast.error(e.message or 'Gagal menyimpan')
finally: saving = False
```

Payload Dokumen Masuk (POST & PUT identik):

```json
{
  "id_jenis_dokumen": 3,
  "pengirim": "PT Contoh Mitra",
  "perihal": "Undangan rapat koordinasi",
  "ditujukan_ke": "Direktur Utama",
  "nomor_eksternal_dokumen": "123/EXT/XII/2026",
  "tanggal_dokumen": "2026-12-01",
  "tanggal_terima": "2026-12-03",
  "keterangan": null,
  "disposisi": [
    { "tanggal": "2026-12-04", "disposisi_oleh": "Direktur Utama", "keterangan_disposisi": "Segera tindak lanjuti" }
  ]
}
```

Payload Dokumen Keluar (`status_kirim` hanya ikut pada PUT, `DokumenKeluarFormView.vue:153`):

```json
{
  "id_jenis_dokumen": 3,
  "work_unit_id": "HRD",
  "pic": "Budi",
  "konseptor": null,
  "tanggal_dokumen": "2026-12-02",
  "tanggal_kirim": null,
  "perihal": "Surat pemberitahuan",
  "tujuan": "PT Contoh Mitra",
  "keterangan": null,
  "status_kirim": "S"
}
```

Payload Jenis Dokumen: `{"kode_jenis_dokumen": "SK", "nama_jenis_dokumen": "Surat Keputusan"}` (`JenisDokumenView.vue:91,114`).
`disposisi` dikirim apa adanya dari state (`disposisi: formData.value.disposisi`) — baris kosong (semua string `''`) ikut tersimpan.

| Kondisi | Penanganan FE |
|---|---|
| 200/201 | toast sukses + `router.push` ke list (form) / tutup modal + `loadData()` (jenis) |
| 401 | `client.ts` → redirect login (konvensi proyek) |
| 403 `MENU_DENIED` / `BRANCH_DENIED` | toast error dengan `e.message` |
| 400 `VALIDATION_ERROR` (dari api-python `ValueError`) | toast error `e.message` |
| 404 (dokumen di luar cabang → `not_found`) | toast error |
| 422 (Pydantic/BFF) | toast error `e.message` (tidak ada pemetaan field-level) |
| 409 | tidak pernah dikembalikan modul ini (tidak ada cek duplikat) |
| 500 `INTERNAL_ERROR` | toast error |

<a id="cell-a5"></a>
### Cell A5 · List, filter, paging, buka edit

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1) (GET)

- `loadData()` dipanggil saat mount dan tiap perubahan filter (debounce 300 ms, `watch([searchInput, dateFrom, dateTo, jenisDokumenId])` → `page = 1`) — `DokumenMasukListView.vue:75-82,93-111`.
- Query: `page`, `page_size` (default 25), `search`, `date_from`, `date_to`, `id_jenis_dokumen` → `GET /api/generalaffair/document/{incoming|outgoing}`.
- Baris: `dmy(tanggal_dokumen)`, `dmy(tanggal_terima)`; keluar menampilkan `status_kirim || '-'` (`DokumenKeluarListView.vue:247`).
- Tombol **Edit** → `router.push({name: '…-edit', params: {id: row.dokumen_id}})` (`openEdit`, `DokumenMasukListView.vue:139-141`).
- Jenis Dokumen: `search` dikirim FE tetapi **tidak diteruskan BFF** ([B1](#cell-b1)).

<a id="cell-a6"></a>
### Cell A6 · Hapus

> 🧭 Tahap: FE · Dari: [A5](#cell-a5)

| Layar | Panggilan FE | Ada di BFF? | Ada di api-python? |
|---|---|---|---|
| Jenis Dokumen | `DELETE /api/generalaffair/document-types/{id}` (`JenisDokumenView.vue:128-141`) | ya (`document.py:92-106`) | ya (`router.py:254-264`) |
| Dokumen Masuk | `DELETE /api/generalaffair/document/incoming/{id}` (`DokumenMasukListView.vue:113-126`) | **tidak** (hanya GET/POST/PUT, `document.py:123-202`) | **tidak** (`router.py:279-340`) |
| Dokumen Keluar | `DELETE /api/generalaffair/document/outgoing/{id}` (`DokumenKeluarListView.vue:110-123`) | **tidak** | **tidak** |

⚠ Konfirmasi "Hapus" dokumen masuk/keluar akan berujung respons error (path `/{doc_id}` terdaftar untuk GET & PUT saja → FastAPI `405 Method Not Allowed`, bukan envelope `error`); pesan toast bergantung pada `client.ts`.

<a id="cell-a7"></a>
### Cell A7 · Laporan (Tampilkan / Export)

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1) → [B7](#cell-b7)

```python
# LaporanDokumenMasukView.vue:62-120
def tampilkan():
    if not dateFrom: errorMsg = 'Tanggal dari wajib diisi'; return
    if not dateTo:   errorMsg = 'Tanggal sampai wajib diisi'; return
    loading = True
    rows = GET('/api/generalaffair/report/incoming-document?date_from&date_to[&id_jenis_dokumen]').rows   # hanya saat klik
def exportExcel():
    if exporting or not (dateFrom and dateTo): return
    downloadBlob('/api/generalaffair/report/incoming-document/export.xlsx?...', 'laporan-dokumen-masuk-YYYYMMDD.xlsx')
```

Laporan **tidak auto-load** (sesuai aturan #7 CLAUDE.md); tombol Export aktif bila `hasData` (`:disabled="exporting || loading || !hasData"`). Laporan keluar identik (`LaporanDokumenKeluarView.vue:62-120`).

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

`bff-api/app/modules/generalaffair/document.py`. Aksi `require_menu(key)` tanpa argumen `action` ⇒ diturunkan dari method HTTP (GET→`view`, POST→`tambah`, PUT/PATCH→`edit`, DELETE→`hapus`; `app/services/auth.py:359-404`).

| Method + path BFF | Menu key | Aksi | Cabang | Target api-python | Baris |
|---|---|---|---|---|---|
| `GET /api/generalaffair/document-types` | `…parameter.document-type` | view | – | `GET /api/generalaffair/document-types` (hanya `page`,`page_size`) | `:46-58` |
| `POST /…/document-types` | idem | tambah | – | `POST` body dari `session_json` | `:61-71` |
| `PUT /…/document-types/{type_id}` | idem | edit | – | `PUT` | `:74-89` |
| `DELETE /…/document-types/{type_id}` | idem | hapus | – | `DELETE` (body `{}`) | `:92-106` |
| `GET /…/document/work-units` | – (login saja) | – | – | `GET …/document/work-units` | `:111-118` |
| `GET /…/document/incoming` | `…document.incoming` | view | `_resolve_branch(request, None)` → `params["branch"]` bila ada | `GET …/document/incoming` | `:123-152` |
| `GET /…/document/incoming/{doc_id}` | idem | view | `params=branch_scope(request)` → `scope_branch` | `GET …/incoming/{id}` | `:155-165` |
| `POST /…/document/incoming` | idem | tambah | `_resolve_branch`; `body["user_input"]=user_id`; `body["branch_code"]=branch_code` | `POST …/document/incoming` | `:168-183` |
| `PUT /…/document/incoming/{doc_id}` | idem | edit | `scoped_path(request, …)` (`?scope_branch=`); `body["user_input"]=user_id` | `PUT …/incoming/{id}` | `:186-202` |
| `GET/POST/PUT …/document/outgoing[/{id}]` | `…document.outgoing` | view/tambah/edit | idem masuk | `…/document/outgoing[/{id}]` | `:207-286` |
| `GET /…/report/incoming-document` (+`/export.xlsx`) | `…report.incoming-document` | view | `_resolve_branch` → `branch` | report-api | `:291-344` |
| `GET /…/report/outgoing-document` (+`/export.xlsx`) | `…report.outgoing-document` | view | idem | report-api | `:347-402` |

```python
# document.py:22-41  _resolve_branch(request, branch)  (lokal; BUKAN session_ctx.resolve_branch)
access = session.branch_access or 'single'; primary = session.primary_branch
if access == 'all':   return (None if branch in ('', 'ALL') else branch), None
if not primary:       return None, 403 BRANCH_DENIED 'User tidak punya cabang default'
if branch in ('', primary): return primary, None
return None, 403 BRANCH_DENIED 'Anda hanya boleh mengakses cabang sendiri'
```

Field yang ditimpa BFF pada tulis: `user_input` = `user_id` session (selalu), `branch_code` = hasil `_resolve_branch` (create saja).
`session_json(request)` (`session_ctx.py:112-130`) juga menimpa semua key identitas (`IDENTITY_FIELDS`, `session_ctx.py:31-46`) bila ada di body.

⚠ Untuk user `branch_access='all'`, `_resolve_branch(request, None)` mengembalikan `None` → `body["branch_code"] = None` pada create (`:181`, `:264`) — lihat [Catatan review](#catatan-review) #1.

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

`api-python/app/modules/generalaffair/document/schema.py`. Tidak ada `max_length`/`min_length`/validator di model manapun — batas panjang hanya dari DDL (kolom kanan, diverifikasi `\d` di `mziss_laz_dev`).

**CreateDocumentTypeBody** (`:19-21`, dipakai POST & PUT jenis)

| Field | Tipe | Wajib | Default | Kolom DB (batas) |
|---|---|---|---|---|
| `kode_jenis_dokumen` | str | ya | – | `jenisdokumen.kodejenisdokumen` varchar(10) |
| `nama_jenis_dokumen` | str | ya | – | `namajenisdokumen` varchar(50) |

**CreateIncomingBody** (`:62-73`) / **UpdateIncomingBody** (`:76-86`, tanpa `branch_code`)

| Field | Tipe | Wajib | Default | Kolom DB (batas) |
|---|---|---|---|---|
| `id_jenis_dokumen` | int | ya | – | `dokumen.idjenisdokumen` integer (tanpa FK) |
| `pengirim` | str | ya | – | `dokumenmasuk.pengirim` varchar(50) |
| `perihal` | str | ya | – | `dokumen.perihal` varchar(200) |
| `ditujukan_ke` | str? | tidak | None | `dokumenmasuk.ditujukanke` varchar(100) |
| `nomor_eksternal_dokumen` | str? | tidak | None | `nomoreksternaldokumen` varchar(50) |
| `tanggal_dokumen` | str (ISO) | ya | – | `dokumen.tanggaldokumen` timestamp |
| `tanggal_terima` | str (ISO) | ya | – | `dokumenmasuk.tanggalterima` timestamp |
| `keterangan` | str? | tidak | None | `dokumen.keterangan` varchar(**100**) |
| `disposisi` | list[DisposisiCreate] | tidak | `[]` | – |
| `user_input` | str | tidak | `'system'` | `dokumen.userinput` / `userubah` varchar(50) |
| `branch_code` | str | tidak (create) | `'001'` | `dokumen.branchcode` varchar(10) |

`DisposisiCreate` (`:30-33`): `tanggal?`, `disposisi_oleh?` (varchar(100)), `keterangan_disposisi?` (varchar(200)) — semua opsional.

**CreateOutgoingBody** (`:121-132`) / **UpdateOutgoingBody** (`:135-146`, + `status_kirim?`, tanpa `branch_code`)

| Field | Tipe | Wajib | Default | Kolom DB (batas) |
|---|---|---|---|---|
| `id_jenis_dokumen` | int | ya | – | `dokumen.idjenisdokumen` |
| `work_unit_id` | str | ya | – | `dokumenkeluar.workunitid` varchar(50) (tanpa FK) |
| `pic` | str | ya | – | `dokumenkeluar.pic` varchar(150) |
| `konseptor` | str? | tidak | None | `konseptor` varchar(150) |
| `tanggal_dokumen` | str ISO | ya | – | `dokumen.tanggaldokumen` |
| `tanggal_kirim` | str? | tidak | None | `dokumenkeluar.tanggalkirim` |
| `perihal` | str | ya | – | `dokumen.perihal` varchar(200) |
| `tujuan` | str | ya | – | `dokumenkeluar.tujuan` varchar(**50**) |
| `keterangan` | str? | tidak | None | `dokumen.keterangan` varchar(100) |
| `status_kirim` (update saja) | str? | tidak | None | `dokumenkeluar.statuskirim` varchar(**1**) |
| `user_input` / `branch_code` | str | tidak | `'system'` / `'001'` | idem |

Konversi tanggal: `_to_date(s)` = `date.fromisoformat(s[:10])` (`service.py:38-41`); string bukan ISO → `ValueError` → HTTP 400 ([B3](#cell-b3)).

<a id="cell-b3"></a>
### Cell B3 · Validasi

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# router.py — urutan pada PUT (:328-340, :394-406)
if not await ping():                       return 503 DB_UNAVAILABLE 'Database not ready'
if not await in_scope(DOCUMENT, doc_id, scope_branch):   # hanya bila scope_branch terisi (single-branch)
    return not_found('Dokumen masuk tidak ditemukan')     # 404 (keluar: 'Dokumen keluar tidak ditemukan')
try:    return ok(await update_incoming(doc_id, body, body.user_input))
except ValueError as e:  return 400 VALIDATION_ERROR safe_error(e)    # mis. tanggal tidak ISO
except Exception as e:   return 500 INTERNAL_ERROR   safe_error(e)    # mis. nilai > panjang kolom
```

```sql
-- B3.a  scope_guard.py:96-99 + in_scope (scope_guard.py:107) — DOCUMENT
SELECT 1 FROM personalia.dokumen d WHERE d.dokumenid = $1 AND d.branchcode = $2;   -- $2 = scope_branch
```

```python
# service.py:207-216 delete_document_type
ref_count = SELECT COUNT(*) FROM personalia.dokumen WHERE idjenisdokumen = $1      # B3.b
if ref_count > 0: raise ValueError(f'Jenis dokumen digunakan oleh {ref_count} dokumen')   # → 400
DELETE FROM personalia.jenisdokumen WHERE idjenisdokumen = $1                      # B5.6c
```

Tidak ada: cek duplikat kode/nama jenis, cek keberadaan `id_jenis_dokumen`/`work_unit_id` pada create/update dokumen, cek `rowcount` pada UPDATE, cek panjang kolom, cek `tanggal_kirim >= tanggal_dokumen`.

<a id="cell-b4"></a>
### Cell B4 · Transaksi DB & urutan tulis

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5](#cell-b5)

Tanpa otorisasi (`otorisasi.submission` tidak dipakai; bandingkan [../finance/00-authorization.md](../finance/00-authorization.md#cell-b3)). Setiap operasi tulis = satu `async with conn.transaction():` (`service.py:174,409,450,647,678`) — rollback otomatis bila exception, **kecuali** `update_document_type` (`:197-204`) dan `delete_document_type` (`:207-216`) yang berjalan tanpa transaksi eksplisit.

```python
# create_incoming (service.py:406-444)
async with conn.transaction():
    dokumen_id = _next_dokumen_id(conn)                           # B5.1  id_gen 'DOKUMEN'   (FOR UPDATE)
    seq        = _next_seq(conn, 'DOKUMENMASUK', f'{jenis}-{branch}')   # B5.2  custom_idgen    (FOR UPDATE)
    nomor      = _generate_incoming_nomor(seq, '', branch, tanggal_dokumen)
    INSERT dokumen          # B5.3
    INSERT dokumenmasuk     # B5.4a
    for d in disposisi:
        disp_id = _next_disposisi_id(conn)                        # B5.1  id_gen 'DISPOSISI'
        INSERT disposisi    # B5.5a
# create_outgoing (:644-672): id_gen DOKUMEN → custom_idgen DOKUMENKELUAR → INSERT dokumen('K') → INSERT dokumenkeluar
# update_incoming (:447-482): UPDATE dokumen → UPDATE dokumenmasuk → DELETE disposisi → INSERT disposisi×N
# update_outgoing (:675-697): UPDATE dokumen → UPDATE dokumenkeluar
```

<a id="cell-b5"></a>
### Cell B5 · Tulis tabel

> 🧭 Tahap: SIMPAN · Dari: [B4](#cell-b4) · Lanjut: [B6](#cell-b6)

<a id="cell-b5-1"></a>
#### Cell B5.1 · Pencacah PK (`personalia.id_gen`)

```python
# service.py:72-86 _next_id(conn, id_code, table, pk_col)   id_code ∈ {'DOKUMEN','DISPOSISI','JENISDOKUMEN'}
row = sql("B5.1a", id_code)
if row:  new_id = row.last_id + 1; sql("B5.1b", new_id, id_code)
else:
    current_max = sql("B5.1c", table, pk_col)          # MAX(pk) tabel target
    new_id = current_max + 1; sql("B5.1d", id_code, new_id)
```

```sql
-- B5.1a  service.py:73-75 (jenis dokumen: :175-177, id_code='JENISDOKUMEN')
SELECT last_id FROM personalia.id_gen WHERE id_code=$1 FOR UPDATE;
-- B5.1b  :78
UPDATE personalia.id_gen SET last_id=$1 WHERE id_code=$2;
-- B5.1c  :80   (f-string; {pk_col}/{table} konstanta internal: dokumenid/personalia.dokumen, disposisiid/personalia.disposisi)
SELECT COALESCE(MAX(dokumenid), 0) FROM personalia.dokumen;
-- B5.1d  :82-85
INSERT INTO personalia.id_gen(id_code, last_id, locked) VALUES($1,$2,$3);   -- $3 = 'F'
```

| Kolom `id_gen` | Nilai | Asal |
|---|---|---|
| `id_code` | `'DOKUMEN'` / `'DISPOSISI'` / `'JENISDOKUMEN'` | konstanta (`service.py:90,94,176`) |
| `last_id` | `last_id+1` atau `MAX(pk)+1` | pencacah / lookup |
| `locked` | `'F'` | konstanta (hanya saat INSERT awal) |

Lock: `FOR UPDATE` pada baris `id_code` menserialkan alokasi **hanya bila baris sudah ada**. Di `mziss_laz_dev` baris `DOKUMEN`, `DISPOSISI`, `JENISDOKUMEN` **belum ada** (query read-only 2026-12-07) → alokasi pertama memakai `MAX(pk)+1` tanpa lock efektif ([Catatan review](#catatan-review) #8). `_next_disposisi_id` dipanggil sekali per disposisi (UPDATE `id_gen` N kali, 1 baris).

<a id="cell-b5-2"></a>
#### Cell B5.2 · Nomor register (`personalia.custom_idgen`)

```python
# service.py:52-69 _next_seq(conn, idname, idcode)
row = sql("B5.2a", idname, idcode)
if row: new_id = row.last_id + 1; sql("B5.2b", new_id, idname, idcode)
else:   new_id = 1;              sql("B5.2c", idname, idcode, 1, 'F')
# idcode masuk  = f'{id_jenis_dokumen}-{branch_code}'                  (:411)  idname='DOKUMENMASUK'
# idcode keluar = f'{id_jenis_dokumen}-{branch_code}-{datetime.now().year}'  (:650)  idname='DOKUMENKELUAR'
```

```sql
-- B5.2a  :53-56
SELECT last_id FROM personalia.custom_idgen WHERE idname=$1 AND idcode=$2 FOR UPDATE;
-- B5.2b  :59-62
UPDATE personalia.custom_idgen SET last_id=$1 WHERE idname=$2 AND idcode=$3;
-- B5.2c  :65-68
INSERT INTO personalia.custom_idgen(idname, idcode, last_id, locked) VALUES($1,$2,$3,$4);
```

Format nomor (`service.py:97-113`; `PREFIX = env PERSONALIA_DOC_PREFIX`, default `'MAI'`):

```python
masuk : f'{seq:05d}/{PREFIX}/{roman(bulan tanggal_dokumen)}/{tahun tanggal_dokumen}'      # gagal parse → f'{seq:05d}/{PREFIX}/I/2026'
keluar: f'{PREFIX}/{seq:05d}/{year}' if work_unit_id == 'MNG' else f'{PREFIX}.{work_unit_id}/{seq:05d}/{year}'   # year = tahun server (now)
```

| Kolom `custom_idgen` | Nilai | Asal |
|---|---|---|
| `idname` | `'DOKUMENMASUK'` / `'DOKUMENKELUAR'` | konstanta |
| `idcode` | `{jenis}-{branch}` / `{jenis}-{branch}-{tahun}` | payload.id_jenis_dokumen + branch BFF + jam server |
| `last_id` | `+1` / `1` | pencacah |
| `locked` | `'F'` | konstanta |

<a id="cell-b5-3"></a>
#### Cell B5.3 · Header dokumen (`personalia.dokumen`)

```sql
-- B5.3a  create_incoming  service.py:415-422   (tipedokumen NULL)
INSERT INTO personalia.dokumen
    (dokumenid, idjenisdokumen, nomor, perihal, tanggaldokumen, tipedokumen, branchcode, keterangan, userinput, tanggalinput)
VALUES ($1, $2, $3, $4, $5, NULL, $6, $7, $8, NOW());
-- B5.3b  create_outgoing  :654-661   (tipedokumen 'K')
INSERT INTO personalia.dokumen
    (dokumenid, idjenisdokumen, nomor, perihal, tanggaldokumen, tipedokumen, branchcode, keterangan, userinput, tanggalinput)
VALUES ($1, $2, $3, $4, $5, 'K', $6, $7, $8, NOW());
-- B5.3c  update_incoming :451-458 dan update_outgoing :679-686 (SQL sama)
UPDATE personalia.dokumen
SET idjenisdokumen=$1, perihal=$2, tanggaldokumen=$3, keterangan=$4, userubah=$5, tanggalubah=NOW()
WHERE dokumenid=$6;
```

| Kolom | Nilai / ekspresi | Asal |
|---|---|---|
| `dokumenid` ($1) | `_next_dokumen_id` | B5.1 (`id_gen`/MAX+1) |
| `idjenisdokumen` ($2) | `data.id_jenis_dokumen` | payload |
| `nomor` ($3) | hasil `_generate_*_nomor` | B5.2 |
| `perihal` ($4) | `data.perihal` | payload |
| `tanggaldokumen` ($5) | `_to_date(data.tanggal_dokumen)` | payload |
| `tipedokumen` | `NULL` (masuk) / `'K'` (keluar) | konstanta |
| `branchcode` ($6) | `branch_code` | BFF `_resolve_branch` (create) |
| `keterangan` ($7) | `data.keterangan` | payload |
| `userinput` ($8) | `user_input` | BFF = `user_id` session |
| `tanggalinput` | `NOW()` | server DB |
| (update) `userubah`, `tanggalubah` | `body.user_input`, `NOW()` | BFF session / server |
| tidak diisi | `filedokumen` | – (kolom ada, tak dipakai) |

UPDATE **tidak** mengubah `nomor`, `tipedokumen`, `branchcode`, `userinput`. Data legacy memiliki `tipedokumen = 'M'` (13.008 baris di dev) sedangkan insert baru memakai `NULL`; filter list masuk `(tipedokumen IS NULL OR tipedokumen != 'K')` (`:253`) mencakup keduanya.

<a id="cell-b5-4"></a>
#### Cell B5.4 · Detail masuk/keluar (`dokumenmasuk`, `dokumenkeluar`)

```sql
-- B5.4a  create_incoming  :424-431
INSERT INTO personalia.dokumenmasuk (dokumenid, pengirim, tanggalterima, ditujukanke, nomoreksternaldokumen)
VALUES ($1, $2, $3, $4, $5);
-- B5.4b  update_incoming  :460-467
UPDATE personalia.dokumenmasuk
SET pengirim=$1, tanggalterima=$2, ditujukanke=$3, nomoreksternaldokumen=$4
WHERE dokumenid=$5;
-- B5.4c  create_outgoing  :663-670
INSERT INTO personalia.dokumenkeluar (dokumenid, pic, konseptor, tujuan, tanggalkirim, workunitid)
VALUES ($1, $2, $3, $4, $5, $6);
-- B5.4d  update_outgoing  :688-695
UPDATE personalia.dokumenkeluar
SET pic=$1, konseptor=$2, tujuan=$3, tanggalkirim=$4, statuskirim=$5, workunitid=$6
WHERE dokumenid=$7;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `dokumenmasuk.dokumenid` / `dokumenkeluar.dokumenid` | sama dengan `dokumen.dokumenid` (relasi 1:1, PK) | B5.1 |
| `pengirim`, `ditujukanke`, `nomoreksternaldokumen` | `data.pengirim`, `data.ditujukan_ke`, `data.nomor_eksternal_dokumen` | payload |
| `tanggalterima` | `_to_date(data.tanggal_terima)` | payload |
| `pic`, `konseptor`, `tujuan`, `workunitid` | `data.pic`, `data.konseptor`, `data.tujuan`, `data.work_unit_id` | payload |
| `tanggalkirim` | `_to_date(data.tanggal_kirim)` (NULL bila kosong) | payload |
| `statuskirim` | **tidak diisi saat create** (NULL); saat update = `data.status_kirim` (bisa menimpa jadi NULL) | payload (PUT) |
| tidak diisi | `diteruskanke`, `jenisdokmasuk`, `jenisdokkeluar` | – |

<a id="cell-b5-5"></a>
#### Cell B5.5 · Disposisi (`personalia.disposisi`)

```sql
-- B5.5a  create_incoming :437-441  &  update_incoming :475-479
INSERT INTO personalia.disposisi (disposisiid, dokumenid, tanggal, disposisioleh, keterangandisposisi)
VALUES ($1, $2, $3, $4, $5);
-- B5.5b  update_incoming :469
DELETE FROM personalia.disposisi WHERE dokumenid=$1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `disposisiid` ($1) | `_next_disposisi_id` | B5.1 |
| `dokumenid` ($2) | id dokumen | B5.1 |
| `tanggal` ($3) | `_to_date(disp.tanggal)` (NULL bila `''`) | payload |
| `disposisioleh` ($4), `keterangandisposisi` ($5) | `disp.disposisi_oleh`, `disp.keterangan_disposisi` | payload |
| tidak diisi | `employeeid`, `workunitid`, `positionid`, `namadisposisi` | – |

Update = **delete-all + insert-ulang**: `disposisiid` berubah setiap edit; riwayat disposisi lama tidak dipertahankan.

<a id="cell-b5-6"></a>
#### Cell B5.6 · Jenis dokumen (`personalia.jenisdokumen`)

```sql
-- B5.6a  create_document_type  service.py:190-193   (id dari id_gen 'JENISDOKUMEN', blok B5.1 inline :175-189)
INSERT INTO personalia.jenisdokumen(idjenisdokumen, kodejenisdokumen, namajenisdokumen) VALUES($1,$2,$3);
-- B5.6b  update_document_type  :200-203  (tanpa transaksi, tanpa cek rowcount)
UPDATE personalia.jenisdokumen SET kodejenisdokumen=$1, namajenisdokumen=$2 WHERE idjenisdokumen=$3;
-- B5.6c  delete_document_type  :216  (setelah B3.b)
DELETE FROM personalia.jenisdokumen WHERE idjenisdokumen=$1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `idjenisdokumen` | `id_gen('JENISDOKUMEN').last_id+1` atau `MAX+1` | pencacah |
| `kodejenisdokumen` / `namajenisdokumen` | `body.kode_jenis_dokumen` / `body.nama_jenis_dokumen` | payload |

<a id="cell-b6"></a>
### Cell B6 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B5](#cell-b5)

| Kondisi | HTTP / kode | Data DB | Respons |
|---|---|---|---|
| Create masuk/keluar sukses | 201 | dokumen + detail (+ disposisi) + pencacah terupdate | `{data: {nomor, dokumen_id}}` |
| Update sukses | 200 | UPDATE (+ disposisi diganti) | `{data: {dokumen_id}}` |
| Update dokumen di luar cabang (single-branch) | 404 `NOT_FOUND`-style (`scope_guard.not_found`) | tidak berubah | `Dokumen masuk/keluar tidak ditemukan` |
| Update `dokumen_id` tidak ada (all-access) | 200 (UPDATE 0 baris, tanpa cek) | tidak berubah | `{dokumen_id}` — ⚠ sukses palsu |
| Tanggal bukan ISO / ValueError | 400 `VALIDATION_ERROR` | rollback | pesan `safe_error` |
| Nilai melebihi panjang kolom (mis. `tujuan` > 50, `status_kirim` > 1 karakter) | 500 `INTERNAL_ERROR` (create/update dokumen) | rollback | `safe_error(e)` |
| Field wajib Pydantic hilang / tipe salah | 422 (FastAPI) | – | detail validasi FastAPI |
| User all-access create (branch `None`) | 422 dari api-python (`branch_code` bukan str) | – | lihat catatan #1 |
| Hapus jenis yang dipakai | 400 `VALIDATION_ERROR` "Jenis dokumen digunakan oleh N dokumen" | tidak berubah | – |
| Hapus jenis aman | 200 `{type_id}` | DELETE jenisdokumen | – |
| DB tidak siap | 503 `DB_UNAVAILABLE` | – | – |
| `MENU_DENIED` / `BRANCH_DENIED` | 403 (BFF) | – | – |

<a id="cell-b7"></a>
### Cell B7 · Query baca (list/detail/laporan)

> 🧭 Tahap: Referensi · Dari: [A5](#cell-a5), [A7](#cell-a7)

```sql
-- B7.a  list_document_types  service.py:131-143 (+ COUNT :145-148); search = LOWER(kode|nama) LIKE (search tidak pernah sampai dari BFF)
SELECT idjenisdokumen AS id_jenis_dokumen, kodejenisdokumen AS kode_jenis_dokumen, namajenisdokumen AS nama_jenis_dokumen
FROM personalia.jenisdokumen [WHERE LOWER(kodejenisdokumen) LIKE $1 OR LOWER(namajenisdokumen) LIKE $2]
ORDER BY idjenisdokumen LIMIT $n OFFSET $m;

-- B7.b  list_incoming  :285-304  (conds: tipedokumen IS NULL OR != 'K'; search di nomor|pengirim|perihal; jenis; tanggaldokumen range; branchcode)
SELECT d.dokumenid, d.nomor, dm.pengirim, d.perihal, CAST(d.tanggaldokumen AS VARCHAR) AS tanggal_dokumen,
       CAST(dm.tanggalterima AS VARCHAR) AS tanggal_terima, jd.namajenisdokumen, d.branchcode
FROM personalia.dokumen d
LEFT JOIN personalia.dokumenmasuk dm ON d.dokumenid = dm.dokumenid
LEFT JOIN personalia.jenisdokumen jd ON d.idjenisdokumen = jd.idjenisdokumen
WHERE … ORDER BY d.tanggaldokumen DESC, d.dokumenid DESC LIMIT $n OFFSET $m;

-- B7.c  list_outgoing :530-554 (cond awal d.tipedokumen = 'K'; join dokumenkeluar, jenisdokumen, workunit)
-- B7.d  get_incoming_detail :343-379 + disposisi (ORDER BY disposisiid);  get_outgoing_detail :597-621
-- B7.e  lookup_work_units :222-230
SELECT workunitid AS work_unit_id, description FROM personalia.workunit WHERE status='A' ORDER BY workunitid;
```

Laporan (report-api `generalaffair/document/service.py`, hanya SELECT):

```sql
-- B7.f  incoming_document_rows :37-55  (filter dm.tanggalterima >= $1 AND < $2+1hari; [jenis]; [branchcode])
SELECT d.nomor, jd.namajenisdokumen AS nama_jenis_dokumen, dm.pengirim, d.perihal,
       CAST(d.tanggaldokumen AS VARCHAR) AS tanggal_dokumen, CAST(dm.tanggalterima AS VARCHAR) AS tanggal_terima,
       d.keterangan, d.branchcode
FROM personalia.dokumenmasuk dm
JOIN personalia.dokumen d ON dm.dokumenid = d.dokumenid
JOIN personalia.jenisdokumen jd ON d.idjenisdokumen = jd.idjenisdokumen
WHERE … ORDER BY dm.tanggalterima DESC, d.dokumenid DESC;
-- B7.g  outgoing_document_rows :84-103  (filter d.tipedokumen='K' AND d.tanggaldokumen range; JOIN dokumenkeluar, jenisdokumen)
```

⚠ List dokumen masuk memfilter tanggal berdasarkan `tanggaldokumen`, sedangkan laporan dokumen masuk berdasarkan `tanggalterima`. Laporan memakai `JOIN jenisdokumen` (inner) sehingga dokumen dengan `idjenisdokumen` yatim/NULL hilang dari laporan tetapi muncul di list (LEFT JOIN).

---

## Matriks skenario → data terbentuk

| Skenario | `id_gen` | `custom_idgen` | `dokumen` | `dokumenmasuk` | `dokumenkeluar` | `disposisi` | `jenisdokumen` |
|---|---|---|---|---|---|---|---|
| Create jenis (baris `id_gen` ada) | U 1 | – | – | – | – | – | I 1 |
| Create jenis (baris `id_gen` belum ada) | I 1 | – | – | – | – | – | I 1 |
| Create masuk, 0 disposisi | U/I 1 (`DOKUMEN`) | U/I 1 (`DOKUMENMASUK`) | I 1 (`tipedokumen NULL`) | I 1 | – | – | – |
| Create masuk, N disposisi | U/I 1 `DOKUMEN` + U/I 1 `DISPOSISI` (diupdate N kali) | U/I 1 | I 1 | I 1 | – | I N | – |
| Create keluar | U/I 1 (`DOKUMEN`) | U/I 1 (`DOKUMENKELUAR`) | I 1 (`'K'`) | – | I 1 | – | – |
| Update masuk, M disposisi baru | U/I (`DISPOSISI`) M kali | – | U 1 | U 1 | – | D semua lama + I M | – |
| Update keluar | – | – | U 1 | – | U 1 | – | – |
| Update jenis | – | – | – | – | – | – | U 1 |
| Hapus jenis (tidak dipakai) | – | – | – | – | – | – | D 1 |
| Hapus jenis (dipakai ≥1 dokumen) | – | – | – | – | – | – | tidak berubah (400) |
| Hapus dokumen masuk/keluar | tidak ada endpoint (405) | – | – | – | – | – | – |

## Keterlacakan

| Langkah | Cell | File:baris | SQL label |
|---|---|---|---|
| Guard route & gating tombol | A1 | `routes.ts:23-116`, `DokumenMasukListView.vue:182-258` | – |
| Submit form masuk | A4 | `DokumenMasukFormView.vue:105-155` | – |
| BFF create masuk | B1 | `document.py:168-183` | – |
| Skema input | B2 | `document/schema.py:62-86,121-146` | – |
| Router + scope | B3 | `document/router.py:315-340`, `scope_guard.py:96-107` | B3.a |
| Alokasi `dokumenid`/`disposisiid` | B5.1 | `service.py:72-94` | B5.1a–d |
| Nomor register | B5.2 | `service.py:52-69,97-113` | B5.2a–c |
| INSERT dokumen | B5.3 | `service.py:415-422,654-661` | B5.3a,b |
| UPDATE dokumen | B5.3 | `service.py:451-458,679-686` | B5.3c |
| INSERT/UPDATE masuk | B5.4 | `service.py:424-431,460-467` | B5.4a,b |
| INSERT/UPDATE keluar | B5.4 | `service.py:663-670,688-695` | B5.4c,d |
| DELETE+INSERT disposisi | B5.5 | `service.py:433-442,469-480` | B5.5a,b |
| CRUD jenis dokumen | B5.6 | `service.py:171-216` | B5.6a–c |
| Laporan | B7 | `report-api/.../document/service.py:18-110` | B7.f,g |

<a id="catatan-review"></a>
## Catatan review

Fakta dari kode; **belum** diuji E2E. Skema dicek read-only di `mziss_laz_dev`.

| # | Temuan | Bukti |
|---|---|---|
| 1 | ⚠ **Create dokumen oleh user `branch_access='all'` kemungkinan besar gagal 422.** BFF memakai `_resolve_branch(request, None)` lokal yang mengembalikan `None` untuk all-access, lalu `body["branch_code"] = None`; model `CreateIncomingBody.branch_code: str = '001'` tidak menerima `None` secara eksplisit. (Berbeda dengan modul stationery yang memakai `session_ctx.resolve_branch` dengan fallback primary/'001'.) | `document.py:22-41,176-181,260-265`; `schema.py:73,132` |
| 2 | ⚠ **Form edit tidak memuat jenis dokumen.** FE membaca `res.id_jenis_dokumen` dari detail, tetapi `IncomingDocumentDetail`/`OutgoingDocumentDetail` dan SELECT detail tidak mengembalikan `idjenisdokumen`. Akibatnya `SearchSelect` kosong dan menyimpan tanpa memilih ulang gagal validasi "Jenis dokumen wajib dipilih". | `DokumenMasukFormView.vue:87-97`, `DokumenKeluarFormView.vue:96-105`; `schema.py:47-59,104-118`; `service.py:343-362,597-618` |
| 3 | ⚠ **Tombol Hapus dokumen masuk/keluar tidak punya endpoint** (BFF & api-python hanya GET/POST/PUT). | `DokumenMasukListView.vue:113-126`, `DokumenKeluarListView.vue:110-123`; `document.py:123-286` |
| 4 | ⚠ **Nomor register dapat kembar.** Pencacah per jenis (`{jenis}-{branch}` / `{jenis}-{branch}-{tahun}`), tetapi format nomor tidak memuat jenis: dua jenis berbeda menghasilkan nomor identik (mis. `00001/MAI/XII/2026`, atau `MAI.HRD/00001/2026`). Tidak ada unique index pada `dokumen.nomor` (hanya PK `dokumenid`). Pencacah masuk juga tidak di-reset per tahun/bulan, sedangkan nomor memuat bulan/tahun. | `service.py:411,650,97-113`; DDL `personalia.dokumen` |
| 5 | ⚠ **Tidak ada validasi panjang** (Pydantic tanpa `max_length`, FE tanpa `maxlength`): `tujuan` varchar(50), `pengirim` varchar(50), `keterangan` varchar(100), `statuskirim` varchar(**1**) — FE menyediakan input teks bebas "Status Kirim" saat edit. Nilai panjang → 500. | `schema.py`; DDL; `DokumenKeluarFormView.vue:306-313` |
| 6 | ⚠ **BFF tidak meneruskan `search` Jenis Dokumen** (hanya `page`,`page_size`), sehingga kotak cari di `JenisDokumenView` tidak berfungsi walau api-python mendukungnya. Opsi jenis di form dibatasi `page_size=100`. | `document.py:46-58`; `JenisDokumenView.vue:62-64` |
| 7 | ⚠ **Jenis Dokumen**: tanpa cek duplikat kode/nama, `update` tidak mengecek keberadaan id (sukses palsu) dan tanpa transaksi; `delete` = cek-lalu-hapus tanpa lock (race dengan create dokumen). Pengguna yang tidak memegang menu Jenis Dokumen tidak bisa memuat opsi jenis di form dokumen (403 ditelan). | `service.py:197-216`; `document.py:46-58` |
| 8 | ⚠ **Pencacah awal tanpa lock efektif**: baris `id_gen` `DOKUMEN`/`DISPOSISI`/`JENISDOKUMEN` belum ada di dev; `SELECT … FOR UPDATE` pada baris yang belum ada tidak mengunci, dua create paralel pertama bisa menghitung `MAX+1` yang sama (salah satu gagal di PK `id_gen`/`dokumen`). Bila baris ada tetapi `last_id` < `MAX(pk)` (data legacy), PK dapat bentrok. | `service.py:72-86`; query `id_gen` dev (0 baris untuk 3 kode) |
| 9 | ⚠ `update_incoming/outgoing` tanpa cek `rowcount` + disposisi di-hapus & dibuat ulang (ID berubah); `statuskirim` ditimpa menjadi NULL bila FE mengirim kosong. `tipedokumen` legacy `'M'` vs baru `NULL` (tidak konsisten). | `service.py:447-482,675-697`; data dev: `M`=13.008, `K`=18.911 |
| 10 | ⚠ Tanggal list (`tanggaldokumen`) vs laporan masuk (`tanggalterima`) berbeda dasar; laporan memakai INNER JOIN jenis. `year` nomor keluar memakai jam server (`datetime.now()`), bukan `tanggal_dokumen`. | `service.py:268-274,649`; `report-api/.../service.py:27,50` |
| 11 | ⚠ BFF `document.py` tidak mencatat `isf_auth.audit_log` untuk mutasi (berbeda dengan Hubungan Eksternal & Stationery); jejak hanya kolom `userinput`/`userubah`/`tanggal*`. | `document.py` (tidak ada `audit.log`) |
