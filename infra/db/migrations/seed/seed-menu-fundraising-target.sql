-- Seed: menu Target Penghimpunan + menu izin approver target — portal ZAKAT (isf_auth_zakat)
-- Grup FUND-009 (tag [FUND-MIGRATION])
--
-- APPLY TO: isf_auth_zakat (dev lalu prod), lalu user logout + login (menus[] snapshot sesi).
-- JANGAN apply ke isf_auth_wakaf.
--
-- 3-Way Consistency:
--   menu-keys.ts : fundraising.target.collection, fundraising.approval.target → sudah terdaftar
--   route        : fundraising.target.collection → /fundraising/targets/collection (+ /:periodId)
--                  fundraising.approval.target   → tidak ada halaman (menu izin approver saja)
--   seed SQL     : [x] FILE INI
--
-- Hak (legacy MIGRATION_ANALYSIS A1):
--   fundraising.target.collection : view ADM,PHP,SPVPHP,SPVADM ; edit (ajukan perubahan) ADM saja
--   fundraising.approval.target   : view/edit/detail SPVADM (approver; BFF _ENTITY_APPROVER_MENU)
--     view  → melihat submission collection_target di daftar/detail otorisasi
--     edit  → approve / tolak submission collection_target
-- Idempoten.

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('fundraising.target.collection', 'Target Penghimpunan', 'Penghimpunan / Kegiatan',
   '/fundraising/targets/collection', 440, 'A'),
  ('fundraising.approval.target', 'Otorisasi Target Penghimpunan', 'Penghimpunan / Otorisasi',
   NULL, 441, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  ('ADM',    'fundraising.target.collection', 'view'),
  ('PHP',    'fundraising.target.collection', 'view'),
  ('SPVPHP', 'fundraising.target.collection', 'view'),
  ('SPVADM', 'fundraising.target.collection', 'view'),
  ('ADM',    'fundraising.target.collection', 'edit'),

  ('SPVADM', 'fundraising.approval.target', 'view'),
  ('SPVADM', 'fundraising.approval.target', 'edit'),
  ('SPVADM', 'fundraising.approval.target', 'detail'),

  -- SPVADM perlu membuka halaman Otorisasi (HANYA view; edit = approver SEMUA entity finance).
  ('SPVADM', 'finance.monitoring.authorization', 'view')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Bump cache menu BFF agar profil di semua worker dimuat ulang.
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;

-- Verifikasi:
-- SELECT menu_key, label, route_path, sort_order FROM isf_auth.menu WHERE menu_key LIKE 'fundraising.%target%';
-- SELECT role_id, menu_key, string_agg(action, ',' ORDER BY action) FROM isf_auth.role_menu_permission
--  WHERE menu_key IN ('fundraising.target.collection','fundraising.approval.target') GROUP BY 1, 2 ORDER BY 2, 1;
