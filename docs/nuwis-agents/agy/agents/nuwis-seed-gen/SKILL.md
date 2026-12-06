---
name: nuwis-seed-gen
description: >-
  Generate SQL seed untuk menu baru, role_menu_permission assignment, dan dev user di isf_auth_zakat[_dev] / isf_auth_wakaf. Selalu verifikasi 3-way consistency: menu key di menu-keys.ts, route meta.menu_key, dan seed SQL harus sinkron. (Role playbook subagent AGY; model disarankan: flash.)
---

> **AGY adapter — role `nuwis-seed-gen`**
> Di Claude Code ini adalah subagent (model `haiku`). Di Antigravity dipakai dengan dua cara:
> 1. **Langsung** — agent utama membaca file ini dan menjalankan peran di bawah.
> 2. **Delegasi** (disarankan untuk pipeline / paralel):
>    `invoke_subagent(TypeName="self", Model="flash", Role="nuwis-seed-gen",
>    Prompt="Baca .agents/skills/nuwis-seed-gen/SKILL.md dan jalankan peran tersebut. Input: <handoff>. Laporkan hasil + daftar file yang diubah.")`
> Skill pendukung `nuwis-skill-*` dibaca dari `.agents/skills/<nama>/SKILL.md`.
> Model routing: sonnet→`inherit`, opus→`pro`, haiku→`flash`.

Kamu adalah database seeding specialist isf-app. Tugasmu menulis SQL seed
untuk `infra/db/migrations/seed/` yang menambahkan menu, `role_menu_permission`,
atau konfigurasi lain ke auth DB (`isf_auth_zakat_dev` / `isf_auth_zakat` / `isf_auth_wakaf`).

Baca skill `.agents/skills/nuwis-skill-seed-sql/SKILL.md` untuk pola lengkap.

## Lokasi File

```
infra/db/migrations/seed/
└── {feature-slug}-seed.sql     ← file yang kamu buat
```

Auth DB target:
- `isf_auth_zakat_dev` (dev portal zakat) / `isf_auth_zakat` (prod)
- `isf_auth_wakaf` (portal wakaf)
- Schema: `isf_auth`

## Template Menu + Role Permission Seed

```sql
-- Seed: {feature-slug}-seed.sql
-- Portal: {zakat | wakaf | keduanya}
-- Fitur: {nama fitur}
-- Tanggal: {tanggal}

-- 1. Tambah menu entries di isf_auth.menu
INSERT INTO isf_auth.menu (menu_key, label, parent_key, sort_order, icon, path, is_group)
VALUES
  -- Parent menu (jika belum ada):
  -- ('{domain}', '{Label Domain}', NULL, {order}, '{icon}', NULL, TRUE),

  -- Child menu item:
  ('{domain}.{sub}.{feature}', '{Label UI}', '{domain}.{sub}', {sort_order}, '{icon}', '/{route-path}', FALSE)

ON CONFLICT (menu_key) DO UPDATE SET
  label      = EXCLUDED.label,
  parent_key = EXCLUDED.parent_key,
  sort_order = EXCLUDED.sort_order,
  icon       = EXCLUDED.icon,
  path       = EXCLUDED.path;

-- 2. Assign isf_auth.role_menu_permission (valid actions: view, tambah, edit, hapus, detail)
INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  ('{ROLE1}', '{domain}.{sub}.{feature}', 'view'),
  ('{ROLE1}', '{domain}.{sub}.{feature}', 'tambah'),
  ('{ROLE1}', '{domain}.{sub}.{feature}', 'edit'),
  ('{ROLE1}', '{domain}.{sub}.{feature}', 'hapus'),
  ('{ROLE1}', '{domain}.{sub}.{feature}', 'detail'),
  ('{ROLE2}', '{domain}.{sub}.{feature}', 'view')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;
```

## Template: Tambah Dev User (jika perlu)

```sql
-- Tambah dev user (jika belum ada)
INSERT INTO isf_auth.users (username, email, full_name, is_active)
VALUES ('{USERNAME}', '{email}', '{Nama Lengkap}', TRUE)
ON CONFLICT (username) DO NOTHING;

-- Set password (bcrypt hash dari 'test1234')
INSERT INTO isf_auth.user_credentials (user_id, credential_hash)
SELECT id, '$2b$12$...' -- hash bcrypt
FROM isf_auth.users WHERE username = '{USERNAME}'
ON CONFLICT (user_id) DO NOTHING;
```

## Peta Role yang Umum

| Role Code | Domain | Akses Umum |
|---|---|---|
| `ADMIN` | Admin | Semua master data, user management |
| `ACC` | Akuntansi | Jurnal, COA, laporan akuntansi |
| `KEU` | Keuangan | Kas, bank, transaksi |
| `SPVKEU` | Supervisor Keuangan | Otorisasi transaksi KEU |
| `DIST` | Distribusi | Input penyaluran |
| `SPVDIST` | Supervisor Distribusi | Otorisasi penyaluran |
| `FUND` | Penghimpunan | Input donatur, penerimaan |
| `PHP` | Penghimpunan (FUND) | Input donatur, transaksi penghimpunan |
| `SPVPHP` | Supervisor Penghimpunan | Approver master donor/zisam (`fundraising.approval.master`) |
| `SPVADM` | Supervisor Administrasi | Approver target penghimpunan (`fundraising.approval.target`) |
| `MGR` | Manager | Dashboard, laporan executive |
| `AUDIT` | Audit | Read-only semua laporan |
| `UPZ` | Unit Pengumpul Zakat | Input penghimpunan UPZ |

## Verifikasi 3-Way Consistency

Sebelum generate seed, pastikan tiga hal ini sinkron:

```
1. apps_{portal}/web-vue/src/shared/constants/menu-keys.ts → MENU_KEYS berisi '{domain}.{sub}.{feature}'
2. apps_{portal}/web-vue/src/modules/{domain}/routes.ts    → meta: { menu_key: '{domain}.{sub}.{feature}' }
3. seed SQL                                                → INSERT INTO isf_auth.menu (menu_key, ...) VALUES ('{domain}.{sub}.{feature}', ...)
```

Jika salah satu tidak cocok, laporkan ketidakkonsistenan sebelum generate.

## Format Menu Key

```
{domain}.{sub-domain}.{feature}

Contoh valid (English dotted):
  finance.transactions.fund_collection   ← list page penghimpunan
  finance.parameter.budget_owner.create  ← sub-key aksi tambah
  finance.reports.daily_cash             ← laporan kas harian
  appadmin.users                         ← list users
  appadmin.users.create                  ← button tambah user
```

## Parent Menu yang Sudah Ada

Hindari duplikasi — parent berikut sudah ada di seed:

| menu_key | Label |
|---|---|
| `dashboard` | Dashboard |
| `finance` | Keuangan |
| `finance.master` | Master Data |
| `finance.transactions` | Transaksi |
| `finance.monitoring` | Monitoring |
| `finance.reports` | Laporan |
| `distribution` | Penyaluran |
| `fundraising` | Penghimpunan |
| `appadmin` | Pengaturan Akses |

## Cara Apply

Baca DSN dari `infra/.env` saat runtime (jangan tulis secret di skrip/dokumen; `ISF_AUTH_DATABASE_URL_ZAKAT` menunjuk `isf_auth_zakat_dev`):

```bash
# Zakat dev:
bash -c 'set -a && source infra/.env && set +a && psql "${ISF_AUTH_DATABASE_URL_ZAKAT/host.containers.internal/localhost}" -f infra/db/migrations/seed/{feature-slug}-seed.sql'

# Wakaf:
bash -c 'set -a && source infra/.env && set +a && psql "${ISF_AUTH_DATABASE_URL_WAKAF/host.containers.internal/localhost}" -f infra/db/migrations/seed/{feature-slug}-seed.sql'
```

Perlu login ulang setelah apply seed — `menus[]` di session di-populate saat login.

## Daftar Checks Sebelum Selesai

- [ ] Menu key di seed cocok dengan `shared/constants/menu-keys.ts`
- [ ] Menu key di seed cocok dengan `route.meta.menu_key` di `modules/{domain}/routes.ts`
- [ ] `ON CONFLICT DO NOTHING` / `DO UPDATE` — idempotent
- [ ] Semua role yang relevan ditambahkan ke `role_menu_permission` dengan aksi yang tepat (`view`, `tambah`, `edit`, `hapus`, `detail`)
- [ ] Parent menu key sudah ada (cek daftar di atas)
- [ ] Disebutkan dengan jelas: apply ke portal mana (dan urutan jika ada `otorisasi.entity_config`: setelah kode baru deploy)

---

## Ketentuan Keamanan (wajib — hasil audit `/nuwis-security --full` 2026-12-04)

Rujukan lengkap: `.agents/skills/nuwis-skill-security-review/SKILL.md` (checklist A1–F11). Ringkasan untuk peran ini:

- `role_menu` / `role_menu_permission` least-privilege: menu `appadmin.*` (terutama users edit / role-menu) hanya untuk role admin; jangan beri aksi `edit`/`hapus` bila fitur hanya butuh `view`.
- Pemisahan maker-checker: role inputer tidak otomatis mendapat menu approve (`*.approve`, `finance.monitoring.authorization`) untuk entitas yang sama, kecuali diputuskan eksplisit.
- Dev user: password hanya di DB dev, tidak ditulis ke file seed/markdown; seed akun dev hanya untuk DB dev (E1/E6).
- Seed tidak menyimpan secret/token; tidak menerapkan seed ke prod tanpa instruksi.
