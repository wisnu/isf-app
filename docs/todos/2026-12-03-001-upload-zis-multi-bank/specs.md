# Specs: Upload ZIS Multi Bank
**Portal**: `zakat`
**Domain**: `finance` (sub-domain `upload/zis-multi-bank`, menu key prefix `finance.upload.zis_multi_bank*`)
**Tipe**: Upload/Batch + Approval Workflow (Otorisasi Maker-Checker)
**Legacy Ref**: `docs/legacy-apps/core/dialogs/Transaksi/fFundCollectionUploadMulti*`, `fFundCollectionUploadList*`, `fFundCollectionUploadMultiView*`
**Tanggal**: `2026-12-03`

---

## Konteks

Fitur tambahan **Upload ZIS Multi Bank** memungkinkan operator mengunggah file mutasi penerimaan ZIS (Zakat, Infaq, Wakaf, Qurban, Non-Halal, Fidyah) dari berbagai rekening bank sekaligus dalam satu file Excel (`.xls` / `.xlsx`), memetakan 14 produk penghimpunan per baris, mengekstrak nama donatur dari keterangan mutasi, dan memprosesnya melalui alur otorisasi maker-checker (`otorisasi.submission` + background dispatcher) hingga membentuk batch upload (`batchuploadtype = 'M'`), transaksi penghimpunan (`SDMULTI`), jurnal akuntansi, serta mendukung pembatalan/rollback batch secara atomik. Fitur ini berjalan berdampingan dengan `Upload Penghimpunan` (`/finance/upload/collection`) dan `Upload ZIS Rutin` (`/finance/upload/zis-routine`).

---

## Alur Data

```mermaid
sequenceDiagram
  actor ACC as User ACC (Uploader)
  actor SPV as User SPVKEU (Approver)
  participant Vue as web-vue (:5173)
  participant BFF as bff-api (:7000)
  participant API as api-python (:8000)
  participant DB as mziss_laz
  participant BG as BackgroundTask

  rect rgb(230, 240, 255)
  Note over ACC,API: 1. DOWNLOAD TEMPLATE & PARSE PREVIEW
  ACC->>Vue: Klik "Download Template"
  Vue->>BFF: GET /api/finance/upload/zis-multi-bank/template
  BFF->>API: proxy GET (require_menu finance.upload.zis_multi_bank)
  API-->>Vue: stream .xlsx (19 kolom header)

  ACC->>Vue: Pilih file .xls/.xlsx + isi Keterangan + klik "Parse File"
  Vue->>BFF: POST /api/finance/upload/zis-multi-bank/parse (multipart file)
  BFF->>API: proxy POST + branch_code dari session
  API->>DB: SELECT bankaccountno (cashaccount), existing refs (batchuploaditem), donors (fund.donor), DEF_DONOR
  API->>API: Validasi baris, cek sum 14 produk, ekstrak nama donatur (5 regex)
  API-->>Vue: {filename, summary, rows[], invalid_rows[]}
  end

  rect rgb(225, 248, 232)
  Note over ACC,DB: 2. SUBMIT KE OTORISASI (MAKER)
  ACC->>Vue: Review tab Data Upload / Data Invalid, klik "Proses Transaksi"
  Vue->>BFF: POST /api/finance/upload/zis-multi-bank/submit
  Note over BFF: inject user_id & branch_code dari session
  BFF->>API: proxy POST
  API->>DB: INSERT otorisasi.submission (entity_type='zis_multi_bank_upload', status='PENDING')
  API-->>Vue: {submission_id, status: 'PENDING', kode_entri: 'TRANS046'}
  Vue-->>ACC: Toast "Upload ZIS Multi Bank disubmit untuk otorisasi"
  end

  rect rgb(255, 244, 224)
  Note over SPV,BG: 3. OTORISASI & BACKGROUND DISPATCH (CHECKER)
  SPV->>Vue: Buka Otorisasi -> pilih submission zis_multi_bank_upload -> klik "Setujui"
  Vue->>BFF: POST /api/finance/monitoring/authorization/{id}/approve
  BFF->>API: proxy POST -> status='PROCESSING'
  API-->>BG: Jalankan dispatcher zis_multi_bank_upload
  BG->>DB: BEGIN TRANSACTION -> INSERT batchupload ('M') + batchuploaditem
  BG->>DB: Auto-create donor baru (fund.donor + fund.individualdonor, AUTOREG) bila enabled
  BG->>DB: Loop item: INSERT transaction ('SDMULTI', channelaccountno), transactionitem, accounttransactionitem
  BG->>DB: UPDATE financialaccount.balance & upsert fund.donortotalfund (entity + entity=0)
  BG->>DB: INSERT journal + journalitem + journalblock + transhistoryofchanges ('I')
  BG->>DB: UPDATE otorisasi.submission SET status='AUTHORIZED'
  end

  rect rgb(255, 232, 232)
  Note over ACC,BG: 4. LIST, DETAIL & HAPUS/ROLLBACK BATCH
  ACC->>Vue: Buka Daftar Upload ZIS Multi Bank -> klik "Tampilkan"
  Vue->>BFF: GET /api/finance/upload/zis-multi-bank/batches
  BFF->>API: proxy GET (batchuploadtype='M') -> {rows[], pagination}
  ACC->>Vue: Buka Detail Batch -> klik "Hapus Batch"
  Vue->>BFF: DELETE /api/finance/upload/zis-multi-bank/batches/{batch_id}
  BFF->>API: proxy DELETE -> INSERT otorisasi.submission (entity_type='zis_multi_bank_delete', PENDING)
  SPV->>Vue: Setujui penghapusan di Otorisasi
  API-->>BG: Dispatcher zis_multi_bank_delete -> CREATE TEMP TABLE ON COMMIT DROP -> lock FOR UPDATE NOWAIT -> reverse balance & donortotalfund -> delete journal/tx/batch -> transhistoryofchanges ('D')
  end
```

---

## Endpoint Contract

Semua endpoint BFF berada di bawah prefix `/api/finance/upload/zis-multi-bank` dan diproxy ke `api-python` dengan path yang sama. Session user (`user_id`, `branch_code`) **selalu** di-resolve di BFF dari session (`_resolve_branch`), tidak pernah dipercaya dari payload frontend.

### 1. `GET /api/finance/upload/zis-multi-bank/template`
**Auth**: `require_menu("finance.upload.zis_multi_bank")`
**Response**: Binary `.xlsx` (`Content-Disposition: attachment; filename="template-upload-zis-multi-bank.xlsx"`).
- Row 1 berisi 19 nama kolom persis sesuai urutan parsing (`NoRekening`, `Tanggal`, `Keterangan`, `NoRef`, `TotalKredit`, `ZakatProfesi`, `ZakatMaal`, `ZakatFitrah`, `ZakatPerusahaan`, `Infaq`, `InfaqTerikat`, `DPU`, `AnakYatim`, `AnakAsuh`, `TitipanWakaf`, `TitipanQurban`, `Qurban`, `NonHalal`, `Fidyah`).
- Kompatibel langsung jika diisi mulai Row 2 dan di-upload ulang tanpa menghapus baris contoh.

### 2. `POST /api/finance/upload/zis-multi-bank/parse`
**Auth**: `require_menu("finance.upload.zis_multi_bank")`
**Request**: `multipart/form-data` dengan field `file` (`.xls` atau `.xlsx`).
**Validasi per baris** (mulai row 2, berhenti setelah 2 baris kosong berturut-turut pada kolom 1, skip baris `TotalKredit <= 0`):
1. Format tanggal `DD/MM/YYYY` valid (atau serial date Excel pada `.xls`/`.xlsx`).
2. `NoRekening` terdaftar di `transaction.cashaccount.bankaccountno`.
3. Tidak duplikat di `transaction.batchuploaditem` berdasarkan `(transactiondate, description, amount, referenceno)`.
4. `ABS(sum(14 kolom produk) - TotalKredit) <= 0.01`.
5. Ekstrak `donor_name_from_desc` via 5 pattern regex dan cocokkan dengan `fund.donor JOIN fund.individualdonor`.

**Response (`200 OK`)**:
```json
{
  "data": {
    "filename": "mutasi-desember.xlsx",
    "summary": {
      "total_record": 10,
      "total_valid": 9,
      "total_invalid": 1,
      "total_amount": 5250000
    },
    "rows": [
      {
        "row_no": 2,
        "bank_account_no": "1234567890",
        "transaction_date": "2026-12-01",
        "description": "TRANSFER DARI BUDI SANTOSO",
        "reference_no": "REF-001",
        "amount": 500000,
        "donor_id": 120,
        "donor_name_from_desc": "BUDI SANTOSO",
        "is_donor_registered": "T",
        "zakat_profesi": 300000,
        "zakat_maal": 200000,
        "zakat_fitrah": 0,
        "zakat_perusahaan": 0,
        "infaq": 0,
        "infaq_terikat": 0,
        "dpu": 0,
        "anak_yatim": 0,
        "anak_asuh": 0,
        "titipan_wakaf": 0,
        "titipan_qurban": 0,
        "qurban": 0,
        "non_halal": 0,
        "fidyah": 0,
        "is_valid": true,
        "process_message": "Valid"
      }
    ],
    "invalid_rows": [
      { "row_no": 5, "invalid_message": "Data Nominal tidak sesuai dengan detail dana" }
    ]
  }
}
```

### 3. `POST /api/finance/upload/zis-multi-bank/submit`
**Auth**: `require_menu("finance.upload.zis_multi_bank")`
**Body**:
```json
{
  "filename": "mutasi-desember.xlsx",
  "description": "UPLOAD MUTASI MULTI BANK DESEMBER 2026",
  "rows": [ "..." ]
}
```
**Validasi server-side**:
- `description` tidak boleh kosong.
- `rows` minimal 1 baris.
- Tidak boleh ada baris dengan `is_valid = false` (jika ada → `400 Bad Request`).

**Response**: `{ "data": { "submission_id": 42, "status": "PENDING", "kode_entri": "TRANS046", "entity_type": "zis_multi_bank_upload" } }`

### 4. `GET /api/finance/upload/zis-multi-bank/batches`
**Auth**: `require_menu("finance.upload.zis_multi_bank_list")`
**Query params**: `page` (default `1`), `limit` (default `25`), `begin` (ISO date), `end` (ISO date), `search` (opsional, filter `filename`/`description`).
**Response**: `{ "data": { "rows": [...], "pagination": { "page": 1, "limit": 25, "total": 10, "total_pages": 1 } } }`

### 5. `GET /api/finance/upload/zis-multi-bank/batches/{batch_id}`
**Auth**: `require_menu("finance.upload.zis_multi_bank_list")`
**Response**: Header batch + daftar `items` lengkap (14 kolom nominal, `transaction_no`, `donor_name_from_desc`, `donor_status`: `'0'`=Default, `'1'`=Terdaftar, `'2'`=Baru).

### 6. `DELETE /api/finance/upload/zis-multi-bank/batches/{batch_id}`
**Auth**: `require_menu("finance.upload.zis_multi_bank_list")`
**Proses**: Cek batch `batchuploadtype = 'M'` ada dan belum ada permohonan hapus `PENDING`/`PROCESSING` → panggil `otorisasi_svc.save_and_submit(entity_type='zis_multi_bank_delete', module='keuangan', payload={'batch_id': batch_id, ...})`.
**Response**: `{ "data": { "submission_id": 43, "status": "PENDING", "kode_entri": "TRANS047", "entity_type": "zis_multi_bank_delete" } }`

---

## Database

### Tabel & Migration
- **Tabel transaksi**: `transaction.batchupload`, `transaction.batchuploaditem`, `transaction.transaction`, `transaction.transactionitem`, `transaction.accounttransactionitem`, `transaction.financialaccount`, `transaction.journal`, `transaction.journalitem`, `transaction.journalblock`, `transaction.transhistoryofchanges`, `fund.donor`, `fund.individualdonor`, `fund.donortotalfund`.
- **Migration DDL**: `infra/db/migrations/transaction/013_upload_zis_multi_bank_ensure_cols.sql` (idempotent `ADD COLUMN IF NOT EXISTS` memastikan `amountzakatperusahaan`, `amountinfaqterikat`, `amounttitipanqurban` di `transaction.batchuploaditem` dan `authstatus` di `transaction.batchupload` selalu ada).
- **Otorisasi Entity Config**: `infra/db/migrations/seed/seed-otorisasi-zis-multi-bank-config.sql` (dijalankan ke `mziss_laz`):
  - `('zis_multi_bank_upload', 'keuangan', 1, 'Upload Data Penghimpunan ZIS Multi Bank', 'keuangan.monitoring.otorisasi')`
  - `('zis_multi_bank_delete', 'keuangan', 1, 'Hapus Batch Upload ZIS Multi Bank', 'keuangan.monitoring.otorisasi')`
- **DWH View**: Tidak ada (bukan modul laporan).

### Discriminators (KRITIS — wajib di-hardcode di service/commit)
1. `transaction.batchupload.batchuploadtype` = `'M'`
2. `transaction.transaction.transactioncode` = `'SDMULTI'`
3. `transaction.transaction.channelcode` = `'A'`
4. `transaction.transaction.channelaccountno` = `cashaccount.accountno` (diisi agar rollback hapus dapat mencocokkan akun bank!)
5. `transaction.transaction.authstatus` = `'A'`, `isposted` = `'T'`
6. `transaction.accounttransactionitem.accounttitype` = `'D'` (kredit produk) dan `'A'` (debit bank)
7. `transaction.accounttransactionitem.isupdatebalance` = `'T'`
8. `fund.donortotalfund.fundentity` = `1..5` (per kategori dana) **DAN** `0` (total keseluruhan donatur)
9. `fund.individualdonor` (auto-create) = `isinternalemployee='F'`, `donorgroup='N'`, `donortype='I'`, `input_user='AUTOREG'`
10. `transaction.journalblock` = `subsystemcode='CORE'`, `transaction_tag='SDMULTI'`

---

## Menu Key & 3-Way Consistency

| Key | Label | Route | Roles Default |
|---|---|---|---|
| `finance.upload.zis_multi_bank` | `Upload ZIS Multi Bank` | `/finance/upload/zis-multi-bank` | `ACC` (dapat ditambah `KEU` sesuai konfirmasi) |
| `finance.upload.zis_multi_bank_list` | `Daftar Upload ZIS Multi Bank` | `/finance/upload/zis-multi-bank/list` (detail: `/finance/upload/zis-multi-bank/:id`) | `ADMIN, SPVKEU, KEU, ACC, SPVACC` |

Sinkronisasi wajib di 4 tempat:
1. `apps_zakat/web-vue/src/shared/constants/menu-keys.ts`
2. `apps_zakat/web-vue/src/modules/finance/routes.ts`
3. `apps_zakat/web-vue/src/modules/finance/menu.ts` (di grup `Upload`)
4. `infra/db/migrations/seed/seed-menu-upload-zis-multi-bank.sql` (database `isf_auth_zakat`)

---

## Frontend Views & Integrasi Otorisasi

1. **`UploadZisMultiBankView.vue`** (`/finance/upload/zis-multi-bank`):
   - Input file `.xls,.xlsx` + tombol `Download Template` + input `Keterangan` (wajib, uppercase) + tombol `Parse File`.
   - 3 Kartu ringkasan: `Total Data`, `Total Data Invalid`, `Total Nominal`.
   - 2 Tab:
     - `Data Upload`: `<Paginator>` di atas `<DataTable>` (25 baris/halaman), menampilkan No, No Rekening, Tgl Transaksi (`dmy()`), Keterangan, Nominal, Nama Donatur, Status Nama Donatur (`Terdaftar` / `Tidak Terdaftar`), 14 kolom produk, Status Validasi.
     - `Data Invalid`: daftar No & Keterangan Validasi.
   - Tombol `Proses Transaksi`: aktif hanya bila `description.trim() !== ''`, `rows.length > 0`, dan `total_invalid === 0`; menampilkan fase sukses dengan ID submission & tautan ke daftar.
2. **`UploadZisMultiBankListView.vue`** (`/finance/upload/zis-multi-bank/list`):
   - Filter `DateField` Dari/Sampai (default 60 hari terakhir) + search + tombol `Tampilkan` (tidak auto-fetch pada mount).
   - `<Paginator>` di atas `<DataTable>` (25 baris/halaman) dengan aksi Lihat Detail (`/finance/upload/zis-multi-bank/:id`) dan Hapus Batch.
3. **`UploadZisMultiBankDetailView.vue`** (`/finance/upload/zis-multi-bank/:id`):
   - Card header info batch (`filename`, `upload_date`, `upload_user`, `description`, `total_record`, `total_amount`, `authorized_user`).
   - `<Paginator>` di atas `<DataTable>` item (termasuk `transaction_no`, 14 kolom nominal, status donor).
   - Tombol `Hapus Batch` (dialog konfirmasi → `DELETE /api/finance/upload/zis-multi-bank/batches/{id}` → toast sukses submit otorisasi `TRANS047`).
4. **Integrasi halaman Otorisasi SPVKEU**:
   - Tambahkan label & preview `zis_multi_bank_upload` dan `zis_multi_bank_delete` di `AuthorizationView.vue`, `SubmissionHistoryView.vue`, dan `SubmissionDetailDrawer.vue`.

---

## Catatan Implementasi

- Semua query SQL di PostgreSQL wajib memakai `CAST(x AS type)`, **bukan** syntax `x::type`.
- Pada regex ekstraksi nama donatur dari `description`, letakkan pattern `TRF\s+DARI\s+-\s+(?P<NAMA>\D+)` **sebelum** `TRF\s+DARI\s+(?P<NAMA>\D+)` agar tanda hubung tidak terbaca sebagai bagian dari nama donatur.
- Pada `parse.py`, gunakan `openpyxl` untuk `.xlsx` dan `xlrd` untuk `.xls`; pastikan `xlrd` tersedia di `apps_zakat/api-python/requirements.txt` (atau container image `api-python`).
- Pada `commit.py`, rollback delete menggunakan `CREATE TEMP TABLE tmp_tx_group (...) ON COMMIT DROP` di dalam `async with conn.transaction():` sehingga aman untuk concurrent request (tidak memakai shared physical temp table).
- `branch_code` pada lookup `productaccount` menggunakan `branch_code` dari akun/session (fallback `'001'` hanya bila `branch_code` kosong saat user memiliki akses `all`).

---

## Poin Konfirmasi Sebelum Implementasi (Fase 2)

Mohon konfirmasi 3 poin desain berikut sebelum implementasi dimulai:
1. **Auto-create donor baru (`IsCreateNewDonor`)**: Apakah nama donatur hasil ekstraksi regex yang belum terdaftar di `fund.donor` otomatis dibuatkan record baru di `fund.donor` + `fund.individualdonor` (`AUTOREG`, sesuai parity legacy), atau fallback ke `DEF_DONOR`? *(Rekomendasi: Parity legacy — auto-create donor baru)*
2. **Role akses menu `Upload ZIS Multi Bank` (`finance.upload.zis_multi_bank`)**: Apakah mengikuti legacy hanya `ACC` (dengan `SPVKEU` sebagai approver di menu Otorisasi), atau role `KEU` juga diberi akses upload? *(Rekomendasi: `ACC` + `KEU` untuk fleksibilitas operasional, tetap dengan approval `SPVKEU`)*
3. **Validasi ketat saat submit**: Apakah submit tetap diblokir jika ada 1 baris invalid (`TotalRecordInvalid > 0`, sesuai legacy `_intr.py`), atau boleh submit baris valid saja? *(Rekomendasi: Strict block sesuai legacy agar total mutasi bank tidak selisih)*
