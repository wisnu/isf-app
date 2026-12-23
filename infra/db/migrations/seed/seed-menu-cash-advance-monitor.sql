-- Seed: Monitoring Uang Muka (outstanding / belum LPJ)
-- Portal: Zakat (isf_auth_zakat_dev untuk dev; prod lewat prosedur deploy)
-- Fitur: docs/todos/2026-12-23-001-cash-advance-monitor
-- Tanggal: 2026-12-23

-- 3-Way Consistency Check:
-- menu-keys.ts: finance.inquiry.cash_advance_monitor  → [x]
-- routes.ts:    /finance/inquiry/cash-advance-monitor → [x]
-- menu.ts:      grup Inquiry                          → [x]
-- seed SQL:     [x] FILE INI

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES (
  'finance.inquiry.cash_advance_monitor',
  'Monitoring Uang Muka',
  'Keuangan',
  '/finance/inquiry/cash-advance-monitor',
  176,
  'A'
)
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  status      = EXCLUDED.status;

-- Read-only monitor → hanya aksi 'view'. Role sama dengan finance.inquiry.cash_advance (+ KEU).
INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  ('ADM',    'finance.inquiry.cash_advance_monitor', 'view'),
  ('SPVKEU', 'finance.inquiry.cash_advance_monitor', 'view'),
  ('KEU',    'finance.inquiry.cash_advance_monitor', 'view'),
  ('ACC',    'finance.inquiry.cash_advance_monitor', 'view')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;
