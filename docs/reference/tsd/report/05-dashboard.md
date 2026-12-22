# Katalog SQL Laporan & Dashboard — Grup 05: Dashboard (Keuangan · Penghimpunan · Penyaluran)

| Item | Nilai |
|---|---|
| Dokumen | Katalog SQL read-only dashboard · portal **Zakat** · grup `dashboard` |
| Versi / tanggal | 1.0 / 2026-12-21 |
| Sumber kode | Branch `dev` per tanggal dokumen. Setiap SQL disalin dari kode dan diberi rujukan `file:baris`. Path relatif ke `apps_zakat/` kecuali disebut lain |
| Portal | Zakat (`mziss_laz`). Padanan Wakaf untuk dashboard keuangan: [06-wakaf.md](06-wakaf.md) |
| Dashboard dalam dokumen | (1) **Keuangan** — `report-api/app/modules/finance/dashboard/` (`router.py`, `service.py`); (2) **Penghimpunan** — `report-api/app/modules/fundraising/dashboard/`; (3) **Penyaluran (kanban memo)** — **`api-python`** `api-python/app/modules/distribution/dashboard/` (**bukan report-api**) |
| Pola | Dashboard = kumpulan **widget independen**: tiap widget satu endpoint, satu `useFetch`; gagal satu tidak menjatuhkan yang lain. Satu entri dokumen = satu endpoint/widget |
| Konvensi anchor | Slug = path endpoint data **relatif terhadap prefix router** (`/finance/dashboard` → `finance-kpis`; `/fundraising/dashboard` → `kpis`, `top-donors`; `/distribution/dashboard` → `memo-pipeline`), `/` diganti `-`. View DWH bersama di [`#view-dwh`](#view-dwh) |

> Dokumen ini **tidak untuk dieksekusi**. SQL disalin dari kode (bind `$n` asyncpg). Bagian dinamis (klausa cabang, UNION hybrid) ditulis dalam **bentuk akhir** beserta kondisi tiap fragmen. ⚠ = perlu verifikasi ke DB/skema/data.
> Notasi, struktur "Cara membaca": [`finance/README.md`](../finance/README.md#cara-membaca); contoh katalog serupa: [dispatcher/03](../dispatcher/03-finance-master-budget-period.md).

## Daftar isi

| Widget / laporan | Anchor | Menu key (gate BFF) | Endpoint report-api (`router.py`) | View / tabel utama |
|---|---|---|---|---|
| Ringkasan dummy per tenant (tak dipakai FE) | [#summary](#summary) | `dashboard.overview` | `GET /api/finance/dashboard/summary` (`:44`) | — (dict dummy) |
| Keuangan · KPI | [#finance-kpis](#finance-kpis) | `dashboard.overview` ∨ `dashboard.finance` | `GET …/finance/kpis` (`:57`) | `dwh.v_dashboard_fund_monthly`, `v_dashboard_dist_monthly`, `transaction.cashaccountall`, `transaction.transaction` |
| Keuangan · Tren 6 bulan | [#finance-trend](#finance-trend) | idem | `GET …/finance/trend` (`:64`) | `dwh.v_dashboard_fund_monthly`, `v_dashboard_dist_monthly` |
| Keuangan · Distribusi Asnaf | [#finance-asnaf](#finance-asnaf) | idem | `GET …/finance/asnaf` (`:71`) | `dwh.v_dashboard_ashnaf_monthly` |
| Keuangan · Anggaran per pemilik | [#finance-budget](#finance-budget) | idem | `GET …/finance/budget` (`:78`) | `dwh.v_dashboard_budget_yearly` |
| Keuangan · Saldo rekening | [#finance-account](#finance-account) | idem | `GET …/finance/account` (`:84`) | `transaction.cashaccountall` |
| Penyaluran (Keuangan) · KPI | [#fund-distribution-kpis](#fund-distribution-kpis) | `dashboard.distribution` | `GET …/fund-distribution/kpis` (`:89`) | `dwh.v_dashboard_dist_monthly`, `v_dashboard_ashnaf_monthly`, `transaction.transaction` |
| Penyaluran (Keuangan) · Anggaran | [#fund-distribution-budget](#fund-distribution-budget) | `dashboard.distribution` | `GET …/fund-distribution/budget` (`:96`) | `dwh.v_dashboard_budget_yearly` |
| Penyaluran (Keuangan) · Memo terbaru | [#fund-distribution-memo](#fund-distribution-memo) | `dashboard.distribution` | `GET …/fund-distribution/memo` (`:102`) | `program.realizationmemo` |
| Konsolidasi · KPI / Tren / Asnaf / Anggaran | [#consolidated](#consolidated) | `dashboard.consolidated` + `branch_access='all'` | memakai endpoint `finance/*` **tanpa** `branch` | idem finance-* |
| Konsolidasi · Ringkasan per cabang | [#consolidated-by-branch](#consolidated-by-branch) | `dashboard.consolidated` + `branch_access='all'` | `GET …/consolidated/by-branch` (`:109`) | `transaction.branch`, `dwh.v_dashboard_*`, `transaction.cashaccountall`, `transaction.transaction` |
| Penghimpunan · KPI | [#kpis](#kpis) | `dashboard.collection` | `GET /api/fundraising/dashboard/kpis` (`:34`) | `dwh.agg_collection_daily`(+meta), `dwh.v_collection`, `dwh.v_fund_collection_target`, `dwh.v_fund_donor` |
| Penghimpunan · Tren 12 bulan | [#trend](#trend) | `dashboard.collection` | `GET …/trend` (`:40`) | `dwh.agg_collection_daily`, `dwh.v_collection`, `dwh.v_fund_collection_target` |
| Penghimpunan · Komposisi dana | [#composition](#composition) | `dashboard.collection` | `GET …/composition` (`:46`) | `dwh.agg_collection_daily`, `dwh.v_collection` |
| Penghimpunan · Top 10 donatur | [#top-donors](#top-donors) | `dashboard.collection` + `fundraising.report.top-donor` | `GET …/top-donors` (`:52`) | `dwh.v_collection`, `dwh.v_fund_donor` |
| Penghimpunan · Antrean kerja | [#queue](#queue) | `dashboard.collection` (+ menu per sumber) | `GET …/queue` (`:59`) | `otorisasi.submission`, `transaction.batchupload`, `transaction.transaction*` |
| Status upload HC (Overview, Keuangan, Penghimpunan) | [#hc-status](#hc-status) | `dashboard.collection` ∨ `dashboard.finance` ∨ `dashboard.overview` | `GET …/hc-status` (`:70`) | `transaction.humancapitalbatch`, `humancapitalbatchitem` |
| Penyaluran (modul) · Kanban pipeline memo | [#memo-pipeline](#memo-pipeline) | `distribution.program.memo-regular` ∨ `distribution.program.memo-non-regular` | **api-python** `GET /api/distribution/dashboard/memo-pipeline` (`router.py:24`) | `program.realizationmemo`, `realization`, `realizationreturn` |
| Penyaluran (modul) · Detail memo | [#memo-pipeline-detail](#memo-pipeline-detail) | idem | **api-python** `GET …/memo-pipeline/{memo_id}` (`router.py:57`) | `program.realizationmemo`, `realizationmemodetail`, `mustahiqproduct`, `product`, `mustahiq`, `customer`, `realization`, `realizationreturn` |

## Fakta umum

| Fakta | Nilai | Sumber |
|---|---|---|
| Auth antar-layanan | report-api dilindungi `X-Internal-Token` (`install_internal_auth`); tidak ada akses langsung dari browser. FE → BFF (`/api/...`, port 7000) → report-api (:8010) atau api-python (:8000) | `report-api/app/modules/finance/dashboard/router.py:1-5`, `bff-api/app/modules/finance/dashboard.py:85-119` |
| Pool DB | Dashboard keuangan: `fetch_all`/`fetch_one` (pool **bisnis**, skema `dwh` ada di DB bisnis yang sama). Dashboard penghimpunan: `fetch_*_dwh` (pool **DWH**, `DWH_DATABASE_URL`) untuk agregat & view; `fetch_all`/`fetch_one` (pool bisnis) untuk antrean & HC | `finance/dashboard/service.py:23`, `fundraising/dashboard/service.py:52`, `report-api/app/shared/db.py:100-151` |
| Probe | Setiap fungsi `get_*` memanggil `ping()` / `ping_dwh()` = `SELECT 1` terlebih dahulu; gagal → `503 DB_UNAVAILABLE` | `finance/dashboard/service.py:292`, `fundraising/dashboard/service.py:232`, `report-api/app/shared/db.py:90-151` |
| Periode default | `resolve_period(month, year)` → bulan/tahun **hari ini** bila param kosong (zona waktu server, `date.today()`) | `finance/dashboard/service.py:28-31`, `fundraising/dashboard/service.py:74-77` |
| Auto-load FE | Dashboard **memuat saat dibuka** (`onMounted`) dan saat filter bulan/tahun/cabang berubah. Aturan "laporan tidak auto-load" berlaku untuk laporan, **bukan** dashboard | `DashboardView.vue:82-86`, `DashboardFinanceView.vue:111-115`, `DashboardDistributionView.vue:57-58`, `DashboardConsolidatedView.vue:86-87`, `CollectionDashboard.vue:33`, `useCollectionDashboard.ts:112` (path FE relatif `apps_zakat/web-vue/src/modules/finance/views/dashboard/` atau `shared/components/…`) |
| Paginasi / urutan | Tidak ada paginasi. Urutan & `LIMIT` ditulis per entri (budget `LIMIT 8`, memo `LIMIT 5`, top donatur ≤ 10, kanban ≤ 50 per kolom) | per entri |
| Dua cara scope cabang | **Dashboard Keuangan**: BFF `_dashboard_branch` **selalu** menghasilkan satu kode cabang (tak pernah `None`); report-api memfilter `= $n`. **Dashboard Penghimpunan**: BFF `_resolve_branch` → `None` (= seluruh cabang) hanya untuk `branch_access='all'`. **Penyaluran (kanban)**: BFF `branch_scope` + api-python `ScopeBranch` | `bff-api/app/modules/finance/dashboard.py:46-62`, `fundraising/dashboard.py:55-73`, `distribution/dashboard.py:58-64` |
| Klausa cabang | `_branch_filter(column, branch, position)` / `_branch_clause(...)` → `" AND <column> = $<position>"` + `(branch,)`; kolom = konstanta kode, nilai selalu bind. `branch=None` → klausa kosong & nomor `$n` berikutnya bergeser | `finance/dashboard/service.py:59-66`, `fundraising/dashboard/service.py:151-155` |
| Validasi `branch` | report-api: `Query(pattern=^[A-Za-z0-9]{1,20}$)`; BFF: regex sama (422 `VALIDATION_ERROR`) | `finance/dashboard/router.py:29,33`, `bff-api/…/finance/dashboard.py:36,51` |

---

# Bagian A — Dashboard Keuangan (report-api `finance/dashboard`)

Semua endpoint di bawah ini diproxy BFF `bff-api/app/modules/finance/dashboard.py` (prefix `/api/finance/dashboard`) → report-api `GET /api/finance/dashboard/...`. Router report-api: `report-api/app/modules/finance/dashboard/router.py` (prefix `/finance/dashboard`, `:31`). Respons `ok(data)` atau `503 DB_UNAVAILABLE` (`router.py:38-41`).

## Blok SQL bersama dashboard Keuangan (DF.*)

Dipakai berulang oleh beberapa entri; tiap entri memuat **urutan eksekusi** dengan label di bawah. Rujukan `file:baris` = `report-api/app/modules/finance/dashboard/service.py`. Pada semua blok, `[ AND col = $n ]` hanya ada bila `branch` ≠ `None`; bila ada, nomor `$n` seperti tertulis; bila tidak, argumen cabang tidak dikirim.

```sql
-- DF.1 (service.py:86-94) penghimpunan per bulan, rentang [min,max] bulan (kunci = tahun*12+bulan)
--   $1 = min(keys), $2 = max(keys), [$3 = branch]
SELECT fund_year AS y, fund_month AS m, COALESCE(SUM(fund_amount), 0) AS total
FROM dwh.v_dashboard_fund_monthly
WHERE (fund_year * 12 + fund_month) BETWEEN $1 AND $2  [ AND branch_code = $3 ]
GROUP BY 1, 2
```

```sql
-- DF.2 (service.py:106-114) penyaluran per bulan, rentang [min,max] bulan
--   $1 = min(keys), $2 = max(keys), [$3 = branch]
SELECT dist_year AS y, dist_month AS m, COALESCE(SUM(dist_amount), 0) AS total
FROM dwh.v_dashboard_dist_monthly
WHERE (dist_year * 12 + dist_month) BETWEEN $1 AND $2  [ AND branch_code = $3 ]
GROUP BY 1, 2
```

```sql
-- DF.3 (service.py:120-127) total saldo seluruh rekening kas/bank aktif
--   [$1 = branch]
SELECT COALESCE(SUM(balance), 0) AS total
FROM transaction.cashaccountall
WHERE status = 'A'  [ AND branchcode = $1 ]
```

```sql
-- DF.4 (service.py:133-139) transaksi menunggu otorisasi (legacy authstatus 'O')
--   [$1 = branch]
SELECT COUNT(*) AS total
FROM transaction.transaction
WHERE authstatus = 'O'  [ AND branchcode = $1 ]
```

```sql
-- DF.5 (service.py:171-179) jumlah baris asnaf per kategori pada satu bulan
--   $1 = month, $2 = year, [$3 = branch]
SELECT ashnaf_name AS label, CAST(COALESCE(SUM(count_ashnaf), 0) AS INTEGER) AS cnt
FROM dwh.v_dashboard_ashnaf_monthly
WHERE realization_month = $1 AND realization_year = $2  [ AND branch_code = $3 ]
GROUP BY ashnaf_name
ORDER BY cnt DESC
```

```sql
-- DF.6 (service.py:186-198) anggaran vs realisasi per pemilik anggaran, 8 terbesar
--   $1 = year, [$2 = branch]
SELECT
    owner_id,
    owner_name,
    SUM(budget_amount)                       AS budget,
    SUM(COALESCE(budget_realization, 0))     AS realization
FROM dwh.v_dashboard_budget_yearly
WHERE budget_year = $1  [ AND branch_code = $2 ]
GROUP BY owner_id, owner_name
ORDER BY budget DESC
LIMIT 8
```

```sql
-- DF.7 (service.py:218-230) daftar rekening aktif + saldo
--   [$1 = branch]
SELECT
    accountno, accountname,
    cashaccounttype,
    bankname,
    balance
FROM transaction.cashaccountall
WHERE status = 'A'  [ AND branchcode = $1 ]
ORDER BY
    CASE cashaccounttype WHEN 'B' THEN 1 WHEN 'G' THEN 2 ELSE 3 END,
    accountname
```

```sql
-- DF.8 (service.py:247-257) 5 memo realisasi terbaru
--   [$1 = branch]
SELECT
    realmemoid, realmemonumber, realmemosubject,
    realmemoamount, realizationmemotype,
    TO_CHAR(realmemodate, 'YYYY-MM-DD') AS memo_date
FROM program.realizationmemo
WHERE 1 = 1  [ AND branchcode = $1 ]
ORDER BY realmemodate DESC NULLS LAST
LIMIT 5
```

```sql
-- DF.9 (service.py:276-283) jumlah baris asnaf total pada satu bulan (proksi "mustahiq")
--   $1 = month, $2 = year, [$3 = branch]
SELECT CAST(COALESCE(SUM(count_ashnaf), 0) AS INTEGER) AS total
FROM dwh.v_dashboard_ashnaf_monthly
WHERE realization_month = $1 AND realization_year = $2  [ AND branch_code = $3 ]
```

> Perhitungan non-SQL di Python: `_kpi_card` delta % = `(cur−prev)/prev×100` (None bila `prev ≤ 0`, `service.py:144-149`); `_pct` = `min(999, realisasi/anggaran×100)` (`:53-56`); `_prev_month`/`_last_6_months` (`:34-50`).

---

<a id="summary"></a>
## Ringkasan dummy per tenant (`summary`)

| Item | Nilai |
|---|---|
| Menu key / route FE | `dashboard.overview` (BFF `_OVERVIEW`, `bff-api/…/dashboard.py:27,143-157`). **Tidak ada pemanggil di FE** (grep `dashboard/summary` di `web-vue/src` → kosong; ⚠ endpoint warisan) |
| Endpoint BFF | `GET /api/finance/dashboard/summary` — `require_any_menu("dashboard.overview", action="view")`; wajib `active_tenant_id` di session (else 403 `NO_TENANT`). Scope cabang: **tidak ada** (data dummy) |
| Endpoint report-api | `GET /api/finance/dashboard/summary?tenant_id=…` (`router.py:44-52`) → `get_summary` (`service.py:513-514`) |
| Filter → SQL | `tenant_id` → lookup dict `_DUMMY` (`service.py:447-510`). 404 `TENANT_NOT_FOUND` bila tidak ada |
| Urutan / auto-load | – |

**SQL**: tidak ada (kamus dummy in-memory dengan tenant `perusahaan_a`, `perusahaan_b`).

**Catatan review**
- ⚠ Data dummy hard-coded (nominal fiktif) masih terpasang di endpoint produksi; aman dari sisi data, tetapi sebaiknya dihapus (wakaf juga masih memiliki, dengan kunci berbahasa Indonesia — lihat 06).

---

<a id="finance-kpis"></a>
## Dashboard Keuangan — KPI (Penerimaan, Penyaluran, Saldo, Otorisasi tertunda)

| Item | Nilai |
|---|---|
| Menu key | `dashboard.overview` / `dashboard.finance` (`web-vue/src/shared/constants/menu-keys.ts:2-6`) |
| Route FE + view | `/` (`dashboard`, `DashboardView.vue`, kartu KPI `:49`) dan `/dashboard/finance` (`dashboard-finance`, `DashboardFinanceView.vue:73`) — `modules/finance/routes.ts:7-9,24-27` |
| Endpoint BFF | `GET /api/finance/dashboard/finance/kpis?month&year&branch` (`bff-api/…/dashboard.py:206-209`); `_FINANCE = require_any_menu("dashboard.overview","dashboard.finance", action="view")` (`:28`) |
| Scope cabang | `_branch_proxy` → `_dashboard_branch(request, branch)` (`:122-129,46-62`): `single` → `primary_branch` (param lain → 403 `BRANCH_DENIED`); `all` → param `branch` atau `primary_branch` atau `"001"` (`ALL` diperlakukan sebagai kosong = default, **bukan** seluruh cabang). Cabang efektif ditulis kembali ke `data.branch` (`:111-118`) |
| Endpoint report-api | `GET /api/finance/dashboard/finance/kpis` → `finance_kpis` (`router.py:57-61`) → `get_finance_kpis` (`service.py:291-314`) |
| Filter → bind | `month`→ periode (`$1…`), `year`; `branch` → klausa cabang. Periode lalu dihitung `_prev_month` |
| Urutan / paginasi | Satu objek; tanpa paginasi. Auto-load saat buka halaman + saat filter berubah |

**SQL berurutan** (setelah `SELECT 1`; keempat tugas dijalankan **paralel** lewat `asyncio.gather`, `service.py:296-301`):

1. `DF.1` dengan `keys = {prev, cur}` → `$1=min`, `$2=max`, `$3=branch` (`_sum_fund_range`, `:78-95`)
2. `DF.2` idem (`_sum_dist_range`, `:98-115`)
3. `DF.3` (`_balance_total`, `:118-128`)
4. `DF.4` (`_authorization_pending`, `:131-141`)

Respons: `collection` & `distribution` = total bulan berjalan + `delta_pct` vs bulan lalu; `balance` = DF.3; `authorization_pending` = DF.4 (`:306-313`).

**View DWH**: [`dwh.v_dashboard_fund_monthly`](#view-v_dashboard_fund_monthly), [`dwh.v_dashboard_dist_monthly`](#view-v_dashboard_dist_monthly) (`infra/db/migrations/dwh/v_dashboard_branch.sql`). Tabel dasar: lihat `#view-dwh`. `transaction.cashaccountall` = view legacy (`financialaccount` ⋈ `cashaccount`; DDL: `docs/reference/datadictionary/ddl_all_schema.sql:17375-17389`).

**Catatan review**
- ⚠ **Konsistensi angka lintas dashboard**: Keuangan memakai `v_dashboard_*` (tanpa filter `authstatus`, hanya `currencycode='IDR'`, INNER JOIN `donor`/`productaccount`/`branch`), sedangkan Penghimpunan memakai `v_collection` dengan `authstatus='T'`. Total "penerimaan" bulan yang sama bisa berbeda; perlu perbandingan ke DB (lihat juga [#kpis](#kpis)).
- ⚠ `authorization_pending` menghitung `transaction.transaction.authstatus='O'` (alur legacy). Alur baru menyimpan pengajuan di `otorisasi.submission` (PENDING) sebelum ada baris transaksi, sehingga angka ini kemungkinan tidak mencerminkan antrean otorisasi saat ini (bandingkan dengan [#queue](#queue) yang memakai `otorisasi.submission`). Verifikasi nilai `authstatus` yang ada di DB.
- ⚠ Saldo (DF.3) menjumlah `balance` semua rekening `status='A'` lintas valuta tanpa konversi; tanda/pembulatan mengikuti kolom sumber (`float()`).
- Filter periode `(fund_year*12+fund_month) BETWEEN` memaksa pembacaan view teragregasi dengan predikat pada ekspresi; ⚠ belum ada ukuran `EXPLAIN` (header migrasi hanya memberi contoh uji).

---

<a id="finance-trend"></a>
## Dashboard Keuangan — Tren 6 bulan (Penerimaan vs Penyaluran)

| Item | Nilai |
|---|---|
| Menu key / route FE | sama dengan [#finance-kpis](#finance-kpis); FE `DashboardView.vue:52`, `DashboardFinanceView.vue:78` |
| Endpoint BFF | `GET /api/finance/dashboard/finance/trend?month&year&branch` (`bff-api/…/dashboard.py:212-215`), gate `_FINANCE`, scope cabang = `_dashboard_branch` |
| Endpoint report-api | `GET …/finance/trend` (`router.py:64-68`) → `get_finance_trend` (`service.py:317-320`) → `_trend_6month` (`:152-166`) |
| Filter → bind | `month,year` → 6 pasangan bulan (`_last_6_months`, `:40-50`) → `min/max(keys)`; `branch` → `$3` |
| Urutan / paginasi | 6 titik lama→baru, bulan kosong = 0; tanpa paginasi |

**SQL berurutan** (paralel, `asyncio.gather` `:155-158`): `DF.1` lalu `DF.2` dengan `keys` = 6 bulan terakhir (2 query rentang tunggal, bukan 12 query).

**View DWH**: `v_dashboard_fund_monthly`, `v_dashboard_dist_monthly`.

**Catatan review**: sama dengan finance-kpis (tanpa `authstatus`; kunci periode berbasis `actualdate`). Bulan di luar data tidak diisi oleh SQL — diisi 0 di Python (`:159-165`).

---

<a id="finance-asnaf"></a>
## Dashboard Keuangan — Distribusi Asnaf

| Item | Nilai |
|---|---|
| Menu key / route FE | `dashboard.overview`/`dashboard.finance`; dipanggil `DashboardView.vue:55` (Overview). `DashboardFinanceView.vue` tidak memanggil widget ini |
| Endpoint BFF | `GET /api/finance/dashboard/finance/asnaf?month&year&branch` (`bff-api/…/dashboard.py:218-221`), gate `_FINANCE` |
| Scope cabang | `_dashboard_branch` (satu cabang efektif) |
| Endpoint report-api | `GET …/finance/asnaf` (`router.py:71-75`) → `get_finance_asnaf` (`service.py:323-326`) → `_asnaf_dist` (`:169-181`) |
| Filter → bind | `month=$1`, `year=$2`, `branch=$3` |
| Urutan | `ORDER BY cnt DESC` |

**SQL**: `DF.5`.

**View DWH**: [`dwh.v_dashboard_ashnaf_monthly`](#view-v_dashboard_ashnaf_monthly).

**Catatan review**
- ⚠ Nilai `count` = `COUNT(a.ashnaf)` = **jumlah baris `accounttransactionitem`** bertipe `'Z'`, bukan jumlah mustahiq unik maupun nominal. Label FE perlu dicek agar tidak disalahartikan.
- Tanpa filter `authstatus`.

---

<a id="finance-budget"></a>
## Dashboard Keuangan — Anggaran per Pemilik Anggaran

| Item | Nilai |
|---|---|
| Menu key / route FE | `dashboard.overview`/`dashboard.finance`; `DashboardView.vue:58`, `DashboardFinanceView.vue:83` |
| Endpoint BFF | `GET /api/finance/dashboard/finance/budget?year&branch` (`bff-api/…/dashboard.py:224-227`), gate `_FINANCE` |
| Scope cabang | `_dashboard_branch` |
| Endpoint report-api | `GET …/finance/budget` (`router.py:78-81`) → `get_finance_budget` (`service.py:329-332`) → `_budget_list` (`:184-212`) |
| Filter → bind | `year=$1` (dari `resolve_period(None, year)`), `branch=$2` |
| Urutan / limit | `ORDER BY budget DESC LIMIT 8` |

**SQL**: `DF.6`.

**View DWH**: [`dwh.v_dashboard_budget_yearly`](#view-v_dashboard_budget_yearly).

**Catatan review**
- Hanya 8 pemilik anggaran terbesar yang tampil (potong tanpa indikator "lainnya").
- `pct` dibatasi 999 (`service.py:53-56`); `budget ≤ 0` → 0.
- Realisasi = `SUM(budgettransaction)` atas anggaran periode tahunan (`R` = pengurang, memakai `ekuivalenamount` bertipe `double precision` — ⚠ pembulatan float). View ini sengaja **tidak paritas** dengan view legacy (legacy menggandakan anggaran 12×; lihat header `v_dashboard_branch.sql:23-27`).
- Menggabungkan `branch_code` `COALESCE(bd.branchcode,'')`: anggaran tanpa cabang tidak pernah muncul pada filter cabang.

---

<a id="finance-account"></a>
## Dashboard Keuangan — Saldo Rekening

| Item | Nilai |
|---|---|
| Menu key / route FE | `dashboard.overview`/`dashboard.finance`; `DashboardFinanceView.vue:86` |
| Endpoint BFF | `GET /api/finance/dashboard/finance/account` dan alias `/finance/rekening` (`bff-api/…/dashboard.py:230-234`), gate `_FINANCE` |
| Scope cabang | `_dashboard_branch` (H5: single hanya rekening cabangnya, `service.py:216`) |
| Endpoint report-api | `GET …/finance/account` (`router.py:84-86`) → `get_finance_account` (`service.py:335-338`) → `_account_list` (`:215-242`) |
| Filter → bind | `branch=$1` |
| Urutan | `CASE cashaccounttype WHEN 'B' THEN 1 WHEN 'G' THEN 2 ELSE 3 END, accountname` |

**SQL**: `DF.7`. Label tipe diterjemahkan di Python: `{"B":"Bank","G":"Kas Besar","K":"Kas Kecil"}` selain itu `"Lainnya"` (`service.py:69-73,237`).

**Tabel sumber**: `transaction.cashaccountall` ← `transaction.financialaccount` + `transaction.cashaccount` (DDL `ddl_all_schema.sql:17375-17389`).

**Catatan review**
- ⚠ **Kode tipe tidak cocok dengan data/dispatcher lain**: laporan kas memakai `A` = BANK, `R` = KAS CABANG, `P` = PETTY CASH (`finance/reports/service.py` — wakaf `:435`, zakat `:444`), dan dispatcher master menulis `cashaccounttype` `'A'` (bank, `finance/master/bank/service.py:339-342`) serta `'R'`/`'P'` (kas cabang / kas kecil, `cash_authz.py:380-386`; lihat [dispatcher/03](../dispatcher/03-finance-master-budget-period.md)). Dashboard memetakan `B`/`G`/`K`. Bila DB memakai `A`/`R`/`P`, semua rekening tampil "Lainnya" dan urutan `CASE` tidak berfungsi. **Verifikasi ke DB**: `SELECT DISTINCT cashaccounttype FROM transaction.cashaccount`.
- Tanpa `LIMIT`; jumlah rekening per cabang diasumsikan kecil.

---

<a id="fund-distribution-kpis"></a>
## Dashboard Penyaluran (Keuangan) — KPI

| Item | Nilai |
|---|---|
| Menu key | `dashboard.distribution` |
| Route FE + view | `/dashboard/distribution` (`dashboard-distribution`, `DashboardDistributionView.vue:42`; `routes.ts:30-33`) |
| Endpoint BFF | `GET /api/finance/dashboard/fund-distribution/kpis?month&year&branch` (`bff-api/…/dashboard.py:237-243`), `_DISTRIBUTION = require_any_menu("dashboard.distribution", action="view")` (`:29`); scope `_dashboard_branch` |
| Endpoint report-api | `GET …/fund-distribution/kpis` (`router.py:89-93`) → `get_fund_distribution_kpis` (`service.py:341-359`) |
| Filter → bind | `month,year`; `branch` |

**SQL berurutan** (paralel, `asyncio.gather` `:345-349`): `DF.2` (keys = {bulan lalu, bulan ini}) → `DF.9` (`_mustahiq_count`, `:273-284`) → `DF.4` (`_authorization_pending`).

**View DWH**: `v_dashboard_dist_monthly`, `v_dashboard_ashnaf_monthly`.

**Catatan review**
- ⚠ KPI "mustahiq" = `SUM(count_ashnaf)` = jumlah baris item penyaluran (komentar kode: "Approx"), **bukan** `COUNT(DISTINCT mustahiq)`. Seorang mustahiq yang menerima beberapa kali dihitung berkali-kali.
- ⚠ `authorization_pending` = `authstatus='O'` (lihat catatan finance-kpis).

---

<a id="fund-distribution-budget"></a>
## Dashboard Penyaluran (Keuangan) — Anggaran

| Item | Nilai |
|---|---|
| Menu key / route FE | `dashboard.distribution`; `DashboardDistributionView.vue:45` |
| Endpoint BFF | `GET /api/finance/dashboard/fund-distribution/budget?year&branch` (`bff-api/…/dashboard.py:246-252`), gate `_DISTRIBUTION`, scope `_dashboard_branch` |
| Endpoint report-api | `GET …/fund-distribution/budget` (`router.py:96-99`) → `get_fund_distribution_budget` (`service.py:362-365`) → `_budget_list` |

**SQL**: `DF.6` — **sama dengan** [#finance-budget](#finance-budget) (fungsi `_budget_list` yang sama; tanpa pembeda).

**Catatan review**: tidak ada pembeda terhadap widget anggaran Keuangan — berisi data identik.

---

<a id="fund-distribution-memo"></a>
## Dashboard Penyaluran (Keuangan) — Memo Realisasi Terbaru

| Item | Nilai |
|---|---|
| Menu key / route FE | `dashboard.distribution`; `DashboardDistributionView.vue:48` |
| Endpoint BFF | `GET /api/finance/dashboard/fund-distribution/memo?branch` (`bff-api/…/dashboard.py:255-258`), gate `_DISTRIBUTION`, scope `_dashboard_branch` |
| Endpoint report-api | `GET …/fund-distribution/memo` (`router.py:102-104`) → `get_fund_distribution_memo` (`service.py:368-371`) → `_recent_memo` (`:245-270`) |
| Filter → bind | `branch=$1` |
| Urutan / limit | `ORDER BY realmemodate DESC NULLS LAST LIMIT 5` |

**SQL**: `DF.8`.

**Tabel sumber**: `program.realizationmemo` (langsung, tanpa view DWH).

**Catatan review**: tanpa filter periode (5 memo terbaru sepanjang masa); memo tanpa `branchcode` tidak tampil bila filter cabang aktif.

---

<a id="consolidated"></a>
## Dashboard Konsolidasi — KPI / Tren / Asnaf / Anggaran (seluruh cabang)

| Item | Nilai |
|---|---|
| Menu key | `dashboard.consolidated` **dan** `branch_access='all'` |
| Route FE + view | `/dashboard/consolidated` (`dashboard-consolidated`, `DashboardConsolidatedView.vue`; `routes.ts:12-22`, `meta.branch_access: 'all'`); pemanggilan `:47-62` |
| Endpoint BFF | `GET /api/finance/dashboard/consolidated/{kpis,trend,asnaf,budget}` (`bff-api/…/dashboard.py:263-284`); `_CONSOLIDATED = require_menu("dashboard.consolidated", action="view")` (`:34`); `_consolidated_proxy` → `_require_all_access` (403 `BRANCH_DENIED` bila bukan `all`, `:65-73,132-138`) |
| Scope cabang | **Sengaja tanpa `branch`**: BFF memanggil report-api tanpa param cabang; param `branch` dari klien tidak dibaca (`:137`) |
| Endpoint report-api | memakai **endpoint finance yang sama**: `kpis`→`/finance/kpis` (`:266`), `trend`→`/finance/trend` (`:272`), `asnaf`→`/finance/asnaf` (`:278`), `budget`→`/finance/budget` (`:284`) |
| Filter → bind | `month`,`year`; `branch = None` → tanpa klausa cabang |

**SQL berurutan**: identik dengan [#finance-kpis](#finance-kpis) (`DF.1`,`DF.2`,`DF.3`,`DF.4`), [#finance-trend](#finance-trend) (`DF.1`,`DF.2`), [#finance-asnaf](#finance-asnaf) (`DF.5`), [#finance-budget](#finance-budget) (`DF.6`) **dalam bentuk tanpa klausa `[ AND … ]`** (seluruh cabang, argumen cabang tidak dikirim).

**Catatan review**
- Kontrol akses ganda (menu + `branch_access='all'`) di BFF — sesuai desain A11. Report-api sendiri hanya dilindungi token internal; param `branch` kosong = seluruh cabang bagi pemanggil mana pun yang memegang token.
- ⚠ Pada KPI konsolidasi `balance` menjumlah semua rekening (tanpa konversi valuta) dan `authorization_pending` memakai `authstatus='O'` (lihat finance-kpis).
- Widget "Anggaran" konsolidasi: `GROUP BY owner_id, owner_name` melintas cabang; `LIMIT 8` tetap berlaku.

---

<a id="consolidated-by-branch"></a>
## Dashboard Konsolidasi — Ringkasan per Cabang

| Item | Nilai |
|---|---|
| Menu key | `dashboard.consolidated` + `branch_access='all'` |
| Route FE + view | `/dashboard/consolidated`; `DashboardConsolidatedView.vue:62` (`byBranchQ`) |
| Endpoint BFF | `GET /api/finance/dashboard/consolidated/by-branch?month&year` (`bff-api/…/dashboard.py:287-292`), `_CONSOLIDATED` + `_require_all_access` |
| Endpoint report-api | `GET /api/finance/dashboard/consolidated/by-branch` (`router.py:109-112`) → `get_consolidated_by_branch` (`service.py:376-442`) |
| Filter → bind | `key = year*12+month` → `$1` pada DF.10/DF.11; tanpa cabang |
| Urutan | Cabang master berurutan `branchcode`, lalu cabang yang hanya muncul di data (`service.py:425-429`) |

**SQL berurutan** (kelimanya dijalankan paralel, `asyncio.gather` `:381-419`):

```sql
-- DF.10 (service.py:383) daftar cabang master
SELECT branchcode, branchname FROM transaction.branch ORDER BY branchcode
```

```sql
-- DF.11 (service.py:386-392) penghimpunan bulan terpilih per cabang   $1 = year*12+month
SELECT branch_code, COALESCE(SUM(fund_amount), 0) AS total
FROM dwh.v_dashboard_fund_monthly
WHERE (fund_year * 12 + fund_month) = $1
GROUP BY branch_code
```

```sql
-- DF.12 (service.py:395-401) penyaluran bulan terpilih per cabang   $1 = year*12+month
SELECT branch_code, COALESCE(SUM(dist_amount), 0) AS total
FROM dwh.v_dashboard_dist_monthly
WHERE (dist_year * 12 + dist_month) = $1
GROUP BY branch_code
```

```sql
-- DF.13 (service.py:404-410) saldo per cabang
SELECT branchcode, COALESCE(SUM(balance), 0) AS total
FROM transaction.cashaccountall
WHERE status = 'A'
GROUP BY branchcode
```

```sql
-- DF.14 (service.py:412-418) transaksi menunggu otorisasi per cabang
SELECT branchcode, COUNT(*) AS total
FROM transaction.transaction
WHERE authstatus = 'O'
GROUP BY branchcode
```

Penggabungan di Python (`:420-441`): kamus per `branch_code` → `BranchSummaryItem`; cabang yang tidak ada di master tetap ditampilkan.

**View DWH**: `v_dashboard_fund_monthly`, `v_dashboard_dist_monthly`.

**Catatan review**: DF.13/DF.14 agregasi seluruh tabel tanpa filter periode (saldo = posisi terkini; ⚠ DF.14 `authstatus='O'` — lihat finance-kpis). DF.10 mengambil semua cabang termasuk nonaktif (berbeda dengan wakaf yang memfilter `isactive='T'` pada daftar filter).

---

# Bagian B — Dashboard Penghimpunan (report-api `fundraising/dashboard`)

BFF: `bff-api/app/modules/fundraising/dashboard.py` (prefix `/api/fundraising/dashboard`). Report-api: `report-api/app/modules/fundraising/dashboard/router.py` (prefix `/fundraising/dashboard`, `:20`) + `service.py`. FE: komponen bersama `shared/components/collection-dashboard/` — dipakai oleh `/dashboard/collection` (`DashboardCollectionView.vue:11`, menu key `dashboard.collection`, `modules/finance/routes.ts:36-39`) dan halaman awal modul `/fundraising` (`fundraising/views/DashboardView.vue:15`, **tanpa** `meta.menu_key`; komponen tampil `v-if auth.hasMenu('dashboard.collection')`, `fundraising/routes.ts:5-10`). Pemanggilan: `useCollectionDashboard.ts:44-56`.

**Scope cabang BFF** (`_resolve_branch`, `bff-api/…/fundraising/dashboard.py:55-73`):

| Kondisi sesi | `branch` klien | Hasil ke report-api |
|---|---|---|
| `all` | kosong / `ALL` | `None` → **seluruh cabang** |
| `all` | kode valid (`^[A-Za-z0-9]{1,20}$`) | kode itu; selain itu 422 |
| `single` | kosong / `ALL` / = `primary_branch` | `primary_branch` (dipaksa) |
| `single` | kode lain | 403 `BRANCH_DENIED` |
| `single` tanpa `primary_branch` | – | 403 `BRANCH_DENIED` |

## Blok SQL bersama dashboard Penghimpunan (FR.*)

Rujukan `file:baris` = `report-api/app/modules/fundraising/dashboard/service.py`. Konstanta `POSTED = 'T'` (`:56`), `_NOT_DEFAULT_DONOR = "donorid NOT IN (SELECT donor_id FROM dwh.v_fund_donor WHERE is_default_donor)"` (`:69`).

**Sumber hybrid** `_hybrid_source(start, end, cutoff, branch, first_param)` (`:183-210`) membentuk subquery `(d TIMESTAMP, fund_entity INT, amount NUMERIC)` dari dua fragmen yang digabung `UNION ALL`:

```sql
-- FR.A (service.py:196-199) fragmen RINGKASAN HARIAN — hanya bila ada rentang hari < cutoff
--   $n = tanggal awal (date), $n+1 = tanggal akhir eksklusif (date), [$n+2 = branch]
SELECT CAST(actual_date AS TIMESTAMP) AS d, fund_entity, amount
FROM dwh.agg_collection_daily
WHERE actual_date >= $n AND actual_date < $n+1  [ AND branch_code = $n+2 ]
```

```sql
-- FR.L (service.py:205-207) fragmen LIVE — hanya bila ada rentang hari >= cutoff (atau cutoff kosong)
--   $m = awal (timestamp), $m+1 = akhir eksklusif, [$m+2 = branch]; 'T' = POSTED
SELECT actualdate AS d, COALESCE(fund_entity, 0) AS fund_entity, CAST(amount AS NUMERIC) AS amount
FROM dwh.v_collection
WHERE authstatus = 'T' AND actualdate >= $m AND actualdate < $m+1  [ AND branch_code = $m+2 ]
```

`split_range` (`:166-180`): cutoff `None` → seluruhnya FR.L; selain itu FR.A untuk `[start, min(end,cutoff))`, FR.L untuk `[max(start,cutoff), end)`. `$m` = `$n+2` (tanpa cabang) atau `$n+3` (dengan cabang) (`:193-209`). **FR.S** = `FR.A UNION ALL FR.L` (atau salah satu).

```sql
-- FR.M (service.py:216-218) meta ringkasan harian (pool DWH); gagal/kosong → cutoff None
SELECT cutoff_date, refreshed_at FROM dwh.agg_collection_daily_meta WHERE id = 1
```

---

<a id="kpis"></a>
## Dashboard Penghimpunan — KPI (Realisasi, Target, Transaksi, Donatur baru)

| Item | Nilai |
|---|---|
| Menu key | `dashboard.collection` |
| Route FE + view | `/dashboard/collection` (`DashboardCollectionView.vue` → `CollectionDashboard`) dan `/fundraising` (modul); `useCollectionDashboard.ts:44` |
| Endpoint BFF | `GET /api/fundraising/dashboard/kpis?month&year&branch` (`bff-api/…/fundraising/dashboard.py:115-118`), gate `require_menu("dashboard.collection", action="view")` (`:43`); scope `_resolve_branch` |
| Endpoint report-api | `GET /api/fundraising/dashboard/kpis` (`router.py:34-37`) → `get_kpis` (`service.py:231-311`) |
| Filter → bind | `month,year` → batas periode `period_bounds` (`:89-101`): `start`, `end` (eksklusif), `prev_start`, `ytd_start`, `trend_start` |
| Urutan / paginasi | Satu objek; auto-load + reload saat filter bulan/tahun/cabang berubah |

**SQL berurutan**: `SELECT 1` (`ping_dwh`) → `FR.M` → empat tugas paralel `asyncio.gather` (`:287`):

```sql
-- FR.K1 (service.py:243-252) realisasi bulan ini / bulan lalu / YTD dari sumber hybrid
--   $1 = start, $2 = end, $3 = prev_start, $4 = ytd_start, FR.S dengan first_param = 5
--   rentang scan = [min(prev_start, ytd_start), end)
SELECT
  COALESCE(SUM(amount) FILTER (WHERE d >= $1 AND d < $2), 0) AS realized,
  COALESCE(SUM(amount) FILTER (WHERE d >= $3 AND d < $1), 0) AS prev_realized,
  COALESCE(SUM(amount) FILTER (WHERE d >= $4 AND d < $2), 0) AS ytd_realized
FROM ( <FR.S> ) src
```

```sql
-- FR.K2 (service.py:257-265) jumlah transaksi & donatur unik — LIVE (DISTINCT lintas baris), bulan terpilih
--   $1 = start, $2 = end, [$3 = branch (cabang TRANSAKSI)]
SELECT
  COUNT(DISTINCT transactionno) AS trx_count,
  COUNT(DISTINCT donorid) FILTER (WHERE donorid NOT IN (SELECT donor_id FROM dwh.v_fund_donor WHERE is_default_donor)) AS unique_donors
FROM dwh.v_collection
WHERE authstatus = 'T' AND actualdate >= $1 AND actualdate < $2  [ AND branch_code = $3 ]
```

```sql
-- FR.K3 (service.py:272-276) target tahunan — HANYA bila branch is None (target global); year = $1
SELECT COALESCE(SUM(target_amount), 0) AS total
FROM dwh.v_fund_collection_target WHERE period_year = $1
```

```sql
-- FR.K4 (service.py:280-285) donatur baru bulan terpilih — cabang DONOR (bukan cabang transaksi)
--   $1 = start.date(), $2 = end.date(), [$3 = branch]
SELECT COUNT(*) AS total FROM dwh.v_fund_donor
WHERE NOT is_default_donor AND join_date >= $1 AND join_date < $2  [ AND branch_code = $3 ]
```

Hasil: `realized` (+`delta_pct` vs bulan lalu), `target` (`available = branch is None and year_target > 0`; `achievement_pct = ytd/target`), `transactions` (`count`, `unique_donors`, `average_amount = realized/count`), `new_donors`, `data_as_of` = `refreshed_at` meta (`:291-311`).

**View / tabel DWH**: [`dwh.agg_collection_daily` (+`_meta`)](#view-agg_collection_daily), [`dwh.v_collection`](#view-v_collection), [`dwh.v_fund_collection_target`](#view-v_fund_collection_target), [`dwh.v_fund_donor`](#view-v_fund_donor).

**Catatan review**
- **Hybrid ringkasan + live** (Addendum A): angka hari ini selalu live; hari < `cutoff_date` dari ringkasan yang di-rebuild penuh tiap 600 dtk (default; env `COLLECTION_DAILY_REFRESH_SECONDS`, `api-python/app/modules/dwh_refresh/service.py:20-35`). ⚠ Transaksi yang berstatus `'T'` **setelah** refresh dengan `actualdate` < cutoff (back-dated, atau donasi `'F'` yang dikonfirmasi belakangan) baru terlihat setelah refresh berikutnya; `data_as_of` memberi tahu pengguna.
- ⚠ `agg_collection_daily.branch_code` bertipe `VARCHAR(5)` sedangkan validasi API/BFF menerima kode cabang sampai 20 karakter (komentar `router.py:28`: `transaction.branch.branchcode varchar(20)`). `transaction.transaction.branchcode` bertipe `varchar(5)` (`docs/reference/datadictionary/transaction.md`), sehingga risiko kecil; namun bila `transactionitem.branchcode` memuat kode >5 karakter, fungsi refresh akan gagal. Verifikasi panjang kode cabang di DB.
- ⚠ `is_default_donor` di `v_fund_donor` bernilai `NULL` bila parameter `DEF_DONOR` tidak ada di `transaction.parameterglobal`; `WHERE NOT is_default_donor` (FR.K4, top donatur) lalu menghasilkan 0 baris. Pastikan parameter tersedia.
- FR.K2 dan `top-donors` membaca `v_collection` **live** untuk satu bulan penuh (tanpa ringkasan) — biaya sebanding volume transaksi bulan tersebut; subselect `v_fund_donor` mengevaluasi view dengan banyak LEFT JOIN. ⚠ belum diukur.
- Perbedaan arti cabang: `realized/transactions` memakai **cabang transaksi** (`v_collection.branch_code = i.branchcode`), `new_donors` memakai **cabang donor** (`v_fund_donor.branch_code = donor.branchcode`) — keduanya sengaja berbeda (docstring `:11-13`).
- Hanya `authstatus='T'` dihitung (D3); amount bertanda (C = +, D = −).
- PII: tidak ada nama donatur pada widget ini; log tidak memuat nama (`:15`).

---

<a id="trend"></a>
## Dashboard Penghimpunan — Tren 12 Bulan

| Item | Nilai |
|---|---|
| Menu key | `dashboard.collection` |
| Route FE + view | idem [#kpis](#kpis); `useCollectionDashboard.ts:45` |
| Endpoint BFF | `GET /api/fundraising/dashboard/trend?month&year&branch` (`bff-api/…/fundraising/dashboard.py:121-124`); gate `dashboard.collection`; scope `_resolve_branch` |
| Endpoint report-api | `GET …/trend` (`router.py:40-43`) → `get_trend` (`service.py:314-349`) |
| Filter → bind | rentang `[trend_start, end)` (12 bulan berakhir pada bulan terpilih); `year` & tahun awal untuk target |
| Urutan | 12 bucket lama→baru (`build_trend_buckets`, `:132-148`), bulan kosong = 0 |

**SQL berurutan**: `SELECT 1` → `FR.M` → dua query paralel (`:322-342`):

```sql
-- FR.T1 (service.py:324-332) realisasi per bulan dari sumber hybrid; FR.S dengan first_param = 1
--   rentang = [trend_start, end)
SELECT CAST(EXTRACT(YEAR FROM d) AS INTEGER) AS y,
       CAST(EXTRACT(MONTH FROM d) AS INTEGER) AS m,
       SUM(amount) AS realized
FROM ( <FR.S> ) src
GROUP BY 1, 2
```

```sql
-- FR.T2 (service.py:334-341) target per tahun   $1 = tahun awal tren, $2 = year
SELECT period_year AS y, COALESCE(SUM(target_amount), 0) AS total
FROM dwh.v_fund_collection_target
WHERE period_year IN ($1, $2)
GROUP BY 1
```

Target bulanan = `year_target/12` (dihitung Python) hanya bila `branch is None` dan target > 0 (`:144`).

**View / tabel DWH**: `agg_collection_daily`, `v_collection`, `v_fund_collection_target`.

**Catatan review**: FR.T2 dijalankan walau `branch` terisi (hasil dibuang di Python); target dianggap rata 1/12 per bulan (bukan target bulanan sebenarnya). Catatan hybrid sama dengan [#kpis](#kpis).

---

<a id="composition"></a>
## Dashboard Penghimpunan — Komposisi Dana (Zakat/Infaq/Wakaf/Amil/Non Halal)

| Item | Nilai |
|---|---|
| Menu key | `dashboard.collection` |
| Route FE + view | idem; `useCollectionDashboard.ts:46` |
| Endpoint BFF | `GET /api/fundraising/dashboard/composition?month&year&branch` (`bff-api/…/fundraising/dashboard.py:127-130`) |
| Endpoint report-api | `GET …/composition` (`router.py:46-49`) → `get_composition` (`service.py:352-378`) |
| Filter → bind | rentang `[start, end)` bulan terpilih; cabang |
| Urutan | `ORDER BY fund_entity` |

**SQL berurutan**: `SELECT 1` → `FR.M` →

```sql
-- FR.C1 (service.py:359-365) nominal per jenis dana bulan terpilih; FR.S dengan first_param = 1
SELECT fund_entity, SUM(amount) AS amount
FROM ( <FR.S> ) src
GROUP BY fund_entity
ORDER BY fund_entity
```

Label (Python, `:61`): `1 Zakat, 2 Infaq, 3 Wakaf, 4 Amil, 5 Non Halal`, lainnya (termasuk `0` hasil `COALESCE`) = "Lainnya". `share_pct = amount/total×100` (`:110-113`).

**View / tabel DWH**: `agg_collection_daily`, `v_collection`.

**Catatan review**: `fund_entity` NULL dipetakan 0 → "Lainnya" (konsisten dengan refresh). Persentase dihitung terhadap total yang bisa bernilai negatif/campuran bila ada koreksi (D) besar — ⚠ edge.

---

<a id="top-donors"></a>
## Dashboard Penghimpunan — Top 10 Donatur

| Item | Nilai |
|---|---|
| Menu key | `dashboard.collection` **dan** `fundraising.report.top-donor` (nama donatur = PII, D7) |
| Route FE + view | idem; `useCollectionDashboard.ts:47-50,loadTopDonors` — 403 `MENU_DENIED` → widget disembunyikan (`topDonorsDenied`) |
| Endpoint BFF | `GET /api/fundraising/dashboard/top-donors?month&year&branch&limit` (`bff-api/…/fundraising/dashboard.py:133-138`); dua gate (`:136`); `limit` 1–10 (`:52`); scope `_resolve_branch` |
| Endpoint report-api | `GET …/top-donors` (`router.py:52-56`) → `get_top_donors` (`service.py:381-425`) |
| Filter → bind | `limit` di-clamp `1..MAX_TOP_LIMIT=10` (`:384`) |
| Urutan | `ORDER BY t.amount DESC, t.donorid ASC` |

**SQL** (satu statement; `[ ]` bila `branch` terisi, `$7`):

```sql
-- FR.D1 (service.py:389-413) Top donatur bulan terpilih + pembanding bulan lalu
--   $1 = start, $2 = end, $3 = limit, $4 = prev_start, $5 = start.date(), $6 = end.date(), [$7 = branch]
WITH cur AS (
  SELECT donorid, SUM(amount) AS amount, COUNT(DISTINCT transactionno) AS trx_count
  FROM dwh.v_collection
  WHERE authstatus = 'T' AND actualdate >= $1 AND actualdate < $2  [ AND branch_code = $7 ]
    AND donorid IS NOT NULL
  GROUP BY donorid
), top AS (
  SELECT c.donorid, c.amount, c.trx_count FROM cur c
  JOIN dwh.v_fund_donor d ON d.donor_id = c.donorid
  WHERE NOT d.is_default_donor AND c.amount > 0
  ORDER BY c.amount DESC, c.donorid ASC LIMIT $3
), prev AS (
  SELECT donorid, SUM(amount) AS prev_amount FROM dwh.v_collection
  WHERE authstatus = 'T' AND actualdate >= $4 AND actualdate < $1  [ AND branch_code = $7 ]
    AND donorid IN (SELECT donorid FROM top)
  GROUP BY donorid
)
SELECT t.donorid AS donor_id, d.donor_name, d.donor_type, t.amount, t.trx_count,
       COALESCE(p.prev_amount, 0) AS prev_amount,
       COALESCE(d.join_date >= $5 AND d.join_date < $6, FALSE) AS is_new
FROM top t
JOIN dwh.v_fund_donor d ON d.donor_id = t.donorid
LEFT JOIN prev p ON p.donorid = t.donorid
ORDER BY t.amount DESC, t.donorid ASC
```

Tren per donatur (Python `classify_donor_trend`, `:122-129`): `new` (join_date dalam bulan), `up`/`down`/`same` vs `prev_amount`.

**View / tabel DWH**: `v_collection` (live, **tanpa** ringkasan), `v_fund_donor`.

**Catatan review**
- PII (nama donatur): digerbang menu `fundraising.report.top-donor` di BFF; report-api sendiri tidak memeriksa menu (hanya token internal). Nama tidak dicatat ke log.
- `cur` memindai satu bulan `v_collection` live; `donorid` dari `accounttransactionitem` — donatur `NULL` (transaksi non-donor) diabaikan. Donatur default ("Hamba Allah") dikecualikan (D4).
- ⚠ Lihat catatan `is_default_donor` NULL pada [#kpis](#kpis).

---

<a id="queue"></a>
## Dashboard Penghimpunan — Antrean Kerja

| Item | Nilai |
|---|---|
| Menu key | `dashboard.collection`; **per sumber** BFF memeriksa `has_menu(view)`: `finance.monitoring.authorization` → `include_submissions`, `finance.upload.collection.approve` → `include_batches`, `fundraising.donation.confirm` → `include_donation_confirm` (`bff-api/…/fundraising/dashboard.py:37-41,141-148`) |
| Route FE + view | idem; `useCollectionDashboard.ts:51-53` (tanpa `month/year`) |
| Endpoint BFF | `GET /api/fundraising/dashboard/queue?branch` (`bff-api/…/fundraising/dashboard.py:141-148`); flag dari klien **tidak** diteruskan |
| Endpoint report-api | `GET …/queue?branch&include_submissions&include_batches&include_donation_confirm` (`router.py:59-67`) → `get_queue` (`service.py:487-516`) |
| Filter → bind | `branch` (kolom beda per sumber); flag menentukan sumber mana yang dieksekusi |
| Isolasi galat | tiap sumber dibungkus `guarded`: gagal → `error=True` pada sumbernya, respons tetap 200 (`:497-504`) |

**SQL berurutan** (`SELECT 1` pada pool bisnis lalu tiga sumber paralel `asyncio.gather`, hanya yang `include_*` aktif):

```sql
-- FR.Q1 (service.py:435-443) antrean submission otorisasi penghimpunan   [$1 = branch]
SELECT COUNT(*) FILTER (WHERE status = 'PENDING') AS pending,
       COUNT(*) FILTER (WHERE status = 'PROCESSING') AS processing
FROM otorisasi.submission
WHERE entity_type IN ('penghimpunan', 'upload_penghimpunan')
  AND status IN ('PENDING', 'PROCESSING')  [ AND branch_code = $1 ]
```

```sql
-- FR.Q2 (service.py:453-462) antrean batch upload   [$1 = branch]
SELECT COUNT(*) FILTER (WHERE authstatus = 'P') AS pending,
       COUNT(*) FILTER (WHERE authstatus = 'Q') AS processing,
       COUNT(*) FILTER (WHERE authstatus = 'F') AS failed
FROM transaction.batchupload
WHERE batchuploadtype IN ('B', 'M') AND authstatus IN ('P', 'Q', 'F')  [ AND branchcode = $1 ]
```

```sql
-- FR.Q3 (service.py:471-481) donasi belum dikonfirmasi (authstatus 'F' dengan donor)   [$1 = branch]
SELECT COUNT(DISTINCT t.transactionid) AS total
FROM transaction.transaction t
WHERE t.authstatus = 'F'
  AND EXISTS (
    SELECT 1 FROM transaction.transactionitem x
    JOIN transaction.accounttransactionitem a ON a.transactionitemid = x.transactionitemid
    WHERE x.transactionid = t.transactionid AND x.mutationtype = 'C' AND a.donorid IS NOT NULL
  )  [ AND t.branchcode = $1 ]
```

**Tabel sumber**: `otorisasi.submission`, `transaction.batchupload`, `transaction.transaction`, `transactionitem`, `accounttransactionitem`.

**Catatan review**
- Sumber `FR.Q1` ini adalah antrean otorisasi yang sebenarnya (bandingkan `authorization_pending` `authstatus='O'` di dashboard Keuangan — ⚠ dua definisi "menunggu otorisasi" yang berbeda).
- Hak lihat per sumber diturunkan dari menu sesi (D8); user tanpa hak sumber tidak mendapat angkanya (objek `None`).
- Scope cabang: `branch=None` hanya untuk `branch_access='all'`.

---

<a id="hc-status"></a>
## Status Upload HC (widget pada Overview, Keuangan, dan Penghimpunan)

| Item | Nilai |
|---|---|
| Menu key | `dashboard.collection` ∨ `dashboard.finance` ∨ `dashboard.overview` (`_HC_STATUS = require_any_menu(…)`, `bff-api/…/fundraising/dashboard.py:45-47`) |
| Route FE + view | `/` (`DashboardView.vue:63`), `/dashboard/finance` (`DashboardFinanceView.vue:91`), penghimpunan (`useCollectionDashboard.ts:56`); reload saat tahun berubah (`DashboardView.vue:87`, `DashboardFinanceView.vue:116`) |
| Endpoint BFF | `GET /api/fundraising/dashboard/hc-status?year` (`:151-160`); BFF **menetapkan** `include_amounts=1` untuk semua pemegang menu (keputusan 2026-12-17); param klien (`include_amounts`, `branch`) tidak diteruskan |
| Scope cabang | **Tidak ada** (HC = total lembaga) |
| Endpoint report-api | `GET …/hc-status?year&include_amounts` (`router.py:70-73`) → `get_hc_status` (`service.py:577-647`) |
| Filter → bind | `year` (1900–2999); status bulan dari `today` (`hc_month_status`, `:542-551`) |
| Urutan | 12 bulan Jan–Des |

**SQL berurutan** (pool bisnis, setelah `SELECT 1`):

```sql
-- FR.H1 (service.py:558-561) SEMUA batch HC (tanpa WHERE); penyaringan periode dilakukan di Python
SELECT batchid, batchperioddesc, uploaddate, uploaduserid, transactiondate
FROM transaction.humancapitalbatch
```

```sql
-- FR.H2 (service.py:564-574) agregat item hanya untuk batch terpilih   $1 = daftar batchid
SELECT batchid,
       COUNT(*) AS employee_count,
       COUNT(*) FILTER (WHERE iscreateemployeedata = 'T') AS new_employee_count,
       COALESCE(SUM(COALESCE(amountzakat, 0) + COALESCE(amountinfaq, 0) + COALESCE(amountanakasuh, 0)
                    + COALESCE(amountanakyatim, 0) + COALESCE(amountwakaf, 0)
                    + COALESCE(amountqurban, 0)), 0) AS total_amount
FROM transaction.humancapitalbatchitem
WHERE batchid = ANY($1)
GROUP BY batchid
```

FR.H2 hanya dijalankan bila `by_period` tidak kosong (`:595-597`). Periode batch diparse dari `batchperioddesc` pola `PERIODE <BULAN_ID> <YYYY>` (`:526-539`), fallback ke bulan `transactiondate`.

**Catatan review**
- ⚠ FR.H1 membaca **seluruh** tabel batch HC tiap pemanggilan lalu menyaring di Python (jumlah baris kecil per bulan, tetapi tumbuh seiring waktu).
- Nominal & `uploaded_by` (user id pengunggah) tampil untuk semua pemegang menu dashboard — keputusan produk (docstring BFF `:11-12,154-158`), bukan lagi terbatas `branch_access='all'`.
- Satu batch per periode diasumsikan; bila ganda diambil `batchid` terbesar (`:586-589`).

---

# Bagian C — Dashboard Penyaluran modul (api-python, bukan report-api)

> ⚠ **Berbeda dari bagian lain**: dua endpoint ini hidup di **api-python** (`apps_zakat/api-python/app/modules/distribution/dashboard/`), memakai pool bisnis api-python dan membaca langsung tabel `program.*` (tanpa view DWH). BFF: `bff-api/app/modules/distribution/dashboard.py` (prefix `/api/distribution/dashboard`) via `get_api_python`.
> Halaman: `/distribution` (`distribution-dashboard`, `DashboardView.vue`, `distribution/routes.ts:4-10` — tanpa `meta.menu_key`); komponen `MemoPipelineKanban` tampil `v-if` hak `distribution.program.memo-regular` ∨ `…memo-non-regular` (`distribution/views/DashboardView.vue:11-18`). Kartu KPI "jumlah record" pada halaman yang sama memakai endpoint list modul lain (`distribution/dashboard.ts:6-13`, `CountKpiCard.vue:33`) — di luar cakupan dokumen ini.
> Bukan halaman yang sama dengan `/dashboard/distribution` (Bagian A, `dashboard.distribution`).

<a id="memo-pipeline"></a>
## Penyaluran — Kanban Pipeline Memo (`memo-pipeline`)

| Item | Nilai |
|---|---|
| Menu key | `distribution.program.memo-regular` ∨ `distribution.program.memo-non-regular` (`MEMO_REGULAR_KEY`/`MEMO_NON_REGULAR_KEY`, `distribution/components/dashboard/types.ts:39-40`) |
| Route FE + view | `/distribution` → `MemoPipelineKanban.vue` (`onMounted(load)` `:95`, reload saat filter berubah `:94`); `useMemoPipeline.ts:27` (default `date_from` = 1 Jan tahun ini, `date_to` = hari ini) |
| Endpoint BFF | `GET /api/distribution/dashboard/memo-pipeline?date_from&date_to&memo_type&branch_code` (`bff-api/…/distribution/dashboard.py:31-69`); `require_any_menu(memo-regular, memo-non-regular, action='view')` (`:34-36`) |
| Scope cabang | `single` → `branch_scope(request)` (`scope_branch = primary_branch`) dan `branch_code` = scope; param klien **diabaikan** (`:58-62`). `all` → `branch_code` klien bila ada (`:63-64`) |
| `memo_type` | BFF memaksa tipe sesuai hak menu (hanya regular → `'R'`, hanya non-regular → `'N'`, keduanya → apa adanya, `_allowed_memo_type` `:20-28,52`) |
| Endpoint api-python | `GET /api/distribution/dashboard/memo-pipeline` (`router.py:24-54`) → `service.get_memo_pipeline` (`service.py:122-159`) |
| Validasi | `date_from/date_to` wajib (422), format ISO, `date_to ≥ date_from`, rentang ≤ **366 hari**, `memo_type ∈ {R,N}` (`router.py:32-44`). `effective_branch = scope_branch or branch_code or None` (`:49`) |
| Urutan / limit | `ORDER BY stage, rn`; maksimal `ITEM_LIMIT = 50` kartu per kolom (`service.py:16,103`); `stage_count`/`stage_total` = total sebenarnya per kolom |

**SQL** (satu statement; fragmen `{extra}` dibangun dari placeholder `$n` konstanta kode — bukan input user, `service.py:44-53`):

```sql
-- MP.1 (distribution/dashboard/service.py:54-104) pipeline memo → kolom: memo | partial | awaiting_lpj | done
--   $1 = date_from, $2 = date_to,
--   [$3 = memo_type  → AND rm.realizationmemotype = $3]
--   [$3/$4 = branch_code → AND rm.branchcode = $n]   (nomor mengikuti ada/tidaknya memo_type)
WITH base AS (
  SELECT rm.realmemoid, rm.realmemonumber, rm.realmemosubject,
         CAST(rm.realmemodate AS DATE) AS memo_date,
         rm.realizationmemotype, rm.branchcode, rm.realmemoamount
  FROM program.realizationmemo rm
  WHERE CAST(rm.realmemodate AS DATE) >= $1
    AND CAST(rm.realmemodate AS DATE) <= $2  [ AND rm.realizationmemotype = $3 ]  [ AND rm.branchcode = $n ]
), agg AS (
  SELECT b.realmemoid,
         COUNT(r.realizationid) AS realization_count,
         COALESCE(SUM(r.realizationamount), 0) AS realized_amount,
         COALESCE(BOOL_OR(r.statusreceivables = 'Y'
                  AND COALESCE(r.statusreclpj, 'T') <> 'Y'), FALSE) AS has_pending_lpj,
         COALESCE(BOOL_OR(EXISTS (SELECT 1 FROM program.realizationreturn rr
                                  WHERE rr.realizationid = r.realizationid)), FALSE) AS has_return
  FROM base b LEFT JOIN program.realization r ON r.realmemoid = b.realmemoid
  GROUP BY b.realmemoid
), staged AS (
  SELECT b.realmemoid, b.realmemonumber, b.realmemosubject, b.memo_date,
         b.realizationmemotype, b.branchcode, b.realmemoamount,
         a.realization_count, a.realized_amount, a.has_pending_lpj, a.has_return,
         CASE WHEN a.realization_count = 0 THEN 'memo'
              WHEN a.realized_amount < b.realmemoamount THEN 'partial'
              WHEN a.has_pending_lpj THEN 'awaiting_lpj'
              ELSE 'done' END AS stage
  FROM base b JOIN agg a ON a.realmemoid = b.realmemoid
), ranked AS (
  SELECT staged.*,
         ROW_NUMBER() OVER (PARTITION BY stage
                            ORDER BY memo_date DESC, realmemoid DESC) AS rn,
         CAST(COUNT(*) OVER (PARTITION BY stage) AS INTEGER) AS stage_count,
         SUM(realmemoamount) OVER (PARTITION BY stage) AS stage_total
  FROM staged
)
SELECT stage,
       realmemoid AS memo_id,
       realmemonumber AS memo_number,
       realmemosubject AS memo_subject,
       memo_date,
       realizationmemotype AS memo_type,
       branchcode AS branch_code,
       realmemoamount AS memo_amount,
       realized_amount,
       realization_count,
       GREATEST(CURRENT_DATE - memo_date, 0) AS age_days,
       has_return,
       stage_count,
       stage_total
FROM ranked
WHERE rn <= 50
ORDER BY stage, rn
```

**Tabel sumber**: `program.realizationmemo`, `program.realization`, `program.realizationreturn`.

**Catatan review**
- Klasifikasi tahap identik di SQL (`CASE`) dan Python `classify_stage` (`service.py:27-40`, dipakai pada endpoint detail) — komentar kode meminta keduanya dijaga sinkron; ⚠ tidak ada tes otomatis yang dirujuk di dokumen ini.
- `CAST(rm.realmemodate AS DATE)` pada kolom di `WHERE` mencegah pemakaian indeks `realmemodate`; rentang dibatasi 366 hari dan 50 kartu/kolom, tetapi agregasi `agg` tetap memproses seluruh memo dalam rentang. ⚠ belum diukur.
- `realmemoamount IS NULL` → `realized < NULL` bernilai NULL, kartu jatuh ke `awaiting_lpj`/`done` (Python menganggap 0 — perilaku sama).
- Param `branch_code` hanya dipakai bila `scope_branch` kosong; BFF memastikan `single` selalu terkunci. Pada `all`, `branch_code` klien (≤ 10 karakter, bind) bebas dipilih.

---

<a id="memo-pipeline-detail"></a>
## Penyaluran — Detail Memo pada Kartu Kanban (`memo-pipeline/{memo_id}`)

| Item | Nilai |
|---|---|
| Menu key | idem [#memo-pipeline](#memo-pipeline) |
| Route FE + view | `MemoPipelineDetailModal.vue:32` (dipanggil saat kartu dibuka, `watch immediate` `:43-48`) |
| Endpoint BFF | `GET /api/distribution/dashboard/memo-pipeline/{memo_id}` (`bff-api/…/distribution/dashboard.py:72-90`); `memo_type` dipaksa sesuai hak menu; `single` → `branch_scope` |
| Scope cabang | api-python `in_scope(REALIZATION_MEMO, memo_id, scope_branch)` (`router.py:68`) → memo cabang lain = **404** "Memo tidak ditemukan" (tidak membocorkan keberadaan, `scope_guard.py:50-53,107-113`) |
| Endpoint api-python | `GET …/memo-pipeline/{memo_id}` (`router.py:57-75`) → `get_memo_pipeline_detail` (`service.py:167-291`) |
| Filter → bind | `memo_id=$1`, `memo_type` opsional `$2` |

**SQL berurutan** (setelah `SELECT 1` dan `in_scope`):

```sql
-- MP.2a (distribution/scope_guard.py:50-53 + shared/scope.py add_branch_filter) cek kepemilikan cabang
--   hanya bila scope_branch terisi:  SELECT 1 FROM program.realizationmemo rm WHERE rm.realmemoid = $1 AND rm.branchcode = $2
```

```sql
-- MP.2 (service.py:183-196) header memo   $1 = memo_id, [$2 = memo_type]
SELECT rm.realmemoid AS memo_id,
       rm.realmemonumber AS memo_number,
       rm.realmemosubject AS memo_subject,
       CAST(rm.realmemodate AS DATE) AS memo_date,
       rm.realizationmemotype AS memo_type,
       rm.realmemofrom AS memo_from,
       rm.realmemoto AS memo_to,
       rm.branchcode AS branch_code,
       rm.userinput AS user_input,
       rm.realmemoamount AS memo_amount,
       GREATEST(CURRENT_DATE - CAST(rm.realmemodate AS DATE), 0) AS age_days
FROM program.realizationmemo rm
WHERE rm.realmemoid = $1  [ AND rm.realizationmemotype = $2 ]
```

```sql
-- MP.3 (service.py:203-216) rincian mustahiq memo   $1 = memo_id
SELECT d.realmemodetailid AS memo_detail_id,
       c.customername AS mustahiq_name,
       p.productname AS product_name,
       mp.mustahiqproductname AS program_detail_name,
       d.realmemodetailamount AS amount
FROM program.realizationmemodetail d
JOIN program.mustahiqproduct mp ON mp.mustahiqproductid = d.mustahiqproductid
JOIN program.product p ON p.productid = mp.productid
JOIN program.mustahiq m ON m.mustahiqid = mp.mustahiqid
JOIN program.customer c ON c.customerid = m.customerid
WHERE d.realmemoid = $1
ORDER BY d.realmemodetailid
```

```sql
-- MP.4 (service.py:221-236) daftar realisasi + total pengembalian   $1 = memo_id
SELECT r.realizationid AS realization_id,
       CAST(r.realizationdate AS DATE) AS realization_date,
       r.realizationdescription AS realization_description,
       r.realizationlocation AS realization_location,
       r.realizationamount AS realization_amount,
       r.statusreceivables AS status_receivables,
       r.statusreclpj AS status_reclpj,
       COALESCE((SELECT SUM(rr.returnamount) FROM program.realizationreturn rr
                 WHERE rr.realizationid = r.realizationid), 0) AS return_amount,
       (SELECT COUNT(*) FROM program.realizationreturn rr
         WHERE rr.realizationid = r.realizationid) AS return_count
FROM program.realization r
WHERE r.realmemoid = $1
ORDER BY r.realizationdate, r.realizationid
```

Tahap dihitung di Python (`classify_stage`, `service.py:254-260`) memakai `Decimal` mentah agar identik dengan `CASE` SQL kanban.

**Catatan review**
- Memo ditemukan tetapi `memo_type` tidak cocok → header `None` → 404 (`service.py:199-200`).
- MP.3 memuat **nama mustahiq** (`program.customer.customername`) — PII penerima manfaat; akses dibatasi oleh dua menu memo + scope cabang. Respons tidak melakukan masking.
- MP.3 & MP.4 tidak memfilter cabang sendiri; bergantung pada `in_scope` yang dijalankan router sebelumnya (benar sepanjang urutan di `router.py:68-70` dipertahankan).

---

# View DWH

<a id="view-dwh"></a>
Definisi view yang dipakai dokumen ini. File sumber di `infra/db/migrations/dwh/`. Seluruh definisi view `v_dashboard_*` bersifat portal-neutral (header file `v_dashboard_branch.sql:1-6`; dipakai juga di wakaf, lihat [06-wakaf.md](06-wakaf.md)).

| View / tabel | File | Dipakai oleh |
|---|---|---|
| `dwh.v_dashboard_fund_monthly` | `v_dashboard_branch.sql:54-70` | finance-kpis, finance-trend, consolidated, consolidated-by-branch |
| `dwh.v_dashboard_dist_monthly` | `v_dashboard_branch.sql:73-90` | finance-kpis, finance-trend, fund-distribution-kpis, consolidated* |
| `dwh.v_dashboard_ashnaf_monthly` | `v_dashboard_branch.sql:93-115` | finance-asnaf, fund-distribution-kpis |
| `dwh.v_dashboard_budget_yearly` | `v_dashboard_branch.sql:118-151` | finance-budget, fund-distribution-budget |
| `dwh.v_collection` | `v_collection.sql:12-41` | kpis, trend, composition, top-donors (+ sumber ringkasan) |
| `dwh.agg_collection_daily` (+ `_meta`, fungsi refresh) | `agg_collection_daily.sql` | kpis, trend, composition |
| `dwh.v_fund_collection_target` | `v_fund_collection_target.sql:124-139` | kpis, trend |
| `dwh.v_fund_donor` | `v_fund_donor.sql:52-111` | kpis, top-donors |

<a id="view-v_dashboard_fund_monthly"></a>
### `dwh.v_dashboard_fund_monthly` — penghimpunan per cabang × bulan

Pengganti cabang-aware untuk view legacy `dashboard.v_fund_monthyear_bycash` (`accounttitype='D'`). Tanpa window function (agar predikat tahun/bulan bisa di-push ke bawah agregasi; komentar `:15-19`).

```sql
CREATE OR REPLACE VIEW dwh.v_dashboard_fund_monthly AS
SELECT
    CAST(i.branchcode AS VARCHAR(20))                      AS branch_code,
    CAST(date_part('year', t.actualdate) AS INTEGER)       AS fund_year,
    CAST(date_part('month', t.actualdate) AS INTEGER)      AS fund_month,
    SUM(CASE WHEN CAST(i.mutationtype AS TEXT) = 'C' THEN i.amount
             ELSE CAST(-1 AS NUMERIC) * i.amount END)      AS fund_amount
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem i ON a.transactionitemid = i.transactionitemid
JOIN transaction.financialaccount f ON CAST(a.accountno AS TEXT) = CAST(f.accountno AS TEXT)
JOIN transaction.productaccount p ON CAST(p.accountno AS TEXT) = CAST(f.accountno AS TEXT)
JOIN transaction.donor d ON a.donorid = d.donorid
JOIN transaction.branch b ON CAST(b.branchcode AS TEXT) = CAST(i.branchcode AS TEXT)
JOIN transaction.transaction t ON i.transactionid = t.transactionid
WHERE CAST(i.currencycode AS TEXT) = 'IDR'
  AND CAST(a.accounttitype AS TEXT) = 'D'
GROUP BY i.branchcode, date_part('year', t.actualdate), date_part('month', t.actualdate);
```

**Tabel sumber**: `transaction.accounttransactionitem`, `transactionitem`, `financialaccount`, `productaccount`, `donor` (view legacy), `branch`, `transaction`.
**Catatan**: tanpa filter `authstatus`; `amount` (bukan `ekuivalenamount`), hanya `IDR`; INNER JOIN `donor`/`productaccount` menyingkirkan baris tanpa donor/produk; `CAST(... AS TEXT)` pada kolom join dapat menghalangi indeks. ⚠ verifikasi ke DB.

<a id="view-v_dashboard_dist_monthly"></a>
### `dwh.v_dashboard_dist_monthly` — penyaluran per cabang × bulan

```sql
CREATE OR REPLACE VIEW dwh.v_dashboard_dist_monthly AS
SELECT
    CAST(i.branchcode AS VARCHAR(20))                      AS branch_code,
    CAST(date_part('year', t.actualdate) AS INTEGER)       AS dist_year,
    CAST(date_part('month', t.actualdate) AS INTEGER)      AS dist_month,
    SUM(CASE WHEN CAST(i.mutationtype AS TEXT) = 'D' THEN i.amount
             ELSE CAST(-1 AS NUMERIC) * i.amount END)      AS dist_amount
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem i ON a.transactionitemid = i.transactionitemid
JOIN transaction.financialaccount f ON CAST(a.accountno AS TEXT) = CAST(f.accountno AS TEXT)
JOIN transaction.productaccount pa ON CAST(pa.accountno AS TEXT) = CAST(f.accountno AS TEXT)
JOIN transaction.product p1 ON p1.productid = pa.productid
JOIN transaction.product p2 ON p2.productid = p1.parentproductid
JOIN transaction.branch b ON CAST(b.branchcode AS TEXT) = CAST(i.branchcode AS TEXT)
JOIN transaction.transaction t ON i.transactionid = t.transactionid
WHERE CAST(i.currencycode AS TEXT) = 'IDR'
  AND CAST(a.accounttitype AS TEXT) = 'Z'
GROUP BY i.branchcode, date_part('year', t.actualdate), date_part('month', t.actualdate);
```

**Tabel sumber**: seperti fund_monthly, tanpa `donor`, plus `transaction.product` (dua kali: produk & induk). `accounttitype='Z'`, tanda `D` = +.

<a id="view-v_dashboard_ashnaf_monthly"></a>
### `dwh.v_dashboard_ashnaf_monthly` — jumlah baris asnaf per cabang × bulan

```sql
CREATE OR REPLACE VIEW dwh.v_dashboard_ashnaf_monthly AS
SELECT
    CAST(i.branchcode AS VARCHAR(20))                      AS branch_code,
    CAST(date_part('year', t.actualdate) AS INTEGER)       AS realization_year,
    CAST(date_part('month', t.actualdate) AS INTEGER)      AS realization_month,
    a.ashnaf                                               AS ashnaf_code,
    ea.enum_description                                    AS ashnaf_name,
    CAST(COUNT(a.ashnaf) AS INTEGER)                       AS count_ashnaf
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem i ON a.transactionitemid = i.transactionitemid
JOIN transaction.transaction t ON i.transactionid = t.transactionid
JOIN transaction.financialaccount f ON CAST(a.accountno AS TEXT) = CAST(f.accountno AS TEXT)
JOIN transaction.productaccount p ON CAST(p.accountno AS TEXT) = CAST(f.accountno AS TEXT)
JOIN transaction.product pr ON p.productid = pr.productid
JOIN transaction.product gpr ON pr.parentproductid = gpr.productid
JOIN transaction.branch b ON CAST(b.branchcode AS TEXT) = CAST(i.branchcode AS TEXT)
JOIN transaction.enum_varchar ea
  ON CAST(ea.enum_value AS TEXT) = CAST(a.ashnaf AS TEXT)
 AND CAST(ea.enum_name AS TEXT) = 'eAshnaf'
WHERE CAST(a.accounttitype AS TEXT) = 'Z'
  AND CAST(i.currencycode AS TEXT) = 'IDR'
GROUP BY i.branchcode, date_part('year', t.actualdate), date_part('month', t.actualdate),
         a.ashnaf, ea.enum_description;
```

**Tabel sumber**: `accounttransactionitem`, `transactionitem`, `transaction`, `financialaccount`, `productaccount`, `product` (×2), `branch`, `enum_varchar` (`eAshnaf`).
**Catatan**: dijumlah oleh report-api menjadi "jumlah baris" (bukan mustahiq unik) — lihat finance-asnaf.

<a id="view-v_dashboard_budget_yearly"></a>
### `dwh.v_dashboard_budget_yearly` — anggaran per cabang × tahun × pemilik

```sql
CREATE OR REPLACE VIEW dwh.v_dashboard_budget_yearly AS
WITH budget_year AS (
    SELECT
        bd.budgetid,
        bd.ownerid,
        CAST(COALESCE(bd.branchcode, '') AS VARCHAR(20))   AS branch_code,
        CAST(bp.periodvalue AS INTEGER)                    AS budget_year,
        bd.amount
    FROM transaction.budget bd
    JOIN transaction.budgetperiod bp ON bp.periodid = bd.periodid
    WHERE bp.parentperiodid IS NULL
),
realization AS (
    SELECT
        bt.budgetid,
        SUM(CASE WHEN CAST(bt.budgettranstype AS TEXT) = 'R'
                 THEN CAST(-1 AS DOUBLE PRECISION) * ti.ekuivalenamount
                 ELSE ti.ekuivalenamount END)              AS realization
    FROM transaction.budgettransaction bt
    JOIN transaction.transactionitem ti ON ti.transactionitemid = bt.transactionitemid
    JOIN transaction.transaction t ON t.transactionid = ti.transactionid
    GROUP BY bt.budgetid
)
SELECT
    y.branch_code,
    y.budget_year,
    y.ownerid                                              AS owner_id,
    bo.ownername                                           AS owner_name,
    SUM(y.amount)                                          AS budget_amount,
    SUM(COALESCE(r.realization, 0))                        AS budget_realization
FROM budget_year y
JOIN transaction.budgetowner bo ON bo.ownerid = y.ownerid
LEFT JOIN realization r ON r.budgetid = y.budgetid
GROUP BY y.branch_code, y.budget_year, y.ownerid, bo.ownername;
```

**Tabel sumber**: `transaction.budget`, `budgetperiod` (hanya periode induk/tahunan), `budgetowner`, `budgettransaction`, `transactionitem`, `transaction` (join tidak dipakai di SELECT — hanya menyaring baris tanpa header).
**Catatan**: CTE `realization` mengagregasi **seluruh** `budgettransaction` tanpa filter tahun; view hanya menggabungkan hasilnya per `budgetid` tahun terpilih (predikat tahun hanya pada sisi `budget_year`). ⚠ biaya tumbuh dengan histori.

<a id="view-v_collection"></a>
### `dwh.v_collection` — baris penerimaan (`accounttitype='D'`)

```sql
CREATE OR REPLACE VIEW dwh.v_collection AS
SELECT
    t.actualdate                              AS actualdate,
    i.branchcode                              AS branch_code,
    b.branchname                              AS branch_name,
    f.accountname                             AS account_name,
    t.description                             AS description,
    a.fundentity                              AS fund_entity,
    a.donorid                                 AS donorid,
    t.channelcode                             AS channel_code,
    CASE t.channelcode WHEN 'R' THEN 'Kas Cabang' WHEN 'P' THEN 'Kas Kecil'
         WHEN 'A' THEN 'Bank' ELSE 'Aktiva' END AS channel,
    (CASE WHEN i.mutationtype = 'C' THEN i.ekuivalenamount ELSE -i.ekuivalenamount END)::float8 AS amount,
    t.donorname                               AS donorname,
    t.marketerid                              AS marketerid,
    t.referenceno                             AS referenceno,
    t.inputer                                 AS inputer,
    t.transactionno                           AS transactionno,
    t.authstatus                              AS authstatus,
    i.currencycode                            AS currencycode,
    t.channelaccountno                        AS bank_account_no,
    fc.accountname                            AS bank_account_name,
    i.transactionitemid                       AS transactionitemid
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem i  ON a.transactionitemid = i.transactionitemid
JOIN transaction.transaction t      ON i.transactionid = t.transactionid
JOIN transaction.financialaccount f ON a.accountno = f.accountno
JOIN transaction.branch b           ON b.branchcode = i.branchcode
LEFT JOIN transaction.financialaccount fc ON fc.accountno = t.channelaccountno
WHERE a.accounttitype = 'D';
```

**Tabel sumber**: `transaction.accounttransactionitem`, `transactionitem`, `transaction`, `financialaccount` (2×), `branch`.
**Catatan**: amount `ekuivalenamount` (setara rupiah, `float8`); **tanpa** filter `currencycode`; `authstatus` disaring oleh pemanggil (`'T'`). Dashboard Keuangan memakai `amount` per valuta `IDR` — ⚠ sumber nominal berbeda (`amount` vs `ekuivalenamount`).

<a id="view-agg_collection_daily"></a>
### `dwh.agg_collection_daily` (+ `_meta`) — ringkasan harian penghimpunan

Tabel fisik, grain `(actual_date, branch_code, fund_entity)`, hanya hari **sebelum** `cutoff_date` (= `CURRENT_DATE` saat refresh); hari ini dibaca live. Refresh: `SELECT dwh.refresh_agg_collection_daily()` dijalankan periodik oleh `api-python` (`modules/dwh_refresh/service.py`, default 600 dtk) di bawah `pg_try_advisory_lock`; satu transaksi (pembaca melihat snapshot lama atau baru).

```sql
CREATE TABLE IF NOT EXISTS dwh.agg_collection_daily (
    actual_date  DATE           NOT NULL,
    branch_code  VARCHAR(5)     NOT NULL,
    fund_entity  INTEGER        NOT NULL,
    amount       NUMERIC(20, 2) NOT NULL,
    PRIMARY KEY (actual_date, branch_code, fund_entity)
);

CREATE TABLE IF NOT EXISTS dwh.agg_collection_daily_meta (
    id           SMALLINT    PRIMARY KEY CHECK (id = 1),
    cutoff_date  DATE        NOT NULL,
    refreshed_at TIMESTAMPTZ NOT NULL,
    row_count    INTEGER,
    duration_ms  INTEGER
);
```

Inti fungsi refresh (`agg_collection_daily.sql:179-213`):

```sql
DELETE FROM dwh.agg_collection_daily;

INSERT INTO dwh.agg_collection_daily (actual_date, branch_code, fund_entity, amount)
SELECT CAST(c.actualdate AS DATE),
       COALESCE(c.branch_code, ''),
       COALESCE(c.fund_entity, 0),
       CAST(SUM(CAST(c.amount AS NUMERIC)) AS NUMERIC(20, 2))
FROM dwh.v_collection c
WHERE c.authstatus = 'T'
  AND c.actualdate < v_cutoff            -- v_cutoff := CURRENT_DATE
GROUP BY CAST(c.actualdate AS DATE), COALESCE(c.branch_code, ''), COALESCE(c.fund_entity, 0);
-- lalu UPSERT dwh.agg_collection_daily_meta (id = 1) dengan cutoff, refreshed_at, row_count, duration_ms
```

**Tabel sumber**: `dwh.v_collection` (→ tabel `transaction.*` di atas). Komentar file: bila filter `authstatus` pada `v_collection` berubah (K4), ubah fungsi ini **dan** query live di `fundraising/dashboard/service.py`.
**Catatan**: lihat ⚠ `VARCHAR(5)` pada [#kpis](#kpis).

<a id="view-v_fund_collection_target"></a>
### `dwh.v_fund_collection_target` — target penghimpunan per periode × produk

```sql
CREATE OR REPLACE VIEW dwh.v_fund_collection_target AS
SELECT
  per.periodid                               AS period_id,
  per.periodvalue                            AS period_year,
  per.periode_code                           AS period_code,
  p.productid                                AS product_id,
  p.productname                              AS product_name,
  CAST(COALESCE(c.targetamount, 0) AS NUMERIC(20,2)) AS target_amount,
  CAST(NULL AS VARCHAR(5))                   AS branch_code
FROM transaction.product p
CROSS JOIN fund.colltargetperiod per
LEFT JOIN fund.colltarget c
       ON c.productid = p.productid
      AND c.periodid  = per.periodid
WHERE p.producttype IN ('C', 'Z')
  AND p.isdetail = 'T';
```

**Tabel sumber**: `transaction.product`, `fund.colltargetperiod`, `fund.colltarget`. Target **global** (`branch_code` NULL; keputusan Q8).

<a id="view-v_fund_donor"></a>
### `dwh.v_fund_donor` — master donatur

```sql
CREATE OR REPLACE VIEW dwh.v_fund_donor AS
SELECT
  d.donorid AS donor_id, d.donorno AS donor_no, d.donorname AS donor_name, d.donortype AS donor_type,
  CASE d.donortype WHEN 'I' THEN 'Donatur Individu' WHEN 'C' THEN 'Donatur Korporat' ELSE d.donortype END AS donor_type_label,
  -- … kolom identitas/alamat/kontak/enum label (i.*, jk/mr/st/g/es/em.enum_description, wi/w.workareaname, f.fworkname) …
  CAST(d.joindate AS DATE)                   AS join_date,
  d.branchcode                               AS branch_code,
  (d.donorid = (SELECT CAST(p.nilai_parameter AS INTEGER)
                  FROM transaction.parameterglobal p
                 WHERE p.kode_parameter = 'DEF_DONOR'
                 LIMIT 1))                   AS is_default_donor
FROM fund.donor d
LEFT JOIN fund.individualdonor i ON i.donorid = d.donorid
LEFT JOIN fund.enum_varchar jk ON jk.enum_name = 'eGender'                AND jk.enum_value = i.gender
LEFT JOIN fund.enum_varchar em ON em.enum_name = 'eStatusKaryawanMandiri' AND em.enum_value = i.isinternalemployee
LEFT JOIN fund.enum_varchar mr ON mr.enum_name = 'eMaritalState'          AND mr.enum_value = i.maritalstate
LEFT JOIN fund.enum_varchar st ON st.enum_name = 'eStatus'                AND st.enum_value = d.status
LEFT JOIN fund.enum_varchar g  ON g.enum_name  = 'eDonorGroup'            AND g.enum_value  = d.donorgroup
LEFT JOIN fund.enum_varchar es ON es.enum_name = 'eEconomicSector'        AND es.enum_value = d.economicsector
LEFT JOIN fund.workarea wi ON wi.workareaid = i.workareaidinitial
LEFT JOIN fund.workarea w  ON w.workareaid  = i.workareaid
LEFT JOIN fund.fieldofwork f ON f.fworkid   = i.fworkid;
```

Definisi lengkap (±60 baris, 40+ kolom) di `infra/db/migrations/dwh/v_fund_donor.sql:52-111`; di atas hanya FROM/JOIN dan kolom yang dipakai dashboard (`donor_id`, `donor_name`, `donor_type`, `join_date`, `branch_code`, `is_default_donor`).
**Tabel sumber**: `fund.donor`, `fund.individualdonor`, `fund.enum_varchar` (6 enum), `fund.workarea` (2×), `fund.fieldofwork`, `transaction.parameterglobal` (`DEF_DONOR`).
**Catatan**: `is_default_donor` NULL bila parameter `DEF_DONOR` hilang (lihat ⚠ di [#kpis](#kpis)). Kolom PII (alamat, telepon, email, NPWP) ada di view tetapi dashboard hanya membaca `donor_name`, `donor_type`, `join_date`, `branch_code`, `is_default_donor`.

---

# Ringkasan temuan review (Dashboard)

| # | Temuan | Tingkat | Entri |
|---|---|---|---|
| 1 | Pemetaan tipe rekening dashboard (`B/G/K`) berbeda dari kode yang dipakai laporan & dispatcher (`A/R/P`) → label "Lainnya" & urutan tidak berfungsi bila DB memakai `A/R/P` | ⚠ verifikasi DB | [#finance-account](#finance-account) |
| 2 | `authorization_pending` memakai `transaction.authstatus='O'` (legacy), bukan `otorisasi.submission` | ⚠ verifikasi DB | [#finance-kpis](#finance-kpis), [#fund-distribution-kpis](#fund-distribution-kpis), [#consolidated-by-branch](#consolidated-by-branch) |
| 3 | `v_dashboard_*` tanpa filter `authstatus` & hanya `IDR` (`amount`), sedangkan `v_collection` memakai `authstatus='T'` & `ekuivalenamount` → angka penerimaan antar-dashboard dapat berbeda | ⚠ verifikasi DB | [#finance-kpis](#finance-kpis), [#kpis](#kpis) |
| 4 | KPI "mustahiq"/asnaf = jumlah baris, bukan mustahiq unik | Info | [#finance-asnaf](#finance-asnaf), [#fund-distribution-kpis](#fund-distribution-kpis) |
| 5 | `agg_collection_daily.branch_code VARCHAR(5)` vs validasi kode cabang hingga 20 karakter (risiko kecil; `transaction.branchcode` = `varchar(5)`) | ⚠ verifikasi DB | [#kpis](#kpis) |
| 6 | `is_default_donor` NULL bila `DEF_DONOR` tidak ada → donatur baru/top donatur kosong | ⚠ verifikasi DB | [#kpis](#kpis), [#top-donors](#top-donors) |
| 7 | Transaksi back-dated / konfirmasi belakangan baru muncul setelah refresh ringkasan (≤ 600 dtk, `data_as_of` ditampilkan) | Info | [#kpis](#kpis) |
| 8 | Query berat tanpa indeks eksplisit: `v_dashboard_*` (predikat pada ekspresi, `CAST … AS TEXT` pada join), `v_collection` live sebulan penuh, `realizationmemo` `CAST(... AS DATE)`, `humancapitalbatch` tanpa `WHERE` | ⚠ ukur `EXPLAIN` | beberapa |
| 9 | Endpoint report-api tidak memeriksa menu/cabang sendiri (hanya `X-Internal-Token`); kontrol akses sepenuhnya di BFF. Tidak ditemukan bypass di BFF yang dibaca; `single` dipaksa ke `primary_branch` pada ketiga dashboard | Info | semua |
| 10 | `hc-status` menampilkan nominal & id pengunggah ke semua pemegang menu dashboard (keputusan 2026-12-17) | Info | [#hc-status](#hc-status) |
| 11 | `summary` dummy tetap terpasang di produksi; tak dipakai FE | Info | [#summary](#summary) |
| 12 | Tidak ditemukan SQL yang dibangun dari input user: semua `{clause}`/`{extra}`/`{source}` konstanta kode, nilai selalu bind `$n` | Positif | semua |
