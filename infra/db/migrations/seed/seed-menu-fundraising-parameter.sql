-- Seed: Parameter Penghimpunan — Kantor Wilayah & Bidang Pekerjaan Donatur
-- Portal: Zakat (isf_auth_zakat) SAJA — jangan diterapkan ke isf_auth_wakaf.
-- Grup: docs/todos/2026-12-04-007-fund-parameter-master
-- Legacy: Penghimpunan.mnu > Parameter > qWorkArea / qFieldOfWork
--   lihat: ADM;PHP;SPVPHP;SPVADM   ·   CRUD: ADM saja (parity popup legacy)
-- Role pakai kode legacy (keputusan K1). Idempotent. Setelah apply: logout + login ulang.
--
-- 3-way consistency:
--   menu-keys.ts : fundraising.parameter.work-area, fundraising.parameter.field-of-work
--   routes.ts    : /fundraising/parameter/work-area  , /fundraising/parameter/field-of-work
--   BFF          : require_menu('fundraising.parameter.work-area' | '...field-of-work')

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('fundraising.parameter.work-area',     'Kantor Wilayah Bank Mandiri', 'Penghimpunan / Parameter', '/fundraising/parameter/work-area',     410, 'A'),
  ('fundraising.parameter.field-of-work', 'Bidang Pekerjaan Donatur',    'Penghimpunan / Parameter', '/fundraising/parameter/field-of-work', 411, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
SELECT r.role_id, m.menu_key, a.action
FROM (VALUES ('ADM'), ('PHP'), ('SPVPHP'), ('SPVADM')) AS r(role_id)
CROSS JOIN (VALUES ('fundraising.parameter.work-area'), ('fundraising.parameter.field-of-work')) AS m(menu_key)
CROSS JOIN (VALUES ('view'), ('tambah'), ('edit'), ('hapus')) AS a(action)
WHERE a.action = 'view' OR r.role_id = 'ADM'
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

COMMIT;
