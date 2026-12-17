# Specs: Tutup Buku & BackDate (menu terpisah)
**Portal**: zakat
**Domain**: `finance` (menu key prefix `finance.closing`)
**Tipe**: Approval (maker-checker `otorisasi.submission`, tanpa limit) + batch BackgroundTask + prasyarat lintas modul (posting, report-api)
**Legacy Ref**: `docs/legacy-apps/core/` (checkout utama, untracked) — `menus/Transaksi.mnu:325-345`, `menus/Transaksi.py:276-291`,
`dialogs/tools/fCloseDay*`, `dialogs/tools/fBackdate*`, `scripts/Tools/L_CloseDay.py`, `scripts/Tools/L_BackDate.py`,
`scripts/BatchProcess/CloseDay.py`, `scripts/accounting/BackDate.py`, `script_modules/accounting_period.py`, `script_modules/ClassHelper.py:216-220`.
Analisis induk: `docs/todos/2026-12-08-001-periode-akuntansi-tahap2/MIGRATION_ANALYSIS.md` §0, §2, §3.3, §3.4, §4, §5, §6.2, §6.3, §7.
**Tanggal**: 2026-12-09

> Konvensi rujukan: `L:` = `docs/legacy-apps/core/`, `A:` = `apps_zakat/`, `I:` = `infra/db/`.
> Semua angka dev diambil 2026-12-09 dengan SELECT read-only (`default_transaction_read_only=on`) di `mziss_laz_dev` / `isf_auth_zakat_dev`.

---

## Konteks

Legacy menutup buku lewat menu **Transaksi → Tutup Buku** (`TR0037`, `ADM;SPVACC`): membangkitkan `transaction.dailybalance`
untuk rentang `[hari aktif, tanggal proses]`, menyinkronkan saldo `accountinstance`, lalu memindah hari aktif. **BackDate**
membuka ulang buku ke tanggal X (hapus `dailybalance` ≥ X, set ulang saldo instance & status hari). Report-api (Trial Balance,
Neraca, Arus Kas, Perubahan Dana, Buku Besar) membaca `dailybalance`, sehingga tanpa fitur ini laporan saldo 2026 di isf-app
basi. Fitur ini berisiko tinggi: salah satu langkah saja = saldo rusak diam-diam. Karena itu pekerjaan ini juga mencakup
**prasyarat**: semua posting mengisi `journalitem.accountinstance_id` + `nilai_kurs` dengan akun GL yang benar, cek periode di
semua posting, backfill, dan perbaikan report-api agar tidak menghitung ganda.

## Keputusan User (final — mengalahkan teks lain)

| # | Keputusan |
|---|---|
| U1 | Menu **terpisah** "Tutup Buku" berisi dua aksi: **Tutup Buku** (`[hari aktif, process_date]`) dan **BackDate** (buka ulang ke tanggal X). Generate Daily Balance (HIDDEN) **tidak** dimigrasi. |
| U2 | Saklar env api-python **`ACCOUNTING_CLOSE_ENABLED`** (default `false`; dev `true`; produksi `false` sampai legacy berhenti menutup buku). `false` → halaman read-only, submit ditolak, dispatcher menolak. Plus `pg_advisory_xact_lock` + guard dailybalance. |
| U3 | Semua prasyarat dikerjakan sekarang: (a) helper accountinstance + `nilai_kurs`, (b) backfill idempoten, (c) report-api anti hitung ganda, (d) cek periode di semua posting. |
| U4 | Maker **SPVACC**, approver **ADM**, approver ≠ maker, hanya user `branch_access='all'` atau `primary_branch='001'` (`_GLOBAL_ONLY_ENTITIES`). Selalu PENDING. Eksekusi di BackgroundTask. entity_type `accounting_close_day`, `accounting_backdate`. |
| U5 | BackDate = aturan legacy (`process_date <= last_close_date`, `<= today` WIB) + **alasan wajib** + hold guard bersama (maks satu pengajuan tutup/backdate PENDING/PROCESSING). |
| U6 | Tutup Buku: semua precheck §5.4 (seluruh rentang) + endpoint GET `/precheck`. Payload `{process_date, expected_active_date, notes}`. Chunk per bulan, satu transaksi + advisory lock per chunk, progres tercatat. CPA dailybalance menggabung jurnal langsung ke akun CPA. |

### Keputusan user tambahan (2026-12-09, menjawab AGENT-REPORT Q1–Q11)
1. **Pemetaan GL dikerjakan dulu (P1)**: port pemetaan GL legacy di semua jalur posting (fl_account = kode GL, subaccountcode = no rekening, accountinstance_id, nilai_kurs=1) termasuk kaki amil `parameterjournal C10/C15` bila legacy membuatnya, dengan `parity-gl.md` per jenis transaksi. Tutup Buku dibangun paralel, tetapi lingkungan dengan `ACCOUNTING_CLOSE_ENABLED=true` wajib sudah memuat P1 + P3.
2. **Produksi belum memposting transaksi keuangan dari isf-app** → backfill produksi tidak mendesak; skrip backfill tetap dibuat (dry-run dulu).
3. **Cek periode selalu aktif** (dev & produksi, tidak ikut saklar Tutup Buku) + saklar darurat `ACCOUNTING_PERIOD_CHECK_ENABLED` (default `true`).
4. **Data dev**: 2 transaksi tanpa jurnal 01-01-2026 ditandai `flag_omit_journal='T'` di `mziss_laz_dev` saja (oleh orkestrator) agar E2E tutup 1 hari + BackDate bisa jalan.
5. Default arsitek untuk pertanyaan lain: Q4 = extractor tanggal per entity + fail-closed (usulan spec); Q5 = BackDate hanya ke hari kerja (deviasi B7 diterima); Q6 = CPA digabung (diterima); Q7 = `hc_zis` journal_date = tanggal transaksi payload; Q8 = tidak auto-create accountinstance (tolak dengan pesan legacy); Q9 = menu di grup Transaksi, key `finance.closing`; Q10 = kaki amil masuk cakupan P1; Q11 = perbaiki kolom repost `transaction_history/service.py:179` di P1, `uang_muka` tanpa jurnal = tiket terpisah.

## Fakta yang Diverifikasi (dev, 2026-12-09)

| Fakta | Nilai | Sumber |
|---|---|---|
| Hari aktif | `2026-01-01` (A, isworkday T). Tahun 2012–2025 `C`, 2026 `A`, 2027–2028 `O` | `accountingday`/`accountingyear` |
| Hari libur | 1 hari: `2026-12-25` (C, isworkday F, "Hari Raya Natal") — hasil tahap 2 | `accountingday` |
| `dailybalance` | 27.009 baris, `max(datevalue)=2025-12-31`, 14.085 baris untuk 2025 | |
| `journal` 2026 | 86.202 jurnal, `2026-01-01`..`2026-11-25`, semua `is_posted='T'`, `source_app='CORE'` (asal legacy), 0 jurnal ber-jam ≠ 00:00 | |
| `journalitem` | 557.276 baris; `accountinstance_id IS NULL` = **0**, `nilai_kurs IS NULL` = **0**; valuta semua `IDR`; 46 item yatim (2022, `fl_account='NA'`, tanpa header journal) | |
| Transaksi tanpa jurnal 2026 (`flag_omit_journal<>'T'`) | **62 transaksi** (113 transactionitem) — Jan 2, Feb 3, Mar 5, Apr 2, Mei 2, Jun 2, Jul 4, Agu 4, Sep 3, **Okt 25**, Nov 4, Des 5 + 1 baris `2028-06`. Dua di antaranya `2026-01-01` (GT, id 1818416/1818417) | cek legacy `CloseDay.py:115-133` |
| Submission terbuka | PENDING: `donor_corporate` 1, `ga_asset_depreciation` 1 (id 37, `preview_rows[].process_date` mulai `2026-01-15`), `ga_asset_mutation` 2; PROCESSING 0 | `otorisasi.submission` |
| `batchupload` | 2.484 baris, semua `authstatus='A'` | |
| `accountinstance` | 1.845 baris = 368 akun detail × 5 cabang (+5), semua `IDR`, 0 kombinasi `(account_code,branch_code,currency_code)` ganda, 0 akun detail×cabang tanpa instance, `balance_sign` NULL 0, akun I/X tanpa CPA 0, rantai CPA 0, `balance` = kumulatif dailybalance terakhir untuk semua | |
| Jurnal langsung ke instance CPA | 3 item sepanjang sejarah, 0 di 2026 | |
| Index | hanya PK di `journal`, `journalitem`, `dailybalance`, `accountingday`, `accountinstance` (tidak ada index tanggal) | `pg_indexes` |
| Performa | agregasi jurnal 1 bulan (Jan 2026) `EXPLAIN ANALYZE` ≈ 150 ms | |
| `financialaccount.accountcode` | **kosong** untuk semua akun produk `P` (474) & `R` (81); 45/46 `C` kosong | |
| `cashaccount.accountinterface` | terisi 46/46 (mis. `BC.001.IDR → 110101`) | |
| Role dev | Banyak user memegang **ADM dan SPVACC sekaligus** (mis. ADM, ARIS); SPVACC `QUDRAT` cabang 002 akses `T` (tunggal) | `enterprise.listperanuser`/`userapp` |
| Auth DB | `max(isf_auth.menu.sort_order)=1170`; SPVACC & ADM punya `finance.monitoring.authorization` + `finance.approval.accounting_period` (view/edit/detail) | `isf_auth_zakat_dev` |
| Pool api-python | `command_timeout=15` detik (`A:api-python/app/shared/db.py:47`) → query tutup buku wajib `timeout=` eksplisit | |

## Temuan Kritis Baru (di luar MIGRATION_ANALYSIS)

1. **`fl_account` di jalur posting keuangan api-python BUKAN kode GL.** Dari 21 INSERT `journalitem`, hanya GA depresiasi
   (`generalaffair/assets/gl_posting.py:267`) yang menulis kode GL murni. Jalur lain menulis `financialaccount.accountno`
   (mis. `GBK008.001.IDR`, `BC.001.IDR`) atau campuran (tabel lengkap di §"Prasyarat P1"). Legacy menulis **kode GL** di
   `fl_account` dan nomor rekening di `subaccountcode` (`L:script_modules/Transaction.py:667-812` `CreateJournalData` →
   `accountingapi.py:3183-3201 SetNewInstance` mengisi `fl_account = accountinstance.account_code`, `nilai_kurs = 1`).
   Akibatnya: (a) `accountinstance` tidak bisa di-resolve dari `fl_account`; (b) `dwh.v_general_ledger` (`JOIN transaction.account
   ac ON ji.fl_account = ac.account_code`) tidak menampilkan jurnal aplikasi baru; (c) TB/Arus Kas tidak memuatnya. **Prasyarat
   P1 harus memperbaiki pemetaan GL, bukan hanya mengisi `accountinstance_id`.**
2. Pemetaan GL legacy per jenis rekening (sumber kebenaran yang harus di-port):
   - Kas/Bank (`CashAccount`/`BranchCash`/`PettyCash`): `cashaccount.accountinterface` (`L:script_modules/FinancialAccount.py:105-106,145-155`).
   - Rekening produk, penghimpunan: `glinterface(productid, interfacecode ∈ PHP_ZAKAT|PHP_INFAQ|PHP_WAKAF|PHP_NONHALAL per fund_entity 1|2|3|5).accountcode`
     (`FinancialAccount.py:186-192` → `Product.py:125-138`; dipicu `Transaction.py:1290-1293 SetCollectionEntity`).
   - Rekening produk, penyaluran: `glinterfaceidentifier` (FundCategory, Ashnaf, ProgramCategory, ProgramType, InterfaceType='D')
     (`FinancialAccount.py:193-…` `GetDistributionInterface`; `Transaction.py:1295-1298`).
   - Item GL langsung: kode akun dari payload (`Transaction.py:1670`).
   - Kaki tambahan per `parameterjournal` (mis. `C10` amil `AMIL_ZAKAT`/`PDG_ZAKAT`, `AccountBase` T/P/R/I/G — `Transaction.py:722-760`).
   Bukti data: `journalitem.subaccountcode='C02012.001.IDR' → fl_account='420101'` (51.629 item); 43 rekening punya >1 akun GL
   (tergantung jenis transaksi) → **pemetaan tidak bisa dari nomor rekening saja**.
3. `hc_zis/commit.py:206` memakai `datetime.now(utc)` sebagai `journal_date` (tanggal transaksi payload hanya ke `humancapitalbatch`);
   `_shared/commit.py` memakai `item.transactiondate or now`. Jam ≠ 00:00 membuat jurnal **tidak cocok** dengan `accountingday.datevalue`
   pada JOIN legacy (`CloseDay.py:225 where d.datevalue = q.journal_date`) → hilang dari dailybalance.
4. **Penghapusan jurnal fisik tanpa cek periode**: `inquiry/transaction_history/delete.py:105-108`, `upload/zis_multi_bank/commit.py:623-635`,
   `upload/hc_zis/commit.py:446-448`, `transaction/receivable/posting.py:194-197`; dan **UPDATE tanggal jurnal**
   `hc_zis/commit.py:490` (`hc_zis_update_date`). Menghapus/memindah jurnal di hari tertutup = dailybalance tidak lagi cocok → cek periode wajib juga di sini.
5. `cash_advance/service.py:248-270` (entity `uang_muka`) mengisi `transaction.journalno` tanpa INSERT journal → **akan selalu
   tertangkap precheck "transaksi tanpa jurnal"** setelah fitur dipakai di produksi. Di luar cakupan perbaikan, dicatat sebagai risiko.
6. `transaction_history/service.py:179` memakai kolom `is_posted`/`transaction_id` (tabel memakai `isposted`/`transactionid`) → repost kemungkinan selalu gagal. Dicatat; tidak diperbaiki di sini selain cek periode.

---

## Arsitektur & Alur Data

### Tutup Buku (maker → approver → dispatcher chunked)

```mermaid
sequenceDiagram
  actor Maker as Maker (SPVACC, all/001)
  actor Appr as Approver (ADM)
  participant Vue as web-vue (:5173)
  participant BFF as bff-api (:7000)
  participant API as api-python (:8000)
  participant OT as otorisasi.submission
  participant DB as mziss_laz (transaction.*)

  Maker->>Vue: Buka menu Transaksi → Tutup Buku
  Vue->>BFF: GET /api/finance/closing/status
  BFF->>API: GET /api/finance/closing/status
  API->>DB: hari aktif, last_closed_date, tahun berikut, run terakhir
  API-->>Vue: {enabled, active_date, last_closed_date, max_process_date, pending, runs}
  Maker->>Vue: Pilih process_date → "Periksa"
  Vue->>BFF: GET /api/finance/closing/precheck?process_date=
  BFF->>API: proxy (read-only)
  API->>DB: 14 cek precheck untuk seluruh rentang
  API-->>Vue: {ok, issues[], day_count, chunk_count}
  Maker->>Vue: "Ajukan Tutup Buku" (+ catatan)
  Vue->>BFF: POST /api/finance/closing/close-day {process_date, expected_active_date, notes}
  Note over BFF: require_menu(finance.closing.close_day, edit) + require_global_submit<br/>whitelist field, user_id/branch dari session
  BFF->>API: POST /api/finance/monitoring/authorization/save-and-submit/ (accounting_close_day)
  Note over API: hold guard: ENABLED? advisory lock, hold bersama (close/backdate),<br/>precheck penuh, stempel run_token + summary
  API->>OT: INSERT submission → PENDING (tidak pernah auto)
  Appr->>Vue: Otorisasi → approve
  Vue->>BFF: POST /api/finance/monitoring/authorization/submission/{id}/approve
  Note over BFF: _require_decider; deny SPVACC (bukan pemegang finance.approval.closing)
  BFF->>API: approve
  API->>OT: approver≠maker → PROCESSING (< 1 dtk)
  API-->>Vue: {status: PROCESSING}
  Note over API: BackgroundTask execute_dispatch → dispatch_close_day
  loop per chunk (bulan kalender)
    API->>DB: BEGIN; pg_advisory_xact_lock(K); cek hari aktif & guard dailybalance
    API->>DB: precheck chunk → insert dailybalance (+CPA gabung) → update → snapshot → accountinstance → SetActiveDay
    API->>DB: UPDATE accounting_close_run (last_done_date) ; COMMIT
    API->>OT: heartbeat updated_at
  end
  API->>OT: AUTHORIZED (result_entity_id = accounting_close_run.id)
  Note over API: gagal di chunk N → rollback chunk N saja, run FAILED,<br/>submission PENDING + dispatch_error; approve ulang = lanjut dari hari aktif kini
```

### BackDate

```mermaid
sequenceDiagram
  actor Maker as Maker (SPVACC)
  actor Appr as Approver (ADM)
  participant BFF as bff-api
  participant API as api-python
  participant DB as mziss_laz
  Maker->>BFF: POST /api/finance/closing/backdate {process_date, expected_active_date, reason}
  BFF->>API: save-and-submit (accounting_backdate)
  Note over API: guard: ENABLED, process_date ≤ last_close_date & ≤ today WIB,<br/>alasan wajib, hold bersama, stempel ringkasan (baris dailybalance yg akan dihapus)
  Appr->>BFF: approve
  BFF->>API: approve → PROCESSING → BackgroundTask dispatch_backdate
  API->>DB: 1 transaksi: lock K; snapshot (X−1) → accountinstance; DELETE dailybalance > X−1; status hari/bulan/tahun
  API-->>BFF: AUTHORIZED
```

### Posting (setelah prasyarat) — kunci bersama

```mermaid
sequenceDiagram
  participant SVC as jalur posting (service/dispatcher/batch)
  participant H as app/shared/accounting
  participant DB as mziss_laz
  SVC->>DB: BEGIN (transaksi posting existing)
  SVC->>H: assert_posting_date_open(conn, tx_date)
  H->>DB: pg_advisory_xact_lock_shared(K) ; SELECT accountingday tx_date
  Note over H: tolak bila tidak ada / status ∉ {A,O} / < hari aktif
  SVC->>H: resolve_lines(conn, lines) → GL + accountinstance_id
  SVC->>DB: INSERT journal/journalitem (fl_account=GL, accountinstance_id, nilai_kurs=1, kode_kurs)
  SVC->>DB: COMMIT (lepas shared lock)
```

`K` = `hashtext('isf:accounting_close')` — exclusive di setiap chunk Tutup Buku & BackDate, **shared** di setiap transaksi posting.
Posting yang sedang berjalan menahan chunk; chunk yang sedang berjalan menahan posting; posting setelah chunk commit melihat hari
aktif baru → ditolak bila tanggalnya sudah tertutup. Ini menutup race "jurnal commit di hari yang baru saja ditutup".
Legacy produksi tidak mengambil kunci ini (itulah alasan saklar U2).

---

## Endpoint Contract

Semua respons memakai bentuk standar `{data, meta}` / `{error:{code,message,details}, meta}`. Tanggal ISO `YYYY-MM-DD`.
Tanggal "hari ini" = `datetime.now(ZoneInfo("Asia/Jakarta")).date()` (pola `fundraising/donation_confirm_service.py:549`).

### api-python (prefix router `/finance/closing`, di-mount `prefix="/api"`)

#### GET /api/finance/closing/status
Read-only. Tidak ada body.
```json
{
  "data": {
    "enabled": true,
    "active_date": "2026-01-01",
    "last_closed_date": "2025-12-31",
    "last_dailybalance_date": "2025-12-31",
    "today": "2026-12-09",
    "max_process_date": "2026-12-09",
    "next_year_exists": true,
    "pending": [
      {"submission_id": 120, "entity_type": "accounting_close_day", "status": "PROCESSING",
       "process_date": "2026-03-31", "expected_active_date": "2026-01-01", "submitted_by": "DEDY",
       "submitted_at": "2026-12-09 10:00:00", "dispatch_error": null,
       "run": {"id": 7, "status": "RUNNING", "last_done_date": "2026-01-31", "chunks_done": 1, "chunks_total": 3}}
    ],
    "runs": [
      {"id": 6, "action": "BACKDATE", "status": "DONE", "from_date": "2026-01-02", "process_date": "2026-01-01",
       "last_done_date": "2026-01-01", "inputer_id": "DEDY", "approver_id": "ADM",
       "started_at": "...", "finished_at": "...", "error": null}
    ]
  }
}
```
- `last_closed_date` = `active_date − 1 hari kalender` (= `ClassHelper.GetLastCloseDate`, `L:script_modules/ClassHelper.py:216-220`).
- `max_process_date` = `min(today, tanggal terakhir accountingday)`.
- `runs` = 10 baris terakhir `transaction.accounting_close_run` (tanpa `notes`/`reason` — lihat Keamanan).
- `enabled` = nilai saklar; UI menonaktifkan tombol ajukan bila `false`.

#### GET /api/finance/closing/precheck?process_date=YYYY-MM-DD
Read-only, dapat dipanggil walau `enabled=false` (agar operator bisa membereskan data lebih dulu). Query `process_date` wajib.
```json
{
  "data": {
    "ok": false,
    "from_date": "2026-01-01",
    "process_date": "2026-01-31",
    "day_count": 31,
    "chunk_count": 1,
    "next_active_date": "2026-02-01",
    "issues": [
      {"code": "TXN_WITHOUT_JOURNAL", "severity": "error", "count": 2,
       "message": "Masih ada transaksi yang belum berhasil dijurnal (2 transaksi). Selesaikan atau tandai dikecualikan.",
       "samples": [{"transaction_id": 1818416, "transaction_no": "…", "date": "2026-01-01", "transaction_code": "GT"}]}
    ]
  }
}
```
`samples` maks 20 baris per isu, hanya id/nomor/tanggal/kode (tanpa nama donor/nominal). Daftar kode isu di §"Aturan Validasi".
422 `VALIDATION_ERROR` bila `process_date` bukan tanggal, tidak ada di kalender, `< active_date`, atau `> today`.

#### GET /api/finance/closing/pending
Submission `accounting_close_day`/`accounting_backdate` berstatus PENDING/PROCESSING (bentuk = `status.data.pending`). Untuk badge UI.

> Tidak ada endpoint tulis langsung di api-python. Tulis hanya lewat `POST /api/finance/monitoring/authorization/save-and-submit/`
> (sudah ada) dengan entity `accounting_close_day` / `accounting_backdate`; guard + dispatcher terdaftar di registry otorisasi.

### bff-api (`app/modules/finance/closing.py`, prefix `/api/finance/closing`)

| Method & path | Auth | Upstream |
|---|---|---|
| `GET /status` | `require_menu("finance.closing")` (view) | `GET /api/finance/closing/status` |
| `GET /precheck?process_date=` | `require_menu("finance.closing")` (view); validasi regex ISO | `GET /api/finance/closing/precheck` |
| `GET /pending` | `require_menu("finance.closing")` | `GET /api/finance/closing/pending` |
| `POST /close-day` | `require_menu("finance.closing.close_day", action="edit")` + `require_global_submit` | `POST /api/finance/monitoring/authorization/save-and-submit/` entity `accounting_close_day`, module `keuangan` |
| `POST /backdate` | `require_menu("finance.closing.backdate", action="edit")` + `require_global_submit` | idem entity `accounting_backdate` |

**Body `POST /close-day`** (Pydantic `extra="forbid"` → field asing 422):
```json
{ "process_date": "2026-01-31", "expected_active_date": "2026-01-01", "notes": "Tutup buku Januari" }
```
`notes` opsional, ≤ 200 karakter setelah trim.

**Body `POST /backdate`**:
```json
{ "process_date": "2026-01-15", "expected_active_date": "2026-02-01", "reason": "Koreksi jurnal salah posting 15-01" }
```
`reason` **wajib**, 10–200 karakter setelah trim.

BFF menyusun `payload = {"action": "close_day"|"backdate", ...body}` (tanpa `user_id`, `branch_code`, `run_token`, `summary` —
semuanya dari session atau distempel server). `user_id` = `session_user_id(request)`, `branch_code` = `resolve_branch(request, None)`
(informasional). Respons diteruskan apa adanya (201/200 `{submission_id, status:"PENDING", bypassed_auth:false}`) + audit
`accounting_close_day_submitted` / `accounting_backdate_submitted` berisi metadata saja (`menu_key`, `submission_id`, `process_date`).

**`monitoring.py` (BFF)** — tambahan:
```python
_ENTITY_MENU |= {
  'accounting_close_day': 'finance.closing.close_day',
  'accounting_backdate':  'finance.closing.backdate',
}
_APPROVER_MENU_FINANCE_CLOSING = 'finance.approval.closing'
_ENTITY_APPROVER_MENU |= {
  'accounting_close_day': _APPROVER_MENU_FINANCE_CLOSING,
  'accounting_backdate':  _APPROVER_MENU_FINANCE_CLOSING,
}
_GLOBAL_ONLY_ENTITIES = frozenset({..., 'accounting_close_day', 'accounting_backdate'})  # otomatis masuk _DIRECT_BLOCKED
```
Jalur generik `POST/PUT /save-and-submit/` tetap memeriksa menu (`payload.action` `close_day`/`backdate` tak dikenal → aksi `edit`, fail-closed)
dan `_enforce_global_only`; guard api-python memvalidasi ulang semua field, jadi jalur generik aman. Jalur DRAFT langsung ditutup (`_DIRECT_BLOCKED`).

### Endpoint otorisasi yang dipakai (tanpa perubahan kontrak)
`POST .../submission/{id}/approve`, `.../reject`, `.../bulk/approve`, `GET .../pending/`, `GET .../submission/{id}`,
`PUT .../save-and-submit/{id}` (revisi REJECTED → guard dijalankan ulang, `run_token` baru).

### Kode error

| HTTP | code | Kapan | Pesan (Indonesia) |
|---|---|---|---|
| 401 | `UNAUTHORIZED` | belum login | — |
| 403 | `MENU_DENIED` | tanpa `finance.closing(.close_day/.backdate)` | — |
| 403 | `BRANCH_DENIED` | bukan `all`/`001` | "Periode akuntansi bersifat global; hanya user kantor pusat (001) atau akses seluruh cabang yang dapat mengajukan perubahan." (konstanta existing) |
| 403 | — | approver = maker | "Pembuat submission tidak boleh mengotorisasi submission sendiri" (existing `start_approve`) |
| 403 | — | SPVACC/approver lain mencoba approve | "Anda tidak berwenang mengotorisasi jenis submission ini" (existing `deny_entity_type`) |
| 409 | `CLOSING_DISABLED` | saklar `false` (guard & dispatcher) | "Tutup Buku/BackDate dinonaktifkan di lingkungan ini. Proses tutup buku masih dijalankan aplikasi lama." |
| 409 | `CONFLICT` | hold bersama | "Masih ada pengajuan Tutup Buku/BackDate yang menunggu otorisasi atau sedang diproses (#{id}). Selesaikan terlebih dahulu." |
| 409 | `CONFLICT` | `expected_active_date` ≠ hari aktif | "Hari aktif sudah berubah menjadi {dd-mm-yyyy}. Muat ulang halaman dan ajukan kembali." |
| 422 | `VALIDATION_ERROR` | aturan V/B di bawah atau precheck gagal | pesan per aturan; precheck gagal → pesan gabungan isu `error` pertama + "(lihat Periksa)" |

> api-python saat ini mengembalikan `HTTPException(409/422, detail)`; kode `CLOSING_DISABLED` dikirim lewat handler error existing
> (`safe_error`) — bila handler hanya memetakan status → code generik, cukup pastikan **pesan** di atas; UI membedakan via `status.enabled`.

---

## Aturan Validasi

### V — Tutup Buku (`accounting_close_day`) — guard saat submit **dan** dispatcher (ulang per chunk)

| # | Aturan | Pesan | Legacy |
|---|---|---|---|
| V0 | `ACCOUNTING_CLOSE_ENABLED` = true | `CLOSING_DISABLED` (409) | — (baru, U2) |
| V1 | `process_date` ISO valid & ada di `accountingday` | "Tanggal proses tidak ada di kalender akuntansi" | `CloseDay.py:36-37` (GetObject) |
| V2 | tepat satu hari `periode_status='A'` | "Hari aktif tidak ditemukan / lebih dari satu" | `accounting_period.py:15-33` |
| V3 | `expected_active_date` == hari aktif | 409 (lihat tabel error) | baru (MIGRATION §6.2) |
| V4 | `process_date > last_close_date` (≡ `process_date ≥ hari aktif`) | "Tanggal proses harus lebih besar dari tanggal tutup buku terakhir ({dd-mm-yyyy})" | `L_CloseDay.py:12-13` |
| V5 | `process_date ≤ today` (Asia/Jakarta) | "Tanggal proses tidak boleh lebih besar dari tanggal hari ini" | `L_CloseDay.py:15-16` |
| V6 | ada hari kerja setelah `process_date` di kalender (tahun berikut sudah dibuat bila perlu) | "Tidak ada hari kerja berikutnya setelah {tgl}. Buat tahun akuntansi {Y+1} terlebih dahulu." | `accounting_period.py:194-225` (raise "Tidak ada hari berikutnya!") |
| V7 | `notes` ≤ 200 karakter | — | baru |
| V8 | hold bersama: tidak ada `accounting_close_day`/`accounting_backdate` PENDING/PROCESSING lain | 409 | baru (U5) |
| V9 | precheck (14 kode di bawah) tanpa isu `error` | 422 | `CloseDay.py:48-55` + baru |

**Precheck P (seluruh rentang `[from_date = hari aktif, process_date]`)** — fungsi tunggal `precheck_close(conn, from_date, process_date)`
dipakai endpoint `/precheck`, guard, dan dispatcher (per chunk).

| Kode | Cek | Severity | Legacy / alasan |
|---|---|---|---|
| `JOURNAL_NOT_POSTED` | `journal` di rentang dengan `COALESCE(is_posted,'F') <> 'T'` | error | `CloseDay.py:96-103` (legacy hanya hari pertama → diperluas) |
| `TXN_WITHOUT_JOURNAL` | `transaction.actualdate` di rentang, `COALESCE(flag_omit_journal,'F')<>'T'`, tanpa jurnal ber-item di rentang (SQL identik `CloseDay.py:116-130`; dihitung per transaksi, sampel per transaksi) | error | `CloseDay.py:115-133` |
| `CPA_PARTICIPANT_MISSING` | journalitem di rentang ke akun `I`/`X` yang `accountinstance.fl_cpa_accountinstance IS NULL` | error | `CloseDay.py:136-153` (legacy hanya hari pertama; legacy join instance via `account_code` saja — port memakai `accountinstance_id`) |
| `ITEM_WITHOUT_INSTANCE` | journalitem di rentang `accountinstance_id IS NULL` atau instance tidak ada | error | baru (MIGRATION §5.4) |
| `ITEM_WITHOUT_RATE` | journalitem di rentang `nilai_kurs IS NULL` | error | baru |
| `ITEM_INSTANCE_MISMATCH` | `accountinstance.account_code <> journalitem.fl_account` atau `branch_code` beda | error | baru — menangkap posting yang menulis `accountno` sebagai `fl_account` |
| `JOURNAL_OFF_CALENDAR` | jurnal di rentang yang `journal_date` ber-jam ≠ 00:00 atau tidak cocok `accountingday.datevalue` | error | baru — JOIN legacy `CloseDay.py:225` akan membuangnya diam-diam |
| `JOURNAL_ON_SKIPPED_HOLIDAY` | jurnal pada hari libur di antara `process_date` dan hari kerja berikutnya (hari-hari ini ditutup tanpa dailybalance oleh SetActiveDay) | error | baru (celah legacy) |
| `DAILYBALANCE_EXISTS` | `dailybalance.datevalue ≥ from_date` ada | error | baru (idempotensi; MIGRATION §5.5) |
| `PENDING_POSTING_SUBMISSION` | submission entity posting (tabel di bawah) PENDING bertanggal ≤ `process_date`, atau PROCESSING (berapa pun tanggalnya), atau tanggal tidak dapat ditentukan | error | baru (MIGRATION §5.4) |
| `PENDING_UPLOAD_BATCH` | `batchupload.authstatus='Q'`, atau `'P'` dengan item `transactiondate ≤ process_date` atau `transactiondate IS NULL` | error | baru |
| `PENDING_DAY_UPDATE` | `accounting_day_update` PENDING/PROCESSING untuk tanggal di rentang | error | baru (koeksistensi tahap 2) |
| `NEXT_YEAR_MISSING` | V6 | error | `accounting_period.py:214-215` |
| `INSTANCE_SIGN_NULL` | `accountinstance.balance_sign IS NULL` (akan diisi langkah S1) | info | `CloseDay.py:77-94` |

**Penentuan tanggal submission posting** (`PENDING_POSTING_SUBMISSION`) — registry `POSTING_ENTITY_DATE` di modul closing; entity posting
tanpa extractor atau extractor `None` → **blokir** (fail-closed). Entity non-posting tidak dicek.

| entity_type | Tanggal jurnal yang akan dipakai dispatcher | Extractor |
|---|---|---|
| `penghimpunan`, `penyaluran`, `transaksi_umum`, `uang_muka_pengembalian`, `transfer_antar_rekening`, `amil_income`, `amil_expense` | payload `actual_date` | `date(payload.actual_date)` |
| `piutang` | `batch_date` batch harian existing, else `actual_date` | `date(payload.actual_date)`; bila batch harian cabang hari itu sudah ada dan bertanggal lain → None (blokir) |
| `zis_multi_bank_upload` | `rows[].transaction_date`, kosong → today UTC | `min(rows[].transaction_date)`; ada baris kosong → `today` |
| `hc_zis_upload` | server `now()` saat approve (temuan #3) | `today` WIB (terblokir bila `process_date = today`) |
| `hc_zis_update_date` | `tanggal_baru` + tanggal jurnal lama | `min(tanggal_baru, tanggal jurnal lama)`; lama tak diketahui → None |
| `hc_zis_delete`, `zis_multi_bank_delete` | tanggal jurnal yang dihapus | None (blokir) — kecuali P1 menambah `journal_dates` ke payload |
| `ga_asset_depreciation` | `preview_rows[].process_date` | `min(preview_rows[].process_date)` |
| `uang_muka` | tidak membuat jurnal (temuan #5) | tidak dicek |

Dengan cek periode (P1-d) aktif, submission tertunda bertanggal tertutup **tidak** merusak saldo (dispatcher-nya akan ditolak), jadi
precheck ini menjaga alur kerja, sedangkan integritas dijaga oleh cek periode + kunci `K`.

### B — BackDate (`accounting_backdate`) — guard **dan** dispatcher

| # | Aturan | Pesan | Legacy |
|---|---|---|---|
| B0 | saklar true | `CLOSING_DISABLED` | — |
| B1 | `process_date` (tanggal buka) ada di `accountingday` | "Tanggal tidak ada di kalender akuntansi" | `BackDate.py` (implisit) |
| B2 | `expected_active_date` == hari aktif | 409 | baru |
| B3 | `process_date ≤ last_close_date` (= hari aktif − 1) | "Tanggal buka harus lebih kecil atau sama dengan tanggal tutup buku terakhir ({dd-mm-yyyy})" | `L_BackDate.py:12-13` |
| B4 | `process_date ≤ today` WIB | "Tanggal proses tidak boleh lebih besar dari tanggal hari ini" | `L_BackDate.py:15-16` |
| B5 | `reason` wajib 10–200 karakter | "Alasan BackDate wajib diisi (minimal 10 karakter)" | baru (U5) |
| B6 | hold bersama (V8) | 409 | baru (U5) |
| B7 | `process_date` hari kerja (`isworkday='T'`) | "Tanggal buka harus hari kerja" | **deviasi usulan**: legacy tidak cek (`BackDate.py` membuat hari libur menjadi `A`), padahal `SetActiveDay` menolak hari aktif non-kerja (`accounting_period.py:72-73`). Lihat AGENT-REPORT Q5. |
| B8 | (info, distempel ke `summary`) jumlah baris `dailybalance` yang akan dihapus, jumlah hari yang dibuka kembali, tanggal snapshot (X−1) | — | — |

Batas `Back Date Limit=365` (`transaction.parameter`) **tidak** diterapkan — `CheckBackDate` legacy tidak aktif (MIGRATION §7).

---

## SQL Port per Langkah (dispatcher)

Semua SQL parameterized asyncpg, `CAST(x AS type)` (bukan `::`), dijalankan dengan `timeout=600` per pemanggilan (pool default 15 dtk).
Tanggal di-bind sebagai `datetime(Y,M,D,0,0)` untuk kolom `timestamp` (pola `accounting_period/authorization.py:170-173`).

### Tutup Buku — `dispatch_close_day(payload, user_id, branch_code)`

**Persiapan (transaksi terpisah, sebelum chunk pertama)**
1. V0. Kanonkan payload (`process_date`, `expected_active_date`, `notes`, `run_token`). `run_token` hilang → tolak.
2. `INSERT ... ON CONFLICT (run_token) DO NOTHING` ke `transaction.accounting_close_run` (action `CLOSE`, `status='RUNNING'`,
   `from_date`=hari aktif, `submission_id` = `SELECT id FROM otorisasi.submission WHERE entity_type='accounting_close_day'
   AND payload->>'run_token'=$1`, `approver_id` = approver terakhir dari `otorisasi.approval_log`, `inputer_id=user_id`).
   Baris sudah ada (approve ulang setelah gagal) → `SELECT ... FOR UPDATE`, status harus `FAILED`/`RUNNING`; lanjutkan.
3. Validasi awal V2–V6 + **resume rule**: hari aktif harus = `expected_active_date` **atau** (run sudah ada dan hari aktif =
   hari kerja berikutnya setelah `run.last_done_date`). Selain itu → raise (submission kembali PENDING dengan pesan).
4. Hitung rencana chunk dari hari aktif kini: `c_start` = hari aktif; `c_end` = `min(process_date, last_day_of_month(c_start))`,
   lalu bila `c_end < process_date` perluas `c_end` ke (hari kerja berikut − 1 hari) **tetapi** ≤ `process_date` (hari libur awal bulan
   ikut chunk ini, tidak ada celah). Chunk terakhir berakhir tepat di `process_date`. `chunks_total` disimpan.

**Per chunk `[c_start, c_end]` — SATU transaksi** (`async with transaction() as conn`):

| Langkah | SQL / efek | Rujukan legacy |
|---|---|---|
| S0 | `SELECT pg_advisory_xact_lock(hashtext('isf:accounting_close'))` ; ulang V0 | baru |
| S0b | `SELECT datevalue FROM transaction.accountingday WHERE periode_status='A' FOR UPDATE` → harus tepat 1 baris = `c_start` | `accounting_period.py:15-33` |
| S0c | Guard: `SELECT 1 FROM transaction.dailybalance WHERE datevalue >= $c_start LIMIT 1` → ada = raise "Daily balance untuk tanggal ≥ {c_start} sudah ada" | baru |
| S0d | `precheck_close(conn, c_start, c_end)` — isu `error` = raise | `CloseDay.py:51-55` |
| S1 | `prepareAccountInstance`: dua UPDATE `balance_sign` (-1 untuk A/X, 1 untuk L/E/I) `WHERE balance_sign IS NULL` | `CloseDay.py:77-94` |
| S2 | `insertDailyBalance` **non-CPA**: agregasi `journalitem ⋈ journal ⋈ accountinstance` per `(accountinstance_id, journal_date)` untuk `journal_date ∈ [c_start, c_end]`, kolom & rumus identik (`debit`, `debit_ekuiv=Σdebit×nilai_kurs`, `credit…`, `balance=Σ(credit−debit)×balance_sign`, `balance_ekuiv`, `balancecumulative = COALESCE(ai.balance,0) + SUM(balance) OVER (PARTITION BY ai ORDER BY date)`, `balance_ratarata=0`, `balance_harilalu=0`, `trial_balance=balance`), `dailybalance_id=nextval('transaction.seq_dailybalance')`, `fl_accountingyear/fl_accountingperiode/periode_code` dari `accountingday`. **Kecuali** instance yang merupakan target CPA (`accountinstance_id IN (SELECT fl_cpa_accountinstance FROM accountinstance)`) — mereka diproses S3. Join `accountingday d ON d.datevalue = j.journal_date` dipertahankan (P `JOURNAL_OFF_CALENDAR` menjamin tidak ada yang terbuang). Tanpa filter `is_posted` (parity; P `JOURNAL_NOT_POSTED` sudah menolak). | `CloseDay.py:174-227` |
| S3 | `insertCPADailyBalance` **digabung**: sumber = (a) baris S2 hari itu milik instance I/X ber-CPA: `debit, debit_ekuiv, credit, credit_ekuiv`, `balance×ai.balance_sign`, `balance_ekuiv×ai.balance_sign` (persis `CloseDay.py:287-311`) **UNION ALL** (b) jurnal langsung ke instance CPA: `debit`, `credit`, `(credit−debit)×aicpa.balance_sign` (+ekuiv). Group per `(cpa_instance, date)` → satu baris; `balancecumulative = COALESCE(aicpa.balance,0) + SUM(balance) OVER (PARTITION BY cpa ORDER BY date)`; `balance_ratarata = Σ(d1.balance_ratarata×sign)` (=0), `balance_harilalu=0`, `trial_balance=balance` (di-update S4). Bila (b) kosong hasilnya **identik** legacy. | `CloseDay.py:251-315` + perbaikan bug laten (MIGRATION §3.3 #6) |
| S4 | `updateDailyBalance` untuk SEMUA baris `datevalue ∈ [c_start, c_end]` (S2+S3): `trial_balance=balancecumulative`, `trial_balance_ekuiv=balancecumulative_ekuiv`, `balance_harilalu=balancecumulative−balance`, `balance_harilalu_ekuiv=…` | `CloseDay.py:228-249` + `:317-328` |
| S5 | `updateAccountInstance(c_end)`: `DELETE FROM transaction.snapshot_accountinstance`; INSERT snapshot (LEFT JOIN semua instance ke dailybalance `max(datevalue) ≤ c_end`); UPDATE `accountinstance` (`dailybalance_id`, `dailyprojectbalance_id=NULL`, `periodebalance_id=NULL`, `periodeprojectbalance_id=NULL`, `balance=balancecumulative`, `balance_ekuiv`, `balance_harilalu(+ekuiv)`, `balance_ratarata(+ekuiv)`, `trial_balance(+ekuiv)`). **Deviasi kecil**: NULL → `0.0` memakai `IS NULL` (seperti `BackDate.py:27-36`); legacy CloseDay menulis `= null` (selalu false) sehingga instance tanpa dailybalance mendapat `balance=NULL` (dev: 0 baris NULL; dampak nol karena S2 memakai `COALESCE`). | `CloseDay.py:422-512` |
| S6 | `SetActiveDay(NextWorkDay(c_end))`: `next = SELECT datevalue FROM accountingday WHERE datevalue > $c_end AND isworkday='T' ORDER BY datevalue LIMIT 1` (setara `NextDay`/`NextWorkDay` karena kalender kontigu; tidak ada → raise V6). Lalu 9 UPDATE persis: hari `C` `< next`; `O` `> next AND isworkday='T'`; `A` `= next`; bulan `C`/`O`/`A` via `CAST(fl_accountingyear AS INTEGER)*12 + periode_code` vs `Y*12+M`; tahun `C` `< Y`, `O` `> Y`, `A` `= Y`. | `accounting_period.py:62-129`, `:194-225` |
| S7 | `UPDATE transaction.accounting_close_run SET last_done_date=$c_end, chunks_done=chunks_done+1, heartbeat_at=NOW()` | baru |
| S8 | COMMIT. Lalu (transaksi pendek terpisah) heartbeat `UPDATE otorisasi.submission SET updated_at=NOW() WHERE id=$sid AND status='PROCESSING'` — mencegah sweeper (15 menit, `service.py:409`) menandai `PERLU_CEK_MANUAL` di tengah proses. | baru |

Setelah chunk terakhir: `UPDATE accounting_close_run SET status='DONE', finished_at=NOW()`; return `run.id` (→ `result_entity_id`).
Exception di chunk mana pun: chunk itu rollback; `UPDATE accounting_close_run SET status='FAILED', error=$safe_msg` (transaksi terpisah);
re-raise → `execute_dispatch` mengembalikan submission ke `PENDING` + `dispatch_error` (`service.py:337-338`). Chunk yang sudah commit
tetap valid (keadaan konsisten = seolah tutup buku sampai `last_done_date`). Approve ulang melanjutkan (resume rule).

Yang **tidak** di-port: Depresiasi (`bpscenariostep` isenabled F), `createProjectDailyBalance`/`dailyprojectbalance`, `periodebalance`,
saldo rata-rata, kerangka `BPScenario` (`L:script_modules/BatchProcess.py:19-55`), ClosingYear/CPA→LPA (MIGRATION §0.6, §3.9).

### BackDate — `dispatch_backdate(payload, user_id, branch_code)` — SATU transaksi

| Langkah | SQL / efek | Rujukan legacy |
|---|---|---|
| D0 | lock `K`; V0/B0; `FOR UPDATE` hari aktif; B1–B4, B7 | — |
| D1 | `INSERT accounting_close_run` (action `BACKDATE`, `from_date`=hari aktif lama, `process_date`=X, `notes`=reason) | baru |
| D2 | `DELETE FROM transaction.snapshot_accountinstance` | `BackDate.py:127-130` |
| D3 | INSERT snapshot dari dailybalance `max(datevalue) ≤ X−1` per instance (LEFT JOIN, `IS NULL → 0.0`) | `BackDate.py:9-63`, `:132-135` |
| D4 | UPDATE `accountinstance` dari snapshot (kolom sama S5) | `BackDate.py:65-82`, `:137-140` |
| D5 | `DELETE FROM transaction.dailybalance WHERE datevalue > X−1`; `DELETE FROM transaction.dailyprojectbalance WHERE datevalue > X−1` | `BackDate.py:142-146` |
| D6 | `accountingday SET 'O' WHERE ((periode_status='C' AND isworkday='T') OR periode_status='A') AND datevalue > X`; `SET 'A' WHERE datevalue = X` | `BackDate.py:148-155` |
| D7 | `accountingperiode SET 'O' WHERE (periode_code > M AND fl_accountingyear = 'Y') OR fl_accountingyear > 'Y'`; `SET 'A' WHERE periode_code=M AND fl_accountingyear='Y'` | `BackDate.py:157-162` |
| D8 | `accountingyear SET 'O' WHERE periode_code > 'Y'`; `SET 'A' WHERE periode_code='Y'` | `BackDate.py:164-168` |
| D9 | run `DONE`, return `run.id` | baru |

BackDate tidak menyentuh jurnal (parity). Bulan/tahun sebelum X tidak diubah (parity).

---

## Database

### Tabel baru: `transaction.accounting_close_run` (nuwis-db-migrator)

Dipilih tabel (bukan kolom di `otorisasi.submission`) karena: progres harus ditulis **atomik dalam transaksi chunk** di DB bisnis yang
sama dengan `dailybalance`; menyimpan audit permanen (pelaku, rentang, hasil) untuk kedua aksi; dan resume aman tanpa mengubah
skema/semantik otorisasi generik.

File: `infra/db/migrations/transaction/015_accounting_close_run.sql`
```sql
-- [TUTUP-BUKU] Riwayat & progres Tutup Buku / BackDate (api-python finance/closing). Idempoten.
CREATE TABLE IF NOT EXISTS transaction.accounting_close_run (
    id              BIGSERIAL    PRIMARY KEY,
    run_token       UUID         NOT NULL,
    action          VARCHAR(10)  NOT NULL,
    submission_id   INTEGER      NULL,
    from_date       DATE         NOT NULL,
    process_date    DATE         NOT NULL,
    last_done_date  DATE         NULL,
    chunks_total    INTEGER      NULL,
    chunks_done     INTEGER      NOT NULL DEFAULT 0,
    status          VARCHAR(10)  NOT NULL,
    error           VARCHAR(500) NULL,
    notes           VARCHAR(200) NULL,
    inputer_id      VARCHAR(30)  NOT NULL,
    approver_id     VARCHAR(30)  NULL,
    started_at      TIMESTAMP    NOT NULL DEFAULT NOW(),
    heartbeat_at    TIMESTAMP    NULL,
    finished_at     TIMESTAMP    NULL,
    CONSTRAINT uq_accounting_close_run_token UNIQUE (run_token),
    CONSTRAINT ck_accounting_close_run_action CHECK (action IN ('CLOSE', 'BACKDATE')),
    CONSTRAINT ck_accounting_close_run_status CHECK (status IN ('RUNNING', 'DONE', 'FAILED'))
);
CREATE INDEX IF NOT EXISTS idx_accounting_close_run_started ON transaction.accounting_close_run (started_at DESC);
CREATE INDEX IF NOT EXISTS idx_accounting_close_run_submission ON transaction.accounting_close_run (submission_id);
```
Hak akses: user aplikasi `transaction` (pemilik schema) — sama dengan tabel transaksi lain.

### Index pendukung (opsional, dianjurkan) — `infra/db/migrations/transaction/016_accounting_close_indexes.sql`
`journal(journal_date)`, `dailybalance(accountinstance_id, datevalue)`, `dailybalance(datevalue)`, `accountingday(datevalue)`,
`accountingday(periode_status)`, `journalitem(accountinstance_id)` (TB/Neraca fallback), dan `transaction(actualdate)` (sudah di
`014` opsional). Semua `IF NOT EXISTS`; produksi pakai `CREATE INDEX CONCURRENTLY` di luar transaksi (pola `014_fund_reports_indexes.sql`).

### Tabel yang ditulis dispatcher
`dailybalance` (INSERT/UPDATE/DELETE), `accountinstance` (UPDATE saldo & `balance_sign`), `snapshot_accountinstance` (DELETE/INSERT),
`accountingday`/`accountingperiode`/`accountingyear` (UPDATE status), `dailyprojectbalance` (DELETE saat BackDate), `accounting_close_run`.

### Discriminators (hardcoded)
- `periode_status` `'A'` aktif (tepat satu), `'O'` buka, `'C'` tutup/libur; `'B'` tidak dipakai.
- `isworkday='T'` hari kerja; `islastperiod`, `is_lastyearperiode` tidak dipakai langsung (NextWorkDay via `datevalue`).
- `account.account_type` `A,X` → `balance_sign=-1`; `L,E,I` → `+1`; `I,X` wajib `fl_cpa_accountinstance`.
- `journal.is_posted='T'`; `transaction.flag_omit_journal='T'` dikecualikan.
- `batchupload.authstatus` `'P'` pending, `'Q'` processing.

---

## Prasyarat P1 — Helper bersama, cek periode, semua jalur posting

### Lokasi helper: `apps_zakat/api-python/app/shared/accounting/`
Dipakai finance **dan** generalaffair **dan** closing → `app/shared/` (bukan `modules/finance/transaction/_shared/` yang khusus upload).

| File | Isi |
|---|---|
| `__init__.py` | re-export |
| `close_lock.py` | `CLOSE_LOCK_NAME = 'isf:accounting_close'`; `async def acquire_close_lock(conn)` (exclusive, closing) ; `async def acquire_posting_lock(conn)` (shared, posting) — keduanya `pg_advisory_xact_lock[_shared](hashtext($1))` |
| `period_guard.py` | `async def assert_posting_date_open(conn, tx_date: date) -> dict` + `class PeriodClosedError(ValueError)` |
| `account_instance.py` | `JournalLine` dataclass + `async def resolve_lines(conn, lines, *, default_branch) -> list[ResolvedLine]` + resolver GL (`gl_for_cash_account`, `gl_for_collection`, `gl_for_distribution`) |

### `period_guard.assert_posting_date_open(conn, tx_date)` — setara `PeriodHelper.CheckDatePermit` (`L:script_modules/accounting_period.py:35-46`)
1. Wajib dipanggil di dalam transaksi posting yang sama (`conn`), **sebelum** INSERT/DELETE/UPDATE journal.
2. `await acquire_posting_lock(conn)` (shared `K`).
3. `tx_date` harus `date` murni (bukan datetime; caller yang menormalkan, lihat di bawah).
4. `SELECT periode_status, isworkday FROM transaction.accountingday WHERE datevalue = $1` (bind `datetime(tx_date)`):
   - tidak ada → `"Tanggal posting {dd-mm-yyyy} tidak tersedia pada periode akuntansi. Silakan tambahkan pada data periode akuntansi."`
   - `periode_status NOT IN ('A','O')` → `"Tanggal posting {dd-mm-yyyy} sudah ditutup (tutup buku/hari libur), tidak bisa melakukan transaksi."`
5. Kembalikan `{fl_accountingyear, fl_accountingperiode, periode_code}` tanggal itu → caller **mengisi** `journal.periode_code /
   fl_accountingperiode / fl_accountingyear` dari `tx_date` (memperbaiki `gl_posting.py:202-231` yang memakai hari aktif).

Status `C` mencakup hari < hari aktif **dan** hari libur di masa depan (legacy juga menolak keduanya). Dev: hari aktif 2026-01-01 →
semua posting 2026 boleh kecuali `2026-12-25` (libur); posting ≤ 2025 ditolak; > 2028-12-31 ditolak (tidak ada di kalender).

**Gating**: cek periode **tidak** digating `ACCOUNTING_CLOSE_ENABLED`. Alasan: di produksi legacy tetap menutup buku pada DB yang sama
→ status `accountingday` tetap benar; justru tanpa cek ini posting isf-app ke hari yang sudah ditutup legacy hilang dari dailybalance.
Usulan saklar darurat terpisah `ACCOUNTING_PERIOD_CHECK_ENABLED` (default `true`, hanya untuk rollback cepat bila perilaku baru
memblokir operasional produksi) — konfirmasi di AGENT-REPORT Q2.

**Normalisasi tanggal**: semua jalur menulis `journal_date = journal_date_posting = transaction_date` sebagai tanggal murni 00:00
(`datetime.combine(tx_date, time())`), dengan `tx_date` dalam zona Asia/Jakarta bila berasal dari "sekarang".

### `account_instance.resolve_lines` — setara `GetAcountInstance` + `CreateDirectJournalItems` (`L:script_modules/accountingapi.py:154-175`, `:3690-3739`)
Input per baris: `gl_account_code` (sudah GL), `branch_code`, `currency_code` (default `IDR`), `subaccount_no` (nomor rekening asal, opsional).
1. Validasi `gl_account_code` ada di `transaction.account` dengan `is_detail='T'` → else `"Kode akun GL '{kode}' tidak valid / bukan akun detail"`.
2. Satu query batch: `SELECT account_code, branch_code, currency_code, accountinstance_id FROM transaction.accountinstance WHERE
   (account_code, branch_code, currency_code) IN (SELECT * FROM unnest($1::text[], $2::text[], $3::text[]))` (pakai `CAST`).
3. Tidak ketemu → **tolak posting** (raise) dengan pesan legacy: `"Account instance untuk ({akun}, {cabang}, {valuta}) tidak tersedia"`
   (`accountingapi.py:3735-3738`). **Tidak membuat instance otomatis**: legacy membuat instance hanya saat akun/cabang/valuta dibuat
   (`L:script_modules/account.py:472-513 GenerateAccountInstance`, dipanggil `fAccount_New_data.py:123`, `fCurrency_data.py:83`,
   `GenerateInstanceByBranch.py:18`); membuat di tengah posting menyembunyikan salah konfigurasi. Dev: 0 kombinasi detail×cabang hilang.
   (Bila Master COA/cabang isf-app membuat akun/cabang baru, modul itu yang wajib memanggil generator setara — catat sebagai tindak lanjut.)
4. Output per baris: `accountinstance_id`, `fl_account = gl_account_code`, `subaccountcode = subaccount_no`, `nilai_kurs = 1` (IDR;
   `accountingapi.py:3200`), `kode_kurs = 'BOOKING'`, `journalitemtype = 'V'` (mayoritas data legacy 557.224/557.276 baris), `valuta_code`.

Resolver GL (port pemetaan legacy, temuan kritis #2):
- `gl_for_cash_account(conn, accountno)` → `NULLIF(TRIM(cashaccount.accountinterface),'')`; kosong → raise "Akun GL (account interface) rekening kas/bank {no} belum diset".
- `gl_for_collection(conn, product_accountno, fund_entity)` → `productaccount.productid` → `glinterface WHERE productid=$1 AND interfacecode = {1:'PHP_ZAKAT',2:'PHP_INFAQ',3:'PHP_WAKAF',5:'PHP_NONHALAL'}[fund_entity]`; tidak ada → raise `"GL interface {kode} pada produk {productcode} tidak ditemukan"` (`Product.py:134-135`).
- `gl_for_distribution(conn, product_accountno, ashnaf, dist_product)` → port `FinancialAccount.py:193-…` (`glinterfaceidentifier`, InterfaceType `'D'`, FundCategory `T→I`).
- Kaki amil/RAK per `parameterjournal` (`C10`, `C15`, `15`, …) — **P1 wajib membandingkan** jurnal hasil tiap jalur dengan jurnal legacy
  untuk kode transaksi yang sama (lihat tabel di bawah, kolom "Parity GL").

### Daftar jalur posting yang diubah (21 INSERT journalitem + DELETE/UPDATE jurnal)

Path relatif `apps_zakat/api-python/app/modules/`. "Cek periode" = panggil `assert_posting_date_open` dengan tanggal jurnal; "Resolve" = `resolve_lines`.

| # | File:baris (INSERT) | Fungsi | `fl_account` sekarang | Perubahan | Parity GL (wajib diverifikasi builder) |
|---|---|---|---|---|---|
| 1-2 | `finance/inquiry/transaction_history/service.py:151,160` | `repost_journal` (:96) | `accounttransactionitem.accountno` | cek periode `tx.transactiondate`; GL: D → `gl_for_collection(fundentity)`, A → `gl_for_cash_account`; Resolve. Perbaiki kolom `isposted/transactionid` (:179) | transaksi asal |
| 3-4 | `finance/upload/zis_multi_bank/commit.py:407,444` | `create_from_payload` (:168) | `productaccount.accountno` / `cashaccount.accountno` | cek periode per baris `transaction_date` (gagal satu → batch ditolak, sesuai satu transaksi :187); GL collection & cash; Resolve | `SDMULTI` legacy |
| 5-6 | `finance/upload/hc_zis/commit.py:239,268` | `_commit_hc_item` (:131) | idem | `journal_date` = **tanggal transaksi payload** (`tanggal_transaksi`), bukan `now()` — konfirmasi AGENT-REPORT Q7; cek periode; Resolve | HC legacy |
| 7 | `finance/transaction/general/service.py:330` | `create_from_payload` (:126) | G: GL payload (tanpa validasi), B/C/D: `accountno` | cek periode `actual_date`; G: validasi detail GL; B: cash; C/D: collection/distribution; Resolve | `GT`/`10` |
| 8-9 | `finance/transaction/fund_distribution/service.py:170,204` | `create_fund_distribution` (:69) | `item.account_no` / `payment_coa` | cek periode; distribution + cash; Resolve | penyaluran (`DD001`) + kaki amil |
| 10-11 | `finance/transaction/cash_advance_settlement/service.py:263,295` | `create_from_payload` (:127) | AR `accountno` / `COALESCE(accountinterface, accountno)` | cek periode; GL AR (port `CreateCAReturnTransactItem`, `Transaction.py:338`) + cash (`NULLIF`); Resolve | LPJ legacy |
| 12-13 | `finance/transaction/_shared/commit.py:346,382` | `_commit_item` (:220) | `productaccount.accountno` / `cashaccount.accountno` | cek periode per item (`transactiondate`, tanpa fallback `now` → item ditolak); GL collection(fund_entity) & cash; Resolve | `SDMULTI` |
| 14-15 | `finance/transaction/fund_collection/service.py:172,207` | `create_fund_collection` (:75) | `item.account_no` / `payment_coa` | cek periode; collection + cash; Resolve | penghimpunan (`SD001`) + kaki amil `C10` |
| 16-17 | `finance/transaction/inter_account_transfer/service.py:270,302` | `create_from_payload` (:146) | `COALESCE(accountinterface, accountno)` | cek periode; cash GL (`NULLIF`); Resolve | `TI` |
| 18 | `finance/transaction/amil_expense/service.py:264` | `_journal_item` (:260) | GL / `gl_code` bisa `''` | cek periode; tolak `''`; Resolve | amil |
| 19 | `finance/transaction/amil_income/service.py:257` | `_journal_item` (:253) | idem | idem | amil |
| 20 | `finance/transaction/receivable/posting.py:308` | `_insert_journal_item` (:293) | GL (fallback `110201` / `accountno`) | cek periode `batch_date`; tolak fallback `accountno`; Resolve | `EAR/PEAR` |
| 21 | `generalaffair/assets/gl_posting.py:267` | `post_depreciation_gl` (:44) | GL + `accountinstance_id` | ganti `validate_accounting_period` (:10) dengan `assert_posting_date_open`; isi periode dari `tx_date`; `get_account_instances` (`assets/repo.py:859`) → `resolve_lines` | `GT` (sudah benar) |

Jalur hapus/ubah jurnal — **cek periode atas tanggal jurnal yang dihapus/dipindah** (dan tanggal baru):
`finance/inquiry/transaction_history/delete.py:105-108` (`_delete_locked` :27), `finance/upload/zis_multi_bank/commit.py:623-635`
(`delete_from_payload` :476), `finance/upload/hc_zis/commit.py:446-448` (`delete_from_payload` :401),
`finance/upload/hc_zis/commit.py:490` (`update_date_from_payload` :459; juga isi `periode_code`),
`finance/transaction/receivable/posting.py:194-197` (`cancel_receivable` :148).

Pesan untuk user di jalur dispatcher otorisasi: exception dari guard menjadi `dispatch_error` (submission kembali PENDING) — pesan
sudah ramah. Di jalur upload batch (`approve_batch_background`) → batch `'F'` + pesan.

### Backfill (P1-b) — `infra/db/migrations/transaction/017_backfill_journalitem_accountinstance.sql`
Idempoten, dijalankan manual oleh operator (bukan oleh builder) setelah kode P1 rilis. Struktur file:
1. **Bagian A — DRY RUN (SELECT saja)**, dijalankan dulu; hasil dilampirkan ke PR/tiket:
   - A1 baris `accountinstance_id IS NULL OR nilai_kurs IS NULL` per kategori:
     `GL_OK` (fl_account akun detail & instance ada), `CASH` (fl_account = `cashaccount.accountno`, interface terisi),
     `COLLECTION` (fl_account = productaccount, `accounttransactionitem.accounttitype='D'` via `source_key_id`, fund entity diketahui, glinterface ada),
     `UNRESOLVED` (sisanya).
   - A2 `min(journal_date)` baris terdampak vs `last_closed_date` → bila ada yang ≤ hari tutup, laporkan: dailybalance hari-hari itu
     **tidak memuat** jurnal ini → butuh **BackDate ke min(journal_date)** lalu Tutup Buku ulang (keputusan user, bukan otomatis).
2. **Bagian B — UPDATE** per kategori dalam `BEGIN … COMMIT`, masing-masing `WHERE accountinstance_id IS NULL` (rerun aman):
   `GL_OK`: set `accountinstance_id`; `CASH`/`COLLECTION`: `subaccountcode = COALESCE(subaccountcode, fl_account)`, `fl_account = GL`,
   set `accountinstance_id`; semua: `nilai_kurs = COALESCE(nilai_kurs, 1)` bila `valuta_code='IDR'`, `kode_kurs = COALESCE(kode_kurs,'BOOKING')`.
   `UNRESOLVED` **tidak** diubah — daftar `(fl_journal, journalitem_no)` diekspor untuk koreksi manual; precheck Tutup Buku tetap menolak.
3. **Bagian C — VERIFIKASI**: hitung ulang A1 (harus 0 untuk kategori yang diperbaiki) + cek `ITEM_INSTANCE_MISMATCH` = 0.

**Dev saat ini: 0 baris terdampak** (`accountinstance_id IS NULL` = 0, `nilai_kurs IS NULL` = 0; semua jurnal 2026 berasal dari legacy).
Produksi: belum diketahui → dry-run wajib (AGENT-REPORT Q1).

---

## Prasyarat P3 — report-api anti hitung ganda

File `apps_zakat/report-api/app/modules/finance/reports/service.py`.

Definisi: `L` = `last_closed_date` = `(SELECT CAST(datevalue AS DATE) FROM transaction.accountingday WHERE periode_status='A') − 1`;
bila tidak ada hari aktif → `max(dailybalance.datevalue)`. Helper `async def _last_closed_date() -> date` + fungsi murni
`_split_range(begin, end, L)` (mudah di-unit-test). Saldo pada tanggal X:
`saldo(X) = balancecumulative dailybalance terakhir ≤ min(X, L)  +  Δjurnal(L+1 .. X)` (Δ = langsung + cermin CPA, rumus existing
`_tb_per_instance_sql` journ CTE). dailybalance **tidak pernah** dibaca untuk tanggal > L; jurnal **tidak pernah** dibaca untuk tanggal ≤ L.

| Fungsi | Sekarang | Ubah ke |
|---|---|---|
| `trial_balance` (:599) + `_tb_per_instance_sql` (:514) | `with_journal = end >= today`; mutasi dailybalance `[begin,end]` + jurnal `[begin,end]` → **hitung ganda** untuk hari ≤ L; opening dari dailybalance saja (salah bila `begin−1 > L`) | opening = `DB_cum(min(begin−1,L)) + Δj(L+1..begin−1)`; debit/kredit = `DB_mut[begin, min(end,L)] + J[max(begin,L+1), end]`; closing = `DB_cum(min(end,L)) + Δj(L+1..end)`. Satu CTE jurnal `(L, end]` dengan `SUM(CASE WHEN tgl < begin …)`. `with_journal = end > L`. Respons tambah `last_closed_date`. Parameter `today` tidak lagi menentukan. |
| `balance_sheet` (:719) / `_neraca_balance_cte` (:695) | dailybalance ≤ tanggal saja → Neraca 2026 basi | per instance: `DB_cum(min(t,L)) + Δj(L+1..t)` lalu rollup hierarki; sama untuk kolom `prev` |
| `_balancesum_balance` (:829) — Arus Kas (:865, AK_BAL) & Perubahan Dana (:1120, PD_BAL) | dailybalance `_ekuiv` ≤ at | `+ Δj_ekuiv(L+1..at)` (× `nilai_kurs`) termasuk cermin CPA |
| `_gl_opening` (:961) — Buku Besar | dailybalance `< begin` | `+ Δj_ekuiv(L+1..begin−1)` |
| `_balancesum_mutations` (:798), `fund_changes_detail`, `v_general_ledger` | baca jurnal langsung | tidak berubah (tidak bergantung dailybalance) — tetapi baru benar setelah P1 (fl_account GL + nilai_kurs) |

Tes (pytest report-api): fungsi murni `_split_range` (begin/end sebelum, melintasi, sesudah L; L = None) + tes SQL dengan fixture mock
`fetch_all_dwh` memastikan parameter tanggal yang dikirim. Verifikasi manual dev: TB 2025-12-01..2025-12-31 sebelum vs sesudah
perubahan harus identik (seluruhnya ≤ L); TB 2026-01-01..2026-11-30 sesudah = jurnal saja.

---

## Saklar `ACCOUNTING_CLOSE_ENABLED`

- `apps_zakat/api-python/app/shared/config.py`: `accounting_close_enabled: bool = False` (env `ACCOUNTING_CLOSE_ENABLED`); opsional
  `accounting_period_check_enabled: bool = True` (env `ACCOUNTING_PERIOD_CHECK_ENABLED`, lihat Q2).
- `infra/docker-compose.zakat.yml` service `api-python` → `ACCOUNTING_CLOSE_ENABLED: ${ACCOUNTING_CLOSE_ENABLED_ZAKAT:-false}`.
  Dev host: tambah `ACCOUNTING_CLOSE_ENABLED_ZAKAT=true` di `infra/.env` (dibaca compose; dev eksternal memakai override
  `docker-compose.zakat.easypanel.yml` yang mewarisi environment dasar — **jangan** menaruh nilai di override produksi).
  Catatan: dev eksternal berjalan `APP_ENV=production`, jadi saklar **tidak boleh** diturunkan dari `APP_ENV`.
- Produksi (EasyPanel, `infra/EASYPANEL_ZAKAT_DEPLOY.md`): tidak di-set → `false`. Tambah catatan di dokumen deploy.
- Titik pemeriksaan: guard submit (V0/B0), dispatcher (awal + setiap chunk S0), endpoint `status.enabled`. Endpoint `status`,
  `precheck`, `pending` tetap jalan.
- Wakaf: di luar cakupan (portal wakaf tidak punya modul ini).

---

## Menu Key & RBAC

| Key | Label | group_label | route_path | Aksi → Role | sort_order |
|---|---|---|---|---|---|
| `finance.closing` | Tutup Buku | Transaksi | `/finance/closing` | view → SPVACC, ADM | 1171 |
| `finance.closing.close_day` | Ajukan Tutup Buku | Transaksi | NULL | view, edit → SPVACC | 1172 |
| `finance.closing.backdate` | Ajukan BackDate | Transaksi | NULL | view, edit → SPVACC | 1173 |
| `finance.approval.closing` | Otorisasi Tutup Buku & BackDate | Keuangan / Otorisasi | NULL | view, edit, detail → ADM | 1174 |

(sort_order 1171–1174: `max=1170` diverifikasi 2026-12-09; cek ulang sebelum apply.)

Matriks:

| Aksi | SPVACC | ADM | Lain (ACC/KEU/SPVKEU/…) |
|---|---|---|---|
| Lihat halaman/status/precheck | ✓ | ✓ | ✗ (MENU_DENIED) |
| Ajukan Tutup Buku / BackDate | ✓ (+ all/001) | ✗ | ✗ |
| Approve/Tolak di Otorisasi | ✗ (masuk `deny_entity_type` karena tidak memegang `finance.approval.closing`) | ✓ (≠ maker) | ✗ |

Catatan: user yang memegang **ADM dan SPVACC** (dev: ADM, ARIS) bisa menjadi maker dan approver pengajuan orang lain; guard
approver ≠ maker (`service.py:220-221`) mencegah menyetujui pengajuan sendiri. SPVACC `QUDRAT` (cabang 002, akses tunggal) ditolak `BRANCH_DENIED`.

## Payload & Registry Otorisasi

| entity_type | payload kanonik (setelah guard) | dispatcher | result_entity_id |
|---|---|---|---|
| `accounting_close_day` | `{"action":"close_day","process_date":"2026-01-31","expected_active_date":"2026-01-01","notes":"…","run_token":"<uuid4>","summary":{"from_date":"2026-01-01","last_closed_date":"2025-12-31","day_count":31,"chunk_count":1,"next_active_date":"2026-02-01"}}` | `closing.authorization:dispatch_close_day` | `accounting_close_run.id` |
| `accounting_backdate` | `{"action":"backdate","process_date":"2026-01-15","expected_active_date":"2026-02-01","reason":"…","run_token":"<uuid4>","summary":{"last_closed_date":"2026-01-31","snapshot_date":"2026-01-14","dailybalance_rows_deleted":<n>,"days_reopened":<n>}}` (angka ilustratif) | `closing.authorization:dispatch_backdate` | `accounting_close_run.id` |

- Guard **membuang semua kunci asing** dan menstempel `run_token`/`summary` (BFF tidak boleh mengirimnya; pola `canonical_year_payload`).
- Registrasi api-python (`finance/monitoring/authorization/service.py`): `_register_defaults()` dua `register_dispatcher`; `_HOLD_GUARD_PROVIDERS`
  dua baris → `HOLD_GUARDED_ENTITIES` (tidak pernah bypass limit); **tidak** ditambah ke `ENTITY_TRANSACTION_CODE`.
- Seed `otorisasi.entity_config` (mziss_laz_dev): `('accounting_close_day','keuangan',1,'Tutup Buku','finance.monitoring.authorization')`,
  `('accounting_backdate','keuangan',1,'BackDate (Buka Ulang Buku)','finance.monitoring.authorization')`.
- Hold guard bersama: `_hold_exists` atas **kedua** entity sekaligus + `pg_advisory_xact_lock(hashtext('acc_close:submit'))`.

## Keamanan

- **Menu key & aksi**: `finance.closing` (view), `.close_day`/`.backdate` (`edit`), approver `finance.approval.closing` (`edit`).
  BFF `require_menu` + api-python dipanggil hanya lewat internal token (S7) dan hanya via save-and-submit.
- **Scope cabang**: data global; baca tanpa branch scope (sama dengan Periode Akuntansi); submit hanya `branch_access='all'` /
  `primary_branch='001'` (`_GLOBAL_ONLY_ENTITIES`) di route dedicated + jalur generik; `branch_code` tidak diterima dari body.
- **Maker-checker**: selalu PENDING (hold-guarded, tanpa extractor limit); approver ≠ maker; approver hanya ADM (`_ENTITY_APPROVER_MENU`);
  dispatcher memvalidasi ulang semua aturan (tidak mempercayai payload) + `expected_active_date` + saklar.
- **Idempotensi / posting ganda**: klaim `claim_dispatch` existing (S14) + `run_token` UNIQUE + guard `DAILYBALANCE_EXISTS`/S0c +
  advisory lock `K` + chunk atomik; approve ulang = resume, bukan ulang dari awal.
- **Identitas pelaku**: `submitted_by` & approver dari otorisasi (session BFF → `require_actor`), disalin ke `accounting_close_run`.
- **PII / ekspor**: precheck hanya id/nomor/tanggal/kode transaksi (tanpa nama donor, nominal). `notes`/`reason` hanya tampil di detail
  submission & riwayat run untuk pemegang menu; audit BFF tanpa teks bebas.
- **Kebijakan menyimpang dari default** (perlu ADR — lihat plan Layer 0): (1) saklar env produksi `false`; (2) cek periode di semua
  posting tidak digating saklar; (3) tidak membuat accountinstance otomatis; (4) B7 hari kerja (deviasi legacy).
- **Log**: jangan log payload/saldo; log hanya `run.id`, rentang, jumlah baris, durasi.

## Daftar File per Layer

| Layer | File |
|---|---|
| DB | `infra/db/migrations/transaction/015_accounting_close_run.sql` (baru), `016_accounting_close_indexes.sql` (baru, opsional), `017_backfill_journalitem_accountinstance.sql` (baru) |
| api-python P1 | `app/shared/accounting/{__init__,close_lock,period_guard,account_instance}.py` (baru); 13 file posting + 5 jalur hapus/ubah (tabel P1); `generalaffair/assets/{gl_posting,service,repo}.py`; `tests/test_shared_accounting_*.py` (baru) |
| api-python P2 | `app/modules/finance/closing/{__init__,router,service,precheck,authorization,schema}.py` (baru); `app/main.py` (include router); `app/shared/config.py` (saklar); `finance/monitoring/authorization/service.py` (registry + hold guard); `finance/master/accounting_period/authorization.py` (dispatcher `accounting_day_update` ambil `acquire_posting_lock` shared); `tests/test_closing_*.py` (baru) |
| report-api P3 | `app/modules/finance/reports/service.py`; `tests/test_closing_aware_balances.py` (baru) |
| BFF P4 | `app/modules/finance/closing.py` (baru); `app/main.py`; `app/modules/finance/monitoring.py` |
| Seed P4 | `infra/db/migrations/seed/seed-menu-closing.sql` (isf_auth_zakat_dev), `seed-entity-config-closing.sql` (mziss_laz_dev) |
| UI P5 | `src/modules/finance/views/closing/{ClosingView,CloseDayModal,BackdateModal}.vue` (baru); `routes.ts`; `menu.ts` (grup Transaksi); `shared/constants/menu-keys.ts`; `types/authorization.ts` (`ENTITY_APPROVER_MENU`); `components/authorization/payload/{ClosingPayload.vue,index.ts}`; `views/monitoring/{AuthorizationView,SubmissionHistoryView}.vue` (label filter + ringkasan) |
| Infra | `infra/docker-compose.zakat.yml` (env), `infra/EASYPANEL_ZAKAT_DEPLOY.md` (catatan saklar) |
| Test | `testing/api-e2e/e2e-closing.sh` |

## UI (ringkas — detail di plan Layer 5)

Halaman `ClosingView.vue` (route `finance-closing`, `meta.menu_key: MENU_KEYS…closing`): kartu status (hari aktif, tanggal tutup terakhir
`dmy()`, daily balance terakhir, Alert kuning bila `enabled=false`: "Tutup Buku dinonaktifkan di lingkungan ini…"); dua tombol
"Tutup Buku" / "BackDate" (v-if menu sub-key; disabled bila `!enabled` atau ada pending); panel pengajuan pending (badge Menunggu/Diproses +
progres `chunks_done/chunks_total`, auto-refresh 5 dtk selama PROCESSING); tabel riwayat run (pagination di atas bila > 25).
Modal Tutup Buku: `DateField` process_date (default hari aktif, maks `max_process_date`), tombol "Periksa" → daftar isu (Alert merah per
isu + sampel), textarea catatan, "Ajukan" aktif hanya bila precheck `ok`. Modal BackDate: `DateField` (maks `last_closed_date`),
textarea alasan wajib, peringatan "Daily balance mulai {tgl} akan dihapus dan buku dibuka kembali". Tidak auto-load precheck.
Renderer `ClosingPayload.vue`: aksi, tanggal (`dmy`), ringkasan, catatan/alasan.

## Risiko & Mitigasi

| Risiko | Mitigasi |
|---|---|
| Legacy produksi & isf-app sama-sama menulis dailybalance | Saklar U2 `false` di produksi; cutover = matikan menu legacy TR0037 + set `true` (runbook di plan) |
| Saldo hilang (jurnal tanpa instance / fl_account non-GL / jam ≠ 00:00) | P1 + backfill + precheck `ITEM_*`, `JOURNAL_OFF_CALENDAR` (error keras) |
| Hitung ganda TB | P3 rilis **bersamaan/sebelum** P2 di lingkungan mana pun yang `enabled=true` |
| Posting ke hari yang baru ditutup (race) | kunci `K` exclusive/shared + cek periode di transaksi posting |
| Approve basi / dobel | `expected_active_date`, hold bersama, `claim_dispatch`, `run_token` UNIQUE, guard S0c |
| Proses lama (≈ 11 bulan dev) & sweeper | chunk bulanan (~150 ms query agregat), `timeout=600`, heartbeat `updated_at` per chunk |
| Crash server di tengah | chunk atomik; sweeper → `PERLU_CEK_MANUAL`; runbook: periksa `accounting_close_run` → `UPDATE otorisasi.submission SET dispatch_started_at=NULL` (langkah (b) CLAUDE.md) selalu aman untuk entity ini karena resume rule; approve ulang |
| Pemetaan GL salah di P1 → saldo salah | Parity test per kode transaksi (jurnal baru vs legacy untuk transaksi setara) sebelum `enabled=true` |
| Cek periode mengubah perilaku produksi (posting backdated ditolak) | Komunikasi ke user + saklar darurat Q2; pesan jelas |
| Precheck selalu gagal karena data lama (62 transaksi tanpa jurnal, `uang_muka` tanpa jurnal) | Laporan daftar sampel; keputusan user: perbaiki / `flag_omit_journal='T'` (Q3); perbaiki `uang_muka` (tiket terpisah) |
| BackDate menghapus banyak dailybalance | ringkasan `dailybalance_rows_deleted` di payload untuk approver; alasan wajib; run tercatat |

## Cara Uji di Dev

Data dev (2026-12-09): hari aktif `2026-01-01`, dailybalance s.d. `2025-12-31`, 62 transaksi 2026 tanpa jurnal (2 di `2026-01-01`),
1 submission `ga_asset_depreciation` PENDING bertanggal mulai `2026-01-15`, batch upload semua `A`, 0 journalitem NULL.

1. Unit/pytest per paket (lihat plan). Fixture DB **tidak** ke `mziss_laz_dev` untuk tes yang menulis; tes integrasi SQL baca saja.
2. `GET /precheck?process_date=2026-01-01` → `ok=false`, isu `TXN_WITHOUT_JOURNAL` (2: id 1818416, 1818417). Ini perilaku benar (parity).
3. Agar tutup buku 1 hari bisa diuji: keputusan user — tandai 2 transaksi GT tsb `flag_omit_journal='T'` di dev **atau** pilih untuk
   E2E destruktif hanya bila precheck `ok` (script melewati dengan peringatan bila tidak).
4. E2E `testing/api-e2e/e2e-closing.sh` (non-destruktif default: submit → tolak; `E2E_ALLOW_CLOSE=1`: tutup `2026-01-01` → cek hari aktif `2026-01-02`
   & dailybalance `2026-01-01` ada → BackDate ke `2026-01-01` → cek pulih: hari aktif `2026-01-01`, `max(dailybalance)=2025-12-31`,
   `accountinstance.balance` = kumulatif 2025-12-31).
5. Parity numerik (manual, SELECT): setelah tutup 1 hari, bandingkan `dailybalance` 2026-01-01 dengan hasil query legacy murni
   (`CloseDay.py:190-226` dijalankan sebagai SELECT tanpa INSERT) — harus identik per `(accountinstance_id)`.
6. TB/Neraca dev sebelum/sesudah P3 (lihat §P3).

## Catatan Implementasi

- `journal_date` tipe `timestamp`; selalu bind `datetime(Y,M,D)`; jangan `::date` di kolom ber-index nanti — gunakan rentang `>= start AND < end+1`.
- `SetActiveDay` meng-UPDATE seluruh riwayat `accountingday` (~6 rb baris) tiap chunk — wajar; jangan optimasi yang mengubah hasil.
- `seq_dailybalance` ada di schema `transaction` (`nextval('transaction.seq_dailybalance')`).
- Dispatcher signature tetap `(payload, user_id, branch_code)` (tidak mengubah core otorisasi); submission id dicari via `run_token`.
- Jangan ubah `updated_at`/`status` submission selain heartbeat `updated_at` saat PROCESSING.
- Hari libur dilompati `SetActiveDay` tanpa dailybalance (parity); precheck `JOURNAL_ON_SKIPPED_HOLIDAY` melindungi.
- Kode legacy BackDate menulis `dateSnapshot!r` sebagai literal string — port memakai parameter bind.

## Catatan Operasional (dari security review 2026-12-10)
- **Gagal di tengah (N1)**: submission kembali `PENDING`, tetapi ADM yang sama tidak bisa menyetujui ulang (guard "sudah menyetujui"). Jalan: ADM lain menyetujui, atau tolak → SPVACC ajukan ulang (run baru melanjutkan dari hari aktif saat itu; chunk yang sudah selesai tetap valid).
- **Saklar darurat (N4)**: `ACCOUNTING_PERIOD_CHECK_ENABLED=false` otomatis menonaktifkan Tutup Buku/BackDate (`service.is_enabled`).
- **Sweeper `PERLU_CEK_MANUAL` (N6)**: satu chunk > 15 menit bisa ditandai cek manual walau masih berjalan. Sebelum membuka klaim (`dispatch_started_at=NULL`), pastikan tidak ada proses api-python yang masih menjalankan chunk (lihat `accounting_close_run.heartbeat_at` / log).
- **Entity posting baru (N7)**: daftarkan ekstraktor tanggalnya di `finance/closing/precheck.py` `POSTING_ENTITY_DATE`, agar pengajuan tertunda memblokir Tutup Buku.
- **BackDate tanpa batas bawah (N3)**: approver wajib membaca ringkasan `dailybalance_rows_deleted` sebelum menyetujui.
