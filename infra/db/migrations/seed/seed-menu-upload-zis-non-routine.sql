-- Seed: Upload ZIS Non Rutin
-- Target DB: isf_auth_zakat_dev (dev). JANGAN apply ke isf_auth_zakat (produksi) tanpa instruksi eksplisit.
-- Portal: Zakat
-- Fitur: Upload ZIS Non Rutin (mutasi rekening koran mentah satu bank; batchuploadtype='B', SDULBA)
-- Tanggal: 2026-12-18
-- Idempoten: ON CONFLICT. Setelah apply: logout + login ulang (menus[] di-snapshot saat login).

-- 3-Way Consistency Check:
--   menu-keys.ts: finance.upload.zis_non_routine, finance.upload.zis_non_routine_list
--   routes.ts:    /finance/upload/zis-non-routine, /finance/upload/zis-non-routine/list, /finance/upload/zis-non-routine/:id
--   menu.ts:      Upload -> Upload ZIS Non Rutin, Daftar Upload ZIS Non Rutin
--   seed SQL:     [x] FILE INI
-- sort_order 196/197 (194/195 = Multi Bank; terverifikasi bebas di dev).

BEGIN;

-- 1. Menu entry: Upload ZIS Non Rutin
INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES (
  'finance.upload.zis_non_routine',
  'Upload ZIS Non Rutin',
  'Keuangan',
  '/finance/upload/zis-non-routine',
  196,
  'A'
)
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

-- 2. Menu entry: Daftar Upload ZIS Non Rutin
INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES (
  'finance.upload.zis_non_routine_list',
  'Daftar Upload ZIS Non Rutin',
  'Keuangan',
  '/finance/upload/zis-non-routine/list',
  197,
  'A'
)
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

-- 3. Role permissions: finance.upload.zis_non_routine (ACC, KEU, ADM)
INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by)
VALUES
  ('ACC', 'finance.upload.zis_non_routine', 'view',   'system'),
  ('ACC', 'finance.upload.zis_non_routine', 'tambah', 'system'),
  ('KEU', 'finance.upload.zis_non_routine', 'view',   'system'),
  ('KEU', 'finance.upload.zis_non_routine', 'tambah', 'system'),
  ('ADM', 'finance.upload.zis_non_routine', 'view',   'system'),
  ('ADM', 'finance.upload.zis_non_routine', 'tambah', 'system')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- 4. Role permissions: finance.upload.zis_non_routine_list (ACC, KEU, SPVKEU, ADM, SPVACC)
INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by)
VALUES
  ('ACC',    'finance.upload.zis_non_routine_list', 'view',   'system'),
  ('ACC',    'finance.upload.zis_non_routine_list', 'detail', 'system'),
  ('ACC',    'finance.upload.zis_non_routine_list', 'hapus',  'system'),
  ('KEU',    'finance.upload.zis_non_routine_list', 'view',   'system'),
  ('KEU',    'finance.upload.zis_non_routine_list', 'detail', 'system'),
  ('KEU',    'finance.upload.zis_non_routine_list', 'hapus',  'system'),
  ('SPVKEU', 'finance.upload.zis_non_routine_list', 'view',   'system'),
  ('SPVKEU', 'finance.upload.zis_non_routine_list', 'detail', 'system'),
  ('SPVKEU', 'finance.upload.zis_non_routine_list', 'hapus',  'system'),
  ('ADM',    'finance.upload.zis_non_routine_list', 'view',   'system'),
  ('ADM',    'finance.upload.zis_non_routine_list', 'detail', 'system'),
  ('ADM',    'finance.upload.zis_non_routine_list', 'hapus',  'system'),
  ('SPVACC', 'finance.upload.zis_non_routine_list', 'view',   'system'),
  ('SPVACC', 'finance.upload.zis_non_routine_list', 'detail', 'system')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

COMMIT;
