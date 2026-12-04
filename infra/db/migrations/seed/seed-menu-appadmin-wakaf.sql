-- Seed: menu appadmin user/role/cabang — portal WAKAF (isf_auth_wakaf)
-- Date: 2026-12-04  (branch fix/wakaf-appadmin, tag [ADMIN-USERS])
--
-- api-python wakaf kini punya /api/appadmin/{users,roles,branches} (port dari zakat).
-- BFF wakaf menjaga route tulis/lookup dengan require_menu:
--   appadmin.users.create  POST /users
--   appadmin.users.edit    PUT/PATCH /users/*, force-logout (aksi 'edit')
--   appadmin.roles         GET /roles        (dropdown role di List User)
--   appadmin.branch.list   GET /branches     (dropdown cabang di List User)
-- isf_auth_wakaf baru punya appadmin.users + appadmin.role_menu → tanpa seed ini semua
-- tombol tulis di List User tersembunyi (UI) / 403 (BFF).
--
-- route_path = path route web-vue wakaf (modules/appadmin/routes.ts): List Role
-- `/appadmin/roles`, List Cabang `/appadmin/branches` (fix/wakaf-admin-ui); key aksi = NULL.
--
-- Idempoten. Terapkan ke isf_auth_wakaf (dev lalu prod), lalu user logout + login
-- (menus[] adalah snapshot sesi). JANGAN terapkan ke isf_auth_zakat (sudah ada di sana
-- lewat seed-menu-user-management.sql + cabang-appadmin-seed.sql, skema role_menu lama).

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status) VALUES
  ('appadmin.users.create',  'Input User Baru',        'Manajemen User',   NULL,                 921, 'A'),
  ('appadmin.users.edit',    'Koreksi Data User',      'Manajemen User',   NULL,                 922, 'A'),
  ('appadmin.roles',         'Inquiry Role',           'Manajemen User',   '/appadmin/roles',    923, 'A'),
  ('appadmin.roles.create',  'Input Role Baru',        'Manajemen User',   NULL,                 924, 'A'),
  ('appadmin.roles.edit',    'Koreksi Data Role',      'Manajemen User',   NULL,                 925, 'A'),
  ('appadmin.branch.list',   'List Cabang',            'Manajemen Cabang', '/appadmin/branches', 930, 'A'),
  ('appadmin.branch.create', 'Input Data Cabang Baru', 'Manajemen Cabang', NULL,                 931, 'A'),
  ('appadmin.branch.edit',   'Koreksi Data Cabang',    'Manajemen Cabang', NULL,                 932, 'A'),
  ('appadmin.branch.detail', 'Lihat Data Cabang',      'Manajemen Cabang', NULL,                 933, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

-- Grant ADM + SPVADM (keputusan 2026-12-04): semua aksi (pola sama dengan
-- backfill-role-menu-actions.sql). `appadmin.users` disertakan agar SPVADM bisa membuka List User.
INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by)
SELECT r.role_id, m.menu_key, a.action, 'seed-appadmin-wakaf'
FROM (VALUES ('ADM'), ('SPVADM')) AS r(role_id)
CROSS JOIN (VALUES
  ('appadmin.users'), ('appadmin.users.create'), ('appadmin.users.edit'),
  ('appadmin.roles'), ('appadmin.roles.create'), ('appadmin.roles.edit'),
  ('appadmin.branch.list'), ('appadmin.branch.create'), ('appadmin.branch.edit'), ('appadmin.branch.detail')
) AS m(menu_key)
CROSS JOIN (VALUES ('view'), ('tambah'), ('edit'), ('hapus'), ('detail')) AS a(action)
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Bump cache menu BFF (S13) agar profil di semua worker dimuat ulang.
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;
