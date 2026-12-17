# Specs: Upload ZIS Non Rutin
**Portal**: `zakat`
**Domain**: `finance` (sub-domain `upload/zis-non-routine`, menu key prefix `finance.upload.zis_non_routine*`)
**Tipe**: Approval (upload batch + maker-checker) + List/Detail + Hapus via otorisasi
**Legacy Ref**: `docs/legacy-apps/core/dialogs/Transaksi/fFundCollectionUploadBank*`, `fFundCollectionUploadList*`, `fFundCollectionUploadView*` (lihat `MIGRATION_ANALYSIS.md` di folder ini)
**Tanggal**: 2026-12-18

---

## Konteks

Upload ZIS Non Rutin adalah upload **mutasi rekening koran mentah satu bank** (Mandiri / BSI) untuk penerimaan ZIS non rutin. Operator memilih **satu rekening bank** (yang punya produk default), mengunggah file mutasi, sistem mengekstrak nama donatur dari keterangan, lalu batch diajukan ke otorisasi maker-checker. Setelah disetujui, dispatcher memposting batch `batchuploadtype='B'`, transaksi `SDULBA`, dan jurnal (debet bank / kredit produk default). Batch dapat dihapus (rollback atomik) lewat otorisasi selama periode akuntansinya masih terbuka.

Fitur ini ≈ **Upload ZIS Multi Bank** (`zis_multi_bank`) dengan 1 rekening + 1 produk, kecuali parser file (per bank, bukan template tunggal). Sekitar 70% logika commit/donor/otorisasi/list/hapus di-reuse.

---

## Keputusan

### Keputusan final user (2026-12-18)

| # | Topik | Keputusan |
|---|---|---|
| K1 | Format file | **Parser per bank (parity legacy)**: Mandiri `bankcode 001` → `.xls`; BSI `bankcode 002` → `.xls` **dan** `.csv`. Bank dideteksi **server** dari `bankcode` rekening di DB (`cashaccount` → `bank`), **bukan** dari client. Bank lain → **ditolak** dengan pesan jelas: `Format mutasi bank <nama bank> belum didukung`. Dropdown bank boleh menandai/menyaring bank yang didukung (lihat `GET /banks`). Parser **defensif**: `try/except` per baris → baris `is_valid=false` + `process_message`, bukan crash/500. |
| K2 | Batch lama | **Semua** batch `batchuploadtype='B'` (termasuk ±1990 batch legacy 2013–2026) tampil di Daftar + Detail. **Hapus** (via otorisasi `zis_non_routine_delete`) hanya diizinkan bila periode akuntansi **semua tanggal transaksi** batch masih terbuka — dicek server saat **submit hapus** DAN saat **dispatcher** berjalan. |
| K3 | Duplikat | Key `(rekening bank [batchupload.accountno], transactiondate, description, amount)` — **dibatasi per rekening**, bukan global (beda dari legacy yang global tanpa rekening). |
| K4 | Otorisasi | Ikuti limit: `otorisasi_svc.save_and_submit('zis_non_routine_upload')`; `ENTITY_TRANSACTION_CODE['zis_non_routine_upload'] = 'SDULBA'`; amount extractor = Σ `rows[*].amount` **dihitung ulang server** (fail-closed). Batch ≤ limit → auto-AUTHORIZED; > limit / tanpa limit → PENDING. Hapus **tidak** didaftarkan di `ENTITY_TRANSACTION_CODE` → selalu PENDING (pola Multi Bank). |

### Temuan file sampel (2026-12-18, `testing/ui-e2e/fixtures/`, tidak di-commit — berisi nama asli)

| File | Format nyata | Layout | Status |
|---|---|---|---|
| `zis-accountstatement-mandiri.xls` | XLS (BIFF, 2 sheet → pakai sheet pertama) | baris 1 header `Tgl., Tgl. Val., Rincian Transaksi, No. Referensi, Debit, Kredit, Saldo, Branch Code`; data mulai baris 2; **semua sel teks** — tgl val `dd/mm/yyyy` (kol 2), Debit/Kredit `"1,000,000.00"`; Rincian sering **kosong/spasi** → pakai nama produk (parity) | cocok legacy §4 |
| `zis-accountstatement-bsi.xlsx` | **XLSX** (bukan .xls) | baris 1–10 info rekening, baris 12 header `Date, FT Number, Description, Currency, Amount, DB, CR, Balance`; data baris 13; Date teks `YYYY-MM-DD HH:MM:SS`; Amount teks `"10,000.00"` **atau int**; kredit bila kol 7 == `CR` | layout = legacy BSI xls, ekstensi .xlsx |
| `zis-accountstatement-bsi-csv.xlsx` | identik byte-per-byte dengan `bsi.xlsx` | — | **bukan CSV — abaikan** (user: belum punya BSI csv) |
| `zis-accountstatement-bsm-csv.csv` | CSV (Bank Syariah Mandiri, 2020) | 9 baris info + baris kosong, baris 11 header `TrxId, Tgl, Trx Time, D/K, Mutasi, Saldo, Keterangan`; data baris 12; field diawali spasi; Tgl `YYYYMMDD`; D/K `K`=kredit | = cabang CSV legacy §4 |

Keputusan turunan (orkestrator, bisa diubah):
- **K1a** BSI (`002`) menerima **.xlsx dan .xls** (layout sama; baca xlsx via openpyxl, xls via xlrd) + **.csv** layout BSM legacy (parity; diuji dengan fixture BSM). Mandiri (`001`) menerima **.xls dan .xlsx** (layout sama).
- Parser dipisah: *reader* (file → list baris nilai mentah) dan *mapper per bank* (baris → ParsedRow), sehingga logika bank diuji dengan baris sintetis tanpa perlu menulis .xls (xlwt tidak tersedia di image). Test integrasi memakai file asli hanya bila env `ZNR_FIXTURE_DIR` diisi (skip bila tidak) — file asli **tidak** di-commit.
- Mapper toleran: sel angka bisa str/int/float; strip spasi; header dicari (baris yang memuat `Kredit`/`CR`/`D/K`) dengan fallback ke indeks legacy.
- Data dev: rekening `002` hanya 3 (semua punya productid), `001` 35 (33 punya productid). Rekening BSI di fixture (7203030309) **tidak** ada di `mziss_laz_dev` (rekening wakaf) — E2E memakai rekening BSI dev yang ada; nomor rekening file **tidak** divalidasi terhadap rekening terpilih (parity).
- `transactionno` SDULBA terbaru di dev berformat `KM-2025-001-LAZ-0038241` (prefix kas masuk, bukan `SDULBA-…`) — python-builder memakai generator nomor yang sama dengan yang menghasilkan pola ini (cari di kode `_shared`/fund_collection), bukan pola SDMULTI.

### Default orkestrator (**asumsi, bisa diubah**)

| # | Topik | Default |
|---|---|---|
| A1 | Produk default | `cashaccount.productid` → rekening produk (`productaccount`) **cabang inputer**; **tanpa fallback** ke `'001'` (parity legacy; beda dari helper Multi Bank). Rekening tanpa `productid` → `422` "Bank yang dipilih belum memiliki produk default". Produk ada tapi `productaccount` cabang inputer tidak ada → `422` pesan jelas. |
| A2 | Donor matching | Reuse helper Multi Bank (`DONOR_PATTERNS`/`extract_donor_name`, `get_individual_donor_map` — UPPER + normalisasi) + `DEF_DONOR` default + **auto-create** donatur individu non-karyawan untuk nama baru (`iscreatenewdonor='T'`). |
| A3 | `validationstatus` | `'T'` (seperti Multi Bank). Consumer `_shared/commit.py:465` memperlakukan `'F'` secara khusus → hindari `'F'`. Legacy `'F'` tidak dipertahankan. |
| A4 | Label menu | "Upload ZIS Non Rutin" / "Daftar Upload ZIS Non Rutin". Role mengikuti seed Multi Bank. |
| A5 | Duplikat lintas tipe | Selain batch `'B'` pada rekening yang sama, item batch `'M'` dengan `bankaccountno = cashaccount.bankaccountno` yang sama **ikut dicek** (mutasi yang sama tak boleh masuk dua kali lewat dua menu). Bila ditolak user → cukup batch `'B'`. |
| A6 | Duplikat dalam satu file | Baris identik **dalam file yang sama** **tidak** ditandai duplikat (transfer kembar sah di mutasi bank; parity legacy). Cek hanya terhadap data yang sudah **tersimpan di DB**. Konsekuensi: file yang sama di-submit dua kali sebelum yang pertama di-approve lolos parse → **dispatcher wajib re-cek duplikat vs DB** dan menggagalkan batch kedua dengan pesan jelas (`dispatch_error`, status kembali `PENDING`). |
| A7 | Posting branch | Cabang posting = `primary_branch` session (parity legacy `GetUserInfo()[4]`), **bukan** `''` walau `branch_access='all'`. Scope list/detail tetap `branch_scope` (`'all'` → tanpa filter). Beda dari `_branch_for_session` Multi Bank yang mengembalikan `''` untuk akses `all`. |
| A8 | Nomor transaksi | `transactionno` SDULBA: python-builder **wajib** mencocokkan format dari data `mziss_laz_dev` (read-only, `SELECT transactionno FROM transaction.transaction WHERE transactioncode='SDULBA' ORDER BY transactionid DESC LIMIT 20`) sebelum menulis generator. Pola Multi Bank (`SDMULTI-{year}-{branch}-{cashcode}-{seq:07d}`) hanya sebagai kerangka, bukan jaminan format SDULBA. |
| A9 | Tanggal transaksi (parity report M2, keputusan orkestrator = parity data legacy) | `transaction.transactiondate` = **tanggal proses** (hari dispatch, zona `Asia/Jakarta`, pola `finance/closing`); `actualdate` = tanggal mutasi; `journal.journal_date` = tanggal mutasi; `journal.transaction_date` = waktu proses; `transactiontime`/`authdate`/`updatedate` = waktu proses. Periode yang dicek (submit, dispatcher, hapus) & cek duplikat tetap memakai **tanggal mutasi** (`batchuploaditem.transactiondate`/`actualdate`/`journal_date`); precheck Tutup Buku memakai `rows[*].transaction_date` (mutasi). Data legacy: 57.669/57.669 SDULBA `transactiondate = transactiontime::date`. |
| A10 | `transaction.batchid` (parity report m4) | Diisi **`transaction.transactionbatch`** per tanggal mutasi + user + cabang seperti legacy `BatchHelper.GetBatchUser` (lookup sama dengan `fund_collection._get_or_create_batch`; deskripsi `{USER}_{dd/mm/yyyy}`, inputer = approver, auto-approve → maker). Menghindari tabrakan id `batchupload` vs `transactionbatch` (1970 id bentrok di dev). Rollback tidak terpengaruh (pakai `batchuploaditem.transactionid`); `transactionbatch` tidak dihapus saat rollback (parity legacy). |
| A11 | `batchuploaditem.authstatus` (parity report m5) | Tetap **`'A'`** (legacy `'F'`). Alasan: konsumen `transaction/_shared/commit.py:approve_batch` memperlakukan item `authstatus <> 'A'` sebagai **belum diposting** → `'A'` mencegah posting ulang bila header batch pernah diklaim jalur upload penghimpunan (defense in depth; header `'A'` saat ini sudah menolak klaim). Tidak ada konsumen laporan/DWH yang membaca kolom ini. |

### Rekomendasi refactor (konflik merge)

Sesi lain sedang mengubah `zis_multi_bank/parse.py` dan `hc_zis/*` di main tree (belum commit). **Refactor minimal**: modul baru `zis_non_routine/` meng-**import helper dari `zis_multi_bank` apa adanya** (`extract_donor_name`, `repository.get_individual_donor_map`/`get_default_donor_id`, `commit._create_nonemployee_individual_donor`/`_upsert_donor_total_fund`/`_get_default_donor`/`_next_donor_no`). **Jangan** memindahkan file ke `upload/_shared/` pada fitur ini (menghindari konflik merge dengan sesi lain). Pemindahan ke `_shared/` ditunda ke todo terpisah setelah perubahan lain ter-merge. Konsekuensi: helper berawalan `_` di-import lintas modul — tambahkan komentar `# reuse: zis_multi_bank` dan test Multi Bank (`test_upload_zis_multi_bank.py`, `test_h2_zis_multi_bank_limit.py`) wajib tetap hijau. Fungsi yang **berbeda** (produk tanpa fallback `'001'`, duplikat per rekening, list/detail `'B'`, delete `'B'`/`SDULBA`) ditulis baru di modul ini.

### Keputusan arsitektur → ADR

Lihat `docs/adr/0005-upload-zis-non-routine.md` (parser per bank dengan deteksi server-side, hapus batch legacy dengan guard periode, duplikat per rekening). Nomor 0005 diambil dari urutan saat ini — verifikasi tidak bentrok saat merge.

---

## Alur Data

```mermaid
sequenceDiagram
  actor ACC as User ACC/KEU (Maker)
  actor SPV as User SPVKEU (Checker)
  participant Vue as web-vue (:5173)
  participant BFF as bff-api (:7000)
  participant API as api-python (:8000)
  participant DB as mziss_laz
  participant BG as BackgroundTask

  rect rgb(230, 240, 255)
  Note over ACC,DB: 1. PILIH BANK, DEFAULT, PARSE PREVIEW
  ACC->>Vue: Buka Upload ZIS Non Rutin
  Vue->>BFF: GET /api/finance/upload/zis-non-routine/banks
  BFF->>API: proxy (require_menu zis_non_routine, scope cabang session)
  API->>DB: SELECT cashaccount JOIN bank (bankcode, bankaccountno, productid)
  API-->>Vue: {rows: [{account_no, bank_name, supported, ...}]}
  ACC->>Vue: Pilih bank
  Vue->>BFF: GET /banks/{account_no}/defaults
  BFF->>API: proxy
  API->>DB: cashaccount.productid → product, DEF_DONOR → donor, productaccount (cabang inputer)
  API-->>Vue: {default_product_name, default_donor_name} / 422 bila produk belum diset
  ACC->>Vue: Pilih file (.xls/.csv) + isi Keterangan → "Baca & Validasi File"
  Vue->>BFF: POST /parse (multipart: file, account_no)
  BFF->>API: proxy POST (file + account_no; branch_code dari session)
  API->>DB: bankcode dari rekening → pilih parser (Mandiri/BSI), cek periode, duplikat per rekening, donor map
  API-->>Vue: {filename, bank_code, summary, rows[], invalid_rows[]}
  end

  rect rgb(225, 248, 232)
  Note over ACC,DB: 2. SUBMIT KE OTORISASI (MAKER)
  ACC->>Vue: Klik "Proses Transaksi"
  Vue->>BFF: POST /submit
  Note over BFF: inject user_id & branch_code (primary_branch) dari session
  BFF->>API: proxy POST
  API->>DB: REVALIDASI penuh (rekening+cabang, produk, periode, duplikat, nominal, tanggal)
  API->>DB: save_and_submit → INSERT otorisasi.submission ('zis_non_routine_upload')
  Note over API: Σ amount dihitung ulang server → cek limit SDULBA
  API-->>Vue: {submission_id, status: PENDING | AUTHORIZED}
  end

  rect rgb(255, 244, 224)
  Note over SPV,BG: 3. OTORISASI & DISPATCH (CHECKER)
  SPV->>Vue: Otorisasi → pilih submission → "Setujui"
  Vue->>BFF: POST /api/finance/monitoring/authorization/{id}/approve
  BFF->>API: status = PROCESSING → return < 1s
  API-->>BG: dispatcher zis_non_routine_upload (create_from_payload)
  BG->>DB: BEGIN. Re-cek periode semua tanggal + duplikat vs DB + produk/rekening
  BG->>DB: INSERT batchupload('B', accountno=bank, authstatus='A') + batchuploaditem
  BG->>DB: auto-create donor baru (JoinDate = tgl terawal)
  BG->>DB: per baris: transaction('SDULBA', channelcode 'A') + transactionitem C (produk) + D (bank) + accounttransactionitem + balance + donortotalfund (spesifik & 0) + journal + transhistoryofchanges 'I'
  BG->>DB: COMMIT. submission → AUTHORIZED (result_entity_id = batch_id)
  Note over BG: gagal → rollback, status PENDING + dispatch_error
  end

  rect rgb(255, 232, 232)
  Note over ACC,BG: 4. LIST, DETAIL, HAPUS
  ACC->>Vue: Daftar Upload ZIS Non Rutin → "Tampilkan"
  Vue->>BFF: GET /batches?begin&end&search&page&limit
  BFF->>API: proxy + branch scope (batchuploadtype='B')
  API-->>Vue: {rows, pagination}
  ACC->>Vue: Detail → "Ajukan Hapus"
  Vue->>BFF: DELETE /batches/{id}
  BFF->>API: proxy (scope_branch, user_id, branch_code)
  API->>DB: batch 'B' ada & dalam scope? pending delete? periode SEMUA tanggal transaksi terbuka?
  API->>DB: save_and_submit('zis_non_routine_delete') → PENDING
  SPV->>Vue: Setujui di Otorisasi
  API-->>BG: dispatcher zis_non_routine_delete
  BG->>DB: re-cek periode → temp table → FOR UPDATE NOWAIT → balik DonorTotalFund & FinancialAccount → DELETE journal/transaksi/batch → transhistoryofchanges 'D'
  end
```

---

## Endpoint Contract

Semua endpoint BFF di bawah prefix `/api/finance/upload/zis-non-routine`, diproxy ke api-python `/api/finance/upload/zis-non-routine` (router prefix `/finance/upload/zis-non-routine`). `user_id` / `branch_code` **selalu** dari session BFF, tidak pernah dari body/query frontend. Envelope respons mengikuti konvensi bff-api (`{data, meta}` / `{error:{code,message,details}, meta}`). Semua field JSON English snake_case.

Auth BFF: `require_menu("finance.upload.zis_non_routine", action=…)` untuk `banks`, `defaults`, `parse`, `submit`; `require_menu("finance.upload.zis_non_routine_list", action=…)` untuk `batches*`.

| Endpoint | Menu key | Action |
|---|---|---|
| `GET /banks` | `finance.upload.zis_non_routine` | `view` |
| `GET /banks/{account_no}/defaults` | `finance.upload.zis_non_routine` | `view` |
| `POST /parse` | `finance.upload.zis_non_routine` | `view` (preview, tidak menyimpan) |
| `POST /submit` | `finance.upload.zis_non_routine` | `tambah` |
| `GET /batches` | `finance.upload.zis_non_routine_list` | `view` |
| `GET /batches/{batch_id}` | `finance.upload.zis_non_routine_list` | `detail` |
| `DELETE /batches/{batch_id}` | `finance.upload.zis_non_routine_list` | `hapus` |

> Catatan: Multi Bank memakai `require_menu(_LIST_MENU)` tanpa `action` pada `batches*`; untuk fitur ini **tentukan `action` eksplisit** seperti tabel di atas agar `hapus` benar-benar dipaksakan di BFF (cek signature `require_menu` di `bff-api/app/core` sebelum menulis).
> Endpoint `GET /template` **tidak ada** (K1: file = mutasi bank mentah, bukan template). Tombol "Download Template" tidak ditampilkan; diganti panel "Format file yang didukung" (lihat UX).

### 1. `GET /banks`
Daftar rekening bank untuk dropdown (SearchSelect). `cashaccount JOIN bank`, di-scope cabang (`branch_scope`; user `'single'` hanya rekening cabangnya — **tentukan kolom cabang via `financialaccount.branchcode`**, cek di dev DB).

**Response**:
```json
{
  "data": {
    "rows": [
      {
        "account_no": "1010101001",
        "bank_account_no": "1234567890",
        "account_name": "ISF - MANDIRI OPERASIONAL",
        "bank_code": "001",
        "bank_name": "Bank Mandiri",
        "has_default_product": true,
        "supported": true,
        "accepted_extensions": ["xls"]
      }
    ]
  },
  "meta": { "request_id": "..." }
}
```
- `supported` = `bank_code` ∈ parser terdaftar (`001`→`['xls']`, `002`→`['xls','csv']`). UI menampilkan bank tak didukung **disabled + label "(belum didukung)"** (bukan disembunyikan, agar operator paham). Server **tetap** menolak pada `/parse` & `/submit` (jangan percaya UI).
- `account_no` = `cashaccount.accountno` (kunci internal, dipakai path/payload); `bank_account_no` = nomor rekening di bank (ditampilkan).

### 2. `GET /banks/{account_no}/defaults`
**Response `200`**:
```json
{
  "data": {
    "account_no": "1010101001",
    "bank_account_no": "1234567890",
    "bank_code": "001",
    "bank_name": "Bank Mandiri",
    "supported": true,
    "accepted_extensions": ["xls"],
    "default_product_id": 518,
    "default_product_name": "ZAKAT PROFESI",
    "default_donor_id": 1,
    "default_donor_name": "HAMBA ALLAH"
  }
}
```
**Error**: `404 NOT_FOUND` (rekening tidak ada / di luar scope cabang); `422 VALIDATION_ERROR` — "Bank yang dipilih belum memiliki produk default" (tanpa `productid`) atau "Rekening produk untuk cabang {branch} belum tersedia" (tanpa fallback `'001'`).

### 3. `POST /parse`
**Request**: `multipart/form-data` — `file` (`.xls` / `.csv`), `account_no` (string, wajib). `bank_code` **tidak** diterima dari client.
**Validasi**: BFF `read_upload(file, allowed_ext={xls, csv})` (tambahkan set ekstensi baru; `EXCEL_EXT` Multi Bank tidak memuat `csv` — cek) + batas ukuran; api-python memvalidasi ekstensi **sesuai bank** (mis. `.csv` pada Mandiri → `422 INVALID_FORMAT` "Bank Mandiri hanya mendukung file .xls").

**Aturan parser per bank** (dari `MIGRATION_ANALYSIS` §4; **kolom/baris mulai harus dikonfirmasi dengan file sampel asli** — lihat Pertanyaan Terbuka):

| Bank | Ekstensi | Baris mulai | Kolom | Filter | Tanggal | Nominal |
|---|---|---|---|---|---|---|
| Mandiri `001` | `.xls` (xlrd) | baris 2 (1 = header); berhenti bila kol-1 kosong 2 baris berturut-turut | kol2 = value date `d/m/Y` → `transaction_date`; kol3 = keterangan; kol5 = debit; kol6 = kredit | hanya `kredit > 0` | `split('/')` | angka dengan pemisah ribuan `,` dibuang → `Decimal` |
| BSI `002` `.xls` | `.xls` | baris 13; berhenti bila kol-1 kosong 2 baris | kol1 tgl `YYYY-MM-DD…`; kol3 keterangan; kol5 nominal; kol7 = `CR`/`DB` | hanya `CR` | `YYYY-MM-DD` | str → hapus `,`; bisa numerik |
| BSI `002` `.csv` | `.csv` (modul `csv`, **bukan** `split(',')` naif) | lewati baris 1–11, mulai baris 12; berhenti bila baris < 2 kolom | `[1]` tgl `YYYYMMDD`; `[3]` mnemonic; `[4]` nominal; `[6]` keterangan | hanya mnemonic `K` | `YYYYMMDD` | `Decimal` |

**Pasca-parse per baris** (urut): keterangan = newline dibuang + strip (kosong → nama produk default; backtick dibuang); `donor_name_from_desc` via `extract_donor_name` (urutan regex Multi Bank yang sudah dikoreksi); match `donor_map` → `is_donor_registered='T'` + `donor_id`; selain itu `donor_id = DEF_DONOR`, `is_donor_registered='F'`.

**Validasi per baris** (satu `process_message` per baris; baris invalid **tidak** menghentikan parse — parity "all-or-nothing" ada di submit, bukan di parse):
1. Format baris/tanggal/nominal rusak (exception per baris ditangkap) → `Format baris tidak valid: <alasan ringkas>` — **tidak pernah crash** (perbaikan risiko legacy Mandiri).
2. Nominal ≤ 0 / NaN / inf → `Nominal tidak valid`.
3. Tanggal di periode tertutup / di luar izin → pesan periode (`PeriodClosedError`).
4. Duplikat (K3/A5/A6) → `Data sudah pernah di upload`. Duplikat menimpa pesan periode (1 pesan/baris, parity legacy).

**Response `200`**:
```json
{
  "data": {
    "filename": "mutasi-mandiri-des-2026.xls",
    "bank_code": "001",
    "bank_name": "Bank Mandiri",
    "summary": { "total_record": 12, "total_valid": 11, "total_invalid": 1, "total_amount": 5250000 },
    "rows": [
      {
        "row_no": 2,
        "bank_account_no": "1234567890",
        "transaction_date": "2026-12-01",
        "description": "TRANSFER DARI BUDI SANTOSO",
        "amount": 500000,
        "donor_id": 120,
        "donor_name_from_desc": "BUDI SANTOSO",
        "is_donor_registered": "T",
        "is_valid": true,
        "process_message": "Valid"
      }
    ],
    "invalid_rows": [ { "row_no": 5, "invalid_message": "Data sudah pernah di upload" } ]
  },
  "meta": { "request_id": "..." }
}
```
**Error**: `404 NOT_FOUND` rekening; `422 INVALID_FORMAT` (ekstensi tak cocok / bank belum didukung — "Format mutasi bank <nama> belum didukung"); `422 VALIDATION_ERROR` (produk default belum ada); `400 PARSE_ERROR` (file tak terbaca / struktur tak dikenali); tidak ada baris kredit → `200` dengan `total_record=0` (UI menampilkan "Tidak ada data transaksi yang dapat diproses").

### 4. `POST /submit`
**Auth**: `finance.upload.zis_non_routine` + `tambah`. *`inputer_id` dan `branch_code` diinject BFF dari session.*

**Body**:
```json
{
  "filename": "mutasi-mandiri-des-2026.xls",
  "description": "PENERIMAAN ZIS NON RUTIN DESEMBER",
  "account_no": "1010101001",
  "rows": [
    {
      "row_no": 2,
      "transaction_date": "2026-12-01",
      "description": "TRANSFER DARI BUDI SANTOSO",
      "amount": 500000,
      "donor_id": 120,
      "donor_name_from_desc": "BUDI SANTOSO",
      "is_donor_registered": "T",
      "is_valid": true,
      "process_message": "Valid"
    }
  ]
}
```
**Revalidasi server (tidak percaya client; checklist B6/B12)** — urutan & status:

| Cek | Gagal → |
|---|---|
| `description` wajib (strip + UPPER, ≤ 200) | `400 SUBMIT_ERROR` |
| `rows` tidak kosong; maksimum baris (mis. 2000, konfigurasi) | `400 SUBMIT_ERROR` |
| `account_no` ada, dalam scope cabang user, `bank_code` didukung | `404` / `422` |
| produk default ada + `productaccount` cabang inputer ada (tanpa fallback) | `422 VALIDATION_ERROR` |
| per baris: `amount` finite & > 0; tanggal ISO valid; `description` ≤ 500 | `422 VALIDATION_ERROR` "Transaksi nomor N tidak valid: …" |
| `is_valid=false` pada baris mana pun (all-or-nothing) | `422 VALIDATION_ERROR` |
| periode akuntansi terbuka **semua** tanggal (`assert_posting_date_open`) — hitung ulang, abaikan `is_valid` client | `422` |
| duplikat vs DB per rekening — hitung ulang | `422` |
| `donor_id` ∈ `{DEF_DONOR} ∪ donor individu yang ada`; `is_donor_registered` konsisten (`T` ⇒ donor ada; nama baru hanya bila `F` + nama tidak kosong) | `422` |
| `total_amount` **tidak diterima**; dihitung server = Σ amount | — |

**Payload otorisasi** (`otorisasi.submission.payload`): `{filename, description, account_no, bank_code, product_id, total_rows, total_amount, rows[…]}` — `bank_code`/`product_id` diisi **server** dari DB.

**Response `200`**: `{ "data": { "submission_id": 321, "status": "PENDING", "entity_type": "zis_non_routine_upload" } }` — `status` bisa `AUTHORIZED` bila ≤ limit SDULBA (K4). `kode_entri` legacy `TRANS042` boleh disertakan hanya informatif.

### 5. `GET /batches`
**Auth**: `finance.upload.zis_non_routine_list` + `view`.
**Query**: `page` (1), `limit` (25, ≤100), `begin`, `end` (ISO, filter `uploaddate`), `search` (filename/description).
**Hardcoded**: `batchuploadtype = 'B'` (jangan ubah list Multi Bank). **Wajib** `branch_scope`/`add_branch_filter` (legacy tak memfilter cabang — A3/A11).

**Response**:
```json
{
  "data": {
    "rows": [
      {
        "batch_id": 2001,
        "upload_date": "2026-12-01",
        "upload_user": "RAIS",
        "filename": "mutasi.xls",
        "bank_account_no": "1234567890",
        "account_name": "ISF - MANDIRI OPERASIONAL",
        "bank_name": "Bank Mandiri",
        "description": "PENERIMAAN ZIS NON RUTIN",
        "branch_code": "001",
        "total_record": 12,
        "total_amount": 5250000,
        "auth_status": "A",
        "authorized_user": "HADI",
        "is_legacy": false
      }
    ],
    "pagination": { "page": 1, "limit": 25, "total": 1990, "total_pages": 80 }
  }
}
```
`is_legacy` = batch bukan hasil isf-app (cuma informatif; mis. `filename` kosong / dibuat sebelum tanggal go-live yang dikonfigurasi — **opsional, boleh ditunda**).

### 6. `GET /batches/{batch_id}`
**Auth**: `…_list` + `detail`. `batchuploadtype='B'` wajib (batch `M` → `404`), `scope_branch` diterapkan (lintas cabang → `404`, bukan `403`).

**Response**: header (field list + `bank_name`) + `items[]`:
```json
{
  "data": {
    "batch_id": 2001, "filename": "mutasi.xls", "description": "…", "upload_date": "2026-12-01",
    "upload_user": "RAIS", "authorized_user": "HADI", "branch_code": "001",
    "bank_account_no": "1234567890", "account_name": "…", "bank_name": "Bank Mandiri",
    "total_record": 12, "total_amount": 5250000, "auth_status": "A",
    "can_delete": true,
    "delete_blocked_reason": null,
    "items": [
      {
        "batch_item_id": 1, "row_no": 1, "transaction_date": "2026-12-01",
        "description": "…", "amount": 500000, "transaction_no": "SDULBA-…",
        "donor_name_from_desc": "BUDI SANTOSO", "donor_status": "1"
      }
    ]
  }
}
```
`donor_status`: `'0'` default, `'1'` terdaftar, `'2'` baru dibuat (logika sama dengan Multi Bank `get_batch_detail`). `can_delete` / `delete_blocked_reason` = hasil cek periode server (UI menonaktifkan tombol + tooltip alasan, mis. "Periode 2025-12 sudah ditutup"); tombol di UI bukan satu-satunya pertahanan.

### 7. `DELETE /batches/{batch_id}`
**Auth**: `…_list` + `hapus`. *Membuat pengajuan hapus (maker); bukan hapus langsung.*

| Kondisi | Status |
|---|---|
| Batch `'B'` tidak ada / di luar scope cabang | `404 NOT_FOUND` |
| Sudah ada submission hapus PENDING/PROCESSING untuk batch ini (`has_pending_delete_submission`, entity `zis_non_routine_delete`) | `409 DELETE_CONFLICT` |
| Ada tanggal transaksi batch di periode tertutup (K2) | `409 DELETE_CONFLICT` "Periode akuntansi {YYYY-MM} sudah ditutup; batch tidak dapat dihapus" |
| Batch `authstatus` ≠ `'A'` | `409 DELETE_CONFLICT` |

**Payload otorisasi hapus**: `{batch_id, filename, description, account_no, total_rows, total_amount}` — **diisi server dari DB**, bukan client. Dispatcher hanya mempercayai `batch_id`.
**Response `200`**: `{ "data": { "submission_id": 322, "status": "PENDING", "entity_type": "zis_non_routine_delete" } }`.

---

## Database

**Tabel**: `transaction.batchupload`, `transaction.batchuploaditem`, `transaction.transaction`, `transaction.transactionitem`, `transaction.accounttransactionitem`, `transaction.journal/journalitem/journalblock`, `transaction.financialaccount`, `transaction.cashaccount`, `transaction.bank`, `transaction.product`, `transaction.productaccount`, `transaction.parameterglobal`, `fund.donor`, `fund.individualdonor`, `fund.donortotalfund`, `transaction.transhistoryofchanges` — **semua sudah ada** (sudah dipakai Multi Bank; kolom via `013_upload_zis_multi_bank_ensure_cols.sql`). **Tidak ada DDL baru.**
**DWH View**: tidak ada (bukan laporan).
**Seed baru**: menu + `role_menu_permission` (auth DB) dan `otorisasi.entity_config` (business DB) — lihat plan Layer 4.

**Kolom kunci yang dipakai**:

| Kolom | Type | Keterangan |
|---|---|---|
| `batchupload.batchid` | SERIAL | PK (`seq_batchupload`) |
| `batchupload.batchuploadtype` | CHAR | **`'B'`** (Non Rutin) |
| `batchupload.accountno` | VARCHAR | `cashaccount.accountno` rekening bank terpilih (**terisi**, beda dari Multi Bank `NULL`) |
| `batchupload.uploaduser` / `authorizeduser` | VARCHAR | maker (session) / approver (dispatcher `user_id`) |
| `batchupload.branchcode` | VARCHAR | `primary_branch` maker |
| `batchupload.authstatus` | CHAR | `'A'` saat commit (otorisasi.submission yang menahan) |
| `batchuploaditem.validationstatus` | CHAR | `'T'` (A3) |
| `batchuploaditem.donorid` / `donornamefromdesc` / `iscreatenewdonor` | — | hasil pencocokan donor; `iscreatenewdonor='T'` bila nama baru dibuat |
| `batchuploaditem.productid` | INTEGER | produk default bank |
| `batchuploaditem.bankaccountno` / `referenceno` / kolom produk | — | **NULL** pada Non Rutin (kecuali keputusan A5 memerlukan `bankaccountno`) |
| `transaction.transactioncode` | VARCHAR | **`'SDULBA'`** |
| `transaction.channelcode` / `channelaccountno` | — | `'A'` / rekening bank |

**Discriminators** (hardcoded di query/dispatcher, bukan filter user):
- `batchupload.batchuploadtype` = `'B'` → Upload Bank = Non Rutin (Multi Bank = `'M'`; list/detail/delete wajib memfilter ini)
- `transaction.transactioncode` = `'SDULBA'` → transaksi hasil Non Rutin (Multi Bank `SDMULTI`, penghimpunan manual `SD001`). Delete wajib `batchid = :id` **dan** `transactioncode = 'SDULBA'`.
- `transaction.channelcode` = `'A'`; `transactionitem.parameterjournalid` = `'10'`; kode jurnal `'10'` hardcode
- `accounttransactionitem.accounttitype` = `'D'` (item produk/penghimpunan) / `'A'` (item bank) — filter rollback
- `fundentity` map `Z→1, T→2, I→2, W→3, A→4, N→5` (default `'I'`→2); `fundentity=0` = total donor (`DonorTotalFund` diupdate 2 baris: spesifik + 0)
- `batchupload.authstatus` / `batchuploaditem.authstatus` = `'A'`; `batchuploaditem.validationstatus` = `'T'`
- `parameterglobal.kode_parameter` = `'DEF_DONOR'` → donatur default
- `bank.bankcode`: `'001'` Mandiri, `'002'` BSI → dispatch parser

**Jurnal SDULBA per baris**: **D** rekening bank (`accounttitype='A'`, `channelaccountno`), **K** rekening produk (`accounttitype='D'`, `fundentity` dari `product.fundcategory`); `PercentageOfAmil` = `product.percentageofamilfunds`; `ReferenceNo=''`.

**Index (opsional, ditunda)**: cek duplikat per rekening `WHERE b.accountno = $1 AND i.transactiondate BETWEEN …` memakai `batchid` join + rentang tanggal file; bila lambat pada tabel besar, pertimbangkan index `batchuploaditem(transactiondate, amount)` via migrasi terpisah — **bukan** bagian fitur ini kecuali profiling menunjukkan perlu.

---

## Menu Key

| Key | Label | Roles (action) |
|---|---|---|
| `finance.upload.zis_non_routine` | `Upload ZIS Non Rutin` | ACC, KEU, ADM (`view`, `tambah`) |
| `finance.upload.zis_non_routine_list` | `Daftar Upload ZIS Non Rutin` | ACC, KEU, SPVKEU, ADM (`view`, `detail`, `hapus`); SPVACC (`view`, `detail`) |

Roles mengikuti seed Multi Bank (A4). Legacy List tanpa `AllowedGroups` → ambigu (analisis Pertanyaan #2); `SPVACC` tidak ada di tabel mapping role legacy — **dipertahankan seperti Multi Bank** (view+detail saja). **Approve** = `finance.monitoring.authorization` aksi `edit` (SPVKEU), bukan menu key baru. Seed ke `isf_auth_zakat_dev` dulu (`isf_auth_zakat` = produksi, jangan disentuh). Perubahan `role_menu` baru berlaku setelah **logout + login**.

---

## Keamanan

- **Menu key & aksi**: lihat tabel endpoint. `view` untuk preview (tidak menyimpan), `tambah` untuk submit, `hapus` untuk pengajuan hapus, `detail` untuk by-id.
- **Scope cabang**:
  - `GET /banks`, `/defaults`: batasi rekening ke cabang user (`branch_scope`); `single` tidak boleh melihat/memakai rekening cabang lain → `404`.
  - `GET /batches` list: `branch_scope` + `add_branch_filter` (**wajib**; legacy tidak memfilter — A3/A11).
  - `GET/DELETE /batches/{id}`: `ScopeBranch` pada by-id; lintas cabang → `404`.
  - `POST /parse` & `/submit`: `account_no` divalidasi terhadap scope cabang di server (jangan hanya percaya UI dropdown).
  - `branch_code` posting = `primary_branch` session (A7); dispatcher memakai `branch_code` dari baris `otorisasi.submission` (bukan payload).
- **Maker-checker**: `save_and_submit` + extractor limit `SDULBA` (K4). Hapus juga lewat submission (`zis_non_routine_delete`), tanpa kode limit → selalu PENDING. Daftarkan dispatcher di `_register_defaults()`; **cek** apakah `HOLD_GUARDED_ENTITIES`/`_HOLD_GUARD_PROVIDERS` perlu memuat entity ini (B6–B9, B13–B17: ADR-0004 memakai hold guard untuk entity sensitif; Multi Bank tidak) dan putuskan eksplisit — tulis di komentar kode. Kebijakan self-approve mengikuti default otorisasi (tidak menyimpang → tidak perlu ADR tambahan).
- **Identitas pelaku**: `inputer_id`/`uploaduser` dari session BFF (`session_json`/`require_actor`); `authorizeduser` = approver di dispatcher. Tidak ada `user_id` dari body.
- **Revalidasi server**: nominal, tanggal, periode, duplikat, rekening, produk, donor — dihitung ulang di `submit` **dan** dispatcher (A6). `is_valid`/`total_amount` dari client **diabaikan**. Extractor amount fail-closed (`None` bila baris kosong/negatif/NaN/inf).
- **Upload file (D/F)**: ekstensi allowlist per bank (`.xls`, `.csv`), batas ukuran + batas baris, baca via `xlrd`/`csv` (tanpa eval/shell), tangani file korup → `400 PARSE_ERROR` tanpa stack trace (`safe_error`). Nama file dimasukkan ke payload sebagai teks (tampil di UI **tanpa `v-html`**); sanitasi path (`basename`). Parse di thread/executor bila berat (lihat `test_upload_parse_offload.py`) agar event loop tidak terblok.
- **Concurrency/double posting**: dispatcher memakai idempotency submission (006); delete memakai `FOR UPDATE NOWAIT` (pola Multi Bank). Dispatcher create **tidak boleh** memposting batch yang `filename`+`accountno`+Σ identik dengan batch `'A'` yang sudah ada **tanpa** lolos cek duplikat item (A6).
- **PII / Export**: tidak ada export. Data donor yang tampil: nama hasil ekstraksi dari keterangan mutasi (sudah ada di Multi Bank); tidak menampilkan nomor identitas. Log **tidak** boleh memuat isi baris/keterangan lengkap (hanya `batch_id`, jumlah, `submission_id`). Dokumen ini tidak memuat DSN/token/PII nyata; fixture E2E memakai data sintetis.
- **Guard hapus (K2)**: periode terbuka semua tanggal — di submit **dan** dispatcher (race: periode ditutup di antara). Tidak ada guard rekon bank di legacy → bila ada konsep rekon bank di isf-app, tambahkan (Pertanyaan Terbuka #4).

---

## UX Layout (konsisten dengan Upload ZIS Rutin / Multi Bank)

Acuan nyata: `views/upload/zis-routine/UploadZisRoutineView.vue`, `UploadZisRoutineListView.vue`, `views/upload/zis-multi-bank/*` (struktur identik; **salin pola**, jangan membuat komponen baru kecuali tak ada yang cocok). Komponen: `PageHeader`, `Alert`, `Button`, `Input`, `SearchSelect`, `DateField`, `TablePagination` (**di atas tabel**, default 25/50/100), `Modal`, badge Tailwind, ikon Lucide, `useToast`, `api`/`ApiError` dari `@/shared/api/client`, `dmy()` dari `@/shared/utils/date`. Semua async: `loading` + toast sukses/gagal + `finally`. Tanpa `alert()/confirm()/console.log`; tanpa `v-html`.

### A. `UploadZisNonRoutineView.vue` — `/finance/upload/zis-non-routine`
- `PageHeader title="Upload ZIS Non Rutin" subtitle="Unggah mutasi rekening bank (Mandiri / BSI) untuk penerimaan ZIS non rutin."`; `Alert variant="destructive"` untuk `errorMsg`.
- State `phase = shallowRef<'idle'|'preview'|'submitted'>('idle')`.
- **Card form** (header slate-800, judul uppercase): 
  - `SearchSelect` **Bank** (label: kode + nama bank + no rek; opsi tak didukung disabled "(belum didukung)"). `onChange` → `GET /banks/{account_no}/defaults`; 422 → `Alert` di bawah dropdown ("Bank yang dipilih belum memiliki produk default…") dan tombol baca file disabled.
  - Field readonly **Nama Produk Default**, **Nama Donatur Default**.
  - `<input type="file">` `accept` mengikuti `accepted_extensions` bank terpilih (`.xls` / `.xls,.csv`); ganti bank → reset file & hasil parse.
  - `Input` **Keterangan** (wajib, uppercase, `maxlength=200`).
  - `Alert` info (3 poin hint legacy): pilih rekening bank; pilih file lewat "Pilih File"; lengkapi keterangan. Plus catatan format yang didukung. **Tanpa** tombol "Download Template".
  - Tombol **Baca & Validasi File** (disabled bila bank/file/keterangan kosong atau sedang parse/ `submitted`) dan **Reset**.
- **Fase preview**: 3 kartu ringkasan (Total Data / Total Invalid / Total Nominal); tab **Data Upload (n)** & **Data Invalid (n)**; `TablePagination` **di atas** tabel; `data-table`: No, Status (badge Valid hijau / Invalid merah), Tgl (`dmy()`), Keterangan, Nominal (kanan, `tabular-nums`), Nama Donatur, Status Donatur (badge biru "Terdaftar" `T` / amber "Baru" `F`+nama / abu "Default"), Keterangan Proses Upload.
- **Tombol "Proses Transaksi"** (emerald) disabled bila ada baris invalid / total 0 / submitting. Sukses → toast + state `submitted` (kartu hijau): Submission ID, status (PENDING/AUTHORIZED), tombol "Lihat Daftar Upload ZIS Non Rutin" (`router.push({name:'finance-upload-zis-non-routine-list'})`) dan "Upload File Lain".
- Gating `v-if` dengan auth store: tombol Proses hanya bila punya `tambah` (cek pola Multi Bank).

### B. `UploadZisNonRoutineListView.vue` — `/finance/upload/zis-non-routine/list`
- **Tanpa auto-load**; empty-state prompt "Atur filter lalu klik Tampilkan".
- Toolbar: `DateField` Dari / Sampai (default 60 hari terakhir, parity legacy), `Input` search (file/keterangan), tombol **Tampilkan**.
- `TablePagination` di atas (25/50/100, "Showing X–Y of Z"); tabel kolom: ID, Tgl Upload (`dmy()`), User, File, **Bank/Rekening**, Keterangan, Jumlah Item, Total Nominal (kanan), Status (badge).
- Aksi per baris: **Lihat Detail** (ikon Eye → `finance-upload-zis-non-routine-detail`), **Hapus** (ikon Trash, `v-if` punya `hapus`) → `Modal` konfirmasi "Ajukan Hapus" (peringatan: transaksi + jurnal akan dibalik setelah disetujui; bila `409` periode tertutup → toast alasan). Setelah sukses: toast "Pengajuan hapus dikirim untuk otorisasi".

### C. `UploadZisNonRoutineDetailView.vue` — `/finance/upload/zis-non-routine/:id`
- Header batch (Bank, Nama Rekening, No Rek, Tgl Upload, User Upload, Disetujui Oleh, Keterangan, Total Data, Total Nominal) + tabel item (No, Tgl Transaksi `dmy()`, Keterangan, Nominal, **Nomor Transaksi**, Status Donatur badge, Nama Donatur) dengan `TablePagination` di atas.
- Tombol **Ajukan Hapus** (`v-if hapus`); **disabled + tooltip `delete_blocked_reason`** bila `can_delete=false` (periode tertutup). Modal konfirmasi sama dengan list.
- Error `404` → `Alert` "Batch tidak ditemukan".

### D. Navigasi & Otorisasi UI
- Route (named): `finance-upload-zis-non-routine`, `finance-upload-zis-non-routine-list`, `finance-upload-zis-non-routine-detail`; `meta.menu_key` + `meta.domain:'finance'`. **Perhatian**: `/list` didaftarkan **sebelum** `/:id` agar tak tertangkap param.
- `menu-keys.ts`: tambah 2 key ke registry `MENU_KEYS`; `menu.ts`: 2 item di grup **Upload**.
- **Renderer otorisasi**: `components/authorization/payload/ZisNonRoutinePayload.vue` + registrasi di `payload/index.ts`; tambah label/opsi filter `zis_non_routine_upload` ("Upload ZIS Non Rutin") & `zis_non_routine_delete` ("Hapus ZIS Non Rutin") di `AuthorizationView.vue`, `SubmissionHistoryView.vue`, dan cabang `et ===` di `SubmissionDetailDrawer.vue` (pola yang sama dengan Multi Bank, lihat baris-baris `zis_multi_bank_*` di tiga file tersebut).

---

## Catatan Implementasi

- **Parser per bank = risiko terbesar**: tanpa file sampel asli, indeks kolom/baris di tabel parser hanyalah hasil baca kode legacy. Tulis parser dengan **konstanta konfigurasi per bank** (`HEADER_ROWS`, kolom index) dan test dari fixture sintetis yang meniru struktur; **blokir sign-off** sampai ada file asli (Pertanyaan Terbuka #1).
- `.xls` dibaca `xlrd` (sudah di `pyproject.toml`); tanggal sel bisa berupa serial Excel (float) maupun teks — tangani keduanya (pola `_parse_date` Multi Bank). `.csv`: deteksi encoding (UTF-8 → fallback `latin-1`), BOM, pembatas `,` dengan kutipan; jangan `split(',')`.
- Locale angka: legacy hanya menghapus `,` (ribuan, titik = desimal). Format bank berlokal Indonesia (`1.234,56`) **tidak** didukung legacy — parser menolak baris dengan pesan jelas bila pola ambigu, bukan menebak.
- Satu transaksi asyncpg untuk seluruh commit (pola `zis_multi_bank/commit.py:181-488`). Batch besar (50+ item) aman karena dispatcher berjalan background (<1s respons approve).
- Beda utama dari Multi Bank di commit: (1) satu produk/baris, tanpa fallback cabang `'001'`; (2) `batchupload.accountno` terisi; (3) `transactioncode='SDULBA'`; (4) cek periode & duplikat tambahan di dispatcher; (5) `eff_branch` dari `branch_code` submission (jangan `or '001'` bila kosong — gagal dengan pesan, karena A7 menjamin `primary_branch`).
- Hapus batch legacy: rollback mengikuti SQL legacy `View_data.py:226-347` (hanya `accounttitype='D'` untuk basis pengurang `DonorTotalFund`; `FinancialAccount.balance` dikurangi untuk bank/channel **dan** rekening produk). Data legacy ditulis framework DAF — asumsi skema sama dengan hasil dispatcher; **uji rollback pada sampel batch legacy di dev (salinan)** sebelum rilis.
- `test_h2_zis_multi_bank_limit.py` adalah acuan test extractor/limit; buat padanan untuk entity baru.
- `upload_penghimpunan → SDULBA` (placeholder tanpa dispatcher) sudah ada di `ENTITY_TRANSACTION_CODE`; **jangan** dihapus/diubah. Modul `collection` yang menulis `batchuploadtype='M'` tidak disentuh (di luar scope; analisis Pertanyaan #11).
- Temuan analisis di luar scope: `UploadZisRoutineView.vue` mungkin memakai path API tak sinkron dengan BFF — fitur ini mengikuti pola Multi Bank (path sinkron).

---

## Pertanyaan Terbuka & Risiko

| # | Item | Dampak | Default sementara |
|---|---|---|---|
| 1 | **File sampel asli** Mandiri `.xls`, BSI `.xls`, BSI `.csv` (header, baris mulai, locale angka, kolom tanggal Mandiri: kol 2 value date — benar?) | Parser bisa salah kolom/baris → data salah posting | Parser mengikuti `MIGRATION_ANALYSIS` §4; **wajib divalidasi dengan file asli sebelum rilis**; fixture sintetis di E2E ditandai TODO |
| 2 | Bank lain (Taspen 003, LinkAja 004, Permata 005, Nano 006) — apakah akan didukung nanti? | Ditolak sementara | Ditolak "belum didukung" (K1); arsitektur parser = registry `{bank_code: parser}` agar mudah ditambah |
| 3 | Ada baris limit `transactioncode='SDULBA'` di data limit otorisasi? | Menentukan auto-AUTHORIZED vs selalu PENDING | Ikuti limit apa adanya (K4); cek data limit di dev saat uji E2E |
| 4 | Guard rekon bank / transaksi yang sudah di-cancel pada hapus batch | Hapus bisa merusak rekon | Hanya guard periode (K2); tambah bila ada konsep rekon |
| 5 | Rollback batch legacy (2013–2026) belum teruji | Saldo/DonorTotalFund salah bila skema legacy menyimpang | Uji pada salinan dev; blok hapus bila ditemukan anomali (mis. jumlah transaksi ≠ `totalrecord`) |
| 6 | 5 dari 46 rekening dev tanpa `productid` | Tidak bisa dipakai upload | Error jelas (A1); data diperbaiki lewat master bank |
| 7 | Format `transactionno` SDULBA | Bentrok sequence / laporan | Cek data dev (A8) sebelum menulis generator |
| 8 | Cek duplikat per rekening butuh index pada tabel besar | Parse lambat | Profiling dulu; index opsional via migrasi terpisah |
