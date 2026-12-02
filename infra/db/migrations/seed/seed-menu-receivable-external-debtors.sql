-- Seed: Daftar Debitur Non Karyawan
-- Portal: Zakat (isf_auth_zakat)
-- Fitur: Inquiry / daftar debitur non karyawan (eksternal)
-- Tanggal: 2026-12-02

-- 3-Way Consistency Check:
-- menu-keys.ts: finance.receivable.external_debtors → [x] TAMBAHKAN di menu-keys.ts
-- routes.ts:    /finance/receivable/external-debtors  → [x] TAMBAHKAN di routes.ts
-- menu.ts:      Inquiry group                         → [x] TAMBAHKAN di menu.ts
-- seed SQL:     [x] FILE INI

BEGIN;

-- ============================================================================
-- PART 1: Menu entry (isf_auth.menu)
-- ============================================================================

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES (
  'finance.receivable.external_debtors',
  'Daftar Debitur Non Karyawan',
  'Keuangan',
  '/finance/receivable/external-debtors',
  177,
  'A'
)
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

-- ============================================================================
-- PART 2: Role permissions (isf_auth.role_menu_permission)
-- ============================================================================

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by)
VALUES
  ('SPVKEU', 'finance.receivable.external_debtors', 'view', 'system'),
  ('KEU',    'finance.receivable.external_debtors', 'view', 'system'),
  ('ACC',    'finance.receivable.external_debtors', 'view', 'system'),
  ('SPVACC', 'finance.receivable.external_debtors', 'view', 'system')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

COMMIT;
