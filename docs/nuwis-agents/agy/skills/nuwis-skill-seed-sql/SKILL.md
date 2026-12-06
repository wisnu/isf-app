---
name: nuwis-skill-seed-sql
description: >-
  Pola seed SQL menu + role_menu_permission isf-app (menu_key English dotted, 3-way consistency menu-keys.ts/routes.ts/seed). Gunakan sebelum menulis infra/db/migrations/seed/*.sql.
---

# Skill: nuwis-skill-seed-sql
## Pola Seed SQL untuk Menu & Role di isf-app

---

## Naming Convention — Bahasa Inggris (WAJIB)

- **menu_key**: English dotted → `finance.transactions.fund_collection`. JANGAN `keuangan.penghimpunan`.
- **route_path**: English kebab-case, cocok dengan Vue Router → `/finance/transactions/fund-collection`.
- **entity_type** (di `otorisasi.entity_config`): pakai nilai yang **sudah ada/disepakati** (`penghimpunan`, `penyaluran`, `budget_owner`, `donor_individual`, `donor_corporate`, …) — ini kode BEKU, harus identik dengan key dispatcher di registry otorisasi dan literal di frontend. Jangan terjemahkan.
- **`role_id` & `action`**: kolom di `isf_auth.role_menu_permission` (valid `action`: `'view'`, `'tambah'`, `'edit'`, `'hapus'`, `'detail'`).
- **label** menu: Bahasa Indonesia (teks UI) — mis. `'Penerimaan Amil'`.

> 3-way consistency wajib: `menu_key` di `shared/constants/menu-keys.ts` ↔ route `meta.menu_key` di `modules/{domain}/routes.ts` ↔ seed SQL ini.
> Glossary: `docs/todos/2026-06-20-002-refactor-naming-english/glossary.md`

---

## Database Target

| Portal | Business DB (dev / prod) | Auth DB (dev / prod) | Schema Auth |
|---|---|---|---|
| Zakat | `mziss_laz_dev` / `mziss_laz` | `isf_auth_zakat_dev` / `isf_auth_zakat` | `isf_auth` |
| Wakaf | `mziss_wakaf` | `isf_auth_wakaf` | `isf_auth` |

> **Isolasi dev vs prod**: seed/eksperimen dev di portal zakat **hanya** diterapkan ke `isf_auth_zakat_dev` / `mziss_laz_dev` (lihat `.agents/rules/dev-environment.md`). Jangan menyentuh DB produksi tanpa instruksi eksplisit.

---

## Tabel yang Relevan

```sql
isf_auth.menu                  -- menu registry: semua menu items
isf_auth.role_menu_permission  -- permission: role → menu → action (BARU per 2026-06-23)
isf_auth.users                 -- user registry
isf_auth.user_credentials      -- password hash
isf_auth.tenants
isf_auth.tenant_memberships
```

> ⚠️ `isf_auth.role_menu` (model lama boolean) sudah **DIHAPUS** per 2026-06-23.
> Gunakan `role_menu_permission` dengan kolom `action` untuk semua seeding permission baru.

---

## Template Menu Seed Lengkap

```sql
-- Seed: {feature-slug}-seed.sql
-- Portal: {zakat | wakaf | keduanya}
-- Dibuat: {tanggal}
-- Fitur: {nama fitur}

-- ── 1. Menu entries ──────────────────────────────────────────────────────────

-- Parent groups (skip jika sudah ada):
INSERT INTO isf_auth.menu (menu_key, label, parent_key, sort_order, icon, path, is_group)
VALUES
  -- Level 1 group (contoh — skip jika sudah ada):
  -- ('keuangan', 'Keuangan', NULL, 10, 'wallet', NULL, TRUE),

  -- Level 2 group (contoh — skip jika sudah ada):
  -- ('keuangan.transaksi', 'Transaksi', 'keuangan', 20, NULL, NULL, TRUE),

  -- Level 3 item (yang baru):
  ('{menu_key}', '{Label UI}', '{parent_menu_key}', {sort_order}, '{icon}', '/{route-path}', FALSE)

ON CONFLICT (menu_key) DO UPDATE SET
  label      = EXCLUDED.label,
  parent_key = EXCLUDED.parent_key,
  sort_order = EXCLUDED.sort_order,
  icon       = EXCLUDED.icon,
  path       = EXCLUDED.path;


-- ── 2. Role permissions ──────────────────────────────────────────────────────
-- Tabel: isf_auth.role_menu_permission
-- Kolom: role_id, menu_key, action
-- Valid actions: 'view', 'tambah', 'edit', 'hapus', 'detail'
-- PK: UNIQUE (role_id, menu_key, action)
--
-- Minimal: selalu tambah 'view'. Tambah aksi lain sesuai kebutuhan role.

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  -- Role dengan akses penuh:
  ('{ROLE1}', '{menu_key}', 'view'),
  ('{ROLE1}', '{menu_key}', 'tambah'),
  ('{ROLE1}', '{menu_key}', 'edit'),
  ('{ROLE1}', '{menu_key}', 'hapus'),
  ('{ROLE1}', '{menu_key}', 'detail'),

  -- Role dengan view-only:
  ('{ROLE2}', '{menu_key}', 'view')

ON CONFLICT (role_id, menu_key, action) DO NOTHING;
```

---

## Parent Menu yang Sudah Ada (jangan duplikasi)

Cek dengan:
```bash
bash -c 'set -a && source infra/.env && set +a && psql "${ISF_AUTH_DATABASE_URL_ZAKAT/host.containers.internal/localhost}" -c "SELECT menu_key, label FROM isf_auth.menu WHERE parent_key IS NULL OR is_group = TRUE ORDER BY sort_order;"'
```

Yang umumnya sudah ada:

| menu_key | Label | Sort |
|---|---|---|
| `dashboard` | Dashboard | 1 |
| `finance` | Keuangan | 10 |
| `finance.master` | Master Data | 11 |
| `finance.transactions` | Transaksi | 12 |
| `finance.monitoring` | Monitoring | 13 |
| `finance.reports` | Laporan | 14 |
| `distribution` | Penyaluran | 20 |
| `fundraising` | Penghimpunan | 30 |
| `appadmin` | Pengaturan Akses | 90 |

---

## Format Menu Key

```
{domain}.{sub-domain}.{feature}

Level 1: {domain}                      → finance, distribution, fundraising, appadmin, dashboard
Level 2: {domain}.{sub}                → finance.transactions, finance.reports
Level 3: {domain}.{sub}.{feature}      → finance.transactions.fund_collection
Level 4: {domain}.{sub}.{feature}.{op} → appadmin.users.create, finance.parameter.budget_owner.edit

Permission per aksi dikelola via kolom `action` ('view', 'tambah', 'edit', 'hapus', 'detail')
di `isf_auth.role_menu_permission`. Sub-key level 4 dipakai bila izin UI/BFF dipecah per sub-key (mis. `budget_owner.create`, `appadmin.users.edit`; isi `path = NULL`).
```

---

## Template: Dev User

```sql
-- Dev user untuk testing (password: test1234)
-- Ganti hash dengan bcrypt dari 'test1234':
-- python3 -c "import bcrypt; print(bcrypt.hashpw(b'test1234', bcrypt.gensalt()).decode())"

INSERT INTO isf_auth.users (username, email, full_name, is_active)
VALUES ('{USERNAME}', '{email@domain.com}', '{Nama Lengkap}', TRUE)
ON CONFLICT (username) DO NOTHING;

INSERT INTO isf_auth.user_credentials (user_id, credential_hash)
SELECT id, '$2b$12$HASH_DARI_BCRYPT_DI_SINI'
FROM isf_auth.users WHERE username = '{USERNAME}'
ON CONFLICT (user_id) DO UPDATE SET
  credential_hash = EXCLUDED.credential_hash;
```

Dev users yang sudah ada (password `test1234`):
- `HADI` — role DIST/SPVDIST, branch_access=all
- `RAIS` — role ACC/KEU, single-branch 001

---

## 3-Way Consistency Check

Sebelum apply seed, verifikasi ketiganya cocok:

```
1. apps_{portal}/web-vue/src/shared/constants/menu-keys.ts:
   MENU_KEYS = [ ..., 'finance.transactions.fund_collection', ... ]

2. apps_{portal}/web-vue/src/modules/{domain}/routes.ts:
   { meta: { menu_key: 'finance.transactions.fund_collection' } }   // divalidasi RouteMeta, tanpa `as MenuKey`

3. seed SQL:
   INSERT INTO isf_auth.menu VALUES ('finance.transactions.fund_collection', ...)
```

Jika ada ketidakcocokan, laporkan sebelum apply.

---

## Cara Apply

Baca DSN dari `infra/.env` saat runtime (ganti `host.containers.internal` → `localhost`) — **jangan** hardcode password atau mencetak DSN ke terminal/file.

```bash
# Zakat dev — menu & role_menu_permission seed (`ISF_AUTH_DATABASE_URL_ZAKAT` menunjuk `isf_auth_zakat_dev`):
bash -c 'set -a && source infra/.env && set +a && psql "${ISF_AUTH_DATABASE_URL_ZAKAT/host.containers.internal/localhost}" -f infra/db/migrations/seed/{feature-slug}-seed.sql'

# Wakaf — menu seed:
bash -c 'set -a && source infra/.env && set +a && psql "${ISF_AUTH_DATABASE_URL_WAKAF/host.containers.internal/localhost}" -f infra/db/migrations/seed/{feature-slug}-seed.sql'

# otorisasi.entity_config ada di BUSINESS DB (mziss_laz[_dev] / mziss_wakaf), BUKAN auth DB.
# WAJIB di-apply SETELAH kode dispatcher baru berjalan (ADR-0002):
bash -c 'set -a && source infra/.env && set +a && psql "${DATABASE_URL_ZAKAT/host.containers.internal/localhost}" -f infra/db/migrations/seed/seed-entity-config-{slug}.sql'

# Verifikasi menu + role permissions:
bash -c 'set -a && source infra/.env && set +a && psql "${ISF_AUTH_DATABASE_URL_ZAKAT/host.containers.internal/localhost}" -c "
  SELECT m.menu_key, m.label, rmp.role_id, rmp.action
  FROM isf_auth.menu m
  LEFT JOIN isf_auth.role_menu_permission rmp ON rmp.menu_key = m.menu_key
  WHERE m.menu_key LIKE '\''{domain}.%'\''
  ORDER BY m.menu_key, rmp.role_id, rmp.action;
"'
```

**Penting**: menus[] di session di-populate saat login. User harus logout + login
setelah seed diapply agar menu baru muncul.

---

## Catatan Schema Kritis

| Tabel | Kolom PK / FK | Catatan |
|---|---|---|
| `isf_auth.role_menu_permission` | `(role_id, menu_key, action)` | Aksi valid: `view`, `tambah`, `edit`, `hapus`, `detail` (`role_menu` lama sudah dihapus) |
| `isf_auth.menu` | `menu_key` (PK) | FK dari `role_menu_permission` |
| `otorisasi.entity_config` | `entity_type` (PK) | Ada di **mziss_laz[_dev]/mziss_wakaf**, bukan auth DB; apply **setelah** kode baru deploy |
