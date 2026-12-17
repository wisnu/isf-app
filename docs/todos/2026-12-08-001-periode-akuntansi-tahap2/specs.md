# Specs: Periode Akuntansi Tahap 2 — Buat Tahun & Tandai Hari Libur/Kerja
**Portal**: zakat
**Domain**: `finance` (menu key prefix `finance.parameter.accounting_period`)
**Tipe**: Approval (maker-checker via `otorisasi.submission`, tanpa limit nominal)
**Legacy Ref**: `docs/legacy-apps/core/dialogs/master/AccountingYear_new*`, `AccountingDay_Edit*`, `script_modules/accountingapi.py:836-943` — analisis: `MIGRATION_ANALYSIS.md` §2, §3.1, §6.1, §7, §8, §9 (folder ini)
**Tanggal**: 2026-12-08

## Konteks

Tahap 1 (read-only) sudah menampilkan tahun → bulan → hari akuntansi. Tahap 2 menambah **dua aksi tulis saja** di halaman yang sama: (a) **Buat Tahun Akuntansi** (kalender 12 bulan + 365/366 hari + `budgetperiod`) dan (b) **Tandai hari libur / hari kerja** (+ keterangan hari). Keduanya wajib maker-checker (legacy tidak punya), selalu `PENDING`, dan dieksekusi dispatcher setelah approver menyetujui.

### Cakupan

| Dalam cakupan tahap 2 | Di luar cakupan (tahap berikut, **menu terpisah**) |
|---|---|
| Buat Tahun Akuntansi (`max(periode_code)+1`, satu tahun) | **Tutup Buku** (legacy TR0037 `CloseDayClick`, ADM;SPVACC), **BackDate** (`BackDateClick`), **Generate Daily Balance** |
| Tandai libur ↔ kerja + keterangan hari (hanya hari di masa depan) | Hapus Tahun, edit akhir-tahun bulan (`is_lastyearperiode`), Buat Tahun multi (future/past) |
| Daftar tanggal libur opsional saat Buat Tahun | Refresh (sudah ada tombol Refresh read-only di tahap 1), `ClosingYear` / `CloseActive*`, "Buka & Aktifkan" |

### Batasan koeksistensi dengan legacy (keputusan user #3 — KRITIS)

Legacy produksi **masih menjalankan Tutup Buku pada DB yang sama**. Karena itu fitur tahap 2:

- hanya **INSERT** baris tahun/bulan/hari baru + `budgetperiod` (tahun baru) dan **UPDATE** baris `accountingday` dengan `datevalue > tanggal aktif`;
- **tidak pernah** mengubah `periode_status` hari yang `datevalue ≤ tanggal aktif`, tidak mengubah hari berstatus `A`, dan tidak menyentuh `dailybalance`, `accountinstance`, `snapshot_accountinstance`, `journal`, `journalitem`;
- tidak mengubah `accountingyear`/`accountingperiode` yang sudah ada (status tahun/bulan lama dikelola `SetActiveDay` legacy).

## Keputusan user (revisi 2026-12-08, MENGALAHKAN teks lain di dokumen ini)

1. **Syarat cabang maker** = `branch_access == 'all'` **ATAU** `primary_branch == '001'` (kantor pusat). Helper BFF tunggal
   `_can_submit_global(session)`; dipakai di route dedicated **dan** semua jalur submit generik (`_GLOBAL_ONLY_ENTITIES`).
   Pesan 403 `BRANCH_DENIED`: "Periode akuntansi bersifat global; hanya user kantor pusat (001) atau akses seluruh cabang yang dapat mengajukan perubahan."
   RAIS (ACC/KEU, single-branch 001) **boleh** mengajukan → dipakai sebagai maker E2E.
2. **ADM hanya approver** (bukan maker). Maker = ACC, KEU. Approver = SPVACC, ADM.
3. **SPVACC diberi `view` halaman** `finance.parameter.accounting_period` (tambah di seed). Renderer payload tetap memakai summary yang distempel server.

## Alur Data

```mermaid
sequenceDiagram
  actor Maker as Maker (ACC/KEU, branch_access=all)
  actor Appr as Approver (SPVACC/ADM)
  participant Vue as web-vue (:5173)
  participant BFF as bff-api (:7000)
  participant API as api-python (:8000)
  participant OT as otorisasi.submission
  participant DB as mziss_laz (transaction.*)

  Maker->>Vue: Buka Periode Akuntansi
  Vue->>BFF: GET /api/finance/master/accounting-period/next-year
  BFF->>API: proxy GET .../next-year
  API->>DB: SELECT max(periode_code), parameter EndOfMonth/EndOfYear
  API-->>Vue: {year: 2029, ...}

  Maker->>Vue: Klik "Buat Tahun 2029" + isi keterangan, tanggal libur (opsional)
  Vue->>BFF: POST /api/finance/master/accounting-period/years
  Note over BFF: require_menu(.create_year, tambah) + wajib branch_access=all<br/>whitelist field, buang field reserved, user_id dari session
  BFF->>API: POST /api/finance/monitoring/authorization/save-and-submit/ (entity accounting_year_create)
  Note over API: hold guard: advisory lock, validasi tahun=max+1 & belum ada,<br/>tolak 409 bila sudah ada PENDING/PROCESSING, stamp summary server-side
  API->>OT: INSERT submission (PENDING) — tidak pernah auto-AUTHORIZED
  API-->>BFF: {submission_id, status: PENDING, bypassed_auth: false}
  BFF-->>Vue: 2xx → toast "Pengajuan dikirim, menunggu otorisasi"

  Appr->>Vue: Halaman Otorisasi → Lihat Detail (renderer AccountingPeriodPayload)
  Appr->>BFF: POST /api/finance/monitoring/authorization/submission/{id}/approve
  Note over BFF: _require_decider + gate approver finance.approval.accounting_period:edit
  BFF->>API: approve
  Note over API: guard approver ≠ maker (service.start_approve) → 403 bila sama
  API->>OT: status PENDING → PROCESSING (response < 1 detik)
  API-->>Appr: {status: PROCESSING}
  API->>API: BackgroundTask execute_dispatch()
  API->>DB: BEGIN; advisory lock; re-validasi (tahun belum ada, tahun = max+1)
  API->>DB: INSERT accountingyear, accountingperiode x12, accountingday x365/366
  API->>DB: INSERT budgetperiod (tahun + 12 bulan) hanya bila belum ada
  API->>DB: COMMIT
  API->>OT: status → AUTHORIZED, result_entity_id = 2029
  Note over API,OT: Gagal → ROLLBACK, submission kembali PENDING + dispatch_error

  Maker->>Vue: Refresh → tahun 2029 muncul; badge "Menunggu otorisasi" hilang
```

Alur Tandai Hari identik (entity `accounting_day_update`, endpoint `PATCH .../days/{date}`); dispatcher hanya `UPDATE` satu baris `accountingday` dengan `FOR UPDATE` setelah validasi ulang.

## Pilihan Desain (ringkas)

1. **Jalur tulis = generik `save-and-submit`** (pola HR/GA/donor): BFF memvalidasi + mem-whitelist payload lalu memanggil `POST /api/finance/monitoring/authorization/save-and-submit/` di api-python. api-python modul `accounting_period` hanya mendapat endpoint **baca** baru (`next-year`, `pending`) + `authorization.py` (guard + dispatcher). Satu pintu tulis = satu tempat validasi (guard).
2. **Dua sub-key aksi** (bukan satu), mengikuti `budget_owner.{create,edit,delete}`: `create_year` (aksi `tambah`) dan `edit_day` (aksi `edit`). Alasan: perbedaan dampak (kalender setahun vs satu hari) dan agar peran bisa dipisah kelak tanpa migrasi key.
3. **Approver lewat menu izin tanpa halaman** `finance.approval.accounting_period` (pola `generalaffair.approval.asset`) dan didaftarkan di `_ENTITY_APPROVER_MENU` → approver finance lain (SPVKEU, SPVADM) otomatis masuk `deny_entity_type`.
4. **Tidak ada limit nominal**: entity tidak ada di `ENTITY_TRANSACTION_CODE` **dan** terdaftar di `_HOLD_GUARD_PROVIDERS` → `_decide_and_finalize` tidak pernah bypass (selalu `PENDING`).
5. **Server menstempel `summary` / `before` ke payload** (pola GA B12) supaya renderer approver (SPVACC tidak punya `view` halaman Periode Akuntansi) tidak perlu memanggil endpoint tambahan dan tidak mempercayai data klien.

## Endpoint Contract

Prefix BFF: `/api/finance/master/accounting-period` · prefix api-python: `/api/finance/master/accounting-period`.
Data **global** (bukan per cabang): tidak ada `branch_code` dari klien. Cabang submission (informasional) = `resolve_branch(request, None)` dari session.

### GET /api/finance/master/accounting-period/next-year
**Auth**: `require_menu("finance.parameter.accounting_period")` (view)
**Fungsi**: prefill dialog Buat Tahun.

**Response** `200`:
```json
{
  "data": {
    "year": 2029,
    "max_year": 2028,
    "end_of_month": 31,
    "end_of_year": 12,
    "day_count": 365,
    "budget_period_exists": false,
    "pending_submission_id": null
  },
  "meta": { "request_id": "..." }
}
```
- `year = max(CAST(periode_code AS INTEGER)) + 1`; bila tabel kosong → `404 NOT_FOUND`-style error "Belum ada tahun akuntansi" (kasus tidak realistis; pembuatan tahun pertama di luar cakupan).
- `end_of_month` / `end_of_year` dari `transaction.parameter` (`parametercode` = `EndOfMonth` / `EndOfYear`, nilai di kolom `parametervalue`), fallback `31` / `12` bila baris tidak ada.
- `pending_submission_id` = id submission `accounting_year_create` berstatus `PENDING|PROCESSING` (atau `null`).

### GET /api/finance/master/accounting-period/pending
**Auth**: `require_menu("finance.parameter.accounting_period")` (view)
**Fungsi**: badge "Menunggu otorisasi" pada tahun / sel hari.

**Response** `200`:
```json
{
  "data": [
    { "submission_id": 41, "entity_type": "accounting_year_create", "status": "PENDING",
      "year": 2029, "date": null, "is_workday": null, "submitted_at": "2026-12-08T09:15:00" },
    { "submission_id": 42, "entity_type": "accounting_day_update", "status": "PROCESSING",
      "year": 2027, "date": "2027-03-08", "is_workday": false, "submitted_at": "2026-12-08T09:20:00" }
  ],
  "meta": { "request_id": "..." }
}
```
Hanya `PENDING` & `PROCESSING`, hanya dua entity di atas, maksimum 500 baris, tanpa scope cabang (data global). Hanya metadata — tanpa `submitted_by`.

### POST /api/finance/master/accounting-period/years
**Auth**: BFF `require_menu("finance.parameter.accounting_period.create_year", "tambah")` **dan** `session.branch_access == 'all'` (403 `BRANCH_DENIED` bila tidak).
**Body** (`extra='forbid'`):
```json
{
  "year": 2029,
  "description": "Tahun Akuntansi 2029",
  "holiday_dates": ["2029-01-01", "2029-03-31"]
}
```

| Field | Tipe | Wajib | Aturan |
|---|---|---|---|
| `year` | int | ya | 4 digit; harus = `max+1` saat submit **dan** saat dispatch |
| `description` | string | tidak | trim, ≤ 100 karakter; kosong → `NULL` (dev: kosong) |
| `holiday_dates` | string[] ISO `YYYY-MM-DD` | tidak (default `[]`) | maks 366; tiap tanggal harus berada di tahun `year`; duplikat di-dedupe; format salah → 422 |

*Tahun baru default **semua hari kerja**. `inputer_id`/`user_id`/`branch_code` tidak dikirim frontend — diisi BFF dari session.*

BFF membangun payload otorisasi (kanonik):
```json
{
  "action": "create",
  "year": 2029,
  "description": "Tahun Akuntansi 2029",
  "holiday_dates": ["2029-01-01", "2029-03-31"],
  "summary": { "end_of_month": 31, "end_of_year": 12, "day_count": 365,
               "holiday_count": 2, "budget_period": "create" }
}
```
`summary` ditulis ulang oleh guard (klien tidak dipercaya). `budget_period` = `"create"` | `"exists"`.

**Response** (diteruskan apa adanya dari `save-and-submit`, sukses = 2xx):
```json
{ "data": { "submission_id": 41, "status": "PENDING", "transaction_id": null, "bypassed_auth": false } }
```

### PATCH /api/finance/master/accounting-period/days/{date}
`{date}` = `YYYY-MM-DD` (path pattern `^\d{4}-\d{2}-\d{2}$`).
**Auth**: BFF `require_menu("finance.parameter.accounting_period.edit_day", "edit")` **dan** `branch_access == 'all'`.
**Body** (`extra='forbid'`):
```json
{ "is_workday": false, "description": "Cuti bersama Idul Fitri" }
```

| Field | Tipe | Wajib | Aturan |
|---|---|---|---|
| `is_workday` | bool | ya | `true` = hari kerja, `false` = libur |
| `description` | string \| null | tidak | trim, ≤ 100; `null`/tidak dikirim = keterangan tidak diubah; `""` ditolak (422) |

Payload otorisasi kanonik (BFF + guard):
```json
{
  "action": "update",
  "date": "2027-03-08",
  "is_workday": false,
  "description": "Cuti bersama Idul Fitri",
  "before": { "is_workday": true, "status": "O", "description": "8 Maret 2027" }
}
```
`before` dibuang dari input klien lalu **diisi server** dari baris terkini (hanya untuk tampilan approver; dispatcher tetap membaca ulang).

**Response**: sama seperti `POST /years` (`status: "PENDING"`).

**Catatan**: tidak ada `POST` ganda — satu verb `PATCH` (semantik update parsial). Tidak ada endpoint api-python tulis terpisah (lihat Pilihan Desain #1).

### Endpoint otorisasi yang dipakai (sudah ada, tanpa perubahan kontrak)

| Aksi | Endpoint BFF |
|---|---|
| Daftar menunggu (approver) | `GET /api/finance/monitoring/authorization/pending/` |
| Detail | `GET /api/finance/monitoring/authorization/submission/{id}` |
| Approve / Tolak | `POST .../submission/{id}/approve` · `.../reject` |
| Riwayat maker | `GET .../my-submissions/?entity_type=accounting_year_create` |
| Revisi setelah REJECTED | `PUT .../save-and-submit/{id}` (guard dipanggil ulang dengan `exclude_submission_id`) |

### Kode error

| HTTP | Sumber | Kondisi | Pesan (Indonesia) |
|---|---|---|---|
| 401 | BFF | belum login | `UNAUTHORIZED` |
| 403 | BFF | tanpa sub-key / approver menu | `MENU_DENIED` |
| 403 | BFF | `branch_access != 'all'` | `BRANCH_DENIED` — "Periode akuntansi bersifat global; hanya user akses seluruh cabang yang dapat mengajukan perubahan." |
| 403 | api-python | approver = maker | "Pembuat submission tidak boleh mengotorisasi submission sendiri" (sudah ada, `service.start_approve`) |
| 403 | api-python | bukan approver entity ini | "Anda tidak berwenang mengotorisasi jenis submission ini" (`_assert_may_decide`) |
| 409 | guard | sudah ada submission `PENDING/PROCESSING` untuk entity yang sama (tahun-create: **apa pun tahunnya**; day-update: tanggal yang sama) | "Pembuatan tahun akuntansi masih menunggu otorisasi…" / "Hari {dd-mm-yyyy} masih memiliki perubahan yang menunggu otorisasi…" |
| 422 | guard | validasi di §Aturan Validasi | pesan spesifik per aturan |
| 422 | BFF | body tak valid / field asing | `VALIDATION_ERROR` |
| 503 | api-python | DB down | `DB_UNAVAILABLE` |

*api-python membungkus `HTTPException` sebagai envelope `err('HTTP_ERROR', detail)` (`main.py:158`); BFF meneruskannya apa adanya — frontend memakai **status HTTP + `message`**, bukan `code`, untuk 409/422 dari guard.*

Kegagalan **saat dispatch** (setelah approve) tidak lewat HTTP: submission kembali `PENDING` + `dispatch_error` (`execute_dispatch` → `revert_processing`). Galat permanen ("tahun sudah ada", "tanggal sudah ≤ hari aktif") → approver sebaiknya **Tolak**.

## Aturan Validasi

### A. `accounting_year_create` (guard saat submit **dan** dispatcher saat approve)

| # | Aturan | Gagal → |
|---|---|---|
| Y1 | `year` int 4 digit (1000–9999) | 422 |
| Y2 | `year` belum ada di `transaction.accountingyear` | 422 (submit) / error dispatch "Tahun akuntansi {year} sudah ada" (approve; **jangan insert ganda**) |
| Y3 | `year == max(CAST(periode_code AS INTEGER)) + 1` (tidak boleh bolong / mundur) | 422 / error dispatch |
| Y4 | tidak ada submission `accounting_year_create` lain `PENDING/PROCESSING` (global — cukup satu) | 409 |
| Y5 | `holiday_dates`: ISO valid, ada di kalender `year` (cek terhadap kalender hasil generate), maks 366, dedupe | 422 |
| Y6 | `description` ≤ 100 | 422 |
| Y7 | `EndOfMonth` ∈ 28..31 dan `EndOfYear` ∈ 1..12 bila baris parameter ada (di luar itu → error "Parameter periode tidak valid"); baris tidak ada → fallback 31/12 | 422 / error dispatch |

*Tidak ada batas "tahun berjalan + N" (dev: max=2028 sementara tahun berjalan 2026; batas apa pun akan memblokir tahun 2029) — lihat AGENT-REPORT.*

### B. `accounting_day_update` (guard saat submit **dan** dispatcher saat approve, dengan `FOR UPDATE`)

Misal `D` = tanggal target, `A` = tanggal hari aktif (`periode_status='A'`, tepat satu baris).

| # | Aturan | Gagal → |
|---|---|---|
| D1 | `D` ISO valid dan ada di `accountingday` (`datevalue` = `D`) | 422 "Tanggal tidak ada di kalender akuntansi" |
| D2 | Ada tepat satu hari aktif `A` | 422/error dispatch "Hari aktif tidak ditemukan" |
| D3 | **`D > A`** (strictly) — hari aktif & semua hari lampau tidak boleh diubah (juga melindungi dari Tutup Buku legacy) | 422 "Hanya hari setelah tanggal aktif ({dd-mm-yyyy}) yang dapat diubah" |
| D4 | Status baris saat ini **`O`**, atau **`C` dengan `isworkday='F'`**. Status `A`, atau `C` + `isworkday='T'` (hari yang sudah tutup) → tolak. (Status `B` tidak dipakai.) | 422 "Hari berstatus {…} tidak dapat diubah" |
| D5 | Tidak no-op: `is_workday` berbeda dari kondisi sekarang **atau** `description` berbeda | 422 "Tidak ada perubahan" |
| D6 | **T→F (jadikan libur)**: tidak boleh ada jurnal pada tanggal itu — `journal_date` **atau** `journal_date_posting` dalam `[D, D+1)` (**batas atas eksklusif** — memperbaiki bug legacy `AccountingDay_Edit_data.py:39-56` yang inklusif) | 422 "Sudah ada jurnal pada tanggal {dd-mm-yyyy}; tidak dapat dijadikan hari libur" |
| D7 | `description` ≤ 100, trim; `""` ditolak | 422 |
| D8 | Tidak ada submission `accounting_day_update` lain `PENDING/PROCESSING` untuk `D` yang sama (kunci `payload->>'date'`) | 409 |

**Efek dispatcher** (satu transaksi, `UPDATE ... WHERE` PK 3 kolom):
- T→F: `isworkday='F'`, `periode_status='C'`
- F→T: `isworkday='T'`, `periode_status='O'`
- `description` hanya diubah bila ada di payload.
- `islastperiod` **tidak** diubah. `result_entity_id = int(YYYYMMDD)`.

Urutan kunci dispatcher: `pg_advisory_xact_lock(hashtext('acc_period:day:' || D))` → `SELECT … FROM accountingday WHERE periode_status='A' FOR UPDATE` → `SELECT … WHERE datevalue = D FOR UPDATE` → cek D3–D6 → `UPDATE`.

## Dispatcher `accounting_year_create` — Spesifikasi Insert (parity MIGRATION_ANALYSIS §8)

Semua dalam **satu transaksi** (`app.shared.db.transaction()`), diawali `pg_advisory_xact_lock(hashtext('acc_period:year'))` lalu re-validasi Y2/Y3/Y7. `Y` = tahun, `EOM` = EndOfMonth, `EOY` = EndOfYear.

**`transaction.accountingyear`** (1 baris)

| Kolom | Nilai |
|---|---|
| `periode_code` | `CAST(Y AS TEXT)` (varchar 4) |
| `description` | payload (boleh `NULL`) |
| `periode_status` | `'O'` |
| `fl_current_periode` | `NULL` (legacy tidak pernah mengisi) |
| `pcode_accper_start` / `pcode_accper_end` | `1` / `EOY` |
| `fl_accountingyear_start` | `CAST(Y AS TEXT)` |

**`transaction.accountingperiode`** (12 baris, `m` = 1..12)

| Kolom | Nilai |
|---|---|
| `fl_accountingyear` / `periode_code` | `Y` / `m` |
| `description` | `'{NamaBulan} {Y}'` — nama bulan **Indonesia**: Januari, Februari, Maret, April, Mei, Juni, Juli, Agustus, September, Oktober, November, Desember |
| `periode_status` | `'O'` |
| `is_lastyearperiode` | `'T'` bila `m = EOY`, selain itu `'F'` |
| `pcode_accday_start` / `pcode_accday_end` | `1` / `EOM` (**juga untuk Februari & bulan 30 hari**, parity dev) |
| `fl_accountingperiode_start` | `m` |
| `fl_accountingyear_start` | `CAST(Y AS TEXT)` |

**`transaction.accountingday`** (365 / 366 baris — kabisat `calendar.isleap(Y)`)

| Kolom | Nilai |
|---|---|
| `fl_accountingyear` / `fl_accountingperiode` / `periode_code` | `Y` / `m` / tanggal `d` |
| `datevalue` | `Y-m-d 00:00:00` (timestamp tanpa zona) |
| `description` | `'{d} {NamaBulan} {Y}'` (tanpa nol di depan, mis. `1 Januari 2029`) |
| `periode_status` | `'O'`; tanggal ∈ `holiday_dates` → `'C'` |
| `isworkday` | `'T'`; tanggal ∈ `holiday_dates` → `'F'` |
| `islastperiod` | `'T'` bila `d = min(EOM, jumlah_hari_bulan)`, selain itu `'F'` |

> Persis aturan legacy `AfterApplyNewRow`: `T` bila tgl == `EOM` **atau** tgl == hari terakhir kalender bulan yang lebih pendek dari `EOM`. Tidak ada hari libur otomatis Sabtu/Minggu (keputusan user #4).

**`transaction.budgetperiod`** — hanya bila **belum ada** baris tahun `Y` (`periodvalue=Y AND parentperiodid IS NULL`); bila sudah ada → lewati seluruh blok (tidak memperbaiki/menambah anak).
Format mengikuti modul Periode Anggaran aplikasi baru (`finance/budget/service.py:create_master_period`) dan data dev:

| Baris | `periodid` | `periodvalue` | `isopen` | `parentperiodid` | `periodname` |
|---|---|---|---|---|---|
| Tahun | `nextval('transaction.seq_budgetperiod')` | `Y` | `'T'` | `NULL` | `NULL` |
| Bulan ×12 | `nextval('transaction.seq_budgetperiod')` | `1..12` (**bukan** `1` konstan seperti bug legacy) | `'T'` | id tahun | `NULL` |

> **Temuan (diverifikasi SELECT di `mziss_laz_dev`)**: kolom `budgetperiod.periodid` `NOT NULL` **tanpa default/identity**, sequence `transaction.seq_budgetperiod` (last_value 208 = `max(periodid)`) ada, padahal `create_master_period` meng-`INSERT` **tanpa** `periodid`. Dispatcher tahap 2 **wajib** mengisi `periodid` dari `nextval(...)`. Kemungkinan `POST /parameter/periods` (Periode Anggaran) gagal di DB ini — dilaporkan di AGENT-REPORT, **di luar cakupan perbaikan** tahap 2. `periodname` `NULL` di semua baris dev (kolom `varchar(20)`); format `'{m} - YYYY'` yang disarankan analisis **tidak** dipakai karena tidak ada di modul/ data dev.

Tidak ada `INSERT` ke tabel lain. `result_entity_id = Y`.

## Database

**Tabel** (schema `transaction`, semuanya **sudah ada** — tanpa migrasi DDL tahap ini):
`accountingyear`, `accountingperiode`, `accountingday`, `budgetperiod`, `parameter`; `otorisasi.submission`, `otorisasi.entity_config`.
**DWH View**: tidak ada (bukan laporan).

**Catatan skema**: `accountingday` PK (`periode_code`, `fl_accountingperiode`, `fl_accountingyear`); **tidak ada index** pada `datevalue` / `periode_status` / `journal.journal_date` — query kecil (≤ 366 baris/tahun) aman, namun cek jurnal D6 memindai `journal`; wajib `LIMIT 1` + `EXPLAIN` saat implementasi (lihat plan §Layer 2). Index baru **bukan** bagian tahap ini.

**Discriminators** (hardcoded, bukan filter user):
- `accountingday.periode_status` ∈ `'O'` Buka · `'A'` Aktif · `'C'` Tutup *atau* hari libur masa depan
- `accountingday.isworkday` ∈ `'T'` / `'F'`
- `accountingday.islastperiod`, `accountingperiode.is_lastyearperiode` ∈ `'T'` / `'F'`
- `otorisasi.submission.entity_type` ∈ `'accounting_year_create'`, `'accounting_day_update'` (FROZEN-style; English snake_case)

## Payload & Registry Otorisasi

| entity_type | `module` | Dispatcher (`_register_defaults`) | Hold guard (`_HOLD_GUARD_PROVIDERS`) | `entity_config` |
|---|---|---|---|---|
| `accounting_year_create` | `finance` | `app.modules.finance.master.accounting_period.authorization:dispatch_year_create` | `...accounting_period.authorization:year_create_submit_guard` | `(..., 'finance', 1, 'Buat Tahun Akuntansi', 'finance.monitoring.authorization')` |
| `accounting_day_update` | `finance` | `...authorization:dispatch_day_update` | `...authorization:day_update_submit_guard` | `(..., 'finance', 1, 'Ubah Hari Akuntansi (Libur/Kerja)', 'finance.monitoring.authorization')` |

- Signature dispatcher mengikuti registry: `async def dispatch_*(payload: dict, user_id: str, branch_code: str) -> int` (`user_id` = maker; `branch_code` diabaikan karena data global).
- Guard = `@asynccontextmanager` `(payload, branch_code, exclude_submission_id=None)`; menggunakan `canonical_*` (kanonisasi + buang kunci reserved) → kunci advisory → cek hold → validasi → stamp `summary`/`before` → `yield` (pola `generalaffair/assets/authorization.py`).
- Tambahan modul `authorization.py`: `list_pending()` untuk endpoint `GET /pending`.
- `ENTITY_TRANSACTION_CODE` **tidak** diubah (tanpa limit).

## Menu Key & RBAC

| Key | Label | Aksi | Roles |
|---|---|---|---|
| `finance.parameter.accounting_period` | Periode Akuntansi (halaman, **sudah ada**) | `view` | ADM, SPVADM, KEU, SPVKEU, ACC (seed tahap 1, tidak berubah) |
| `finance.parameter.accounting_period.create_year` | Buat Tahun Akuntansi | `view`, `tambah` | **ACC, KEU** (maker) |
| `finance.parameter.accounting_period.edit_day` | Ubah Hari Akuntansi (Libur/Kerja) | `view`, `edit` | **ACC, KEU** (maker) |
| `finance.approval.accounting_period` | Otorisasi Periode Akuntansi (tanpa halaman/route) | `view`, `edit`, `detail` | **SPVACC, ADM** (approver) |
| `finance.monitoring.authorization` | (sudah ada) | `view`, `edit` | SPVACC, ADM sudah punya `edit` (diverifikasi di `isf_auth_zakat_dev`) — tidak diubah |

Konsekuensi (sengaja):
- `SPVKEU` & `SPVADM` memegang `finance.monitoring.authorization:edit` tetapi **tidak** punya menu approver ini → `_decision_scope` memberi `deny_entity_type` → **tidak bisa** menyetujui dua entity ini (403 "tidak berwenang").
- `SPVACC` tidak punya `view` halaman Periode Akuntansi; ia hanya bekerja di halaman Otorisasi → renderer payload **tidak boleh** memanggil endpoint periode (lihat Pilihan Desain #5).
- Maker memerlukan `view` pada sub-key agar `my-submissions` & `_viewable_entity_types` bekerja (pola GA).
- UI memakai `auth.hasMenu(<sub-key>)` (cek keberadaan key); karena tiap sub-key hanya diberi aksi relevan, `v-if` aman.
- Role baru **tidak berlaku sampai user logout + login** (`menus[]` snapshot sesi).

Pemetaan BFF `monitoring.py`:
```python
_ENTITY_MENU |= {
  'accounting_year_create': 'finance.parameter.accounting_period.create_year',
  'accounting_day_update':  'finance.parameter.accounting_period.edit_day',
}
_APPROVER_MENU_FINANCE_ACCOUNTING_PERIOD = 'finance.approval.accounting_period'
_ENTITY_APPROVER_MENU |= {
  'accounting_year_create': _APPROVER_MENU_FINANCE_ACCOUNTING_PERIOD,
  'accounting_day_update':  _APPROVER_MENU_FINANCE_ACCOUNTING_PERIOD,
}
```
dan cermin di `web-vue/src/types/authorization.ts` (`ENTITY_APPROVER_MENU`).

## Keamanan

- **Menu key & aksi**: `finance.parameter.accounting_period.create_year` (`tambah`) dan `.edit_day` (`edit`) di BFF (`require_menu`); keputusan approve/tolak hanya pemegang `finance.approval.accounting_period:edit` (gate approver per-entity, ditegakkan di dalam transaksi `FOR UPDATE` di api-python).
- **Scope cabang**: data **global** (periode akuntansi seluruh cabang). Keputusan #5: hanya `branch_access='all'` boleh submit → BFF menolak `403 BRANCH_DENIED` pada `POST /years` & `PATCH /days/{date}`. **Celah yang ditutup**: karena kedua entity masuk `_ENTITY_MENU`, jalur generik `POST/PUT /api/finance/monitoring/authorization/save-and-submit/…`, `POST .../submission/`, `.../submission/{id}/submit` akan menerimanya juga. BFF `monitoring.py` wajib menambah konstanta `_GLOBAL_ONLY_ENTITIES = {'accounting_year_create','accounting_day_update'}` dan menolak (`BRANCH_DENIED`) bila `branch_access != 'all'` di **semua** jalur submit generik. Pada GET `next-year`/`pending` cukup `view` (read-only, tidak ada PII).
- **Maker-checker**: `save-and-submit` → selalu `PENDING` (tanpa limit, hold-guarded). **approver ≠ maker** sudah ditegakkan `service.start_approve` (`_norm_user(submitted_by) == _norm_user(authorizer_id)` → 403); E2E wajib mengujinya. Approve ganda ditangani `UPDATE ... WHERE status='PENDING'` (409).
- **Identitas pelaku**: `user_id` dari session BFF (`session_user_id`/`session_json`), body `extra='forbid'`, kunci reserved (`action`, `entity_type`, `module`, `user_id`, `inputer_id`, `submitted_by`, `summary`, `before`, `created_by`, `updated_by`) dibuang/ditimpa; `action` dikanonkan guard.
- **Integritas payload**: guard mengkanonkan tipe (`year` → int, `date` → ISO, `is_workday` → bool, `holiday_dates` → list ISO unik terurut), menstempel `summary`/`before` dari DB; dispatcher **selalu** memvalidasi ulang (tidak percaya payload yang tersimpan, karena approve bisa terjadi berhari-hari kemudian).
- **SQL**: semua parameterized asyncpg (`$n`), `CAST(x AS type)` bukan `::`, tidak ada f-string nilai pengguna.
- **Idempotensi / race**: advisory lock (`acc_period:year`, `acc_period:day:{date}`), `FOR UPDATE` pada hari aktif + hari target, insert tahun satu transaksi; dispatch ganda dicegah `claim_dispatch` + cek Y2.
- **PII / Export**: tidak ada PII, tidak ada export. Audit BFF (`audit.log`) hanya metadata: `{submission_id, entity_type, year|date, menu_key}` — tanpa isi `description`/`holiday_dates`.
- **Kebijakan menyimpang dari default** (dicatat sebagai keputusan, bukan ADR terpisah kecuali diminta): (1) maker wajib `branch_access='all'`; (2) approver bukan semua pemegang `finance.monitoring.authorization:edit`; (3) semua entity tanpa auto-approve walau limit user > 0.
- Dokumen ini tidak memuat password/DSN/token/PII.

## Daftar File per Layer

| Layer | File | Ket. |
|---|---|---|
| DB | — | tidak ada migrasi/DWH |
| Python | `apps_zakat/api-python/app/modules/finance/master/accounting_period/authorization.py` | **baru** — canonicalizer, guard ×2, dispatcher ×2, `list_pending` |
| Python | `.../accounting_period/service.py` | **tambah** `get_next_year()`, helper kalender (nama bulan, `build_calendar()`), query hari/jurnal |
| Python | `.../accounting_period/schema.py` | **baru** — model respons `next-year`/`pending` (opsional; pola modul lain) |
| Python | `.../accounting_period/router.py` | **tambah** `GET /next-year`, `GET /pending` (daftarkan sebelum `/years/{year}/…`) |
| Python | `.../finance/monitoring/authorization/service.py` | **tambah** `_register_defaults()` ×2 + `_HOLD_GUARD_PROVIDERS` ×2 |
| BFF | `apps_zakat/bff-api/app/modules/finance/accounting_period.py` | **tambah** `GET /next-year`, `GET /pending`, `POST /years`, `PATCH /days/{date}` + model pydantic whitelist |
| BFF | `apps_zakat/bff-api/app/modules/finance/monitoring.py` | **tambah** `_ENTITY_MENU` ×2, `_ENTITY_APPROVER_MENU` ×2, `_GLOBAL_ONLY_ENTITIES` + cek di jalur submit generik |
| Seed | `infra/db/migrations/seed/seed-menu-accounting-period-write.sql` | **baru** — menu 3 key + role_menu_permission (`isf_auth_zakat_dev`) |
| Seed | `infra/db/migrations/seed/seed-entity-config-accounting-period.sql` | **baru** — `otorisasi.entity_config` ×2 (`mziss_laz_dev`) |
| UI | `apps_zakat/web-vue/src/modules/finance/views/master/accounting-period/AccountingPeriodView.vue` | **ubah** — tombol, modal, drawer, badge |
| UI | `.../accounting-period/components/CreateYearModal.vue`, `EditDayModal.vue` | **baru** (bila view > ~500 baris; pecah komponen) |
| UI | `.../finance/components/authorization/payload/AccountingPeriodPayload.vue` + `index.ts` | **baru** + daftarkan 2 entity |
| UI | `.../finance/views/monitoring/AuthorizationView.vue` (+ cek `SubmissionHistoryView.vue`) | **ubah** — opsi filter entity & ringkasan baris |
| UI | `.../web-vue/src/types/authorization.ts` | **ubah** — `ENTITY_APPROVER_MENU` ×2 |
| UI | `.../web-vue/src/shared/constants/menu-keys.ts` | **ubah** — 3 key baru |
| Test | `apps_zakat/api-python/tests/test_accounting_period_authorization.py` | **baru** — pytest |
| Test | `testing/api-e2e/e2e-accounting-period.sh` | **baru** — E2E curl (template) |

## UI (ringkas — detail di plan Layer 5)

Mengikuti `vue-primevue-zakat-ui`: `Modal.vue`, `DateField.vue`, `Button`, `Alert`, toast via `useToast`, `dmy()` untuk semua tanggal tampil, loading + success/error toast + `finally`.

1. **PageHeader `#actions`**: tombol **"Buat Tahun {N}"** (`N` dari `GET /next-year`), `v-if="auth.hasMenu(MENU_KEYS 'create_year')"`; nonaktif + tooltip bila `pending_submission_id` ≠ null.
2. **`CreateYearModal`**: tampilkan tahun (read-only), `description`, daftar tanggal libur opsional (`DateField` + tombol Tambah → chip dapat dihapus; hanya tanggal di tahun tsb — `min`/`max`), ringkasan ("365 hari, N hari libur, budget period akan dibuat/sudah ada"), tombol **Ajukan** → `POST /years`; sukses → toast "Pengajuan dikirim, menunggu otorisasi" + muat ulang `pending`.
3. **Sel hari** (grid kalender): bisa diklik **hanya** bila `v-if` sub-key `edit_day` **dan** `date > active.active_date` **dan** (`status==='O'` atau (`status==='C'` dan `!is_workday`)); membuka **`EditDayModal`** (toggle Hari kerja/Libur, keterangan, peringatan T→F "tidak boleh ada jurnal"), submit `PATCH /days/{date}`. Sel lain tetap tidak interaktif (bukan sekadar disabled warna).
4. **Badge "Menunggu otorisasi"** (dari `GET /pending`): pada baris tahun (create) dan sel hari / header bulan (day update); `PROCESSING` → "Diproses". `pending` dimuat bersama `loadOverview()` dan setelah submit.
5. **Halaman Otorisasi**: `AccountingPeriodPayload.vue` — tahun create: tahun, keterangan, EndOfMonth/EndOfYear, jumlah hari, daftar libur (`dmy()`), status budget period; day update: tanggal (`dmy()`), sebelum → sesudah (Kerja/Libur, keterangan). Hanya membaca `payload` (tidak memanggil API).

## Catatan Implementasi

- **Dispatcher gagal ≠ HTTP error**: lihat tabel error; tulis pesan `dispatch_error` jelas (Indonesia, < 500 karakter).
- **Race dengan Tutup Buku legacy** (tanpa lock di sisi legacy): bila legacy memajukan hari aktif ≥ `D` setelah submit, re-validasi D3 pada approve menggagalkan dispatch (aman). Jendela sempit antara cek D3 dan `UPDATE` ditutup `FOR UPDATE` di sisi kita, tetapi legacy tidak ikut mengunci — diterima (risiko sangat kecil; dicatat).
- **Hari libur di batas bulan**: menandai hari terakhir bulan (`islastperiod='T'`) sebagai libur diizinkan (legacy mengizinkan; `NextWorkDay` melompat otomatis). Tidak ada validasi tambahan.
- **Posting ke hari libur**: aplikasi baru hampir tidak memeriksa periode saat posting (analisis §5.2) → menandai libur **tidak** otomatis mencegah transaksi baru bertanggal itu; D6 hanya menjaga jurnal yang sudah ada. Pembatasan posting = pekerjaan terpisah (prasyarat Tutup Buku).
- **Tahun tak dapat dihapus** di tahap ini → uji E2E/dev membuat data permanen; E2E default hanya sampai Tolak (lihat skrip).
- **`budgetperiod` dibuat sini** → `POST /parameter/periods` untuk tahun yang sama setelahnya memberi 409 "sudah ada" (konsisten).
- Zona waktu: seluruh logika memakai kolom tanggal DB (tidak memakai `now()`); perbandingan D3 murni terhadap `datevalue` hari aktif.
- Sweeper `PROCESSING` stale (15 menit) berlaku normal; dispatcher kedua entity cepat (< 1 detik pada 366 baris).
- Tidak ada ADR terpisah; jika keputusan #5 (maker `branch_access='all'`) ingin dibakukan lintas modul, buat `docs/adr/0005-…` (di luar 3 file commit ini).
