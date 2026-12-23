# Data Dictionary — Schema `otorisasi`

Di-generate oleh `build_datadict.py` dari DB `mziss_laz_dev` pada 2026-12-23. Field heuristik (`Domain`, `Table Type`, `PII`, `Masking`, `Seed`) wajib diverifikasi manual; `Description` / `Catatan` diambil dari `COMMENT ON` bila ada, selain itu `needs_review`. Perubahan manual di file ini akan tertimpa saat regenerasi: simpan deskripsi sebagai `COMMENT ON` di DB.

Schema baru maker-checker. Lifecycle status, sweeper, dan recovery: `docs/reference/architecture/authorization.md` dan `infra/db/migrations/otorisasi/README.md`.

## Sequences: `otorisasi`

| Nama | Schema | Owned By | Used By | Start | Last Value | Increment | Cache | Cycle | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `approval_log_id_seq` | `otorisasi` | `approval_log.id` | `approval_log.id` | 1 | 117 | 1 | 1 | NO |  |
| `submission_id_seq` | `otorisasi` | `submission.id` | `submission.id` | 1 | 135 | 1 | 1 | NO |  |

## Tables

Daftar table:

- [`otorisasi.approval_log`](#table-otorisasi-approval-log) — 7 kolom
- [`otorisasi.batch_processing`](#table-otorisasi-batch-processing) — 4 kolom
- [`otorisasi.entity_config`](#table-otorisasi-entity-config) — 5 kolom
- [`otorisasi.submission`](#table-otorisasi-submission) — 15 kolom

### Table `otorisasi.approval_log` <a id="table-otorisasi-approval-log"></a>

| Field | Value |
| --- | --- |
| Schema | `otorisasi` |
| Table | `approval_log` |
| Domain | `Authorization` |
| Table Type | `transaction` |
| Classification | `confidential` |
| Source of Truth | YES |
| Estimasi Baris | 91 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `integer` | NO | `nextval('otorisasi.approval_log_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `submission_id` | `integer` | NO |  | FK | NO | none | reference_allowed | YES | needs_review |
| 3 | `level` | `integer` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 4 | `authorizer_id` | `character varying(50)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 5 | `status` | `character varying(20)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 6 | `notes` | `text` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 7 | `logged_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `approval_log_status_check` | CHECK | `CHECK (((status)::text = ANY (ARRAY[('APPROVED'::character varying)::text, ('REJECTED'::character varying)::text])))` |
| `approval_log_submission_id_fkey` | FOREIGN KEY | `FOREIGN KEY (submission_id) REFERENCES otorisasi.submission(id) ON DELETE CASCADE` |
| `approval_log_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `idx_otorisasi_approval_log_submission` | `submission_id` | NO | btree |  |

### Table `otorisasi.batch_processing` <a id="table-otorisasi-batch-processing"></a>

| Field | Value |
| --- | --- |
| Schema | `otorisasi` |
| Table | `batch_processing` |
| Domain | `Authorization` |
| Table Type | `transaction` |
| Classification | `confidential` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `batchid` | `integer` | NO |  | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `started_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |
| 3 | `heartbeat_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |
| 4 | `error` | `character varying(500)` | YES |  |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `batch_processing_pkey` | PRIMARY KEY | `PRIMARY KEY (batchid)` |

### Table `otorisasi.entity_config` <a id="table-otorisasi-entity-config"></a>

| Field | Value |
| --- | --- |
| Schema | `otorisasi` |
| Table | `entity_config` |
| Domain | `Authorization` |
| Table Type | `transaction` |
| Classification | `confidential` |
| Source of Truth | YES |
| Estimasi Baris | 18 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `entity_type` | `character varying(50)` | NO |  | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `module` | `character varying(50)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 3 | `level_required` | `integer` | NO | `1` |  | NO | none | reference_allowed | YES | needs_review |
| 4 | `label` | `character varying(100)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 5 | `menu_key` | `character varying(100)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `entity_config_pkey` | PRIMARY KEY | `PRIMARY KEY (entity_type)` |

### Table `otorisasi.submission` <a id="table-otorisasi-submission"></a>

| Field | Value |
| --- | --- |
| Schema | `otorisasi` |
| Table | `submission` |
| Domain | `Authorization` |
| Table Type | `transaction` |
| Classification | `confidential` |
| Source of Truth | YES |
| Estimasi Baris | 107 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `integer` | NO | `nextval('otorisasi.submission_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `entity_type` | `character varying(50)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 3 | `module` | `character varying(50)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 4 | `branch_code` | `character varying(10)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 5 | `payload` | `jsonb` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 6 | `status` | `character varying(20)` | NO | `'DRAFT'::character varying` |  | NO | none | reference_allowed | YES | needs_review |
| 7 | `level_current` | `integer` | NO | `0` |  | NO | none | reference_allowed | YES | needs_review |
| 8 | `submitted_by` | `character varying(50)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 9 | `submitted_at` | `timestamp with time zone` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 10 | `result_entity_id` | `integer` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 11 | `created_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |
| 12 | `updated_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |
| 13 | `dispatch_error` | `character varying(500)` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 14 | `dispatch_started_at` | `timestamp with time zone` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 15 | `dispatched_at` | `timestamp with time zone` | YES |  |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `submission_status_check` | CHECK | `CHECK (((status)::text = ANY (ARRAY[('DRAFT'::character varying)::text, ('PENDING'::character varying)::text, ('AUTHORIZED'::character varying)::text, ('REJECTED'::character varying)::text, ('PROCESSING'::character varying)::text])))` |
| `submission_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `idx_otorisasi_submission_branch` | `branch_code` | NO | btree |  |
| `idx_otorisasi_submission_entity_type` | `entity_type` | NO | btree |  |
| `idx_otorisasi_submission_status` | `status` | NO | btree |  |
| `idx_otorisasi_submission_status_entity` | `status`, `entity_type` | NO | btree |  |
| `idx_otorisasi_submission_submitted_by` | `submitted_by` | NO | btree |  |
