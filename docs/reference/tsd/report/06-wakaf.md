# Katalog SQL Laporan & Dashboard — Grup 06: Portal Wakaf (report-api finance)

| Item | Nilai |
|---|---|
| Dokumen | Katalog SQL read-only laporan & dashboard · portal **Wakaf** (`mziss_wakaf`) · grup `wakaf` |
| Versi / tanggal | 1.0 / 2026-12-21 |
| Sumber kode | Branch `dev` per tanggal dokumen. Setiap SQL disalin dari kode dan diberi rujukan `file:baris`. Path relatif ke `apps_wakaf/` kecuali disebut lain |
| Layanan | web-vue wakaf `:5174` → bff-api wakaf `:7001` → report-api wakaf (`apps_wakaf/report-api`, `:8011`) → `mziss_wakaf` (skema `transaction`, `program`, `enterprise` + `dwh`) |
| Laporan (5, mirror zakat) | Jurnal Harian · List Transaksi Umum · Transaksi Kas/Bank Harian · Rekapitulasi Kas/Bank · Monitoring Saldo Bulanan — `report-api/app/modules/finance/reports/{router,service,export}.py` |
| Dashboard (mirror zakat) | Keuangan, Penyaluran, Konsolidasi — `report-api/app/modules/finance/dashboard/{router,service}.py`. **Tidak ada** dashboard penghimpunan/penyaluran-kanban di wakaf (lihat [#dashboard-tidak-ada](#dashboard-tidak-ada)) |
| Padanan zakat | Laporan: [01-finance-accounting-cash.md](01-finance-accounting-cash.md) (anchor = slug endpoint, mis. [`#journal-daily`](01-finance-accounting-cash.md#journal-daily), lookup [`#lookup-bersama`](01-finance-accounting-cash.md#lookup-bersama)). Dashboard: [05-dashboard.md](05-dashboard.md) |

> Dokumen ini **tidak untuk dieksekusi**. SQL disalin dari kode (bind `$n` asyncpg). Bagian dinamis ditulis dalam **bentuk akhir** beserta kondisi tiap fragmen. ⚠ = perlu verifikasi ke DB/skema/data.
> Konvensi pembaca: [`finance/README.md`](../finance/README.md#cara-membaca). Rujukan `service.py:baris` tanpa awalan = `report-api/app/modules/finance/reports/service.py` (wakaf).

## Daftar isi

| Laporan / dashboard | Anchor | Menu key | Endpoint report-api | View / tabel utama |
|---|---|---|---|---|
| **Jurnal Harian** | [#journal-daily](#journal-daily) | `finance.reports.daily_journal` | `GET /api/finance/report/journal-daily` (+ `/export.xlsx`) — `router.py:57,71` | `dwh.v_journal_daily` |
| **List Transaksi Umum** | [#general-transaction](#general-transaction) | `finance.reports.general_transaction` | `GET …/general-transaction` (+ export) — `router.py:116,130` | `dwh.v_general_transaction` |
| **Transaksi Kas/Bank Harian** | [#cash-mutation](#cash-mutation) | `finance.reports.daily_cash` | `GET …/cash-mutation` (+ export), `…/cash-accounts` — `router.py:167,182,159` | `dwh.v_cash_mutation`, `transaction.cashaccountall` |
| **Rekapitulasi Kas/Bank** | [#cash-summary](#cash-summary) | `finance.reports.cash_summary` | `GET …/cash-summary` (+ export) — `router.py:213,225` | `dwh.v_cash_summary_src` |
| **Monitoring Saldo Bulanan** | [#cash-monthly](#cash-monthly) | `finance.reports.monthly_balance` | `GET …/cash-monthly` (+ export) — `router.py:247,258` | `dwh.v_cash_summary_src` |
| Lookup cabang & rekening (bersama) | [#lookup-wakaf](#lookup-wakaf) | menu laporan masing-masing | `GET …/branches`, `…/cash-accounts` — `router.py:45,159` | `enterprise.cabang`, `transaction.cashaccountall` |
| Dashboard · daftar cabang (**khusus wakaf**) | [#dashboard-branches](#dashboard-branches) | ∨ `dashboard.{overview,finance,distribution,consolidated}` | `GET /api/finance/dashboard/branches` — `dashboard/router.py:56` | `transaction.branch` |
| Dashboard · ringkasan dummy | [#summary](#summary) | `dashboard.overview` | `GET …/dashboard/summary` — `dashboard/router.py:45` | — |
| Dashboard Keuangan · KPI / Tren / Asnaf / Anggaran / Rekening | [#finance-kpis](#finance-kpis) | `dashboard.overview` ∨ `dashboard.finance` | `GET …/dashboard/finance/{kpis,trend,asnaf,budget,account}` — `dashboard/router.py:64-91` | `dwh.v_dashboard_*`, `transaction.cashaccountall`, `transaction.transaction` |
| Dashboard Penyaluran · KPI / Anggaran / Memo | [#fund-distribution-kpis](#fund-distribution-kpis) | `dashboard.distribution` | `GET …/dashboard/fund-distribution/{kpis,budget,memo}` — `dashboard/router.py:96-109` | `dwh.v_dashboard_*`, `program.realizationmemo` |
| Dashboard Konsolidasi | [#consolidated](#consolidated) | `dashboard.consolidated` + `branch_access='all'` | `finance/*` tanpa `branch`, `GET …/dashboard/consolidated/by-branch` — `dashboard/router.py:116` | idem + `transaction.branch` |

## Fakta umum wakaf

| Fakta | Nilai | Sumber |
|---|---|---|
| Pool & skema | Laporan memakai pool **DWH** (`fetch_all_dwh`/`ping_dwh`) — DSN dari env `DWH_DATABASE_URL` (docstring `shared/db.py`: DWH dapat dipindah ke warehouse sendiri); query laporan membaca `dwh.*`, `transaction.*` dan `enterprise.cabang` lewat pool ini, jadi DB yang ditunjuk harus memuat ketiga skema (⚠ nilai DSN aktual tidak diperiksa). Dashboard memakai pool **bisnis** (`fetch_all`) | `service.py:13`, `dashboard/service.py:23`, `report-api/app/shared/db.py` |
| Registrasi router | `app.include_router(dashboard_router, prefix="/api")`, `report_router` idem; prefix laporan `/finance/report`, prefix dashboard `/finance/dashboard` | `report-api/app/main.py:54-55`, `reports/router.py:34`, `dashboard/router.py:31` |
| Auth antar-layanan | report-api dilindungi `X-Internal-Token` (`install_internal_auth`, `main.py:38`); BFF memakai `get_report_api` / `stream_report_export` (tidak ada akses browser langsung) | `report-api/app/main.py:38`, `bff-api/app/services/proxy.py:66-93` |
| Auto-load FE | **Laporan: tidak auto-load.** `onMounted` hanya memuat opsi cabang (dan daftar rekening pada kas harian); data diambil saat klik **Tampilkan**; tombol export mengunduh blob via `api.downloadBlob`. **Dashboard: auto-load** per widget | `ReportDailyJournalView.vue:134-136`, `ReportGeneralTransactionView.vue:138-140`, `ReportCashDailyView.vue:142-145`, `ReportCashSummaryView.vue:99-101`, `ReportCashMonthlyView.vue:76-78` (path `apps_wakaf/web-vue/src/modules/finance/views/reports/`) |
| Batas export | `CAP = 50_000` baris (`service.py:16`); export mendahului dengan query `count` dan menolak `422 REPORT_TOO_LARGE` bila `total > CAP` (jurnal & transaksi umum & kas harian; **rekap dan saldo bulanan tidak ada cek CAP** karena sudah teragregasi) | `router.py:77-85,136-144,189-197` |
| Pembentukan tanggal | Param `begin`/`end` string ISO → `date.fromisoformat` (ValueError tidak ditangkap → 500 generik via `install_error_handling`); FE mengirim ISO `YYYY-MM-DD` | `service.py:26,108,240`, `report-api/app/main.py:39` |
| Default param | Pada report-api `begin`/`end` default **hari ini** bila kosong; BFF mewajibkan `begin`/`end` (`Query(...)`) | `router.py:59-60`, `bff-api/…/reports.py:67-68` |
| Header ekspor | `Content-Disposition: attachment; filename="<nama>-<YYYYmmdd-HHMMSS>.xlsx"` diset report-api; BFF meneruskan (default nama bila tak ada) | `router.py:100-105`, `bff-api/…/reports.py:97-100` |

---

# Bagian A — Laporan wakaf (mirror zakat)

## Alur BFF yang sama untuk kelima laporan

BFF wakaf `bff-api/app/modules/finance/reports.py` (prefix `/api/finance/report`) — kode identik dengan zakat untuk kelima laporan (hasil `diff`: zakat hanya menambah konstanta menu & route laporan lain; tidak ada perbedaan logika).

| Konstanta menu | Nilai | Baris |
|---|---|---|
| `_JOURNAL_MENU` | `finance.reports.daily_journal` | `reports.py:12` |
| `_GT_MENU` | `finance.reports.general_transaction` | `:13` |
| `_CASH_MENU` | `finance.reports.daily_cash` | `:14` |
| `_CASH_SUMMARY_MENU` | `finance.reports.cash_summary` | `:15` |
| `_CASH_MONTHLY_MENU` | `finance.reports.monthly_balance` | `:16` |

`require_menu(<menu>)` tanpa `action` → turunan metode HTTP: `GET` → aksi `view` (`bff-api/app/services/auth.py:354-366`).

**Scope cabang** — `_resolve_branch(request, branch)` (`reports.py:35-60`):

| Sesi | `branch` klien | Hasil |
|---|---|---|
| `all` | kosong / `ALL` | `None` (= seluruh cabang) |
| `all` | kode apa pun | kode itu (**tanpa regex** — nilai tetap hanya dipakai sebagai bind di report-api) |
| `single` | kosong / = `primary_branch` | `primary_branch` |
| `single` | kode lain | 403 `BRANCH_DENIED` ("Anda hanya boleh mengakses cabang sendiri") |
| `single` tanpa `primary_branch` | – | 403 `BRANCH_DENIED` |

Laporan kas (`cash-*`, `monthly`) **wajib satu cabang konkret**: bila hasil `None` → 400 `BRANCH_REQUIRED` ("Pilih satu cabang dulu") (`reports.py:182-186,205-209,230-233,263-264,282-283,311-312,329-330`). Jurnal Harian dan List Transaksi Umum boleh seluruh cabang bagi `all`.

**Lookup cabang** `GET …/<laporan>/branches` (`_branches_for_session`, `reports.py:28-32`): `scope = "all"` bila `branch_access='all'`, selain itu `primary_branch` (string kosong bila tak ada).

## Padanan zakat vs wakaf (berlaku untuk kelima laporan)

| Aspek | Zakat | Wakaf | Rujukan |
|---|---|---|---|
| SQL service (5 laporan) | `reports/service.py` | **identik** (diff `service.py`: hanya impor `timedelta/NamedTuple`, helper `_dmy`, dan laporan zakat-saja setelah baris 490) | zakat `service.py:32,116,378,448` ≙ wakaf `:23,107,369,439` (offset zakat = wakaf + 9 baris) |
| Router (5 laporan) | `reports/router.py` | identik; satu-satunya beda: `_period_label` | wakaf `router.py:53-54` vs zakat `router.py:92-99` (memakai `_dmy`, `:92`/`:97`) |
| Format tanggal di **xlsx** | `DD-MM-YYYY` (`_dmy` pada kolom tanggal & label periode) | **`YYYY-MM-DD`** (ISO apa adanya) | wakaf `export.py:49,126-127,198` & `router.py:53-54`; zakat `export.py:13-19,57,134-135,206` |
| Label periode export | `DD-MM-YYYY s/d DD-MM-YYYY` | `YYYY-MM-DD s/d YYYY-MM-DD` | idem |
| BFF | identik | identik | `bff-api/…/reports.py` |
| View DWH | `dwh.v_journal_daily`, `v_general_transaction`, `v_cash_mutation`, `v_cash_summary_src` | **file migrasi yang sama** (header: "business DB: mziss_laz + mziss_wakaf"); diterapkan manual ke kedua DB. ⚠ keberadaan view di `mziss_wakaf` tidak diverifikasi (commit mirror: `c75433b9`) | `infra/db/migrations/dwh/` |
| Isi data | COA/transaksi zakat | COA/transaksi wakaf (basis data berbeda) — bentuk SQL sama, hasil berbeda | – |
| Daftar cabang | `enterprise.cabang` | `enterprise.cabang` (sama) ⚠ verifikasi tabel & kolom `kode_cabang`, `nama_cabang`, `status_aktif` ada di `mziss_wakaf` | `service.py:89-102` |

> SQL di bawah **ditulis lengkap** dari kode wakaf. Untuk perbandingan dengan zakat gunakan tabel di atas; rujuk entri zakat di [01](01-finance-accounting-cash.md) untuk label blok.

---

<a id="journal-daily"></a>
## Jurnal Harian

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.daily_journal` (`web-vue/src/shared/constants/menu-keys.ts:10`) |
| Route FE + view | `/finance/reports/daily-journal` (`finance-reports-daily-journal`, `ReportDailyJournalView.vue`, `meta.title` "Laporan Jurnal Harian") — `modules/finance/routes.ts:80-84`; label sidebar "Jurnal Harian" (`menu.ts:59`) |
| Endpoint BFF | `GET /api/finance/report/journal-daily` (`reports.py:63-80`) — `require_menu(_JOURNAL_MENU)`; export `GET …/journal-daily/export.xlsx` (`:83-100`) via `stream_report_export`; opsi cabang `GET …/journal-daily/branches` (`:103-109`) |
| Scope cabang | `_resolve_branch` (lihat atas); seluruh cabang diizinkan bagi `all`; `branch` dikirim ke report-api hanya bila ≠ `None` |
| Endpoint report-api | `GET /api/finance/report/journal-daily` → `journal_daily` (`router.py:57-68`) → `journal_daily_page` (`service.py:54-74`); export → `journal_daily_export` (`router.py:71-105`) → `journal_daily_count` (`:34-39`) + `journal_daily_rows` (`:77-86`) + `build_journal_daily_xlsx` (`export.py:27`) |
| Filter → bind | `begin`→`$1::date`, `end`→`$2::date` (+1 hari, eksklusif), `branch`→`$3` (bila ada), `page` (≥1), `page_size` 1–200 (default 50) → `LIMIT`/`OFFSET` |
| Paginasi / urutan | Server-side `LIMIT/OFFSET`, `ORDER BY journal_date, journal_no, transactionno, debit_ekuiv DESC`; FE default `pageSize=25` (`ReportDailyJournalView.vue:54`); respons memuat `total`, `capped`, `page`, `page_size` |
| Auto-load | Tidak — tombol **Tampilkan** |

**Fragmen WHERE** `_journal_where` (`service.py:23-31`), bentuk akhir:

```sql
-- JD.W  $1 = begin (date), $2 = end (date), [$3 = branch]
journal_date >= $1::date AND journal_date < ($2::date + INTERVAL '1 day')  [ AND branch_code = $3 ]
```

**SQL berurutan — tampilan (`page`)**:

```sql
-- JD.1 (service.py:36-38) total baris (setelah SELECT 1 / ping_dwh)
SELECT count(*) AS n FROM dwh.v_journal_daily WHERE <JD.W>
```

```sql
-- JD.2 (service.py:63-67) halaman data   bind = <JD.W args…>, page_size, offset
--   (nomor LIMIT/OFFSET = jumlah arg WHERE + 1 dan + 2: $3,$4 tanpa cabang; $4,$5 dengan cabang)
SELECT
    to_char(journal_date, 'YYYY-MM-DD') AS journal_date,
    journal_no, transactionno, account_branch_code,
    account_code, account_name, subaccountcode, subaccountname, description,
    COALESCE(debit_ekuiv, 0)::float8  AS debit_ekuiv,
    COALESCE(credit_ekuiv, 0)::float8 AS credit_ekuiv,
    inputer
FROM dwh.v_journal_daily WHERE <JD.W>
ORDER BY journal_date, journal_no, transactionno, debit_ekuiv DESC
LIMIT $n+1 OFFSET $n+2
```

**SQL berurutan — export xlsx** (`router.py:77-99`): `JD.1` (via `journal_daily_count`; bila `total > 50000` → 422 `REPORT_TOO_LARGE`) → `JD.3` → bila `branch` terisi, label cabang: `BR.2` (`list_branches(branch)`, `router.py:93`, lihat [#lookup-wakaf](#lookup-wakaf)):

```sql
-- JD.3 (service.py:82-85) seluruh baris untuk export (kolom & urutan sama dengan JD.2), CAP = 50000
SELECT <kolom JD.2> FROM dwh.v_journal_daily WHERE <JD.W>
ORDER BY journal_date, journal_no, transactionno, debit_ekuiv DESC LIMIT 50000
```

**View DWH**: [`dwh.v_journal_daily`](#view-v_journal_daily).

**Tabel sumber**: `transaction.account`, `transaction.journal`, `transaction.journalitem`, `transaction.transaction` (LEFT JOIN via `journalblockid`).

**Catatan review**
- Perbedaan dengan zakat: **hanya** format tanggal xlsx (wakaf ISO, zakat `DD-MM-YYYY`) — SQL identik.
- Cabang: `branch_code` = cabang **header jurnal** (`journal.branch_code`), sedangkan `account_branch_code` (cabang item) ikut ditampilkan; user single-branch hanya melihat jurnal dengan header cabangnya, meski item bisa milik cabang lain. ⚠ konfirmasi kebijakan.
- Tidak ada filter `authstatus`/status posting: semua jurnal pada `transaction.journal` tampil.
- Paginasi `OFFSET` + `count(*)` pada setiap halaman memindai ulang seluruh rentang; tidak ada indeks yang dirujuk kode. ⚠ ukur untuk rentang panjang (jurnal besar). `ORDER BY journal_date` memakai **alias teks** `to_char(...)` (urutan ISO tetap kronologis) sehingga tidak memakai indeks kolom asli.
- Debit/kredit = `amount × nilai_kurs` (setara rupiah), `float8` (⚠ pembulatan float untuk total di FE/Excel).
- Tidak ada SQL yang dibangun dari input mentah: `branch`, `begin`, `end`, `page*` semuanya bind; hanya nomor `$n` yang disisipkan.

---

<a id="general-transaction"></a>
## List Transaksi Umum

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.general_transaction` (`menu-keys.ts:11`) |
| Route FE + view | `/finance/reports/general-transaction` (`finance-reports-general-transaction`, `ReportGeneralTransactionView.vue`) — `routes.ts:86-90`; sidebar "List Transaksi Umum" (`menu.ts:60`) |
| Endpoint BFF | `GET /api/finance/report/general-transaction` (`reports.py:122-139`, `require_menu(_GT_MENU)`); export (`:142-159`); opsi cabang `…/general-transaction/branches` (`:114-120`) |
| Scope cabang | `_resolve_branch` (seluruh cabang diizinkan bagi `all`) |
| Endpoint report-api | `GET …/general-transaction` (`router.py:116-127`) → `general_transaction_page` (`service.py:116-185`); export (`router.py:130-154`) → `general_transaction_item_count` (`service.py:210-215`) + `general_transaction_rows` (`:188-207`) + `build_general_transaction_xlsx` (`export.py:93`) |
| Filter → bind | `begin=$1`, `end=$2` (+1 hari), `branch=$3`; `page`, `page_size` 1–100 (default 25) |
| Paginasi / urutan | Paginasi **per transaksi (header)**, item di-group per transaksi; header `ORDER BY min(actualdate), transactionid`; FE `pageSize=25` (`ReportGeneralTransactionView.vue:60`) |
| Auto-load | Tidak — **Tampilkan** |

**Fragmen WHERE** `_gt_where` (`service.py:107-113`):

```sql
-- GT.W  $1 = begin (date), $2 = end (date), [$3 = branch]
actualdate >= $1::date AND actualdate < ($2::date + INTERVAL '1 day')  [ AND branch_code = $3 ]
```

**SQL berurutan — tampilan** (setelah `ping_dwh`):

```sql
-- GT.1 (service.py:124) jumlah transaksi (header) pada rentang
SELECT count(DISTINCT transactionid) AS n FROM dwh.v_general_transaction WHERE <GT.W>
```

```sql
-- GT.2 (service.py:128) jumlah baris item (dipakai flag `capped`)
SELECT count(*) AS n FROM dwh.v_general_transaction WHERE <GT.W>
```

```sql
-- GT.3 (service.py:135-145) header transaksi untuk satu halaman   bind = <GT.W args…>, page_size, offset
SELECT transactionid, transactionno,
       to_char(min(transactiondate), 'YYYY-MM-DD') AS transactiondate,
       to_char(min(actualdate), 'YYYY-MM-DD')      AS actualdate,
       min(header_description)                     AS description,
       min(inputer)                                AS inputer
FROM dwh.v_general_transaction WHERE <GT.W>
GROUP BY transactionid, transactionno
ORDER BY min(actualdate), transactionid
LIMIT $n+1 OFFSET $n+2
```

```sql
-- GT.4 (service.py:152-159) item untuk transaksi pada halaman (hanya bila ada header)   $1 = daftar transactionid
SELECT transactionid, refaccountno, refaccountname, mutationtype,
       COALESCE(amount, 0)::float8 AS amount, item_description,
       budget_code, budget_item_description
FROM dwh.v_general_transaction
WHERE transactionid = ANY($1::int[])
ORDER BY transactionid
```

**SQL berurutan — export xlsx**: `GT.5` (cek CAP; 422 bila > 50000) → `GT.6`:

```sql
-- GT.5 (service.py:212-214) = GT.2 (jumlah baris item)
SELECT count(*) AS n FROM dwh.v_general_transaction WHERE <GT.W>
```

```sql
-- GT.6 (service.py:194-205) baris item untuk export, CAP = 50000
SELECT transactionid, transactionno,
       to_char(transactiondate, 'YYYY-MM-DD') AS transactiondate,
       to_char(actualdate, 'YYYY-MM-DD')      AS actualdate,
       header_description, inputer,
       refaccountno, refaccountname, mutationtype,
       COALESCE(amount, 0)::float8 AS amount, item_description,
       budget_code, budget_item_description
FROM dwh.v_general_transaction WHERE <GT.W>
ORDER BY actualdate, transactionid
LIMIT 50000
```

Label cabang pada export: `_branch_label(branch)` → `BR.2` (`router.py:108-113,148`).

**View DWH**: [`dwh.v_general_transaction`](#view-v_general_transaction).

**Tabel sumber**: `transaction.transaction`, `transaction.transactionitem`, `transaction.budget`, `transaction.budgettransaction`, `transaction.budgetitem` (×2).

**Catatan review**
- Perbedaan dengan zakat: hanya format tanggal xlsx; SQL identik. Diskriminator **hardcode** `transactioncode = 'GT'` ada di view.
- ⚠ `LEFT JOIN` anggaran dapat **menggandakan** baris bila sebuah item punya > 1 `budgettransaction` (diakui komentar view); `item_total`/`capped` dan jumlah item ikut membengkak. Jumlah transaksi (`GT.1`) memakai `DISTINCT` sehingga tetap benar.
- Item per transaksi tidak diurutkan di dalam transaksi (`ORDER BY transactionid` saja; GT.4) — urutan baris item tidak deterministik. Export sudah berurut per `actualdate, transactionid` tetapi juga tanpa urutan item.
- `GT.4` memakai `ANY($1::int[])` — id dibatasi ≤ 100 per halaman (`page_size` max 100).
- Cabang = `transaction.branchcode` (header transaksi).
- Tidak ada filter `authstatus`.

---

<a id="cash-mutation"></a>
## Transaksi Kas/Bank Harian

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.daily_cash` (`menu-keys.ts:12`) |
| Route FE + view | `/finance/reports/daily-cash` (`finance-reports-daily-cash`, `ReportCashDailyView.vue`) — `routes.ts:92-96`; sidebar "Transaksi Kas/Bank Harian" (`menu.ts:56`) |
| Endpoint BFF | `GET /api/finance/report/cash-mutation` (`reports.py:191-215`); export `…/cash-mutation/export.xlsx` (`:218-238`); `GET …/cash-accounts` (`:173-188`); cabang `…/cash-mutation/branches` (`:164-170`) — semuanya `require_menu(_CASH_MENU)` |
| Scope cabang | `_resolve_branch` + **wajib satu cabang** (400 `BRANCH_REQUIRED`). Di report-api rekening harus milik cabang yang diminta (`_ACCOUNT_IN_BRANCH`, H5) — rekening cabang lain → semua hasil kosong |
| Endpoint report-api | `GET …/cash-mutation` (`router.py:167-179`) → `cash_mutation_page` (`service.py:285-323`); export (`router.py:182-208`) → `cash_mutation_item_count` (`:349-354`) + `cash_mutation_export` (`:326-346`) + `cash_account_label` (`:357-364`) + `build_cash_mutation_xlsx` (`export.py:168`) |
| Filter → bind | `account=$1`, `branch=$2`, `begin=$3`, `end=$4`; `page`, `page_size` 1–200 (default 50) |
| Paginasi / urutan | `LIMIT/OFFSET`; `ORDER BY actualdate, transactionitemid`; saldo berjalan dihitung di Python (`_attach_running_balance`, `:278-282`) |
| Auto-load | Tidak; `onMounted` memuat cabang + daftar rekening (`:142-145`); ganti cabang memuat ulang rekening (`:140`) |

**Fragmen** (`service.py:234-247`, bentuk akhir):

```sql
-- CM.W  $1 = account, $2 = branch, $3 = begin (date), $4 = end (date)
account_no = $1
AND account_no IN (SELECT accountno FROM transaction.cashaccountall WHERE branchcode = $2)
AND actualdate >= $3::date AND actualdate < ($4::date + INTERVAL '1 day')

-- NET = CASE WHEN mutationtype = 'D' THEN amount ELSE -amount END     -- D = +, C = −
```

**SQL berurutan — tampilan** (`ping_dwh` → lalu):

```sql
-- CM.1 (service.py:251-255) saldo awal = seluruh mutasi sebelum `begin`   $1 = account, $2 = branch, $3 = begin
SELECT COALESCE(SUM(CASE WHEN mutationtype = 'D' THEN amount ELSE -amount END), 0)::float8 AS bal
FROM dwh.v_cash_mutation
WHERE account_no = $1
  AND account_no IN (SELECT accountno FROM transaction.cashaccountall WHERE branchcode = $2)
  AND actualdate < $3::date
```

```sql
-- CM.2 (service.py:267-274) total debit/kredit/jumlah baris pada rentang   bind = <CM.W args>
SELECT
  COALESCE(SUM(CASE WHEN mutationtype='D' THEN amount ELSE 0 END), 0)::float8 AS d,
  COALESCE(SUM(CASE WHEN mutationtype='C' THEN amount ELSE 0 END), 0)::float8 AS c,
  count(*) AS n
FROM dwh.v_cash_mutation WHERE <CM.W>
```

```sql
-- CM.3 (service.py:297-302) saldo kumulatif baris sebelum offset (untuk saldo berjalan halaman)   bind = <CM.W args>, $5 = offset
SELECT COALESCE(SUM(net), 0)::float8 AS s FROM (
  SELECT CASE WHEN mutationtype = 'D' THEN amount ELSE -amount END AS net FROM dwh.v_cash_mutation WHERE <CM.W>
  ORDER BY actualdate, transactionitemid LIMIT $5
) q
```

```sql
-- CM.4 (service.py:306-309) baris halaman   bind = <CM.W args>, $5 = page_size, $6 = offset
SELECT
    to_char(actualdate, 'YYYY-MM-DD') AS actualdate, transactionno, mutationtype,
    COALESCE(amount, 0)::float8 AS amount, reference_no, description, auth_status, inputer
FROM dwh.v_cash_mutation WHERE <CM.W>
ORDER BY actualdate, transactionitemid LIMIT $5 OFFSET $6
```

**SQL berurutan — export xlsx**: `CM.5` (cek CAP; 422 bila > 50000) → `CM.1` → `CM.2` (hasil `n` diabaikan) → `CM.6` → `CM.7`:

```sql
-- CM.5 (service.py:351-353) jumlah baris   bind = <CM.W args>
SELECT count(*) AS n FROM dwh.v_cash_mutation WHERE <CM.W>
```

```sql
-- CM.6 (service.py:334-337) baris export (kolom = CM.4), CAP = 50000   bind = <CM.W args>
SELECT <kolom CM.4> FROM dwh.v_cash_mutation WHERE <CM.W>
ORDER BY actualdate, transactionitemid LIMIT 50000
```

```sql
-- CM.7 (service.py:358-362) label rekening untuk judul file   $1 = account, $2 = branch
SELECT accountname FROM transaction.cashaccountall
WHERE accountno = $1 AND branchcode = $2
```

Daftar rekening untuk dropdown: `CA.1` di [#lookup-wakaf](#lookup-wakaf).

**View DWH**: [`dwh.v_cash_mutation`](#view-v_cash_mutation).

**Tabel sumber**: `transaction.accounttransactionitem`, `transactionitem`, `transaction`; `transaction.cashaccountall` (← `financialaccount` + `cashaccount`).

**Catatan review**
- Perbedaan dengan zakat: hanya format tanggal xlsx; SQL identik.
- **Scope cabang berlapis**: BFF memaksa cabang; report-api `_ACCOUNT_IN_BRANCH` mengikat `account` ke cabang → tidak ada IDOR rekening lintas cabang walau `account` dikirim klien.
- Tanda saldo: `mutationtype='D'` = penambah, `'C'` = pengurang (asumsi rekening kas = aktiva); saldo akhir = `begin_balance + total_debit − total_credit` (`:317`).
- ⚠ **Urutan tidak konsisten antar query bila `actualdate` berbagian waktu**: `CM.4` memakai output-alias `actualdate` = `to_char(...)` (hanya tanggal) sebagai kunci urut, sedangkan `CM.3` mengurutkan kolom asli (`actualdate` timestamp). Jika `actualdate` menyimpan jam (kolom `timestamp` pada tabel transaksi; ⚠ verifikasi), urutan baris dalam hari yang sama pada halaman (`CM.4`) dapat berbeda dari urutan yang dipakai menghitung saldo awal halaman (`CM.3`), sehingga saldo berjalan lintas halaman bisa meleset. Pada export (`CM.6`) saldo dihitung dari baris berurutan yang sama sehingga konsisten internal.
- `v_cash_mutation` tidak memfilter `authstatus`/valuta; `auth_status` ditampilkan sebagai kolom. Nominal `amount` (bukan ekuivalen) — rekening multivaluta bercampur bila ada (⚠ umumnya IDR).
- CM.3 membaca `offset` baris dengan `ORDER BY … LIMIT` tiap halaman: biaya naik seiring halaman.

---

<a id="cash-summary"></a>
## Rekapitulasi Kas/Bank

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.cash_summary` (`menu-keys.ts:13`) |
| Route FE + view | `/finance/reports/cash-summary` (`finance-reports-cash-summary`, `ReportCashSummaryView.vue`) — `routes.ts:98-102`; sidebar "Rekapitulasi Kas/Bank" (`menu.ts:57`) |
| Endpoint BFF | `GET /api/finance/report/cash-summary` (`reports.py:252-268`); export (`:271-287`); cabang (`:243-249`) — `require_menu(_CASH_SUMMARY_MENU)` |
| Scope cabang | `_resolve_branch` + wajib satu cabang (400 `BRANCH_REQUIRED`). report-api memfilter `branch_code = $1` pada view |
| Endpoint report-api | `GET …/cash-summary` (`router.py:213-222`) → `cash_summary` (`service.py:369-426`); export (`router.py:225-242`) → `cash_summary` (**query sama dijalankan ulang**) + `list_branches` + `build_cash_summary_xlsx` (`export.py:232`) |
| Filter → bind | `branch=$1`, `begin=$2`, `end=$3` |
| Paginasi / urutan | Tanpa paginasi (agregat per rekening); `ORDER BY currency_code, account_no`; dikelompokkan per valuta di Python, subtotal & grand total dihitung Python |
| Auto-load | Tidak — **Tampilkan** |

**SQL** (satu statement; setelah `ping_dwh`):

```sql
-- CS.1 (service.py:373-384) saldo awal, debit, kredit per rekening kas pada cabang
--   $1 = branch, $2 = begin (date), $3 = end (date)
SELECT account_no, account_name, currency_code,
  SUM(CASE WHEN mutationtype='D' AND actualdate >= $2::date THEN amount ELSE 0 END)::float8 AS debit,
  SUM(CASE WHEN mutationtype='C' AND actualdate >= $2::date THEN amount ELSE 0 END)::float8 AS credit,
  SUM(CASE WHEN actualdate < $2::date
           THEN (CASE WHEN mutationtype='D' THEN amount ELSE -amount END)
           ELSE 0 END)::float8 AS begin_balance
FROM dwh.v_cash_summary_src
WHERE branch_code = $1 AND actualdate < ($3::date + INTERVAL '1 day')
GROUP BY account_no, account_name, currency_code
ORDER BY currency_code, account_no
```

**Export xlsx**: **sama dengan CS.1** (`cash_summary` dipanggil lagi, `router.py:231`) + `BR.2` untuk label cabang (`router.py:234`). Tidak ada cek `CAP`.

Perhitungan Python (`service.py:388-426`): `total = debit − credit`; `end_balance = begin_balance + total`; subtotal per valuta; **grand total menjumlah semua valuta tanpa konversi** (komentar: "semua IDR (rate=1); konversi multi-valuta menyusul").

**View DWH**: [`dwh.v_cash_summary_src`](#view-v_cash_summary_src).

**Tabel sumber**: `transaction.accounttransactionitem`, `transactionitem`, `transaction`, `transaction.cashaccountall`.

**Catatan review**
- Perbedaan dengan zakat: hanya format tanggal xlsx; SQL identik.
- Cabang mengikuti **`transactionitem.branchcode`** (bukan cabang pemilik rekening, tidak seperti kas harian yang memakai `cashaccountall.branchcode`). Rekening bisa tampil di cabang berbeda antar-laporan bila item transaksi dicatat di cabang lain. ⚠ konfirmasi paritas legacy (komentar view: "mengikuti legacy fSummaryCash").
- Tanpa batas bawah tanggal: saldo awal memindai **seluruh riwayat** cabang sampai `end`; biaya tumbuh seiring data. ⚠ ukur.
- Grand total lintas valuta tanpa kurs — hanya benar bila seluruhnya IDR.
- Tidak ada filter `authstatus` (transaksi belum final ikut terhitung). ⚠ konfirmasi.

---

<a id="cash-monthly"></a>
## Monitoring Saldo Bulanan

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.monthly_balance` (`menu-keys.ts:14`) |
| Route FE + view | `/finance/reports/monthly-balance` (`finance-reports-monthly-balance`, `ReportCashMonthlyView.vue`) — `routes.ts:104-108`; sidebar "Monitoring Saldo Bulanan" (`menu.ts:58`) |
| Endpoint BFF | `GET /api/finance/report/cash-monthly` (`reports.py:301-316`); export (`:319-334`); cabang (`:292-298`) — `require_menu(_CASH_MONTHLY_MENU)` |
| Scope cabang | `_resolve_branch` + wajib satu cabang (400 `BRANCH_REQUIRED`) |
| Endpoint report-api | `GET …/cash-monthly` (`router.py:247-255`) → `cash_monthly` (`service.py:439-480`); export (`router.py:258-274`) → `cash_monthly` + `list_branches` + `build_cash_monthly_xlsx` (`export.py:294`) |
| Filter → bind | `branch=$1`, `year` (2000–2100, default tahun berjalan) → 12 tanggal akhir bulan `$2…$13` |
| Paginasi / urutan | Tanpa paginasi; `ORDER BY account_type, account_no`; dikelompokkan per tipe rekening di Python (`A`→BANK, `R`→KAS CABANG, `P`→PETTY CASH, lainnya → LAINNYA; `service.py:435`) |
| Auto-load | Tidak — **Tampilkan** |

**SQL** (satu statement; bentuk akhir setelah 12 kolom dibuka — `net` = `CASE WHEN mutationtype='D' THEN amount ELSE -amount END`, `service.py:444-448`):

```sql
-- CMo.1 (service.py:449-456) saldo kumulatif akhir tiap bulan per rekening
--   $1 = branch, $2…$13 = tanggal akhir bulan Jan…Des tahun `year` (date)
SELECT account_no, account_name, account_type,
       SUM(CASE WHEN actualdate <= $2::date  THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_1,
       SUM(CASE WHEN actualdate <= $3::date  THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_2,
       -- … balance_3 … balance_11 dengan $4 … $12 …
       SUM(CASE WHEN actualdate <= $13::date THEN CASE WHEN mutationtype='D' THEN amount ELSE -amount END ELSE 0 END)::float8 AS balance_12
FROM dwh.v_cash_summary_src
WHERE branch_code = $1 AND actualdate <= $13::date
GROUP BY account_no, account_name, account_type
ORDER BY account_type, account_no
```

> Kode asli membentuk kolom `balance_1..balance_12` dengan list-comprehension (`service.py:445-448`): `SUM(CASE WHEN actualdate <= ${i+2}::date THEN {net} ELSE 0 END)::float8 AS balance_{i+1}`. Nomor `$n` dan nama kolom sepenuhnya konstanta kode; `year` hanya dipakai untuk menyusun `date(year, m, last_day)` di Python.

**Export xlsx**: sama dengan CMo.1 (fungsi `cash_monthly` dipanggil ulang) + `BR.2` untuk label cabang (`router.py:266`). Tidak ada cek `CAP`.

**View DWH**: [`dwh.v_cash_summary_src`](#view-v_cash_summary_src).

**Tabel sumber**: sama dengan Rekapitulasi (`accounttransactionitem` ⋈ `transactionitem` ⋈ `transaction` ⋈ `cashaccountall`).

**Catatan review**
- Perbedaan dengan zakat: hanya format tanggal xlsx; SQL identik (zakat `service.py:448`, wakaf `:439`).
- Satu tahun penuh diproses dengan satu agregasi kumulatif (`actualdate <= akhir_bulan`) → membaca **seluruh riwayat** sampai 31 Des tahun tersebut; total per tipe dijumlah di Python (`:477-478`). ⚠ ukur untuk riwayat panjang.
- Saldo bulan mendatang (setelah hari ini) tetap dihitung (sama dengan akhir bulan terakhir yang berisi data) — ditampilkan sebagai saldo kumulatif terkini.
- Cabang = `transactionitem.branchcode` (sama dengan Rekapitulasi).
- Tidak ada filter `authstatus`; tanda saldo `D` = +, `C` = −.

---

<a id="lookup-wakaf"></a>
## Lookup cabang & rekening (bersama untuk kelima laporan)

Padanan zakat: [`01-finance-accounting-cash.md#lookup-bersama`](01-finance-accounting-cash.md#lookup-bersama) — SQL identik.

| Item | Nilai |
|---|---|
| BFF | `GET /api/finance/report/{journal-daily,general-transaction,cash-mutation,cash-summary,cash-monthly}/branches` → `_branches_for_session` → report-api `GET /api/finance/report/branches?scope=…` (`bff-api/…/reports.py:28-32`); `GET /api/finance/report/cash-accounts?branch` (`:173-188`, `_CASH_MENU`) |
| Scope | `scope = "all"` (bagi `branch_access='all'`) atau `primary_branch`; **param `scope` di report-api tidak divalidasi** — nilai `"all"` literal mengembalikan semua cabang (`service.py:93`) (aman karena hanya BFF yang memanggil dan nilainya diturunkan dari sesi) |
| report-api | `GET …/branches` (`router.py:45-50`) → `list_branches` (`service.py:89-102`); `GET …/cash-accounts` (`router.py:159-164`) → `list_cash_accounts` (`service.py:220-228`) |

```sql
-- BR.1 (service.py:94-97) scope = 'all' → seluruh cabang aktif
SELECT kode_cabang AS code, nama_cabang AS name FROM enterprise.cabang
WHERE status_aktif = 'T' ORDER BY kode_cabang
```

```sql
-- BR.2 (service.py:98-102) scope = <kode cabang>   $1 = scope (juga dipakai sebagai label export)
SELECT kode_cabang AS code, nama_cabang AS name FROM enterprise.cabang
WHERE kode_cabang = $1
```

```sql
-- CA.1 (service.py:223-228) rekening kas/bank aktif milik cabang   $1 = branch
SELECT accountno AS account_no, accountname AS account_name,
cashaccounttype AS account_type FROM transaction.cashaccountall
WHERE branchcode = $1 AND status = 'A' ORDER BY accountname
```

**Catatan review**: ⚠ lookup cabang laporan memakai `enterprise.cabang`, sedangkan dashboard wakaf memakai `transaction.branch` (`isactive='T'`, lihat [#dashboard-branches](#dashboard-branches)) — dua sumber cabang berbeda; verifikasi bahwa kode cabang konsisten dan bahwa `enterprise.cabang` ada pada `mziss_wakaf`. `BR.2` tidak memfilter `status_aktif`, sehingga cabang nonaktif masih terbaca sebagai label.

---

# Bagian B — Dashboard wakaf (mirror zakat)

> `report-api/app/modules/finance/dashboard/service.py` & `router.py` wakaf **identik** dengan zakat kecuali: (a) docstring; (b) **tambahan** `get_branch_list` + route `/branches`; (c) kamus dummy `/summary` memakai kunci Indonesia (`penerimaan`, `penyaluran`, `saldo`, `donatur_baru`); (d) endpoint `penghimpunan/*` (stub) **dihapus**. Hasil `diff` zakat↔wakaf tidak menunjukkan perbedaan SQL lain. Seluruh SQL dibaca dari DB bisnis wakaf (`mziss_wakaf`, pool bisnis).
> Offset baris: `dashboard/service.py` wakaf = zakat + 2 (sebelum baris 447) / + 23 (sesudah penambahan `get_branch_list`, 21 baris); `router.py` wakaf = zakat + 1 (sampai `/branches`) lalu + 7.
> **Blok SQL `DF.1`–`DF.14`** (nama blok dari [05-dashboard.md](05-dashboard.md#blok-sql-bersama-dashboard-keuangan-df)) dipakai **apa adanya**; yang ditulis ulang di bawah hanya SQL yang unik wakaf.
> BFF wakaf `bff-api/app/modules/finance/dashboard.py` (prefix `/api/finance/dashboard`) identik dengan zakat kecuali `/branches` (memanggil report-api, bukan api-python) dan penanganan error. Scope: `_dashboard_branch` (`:49-65`; `single` → `primary_branch`; `all` → param atau `primary_branch` atau `"001"`), `_require_all_access` (`:68-76`), gate `require_any_menu`/`require_menu` (`:30-37`).
> FE wakaf: `modules/finance/views/dashboard/{DashboardView,DashboardFinanceView,DashboardDistributionView,DashboardConsolidatedView}.vue` (route `routes.ts:4-39`, menu `menu.ts:19-28`), tanpa pemanggilan `hc-status` (tidak ada endpoint fundraising di BFF wakaf).

<a id="dashboard-branches"></a>
## Dashboard — Daftar Cabang (khusus wakaf)

| Item | Nilai |
|---|---|
| Menu key | `dashboard.overview` ∨ `dashboard.finance` ∨ `dashboard.distribution` ∨ `dashboard.consolidated` (`_ANY_DASHBOARD`, `bff-api/…/dashboard.py:33-36`) |
| Route FE + view | `DashboardBranchFilter` (`BranchSelect`, `endpoint="/api/finance/dashboard/branches"`) pada seluruh halaman dashboard |
| Endpoint BFF | `GET /api/finance/dashboard/branches` (`bff-api/…/dashboard.py:165-209`) → report-api `GET /api/finance/dashboard/branches` (`:172`) |
| Scope cabang | BFF menyaring hasil: `single` → hanya `primary_branch`; `all` → semua. `default_branch` = `_dashboard_branch(request, None)` |
| Endpoint report-api | `GET /api/finance/dashboard/branches` → `branches()` (`dashboard/router.py:56-59`) → `get_branch_list` (`dashboard/service.py:452-465`) |

```sql
-- WB.1 (dashboard/service.py:455-458) cabang aktif   (tanpa bind)
SELECT branchcode, branchname FROM transaction.branch
WHERE isactive = 'T' ORDER BY branchcode
```

**Padanan zakat**: zakat memakai api-python `GET /api/finance/master/bank/lookup/branches` (`apps_zakat/bff-api/…/dashboard.py:169`), bukan report-api — SQL-nya tidak dicakup dokumen ini.

**Catatan review**: baris dengan `branchcode` kosong dibuang di Python (`:462-464`). Report-api tidak memfilter menurut sesi — filtering cabang pengguna **hanya di BFF** (`:192-193`); daftar seluruh cabang aktif dapat dibaca siapa pun yang memegang token internal (tidak dapat dipanggil dari browser).

---

<a id="summary"></a>
## Dashboard — Ringkasan Dummy per Tenant

| Item | Nilai |
|---|---|
| Menu key | `dashboard.overview` (`bff-api/…/dashboard.py:30,146-160`) |
| Endpoint report-api | `GET /api/finance/dashboard/summary?tenant_id` (`dashboard/router.py:45-53`) → `get_summary` (`dashboard/service.py:536`) |
| FE | tidak ada pemanggil (⚠ grep `dashboard/summary` pada `apps_wakaf/web-vue/src` kosong) |

**SQL**: tidak ada (dict `_DUMMY`, `service.py:470-533`). Kunci respons Indonesia (`penerimaan`/`penyaluran`/`saldo`/`donatur_baru`) — **tidak sesuai aturan nama publik berbahasa Inggris** dan berbeda dari zakat (`collection`/`distribution`/`balance`/`new_donors`). ⚠ endpoint warisan berisi data fiktif; sebaiknya dihapus.

---

<a id="finance-kpis"></a>
## Dashboard Keuangan — KPI · Tren · Asnaf · Anggaran · Rekening

| Widget | Endpoint report-api (`dashboard/router.py`) | Fungsi (`dashboard/service.py` wakaf) | SQL berurutan (blok dari [05](05-dashboard.md#blok-sql-bersama-dashboard-keuangan-df)) | FE |
|---|---|---|---|---|
| KPI | `GET /finance/kpis` (`:64`) | `get_finance_kpis` `:293-316` | `SELECT 1` → paralel `DF.1`, `DF.2` (bulan lalu & ini), `DF.3` (`:122-129`), `DF.4` (`:135-141`) | `DashboardView.vue:50`, `DashboardFinanceView.vue:71` |
| Tren 6 bulan | `GET /finance/trend` (`:71`) | `get_finance_trend` `:319-322` → `_trend_6month` `:154-168` | `DF.1`, `DF.2` (rentang 6 bulan) | `DashboardView.vue:53`, `DashboardFinanceView.vue:76` |
| Asnaf | `GET /finance/asnaf` (`:78`) | `get_finance_asnaf` `:325-328` → `_asnaf_dist` `:171-183` | `DF.5` (`:173-181`) | `DashboardView.vue:56` |
| Anggaran | `GET /finance/budget` (`:85`) | `get_finance_budget` `:331-334` → `_budget_list` `:186-214` | `DF.6` (`:188-200`) | `DashboardView.vue:59`, `DashboardFinanceView.vue:81` |
| Rekening | `GET /finance/account` (`:91`) | `get_finance_account` `:337-340` → `_account_list` `:217-244` | `DF.7` (`:220-232`) | `DashboardFinanceView.vue:84` |

Menu key & gate BFF: `dashboard.overview` ∨ `dashboard.finance` (`_FINANCE`, `bff-api/…/dashboard.py:31`); endpoint BFF `…/finance/{kpis,trend,asnaf,budget,account}` (`:214-242`; `/finance/rekening` alias lama masih ada, `:239`). Scope cabang: `_dashboard_branch` (satu cabang efektif, tidak pernah `None`). Semua widget auto-load (`onMounted`, `DashboardView.vue:78-79`).

View DWH yang dipakai: `dwh.v_dashboard_fund_monthly`, `v_dashboard_dist_monthly`, `v_dashboard_ashnaf_monthly`, `v_dashboard_budget_yearly` — **definisi lengkap di** [05-dashboard.md#view-dwh](05-dashboard.md#view-dwh) (file `infra/db/migrations/dwh/v_dashboard_branch.sql`, portal-neutral; header file mencatat bahwa view legacy `dashboard.*` di `mziss_wakaf` identik dengan zakat — parity (1)–(3) = 0 selisih). Tabel dasar: `transaction.*` seperti di 05. `transaction.cashaccountall` (view legacy) untuk DF.3/DF.7.

**Catatan review**
- Seluruh ⚠ dari 05 berlaku: kode tipe rekening `B/G/K` pada `_CASHTYPE_LABEL` (`service.py:71-75`) vs `A/R/P`; `authorization_pending` = `authstatus='O'`; v_dashboard_* tanpa filter `authstatus`; KPI/asnaf menghitung baris.
- View bersama memakai `accounttitype` `'D'` (penerimaan) / `'Z'` (penyaluran) yang awalnya dirancang untuk zakat. ⚠ verifikasi bahwa COA/`accounttitype` wakaf (penerimaan wakaf, penyaluran wakaf) memakai nilai yang sama; konfigurasi `balancesum` berbeda untuk wakaf (lihat CLAUDE.md), sehingga angka dashboard bisa 0 bila kode berbeda.

---

<a id="fund-distribution-kpis"></a>
## Dashboard Penyaluran — KPI · Anggaran · Memo

| Widget | Endpoint report-api | Fungsi | SQL berurutan | FE |
|---|---|---|---|---|
| KPI | `GET /fund-distribution/kpis` (`router.py:96`) | `get_fund_distribution_kpis` `service.py:343-361` | paralel: `DF.2`, `DF.9` (`:278-285`), `DF.4` | `DashboardDistributionView.vue:42` |
| Anggaran | `GET /fund-distribution/budget` (`:103`) | `get_fund_distribution_budget` `:364-367` → `_budget_list` | `DF.6` (sama dengan Dashboard Keuangan) | `:45` |
| Memo terbaru | `GET /fund-distribution/memo` (`:109`) | `get_fund_distribution_memo` `:370-373` → `_recent_memo` `:247-272` | `DF.8` (`:249-259`) | `:48` |

Menu key & gate BFF: `dashboard.distribution` (`_DISTRIBUTION`, `bff-api/…/dashboard.py:32`; `:245-266`). Scope: `_dashboard_branch`. Route FE `/dashboard/distribution` (`routes.ts:30-33`). Auto-load (`DashboardDistributionView.vue:57-58`). Tabel sumber memo: `program.realizationmemo`.

**Catatan review**: sama dengan zakat (KPI "mustahiq" = jumlah baris asnaf). ⚠ `program.realizationmemo` harus ada di `mziss_wakaf` dan berisi data (wakaf memiliki modul distribusi terbatas: `modules/distribution/` hanya `menu.ts` + `routes.ts` di web-vue) — verifikasi.

---

<a id="consolidated"></a>
## Dashboard Konsolidasi (seluruh cabang)

| Item | Nilai |
|---|---|
| Menu key | `dashboard.consolidated` + `branch_access='all'` (`routes.ts:12-22` `meta.branch_access: 'all'`, `menu.ts:24`) |
| Route FE + view | `/dashboard/consolidated` (`DashboardConsolidatedView.vue:47-62`, `onMounted` `:86-87`) |
| Endpoint BFF | `GET …/consolidated/{kpis,trend,asnaf,budget}` (`bff-api/…/dashboard.py:271-292`) → report-api `finance/{kpis,trend,asnaf,budget}` **tanpa `branch`**; `GET …/consolidated/by-branch` (`:295-300`) → `consolidated/by-branch` |
| Scope cabang | `_consolidated_proxy` → `_require_all_access` (`:135-141`, 403 `BRANCH_DENIED` bila bukan `all`); param `branch` klien tidak dibaca |
| Endpoint report-api | `finance/*` (`dashboard/router.py:64-91`), `GET /consolidated/by-branch` (`:116`) → `get_consolidated_by_branch` (`service.py:378-444`) |

**SQL**: `finance/*` = `DF.1`–`DF.6` dalam bentuk tanpa klausa cabang; `by-branch` = `DF.10` (`:385`), `DF.11` (`:388-394`), `DF.12` (`:397-403`), `DF.13` (`:406-412`), `DF.14` (`:414-420`) — tulis ulang lengkap ada di [05 `#consolidated-by-branch`](05-dashboard.md#consolidated-by-branch). Kelimanya paralel (`asyncio.gather`).

**Catatan review**: sama dengan zakat. `DF.10` mengambil **semua** cabang (tanpa `isactive`), berbeda dari daftar filter (`WB.1`, `isactive='T'`).

---

<a id="dashboard-tidak-ada"></a>
## Dashboard yang tidak ada / berupa tampilan statis di wakaf

| Dashboard | Zakat | Wakaf | Bukti |
|---|---|---|---|
| Penghimpunan (`dashboard.collection`) | `fundraising/dashboard` report-api + BFF | **Tidak ada** endpoint BFF/report-api. Route `/dashboard/collection` & menu masih ada, tetapi `DashboardCollectionView.vue` berisi **angka hard-coded** (realisasi, donatur, top donatur contoh) dan tidak memanggil API | `apps_wakaf/web-vue/src/modules/finance/views/dashboard/DashboardCollectionView.vue:15-37`, `bff-api/app/modules/` (tidak ada `fundraising`), `web-vue/src/modules/fundraising/routes.ts` (`[]`) |
| Status upload HC | `GET /api/fundraising/dashboard/hc-status` | Tidak ada | grep `hc-status` pada `apps_wakaf` — kosong |
| Kanban pipeline memo (`/distribution`) | api-python `distribution/dashboard` | Tidak ada di api-python wakaf (dashboard wakaf `/distribution` hanya `menu.ts`+`routes.ts`) | `apps_wakaf/web-vue/src/modules/distribution/` |

**Catatan review**: ⚠ halaman Penghimpunan wakaf menampilkan **data contoh statis** bila menu `dashboard.collection` ter-seed untuk wakaf — dapat menyesatkan pengguna; verifikasi apakah menu key ini memang diberikan ke role wakaf (`isf_auth_wakaf`). Prefix BFF wakaf `settings.report_api_base_url` memakai port report-api wakaf (`:8011`).

---

# View DWH

<a id="view-dwh"></a>
Definisi view yang dipakai laporan wakaf. File sumber: `infra/db/migrations/dwh/` (portal-neutral — komentar header "business DB: mziss_laz + mziss_wakaf"; diterapkan manual ke kedua DB). View `v_dashboard_*` ditulis sekali di [05-dashboard.md#view-dwh](05-dashboard.md#view-dwh).

| View | File | Dipakai oleh |
|---|---|---|
| `dwh.v_journal_daily` | `v_journal_daily.sql:13-36` | [#journal-daily](#journal-daily) |
| `dwh.v_general_transaction` | `v_general_transaction.sql:51-80` | [#general-transaction](#general-transaction) |
| `dwh.v_cash_mutation` | `v_cash_mutation.sql:92-107` | [#cash-mutation](#cash-mutation) |
| `dwh.v_cash_summary_src` | `v_cash_summary_src.sql:119-132` | [#cash-summary](#cash-summary), [#cash-monthly](#cash-monthly) |
| `dwh.v_dashboard_*` (4 view) | `v_dashboard_branch.sql` | dashboard keuangan/penyaluran/konsolidasi → [05](05-dashboard.md#view-dwh) |

<a id="view-v_journal_daily"></a>
### `dwh.v_journal_daily`

Membungkus query legacy `fListJournalDaily` atas tabel live. Kolom filter: `branch_code` (cabang header jurnal), `journal_date`.

```sql
CREATE OR REPLACE VIEW dwh.v_journal_daily AS
SELECT
    j.branch_code                                   AS branch_code,
    j.journal_date                                  AS journal_date,
    j.journal_no                                    AS journal_no,
    t.transactionno                                 AS transactionno,
    ji.branch_code                                  AS account_branch_code,
    ac.account_code                                 AS account_code,
    ac.account_type                                 AS account_type,
    ac.account_name                                 AS account_name,
    ji.subaccountcode                               AS subaccountcode,
    ji.subaccountname                               AS subaccountname,
    CASE WHEN ji.additionaldescription IS NOT NULL
         THEN ji.description || ' ( ' || ji.additionaldescription || ' )'
         ELSE ji.description END                    AS description,
    (ji.amount_debit  * ji.nilai_kurs)              AS debit_ekuiv,
    (ji.amount_credit * ji.nilai_kurs)              AS credit_ekuiv,
    t.inputer                                       AS inputer
FROM transaction.account ac
   , transaction.journal j
   , transaction.journalitem ji
     LEFT JOIN transaction.transaction t ON t.journalblockid = ji.id_journalblock
WHERE ji.fl_account = ac.account_code
  AND ji.fl_journal = j.journal_no;
```

**Tabel sumber**: `transaction.account`, `transaction.journal`, `transaction.journalitem`, `transaction.transaction` (LEFT JOIN). Catatan: `LEFT JOIN transaction` memakai `journalblockid`; satu blok jurnal dengan lebih dari satu transaksi akan menggandakan baris (⚠ asumsi 1:1).

<a id="view-v_general_transaction"></a>
### `dwh.v_general_transaction`

Grain = `transactionitem`; hanya transaksi umum (`transactioncode = 'GT'`). `LEFT JOIN accounttransactionitem` legacy dibuang (tidak dipakai & berisiko menggandakan); `LEFT JOIN` anggaran dipertahankan (bisa menggandakan bila item punya > 1 anggaran).

```sql
CREATE OR REPLACE VIEW dwh.v_general_transaction AS
SELECT
    t.branchcode                                   AS branch_code,
    t.actualdate                                   AS actualdate,
    t.transactionid                                AS transactionid,
    t.transactionno                                AS transactionno,
    t.transactiondate                              AS transactiondate,
    t.description                                  AS header_description,
    t.inputer                                      AS inputer,
    ti.refaccountno                                AS refaccountno,
    ti.refaccountname                              AS refaccountname,
    ti.mutationtype                                AS mutationtype,
    ti.amount                                      AS amount,
    ti.description                                 AS item_description,
    qb.budgetcode                                  AS budget_code,
    qb.budgetitemdescription                       AS budget_item_description
FROM transaction.transaction t
   , transaction.transactionitem ti
     LEFT JOIN (
        SELECT bdt.transactionitemid, bdg.budgetcode, bdip.budgetitemdescription
        FROM transaction.budget bdg
           , transaction.budgettransaction bdt
           , transaction.budgetitem bdi
           , transaction.budgetitem bdip
        WHERE bdg.budgetid = bdt.budgetid
          AND bdg.itemid = bdi.itemid
          AND bdi.parentitemid = bdip.itemid
     ) qb ON (qb.transactionitemid = ti.transactionitemid)
WHERE t.transactionid = ti.transactionid
  AND t.transactioncode = 'GT';
```

**Tabel sumber**: `transaction.transaction`, `transactionitem`, `budget`, `budgettransaction`, `budgetitem` (×2).

<a id="view-v_cash_mutation"></a>
### `dwh.v_cash_mutation`

Grain = `transactionitem` per rekening kas/bank. Saldo awal & saldo berjalan dihitung di report-api (tabel `dailybalancecash` kosong); join `transactionbatch` legacy dibuang.

```sql
CREATE OR REPLACE VIEW dwh.v_cash_mutation AS
SELECT
    a.accountno          AS account_no,
    t.actualdate         AS actualdate,
    t.transactionid      AS transactionid,
    t.transactionno      AS transactionno,
    i.mutationtype       AS mutationtype,
    i.amount             AS amount,
    t.referenceno        AS reference_no,
    t.description        AS description,
    t.authstatus         AS auth_status,
    t.inputer            AS inputer,
    i.transactionitemid  AS transactionitemid
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem i ON a.transactionitemid = i.transactionitemid
JOIN transaction.transaction t     ON i.transactionid = t.transactionid;
```

**Tabel sumber**: `transaction.accounttransactionitem`, `transactionitem`, `transaction`. **Tidak ada** filter cabang/status/valuta pada view; batasan cabang dilakukan report-api via `account_no IN (SELECT accountno FROM transaction.cashaccountall WHERE branchcode = $2)`. ⚠ view mencakup **semua** akun (bukan hanya kas) — filter rekening kas dilakukan lewat `account_no = $1` yang divalidasi `cashaccountall`.

<a id="view-v_cash_summary_src"></a>
### `dwh.v_cash_summary_src`

Mutasi mentah + metadata rekening untuk rekap & saldo bulanan; join `cashaccountall` membatasi ke rekening kas dan menyuplai nama/valuta/tipe. Filter cabang memakai `i.branchcode` (mengikuti legacy `fSummaryCash`).

```sql
CREATE OR REPLACE VIEW dwh.v_cash_summary_src AS
SELECT
    ca.accountno        AS account_no,
    ca.accountname      AS account_name,
    ca.currencycode     AS currency_code,
    i.branchcode        AS branch_code,
    t.actualdate        AS actualdate,
    i.mutationtype      AS mutationtype,
    i.amount            AS amount,
    ca.cashaccounttype  AS account_type
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem i ON a.transactionitemid = i.transactionitemid
JOIN transaction.transaction t     ON i.transactionid = t.transactionid
JOIN transaction.cashaccountall ca ON ca.accountno = a.accountno;
```

**Tabel sumber**: `transaction.accounttransactionitem`, `transactionitem`, `transaction`, `transaction.cashaccountall` (← `financialaccount` ⋈ `cashaccount`; DDL `docs/reference/datadictionary/ddl_all_schema.sql:17375-17389`).

---

# Ringkasan temuan review (Wakaf)

| # | Temuan | Tingkat | Entri |
|---|---|---|---|
| 1 | SQL kelima laporan wakaf **identik** dengan zakat; satu-satunya beda: format tanggal `.xlsx` (wakaf ISO `YYYY-MM-DD`, zakat `DD-MM-YYYY`) | Info | semua laporan |
| 2 | Dashboard keuangan/penyaluran/konsolidasi wakaf identik dengan zakat; tambahan `/branches` (report-api, `transaction.branch` `isactive='T'`) dan kunci dummy Indonesia pada `/summary` | Info | [#dashboard-branches](#dashboard-branches), [#summary](#summary) |
| 3 | Dashboard Penghimpunan wakaf = **data statis hard-coded** (tidak ada API) | ⚠ verifikasi seed menu | [#dashboard-tidak-ada](#dashboard-tidak-ada) |
| 4 | Dua sumber daftar cabang berbeda (`enterprise.cabang` untuk laporan, `transaction.branch` untuk dashboard); ⚠ keberadaan `enterprise.cabang` & view `dwh.v_*` di `mziss_wakaf` perlu dipastikan | ⚠ verifikasi DB | [#lookup-wakaf](#lookup-wakaf) |
| 5 | Saldo berjalan Kas/Bank Harian: urutan `CM.3` (timestamp) vs `CM.4` (alias teks tanggal) berpotensi berbeda bila `actualdate` berjam | ⚠ verifikasi DB | [#cash-mutation](#cash-mutation) |
| 6 | Rekap & saldo bulanan memindai seluruh riwayat cabang (tanpa batas bawah) dan tanpa filter `authstatus`; cabang = `transactionitem.branchcode` (bukan cabang rekening) | ⚠ ukur / konfirmasi paritas | [#cash-summary](#cash-summary), [#cash-monthly](#cash-monthly) |
| 7 | Grand total rekap menjumlah lintas valuta tanpa kurs | Info | [#cash-summary](#cash-summary) |
| 8 | List Transaksi Umum: `LEFT JOIN` anggaran dapat menggandakan baris item; urutan item tak deterministik | Info | [#general-transaction](#general-transaction) |
| 9 | Scope cabang di BFF dipaksa untuk `single`; report-api wakaf tidak memeriksa sesi (hanya token internal). Rekening kas diikat ke cabang di report-api (`_ACCOUNT_IN_BRANCH`). Tidak ditemukan bypass | Positif | semua |
| 10 | Tidak ada SQL dibangun dari input mentah: nomor `$n`/nama kolom konstanta kode; semua nilai user bind | Positif | semua |
| 11 | Kode tipe rekening dashboard (`B/G/K`) vs laporan (`A/R/P`) — lihat 05 | ⚠ verifikasi DB | [#finance-kpis](#finance-kpis) |
