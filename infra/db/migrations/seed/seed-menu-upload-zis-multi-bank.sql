-- Seed: Upload ZIS Multi Bank
-- Portal: Zakat (isf_auth_zakat)
-- Fitur: Upload ZIS Multi Bank (fFundCollectionUploadMulti + List + Detail/Hapus)
-- Tanggal: 2026-12-03

-- 3-Way Consistency Check:
--   menu-keys.ts: finance.upload.zis_multi_bank, finance.upload.zis_multi_bank_list
--   routes.ts:    /finance/upload/zis-multi-bank, /finance/upload/zis-multi-bank/list, /finance/upload/zis-multi-bank/:id
--   menu.ts:      Upload -> Upload ZIS Multi Bank, Daftar Upload ZIS Multi Bank
--   seed SQL:     [x] FILE INI

BEGIN;

-- 1. Menu entry: Upload ZIS Multi Bank
INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES (
  'finance.upload.zis_multi_bank',
  'Upload ZIS Multi Bank',
  'Keuangan',
  '/finance/upload/zis-multi-bank',
  194,
  'A'
)
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

-- 2. Menu entry: Daftar Upload ZIS Multi Bank
INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES (
  'finance.upload.zis_multi_bank_list',
  'Daftar Upload ZIS Multi Bank',
  'Keuangan',
  '/finance/upload/zis-multi-bank/list',
  195,
  'A'
)
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

-- 3. Role permissions: finance.upload.zis_multi_bank (ACC, KEU, ADM)
INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by)
VALUES
  ('ACC', 'finance.upload.zis_multi_bank', 'view',   'system'),
  ('ACC', 'finance.upload.zis_multi_bank', 'tambah', 'system'),
  ('KEU', 'finance.upload.zis_multi_bank', 'view',   'system'),
  ('KEU', 'finance.upload.zis_multi_bank', 'tambah', 'system'),
  ('ADM', 'finance.upload.zis_multi_bank', 'view',   'system'),
  ('ADM', 'finance.upload.zis_multi_bank', 'tambah', 'system')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- 4. Role permissions: finance.upload.zis_multi_bank_list (ACC, KEU, SPVKEU, ADM, SPVACC)
INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by)
VALUES
  ('ACC',    'finance.upload.zis_multi_bank_list', 'view',   'system'),
  ('ACC',    'finance.upload.zis_multi_bank_list', 'detail', 'system'),
  ('ACC',    'finance.upload.zis_multi_bank_list', 'hapus',  'system'),
  ('KEU',    'finance.upload.zis_multi_bank_list', 'view',   'system'),
  ('KEU',    'finance.upload.zis_multi_bank_list', 'detail', 'system'),
  ('KEU',    'finance.upload.zis_multi_bank_list', 'hapus',  'system'),
  ('SPVKEU', 'finance.upload.zis_multi_bank_list', 'view',   'system'),
  ('SPVKEU', 'finance.upload.zis_multi_bank_list', 'detail', 'system'),
  ('SPVKEU', 'finance.upload.zis_multi_bank_list', 'hapus',  'system'),
  ('ADM',    'finance.upload.zis_multi_bank_list', 'view',   'system'),
  ('ADM',    'finance.upload.zis_multi_bank_list', 'detail', 'system'),
  ('ADM',    'finance.upload.zis_multi_bank_list', 'hapus',  'system'),
  ('SPVACC', 'finance.upload.zis_multi_bank_list', 'view',   'system'),
  ('SPVACC', 'finance.upload.zis_multi_bank_list', 'detail', 'system')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

COMMIT;
