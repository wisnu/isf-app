# Specs: Export Penghimpunan Website

**Portal**: zakat
**Domain**: `fundraising` (menu key prefix)
**Tipe**: Report Export
**Legacy Ref**: docs/legacy-apps/penghimpunan_fundraising (fExportDonation form)
**Tanggal**: 2026-06-26

## Konteks

Fitur export penghimpunan memungkinkan fundraiser memilih koleksi donasi berdasarkan HC batch atau periode waktu, lalu mengunduh dalam format Excel untuk analisis & reconciliation. Legacy DAF menyediakan dua modal export dengan pola yang berbeda: batch-based (DonationList.xls, 9 kolom) dan date-range dengan pivot produk (DonorTransactionList.xls, 32 kolom). Kedua fitur ini dipindahkan ke isf-app sebagai report pages dengan filter yang sama.

## Alur Data

```mermaid
sequenceDiagram
  actor User
  participant Vue as web-vue (:5173)
  participant BFF as bff-api (:7000)
  participant API as api-python (:8000)
  participant DB as mziss_laz

  User->>Vue: Buka Laporan › Export Penghimpunan Website
  Vue->>Vue: Tampilkan 2 tab: HC Batch, Date Range
  Note over Vue: Tab belum ada data — prompt user untuk filter
  
  User->>Vue: Pilih batch_id dari dropdown, klik 'Unduh'
  Vue->>BFF: GET /api/fundraising/export-penghimpunan-website/hc-batch?batch_id={id}
  BFF->>API: proxy GET /api/fundraising/export-penghimpunan-website/hc-batch
  API->>DB: SELECT FROM dwh.v_export_penghimpunan_hc_batch WHERE batch_id = ?
  DB-->>API: 9 kolom × N baris
  API->>API: Generate XLSX via openpyxl
  API-->>BFF: (stream application/vnd.ms-excel)
  BFF-->>Vue: (blob, Content-Disposition: DonationList_BATCH_001.xlsx)
  Vue->>Vue: downloadBlob(blob, filename)
  Vue-->>User: File unduhan di browser
  
  User->>Vue: Switch ke tab Date Range
  User->>Vue: Pilih date_from, date_to, klik 'Unduh'
  Vue->>BFF: GET /api/fundraising/export-penghimpunan-website/date-range?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD
  BFF->>API: proxy GET /api/fundraising/export-penghimpunan-website/date-range
  API->>DB: SELECT FROM dwh.v_export_penghimpunan_website WHERE donation_date BETWEEN ? AND ?
  DB-->>API: 32 kolom (dengan pivot 8 produk) × N baris
  API->>API: Generate XLSX via openpyxl
  API-->>BFF: (stream application/vnd.ms-excel)
  BFF-->>Vue: (blob, Content-Disposition: DonorTransactionList_YYYY-MM-DD_to_YYYY-MM-DD.xlsx)
  Vue->>Vue: downloadBlob(blob, filename)
  Vue-->>User: File unduhan di browser
```

## Endpoint Contract

### GET /api/fundraising/export-penghimpunan-website/hc-batch

**Auth**: `require_menu("fundraising.report.export-penghimpunan-website-hc-batch")`

**Query params**:
- `batch_id` (int, required) — primary key dari transaction.batchupload

**Response** (HTTP 200):
- Content-Type: `application/vnd.ms-excel`
- Content-Disposition: `attachment; filename="DonationList_BATCH_{batch_id}.xlsx"`
- Body: binary XLSX stream

**Response** (HTTP 422 Validation):
```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "batch_id is required",
    "details": null
  },
  "meta": { "request_id": "..." }
}
```

**Response** (HTTP 404 Not Found):
```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Batch not found",
    "details": null
  },
  "meta": { "request_id": "..." }
}
```

---

### GET /api/fundraising/export-penghimpunan-website/date-range

**Auth**: `require_menu("fundraising.report.export-penghimpunan-website-new")`

**Query params**:
- `date_from` (string ISO YYYY-MM-DD, required) — mulai periode
- `date_to` (string ISO YYYY-MM-DD, required) — akhir periode

**Response** (HTTP 200):
- Content-Type: `application/vnd.ms-excel`
- Content-Disposition: `attachment; filename="DonorTransactionList_{date_from}_{date_to}.xlsx"`
- Body: binary XLSX stream

**Response** (HTTP 422 Validation):
```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "date_from and date_to are required",
    "details": null
  },
  "meta": { "request_id": "..." }
}
```

---

## Database

### Tabel Sumber (Sudah Ada)

| Tabel | Schema | Keterangan |
|---|---|---|
| `batchupload` | transaction | HC batch donasi |
| `donationlist` | transaction | Item donasi per batch |
| `donation` | transaction | Master donasi detail |
| `fund` | fund | Master produk/dana |

### DWH Views (Baru Dibuat)

#### `dwh.v_export_penghimpunan_hc_batch`
**Status**: Baru dibuat dengan migration
**Purpose**: Flat export 9 kolom untuk HC batch report
**Columns**:
| Kolom | Type | Sumber | Keterangan |
|---|---|---|---|
| `batch_id` | INTEGER | batchupload.id | PK batch |
| `batch_name` | VARCHAR | batchupload.batchname | Nama batch |
| `batch_date` | DATE | batchupload.batchdate | Tanggal batch |
| `donor_number` | VARCHAR | donation.donornumber | ID donatur |
| `donor_name` | VARCHAR | donation.donorname | Nama donatur |
| `product_code` | VARCHAR | donationlist.productcode | Kode produk |
| `product_name` | VARCHAR | fund.fundname | Nama produk |
| `donation_amount` | NUMERIC | donationlist.donationamount | Jumlah donasi |
| `donation_date` | DATE | donationlist.donationdate | Tanggal donasi |

**Discriminators** (WHERE clause hardcoded):
- Hanya baris donationlist dengan batch_id yang cocok
- Exclude soft-deleted rows (jika ada deleted_at column)

---

#### `dwh.v_export_penghimpunan_website`
**Status**: Baru dibuat dengan migration
**Purpose**: Export 32 kolom dengan pivot 8 produk untuk date-range report
**Columns (fixed, tidak pivot)**:
| Kolom | Type | Sumber | Keterangan |
|---|---|---|---|
| `donor_number` | VARCHAR | donation.donornumber | ID donatur |
| `donor_name` | VARCHAR | donation.donorname | Nama donatur |
| `gender` | CHAR(1) | donation.gender | 'P'→Female, 'L'→Male |
| `gender_display` | VARCHAR | — | Converted: Female/Male/Kosong |
| `marital_state` | CHAR(1) | donation.maritalstate | 'K'→Married, 'B'→Single, 'J'→Divorced |
| `marital_display` | VARCHAR | — | Converted: Menikah/Belum/Cerai/Kosong |
| `address` | VARCHAR | donation.address | Alamat |
| `phone_number` | VARCHAR | donation.phonenumber | Telepon |
| `email` | VARCHAR | donation.email | Email |
| `organization_name` | VARCHAR | donation.organizationname | Nama organisasi (korporat) |
| `is_internal_employee` | CHAR(1) | donation.isinternalemployee | 'T'→Ya, 'F'→Tidak |
| `employee_display` | VARCHAR | — | Converted: Ya/Tidak/Kosong |
| `total_donation` | NUMERIC | SUM(donationlist.donationamount) | Total donasi semua produk |
| `first_donation_date` | DATE | MIN(donationlist.donationdate) | Tanggal donasi pertama |
| `last_donation_date` | DATE | MAX(donationlist.donationdate) | Tanggal donasi terakhir |

**Columns (pivot 8 produk per productcode)**:
Setiap product code menghasilkan 2 kolom: amount + transaction_count
```
product_code_1: {kolom}_amount, {kolom}_count
product_code_2: {kolom}_amount, {kolom}_count
... (8 produk)
```

Contoh: Jika 8 produk adalah ZIS, INFAQ, WAKAF, QURAN, SADAQAH, QURBAN, TAHSIN, OTHER
```
zis_amount, zis_count, infaq_amount, infaq_count, wakaf_amount, wakaf_count, ...
```

---

## Menu Key

| Key | Label | Roles | Permission |
|---|---|---|---|
| `fundraising.report.export-penghimpunan-website-hc-batch` | Export Donasi HC Batch | ADM, PHP, SPVPHP | read |
| `fundraising.report.export-penghimpunan-website-new` | Export Donasi Website (Range Tanggal) | ADM, PHP, SPVPHP | read |

---

## Catatan Implementasi

### Discriminators Penting

1. **Gender Conversion** (`donation.gender`):
   - `'P'` → "Perempuan" (Female)
   - `'L'` → "Laki-laki" (Male)
   - NULL / kosong → (empty string dalam export)

2. **Marital State Conversion** (`donation.maritalstate`):
   - `'K'` → "Menikah"
   - `'B'` → "Belum Menikah"
   - `'J'` → "Cerai"
   - NULL → (empty string)

3. **Is Internal Employee** (`donation.isinternalemployee`):
   - `'T'` → "Ya"
   - `'F'` → "Tidak"
   - NULL → (empty string)

4. **Product Code Pivot** (8 produk):
   Setiap baris donor dapat memiliki donasi ke multiple produk dalam periode.
   Query menggunakan CASE statement atau LEFT JOIN per product code untuk pivot.
   Jika donor tidak ada transaksi untuk suatu produk → NULL (export jadi kosong).

### Edge Cases & Validasi

1. **Batch tidak ditemukan**: Return 404 jika batch_id tidak exist di batchupload
2. **Periode kosong**: Jika date_from > date_to → return 422 validation error
3. **No data**: Jika query hasil empty (0 baris):
   - HC Batch: Tetap export, hanya header saja (openpyxl default behavior)
   - Date Range: Idem
4. **NULL handling**: Semua NULL dalam XLSX → empty cell (bukan literal 'NULL')
5. **Decimal places**: Jumlah donasi (NUMERIC) → format 2 desimal dalam Excel
6. **Soft delete**: Jika donationlist/donation punya soft-delete column (deleted_at), exclude mereka di DWH view
7. **Branch filtering**: Report tidak ada branch filter — semua donasi di portal zakat ditampilkan tanpa diskriminasi cabang

### Penamaan File

- **HC Batch**: `DonationList_BATCH_{batch_id}.xlsx` — batch_id left-padded 3 digit
  Contoh: `DonationList_BATCH_001.xlsx`, `DonationList_BATCH_125.xlsx`
  
- **Date Range**: `DonorTransactionList_{date_from}_{date_to}.xlsx` — ISO format tanpa separator
  Contoh: `DonorTransactionList_2026-01-01_2026-06-26.xlsx`

### Kolaborasi Dengan Service Layer

- `api-python` modul `fundraising/export/` → punya `ExportService` dengan dua method:
  - `export_hc_batch(batch_id: int) → BytesIO` (openpyxl)
  - `export_date_range(date_from: date, date_to: date) → BytesIO` (openpyxl)
  
- BFF proxy akan memanggil kedua method via route handler, set `Content-Disposition`, stream langsung ke client

### Testing Checklist (E2E)

- [ ] HC Batch: Pilih batch ID yang ada → file download dengan nama benar, 9 kolom + N baris
- [ ] HC Batch: Pilih batch ID tidak exist → 404
- [ ] HC Batch: Tanpa query param → 422
- [ ] Date Range: date_from < date_to → file download, 32 kolom + pivot, donatur unik per baris
- [ ] Date Range: date_from > date_to → 422
- [ ] Date Range: Tanpa query param → 422
- [ ] Date Range: Donatur dengan multiple produk → pivot columns terisi dengan benar
- [ ] Date Range: Periode dengan 0 donasi → export hanya header
- [ ] Excel format: Nomor tidak berformat scientific notation, teks tidak terpotong, tanggal ISO format

### Performance Notes

- DWH view di-index pada `batch_id` (HC Batch) dan `donation_date` (Date Range)
- Limit data per call: maksimal 5 tahun rolling (date range) atau semua batch (no limit, karena batch ≤ 1000 item biasanya)
- Jika >10K baris → consider streaming XLSX generation (tidak load semua ke memory)
