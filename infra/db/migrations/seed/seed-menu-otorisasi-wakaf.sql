-- Seed: menu Otorisasi + Riwayat Submission — portal WAKAF (isf_auth_wakaf)
-- Date: 2026-12-04  (tag [OTORISASI-WAKAF])
--
-- APPLY TO: isf_auth_wakaf (dev lalu prod), lalu user logout + login (menus[] snapshot sesi).
-- JANGAN apply ke isf_auth_zakat (sudah ada via seed-menu-otorisasi.sql, skema role_menu lama).
-- Wakaf memakai isf_auth.role_menu_permission; tabel isf_auth.role_menu lama TIDAK dipakai.
--
-- Hak akses:
--   finance.monitoring.authorization : SPVKEU, SPVACC, SPVADM, ADM  → view, edit, detail
--   finance.monitoring.history       : SPVKEU, SPVACC, SPVADM, ADM, KEU, ACC → view, detail
-- Idempoten.

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status) VALUES
  ('finance.monitoring',               'Monitoring',         'Keuangan', NULL,                                155, 'A'),
  ('finance.monitoring.authorization', 'Otorisasi',          'Keuangan', '/finance/monitoring/authorization', 156, 'A'),
  ('finance.monitoring.history',       'Riwayat Submission', 'Keuangan', '/finance/monitoring/history',       157, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by)
SELECT r.role_id, 'finance.monitoring.authorization', a.action, 'seed-otorisasi-wakaf'
FROM (VALUES ('SPVKEU'), ('SPVACC'), ('SPVADM'), ('ADM')) AS r(role_id)
CROSS JOIN (VALUES ('view'), ('edit'), ('detail')) AS a(action)
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by)
SELECT r.role_id, 'finance.monitoring.history', a.action, 'seed-otorisasi-wakaf'
FROM (VALUES ('SPVKEU'), ('SPVACC'), ('SPVADM'), ('ADM'), ('KEU'), ('ACC')) AS r(role_id)
CROSS JOIN (VALUES ('view'), ('detail')) AS a(action)
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Bump cache menu BFF agar profil di semua worker dimuat ulang.
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;

-- Verifikasi:
-- SELECT menu_key, label, route_path, sort_order FROM isf_auth.menu WHERE menu_key LIKE 'finance.monitoring%' ORDER BY sort_order;
-- SELECT menu_key, role_id, array_agg(action ORDER BY action) FROM isf_auth.role_menu_permission
--   WHERE menu_key LIKE 'finance.monitoring.%' GROUP BY 1, 2 ORDER BY 1, 2;
