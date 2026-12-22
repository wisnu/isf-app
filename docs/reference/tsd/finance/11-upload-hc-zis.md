# TSD Finance — Upload ZIS Rutin / HC ZIS (`hc_zis_upload` · `hc_zis_delete` · `hc_zis_update_date` · kode transaksi `SD002`)

| Item | Nilai |
|---|---|
| Dokumen | TSD Finance · Upload ZIS Rutin (potongan gaji karyawan dari Human Capital; legacy TRANS041 upload, TRANS043 hapus, TRANS044 ubah tanggal) |
| Fungsi | Parse file Excel HC (`.xls`/`.xlsx`) → submit satu *submission* otorisasi berisi seluruh baris → saat AUTHORIZED dispatcher membuat batch `humancapitalbatch` + item, donor karyawan (bila belum ada), lalu per baris per jenis dana satu transaksi `SD002` + jurnal + saldo. Hapus batch dan ubah tanggal batch = submission terpisah |
| Portal | Zakat |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | Upload `finance.upload.zis_routine` · Daftar/detail/hapus/ubah tanggal `finance.upload.zis_routine_list` · approve lewat `finance.monitoring.authorization` (`edit`) |
| `entity_type` | `hc_zis_upload` (kode entri `TRANS041`) · `hc_zis_delete` (`TRANS043`) · `hc_zis_update_date` (`TRANS044`) — kode entri hanya string di respons `router.py:75,169,201` |
| Kode transaksi | `SD002` (`transaction.transaction.transactioncode`, `journal.journal_type`, `journalblock.transaction_tag`) — di-*hardcode* di `commit.py:188,200,211`. **Tidak ada** mapping limit untuk ketiga entity di `ENTITY_TRANSACTION_CODE` (`monitoring/authorization/service.py:433-441`) → limit user = 0 → **selalu PENDING** (tidak ada auto-dispatch) |
| File acuan FE | `web-vue/src/modules/finance/views/upload/zis-routine/{UploadZisRoutineView,UploadZisRoutineListView}.vue`, `modules/finance/routes.ts:328-339`, `modules/finance/menu.ts:92-93` |
| File acuan BFF | `bff-api/app/modules/finance/upload.py:129-262` (`hc_zis_router`, prefix `/api/finance`, path `/upload/hc-zis/*`) |
| File acuan api-python | `api-python/app/modules/finance/upload/hc_zis/{router,service,schema,parse,commit}.py`; dispatcher didaftarkan di `monitoring/authorization/service.py:31-35`; seed `infra/db/migrations/seed/seed-otorisasi-hc-zis-config.sql` |

> ⚠ **Usang sebagian (dicek 2026-12-21).** Dispatcher HC ZIS sudah berubah: resume per `datano`, tanggal dari payload, cek periode,
> `write_journal`, `batch_transaction_ids` untuk semua dana, penolakan batch legacy, dan duplikat periode yang ditegakkan. SQL yang berlaku ada di
> [`../dispatcher/02-finance-upload.md`](../dispatcher/02-finance-upload.md#hc_zis_upload).

Fase **① sebelum approve**: `POST /parse` (read-only, hanya cek duplikat `batchperioddesc`) lalu `POST /submit` → `save_and_submit` → `otorisasi.submission` (PENDING). Tabel batch/transaksi **belum disentuh**.
Fase **② sesudah approve** ([00-authorization.md](00-authorization.md#cell-b5)): dispatcher `create_from_payload` memasukkan `humancapitalbatch` (transaksi DB sendiri), lalu **per baris** (satu transaksi DB per baris) `humancapitalbatchitem`, donor, dan per jenis dana (zakat, infaq, anak asuh, anak yatim, qurban; **wakaf dilewati**) satu `transaction` `SD002` + `journalblock` + `journal` + item kredit produk + item debit kas + saldo + `donortotalfund` + `journalitem`.
Hapus batch (`delete_from_payload`) dan ubah tanggal (`update_date_from_payload`) menjalankan SQL langsung berdasarkan `humancapitalbatchitem.transactionid`.

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        F1["UploadZisRoutineView<br/>tanggal + file → Baca → Submit"]
        F2["UploadZisRoutineListView<br/>filter, paging, detail, ubah tanggal, hapus"]
    end
    subgraph BFF["BFF · bff-api (upload.py)"]
        B1["POST /parse (view)"]
        B2["POST /submit (tambah)<br/>inject user_id, branch_code"]
        B3["GET /batches · /batches/{id}<br/>require_menu(list)"]
        B4["PUT /batches/{id}/date · DELETE /batches/{id}"]
    end
    subgraph API["api-python · upload/hc_zis"]
        P1["parse_and_validate<br/>[B3]"]
        S1["submit_upload [B4]"]
        S2["submit_update_date · submit_delete [B4]"]
        AU["otorisasi: approve (00-authorization)"]
        D1["create_from_payload [B5.1–B5.9]"]
        D2["delete_from_payload [B6]"]
        D3["update_date_from_payload [B7]"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        T0[("otorisasi.submission")]
        T1[("humancapitalbatch · humancapitalbatchitem<br/>humancapitalpassedreport")]
        T2[("fund.donor · individualdonor")]
        T3[("transaction · transactionitem · accounttransactionitem<br/>financialaccount · journalblock · journal · journalitem<br/>fund.donortotalfund")]
    end
    F1 --> B1 --> P1
    F1 --> B2 --> S1 --> T0
    F2 --> B3
    F2 --> B4 --> S2 --> T0
    T0 --> AU
    AU --> D1
    AU --> D2
    AU --> D3
    D1 --> T1
    D1 --> T2
    D1 --> T3
    D2 --> T3
    D2 --> T1
    D3 --> T3
    D3 --> T1
```

| Fase | Layar | Data yang terbentuk |
|---|---|---|
| ① Parse | Upload ZIS Rutin → Baca | Tidak ada tulisan DB |
| ① Submit upload | Submit untuk otorisasi | 1 baris `otorisasi.submission` `hc_zis_upload` (PENDING) |
| ② Dispatch upload | (otorisasi) | batch, item, donor baru, N transaksi `SD002` + jurnal + saldo |
| ① Submit ubah tanggal | Daftar → ikon ubah tanggal | 1 baris `submission` `hc_zis_update_date` (PENDING) |
| ② Dispatch ubah tanggal | (otorisasi) | UPDATE tanggal transaksi, jurnal, header batch |
| ① Submit hapus | Daftar → ikon hapus | 1 baris `submission` `hc_zis_delete` (PENDING) |
| ② Dispatch hapus | (otorisasi) | pembalikan saldo + DELETE jurnal/transaksi/item/batch |

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | ① | menu | A2 |
| [A2](#cell-a2) | Layar & komponen | ① | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & data awal | ① | A2 | A4 |
| [A4](#cell-a4) | Parse & submit upload | ① | A2 | B1, B3, B4 |
| [A5](#cell-a5) | Daftar, detail, ubah tanggal, hapus | ① | A1 | B1, B4 |
| [B1](#cell-b1) | BFF route | ① | A4, A5 | B2–B4 |
| [B2](#cell-b2) | Model input | ① | B1 | B3, B4 |
| [B3](#cell-b3) | Parse & validasi file | ① | B1 | A4 |
| [B4](#cell-b4) | Simpan submission (upload, ubah tanggal, hapus) | ① | B1 | [00 · B3](00-authorization.md#cell-b3) |
| [B5](#cell-b5) | Dispatch upload `create_from_payload` (B5.1–B5.9) | ② | [00 · B5](00-authorization.md#cell-b5) | B8 |
| [B6](#cell-b6) | Dispatch hapus `delete_from_payload` | ② | [00 · B6](00-authorization.md#cell-b6) | B8 |
| [B7](#cell-b7) | Dispatch ubah tanggal `update_date_from_payload` | ② | [00 · B6](00-authorization.md#cell-b6) | B8 |
| [B8](#cell-b8) | Hasil & error | ①② | B3–B7 | — |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

| Route (name) | Path | `meta.menu_key` | Sumber |
|---|---|---|---|
| `finance-upload-zis-routine` | `/finance/upload/zis-routine` | `finance.upload.zis_routine` | `routes.ts:328-333` |
| `finance-upload-zis-routine-list` | `/finance/upload/zis-routine/list` | `finance.upload.zis_routine_list` | `routes.ts:334-339` |

- Sidebar: grup Upload — "Upload ZIS Rutin" dan "Daftar Upload ZIS" (`menu.ts:92-93`). Kedua key terdaftar di `shared/constants/menu-keys.ts:51-52`.
- Guard route memeriksa `meta.menu_key` terhadap `auth.menus[]` (snapshot login).
- Di daftar, tombol ubah tanggal dan hapus ditampilkan bila `auth.hasMenu('finance.upload.zis_routine')` (`UploadZisRoutineListView.vue` baris ±300-315). Ini hanya UI; penegakan RBAC di BFF (B1). ⚠ Tombol memeriksa key **upload**, sedangkan BFF PUT/DELETE memeriksa key **list** (`upload.py:224-262`) — user dengan hak berbeda bisa melihat tombol tetapi ditolak 403, atau sebaliknya.

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

**Upload ZIS Rutin** (`UploadZisRoutineView.vue`, 3 fase `phase`): *form* → *preview* → *submitted*.
- Form: `DateField` v-model `tanggalTransaksi` (ISO), input file `.xls/.xlsx`, tombol "Baca" (disabled bila file/tanggal kosong, baris ±167), tombol unduh template (baris 74).
- Preview: ringkasan `totals`, tabel item, `Alert` peringatan bila `parseResult.is_duplicate` (baris ±181). Peringatan **tidak memblokir** tombol submit.
- Submitted: pesan + tombol "Upload Lagi" dan "Lihat Daftar".

**Daftar Upload ZIS Rutin** (`UploadZisRoutineListView.vue`): filter `date_from`, `date_to`, `batch_period_desc`; `TablePagination` di atas tabel (25/halaman); klik baris → detail (drawer `Modal`); modal ubah tanggal (`DateField`) dan modal konfirmasi hapus. Badge status memakai `submission_status` (DRAFT/PENDING/PROCESSING/AUTHORIZED/REJECTED).

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

Tidak ada lookup dropdown. Daftar memuat data saat `onMounted(loadData)` (`UploadZisRoutineListView.vue:120`); bukan halaman laporan sehingga auto-load diperbolehkan.

<a id="cell-a4"></a>
### Cell A4 · Parse & submit upload

1. `parseFile` (`UploadZisRoutineView.vue:90-93`): `FormData{file}` → `api.upload('/api/transaction/upload/hc-zis/parse?tanggal_transaksi=…')`.
2. Preview ditampilkan; user klik submit → `submitUntukOtorisasi` (baris 106-130): `api.post('/api/finance/upload/collection/hc-zis/submit', payload)`; membaca `result.id` (baris 120).

Payload `POST submit` (nilai contoh; nama field dari `HCZisSubmitRequest`, `schema.py:61-67`):

```json
{
  "batch_period_desc": "ZIS RUTIN NOVEMBER 2026",
  "tanggal_transaksi": "2026-11-30",
  "namafile": "hc_zis_2026_11.xlsx",
  "totals": {
    "zakat_amount": 1500000, "zakat_count": 2,
    "infaq_amount": 500000,  "infaq_count": 2,
    "anak_asuh_amount": 100000, "anak_asuh_count": 1,
    "anak_yatim_amount": 0, "anak_yatim_count": 0,
    "wakaf_amount": 50000, "wakaf_count": 1,
    "taqurma_amount": 0, "taqurma_count": 0,
    "grand_total": 2150000, "grand_count": 2
  },
  "items": [
    {
      "data_no": 1, "business_area_code": "1000", "business_area_desc": "KANTOR PUSAT",
      "employee_number": "19800101", "employee_name": "BUDI SANTOSO",
      "birth_place": "BANDUNG", "work_area_name": "JAKARTA", "mobile_phone": "08123456789",
      "birth_date": "1980-01-01 00:00:00", "gender": "L", "marital_status": "K",
      "position": "STAF", "organization_unit": "KEUANGAN",
      "zakat_amount": 1000000, "infaq_amount": 300000, "anak_asuh_amount": 100000,
      "anak_yatim_amount": 0, "wakaf_amount": 50000, "taqurma_amount": 0,
      "total_amount": 1450000
    }
  ]
}
```

⚠ **URL FE tidak cocok dengan BFF** (lihat Catatan review #2): parse memanggil `/api/transaction/upload/hc-zis/parse` dan submit/template memanggil `/api/finance/upload/collection/hc-zis/*`, padahal BFF hanya menyediakan `/api/finance/upload/hc-zis/{parse,submit,batches…}` (`upload.py:142,163,183,211,224,245`). Tidak ada route template di BFF maupun api-python. FE membaca `result.id`, sedangkan backend mengembalikan `submission_id` (`router.py:73`).

<a id="cell-a5"></a>
### Cell A5 · Daftar, detail, ubah tanggal, hapus

| Aksi FE | Request (sesuai kode FE) | Request yang ada di BFF |
|---|---|---|
| Muat daftar (`UploadZisRoutineListView.vue:109`) | `GET /api/transaction/upload/hc-zis/batches?page&limit&date_from&date_to&batch_period_desc` | `GET /api/finance/upload/hc-zis/batches` (`upload.py:183`) |
| Detail (baris 130) | `GET /api/transaction/upload/hc-zis/batches/{id}` | `GET /api/finance/upload/hc-zis/batches/{id}` (`:211`) |
| Ubah tanggal (baris 156-159) | `PUT …/batches/{id}/date` body `{tanggal_transaksi}` | `PUT /api/finance/upload/hc-zis/batches/{id}/date` (`:224`) |
| Hapus (baris 184) | `DELETE …/batches/{id}` | `DELETE /api/finance/upload/hc-zis/batches/{id}` (`:245`) |

⚠ Seluruh path FE daftar memakai prefix `/api/transaction/…` (tidak ada di BFF). Tipe `Batch` di FE memakai field `id`, `tanggal_transaksi`, `total_record`, `grand_total`, `status`, `created_at`, `created_by`, sedangkan `HCZisBatchSummary` mengembalikan `batch_id`, `grand_count`, `submission_status`, `upload_user_id`, `upload_date` (`schema.py:75-86`) dan membungkus daftar dalam `rows`/`pagination` di dalam `data`. Ketidakcocokan ini perlu diverifikasi langsung di layar.

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

Sumber `bff-api/app/modules/finance/upload.py`. Cabang: `_branch_for_session` (`:135-139`) → `''` bila `branch_access='all'`, selain itu `primary_branch`.

| Method + path (prefix `/api/finance`) | Dependency | Aksi `require_menu` | Diteruskan ke api-python | Baris |
|---|---|---|---|---|
| `POST /upload/hc-zis/parse` | `require_menu('finance.upload.zis_routine', action='view')` | view | `post_multipart_api_python` + `read_upload(EXCEL_EXT)`; param `tanggal_transaksi`, `branch_code` | 142-160 |
| `POST /upload/hc-zis/submit` | `require_menu('finance.upload.zis_routine')` | tambah (POST) | body `session_json`; param `user_id`, `branch_code` | 163-180 |
| `GET /upload/hc-zis/batches` | `require_menu('finance.upload.zis_routine_list')` | view | param paging/filter + `branch_code` | 183-208 |
| `GET /upload/hc-zis/batches/{id}` | `require_menu('…list')` | view | `branch_scope(request)` | 211-221 |
| `PUT /upload/hc-zis/batches/{id}/date` | `require_menu('…list')` | edit (PUT) | body + `branch_scope` + `user_id`, `branch_code` | 224-242 |
| `DELETE /upload/hc-zis/batches/{id}` | `require_menu('…list')` | hapus (DELETE) | `branch_scope` + `user_id`, `branch_code` | 245-262 |

Catatan:
- Timeout `internal_client` 30 s untuk submit/PUT/DELETE. Submit dengan ribuan baris membawa seluruh `items` dalam body dan disimpan sebagai JSONB submission.
- `GET /batches` meneruskan `branch_code` (bukan `branch_scope`); untuk `branch_access='all'` nilai `''` → tanpa filter cabang (`service.py:143`).
- ⚠ Docstring PUT berbunyi "hanya status DRAFT/REJECTED" dan DELETE "hanya status DRAFT" (`upload.py:230,251`), tetapi **tidak ada kode** yang memeriksa status batch/submission (lihat B4).
- Entity `hc_zis_*` **tidak terdaftar** di `_ENTITY_MENU` BFF (`monitoring.py:16`), sehingga detail submission lewat `get_submission` memakai `menu_key_override`/fallback; cek di [00-authorization.md](00-authorization.md#cell-b3).

<a id="cell-b2"></a>
### Cell B2 · Model input

`schema.py`:

| Model | Field (tipe) | Baris |
|---|---|---|
| `HCZisItem` | `data_no:int`, `business_area_code:str`, `business_area_desc`, `employee_number:str`, `employee_name:str`, `birth_place`, `work_area_name`, `mobile_phone`, `birth_date` (str, ISO atau kosong), `gender` (L/P), `marital_status` (K/B/S), `position`, `organization_unit`, `zakat_amount`, `infaq_amount`, `anak_asuh_amount`, `anak_yatim_amount`, `wakaf_amount` ("stored but NOT processed"), `taqurma_amount`, `total_amount` (float) | 9-30 |
| `HCZisTotals` | `*_amount`/`*_count` per jenis dana + `grand_total`, `grand_count` | 33-48 |
| `HCZisSubmitRequest` | `batch_period_desc`, `tanggal_transaksi` (ISO), `namafile`, `totals`, `items[]` | 61-67 |
| `HCZisUpdateDateRequest` | `tanggal_transaksi` (ISO) | 70-72 |

⚠ Tidak ada validator Pydantic: `tanggal_transaksi` hanya `str` (format tidak diperiksa sampai `CAST($2 AS DATE)` di dispatcher), `items` tanpa batas panjang, nominal boleh negatif (diabaikan dispatcher bila ≤ 0).

<a id="cell-b3"></a>
### Cell B3 · Parse & validasi file

Entry: `router.py:17-60` → `service.parse_and_validate` (`service.py:18-36`) → `parse_hc_zis_file_async` (`parse.py:291-293`, `asyncio.to_thread`).

1. Ekstensi harus `xls`/`xlsx` (`router.py:32-38`), selain itu 400 `INVALID_FORMAT`. BFF juga membatasi lewat `read_upload(allowed_ext=EXCEL_EXT)`.
2. `.xlsx` (`parse.py:47-167`, openpyxl `data_only=True`): `batch_period_desc` = sel **B2** (`ws.cell(2,2)`), kosong → `ValueError` "Periode batch (cell B2) tidak ditemukan". Baris data mulai **baris 8**; berhenti (`break`) pada baris pertama dengan kolom 6 (NIP) kosong.
3. `.xls` (`parse.py:170-277`, xlrd): indeks 0-based setara (B2 = `cell_value(1,1)`, mulai baris `range(7, nrows)`).
4. Pemetaan kolom (1-based, `.xlsx`):

| Kolom | Field | Normalisasi |
|---|---|---|
| 3 | `business_area_code` | `str().strip()` |
| 4 | `business_area_desc` | idem |
| 6 | `employee_number` | idem; kosong = akhir data |
| 8 | `employee_name` | idem |
| 10 / 11 / 12 | `birth_place` / `work_area_name` / `mobile_phone` | idem |
| 13 | `birth_date` | `str(cell)` apa adanya (⚠ bukan ISO bila sel bertipe tanggal: `2026-01-01 00:00:00`) |
| 14 | `gender` | `_normalize_gender` (`parse.py:23-30`): mengandung `MALE` tanpa `FEMALE` → `L`, selain itu `P`; selain itu `''` |
| 15 | `marital_status` | `_normalize_marital_status` (`:33-44`): `MARR`→`K`, `SINGLE`→`B`, `DIVC`/`WIDOW`/`WDOWER`→`S` |
| 16 / 17 | `position` / `organization_unit` | `str().strip()` |
| 18-23 | `zakat`, `infaq`, `anak_asuh`, `anak_yatim`, `wakaf`, `taqurma` | `_to_float(...) * -1` (`:13-20`, koma dibuang; nilai di file bernilai negatif) |

5. `total_amount` per baris = jumlah enam nominal; `totals.*_count` menghitung baris dengan nominal `!= 0`; `grand_count = len(items)`.
6. `parse_and_validate` mengisi `tanggal_transaksi` dan `namafile` ke hasil, lalu SQL (read-only):

```sql
SELECT 1 FROM transaction.humancapitalbatch WHERE batchperioddesc = $1   -- service.py:29-32
```

Ada → `is_duplicate = true` (tetap HTTP 200, `router.py:44-49`).

⚠ Tidak ada validasi: NIP duplikat dalam satu file, nominal nol seluruhnya, format tanggal lahir, tanggal transaksi di periode tertutup. `is_duplicate` hanya peringatan; server tidak menolak submit duplikat (lihat B4).

<a id="cell-b4"></a>
### Cell B4 · Simpan submission (upload, ubah tanggal, hapus)

Tidak ada validasi server selain skema Pydantic. Ketiganya memanggil `otorisasi_svc.save_and_submit(entity_type, module='transaksi', payload, user_id, branch_code)` — lihat [00-authorization.md](00-authorization.md#cell-b3). Karena tidak ada entri `ENTITY_TRANSACTION_CODE`, `get_user_limit_for_entity` mengembalikan 0.0 (`service.py:533-537`) dan `_decide_and_finalize` tidak pernah *bypass* → submission berstatus **PENDING** menunggu supervisor.

| Fungsi | Entity | Payload tersimpan | Pemeriksaan | Baris |
|---|---|---|---|---|
| `submit_upload` | `hc_zis_upload` | `req.model_dump()` (isi persis payload A4) | tidak ada (duplikat tidak dicek) | `service.py:39-53` |
| `submit_update_date` | `hc_zis_update_date` | `{batch_id, batch_period_desc, tanggal_lama, tanggal_baru}` | `SELECT` batch + `add_branch_filter(…,'branchcode',scope_branch)`; tidak ada → `ValueError` → 404 | `service.py:91-125` |
| `submit_delete` | `hc_zis_delete` | `{batch_id, batch_period_desc, transaction_date}` | idem | `service.py:56-88` |

SQL cek batch (`service.py:66-72`, `103-109`):

```sql
SELECT batchid, batchperioddesc, CAST(transactiondate AS VARCHAR) AS transactiondate
FROM transaction.humancapitalbatch WHERE batchid = $1   -- + AND branchcode = $2 bila scope_branch terisi
```

Efek DB fase ini hanya pada `otorisasi.submission` (INSERT oleh `save_and_submit`, lihat 00). Seed `otorisasi.entity_config` (`seed-otorisasi-hc-zis-config.sql:7-9`): ketiga entity `module='keuangan'`, `approver menu 'keuangan.monitoring.otorisasi'` — ⚠ key lama (bukan `finance.monitoring.authorization`); verifikasi isi aktual `entity_config` di DB sebelum dipakai (bagian Catatan review).

⚠ Tidak ada pemeriksaan: submission `hc_zis_delete`/`hc_zis_update_date` ganda untuk batch yang sama, batch yang sudah dihapus lewat submission lain, submit `hc_zis_upload` duplikat untuk `batch_period_desc` yang sama.

<a id="cell-b5"></a>
### Cell B5 · Dispatch upload (`create_from_payload`)

Sumber `commit.py:290-398`. Fungsi dipanggil `execute_dispatch` ([00 · B5](00-authorization.md#cell-b5)) dengan `user_id` = maker submission dan `branch_code` dari submission. Koneksi diambil dari `pool.acquire()`; **tidak ada transaksi pembungkus**:

```text
bank_params = _load_bank_params(conn)                       # B5.1 (gagal → ValueError, tidak ada tulisan)
async with conn.transaction(): INSERT humancapitalbatch      # B5.2   (commit sendiri)
for item in items:
    total = Σ lima nominal (wakaf tidak dihitung)
    if total <= 0: continue
    async with conn.transaction():                          # satu transaksi per baris
        INSERT humancapitalbatchitem                        # B5.3
        _get_or_create_donor                                # B5.4
        _commit_hc_item → per fund_def (5 jenis):           # B5.5–B5.9
            transaction, journalblock, journal,
            transactionitem C + accounttransactionitem D, UPDATE financialaccount,
            donortotalfund, journalitem 1,
            transactionitem D + accounttransactionitem C, UPDATE financialaccount,
            journalitem 2, UPDATE transaction.journalno,
            UPDATE humancapitalbatchitem (isprocessed, transactionid, donorid)
return batch_id
```

Daftar jenis dana (`commit.py:13-20`):

| Field | `product_key` | `fund_entity` | `bank_param` |
|---|---|---|---|
| `amountzakat` | `ZakatProfesi` | 1 | `BANKZAKAT` |
| `amountinfaq` | `Infaq` | 2 | `BANKINFAQ` |
| `amountanakasuh` | `AnakAsuh` | 2 | `BANKASUH` |
| `amountanakyatim` | `AnakYatim` | 2 | `BANKYATIM` |
| `amountqurban` | `TitipanQurban` | 2 | `BANKQURBAN` |
| *(wakaf)* | — | 3 | **dilewati** (komentar `:19`) |

`product_id` dari `PRODUCT_ID_MAP` (di-*import* dari `collection/schema.py`, `commit.py:22`; sama dengan [09](09-upload-collection.md)).

#### B5.1 · Parameter bank (`_load_bank_params`, `commit.py:25-38`)

```sql
SELECT kode_parameter, nilai_parameter_string
FROM transaction.parameterglobal
WHERE kode_parameter = ANY($1::varchar[])   -- BANKZAKAT, BANKINFAQ, BANKASUH, BANKYATIM, BANKQURBAN
```

Salah satu kosong/tidak ada → `ValueError("Parameter bank belum dikonfigurasi: [...]")` → dispatcher gagal sebelum ada tulisan (submission kembali PENDING + `dispatch_error`, lihat 00). Hasil: `params[key] = accountno bank`.

#### B5.2 · Header batch (`commit.py:305-316`) — INSERT

```sql
INSERT INTO transaction.humancapitalbatch
 (batchperioddesc, transactiondate, uploaduserid, uploaddate, namafile, branchcode, grandtotal, totalrecord)
VALUES ($1, CAST($2 AS DATE), $3, NOW(), $4, $5, $6, $7)
RETURNING batchid
```

| Kolom | Sumber |
|---|---|
| `batchperioddesc` | `payload.batch_period_desc` |
| `transactiondate` | `payload.tanggal_transaksi` (CAST DATE; format salah → error) |
| `uploaduserid` | `user_id` (maker) |
| `uploaddate` | `NOW()` |
| `namafile` | `payload.namafile` |
| `branchcode` | `branch_code` submission (⚠ `''` bila maker `branch_access='all'`) |
| `grandtotal` | `payload.totals.grand_total` (dari klien; termasuk wakaf) |
| `totalrecord` | `len(items)` (termasuk baris yang kemudian dilewati) |
| `batchid` | default/sequence kolom; `submissionid` **tidak diisi** (⚠ #7) |

Transaksi DB sendiri, ter-*commit* sebelum baris diproses.

#### B5.3 · Item batch (`commit.py:332-365`) — INSERT per baris

```sql
INSERT INTO transaction.humancapitalbatchitem
 (batchid, datano, businessareacode, businessareadescription, employeenumber, name, birthplace,
  workareaname, mobilephone, birthdate, gender, maritalstatus, position, organizationalunit,
  amountzakat, amountinfaq, amountanakasuh, amountanakyatim, amountwakaf, amountqurban, totalamount)
VALUES ($1..$9, CASE WHEN $10 = '' THEN NULL ELSE CAST($10 AS DATE) END, $11..$21)
RETURNING batchitemid
```

| Kolom | Sumber payload |
|---|---|
| `batchid` | `batch_id` dari B5.2 |
| `datano` | `data_no` |
| `businessareacode`, `businessareadescription` | `business_area_code`, `business_area_desc` |
| `employeenumber`, `name` | `employee_number`, `employee_name` |
| `birthplace`, `workareaname`, `mobilephone` | `birth_place`, `work_area_name`, `mobile_phone` |
| `birthdate` | `birth_date` (`''` → NULL, selain itu `CAST AS DATE`; ⚠ nilai `2026-01-01 00:00:00` valid, format lain error) |
| `gender`, `maritalstatus`, `position`, `organizationalunit` | `gender`, `marital_status`, `position`, `organization_unit` |
| `amountzakat`…`amountqurban` | `zakat_amount`, `infaq_amount`, `anak_asuh_amount`, `anak_yatim_amount`, `wakaf_amount`, `taqurma_amount` |
| `totalamount` | Σ lima nominal **tanpa wakaf** (`commit.py:320-326`) |

Baris dengan `total_amount <= 0` dilewati (tidak ada INSERT, `commit.py:327-328`) — termasuk baris yang hanya berisi wakaf. `isprocessed`, `transactionid`, `donorid` diisi kemudian (B5.9).

#### B5.4 · Donor (`_get_or_create_donor`, `commit.py:41-90`) — SELECT, INSERT

```sql
SELECT d.donorid FROM fund.donor d
JOIN fund.individualdonor id ON id.donorid = d.donorid
WHERE id.personalnumber = $1 AND COALESCE(d.status,'A') <> 'N'
ORDER BY d.donorid LIMIT 1                    -- $1 = employee_number
```

Ada → pakai `donorid`. Tidak ada → buat:

```sql
SELECT nextval('fund.seq_donor');  SELECT LPAD(CAST(nextval('fund.seq_donoridgen') AS VARCHAR), 7, '0');
INSERT INTO fund.donor (donorid, donorno, donorname, donorgroup, donortype, status, branchcode, created_at)
VALUES ($1, $2, $3, 'R', 'I', 'A', $4, NOW());
INSERT INTO fund.individualdonor (donorid, personalnumber, isinternalemployee, gender, maritalstatus,
  birthplace, birthdate, mobilephone, position, organizationalunit)
VALUES ($1, $2, 'T', $3, $4, $5, CAST($6 AS DATE), $7, $8, $9)
```

| Kolom | Sumber |
|---|---|
| `donor.donorno` | `'P' + LPAD(seq_donoridgen, 7)` |
| `donor.donorname` | `name` atau NIP atau `'KARYAWAN'` |
| `donor.donorgroup / donortype / status` | konstanta `'R'` / `'I'` / `'A'` |
| `donor.branchcode` | `branch_code` submission |
| `individualdonor.personalnumber` | NIP |
| `individualdonor.isinternalemployee` | konstanta `'T'` |
| lainnya | field item (kosong → `''`; `birthdate` kosong → NULL) |

⚠ Pembuatan donor memakai `fund.seq_donoridgen` (berbeda dengan Multi Bank yang memakai `fund.custom_idgen`). Pencarian hanya berdasar NIP; donor yang sudah ada **tidak diperbarui** (nama/telepon lama dipertahankan).

#### B5.5 · Transaksi (`_commit_hc_item`, `commit.py:131-193`) — INSERT per jenis dana

Prasyarat per jenis dana; bila **salah satu** gagal, jenis dana itu di-`continue` **tanpa pesan/error** (⚠ #5): `amount > 0`; `product_id` ada di `PRODUCT_ID_MAP`; `bank_params[bank_param]` ada; `_collection_account` ada; `cashaccount` ada.

Rekening kolektif (`commit.py:93-105`) dan kas (`:165-168`):

```sql
SELECT pa.accountno FROM transaction.productaccount pa
JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
WHERE pa.productid = $1 AND fa.branchcode = $2 AND fa.financialaccounttype = 'P'
  AND COALESCE(fa.status,'A') = 'A' ORDER BY pa.accountno LIMIT 1;

SELECT accountno, cashcode FROM transaction.cashaccount WHERE bankaccountno = $1 OR accountno = $1 LIMIT 1;
```

Penomoran: `transactionno = 'BPZIS-{tahun}-{seq:07d}'` dari `nextval('transaction.seq_transactionnumber')`; `journal_no = 'J{branch}-{tahun}-{jseq:07d}'` dari `nextval` **yang sama** (`seq_transactionnumber`) — tahun = tahun UTC saat dispatch (⚠ bukan tahun `tanggal_transaksi`).

```sql
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate, description, inputer, transactioncode, channelcode,
  branchcode, authstatus, isposted, batchid, donorid, donorname, amount, currencycode, transactionno)
VALUES ($1, $2, $3, $2, $4, $5, 'SD002', 'A', $6, 'A', 'T', $7, $8, $9, $10, 'IDR', $11)
```

| Kolom | Sumber |
|---|---|
| `transactionid` | `nextval('transaction.seq_transaction')` |
| `transactiondate`, `transactiontime`, `actualdate` | `now` (UTC saat dispatch) — ⚠ **bukan** `payload.tanggal_transaksi` (#6) |
| `description` | `'HC ZIS {nama} {product_key}'` |
| `inputer` | `user_id` (maker) |
| `transactioncode` / `channelcode` | `'SD002'` / `'A'` |
| `branchcode` | `branch_code` submission |
| `authstatus` / `isposted` | `'A'` / `'T'` (langsung efektif) |
| `batchid` | `batch_id` (B5.2) |
| `donorid`, `donorname` | donor (B5.4), nama item |
| `amount` | nominal jenis dana |
| `transactionno` | `BPZIS-…` |
| `journalno` | diisi akhir dengan UPDATE (B5.9) |

#### B5.6 · Blok & header jurnal (`commit.py:196-214`) — INSERT

```sql
INSERT INTO transaction.journalblock (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1, 'Transaction', $2, $3, 'CORE', 'SD002');   -- $1 = nextval('transaction.seq_journalblock'), $2 = trx_id

INSERT INTO transaction.journal
 (journal_no, journal_type, journal_date, journal_date_posting, transaction_date, description,
  userid_create, userid_posting, is_posted, status, journal_state, branch_code,
  source_app, source_app_class, source_app_ref, lastitemno)
VALUES ($1, 'SD002', $2, $2, $2, $3, $4, $4, 'T', 'C', 'C', $5, 'CORE', 'Transaction', $6, 2);
```

`journal_date*`/`transaction_date` = `now`; `source_app_ref = str(trx_id)`; `lastitemno = 2`. ⚠ `fl_accountingperiode`/`fl_accountingyear` **tidak diisi** pada INSERT (hanya diisi oleh dispatcher ubah tanggal, B7).

#### B5.7 · Item kredit (dana) + saldo + total donor (`commit.py:216-245`)

```sql
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode, mutationtype, amount,
  transactionitemtype, description, refaccountno, accountcode)
VALUES ($1, $2, $3, 'IDR', 'C', $4, 'A', $5, $6, $6);                 -- $1 = nextval('seq_transactionitem'), $6 = rekening kolektif

INSERT INTO transaction.accounttransactionitem (transactionitemid, accounttitype, accountno, fundentity, donorid, isupdatebalance)
VALUES ($1, 'D', $2, $3, $4, 'T');

UPDATE transaction.financialaccount SET balance = COALESCE(balance,0) + $2 WHERE accountno = $1;   -- rekening kolektif

-- _upsert_donor_total_fund (commit.py:108-128): SELECT totalfundid ... lalu UPDATE (+amount) atau INSERT
INSERT INTO fund.donortotalfund (totalfundid, donorid, fundentity, totalamount) VALUES (nextval('fund.seq_donortotalfund'), $2, $3, $4);

INSERT INTO transaction.journalitem
 (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit, description, branch_code,
  valuta_code, journalitemtype, userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1, 1, $2, 0, $3, $4, $5, 'IDR', 'V', $6, $7, 'DonorTransactionItem', $8);
```

| Kolom | Sumber |
|---|---|
| `transactionitem.mutationtype` | `'C'` (kredit dana) |
| `accounttransactionitem.accounttitype` | `'D'` (produk/donasi) |
| `accounttransactionitem.fundentity` | 1 zakat, 2 infaq/asuh/yatim/qurban |
| `journalitem.journalitem_no` | 1; `amount_credit = amount` |

Saldo dan `donortotalfund` memakai pembaruan **relatif** (`balance + amount`). Pola select-lalu-update `donortotalfund` tidak terkunci (race antar dispatcher paralel, sama seperti [09](09-upload-collection.md)).

#### B5.8 · Item debit (kas) + saldo (`commit.py:247-274`)

```sql
INSERT INTO transaction.transactionitem (…, mutationtype, …) VALUES ($1, $2, $3, 'IDR', 'D', $4, 'A', $5, $6, $6);  -- $6 = cash_accountno
INSERT INTO transaction.accounttransactionitem (transactionitemid, accounttitype, accountno, isupdatebalance)
VALUES ($1, 'C', $2, 'T');
UPDATE transaction.financialaccount SET balance = COALESCE(balance,0) + $2 WHERE accountno = $1;       -- kas bertambah
INSERT INTO transaction.journalitem (…) VALUES ($1, 2, $2, $3, 0, $4, $5, 'IDR', 'V', $6, $7, 'AccountTransactionItem', $8);
```

⚠ `accounttitype` untuk sisi kas = `'C'`; pola lain di sistem memakai `'A'` untuk akun bank (mis. [09](09-upload-collection.md), [10](10-upload-zis-multi-bank.md)). `delete_from_payload` bergantung hanya pada `'D'` untuk membalik `donortotalfund`, jadi dampaknya terbatas, tetapi laporan yang memfilter `accounttitype='A'` tidak akan melihat sisi kas transaksi HC ZIS. Verifikasi di DB.

#### B5.9 · Penutupan transaksi & tandai item (`commit.py:276-287`) — UPDATE

```sql
UPDATE transaction.transaction SET journalno = $2 WHERE transactionid = $1;
UPDATE transaction.humancapitalbatchitem SET isprocessed = 'Y', transactionid = $2, donorid = $3 WHERE batchitemid = $1;
```

⚠ Karena satu item bisa menghasilkan hingga **5 transaksi** (satu per jenis dana) tetapi `humancapitalbatchitem.transactionid` hanya satu kolom, **hanya transaksi jenis dana terakhir** yang tersimpan (#4). Dispatcher hapus/ubah tanggal hanya melihat transaksi itu; transaksi jenis dana lain tidak terbalik/terubah.

Urutan, transaksi, kunci, idempotensi:
- Urutan per jenis dana: `transaction` → `journalblock` → `journal` → `transactionitem C` → `accounttransactionitem D` → saldo dana → `donortotalfund` → `journalitem 1` → `transactionitem D` → `accounttransactionitem C` → saldo kas → `journalitem 2` → `journalno` → `batchitem`.
- Batas transaksi: header sendiri (B5.2), lalu satu transaksi per **baris** (B5.3-B5.9, seluruh jenis dana satu baris atomik). Tidak ada transaksi seluruh batch.
- Kunci: tidak ada `FOR UPDATE`; saldo memakai pembaruan relatif.
- Idempotensi: **tidak ada**. Dispatch ulang (mis. submission kembali PENDING lalu di-approve lagi, lihat 00) akan INSERT `humancapitalbatch` baru dan memposting ulang transaksi — kegagalan di tengah baris meninggalkan header + sebagian baris ter-*commit* (#3). `dispatch_started_at` di `otorisasi.submission` hanya melindungi dari klaim ganda, bukan dari efek parsial.

<a id="cell-b6"></a>
### Cell B6 · Dispatch hapus batch (`delete_from_payload`)

Sumber `commit.py:401-456`; payload `{batch_id, batch_period_desc, transaction_date}`. `batch_id` kosong → `ValueError`.

```sql
SELECT batchitemid, transactionid FROM transaction.humancapitalbatchitem WHERE batchid = $1;   -- di luar transaksi
```

Lalu, dalam **satu `conn.transaction()`**, untuk tiap `transactionid` terkumpul (hanya satu per item, lihat ⚠ #4):

| # | SQL | Jenis |
|---|---|---|
| 1 | `UPDATE financialaccount fa SET balance = COALESCE(fa.balance,0) - CAST(ti.amount AS numeric) FROM transactionitem ti JOIN accounttransactionitem ati … WHERE ti.transactionid=$1 AND ati.accountno=fa.accountno AND ati.isupdatebalance='T'` | U (saldo dana & kas dibalik) |
| 2 | `UPDATE fund.donortotalfund dtf SET totalamount = COALESCE(dtf.totalamount,0) - CAST(ti.amount AS numeric) FROM … WHERE ti.transactionid=$1 AND ati.accounttitype='D' AND dtf.donorid=ati.donorid AND dtf.fundentity=ati.fundentity` | U |
| 3 | `SELECT journalno FROM transaction.transaction WHERE transactionid=$1`, lalu `DELETE journalitem WHERE fl_journal=$1`, `DELETE journalblock WHERE journal_no=$1`, `DELETE journal WHERE journal_no=$1` | D |
| 4 | `DELETE accounttransactionitem WHERE transactionitemid IN (SELECT … FROM transactionitem WHERE transactionid=$1)`, `DELETE transactionitem WHERE transactionid=$1`, `DELETE transaction WHERE transactionid=$1` | D |

Setelah loop: `DELETE transaction.humancapitalpassedreport WHERE batchid=$1`, `DELETE transaction.humancapitalbatchitem WHERE batchid=$1`, `DELETE transaction.humancapitalbatch WHERE batchid=$1`.

⚠ Tidak ada filter cabang pada dispatcher (dipercayakan pada cek di `submit_delete`); tidak ada `transhistoryofchanges`; donor yang dibuat saat upload **tidak** dihapus; batch tanpa `transactionid` (belum terposting) tetap dihapus tanpa pembalikan. Karena dispatcher hanya mengikuti `humancapitalbatchitem.transactionid`, transaksi jenis dana lain milik batch yang sama (selain yang tersimpan, ⚠ #4) **tidak terhapus** dan saldonya tidak dibalik — tetapi `transaction.batchid` masih menunjuk batch yang sudah hilang (tidak ada FK terverifikasi di dev; periksa).

<a id="cell-b7"></a>
### Cell B7 · Dispatch ubah tanggal (`update_date_from_payload`)

Sumber `commit.py:459-502`; payload `{batch_id, batch_period_desc, tanggal_lama, tanggal_baru}`. `new_year`/`new_month` diambil dari `split('-')` string `tanggal_baru`.

```sql
SELECT transactionid FROM transaction.humancapitalbatchitem WHERE batchid=$1 AND transactionid IS NOT NULL;   -- di luar transaksi
-- dalam satu conn.transaction(), per transactionid:
UPDATE transaction.transaction SET actualdate = CAST($2 AS DATE), transactiondate = CAST($2 AS DATE) WHERE transactionid = $1;
SELECT journalno FROM transaction.transaction WHERE transactionid = $1;
UPDATE transaction.journal SET journal_date = CAST($2 AS DATE), journal_date_posting = CAST($2 AS DATE),
       fl_accountingperiode = $3, fl_accountingyear = $4 WHERE journal_no = $1;     -- $3 = bulan, $4 = tahun
-- setelah loop:
UPDATE transaction.humancapitalbatch SET transactiondate = CAST($2 AS DATE) WHERE batchid = $1;
```

| Kolom diubah | Nilai baru |
|---|---|
| `transaction.actualdate`, `transactiondate` | `tanggal_baru` |
| `journal.journal_date`, `journal_date_posting` | `tanggal_baru` |
| `journal.fl_accountingperiode` / `fl_accountingyear` | bulan / tahun `tanggal_baru` |
| `humancapitalbatch.transactiondate` | `tanggal_baru` |

⚠ `journal.transaction_date` dan `transaction.transactiontime` **tidak** diubah. Tidak ada pemeriksaan periode tertutup, tidak ada `transhistoryofchanges`. Seperti B6, hanya transaksi yang tersimpan di `humancapitalbatchitem.transactionid` yang diubah (⚠ #4). Tidak ada pemeriksaan bahwa `tanggal_baru` valid sebelum `CAST` (format salah → error → submission kembali PENDING + `dispatch_error`).

<a id="cell-b8"></a>
### Cell B8 · Hasil & error

| Kondisi | Hasil | Sumber |
|---|---|---|
| Ekstensi bukan xls/xlsx | 400 `INVALID_FORMAT` | `router.py:34-38` |
| Sel B2 kosong / format tidak didukung | 400 `PARSE_ERROR` | `parse.py:59-60,180-181,288`; `router.py:51-55` |
| Error lain saat parse | 500 `SERVER_ERROR` | `router.py:56-60` |
| Submit sukses | 200 `{submission_id, status:"PENDING", kode_entri, entity_type}` | `router.py:72-77,166-171,198-203` |
| Submit gagal (apa pun) | 400 `SUBMIT_ERROR` (upload) / `UPDATE_ERROR` / `DELETE_ERROR`; batch tidak ditemukan → 404 `NOT_FOUND` | `router.py:78-82,173-182,205-214` |
| Detail tidak ada / beda cabang | 404 `NOT_FOUND` | `router.py:137-141` |
| Daftar/detail gagal | 500 `LIST_ERROR` / `DETAIL_ERROR` | `router.py:120-124,145-149` |
| Parameter bank belum ada | dispatcher `ValueError` → submission kembali PENDING + `dispatch_error` | `commit.py:36-37`; [00](00-authorization.md#cell-b5) |
| Rekening/produk/kas tidak ketemu untuk satu jenis dana | **dilewati diam-diam**, tanpa error | `commit.py:152-173` |
| Error di tengah baris | transaksi baris itu di-rollback; header + baris sebelumnya tetap ter-*commit* | `commit.py:305-396` |

---

## Matriks skenario → data terbentuk

| Skenario | humancapitalbatch | humancapitalbatchitem | donor | transaction + jurnal | financialaccount / donortotalfund |
|---|---|---|---|---|---|
| Baris dengan zakat + infaq (NIP baru) | 1 (per batch) | 1 | 1 `donor` + 1 `individualdonor` | 2 transaksi `SD002` (zakat, infaq), masing-masing 1 jurnal 2 baris | saldo kolektif & kas bertambah per jenis; `donortotalfund` fundentity 1 dan 2 |
| NIP sudah ada | idem | 1 | tidak ada baru | idem | idem |
| Baris hanya wakaf (total ≤ 0 tanpa wakaf) | idem | **tidak dibuat** | tidak | tidak | tidak |
| Baris dengan wakaf + zakat | idem | 1 (`amountwakaf` tersimpan) | idem | hanya transaksi zakat (wakaf dilewati) | hanya zakat |
| Jenis dana tanpa rekening kolektif/kas | idem | 1 | idem | jenis itu **dilewati** | tidak berubah |
| Parameter bank belum lengkap | tidak dibuat | tidak | tidak | tidak | dispatcher gagal, submission PENDING + `dispatch_error` |
| Submit hapus disetujui | DELETE | DELETE | donor **tetap** | DELETE (hanya `transactionid` tersimpan) | saldo & `donortotalfund` dikurangi untuk transaksi itu |
| Submit ubah tanggal disetujui | `transactiondate` baru | tidak berubah | tidak | `transactiondate`/`actualdate`/jurnal pada transaksi tersimpan | tidak berubah |
| Submit upload ditolak (REJECTED) | tidak dibuat | tidak | tidak | tidak | tidak |

---

## Keterlacakan

| Layer | Artefak | Lokasi |
|---|---|---|
| FE | Route | `routes.ts:328-339` |
| FE | Menu | `menu.ts:92-93`, `menu-keys.ts:51-52` |
| FE | Layar | `UploadZisRoutineView.vue`, `UploadZisRoutineListView.vue` |
| BFF | Route | `bff-api/app/modules/finance/upload.py:129-262` |
| api-python | Router | `upload/hc_zis/router.py:17-214` |
| api-python | Service | `upload/hc_zis/service.py:18-318` |
| api-python | Parse / schema | `upload/hc_zis/parse.py`, `schema.py` |
| api-python | Dispatcher | `upload/hc_zis/commit.py:290` (upload), `:401` (hapus), `:459` (ubah tanggal) |
| Registrasi | `register_dispatcher` | `monitoring/authorization/service.py:31-35` |
| Seed | `otorisasi.entity_config` | `infra/db/migrations/seed/seed-otorisasi-hc-zis-config.sql:7-9` |
| Test | E2E | `testing/api-e2e/e2e-upload-zis-rutin.sh` (⚠ memakai path lama `/api/transaksi/upload/hc-zis/*`) |

---

## Catatan review

1. ⚠ **Skema dev DB tidak cocok dengan SQL kode.** Pada `mziss_laz_dev` (diperiksa read-only lewat `information_schema`), `transaction.humancapitalbatch` tidak memiliki kolom `branchcode`, `grandtotal`, `totalrecord`, `submissionid` yang dipakai INSERT (`commit.py:307-311`) dan SELECT daftar/detail (`service.py:161-178,211-228`); sejumlah kolom/sequence lain yang dipakai dispatcher juga tidak ditemukan di dev. Tidak diverifikasi pada DB produksi — bila produksi sama, dispatch upload dan daftar akan gagal. Konfirmasi skema produksi sebelum menganggap alur ini berjalan.
2. ⚠ **URL FE tidak sama dengan BFF** (A4, A5): parse/daftar/detail/ubah tanggal/hapus memakai `/api/transaction/upload/hc-zis/*`; submit/template memakai `/api/finance/upload/collection/hc-zis/*`; BFF hanya `/api/finance/upload/hc-zis/*`. Tidak ada route template. FE membaca `result.id`, backend mengembalikan `submission_id`. Bentuk respons daftar (`rows`/`batch_id`/`grand_count`) juga berbeda dari tipe `Batch` di FE. Fitur kemungkinan tidak berfungsi dari UI; E2E lama memakai `/api/transaksi/...`.
3. ⚠ **Dispatch tidak atomik** (B5): header batch ter-*commit* terpisah dan tiap baris punya transaksi sendiri. Kegagalan di tengah → submission kembali PENDING; approve ulang membuat header baru + memposting ulang baris yang sudah masuk (**posting ganda**). Tidak ada kunci idempotensi per `batch_period_desc`.
4. ⚠ **`humancapitalbatchitem.transactionid` hanya menyimpan transaksi jenis dana terakhir** (B5.9), padahal satu baris dapat menghasilkan sampai 5 transaksi. Hapus batch (B6) dan ubah tanggal (B7) hanya menyentuh transaksi itu; transaksi lain tetap ada dan saldonya tidak dibalik.
5. ⚠ **`continue` senyap** bila parameter bank/produk/rekening kolektif/kas tidak ditemukan (`commit.py:152-173`): jenis dana hilang tanpa error, `isprocessed='Y'` tetap diset bila ada jenis lain yang berhasil, dan `grandtotal` header tetap termasuk nominalnya.
6. ⚠ **Tanggal transaksi = waktu dispatch**, bukan `payload.tanggal_transaksi` (`commit.py:143,190`); `journal_date` juga `now`. Tahun penomoran `BPZIS-`/`J…` juga tahun UTC saat dispatch. Hanya `humancapitalbatch.transactiondate` yang memakai tanggal input user; ubah tanggal (B7) menyelaraskan sesudahnya.
7. ⚠ **`submissionid` tidak pernah ditulis** ke `humancapitalbatch`, sementara daftar/detail melakukan `LEFT JOIN otorisasi.submission o ON o.id = h.submissionid` (`service.py:173,223`) → `submission_status` selalu NULL.
8. ⚠ **`is_duplicate` tidak ditegakkan** (B3/B4): submit dengan `batch_period_desc` yang sama diterima; dispatcher tidak memeriksa.
9. ⚠ **`grandtotal` dari klien** (`totals.grand_total`) dan termasuk wakaf, sementara posting hanya lima jenis dana; `totalamount` item tidak termasuk wakaf. Total header dan total transaksi bisa berbeda.
10. ⚠ Tidak ada `transhistoryofchanges` untuk upload/hapus/ubah tanggal (berbeda dengan Multi Bank).
11. ⚠ `accounttransactionitem.accounttitype='C'` untuk sisi kas (B5.8) vs `'A'` di jalur lain.
12. ⚠ Entity `hc_zis_*` tidak ada di `_ENTITY_MENU` BFF (`monitoring.py:16`) dan tidak ada di `ENTITY_TRANSACTION_CODE` → RBAC detail/approve dan limit auto-approve tidak spesifik; seed `entity_config` memakai `module='keuangan'` dan key approver lama `keuangan.monitoring.otorisasi`. Verifikasi isi aktual `otorisasi.entity_config`.
13. ⚠ `birth_date` disimpan `str(sel)` (B3) sehingga sel bertipe tanggal menghasilkan `YYYY-MM-DD HH:MM:SS`; `CAST(... AS DATE)` menerimanya, tetapi teks bebas (mis. `01/01/1980`) menyebabkan dispatcher gagal pada baris itu.
14. ⚠ Docstring BFF PUT/DELETE menyebut pembatasan status DRAFT/REJECTED/DRAFT, tetapi tidak ada kode yang menegakkannya; batch yang sudah dihapus atau yang punya submission hapus/ubah tanggal tertunda masih bisa diajukan lagi (dispatcher hapus kedua akan menghapus 0 baris tanpa error).
15. ⚠ Tombol aksi di daftar memeriksa `finance.upload.zis_routine` sedangkan endpoint BFF memeriksa `finance.upload.zis_routine_list` (A1).
16. Catatan data dev (informasional): kode produk `SD002` memiliki 109.035 baris `transaction` di dev; belum ada baris `humancapitalbatchitem` baru yang memiliki `transactionid`; data lama berasal dari migrasi legacy (165 batch / 807.989 item).
