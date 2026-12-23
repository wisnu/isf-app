# Data Dictionary — Schema `dwh`

Di-generate oleh `build_datadict.py` dari DB `mziss_laz_dev` pada 2026-12-23. Field heuristik (`Domain`, `Table Type`, `PII`, `Masking`, `Seed`) wajib diverifikasi manual; `Description` / `Catatan` diambil dari `COMMENT ON` bila ada, selain itu `needs_review`. Perubahan manual di file ini akan tertimpa saat regenerasi: simpan deskripsi sebagai `COMMENT ON` di DB.

Schema datamart (dibangun ETL + view laporan untuk `report-api`/dashboard). Bukan source of truth: data turunan dari `transaction`, `fund`, `program`, `personalia`.

- **dim_** = dimensi (branch, donor, fund_type)
- **dm_** / **agg_** = agregat (umumnya grain `(year, month, branch_key, fund_entity, …)`)
- **fact_** = fakta (grain bulanan)
- **etl_** = meta pipeline (run log + watermark)
- **v_*** = view laporan, sumber file `infra/db/migrations/dwh/v_*.sql`

## Sequences: `dwh`

| Nama | Schema | Owned By | Used By | Start | Last Value | Increment | Cache | Cycle | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `anggaran_realisasi_id_seq` | `dwh` | `dm_budget_realization.id` | `dm_budget_realization.id` | 1 |  | 1 | 1 | NO |  |
| `asnaf_monthly_id_seq` | `dwh` | `dm_asnaf_monthly.id` | `dm_asnaf_monthly.id` | 1 |  | 1 | 1 | NO |  |
| `dim_cabang_cabang_key_seq` | `dwh` | `dim_branch.branch_key` | `dim_branch.branch_key` | 1 | 5 | 1 | 1 | NO |  |
| `dim_donatur_donorkey_seq` | `dwh` | `dim_donor.donorkey` | `dim_donor.donorkey` | 1 |  | 1 | 1 | NO |  |
| `dist_monthly_id_seq` | `dwh` | `dm_dist_monthly.id` | `dm_dist_monthly.id` | 1 |  | 1 | 1 | NO |  |
| `donatur_monthly_id_seq` | `dwh` | `dm_donor_monthly.id` | `dm_donor_monthly.id` | 1 |  | 1 | 1 | NO |  |
| `etl_log_id_seq` | `dwh` | `etl_log.id` | `etl_log.id` | 1 |  | 1 | 1 | NO |  |
| `fact_penerimaan_monthly_id_seq` | `dwh` | `fact_fundraising_monthly.id` | `fact_fundraising_monthly.id` | 1 |  | 1 | 1 | NO |  |
| `fund_monthly_id_seq` | `dwh` | `dm_fund_monthly.id` | `dm_fund_monthly.id` | 1 |  | 1 | 1 | NO |  |
| `memo_realisasi_id_seq` | `dwh` | `dm_program_memo.id` | `dm_program_memo.id` | 1 |  | 1 | 1 | NO |  |
| `otorisasi_summary_id_seq` | `dwh` | `dm_authorization_summary.id` | `dm_authorization_summary.id` | 1 |  | 1 | 1 | NO |  |
| `saldo_rekening_id_seq` | `dwh` | `dm_account_balance.id` | `dm_account_balance.id` | 1 |  | 1 | 1 | NO |  |

## Views

| Nama | Schema | Jenis | Kolom | Catatan |
| --- | --- | --- | ---: | --- |
| `v_amil_cashin` | `dwh` | view | 12 | needs_review (definisi lihat DDL) |
| `v_amil_cashout` | `dwh` | view | 14 | needs_review (definisi lihat DDL) |
| `v_ar_account` | `dwh` | view | 5 | needs_review (definisi lihat DDL) |
| `v_aruskas_item_account` | `dwh` | view | 4 | needs_review (definisi lihat DDL) |
| `v_budget_summary` | `dwh` | view | 22 | needs_review (definisi lihat DDL) |
| `v_budget_transaction` | `dwh` | view | 28 | needs_review (definisi lihat DDL) |
| `v_cash_mutation` | `dwh` | view | 11 | needs_review (definisi lihat DDL) |
| `v_cash_summary_src` | `dwh` | view | 8 | needs_review (definisi lihat DDL) |
| `v_cashadvance_trx` | `dwh` | view | 18 | needs_review (definisi lihat DDL) |
| `v_collection` | `dwh` | view | 20 | needs_review (definisi lihat DDL) |
| `v_daily_balance` | `dwh` | view | 13 | needs_review (definisi lihat DDL) |
| `v_dashboard_ashnaf_monthly` | `dwh` | view | 6 | needs_review (definisi lihat DDL) |
| `v_dashboard_budget_yearly` | `dwh` | view | 6 | needs_review (definisi lihat DDL) |
| `v_dashboard_dist_monthly` | `dwh` | view | 4 | needs_review (definisi lihat DDL) |
| `v_dashboard_fund_monthly` | `dwh` | view | 4 | needs_review (definisi lihat DDL) |
| `v_distribution` | `dwh` | view | 22 | needs_review (definisi lihat DDL) |
| `v_export_penghimpunan_hc_batch` | `dwh` | view | 9 | needs_review (definisi lihat DDL) |
| `v_export_penghimpunan_website` | `dwh` | view | 31 | needs_review (definisi lihat DDL) |
| `v_fund_collection_by_product` | `dwh` | view | 11 | Realisasi penghimpunan per produk (accounttitype D via productaccount). signed_amount mutasi D negatif; year = tahun actualdate. |
| `v_fund_collection_target` | `dwh` | view | 7 | Target penghimpunan per periode × produk (C/Z detail), join colltarget per periode. Target global (branch_code NULL). |
| `v_fund_donor` | `dwh` | view | 42 | Master donatur (fund.donor + individualdonor + label enum). branch_code = cabang donor; is_default_donor = DEF_DONOR. Dipakai Laporan Data Donatur & lookup donatur. |
| `v_fund_donor_transaction` | `dwh` | view | 22 | Transaksi penghimpunan per donatur (accounttitype D). amount mentah; signed_amount mutasi D negatif. branch_code = cabang donor. Filter authstatus oleh report-api. |
| `v_fund_marketer` | `dwh` | view | 8 | Master marketer (ZIS Account Manager) dari fund.marketer. marketer_type E=Eksternal, I=Internal. |
| `v_fund_marketer_target` | `dwh` | view | 8 | Target & realisasi per marketer × tahun (2000..2100). Realisasi hanya authstatus T. Wajib filter year. |
| `v_ga_atk_disposal` | `dwh` | view | 13 | ATK hilang/rusak — satu baris per item (Personalia/GA ATK, portal zakat) |
| `v_ga_atk_mutation` | `dwh` | view | 11 | Mutasi ATK terpadu R/T/U/D/S per item (dasar Rekap ATK, portal zakat) |
| `v_ga_atk_receipt` | `dwh` | view | 15 | Penerimaan ATK — satu baris per item (Personalia/GA ATK, portal zakat) |
| `v_ga_atk_return` | `dwh` | view | 13 | Retur ATK — satu baris per item (Personalia/GA ATK, portal zakat) |
| `v_ga_atk_usage` | `dwh` | view | 13 | Pemakaian ATK — satu baris per item (Personalia/GA ATK, portal zakat) |
| `v_ga_fixed_asset` | `dwh` | view | 27 | Laporan Daftar Aset Tetap & Aset Kelolaan (generalaffair, portal zakat) |
| `v_general_ledger` | `dwh` | view | 15 | needs_review (definisi lihat DDL) |
| `v_general_transaction` | `dwh` | view | 14 | needs_review (definisi lihat DDL) |
| `v_hc_batch_item` | `dwh` | view | 16 | Item batch upload Human Capital dengan 6 kolom amount (zakat, infaq, anak asuh, anak yatim, wakaf, qurban). branch_code = cabang donor. |
| `v_hc_passed_report` | `dwh` | view | 13 | Donatur belum SI per batch HC + pivot komitmen (BANK0001/3/5/6/9/17) lewat satu LEFT JOIN agregat. branch_code = cabang donor. |
| `v_hr_attendance_recap` | `dwh` | view | 18 | Rekap absensi per baris (hr, portal zakat) — tanpa nominal rupiah, scope via branch_code |
| `v_hr_employee_list` | `dwh` | view | 18 | Laporan Daftar Karyawan (hr, portal zakat) — tanpa gaji/NIK/rekening |
| `v_hr_payroll_recap` | `dwh` | view | 30 | Rekap Gaji Karyawan (hr, portal zakat): 1 baris per slip terotorisasi; item M;P masuk pendapatan & potongan; tanpa NIK/rekening; filter cabang via branch_code |
| `v_hr_performance_appraisal` | `dwh` | view | 11 | Ringkasan penilaian kinerja per karyawan/periode (tanpa gaji & anotasi) — Personalia HR, portal zakat |
| `v_journal_daily` | `dwh` | view | 14 | needs_review (definisi lihat DDL) |
| `v_piutang_karyawan` | `dwh` | view | 14 | needs_review (definisi lihat DDL) |
| `v_piutang_non_karyawan` | `dwh` | view | 14 | needs_review (definisi lihat DDL) |
| `v_program_realization` | `dwh` | view | 12 | needs_review (definisi lihat DDL) |
| `v_proposal_masuk` | `dwh` | view | 25 | needs_review (definisi lihat DDL) |
| `v_realization_memo` | `dwh` | view | 9 | needs_review (definisi lihat DDL) |
| `v_realization_return` | `dwh` | view | 17 | needs_review (definisi lihat DDL) |
| `v_report_mustahiq_list` | `dwh` | view | 32 | needs_review (definisi lihat DDL) |
| `v_report_realization_by_mustahiq` | `dwh` | view | 18 | needs_review (definisi lihat DDL) |
| `v_report_realization_non_regular` | `dwh` | view | 18 | needs_review (definisi lihat DDL) |
| `v_report_realization_regular` | `dwh` | view | 15 | Laporan Program Penyaluran Rutin (programtype=R) dengan LPJ status dan anggaran |
| `v_report_realization_return` | `dwh` | view | 11 | needs_review (definisi lihat DDL) |
| `v_upz_trx` | `dwh` | view | 16 | needs_review (definisi lihat DDL) |

## Tables

Daftar table:

- [`dwh.agg_collection_daily`](#table-dwh-agg-collection-daily) — 4 kolom
- [`dwh.agg_collection_daily_meta`](#table-dwh-agg-collection-daily-meta) — 5 kolom
- [`dwh.dim_branch`](#table-dwh-dim-branch) — 11 kolom
- [`dwh.dim_donor`](#table-dwh-dim-donor) — 17 kolom
- [`dwh.dim_fund_type`](#table-dwh-dim-fund-type) — 6 kolom
- [`dwh.dm_account_balance`](#table-dwh-dm-account-balance) — 8 kolom
- [`dwh.dm_asnaf_monthly`](#table-dwh-dm-asnaf-monthly) — 9 kolom
- [`dwh.dm_authorization_summary`](#table-dwh-dm-authorization-summary) — 4 kolom
- [`dwh.dm_budget_realization`](#table-dwh-dm-budget-realization) — 9 kolom
- [`dwh.dm_dist_monthly`](#table-dwh-dm-dist-monthly) — 10 kolom
- [`dwh.dm_donor_monthly`](#table-dwh-dm-donor-monthly) — 9 kolom
- [`dwh.dm_fund_monthly`](#table-dwh-dm-fund-monthly) — 11 kolom
- [`dwh.dm_program_memo`](#table-dwh-dm-program-memo) — 9 kolom
- [`dwh.etl_log`](#table-dwh-etl-log) — 7 kolom
- [`dwh.etl_watermark`](#table-dwh-etl-watermark) — 4 kolom
- [`dwh.fact_fundraising_monthly`](#table-dwh-fact-fundraising-monthly) — 12 kolom

### Table `dwh.agg_collection_daily` <a id="table-dwh-agg-collection-daily"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `agg_collection_daily` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 2.176 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `actual_date` | `date` | NO |  | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `branch_code` | `character varying(5)` | NO |  | PK | NO | none | reference_allowed | NO | needs_review |
| 3 | `fund_entity` | `integer` | NO |  | PK | NO | none | reference_allowed | NO | needs_review |
| 4 | `amount` | `numeric(20,2)` | NO |  |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `agg_collection_daily_pkey` | PRIMARY KEY | `PRIMARY KEY (actual_date, branch_code, fund_entity)` |

### Table `dwh.agg_collection_daily_meta` <a id="table-dwh-agg-collection-daily-meta"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `agg_collection_daily_meta` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 1 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `smallint` | NO |  | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `cutoff_date` | `date` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 3 | `refreshed_at` | `timestamp with time zone` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `row_count` | `integer` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 5 | `duration_ms` | `integer` | YES |  |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `agg_collection_daily_meta_id_check` | CHECK | `CHECK ((id = 1))` |
| `agg_collection_daily_meta_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

### Table `dwh.dim_branch` <a id="table-dwh-dim-branch"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `dim_branch` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 6 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `branch_key` | `integer` | NO | `nextval('dwh.dim_cabang_cabang_key_seq'::regclass)` | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `branch_code` | `character varying(20)` | NO |  | UK | NO | none | reference_allowed | NO | needs_review |
| 3 | `branch_name` | `character varying(60)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `branch_type` | `character varying(2)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 5 | `branch_status` | `character varying(1)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 6 | `parent_branch_code` | `character varying(20)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 7 | `region_code` | `character varying(3)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 8 | `branch_level` | `smallint` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 9 | `is_active` | `character varying(1)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 10 | `input_date` | `timestamp with time zone` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 11 | `refreshed_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `dim_cabang_pkey` | PRIMARY KEY | `PRIMARY KEY (branch_key)` |
| `dim_cabang_kode_cabang_key` | UNIQUE | `UNIQUE (branch_code)` |

### Table `dwh.dim_donor` <a id="table-dwh-dim-donor"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `dim_donor` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `donorkey` | `bigint` | NO | `nextval('dwh.dim_donatur_donorkey_seq'::regclass)` | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `donorid` | `integer` | NO |  | UK | NO | none | reference_allowed | NO | needs_review |
| 3 | `donorno` | `character varying(20)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `donorname` | `character varying(200)` | YES |  |  | YES | partial | synthetic_only | NO | needs_review |
| 5 | `donortype` | `character varying(1)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 6 | `donortype_label` | `character varying(20)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 7 | `joindate` | `date` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 8 | `join_year` | `smallint` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 9 | `join_month` | `smallint` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 10 | `status` | `character varying(1)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 11 | `branchcode` | `character varying(5)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 12 | `economicsector` | `character varying(1)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 13 | `donorgroup` | `character varying(1)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 14 | `donorlevel_code` | `character varying(10)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 15 | `donorlevel_desc` | `character varying(50)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 16 | `contactperson` | `character varying(50)` | YES |  |  | YES | partial | synthetic_only | NO | needs_review |
| 17 | `refreshed_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `dim_donatur_pkey` | PRIMARY KEY | `PRIMARY KEY (donorkey)` |
| `uq_dim_donatur_donorid` | UNIQUE | `UNIQUE (donorid)` |

### Table `dwh.dim_fund_type` <a id="table-dwh-dim-fund-type"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `dim_fund_type` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 5 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `fund_entity_code` | `smallint` | NO |  | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `fund_name_id` | `character varying(40)` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 3 | `fund_name_en` | `character varying(40)` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `fund_category` | `character varying(20)` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 5 | `amil_max_pct` | `numeric(5,2)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 6 | `is_active` | `boolean` | NO | `true` |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `dim_fund_type_pkey` | PRIMARY KEY | `PRIMARY KEY (fund_entity_code)` |

### Table `dwh.dm_account_balance` <a id="table-dwh-dm-account-balance"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `dm_account_balance` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('dwh.saldo_rekening_id_seq'::regclass)` | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `accountno` | `character varying(30)` | NO |  | UK | YES | partial | synthetic_only | NO | needs_review |
| 3 | `accountname` | `character varying(50)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `cashaccounttype` | `character varying(1)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 5 | `bankname` | `character varying(100)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 6 | `balance` | `numeric(18,2)` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 7 | `refreshed_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | NO | needs_review |
| 8 | `branch_key` | `integer` | YES |  |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `saldo_rekening_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `uq_saldo_rekening_accountno` | UNIQUE | `UNIQUE (accountno)` |

### Table `dwh.dm_asnaf_monthly` <a id="table-dwh-dm-asnaf-monthly"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `dm_asnaf_monthly` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('dwh.asnaf_monthly_id_seq'::regclass)` | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `realization_year` | `smallint` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 3 | `realization_month` | `smallint` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `ashnaf_code` | `character varying(1)` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 5 | `ashnaf_name` | `character varying(50)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 6 | `count_ashnaf` | `integer` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 7 | `refreshed_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | NO | needs_review |
| 8 | `branch_key` | `integer` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 9 | `dist_amount` | `numeric(18,2)` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `asnaf_monthly_realization_month_check` | CHECK | `CHECK (((realization_month >= 1) AND (realization_month <= 12)))` |
| `asnaf_monthly_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `ix_asnaf_monthly_cabang` | `branch_key`, `realization_year`, `realization_month` | NO | btree |  |
| `uix_asnaf_monthly` | `realization_year`, `realization_month`, `ashnaf_code`, `COALESCE(branch_key, 0)` | YES | btree |  |

### Table `dwh.dm_authorization_summary` <a id="table-dwh-dm-authorization-summary"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `dm_authorization_summary` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('dwh.otorisasi_summary_id_seq'::regclass)` | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `pending_count` | `integer` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 3 | `refreshed_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `branch_key` | `integer` | YES |  |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `otorisasi_summary_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

### Table `dwh.dm_budget_realization` <a id="table-dwh-dm-budget-realization"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `dm_budget_realization` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('dwh.anggaran_realisasi_id_seq'::regclass)` | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `budget_year` | `smallint` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 3 | `ownerid` | `integer` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `ownername` | `character varying(100)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 5 | `budget_amount` | `numeric(18,2)` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 6 | `realization_amount` | `numeric(18,2)` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 7 | `pct_realization` | `numeric(6,1)` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 8 | `refreshed_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | NO | needs_review |
| 9 | `branch_key` | `integer` | YES |  |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `anggaran_realisasi_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `ix_anggaran_realisasi_cabang` | `branch_key`, `budget_year` | NO | btree |  |
| `uix_anggaran_realisasi` | `budget_year`, `ownerid`, `COALESCE(branch_key, 0)` | YES | btree |  |

### Table `dwh.dm_dist_monthly` <a id="table-dwh-dm-dist-monthly"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `dm_dist_monthly` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('dwh.dist_monthly_id_seq'::regclass)` | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `dist_year` | `smallint` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 3 | `dist_month` | `smallint` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `accountno` | `character varying(30)` | YES |  |  | YES | partial | synthetic_only | NO | needs_review |
| 5 | `accountname` | `character varying(50)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 6 | `productname` | `character varying(60)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 7 | `dist_amount` | `numeric(18,2)` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 8 | `refreshed_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | NO | needs_review |
| 9 | `branch_key` | `integer` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 10 | `fund_entity` | `smallint` | YES |  |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `dist_monthly_dist_month_check` | CHECK | `CHECK (((dist_month >= 1) AND (dist_month <= 12)))` |
| `dist_monthly_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `ix_dist_monthly_cabang` | `branch_key`, `dist_year`, `dist_month` | NO | btree |  |
| `ix_dm_dist_monthly_fund_entity` | `fund_entity`, `dist_year`, `dist_month` | NO | btree |  |
| `uix_dm_dist_monthly` | `dist_year`, `dist_month`, `COALESCE(accountno, ''::character varying)`, `COALESCE(productname, ''::character varying)`, `COALESCE(fund_entity::integer, 0)`, `COALESCE(branch_key, 0)` | YES | btree |  |

### Table `dwh.dm_donor_monthly` <a id="table-dwh-dm-donor-monthly"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `dm_donor_monthly` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('dwh.donatur_monthly_id_seq'::regclass)` | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `fund_year` | `smallint` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 3 | `fund_month` | `smallint` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `donor_active` | `integer` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 5 | `donor_individual` | `integer` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 6 | `donor_corporate` | `integer` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 7 | `donor_new` | `integer` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 8 | `refreshed_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | NO | needs_review |
| 9 | `branch_key` | `integer` | YES |  |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `donatur_monthly_fund_month_check` | CHECK | `CHECK (((fund_month >= 1) AND (fund_month <= 12)))` |
| `donatur_monthly_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `ix_donatur_monthly_cabang` | `branch_key`, `fund_year`, `fund_month` | NO | btree |  |
| `uix_donatur_monthly` | `fund_year`, `fund_month`, `COALESCE(branch_key, 0)` | YES | btree |  |

### Table `dwh.dm_fund_monthly` <a id="table-dwh-dm-fund-monthly"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `dm_fund_monthly` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('dwh.fund_monthly_id_seq'::regclass)` | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `fund_year` | `smallint` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 3 | `fund_month` | `smallint` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `accountno` | `character varying(30)` | YES |  |  | YES | partial | synthetic_only | NO | needs_review |
| 5 | `accountname` | `character varying(50)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 6 | `fund_amount` | `numeric(18,2)` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 7 | `refreshed_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | NO | needs_review |
| 8 | `branch_key` | `integer` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 9 | `productname` | `character varying(60)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 10 | `fund_entity` | `smallint` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 11 | `transaction_count` | `integer` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `fund_monthly_fund_month_check` | CHECK | `CHECK (((fund_month >= 1) AND (fund_month <= 12)))` |
| `fund_monthly_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `ix_dm_fund_monthly_fund_entity` | `fund_entity`, `fund_year`, `fund_month` | NO | btree |  |
| `ix_fund_monthly_cabang` | `branch_key`, `fund_year`, `fund_month` | NO | btree |  |
| `uix_dm_fund_monthly` | `fund_year`, `fund_month`, `accountno`, `fund_entity`, `COALESCE(branch_key, 0)` | YES | btree |  |

### Table `dwh.dm_program_memo` <a id="table-dwh-dm-program-memo"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `dm_program_memo` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('dwh.memo_realisasi_id_seq'::regclass)` | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `realmemoid` | `integer` | NO |  | UK | NO | none | reference_allowed | NO | needs_review |
| 3 | `realmemonumber` | `character varying(100)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `realmemosubject` | `character varying(100)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 5 | `realmemoamount` | `numeric(18,2)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 6 | `realizationmemotype` | `character varying(1)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 7 | `realmemodate` | `date` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 8 | `refreshed_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | NO | needs_review |
| 9 | `branch_key` | `integer` | YES |  |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `memo_realisasi_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `uq_memo_realisasi_id` | UNIQUE | `UNIQUE (realmemoid)` |

### Table `dwh.etl_log` <a id="table-dwh-etl-log"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `etl_log` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('dwh.etl_log_id_seq'::regclass)` | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `run_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | NO | needs_review |
| 3 | `table_name` | `character varying(60)` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `status` | `character varying(10)` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 5 | `rows_affected` | `integer` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 6 | `duration_ms` | `integer` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 7 | `error_message` | `text` | YES |  |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `chk_etl_log_status` | CHECK | `CHECK (((status)::text = ANY (ARRAY[('SUCCESS'::character varying)::text, ('FAILED'::character varying)::text, ('PARTIAL'::character varying)::text])))` |
| `etl_log_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `ix_etl_log_run_at` | `run_at` | NO | btree |  |
| `ix_etl_log_table` | `table_name`, `run_at` | NO | btree |  |

### Table `dwh.etl_watermark` <a id="table-dwh-etl-watermark"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `etl_watermark` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `table_name` | `character varying(60)` | NO |  | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `last_year` | `smallint` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 3 | `last_month` | `smallint` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `last_run_at` | `timestamp with time zone` | YES |  |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `etl_watermark_pkey` | PRIMARY KEY | `PRIMARY KEY (table_name)` |

### Table `dwh.fact_fundraising_monthly` <a id="table-dwh-fact-fundraising-monthly"></a>

| Field | Value |
| --- | --- |
| Schema | `dwh` |
| Table | `fact_fundraising_monthly` |
| Domain | `Reporting` |
| Table Type | `reporting` |
| Classification | `internal` |
| Source of Truth | NO |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('dwh.fact_penerimaan_monthly_id_seq'::regclass)` | PK | NO | none | reference_allowed | NO | needs_review |
| 2 | `fund_year` | `smallint` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 3 | `fund_month` | `smallint` | NO |  |  | NO | none | reference_allowed | NO | needs_review |
| 4 | `donorkey` | `bigint` | NO |  | FK | NO | none | reference_allowed | NO | needs_review |
| 5 | `channel_accountno` | `character varying(30)` | YES |  |  | YES | partial | synthetic_only | NO | needs_review |
| 6 | `channel_accountname` | `character varying(50)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 7 | `productname` | `character varying(60)` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 8 | `total_amount` | `numeric(18,2)` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 9 | `count_transaksi` | `integer` | NO | `0` |  | NO | none | reference_allowed | NO | needs_review |
| 10 | `refreshed_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | NO | needs_review |
| 11 | `branch_key` | `integer` | YES |  |  | NO | none | reference_allowed | NO | needs_review |
| 12 | `fund_entity` | `smallint` | YES |  |  | NO | none | reference_allowed | NO | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `fact_penerimaan_monthly_fund_month_check` | CHECK | `CHECK (((fund_month >= 1) AND (fund_month <= 12)))` |
| `fact_penerimaan_monthly_donorkey_fkey` | FOREIGN KEY | `FOREIGN KEY (donorkey) REFERENCES dwh.dim_donor(donorkey)` |
| `fact_penerimaan_monthly_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `ix_fact_fundraising_fund_entity` | `fund_entity`, `fund_year`, `fund_month` | NO | btree |  |
| `ix_fact_penerimaan_donorkey` | `donorkey` | NO | btree |  |
| `ix_fact_penerimaan_monthly_cabang` | `branch_key`, `fund_year`, `fund_month` | NO | btree |  |
| `uix_fact_fundraising_monthly` | `fund_year`, `fund_month`, `donorkey`, `COALESCE(channel_accountno, ''::character varying)`, `COALESCE(productname, ''::character varying)`, `COALESCE(fund_entity::integer, 0)` | YES | btree |  |
