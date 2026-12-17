# TSD Finance — Upload Penghimpunan (batch · jalur terpisah dari submission · kode transaksi `SDMULTI`)

| Item | Nilai |
|---|---|
| Dokumen | TSD Finance · Upload Penghimpunan (Excel multi-bank → batch → posting per baris) |
| Fungsi | Parse file Excel mutasi bank → simpan *draft batch* (`authstatus='P'`) → supervisor approve → background task memposting tiap baris menjadi transaksi + jurnal |
| Portal | Zakat |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `finance.upload.collection` (upload / parse / template) · `finance.upload.collection.approve` (daftar, detail, approve) |
| `entity_type` | **Tidak memakai otorisasi submission** pada jalur batch. Status = `batchupload.authstatus` ∈ `P`/`Q`/`A`/`F`. (FE memang mengirim `entity_type='upload_penghimpunan'` — lihat ⚠1 & ⚠2) |
| Kode transaksi | Kode yang ditulis ke `transaction.transaction.transactioncode` = **`SDMULTI`** (`commit.py:280`). ⚠ README §1 menulis `SD001`; di mapping limit otorisasi entity ini bernama `SDULBA` (`monitoring/authorization/service.py:436`) |
| File acuan FE | `web-vue/src/modules/finance/views/upload/collection/{UploadCollectionView,UploadCollectionListView,UploadCollectionDetailView}.vue`, `modules/finance/routes.ts:309-327`, `modules/finance/menu.ts:90-91` |
| File acuan BFF | `bff-api/app/modules/finance/upload.py:15-127` (`upload_collection_router`), `bff-api/app/services/upload.py` (`read_upload`) |
| File acuan api-python | `api-python/app/modules/finance/upload/collection/{router,service,schema}.py`; `transaction/_shared/{parse,repository,commit,template}.py`; sweeper di `app/main.py:120-140` |

Upload Penghimpunan memasukkan banyak mutasi bank sekaligus. Satu baris Excel = satu rekening bank + tanggal + keterangan + 14 kolom
nominal per produk (Zakat Profesi, Zakat Maal, … Fidyah). Tahap **parse** hanya memvalidasi dan menampilkan *preview* (tanpa tulis DB).
Tahap **draft** menyimpan baris yang tidak `invalid` ke `transaction.batchupload` + `batchuploaditem` (status `P`).
Tahap **approve** (maker ≠ checker) mengklaim batch `P/F → Q` lalu **BackgroundTask** `approve_batch_background` memposting setiap baris
dalam satu transaksi DB **per baris**: header `transaction`, item kredit per produk, item debit bank, saldo `financialaccount`, `fund.donortotalfund`, jurnal, riwayat.
Akhir proses → `authstatus='A'`; error → `'F'`; macet → sweeper S15 menandai `'F'`. Mesin otorisasi umum ([00-authorization.md](00-authorization.md)) **tidak** dilewati-sebagian: jalur ini tidak menulis `otorisasi.submission`, hanya `otorisasi.batch_processing` (pelacak heartbeat).

> ⚠ **Temuan utama (detail di [Catatan review](#catatan-review)):** URL yang dipanggil FE (`/api/finance/upload/collection/fund-collection/*`, `/api/transaction/upload/fund-collection/*`) **tidak sama** dengan route BFF (`/api/finance/upload/fund-collection/*`), dan tombol "Submit untuk Otorisasi" di FE membuat submission `upload_penghimpunan` (tanpa dispatcher) — bukan memanggil `/draft`. Dokumen ini menjelaskan jalur backend **sebagaimana tertulis di kode** dan menandai ketidaksesuaian FE ↔ BE.

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        F1["UploadCollectionView<br/>pilih file → Parse → preview"]
        F2["UploadCollectionListView<br/>daftar batch (P/Q/A/F)"]
        F3["UploadCollectionDetailView<br/>detail + tombol Otorisasi"]
    end
    subgraph BFF["BFF · bff-api (upload.py)"]
        B1["POST /api/finance/upload/fund-collection/parse<br/>require_menu(collection, view) + read_upload"]
        B2["POST .../draft<br/>require_menu(collection) → upload_user = session.user_id"]
        B3["GET .../batches, .../batches/{id}<br/>require_menu(collection.approve) + branch_scope"]
        B4["POST .../batches/{id}/approve<br/>require_menu(collection.approve, edit)"]
    end
    subgraph API["api-python · upload/collection + transaction/_shared"]
        P1["parse_file_async → _validate_row<br/>[Cell B3]"]
        D1["save_draft → insert_batch + insert_batch_items<br/>[Cell B4]"]
        A1["approve_endpoint: cek maker≠checker<br/>claim_batch_processing P/F→Q [Cell B5]"]
        A2["approve_batch_background → approve_batch<br/>loop item: _commit_item [Cell B6]"]
        A3["finalisasi A / set_batch_failed F [Cell B7]"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        T1[("transaction.batchupload<br/>batchuploaditem")]
        T2[("otorisasi.batch_processing")]
        T3[("transaction.transaction / transactionitem /<br/>accounttransactionitem / financialaccount /<br/>journalblock / journal / journalitem /<br/>transhistoryofchanges · fund.donortotalfund")]
    end
    F1 --> B1 --> P1
    F1 -. "⚠ tidak memanggil /draft" .-> B2
    B2 --> D1 --> T1
    F2 --> B3 --> T1
    F3 --> B4 --> A1
    A1 --> T1
    A1 --> T2
    A1 -. "BackgroundTask (sesudah respons PROCESSING)" .-> A2
    A2 --> T3
    A2 --> T1
    A2 --> A3
    A3 --> T1
    A3 --> T2
```

| Fase | Layar | Data yang terbentuk |
|---|---|---|
| ① Parse | Pilih file → *Parse File* | Tidak ada tulisan DB (hanya SELECT pembanding) |
| ② Draft | (API `/draft`, ⚠ tidak dipanggil FE) | `batchupload` 1 baris `P`, `batchuploaditem` N baris |
| ③ Approve | Detail batch → *Otorisasi Batch* | `batchupload.authstatus Q`; `otorisasi.batch_processing` 1 baris |
| ④ Posting (background) | Daftar batch auto-refresh 5 dtk selama ada `Q` | Per baris: transaksi + jurnal + saldo; akhir `A` atau `F` |

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | [A2](#cell-a2) |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | [A3](#cell-a3) |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | [A4](#cell-a4) |
| [A4](#cell-a4) | Parse & ajukan | FE | A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Daftar, detail, approve | FE | A1 | [B1](#cell-b1) |
| [B1](#cell-b1) | BFF route | BE | A4/A5 | [B2](#cell-b2) |
| [B2](#cell-b2) | Model input | BE | B1 | [B3](#cell-b3) |
| [B3](#cell-b3) | Parse & validasi baris | PARSE | B2 | [B4](#cell-b4) |
| [B4](#cell-b4) | Simpan draft batch | SIMPAN | B3 | [B5](#cell-b5) |
| [B5](#cell-b5) | Approve: cek & klaim | APPROVE | B4 | [B6](#cell-b6) |
| [B6](#cell-b6) · B6.0–B6.9 | Posting per baris | DISPATCH | B5 | [B7](#cell-b7) |
| [B7](#cell-b7) | Finalisasi, heartbeat, sweeper | DISPATCH/HASIL | B6 | [B8](#cell-b8) |
| [B8](#cell-b8) | Hasil & error | HASIL | B3–B7 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Path | Route name | `meta.menu_key` | View |
|---|---|---|---|
| `/finance/upload/collection` | `finance-upload-collection` | `finance.upload.collection` | `UploadCollectionView.vue` |
| `/finance/upload/collection/list` | `finance-upload-collection-list` | `finance.upload.collection.approve` | `UploadCollectionListView.vue` |
| `/finance/upload/collection/:id` | `finance-upload-collection-detail` | `finance.upload.collection.approve` | `UploadCollectionDetailView.vue` |

Rujukan: `web-vue/src/modules/finance/routes.ts:309-327`; key terdaftar di `shared/constants/menu-keys.ts:49-50`; item sidebar "Upload Penghimpunan" dan "Otorisasi Upload" di `modules/finance/menu.ts:90-91`.

```python
# guard router (app/router/guards.ts) — menu_key harus ada di auth.menus
if route.meta.menu_key not in auth.menus: tolak → "Access Denied"
# di dalam view
if view == DetailView:
    canApprove = detail.authstatus == 'P' and auth.hasMenu('finance.upload.collection.approve')   # v-if tombol "Otorisasi Batch"
```

| Aksi | Syarat FE | Syarat BFF (otoritatif) |
|---|---|---|
| Parse / template | menu `finance.upload.collection` | `view` (parse) / default by method GET = `view` (template) |
| Simpan draft | – (tidak ada tombol, ⚠3) | `tambah` (POST) pada `finance.upload.collection` |
| Daftar / detail | menu `…collection.approve` | GET = `view` pada `…collection.approve` |
| Approve | `canApprove` (status `P` + hasMenu) | `edit` pada `…collection.approve` |

> Catatan: `hasMenu()` hanya mengecek **keberadaan** menu (`auth.store.ts:55`), bukan aksi `edit`; penegak sebenarnya adalah BFF (`require_menu(..., action='edit')`).

---

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

**`UploadCollectionView.vue`** — judul "Upload Penghimpunan Multi-Bank". Fase UI (`phase`): `idle` → `preview` → `submitted`.

| Elemen | v-model / state | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| Pilih file | `selectedFile` (`ref<File>`) | file `.xls,.xlsx` | ya (tombol Parse disabled bila kosong) | atribut `accept=".xls,.xlsx"` saja | `<input type="file">` native |
| Tombol Template | – | – | – | – | `Button` (`downloadTemplate`) |
| Tombol Parse File | `loading` | – | – | `:disabled="!selectedFile || loading"` | `Button` |
| Tabel preview | `rows: ParsedRow[]` | 22 kolom (no, rekening, tanggal, keterangan, ref, total, 14 produk, status, pesan) | – | baris `invalid` diberi `opacity-50`; tanggal ditampilkan `dmy(row.tanggal)` | tabel HTML |
| Ringkasan | `validRows`, `invalidCount`, `totalAmount` | computed | – | `validRows = status !== 'invalid'` (**warning ikut dihitung**); `totalAmount = Σ total_kredit` | – |
| Tombol Submit untuk Otorisasi | `canSave = validRows.length > 0` | – | – | disabled bila tidak ada baris non-invalid | `Button` |

**`UploadCollectionListView.vue`** — filter `begin` (default tanggal 1 bulan ini), `end` (hari ini) via `DateField`, `statusFilter` via `Select` (opsi hanya "Semua / Pending(P) / Approved(A)"). Tombol "Tampilkan" (tidak auto-load, sesuai aturan laporan). Baris diklik → detail. Chip status: `A` Approved, `Q` Diproses (titik pulsa), `F` Gagal, selain itu Pending.

**`UploadCollectionDetailView.vue`** — kartu header (filename, tgl upload `dmy()`, uploader, cabang, total record, total amount, status, diotorisasi oleh), tombol *Otorisasi Batch* + modal konfirmasi, tabel item (No, Rekening, Tanggal, Keterangan, Ref, Total, Status valid/warning, No Transaksi).

> Tidak ada paginasi pada daftar batch (backend `LIMIT 500`, Cell B5-list di [A5](#cell-a5)). Aturan "paginator di atas tabel" tidak diterapkan — di luar cakupan TSD ini, dicatat di review.

---

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

Tidak ada GET lookup saat `mount` pada `UploadCollectionView`. Panggilan yang terjadi:

| Layar | Kapan | Endpoint yang dipanggil FE (apa adanya) | Endpoint BFF sebenarnya | Cocok? |
|---|---|---|---|---|
| Upload | klik *Template* | `GET /api/finance/upload/collection/fund-collection/template` (`UploadCollectionView.vue:70`) | `GET /api/finance/upload/fund-collection/template` (`upload.py:65`) | ⚠ **tidak** |
| Upload | klik *Parse File* | `POST /api/finance/upload/collection/fund-collection/parse` (`:83`) | `POST /api/finance/upload/fund-collection/parse` (`upload.py:28`) | ⚠ **tidak** |
| Daftar | klik *Tampilkan* & polling 5 dtk | `GET /api/transaction/upload/fund-collection/batches?begin&end&status` (`ListView.vue:78`) | `GET /api/finance/upload/fund-collection/batches` (`upload.py:80`) | ⚠ **tidak** |
| Detail | `onMounted` | `GET /api/transaction/upload/fund-collection/batches/{id}` (`DetailView.vue:63`) | `GET /api/finance/upload/fund-collection/batches/{id}` (`upload.py:100`) | ⚠ **tidak** |
| Detail | konfirmasi approve | `POST /api/transaction/upload/fund-collection/batches/{id}/approve` (`:76`) | `POST /api/finance/upload/fund-collection/batches/{id}/approve` (`upload.py:112`) | ⚠ **tidak** |

> Saya mencari ke seluruh `bff-api/app` dan `web-vue/src/shared/api/client.ts`: tidak ada router `/api/transaction/...` untuk upload, tidak ada router `/api/finance/upload/collection/...`, dan `client.ts` hanya menyusun `${BASE_URL}${path}` (tanpa rewrite). Dari pembacaan kode, request FE di atas akan 404 di BFF. Belum diuji di runtime (DILARANG menjalankan endpoint tulis; GET tidak dicoba). Verifikasi manual direkomendasikan.

---

<a id="cell-a4"></a>
### Cell A4 · Parse & ajukan

> 🧭 Tahap: FE · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def parseFile():                               # UploadCollectionView.vue:76
    if not selectedFile: return
    loading = True; errorMsg = None
    try:
        form = FormData(); form.append('file', selectedFile)
        result = api.upload('/api/finance/upload/collection/fund-collection/parse', form)   # ⚠ lihat A3
        rows = result.rows; phase = 'preview'
    except e: errorMsg = e.message                # tampil via <Alert>; TIDAK ada toast
    finally: loading = False

def submitUntukOtorisasi():                    # :93
    if len(validRows) == 0: return
    loading = True
    try:
        r = api.post('/api/finance/monitoring/authorization/submission/', {...})  # ← bukan /draft
        submissionId, submissionStatus = r.id, r.status
        phase = 'submitted'; toast.success('Upload disubmit untuk otorisasi')
    except e: errorMsg = e.message; toast.error('Gagal mengirim submission')
    finally: loading = False
```

Payload yang **benar-benar dikirim** tombol "Submit untuk Otorisasi" (`UploadCollectionView.vue:98-112`):

```json
{
  "entity_type": "upload_penghimpunan",
  "module": "keuangan",
  "payload": {
    "filename": "mutasi-bank-juni.xlsx",
    "total_rows": 12,
    "valid_rows": 11,
    "invalid_rows": 1,
    "total_amount": 5750000,
    "rows": [
      {
        "row_no": 3, "no_rekening": "1234567890", "tanggal": "2026-06-01",
        "keterangan": "Transfer DARI Budi", "no_ref": "REF-001", "total_kredit": 500000,
        "zakat_profesi": 300000, "zakat_maal": 200000, "zakat_fitrah": 0, "zakat_perusahaan": 0,
        "infaq": 0, "infaq_terikat": 0, "dpu": 0, "anak_yatim": 0, "anak_asuh": 0,
        "titipan_wakaf": 0, "titipan_qurban": 0, "qurban": 0, "non_halal": 0, "fidyah": 0,
        "status": "valid", "pesan": ""
      }
    ]
  }
}
```

Efek di BE: lihat [B1](#cell-b1) (route `POST /monitoring/authorization/submission/`) → submission `DRAFT` untuk `entity_type='upload_penghimpunan'`.
**Tidak ada dispatcher terdaftar** untuk `upload_penghimpunan` (`monitoring/authorization/service.py:26-92`: daftar `register_dispatcher` tidak memuat entity ini); bila submission ini kelak disetujui, cabang `if dispatcher:` tidak terpenuhi → status langsung `AUTHORIZED` **tanpa posting** (`service.py:245-248`). Jalur batch (`/draft` → `/approve`) tidak pernah dipanggil dari FE ini.

Penanganan error FE: pesan `e.message` dari `apiError` (kode `UNAUTHORIZED` → login; `MENU_DENIED`/`403`, `413 PAYLOAD_TOO_LARGE`, `415 UNSUPPORTED_MEDIA_TYPE`, `422 VALIDATION_ERROR` ditampilkan sebagai teks `Alert`; tidak ada pemetaan field-level).

> Output: tidak ada perubahan DB pada `parseFile`. `submitUntukOtorisasi` → 1 baris `otorisasi.submission` (dirinci di 00-authorization).

---

<a id="cell-a5"></a>
### Cell A5 · Daftar, detail, approve

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1)

```python
# ListView.vue
def load():                                     # :71, dipanggil tombol Tampilkan
    loading = True
    try: batches = api.get('/api/transaction/upload/fund-collection/batches?begin&end[&status]')   # ⚠ A3
    except e: errorMsg = e.message
    finally: loading = False
if any(b.authstatus == 'Q' for b in batches):   # watch(hasProcessingBatch)
    setInterval(load, 5000)                      # auto-refresh; dihentikan saat tidak ada 'Q' / onUnmounted

# DetailView.vue
def confirmApprove():                           # :72
    approving = True; approveError = None
    try:
        api.post('/api/transaction/upload/fund-collection/batches/{id}/approve', {})
        toast.success('Batch berhasil diotorisasi')   # ⚠ respons sebenarnya hanya "PROCESSING"
        detail = api.get('.../batches/{id}'); showConfirm = False
    except e: approveError = e.message            # tampil di dalam modal; tidak ada toast.error
    finally: approving = False
```

| Perilaku | Fakta dari kode |
|---|---|
| Hapus batch | **Tidak ada** endpoint/FE untuk menghapus batch penghimpunan |
| Revisi / ulang batch gagal `F` | Router mengizinkan `F → Q` (`repository.py:159`), tetapi tombol hanya muncul bila `authstatus === 'P'` (`DetailView.vue:52-56`) ⚠4 |
| Label status detail | `A` → "Approved", selain itu "Pending" (Q/F tampil "Pending") (`DetailView.vue:119-124`) |
| Filter status daftar | Hanya `P`/`A` (backend menolak nilai lain secara diam-diam, `repository.py:95`) |
| Export / cetak | Hanya unduh template |

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: BE · Dari: [A4](#cell-a4)/[A5](#cell-a5) · Lanjut: [B2](#cell-b2)

Semua di `bff-api/app/modules/finance/upload.py`, prefix `/api/finance`. `require_menu(key, action)` — bila `action=None` diturunkan dari method (GET→view, POST→tambah, PUT→edit, DELETE→hapus) (`bff-api/app/services/auth.py:359-386`).

| Method + path BFF | `require_menu` | Cabang / field yang di-inject BFF | Target api-python | Baris |
|---|---|---|---|---|
| `POST /upload/fund-collection/parse` | `finance.upload.collection`, `view` | form `branch_code` = `''` bila `branch_access='all'`, selain itu `primary_branch`; file dibaca via `read_upload` | `POST /api/finance/upload/fund-collection/parse` | 28-43 |
| `POST /upload/fund-collection/draft` | `finance.upload.collection` (→ `tambah`) | form `branch_code` (idem), `upload_user` = `session.user_id` | `POST .../draft` | 46-62 |
| `GET /upload/fund-collection/template` | `finance.upload.collection` (→ `view`) | – | `GET .../template` (BFF membungkus ulang `Content-Disposition: template-upload-penghimpunan.xlsx`) | 65-77 |
| `GET /upload/fund-collection/batches` | `finance.upload.collection.approve` (→ `view`) | query `scope_branch` dari `branch_scope(request)`; `begin`/`end`/`status` diteruskan; klien **tidak bisa** menimpa `scope_branch` (tes `test_m3_upload_batches_scope.py`) | `GET .../batches` | 80-97 |
| `GET /upload/fund-collection/batches/{batch_id}` | `…approve` (→ `view`) | `scope_branch` | `GET .../batches/{id}` | 100-109 |
| `POST /upload/fund-collection/batches/{batch_id}/approve` | `…approve`, **`edit`** | body JSON `{authorized_user: session.user_id, branch_code: <idem>, inputer: session.user_id}`; query `scope_branch` | `POST .../batches/{id}/approve` (timeout 60 dtk) | 112-127 |

`read_upload` (`bff-api/app/services/upload.py:86-129`) — urutan cek, semua melempar `AppHTTPError`:

```python
ext = ekstensi(file.filename)
if ext not in {'xlsx','xls'}:                       tolak(415, 'UNSUPPORTED_MEDIA_TYPE', 'Format file tidak didukung. Hanya .xls, .xlsx yang diterima.')
if mime tidak di _MIME_BY_EXT[ext]:                 tolak(415, ...)      # octet-stream/kosong diterima
if file.size > settings.upload_max_bytes:           tolak(413, 'PAYLOAD_TOO_LARGE', 'Ukuran file melebihi batas N MB.')
baca bertahap 64 KB; bila total > limit:            tolak(413, ...)
if buffer kosong:                                   tolak(422, 'VALIDATION_ERROR', 'File kosong.')
if magic bytes != (PK\x03\x04 untuk xlsx | D0CF11E0A1B11AE1 untuk xls): tolak(415, ...)
```

> ⚠ Pada user `branch_access='all'`, `_branch_for_session` mengembalikan `''` — string kosong ini ikut disimpan sebagai `batchupload.branchcode` dan dikirim sebagai `branch_code` saat approve (lihat ⚠5).
> ⚠ `_branch_for_session` didefinisikan dua kali di file yang sama (`upload.py:22` dan `:135`) dengan isi identik.

---

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: PARSE/SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

Endpoint api-python (`upload/collection/router.py`, prefix `/api/finance`):

| Endpoint | Input | Baris |
|---|---|---|
| `POST /upload/fund-collection/parse` | `file: UploadFile`, `branch_code: str=''` (**tidak dipakai** di logika parse) | 37-54 |
| `POST /upload/fund-collection/draft` | `file`, `branch_code: str=''`, `upload_user: str=''` | 57-72 |
| `GET /upload/fund-collection/batches` | `begin`, `end`, `status` (opsional), `scope_branch` | 85-93 |
| `GET /upload/fund-collection/batches/{batch_id}` | `batch_id:int`, `scope_branch` | 96-104 |
| `POST /upload/fund-collection/batches/{batch_id}/approve` | `ApproveRequest` + `scope_branch` | 107-138 |

`ApproveRequest` (`router.py:31-34`): `authorized_user: str` (wajib), `branch_code: str` (wajib), `inputer: str` (wajib).

`ParsedRow` (`schema.py:29-58`):

| Field | Tipe | Wajib | Catatan |
|---|---|---|---|
| `row_no` | int | ya | nomor baris Excel (xlsx: mulai 2; xls: `r+1`) |
| `no_rekening` | str | ya | `bankaccountno` bank |
| `tanggal` | str | ya | ISO `YYYY-MM-DD`; `''` bila format salah |
| `keterangan`, `no_ref` | str | ya | – |
| `total_kredit` | float | ya | > 0 (baris ≤ 0 dibuang) |
| `zakat_profesi`, `zakat_maal`, `zakat_fitrah`, `zakat_perusahaan`, `infaq`, `infaq_terikat`, `dpu`, `anak_yatim`, `anak_asuh`, `titipan_wakaf`, `titipan_qurban`, `qurban`, `non_halal`, `fidyah` | float | ya | 14 produk |
| `status` | str | ya | `valid` / `warning` / `invalid` |
| `pesan` | str | ya | pesan digabung `'; '` |

Konstanta pemetaan produk (`schema.py:5-26`): `PRODUCT_ID_MAP` (ZakatProfesi=518, ZakatMaal=5, ZakatFitrah=141, ZakatPerusahaan=575, Infaq=95, InfaqTerikat=572, DPU=145, AnakYatim=143, AnakAsuh=142, TitipanWakaf=12, TitipanQurban=574, Qurban=144, NonHalal=516, Fidyah=569) dan `FUND_ENTITY_MAP` (`Z→1, T→2, I→2, W→3, A→4, N→5`). ID produk **di-hardcode** (⚠6).

Template kolom (`_shared/template.py:7-12`): `NoRekening, Tanggal (DD/MM/YYYY), Keterangan, NoRef, TotalKredit` + 14 kolom produk — urutan kolom ini = indeks `col(0..18)` di parser.

---

<a id="cell-b3"></a>
### Cell B3 · Parse & validasi baris

> 🧭 Tahap: PARSE · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4) (jalur draft) / kembali ke FE sebagai preview

```python
# service.parse_upload  (upload/collection/service.py:9)
known_accounts = sql("B3.a")                     # set bankaccountno
seen_refs      = sql("B3.b")                     # set (referenceno, 'YYYY-MM-DD', float(amount)) dari SEMUA batchuploaditem
rows = await asyncio.to_thread(parse_file, filename, data, known_accounts, seen_refs)   # _shared/parse.py:164

# router.parse_endpoint
if ext(filename) not in ('xls','xlsx'):  tolak(422, 'INVALID_FORMAT', 'Hanya file .xls dan .xlsx yang diterima')
try:    rows = parse_upload(...)
except: tolak(400, 'PARSE_ERROR', safe_error(exc))
return ok({'rows': [...], 'filename': filename})
```

```sql
-- B3.a  rekening bank dikenal  (_shared/repository.py:8)
SELECT bankaccountno FROM transaction.cashaccount WHERE bankaccountno IS NOT NULL;

-- B3.b  referensi yang sudah pernah di-upload  (_shared/repository.py:16)
SELECT referenceno, to_char(transactiondate, 'YYYY-MM-DD') AS tdate, amount
FROM transaction.batchuploaditem
WHERE referenceno IS NOT NULL;
```

**Iterasi baris** (`parse.py`):

```python
# xlsx (parse_xlsx:102): openpyxl read_only, data_only=True, mulai min_row=2
consecutive_empty = 0
for excel_row_no, cols in enumerate(rows_from(2), start=2):
    if cols[0] is None and cols[1] is None:         # kolom A dan B kosong
        consecutive_empty += 1
        if consecutive_empty >= 2: break            # 2 baris kosong berturut → berhenti
        continue
    consecutive_empty = 0
    parsed = _validate_row(excel_row_no, cols, known_accounts, seen_refs)
    if parsed is not None: rows.append(parsed)
# xls (parse_xls:124): xlrd, lewati baris 0; sel tanggal float → xldate_as_tuple → 'DD/MM/YYYY'; no_baris = r+1
```

**`_validate_row`** (`parse.py:35-99`):

```python
total_kredit = _to_float(col(4))          # buang ',' ; gagal konversi → 0.0
if total_kredit <= 0: return None         # baris DILEWATI diam-diam (tidak muncul di preview)

status = 'valid'; msgs = []
tanggal_iso = _parse_date_dmy(col(1))     # regex ^(\d{1,2})/(\d{1,2})/(\d{4})$ + datetime(y,m,d)
if tanggal_iso is None:                    status = 'invalid'; msgs += 'Format tanggal tidak valid'
if no_rekening not in known_accounts:      status = 'invalid'; msgs += 'Nomor rekening tidak terdaftar'
if abs(sum(14 produk) - total_kredit) > 0.01:
    if status == 'valid': status = 'warning'
    msgs += 'Total detail tidak sesuai nominal'
ref_key = (no_ref, tanggal_iso or '', total_kredit)
if ref_key in seen_refs:
    if status == 'valid': status = 'warning'
    msgs += 'Sudah pernah di-upload'
else:
    seen_refs.add(ref_key)                 # duplikat DALAM file ikut terdeteksi (kemunculan ke-2 dst)
pesan = '; '.join(msgs)
```

| Aturan | Pesan asli | Status | Diblok di approve? |
|---|---|---|---|
| `TotalKredit ≤ 0` / kosong / teks | – (baris dibuang) | – | – |
| Tanggal bukan `D/M/YYYY` valid | `Format tanggal tidak valid` | `invalid` | tidak disimpan |
| Rekening tak ada di `cashaccount.bankaccountno` | `Nomor rekening tidak terdaftar` | `invalid` | tidak disimpan |
| Σ 14 produk ≠ Total (toleransi 0,01) | `Total detail tidak sesuai nominal` | `warning` | disimpan tapi `validationstatus='F'` → **dilewati saat posting** (Cell B6) |
| (ref, tanggal, total) sudah ada | `Sudah pernah di-upload` | `warning` | idem |

> Output: daftar `ParsedRow` (preview). **Tidak ada tulisan DB.** Peringatan penting untuk reviewer: nominal produk negatif tidak divalidasi; teks non-angka pada kolom nominal diubah menjadi 0 tanpa pesan (`_to_float`, `parse.py:12-18`).

---

<a id="cell-b4"></a>
### Cell B4 · Simpan draft batch

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5](#cell-b5)

Bukan submission otorisasi — langsung INSERT ke tabel batch. Rujuk [00-authorization.md#cell-b3](00-authorization.md#cell-b3) hanya sebagai pembanding: **tidak ada limit/level, tidak ada `otorisasi.submission`** pada jalur ini.

```python
# router.draft_endpoint (router.py:57) → service.save_draft (service.py:15)
rows = parse_upload(filename, data)                 # parse ULANG di server (seen_refs dibaca ulang)
saveable = [r for r in rows if r.status != 'invalid']
if not saveable:  raise ValueError('Tidak ada baris yang bisa disimpan (semua invalid)')   # → 400 DRAFT_ERROR
total_amount = Σ r.total_kredit for saveable
batch_id = insert_batch(filename, branch_code, upload_user, total_record=len(saveable), total_amount)   # B4.1
insert_batch_items(batch_id, saveable)                                                                   # B4.2  (satu per satu)
return {batch_id, total_valid, total_warning}
# exception ValueError → 400 DRAFT_ERROR ; exception lain → 500 SERVER_ERROR
```

<a id="cell-b4-1"></a>
#### Cell B4.1 · `transaction.batchupload`

```sql
-- B4.1a  (_shared/repository.py:37)
SELECT nextval('transaction.seq_batchupload');

-- B4.1b  (_shared/repository.py:40)  — conn = pool.acquire(), TANPA conn.transaction()
INSERT INTO transaction.batchupload
  (batchid, filename, branchcode, uploaduser, uploaddate,
   totalrecord, totalamount, batchuploadtype, authstatus)
VALUES ($1,$2,$3,$4,$5,$6,$7,'M','P');
```

| Kolom | Nilai | Asal |
|---|---|---|
| `batchid` | `nextval('transaction.seq_batchupload')` | sequence |
| `filename` | nama file | `file.filename` (default `'upload'`) |
| `branchcode` | `branch_code` | form BFF (`''` untuk akses `all`) |
| `uploaduser` | `upload_user` | form BFF = `session.user_id` |
| `uploaddate` | `datetime.now(timezone.utc)` | server (⚠ kolom `timestamp without time zone`; nilai tz-aware) |
| `totalrecord` | `len(saveable)` | termasuk baris `warning` |
| `totalamount` | `Σ total_kredit` saveable | termasuk `warning` |
| `batchuploadtype` | konstanta `'M'` | ⚠ sama dengan ZIS Multi Bank (lihat ⚠7) |
| `authstatus` | konstanta `'P'` | – |
| `accountno`, `transactionid`, `authorizeduser`, `description` | tidak diisi (NULL) | – |

<a id="cell-b4-2"></a>
#### Cell B4.2 · `transaction.batchuploaditem`

```python
for row in saveable:                                   # repository.py:54
    item_id = nextval('transaction.seq_batchuploaditem')
    INSERT batchuploaditem (...)                       # tiap baris = 1 statement, autocommit (tanpa transaksi pembungkus)
```

```sql
-- B4.2  (_shared/repository.py:59)
INSERT INTO transaction.batchuploaditem
 (batchitemid, batchid, transactiondate, amount, description,
  referenceno, bankaccountno, validationstatus,
  amountzakatprofesi, amountzakatmaal, amountzakatfitrah,
  amountzakatperusahaan, amountinfaq, amountinfaqterikat,
  amountdpu, amountanakyatim, amountanakasuh,
  amounttitipanwakaf, amounttitipanqurban,
  amountqurban, amountnonhalal, amountfidyah)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `batchitemid` | `nextval('transaction.seq_batchuploaditem')` | sequence |
| `batchid` | id header | B4.1 |
| `transactiondate` | `row['tanggal']` (string ISO) | ParsedRow.tanggal (⚠ bind string ke kolom timestamp; asyncpg butuh objek `datetime` — lihat ⚠8) |
| `amount` | `total_kredit` | ParsedRow |
| `description` | `keterangan` | ParsedRow |
| `referenceno` | `no_ref` | ParsedRow |
| `bankaccountno` | `no_rekening` | ParsedRow |
| `validationstatus` | `'T'` bila `status=='valid'`, selain itu `'F'` | **warning → `'F'`** |
| `amountzakatprofesi` … `amountfidyah` (14) | nilai produk | ParsedRow (`zakat_profesi`→`amountzakatprofesi`, `zakat_maal`→`amountzakatmaal`, `zakat_fitrah`→`amountzakatfitrah`, `zakat_perusahaan`→`amountzakatperusahaan`, `infaq`→`amountinfaq`, `infaq_terikat`→`amountinfaqterikat`, `dpu`→`amountdpu`, `anak_yatim`→`amountanakyatim`, `anak_asuh`→`amountanakasuh`, `titipan_wakaf`→`amounttitipanwakaf`, `titipan_qurban`→`amounttitipanqurban`, `qurban`→`amountqurban`, `non_halal`→`amountnonhalal`, `fidyah`→`amountfidyah`) |
| `authstatus`, `donorid`, `productid`, `transactionid`, `transactionno`, `accountno`, `authaction`, `donornamefromdesc`, `iscreatenewdonor` | tidak diisi (NULL) | diisi/dibaca saat posting (Cell B6.9) |

> Output: 1 baris `batchupload` (`P`) + N baris `batchuploaditem`. Karena B4.1 dan B4.2 tidak dibungkus satu transaksi, kegagalan di tengah B4.2 menyisakan batch `P` dengan item parsial (⚠9).
> Catatan DDL (dicek `\d` di DB dev): `batchupload` tidak memiliki kolom `authstatus` bawaan legacy — ditambah migrasi `infra/db/migrations/transaction/009_upload_penghimpunan.sql` (default `'P'`); `batchuploaditem` tidak punya FK/PK selain `batchuploaditem_pk` pada `batchitemid`.

---

<a id="cell-b5"></a>
### Cell B5 · Approve: cek & klaim

> 🧭 Tahap: APPROVE · Dari: [B4](#cell-b4) · Lanjut: [B6](#cell-b6) · Gagal: [B8](#cell-b8)

```python
# router.approve_endpoint (router.py:107)
batch = get_batch_header(batch_id, scope_branch)                       # SQL B5.a
if not batch:  tolak(404, 'NOT_FOUND', f'Batch {batch_id} tidak ditemukan')
uploader = upper(trim(batch.uploaduser))
if uploader and uploader == upper(trim(req.authorized_user)):         # H4 maker-checker
    tolak(403, 'FORBIDDEN', 'Pembuat batch tidak boleh menyetujui batch sendiri')     # status batch TIDAK diubah
if not claim_batch_processing(batch_id):                               # SQL B5.b (atomik)
    current = get_batch_header(batch_id)                               # tanpa scope
    if current and current.authstatus == 'A':
        tolak(409, 'ALREADY_APPROVED', 'Batch sudah pernah diotorisasi')
    tolak(409, 'ALREADY_PROCESSING', 'Batch sedang dalam proses otorisasi')
background_tasks.add_task(approve_batch_background,
        batch_id, req.authorized_user, req.branch_code, (batch.uploaduser or req.inputer))
return ok({'batch_id': batch_id, 'status': 'PROCESSING'})             # < 1 dtk; posting berjalan SESUDAH respons
```

```sql
-- B5.a  header untuk validasi cepat  (_shared/repository.py:137; + AND branchcode = $2 bila scope_branch)
SELECT batchid, authstatus, uploaduser FROM transaction.batchupload WHERE batchid = $1;

-- B5.b  klaim atomik P/NULL/F → Q  (_shared/repository.py:157) — di dalam async with conn.transaction()
UPDATE transaction.batchupload SET authstatus = 'Q'
WHERE batchid = $1 AND COALESCE(authstatus, 'P') IN ('P', 'F')
RETURNING batchid;

-- B5.c  pelacak heartbeat (transaksi yang sama, hanya bila B5.b mengembalikan baris)  (:166)
INSERT INTO otorisasi.batch_processing (batchid, started_at, heartbeat_at, error)
VALUES ($1, NOW(), NOW(), NULL)
ON CONFLICT (batchid) DO UPDATE
SET started_at = NOW(), heartbeat_at = NOW(), error = NULL;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `batchupload.authstatus` | `'Q'` | konstanta (UPDATE) |
| `otorisasi.batch_processing.batchid` | id batch | path |
| `started_at`, `heartbeat_at` | `NOW()` | server DB |
| `error` | `NULL` | direset tiap klaim |

Idempotensi/konkurensi: dua approve bersamaan → hanya satu `UPDATE … RETURNING` yang mendapat baris; lainnya 409. `inputer` transaksi hasil posting = `batch.uploaduser` (bukan approver, bukan klien).
RBAC: BFF `require_menu('finance.upload.collection.approve', action='edit')` ([B1](#cell-b1)); **tidak ada** pengecekan limit nominal approver pada jalur ini (berbeda dari [00-authorization.md#cell-b5](00-authorization.md#cell-b5)).

> Output: batch `Q` + 1 baris `batch_processing`. Respons ke FE `{batch_id, status:'PROCESSING'}`.

**Daftar & detail (read-only, untuk [A5](#cell-a5))** — `service.list_batches` / `get_batch_detail`:

```sql
-- list  (_shared/repository.py:100-110; filter dinamis, + AND branchcode = $n bila scope_branch)
SELECT batchid, filename, uploaddate, uploaduser, branchcode,
       COALESCE(totalrecord,0) AS totalrecord, COALESCE(totalamount,0) AS totalamount,
       COALESCE(authstatus,'P') AS authstatus
FROM transaction.batchupload
WHERE batchuploadtype = 'M'
  [AND CAST(uploaddate AS DATE) >= $begin] [AND CAST(uploaddate AS DATE) <= $end]
  [AND COALESCE(authstatus,'P') = $status   -- hanya 'P' atau 'A']
ORDER BY uploaddate DESC LIMIT 500;

-- detail header (:117)  +  item (:245)
SELECT batchid, filename, uploaddate, uploaduser, branchcode, COALESCE(totalrecord,0), COALESCE(totalamount,0),
       COALESCE(authstatus,'P'), authorizeduser FROM transaction.batchupload WHERE batchid = $1 [AND branchcode = $2];
SELECT batchitemid, transactiondate, amount, description, referenceno, bankaccountno, validationstatus,
       amountzakatprofesi, …, amountfidyah, transactionno
FROM transaction.batchuploaditem WHERE batchid = $1 ORDER BY batchitemid;
```

Pemetaan detail: `status = 'valid' if validationstatus == 'T' else 'warning'`; `pesan` selalu `''` (pesan parse tidak disimpan); `row_no` = urutan 1..N (bukan nomor baris Excel).

---

<a id="cell-b6"></a>
### Cell B6 · Posting per baris (`approve_batch` → `_commit_item`)

> 🧭 Tahap: DISPATCH · Dari: [B5](#cell-b5) · Sub: B6.0 → B6.9 · Lanjut: [B7](#cell-b7)

Berjalan di **BackgroundTask** (`approve_batch_background`, `_shared/commit.py:513`) setelah respons dikirim.

```python
# approve_batch (commit.py:423)
year = now_utc.year
conn = pool.acquire()
b = SELECT authstatus FROM batchupload WHERE batchid=$1
if not b:                       raise LookupError('Batch {id} tidak ditemukan')
if b.authstatus == 'A':         raise ValueError('Batch sudah pernah diotorisasi')
if b.authstatus != 'Q':         raise ValueError('Batch belum diklaim untuk diproses (authstatus harus Q)')
items = SELECT * FROM batchuploaditem WHERE batchid=$1 AND COALESCE(authstatus,'P') <> 'A' ORDER BY batchitemid   # B6.a
default_donor = _get_default_donor(conn)                                                                         # B6.0
committed = 0; grand_total = 0.0
for item in items:
    if (item.validationstatus or 'T') == 'F': continue          # baris warning DILEWATI (tetap NULL authstatus)
    async with conn.transaction():                               # ← batas transaksi DB: SATU BARIS
        if not lock_batch_for_item(conn, batch_id):              # B7.a: FOR UPDATE header + heartbeat
            raise BatchAbortedError('Batch {id} tidak lagi berstatus Q (ditandai gagal oleh sweeper)')
        locked = SELECT COALESCE(authstatus,'P') FROM batchuploaditem WHERE batchitemid=$1 FOR UPDATE   # B6.b
        if locked is None or locked.authstatus == 'A': continue  # idempotensi: sudah diposting run lain
        _commit_item(conn, item, branch_code, inputer, default_donor, year)   # B6.0–B6.9
    committed += 1
    grand_total += Σ amount produk > 0 pada item
finalize → Cell B7
```

```sql
-- B6.a  (commit.py:451)
SELECT * FROM transaction.batchuploaditem
WHERE batchid = $1 AND COALESCE(authstatus, 'P') <> 'A'
ORDER BY batchitemid;
-- B6.b  (commit.py:474)
SELECT COALESCE(authstatus, 'P') AS authstatus FROM transaction.batchuploaditem
WHERE batchitemid = $1 FOR UPDATE;
```

Konstanta `FIELD_MAP` (`commit.py:49-64`) memetakan kunci produk ↔ kolom `amount*` (iterasi berurutan = urutan item jurnal).

<a id="cell-b6-0"></a>
#### Cell B6.0 · Donor, produk, rekening, nomor

```python
# _commit_item (commit.py:220)
trx_date    = item.transactiondate or now
description = item.description or ''

# donor: ekstrak nama dari keterangan lalu cocokkan; jika gagal → donor default
name = regex(r'(?:TRANSFER\s+DARI|TRF\s+DARI|DARI)\s+([A-Z][A-Z .,\'-]{2,60})', IGNORECASE).search(description)
if name and (m := SELECT fund.donor WHERE UPPER(donorname)=UPPER(name) AND COALESCE(status,'A')<>'N' ORDER BY donorid LIMIT 1):
    donor = m
else:
    donor = default_donor      # parameterglobal.DEF_DONOR (fallback id 1 / 'HAMBA ALLAH')

products = []
for key, col in FIELD_MAP.items():
    amount = float(item[col] or 0)
    if amount <= 0: continue
    coll_acct = SELECT pa.accountno ... (B6.0d)
    if not coll_acct: raise ValueError('No collection account for product {key} ({product_id}) at branch {branch_code}')
    products.append((key, product_id, amount, coll_acct)); total_amount += amount
if not products: raise ValueError('Batch item {id} has no product amount > 0')

bank = SELECT cashaccount WHERE bankaccountno=$1 OR accountno=$1 LIMIT 1      # B6.0e
if not bank: raise ValueError('Unknown bank account {no!r} for batch item {id}')
bank_accountno = bank.accountno;  cash_code = bank.cashcode or 'KM'

seq_no  = nextval('transaction.seq_transactionnumber')
transactionno = f"SDMULTI-{year}-{branch_code}-{cash_code}-{seq_no:07d}"
jseq    = nextval('transaction.seq_transactionnumber')          # sequence yang SAMA dipakai dua kali
journal_no = f"J{branch_code}-{year}-{jseq:07d}"
```

```sql
-- B6.0a default donor (commit.py:88)
SELECT nilai_parameter, nilai_parameter_string FROM transaction.parameterglobal WHERE kode_parameter = 'DEF_DONOR';
SELECT donorid, donorname FROM fund.donor WHERE donorid = $1;
-- B6.0b cocokkan donor dari keterangan (commit.py:106)
SELECT donorid, donorname FROM fund.donor
WHERE UPPER(donorname) = UPPER($1) AND COALESCE(status, 'A') <> 'N' ORDER BY donorid LIMIT 1;
-- B6.0d rekening penampung produk di cabang (commit.py:138)
SELECT pa.accountno FROM transaction.productaccount pa
JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
WHERE pa.productid = $1 AND fa.branchcode = $2 AND fa.financialaccounttype = 'P' AND COALESCE(fa.status, 'A') = 'A'
ORDER BY pa.accountno LIMIT 1;
-- B6.0e rekening bank (commit.py:157)
SELECT accountno, bankaccountno, cashcode, productid, fundcategory FROM transaction.cashaccount
WHERE bankaccountno = $1 OR accountno = $1 LIMIT 1;
-- B6.0f nomor (commit.py:267,269)
SELECT nextval('transaction.seq_transactionnumber');
```

> `branch_code` di seluruh cell ini = parameter `branch_code` approve (bukan `batchupload.branchcode`). `inputer` = `batchupload.uploaduser`.

<a id="cell-b6-1"></a>
#### Cell B6.1 · Header `transaction.transaction`

```sql
-- commit.py:275
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate,
  referenceno, description, inputer, transactioncode, channelcode,
  branchcode, authstatus, isposted, batchid,
  donorid, donorname, amount, currencycode, transactionno)
VALUES ($1, $2, $3, $2, $4, $5, $6, 'SDMULTI', 'A',
        $7, 'A', 'T', $8, $9, $10, $11, 'IDR', $12);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionid` | `nextval('transaction.seq_transaction')` | sequence |
| `transactiondate`, `actualdate` | `trx_date` | `batchuploaditem.transactiondate` (fallback `now`) |
| `transactiontime` | `now` (UTC) | server |
| `referenceno` | `item.referenceno` | batchuploaditem |
| `description` | `item.description` | batchuploaditem |
| `inputer` | uploader batch | `batchupload.uploaduser` |
| `transactioncode` | `'SDMULTI'` | konstanta |
| `channelcode` | `'A'` | konstanta |
| `branchcode` | parameter `branch_code` | BFF (⚠5) |
| `authstatus` | `'A'` | konstanta (langsung otorisasi) |
| `isposted` | `'T'` | konstanta |
| `batchid` | `item.batchid` | batchuploaditem |
| `donorid`, `donorname` | hasil B6.0 | lookup |
| `amount` | `Σ amount produk > 0` (= `total_amount`) | dihitung; **bukan** kolom `Total` Excel |
| `currencycode` | `'IDR'` | konstanta |
| `transactionno` | `SDMULTI-{year}-{branch}-{cash_code}-{seq:07d}` | B6.0 |
| `channelaccountno`, `journalno` (sementara) | NULL → `journalno` diisi di B6.7 | – |

<a id="cell-b6-2"></a>
#### Cell B6.2 · `journalblock` & `journal`

```sql
-- B6.2a  (commit.py:289-296)
SELECT nextval('transaction.seq_journalblock');
INSERT INTO transaction.journalblock
 (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1, 'Transaction', $2, $3, 'CORE', 'SDMULTI');
-- $1 = block_id, $2 = transaction_id, $3 = journal_no

-- B6.2b  (commit.py:299)
INSERT INTO transaction.journal
 (journal_no, journal_type, journal_date, journal_date_posting,
  transaction_date, description, userid_create, userid_posting,
  is_posted, status, journal_state, branch_code,
  source_app, source_app_class, source_app_ref, lastitemno)
VALUES ($1, 'SDMULTI', $2, $2, $2, $3, $4, $4,
        'T', 'C', 'C', $5, 'CORE', 'Transaction', $6, $7);
-- $1 = journal_no, $2 = trx_date, $3 = description, $4 = inputer, $5 = branch_code,
-- $6 = str(transaction_id), $7 = len(products) + 1
```

Jurnal langsung `is_posted='T'`, `status='C'`, `journal_state='C'` (tidak ada antrian `GENERATE_PENDING_JOURNAL`). `lastitemno` = jumlah item jurnal = produk + 1 bank.

<a id="cell-b6-3"></a>
#### Cell B6.3 · Sisi kredit: `transactionitem` + `accounttransactionitem` (per produk)

```python
journalitem_no = 0
for key, product_id, amount, coll_acct in products:          # urut FIELD_MAP
    fund_entity = _product_fund_entity(product_id, key)       # lihat tabel di bawah
    item_id = nextval('transaction.seq_transactionitem')
    sql("B6.3a", ...)                                         # transactionitem (C)
    sql("B6.3b", ...)                                         # accounttransactionitem (accounttitype 'D')
    sql("B6.4a", ...)                                         # saldo penampung
    _upsert_donor_total_fund(conn, donor_id, fund_entity, amount)   # B6.4b
    journalitem_no += 1
    sql("B6.6a", ...)                                         # journalitem kredit
```

```sql
-- B6.3a  (commit.py:319)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, transactionitemtype, description, refaccountno, accountcode)
VALUES ($1, $2, $3, 'IDR', 'C', $4, 'A', $5, $6, $6);
-- $1 = item_id, $2 = transaction_id, $3 = branch_code, $4 = amount produk, $5 = description, $6 = coll_acct

-- B6.3b  (commit.py:327)
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accounttitype, accountno, fundentity, donorid, isupdatebalance)
VALUES ($1, 'D', $2, $3, $4, 'T');
-- $1 = item_id, $2 = coll_acct, $3 = fund_entity, $4 = donor_id
```

| Tabel / kolom | Nilai | Asal |
|---|---|---|
| `transactionitem.mutationtype` | `'C'` | konstanta (kredit) |
| `.transactionitemtype` | `'A'` | konstanta |
| `.refaccountno`, `.accountcode` | `coll_acct` (dua-duanya sama) | B6.0d |
| `.amount` | nominal produk | `batchuploaditem.amount*` |
| `accounttransactionitem.accounttitype` | `'D'` | konstanta (tipe donasi) |
| `.fundentity` | lihat tabel | `_product_fund_entity` |
| `.donorid` | donor | B6.0 |
| `.isupdatebalance` | `'T'` | konstanta |

`_product_fund_entity` (`commit.py:199-217`): `Zakat*` atau `Fidyah` → `'Z'` (1); `Infaq` → `'I'` (2); `TitipanWakaf` → `'W'` (3); `NonHalal` → `'N'` (5); lainnya (InfaqTerikat, DPU, AnakYatim, AnakAsuh, TitipanQurban, Qurban) → `'T'` (2). Tidak ada produk yang memetakan ke `'A'` (4).

<a id="cell-b6-4"></a>
#### Cell B6.4 · Saldo & akumulasi donor (UPDATE / upsert)

```sql
-- B6.4a  saldo rekening penampung produk, per produk  (commit.py:335)
UPDATE transaction.financialaccount
SET balance = COALESCE(balance, 0) + $2
WHERE accountno = $1;               -- $1 = coll_acct, $2 = amount produk

-- B6.4b  akumulasi dana donor — SELECT lalu UPDATE/INSERT (tanpa unique key; commit.py:174-196)
SELECT totalfundid FROM fund.donortotalfund
WHERE donorid = $1 AND fundentity = $2 ORDER BY totalfundid LIMIT 1;
-- bila ada:
UPDATE fund.donortotalfund SET totalamount = COALESCE(totalamount, 0) + $2 WHERE totalfundid = $1;
-- bila belum ada:
SELECT nextval('fund.seq_donortotalfund');
INSERT INTO fund.donortotalfund (totalfundid, donorid, fundentity, totalamount) VALUES ($1, $2, $3, $4);
```

Mutasi saldo selalu **relatif** (`balance + n`), jadi UPDATE bersamaan aman terhadap lost-update. `donortotalfund` tidak dikunci (`FOR UPDATE`) dan tak punya unique key (⚠10).

<a id="cell-b6-5"></a>
#### Cell B6.5 · Sisi debit: bank

```sql
-- B6.5a  (commit.py:360)
SELECT nextval('transaction.seq_transactionitem');
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode,
  mutationtype, amount, transactionitemtype, description, refaccountno, accountcode)
VALUES ($1, $2, $3, 'IDR', 'D', $4, 'A', $5, $6, $6);
-- $4 = total_amount, $6 = bank_accountno (cashaccount.accountno)

-- B6.5b  (commit.py:368)
INSERT INTO transaction.accounttransactionitem
 (transactionitemid, accounttitype, accountno, isupdatebalance)
VALUES ($1, 'A', $2, 'T');          -- accounttitype 'A' (rekening kas/bank); fundentity/donorid NULL

-- B6.5c  saldo bank bertambah  (commit.py:375)
UPDATE transaction.financialaccount
SET balance = COALESCE(balance, 0) + $2
WHERE accountno = $1;               -- $1 = bank_accountno, $2 = total_amount
```

Satu item debit per baris Excel berjumlah `total_amount` (Σ produk), bukan per produk.

<a id="cell-b6-6"></a>
#### Cell B6.6 · `journalitem`

```sql
-- B6.6a kredit per produk (commit.py:346)
INSERT INTO transaction.journalitem
 (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit, description,
  branch_code, valuta_code, journalitemtype, userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1, $2, $3, 0, $4, $5, $6, 'IDR', 'V', $7, $8, 'DonorTransactionItem', $9);
-- $1 = journal_no, $2 = journalitem_no (1..n), $3 = coll_acct, $4 = amount, $5 = description,
-- $6 = branch_code, $7 = inputer, $8 = block_id, $9 = item_id (transactionitemid kredit)

-- B6.6b debit bank (commit.py:382)
INSERT INTO transaction.journalitem
 (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit, description,
  branch_code, valuta_code, journalitemtype, userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1, $2, $3, $4, 0, $5, $6, 'IDR', 'V', $7, $8, 'AccountTransactionItem', $9);
-- $2 = n+1, $3 = bank_accountno, $4 = total_amount, $9 = bank_item_id
```

`fl_account` berisi `financialaccount.accountno` langsung (bukan kode COA terpisah). Total debit = total kredit karena `total_amount = Σ amount produk`.

<a id="cell-b6-7"></a>
#### Cell B6.7 · Tautkan jurnal ke header

```sql
-- commit.py:395
UPDATE transaction.transaction SET journalno = $2 WHERE transactionid = $1;
```

<a id="cell-b6-8"></a>
#### Cell B6.8 · Riwayat

```sql
-- commit.py:401-408
SELECT nextval('transaction.seq_transhistoryofchanges');
INSERT INTO transaction.transhistoryofchanges
 (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1, $2, $3, $4, $5, 'I');
-- $4 = inputer (uploader), $5 = now tanpa tzinfo, changetype 'I' = insert
```

<a id="cell-b6-9"></a>
#### Cell B6.9 · Stempel `batchuploaditem`

```sql
-- commit.py:413
UPDATE transaction.batchuploaditem
SET transactionid = $2, transactionno = $3, donorid = $4, authstatus = 'A'
WHERE batchitemid = $1;
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactionid` | id header baru | B6.1 |
| `transactionno` | `SDMULTI-…` | B6.0 |
| `donorid` | donor terpilih | B6.0 |
| `authstatus` | `'A'` | konstanta (dipakai sebagai penanda idempotensi di B6.a/B6.b) |

> Output per baris (satu transaksi DB): 1 `transaction`, 1 `journalblock`, 1 `journal`, (n+1) `transactionitem`, (n+1) `accounttransactionitem`, (n+1) `journalitem`, (n+1) UPDATE `financialaccount`, n upsert `donortotalfund`, 1 UPDATE `transaction.journalno`, 1 `transhistoryofchanges`, 1 UPDATE `batchuploaditem` — dengan n = jumlah produk bernilai > 0. Rollback otomatis seluruhnya bila ada exception di satu baris.

---

<a id="cell-b7"></a>
### Cell B7 · Finalisasi, heartbeat, sweeper

> 🧭 Tahap: DISPATCH/HASIL · Dari: [B6](#cell-b6) · Lanjut: [B8](#cell-b8)

```python
# setelah loop item (commit.py:496)
async with conn.transaction():
    sql("B7.c")   # UPDATE batchupload SET authstatus='A', authorizeduser, totalrecord=committed, totalamount=grand_total
    sql("B7.d")   # DELETE otorisasi.batch_processing

# approve_batch_background (commit.py:513)
try:    approve_batch(...)
except BatchAbortedError: log warning                 # sweeper sudah set 'F' + pesan; jangan ditimpa
except Exception as exc:
    try:    set_batch_failed(batch_id, f'Gagal: {safe_error(exc)}'[:500])      # B7.e
    except: log 'status gagal tidak bisa dicatat'
```

```sql
-- B7.a  kunci header + heartbeat, di dalam transaksi tiap item  (_shared/repository.py:194)
SELECT authstatus FROM transaction.batchupload WHERE batchid = $1 FOR UPDATE;
-- bila baris tidak ada atau authstatus <> 'Q' → return False → BatchAbortedError
INSERT INTO otorisasi.batch_processing (batchid) VALUES ($1)
ON CONFLICT (batchid) DO UPDATE SET heartbeat_at = NOW();

-- B7.c  finalisasi  (commit.py:498)
UPDATE transaction.batchupload
SET authstatus = 'A', authorizeduser = $2, totalrecord = $3, totalamount = $4
WHERE batchid = $1;           -- $2 = authorized_user, $3 = committed (run ini), $4 = grand_total (run ini)

-- B7.d  (commit.py:507)
DELETE FROM otorisasi.batch_processing WHERE batchid = $1;

-- B7.e  gagal  (_shared/repository.py:179) — satu transaksi
UPDATE transaction.batchupload SET authstatus = 'F' WHERE batchid = $1;
INSERT INTO otorisasi.batch_processing (batchid, error) VALUES ($1, $2)
ON CONFLICT (batchid) DO UPDATE SET error = EXCLUDED.error;      -- $2 = pesan maks 500 karakter
```

**Sweeper S15** (`commit.py:534-560`, `repository.py:209-241`; dijalankan saat startup lalu tiap 300 dtk — `app/main.py:127-134`):

```sql
-- B7.f  batch 'Q' tanpa baris pelacak diberi baris baru (heartbeat = NOW())
INSERT INTO otorisasi.batch_processing (batchid)
SELECT b.batchid FROM transaction.batchupload b WHERE b.authstatus = 'Q'
ON CONFLICT (batchid) DO NOTHING;
-- B7.g  tandai gagal bila heartbeat lebih lama dari 30 menit (STALE_BATCH_MINUTES)
UPDATE transaction.batchupload b SET authstatus = 'F'
FROM otorisasi.batch_processing bp
WHERE bp.batchid = b.batchid AND b.authstatus = 'Q'
  AND bp.heartbeat_at < NOW() - make_interval(mins => $1)
RETURNING b.batchid;
-- B7.h
UPDATE otorisasi.batch_processing SET error = $2 WHERE batchid = ANY(CAST($1 AS INTEGER[]));
-- $2 = 'Reset otomatis: batch processing (Q) tanpa kemajuan > 30 menit. Item yang sudah terposting dilewati saat approve ulang.'
```

Re-approve batch `F`: B5.b mengizinkan `F → Q`; `approve_batch` hanya mengambil item dengan `COALESCE(authstatus,'P') <> 'A'` sehingga item yang sudah diposting dilewati (tidak ada posting ganda). Namun `committed`/`grand_total` pada B7.c hanya menghitung run terakhir (⚠11).

---

<a id="cell-b8"></a>
### Cell B8 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B3](#cell-b3)–[B7](#cell-b7)

| Kondisi | `batchupload.authstatus` | Data DB | Respons / HTTP |
|---|---|---|---|
| Format file bukan xls/xlsx (api-python parse) | – | – | 422 `INVALID_FORMAT` · "Hanya file .xls dan .xlsx yang diterima" |
| Ekstensi/MIME/magic bytes salah (BFF) | – | – | 415 `UNSUPPORTED_MEDIA_TYPE` |
| File > `UPLOAD_MAX_BYTES` | – | – | 413 `PAYLOAD_TOO_LARGE` |
| File kosong | – | – | 422 `VALIDATION_ERROR` · "File kosong." |
| Exception saat parse | – | – | 400 `PARSE_ERROR` |
| Semua baris invalid saat draft | – | – | 400 `DRAFT_ERROR` · "Tidak ada baris yang bisa disimpan (semua invalid)" |
| Draft sukses | `P` | 1 `batchupload` + N `batchuploaditem` | 200 `{batch_id, total_valid, total_warning}` |
| Batch tidak ada / cabang lain (single-branch) | – | – | 404 `NOT_FOUND` |
| Approver = uploader | tetap | – | 403 `FORBIDDEN` · "Pembuat batch tidak boleh menyetujui batch sendiri" |
| Batch `A` | `A` | – | 409 `ALREADY_APPROVED` |
| Batch `Q` | `Q` | – | 409 `ALREADY_PROCESSING` |
| Approve diterima | `Q` | `batch_processing` baru | 200 `{batch_id, status:'PROCESSING'}` |
| Kolom produk tidak punya rekening penampung di cabang / bank tak dikenal / tidak ada nominal | `F` (+ `batch_processing.error`) | baris yang sudah selesai tetap `A`; baris gagal rollback | respons approve sudah terkirim; terlihat di daftar sebagai "Gagal" |
| Exception DB di tengah posting | `F` | idem | idem |
| Sweeper menandai `F` saat run masih jalan | `F` | item berikutnya `BatchAbortedError` → berhenti | log warning |
| Semua baris non-`F` selesai | `A` | `authorizeduser`, `totalrecord`, `totalamount` ditimpa; `batch_processing` dihapus | – |

---

## Matriks skenario → data terbentuk

Setiap sel = jumlah baris per **satu baris Excel** (satu `_commit_item`), n = jumlah kolom produk bernilai > 0.

| # | Skenario | transaction | transactionitem | accounttransactionitem | financialaccount (UPDATE) | donortotalfund | journalblock / journal | journalitem | transhistoryofchanges | batchuploaditem (UPDATE) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 produk, donor dikenal dari keterangan ("DARI BUDI") | 1 | 2 (1 C + 1 D) | 2 | 2 (penampung + bank) | 1 upsert | 1 / 1 | 2 | 1 | 1 |
| 2 | 1 produk, donor tak terdeteksi → default `DEF_DONOR` | 1 | 2 | 2 | 2 | 1 upsert (donor default) | 1 / 1 | 2 | 1 | 1 |
| 3 | n produk (mis. 3) | 1 | n+1 = 4 | 4 | 4 (bisa menimpa baris sama bila 2 produk satu rekening) | n upsert (baris sama bila `fundentity` sama) | 1 / 1 | 4 | 1 | 1 |
| 4 | Baris `warning` (total tak cocok / sudah pernah di-upload) | 0 | 0 | 0 | 0 | 0 | 0 / 0 | 0 | 0 | 0 (tetap `authstatus` NULL; dilewati) |
| 5 | Baris `invalid` | tidak pernah disimpan ke batch | – | – | – | – | – | – | – | – |
| 6 | Item sudah `A` (approve ulang batch `F`) | 0 | 0 | 0 | 0 | 0 | 0 / 0 | 0 | 0 | 0 (dilewati, `continue`) |
| 7 | Rekening penampung produk tidak ditemukan di cabang | rollback seluruh baris | – | – | – | – | – | – | – | batch → `F` |
| 8 | Approver akses `all` (⚠5) | `branch_code=''` → B6.0d tidak menemukan rekening → seperti #7 | | | | | | | | batch → `F` |

Matriks status batch:

| Dari | Aksi | Ke | Catatan |
|---|---|---|---|
| (baru) | draft | `P` | – |
| `P` | approve (maker≠checker) | `Q` | klaim atomik + `batch_processing` |
| `Q` | semua item OK | `A` | hapus `batch_processing` |
| `Q` | exception | `F` | `batch_processing.error` terisi |
| `Q` | heartbeat > 30 menit | `F` | sweeper S15 |
| `F` | approve ulang | `Q` | hanya lewat API; tombol FE hanya untuk `P` (⚠4) |

---

## Keterlacakan

| Langkah | Cell | file:baris (relatif `apps_zakat/`) | SQL / label |
|---|---|---|---|
| Route & menu key FE | A1 | `web-vue/src/modules/finance/routes.ts:309-327` | – |
| Parse FE | A4 | `…/UploadCollectionView.vue:76-91` | – |
| Submit FE (jalur submission) | A4 | `…/UploadCollectionView.vue:93-123` | – |
| Approve FE | A5 | `…/UploadCollectionDetailView.vue:72-87` | – |
| BFF parse / draft | B1 | `bff-api/app/modules/finance/upload.py:28-62` | – |
| BFF batches / approve | B1 | `upload.py:80-127` | – |
| Cek file upload | B1 | `bff-api/app/services/upload.py:86-129` | – |
| Parse + validasi baris | B3 | `api-python/app/modules/finance/transaction/_shared/parse.py:35-168` | B3.a, B3.b |
| Draft batch | B4 | `upload/collection/service.py:15-40`; `_shared/repository.py:24-78` | B4.1, B4.2 |
| Cek maker-checker + klaim | B5 | `upload/collection/router.py:107-138`; `_shared/repository.py:145-172` | B5.a, B5.b, B5.c |
| Loop posting | B6 | `_shared/commit.py:423-510` | B6.a, B6.b |
| Donor / rekening / nomor | B6.0 | `commit.py:85-164, 220-270` | B6.0a–f |
| Header transaksi | B6.1 | `commit.py:273-286` | B6.1 |
| Jurnal block & header | B6.2 | `commit.py:288-309` | B6.2a, B6.2b |
| Item kredit + ATI | B6.3 | `commit.py:313-332` | B6.3a, B6.3b |
| Saldo & donortotalfund | B6.4 | `commit.py:167-196, 334-341` | B6.4a, B6.4b |
| Item debit bank | B6.5 | `commit.py:357-379` | B6.5a–c |
| Item jurnal | B6.6 | `commit.py:343-391` | B6.6a, B6.6b |
| Tautkan jurnal / riwayat / stempel item | B6.7–B6.9 | `commit.py:393-418` | B6.7, B6.8, B6.9 |
| Finalisasi, gagal, sweeper | B7 | `commit.py:495-560`; `_shared/repository.py:175-241`; `app/main.py:120-140` | B7.a–h |

---

<a id="catatan-review"></a>
## Catatan review

Semua temuan berasal dari pembacaan kode (kecuali yang disebut dicek `\d` di DB dev). Tidak ada endpoint yang dijalankan.

1. ⚠1 **URL FE tidak cocok dengan BFF** (lihat [A3](#cell-a3)): `/api/finance/upload/collection/fund-collection/{parse,template}` dan `/api/transaction/upload/fund-collection/{batches,batches/{id},batches/{id}/approve}` tidak punya route di `bff-api/app` (BFF hanya mendaftarkan `/api/finance/upload/fund-collection/*`, `upload.py:28-112`). Kemungkinan sisa refactor domain URL (commit `2981005`). Perlu uji manual di browser. Skrip `testing/api-e2e/e2e-upload-penghimpunan.sh` juga memanggil path lama `/api/transaction/upload/penghimpunan/*`.
2. ⚠2 **Tombol "Submit untuk Otorisasi" tidak membuat batch.** Ia memanggil `POST /api/finance/monitoring/authorization/submission/` dengan `entity_type='upload_penghimpunan'` (`UploadCollectionView.vue:98-112`). Entity ini terdaftar di `_ENTITY_MENU` BFF (`monitoring.py:19`) dan `ENTITY_TRANSACTION_CODE` (`service.py:436`) tetapi **tidak punya dispatcher** (`service.py:26-92`). Efek: submission `DRAFT` (CLAUDE.md: tidak muncul di antrian Otorisasi); bila diapprove → `AUTHORIZED` tanpa posting (`service.py:245-248`). Jalur `/draft`→`/approve` yang lengkap di backend **tidak tersambung ke FE** (tidak ada pemanggil `/upload/fund-collection/draft` di `web-vue/src`).
3. ⚠3 Akibat ⚠2, daftar batch (`…/list`) tidak akan berisi batch dari layar upload kecuali dibuat lewat API langsung.
4. ⚠4 **Re-approve batch `F` tidak bisa dari UI**: `canApprove` mensyaratkan `authstatus === 'P'` (`DetailView.vue:52-56`) sedangkan router/repo mengizinkan `F → Q` (`repository.py:159`). CLAUDE.md menyebut "batch `F` cukup di-approve ulang dari UI" — tidak sesuai kode FE. Status `Q`/`F` pada detail juga ditampilkan "Pending". Toast "Batch berhasil diotorisasi" tampil padahal baru status `PROCESSING` (`DetailView.vue:77`); detail tidak melakukan polling.
5. ⚠5 **User `branch_access='all'`**: BFF mengirim `branch_code=''` (`upload.py:22-25`). Draft menyimpan `batchupload.branchcode=''`; approve meneruskan `branch_code=''` ke `_commit_item`, sehingga `_collection_account(..., '')` (`fa.branchcode = ''`) hampir pasti tidak menemukan rekening → `ValueError` → batch `F`. Approver single-branch tidak melihat batch ber-`branchcode=''` (filter `branchcode = scope`). Posting memakai cabang **approver**, bukan cabang batch/uploader. Perlu verifikasi data (cabang pada `cashaccount`/`financialaccount`).
6. ⚠6 ID produk (`PRODUCT_ID_MAP`) dan kode donor default fallback `1` di-hardcode (`schema.py:5-22`, `commit.py:92`); nilai tidak diverifikasi ke DB dalam dokumen ini.
7. ⚠7 **Tipe batch bentrok dengan ZIS Multi Bank:** penghimpunan menyimpan `batchuploadtype='M'` (`repository.py:42`) dan daftar memfilter `'M'` (`repository.py:87`) — nilai yang sama dengan batch ZIS Multi Bank (`zis_multi_bank/repository.py:77`, `commit.py:197`). Daftar penghimpunan dan daftar ZMB menampilkan himpunan yang sama; endpoint detail/approve penghimpunan juga tidak memfilter tipe (`get_batch`, `get_batch_header`) sehingga dapat meng-approve batch ZMB dengan logika `SDMULTI` ini. `testing/api-e2e/e2e-branch-scoping-finance.sh:54` mengasumsikan batch penghimpunan `<> 'M'`. Data dev: `B`=1990 baris (legacy, `authstatus` `A`), `M`=494 baris `A`.
8. ⚠8 `insert_batch_items` mengikat `row['tanggal']` (string ISO) ke kolom `transactiondate timestamp` (`repository.py:70`); asyncpg biasanya menolak `str` untuk tipe `timestamp` (butuh `datetime/date`). Perlu diverifikasi — bila benar, `/draft` gagal 500 untuk semua baris. (Tes `test_upload_penghimpunan.py` tidak dibaca di sini.)
9. ⚠9 Draft tidak atomik: `insert_batch` dan `insert_batch_items` memakai koneksi/statement terpisah tanpa `conn.transaction()` (`repository.py:36-78`); kegagalan di tengah menyisakan batch `P` parsial. Juga `uploaddate` diisi `datetime.now(timezone.utc)` (tz-aware) ke kolom `timestamp without time zone`.
10. ⚠10 `fund.donortotalfund` dibaca-lalu-ditulis tanpa `FOR UPDATE` dan tanpa unique key `(donorid, fundentity)` (`commit.py:174-196`): dua posting paralel untuk donor yang sama dapat menyisipkan baris ganda.
11. ⚠11 Finalisasi `totalrecord`/`totalamount` ditimpa oleh jumlah **run terakhir** (`commit.py:498-505`); setelah re-approve batch `F`, angka tidak mencerminkan total keseluruhan. Baris `warning` (disimpan sebagai `validationstatus='F'`) tidak pernah diposting namun ikut dalam `totalrecord/totalamount` awal, dan pesan warning tidak disimpan (`pesan=''` di detail).
12. ⚠12 Parser: sel tanggal bertipe *Date* pada `.xlsx` menjadi `datetime` → `str()` `'2026-06-01 00:00:00'` tidak lolos regex `DD/MM/YYYY` → `invalid` (`parse.py:21-32`; hanya `.xls` mengonversi float tanggal). Nomor rekening numerik pada `.xls` (float) akan menjadi `'1234567890.0'` dan tidak cocok dengan `bankaccountno`. Template memuat baris contoh pada baris 3–6 sedangkan petunjuk menyebut "mulai baris 4"; parser membaca mulai baris 2 (header dilewati karena `TotalKredit` non-angka → 0).
13. ⚠13 Kode transaksi: dokumentasi README menyebut `SD001` untuk dokumen ini; kode aktual `SDMULTI` (`commit.py:280, 294, 305`), sama dengan Upload ZIS Multi Bank (dokumen 10). Jurnal batch ini bertanda `journal_type='SDMULTI'`.
14. ⚠14 Daftar batch dibatasi `LIMIT 500` tanpa paginasi (`repository.py:110`) dan FE tidak memakai `Paginator` (aturan proyek: paginasi di atas tabel, 25/halaman).
15. ⚠15 Tidak ada pengecekan limit nominal approver atau pemisahan hak "approve" per cabang selain `scope_branch`; maker-checker hanya membandingkan string `uploaduser` vs `authorized_user` (UPPER/TRIM, `router.py:27-28, 119-124`).
