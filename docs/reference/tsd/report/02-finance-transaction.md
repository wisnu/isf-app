# Katalog SQL Laporan — Grup 02: Finance · Laporan Transaksi (Amil · Penghimpunan · Penyaluran · Piutang · Uang Muka · Realisasi · UPZ)

| Item | Nilai |
|---|---|
| Dokumen | Katalog SQL laporan read-only (report-api → `dwh.v_*` / tabel bisnis) · portal **Zakat** · grup `finance-transaction` |
| Versi / tanggal | 1.0 / 2026-12-21 |
| Sumber kode | Branch `dev` per tanggal dokumen. Setiap SQL disalin dari kode dan diberi rujukan `file:baris`. Path relatif: **RA** = `apps_zakat/report-api/app/modules/finance/reports/`, **BFF** = `apps_zakat/bff-api/app/modules/finance/reports.py`, **FE** = `apps_zakat/web-vue/src/modules/finance/views/reports/`, **MK** = `apps_zakat/web-vue/src/shared/constants/menu-keys.ts`, **RT** = `apps_zakat/web-vue/src/modules/finance/routes.ts`, **MN** = `apps_zakat/web-vue/src/modules/finance/menu.ts`, **DWH** = `infra/db/migrations/dwh/` |
| Portal | Zakat (`mziss_laz`). Portal **Wakaf tidak memiliki** endpoint grup ini: `apps_wakaf/report-api/.../reports/router.py` hanya berisi ping/branches/journal-daily/general-transaction/cash-* (dicek: 0 kecocokan untuk `amil-cashin`, `distribution`, `collection`, `upz`, `employee-ar`) |
| Laporan dalam grup | 11 menu: Penerimaan Amil, Pengeluaran Amil, Penyaluran Dana, Penghimpunan Dana, Piutang pada Karyawan, Piutang pada Non-Karyawan, Rekapitulasi Uang Muka, List Transaksi Uang Muka, Piutang Realisasi Penyaluran, Realisasi Project (Memo), List Transaksi UPZ |
| Lookup bersama | `/branches` & `/cash-accounts` → [`01-finance-accounting-cash.md#lookup-bersama`](01-finance-accounting-cash.md#lookup-bersama) (tidak diulang) |
| Format acuan | [`TSD_sample.md`](../../TSD_sample.md) dan [`finance/README.md`](../finance/README.md#cara-membaca); contoh katalog: [`dispatcher/03-finance-master-budget-period.md`](../dispatcher/03-finance-master-budget-period.md) |

> Dokumen ini **tidak untuk dieksekusi**. SQL adalah salinan dari kode (bind `$n` asyncpg). Tidak ada query ke DB yang dijalankan saat menyusun dokumen ini — semua klaim berasal dari pembacaan kode; ⚠ = perlu verifikasi ke skema/data nyata.

## Daftar isi

| Laporan (label menu FE) | Anchor | Menu key | Endpoint report-api (`/api/finance/report/…`) | View / tabel utama |
|---|---|---|---|---|
| Penerimaan Amil | [#amil-cashin](#amil-cashin) | `finance.reports.amil_receipt` | `amil-cashin` (+`/export.xlsx`) | [`dwh.v_amil_cashin`](#v-amil-cashin) |
| Pengeluaran Amil | [#amil-cashout](#amil-cashout) | `finance.reports.amil_expense` | `amil-cashout` (+export) | [`dwh.v_amil_cashout`](#v-amil-cashout) |
| Penyaluran Dana | [#distribution](#distribution) | `finance.reports.fund_distribution` | `distribution` (+export) | [`dwh.v_distribution`](#v-distribution) |
| Penghimpunan Dana | [#collection](#collection) (rekap: [#collection-rekap](#collection-rekap)) | `finance.reports.fund_collection` | `collection`, `collection/rekap` (+export) | [`dwh.v_collection`](#v-collection) |
| Piutang pada Karyawan | [#employee-ar](#employee-ar) | `finance.reports.employee_receivable` | `employee-ar` (+export) | [`dwh.v_ar_account`](#v-ar-account) + `transaction.accounttransactionitem/transactionitem/transaction` |
| Piutang pada Non-Karyawan | [#external-ar](#external-ar) | `finance.reports.non_employee_receivable` | `external-ar` (+export) | idem |
| Rekapitulasi Uang Muka | [#cash-advance](#cash-advance) | `finance.reports.activity_cash_advance` | `cash-advance` (+export) | idem |
| List Transaksi Uang Muka | [#cashadvance-list](#cashadvance-list) | `finance.reports.cash_advance_list` | `cashadvance-list` (+export) | [`dwh.v_cashadvance_trx`](#v-cashadvance-trx) |
| Piutang Realisasi Penyaluran | [#program-realization](#program-realization) | `finance.reports.receivable_realization` | `program-realization` (+export) | [`dwh.v_program_realization`](#v-program-realization) |
| Realisasi Project (Memo) | [#realization-memo](#realization-memo) | `finance.reports.memo_realization` | `realization-memo` (+export) | [`dwh.v_realization_memo`](#v-realization-memo) |
| List Transaksi UPZ | [#upz](#upz) | `finance.reports.upz` | `upz` (+export) | [`dwh.v_upz_trx`](#v-upz-trx) |
| *(bagian akhir)* | [#view-dwh](#view-dwh) | – | – | definisi 9 view |
| *(bagian akhir)* | [#temuan](#temuan) | – | – | ringkasan temuan lintas laporan |

---

<a id="fakta-umum"></a>
## Fakta umum (berlaku untuk seluruh laporan di dokumen ini)

| Fakta | Nilai | Sumber |
|---|---|---|
| Rantai panggilan | web-vue (`api.get` / `api.downloadBlob`) → bff-api `/api/finance/report/<ep>` → `get_report_api` / `stream_report_export` → report-api `/api/finance/report/<ep>` (prefix router) → SQL | `RA/router.py:73`; `BFF:10` |
| Gerbang menu | `Depends(require_menu(<key>))` **tanpa** argumen `action` ⇒ aksi diturunkan dari method HTTP; semua endpoint di sini `GET` ⇒ aksi **`view`** | `apps_zakat/bff-api/app/services/auth.py:359-364` |
| Scope cabang (BFF) | `_resolve_branch(request, branch)`: `branch_access='all'` → boleh pilih cabang atau konsolidasi (`""`/`ALL` ⇒ `None`, parameter `branch` **tidak diteruskan**); selain itu terkunci ke `primary_branch` (cabang lain atau `ALL` ⇒ 403 `BRANCH_DENIED`; `primary_branch` kosong ⇒ 403) | `BFF:52-74` |
| Scope cabang (report-api) | `_tb_branch(branch)`: `None`/`''`/`'ALL'` ⇒ `None` (= semua cabang), selainnya dipakai apa adanya sebagai bind `branch_code = $n`. report-api **tidak** memeriksa session/hak — seluruh pembatasan cabang bergantung pada BFF | `RA/router.py:325-326` |
| Lookup cabang | Tiap menu memanggil `GET /api/finance/report/<ep>/branches` (BFF `_branches_for_session`, `BFF:45-49`) → report-api `/branches` → lihat [01 `#lookup-bersama`](01-finance-accounting-cash.md#lookup-bersama) | `FE/*.vue` (mis. `ReportAmilView.vue:67`) |
| Probe sebelum query | Setiap fungsi service memanggil `ping_dwh()` dulu; gagal ⇒ `None` ⇒ HTTP 503 `DB_UNAVAILABLE` (`RA/router.py:75`). SQL: label **PING.1** di bawah | `apps_zakat/report-api/app/shared/db.py:144-151` |
| Koneksi | Pool `dwh` (`DWH_DATABASE_URL`) — `default_transaction_read_only=on`, `command_timeout=30` dtk, `max_size=10`. Pool ini membaca **`dwh.*` dan** (khusus `ar_summary`) langsung `transaction.*` | `shared/db.py:109-116` |
| Tombol "Tampilkan" | Semua 11 view FE **tidak auto-load**: `onMounted` hanya `loadBranches()`; data dimuat saat klik "Tampilkan"; mengubah filter mengosongkan `data`; Export dinonaktifkan sampai ada data | `FE/ReportAmilView.vue:97-99,125-128`, dll. |
| Filter default FE | `begin` = 1 Jan tahun berjalan, `end` = hari ini, `branch` = `auth.user.primary_branch` | `FE/ReportAmilView.vue:43-49` |
| Batas ekspor (`CAP`) | `CAP = 50_000`. Ekspor Amil/Penyaluran/Penghimpunan/List Uang Muka: hitung dulu, `total > CAP` ⇒ 422 `REPORT_TOO_LARGE`. Memo & UPZ: `LIMIT CAP` / `CAP+1` **diam-diam** memotong. AR-summary & Piutang Realisasi: tanpa batas | `RA/service.py:17`; `RA/router.py:621-627,…` |
| Isi file ekspor | `RA/export.py` hanya membangun xlsx (openpyxl) dari baris hasil service — **tidak ada SQL** di `export.py` (grep `fetch_all`/`SELECT`/`execute`: 0 hasil) | `RA/export.py` |
| Nama file ekspor | `Content-Disposition` dibuat report-api: `<slug>-<YYYYMMDD-HHMMSS>.xlsx`; BFF memberi default `attachment; filename="<slug>.xlsx"` bila downstream tak mengirim | `RA/router.py:633,688,728,752,815,834,853,875`; `BFF:705-717,…` |
| Label cabang di xlsx | `_branch_label(b)` → bila `b` terisi memanggil `list_branches(b)` (SQL ada di 01); `None` ⇒ "Semua Cabang" | `RA/router.py:152-157` |
| Filter `authstatus` | **Tidak ada** satu pun query grup ini yang memfilter `transaction.authstatus` (view hanya mengekspos kolomnya). Bandingkan dashboard penghimpunan yang memfilter `authstatus='T'` (`fundraising/dashboard/service.py:56,206`). ⚠ lihat [Temuan #1](#temuan) | grep `authstatus` di `RA/service.py` = 0 |
| Wakaf | Tidak ada (lihat metadata) | – |

```sql
-- PING.1 (shared/db.py:148) dipanggil di awal tiap fungsi service
SELECT 1;
```

---

<a id="amil-cashin"></a>
## Penerimaan Amil

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.amil_receipt` (`MK:25`); label sidebar "Penerimaan Amil" (`MN:124`) |
| Route FE / view | `/finance/reports/amil-receipt`, name `finance-reports-amil-receipt` (`RT:470-473`) → `FE/ReportAmilView.vue` (`meta.amilKind='in'`; dipakai bersama Pengeluaran Amil) |
| Endpoint BFF | `GET /api/finance/report/amil-cashin` (`BFF:689`), export `…/amil-cashin/export.xlsx` (`BFF:705`), cabang `…/amil-cashin/branches` (`BFF:683`). `require_menu("finance.reports.amil_receipt")` (`BFF:23`) |
| Scope cabang | `_resolve_branch` (`BFF:52-74`) → `branch` diteruskan hanya bila ter-resolve |
| Endpoint report-api | `GET /finance/report/amil-cashin` (`RA/router.py:638`) → `_amil_list("in", …)` (`:614`) → `amil_cash` (`RA/service.py:1519`); export `GET …/amil-cashin/export.xlsx` (`RA/router.py:644`) → `_amil_export` (`:621`) |
| Parameter → bind | `begin`,`end` (wajib, `YYYY-MM-DD`; di-parse `date.fromisoformat`, format salah ⇒ `ValueError` ⚠ tak ditangkap di router) → `$1`,`$2`; `branch` (opsional) → `$3`; `page` (≥1, default 1), `page_size` (1–200, default 50; FE kirim 25) → `LIMIT/OFFSET` |
| Urutan & paginasi | `ORDER BY actualdate, transactionno` + `LIMIT/OFFSET` (server-side). Ekspor: `LIMIT 50000` |
| Tampilan | Tombol "Tampilkan" (`FE/ReportAmilView.vue:125`); ekspor via `api.downloadBlob` |

### SQL (berurutan)

Dasar WHERE (`_amil_where`, `RA/service.py:1510-1516`):

```
actualdate >= $1::date AND actualdate <= $2::date
[ AND branch_code = $3 ]          -- hanya bila branch di-resolve
```

```sql
-- AMI.1 (service.py:1526-1528) total baris + total nominal (kind='in' ⇒ view dwh.v_amil_cashin)
SELECT count(*) n, COALESCE(SUM(amount),0)::float8 s FROM dwh.v_amil_cashin
WHERE actualdate >= $1::date AND actualdate <= $2::date
  [AND branch_code = $3];

-- AMI.2 (service.py:1532-1538) halaman data (kind='in' ⇒ extra kosong)
SELECT to_char(actualdate,'YYYY-MM-DD') AS actualdate, account_code, account_name,
       description, amount, referenceno, transactionno, inputer, channel
FROM dwh.v_amil_cashin
WHERE actualdate >= $1::date AND actualdate <= $2::date
  [AND branch_code = $3]
ORDER BY actualdate, transactionno
LIMIT $n OFFSET $n+1;            -- n = 3 (tanpa cabang) atau 4 (dengan cabang); nilai: page_size, (page-1)*page_size
```

Ekspor xlsx (`RA/router.py:621-636`) memakai SQL **berbeda**:

```sql
-- AMI.3 (service.py:1566) pra-cek batas ekspor
SELECT count(*) n FROM dwh.v_amil_cashin
WHERE actualdate >= $1::date AND actualdate <= $2::date [AND branch_code = $3];
-- total > 50000 ⇒ HTTP 422 REPORT_TOO_LARGE, selesai.

-- AMI.4 (service.py:1554-1558) seluruh baris (tanpa OFFSET)
SELECT to_char(actualdate,'YYYY-MM-DD') AS actualdate, account_code, account_name,
       description, amount, referenceno, transactionno, inputer, channel
FROM dwh.v_amil_cashin
WHERE actualdate >= $1::date AND actualdate <= $2::date [AND branch_code = $3]
ORDER BY actualdate, transactionno LIMIT 50000;
```

### View DWH & tabel sumber

| View | File migrasi | Definisi |
|---|---|---|
| `dwh.v_amil_cashin` | `DWH/v_amil_cash.sql:14-32` | [lihat](#v-amil-cashin) |

Tabel dasar: `transaction.transaction` (t), `transaction.transactionitem` (i), `transaction.account` (a). Diskriminator di view: `t.transactioncode = 'CI'` AND `i.mutationtype = 'C'`.

### Catatan review

- ⚠ **Tanpa filter `authstatus`**: transaksi `CI` yang belum terotorisasi (`'F'`/`'P'`) ikut terhitung. Lihat [Temuan #1](#temuan).
- Cabang = `t.branchcode` (header transaksi), bukan cabang item — berbeda dengan Penyaluran/Penghimpunan (cabang item `i.branchcode`).
- Join `transaction.account a ON a.account_code = i.refaccountno` (inner) — item tanpa `refaccountno` / akun tak dikenal hilang diam-diam ⚠ (verifikasi: apakah leg bank/kas `CI` ikut terfilter oleh `mutationtype='C'` saja).
- `ORDER BY actualdate, transactionno` tidak unik (satu transaksi bisa >1 item `C`) ⇒ urutan antar halaman bisa tidak stabil dengan `OFFSET` ⚠ (view menyediakan `transactionitemid` tetapi tidak dipakai sebagai tie-break).
- Tidak ada SQL dinamis berbahaya: semua nilai user lewat bind; hanya nama view (`_AMIL_VIEW`) dan `extra` kolom yang diinterpolasi dari konstanta (`RA/service.py:1507,1530`).
- Query berat: `count(*)`+`SUM` dan halaman = 2 scan view per "Tampilkan"; tanpa index khusus pada `actualdate`/`branchcode` tidak diketahui (⚠ cek `EXPLAIN` di DB).
- Beda desain: rencana awal `docs/todos/2026-06-20-001-penerimaan-amil/plan.md` menyebut transaksi tersimpan `authstatus='F'` lalu `'T'` saat posting (`plan.md:109,161`) — laporan tidak membedakan ⚠.

---

<a id="amil-cashout"></a>
## Pengeluaran Amil

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.amil_expense` (`MK:26`); sidebar "Pengeluaran Amil" (`MN:125`) |
| Route FE / view | `/finance/reports/amil-expense`, name `finance-reports-amil-expense` (`RT:476-479`) → `FE/ReportAmilView.vue` (`meta.amilKind='out'`) |
| Endpoint BFF | `GET /api/finance/report/amil-cashout` (`BFF:726`), export (`BFF:742`), branches (`BFF:720`). `require_menu("finance.reports.amil_expense")` (`BFF:24`) |
| Scope cabang | `_resolve_branch` (`BFF:52-74`) |
| Endpoint report-api | `GET /finance/report/amil-cashout` (`RA/router.py:649`) → `_amil_list("out", …)` → `amil_cash`; export `RA/router.py:655` → `_amil_export` |
| Parameter → bind | sama dengan [Penerimaan Amil](#amil-cashin) |
| Urutan & paginasi | `ORDER BY actualdate, transactionno` + `LIMIT/OFFSET`; ekspor `LIMIT 50000` |
| Tampilan | Tombol "Tampilkan"; kolom tambahan `budgetcode`, `budgetitemdescription` (hanya `out`) |

### SQL (berurutan)

Dasar WHERE sama dengan [AMI](#amil-cashin) (`RA/service.py:1510-1516`).

```sql
-- AMO.1 (service.py:1526-1528; view dwh.v_amil_cashout) total
SELECT count(*) n, COALESCE(SUM(amount),0)::float8 s FROM dwh.v_amil_cashout
WHERE actualdate >= $1::date AND actualdate <= $2::date [AND branch_code = $3];

-- AMO.2 (service.py:1532-1538; extra = ", budgetcode, budgetitemdescription" karena kind='out', :1530)
SELECT to_char(actualdate,'YYYY-MM-DD') AS actualdate, account_code, account_name,
       description, amount, referenceno, transactionno, inputer, channel, budgetcode, budgetitemdescription
FROM dwh.v_amil_cashout
WHERE actualdate >= $1::date AND actualdate <= $2::date [AND branch_code = $3]
ORDER BY actualdate, transactionno
LIMIT $n OFFSET $n+1;

-- AMO.3 (service.py:1566) ekspor — pra-cek batas
SELECT count(*) n FROM dwh.v_amil_cashout
WHERE actualdate >= $1::date AND actualdate <= $2::date [AND branch_code = $3];

-- AMO.4 (service.py:1554-1558) ekspor — seluruh baris (kolom sama dengan AMO.2, tanpa OFFSET)
SELECT to_char(actualdate,'YYYY-MM-DD') AS actualdate, account_code, account_name,
       description, amount, referenceno, transactionno, inputer, channel, budgetcode, budgetitemdescription
FROM dwh.v_amil_cashout
WHERE actualdate >= $1::date AND actualdate <= $2::date [AND branch_code = $3]
ORDER BY actualdate, transactionno LIMIT 50000;
```

### View DWH & tabel sumber

| View | File migrasi | Definisi |
|---|---|---|
| `dwh.v_amil_cashout` | `DWH/v_amil_cash.sql:35-65` | [lihat](#v-amil-cashout) |

Tabel dasar: `transaction.transaction`, `transactionitem`, `account`, `accounthierarchy` (EXISTS: induk `'530000'`), dan sub-query anggaran `budget` + `budgettransaction` + `budgetitem` (×2, induk-anak).

### Catatan review

- ⚠ Tanpa filter `authstatus` dan **tanpa filter `transactioncode`** — semua transaksi apa pun yang memposting ke akun di bawah hierarki `530000` (PENYALURAN DANA AMIL, sesuai komentar `DWH/v_amil_cash.sql:5`) masuk, bukan hanya `CO`. Tanda `amount`: `D` = +, `C` = − (`v_amil_cash.sql:42`), jadi retur/pembalik mengurangi total.
- ⚠ **Duplikasi baris**: `LEFT JOIN` sub-query anggaran per `transactionitemid` — bila satu item punya >1 baris `budgettransaction`, baris & total berlipat. Tidak ada `DISTINCT`/agregasi. Verifikasi ke data.
- Perbedaan dengan Penerimaan Amil: cashin hanya sisi `C` unsigned, cashout bertanda (D−C).
- Rekonsiliasi: komentar view menyatakan harus cocok dengan Perubahan Dana "Penggunaan Amil" & Arus Kas `OpsPenyaluranAmil` (`v_amil_cash.sql:5-6`) — **tidak ada pengecekan otomatis** ⚠.
- Cabang = `t.branchcode`. Urutan tidak unik (lihat catatan Penerimaan Amil).
- Rencana awal: `docs/todos/2026-06-20-002-pengeluaran-amil/plan.md:129` (`CO`, `authstatus='F'`).

---

<a id="distribution"></a>
## Penyaluran Dana

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.fund_distribution` (`MK:27`); sidebar "Penyaluran Dana" (`MN:122`) |
| Route FE / view | `/finance/reports/fund-distribution`, name `finance-reports-fund-distribution` (`RT:488-491`) → `FE/ReportFundDistributionView.vue` |
| Endpoint BFF | `GET /api/finance/report/distribution` (`BFF:766`), export (`BFF:784`), branches (`BFF:760`). `require_menu("finance.reports.fund_distribution")` (`BFF:25`) |
| Scope cabang | `_resolve_branch` (`BFF:52-74`) |
| Endpoint report-api | `GET /finance/report/distribution` (`RA/router.py:663`) → `distribution_page` (`RA/service.py:1620`); export `RA/router.py:675` → `distribution_count` (`:1612`) + `distribution_rows` (`:1645`) |
| Parameter → bind | `begin`→`$1`, `end`→`$2`, `branch`→`$3` (opsional), `fund` (opsional; `'1'..'5'`: Zakat/Infaq/Wakaf/Amil/Non Halal) → `$3` atau `$4`; `page`, `page_size` (1–200, default 50; FE 25) |
| Urutan & paginasi | `ORDER BY actualdate, branch_name, transactionno` + `LIMIT/OFFSET`; ekspor `LIMIT 50000` |
| Tampilan | "Tampilkan" (`FE/ReportFundDistributionView.vue:123`) |

### SQL (berurutan)

Dasar WHERE (`_dist_where`, `RA/service.py:1580-1589`):

```
actualdate >= $1::date AND actualdate <= $2::date
[ AND branch_code = $3 ]
[ AND fund_entity::text = $3|$4 ]       -- hanya bila fund terisi (string kosong dianggap tidak ada, `RA/router.py:669`)
```

Kolom (`_DIST_COLS`, `RA/service.py:1592-1597`):
`to_char(actualdate,'YYYY-MM-DD') AS actualdate, branch_code, branch_name, product_name, account_name, description, ashnaf, distribution_category, fund_entity, channel, amount, donorname, referenceno, inputer, transactionno, bank_account_no, bank_account_name, budgetcode, budgetitemdescription`.

```sql
-- DST.1 (service.py:1626-1629) total baris + nominal
SELECT count(*) n, COALESCE(SUM(amount),0)::float8 s FROM dwh.v_distribution
WHERE actualdate >= $1::date AND actualdate <= $2::date
  [AND branch_code = $3] [AND fund_entity::text = $n];

-- DST.2 (service.py:1631-1635) halaman data
SELECT to_char(actualdate,'YYYY-MM-DD') AS actualdate, branch_code, branch_name, product_name,
       account_name, description, ashnaf, distribution_category, fund_entity, channel, amount,
       donorname, referenceno, inputer, transactionno, bank_account_no, bank_account_name,
       budgetcode, budgetitemdescription
FROM dwh.v_distribution
WHERE <dasar WHERE di atas>
ORDER BY actualdate, branch_name, transactionno
LIMIT $n OFFSET $n+1;
```

Ekspor (`RA/router.py:675-693`) — SQL berbeda:

```sql
-- DST.3 (service.py:1616) pra-cek batas
SELECT count(*) n FROM dwh.v_distribution WHERE <dasar WHERE>;
-- > 50000 ⇒ 422 REPORT_TOO_LARGE

-- DST.4 (service.py:1649-1653) seluruh baris
SELECT <kolom sama dengan DST.2> FROM dwh.v_distribution
WHERE <dasar WHERE>
ORDER BY actualdate, branch_name, transactionno LIMIT 50000;
```

Pasca-proses Python (`_dist_decorate`, `RA/service.py:1600-1609`): label `fund_label`/`ashnaf_label`/`category_label` dari kamus (`:1572-1577`), `budget = budgetcode + ' - ' + budgetitemdescription`.

### View DWH & tabel sumber

| View | File migrasi | Definisi |
|---|---|---|
| `dwh.v_distribution` | `DWH/v_distribution.sql:12-53` | [lihat](#v-distribution) |

Tabel dasar: `transaction.accounttransactionitem` (a; `accounttitype='Z'`), `transactionitem`, `transaction`, `financialaccount` (×2: akun penyaluran & akun kanal), `branch`, `productaccount`, `product` (×2: produk & induk), sub-query anggaran (`budget`/`budgettransaction`/`budgetitem`×2).

### Catatan review

- ⚠ **Tanpa filter `authstatus`** (kolom hanya diekspos, `v_distribution.sql:31`). Catatan TSD finance 02 #5 menyebut dispatcher menulis `authstatus='P'` dan tidak diubah (`docs/reference/tsd/finance/02-fund-distribution.md:771`) — laporan ini menampilkannya apa adanya.
- Cabang = **cabang item** `i.branchcode` (`v_distribution.sql:15`), sedangkan cabang header `t.branchcode` tidak dipakai.
- ⚠ **Potensi duplikasi baris**: `LEFT JOIN productaccount` (satu akun bisa terpetakan ke >1 produk?) dan sub-query anggaran per item tanpa `DISTINCT` — baris & `SUM(amount)` berlipat bila relasi 1:N. Verifikasi data.
- Tanda: `D` = +ekuiv, `C` = −ekuiv (`v_distribution.sql:26`) — retur penyaluran mengurangi. Nominal memakai `ekuivalenamount` (setara IDR), bukan `amount` mata uang asli.
- `fund_entity::text = $n` — cast pada kolom (kemungkinan integer) mencegah penggunaan index ⚠.
- Urutan `ORDER BY actualdate, branch_name, transactionno` tidak unik ⇒ paginasi `OFFSET` dapat tidak stabil ⚠.
- Data PII: kolom `donorname` dan rekening bank (`bank_account_no/name`) keluar ke UI & xlsx; scope cabang hanya dari BFF.
- Dokumen desain terkait: `docs/todos/2026-06-22-laporan-penyaluran-zakat/plan.md` merujuk `v_distribution`/laporan penyaluran zakat (laporan program, bukan laporan ini) — tidak dibandingkan lebih jauh ⚠.

---

<a id="collection"></a>
## Penghimpunan Dana

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.fund_collection` (`MK:28`); sidebar "Penghimpunan Dana" (`MN:121`) |
| Route FE / view | `/finance/reports/fund-collection`, name `finance-reports-fund-collection` (`RT:482-485`) → `FE/ReportFundCollectionView.vue` |
| Endpoint BFF | `GET /api/finance/report/collection` (`BFF:810`), `…/collection/rekap` (`BFF:828`), export (`BFF:843`), branches (`BFF:804`). `require_menu("finance.reports.fund_collection")` (`BFF:26`) |
| Scope cabang | `_resolve_branch` (`BFF:52-74`) untuk ketiga endpoint data |
| Endpoint report-api | `GET /finance/report/collection` (`RA/router.py:696`) → `collection_page` (`RA/service.py:1692`); `GET …/collection/rekap` (`RA/router.py:707`) → `collection_rekap` (`RA/service.py:1728`); export `RA/router.py:715` → `collection_count` (`:1684`) + `collection_rows` (`:1716`) + `collection_rekap` |
| Parameter → bind | `begin`→`$1`, `end`→`$2`, `branch`→`$3`, `fund` (opsional `'1'..'5'`)→`$3|$4`, `page`, `page_size` (FE default 25, dapat diganti lewat `TablePagination`). `/rekap` hanya `begin`,`end`,`branch` (tanpa `fund`) |
| Urutan & paginasi | `ORDER BY actualdate, branch_name, transactionno` + `LIMIT/OFFSET`; rekap diurut di Python per `fund_entity`; ekspor `LIMIT 50000` |
| Tampilan | "Tampilkan" memanggil **dua** endpoint paralel (`collection` + `collection/rekap`) (`FE/ReportFundCollectionView.vue:86-96,150`); pindah halaman hanya memanggil `collection` (`:99-104`) |

### SQL (berurutan)

Dasar WHERE (`_coll_where`, `RA/service.py:1666-1675`): sama bentuknya dengan Penyaluran:

```
actualdate >= $1::date AND actualdate <= $2::date
[ AND branch_code = $3 ]
[ AND fund_entity::text = $3|$4 ]
```

Kolom (`_COLL_COLS`, `:1659-1663`): `to_char(actualdate,'YYYY-MM-DD') AS actualdate, branch_name, account_name, description, fund_entity, channel, amount, donorname, marketerid, referenceno, inputer, transactionno, bank_account_no, bank_account_name`.

```sql
-- COL.1 (service.py:1698-1700) total baris + nominal
SELECT count(*) n, COALESCE(SUM(amount),0)::float8 s FROM dwh.v_collection
WHERE <dasar WHERE>;

-- COL.2 (service.py:1702-1706) halaman data
SELECT to_char(actualdate,'YYYY-MM-DD') AS actualdate, branch_name, account_name, description,
       fund_entity, channel, amount, donorname, marketerid, referenceno, inputer, transactionno,
       bank_account_no, bank_account_name
FROM dwh.v_collection
WHERE <dasar WHERE>
ORDER BY actualdate, branch_name, transactionno
LIMIT $n OFFSET $n+1;
```

<a id="collection-rekap"></a>
**Rekap per dana** (`collection_rekap`, `RA/service.py:1728-1771`) — dua query, dijalankan berurutan:

Klausa: saldo awal `bclause = actualdate < $1::date [AND branch_code = $2]` (`:1734-1741`); mutasi `mclause = actualdate >= $1::date AND actualdate <= $2::date [AND branch_code = $3]`.

```sql
-- COL.3 (service.py:1743-1746) saldo awal per dana (seluruh riwayat sebelum begin)
SELECT fund_entity, COALESCE(SUM(amount),0)::float8 bal FROM dwh.v_collection
WHERE actualdate < $1::date [AND branch_code = $2] GROUP BY fund_entity;
-- $1 = begin, $2 = branch

-- COL.4 (service.py:1747-1750) mutasi periode + jumlah donor unik per dana
SELECT fund_entity, COALESCE(SUM(amount),0)::float8 mut, count(DISTINCT donorid) donors
FROM dwh.v_collection
WHERE actualdate >= $1::date AND actualdate <= $2::date [AND branch_code = $3]
GROUP BY fund_entity;
-- $1 = begin, $2 = end, $3 = branch
```

Python: `closing = opening + movement` per `fund_entity` **yang muncul di COL.4** (`:1754-1769`), `grand_total` = jumlah semua baris; `donors` grand = jumlah donor per dana (`:1769`).

Ekspor (`RA/router.py:715-735`), urutan: `COL.5` (count) → `COL.6` (rows) → `COL.3`+`COL.4` (rekap, tanpa filter `fund`):

```sql
-- COL.5 (service.py:1688) pra-cek batas
SELECT count(*) n FROM dwh.v_collection WHERE <dasar WHERE>;     -- > 50000 ⇒ 422 REPORT_TOO_LARGE

-- COL.6 (service.py:1720-1724) seluruh baris
SELECT <kolom sama dengan COL.2> FROM dwh.v_collection WHERE <dasar WHERE>
ORDER BY actualdate, branch_name, transactionno LIMIT 50000;
```

Pasca-proses: `fund_label` dari `_FUND_LABEL` (`:1572,1678-1681`).

### View DWH & tabel sumber

| View | File migrasi | Definisi |
|---|---|---|
| `dwh.v_collection` | `DWH/v_collection.sql:12-41` | [lihat](#v-collection) |

Tabel dasar: `transaction.accounttransactionitem` (a; `accounttitype='D'`), `transactionitem`, `transaction`, `financialaccount` (×2), `branch`. Turunan: `dwh.agg_collection_daily` (`DWH/agg_collection_daily.sql`) membaca view yang sama untuk **dashboard**, bukan untuk laporan ini.

### Catatan review

- ⚠ **Tanpa filter `authstatus`**, padahal dashboard penghimpunan memakai `authstatus='T'` (`DWH/agg_collection_daily.sql:54`; `fundraising/dashboard/service.py:56`). Angka laporan ini dan dashboard bisa berbeda untuk data yang sama. Lihat [Temuan #1](#temuan).
- ⚠ **Rekap membuang dana tanpa mutasi**: loop hanya pada `mut_rows` (`RA/service.py:1754`); dana yang punya saldo awal tetapi tak ada mutasi di periode tidak muncul dan tidak masuk `grand_total` (saldo awal/akhir total jadi kurang).
- ⚠ `grand_total.donors` = penjumlahan jumlah donor per dana (`:1769`) ⇒ donor yang menyumbang ke >1 dana terhitung ganda.
- Saldo awal `actualdate < begin` tanpa batas bawah ⇒ scan seluruh riwayat per "Tampilkan" dan per ekspor (COL.3 dijalankan lagi saat ekspor). `count(DISTINCT donorid)` + `GROUP BY` pada rentang besar berat ⚠.
- Tanda: `C` = +, `D` = − (`v_collection.sql:24`), kebalikan Penyaluran; nominal `ekuivalenamount`.
- Cabang = cabang item `i.branchcode`. `fund_entity::text = $n` memblokir index.
- Ekspor menghitung rekap **tanpa** filter `fund` sementara baris detail terfilter ⇒ rekap di xlsx tidak konsisten dengan detail bila `fund` dipilih ⚠ (`RA/router.py:726` — `collection_rekap(b, begin, end)`).
- `marketerid`, `donorname`, rekening bank (PII) keluar ke UI/xlsx.
- Urutan tidak unik ⇒ paginasi bisa tidak stabil.

---

<a id="employee-ar"></a>
## Piutang pada Karyawan

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.employee_receivable` (`MK:29`); sidebar "Piutang pada Karyawan" (`MN:127`) |
| Route FE / view | `/finance/reports/employee-receivable`, name `finance-reports-employee-receivable` (`RT:494-497`; `meta.arEndpoint='employee-ar'`, `arFile='piutangkaryawan'`) → `FE/ReportARSummaryView.vue` (dipakai bersama 3 menu AR) |
| Endpoint BFF | `GET /api/finance/report/employee-ar` (`BFF:892`) → `_ar_proxy` (`BFF:863`); export (`BFF:898`) → `_ar_proxy_export` (`BFF:875`); branches (`BFF:886`). `require_menu("finance.reports.employee_receivable")` (`BFF:27`) |
| Scope cabang | `_resolve_branch` di `_ar_proxy` (`BFF:863-872`) |
| Endpoint report-api | `GET /finance/report/employee-ar` (`RA/router.py:757`) → `_ar_data("E", …)` (`:739`) → `ar_summary` (`RA/service.py:1787`); export `RA/router.py:762` → `_ar_export("E", …)` (`:746`) |
| Parameter → bind | `begin`→`$2`, `end`→`$3`, `branch`→`$4` (opsional); `$1` = `ar_type` = `'E'` (konstanta router). **Tanpa paginasi**, tanpa `fund`/filter lain |
| Urutan & paginasi | `ORDER BY ar.accountname`; seluruh baris dikembalikan sekali (tanpa `LIMIT`) |
| Tampilan | "Tampilkan" (`FE/ReportARSummaryView.vue:115`) |

### SQL (berurutan)

Hanya **satu** query (`ar_summary`, `RA/service.py:1797-1824`), dijalankan sekali; ekspor menjalankan fungsi yang sama (`_ar_export`, `RA/router.py:746-754`) ⇒ **SQL ekspor = ARS.1**.

```sql
-- ARS.1 (service.py:1797-1824) ringkasan piutang per akun AR
WITH ar AS (
    SELECT accountno, accountname, debtor_description
    FROM dwh.v_ar_account v
    WHERE v.ar_type = $1 [AND v.branch_code = $4]           -- branch_clause (:1793-1796)
),
mut AS (
    SELECT e.accountno,
        SUM(CASE WHEN c.actualdate < $2::date
                 THEN (CASE WHEN d.mutationtype='D' THEN d.amount ELSE -d.amount END)
                 ELSE 0 END) AS opening_balance,
        SUM(CASE WHEN c.actualdate >= $2::date AND c.actualdate <= $3::date AND d.mutationtype='D'
                 THEN d.amount ELSE 0 END) AS debet,
        SUM(CASE WHEN c.actualdate >= $2::date AND c.actualdate <= $3::date AND d.mutationtype='C'
                 THEN d.amount ELSE 0 END) AS kredit
    FROM transaction.accounttransactionitem e
    JOIN transaction.transactionitem d ON d.transactionitemid = e.transactionitemid
    JOIN transaction.transaction c     ON c.transactionid = d.transactionid
    WHERE e.accountno IN (SELECT accountno FROM ar) AND c.actualdate <= $3::date
    GROUP BY e.accountno
)
SELECT ar.accountno, ar.accountname, ar.debtor_description,
       COALESCE(m.opening_balance, 0)::float8 AS opening_balance,
       COALESCE(m.debet, 0)::float8 AS debet,
       COALESCE(m.kredit, 0)::float8 AS kredit
FROM ar LEFT JOIN mut m ON m.accountno = ar.accountno
ORDER BY ar.accountname;
-- $1 = ar_type ('E' di sini; 'D' = Non-Karyawan; 'C' = Uang Muka), $2 = begin, $3 = end, $4 = branch (bila ada)
```

Pasca-proses Python (`RA/service.py:1826-1852`): `closing_balance = opening_balance + debet − kredit` per akun; `grand_total` = jumlah kolom; `title` = "Piutang pada Karyawan" (`_AR_TITLE`, `:1780-1784`); `with_debtor = (ar_type == 'D')`.

### View DWH & tabel sumber

| View | File migrasi | Definisi |
|---|---|---|
| `dwh.v_ar_account` | `DWH/v_ar_account.sql:12-21` | [lihat](#v-ar-account) |

Tabel dasar (view): `transaction.financialaccount` (a), `transaction.accountreceivable` (b), `transaction.externaldebtor` (c, LEFT). Tabel langsung di query (`mut`): `transaction.accounttransactionitem`, `transactionitem`, `transaction`.

### Catatan review

- ⚠ **Satu-satunya laporan grup ini yang membaca `transaction.*` langsung** (bukan lewat `dwh.*`) — bergantung pada hak pool `dwh` terhadap skema `transaction`; komentar `service.py:1-6` menyebut "pool dwh read-only".
- ⚠ Tanpa filter `authstatus` pada `transaction.transaction c` (mutasi belum terotorisasi ikut menggeser saldo).
- Tanda saldo: `D` menambah piutang, `C` mengurangi (aset) — konvensi dikodekan di `CASE`. Saldo bisa negatif (kelebihan bayar) dan tidak dibulatkan; `float8` (kemungkinan selisih pecahan) ⚠.
- Cabang di-scope pada **akun AR** (`v_ar_account.branch_code` = `financialaccount.branchcode`), bukan pada transaksi; mutasi akun lintas cabang tetap terhitung.
- Semua akun AR bertipe `E` ditampilkan, termasuk yang nol/berstatus tidak aktif — tidak ada filter `financialaccount.status` ⚠.
- `e.accountno IN (SELECT accountno FROM ar)` + `c.actualdate <= $3` melakukan agregasi atas seluruh riwayat akun (tanpa batas bawah) — berat bila akun banyak ⚠.
- Tidak ada SQL dinamis berbahaya: hanya fragmen `branch_clause` konstan; nilai lewat bind.
- Perbedaan desain: lihat `docs/reference/history/piutang-pinjam-bayar.md` / `piutang-pinjam-bayar-plan.md` untuk proses piutang; tidak ada dokumen desain laporan ini di `history/` ⚠.

---

<a id="external-ar"></a>
## Piutang pada Non-Karyawan

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.non_employee_receivable` (`MK:30`); sidebar "Piutang pada Non-Karyawan" (`MN:128`) |
| Route FE / view | `/finance/reports/non-employee-receivable`, name `finance-reports-non-employee-receivable` (`RT:500-503`; `arEndpoint='external-ar'`, `arFile='piutangnonkaryawan'`) → `FE/ReportARSummaryView.vue` |
| Endpoint BFF | `GET /api/finance/report/external-ar` (`BFF:910`), export (`BFF:916`), branches (`BFF:904`). `require_menu("finance.reports.non_employee_receivable")` (`BFF:28`); proxy `_ar_proxy` / `_ar_proxy_export` |
| Scope cabang | `_resolve_branch` (`BFF:863-872`) |
| Endpoint report-api | `GET /finance/report/external-ar` (`RA/router.py:767`) → `_ar_data("D", …)`; export `RA/router.py:772` → `_ar_export("D", …)` |
| Parameter → bind | identik dengan [Piutang pada Karyawan](#employee-ar) dengan `$1 = 'D'` |
| Urutan & paginasi | `ORDER BY ar.accountname`; tanpa paginasi |
| Tampilan | "Tampilkan"; kolom debitur (`with_debtor = true`, `debtor_description` dari `externaldebtor.description`) |

### SQL

Sama dengan **[ARS.1](#employee-ar)** (`RA/service.py:1797-1824`), bind `$1 = 'D'`. Ekspor memakai query yang sama (`RA/router.py:746-754`).

### View DWH & tabel sumber

`dwh.v_ar_account` ([definisi](#v-ar-account)) — `LEFT JOIN transaction.externaldebtor c ON b.debtorid = c.debtorid` bermakna untuk tipe `D`. Tabel mutasi: `accounttransactionitem`, `transactionitem`, `transaction`.

### Catatan review

Seluruh catatan [Piutang pada Karyawan](#employee-ar) berlaku. Tambahan:

- ⚠ Bila `externaldebtor` memiliki >1 baris untuk satu `debtorid` (tidak mungkin bila PK; verifikasi DDL) baris akun akan berlipat.
- Daftar debitur non-karyawan juga mencakup nama/identitas debitur eksternal (PII) ke UI & xlsx.
- TSD terkait penulisan data: `docs/reference/tsd/finance/08-receivable.md` (Debitur Non Karyawan).

---

<a id="cash-advance"></a>
## Rekapitulasi Uang Muka

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.activity_cash_advance` (`MK:31`); sidebar "Rekapitulasi Uang Muka" (`MN:130`); judul route "Rekapitulasi Uang Muka Kegiatan" |
| Route FE / view | `/finance/reports/activity-cash-advance`, name `finance-reports-activity-cash-advance` (`RT:506-509`; `arEndpoint='cash-advance'`, `arFile='rekapuangmuka'`) → `FE/ReportARSummaryView.vue` |
| Endpoint BFF | `GET /api/finance/report/cash-advance` (`BFF:928`), export (`BFF:934`), branches (`BFF:922`). `require_menu("finance.reports.activity_cash_advance")` (`BFF:29`) |
| Scope cabang | `_resolve_branch` (`BFF:863-872`) |
| Endpoint report-api | `GET /finance/report/cash-advance` (`RA/router.py:777`) → `_ar_data("C", …)`; export `RA/router.py:782` → `_ar_export("C", …)` |
| Parameter → bind | identik dengan [Piutang pada Karyawan](#employee-ar) dengan `$1 = 'C'` |
| Urutan & paginasi | `ORDER BY ar.accountname`; tanpa paginasi |
| Tampilan | "Tampilkan" |

### SQL

Sama dengan **[ARS.1](#employee-ar)** (`RA/service.py:1797-1824`), bind `$1 = 'C'`. Ekspor memakai query yang sama.

### View DWH & tabel sumber

`dwh.v_ar_account` ([definisi](#v-ar-account)) + mutasi dari `accounttransactionitem`/`transactionitem`/`transaction` (sama).

### Catatan review

Seluruh catatan [Piutang pada Karyawan](#employee-ar) berlaku. Tambahan:

- Slug endpoint `cash-advance` (rekap) mudah tertukar dengan `cashadvance-list` (daftar transaksi). Keduanya berbeda: rekap = saldo per akun AR; list = transaksi (lihat [#cashadvance-list](#cashadvance-list)).
- ⚠ Tidak diketahui dari kode apakah akun uang muka (`accountreceivabletype='C'`) mengikuti konvensi D = pencairan, C = LPJ/pengembalian yang sama dengan `E`/`D`; rumus saldo diasumsikan sama untuk ketiganya. Verifikasi dengan data uang muka nyata (TSD finance 07).

---

<a id="cashadvance-list"></a>
## List Transaksi Uang Muka

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.cash_advance_list` (`MK:32`); sidebar "List Transaksi Uang Muka" (`MN:131`) |
| Route FE / view | `/finance/reports/cash-advance-list`, name `finance-reports-cash-advance-list` (`RT:512-515`) → `FE/ReportCashAdvanceListView.vue` |
| Endpoint BFF | `GET /api/finance/report/cashadvance-list` (`BFF:949`), export (`BFF:965`), branches (`BFF:943`). `require_menu("finance.reports.cash_advance_list")` (`BFF:30`) |
| Scope cabang | `_resolve_branch` (`BFF:52-74`) |
| Endpoint report-api | `GET /finance/report/cashadvance-list` (`RA/router.py:790`) → `cashadvance_page` (`RA/service.py:1893`); export `RA/router.py:802` → `cashadvance_count` (`:1885`) + `cashadvance_rows` (`:1915`) |
| Parameter → bind | `begin`→`$1`, `end`→`$2`, `branch`→`$3`, `employee` (opsional; **tidak diteruskan BFF**, lihat catatan) → `employeeidnumber = $n`, `lpj` (`'S'`/`'B'`/kosong) → fragmen konstan tanpa bind, `page`, `page_size` (FE 25) |
| Urutan & paginasi | `ORDER BY actualdate, accountname, transactionitemid` + `LIMIT/OFFSET`; ekspor `LIMIT 50000` |
| Tampilan | "Tampilkan" (`FE/ReportCashAdvanceListView.vue:101`); filter status LPJ: Semua / Belum ada LPJ (`B`) / Sudah ada LPJ (`S`) (`:38`) |

### SQL (berurutan)

Dasar WHERE (`_ca_where`, `RA/service.py:1863-1876`):

```
actualdate >= $1::date AND actualdate <= $2::date
[ AND branch_code = $3 ]
[ AND employeeidnumber = $n ]         -- hanya bila employee terisi
[ AND has_lpj = true  ]               -- bila lpj='S' (fragmen konstan, tanpa bind)
[ AND has_lpj = false ]               -- bila lpj='B'
```

Kolom (`_CA_COLS`, `:1857-1860`): `to_char(actualdate,'YYYY-MM-DD') AS actualdate, accountno, accountname, transactionno, referenceno, description, inputer, amount, ekuiv, currency_name, has_lpj, return_transactionno`.

```sql
-- CAL.1 (service.py:1897-1899) total baris + nominal ekuivalen
SELECT count(*) n, COALESCE(SUM(ekuiv),0)::float8 s FROM dwh.v_cashadvance_trx
WHERE <dasar WHERE>;

-- CAL.2 (service.py:1901-1905) halaman data
SELECT to_char(actualdate,'YYYY-MM-DD') AS actualdate, accountno, accountname, transactionno,
       referenceno, description, inputer, amount, ekuiv, currency_name, has_lpj, return_transactionno
FROM dwh.v_cashadvance_trx
WHERE <dasar WHERE>
ORDER BY actualdate, accountname, transactionitemid
LIMIT $n OFFSET $n+1;
```

Ekspor (`RA/router.py:802-816`):

```sql
-- CAL.3 (service.py:1889) pra-cek batas
SELECT count(*) n FROM dwh.v_cashadvance_trx WHERE <dasar WHERE>;     -- > 50000 ⇒ 422

-- CAL.4 (service.py:1919-1923) seluruh baris
SELECT <kolom sama dengan CAL.2> FROM dwh.v_cashadvance_trx WHERE <dasar WHERE>
ORDER BY actualdate, accountname, transactionitemid LIMIT 50000;
```

Pasca-proses: `lpj_label` = "Sudah Ada LPJ" / "Belum ada LPJ" (`_ca_decorate`, `:1879-1882`).

### View DWH & tabel sumber

| View | File migrasi | Definisi |
|---|---|---|
| `dwh.v_cashadvance_trx` | `DWH/v_program_reports.sql:9-37` | [lihat](#v-cashadvance-trx) |

Tabel dasar: `transaction.accounttransactionitem` (a; `accounttitype='C' AND cattype='D'`), `transactionitem`, `transaction`, `currency`, `accountreceivable`, `financialaccount`, `transactionitem`/`transaction` (return), `cashadvancereturninfo` (EXISTS untuk `has_lpj`).

### Catatan review

- ⚠ **Filter `employee` mati**: report-api menerima `employee` (`RA/router.py:793`) tetapi BFF `cashadvance_list` tidak memiliki parameter itu dan tidak meneruskannya (`BFF:949-962`), FE pun tidak mengirimnya. Fungsi tidak dapat dipakai dari UI (kode tak terjangkau).
- ⚠ Nilai `lpj` selain `S`/`B` diabaikan diam-diam (tidak divalidasi di BFF maupun report-api). Aman dari injeksi (fragmen konstan), tapi tidak 422.
- Tanpa filter `authstatus` (kolom `c.authstatus` diekspos saja, `v_program_reports.sql:19`).
- Cabang = `financialaccount.branchcode` akun uang muka (`g.branchcode`), bukan cabang transaksi.
- `has_lpj` = EXISTS terkorelasi per baris pada `cashadvancereturninfo.sourcetransactionid = c.transactionid` — hubungan ke **transaksi** (bukan ke item): bila satu transaksi uang muka punya beberapa item/akun, `has_lpj` sama untuk semua ⚠. Beban: subquery dieksekusi per baris.
- Urutan sudah unik (`transactionitemid` sebagai tie-break) — paginasi stabil, tidak seperti laporan lain di grup ini.
- Ekuiv vs amount: total memakai `ekuiv` (setara IDR) sedangkan kolom `amount` di grid dalam mata uang asli — judul total perlu dipastikan ⚠.

---

<a id="program-realization"></a>
## Piutang Realisasi Penyaluran

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.receivable_realization` (`MK:34`); sidebar "Piutang Realisasi Penyaluran" (`MN:133`) |
| Route FE / view | `/finance/reports/receivable-realization`, name `finance-reports-receivable-realization` (`RT:524-527`) → `FE/ReportReceivableRealizationView.vue` |
| Endpoint BFF | `GET /api/finance/report/program-realization` (`BFF:986`) → `_ar_proxy`; export (`BFF:992`) → `_ar_proxy_export`; branches (`BFF:980`). `require_menu("finance.reports.receivable_realization")` (`BFF:31`) |
| Scope cabang | `_resolve_branch` (`BFF:863-872`) |
| Endpoint report-api | `GET /finance/report/program-realization` (`RA/router.py:819`) → `program_realization` (`RA/service.py:1930`); export `RA/router.py:827` → fungsi yang sama |
| Parameter → bind | `begin`→`$1`, `end`→`$2`, `branch`→`$3` (opsional). Tanpa paginasi |
| Urutan & paginasi | `ORDER BY realizationdate, memo_number`; **tanpa `LIMIT`** (tidak ada CAP) |
| Tampilan | "Tampilkan" (`FE/ReportReceivableRealizationView.vue:82`) |

### SQL (berurutan)

Satu query; ekspor menjalankan query yang sama (`RA/router.py:827-835` memanggil `program_realization(b, begin, end)`) ⇒ **SQL ekspor = PRL.1**.

```sql
-- PRL.1 (service.py:1939-1943) daftar realisasi + jumlah yang sudah dilaporkan (LPJ)
SELECT to_char(realizationdate,'YYYY-MM-DD') AS realizationdate, memo_number,
       realization_type, description, amount, report_amount, employee_name, input_user, report_user
FROM dwh.v_program_realization
WHERE realizationdate >= $1::date AND realizationdate <= $2::date
  [AND branch_code = $3]
ORDER BY realizationdate, memo_number;
```

Pasca-proses (`RA/service.py:1945-1958`): `report_amount` NULL → 0; `outstanding = amount − report_amount` (tidak dibatasi ≥ 0); `type_label` dari `_REALTYPE` (`R` Rutin / `N` Non Rutin, `:1927`); `grand_total` = jumlah `amount`, `report_amount`, `outstanding`.

### View DWH & tabel sumber

| View | File migrasi | Definisi |
|---|---|---|
| `dwh.v_program_realization` | `DWH/v_program_reports.sql:41-66` | [lihat](#v-program-realization) |

Tabel dasar (skema **program**, bukan transaction): `program.realizationmemo` (m), `program.realization` (r; `statusreceivables='Y'`), `program.vemployee` (e), sub-query `program.statusreceivablereport` + `program.statusrecrepdetail` (laporan LPJ; `reportdetailstatus IN ('1','2')`).

### Catatan review

- ⚠ **Potensi duplikasi realisasi**: sub-query `q` di-`GROUP BY realizationid, receivablereportuserinput, receivablereportdate` (`v_program_reports.sql:59-64`); bila satu realisasi punya >1 laporan dengan user/tanggal berbeda, baris realisasi (dan `amount`) muncul berulang dan `grand_total.amount`/`outstanding` berlebih. Verifikasi dengan data.
- Cabang = `program.realization.branchcode` (`r.branchcode`) — scope cabang BFF efektif, tetapi `realizationmemo.branchcode` tidak dibandingkan.
- Inner join `program.vemployee`: realisasi tanpa pegawai terkait hilang ⚠.
- Tidak ada `LIMIT`/CAP: periode panjang mengembalikan seluruh baris sekaligus ke BFF & FE (tanpa paginasi).
- `outstanding` bisa negatif bila laporan > realisasi (tidak diperingatkan).
- Tidak menyentuh `authstatus` (modul program memiliki alur sendiri; `transaction.*` tidak dipakai).
- TSD terkait: `docs/reference/tsd/program/07-realization.md` (merujuk view ini).

---

<a id="realization-memo"></a>
## Realisasi Project (Memo)

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.memo_realization` (`MK:33`); sidebar "Realisasi Project (Memo)" (`MN:132`); judul route "Laporan Realisasi Project (Memo)" |
| Route FE / view | `/finance/reports/memo-realization`, name `finance-reports-memo-realization` (`RT:518-521`) → `FE/ReportMemoRealizationView.vue` |
| Endpoint BFF | `GET /api/finance/report/realization-memo` (`BFF:1004`), export (`BFF:1019`), branches (`BFF:998`). `require_menu("finance.reports.memo_realization")` (`BFF:32`) |
| Scope cabang | `_resolve_branch` (`BFF:52-74`) |
| Endpoint report-api | `GET /finance/report/realization-memo` (`RA/router.py:838`) → `realization_memo` (`RA/service.py:1961`); export `RA/router.py:846` → fungsi yang sama |
| Parameter → bind | `begin`→`$1`, `end`→`$2`, `branch`→`$3` (opsional), `q` (opsional; pencarian nomor/subjek memo) → `$n` = `'%' + UPPER(q) + '%'` (dipakai dua kali dalam satu `$n`) |
| Urutan & paginasi | `ORDER BY memo_date, memo_number LIMIT 50000`; **tanpa paginasi UI** |
| Tampilan | "Tampilkan" (`FE/ReportMemoRealizationView.vue:80`) |

### SQL (berurutan)

Satu query; ekspor = query yang sama (`RA/router.py:846-857`).

```sql
-- RMM.1 (service.py:1973-1977) ringkasan per memo
SELECT to_char(memo_date,'YYYY-MM-DD') AS memo_date, memo_number, memo_subject,
       memo_amount, total_realisasi, total_return, realisasi_count
FROM dwh.v_realization_memo
WHERE memo_date >= $1::date AND memo_date <= $2::date
  [AND branch_code = $3]
  [AND (upper(memo_number) LIKE $n OR upper(memo_subject) LIKE $n)]    -- q (:1970-1972); $n = '%' || upper(q) || '%' dari Python
ORDER BY memo_date, memo_number LIMIT 50000;
```

Pasca-proses (`RA/service.py:1979-1990`): `outstanding = memo_amount − total_realisasi` (**`total_return` tidak dikurangkan**); `grand_total` jumlah `memo_amount`, `total_realisasi`, `total_return`, `outstanding`.

### View DWH & tabel sumber

| View | File migrasi | Definisi |
|---|---|---|
| `dwh.v_realization_memo` | `DWH/v_program_reports.sql:70-91` | [lihat](#v-realization-memo) |

Tabel dasar: `program.realizationmemo` (m), `program.realization` (agregat `SUM(realizationamount)`, `COUNT(*)` per memo), `program.realizationreturn` (agregat `SUM(returnamount)` via `realization`).

### Catatan review

- ⚠ **Pemotongan diam-diam**: `LIMIT 50000` tanpa indikator `capped` (berbeda dari UPZ) — total & `outstanding` dihitung hanya dari baris terpotong.
- `q` aman dari injeksi (bind), tetapi karakter `%`/`_` tidak di-escape ⇒ pengguna dapat memakai wildcard (perilaku, bukan celah).
- `outstanding = memo_amount − total_realisasi` mengabaikan `total_return` — apakah pengembalian harus menambah sisa? ⚠ konfirmasi dengan bisnis (legacy `fDistProjectByMemo_List`).
- `total_realisasi` menjumlah **semua** realisasi memo (tidak ada filter `statusreceivables`/status otorisasi), berbeda dari Piutang Realisasi yang hanya `statusreceivables='Y'`.
- Filter tanggal pada `memo_date` (tanggal memo), bukan tanggal realisasi.
- Cabang = `realizationmemo.branchcode`; realisasi/return cabang lain tetap dijumlahkan ke memo ⚠.

---

<a id="upz"></a>
## List Transaksi UPZ

| Item | Nilai |
|---|---|
| Menu key | `finance.reports.upz` (`MK:35`); sidebar "List Transaksi UPZ" (`MN:135`) |
| Route FE / view | `/finance/reports/upz`, name `finance-reports-upz` (`RT:530-533`) → `FE/ReportUpzView.vue` |
| Endpoint BFF | `GET /api/finance/report/upz` (`BFF:1043`) → `_ar_proxy`; export (`BFF:1049`) → `_ar_proxy_export`; branches (`BFF:1037`). `require_menu("finance.reports.upz")` (`BFF:33`) |
| Scope cabang | `_resolve_branch` (`BFF:863-872`) |
| Endpoint report-api | `GET /finance/report/upz` (`RA/router.py:860`) → `upz_trx` (`RA/service.py:2001`); export `RA/router.py:868` → fungsi yang sama |
| Parameter → bind | `begin`→`$1`, `end`→`$2`, `branch`→`$3` (opsional). Tanpa paginasi |
| Urutan & paginasi | `ORDER BY account_code, journal_date, transactionno LIMIT 50001`; dikelompokkan per akun di Python |
| Tampilan | "Tampilkan" (`FE/ReportUpzView.vue:71`); bila `capped` → alert "Hasil dibatasi 50.000 baris" (`:75`) |

### SQL (berurutan)

Satu query; ekspor = query yang sama (`RA/router.py:868-876`).

```sql
-- UPZ.1 (service.py:2009-2019; filter tetap _UPZ_FILTER :1995-1998; LIMIT = CAP+1 = 50001)
SELECT account_code, account_name,
       to_char(journal_date,'YYYY-MM-DD') AS journal_date,
       transactionno, transactioncode, trxtypedesc,
       additionaldescription, description, subaccountcode, subaccountname,
       amount_debit, amount_credit
FROM dwh.v_upz_trx
WHERE journal_date >= $1::date AND journal_date <= $2::date
  [AND branch_code = $3]
  AND ((has_210302 AND amount_credit <> 0 AND account_code <> '210302')
       OR (has_110109 AND amount_debit <> 0 AND transactioncode = 'TI'))
ORDER BY account_code, journal_date, transactionno
LIMIT 50001;
```

Pasca-proses (`RA/service.py:2020-2064`): `capped = len(rows) > 50000`, dipotong ke 50000; kelompok per `account_code` dengan `total_debit/total_credit` dan `net = debit − credit`; `trxtype = trxtypedesc || transactioncode`; `description` ditambah `(additionaldescription)`; `subaccount = subaccountcode - subaccountname`.

### View DWH & tabel sumber

| View | File migrasi | Definisi |
|---|---|---|
| `dwh.v_upz_trx` | `DWH/v_upz_trx.sql:13-37` | [lihat](#v-upz-trx) |

Tabel dasar: `transaction.journalitem` (ji), `journal` (j), `account` (a), `transaction` (t, LEFT via `journalno`), `transactiontype` (ty, LEFT), serta dua `EXISTS` terkorelasi ke `journalitem` (akun `210302` dan `110109`).

### Catatan review

- Filter bisnis di-hardcode: akun UPZ `210302` (TITIPAN PENYALURAN UPZ) dan `110109` (PENAMPUNGAN ZAKAT UPZ), `transactioncode='TI'` (`v_upz_trx.sql:3-6`; `service.py:1995-1998`) — literal di kode, bukan konfigurasi ⚠.
- ⚠ Sumber **jurnal**, bukan transaksi: cabang = `journalitem.branch_code`, tanggal = `journal_date`. Tidak ada filter `authstatus` transaksi (LEFT JOIN `transaction`) — jurnal tanpa transaksi (null `transactionno`) ikut tampil.
- ⚠ **Berat**: dua `EXISTS` terkorelasi dihitung untuk setiap baris `journalitem` yang memenuhi filter tanggal; `LIMIT 50001` diterapkan setelah `ORDER BY` seluruh hasil. Periode lebar tanpa index pada `journalitem.fl_journal`/`fl_account` ⚠ (cek `EXPLAIN`). Batas timeout pool 30 dtk (`shared/db.py:113`).
- Pemotongan pada ekspor: `build_upz_xlsx` tidak membaca `capped` (grep `capped` di `RA/export.py`: 0) ⇒ xlsx terpotong tanpa peringatan; hanya UI yang memberi alert.
- ⚠ Join `transaction t ON t.journalno = j.journal_no` — bila satu jurnal dipakai >1 transaksi (tidak diharapkan) baris berlipat.
- Hanya satu `LIMIT` tanpa tie-break unik pada `ORDER BY`; hasil terpotong tidak deterministik antar eksekusi.

---

<a id="view-dwh"></a>
## View DWH

Semua view dibuat dengan `CREATE OR REPLACE VIEW` di skema `dwh` dan diterapkan ke DB bisnis (`mziss_laz`; header file juga menyebut `mziss_wakaf`, tetapi wakaf tidak memiliki endpoint pemakainya). File `DWH/v_distribution_reports_branch.sql` **tidak** mengubah view di bawah ini (hanya menyebut `dwh.v_program_realization` sudah punya `branch_code`, `:15`).

<a id="v-amil-cashin"></a>
### `dwh.v_amil_cashin` — `DWH/v_amil_cash.sql:14-32`

Dipakai: [Penerimaan Amil](#amil-cashin).

```sql
CREATE OR REPLACE VIEW dwh.v_amil_cashin AS
SELECT
    t.actualdate                              AS actualdate,
    t.branchcode                              AS branch_code,
    a.account_code                            AS account_code,
    a.account_name                            AS account_name,
    t.description                             AS description,
    i.amount::float8                          AS amount,
    t.referenceno                             AS referenceno,
    t.transactionno                           AS transactionno,
    t.inputer                                 AS inputer,
    t.authstatus                              AS authstatus,
    CASE t.channelcode WHEN 'R' THEN 'Kas Cabang' WHEN 'P' THEN 'Kas Kecil'
         WHEN 'A' THEN 'Bank' ELSE 'Aktiva' END AS channel,
    i.transactionitemid                       AS transactionitemid
FROM transaction.transaction t
JOIN transaction.transactionitem i ON t.transactionid = i.transactionid
JOIN transaction.account a         ON a.account_code = i.refaccountno
WHERE t.transactioncode = 'CI' AND i.mutationtype = 'C';
```

<a id="v-amil-cashout"></a>
### `dwh.v_amil_cashout` — `DWH/v_amil_cash.sql:35-65`

Dipakai: [Pengeluaran Amil](#amil-cashout).

```sql
CREATE OR REPLACE VIEW dwh.v_amil_cashout AS
SELECT
    t.actualdate                              AS actualdate,
    t.branchcode                              AS branch_code,
    a.account_code                            AS account_code,
    a.account_name                            AS account_name,
    t.description                             AS description,
    (CASE WHEN i.mutationtype = 'D' THEN i.amount ELSE -i.amount END)::float8 AS amount,
    t.referenceno                             AS referenceno,
    t.transactionno                           AS transactionno,
    t.inputer                                 AS inputer,
    t.authstatus                              AS authstatus,
    CASE t.channelcode WHEN 'R' THEN 'Kas Cabang' WHEN 'P' THEN 'Kas Kecil'
         WHEN 'A' THEN 'Bank' ELSE 'Aktiva' END AS channel,
    qb.budgetcode                             AS budgetcode,
    qb.budgetitemdescription                  AS budgetitemdescription,
    i.transactionitemid                       AS transactionitemid
FROM transaction.transaction t
JOIN transaction.transactionitem i ON t.transactionid = i.transactionid
JOIN transaction.account a         ON a.account_code = i.refaccountno
LEFT JOIN (
    SELECT bdt.transactionitemid, bdg.budgetcode, bdip.budgetitemdescription
    FROM transaction.budget bdg
    JOIN transaction.budgettransaction bdt ON bdg.budgetid = bdt.budgetid
    JOIN transaction.budgetitem bdi  ON bdg.itemid = bdi.itemid
    JOIN transaction.budgetitem bdip ON bdi.parentitemid = bdip.itemid
) qb ON qb.transactionitemid = i.transactionitemid
WHERE EXISTS (
    SELECT 1 FROM transaction.accounthierarchy ah
    WHERE ah.fl_parentaccountcode = '530000' AND ah.fl_childaccountcode = a.account_code
);
```

<a id="v-distribution"></a>
### `dwh.v_distribution` — `DWH/v_distribution.sql:12-53`

Dipakai: [Penyaluran Dana](#distribution).

```sql
CREATE OR REPLACE VIEW dwh.v_distribution AS
SELECT
    t.actualdate                              AS actualdate,
    i.branchcode                              AS branch_code,
    b.branchname                              AS branch_name,
    gpr.productname                           AS product_name,
    f.accountname                             AS account_name,
    t.description                             AS description,
    a.ashnaf                                  AS ashnaf,
    a.distributioncategory                    AS distribution_category,
    a.fundentity                              AS fund_entity,
    t.channelcode                             AS channel_code,
    CASE t.channelcode WHEN 'R' THEN 'Kas Cabang' WHEN 'P' THEN 'Kas Kecil'
         WHEN 'A' THEN 'Bank' ELSE 'Aktiva' END AS channel,
    (CASE WHEN i.mutationtype = 'D' THEN i.ekuivalenamount ELSE -i.ekuivalenamount END)::float8 AS amount,
    t.donorname                               AS donorname,
    t.referenceno                             AS referenceno,
    t.inputer                                 AS inputer,
    t.transactionno                           AS transactionno,
    t.authstatus                              AS authstatus,
    t.channelaccountno                        AS bank_account_no,
    fc.accountname                            AS bank_account_name,
    qb.budgetcode                             AS budgetcode,
    qb.budgetitemdescription                  AS budgetitemdescription,
    i.transactionitemid                       AS transactionitemid
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem i  ON a.transactionitemid = i.transactionitemid
JOIN transaction.transaction t      ON i.transactionid = t.transactionid
JOIN transaction.financialaccount f ON a.accountno = f.accountno
JOIN transaction.branch b           ON b.branchcode = i.branchcode
LEFT JOIN transaction.productaccount p ON p.accountno = f.accountno
LEFT JOIN transaction.product pr       ON p.productid = pr.productid
LEFT JOIN transaction.product gpr      ON pr.parentproductid = gpr.productid
LEFT JOIN transaction.financialaccount fc ON fc.accountno = t.channelaccountno
LEFT JOIN (
    SELECT bdt.transactionitemid, bdg.budgetcode, bdip.budgetitemdescription
    FROM transaction.budget bdg
    JOIN transaction.budgettransaction bdt ON bdg.budgetid = bdt.budgetid
    JOIN transaction.budgetitem bdi  ON bdg.itemid = bdi.itemid
    JOIN transaction.budgetitem bdip ON bdi.parentitemid = bdip.itemid
) qb ON qb.transactionitemid = i.transactionitemid
WHERE a.accounttitype = 'Z';
```

<a id="v-collection"></a>
### `dwh.v_collection` — `DWH/v_collection.sql:12-41`

Dipakai: [Penghimpunan Dana](#collection) (detail + rekap). Juga dipakai dashboard/`agg_collection_daily` (di luar dokumen ini).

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

<a id="v-ar-account"></a>
### `dwh.v_ar_account` — `DWH/v_ar_account.sql:12-21`

Dipakai: [Piutang pada Karyawan](#employee-ar), [Non-Karyawan](#external-ar), [Rekapitulasi Uang Muka](#cash-advance).

```sql
CREATE OR REPLACE VIEW dwh.v_ar_account AS
SELECT
    a.accountno                 AS accountno,
    a.accountname               AS accountname,
    a.branchcode                AS branch_code,
    b.accountreceivabletype     AS ar_type,
    c.description               AS debtor_description
FROM transaction.financialaccount a
JOIN transaction.accountreceivable b ON a.accountno = b.accountno
LEFT JOIN transaction.externaldebtor c ON b.debtorid = c.debtorid;
```

<a id="v-cashadvance-trx"></a>
### `dwh.v_cashadvance_trx` — `DWH/v_program_reports.sql:9-37`

Dipakai: [List Transaksi Uang Muka](#cashadvance-list).

```sql
CREATE OR REPLACE VIEW dwh.v_cashadvance_trx AS
SELECT
    c.actualdate                              AS actualdate,
    g.branchcode                              AS branch_code,
    g.accountno                               AS accountno,
    g.accountname                             AS accountname,
    c.transactionno                           AS transactionno,
    c.referenceno                             AS referenceno,
    c.description                             AS description,
    c.inputer                                 AS inputer,
    c.authstatus                              AS authstatus,
    b.amount::float8                          AS amount,
    b.ekuivalenamount::float8                 AS ekuiv,
    b.currencycode                            AS currencycode,
    d.full_name                               AS currency_name,
    f.employeeidnumber                        AS employeeidnumber,
    EXISTS (SELECT 1 FROM transaction.cashadvancereturninfo cr
            WHERE cr.sourcetransactionid = c.transactionid) AS has_lpj,
    rtt.transactionno                         AS return_transactionno,
    a.transactionitemid                       AS transactionitemid
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem b   ON a.transactionitemid = b.transactionitemid
JOIN transaction.transaction c        ON b.transactionid = c.transactionid
LEFT JOIN transaction.currency d      ON c.currencycode = d.currency_code
JOIN transaction.accountreceivable f  ON a.accountno = f.accountno
JOIN transaction.financialaccount g   ON f.accountno = g.accountno
LEFT JOIN transaction.transactionitem rt ON rt.transactionitemid = a.returntransactionitemid
LEFT JOIN transaction.transaction rtt    ON rtt.transactionid = rt.transactionid
WHERE a.accounttitype = 'C' AND a.cattype = 'D';
```

<a id="v-program-realization"></a>
### `dwh.v_program_realization` — `DWH/v_program_reports.sql:41-66`

Dipakai: [Piutang Realisasi Penyaluran](#program-realization).

```sql
CREATE OR REPLACE VIEW dwh.v_program_realization AS
SELECT
    r.realizationid                           AS realizationid,
    r.realizationdate                         AS realizationdate,
    r.realizationamount::float8               AS amount,
    r.realizationinputuser                    AS input_user,
    r.realizationtype                         AS realization_type,
    r.realizationdescription                  AS description,
    r.branchcode                              AS branch_code,
    m.realmemonumber                          AS memo_number,
    e.employeename                            AS employee_name,
    q.reportamount                            AS report_amount,
    q.receivablereportuserinput               AS report_user,
    q.receivablereportdate                    AS report_date
FROM program.realizationmemo m
JOIN program.realization r  ON m.realmemoid = r.realmemoid
JOIN program.vemployee e    ON r.employeeid = e.employeeid
LEFT JOIN (
    SELECT t.realizationid, t.receivablereportuserinput, t.receivablereportdate,
           SUM(d.realizationamount)::float8 AS reportamount
    FROM program.statusreceivablereport t
    JOIN program.statusrecrepdetail d ON t.statusreceivableid = d.statusreceivableid
    WHERE d.reportdetailstatus IN ('1', '2')
    GROUP BY t.realizationid, t.receivablereportuserinput, t.receivablereportdate
) q ON q.realizationid = r.realizationid
WHERE r.statusreceivables = 'Y';
```

<a id="v-realization-memo"></a>
### `dwh.v_realization_memo` — `DWH/v_program_reports.sql:70-91`

Dipakai: [Realisasi Project (Memo)](#realization-memo).

```sql
CREATE OR REPLACE VIEW dwh.v_realization_memo AS
SELECT
    m.realmemoid                              AS realmemoid,
    m.realmemonumber                          AS memo_number,
    m.realmemodate                            AS memo_date,
    m.realmemosubject                         AS memo_subject,
    m.realmemoamount::float8                  AS memo_amount,
    m.branchcode                              AS branch_code,
    COALESCE(rz.total_realisasi, 0)::float8   AS total_realisasi,
    COALESCE(rz.cnt, 0)                       AS realisasi_count,
    COALESCE(rt.total_return, 0)::float8      AS total_return
FROM program.realizationmemo m
LEFT JOIN (
    SELECT realmemoid, SUM(realizationamount) AS total_realisasi, COUNT(*) AS cnt
    FROM program.realization GROUP BY realmemoid
) rz ON rz.realmemoid = m.realmemoid
LEFT JOIN (
    SELECT r.realmemoid, SUM(rr.returnamount) AS total_return
    FROM program.realization r
    JOIN program.realizationreturn rr ON rr.realizationid = r.realizationid
    GROUP BY r.realmemoid
) rt ON rt.realmemoid = m.realmemoid;
```

<a id="v-upz-trx"></a>
### `dwh.v_upz_trx` — `DWH/v_upz_trx.sql:13-37`

Dipakai: [List Transaksi UPZ](#upz).

```sql
CREATE OR REPLACE VIEW dwh.v_upz_trx AS
SELECT
    a.account_code                            AS account_code,
    a.account_name                            AS account_name,
    j.journal_no                              AS journal_no,
    j.journal_date                            AS journal_date,
    ji.branch_code                            AS branch_code,
    t.transactionno                           AS transactionno,
    t.transactioncode                         AS transactioncode,
    ty.description                            AS trxtypedesc,
    ji.additionaldescription                  AS additionaldescription,
    ji.description                            AS description,
    ji.subaccountcode                         AS subaccountcode,
    ji.subaccountname                         AS subaccountname,
    ji.amount_debit::float8                   AS amount_debit,
    ji.amount_credit::float8                  AS amount_credit,
    EXISTS (SELECT 1 FROM transaction.journalitem r
            WHERE r.fl_journal = j.journal_no AND r.fl_account = '210302') AS has_210302,
    EXISTS (SELECT 1 FROM transaction.journalitem r
            WHERE r.fl_journal = j.journal_no AND r.fl_account = '110109') AS has_110109
FROM transaction.journalitem ji
JOIN transaction.journal j  ON j.journal_no = ji.fl_journal
JOIN transaction.account a  ON a.account_code = ji.fl_account
LEFT JOIN transaction.transaction t       ON t.journalno = j.journal_no
LEFT JOIN transaction.transactiontype ty  ON ty.transactioncode = t.transactioncode;
```

### Peta view → tabel sumber

| View | Tabel dasar | Skema |
|---|---|---|
| `v_amil_cashin` | `transaction`, `transactionitem`, `account` | transaction |
| `v_amil_cashout` | + `accounthierarchy`, `budget`, `budgettransaction`, `budgetitem` | transaction |
| `v_distribution` | `accounttransactionitem`, `transactionitem`, `transaction`, `financialaccount`, `branch`, `productaccount`, `product`, `budget*` | transaction |
| `v_collection` | `accounttransactionitem`, `transactionitem`, `transaction`, `financialaccount`, `branch` | transaction |
| `v_ar_account` | `financialaccount`, `accountreceivable`, `externaldebtor` | transaction |
| `v_cashadvance_trx` | `accounttransactionitem`, `transactionitem`, `transaction`, `currency`, `accountreceivable`, `financialaccount`, `cashadvancereturninfo` | transaction |
| `v_program_realization` | `realizationmemo`, `realization`, `vemployee`, `statusreceivablereport`, `statusrecrepdetail` | program |
| `v_realization_memo` | `realizationmemo`, `realization`, `realizationreturn` | program |
| `v_upz_trx` | `journalitem`, `journal`, `account`, `transaction`, `transactiontype` | transaction |

Skema kolom: [`docs/reference/datadictionary/transaction.md`](../../datadictionary/transaction.md), [`program.md`](../../datadictionary/program.md), [`dwh.md`](../../datadictionary/dwh.md).

---

<a id="temuan"></a>
## Temuan lintas laporan (ringkasan)

Seluruhnya dari pembacaan kode; **belum** diverifikasi ke data/DB (⚠).

| # | Laporan | Temuan | Rujukan |
|---|---|---|---|
| 1 | Amil (×2), Penyaluran, Penghimpunan, List Uang Muka, Piutang/Uang Muka (mutasi) | **Tidak ada filter `authstatus`** — transaksi belum terotorisasi (`'F'`/`'P'`) ikut dihitung. Dashboard penghimpunan memakai `authstatus='T'`; angka laporan vs dashboard dapat berbeda. Dispatcher penyaluran menulis `'P'` dan tidak diubah (TSD finance 02) | `RA/service.py` (tanpa `authstatus`); `fundraising/dashboard/service.py:56,206`; `finance/02-fund-distribution.md:771` |
| 2 | List Uang Muka | Filter `employee` tidak terjangkau dari UI (BFF tidak meneruskan) | `RA/router.py:793`; `BFF:949-962` |
| 3 | Penghimpunan (rekap) | Dana tanpa mutasi periode dihilangkan dari rekap & grand total; donor grand total dihitung ganda; ekspor memakai rekap tanpa filter `fund` | `RA/service.py:1754,1769`; `RA/router.py:726` |
| 4 | Memo, UPZ, (ekspor UPZ) | Pemotongan 50.000 baris diam-diam (Memo tanpa indikator; ekspor UPZ tanpa indikator) | `RA/service.py:1976,2018-2022`; `RA/export.py` |
| 5 | Pengeluaran Amil, Penyaluran, Piutang Realisasi | Potensi duplikasi baris/total dari join 1:N (`budgettransaction`, `productaccount`, `statusreceivablereport`) tanpa `DISTINCT` | `v_amil_cash.sql:55-61`; `v_distribution.sql:42-52`; `v_program_reports.sql:58-65` |
| 6 | Amil, Penyaluran, Penghimpunan | `ORDER BY` tidak unik + `OFFSET` ⇒ paginasi tidak stabil (hanya List Uang Muka memakai tie-break `transactionitemid`) | `RA/service.py:1535,1633,1704` |
| 7 | Piutang (E/D), Uang Muka (C) | Satu-satunya yang membaca `transaction.*` langsung dari pool `dwh`; mutasi tanpa batas bawah tanggal | `RA/service.py:1812-1816` |
| 8 | Semua | Scope cabang hanya di BFF (`_resolve_branch`); report-api mempercayai parameter `branch`. Definisi "cabang" berbeda per view (header `t.branchcode`, item `i.branchcode`, akun AR, jurnal, program) | `BFF:52-74`; `RA/router.py:325`; kolom `branch_code` tiap view |
| 9 | Penyaluran, Penghimpunan | `fund_entity::text = $n` memblokir index; `count(*)`+`SUM` + halaman = 2 scan per "Tampilkan" | `RA/service.py:1588,1674` |
| 10 | Memo | `outstanding` tidak mengurangi `total_return`; `total_realisasi` mencakup semua realisasi (tanpa `statusreceivables`) | `RA/service.py:1982`; `v_program_reports.sql:83-84` |
| 11 | Semua paginasi | Format tanggal salah ⇒ `date.fromisoformat` melempar `ValueError` tanpa penanganan router (kemungkinan HTTP 500) | `RA/service.py:1511,1581,…` |
| 12 | UPZ | Dua `EXISTS` terkorelasi per baris jurnal + angka akun hard-code (`210302`, `110109`, `TI`) | `DWH/v_upz_trx.sql:29-32`; `RA/service.py:1995-1998` |
