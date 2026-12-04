# Kontrak API — 8 Laporan Penghimpunan (BFF zakat `:7000`)

Dibangun di grup 009 (B-backend). Untuk agen/pembuat UI. Semua GET. Respons mengikuti bentuk bff-api: `{data, meta}`; error `{error:{code,message,details}, meta}`.
Tanggal selalu ISO `YYYY-MM-DD` (tampilkan dengan `dmy()`). Angka uang = number (float) di JSON. **Tidak auto-load**: panggil hanya saat "Tampilkan".

Prefix: `/api/fundraising/report` · Menu key per laporan: `fundraising.report.<key>` (view).
Semua laporan: `GET /<key>` (JSON) dan `GET /<key>/export.xlsx` (unduh; `Content-Disposition` dari BFF). Ekspor tidak memakai `page`/`page_size`.

## Parameter umum

| Param | Keterangan |
|---|---|
| `page` (default 1), `page_size` (default 25, 1–200) | paging JSON |
| `branch` | OPSIONAL & umumnya tak perlu dikirim UI. user `single` otomatis dikunci cabangnya; kirim cabang lain → 403 `BRANCH_DENIED`. user `all`: kosong/`ALL` = semua cabang |

Bentuk umum `data` (laporan berhalaman): `{ rows: [...], total: number, capped: boolean, page, page_size, summary?: {...} }`.
`total` = jumlah baris seluruh hasil (bukan halaman). "Showing X–Y of Z" dari `page`, `page_size`, `total`.

Kode error: 401 `UNAUTHORIZED` · 403 `MENU_DENIED` / `BRANCH_DENIED` · 422 `VALIDATION_ERROR` (param) · 422 `REPORT_TOO_LARGE` (ekspor > 100.000 baris) · 404 `NOT_FOUND` (B4 tak ada periode; B5 batch tak ada) · 503 `DB_UNAVAILABLE`.
Validasi: rentang tanggal wajib, awal ≤ akhir, maksimal **366 hari inklusif** (B2, B3, B6); `year` 2000–2100.

Hanya transaksi terposting (`authstatus='T'`) dihitung pada laporan transaksi (B2, B3, B4, B8).

## B1 `donor-data` — Data Donatur
Query: `donor_type` (`I`|`C`, opsional = semua), `join_date_from` + `join_date_to` (opsional, harus berpasangan, from ≤ to).
Baris (urut `donor_name`; donor default "Hamba Allah" dikecualikan): `donor_no, donor_type (I|C), donor_type_label ("Donatur Individu"/"Donatur Korporat"), work_identity_number, donor_name, address_street, address_kelurahan, address_kecamatan, address_city, phone_number, mobile_phone, fax, email, gender (label), join_date, marital_state (label), birth_place, birth_date, npwp, npwz, donor_group (label Rutin/Non Rutin), status (label Active/NonActive), is_internal_employee (label), work_area_initial_name, work_area_name, work_unit, work_business_area, work_position, field_of_work_name, economic_sector (label), corporate_name, job_position, office_address, office_kelurahan, office_kecamatan, office_city, office_phone_number` (37 kolom: 36 spesifikasi + `donor_type_label`). Nilai kosong = `null`. Tanpa `summary`.
xlsx: sheet `DataDonatur`.

## B2 `top-donor` — Top Donatur
Query: `date_from`, `date_to` (wajib), `limit` (opsional 1–1000; default semua).
Baris: `rank, donor_no, donor_name, donor_type, donor_type_label, work_identity_number, total_donation` (urut `rank`; `total` = min(jumlah donor, limit)). Jumlah = `amount` mentah.
xlsx: sheet `Detail`.

## B3 `donor-transaction` — Transaksi Per Donatur
Query: `date_from`, `date_to` (wajib), `donor_id` (opsional; kosong = semua donatur; dari lookup).
Baris (urut donor_no, tanggal): `donor_no, donor_name, work_identity_number, transaction_date, amount, account_name, donor_kind ("Rutin"|"Non Rutin")`.
`summary`: `{ total_routine, total_non_routine, total }` (untuk seluruh hasil, ada di setiap halaman).
xlsx: sheet `Detail` + `Rekap` (per donor).
Lookup: `GET /lookup/donors?q=<min 2 karakter>` → `{data:[{donor_id, donor_no, donor_name}]}` (maks 20, ter-scope cabang; menu B3).

## B4 `collection-target` — Target Penghimpunan
Query: `year` (wajib). Tidak ada periode untuk tahun itu → 404 `NOT_FOUND` "Belum ada data target penghimpunan untuk tahun {year}".
`data`: `{ year, period_code, rows, total, page, page_size, capped:false, summary }`
Baris: `product_id, product_name, target_amount, realization_amount, achievement_percent (number | null bila target 0)`.
`summary`: `{ total_target, total_realization, achievement_percent|null }` (seluruh baris, bukan halaman).
Catatan UI: **target global; realisasi mengikuti cabang** (user single hanya melihat realisasi cabangnya). Realisasi = tahun kalender yang sama dengan `year`.
xlsx: sheet `Target`.

## B5 `hc-upload` — Upload Data Human Capital
Query: `batch_id` (wajib; dari lookup), `tab` (opsional: `donation_rows|new_donors|resigned_donors|not_yet_si`), `page`, `page_size`.
- Tanpa `tab`: keempat daftar dikembalikan (masing-masing halaman `page`).
- Dengan `tab`: hanya daftar itu terisi; daftar lain `null` (gunakan untuk paging per tab).
`data`:
```
{ batch: {batch_id, batch_period_desc, batch_date},
  page, page_size, tab,
  donation_rows:   { rows:[{donor_no, employee_number, donor_name, amount_zakat, amount_infaq, amount_anak_asuh, amount_anak_yatim, amount_wakaf, amount_qurban}], total } | null,
  new_donors:      { rows:[{donor_no, employee_number, donor_name}], total } | null,
  resigned_donors: { rows:[{donor_no, employee_number, donor_name}], total } | null,
  not_yet_si:      { rows:[{donor_no, work_identity_number, donor_name, commitment_zakat, commitment_infaq, commitment_anak_asuh, commitment_anak_yatim, commitment_wakaf, commitment_qurban}], total } | null,
  summary: {amount_zakat, ..., amount_qurban, total} | null   // total donasi batch (null bila tab ≠ donation_rows)
}
```
Cabang = cabang donor. Batch tak ada → 404.
Lookup: `GET /lookup/hc-batches` → `{data:[{batch_id, batch_period_desc, batch_date}]}` (terbaru dulu, maks 200; menu B5).
xlsx: 4 sheet `DataDonasi`, `DonaturBaru`, `DonaturResign`, `DonaturBelumSI`.

## B6 `hc-recap` — Rekap Data Human Capital
Query: `date_from`, `date_to` (wajib; batas akhir inklusif).
Baris (SUM per donor+NIP): `donor_no, employee_number, donor_name, amount_zakat, amount_infaq, amount_anak_asuh, amount_anak_yatim, amount_wakaf, amount_qurban`; `summary`: `{amount_zakat..amount_qurban, total}`.
xlsx: sheet `DataDonasi`.

## B7 `marketer-data` — Data ZIS Account Manager
Query: `marketer_type` (**wajib**, `I`|`E`), `join_date_from` + `join_date_to` (opsional, berpasangan).
Baris: `marketer_code, marketer_name, marketer_address`. (Dev: 0 baris sampai modul marketer terisi.)
xlsx: sheet `DataMarketer`.

## B8 `marketer-target` — Target ZIS Account Manager
Query: `year` (wajib).
`data`: `{ rows, total, capped, page, page_size, year, summary:{total_target,total_realization} }`
Baris (urut jenis desc, nama asc): `marketer_name, marketer_type (I|E), marketer_type_label ("Internal"|"Eksternal"), target_amount, realization_amount`. Realisasi hanya transaksi terposting.
xlsx: sheet `Target`.

## Catatan implementasi
- View DWH harus sudah diapply (`infra/db/migrations/dwh/v_fund_*.sql`, `v_hc_*.sql`, `v_fund_marketer*.sql`) + seed menu; sebelum itu endpoint → 500.
- BFF hanya meneruskan param allowlist per laporan; `branch` dari client dievaluasi `_resolve_branch`.
- audit_log: event `report_viewed` (halaman 1, tanpa `tab`) / `report_exported`; payload = nama laporan + filter non-PII (tanpa `donor_id`/`q`).
