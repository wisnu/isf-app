# TSD Finance — Upload ZIS Multi Bank (`zis_multi_bank_upload` / `zis_multi_bank_delete` · kode transaksi `SDMULTI`)

| Item | Nilai |
|---|---|
| Dokumen | TSD Finance · Upload ZIS Multi Bank (padanan legacy `fFundCollectionUploadMulti`, TRANS046 upload & TRANS047 hapus) |
| Fungsi | Parse mutasi bank Excel → submit satu *submission* otorisasi berisi seluruh baris → saat AUTHORIZED dispatcher membuat batch, donor baru, transaksi `SDMULTI`, jurnal, saldo. Hapus batch = submission terpisah yang membalik semuanya |
| Portal | Zakat |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | Upload `finance.upload.zis_multi_bank` · Daftar/detail/hapus `finance.upload.zis_multi_bank_list` · approve lewat `finance.monitoring.authorization` (`edit`) |
| `entity_type` | `zis_multi_bank_upload` (kode entri `TRANS046`) · `zis_multi_bank_delete` (`TRANS047`) |
| Kode transaksi | `SDMULTI` (`transaction.transaction.transactioncode`, `journal.journal_type`); mapping limit: `zis_multi_bank_upload → SDMULTI` (`monitoring/authorization/service.py:437`); `zis_multi_bank_delete` **tanpa** mapping limit → selalu PENDING |
| File acuan FE | `web-vue/src/modules/finance/views/upload/zis-multi-bank/{UploadZisMultiBankView,UploadZisMultiBankListView,UploadZisMultiBankDetailView}.vue`, `modules/finance/routes.ts:340-357` |
| File acuan BFF | `bff-api/app/modules/finance/upload.py:264-383` (`zis_multi_bank_router`, prefix `/api/finance/upload/zis-multi-bank`) |
| File acuan api-python | `api-python/app/modules/finance/upload/zis_multi_bank/{router,service,schema,parse,repository,template,commit}.py`; dispatcher didaftarkan di `monitoring/authorization/service.py:38-39` |

Berbeda dengan [09-upload-collection.md](09-upload-collection.md) (jalur batch `P/Q/A/F`), Upload ZIS Multi Bank **memakai mesin otorisasi**
([00-authorization.md](00-authorization.md)). Fase **① sebelum approve**: parse (read-only) lalu `POST /submit` → validasi ulang nominal di server →
`save_and_submit` → `otorisasi.submission` (PENDING, atau langsung dispatch bila total ≤ limit user). Tabel batch/transaksi **belum disentuh**.
Fase **② sesudah approve**: dispatcher `create_from_payload` — **satu transaksi DB untuk seluruh baris** — membuat `batchupload` (langsung `authstatus='A'`),
mendaftarkan donor individu baru (`fund.donor`, `fund.individualdonor`, `fund.custom_idgen`), lalu per baris: `batchuploaditem`, `transaction`, `journalblock`, `journal`,
item kredit per produk, item debit bank, saldo `financialaccount`, akumulasi `fund.donortotalfund` (dua kali: per fund entity dan total `fundentity=0`), `journalitem`, `transhistoryofchanges`.
Penghapusan batch mengikuti pola yang sama dengan dispatcher `delete_from_payload` (tabel sementara `tmp_zmb_tx_group`).

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        F1["UploadZisMultiBankView<br/>file + keterangan → Baca & Validasi → Submit"]
        F2["UploadZisMultiBankListView<br/>filter, paging, hapus"]
        F3["UploadZisMultiBankDetailView<br/>item batch + hapus"]
    end
    subgraph BFF["BFF · bff-api (upload.py)"]
        B1["POST /parse (view) · GET /template"]
        B2["POST /submit (tambah)<br/>inject user_id, branch_code"]
        B3["GET /batches · /batches/{id}<br/>require_menu(list) + branch"]
        B4["DELETE /batches/{id} (hapus)"]
    end
    subgraph API["api-python · upload/zis_multi_bank"]
        P1["parse_upload → _validate_row<br/>[B3]"]
        S1["submit_upload: cek ulang nominal<br/>save_and_submit [B4]"]
        S2["submit_delete: cek batch + pending delete<br/>save_and_submit [B4]"]
        AU["otorisasi: limit? approve? (00-authorization)"]
        D1["create_from_payload [B5.1–B5.9]"]
        D2["delete_from_payload [B6.1–B6.5]"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        T0[("otorisasi.submission")]
        T1[("batchupload · batchuploaditem")]
        T2[("fund.donor · individualdonor · custom_idgen")]
        T3[("transaction · transactionitem · accounttransactionitem<br/>financialaccount · journalblock · journal · journalitem<br/>transhistoryofchanges · fund.donortotalfund")]
    end
    F1 --> B1 --> P1
    F1 --> B2 --> S1 --> T0
    F2 --> B3
    F2 --> B4
    F3 --> B4
    B4 --> S2 --> T0
    T0 --> AU
    AU -- "AUTHORIZED / PROCESSING" --> D1
    AU -- "AUTHORIZED / PROCESSING" --> D2
    D1 --> T1
    D1 --> T2
    D1 --> T3
    D2 --> T3
    D2 --> T1
```

| Fase | Layar | Data yang terbentuk |
|---|---|---|
| ① Parse | Baca & Validasi File | Tidak ada tulisan DB |
| ① Submit upload | Submit untuk otorisasi | 1 baris `otorisasi.submission` (PENDING / auto-AUTHORIZED) |
| ② Dispatch upload | (otorisasi) | batch `A`, donor baru, transaksi + jurnal + saldo (satu transaksi DB) |
| ① Submit hapus | tombol hapus (daftar / detail) | 1 baris `otorisasi.submission` `zis_multi_bank_delete` (selalu PENDING) |
| ② Dispatch hapus | (otorisasi) | pembalikan saldo + DELETE jurnal/transaksi/batch + riwayat `D` |

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & komponen | FE | A1 | A3 |
| [A3](#cell-a3) | Lookup & data awal | FE | A2 | A4 |
| [A4](#cell-a4) | Parse & submit | FE | A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Daftar, detail, hapus | FE | A1 | [B1](#cell-b1) |
| [B1](#cell-b1) | BFF route | BE | A4/A5 | B2 |
| [B2](#cell-b2) | Model input | BE | B1 | B3 |
| [B3](#cell-b3) | Parse & validasi baris | PARSE | B2 | [B4](#cell-b4) |
| [B4](#cell-b4) | Validasi submit & simpan submission | SIMPAN | B3 | [B5](#cell-b5)/[B6](#cell-b6) |
| [B5](#cell-b5) · B5.1–B5.9 | Dispatch upload | DISPATCH | B4 (approve) | [B7](#cell-b7) |
| [B6](#cell-b6) · B6.1–B6.5 | Dispatch hapus batch | DISPATCH | B4 (approve) | [B7](#cell-b7) |
| [B7](#cell-b7) | Hasil & error | HASIL | B3–B6 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Path | Route name | `meta.menu_key` | View |
|---|---|---|---|
| `/finance/upload/zis-multi-bank` | `finance-upload-zis-multi-bank` | `finance.upload.zis_multi_bank` | `UploadZisMultiBankView.vue` |
| `/finance/upload/zis-multi-bank/list` | `finance-upload-zis-multi-bank-list` | `finance.upload.zis_multi_bank_list` | `UploadZisMultiBankListView.vue` |
| `/finance/upload/zis-multi-bank/:id` | `finance-upload-zis-multi-bank-detail` | `finance.upload.zis_multi_bank_list` | `UploadZisMultiBankDetailView.vue` |

Rujukan: `web-vue/src/modules/finance/routes.ts:340-357`; key di `shared/constants/menu-keys.ts:53-54`; sidebar `modules/finance/menu.ts:94-95`.

```python
# ListView & DetailView
{canDelete} = usePermission('finance.upload.zis_multi_bank_list')   # auth.menuActions[key].includes('hapus')
if canDelete:  tampilkan tombol hapus (ikon Trash2 di daftar; tombol di header detail: v-if="detail && canDelete")
```

Seed RBAC (`infra/db/migrations/seed/seed-menu-upload-zis-multi-bank.sql`):

| Menu key | Role : aksi |
|---|---|
| `finance.upload.zis_multi_bank` | ACC, KEU, ADM : `view`, `tambah` |
| `finance.upload.zis_multi_bank_list` | ACC, KEU, SPVKEU, ADM : `view`, `detail`, `hapus`; SPVACC : `view`, `detail` |

| Aksi | Syarat FE | Syarat BFF |
|---|---|---|
| Template (GET) | menu upload | `require_menu(upload)` → `view` |
| Parse | menu upload | `require_menu(upload, action="view")` |
| Submit | tombol aktif bila `canSubmit` | `require_menu(upload)` → `tambah` (POST) |
| Daftar / detail | menu list | `require_menu(list)` → `view` (GET) |
| Hapus | `canDelete` (aksi `hapus`) | `require_menu(list)` → `hapus` (DELETE) |
| Approve / reject | layar Otorisasi ([00](00-authorization.md)) | `finance.monitoring.authorization:edit` (`_require_decider`) |

---

<a id="cell-a2"></a>
### Cell A2 · Layar & komponen

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3)

**`UploadZisMultiBankView.vue`** — fase `idle → preview → submitted`; dua tab: "Data" (`rows`, dipaginasi klien `TablePagination`, 25/halaman) dan "Invalid" (`invalid_rows`).

| Label | v-model / state | Tipe | Wajib | Validasi FE | Komponen |
|---|---|---|---|---|---|
| File Excel (.xls / .xlsx) | `selectedFile` | file | ya | `accept=".xls,.xlsx"`; tombol Baca disabled bila kosong / `parsing` / `submitted` | `<input type="file">` native |
| Keterangan Batch | `description` | teks, `maxlength=200`, CSS `uppercase` | ya | `canSubmit` mensyaratkan `description.trim().length > 0` | `Input` |
| Tombol Baca & Validasi File | `parsing` | – | – | – | `Button` |
| Tombol Reset | – | – | – | tampil bila `phase !== 'idle'` | `Button` |
| Tombol Submit | `submitting` | – | – | `canSubmit = description ≠ '' && rows.length > 0 && summary.total_invalid === 0 && !submitting` | `Button` |
| Tabel preview | `rows: ParsedRow[]`, `summary`, `invalidRows` | – | – | tanggal `dmy()` | tabel + `TablePagination` |

`ParsedRow` di FE (`UploadZisMultiBankView.vue:21-47`): `row_no, bank_account_no, transaction_date, description, reference_no, amount, donor_id, donor_name_from_desc, is_donor_registered, 14 field produk, is_valid, process_message`.

**List** — filter `begin` (default = hari ini − 60 hari) & `end` (`DateField`), `search` (`Input`), tombol Tampilkan (tidak auto-load); paginasi server (`page`, `limit=25`); label "X–Y dari Z batch". Chip status `A` Approved / `Q` Diproses / `F` Gagal / lainnya Pending. Hapus memakai `Modal`.
**Detail** — header batch + tabel item (kolom donor memakai `donor_status`: `0` Default, `1` Terdaftar, `2` Donatur Baru; No Transaksi dari `transaction.transactionno`).

---

<a id="cell-a3"></a>
### Cell A3 · Lookup & data awal

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

Tidak ada lookup saat `mount` pada layar upload. URL FE sesuai route BFF (berbeda dengan dokumen 09).

| Layar | Kapan | Endpoint | Dipakai untuk |
|---|---|---|---|
| Upload | klik Download Template | `GET /api/finance/upload/zis-multi-bank/template` (`downloadBlob`) | unduh `template-upload-zis-multi-bank.xlsx`; toast sukses/gagal |
| Upload | klik Baca & Validasi | `POST /api/finance/upload/zis-multi-bank/parse` (multipart `file`) | preview + ringkasan |
| Daftar | klik Tampilkan / ganti halaman | `GET /api/finance/upload/zis-multi-bank/batches?page&limit&begin&end&search` | daftar batch |
| Detail | `onMounted` | `GET /api/finance/upload/zis-multi-bank/batches/{id}` | header + item |

---

<a id="cell-a4"></a>
### Cell A4 · Parse & submit

> 🧭 Tahap: FE · Dari: [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

```python
def parseFile():                                   # UploadZisMultiBankView.vue:161
    parsing = True; errorMsg = None
    try:
        result = api.upload('/api/finance/upload/zis-multi-bank/parse', FormData(file))
        parsedFilename, summary, rows, invalidRows = result.filename, result.summary, result.rows, result.invalid_rows
        activeTab = 'invalid' if summary.total_invalid > 0 else 'data'; phase = 'preview'
        toast.warning(f'Ditemukan {n} baris tidak valid') if summary.total_invalid > 0 else toast.success(f'Berhasil membaca {n} baris data')
    except ApiError e: errorMsg = e.message; toast.error(e.message)
    finally: parsing = False

def submitBatch():                                 # :193
    if not canSubmit: return
    submitting = True; errorMsg = None
    try:
        r = api.post('/api/finance/upload/zis-multi-bank/submit', {filename, description: description.trim().upper(), rows})
        submissionId, submissionStatus = r.submission_id, r.status; phase = 'submitted'
        toast.success('Upload ZIS Multi Bank disubmit untuk otorisasi SPVKEU')
    except ApiError e: errorMsg = e.message; toast.error(e.message)
    finally: submitting = False
```

Payload `POST /api/finance/upload/zis-multi-bank/submit`:

```json
{
  "filename": "mutasi-multibank-des.xlsx",
  "description": "UPLOAD MUTASI MULTI BANK DESEMBER 2026",
  "rows": [
    {
      "row_no": 1,
      "bank_account_no": "1234567890",
      "transaction_date": "2026-12-01",
      "description": "TRANSFER DARI BUDI SANTOSO",
      "reference_no": "REF-001",
      "amount": 500000,
      "donor_id": 1,
      "donor_name_from_desc": "BUDI SANTOSO",
      "is_donor_registered": "F",
      "zakat_profesi": 300000, "zakat_maal": 200000, "zakat_fitrah": 0, "zakat_perusahaan": 0,
      "infaq": 0, "infaq_terikat": 0, "dpu": 0, "anak_yatim": 0, "anak_asuh": 0,
      "titipan_wakaf": 0, "titipan_qurban": 0, "qurban": 0, "non_halal": 0, "fidyah": 0,
      "is_valid": true, "process_message": "Valid"
    }
  ]
}
```

Respons sukses: `{data:{submission_id, status, kode_entri:'TRANS046', entity_type:'zis_multi_bank_upload'}}`; `status` = `PENDING` atau `AUTHORIZED`/`PROCESSING` bila auto-authorize ([B4](#cell-b4)).

| Kode | Penanganan FE |
|---|---|
| 401 `UNAUTHORIZED` | redirect login oleh `client.ts` |
| 403 `MENU_DENIED` | pesan di `Alert` + toast |
| 413 `PAYLOAD_TOO_LARGE`, 415 `UNSUPPORTED_MEDIA_TYPE` (parse) | pesan di `Alert` + toast |
| 422 `VALIDATION_ERROR` (baris tidak lolos validasi server) | pesan di `Alert` + toast (tanpa pemetaan per baris) |
| 400 `SUBMIT_ERROR` (keterangan kosong / tanpa baris) | idem |

> Output: tidak ada DB pada parse; submit → 1 baris `otorisasi.submission` (lihat B4).

---

<a id="cell-a5"></a>
### Cell A5 · Daftar, detail, hapus

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [B1](#cell-b1)

```python
# ListView
def loadData():                                    # :112
    loading = True
    try:    res = api.get('/api/finance/upload/zis-multi-bank/batches?page&limit&begin&end&search'); rows, total, total_pages = ...; hasLoaded = True
    except: errorMsg = msg; toast.error(msg)
    finally: loading = False

def confirmDelete():                               # modal konfirmasi
    deleting = True
    try:    api.delete(f'/api/finance/upload/zis-multi-bank/batches/{batch_id}')
            toast.success('Permohonan hapus batch disubmit untuk otorisasi SPVKEU'); deleteTarget = None; loadData()
    except: toast.error(msg)
    finally: deleting = False
# DetailView.confirmDelete: sama, lalu router.push(name='finance-upload-zis-multi-bank-list')
```

| Perilaku | Fakta |
|---|---|
| Hapus batch | Tidak langsung menghapus: membuat submission `zis_multi_bank_delete` (menunggu approve). Daftar tidak otomatis berubah sampai approve |
| Edit / revisi batch | Tidak ada. Revisi submission `REJECTED` lewat layar Otorisasi ([00](00-authorization.md)) |
| Cetak / export | Hanya template |

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: BE · Dari: [A4](#cell-a4)/[A5](#cell-a5) · Lanjut: [B2](#cell-b2)

`bff-api/app/modules/finance/upload.py`, prefix `/api/finance/upload/zis-multi-bank`. Menu: `_ZMB_UPLOAD_MENU='finance.upload.zis_multi_bank'`, `_ZMB_LIST_MENU='finance.upload.zis_multi_bank_list'`. `_branch_for_session` → `''` bila `branch_access='all'`, selain itu `primary_branch`.

| Method + path | `require_menu` | Field yang di-inject / ditimpa BFF | Target api-python | Baris |
|---|---|---|---|---|
| `GET /template` | upload (→ `view`) | – | `GET /api/finance/upload/zis-multi-bank/template` | 275-289 |
| `POST /parse` | upload, `view` | `read_upload` (ekstensi/MIME/ukuran/magic bytes, lihat [09 · B1](09-upload-collection.md#cell-b1)) | `POST .../parse` (multipart) | 292-306 |
| `POST /submit` | upload (→ `tambah`) | body = `await request.json()` apa adanya (**bukan** `session_json`); query `user_id=session.user_id`, `branch_code=_branch_for_session`; timeout 30 dtk | `POST .../submit?user_id&branch_code` | 309-325 |
| `GET /batches` | list (→ `view`) | query `page`, `limit≤100`, `begin`, `end`, `search`, `branch_code=_branch_for_session` | `GET .../batches` | 328-354 |
| `GET /batches/{batch_id}` | list (→ `view`) | `scope_branch` dari `branch_scope(request)` | `GET .../batches/{id}` | 357-366 |
| `DELETE /batches/{batch_id}` | list (→ `hapus`) | query `scope_branch`, `user_id`, `branch_code` | `DELETE .../batches/{id}` | 369-383 |

> Daftar (`/batches`) disaring cabang lewat parameter `branch_code` (`COALESCE(b.branchcode,'') = $n`), sedangkan detail/hapus memakai `scope_branch` — dua mekanisme berbeda (⚠8).
> `zis_multi_bank_upload`/`zis_multi_bank_delete` **tidak ada** di `_ENTITY_MENU` BFF monitoring (`monitoring.py:16-47`) — lihat ⚠6.

---

<a id="cell-b2"></a>
### Cell B2 · Model input

> 🧭 Tahap: PARSE/SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

Endpoint api-python (`upload/zis_multi_bank/router.py`, prefix `/finance/upload/zis-multi-bank`; di-mount `/api`):

| Endpoint | Input | Baris |
|---|---|---|
| `GET /template` | – | 22-31 |
| `POST /parse` | `file: UploadFile` | 34-50 |
| `POST /submit` | `SubmitRequest` + query `user_id=''`, `branch_code=''` | 53-70 |
| `GET /batches` | `page≥1`, `limit 1..100`, `begin`, `end`, `search=''`, `branch_code=''` | 73-98 |
| `GET /batches/{batch_id}` | `scope_branch` | 101-109 |
| `DELETE /batches/{batch_id}` | query `user_id`, `branch_code`, `scope_branch` | 112-130 |

`SubmitRequest` (`schema.py:148-151`):

| Field | Tipe | Wajib | Validator |
|---|---|---|---|
| `filename` | str | ya | `min_length=1`, `max_length=400` |
| `description` | str | ya | `min_length=1`, `max_length=200` |
| `rows` | list[`ParsedRow`] | ya | `min_length=1` |

`ParsedRow` (`schema.py:101-126`): `row_no:int`, `bank_account_no:str`, `transaction_date:str` (ISO atau `''`), `description:str`, `reference_no:str`, `amount:float`, `donor_id:int`, `donor_name_from_desc:str=''`, `is_donor_registered:str='F'` (`'T'|'F'`), 14 produk `float=0.0` (`zakat_profesi`, `zakat_maal`, `zakat_fitrah`, `zakat_perusahaan`, `infaq`, `infaq_terikat`, `dpu`, `anak_yatim`, `anak_asuh`, `titipan_wakaf`, `titipan_qurban`, `qurban`, `non_halal`, `fidyah`), `is_valid:bool=True`, `process_message:str='Valid'`.

Konstanta: `PRODUCT_ID_MAP` (produk → `productid`: ZakatProfesi 518, ZakatMaal 5, ZakatFitrah 141, ZakatPerusahaan 575, Infaq 95, InfaqTerikat 572, DPU 145, AnakYatim 143, AnakAsuh 142, TitipanWakaf 12, TitipanQurban 574, Qurban 144, NonHalal 516, Fidyah 569), `PRODUCT_COLUMN_MAP` (key, field JSON, kolom `amount*`; urutan = kolom Excel 6..19), `FUND_ENTITY_MAP` (`Z1 T2 I2 W3 A4 N5`), `AMOUNT_TOLERANCE = 0.005` (`schema.py:8-98`).

Template Excel (`template.py`): sheet `UploadMultiBank` baris 1 = header 19 kolom (`NoRekening, Tanggal, Keterangan, NoRef, TotalKredit, ZakatProfesi … Fidyah`), data mulai baris 2; sheet `Petunjuk` berisi contoh.

---

<a id="cell-b3"></a>
### Cell B3 · Parse & validasi baris

> 🧭 Tahap: PARSE · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# service.parse_upload (service.py:20)
known_accounts   = sql("B3.a")
existing_keys    = sql("B3.b")
donor_map        = sql("B3.c")        # {UPPER(donorname) → donorid}, individu aktif
default_donor_id = sql("B3.d")
res = asyncio.to_thread(parse_excel_bytes, ...)       # parse.py:269

# router.parse_upload (router.py:34)
if ext not in ('xls','xlsx'):    tolak(422, 'INVALID_FORMAT', 'Hanya file .xls dan .xlsx yang diterima')
except ValueError:               tolak(400, 'PARSE_ERROR', ...)
except Exception:                tolak(500, 'SERVER_ERROR', ...)
return ok({filename, summary{total_record,total_valid,total_invalid,total_amount}, rows, invalid_rows})
```

```sql
-- B3.a  (repository.py:7)
SELECT bankaccountno FROM transaction.cashaccount WHERE bankaccountno IS NOT NULL AND bankaccountno <> '';
-- B3.b  kunci duplikat dari SEMUA batchuploaditem  (repository.py:17)
SELECT CAST(CAST(transactiondate AS DATE) AS VARCHAR) AS tdate, COALESCE(description,'') AS description,
       COALESCE(amount,0) AS amount, COALESCE(referenceno,'') AS referenceno
FROM transaction.batchuploaditem;
-- B3.c  (repository.py:37)
SELECT d.donorid, d.donorname FROM fund.donor d JOIN fund.individualdonor di ON di.donorid = d.donorid
WHERE COALESCE(d.status,'A') <> 'N' AND d.donorname IS NOT NULL ORDER BY d.donorid;
-- B3.d  (repository.py:55)
SELECT nilai_parameter FROM transaction.parameterglobal WHERE kode_parameter = 'DEF_DONOR';   -- fallback 1
```

Iterasi baris (`parse.py:164-208`): `.xlsx` via openpyxl `read_only`, `data_only=True`, mulai baris 2; `.xls` via xlrd mulai baris 1 (indeks), sel tanggal float → `DD/MM/YYYY`. Baris dengan **kolom A kosong** dihitung kosong; 2 baris kosong berturut-turut menghentikan pembacaan.

```python
# _validate_row (parse.py:90-161)
amount = _to_float(col(4))                       # buang ','; gagal → 0.0
if amount <= 0.0: return None                    # dilewati diam-diam
bank_account_no = _normalize_account(col(0))     # float integer → str(int); selain itu str().strip()
tanggal_iso = _parse_date(col(1))                # datetime/date | 'D/M/YYYY' | 'YYYY-MM-DD' → ISO; selain itu None
description = str(col(2) or '').replace('\n',' ').replace('`','').strip()
reference_no = str(col(3) or '').strip()
detail_sum = Σ _to_float(col(5+i)) for 14 produk
errors = []
if tanggal_iso is None:                              errors += 'Format tanggal tidak valid (gunakan DD/MM/YYYY)'
if not bank_account_no or bank_account_no not in known_accounts:
                                                     errors += f'Nomor Rekening Bank {no or "(kosong)"} tidak terdaftar di sistem'
if abs(detail_sum - amount) > 0.01:                  errors += 'Data Nominal tidak sesuai dengan detail dana'
dup_key = (tanggal_iso or '', description, round(amount,2), reference_no)
if tanggal_iso is not None:
    if dup_key in existing_keys:                     errors += 'Data sudah pernah di upload'
    else:                                            existing_keys.add(dup_key)      # duplikat dalam file ikut terdeteksi
name = extract_donor_name(description)               # 5 regex, urutan: lihat di bawah
if name and (donor_id := donor_map.get(name)):       donor_id, is_donor_registered = donor_id, 'T'
else:                                                donor_id, is_donor_registered = default_donor_id, 'F'
is_valid = (errors == []);  process_message = 'Valid' if is_valid else '; '.join(errors)
# row_no = nomor urut baris yang LOLOS filter amount>0 (rec_no+1), bukan nomor baris Excel
```

Pola ekstraksi donor (setelah `upper()`; hasil `.replace('`','').strip()`; `parse.py:20-38`): `DARI\s+(?P<NAMA>\D+)\s+TRANSFER` → `TRANSFER\s+SMS\s+DARI\s+(?P<NAMA>\D+)` → `TRANSFER\s+DARI\s+(?P<NAMA>\D+)` → `TRF\s+DARI\s+-\s+(?P<NAMA>\D+)` → `TRF\s+DARI\s+(?P<NAMA>\D+)`; pola pertama yang cocok dipakai.

| Aturan | Pesan asli | Status |
|---|---|---|
| `TotalKredit ≤ 0` / kosong | – (baris dibuang) | – |
| Tanggal tak valid | `Format tanggal tidak valid (gunakan DD/MM/YYYY)` | `is_valid=false` |
| Rekening tak terdaftar / kosong | `Nomor Rekening Bank … tidak terdaftar di sistem` | `is_valid=false` |
| Σ produk ≠ Total (> 0,01) | `Data Nominal tidak sesuai dengan detail dana` | `is_valid=false` |
| Duplikat (tanggal, keterangan, nominal, ref) | `Data sudah pernah di upload` | `is_valid=false` |
| Donor tak ditemukan | – (bukan error): `donor_id=DEF_DONOR`, `is_donor_registered='F'` | valid |

> Berbeda dari dokumen 09: di sini **semua** aturan menghasilkan `invalid` (tidak ada `warning`), dan FE memblok submit bila ada satu pun baris invalid. Output: `ParseResponse` (preview). Tidak ada tulisan DB.

---

<a id="cell-b4"></a>
### Cell B4 · Validasi submit & simpan submission

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5](#cell-b5) / [B6](#cell-b6) (setelah approve / auto-authorize). Mesin umum: [00-authorization.md#cell-b3](00-authorization.md#cell-b3)

**Submit upload** (`service.submit_upload`, `service.py:37-74`):

```python
desc = req.description.strip().upper()
if not desc:             raise ValueError('Keterangan wajib diisi')                      # → 400 SUBMIT_ERROR
if not req.rows:         raise ValueError('Tidak ada data transaksi yang dapat diproses')
bad = [r for r in req.rows if not r.is_valid]                                            # is_valid dipercaya dari klien
if bad:                  raise RowValidationError(f'Transaksi nomor {first.row_no} tidak valid: {first.process_message}')   # → 422 VALIDATION_ERROR
for r in req.rows:                                                                       # H2: nominal dicek ulang di server
    msg = validate_row_amounts(r.model_dump())
    if msg: raise RowValidationError(msg)                                                # → 422
payload = {filename, description: desc, total_rows: len(rows), total_amount: Σ r.amount, rows: [r.model_dump()]}
return otorisasi.save_and_submit(entity_type='zis_multi_bank_upload', module='keuangan', payload, user_id, branch_code)
```

`validate_row_amounts` (`schema.py:74-88`) — pesan asli:

```python
if row_products_total(row) is None:  return f'{prefix} memiliki nominal produk negatif atau tidak valid'   # prefix = f'Transaksi nomor {row_no}'
if _finite_nonneg(row.amount) is None: return f'{prefix} memiliki jumlah negatif atau tidak valid'
if abs(amount - Σ produk) >= 0.005:    return f'{prefix}: jumlah tidak sama dengan total nominal produk'
```

**`save_and_submit`** (`monitoring/authorization/service.py:587-599`, ringkas — rincian di 00):

```python
config = repo.get_entity_config(entity_type)          # SELECT dari otorisasi.entity_config; kosong → HTTP 400 "entity_type '…' tidak dikenal"
nilai_limit = get_user_limit_for_entity(user_id, entity_type)   # 'zis_multi_bank_upload' → kode 'SDMULTI'
sub_id = repo.create_submission(entity_type, module, branch_code, payload, user_id)   # INSERT otorisasi.submission
total = Σ semua field produk di rows[*]            # _sum_zis_multi_bank_products (service.py:463) — BUKAN amount/total_amount dari klien
bypassed = nilai_limit > 0 and total is not None and 0 < total <= nilai_limit          # HOLD_GUARDED_ENTITIES tidak termasuk entity ini
if bypassed:  claim DRAFT→PROCESSING; dispatcher(payload, user_id, branch_code); status AUTHORIZED   # [B5]
else:         status PENDING                                                          # menunggu approve supervisor
```

**Submit hapus** (`service.submit_delete`, `service.py:167-192`):

```python
batch = repo.get_batch_by_id(batch_id, scope_branch)        # SQL B4.a; None → LookupError → 404 NOT_FOUND
if repo.has_pending_delete_submission(batch_id):            # SQL B4.b
    raise ValueError(f'Batch {batch_id} sudah memiliki pengajuan hapus yang sedang menunggu otorisasi')   # → 409 DELETE_CONFLICT
payload = {batch_id, filename, description, total_rows: totalrecord, total_amount: totalamount}
return save_and_submit(entity_type='zis_multi_bank_delete', module='keuangan', payload, user_id, branch_code)
# tidak ada mapping kode transaksi untuk 'zis_multi_bank_delete' → limit 0 → tidak pernah auto-authorize → PENDING
```

```sql
-- B4.a  (repository.py:125 · batch tipe 'M'; + AND b.branchcode = $2 bila scope_branch)
SELECT b.batchid, COALESCE(b.filename,'') AS filename, COALESCE(b.description,'') AS description,
       CAST(CAST(b.uploaddate AS DATE) AS VARCHAR) AS uploaddate, COALESCE(b.uploaduser,'') AS uploaduser,
       COALESCE(b.branchcode,'') AS branchcode, COALESCE(b.totalrecord,0) AS totalrecord,
       COALESCE(b.totalamount,0) AS totalamount, COALESCE(b.authstatus,'P') AS authstatus, b.authorizeduser
FROM transaction.batchupload b WHERE b.batchid = $1 AND b.batchuploadtype = 'M';
-- B4.b  (repository.py:186)
SELECT id FROM otorisasi.submission
WHERE entity_type = 'zis_multi_bank_delete' AND status IN ('PENDING','PROCESSING')
  AND CAST(payload->>'batch_id' AS INTEGER) = $1 LIMIT 1;
```

Konfigurasi entity (DB dev, `otorisasi.entity_config`): `zis_multi_bank_upload | keuangan | level_required 1 | "Upload ZIS Multi Bank" | keuangan.monitoring.otorisasi` dan `zis_multi_bank_delete | keuangan | 1 | "Hapus Upload ZIS Multi Bank" | keuangan.monitoring.otorisasi` (kolom `menu_key` memakai prefix lama `keuangan.…`, bukan `finance.monitoring.authorization`).

> Output: 1 baris `otorisasi.submission` (`PENDING`, atau langsung dispatch bila auto-authorize). Respons router: `{submission_id, status, kode_entri:'TRANS046'|'TRANS047', entity_type}`.

---

<a id="cell-b5"></a>
### Cell B5 · Dispatch upload (`create_from_payload`)

> 🧭 Tahap: DISPATCH · Dari: [B4](#cell-b4) (approve / auto-authorize; rujuk [00 · #cell-b5](00-authorization.md#cell-b5), [#cell-b6](00-authorization.md#cell-b6)) · Sub: B5.1 → B5.9 · Lanjut: [B7](#cell-b7)

Dispatcher dipanggil `dispatcher(payload=…, user_id=submitted_by, branch_code=submission.branch_code)` — **`user_id` = pembuat submission**, bukan approver. Semua langkah berada dalam **satu** `async with conn.transaction()` (`commit.py:187-188`): bila ada exception, seluruh batch (donor baru, transaksi, jurnal, saldo) rollback dan submission kembali `PENDING` + `dispatch_error` ([B7](#cell-b7)).

```python
# commit.py:168
eff_branch = branch_code or '001'                         # akses 'all' (branch '') → '001'
rows = payload.rows; if not rows: raise ValueError('Payload Upload ZIS Multi Bank tidak memiliki baris transaksi')
for r in rows: msg = validate_row_amounts(r); if msg: raise ValueError(msg)        # H2 defense in depth
async with conn.transaction():
    default_donor = _get_default_donor(conn)                                      # B5.1
    batch_id = nextval('transaction.seq_batchupload'); INSERT batchupload (authstatus 'A')   # B5.2
    new_donor_dates = {upper(nama): min(transaction_date)} for r in rows if r.is_donor_registered == 'F' and r.donor_name_from_desc
    created_donors  = {nama: _create_nonemployee_individual_donor(...)}            # B5.3
    for r in rows:                                                                # B5.4 … B5.9 per baris
        ...
```

<a id="cell-b5-1"></a>
#### Cell B5.1 · Donor default & lookup

```sql
-- commit.py:12-21
SELECT nilai_parameter FROM transaction.parameterglobal WHERE kode_parameter = 'DEF_DONOR';
SELECT donorid, donorno, donorname FROM fund.donor WHERE donorid = $1;      -- fallback (1, '', 'HAMBA ALLAH')
```

<a id="cell-b5-2"></a>
#### Cell B5.2 · Header batch (`transaction.batchupload`)

```sql
-- commit.py:192-198
SELECT nextval('transaction.seq_batchupload');
INSERT INTO transaction.batchupload
 (batchid, filename, description, branchcode, uploaduser, authorizeduser,
  uploaddate, totalrecord, totalamount, batchuploadtype, authstatus)
VALUES ($1, $2, $3, $4, $5, $5, $6, $7, $8, 'M', 'A');
```

| Kolom | Nilai | Asal |
|---|---|---|
| `batchid` | `nextval('transaction.seq_batchupload')` | sequence |
| `filename` | `payload.filename` (default `'upload.xlsx'`) | payload |
| `description` | `UPPER(payload.description)` | payload |
| `branchcode` | `eff_branch` | `branch_code or '001'` |
| `uploaduser`, `authorizeduser` | `user_id` (keduanya sama) | pembuat submission (⚠3) |
| `uploaddate` | `now` UTC tanpa tzinfo | server |
| `totalrecord` | `len(rows)` | payload |
| `totalamount` | `Σ rows[*].amount` | payload (nilai klien) |
| `batchuploadtype` | `'M'` | konstanta |
| `authstatus` | `'A'` | konstanta — batch langsung "approved" karena dispatch terjadi setelah otorisasi |

<a id="cell-b5-3"></a>
#### Cell B5.3 · Donor baru (`fund.donor`, `fund.individualdonor`, `fund.custom_idgen`)

Untuk setiap nama unik (UPPER) pada baris `is_donor_registered='F'` yang punya `donor_name_from_desc`; `JoinDate` = tanggal transaksi paling awal nama tsb (`commit.py:204-218`).

```python
# _create_nonemployee_individual_donor (commit.py:54)
existing = sql("B5.3a", nama)                       # donor individu aktif bernama sama
if existing: return existing                         # tidak membuat duplikat
donor_id = nextval('fund.seq_donor')
donor_no = _next_donor_no(conn, 'P')                # B5.3b
sql("B5.3c") ; sql("B5.3d")
return donor_id, donor_no, upper(nama)[:200]
```

```sql
-- B5.3a  (commit.py:62)
SELECT d.donorid, d.donorno, d.donorname FROM fund.donor d JOIN fund.individualdonor di ON di.donorid = d.donorid
WHERE UPPER(d.donorname) = UPPER($1) AND COALESCE(d.status,'A') <> 'N' ORDER BY d.donorid LIMIT 1;

-- B5.3b  nomor donor via custom_idgen  (commit.py:27-51)
SELECT last_id FROM fund.custom_idgen WHERE idname = 'DONOR' AND idcode = $1 FOR UPDATE;      -- $1 = 'P'
-- bila ada:
UPDATE fund.custom_idgen SET last_id = $1 WHERE idname = 'DONOR' AND idcode = $2;             -- $1 = last_id+1
-- bila belum ada:
SELECT COALESCE(MAX(CAST(SUBSTRING(donorno, 2) AS INTEGER)), 0) FROM fund.donor WHERE donorno LIKE $1;   -- 'P%'
INSERT INTO fund.custom_idgen (idname, idcode, last_id, locked) VALUES ('DONOR', $1, $2, 'F');
-- donor_no = 'P' + zfill(last_id, 7)

-- B5.3c  (commit.py:79)
INSERT INTO fund.donor
 (donorid, donorno, donorname, status, branchcode, joindate, npwp, npwz, economicsector, phonenumber, fax,
  addressstreet, addresskelurahan, addresskecamatan, addresscity, addresspostalcode, addressstate,
  idpropinsi, idnegara, marketerid, donortype)
VALUES ($1,$2,$3,'A',$4,$5,'','','','','','','','','','','',NULL,NULL,NULL,'P');

-- B5.3d  (commit.py:88)
INSERT INTO fund.individualdonor
 (donorid, gender, birthplace, birthdate, identitytype, identitynumber, religion, maritalstate, email, mobilephone,
  statusrumah, isinternalemployee, workidentitynumber, workareaid, workareaidinitial, workunit, workposition,
  workbusinessarea, fworkid, donorgroup, idpropinsioffice, officeaddress, officekelurahan, officekecamatan,
  officecity, officephonenumber, officepostalcode, corporatename, jobposition, couplename, child)
VALUES ($1,'','',NULL,'K','',NULL,'','','','','F','',NULL,NULL,'','','',NULL,'N',NULL,'','','','','','','','',NULL,NULL);
```

| Tabel · kolom | Nilai | Asal |
|---|---|---|
| `fund.donor.donorid` | `nextval('fund.seq_donor')` | sequence |
| `.donorno` | `'P' + 7 digit` | `custom_idgen` (idname `DONOR`, idcode `P`) |
| `.donorname` | `UPPER(nama)[:200]` | nama hasil ekstraksi dari keterangan |
| `.status` / `.donortype` | `'A'` / `'P'` | konstanta |
| `.branchcode` | `eff_branch` | – |
| `.joindate` | tanggal transaksi paling awal nama itu | payload |
| kolom alamat/npwp/npwz/dst | `''` atau NULL | konstanta |
| `fund.individualdonor.donorid` | id donor baru | – |
| `.identitytype` | `'K'` | konstanta |
| `.isinternalemployee` | `'F'` | konstanta |
| `.donorgroup` | `'N'` | konstanta |
| `fund.custom_idgen.last_id` | `+1` (`FOR UPDATE` pada SELECT) | counter donor |

<a id="cell-b5-4"></a>
#### Cell B5.4 · Per baris: resolusi bank, donor, produk; `batchuploaditem`

```python
for r in rows:
    trx_date = date.fromisoformat(r.transaction_date[:10]) (fallback: hari ini UTC)
    item_desc = (r.description or description_hdr).replace('`','')
    bank = cache[bank_acct_no] or sql("B5.4a")
    if not bank:  raise ValueError(f'Nomor Rekening Bank {no} tidak terdaftar di sistem')
    cash_accountno, cash_code = bank.accountno, bank.cashcode or 'KM'
    if r.is_donor_registered != 'T' and nama in created_donors:    donor = created_donors[nama]; is_create_new = 'T'
    else:                                                           donor = fund.donor[r.donor_id or default] (fallback default_donor); is_create_new = 'F'
    active_products = []
    for key, field, col in PRODUCT_COLUMN_MAP:
        amt = float(r[field] or 0); if amt <= 0: continue
        pa = cache[key] or _resolve_product_account(conn, PRODUCT_ID_MAP[key], eff_branch)     # B5.4b (coba cabang, lalu fallback '001')
        if not pa: raise ValueError(f'Rekening produk {key} ({prod_id}) untuk cabang {eff_branch} tidak ditemukan')
        fund_entity = FUND_ENTITY_MAP.get(str(pa.fundcategory or 'I'), 2)        # dari product.fundcategory (bukan dari nama produk)
        active_products.append((key, prod_id, amt, coll_acct, fund_entity)); total_item_amount += amt
    if not active_products: raise ValueError(f"Baris ke-{row_no} tidak memiliki nominal produk > 0")
    sql("B5.4c")                                                               # INSERT batchuploaditem
```

```sql
-- B5.4a  (commit.py:126)
SELECT accountno, bankaccountno, cashcode FROM transaction.cashaccount WHERE bankaccountno = $1 OR accountno = $1 LIMIT 1;
-- B5.4b  (commit.py:106; kandidat cabang = [eff_branch, '001'])
SELECT pa.accountno, COALESCE(p.fundcategory,'I') AS fundcategory
FROM transaction.productaccount pa
JOIN transaction.financialaccount fa ON fa.accountno = pa.accountno
JOIN transaction.product p ON p.productid = pa.productid
WHERE pa.productid = $1 AND fa.branchcode = $2 AND fa.financialaccounttype = 'P' AND COALESCE(fa.status,'A') = 'A'
ORDER BY pa.accountno LIMIT 1;
-- B5.4c  (commit.py:298)
SELECT nextval('transaction.seq_batchuploaditem');
INSERT INTO transaction.batchuploaditem
 (batchitemid, batchid, transactiondate, amount, description, referenceno, bankaccountno, accountno,
  validationstatus, donorid, donornamefromdesc, iscreatenewdonor, authstatus,
  amountzakatprofesi, amountzakatmaal, amountzakatfitrah, amountzakatperusahaan, amountinfaq, amountinfaqterikat,
  amountdpu, amountanakyatim, amountanakasuh, amounttitipanwakaf, amounttitipanqurban,
  amountqurban, amountnonhalal, amountfidyah)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,'T',$9,$10,$11,'A',$12,…,$25);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `batchitemid` | `nextval('transaction.seq_batchuploaditem')` | sequence |
| `batchid` | id batch | B5.2 |
| `transactiondate` | `trx_date` (objek `date`) | payload.`transaction_date` |
| `amount` | `total_item_amount` (Σ produk) | dihitung (bukan `r.amount`) |
| `description` | `item_desc` | payload |
| `referenceno` | `ref_no` | payload.`reference_no` |
| `bankaccountno` | `bank_acct_no` | payload.`bank_account_no` |
| `accountno` | `cashaccount.accountno` | B5.4a |
| `validationstatus` | `'T'` | konstanta |
| `donorid` | donor terpilih | B5.3/B5.4 |
| `donornamefromdesc` | UPPER nama dari keterangan | payload |
| `iscreatenewdonor` | `'T'` bila donor baru dibuat pada batch ini, selain itu `'F'` | B5.3 |
| `authstatus` | `'A'` | konstanta |
| 14 kolom `amount*` | nilai produk (0 bila ≤ 0 / kosong) | payload |
| `transactionid`, `transactionno` | diisi di B5.9 | – |

<a id="cell-b5-5"></a>
#### Cell B5.5 · Header `transaction.transaction`

```python
seq_no = nextval('transaction.seq_transactionnumber')
transactionno = f"SDMULTI-{year}-{eff_branch}-{cash_code}-{seq_no:07d}"
jseq = nextval('transaction.seq_transactionnumber')              # sequence yang sama dipakai dua kali
journal_no = f"J{eff_branch}-{year}-{jseq:07d}"
transaction_id = nextval('transaction.seq_transaction')
```

```sql
-- commit.py:338
INSERT INTO transaction.transaction
 (transactionid, transactiondate, transactiontime, actualdate, referenceno, description, inputer,
  transactioncode, channelcode, channelaccountno, branchcode, authstatus, isposted, batchid,
  donorid, donorname, amount, currencycode, transactionno, journalno)
VALUES ($1, $2, $3, $2, $4, $5, $6, 'SDMULTI', 'A', $7, $8, 'A', 'T', $9, $10, $11, $12, 'IDR', $13, $14);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `transactiondate`, `actualdate` | `trx_date` | payload |
| `transactiontime` | `now` (tanpa tz) | server |
| `referenceno`, `description` | `ref_no`, `item_desc` | payload |
| `inputer` | `user_id` | pembuat submission |
| `transactioncode` | `'SDMULTI'` | konstanta |
| `channelcode` | `'A'` | konstanta |
| `channelaccountno` | `cash_accountno` | B5.4a (**diisi** — dipakai untuk pembalikan saldo saat hapus; berbeda dengan dokumen 09 yang tidak mengisinya) |
| `branchcode` | `eff_branch` | – |
| `authstatus` / `isposted` | `'A'` / `'T'` | konstanta |
| `batchid` | id batch | B5.2 |
| `donorid`, `donorname` | donor terpilih | B5.3/B5.4 |
| `amount` | `total_item_amount` | dihitung |
| `currencycode` | `'IDR'` | konstanta |
| `transactionno`, `journalno` | `SDMULTI-…`, `J…` | nomor di atas (journalno diisi langsung, tanpa UPDATE susulan) |

<a id="cell-b5-6"></a>
#### Cell B5.6 · `journalblock` & `journal`

```sql
-- commit.py:353-372
SELECT nextval('transaction.seq_journalblock');
INSERT INTO transaction.journalblock (id_journalblock, class_id, key_id, journal_no, subsystemcode, transaction_tag)
VALUES ($1, 'Transaction', $2, $3, 'CORE', 'SDMULTI');              -- $2 = transaction_id, $3 = journal_no
INSERT INTO transaction.journal
 (journal_no, journal_type, journal_date, journal_date_posting, transaction_date, description, userid_create,
  userid_posting, is_posted, status, journal_state, branch_code, source_app, source_app_class, source_app_ref, lastitemno)
VALUES ($1, 'SDMULTI', $2, $2, $2, $3, $4, $4, 'T', 'C', 'C', $5, 'CORE', 'Transaction', $6, $7);
-- $2 = trx_date, $3 = item_desc, $4 = user_id, $5 = eff_branch, $6 = str(transaction_id), $7 = len(active_products)+1
```

<a id="cell-b5-7"></a>
#### Cell B5.7 · Item kredit per produk + saldo + akumulasi donor + `journalitem`

```python
journalitem_no = 0
for key, prod_id, amt, coll_acct, fund_entity in active_products:
    item_id = nextval('transaction.seq_transactionitem')
    sql("B5.7a"); sql("B5.7b"); sql("B5.7c")
    _upsert_donor_total_fund(conn, donor_id, fund_entity, amt)        # B5.7d  (SELECT lalu UPDATE/INSERT)
    _upsert_donor_total_fund(conn, donor_id, 0, amt)                  #        total semua entity (fundentity = 0)
    journalitem_no += 1; sql("B5.7e")
```

```sql
-- B5.7a  (commit.py:381)
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode, mutationtype, amount, transactionitemtype, description, refaccountno, accountcode)
VALUES ($1, $2, $3, 'IDR', 'C', $4, 'A', $5, $6, $6);                 -- $4 = amt, $6 = coll_acct
-- B5.7b  (commit.py:389)
INSERT INTO transaction.accounttransactionitem (transactionitemid, accounttitype, accountno, fundentity, donorid, isupdatebalance)
VALUES ($1, 'D', $2, $3, $4, 'T');                                     -- $3 = fund_entity (dari product.fundcategory), $4 = donor_id
-- B5.7c  (commit.py:396)
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1;     -- $1 = coll_acct, $2 = amt
-- B5.7d  (commit.py:137-159) — dua kali per produk: fundentity = fund_entity dan fundentity = 0
SELECT totalfundid FROM fund.donortotalfund WHERE donorid = $1 AND fundentity = $2 ORDER BY totalfundid LIMIT 1;
UPDATE fund.donortotalfund SET totalamount = COALESCE(totalamount, 0) + $2 WHERE totalfundid = $1;       -- bila ada
SELECT nextval('fund.seq_donortotalfund');
INSERT INTO fund.donortotalfund (totalfundid, donorid, fundentity, totalamount) VALUES ($1, $2, $3, $4);   -- bila belum ada
-- B5.7e  (commit.py:407)
INSERT INTO transaction.journalitem
 (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit, description, branch_code, valuta_code,
  journalitemtype, userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1, $2, $3, 0, $4, $5, $6, 'IDR', 'V', $7, $8, 'DonorTransactionItem', $9);    -- $3 = coll_acct, $9 = item_id
```

`fundentity` ditentukan dari `product.fundcategory` lewat `FUND_ENTITY_MAP` (berbeda dengan dokumen 09 yang memakai prefiks nama produk). Parity legacy `DonaturModule.SetTotalFund` (komentar `commit.py:401`).

<a id="cell-b5-8"></a>
#### Cell B5.8 · Item debit bank + saldo + `journalitem`

```sql
-- commit.py:422-452
INSERT INTO transaction.transactionitem
 (transactionitemid, transactionid, branchcode, currencycode, mutationtype, amount, transactionitemtype, description, refaccountno, accountcode)
VALUES ($1, $2, $3, 'IDR', 'D', $4, 'A', $5, $6, $6);                  -- $4 = total_item_amount, $6 = cash_accountno
INSERT INTO transaction.accounttransactionitem (transactionitemid, accounttitype, accountno, isupdatebalance)
VALUES ($1, 'A', $2, 'T');
UPDATE transaction.financialaccount SET balance = COALESCE(balance, 0) + $2 WHERE accountno = $1;   -- bank bertambah
INSERT INTO transaction.journalitem
 (fl_journal, journalitem_no, fl_account, amount_debit, amount_credit, description, branch_code, valuta_code,
  journalitemtype, userid_create, id_journalblock, source_class_id, source_key_id)
VALUES ($1, $2, $3, $4, 0, $5, $6, 'IDR', 'V', $7, $8, 'AccountTransactionItem', $9);
```

<a id="cell-b5-9"></a>
#### Cell B5.9 · Tautkan item & riwayat

```sql
-- commit.py:455-471
UPDATE transaction.batchuploaditem SET transactionid = $2, transactionno = $3 WHERE batchitemid = $1;
SELECT nextval('transaction.seq_transhistoryofchanges');
INSERT INTO transaction.transhistoryofchanges (historyid, transactionid, transactionno, userid, processtime, changetype)
VALUES ($1, $2, $3, $4, $5, 'I');                                       -- $4 = user_id, $5 = now tanpa tz
```

> Output (seluruh dispatch): 1 `batchupload` + (donor baru: 1 `fund.donor` + 1 `individualdonor` + 1 UPDATE/INSERT `custom_idgen` per nama) + per baris: 1 `batchuploaditem`, 1 `transaction`, 1 `journalblock`, 1 `journal`, (n+1) `transactionitem`, (n+1) `accounttransactionitem`, (n+1) UPDATE `financialaccount`, 2n upsert `donortotalfund`, (n+1) `journalitem`, 1 UPDATE `batchuploaditem`, 1 `transhistoryofchanges`. Return `batch_id` → `submission.result_entity_id`.

---

<a id="cell-b6"></a>
### Cell B6 · Dispatch hapus batch (`delete_from_payload`)

> 🧭 Tahap: DISPATCH · Dari: [B4](#cell-b4) (approve) · Sub: B6.1 → B6.5 · Lanjut: [B7](#cell-b7)

Satu `async with conn.transaction()` (`commit.py:483-484`). `branch_code`/`user_id` dispatcher: `user_id` = pembuat submission hapus.

```python
batch_id = int(payload.batch_id or 0); if not batch_id: raise ValueError('batch_id tidak ditemukan pada payload')
async with conn.transaction():
    sql("B6.1a")                                           # batch tipe 'M' ada?
    if not batch: raise ValueError(f'Batch {batch_id} tidak ditemukan')
    sql("B6.1b"); sql("B6.1c")                             # tabel sementara + isi (ON COMMIT DROP)
    sql("B6.2a"); sql("B6.2b")                             # lock NOWAIT donortotalfund, financialaccount
    sql("B6.3a"..); sql("B6.4a"..)                         # pembalikan donortotalfund & saldo
    for tx in distinct(tmp): insert transhistoryofchanges changetype 'D'     # B6.5
    DELETE journalitem → journalblock → journal → accounttransactionitem → transactionitem → transaction → batchuploaditem → batchupload   # B6.6
```

<a id="cell-b6-1"></a>
#### Cell B6.1 · Kumpulkan transaksi batch

```sql
-- B6.1a  (commit.py:485)
SELECT batchid FROM transaction.batchupload WHERE batchid = $1 AND batchuploadtype = 'M';
-- B6.1b  (commit.py:495)
CREATE TEMP TABLE tmp_zmb_tx_group (donorid INTEGER, fundentity INTEGER, transactionid INTEGER, transactionno VARCHAR(30),
  transactionitemid INTEGER, channelaccountno VARCHAR(30), productaccountno VARCHAR(30), journalno VARCHAR(30), amount NUMERIC(30,6))
ON COMMIT DROP;
-- B6.1c  (commit.py:509) — hanya item kredit produk (accounttitype 'D')
INSERT INTO tmp_zmb_tx_group (donorid, fundentity, transactionid, transactionno, transactionitemid, channelaccountno, productaccountno, journalno, amount)
SELECT ati.donorid, ati.fundentity, t.transactionid, t.transactionno, ti.transactionitemid, t.channelaccountno, ati.accountno, t.journalno,
       SUM(CASE WHEN ti.mutationtype = 'C' THEN ti.amount ELSE -1 * ti.amount END)
FROM transaction.transaction t
JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
JOIN transaction.accounttransactionitem ati ON ati.transactionitemid = ti.transactionitemid
JOIN transaction.batchuploaditem h ON h.transactionid = t.transactionid
WHERE ati.accounttitype = 'D' AND t.transactioncode = 'SDMULTI' AND h.batchid = $1
GROUP BY ati.donorid, ati.fundentity, t.transactionid, t.transactionno, ti.transactionitemid, t.channelaccountno, ati.accountno, t.journalno;
```

<a id="cell-b6-2"></a>
#### Cell B6.2 · Lock

```sql
-- commit.py:534  (gagal bila dikunci transaksi lain → error → submission kembali PENDING + dispatch_error)
SELECT d.totalfundid FROM fund.donortotalfund d
WHERE EXISTS (SELECT 1 FROM tmp_zmb_tx_group g WHERE g.donorid = d.donorid AND (g.fundentity = d.fundentity OR d.fundentity = 0))
FOR UPDATE NOWAIT;
-- commit.py:545
SELECT f.accountno FROM transaction.financialaccount f
WHERE EXISTS (SELECT 1 FROM tmp_zmb_tx_group g WHERE g.channelaccountno = f.accountno OR g.productaccountno = f.accountno)
FOR UPDATE NOWAIT;
```

<a id="cell-b6-3"></a>
#### Cell B6.3 · Pembalikan `fund.donortotalfund` (UPDATE)

```sql
-- commit.py:556  per (donor, fundentity)
UPDATE fund.donortotalfund d SET totalamount = COALESCE(d.totalamount,0) - grp.amount
FROM (SELECT donorid, fundentity, SUM(amount) AS amount FROM tmp_zmb_tx_group
      WHERE donorid IS NOT NULL AND fundentity IS NOT NULL GROUP BY donorid, fundentity) grp
WHERE grp.donorid = d.donorid AND grp.fundentity = d.fundentity;
-- commit.py:569  baris total (fundentity = 0)
UPDATE fund.donortotalfund d SET totalamount = COALESCE(d.totalamount,0) - grp.amount
FROM (SELECT donorid, SUM(amount) AS amount FROM tmp_zmb_tx_group WHERE donorid IS NOT NULL GROUP BY donorid) grp
WHERE grp.donorid = d.donorid AND d.fundentity = 0;
```

<a id="cell-b6-4"></a>
#### Cell B6.4 · Pembalikan saldo `financialaccount` (UPDATE)

```sql
-- commit.py:582  rekening bank (channelaccountno)
UPDATE transaction.financialaccount f SET balance = COALESCE(f.balance,0) - grp.amount
FROM (SELECT channelaccountno, SUM(amount) AS amount FROM tmp_zmb_tx_group WHERE channelaccountno IS NOT NULL GROUP BY channelaccountno) grp
WHERE grp.channelaccountno = f.accountno;
-- commit.py:593  rekening produk (productaccountno)
UPDATE transaction.financialaccount f SET balance = COALESCE(f.balance,0) - grp.amount
FROM (SELECT productaccountno, SUM(amount) AS amount FROM tmp_zmb_tx_group WHERE productaccountno IS NOT NULL GROUP BY productaccountno) grp
WHERE grp.productaccountno = f.accountno;
```

<a id="cell-b6-5"></a>
#### Cell B6.5 · Riwayat & DELETE

```sql
-- commit.py:606-618  — satu baris per transaksi
SELECT DISTINCT transactionid, transactionno FROM tmp_zmb_tx_group;
INSERT INTO transaction.transhistoryofchanges (historyid, changetype, transactionno, transactionid, userid, processtime)
VALUES ($1, 'D', $2, $3, $4, $5);                          -- historyid = nextval('transaction.seq_transhistoryofchanges')

-- commit.py:622-669  urutan DELETE
DELETE FROM transaction.journalitem j           WHERE EXISTS (SELECT 1 FROM tmp_zmb_tx_group g WHERE g.journalno = j.fl_journal);
DELETE FROM transaction.journalblock j          WHERE EXISTS (SELECT 1 FROM tmp_zmb_tx_group g WHERE g.journalno = j.journal_no);
DELETE FROM transaction.journal j               WHERE EXISTS (SELECT 1 FROM tmp_zmb_tx_group g WHERE g.journalno = j.journal_no);
DELETE FROM transaction.accounttransactionitem a WHERE EXISTS (SELECT 1 FROM transaction.transactionitem ti JOIN tmp_zmb_tx_group g ON g.transactionid = ti.transactionid WHERE ti.transactionitemid = a.transactionitemid);
DELETE FROM transaction.transactionitem ti      WHERE EXISTS (SELECT 1 FROM tmp_zmb_tx_group g WHERE g.transactionid = ti.transactionid);
DELETE FROM transaction.transaction t           WHERE EXISTS (SELECT 1 FROM tmp_zmb_tx_group g WHERE g.transactionid = t.transactionid);
DELETE FROM transaction.batchuploaditem WHERE batchid = $1;
DELETE FROM transaction.batchupload WHERE batchid = $1 AND batchuploadtype = 'M';
```

> Output: batch dan seluruh transaksi/jurnalnya terhapus, saldo bank & produk serta `donortotalfund` dikurangi, 1 `transhistoryofchanges` (`'D'`) per transaksi. Donor yang dibuat saat upload **tidak** dihapus (⚠5).

---

<a id="cell-b7"></a>
### Cell B7 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B3](#cell-b3)–[B6](#cell-b6). Lifecycle umum: [00-authorization.md#cell-b5](00-authorization.md#cell-b5)

| Kondisi | Status submission | Data DB | Respons / HTTP |
|---|---|---|---|
| Format file bukan xls/xlsx (api-python) | – | – | 422 `INVALID_FORMAT` |
| Ekstensi/MIME/magic bytes salah, > batas, kosong (BFF) | – | – | 415 `UNSUPPORTED_MEDIA_TYPE` / 413 `PAYLOAD_TOO_LARGE` / 422 `VALIDATION_ERROR` "File kosong." |
| Exception parse | – | – | 400 `PARSE_ERROR` (ValueError) / 500 `SERVER_ERROR` |
| Keterangan kosong / tanpa baris | – | – | 400 `SUBMIT_ERROR` |
| Ada baris `is_valid=false` | – | – | 422 `VALIDATION_ERROR` "Transaksi nomor N tidak valid: …" |
| Nominal tak konsisten (server) | – | – | 422 `VALIDATION_ERROR` (pesan `validate_row_amounts`) |
| `entity_type` tak ada di `otorisasi.entity_config` | – | – | 400 (`HTTPException`) "entity_type '…' tidak dikenal" |
| Submit OK, total > limit / limit 0 | `PENDING` | 1 submission | 200 `{submission_id, status:'PENDING', kode_entri:'TRANS046', entity_type}` |
| Submit OK, total ≤ limit user | `PROCESSING → AUTHORIZED` | seluruh dispatch B5 | 200 (status mengikuti hasil) |
| Dispatch B5 gagal (rekening bank tak terdaftar, produk tanpa rekening, donor, dsb.) | kembali `PENDING` + `dispatch_error` (bypass: `DRAFT`) | rollback penuh (satu transaksi) | pesan `safe_error` di `dispatch_error` |
| Hapus: batch tak ada / cabang lain | – | – | 404 `NOT_FOUND` |
| Hapus: sudah ada pengajuan hapus PENDING/PROCESSING | – | – | 409 `DELETE_CONFLICT` |
| Hapus OK | `PENDING` (selalu) | 1 submission | 200 `{…, kode_entri:'TRANS047', entity_type:'zis_multi_bank_delete'}` |
| Dispatch hapus: lock NOWAIT gagal / batch hilang | `PENDING` + `dispatch_error` | rollback | – |
| Dispatch hapus OK | `AUTHORIZED` (`result_entity_id = batch_id`) | pembalikan + DELETE | – |

---

## Matriks skenario → data terbentuk

Jumlah baris **per satu baris Excel** pada dispatch upload (n = jumlah produk bernilai > 0).

| # | Skenario | batchupload | fund.donor / individualdonor | custom_idgen | batchuploaditem | transaction | journalblock / journal | transactionitem / ATI / journalitem | financialaccount UPDATE | donortotalfund | transhistoryofchanges |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Donor terdaftar (`is_donor_registered='T'`), 1 produk | 1 per batch | 0 | 0 | 1 INSERT + 1 UPDATE | 1 | 1 / 1 | 2 / 2 / 2 | 2 | 2 upsert (entitas + total) | 1 |
| 2 | Donor tak terdaftar, nama ada di keterangan, pertama kali | 1 per batch | 1 / 1 per nama unik | 1 UPDATE (atau INSERT) per nama | idem; `iscreatenewdonor='T'` | 1 | 1 / 1 | 2 / 2 / 2 | 2 | 2 upsert atas donor baru | 1 |
| 3 | Donor tak terdaftar, nama sudah ada pada donor individu aktif | idem | 0 (dipakai ulang oleh `B5.3a`) | 0 | `iscreatenewdonor='T'` bila nama ada di `created_donors` | 1 | 1 / 1 | idem | 2 | 2 | 1 |
| 4 | Donor tak terdaftar & tanpa nama | idem | 0 | 0 | `donorid = DEF_DONOR`, `iscreatenewdonor='F'` | 1 | 1 / 1 | idem | 2 | 2 (donor default) | 1 |
| 5 | n produk (mis. 3) | idem | – | – | 1 + 1 | 1 | 1 / 1 | 4 / 4 / 4 | 4 | 6 (2 × 3) | 1 |
| 6 | Auto-authorize (total ≤ limit user pembuat) | submission `AUTHORIZED` | seperti di atas | | | | | | | | |
| 7 | Perlu approve (total > limit / limit 0) | submission `PENDING`; tabel di atas baru terbentuk saat approve | | | | | | | | | |
| 8 | Hapus batch (per transaksi) | – (DELETE) | 0 (tidak dihapus) | 0 | DELETE | DELETE | DELETE / DELETE | DELETE (n+1 tiap tabel) | UPDATE per rekening bank & produk (−) | UPDATE (−) per (donor, entitas) + total | 1 baris `'D'` |

---

## Keterlacakan

| Langkah | Cell | file:baris (relatif `apps_zakat/`) | SQL / label |
|---|---|---|---|
| Route & RBAC FE | A1 | `web-vue/src/modules/finance/routes.ts:340-357` | – |
| Parse & submit FE | A4 | `…/UploadZisMultiBankView.vue:161-225` | – |
| Daftar / hapus FE | A5 | `…/UploadZisMultiBankListView.vue:112-160`; `…/DetailView.vue:94-120` | – |
| BFF | B1 | `bff-api/app/modules/finance/upload.py:264-383` | – |
| Parse + validasi baris | B3 | `api-python/…/zis_multi_bank/parse.py:90-266`; `service.py:20-39` | B3.a–d |
| Validasi submit & submission | B4 | `…/service.py:37-74`; `schema.py:43-88`; `monitoring/authorization/service.py:463-599` | B4.a, B4.b |
| Dispatch upload | B5 | `…/commit.py:168-473` | B5.1–B5.9 |
| Donor baru | B5.3 | `…/commit.py:27-100, 204-218` | B5.3a–d |
| Dispatch hapus | B6 | `…/commit.py:476-671` | B6.1–B6.5 |
| Pendaftaran dispatcher | B5/B6 | `monitoring/authorization/service.py:38-39` | – |
| Seed RBAC | A1 | `infra/db/migrations/seed/seed-menu-upload-zis-multi-bank.sql` | – |

---

<a id="catatan-review"></a>
## Catatan review

1. ⚠1 **Server tidak memvalidasi ulang bank/tanggal/duplikat/donor saat submit.** `submit_upload` hanya memercayai `is_valid` dari klien dan menghitung ulang **nominal** (`service.py:45-56`). Rekening bank dicek lagi saat dispatch (`commit.py:232-237`), tetapi duplikat (`Data sudah pernah di upload`), tanggal, dan `donor_id`/`is_donor_registered` berasal dari payload klien. `donor_id` yang tak ada → diganti donor default (`commit.py:251-265`).
2. ⚠2 **Total limit vs total posting.** Limit dihitung dari Σ field produk (`monitoring/authorization/service.py:463-477`), `batchupload.totalamount` dari Σ `rows[*].amount` (nilai klien, `commit.py:193`), sedangkan `transaction.amount` dari Σ produk. Karena `validate_row_amounts` memaksa `amount ≈ Σ produk`, ketiganya seharusnya sama; bila validasi dilewati, angka header batch bisa menyimpang.
3. ⚠3 `batchupload.authorizeduser` diisi **sama dengan** `uploaduser` (`$5, $5`, `commit.py:198-199`) = pembuat submission, **bukan** supervisor yang mengapprove. Jejak approver hanya ada di `otorisasi.approval_log`. Batch juga langsung `authstatus='A'`.
4. ⚠4 **Atomisitas seluruh batch dalam satu transaksi DB** (`commit.py:187-188`): ribuan baris = satu transaksi panjang dengan lock `financialaccount`/`donortotalfund` terus tertahan; kegagalan di baris terakhir me-rollback seluruhnya. Tidak ada heartbeat seperti pada jalur batch dokumen 09; penanganan macet mengandalkan sweeper otorisasi (`PERLU_CEK_MANUAL`, lihat 00).
5. ⚠5 **Donor yang dibuat otomatis tidak dibatalkan saat hapus batch**; counter `fund.custom_idgen` juga tidak dikembalikan (`commit.py:476-671`). Hapus juga tidak mengecek apakah transaksi hasil upload sudah dipakai proses lain (mis. sudah masuk laporan/penutupan).
6. ⚠6 **Entity tidak terdaftar di `_ENTITY_MENU` BFF** (`monitoring.py:16-47`): `zis_multi_bank_upload`/`zis_multi_bank_delete` hanya ada di `otorisasi.entity_config` (menu_key lama `keuangan.monitoring.otorisasi`). Konsekuensi dari pembacaan kode (perlu uji): submitter tanpa `monitoring:view` tidak melihat submission-nya di daftar "milik sendiri" (`_viewable_entity_types`), dan `get_submission` untuk non-approver jatuh ke `_check_dynamic_menu` → 403 `entity_type tidak diizinkan`. Approver `finance.monitoring.authorization:edit` tidak terdampak. Tidak ada renderer detail payload di `components/authorization/payload/` untuk entity ini (hanya Donor, GA, HR, dst.).
7. ⚠7 **Tipe batch `'M'` dipakai bersama Upload Penghimpunan** (lihat [09 · ⚠7](09-upload-collection.md#catatan-review)): daftar/detail ZMB memfilter `batchuploadtype='M'` sehingga batch dari jalur dokumen 09 ikut tampil di sini (dan sebaliknya); `delete_from_payload` pun akan memproses batch `'M'` mana pun, termasuk dari dokumen 09. Data dev: `M`=494 batch, semua `A`.
8. ⚠8 **Dua mekanisme cabang**: daftar memakai `branch_code` (filter sama persis `COALESCE(b.branchcode,'') = $n`), detail/hapus memakai `scope_branch` (`add_branch_filter`). Untuk `branch_access='all'` BFF mengirim `branch_code=''` → tanpa filter. Dispatch memakai `eff_branch = branch_code or '001'` (`commit.py:170`): user akses `all` selalu menyimpan batch/transaksi ber-cabang `001`, dan rekening produk fallback ke cabang `001` bila tidak ditemukan (`commit.py:105`) — posting bisa mengenai rekening cabang lain tanpa peringatan.
9. ⚠9 `fund.donortotalfund` dibaca-lalu-ditulis tanpa `FOR UPDATE` dan tanpa unique `(donorid, fundentity)` pada jalur upload (`commit.py:136-159`), padahal jalur hapus memakai `FOR UPDATE NOWAIT`. Dua upload paralel untuk donor yang sama dapat menghasilkan baris ganda.
10. ⚠10 **Regex donor legacy memakai `\D+`** (`parse.py:21-25`): nama diambil hingga digit pertama/akhir teks sehingga bisa memuat kata ekor (mis. "BUDI SANTOSO MENURUT…"); pencocokan ke `donor_map` memakai kesamaan persis (UPPER, tanda `"` dibuang), jadi donor yang sama dengan variasi teks cenderung dibuat sebagai donor baru. Nomor baris pada pesan error (`Transaksi nomor N`) adalah nomor urut baris yang lolos filter `TotalKredit>0`, bukan nomor baris Excel.
11. ⚠11 Baris Excel dianggap kosong hanya dari kolom A (`parse.py:173-178`); dua baris berturut-turut tanpa kolom A menghentikan pembacaan sisa file tanpa peringatan.
12. ⚠12 `uploaddate` pada daftar/detail dipotong menjadi tanggal (`CAST(CAST(… AS DATE) AS VARCHAR)`), jam upload hilang; pengurutan memakai `uploaddate DESC, batchid DESC`.
13. ⚠13 Kunci duplikat parse mencakup **semua** `batchuploaditem` (termasuk batch penghimpunan dokumen 09 dan data legacy tipe `B`) dan mengabaikan rekening bank; dua mutasi berbeda bank dengan tanggal/keterangan/nominal/ref sama dianggap duplikat.
14. ⚠14 Jalur BFF `submit` membaca body dengan `request.json()` tanpa `session_json` dan tidak menimpa field apa pun; satu-satunya data sesi yang dipercaya adalah `user_id` dan `branch_code` di query (BFF → api-python).
