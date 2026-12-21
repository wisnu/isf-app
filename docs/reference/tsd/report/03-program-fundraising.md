# TSD Laporan — Grup 03: Program/Penyaluran & Penghimpunan (Fundraising)

| Item | Nilai |
|---|---|
| Dokumen | Katalog SQL laporan (read-only) · portal **Zakat** · grup `program-fundraising` (`distribution` + `fundraising`) |
| Versi / tanggal | 1.0 / 2026-12-21 |
| Sumber kode | Branch `dev` per tanggal dokumen. Setiap SQL disalin dari kode / file migrasi dan diberi rujukan `file:baris`. Path relatif ke `apps_zakat/` kecuali diawali `infra/` atau `docs/` |
| Portal | Zakat saja (`mziss_laz` / dev `mziss_laz_dev`). `apps_wakaf/report-api/app/modules/` hanya berisi `dashboard`, `finance`, `report` — modul ini **tidak ada** di wakaf |
| Laporan | 7 laporan penyaluran (`distribution`) + 8 laporan penghimpunan (`fundraising`) + 2 export donasi (HC Batch, Website Baru; ada di **api-python**, bukan report-api) = 17 menu |
| Di luar cakupan | Dashboard (dikerjakan worker lain). Laporan Finance & dokumen 01/02 (lihat [README](../finance/README.md#laporan)). GA/HR → [04-ga-hr.md](04-ga-hr.md) |

> Dokumen ini **tidak untuk dieksekusi**. Format mengikuti [`TSD_sample.md`](../../TSD_sample.md) dan
> [`finance/README.md` §4 "Cara membaca"](../finance/README.md#cara-membaca). `⚠` = temuan review / perlu verifikasi ke DB.
> Tidak ada query ke DB yang dijalankan saat menyusun dokumen ini: seluruh isi berasal dari pembacaan kode.

## Daftar isi

| Laporan (label menu FE) | Anchor | Menu key | Endpoint report-api | View / tabel utama |
|---|---|---|---|---|
| Laporan Proposal Masuk | [#proposal-incoming](#proposal-incoming) | `distribution.report.proposal-incoming` | `GET /api/distribution/report/proposal-incoming` | `dwh.v_proposal_masuk` |
| Laporan Daftar Mustahiq | [#mustahiq-list](#mustahiq-list) | `distribution.report.mustahiq-list` | `…/mustahiq-list` | `dwh.v_report_mustahiq_list` |
| Laporan Penyaluran Rutin | [#realization-regular](#realization-regular) | `distribution.report.realization-regular` | `…/realization-regular` | `dwh.v_report_realization_regular` |
| Laporan Penyaluran Non Rutin | [#realization-non-regular](#realization-non-regular) | `distribution.report.realization-non-regular` | `…/realization-non-regular` | `dwh.v_report_realization_non_regular` |
| Laporan Piutang Realisasi | [#realization-receivable](#realization-receivable) | `distribution.report.realization-receivable` | `…/realization-receivable` | `dwh.v_program_realization` |
| Laporan Pengembalian Realisasi | [#realization-return](#realization-return) | `distribution.report.realization-return` | `…/realization-return` | `dwh.v_report_realization_return` |
| Laporan Penyaluran Per Mustahiq | [#realization-by-mustahiq](#realization-by-mustahiq) | `distribution.report.realization-by-mustahiq` | `…/realization-by-mustahiq` | `dwh.v_report_realization_by_mustahiq` |
| Laporan Data Donatur | [#donor-data](#donor-data) | `fundraising.report.donor-data` | `GET /api/fundraising/report/donor-data` | `dwh.v_fund_donor` |
| Laporan Top Donatur | [#top-donor](#top-donor) | `fundraising.report.top-donor` | `…/top-donor` | `dwh.v_fund_donor_transaction` |
| Laporan Transaksi Per Donatur | [#donor-transaction](#donor-transaction) | `fundraising.report.donor-transaction` | `…/donor-transaction` (+ `lookup/donors`) | `dwh.v_fund_donor_transaction` |
| Laporan Target Penghimpunan | [#collection-target](#collection-target) | `fundraising.report.collection-target` | `…/collection-target` | `dwh.v_fund_collection_target`, `dwh.v_fund_collection_by_product` |
| Laporan Upload Data Human Capital | [#hc-upload](#hc-upload) | `fundraising.report.hc-upload` | `…/hc-upload` (+ `lookup/hc-batches`) | `dwh.v_hc_batch_item`, `dwh.v_hc_passed_report` |
| Laporan Rekap Data Human Capital | [#hc-recap](#hc-recap) | `fundraising.report.hc-recap` | `…/hc-recap` | `dwh.v_hc_batch_item` |
| Laporan Data ZIS Account Manager | [#marketer-data](#marketer-data) | `fundraising.report.marketer-data` | `…/marketer-data` | `dwh.v_fund_marketer` |
| Laporan Target ZIS Account Manager | [#marketer-target](#marketer-target) | `fundraising.report.marketer-target` | `…/marketer-target` | `dwh.v_fund_marketer_target` |
| Export Donasi HC Batch | [#hc-batch](#hc-batch) | `fundraising.report.export-penghimpunan-website-hc-batch` | **api-python** `GET /api/fundraising/export/hc-batch` | `dwh.v_export_penghimpunan_hc_batch` |
| Export Donasi Website (Baru) | [#date-range](#date-range) | `fundraising.report.export-penghimpunan-website-new` | **api-python** `GET /api/fundraising/export/date-range` | tabel `transaction.*` + `fund.*` langsung (inline SQL) |
| *(bagian bersama)* | [#view-dwh](#view-dwh) | – | – | definisi semua view DWH grup ini |
| *(ringkasan temuan)* | [#temuan](#temuan) | – | – | – |

<a id="fakta-umum"></a>
## Fakta umum (berlaku untuk seluruh laporan di dokumen ini, kecuali disebut lain)

| Fakta | Nilai | Sumber |
|---|---|---|
| Alur | web-vue (route + `meta.menu_key`) → bff-api (`require_menu`, `_resolve_branch`) → `get_report_api` (JSON) / `stream_report_export` (xlsx) → report-api → SQL | – |
| Auth menu di BFF | `require_menu(<menu_key>)` tanpa `action` ⇒ aksi diturunkan dari HTTP method (`GET` ⇒ `view`) | `bff-api/app/services/auth.py:359-365` |
| Pool DB report-api | Pool **DWH** (`DWH_DATABASE_URL`): `max_size=10`, `command_timeout=30` dtk, `default_transaction_read_only=on`. Semua query `fetch_all_dwh` / `fetch_one_dwh` lewat pool ini — termasuk query ke tabel non-`dwh` (mis. `transaction.humancapitalbatch`) selama masih di database yang sama | `report-api/app/shared/db.py:20, 102-116, 132-141` |
| Health probe | Setiap `*_page` memanggil `ping_dwh()` lebih dulu → `SELECT 1`; gagal ⇒ 503 `DB_UNAVAILABLE` | `report-api/app/shared/db.py:144-151` |
| Timeout BFF | JSON: `get_report_api` 30 dtk; export xlsx: `stream_report_export` 60 dtk (`_EXPORT_TIMEOUT`) | `bff-api/app/services/proxy.py:10, 50-55, 66-79` |
| `CAP` ekspor | distribution **50.000** baris (`service.py:23`); fundraising **100.000** baris (`service.py:32`). Hitung dulu (`count`) → bila > CAP ⇒ 422 `REPORT_TOO_LARGE`, selain itu `rows … LIMIT CAP` | – |
| Paginasi | `LIMIT $n OFFSET $n+1` di SQL (kecuali `collection-target`: di Python). `page_size` 1–200, default 25 | – |
| Sumber nilai bind | Semua filter user lewat parameter bind `$n`; **tidak ada** interpolasi nilai user ke string SQL. Fragmen yang diinterpolasi (`{clause}`, `{CAP}`) murni konstanta/hasil builder internal | – |
| Scope cabang — distribution | `_resolve_branch` (`bff-api/app/modules/distribution/reports.py:21-39`): `branch_access='all'` ⇒ param klien (kosong/`ALL` ⇒ `None` = semua cabang); `single` ⇒ dikunci ke `primary_branch`, cabang lain ⇒ 403 `BRANCH_DENIED`. Hasil diteruskan sebagai `branch=` ke report-api, yang menambahkan `AND branch_code = $n` bila ada. **`branch` di report-api tidak punya cek lain** — bila report-api dipanggil langsung (di luar BFF) param itu dipercaya apa adanya | – |
| Scope cabang — fundraising | `_resolve_branch` (`bff-api/app/modules/fundraising/reports.py:43-61`, logika sama) + `_forward_params` (`:64-70`): hanya param allowlist yang diteruskan, `branch` selalu dari hasil resolve | – |
| Audit | Fundraising: `report_viewed` (halaman 1 tanpa `tab`) / `report_exported`, payload non-PII (`reports.py:73-85, 102-103, 118-119`). Distribution: tidak ada audit di BFF | – |
| Mode FE | Semua halaman memuat **hanya lookup filter** saat mount (`onMounted`), data laporan baru diminta setelah tombol "Tampilkan" (mis. `LaporanProposalIncomingView.vue:127-129`; `HcUploadReportPage.vue:74` "lookup ringan, bukan data laporan"). Pengecualian: dua halaman export (`ExportPenghimpunan*Page.vue`) tidak punya teks "Tampilkan" — halaman unduh file, bukan tabel | – |
| Index | `infra/db/migrations/program/001_realization_report_indexes.sql` dan `infra/db/migrations/transaction/014_fund_reports_indexes.sql` bersifat **opsional / belum tentu ter-apply** (header 014: "belum diapply") ⚠ | – |

---

# Bagian I — Laporan Penyaluran (`distribution`)

Router: `report-api/app/modules/distribution/router.py` (prefix `/distribution/report`, `:46`; di-mount `prefix="/api"` di `report-api/app/main.py:66`).
Service: `report-api/app/modules/distribution/service.py`. Export xlsx: `…/export.py` (tidak ada SQL).
BFF: `bff-api/app/modules/distribution/reports.py` (prefix `/api/distribution/report`, `:10`).
Desain: `docs/todos/2026-06-22-laporan-penyaluran-zakat/{specs,plan}.md`. ⚠ `plan.md:440` memakai path `/api/report/distribution/*`; implementasi aktual `/api/distribution/report/*`.

Pola tiap laporan distribution (sama untuk ketujuhnya):

```python
def page(...):                                  # service.<x>_page
    if not ping_dwh(): return None              # → router 503 DB_UNAVAILABLE
    total = sql("<X>.1")                        # count(*) dengan clause yang sama
    rows  = sql("<X>.2")                        # SELECT ... ORDER BY ... LIMIT $k OFFSET $k+1
    return {rows, total, capped: total > CAP, page, page_size}

def export(...):                                # router *_export
    total = sql("<X>.1")
    if total > CAP: return 422 REPORT_TOO_LARGE
    rows = sql("<X>.3")                         # sama dengan <X>.2 tanpa OFFSET, LIMIT 50000
    xlsx = build_*_xlsx(rows)                   # export.py, tanpa SQL
```

---

<a id="proposal-incoming"></a>
## Laporan Proposal Masuk

| Item | Nilai |
|---|---|
| Menu key | `distribution.report.proposal-incoming` (`web-vue/src/shared/constants/menu-keys.ts:99`) |
| Route FE | `/distribution/report/proposal-incoming` (`distribution/routes.ts:147-150`) → `modules/distribution/views/reports/LaporanProposalIncomingView.vue`; menu `distribution/menu.ts:62` |
| Endpoint BFF | `GET /api/distribution/report/proposal-incoming` (`reports.py:44-73`) dan `…/export.xlsx` (`:76-102`); `require_menu("distribution.report.proposal-incoming")` (`:12`, `:47`, `:79`) |
| Cabang | `_resolve_branch` → `branch` (lihat [Fakta umum](#fakta-umum)) |
| Endpoint report-api | `GET /api/distribution/report/proposal-incoming` (`router.py:63-76`), `…/export.xlsx` (`:79-102`) |
| Parameter → bind | `date_from`, `date_to` (wajib, `YYYY-MM-DD`) → `$1`, `$2`; `mustahiq_id` → `$n` bila truthy; `product_group_id` → `$n` bila truthy; `branch` → `$n` bila truthy; `page`/`page_size` |
| Paginasi / urutan | `ORDER BY proposal_date DESC, proposal_id DESC`, `LIMIT/OFFSET`; export `LIMIT 50000` |
| Pemuatan data | Mount hanya `loadMustahiq()` (lookup, `LaporanProposalIncomingView.vue:127-129`); data via tombol "Tampilkan" |
| Format tanggal | `proposal_date`/`received_date` di view sudah `DATE` (`v_proposal_masuk.sql:13-14`) ⇒ string `YYYY-MM-DD`; `realization_date` di view = `timestamp` mentah (`:30`) ⇒ string berjam. Semua di-`CAST(… AS VARCHAR)` di SELECT, FE memakai `dmy()` |

```sql
-- PI.1 (distribution/service.py:45-47) count — dipakai halaman (:90) dan cek CAP export (router.py:87)
SELECT count(*) AS n FROM dwh.v_proposal_masuk WHERE {clause};
-- {clause} dibangun berurutan (service.py:35-44):
--   proposal_date >= $1::date AND proposal_date < ($2::date + INTERVAL '1 day')   -- selalu; $1=date_from $2=date_to
--   [ AND mustahiq_id = $n ]        -- bila mustahiq_id truthy
--   [ AND product_group_id = $n ]   -- bila product_group_id truthy
--   [ AND branch_code = $n ]        -- bila branch truthy

-- PI.2 (distribution/service.py:106-119) halaman data
SELECT proposal_id, proposal_no, CAST(proposal_date AS VARCHAR) AS proposal_date,
       CAST(received_date AS VARCHAR) AS received_date, description, nominal,
       received_by, reference_by, CAST(realization_date AS VARCHAR) AS realization_date,
       realization_amount, memo_amount, memo_number, fund_source_no, fund_source_name,
       mustahiq_name, product_group_name
FROM dwh.v_proposal_masuk
WHERE {clause}                                   -- sama dengan PI.1
ORDER BY proposal_date DESC, proposal_id DESC
LIMIT $k OFFSET $k+1;                            -- $k = len(args)+1 = page_size ; $k+1 = (page-1)*page_size

-- PI.3 (distribution/service.py:68-81) export xlsx — kolom & WHERE sama dengan PI.2
SELECT <kolom sama dengan PI.2>
FROM dwh.v_proposal_masuk
WHERE {clause}
ORDER BY proposal_date DESC, proposal_id DESC
LIMIT 50000;                                     -- {CAP} diinterpolasi (konstanta modul)
```

**View**: `dwh.v_proposal_masuk` → [definisi](#v-proposal-masuk).
**Tabel sumber**: `program.proposal` ⋈ `program.productgroup` ⋈ `program.mustahiq` ⋈ `program.customer`; LEFT JOIN subquery realisasi tertinggi per `mustahiqproductid` dari `program.realizationdetail` ⋈ `realization` ⋈ `realizationmemo` ⋈ `mustahiqproduct` ⋈ `transaction.financialaccount`.

**Catatan review**
- Cabang: ter-scope lewat `p.branchcode` (`v_proposal_masuk.sql:21`). Tidak ada bypass di BFF; report-api percaya param `branch`.
- ⚠ **Duplikasi baris**: `RANK() OVER (PARTITION BY rd.mustahiqproductid ORDER BY rd.realizationamount DESC)` lalu `data_rank = 1` ⇒ bila dua realisasi dengan nominal sama dan terbesar, keduanya `rank=1` ⇒ proposal tampil ganda (dan `count(*)` ikut ganda). Juga satu `mustahiqproduct` yang terhubung ke proposal bisa banyak.
- ⚠ **Berat**: subquery `LEFT JOIN (… RANK() …)` mengagregasi **seluruh** `realizationdetail` setiap query (filter tanggal/cabang tidak didorong ke dalamnya) ⇒ window function atas seluruh tabel untuk tiap `count` + tiap halaman. Index 001 (opsional) tidak menutup window function.
- `proposal_date` di view sudah `CAST(p.proposaldate AS DATE)` (`v_proposal_masuk.sql:13`; kolom dasar `timestamp`, `datadictionary/program.md:4513`) ⇒ filter `>= $1::date AND < $2::date + 1 day` tepat. Filter **tidak** menyentuh tanggal realisasi.
- Parameter `mustahiq_id=0` / `product_group_id=0` diabaikan karena cek truthy.
- Kolom `realization_date` bertipe timestamp dan di-cast ke VARCHAR **tanpa** `CAST … AS DATE` (jam ikut tampil, berbeda dengan `proposal_date`).

---

<a id="mustahiq-list"></a>
## Laporan Daftar Mustahiq

| Item | Nilai |
|---|---|
| Menu key | `distribution.report.mustahiq-list` (`menu-keys.ts:100`) |
| Route FE | `/distribution/report/mustahiq-list` (`distribution/routes.ts:153-156`) → `views/reports/LaporanMustahiqListView.vue`; menu `menu.ts:63` |
| Endpoint BFF | `GET /api/distribution/report/mustahiq-list` (`reports.py:107-137`), `…/export.xlsx` (`:140-170`); `require_menu("distribution.report.mustahiq-list")` |
| Cabang | `_resolve_branch` |
| Endpoint report-api | `router.py:107-120` (data), `:123-146` (export) |
| Parameter → bind | `mustahiq_type` (string bebas, tanpa validasi) → `$n`; `product_id` → `$n` (truthy); `date_start_from` / `date_start_to` (ISO, opsional) → `$n` sebagai `date`; `branch` → `$n` |
| Paginasi / urutan | `ORDER BY customer_name, mustahiq_id`; export `LIMIT 50000` |
| Pemuatan data | Mount hanya `loadPrograms()` (`LaporanMustahiqListView.vue:131-133`) |

```sql
-- ML.1 (distribution/service.py:153-155) count (halaman :204, cek CAP export router.py:131)
SELECT count(*) AS n FROM dwh.v_report_mustahiq_list WHERE {clause};
-- {clause} (service.py:136-152):
--   1=1
--   [ AND mustahiq_type = $n ]                          -- bila mustahiq_type truthy
--   [ AND product_id = $n ]                             -- bila product_id truthy
--   [ AND CAST(date_start AS date) >= $n ]              -- bila date_start_from ($n = date.fromisoformat)
--   [ AND CAST(date_start AS date) <= $n ]              -- bila date_start_to
--   [ AND branch_code = $n ]                            -- bila branch truthy

-- ML.2 (distribution/service.py:224-237) halaman data
SELECT mustahiq_id, mustahiq_type, customer_name, address_street, address_kelurahan,
       address_kecamatan, address_city, phone_number, cp_name, cp_phone_number,
       cp_mobile_number, ashnaf_label, product_name, product_id,
       CAST(date_start AS VARCHAR) AS date_start, distribution_amount,
       school_name, supervisor_name
FROM dwh.v_report_mustahiq_list
WHERE {clause}
ORDER BY customer_name, mustahiq_id
LIMIT $k OFFSET $k+1;

-- ML.3 (distribution/service.py:181-193) export — kolom & WHERE sama dengan ML.2
SELECT <kolom sama dengan ML.2>
FROM dwh.v_report_mustahiq_list
WHERE {clause}
ORDER BY customer_name, mustahiq_id
LIMIT 50000;
```

**View**: `dwh.v_report_mustahiq_list` → [definisi](#v-report-mustahiq-list).
**Tabel sumber**: `program.mustahiq` ⋈ `program.customer`; LEFT JOIN `customercorporate`, `mustahiqproduct`, `product`, `mustahiqadditionalinfo`, `enum_varchar` (tanpa skema), `mustahiq` (supervisor) ⋈ `customer`.

**Catatan review**
- Cabang = `program.customer.branchcode` (`COALESCE(c.branchcode,'')`), bukan cabang program (`v_distribution_reports_branch.sql:5-8`). Mustahiq tanpa cabang (`''`) hanya terlihat oleh user `all`.
- ⚠ **Fan-out**: satu baris per `mustahiq × mustahiqproduct` (LEFT JOIN) ⇒ mustahiq dengan banyak program tampil berulang; kolom `phone_number`, alamat, `cp_*` (**PII**) diulang di tiap baris. Wajar bagi paritas legacy tetapi memperbesar `total`.
- ⚠ `LEFT JOIN enum_varchar` tanpa kualifikasi skema ⇒ bergantung `search_path` pool DWH (skema `public`?); verifikasi ke DB.
- `date_start` di view sudah `CAST(mp.datestart AS DATE)` (`v_distribution_reports_branch.sql:41`), jadi `CAST(date_start AS date)` di service redundan; filter pada kolom turunan view (hasil LEFT JOIN) tidak memakai index dasar. Mustahiq tanpa program punya `date_start` NULL ⇒ tersaring bila filter tanggal diisi.
- `mustahiq_type` tidak divalidasi (aman karena bind), hanya hasil kosong bila salah.

---

<a id="realization-regular"></a>
## Laporan Penyaluran Rutin

| Item | Nilai |
|---|---|
| Menu key | `distribution.report.realization-regular` (`menu-keys.ts:101`) |
| Route FE | `/distribution/report/realization-regular` (`routes.ts:159-162`, title "Laporan Program Penyaluran Rutin") → `LaporanRealizationRegularView.vue`; menu label "Laporan Penyaluran Rutin" (`menu.ts:64`) |
| Endpoint BFF | `GET /api/distribution/report/realization-regular` (`reports.py:175-195`), `…/export.xlsx` (`:198-219`); `require_menu("distribution.report.realization-regular")` |
| Cabang | `_resolve_branch` |
| Endpoint report-api | `router.py:151-162`, export `:165-186` |
| Parameter → bind | `date_from`, `date_to` (wajib) → `$1`,`$2`; `branch` → `$3` bila truthy |
| Paginasi / urutan | `ORDER BY realization_date DESC, realization_id DESC`; export `LIMIT 50000` |
| Pemuatan data | Tombol "Tampilkan" |

```sql
-- RR.1 (distribution/service.py:257-259) count (halaman :292; cek CAP router.py:171)
SELECT count(*) AS n FROM dwh.v_report_realization_regular WHERE {clause};
-- {clause} (service.py:253-256):
--   realization_date >= $1::date AND realization_date < ($2::date + INTERVAL '1 day')
--   [ AND branch_code = $3 ]

-- RR.2 (distribution/service.py:301-314) halaman data
SELECT product_id, product_name, product_group_name, mustahiq_product_name,
       customer_name, address_street, realization_id,
       CAST(realization_date AS VARCHAR) AS realization_date,
       status_receivables, realization_amount, report_amount, report_detail_status,
       budget_code, budget_item_description
FROM dwh.v_report_realization_regular
WHERE {clause}
ORDER BY realization_date DESC, realization_id DESC
LIMIT $k OFFSET $k+1;

-- RR.3 (distribution/service.py:271-283) export — kolom & WHERE sama dengan RR.2
SELECT <kolom sama dengan RR.2>
FROM dwh.v_report_realization_regular
WHERE {clause}
ORDER BY realization_date DESC, realization_id DESC
LIMIT 50000;
```

**View**: `dwh.v_report_realization_regular` → [definisi](#v-report-realization-regular) (versi final `v_report_realization_regular_perf.sql`).
**Tabel sumber**: `program.product` ⋈ `program.program` (`programtype='R'`) ⋈ `productgroup` ⋈ `mustahiqproduct` ⋈ `realizationdetail` ⋈ `realization` ⋈ `mustahiq` ⋈ `customer`; LEFT JOIN `statusrecrepdetail`, subquery `realizationbudget` ⋈ `transaction.budget` ⋈ `transaction.budgetitem` (×2).

**Catatan review**
- Cabang = `mp.branchcode` (cabang program).
- Diskriminator hardcoded `programtype = 'R'` di view (bukan filter user).
- Versi view yang aktif adalah `v_report_realization_regular_perf.sql` (memperbaiki subquery `IN` berkorelasi: ~105 dtk → ~0,13 dtk di dev, header `:1-31`). ⚠ Urutan apply: harus **sesudah** `v_distribution_reports_branch.sql`; me-reapply `v_distribution_reports.sql` setelahnya akan gagal (header `_branch.sql:20-22`).
- ⚠ Fan-out: LEFT JOIN `bq` (budget per `realizationid`) menggandakan baris bila satu realisasi punya >1 `realizationbudget` ⇒ `realization_amount` tampil/terjumlah ganda di sisi pengguna.
- `realization_date` di view sudah `CAST(r.realizationdate AS DATE)` (`_perf.sql:42`) ⇒ filter `< $2::date + 1 day` tepat.

---

<a id="realization-non-regular"></a>
## Laporan Penyaluran Non Rutin

| Item | Nilai |
|---|---|
| Menu key | `distribution.report.realization-non-regular` (`menu-keys.ts:102`) |
| Route FE | `/distribution/report/realization-non-regular` (`routes.ts:165-168`) → `LaporanRealizationNonRegularView.vue`; menu `menu.ts:65` |
| Endpoint BFF | `reports.py:224-250` (data), `:253-275` (export); `require_menu("distribution.report.realization-non-regular")` |
| Cabang | `_resolve_branch` |
| Endpoint report-api | `router.py:191-204`, export `:207-230` |
| Parameter → bind | `date_from`,`date_to` → `$1`,`$2`; `amount_min` (default **0.0**, ≥0) → `$3`; `amount_max` (default **3.000.000**, ≥0) → `$4`; `branch` → `$5` bila truthy |
| Paginasi / urutan | `ORDER BY realization_date DESC, realization_id DESC`; export `LIMIT 50000` |

```sql
-- RN.1 (distribution/service.py:336-338) count (halaman :375; cek CAP router.py:215)
SELECT count(*) AS n FROM dwh.v_report_realization_non_regular WHERE {clause};
-- {clause} (service.py:332-335):
--   realization_date >= $1::date AND realization_date < ($2::date + INTERVAL '1 day')
--   AND realization_amount >= $3 AND realization_amount <= $4
--   [ AND branch_code = $5 ]

-- RN.2 (distribution/service.py:385-398) halaman data
SELECT product_id, product_name, product_group_name, mustahiq_product_name,
       customer_name, address_street, realization_id,
       CAST(realization_date AS VARCHAR) AS realization_date,
       realization_amount, detail_description, proposal_no, proposal_description,
       proposal_nominal, proposal_reference_by, account_name, budget_code,
       budget_item_description, branch_code
FROM dwh.v_report_realization_non_regular
WHERE {clause}
ORDER BY realization_date DESC, realization_id DESC
LIMIT $k OFFSET $k+1;

-- RN.3 (distribution/service.py:352-365) export — kolom & WHERE sama dengan RN.2
SELECT <kolom sama dengan RN.2>
FROM dwh.v_report_realization_non_regular
WHERE {clause}
ORDER BY realization_date DESC, realization_id DESC
LIMIT 50000;
```

**View**: `dwh.v_report_realization_non_regular` → [definisi](#v-report-realization-non-regular).
**Tabel sumber**: seperti Rutin tetapi `programtype='N'`, ditambah LEFT JOIN `program.proposal` (via `mp.proposalid`) dan `transaction.financialaccount` (via `mp.accountno`).

**Catatan review**
- Cabang = `mp.branchcode`.
- ⚠ **Filter nominal bawaan** `amount_max = 3.000.000` (BFF `reports.py:231`, report-api `router.py:195`) membatasi hasil bila UI tidak mengubahnya. Ini paritas legacy (`docs/todos/2026-06-22-laporan-penyaluran-zakat/MIGRATION_ANALYSIS.md:123-128`), tetapi memengaruhi total — laporan "semua non rutin" harus menaikkan batas.
- ⚠ **Subquery `IN` berkorelasi belum diperbaiki** di view ini (`v_distribution_reports.sql:157-160`), padahal pola yang sama pernah mencapai ~105 dtk pada view Rutin (lihat header `_perf.sql`). Risiko timeout 30 dtk (`command_timeout`) / 30 dtk BFF. Perlu `EXPLAIN` ke DB.
- ⚠ Fan-out budget (seperti Rutin). Nominal `amount_min/max` bertipe `float` ⇒ dibandingkan dengan `float8` (`CAST(rd.realizationamount AS FLOAT8)`), aman untuk pembulatan.

---

<a id="realization-receivable"></a>
## Laporan Piutang Realisasi

| Item | Nilai |
|---|---|
| Menu key | `distribution.report.realization-receivable` (`menu-keys.ts:103`) |
| Route FE | `/distribution/report/realization-receivable` (`routes.ts:171-174`, title "Laporan Piutang Realisasi Penyaluran") → `LaporanRealizationReceivableView.vue`; menu `menu.ts:66` |
| Endpoint BFF | `reports.py:280-300` (data), `:303-324` (export); `require_menu("distribution.report.realization-receivable")` |
| Cabang | `_resolve_branch` |
| Endpoint report-api | `router.py:235-246`, export `:249-270` |
| Parameter → bind | `date_from`,`date_to` → `$1`,`$2`; `branch` → `$3` bila truthy |
| Paginasi / urutan | `ORDER BY realizationdate DESC, realizationid DESC`; export `LIMIT 50000` |

```sql
-- RC.1 (distribution/service.py:420-422) count (halaman :455; cek CAP router.py:255)
SELECT count(*) AS n FROM dwh.v_program_realization WHERE {clause};
-- {clause} (service.py:416-419):
--   realizationdate >= $1::date AND realizationdate <= $2::date
--   [ AND branch_code = $3 ]

-- RC.2 (distribution/service.py:464-477) halaman data
SELECT realizationid, CAST(realizationdate AS VARCHAR) AS realizationdate,
       CAST(amount AS FLOAT8) AS realization_amount, input_user, realization_type,
       description AS realization_description, memo_number,
       employee_name, report_user, report_amount,
       CAST(report_date AS VARCHAR) AS report_date
FROM dwh.v_program_realization
WHERE {clause}
ORDER BY realizationdate DESC, realizationid DESC
LIMIT $k OFFSET $k+1;

-- RC.3 (distribution/service.py:434-446) export — kolom & WHERE sama dengan RC.2
SELECT <kolom sama dengan RC.2>
FROM dwh.v_program_realization
WHERE {clause}
ORDER BY realizationdate DESC, realizationid DESC
LIMIT 50000;
```

**View**: `dwh.v_program_realization` → [definisi](#v-program-realization) (file `v_program_reports.sql`, juga memuat `v_cashadvance_trx`, `v_realization_memo` yang dipakai laporan Finance — tidak dibahas di sini).
**Tabel sumber**: `program.realizationmemo` ⋈ `program.realization` ⋈ `program.vemployee` (view); LEFT JOIN agregat `statusreceivablereport` ⋈ `statusrecrepdetail` (`reportdetailstatus IN ('1','2')`).

**Catatan review**
- Cabang = `r.branchcode` (cabang realisasi).
- ⚠ **Batas tanggal akhir tidak inklusif untuk jam**: `realizationdate <= $2::date` sedangkan `program.realization.realizationdate` bertipe `timestamp without time zone` (`datadictionary/program.md:4609`). Realisasi pada `date_to` dengan jam ≠ 00:00 **tidak masuk**. Laporan lain di grup ini memakai `< date + 1 day`.
- Diskriminator hardcoded di view: `r.statusreceivables = 'Y'` (komentar `service.py:414`).
- ⚠ `JOIN program.vemployee` (INNER) ⇒ realisasi tanpa karyawan terkait hilang dari laporan; `vemployee` (diduga view legacy di skema `program`) definisinya tidak ada di `infra/db/migrations/dwh/` — ⚠ verifikasi ke DB.
- ⚠ Kolom `amount`/`report_amount` bertipe `float8` (`::float8`) — pembulatan floating point; nominal rupiah sebaiknya `numeric`.
- `report_amount` memfilter hanya detail berstatus '1'/'2'.

---

<a id="realization-return"></a>
## Laporan Pengembalian Realisasi

| Item | Nilai |
|---|---|
| Menu key | `distribution.report.realization-return` (`menu-keys.ts:104`) |
| Route FE | `/distribution/report/realization-return` (`routes.ts:177-180`) → `LaporanRealizationReturnView.vue`; menu `menu.ts:67` |
| Endpoint BFF | `reports.py:329-349` (data), `:352-373` (export); `require_menu("distribution.report.realization-return")` |
| Cabang | `_resolve_branch` |
| Endpoint report-api | `router.py:275-286`, export `:289-310` |
| Parameter → bind | `date_from`,`date_to` → `$1`,`$2`; `branch` → `$3` bila truthy |
| Paginasi / urutan | `ORDER BY return_date DESC, return_id DESC`; export `LIMIT 50000` |

```sql
-- RT.1 (distribution/service.py:497-499) count (halaman :531; cek CAP router.py:295)
SELECT count(DISTINCT return_id) AS n FROM dwh.v_report_realization_return WHERE {clause};
-- {clause} (service.py:493-496):
--   return_date >= $1::date AND return_date < ($2::date + INTERVAL '1 day')
--   [ AND branch_code = $3 ]

-- RT.2 (distribution/service.py:540-551) halaman data — baris DATAR (1 baris per cost item)
SELECT return_id, CAST(return_date AS VARCHAR) AS return_date,
       realization_amount, return_amount, memo_number, return_description,
       input_user, realization_id, cost_item_description, cost_amount
FROM dwh.v_report_realization_return
WHERE {clause}
ORDER BY return_date DESC, return_id DESC
LIMIT $k OFFSET $k+1;

-- RT.3 (distribution/service.py:512-522) export — kolom & WHERE sama dengan RT.2
SELECT <kolom sama dengan RT.2>
FROM dwh.v_report_realization_return
WHERE {clause}
ORDER BY return_date DESC, return_id DESC
LIMIT 50000;
```

**View**: `dwh.v_report_realization_return` → [definisi](#v-report-realization-return) (versi final `v_distribution_reports_branch.sql`).
**Tabel sumber**: `program.realizationreturn` ⋈ `program.realization` ⋈ `program.realizationmemo`; LEFT JOIN `program.realizationcost` ⋈ `program.costitem`.

**Catatan review**
- Cabang = `rr.branchcode` (cabang pengembalian). Filter tanggal memakai `returndate` (bukan `realizationdate`) — disengaja (komentar view `v_distribution_reports.sql:183-186`).
- ⚠ **Inkonsistensi total vs baris**: `count(DISTINCT return_id)` untuk `total`/paginasi/CAP, tetapi baris yang di-page adalah **baris datar** (satu per cost item). Bila satu pengembalian punya 3 cost item, `total` menghitung 1 sedangkan tabel menampilkan 3 baris ⇒ jumlah halaman lebih sedikit dari seharusnya, dan baris dapat terpotong di batas halaman (`OFFSET` pada baris datar, `total` pada distinct). Ekspor: cek CAP memakai distinct, `LIMIT 50000` pada baris datar ⇒ ekspor bisa terpotong diam-diam.
- `realization_amount` dan `return_amount` berulang di tiap baris cost item ⇒ penjumlahan kolom di Excel menggandakan.

---

<a id="realization-by-mustahiq"></a>
## Laporan Penyaluran Per Mustahiq

| Item | Nilai |
|---|---|
| Menu key | `distribution.report.realization-by-mustahiq` (`menu-keys.ts:105`) |
| Route FE | `/distribution/report/realization-by-mustahiq` (`routes.ts:183-186`) → `LaporanRealizationByMustahiqView.vue`; menu `menu.ts:68` |
| Endpoint BFF | `reports.py:378-398` (data), `:401-421` (export); `require_menu("distribution.report.realization-by-mustahiq")` |
| Cabang | `_resolve_branch` |
| Endpoint report-api | `router.py:315-326`, export `:329-350` |
| Parameter → bind | `date_from`,`date_to` → `$1`,`$2`; `branch` → `$3` bila truthy |
| Paginasi / urutan | `ORDER BY customer_name, customer_id, realization_date, product_name`; export `LIMIT 50000` |

```sql
-- BM.1 (distribution/service.py:573-575) count (halaman :611; cek CAP router.py:335)
SELECT count(*) AS n FROM dwh.v_report_realization_by_mustahiq WHERE {clause};
-- {clause} (service.py:569-572):
--   realization_date >= $1::date AND realization_date < ($2::date + INTERVAL '1 day')
--   [ AND branch_code = $3 ]

-- BM.2 (distribution/service.py:621-634) halaman data
SELECT customer_id, customer_name, address_street, product_id, product_name,
       product_group_name, CAST(realization_date AS VARCHAR) AS realization_date,
       realization_amount, detail_description, account_name, proposal_no,
       proposal_nominal, proposal_description, proposal_reference_by,
       budget_code, budget_item_description, branch_code
FROM dwh.v_report_realization_by_mustahiq
WHERE {clause}
ORDER BY customer_name, customer_id, realization_date, product_name
LIMIT $k OFFSET $k+1;

-- BM.3 (distribution/service.py:589-601) export — kolom & WHERE sama dengan BM.2
SELECT <kolom sama dengan BM.2>
FROM dwh.v_report_realization_by_mustahiq
WHERE {clause}
ORDER BY customer_name, customer_id, realization_date, product_name
LIMIT 50000;
```

**View**: `dwh.v_report_realization_by_mustahiq` → [definisi](#v-report-realization-by-mustahiq).
**Tabel sumber**: seperti Non Rutin **tanpa** filter `programtype` (Rutin + Non Rutin).

**Catatan review**
- Cabang = `mp.branchcode`.
- ⚠ Subquery `IN` berkorelasi yang sama dengan Non Rutin (`v_distribution_reports.sql:241-244`) — belum dioptimalkan (risiko timeout).
- ⚠ Fan-out budget; PII (nama & alamat mustahiq) keluar per baris, ter-scope cabang program.
- Komentar view menyebut "ORDER BY embedded" (`:212`), padahal view tidak punya `ORDER BY`; urutan murni dari service.


---

# Bagian II — Laporan Penghimpunan (`fundraising`)

Router: `report-api/app/modules/fundraising/router.py` (prefix `/fundraising/report`, `:31`; di-mount `prefix="/api"` di `main.py:67`).
Service: `…/fundraising/service.py`. Export xlsx: `…/export.py` (tidak ada SQL).
BFF: `bff-api/app/modules/fundraising/reports.py` — 8 laporan didaftarkan lewat satu fungsi `_register(key, filters)` (`:88-125`) dari tabel `_REPORTS` (`:27-36`); menu key = `"fundraising.report." + key` (`:22, :89`).
Desain & keputusan Q1–Q9: `docs/todos/2026-12-04-009-fund-collection-target-reports/README.md` (kontrak: `report-contract.md`).

**Pembangun WHERE** (`service.py:105-128`): kelas `_Where` mengumpulkan klausa & bind berurutan (`$1..$n`); `add("col = {}", v)` menambah bind, `raw("…")` menambah klausa literal. Dalam dokumen ini bentuk akhirnya ditulis eksplisit.

**Filter transaksi bersama** `_tx_where` (`service.py:131-140`) — dipakai Top Donatur & Transaksi Per Donatur:

```sql
-- TXW (fundraising/service.py:131-140) klausa dasar, urutan tetap
authstatus = $1                                   -- $1 = 'T' (konstanta POSTED, service.py:34)
AND actual_date >= CAST($2 AS DATE)               -- $2 = date_from
AND actual_date < CAST($3 AS DATE) + INTERVAL '1 day'   -- $3 = date_to (inklusif)
AND NOT is_default_donor                          -- donor default "Hamba Allah"
[ AND branch_code = $4 ]                          -- bila branch (cabang DONOR, bukan cabang transaksi)
```

**Validasi parameter** (`service.py:63-90`): `validate_range` (awal ≤ akhir; maks **366 hari** kecuali `max_days=None`), `validate_optional_range` (pasangan `join_date_from/to` harus terisi bersama), `validate_choice` (`donor_type ∈ {I,C}`, `marketer_type ∈ {I,E}` wajib), `year` 2000–2100 (`Query(ge,le)`). Kesalahan ⇒ 422 `VALIDATION_ERROR` (`router.py:37-46`).

---

<a id="donor-data"></a>
## Laporan Data Donatur

| Item | Nilai |
|---|---|
| Menu key | `fundraising.report.donor-data` (`menu-keys.ts:149`) |
| Route FE | `/fundraising/report/donor-data` (`fundraising/routes.ts:240-243`) → `modules/fundraising/views/reports/DonorDataReportPage.vue`; menu `fundraising/menu.ts:69` |
| Endpoint BFF | `GET /api/fundraising/report/donor-data` + `/export.xlsx` (via `_register`, `reports.py:88-125`; allowlist `donor_type, join_date_from, join_date_to` + `page, page_size`, `:28`); `require_menu("fundraising.report.donor-data")` |
| Cabang | `_resolve_branch` (`reports.py:43-61`) → `branch` |
| Endpoint report-api | `GET /api/fundraising/report/donor-data` (`router.py:82-94`), `…/export.xlsx` (`:97-112`) |
| Parameter → bind | `donor_type` (`I`/`C`, opsional) → `$n`; `join_date_from`+`join_date_to` (berpasangan) → `$n`,`$n+1`; `branch` → `$n`; `page`,`page_size` |
| Paginasi / urutan | `ORDER BY donor_name, donor_id`; export `LIMIT 100000` |
| Pemuatan data | Tombol "Tampilkan" (`DonorDataReportPage.vue`, komposisi `useFundraisingReport.ts`) |

```sql
-- DD.1 (fundraising/service.py:190) count (halaman :205; cek CAP export router.py:106)
SELECT count(*) AS n FROM dwh.v_fund_donor WHERE {w};
-- {w} = _donor_where (service.py:175-185), urutan:
--   NOT is_default_donor
--   [ AND donor_type = $n ]
--   [ AND join_date >= CAST($n AS DATE) AND join_date <= CAST($n+1 AS DATE) ]   -- hanya bila KEDUA tanggal ada
--   [ AND branch_code = $n ]

-- DD.2 (fundraising/service.py:208-212) halaman data
SELECT donor_no, donor_type, donor_type_label, work_identity_number, donor_name,
  address_street, address_kelurahan, address_kecamatan, address_city,
  phone_number, mobile_phone, fax, email,
  gender_label AS gender,
  CAST(join_date AS VARCHAR) AS join_date,
  marital_label AS marital_state,
  birth_place,
  CAST(birth_date AS VARCHAR) AS birth_date,
  npwp, npwz,
  donor_group_label AS donor_group,
  status_label AS status,
  is_internal_employee_label AS is_internal_employee,
  work_area_initial_name, work_area_name, work_unit, work_business_area, work_position,
  field_of_work_name,
  economic_sector_label AS economic_sector,
  corporate_name, job_position, office_address, office_kelurahan, office_kecamatan, office_city,
  office_phone_number                           -- = _DONOR_SELECT (service.py:154-172)
FROM dwh.v_fund_donor WHERE {w}
ORDER BY donor_name, donor_id LIMIT $k OFFSET $k+1;

-- DD.3 (fundraising/service.py:195-199) export — kolom & WHERE sama dengan DD.2
SELECT <_DONOR_SELECT sama dengan DD.2> FROM dwh.v_fund_donor WHERE {w}
ORDER BY donor_name, donor_id LIMIT 100000;      -- int(CAP)
```

**View**: `dwh.v_fund_donor` → [definisi](#v-fund-donor).
**Tabel sumber**: `fund.donor` ⟕ `fund.individualdonor`, 6× `fund.enum_varchar`, 2× `fund.workarea`, `fund.fieldofwork`; subquery skalar `transaction.parameterglobal` (`DEF_DONOR`).

**Catatan review**
- Cabang = `fund.donor.branchcode`; donor tanpa cabang (NULL) tersembunyi dari user single-branch.
- ⚠ **PII tinggi**: NPWP, tempat/tanggal lahir, telepon, email, alamat kantor ikut keluar di JSON dan xlsx. Pengaman hanya `require_menu` + scope cabang; tidak ada masking.
- Donor korporat (`fund.corporatedonor`) tidak di-JOIN — kolom korporat hanya dari `individualdonor` (`v_fund_donor.sql:6`); donor tipe `C` bisa punya kolom kosong.
- ⚠ `SELECT count(*)` + halaman dijalankan terpisah tanpa transaksi bersama ⇒ `total` bisa tidak konsisten dengan baris bila data berubah di antaranya (berlaku untuk semua laporan).

---

<a id="top-donor"></a>
## Laporan Top Donatur

| Item | Nilai |
|---|---|
| Menu key | `fundraising.report.top-donor` (`menu-keys.ts:150`) |
| Route FE | `/fundraising/report/top-donor` (`routes.ts:246-249`) → `TopDonorReportPage.vue`; menu `menu.ts:70` |
| Endpoint BFF | `_register("top-donor", (date_from, date_to, limit))` (`reports.py:29`) |
| Cabang | `_resolve_branch` |
| Endpoint report-api | `router.py:117-129`, export `:132-146` |
| Parameter → bind | `date_from`,`date_to` (wajib, rentang ≤ 366 hari) → `$2`,`$3`; `limit` (1–1000, opsional) → `$n`; `branch` → `$4` |
| Paginasi / urutan | `ORDER BY rank` (rank = `ROW_NUMBER() OVER (ORDER BY total_donation DESC, donor_no)`); export `row_limit=100000` |

```sql
-- TD.0 CTE bersama (fundraising/service.py:227-236) — {w} = TXW (lihat atas)
WITH agg AS (
 SELECT donor_id, donor_no, donor_name, donor_type, work_identity_number, SUM(amount) AS total_donation
 FROM dwh.v_fund_donor_transaction WHERE {w}
 GROUP BY donor_id, donor_no, donor_name, donor_type, work_identity_number
), ranked AS (
 SELECT CAST(ROW_NUMBER() OVER (ORDER BY total_donation DESC, donor_no) AS INTEGER) AS rank,
 donor_no, donor_name, donor_type, work_identity_number, total_donation FROM agg)

-- TD.1 (fundraising/service.py:241) count — dipakai halaman (:264) dan cek CAP (router.py:141)
<TD.0> SELECT count(*) AS n FROM ranked;
-- Python: n = min(n, limit) bila limit diisi (service.py:242)

-- TD.2 (fundraising/service.py:273-276) halaman data
<TD.0> SELECT rank, donor_no, donor_name, donor_type, work_identity_number, total_donation
 FROM ranked [ WHERE rank <= $m ]            -- bila limit; $m = limit (di-append SEBELUM page_size/offset)
 ORDER BY rank LIMIT $m+1 OFFSET $m+2;       -- (tanpa limit: LIMIT $k OFFSET $k+1)
-- label tipe ditambah di Python: donor_type_label = {"I":"Donatur Individu","C":"Donatur Korporat"} (service.py:218-224)

-- TD.3 (fundraising/service.py:253-257) export
<TD.0> SELECT rank, donor_no, donor_name, donor_type, work_identity_number, total_donation
 FROM ranked [ WHERE rank <= $m ] ORDER BY rank LIMIT 100000;   -- int(row_limit)
```

**View**: `dwh.v_fund_donor_transaction` → [definisi](#v-fund-donor-transaction).
**Tabel sumber**: `transaction.accounttransactionitem` (`accounttitype='D'`, `donorid` NOT NULL) ⋈ `transactionitem` ⋈ `transaction` ⋈ `fund.donor` ⟕ `individualdonor`, `transaction.financialaccount`.

**Catatan review**
- Cabang = cabang **donor** (`d.branchcode`), bukan cabang transaksi (`v_fund_donor_transaction.sql:6`).
- ⚠ **`authstatus='T'`** (keputusan Q3). `docs/reference/tsd/finance/README.md` temuan #3 (✅ kode): dispatcher penghimpunan/penyaluran menulis `authstatus='P'` dan tidak mengubahnya setelah AUTHORIZED ⇒ transaksi baru **tidak muncul** di laporan fundraising (B2/B3/B4/B8) sampai nilainya `'T'`. Verifikasi ke data.
- `SUM(amount)` memakai nominal **mentah** tanpa tanda mutasi (paritas legacy B2/B3, `v_fund_donor_transaction.sql:4`): koreksi/pengurangan (`mutationtype='D'`) dijumlahkan sebagai positif. Berbeda dengan B4/B8 (`signed_amount`).
- ⚠ Berat: agregasi seluruh transaksi `accounttitype='D'` dalam rentang ≤ 366 hari tiap request (count **dan** halaman menjalankan CTE penuh). Dev: Seq Scan `transaction`/`transactionitem` ±2,6 dtk/bulan (`014_fund_reports_indexes.sql:1-3`); index opsional belum diapply.
- Donor default (`DEF_DONOR`) dikecualikan; `limit` memotong `total` secara Python (bukan SQL).

---

<a id="donor-transaction"></a>
## Laporan Transaksi Per Donatur

| Item | Nilai |
|---|---|
| Menu key | `fundraising.report.donor-transaction` (`menu-keys.ts:151`) |
| Route FE | `/fundraising/report/donor-transaction` (`routes.ts:252-255`) → `DonorTransactionReportPage.vue`; menu `menu.ts:71` |
| Endpoint BFF | `_register("donor-transaction", (date_from, date_to, donor_id))` (`reports.py:30`) + lookup `GET /api/fundraising/report/lookup/donors` (`reports.py:134-145`, di bawah menu yang sama) |
| Cabang | `_resolve_branch` (juga untuk lookup) |
| Endpoint report-api | `router.py:151-163`, export `:166-182`, lookup `:185-192` |
| Parameter → bind | `date_from`,`date_to` (wajib, ≤ 366 hari); `donor_id` (≥1, opsional) → `$n`; `branch` |
| Paginasi / urutan | `ORDER BY donor_no, actual_date, transaction_item_id`; export `LIMIT 100000` |

```sql
-- DT.1 (fundraising/service.py:299) count (halaman :327; cek CAP router.py:175)
SELECT count(*) AS n FROM dwh.v_fund_donor_transaction WHERE {w};
-- {w} = TXW + [ AND donor_id = $n ]   (_donor_tx_where, service.py:290-294)

-- DT.2 (fundraising/service.py:304-311) ringkasan Rutin / Non Rutin — dijalankan untuk halaman (:328) DAN export (router.py:177)
SELECT COALESCE(SUM(amount) FILTER (WHERE donor_group = 'R'), 0) AS total_routine,
 COALESCE(SUM(amount) FILTER (WHERE donor_group IS DISTINCT FROM 'R'), 0) AS total_non_routine,
 COALESCE(SUM(amount), 0) AS total
 FROM dwh.v_fund_donor_transaction WHERE {w};

-- DT.3 (fundraising/service.py:330-335) halaman data
SELECT donor_no, donor_name, work_identity_number,
  CAST(CAST(actual_date AS DATE) AS VARCHAR) AS transaction_date,
  amount, account_name,
  CASE WHEN donor_group = 'R' THEN 'Rutin' ELSE 'Non Rutin' END AS donor_kind    -- = _DONOR_TX_SELECT (:282-287)
FROM dwh.v_fund_donor_transaction WHERE {w}
ORDER BY donor_no, actual_date, transaction_item_id
LIMIT $k OFFSET $k+1;

-- DT.4 (fundraising/service.py:317-320) export — kolom & WHERE sama dengan DT.3
SELECT <_DONOR_TX_SELECT> FROM dwh.v_fund_donor_transaction WHERE {w}
ORDER BY donor_no, actual_date, transaction_item_id LIMIT 100000;

-- DT.5 lookup donatur (fundraising/service.py:624-639) — dipanggil `GET /lookup/donors?q=`
SELECT donor_id, donor_no, donor_name FROM dwh.v_fund_donor
 WHERE NOT is_default_donor
   AND (donor_name ILIKE $1 OR donor_no ILIKE $1)     -- $1 = '%'||escape(q)||'%' (escape \ % _ , service.py:101-102)
   [ AND branch_code = $2 ]
 ORDER BY donor_name, donor_id LIMIT 20;
-- Python: q.strip() < 2 karakter ⇒ ReportParamError 422 (service.py:627-628); router: Query(min_length=1,max_length=100)
```

**View**: `dwh.v_fund_donor_transaction` ([definisi](#v-fund-donor-transaction)); lookup memakai `dwh.v_fund_donor` ([definisi](#v-fund-donor)).

**Catatan review**
- Cabang = cabang donor. `donor_id` dari klien **tidak** dicek terhadap cabang user secara eksplisit, tetapi `{w}` tetap menambahkan `branch_code = $n` ⇒ donor cabang lain menghasilkan 0 baris (bukan IDOR).
- ⚠ Sama dengan Top Donatur: `authstatus='T'` dan `amount` mentah. `donor_kind`: `donor_group` NULL ikut "Non Rutin" (`IS DISTINCT FROM 'R'`).
- Lookup donor diaudit tanpa kata kunci (komentar `reports.py:136`). ILIKE `%q%` tidak memakai index (full scan view `v_fund_donor`), dibatasi `LIMIT 20` dan ≥2 karakter.
- Ringkasan (`DT.2`) dihitung ulang di halaman dan di export ⇒ dua pass tambahan di atas `DT.1`/`DT.3`.

---

<a id="collection-target"></a>
## Laporan Target Penghimpunan

| Item | Nilai |
|---|---|
| Menu key | `fundraising.report.collection-target` (`menu-keys.ts:152`) |
| Route FE | `/fundraising/report/collection-target` (`routes.ts:258-261`) → `CollectionTargetReportPage.vue`; menu `menu.ts:72` |
| Endpoint BFF | `_register("collection-target", (year,))` (`reports.py:31`) |
| Cabang | `_resolve_branch` |
| Endpoint report-api | `router.py:197-210`, export `:213-224` |
| Parameter → bind | `year` (2000–2100) → `$1`; `branch` → `$2` (hanya pada realisasi) |
| Paginasi / urutan | Semua baris diambil lalu **dipotong di Python** (`data["rows"][start:start+page_size]`, `router.py:208-209`); target `ORDER BY product_name, product_id` |

```sql
-- CT.1 (fundraising/service.py:346-350) periode untuk tahun
SELECT period_id, period_year, period_code FROM dwh.v_fund_collection_target
 WHERE period_year = $1 ORDER BY period_id LIMIT 1;        -- $1 = year ; kosong ⇒ ReportNotFound 404

-- CT.2 (fundraising/service.py:353-357) target per produk
SELECT product_id, product_name, target_amount FROM dwh.v_fund_collection_target
 WHERE period_id = $1 ORDER BY product_name, product_id;   -- $1 = period.period_id

-- CT.3 (fundraising/service.py:358-367) realisasi per produk (agregasi di SQL)
SELECT product_id, SUM(signed_amount) AS realization_amount
 FROM dwh.v_fund_collection_by_product
 WHERE year = $1 AND authstatus = $2 [ AND branch_code = $3 ]   -- $1=year $2='T' $3=branch
 GROUP BY product_id;
-- Python (service.py:368-392): gabung per product_id; achievement_percent = round(real/target*100, 2) bila target > 0 (else None);
--   summary total_target / total_realization / achievement_percent.
-- Export xlsx memakai data yang sama (router.py:216-223): tidak ada SQL tambahan.
```

**View**: `dwh.v_fund_collection_target`, `dwh.v_fund_collection_by_product` → [definisi](#v-fund-collection-target).
**Tabel sumber**: `transaction.product` (`producttype IN ('C','Z')`, `isdetail='T'`) × `fund.colltargetperiod` ⟕ `fund.colltarget`; realisasi: `accounttransactionitem` ⋈ `transactionitem` ⋈ `transaction` ⋈ `productaccount` ⋈ `product`.

**Catatan review**
- ⚠ **Target global, realisasi per cabang** (keputusan Q8, `service.py:17`): untuk user single-branch, `achievement_percent` = realisasi cabang ÷ target **seluruh perusahaan** ⇒ persentase menyesatkan (kecil). `v_fund_collection_target.branch_code` selalu NULL (`:5, :18`).
- Realisasi per **tahun kalender** `EXTRACT(YEAR FROM actualdate)`, bukan rentang `colltargetperiod` (Q2); `year = $1` pada ekspresi turunan ⇒ tidak memakai index `actualdate` secara langsung ⚠ (perlu `EXPLAIN`).
- ⚠ `authstatus='T'` (lihat temuan Top Donatur). `signed_amount` mengurangi mutasi `D`. Donor default **tidak** dikecualikan di sini (berbeda dengan B1–B3).
- Cabang realisasi = `transactionitem.branchcode` (cabang transaksi), berbeda dari B1–B3 (cabang donor).
- Paginasi di Python tidak mengurangi beban SQL; jumlah produk kecil sehingga dapat diterima.

---

<a id="hc-upload"></a>
## Laporan Upload Data Human Capital

| Item | Nilai |
|---|---|
| Menu key | `fundraising.report.hc-upload` (`menu-keys.ts:153`) |
| Route FE | `/fundraising/report/hc-upload` (`routes.ts:264-267`) → `HcUploadReportPage.vue`; menu `menu.ts:73` |
| Endpoint BFF | `_register("hc-upload", (batch_id, tab))` (`reports.py:32`; export membuang `tab`, `:113`) + lookup `GET /api/fundraising/report/lookup/hc-batches` (`reports.py:148-155`, di bawah menu `hc-upload`) |
| Cabang | `_resolve_branch` (lookup batch **tidak** memakai cabang) |
| Endpoint report-api | `router.py:229-241`, export `:244-259`, lookup `:262-269` |
| Parameter → bind | `batch_id` (≥1, wajib) → `$1`; `tab` ∈ `donation_rows|new_donors|resigned_donors|not_yet_si` (opsional; validasi `router.py:238-239`); `branch` → `$2` |
| Paginasi / urutan | Per daftar (lihat `_HC_LISTS`, `service.py:410-420`). Tanpa `tab`: **keempat** daftar dikembalikan sekaligus dengan `page`/`page_size` yang sama |
| Pemuatan data | Mount hanya `loadBatches` (lookup, `HcUploadReportPage.vue:74`); data lewat tombol "Tampilkan" |

```sql
-- HU.1 (fundraising/service.py:424-429) header batch (halaman :470; export router.py:250)
SELECT batchid AS batch_id, batchperioddesc AS batch_period_desc,
 CAST(CAST(transactiondate AS DATE) AS VARCHAR) AS batch_date
 FROM transaction.humancapitalbatch WHERE batchid = $1;     -- kosong ⇒ ReportNotFound 404

-- Klausa {w} untuk HU.2–HU.5 = _hc_where (service.py:400-407):  batch_id = $1 [ AND branch_code = $2 ] [ AND <extra tab> ]

-- HU.2 (service.py:435-440) count per tab (halaman :476, export router.py:252)
SELECT count(*) AS n FROM <view> WHERE {w};                              -- tab donation_rows, not_yet_si
SELECT count(DISTINCT donor_no) AS n FROM dwh.v_hc_batch_item WHERE {w}; -- tab new_donors, resigned_donors

-- HU.3 (service.py:443-454) baris per tab; export: limit=100000 offset=0 (router.py:253); halaman: limit=page_size offset=(page-1)*page_size
-- tab donation_rows  (view dwh.v_hc_batch_item, extra = –)
SELECT donor_no, employee_number, donor_name, amount_zakat, amount_infaq, amount_anak_asuh, amount_anak_yatim, amount_wakaf, amount_qurban
 FROM dwh.v_hc_batch_item WHERE {w} ORDER BY donor_no, batch_item_id LIMIT $k OFFSET $k+1;
-- tab new_donors  (extra = is_create_employee_data = 'T')
SELECT * FROM (SELECT DISTINCT ON (donor_no) donor_no, employee_number, donor_name
  FROM dwh.v_hc_batch_item WHERE {w} ORDER BY donor_no, batch_item_id) d
 ORDER BY donor_no LIMIT $k OFFSET $k+1;
-- tab resigned_donors  (extra = (amount_zakat < 0 OR amount_infaq < 0 OR amount_anak_asuh < 0 OR amount_anak_yatim < 0 OR amount_wakaf < 0 OR amount_qurban < 0))
SELECT * FROM (SELECT DISTINCT ON (donor_no) donor_no, employee_number, donor_name
  FROM dwh.v_hc_batch_item WHERE {w} ORDER BY donor_no, batch_item_id) d
 ORDER BY donor_no LIMIT $k OFFSET $k+1;
-- tab not_yet_si  (view dwh.v_hc_passed_report, extra = –)
SELECT donor_no, work_identity_number, donor_name, commitment_zakat, commitment_infaq, commitment_anak_asuh, commitment_anak_yatim, commitment_wakaf, commitment_qurban
 FROM dwh.v_hc_passed_report WHERE {w} ORDER BY donor_no, report_id LIMIT $k OFFSET $k+1;

-- HU.4 (fundraising/service.py:457-463) ringkasan donasi — halaman bila tab kosong / donation_rows (:479), selalu di export (router.py:254)
SELECT COALESCE(SUM(amount_zakat), 0) AS amount_zakat, COALESCE(SUM(amount_infaq), 0) AS amount_infaq,
 COALESCE(SUM(amount_anak_asuh), 0) AS amount_anak_asuh, COALESCE(SUM(amount_anak_yatim), 0) AS amount_anak_yatim,
 COALESCE(SUM(amount_wakaf), 0) AS amount_wakaf, COALESCE(SUM(amount_qurban), 0) AS amount_qurban
 FROM dwh.v_hc_batch_item WHERE batch_id = $1 [ AND branch_code = $2 ];
-- Python: total = jumlah ke-6 kolom

-- HU.5 (fundraising/service.py:645-649) lookup batch (GET /lookup/hc-batches) — tanpa cabang
SELECT batchid AS batch_id, batchperioddesc AS batch_period_desc,
 CAST(CAST(transactiondate AS DATE) AS VARCHAR) AS batch_date
 FROM transaction.humancapitalbatch ORDER BY transactiondate DESC, batchid DESC LIMIT 200;
```

**View**: `dwh.v_hc_batch_item`, `dwh.v_hc_passed_report` → [definisi](#v-hc-batch-item).
**Tabel sumber**: `transaction.humancapitalbatchitem` ⋈ `humancapitalbatch` ⟕ `fund.donor`; `transaction.humancapitalpassedreport` ⋈ `fund.donor` ⟕ `fund.individualdonor` ⟕ agregat `fund.donorcommitment` (akun `BANK0001/0003/0005/0006/0009/0017`).

**Catatan review**
- Cabang = cabang **donor** (`d.branchcode`). ⚠ Item batch yang `donorid`-nya NULL / donor tidak ditemukan punya `branch_code` NULL ⇒ **hilang** untuk user single-branch dan, untuk `new_donors`/`resigned_donors`, `DISTINCT ON (donor_no)` menggabungkan semua `donor_no` NULL menjadi satu baris (user `all`).
- ⚠ `lookup/hc-batches` dan `hc_batch_header` (HU.1) **tidak ter-scope cabang**: user single-branch dapat melihat daftar seluruh batch (`batchperioddesc`, tanggal) dan mengakses batch dari cabang lain (isinya tersaring per baris, bukan per batch). Kebocoran metadata kecil; tidak ada data donor.
- ⚠ Tanpa `tab`, endpoint menjalankan 4 count + 4 query daftar + 1 ringkasan + 1 header per request; satu `page/page_size` dipakai untuk keempat daftar sekaligus (halaman 2 pada daftar berukuran kecil kosong).
- Diskriminator hardcoded di `v_hc_passed_report`: akun komitmen `BANK0001/0003/0005/0006/0009/0017` (Zakat, Infaq, Anak Asuh, Anak Yatim, Wakaf, Qurban). Akun lain tidak muncul.
- Definisi "donatur resign" = ada nominal negatif (`< 0`) di salah satu dari 6 kolom — heuristik, bukan flag resmi.
- Export: `_ensure_cap` per tab (`router.py:251-252`) lalu 4 query + ringkasan; tiap daftar `LIMIT 100000`.

---

<a id="hc-recap"></a>
## Laporan Rekap Data Human Capital

| Item | Nilai |
|---|---|
| Menu key | `fundraising.report.hc-recap` (`menu-keys.ts:154`) |
| Route FE | `/fundraising/report/hc-recap` (`routes.ts:270-273`) → `HcRecapReportPage.vue`; menu `menu.ts:74` |
| Endpoint BFF | `_register("hc-recap", (date_from, date_to))` (`reports.py:33`) |
| Cabang | `_resolve_branch` |
| Endpoint report-api | `router.py:274-285`, export `:288-302` |
| Parameter → bind | `date_from`,`date_to` (wajib, ≤ 366 hari) → `$1`,`$2`; `branch` → `$3` |
| Paginasi / urutan | `ORDER BY donor_no, employee_number`; export `LIMIT 100000 OFFSET 0` |

```sql
-- HR.1 (fundraising/service.py:503-506) count donor (halaman :530; cek CAP router.py:296)
SELECT count(*) AS n FROM (SELECT 1 FROM dwh.v_hc_batch_item WHERE {w} GROUP BY donor_id, donor_no, donor_name, employee_number) g;
-- {w} = _recap_where (service.py:485-491):
--   batch_date >= CAST($1 AS DATE) AND batch_date < CAST($2 AS DATE) + INTERVAL '1 day'
--   [ AND branch_code = $3 ]

-- HR.2 (fundraising/service.py:509-515) ringkasan (halaman :531; export router.py:298)
SELECT COALESCE(SUM(amount_zakat), 0) AS amount_zakat, COALESCE(SUM(amount_infaq), 0) AS amount_infaq,
 COALESCE(SUM(amount_anak_asuh), 0) AS amount_anak_asuh, COALESCE(SUM(amount_anak_yatim), 0) AS amount_anak_yatim,
 COALESCE(SUM(amount_wakaf), 0) AS amount_wakaf, COALESCE(SUM(amount_qurban), 0) AS amount_qurban
 FROM dwh.v_hc_batch_item WHERE {w};

-- HR.3 (fundraising/service.py:520-524) halaman data & export (halaman: limit=page_size; export: limit=100000, offset=0)
SELECT donor_no, employee_number, donor_name,
 SUM(amount_zakat) AS amount_zakat, SUM(amount_infaq) AS amount_infaq, SUM(amount_anak_asuh) AS amount_anak_asuh,
 SUM(amount_anak_yatim) AS amount_anak_yatim, SUM(amount_wakaf) AS amount_wakaf, SUM(amount_qurban) AS amount_qurban
 FROM dwh.v_hc_batch_item WHERE {w}
 GROUP BY donor_id, donor_no, donor_name, employee_number
 ORDER BY donor_no, employee_number LIMIT $k OFFSET $k+1;
```

**View**: `dwh.v_hc_batch_item` → [definisi](#v-hc-batch-item).

**Catatan review**
- Cabang = cabang donor; baris tanpa donor (`branch_code` NULL) hilang untuk user single-branch dan, untuk user `all`, ikut grup `donor_id IS NULL` (satu baris gabungan) ⚠.
- Filter tanggal pada `batch_date = humancapitalbatch.transactiondate` (timestamp), bukan tanggal transaksi donasi. Batas akhir inklusif (aman untuk jam).
- ⚠ Kolom `SUM(...)` pada kolom view yang sudah `COALESCE(...,0)`; nominal negatif (resign) ikut mengurangi total.
- Index `humancapitalbatchitem(batchid)` & `humancapitalbatch(transactiondate)` disebut sudah ada di dev (`014_fund_reports_indexes.sql:19-20`) — ⚠ verifikasi di produksi.

---

<a id="marketer-data"></a>
## Laporan Data ZIS Account Manager

| Item | Nilai |
|---|---|
| Menu key | `fundraising.report.marketer-data` (`menu-keys.ts:155`) |
| Route FE | `/fundraising/report/marketer-data` (`routes.ts:276-279`) → `MarketerDataReportPage.vue`; menu `menu.ts:75` |
| Endpoint BFF | `_register("marketer-data", (marketer_type, join_date_from, join_date_to))` (`reports.py:34`) |
| Cabang | `_resolve_branch` |
| Endpoint report-api | `router.py:313-325`, export `:328-343` |
| Parameter → bind | `marketer_type` (`I`/`E`, **wajib**) → `$1`; `join_date_from`+`join_date_to` (berpasangan) → `$2`,`$3`; `branch` → `$n` |
| Paginasi / urutan | `ORDER BY marketer_code, marketer_id`; export `limit=100000 offset=0` |

```sql
-- MD.1 (fundraising/service.py:551) count (halaman :566; cek CAP router.py:337)
SELECT count(*) AS n FROM dwh.v_fund_marketer WHERE {w};
-- {w} = _marketer_where (service.py:538-546):
--   marketer_type = $1
--   [ AND join_date >= CAST($2 AS DATE) AND join_date <= CAST($3 AS DATE) ]   -- bila kedua tanggal
--   [ AND branch_code = $n ]

-- MD.2 (fundraising/service.py:556-559) halaman & export (halaman: limit=page_size; export: 100000/0)
SELECT marketer_code, marketer_name, marketer_address FROM dwh.v_fund_marketer
 WHERE {w} ORDER BY marketer_code, marketer_id LIMIT $k OFFSET $k+1;
```

**View**: `dwh.v_fund_marketer` → [definisi](#v-fund-marketer). **Tabel sumber**: `fund.marketer`.

**Catatan review**
- Cabang = `fund.marketer.branchcode`. Dev: `fund.marketer` 0 baris (`v_fund_marketer.sql:2`) ⇒ laporan kosong sampai modul marketer terisi.
- Kolom yang dikeluarkan minimal (kode, nama, alamat) — tanpa kontak pribadi.
- Kolom `status` marketer tidak difilter (marketer nonaktif ikut).

---

<a id="marketer-target"></a>
## Laporan Target ZIS Account Manager

| Item | Nilai |
|---|---|
| Menu key | `fundraising.report.marketer-target` (`menu-keys.ts:156`) |
| Route FE | `/fundraising/report/marketer-target` (`routes.ts:282-285`) → `MarketerTargetReportPage.vue`; menu `menu.ts:76` |
| Endpoint BFF | `_register("marketer-target", (year,))` (`reports.py:35`) |
| Cabang | `_resolve_branch` |
| Endpoint report-api | `router.py:348-357`, export `:360-371` |
| Parameter → bind | `year` (2000–2100) → `$1`; `branch` → `$2` |
| Paginasi / urutan | `ORDER BY marketer_type DESC, marketer_name ASC, marketer_id` |

```sql
-- MT.1 (fundraising/service.py:591) count (halaman :616; cek CAP router.py:366)
SELECT count(*) AS n FROM dwh.v_fund_marketer_target WHERE {w};
-- {w} = _marketer_target_where (service.py:573-578):  year = $1 [ AND branch_code = $2 ]

-- MT.2 (fundraising/service.py:596-600) ringkasan (halaman :617; export router.py:367)
SELECT COALESCE(SUM(target_amount), 0) AS total_target, COALESCE(SUM(realization_amount), 0) AS total_realization
 FROM dwh.v_fund_marketer_target WHERE {w};

-- MT.3 (fundraising/service.py:606-609) halaman & export (halaman: limit=page_size; export: 100000/0)
SELECT marketer_name, marketer_type,
 CASE marketer_type WHEN 'I' THEN 'Internal' WHEN 'E' THEN 'Eksternal' ELSE marketer_type END AS marketer_type_label,
 target_amount, realization_amount                                  -- = _MT_SELECT (:581-586)
 FROM dwh.v_fund_marketer_target WHERE {w}
 ORDER BY marketer_type DESC, marketer_name ASC, marketer_id        -- _MT_ORDER (:586)
 LIMIT $k OFFSET $k+1;
```

**View**: `dwh.v_fund_marketer_target` → [definisi](#v-fund-marketer-target).
**Tabel sumber**: `fund.marketer` × `generate_series(2000,2100)` ⟕ `fund.marketertarget` (agregat) ⟕ agregat `transaction.transaction` ⋈ `transactionitem` ⋈ `accounttransactionitem` (`accounttitype='D'`, `marketerid` NOT NULL, `authstatus='T'`).

**Catatan review**
- Cabang = cabang **marketer**; realisasi **tidak** dibatasi cabang transaksi (`v_fund_marketer_target.sql:7`).
- ⚠ `authstatus='T'` ditanam di view (bukan service) — lihat temuan Top Donatur.
- ⚠ Grain: semua marketer × 101 tahun (`generate_series`); tergantung planner mendorong predikat `year = $1` ke dalam subquery agregat (header `:4`). Tanpa predikat tahun (mis. dipanggil dari SQL lain) view menghasilkan 101× baris dan agregasi seluruh transaksi ber-`marketerid` ⚠.
- Dev: `fund.marketer` 0 baris dan `transaction.marketerid` NULL semua ⇒ view kosong/0 (`:9`).
- Nominal `NUMERIC(20,2)`; kolom `realization_amount` memakai tanda mutasi (`D` negatif) sedangkan B2/B3 tidak.

---

# Bagian III — Export donasi (api-python)

Kedua menu di bawah **tidak** melewati report-api. BFF (`bff-api/app/modules/fundraising/export.py`, prefix `/api/fundraising/export-penghimpunan-website`, `:13-16`) memanggil **api-python** `GET /api/fundraising/export/*` (`api-python/app/modules/fundraising/export_router.py`, di-mount `api-python/app/main.py:270`) yang membaca database bisnis lewat pool api-python (`shared/db.py: fetch_all`, bukan pool DWH read-only report-api). Tidak ada scope cabang di salah satunya.

<a id="hc-batch"></a>
## Export Donasi HC Batch

| Item | Nilai |
|---|---|
| Menu key | `fundraising.report.export-penghimpunan-website-hc-batch` (`menu-keys.ts:125`) |
| Route FE | `/fundraising/report/export-collection-website-hc-batch` (`fundraising/routes.ts:90-93`, name `fundraising-report-export-hc-batch`) → `ExportPenghimpunanHcBatchPage.vue`; menu `menu.ts:66`; mount memuat daftar batch (`:58`) |
| Endpoint BFF | `GET /api/fundraising/export-penghimpunan-website/hc-batches` (`export.py:21-35`, dropdown) dan `GET …/hc-batch?batch_id=` (`:40-75`, unduh); `require_menu(_HC_BATCH_MENU)` (`:9`) + `current_user_id_or_401`; BFF **tidak** memanggil `_resolve_branch` |
| Endpoint api-python | `GET /api/fundraising/export/hc-batches` (`export_router.py:32-45`), `GET …/hc-batch` (`:51-80`, `batch_id` > 0) |
| Parameter → bind | `batch_id` (int > 0) → `$1` (`CAST($1 AS INTEGER)`) |
| Paginasi / urutan | Tanpa paginasi, tanpa CAP; `ORDER BY donation_date, donor_number` |

```sql
-- XB.1 (api-python/.../fundraising/export_service.py:30-40) dropdown batch
SELECT
  batchid AS id,
  COALESCE(batchperioddesc, description, 'Batch') AS name,
  CAST(transactiondate AS DATE) AS batch_date
FROM transaction.humancapitalbatch
ORDER BY transactiondate DESC, batchid DESC
LIMIT 1000;

-- XB.2 (export_service.py:53-56) cek keberadaan batch (kosong ⇒ HTTPException 404 "Batch not found")
SELECT batchid FROM transaction.humancapitalbatch WHERE batchid = CAST($1 AS INTEGER);

-- XB.3 (export_service.py:60-69) data export
SELECT batch_id, batch_name, batch_date, donor_number, donor_name,
       product_code, product_name, donation_amount, donation_date
FROM dwh.v_export_penghimpunan_hc_batch
WHERE batch_id = CAST($1 AS INTEGER)
ORDER BY donation_date, donor_number;
```

**View**: `dwh.v_export_penghimpunan_hc_batch` → [definisi](#v-export-hc-batch).
**Tabel sumber**: `transaction.humancapitalbatchitem` ⟕ `humancapitalbatch` ⟕ `fund.donor`.

**Catatan review**
- ⚠ **Tanpa scope cabang**: baris batch tidak difilter cabang (view tidak punya `branch_code`); user single-branch dengan menu ini mengunduh **seluruh** isi batch (nama donor + nominal, termasuk donor cabang lain). Berbeda dengan `hc-upload`/`hc-recap` yang ter-scope.
- ⚠ Kolom `product_code`/`product_name` selalu `''` (literal di view `:15-16`) — placeholder kosong di xlsx.
- `donation_amount` = jumlah 6 kolom amount (zakat+infaq+anak asuh+anak yatim+qurban+wakaf); `donation_date = COALESCE(smslog_time, transactiondate)`.
- xlsx dibangun dengan `openpyxl.Workbook()` biasa (bukan write-only) tanpa batas baris ⇒ memori ∝ ukuran batch (`export_service.py:78-133`).
- Komentar view menyebut "Dipakai oleh: report-api/fundraising/export-penghimpunan-website/hc-batch" (`v_export_penghimpunan_hc_batch.sql:6`) — **tidak akurat**: yang memakai adalah api-python.
- Handler error: `HTTPException` ditangkap dan dibalas `NOT_FOUND` apa pun status asalnya (`export_router.py:75-76`).

---

<a id="date-range"></a>
## Export Donasi Website (Baru)

| Item | Nilai |
|---|---|
| Menu key | `fundraising.report.export-penghimpunan-website-new` (`menu-keys.ts:126`) |
| Route FE | `/fundraising/report/export-collection-website-new` (`routes.ts:96-99`, name `fundraising-report-export-website-new`) → `ExportPenghimpunanWebsiteNewPage.vue` (unduh via `api.downloadBlob`, `:33-34`); menu `menu.ts:67` |
| Endpoint BFF | `GET /api/fundraising/export-penghimpunan-website/date-range?date_from=&date_to=` (`export.py:80-118`); `require_menu(_DATE_RANGE_MENU)` (`:10, :85`) |
| Endpoint api-python | `GET /api/fundraising/export/date-range` (`export_router.py:86-118`) → `export_website_new` (`export_service.py:139-368`) |
| Parameter → bind | `date_from`, `date_to` (ISO) → `$1`,`$2` (`CAST($n AS DATE)`); `date_from > date_to` ⇒ ValueError ⇒ 422 |
| Paginasi / urutan | Tanpa paginasi/CAP/batas rentang; `ORDER BY d.donorno` |

```sql
-- XW.1 (api-python/.../fundraising/export_service.py:174-226) satu-satunya query (inline, bukan view)
SELECT
  d.donorno AS donor_number, d.donorname AS donor_name,
  COALESCE(id.gender, '') AS gender,
  CASE WHEN COALESCE(id.gender,'') = 'P' THEN 'Female' ELSE 'Male' END AS gender_display,
  COALESCE(id.maritalstate, '') AS marital_state,
  CASE WHEN id.maritalstate = 'K' THEN 'Menikah' WHEN id.maritalstate = 'B' THEN 'Belum Menikah'
       WHEN id.maritalstate = 'J' THEN 'Cerai' ELSE '' END AS marital_display,
  COALESCE(d.addressstreet, '') AS address, COALESCE(d.phonenumber, '') AS phone_number,
  COALESCE(id.email, '') AS email, COALESCE(id.corporatename, '') AS organization_name,
  COALESCE(id.isinternalemployee, '') AS is_internal_employee,
  CASE WHEN id.isinternalemployee = 'T' THEN 'Ya' ELSE 'Tidak' END AS employee_display,
  SUM(CAST(ti.amount AS NUMERIC(20,4))) AS total_donation,
  MIN(CAST(t.actualdate AS DATE)) AS first_donation_date,
  MAX(CAST(t.actualdate AS DATE)) AS last_donation_date,
  -- pivot 8 produk (nominal_* + nominal_*_count), baris 197-212 sumber:
          COALESCE(SUM(CASE WHEN p.productcode IN ('0101','0103') THEN CAST(ti.amount AS NUMERIC(20,4)) ELSE 0 END),0) AS nominal_zakat,
          COUNT(CASE WHEN p.productcode IN ('0101','0103') THEN 1 END)                                                  AS nominal_zakat_count,
          COALESCE(SUM(CASE WHEN p.productcode = '0102' THEN CAST(ti.amount AS NUMERIC(20,4)) ELSE 0 END),0)           AS nominal_fitrah,
          COUNT(CASE WHEN p.productcode = '0102' THEN 1 END)                                                            AS nominal_fitrah_count,
          COALESCE(SUM(CASE WHEN p.productcode = '02021' THEN CAST(ti.amount AS NUMERIC(20,4)) ELSE 0 END),0)          AS nominal_infak_sedekah,
          COUNT(CASE WHEN p.productcode = '02021' THEN 1 END)                                                           AS nominal_infak_sedekah_count,
          COALESCE(SUM(CASE WHEN p.productcode = '02011' THEN CAST(ti.amount AS NUMERIC(20,4)) ELSE 0 END),0)          AS nominal_anak_asuh,
          COUNT(CASE WHEN p.productcode = '02011' THEN 1 END)                                                           AS nominal_anak_asuh_count,
          COALESCE(SUM(CASE WHEN p.productcode = '02012' THEN CAST(ti.amount AS NUMERIC(20,4)) ELSE 0 END),0)          AS nominal_anak_yatim,
          COUNT(CASE WHEN p.productcode = '02012' THEN 1 END)                                                           AS nominal_anak_yatim_count,
          COALESCE(SUM(CASE WHEN p.productcode = '02014' THEN CAST(ti.amount AS NUMERIC(20,4)) ELSE 0 END),0)          AS nominal_dpu,
          COUNT(CASE WHEN p.productcode = '02014' THEN 1 END)                                                           AS nominal_dpu_count,
          COALESCE(SUM(CASE WHEN p.productcode = '0301' THEN CAST(ti.amount AS NUMERIC(20,4)) ELSE 0 END),0)           AS nominal_wakaf,
          COUNT(CASE WHEN p.productcode = '0301' THEN 1 END)                                                            AS nominal_wakaf_count,
          COALESCE(SUM(CASE WHEN p.productcode IN ('02013','0401') THEN CAST(ti.amount AS NUMERIC(20,4)) ELSE 0 END),0) AS nominal_qurban,
          COUNT(CASE WHEN p.productcode IN ('02013','0401') THEN 1 END)                                                  AS nominal_qurban_count
FROM transaction.transaction t
INNER JOIN transaction.transactionitem ti ON t.transactionid = ti.transactionid
INNER JOIN transaction.accounttransactionitem ati ON ti.transactionitemid = ati.transactionitemid
INNER JOIN transaction.productaccount pa ON ati.accountno = pa.accountno
INNER JOIN transaction.product p ON pa.productid = p.productid
INNER JOIN fund.donor d ON t.donorid = d.donorid
LEFT JOIN fund.individualdonor id ON d.donorid = id.donorid
WHERE CAST(t.actualdate AS DATE) BETWEEN CAST($1 AS DATE) AND CAST($2 AS DATE)
GROUP BY d.donorid, d.donorno, d.donorname, id.donorid, id.gender, id.maritalstate,
         id.email, id.corporatename, id.isinternalemployee, d.addressstreet, d.phonenumber
ORDER BY d.donorno;
```

**View**: tidak memakai view. `dwh.v_export_penghimpunan_website` (`infra/db/migrations/dwh/v_export_penghimpunan_website.sql`, 108 baris) **tidak dipakai kode mana pun** ⚠ (hasil `grep`); definisinya mirip tetapi tanpa filter tanggal.
**Tabel sumber**: `transaction.transaction` ⋈ `transactionitem` ⋈ `accounttransactionitem` ⋈ `productaccount` ⋈ `product` ⋈ `fund.donor` ⟕ `fund.individualdonor`.

**Catatan review**
- ⚠ **Tanpa scope cabang dan tanpa `authstatus`**: semua transaksi (termasuk belum terotorisasi/ditolak/dihapus ditandai) lintas cabang dihitung; berbeda dengan fundraising report-api yang memfilter `authstatus='T'`. Berisi PII (nama, telepon, email, alamat) donor seluruh cabang.
- ⚠ **Join donor** via `transaction.donorid` (`t.donorid = d.donorid`), sedangkan laporan lain memakai `accounttransactionitem.donorid`. Transaksi tanpa `t.donorid` terbuang (INNER JOIN).
- ⚠ **Potensi penggandaan**: `INNER JOIN productaccount pa ON ati.accountno = pa.accountno` — bila satu akun terdaftar pada >1 produk atau satu `transactionitem` punya >1 `accounttransactionitem` (mis. leg debit & kredit), `SUM(ti.amount)` terhitung berkali-kali. Tidak ada filter `accounttitype`/`mutationtype` (mutasi `D` ikut positif). Perlu verifikasi ke data.
- ⚠ `gender_display`: nilai selain `'P'` (termasuk kosong) ditampilkan "Male".
- ⚠ Berat: `CAST(t.actualdate AS DATE) BETWEEN` tidak sargable; tanpa batas rentang/CAP; hasil seluruh donor dimuat ke memori lalu `openpyxl.Workbook()` biasa (`:235-368`); pool api-python `command_timeout` mengikuti konfigurasi api-python ⚠ (tidak diperiksa).
- Kode produk di-hardcode (`0101/0103/0102/02021/02011/02012/02014/0301/02013/0401`) — perubahan master produk tidak otomatis mengikuti.
- `export_router.py:75-80`/`:115-118`: error generik 500 `INTERNAL_ERROR` via `safe_error`.


---

<a id="view-dwh"></a>
# View DWH

Definisi di bawah disalin dari `infra/db/migrations/dwh/*.sql` (versi yang **efektif**, yakni file terakhir yang menimpa view). Seluruhnya portal Zakat (`mziss_laz`); tidak ada padanan di wakaf.
Urutan apply grup distribution: `v_distribution_reports.sql` → `v_distribution_reports_branch.sql` (tambah `branch_code` di akhir kolom pada `mustahiq_list`, `regular`, `return`) → `v_report_realization_regular_perf.sql` (tulis ulang `regular`). Me-reapply file lebih awal setelah file lebih akhir akan gagal (kolom hilang).

<a id="v-proposal-masuk"></a>
### `dwh.v_proposal_masuk` — `infra/db/migrations/dwh/v_proposal_masuk.sql`
Dipakai: [Laporan Proposal Masuk](#proposal-incoming).

```sql
-- infra/db/migrations/dwh/v_proposal_masuk.sql:9-59
CREATE OR REPLACE VIEW dwh.v_proposal_masuk AS
SELECT
    p.proposalid                                                AS proposal_id,
    p.proposalno                                               AS proposal_no,
    CAST(p.proposaldate AS DATE)                               AS proposal_date,
    CAST(p.proposalreceiveddate AS DATE)                       AS received_date,
    p.proposaldescription                                      AS description,
    CAST(p.proposalnominal AS FLOAT8)                          AS nominal,
    p.proposalreceivedby                                       AS received_by,
    p.proposalreferenceby                                      AS reference_by,
    p.proposalreferenceposition                                AS reference_position,
    p.proposalstatus                                           AS status,
    p.branchcode                                               AS branch_code,
    p.mustahiqid                                               AS mustahiq_id,
    c.customername                                             AS mustahiq_name,
    c.addressstreet                                            AS address_street,
    c.addresskelurahan                                         AS address_kelurahan,
    c.addresskecamatan                                         AS address_kecamatan,
    p.productgroupid                                           AS product_group_id,
    pg.productgroupcode                                        AS product_group_code,
    pg.productgroupname                                        AS product_group_name,
    q.realizationdate                                          AS realization_date,
    CAST(q.realizationamount AS FLOAT8)                        AS realization_amount,
    CAST(q.memoamount AS FLOAT8)                               AS memo_amount,
    q.realmemonumber                                           AS memo_number,
    q.fundsourceno                                             AS fund_source_no,
    q.fundsourcename                                           AS fund_source_name
FROM program.proposal p
JOIN program.productgroup pg ON pg.productgroupid = p.productgroupid
JOIN program.mustahiq m      ON m.mustahiqid = p.mustahiqid
JOIN program.customer c      ON c.customerid = m.customerid
LEFT JOIN (
    SELECT
        rd.mustahiqproductid,
        mp.proposalid,
        r.realizationdate,
        CAST(rd.realizationamount AS FLOAT8)                   AS realizationamount,
        CAST(rd.memoamount AS FLOAT8)                          AS memoamount,
        rm.realmemonumber,
        mp.accountno                                           AS fundsourceno,
        f.accountname                                          AS fundsourcename,
        RANK() OVER (
            PARTITION BY rd.mustahiqproductid
            ORDER BY rd.realizationamount DESC
        )                                                      AS data_rank
    FROM program.realizationdetail rd
    JOIN program.realization r            ON r.realizationid = rd.realizationid
    JOIN program.realizationmemo rm       ON rm.realmemoid = r.realmemoid
    JOIN program.mustahiqproduct mp       ON mp.mustahiqproductid = rd.mustahiqproductid
    JOIN transaction.financialaccount f   ON f.accountno = mp.accountno
) q ON q.data_rank = 1 AND q.proposalid = p.proposalid;
```

<a id="v-report-mustahiq-list"></a>
### `dwh.v_report_mustahiq_list` — `v_distribution_reports_branch.sql:25-69` (menimpa versi awal `v_distribution_reports.sql:22`)
Dipakai: [Laporan Daftar Mustahiq](#mustahiq-list).

```sql
-- infra/db/migrations/dwh/v_distribution_reports_branch.sql:25-69
CREATE OR REPLACE VIEW dwh.v_report_mustahiq_list AS
SELECT
    m.mustahiqid                                                                AS mustahiq_id,
    m.mustahiqtype                                                              AS mustahiq_type,
    c.customername                                                              AS customer_name,
    c.addressstreet                                                             AS address_street,
    c.addresskelurahan                                                          AS address_kelurahan,
    c.addresskecamatan                                                          AS address_kecamatan,
    c.addresscity                                                               AS address_city,
    c.phonenumber                                                               AS phone_number,
    COALESCE(cc.cpname, '')                                                    AS cp_name,
    COALESCE(cc.cpphonenumber, '')                                             AS cp_phone_number,
    COALESCE(cc.cpmobilenumber, '')                                            AS cp_mobile_number,
    COALESCE(ev.enum_description, '')                                          AS ashnaf_label,
    COALESCE(mp.productid, 0)                                                  AS product_id,
    COALESCE(pr.productname, '')                                               AS product_name,
    CAST(mp.datestart AS DATE)                                                 AS date_start,
    CAST(COALESCE(mp.distributionamount, 0) AS FLOAT8)                        AS distribution_amount,
    COALESCE(mai.schoolname, '')                                               AS school_name,
    COALESCE(mai.sd_kelas, '')                                                 AS sd_kelas,
    COALESCE(CAST(EXTRACT(YEAR FROM mai.sd_tahunawal) AS INTEGER), 0)         AS sd_tahun_awal,
    COALESCE(CAST(EXTRACT(YEAR FROM mai.sd_tahunakhir) AS INTEGER), 0)        AS sd_tahun_akhir,
    COALESCE(mai.smp_kelas, '')                                                AS smp_kelas,
    COALESCE(CAST(EXTRACT(YEAR FROM mai.smp_tahunawal) AS INTEGER), 0)        AS smp_tahun_awal,
    COALESCE(CAST(EXTRACT(YEAR FROM mai.smp_tahunakhir) AS INTEGER), 0)       AS smp_tahun_akhir,
    COALESCE(mai.sma_kelas, '')                                                AS sma_kelas,
    COALESCE(CAST(EXTRACT(YEAR FROM mai.sma_tahunawal) AS INTEGER), 0)        AS sma_tahun_awal,
    COALESCE(CAST(EXTRACT(YEAR FROM mai.sma_tahunakhir) AS INTEGER), 0)       AS sma_tahun_akhir,
    COALESCE(mai.universitas_kelas, '')                                        AS universitas_kelas,
    COALESCE(CAST(EXTRACT(YEAR FROM mai.universitas_tahunawal) AS INTEGER), 0) AS universitas_tahun_awal,
    COALESCE(CAST(EXTRACT(YEAR FROM mai.universitas_tahunakhir) AS INTEGER), 0) AS universitas_tahun_akhir,
    COALESCE(mai.achievement, '')                                              AS achievement,
    COALESCE(sc.customername, '')                                              AS supervisor_name,
    COALESCE(c.branchcode, '')                                                 AS branch_code
FROM program.mustahiq m
JOIN program.customer c              ON c.customerid = m.customerid
LEFT JOIN program.customercorporate cc   ON cc.customerid = m.customerid
LEFT JOIN program.mustahiqproduct mp     ON mp.mustahiqid = m.mustahiqid
LEFT JOIN program.product pr             ON pr.productid = mp.productid
LEFT JOIN program.mustahiqadditionalinfo mai ON mai.mustahiqproductid = mp.mustahiqproductid
LEFT JOIN enum_varchar ev            ON ev.enum_name = 'eAshnaf'
                                     AND CAST(ev.enum_value AS VARCHAR) = CAST(m.ashnaf AS VARCHAR)
LEFT JOIN program.mustahiq sv        ON sv.mustahiqid = mai.mustahiqidsupervisor
LEFT JOIN program.customer sc        ON sc.customerid = sv.customerid
;
```

<a id="v-report-realization-regular"></a>
### `dwh.v_report_realization_regular` — `v_report_realization_regular_perf.sql:33-75` (menimpa `_branch.sql:72` dan `v_distribution_reports.sql:74`)
Dipakai: [Laporan Penyaluran Rutin](#realization-regular). Header file (`:1-31`) menjelaskan perbaikan performa L5.

```sql
-- infra/db/migrations/dwh/v_report_realization_regular_perf.sql:33-75
CREATE OR REPLACE VIEW dwh.v_report_realization_regular AS
SELECT
    pr.productid                                                               AS product_id,
    pr.productname                                                             AS product_name,
    pgr.productgroupname                                                       AS product_group_name,
    mp.mustahiqproductname                                                     AS mustahiq_product_name,
    c.customername                                                             AS customer_name,
    c.addressstreet                                                            AS address_street,
    r.realizationid                                                            AS realization_id,
    CAST(r.realizationdate AS DATE)                                           AS realization_date,
    r.statusreceivables                                                       AS status_receivables,
    CAST(rd.realizationamount AS FLOAT8)                                      AS realization_amount,
    CAST(COALESCE(s.reportamount, 0) AS FLOAT8)                              AS report_amount,
    COALESCE(s.reportdetailstatus, '0')                                       AS report_detail_status,
    COALESCE(bq.budget_code, '')                                              AS budget_code,
    CASE
        WHEN bq.parent_item_name IS NOT NULL
        THEN CONCAT(bq.item_name, ' - ', bq.parent_item_name)
        ELSE COALESCE(bq.item_name, '')
    END                                                                        AS budget_item_description,
    COALESCE(mp.branchcode, '')                                               AS branch_code
FROM program.product pr
JOIN program.program g               ON g.productid = pr.productid
                                     AND CAST(g.programtype AS VARCHAR) = 'R'
JOIN program.productgroup pgr        ON pgr.productgroupid = pr.productgroupid
JOIN program.mustahiqproduct mp      ON mp.productid = pr.productid
JOIN program.realizationdetail rd    ON rd.mustahiqproductid = mp.mustahiqproductid
JOIN program.realization r           ON r.realizationid = rd.realizationid
JOIN program.mustahiq m              ON m.mustahiqid = mp.mustahiqid
JOIN program.customer c              ON c.customerid = m.customerid
LEFT JOIN program.statusrecrepdetail s ON s.realizationdetailid = rd.realizationdetailid
LEFT JOIN (
    SELECT
        rb.realizationid,
        bdg.budgetcode                       AS budget_code,
        bdi.budgetitemname                   AS item_name,
        bdip.budgetitemname                  AS parent_item_name
    FROM program.realizationbudget rb
    JOIN transaction.budget bdg              ON bdg.budgetid = rb.budgetid
    JOIN transaction.budgetitem bdi          ON bdi.itemid = bdg.itemid
    LEFT JOIN transaction.budgetitem bdip    ON bdip.itemid = bdi.parentitemid
) bq ON bq.realizationid = r.realizationid
;
```

<a id="v-report-realization-non-regular"></a>
### `dwh.v_report_realization_non_regular` — `v_distribution_reports.sql:128-178`
Dipakai: [Laporan Penyaluran Non Rutin](#realization-non-regular).

```sql
-- infra/db/migrations/dwh/v_distribution_reports.sql:128-178
CREATE OR REPLACE VIEW dwh.v_report_realization_non_regular AS
SELECT
    pr.productid                                                               AS product_id,
    pr.productname                                                             AS product_name,
    pgr.productgroupname                                                       AS product_group_name,
    mp.mustahiqproductname                                                     AS mustahiq_product_name,
    c.customername                                                             AS customer_name,
    c.addressstreet                                                            AS address_street,
    r.realizationid                                                            AS realization_id,
    CAST(r.realizationdate AS DATE)                                           AS realization_date,
    CAST(rd.realizationamount AS FLOAT8)                                      AS realization_amount,
    rd.detaildescription                                                       AS detail_description,
    COALESCE(po.proposalno, '')                                               AS proposal_no,
    COALESCE(po.proposaldescription, '')                                      AS proposal_description,
    CAST(COALESCE(po.proposalnominal, 0) AS FLOAT8)                          AS proposal_nominal,
    COALESCE(po.proposalreferenceby, '')                                      AS proposal_reference_by,
    COALESCE(fa.accountname, '')                                              AS account_name,
    COALESCE(bq.budget_code, '')                                              AS budget_code,
    CASE
        WHEN bq.parent_item_name IS NOT NULL
        THEN CONCAT(bq.item_name, ' - ', bq.parent_item_name)
        ELSE COALESCE(bq.item_name, '')
    END                                                                        AS budget_item_description,
    COALESCE(mp.branchcode, '')                                               AS branch_code
FROM program.product pr
JOIN program.program g               ON g.productid = pr.productid
                                     AND CAST(g.programtype AS VARCHAR) = 'N'
JOIN program.productgroup pgr        ON pgr.productgroupid = pr.productgroupid
JOIN program.mustahiqproduct mp      ON mp.productid = pr.productid
JOIN program.realization r           ON r.realizationid IN (
    SELECT rd2.realizationid FROM program.realizationdetail rd2
    WHERE rd2.mustahiqproductid = mp.mustahiqproductid
)
JOIN program.realizationdetail rd    ON rd.realizationid = r.realizationid
                                     AND rd.mustahiqproductid = mp.mustahiqproductid
JOIN program.mustahiq m              ON m.mustahiqid = mp.mustahiqid
JOIN program.customer c              ON c.customerid = m.customerid
LEFT JOIN program.proposal po        ON po.proposalid = mp.proposalid
LEFT JOIN transaction.financialaccount fa ON fa.accountno = mp.accountno
LEFT JOIN (
    SELECT
        rb.realizationid,
        bdg.budgetcode                       AS budget_code,
        bdi.budgetitemname                   AS item_name,
        bdip.budgetitemname                  AS parent_item_name
    FROM program.realizationbudget rb
    JOIN transaction.budget bdg              ON bdg.budgetid = rb.budgetid
    JOIN transaction.budgetitem bdi          ON bdi.itemid = bdg.itemid
    LEFT JOIN transaction.budgetitem bdip    ON bdip.itemid = bdi.parentitemid
) bq ON bq.realizationid = r.realizationid
;
```

<a id="v-program-realization"></a>
### `dwh.v_program_realization` — `v_program_reports.sql:41-66`
Dipakai: [Laporan Piutang Realisasi](#realization-receivable).

```sql
-- infra/db/migrations/dwh/v_program_reports.sql:41-66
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

<a id="v-report-realization-return"></a>
### `dwh.v_report_realization_return` — `v_distribution_reports_branch.sql:121-139` (menimpa `v_distribution_reports.sql:187`)
Dipakai: [Laporan Pengembalian Realisasi](#realization-return).

```sql
-- infra/db/migrations/dwh/v_distribution_reports_branch.sql:121-139
CREATE OR REPLACE VIEW dwh.v_report_realization_return AS
SELECT
    rr.returnid                                                                AS return_id,
    CAST(rr.returndate AS DATE)                                               AS return_date,
    CAST(r.realizationamount AS FLOAT8)                                       AS realization_amount,
    CAST(rr.returnamount AS FLOAT8)                                           AS return_amount,
    rm.realmemonumber                                                          AS memo_number,
    rr.returndescription                                                       AS return_description,
    rr.inputuser                                                               AS input_user,
    r.realizationid                                                            AS realization_id,
    COALESCE(ci.costitemdescription, '')                                      AS cost_item_description,
    CAST(COALESCE(rc.costamount, 0) AS FLOAT8)                               AS cost_amount,
    COALESCE(rr.branchcode, '')                                               AS branch_code
FROM program.realizationreturn rr
JOIN program.realization r           ON r.realizationid = rr.realizationid
JOIN program.realizationmemo rm      ON rm.realmemoid = r.realmemoid
LEFT JOIN program.realizationcost rc ON rc.returnid = rr.returnid
LEFT JOIN program.costitem ci        ON ci.costitemid = rc.costitemid
;
```

<a id="v-report-realization-by-mustahiq"></a>
### `dwh.v_report_realization_by_mustahiq` — `v_distribution_reports.sql:214-262`
Dipakai: [Laporan Penyaluran Per Mustahiq](#realization-by-mustahiq).

```sql
-- infra/db/migrations/dwh/v_distribution_reports.sql:214-262
CREATE OR REPLACE VIEW dwh.v_report_realization_by_mustahiq AS
SELECT
    c.customerid                                                               AS customer_id,
    c.customername                                                             AS customer_name,
    c.addressstreet                                                            AS address_street,
    pr.productid                                                               AS product_id,
    pr.productname                                                             AS product_name,
    pgr.productgroupname                                                       AS product_group_name,
    CAST(r.realizationdate AS DATE)                                           AS realization_date,
    CAST(rd.realizationamount AS FLOAT8)                                      AS realization_amount,
    rd.detaildescription                                                       AS detail_description,
    COALESCE(fa.accountname, '')                                              AS account_name,
    COALESCE(po.proposalno, '')                                               AS proposal_no,
    CAST(COALESCE(po.proposalnominal, 0) AS FLOAT8)                          AS proposal_nominal,
    COALESCE(po.proposaldescription, '')                                      AS proposal_description,
    COALESCE(po.proposalreferenceby, '')                                      AS proposal_reference_by,
    COALESCE(bq.budget_code, '')                                              AS budget_code,
    CASE
        WHEN bq.parent_item_name IS NOT NULL
        THEN CONCAT(bq.item_name, ' - ', bq.parent_item_name)
        ELSE COALESCE(bq.item_name, '')
    END                                                                        AS budget_item_description,
    COALESCE(mp.branchcode, '')                                               AS branch_code,
    r.realizationid                                                            AS realization_id
FROM program.product pr
JOIN program.productgroup pgr        ON pgr.productgroupid = pr.productgroupid
JOIN program.mustahiqproduct mp      ON mp.productid = pr.productid
JOIN program.realization r           ON r.realizationid IN (
    SELECT rd2.realizationid FROM program.realizationdetail rd2
    WHERE rd2.mustahiqproductid = mp.mustahiqproductid
)
JOIN program.realizationdetail rd    ON rd.realizationid = r.realizationid
                                     AND rd.mustahiqproductid = mp.mustahiqproductid
JOIN program.mustahiq m              ON m.mustahiqid = mp.mustahiqid
JOIN program.customer c              ON c.customerid = m.customerid
LEFT JOIN program.proposal po        ON po.proposalid = mp.proposalid
LEFT JOIN transaction.financialaccount fa ON fa.accountno = mp.accountno
LEFT JOIN (
    SELECT
        rb.realizationid,
        bdg.budgetcode                       AS budget_code,
        bdi.budgetitemname                   AS item_name,
        bdip.budgetitemname                  AS parent_item_name
    FROM program.realizationbudget rb
    JOIN transaction.budget bdg              ON bdg.budgetid = rb.budgetid
    JOIN transaction.budgetitem bdi          ON bdi.itemid = bdg.itemid
    LEFT JOIN transaction.budgetitem bdip    ON bdip.itemid = bdi.parentitemid
) bq ON bq.realizationid = r.realizationid
;
```

<a id="v-fund-donor"></a>
### `dwh.v_fund_donor` — `v_fund_donor.sql:11-70`
Dipakai: [Data Donatur](#donor-data), lookup donatur di [Transaksi Per Donatur](#donor-transaction).

```sql
-- infra/db/migrations/dwh/v_fund_donor.sql:11-70
CREATE OR REPLACE VIEW dwh.v_fund_donor AS
SELECT
  d.donorid                                  AS donor_id,
  d.donorno                                  AS donor_no,
  d.donorname                                AS donor_name,
  d.donortype                                AS donor_type,
  CASE d.donortype WHEN 'I' THEN 'Donatur Individu'
                   WHEN 'C' THEN 'Donatur Korporat'
                   ELSE d.donortype END      AS donor_type_label,
  i.workidentitynumber                       AS work_identity_number,
  d.addressstreet                            AS address_street,
  d.addresskelurahan                         AS address_kelurahan,
  d.addresskecamatan                         AS address_kecamatan,
  d.addresscity                              AS address_city,
  d.phonenumber                              AS phone_number,
  i.mobilephone                              AS mobile_phone,
  d.fax                                      AS fax,
  i.email                                    AS email,
  jk.enum_description                        AS gender_label,
  CAST(d.joindate AS DATE)                   AS join_date,
  mr.enum_description                        AS marital_label,
  i.birthplace                               AS birth_place,
  CAST(i.birthdate AS DATE)                  AS birth_date,
  d.npwp                                     AS npwp,
  d.npwz                                     AS npwz,
  d.donorgroup                               AS donor_group_code,
  g.enum_description                         AS donor_group_label,
  d.status                                   AS status_code,
  st.enum_description                        AS status_label,
  em.enum_description                        AS is_internal_employee_label,
  wi.workareaname                            AS work_area_initial_name,
  w.workareaname                             AS work_area_name,
  i.workunit                                 AS work_unit,
  i.workbusinessarea                         AS work_business_area,
  i.workposition                             AS work_position,
  f.fworkname                                AS field_of_work_name,
  es.enum_description                        AS economic_sector_label,
  i.corporatename                            AS corporate_name,
  i.jobposition                              AS job_position,
  i.officeaddress                            AS office_address,
  i.officekelurahan                          AS office_kelurahan,
  i.officekecamatan                          AS office_kecamatan,
  i.officecity                               AS office_city,
  i.officephonenumber                        AS office_phone_number,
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

<a id="v-fund-donor-transaction"></a>
### `dwh.v_fund_donor_transaction` — `v_fund_donor_transaction.sql:13-47`
Dipakai: [Top Donatur](#top-donor), [Transaksi Per Donatur](#donor-transaction).

```sql
-- infra/db/migrations/dwh/v_fund_donor_transaction.sql:13-47
CREATE OR REPLACE VIEW dwh.v_fund_donor_transaction AS
SELECT
  a.transactionitemid                        AS transaction_item_id,
  t.transactionid                            AS transaction_id,
  t.actualdate                               AS actual_date,
  d.branchcode                               AS branch_code,
  d.donorid                                  AS donor_id,
  d.donorno                                  AS donor_no,
  d.donorname                                AS donor_name,
  d.donortype                                AS donor_type,
  d.donorgroup                               AS donor_group,
  i.workidentitynumber                       AS work_identity_number,
  t.transactioncode                          AS transaction_code,
  t.transactionno                            AS transaction_no,
  t.referenceno                              AS reference_no,
  t.description                              AS description,
  t.inputer                                  AS inputer,
  a.accountno                                AS account_no,
  fa.accountname                             AS account_name,
  ti.mutationtype                            AS mutation_type,
  ti.amount                                  AS amount,
  CAST(CASE WHEN ti.mutationtype = 'D' THEN -ti.amount ELSE ti.amount END AS NUMERIC(20,2)) AS signed_amount,
  t.authstatus                               AS authstatus,
  (d.donorid = (SELECT CAST(p.nilai_parameter AS INTEGER)
                  FROM transaction.parameterglobal p
                 WHERE p.kode_parameter = 'DEF_DONOR'
                 LIMIT 1))                   AS is_default_donor
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem ti ON ti.transactionitemid = a.transactionitemid
JOIN transaction.transaction t      ON t.transactionid = ti.transactionid
JOIN fund.donor d                   ON d.donorid = a.donorid
LEFT JOIN fund.individualdonor i    ON i.donorid = d.donorid
LEFT JOIN transaction.financialaccount fa ON fa.accountno = a.accountno
WHERE a.accounttitype = 'D'
  AND a.donorid IS NOT NULL;
```

<a id="v-fund-collection-target"></a>
### `dwh.v_fund_collection_target` — `v_fund_collection_target.sql:10-25` dan `dwh.v_fund_collection_by_product` — `v_fund_collection_by_product.sql:10-28`
Dipakai: [Target Penghimpunan](#collection-target).

```sql
-- infra/db/migrations/dwh/v_fund_collection_target.sql:10-25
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

```sql
-- infra/db/migrations/dwh/v_fund_collection_by_product.sql:10-28
CREATE OR REPLACE VIEW dwh.v_fund_collection_by_product AS
SELECT
  a.transactionitemid                        AS transaction_item_id,
  t.actualdate                               AS actual_date,
  CAST(EXTRACT(YEAR FROM t.actualdate) AS INTEGER) AS year,
  ti.branchcode                              AS branch_code,
  p.productid                                AS product_id,
  p.productname                              AS product_name,
  p.producttype                              AS product_type,
  t.marketerid                               AS marketer_id,
  ti.mutationtype                            AS mutation_type,
  CAST(CASE WHEN ti.mutationtype = 'D' THEN -ti.amount ELSE ti.amount END AS NUMERIC(20,2)) AS signed_amount,
  t.authstatus                               AS authstatus
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem ti ON ti.transactionitemid = a.transactionitemid
JOIN transaction.transaction t      ON t.transactionid = ti.transactionid
JOIN transaction.productaccount pa  ON pa.accountno = a.accountno
JOIN transaction.product p          ON p.productid = pa.productid
WHERE a.accounttitype = 'D';
```

<a id="v-hc-batch-item"></a>
### `dwh.v_hc_batch_item` — `v_hc_batch_item.sql:10-30` dan `dwh.v_hc_passed_report` — `v_hc_passed_report.sql:13-42`
Dipakai: [Upload Data Human Capital](#hc-upload), [Rekap Data Human Capital](#hc-recap).

```sql
-- infra/db/migrations/dwh/v_hc_batch_item.sql:10-30
CREATE OR REPLACE VIEW dwh.v_hc_batch_item AS
SELECT
  hbi.batchitemid                            AS batch_item_id,
  hbi.batchid                                AS batch_id,
  hb.batchperioddesc                         AS batch_period_desc,
  hb.transactiondate                         AS batch_date,
  hbi.donorid                                AS donor_id,
  d.donorno                                  AS donor_no,
  COALESCE(d.donorname, hbi.name)            AS donor_name,
  hbi.employeenumber                         AS employee_number,
  CAST(COALESCE(hbi.amountzakat, 0)     AS NUMERIC(20,2)) AS amount_zakat,
  CAST(COALESCE(hbi.amountinfaq, 0)     AS NUMERIC(20,2)) AS amount_infaq,
  CAST(COALESCE(hbi.amountanakasuh, 0)  AS NUMERIC(20,2)) AS amount_anak_asuh,
  CAST(COALESCE(hbi.amountanakyatim, 0) AS NUMERIC(20,2)) AS amount_anak_yatim,
  CAST(COALESCE(hbi.amountwakaf, 0)     AS NUMERIC(20,2)) AS amount_wakaf,
  CAST(COALESCE(hbi.amountqurban, 0)    AS NUMERIC(20,2)) AS amount_qurban,
  hbi.iscreateemployeedata                   AS is_create_employee_data,
  d.branchcode                               AS branch_code
FROM transaction.humancapitalbatchitem hbi
JOIN transaction.humancapitalbatch hb ON hb.batchid = hbi.batchid
LEFT JOIN fund.donor d                ON d.donorid = hbi.donorid;
```

```sql
-- infra/db/migrations/dwh/v_hc_passed_report.sql:13-42
CREATE OR REPLACE VIEW dwh.v_hc_passed_report AS
SELECT
  pr.reportid                                AS report_id,
  pr.batchid                                 AS batch_id,
  pr.donorid                                 AS donor_id,
  d.donorno                                  AS donor_no,
  d.donorname                                AS donor_name,
  i.workidentitynumber                       AS work_identity_number,
  CAST(COALESCE(cm.commitment_zakat, 0)      AS NUMERIC(20,2)) AS commitment_zakat,
  CAST(COALESCE(cm.commitment_infaq, 0)      AS NUMERIC(20,2)) AS commitment_infaq,
  CAST(COALESCE(cm.commitment_anak_asuh, 0)  AS NUMERIC(20,2)) AS commitment_anak_asuh,
  CAST(COALESCE(cm.commitment_anak_yatim, 0) AS NUMERIC(20,2)) AS commitment_anak_yatim,
  CAST(COALESCE(cm.commitment_wakaf, 0)      AS NUMERIC(20,2)) AS commitment_wakaf,
  CAST(COALESCE(cm.commitment_qurban, 0)     AS NUMERIC(20,2)) AS commitment_qurban,
  d.branchcode                               AS branch_code
FROM transaction.humancapitalpassedreport pr
JOIN fund.donor d ON d.donorid = pr.donorid
LEFT JOIN fund.individualdonor i ON i.donorid = pr.donorid
LEFT JOIN (
  SELECT dc.donorid,
         MAX(CASE WHEN dc.accountno = 'BANK0001' THEN dc.commitmentamount END) AS commitment_zakat,
         MAX(CASE WHEN dc.accountno = 'BANK0003' THEN dc.commitmentamount END) AS commitment_infaq,
         MAX(CASE WHEN dc.accountno = 'BANK0005' THEN dc.commitmentamount END) AS commitment_anak_asuh,
         MAX(CASE WHEN dc.accountno = 'BANK0006' THEN dc.commitmentamount END) AS commitment_anak_yatim,
         MAX(CASE WHEN dc.accountno = 'BANK0009' THEN dc.commitmentamount END) AS commitment_wakaf,
         MAX(CASE WHEN dc.accountno = 'BANK0017' THEN dc.commitmentamount END) AS commitment_qurban
    FROM fund.donorcommitment dc
   WHERE dc.accountno IN ('BANK0001','BANK0003','BANK0005','BANK0006','BANK0009','BANK0017')
   GROUP BY dc.donorid
) cm ON cm.donorid = pr.donorid;
```

<a id="v-fund-marketer"></a>
### `dwh.v_fund_marketer` — `v_fund_marketer.sql:8-18`
Dipakai: [Data ZIS Account Manager](#marketer-data).

```sql
-- infra/db/migrations/dwh/v_fund_marketer.sql:8-18
CREATE OR REPLACE VIEW dwh.v_fund_marketer AS
SELECT
  m.marketerid                               AS marketer_id,
  m.marketercode                             AS marketer_code,
  m.marketername                             AS marketer_name,
  m.marketertype                             AS marketer_type,
  m.marketeraddress                          AS marketer_address,
  CAST(m.joindate AS DATE)                   AS join_date,
  m.status                                   AS status,
  m.branchcode                               AS branch_code
FROM fund.marketer m;
```

<a id="v-fund-marketer-target"></a>
### `dwh.v_fund_marketer_target` — `v_fund_marketer_target.sql:14-42`
Dipakai: [Target ZIS Account Manager](#marketer-target).

```sql
-- infra/db/migrations/dwh/v_fund_marketer_target.sql:14-42
CREATE OR REPLACE VIEW dwh.v_fund_marketer_target AS
SELECT
  m.marketerid                               AS marketer_id,
  m.marketercode                             AS marketer_code,
  m.marketername                             AS marketer_name,
  m.marketertype                             AS marketer_type,
  m.branchcode                               AS branch_code,
  y.year                                     AS year,
  CAST(COALESCE(mt.target_amount, 0)      AS NUMERIC(20,2)) AS target_amount,
  CAST(COALESCE(rz.realization_amount, 0) AS NUMERIC(20,2)) AS realization_amount
FROM fund.marketer m
CROSS JOIN (SELECT CAST(g AS INTEGER) AS year FROM generate_series(2000, 2100) AS g) y
LEFT JOIN (
  SELECT x.marketerid, x.year, SUM(x.targetamount) AS target_amount
    FROM fund.marketertarget x
   GROUP BY x.marketerid, x.year
) mt ON mt.marketerid = m.marketerid AND mt.year = y.year
LEFT JOIN (
  SELECT t.marketerid,
         CAST(EXTRACT(YEAR FROM t.actualdate) AS INTEGER) AS year,
         SUM(CASE WHEN ti.mutationtype = 'D' THEN -ti.amount ELSE ti.amount END) AS realization_amount
    FROM transaction.transaction t
    JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
    JOIN transaction.accounttransactionitem a ON a.transactionitemid = ti.transactionitemid
   WHERE a.accounttitype = 'D'
     AND t.marketerid IS NOT NULL
     AND t.authstatus = 'T'
   GROUP BY t.marketerid, CAST(EXTRACT(YEAR FROM t.actualdate) AS INTEGER)
) rz ON rz.marketerid = m.marketerid AND rz.year = y.year;
```

<a id="v-export-hc-batch"></a>
### `dwh.v_export_penghimpunan_hc_batch` — `v_export_penghimpunan_hc_batch.sql:8-26`
Dipakai: [Export Donasi HC Batch](#hc-batch) (api-python, bukan report-api).

```sql
-- infra/db/migrations/dwh/v_export_penghimpunan_hc_batch.sql:8-26
CREATE OR REPLACE VIEW dwh.v_export_penghimpunan_hc_batch AS
SELECT
  hbi.batchid                              AS batch_id,
  hb.batchperioddesc                      AS batch_name,
  CAST(hb.transactiondate AS DATE)        AS batch_date,
  COALESCE(d.donorno, CAST(hbi.donorid AS VARCHAR))  AS donor_number,
  COALESCE(d.donorname, hbi.name)         AS donor_name,
  ''                                      AS product_code,
  ''                                      AS product_name,
  CAST(COALESCE(hbi.amountzakat, 0) + COALESCE(hbi.amountinfaq, 0) +
       COALESCE(hbi.amountanakasuh, 0) + COALESCE(hbi.amountanakyatim, 0) +
       COALESCE(hbi.amountqurban, 0) + COALESCE(hbi.amountwakaf, 0) AS NUMERIC(20,4)) AS donation_amount,
  CAST(COALESCE(hbi.smslog_time, hb.transactiondate) AS DATE) AS donation_date
FROM transaction.humancapitalbatchitem hbi
LEFT JOIN transaction.humancapitalbatch hb
  ON hbi.batchid = hb.batchid
LEFT JOIN fund.donor d
  ON hbi.donorid = d.donorid
WHERE hbi.batchid IS NOT NULL;
```

---

<a id="temuan"></a>
# Ringkasan temuan review

Status: ✅ = terverifikasi dari kode/DDL yang dibaca saat menyusun dokumen; ⚠ = perlu verifikasi ke DB (tidak ada query DB yang dijalankan).

| # | Laporan | Temuan | Status |
|---|---|---|---|
| 1 | Fundraising B2/B3/B4/B8 (`top-donor`, `donor-transaction`, `collection-target`, `marketer-target`) | Filter `authstatus='T'`; dispatcher penghimpunan menulis `'P'` dan tidak mengubahnya (lihat [finance README temuan #3](../finance/README.md#temuan)) ⇒ transaksi baru bisa tidak masuk laporan | ⚠ (kode ✅, data belum dicek) |
| 2 | `export-penghimpunan-website-new` (`date-range`) | Tanpa scope cabang, tanpa filter `authstatus`, join donor via `transaction.donorid`, join `productaccount` tanpa `accounttitype` ⇒ risiko kebocoran lintas cabang dan penggandaan nominal | ✅ (kode) / ⚠ (dampak data) |
| 3 | `export-penghimpunan-website-hc-batch` (`hc-batch`) | Tanpa scope cabang; `product_code`/`product_name` kosong literal | ✅ |
| 4 | `hc-upload` | `lookup/hc-batches` dan header batch tidak ter-scope cabang; item tanpa donor (`branch_code` NULL) hilang untuk user single-branch | ✅ |
| 5 | `realization-return` | `total`/CAP dihitung `count(DISTINCT return_id)` tetapi baris & `OFFSET` per baris datar (cost item) ⇒ paginasi/ekspor tidak konsisten | ✅ |
| 6 | `realization-receivable` | `realizationdate <= $2::date` pada kolom `timestamp` ⇒ transaksi di hari terakhir berjam ≠ 00:00 tidak masuk | ✅ (kode + tipe kolom di data dictionary) |
| 7 | `realization-non-regular`, `realization-by-mustahiq` | View masih memakai subquery `IN` berkorelasi (pola yang di Rutin sudah diperbaiki karena ~105 dtk); risiko timeout 30 dtk | ⚠ (perlu `EXPLAIN`) |
| 8 | `proposal-incoming` | `RANK()` + `data_rank=1` ⇒ baris ganda pada nominal realisasi kembar; window function atas seluruh `realizationdetail` tiap request | ⚠ |
| 9 | `realization-non-regular` | Default `amount_max = 3.000.000` (paritas legacy) menyembunyikan realisasi besar bila tidak diubah | ✅ |
| 10 | `collection-target` | Target global vs realisasi per cabang ⇒ `achievement_percent` user single-branch menyesatkan | ✅ |
| 11 | `donor-data` | PII luas (NPWP, tgl lahir, telepon, email) tanpa masking; hanya scope cabang | ✅ |
| 12 | `top-donor`, `donor-transaction` | `amount` mentah (mutasi `D` ikut positif) vs `signed_amount` di B4/B8 — metrik tidak sebanding antar laporan | ✅ (disengaja: paritas legacy) |
| 13 | Distribution (semua) | report-api percaya param `branch`; satu-satunya penjaga ada di BFF (`_resolve_branch`). Duplikasi fungsi `_resolve_branch` di tiap modul BFF (distribution, fundraising, document) alih-alih `session_ctx.resolve_branch` | ✅ |
| 14 | Semua DWH | Index pendukung (`program/001`, `transaction/014`) opsional, belum tentu ter-apply di produksi | ⚠ |
| 15 | `mustahiq-list` | Fan-out per `mustahiqproduct`; `LEFT JOIN enum_varchar` tanpa skema | ⚠ |
| 16 | Doc desain | `docs/todos/2026-06-22-laporan-penyaluran-zakat/plan.md:440` memakai path `/api/report/distribution/*`, kode memakai `/api/distribution/report/*` | ✅ |
