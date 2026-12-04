-- Seed: Data ZIS Account Manager Internal & Independen (grup 008 — FUND-MIGRATION)
-- Portal: Zakat (isf_auth_zakat) — JANGAN diterapkan ke isf_auth_wakaf.
-- Domain: Fundraising / Penghimpunan
-- Date: 2026-12-04  (tag [FUND-MIGRATION])
-- Spec: docs/todos/2026-12-04-008-fund-zis-account-manager/specs.md §7-§8 (K1 kode role legacy, K3, K6)
-- Terapkan: psql -U transaction -d isf_auth_zakat -f seed-menu-zis-account-manager.sql
-- Efektif setelah user logout + login (menus[] snapshot saat login).
--
-- 3-Way Consistency Check:
--   menu-keys.ts: fundraising.account-manager.internal, fundraising.account-manager.external → TAMBAHKAN
--   routes.ts:    /fundraising/account-managers/internal, /fundraising/account-managers/external
--                 → TAMBAHKAN (meta.menu_key)
--   seed SQL:     [x] FILE INI
--   BFF _ENTITY_MENU: zisam_internal / zisam_external → menu key di atas
--
-- RBAC (maker-checker, least-privilege):
--   ADM, PHP : view, detail, tambah, edit (maker; `edit` juga dipakai aksi Aktif/Nonaktif)
--   SPVPHP   : view, detail SAJA (read-only). Keputusan approve/tolak lewat menu izin
--              fundraising.approval.master (aksi edit) yang SUDAH ada dari seed-menu-fund-otorisasi.sql.
--              File ini TIDAK membuat/mengubah menu approval dan TIDAK menyentuh
--              finance.monitoring.authorization.
--   SPVACC/SPVKEU/SPVGA: tidak diberi apa pun.
--   Tidak ada aksi `hapus` (hanya aktif/nonaktif).
--
-- sort_order 430 & 431 (410-416, 420-421 sudah dipakai seed fundraising lain). Idempoten.

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('fundraising.account-manager.internal', 'Data ZIS Account Manager Internal',
   'Penghimpunan / ZIS Account Manager', '/fundraising/account-managers/internal', 430, 'A'),
  ('fundraising.account-manager.external', 'Data ZIS Account Manager Independen',
   'Penghimpunan / ZIS Account Manager', '/fundraising/account-managers/external', 431, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  ('ADM',    'fundraising.account-manager.internal', 'view'),
  ('ADM',    'fundraising.account-manager.internal', 'detail'),
  ('ADM',    'fundraising.account-manager.internal', 'tambah'),
  ('ADM',    'fundraising.account-manager.internal', 'edit'),
  ('PHP',    'fundraising.account-manager.internal', 'view'),
  ('PHP',    'fundraising.account-manager.internal', 'detail'),
  ('PHP',    'fundraising.account-manager.internal', 'tambah'),
  ('PHP',    'fundraising.account-manager.internal', 'edit'),
  ('SPVPHP', 'fundraising.account-manager.internal', 'view'),
  ('SPVPHP', 'fundraising.account-manager.internal', 'detail'),

  ('ADM',    'fundraising.account-manager.external', 'view'),
  ('ADM',    'fundraising.account-manager.external', 'detail'),
  ('ADM',    'fundraising.account-manager.external', 'tambah'),
  ('ADM',    'fundraising.account-manager.external', 'edit'),
  ('PHP',    'fundraising.account-manager.external', 'view'),
  ('PHP',    'fundraising.account-manager.external', 'detail'),
  ('PHP',    'fundraising.account-manager.external', 'tambah'),
  ('PHP',    'fundraising.account-manager.external', 'edit'),
  ('SPVPHP', 'fundraising.account-manager.external', 'view'),
  ('SPVPHP', 'fundraising.account-manager.external', 'detail')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Bump cache menu BFF agar profil di semua worker dimuat ulang.
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;

-- Verifikasi (SELECT saja):
-- SELECT menu_key, label, group_label, route_path, sort_order, status FROM isf_auth.menu
--  WHERE menu_key LIKE 'fundraising.account-manager.%' ORDER BY sort_order;
-- SELECT role_id, menu_key, string_agg(action, ',' ORDER BY action) FROM isf_auth.role_menu_permission
--  WHERE menu_key LIKE 'fundraising.account-manager.%' GROUP BY 1, 2 ORDER BY 2, 1;
-- Harapan: ADM/PHP = detail,edit,tambah,view ; SPVPHP = detail,view ; tidak ada role lain.
-- SELECT sort_order, count(*) FROM isf_auth.menu WHERE sort_order IN (430,431) GROUP BY 1;  -- masing-masing 1
