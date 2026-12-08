-- Seed: Periode Akuntansi (tahap 1 — lihat saja)
-- Portal: Zakat (isf_auth_zakat)
-- Legacy: menu Parameter → Periode Akuntansi (core/menus/Transaksi.mnu, AllowedGroups SPVKEU;ADM;KEU;ACC;SPVADM)
-- Tanggal: 2026-12-08
--
-- 3-Way Consistency Check:
--   menu-keys.ts: finance.parameter.accounting_period
--   routes.ts:    /finance/master/accounting-period (name finance-master-accounting-period)
--   menu.ts:      Master Data → Periode Akuntansi (group_label 'Parameter' mengikuti legacy)
--   seed SQL:     [x] FILE INI

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES ('finance.parameter.accounting_period', 'Periode Akuntansi', 'Parameter',
        '/finance/master/accounting-period', 209, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by)
VALUES
  ('ADM',    'finance.parameter.accounting_period', 'view', 'system'),
  ('SPVADM', 'finance.parameter.accounting_period', 'view', 'system'),
  ('KEU',    'finance.parameter.accounting_period', 'view', 'system'),
  ('SPVKEU', 'finance.parameter.accounting_period', 'view', 'system'),
  ('ACC',    'finance.parameter.accounting_period', 'view', 'system')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Paksa cache menu sesi dimuat ulang
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;
