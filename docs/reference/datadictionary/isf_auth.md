# Data Dictionary — Schema `isf_auth`

Di-generate oleh `build_datadict.py` dari DB `isf_auth_zakat_dev` pada 2026-12-23. Field heuristik (`Domain`, `Table Type`, `PII`, `Masking`, `Seed`) wajib diverifikasi manual; `Description` / `Catatan` diambil dari `COMMENT ON` bila ada, selain itu `needs_review`. Perubahan manual di file ini akan tertimpa saat regenerasi: simpan deskripsi sebagai `COMMENT ON` di DB.

Schema auth DB (`isf_auth_zakat` / `isf_auth_wakaf`), hanya diakses `bff-api`. Struktur wakaf sama kecuali tabel yang belum dimigrasikan (lihat `../schema.md`).

## Sequences: `isf_auth`

| Nama | Schema | Owned By | Used By | Start | Last Value | Increment | Cache | Cycle | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `audit_log_id_seq` | `isf_auth` | `audit_log.id` | `audit_log.id` | 1 | 1974 | 1 | 1 | NO |  |
| `login_failure_id_seq` | `isf_auth` | `login_failure.id` | `login_failure.id` | 1 | 70 | 1 | 1 | NO |  |
| `push_subscription_id_seq` | `isf_auth` | `push_subscription.id` | `push_subscription.id` | 1 | 8 | 1 | 1 | NO |  |
| `role_menu_permission_id_seq` | `isf_auth` | `role_menu_permission.id` | `role_menu_permission.id` | 1 | 4279 | 1 | 1 | NO |  |
| `user_session_id_seq` | `isf_auth` | `user_session.id` | `user_session.id` | 1 | 182 | 1 | 1 | NO |  |
| `webauthn_credential_id_seq` | `isf_auth` | `webauthn_credential.id` | `webauthn_credential.id` | 1 | 4 | 1 | 1 | NO |  |

## Tables

Daftar table:

- [`isf_auth.audit_log`](#table-isf-auth-audit-log) — 8 kolom
- [`isf_auth.export_job`](#table-isf-auth-export-job) — 17 kolom
- [`isf_auth.login_failure`](#table-isf-auth-login-failure) — 4 kolom
- [`isf_auth.menu`](#table-isf-auth-menu) — 8 kolom
- [`isf_auth.menu_cache_version`](#table-isf-auth-menu-cache-version) — 3 kolom
- [`isf_auth.push_subscription`](#table-isf-auth-push-subscription) — 10 kolom
- [`isf_auth.push_test_rate`](#table-isf-auth-push-test-rate) — 2 kolom
- [`isf_auth.role_menu_permission`](#table-isf-auth-role-menu-permission) — 6 kolom
- [`isf_auth.tenant_memberships`](#table-isf-auth-tenant-memberships) — 3 kolom
- [`isf_auth.tenants`](#table-isf-auth-tenants) — 3 kolom
- [`isf_auth.user_credentials`](#table-isf-auth-user-credentials) — 3 kolom
- [`isf_auth.user_provider_links`](#table-isf-auth-user-provider-links) — 5 kolom
- [`isf_auth.user_session`](#table-isf-auth-user-session) — 10 kolom
- [`isf_auth.users`](#table-isf-auth-users) — 6 kolom
- [`isf_auth.webauthn_credential`](#table-isf-auth-webauthn-credential) — 10 kolom
- [`isf_auth.webauthn_user`](#table-isf-auth-webauthn-user) — 2 kolom

### Table `isf_auth.audit_log` <a id="table-isf-auth-audit-log"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `audit_log` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 1.820 |
| Description | Append-only audit log untuk event auth (login_success/failed, logout, refresh, dst). |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('isf_auth.audit_log_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `ts` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |
| 3 | `event` | `character varying(80)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 4 | `user_id` | `character varying(20)` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 5 | `tenant_id` | `character varying(40)` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 6 | `ip` | `character varying(64)` | YES |  |  | YES | partial | synthetic_only | YES | needs_review |
| 7 | `ua` | `text` | YES |  |  | YES | partial | synthetic_only | YES | needs_review |
| 8 | `payload` | `jsonb` | YES |  |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `audit_log_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `idx_audit_event_ts` | `event`, `ts` | NO | btree |  |
| `idx_audit_user_ts` | `user_id`, `ts` | NO | btree |  |

### Table `isf_auth.export_job` <a id="table-isf-auth-export-job"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `export_job` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 1 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | NO |  | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `user_id` | `character varying(20)` | NO |  | FK | NO | none | reference_allowed | YES | needs_review |
| 3 | `report` | `character varying(60)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 4 | `format` | `character varying(10)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 5 | `title` | `character varying(300)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 6 | `params` | `jsonb` | NO | `'{}'::jsonb` |  | NO | none | reference_allowed | YES | needs_review |
| 7 | `status` | `character varying(10)` | NO | `'QUEUED'::character varying` |  | NO | none | reference_allowed | YES | needs_review |
| 8 | `bytes_written` | `bigint` | NO | `0` |  | NO | none | reference_allowed | YES | needs_review |
| 9 | `file_name` | `character varying(200)` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 10 | `file_size` | `bigint` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 11 | `file_path` | `character varying(200)` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 12 | `error` | `character varying(500)` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 13 | `created_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |
| 14 | `started_at` | `timestamp with time zone` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 15 | `finished_at` | `timestamp with time zone` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 16 | `expires_at` | `timestamp with time zone` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 17 | `heartbeat_at` | `timestamp with time zone` | YES |  |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `export_job_format_check` | CHECK | `CHECK (((format)::text = ANY ((ARRAY['xlsx'::character varying, 'csv'::character varying])::text[])))` |
| `export_job_status_check` | CHECK | `CHECK (((status)::text = ANY ((ARRAY['QUEUED'::character varying, 'RUNNING'::character varying, 'DONE'::character varying, 'FAILED'::character varying, 'EXPIRED'::character varying])::text[])))` |
| `export_job_user_id_fkey` | FOREIGN KEY | `FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE` |
| `export_job_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `ix_export_job_status` | `status` | NO | btree |  |
| `ix_export_job_user_created` | `user_id`, `created_at` | NO | btree |  |

### Table `isf_auth.login_failure` <a id="table-isf-auth-login-failure"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `login_failure` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('isf_auth.login_failure_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `username` | `character varying(255)` | NO |  |  | YES | partial | synthetic_only | YES | needs_review |
| 3 | `ip` | `character varying(64)` | NO | `''::character varying` |  | YES | partial | synthetic_only | YES | needs_review |
| 4 | `failed_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `login_failure_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `idx_login_failure_key_ts` | `username`, `ip`, `failed_at` | NO | btree |  |
| `idx_login_failure_ts` | `failed_at` | NO | btree |  |

### Table `isf_auth.menu` <a id="table-isf-auth-menu"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `menu` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 187 |
| Description | Master menu webapp. Mirror dari frontend AppSidebar.vue. |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `menu_key` | `character varying(64)` | NO |  | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `label` | `character varying(120)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 3 | `group_label` | `character varying(60)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 4 | `route_path` | `character varying(200)` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 5 | `sort_order` | `integer` | NO | `0` |  | NO | none | reference_allowed | YES | needs_review |
| 6 | `status` | `character(1)` | NO | `'A'::bpchar` |  | NO | none | reference_allowed | YES | needs_review |
| 7 | `created_at` | `timestamp without time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |
| 8 | `updated_at` | `timestamp without time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `menu_pkey` | PRIMARY KEY | `PRIMARY KEY (menu_key)` |

### Table `isf_auth.menu_cache_version` <a id="table-isf-auth-menu-cache-version"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `menu_cache_version` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 1 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `smallint` | NO | `1` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `version` | `bigint` | NO | `0` |  | NO | none | reference_allowed | YES | needs_review |
| 3 | `updated_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `menu_cache_version_id_check` | CHECK | `CHECK ((id = 1))` |
| `menu_cache_version_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

### Table `isf_auth.push_subscription` <a id="table-isf-auth-push-subscription"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `push_subscription` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 1 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('isf_auth.push_subscription_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `user_id` | `character varying(20)` | NO |  | FK | NO | none | reference_allowed | YES | needs_review |
| 3 | `endpoint` | `text` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |
| 4 | `p256dh` | `text` | NO |  |  | YES | full | synthetic_only | YES | needs_review |
| 5 | `auth` | `text` | NO |  |  | YES | full | synthetic_only | YES | needs_review |
| 6 | `user_agent` | `character varying(300)` | YES |  |  | YES | partial | synthetic_only | YES | needs_review |
| 7 | `last_seen_max_id` | `bigint` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 8 | `created_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |
| 9 | `last_used_at` | `timestamp with time zone` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 10 | `session_id` | `bigint` | YES |  |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `push_subscription_user_id_fkey` | FOREIGN KEY | `FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE` |
| `push_subscription_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `push_subscription_endpoint_key` | UNIQUE | `UNIQUE (endpoint)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `ix_push_subscription_session` | `session_id` | NO | btree |  |
| `ix_push_subscription_user` | `user_id` | NO | btree |  |

### Table `isf_auth.push_test_rate` <a id="table-isf-auth-push-test-rate"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `push_test_rate` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `user_id` | `character varying(20)` | NO |  | PK, FK | NO | none | reference_allowed | YES | needs_review |
| 2 | `last_test_at` | `timestamp with time zone` | NO |  |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `push_test_rate_user_id_fkey` | FOREIGN KEY | `FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE` |
| `push_test_rate_pkey` | PRIMARY KEY | `PRIMARY KEY (user_id)` |

### Table `isf_auth.role_menu_permission` <a id="table-isf-auth-role-menu-permission"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `role_menu_permission` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 2.552 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `integer` | NO | `nextval('isf_auth.role_menu_permission_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `role_id` | `character varying(50)` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |
| 3 | `menu_key` | `character varying(100)` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |
| 4 | `action` | `character varying(20)` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |
| 5 | `updated_by` | `character varying(100)` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 6 | `updated_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `role_menu_permission_action_check` | CHECK | `CHECK (((action)::text = ANY (ARRAY[('view'::character varying)::text, ('tambah'::character varying)::text, ('edit'::character varying)::text, ('hapus'::character varying)::text, ('detail'::character varying)::text])))` |
| `role_menu_permission_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `uq_role_menu_action` | UNIQUE | `UNIQUE (role_id, menu_key, action)` |

### Table `isf_auth.tenant_memberships` <a id="table-isf-auth-tenant-memberships"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `tenant_memberships` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 87 |
| Description | Mapping user ↔ tenant + flag default. |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `user_id` | `character varying(20)` | NO |  | PK, FK | NO | none | reference_allowed | YES | needs_review |
| 2 | `tenant_id` | `character varying(40)` | NO |  | PK, FK | NO | none | reference_allowed | YES | needs_review |
| 3 | `is_default` | `boolean` | NO | `false` |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `tenant_memberships_tenant_id_fkey` | FOREIGN KEY | `FOREIGN KEY (tenant_id) REFERENCES isf_auth.tenants(id) ON DELETE CASCADE` |
| `tenant_memberships_user_id_fkey` | FOREIGN KEY | `FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE` |
| `tenant_memberships_pkey` | PRIMARY KEY | `PRIMARY KEY (user_id, tenant_id)` |

### Table `isf_auth.tenants` <a id="table-isf-auth-tenants"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `tenants` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 2 |
| Description | Daftar tenant per portal (perusahaan_a, perusahaan_b). |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `character varying(40)` | NO |  | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `name` | `character varying(120)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 3 | `created_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `tenants_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

### Table `isf_auth.user_credentials` <a id="table-isf-auth-user-credentials"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `user_credentials` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 47 |
| Description | bcrypt password hash per user (provider password). |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `user_id` | `character varying(20)` | NO |  | PK, FK | NO | none | reference_allowed | YES | needs_review |
| 2 | `password_hash` | `text` | NO |  |  | YES | full | synthetic_only | YES | needs_review |
| 3 | `updated_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `user_credentials_user_id_fkey` | FOREIGN KEY | `FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE` |
| `user_credentials_pkey` | PRIMARY KEY | `PRIMARY KEY (user_id)` |

### Table `isf_auth.user_provider_links` <a id="table-isf-auth-user-provider-links"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `user_provider_links` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | Link user ke IdP eksternal (Google sub + email). |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `user_id` | `character varying(20)` | NO |  | PK, FK | NO | none | reference_allowed | YES | needs_review |
| 2 | `provider` | `character varying(40)` | NO |  | PK, UK | NO | none | reference_allowed | YES | needs_review |
| 3 | `external_id` | `text` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |
| 4 | `email` | `character varying(255)` | YES |  |  | YES | partial | synthetic_only | YES | needs_review |
| 5 | `linked_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `user_provider_links_user_id_fkey` | FOREIGN KEY | `FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE` |
| `user_provider_links_pkey` | PRIMARY KEY | `PRIMARY KEY (user_id, provider)` |
| `user_provider_links_provider_external_id_key` | UNIQUE | `UNIQUE (provider, external_id)` |

### Table `isf_auth.user_session` <a id="table-isf-auth-user-session"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `user_session` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 4 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('isf_auth.user_session_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `token_hash` | `bytea` | NO |  | UK | YES | full | synthetic_only | YES | needs_review |
| 3 | `user_id` | `character varying(20)` | YES |  | FK | NO | none | reference_allowed | YES | needs_review |
| 4 | `data` | `jsonb` | NO | `'{}'::jsonb` |  | NO | none | reference_allowed | YES | needs_review |
| 5 | `auth_method` | `character varying(20)` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 6 | `user_agent` | `character varying(300)` | YES |  |  | YES | partial | synthetic_only | YES | needs_review |
| 7 | `ip` | `character varying(64)` | YES |  |  | YES | partial | synthetic_only | YES | needs_review |
| 8 | `created_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |
| 9 | `last_seen_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |
| 10 | `expires_at` | `timestamp with time zone` | NO |  |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `user_session_user_id_fkey` | FOREIGN KEY | `FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE` |
| `user_session_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `user_session_token_hash_key` | UNIQUE | `UNIQUE (token_hash)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `ix_user_session_expiry` | `expires_at` | NO | btree |  |
| `ix_user_session_user` | `user_id` | NO | btree |  |

### Table `isf_auth.users` <a id="table-isf-auth-users"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `users` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 86 |
| Description | Portal-level identitas. username uppercase (normalized di boundary BFF). |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `character varying(20)` | NO |  | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `username` | `character varying(120)` | NO |  | UK | YES | partial | synthetic_only | YES | needs_review |
| 3 | `display_name` | `character varying(200)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 4 | `status` | `character varying(20)` | NO | `'active'::character varying` |  | NO | none | reference_allowed | YES | needs_review |
| 5 | `created_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |
| 6 | `session_version` | `integer` | NO | `0` |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `users_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `users_username_key` | UNIQUE | `UNIQUE (username)` |

### Table `isf_auth.webauthn_credential` <a id="table-isf-auth-webauthn-credential"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `webauthn_credential` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `bigint` | NO | `nextval('isf_auth.webauthn_credential_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `user_id` | `character varying(20)` | NO |  | FK | NO | none | reference_allowed | YES | needs_review |
| 3 | `credential_id` | `bytea` | NO |  | UK | YES | full | synthetic_only | YES | needs_review |
| 4 | `public_key` | `bytea` | NO |  |  | YES | full | synthetic_only | YES | needs_review |
| 5 | `sign_count` | `bigint` | NO | `0` |  | NO | none | reference_allowed | YES | needs_review |
| 6 | `transports` | `text[]` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 7 | `rp_id` | `character varying(255)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 8 | `name` | `character varying(100)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 9 | `created_at` | `timestamp with time zone` | NO | `now()` |  | NO | none | reference_allowed | YES | needs_review |
| 10 | `last_used_at` | `timestamp with time zone` | YES |  |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `webauthn_credential_user_id_fkey` | FOREIGN KEY | `FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE` |
| `webauthn_credential_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `webauthn_credential_credential_id_key` | UNIQUE | `UNIQUE (credential_id)` |

#### Indexes

| Nama | Kolom | Unique | Method | Predicate |
| --- | --- | --- | --- | --- |
| `ix_webauthn_credential_user` | `user_id` | NO | btree |  |

### Table `isf_auth.webauthn_user` <a id="table-isf-auth-webauthn-user"></a>

| Field | Value |
| --- | --- |
| Schema | `isf_auth` |
| Table | `webauthn_user` |
| Domain | `Identity` |
| Table Type | `master` |
| Classification | `restricted` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `user_id` | `character varying(20)` | NO |  | PK, FK | NO | none | reference_allowed | YES | needs_review |
| 2 | `user_handle` | `bytea` | NO |  | UK | YES | full | synthetic_only | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `webauthn_user_user_id_fkey` | FOREIGN KEY | `FOREIGN KEY (user_id) REFERENCES isf_auth.users(id) ON DELETE CASCADE` |
| `webauthn_user_pkey` | PRIMARY KEY | `PRIMARY KEY (user_id)` |
| `webauthn_user_user_handle_key` | UNIQUE | `UNIQUE (user_handle)` |
