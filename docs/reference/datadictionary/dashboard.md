# Data Dictionary — Schema `dashboard`

Di-generate oleh `build_datadict.py` dari DB `mziss_laz_dev` pada 2026-12-23. Field heuristik (`Domain`, `Table Type`, `PII`, `Masking`, `Seed`) wajib diverifikasi manual; `Description` / `Catatan` diambil dari `COMMENT ON` bila ada, selain itu `needs_review`. Perubahan manual di file ini akan tertimpa saat regenerasi: simpan deskripsi sebagai `COMMENT ON` di DB.

## Sequences: `dashboard`

| Nama | Schema | Owned By | Used By | Start | Last Value | Increment | Cache | Cycle | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `auth_group_id_seq` | `dashboard` | `auth_group.id` | `auth_group.id` | 1 |  | 1 | 1 | NO |  |
| `auth_group_permissions_id_seq` | `dashboard` | `auth_group_permissions.id` | `auth_group_permissions.id` | 1 |  | 1 | 1 | NO |  |
| `auth_permission_id_seq` | `dashboard` | `auth_permission.id` | `auth_permission.id` | 1 |  | 1 | 1 | NO |  |
| `auth_user_groups_id_seq` | `dashboard` | `auth_user_groups.id` | `auth_user_groups.id` | 1 |  | 1 | 1 | NO |  |
| `auth_user_id_seq` | `dashboard` | `auth_user.id` | `auth_user.id` | 1 |  | 1 | 1 | NO |  |
| `auth_user_user_permissions_id_seq` | `dashboard` | `auth_user_user_permissions.id` | `auth_user_user_permissions.id` | 1 |  | 1 | 1 | NO |  |
| `django_admin_log_id_seq` | `dashboard` | `django_admin_log.id` | `django_admin_log.id` | 1 |  | 1 | 1 | NO |  |
| `django_content_type_id_seq` | `dashboard` | `django_content_type.id` | `django_content_type.id` | 1 |  | 1 | 1 | NO |  |
| `django_migrations_id_seq` | `dashboard` | `django_migrations.id` | `django_migrations.id` | 1 | 11 | 1 | 1 | NO |  |

## Views

| Nama | Schema | Jenis | Kolom | Catatan |
| --- | --- | --- | ---: | --- |
| `v_ashnaf_bymonthyear` | `dashboard` | view | 6 | needs_review (definisi lihat DDL) |
| `v_budget_bymonthyear` | `dashboard` | view | 7 | needs_review (definisi lihat DDL) |
| `v_dist_monthyear_byproduct` | `dashboard` | view | 7 | needs_review (definisi lihat DDL) |
| `v_fund_monthyear_bycash` | `dashboard` | view | 6 | needs_review (definisi lihat DDL) |

## Tables

Daftar table:

- [`dashboard.auth_group`](#table-dashboard-auth-group) — 2 kolom
- [`dashboard.auth_group_permissions`](#table-dashboard-auth-group-permissions) — 3 kolom
- [`dashboard.auth_permission`](#table-dashboard-auth-permission) — 4 kolom
- [`dashboard.auth_user`](#table-dashboard-auth-user) — 11 kolom
- [`dashboard.auth_user_groups`](#table-dashboard-auth-user-groups) — 3 kolom
- [`dashboard.auth_user_user_permissions`](#table-dashboard-auth-user-user-permissions) — 3 kolom
- [`dashboard.django_admin_log`](#table-dashboard-django-admin-log) — 8 kolom
- [`dashboard.django_content_type`](#table-dashboard-django-content-type) — 3 kolom
- [`dashboard.django_migrations`](#table-dashboard-django-migrations) — 4 kolom

### Table `dashboard.auth_group` <a id="table-dashboard-auth-group"></a>

| Field | Value |
| --- | --- |
| Schema | `dashboard` |
| Table | `auth_group` |
| Domain | `Entity` |
| Table Type | `configuration` |
| Classification | `internal` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `integer` | NO | `nextval('dashboard.auth_group_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `name` | `character varying(80)` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `auth_group_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `auth_group_name_key` | UNIQUE | `UNIQUE (name)` |

### Table `dashboard.auth_group_permissions` <a id="table-dashboard-auth-group-permissions"></a>

| Field | Value |
| --- | --- |
| Schema | `dashboard` |
| Table | `auth_group_permissions` |
| Domain | `Entity` |
| Table Type | `configuration` |
| Classification | `internal` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `integer` | NO | `nextval('dashboard.auth_group_permissions_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `group_id` | `integer` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |
| 3 | `permission_id` | `integer` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `auth_group_permissions_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `auth_group_permissions_group_id_permission_id_0cd325b0_uniq` | UNIQUE | `UNIQUE (group_id, permission_id)` |

### Table `dashboard.auth_permission` <a id="table-dashboard-auth-permission"></a>

| Field | Value |
| --- | --- |
| Schema | `dashboard` |
| Table | `auth_permission` |
| Domain | `Entity` |
| Table Type | `configuration` |
| Classification | `internal` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `integer` | NO | `nextval('dashboard.auth_permission_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `name` | `character varying(255)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 3 | `content_type_id` | `integer` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |
| 4 | `codename` | `character varying(100)` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `auth_permission_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `auth_permission_content_type_id_codename_01ab375a_uniq` | UNIQUE | `UNIQUE (content_type_id, codename)` |

### Table `dashboard.auth_user` <a id="table-dashboard-auth-user"></a>

| Field | Value |
| --- | --- |
| Schema | `dashboard` |
| Table | `auth_user` |
| Domain | `Entity` |
| Table Type | `configuration` |
| Classification | `internal` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `integer` | NO | `nextval('dashboard.auth_user_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `password` | `character varying(128)` | NO |  |  | YES | full | synthetic_only | YES | needs_review |
| 3 | `last_login` | `timestamp with time zone` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 4 | `is_superuser` | `boolean` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 5 | `username` | `character varying(30)` | NO |  | UK | YES | partial | synthetic_only | YES | needs_review |
| 6 | `first_name` | `character varying(30)` | NO |  |  | YES | partial | synthetic_only | YES | needs_review |
| 7 | `last_name` | `character varying(30)` | NO |  |  | YES | partial | synthetic_only | YES | needs_review |
| 8 | `email` | `character varying(254)` | NO |  |  | YES | partial | synthetic_only | YES | needs_review |
| 9 | `is_staff` | `boolean` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 10 | `is_active` | `boolean` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 11 | `date_joined` | `timestamp with time zone` | NO |  |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `auth_user_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `auth_user_username_key` | UNIQUE | `UNIQUE (username)` |

### Table `dashboard.auth_user_groups` <a id="table-dashboard-auth-user-groups"></a>

| Field | Value |
| --- | --- |
| Schema | `dashboard` |
| Table | `auth_user_groups` |
| Domain | `Entity` |
| Table Type | `configuration` |
| Classification | `internal` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `integer` | NO | `nextval('dashboard.auth_user_groups_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `user_id` | `integer` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |
| 3 | `group_id` | `integer` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `auth_user_groups_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `auth_user_groups_user_id_group_id_94350c0c_uniq` | UNIQUE | `UNIQUE (user_id, group_id)` |

### Table `dashboard.auth_user_user_permissions` <a id="table-dashboard-auth-user-user-permissions"></a>

| Field | Value |
| --- | --- |
| Schema | `dashboard` |
| Table | `auth_user_user_permissions` |
| Domain | `Entity` |
| Table Type | `configuration` |
| Classification | `internal` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `integer` | NO | `nextval('dashboard.auth_user_user_permissions_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `user_id` | `integer` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |
| 3 | `permission_id` | `integer` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `auth_user_user_permissions_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `auth_user_user_permissions_user_id_permission_id_14a6b632_uniq` | UNIQUE | `UNIQUE (user_id, permission_id)` |

### Table `dashboard.django_admin_log` <a id="table-dashboard-django-admin-log"></a>

| Field | Value |
| --- | --- |
| Schema | `dashboard` |
| Table | `django_admin_log` |
| Domain | `Entity` |
| Table Type | `configuration` |
| Classification | `internal` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `integer` | NO | `nextval('dashboard.django_admin_log_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `action_time` | `timestamp with time zone` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 3 | `object_id` | `text` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 4 | `object_repr` | `character varying(200)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 5 | `action_flag` | `smallint` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 6 | `change_message` | `text` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 7 | `content_type_id` | `integer` | YES |  |  | NO | none | reference_allowed | YES | needs_review |
| 8 | `user_id` | `integer` | NO |  |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `django_admin_log_action_flag_check` | CHECK | `CHECK ((action_flag >= 0))` |
| `django_admin_log_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |

### Table `dashboard.django_content_type` <a id="table-dashboard-django-content-type"></a>

| Field | Value |
| --- | --- |
| Schema | `dashboard` |
| Table | `django_content_type` |
| Domain | `Entity` |
| Table Type | `configuration` |
| Classification | `internal` |
| Source of Truth | YES |
| Estimasi Baris | 0 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `integer` | NO | `nextval('dashboard.django_content_type_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `app_label` | `character varying(100)` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |
| 3 | `model` | `character varying(100)` | NO |  | UK | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `django_content_type_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
| `django_content_type_app_label_model_76bd3d3b_uniq` | UNIQUE | `UNIQUE (app_label, model)` |

### Table `dashboard.django_migrations` <a id="table-dashboard-django-migrations"></a>

| Field | Value |
| --- | --- |
| Schema | `dashboard` |
| Table | `django_migrations` |
| Domain | `Entity` |
| Table Type | `configuration` |
| Classification | `internal` |
| Source of Truth | YES |
| Estimasi Baris | 11 |
| Description | needs_review |

| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `integer` | NO | `nextval('dashboard.django_migrations_id_seq'::regclass)` | PK | NO | none | reference_allowed | YES | needs_review |
| 2 | `app` | `character varying(255)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 3 | `name` | `character varying(255)` | NO |  |  | NO | none | reference_allowed | YES | needs_review |
| 4 | `applied` | `timestamp with time zone` | NO |  |  | NO | none | reference_allowed | YES | needs_review |

#### Constraints

| Nama | Tipe | Definisi |
| --- | --- | --- |
| `django_migrations_pkey` | PRIMARY KEY | `PRIMARY KEY (id)` |
