-- Seed: Inventaris ATK + 5 Laporan (`generalaffair` — Grup 3)
-- Portal: Zakat (`isf_auth_zakat_dev` / `isf_auth_zakat`) — JANGAN diterapkan ke portal wakaf.
-- Domain: generalaffair
-- Date: 2026-12-06
--
-- 3-Way Consistency Check (12 menu key, sort_order 1014–1025):
--   menu-keys.ts / routes.ts (meta.menu_key) / seed SQL [x] FILE INI:
--                 generalaffair.parameter.stationery-unit
--                 generalaffair.parameter.stationery-item
--                 generalaffair.stationery.receipt
--                 generalaffair.stationery.return
--                 generalaffair.stationery.usage
--                 generalaffair.stationery.disposal
--                 generalaffair.stationery.stock-opname
--                 generalaffair.report.stationery-receipt
--                 generalaffair.report.stationery-return
--                 generalaffair.report.stationery-usage
--                 generalaffair.report.stationery-disposal
--                 generalaffair.report.stationery-recap
--
-- RBAC (specs §5): view/tambah/edit per kolom matriks; tanpa 'hapus' (tanpa DELETE fisik).
--   Laporan: ADM, GA, SPVGA, QAC hanya 'view'.

BEGIN;

-- ── 1. Menu entries (isf_auth.menu) ───────────────────────────────────────────

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('generalaffair.parameter.stationery-unit', 'Satuan Unit ATK', 'Parameter', '/generalaffair/parameter/stationery-unit', 1014, 'A'),
  ('generalaffair.parameter.stationery-item', 'Daftar Alat Tulis Kantor', 'Parameter', '/generalaffair/parameter/stationery-item', 1015, 'A'),
  ('generalaffair.stationery.receipt', 'Penerimaan ATK', 'Alat Tulis Kantor', '/generalaffair/stationery/receipt', 1016, 'A'),
  ('generalaffair.stationery.return', 'Retur ATK', 'Alat Tulis Kantor', '/generalaffair/stationery/return', 1017, 'A'),
  ('generalaffair.stationery.usage', 'Pemakaian ATK', 'Alat Tulis Kantor', '/generalaffair/stationery/usage', 1018, 'A'),
  ('generalaffair.stationery.disposal', 'ATK Hilang/Rusak', 'Alat Tulis Kantor', '/generalaffair/stationery/disposal', 1019, 'A'),
  ('generalaffair.stationery.stock-opname', 'Stock Opname ATK', 'Alat Tulis Kantor', '/generalaffair/stationery/stock-opname', 1020, 'A'),
  ('generalaffair.report.stationery-receipt', 'Lap. Penerimaan ATK', 'Laporan', '/generalaffair/report/stationery-receipt', 1021, 'A'),
  ('generalaffair.report.stationery-return', 'Lap. Retur ATK', 'Laporan', '/generalaffair/report/stationery-return', 1022, 'A'),
  ('generalaffair.report.stationery-usage', 'Lap. Pemakaian ATK', 'Laporan', '/generalaffair/report/stationery-usage', 1023, 'A'),
  ('generalaffair.report.stationery-disposal', 'Lap. ATK Hilang/Rusak', 'Laporan', '/generalaffair/report/stationery-disposal', 1024, 'A'),
  ('generalaffair.report.stationery-recap', 'Lap. Rekap ATK', 'Laporan', '/generalaffair/report/stationery-recap', 1025, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

-- ── 2. Role permissions (isf_auth.role_menu_permission) ───────────────────────

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  -- Satuan Unit ATK
  ('ADM', 'generalaffair.parameter.stationery-unit', 'view'),
  ('GA', 'generalaffair.parameter.stationery-unit', 'view'),
  ('SPVGA', 'generalaffair.parameter.stationery-unit', 'view'),
  ('SPVADM', 'generalaffair.parameter.stationery-unit', 'view'),
  ('ADM', 'generalaffair.parameter.stationery-unit', 'tambah'),
  ('ADM', 'generalaffair.parameter.stationery-unit', 'edit'),
  ('GA', 'generalaffair.parameter.stationery-unit', 'tambah'),
  ('GA', 'generalaffair.parameter.stationery-unit', 'edit'),
  ('SPVGA', 'generalaffair.parameter.stationery-unit', 'tambah'),
  ('SPVGA', 'generalaffair.parameter.stationery-unit', 'edit'),
  -- Daftar Alat Tulis Kantor
  ('ADM', 'generalaffair.parameter.stationery-item', 'view'),
  ('GA', 'generalaffair.parameter.stationery-item', 'view'),
  ('SPVGA', 'generalaffair.parameter.stationery-item', 'view'),
  ('SPVADM', 'generalaffair.parameter.stationery-item', 'view'),
  ('ADM', 'generalaffair.parameter.stationery-item', 'tambah'),
  ('ADM', 'generalaffair.parameter.stationery-item', 'edit'),
  ('GA', 'generalaffair.parameter.stationery-item', 'tambah'),
  ('GA', 'generalaffair.parameter.stationery-item', 'edit'),
  -- Penerimaan ATK
  ('ADM', 'generalaffair.stationery.receipt', 'view'),
  ('GA', 'generalaffair.stationery.receipt', 'view'),
  ('SPVGA', 'generalaffair.stationery.receipt', 'view'),
  ('ADM', 'generalaffair.stationery.receipt', 'tambah'),
  ('ADM', 'generalaffair.stationery.receipt', 'edit'),
  ('GA', 'generalaffair.stationery.receipt', 'tambah'),
  ('GA', 'generalaffair.stationery.receipt', 'edit'),
  ('SPVGA', 'generalaffair.stationery.receipt', 'tambah'),
  ('SPVGA', 'generalaffair.stationery.receipt', 'edit'),
  -- Retur ATK
  ('ADM', 'generalaffair.stationery.return', 'view'),
  ('GA', 'generalaffair.stationery.return', 'view'),
  ('SPVGA', 'generalaffair.stationery.return', 'view'),
  ('ADM', 'generalaffair.stationery.return', 'tambah'),
  ('ADM', 'generalaffair.stationery.return', 'edit'),
  ('GA', 'generalaffair.stationery.return', 'tambah'),
  ('GA', 'generalaffair.stationery.return', 'edit'),
  ('SPVGA', 'generalaffair.stationery.return', 'tambah'),
  ('SPVGA', 'generalaffair.stationery.return', 'edit'),
  -- Pemakaian ATK
  ('ADM', 'generalaffair.stationery.usage', 'view'),
  ('GA', 'generalaffair.stationery.usage', 'view'),
  ('SPVGA', 'generalaffair.stationery.usage', 'view'),
  ('ADM', 'generalaffair.stationery.usage', 'tambah'),
  ('ADM', 'generalaffair.stationery.usage', 'edit'),
  ('GA', 'generalaffair.stationery.usage', 'tambah'),
  ('GA', 'generalaffair.stationery.usage', 'edit'),
  ('SPVGA', 'generalaffair.stationery.usage', 'tambah'),
  ('SPVGA', 'generalaffair.stationery.usage', 'edit'),
  -- ATK Hilang/Rusak
  ('ADM', 'generalaffair.stationery.disposal', 'view'),
  ('GA', 'generalaffair.stationery.disposal', 'view'),
  ('SPVGA', 'generalaffair.stationery.disposal', 'view'),
  ('ADM', 'generalaffair.stationery.disposal', 'tambah'),
  ('ADM', 'generalaffair.stationery.disposal', 'edit'),
  ('GA', 'generalaffair.stationery.disposal', 'tambah'),
  ('GA', 'generalaffair.stationery.disposal', 'edit'),
  ('SPVGA', 'generalaffair.stationery.disposal', 'tambah'),
  ('SPVGA', 'generalaffair.stationery.disposal', 'edit'),
  -- Stock Opname ATK
  ('ADM', 'generalaffair.stationery.stock-opname', 'view'),
  ('GA', 'generalaffair.stationery.stock-opname', 'view'),
  ('SPVGA', 'generalaffair.stationery.stock-opname', 'view'),
  ('ADM', 'generalaffair.stationery.stock-opname', 'tambah'),
  ('ADM', 'generalaffair.stationery.stock-opname', 'edit'),
  ('GA', 'generalaffair.stationery.stock-opname', 'tambah'),
  ('GA', 'generalaffair.stationery.stock-opname', 'edit'),
  ('SPVGA', 'generalaffair.stationery.stock-opname', 'tambah'),
  ('SPVGA', 'generalaffair.stationery.stock-opname', 'edit'),
  -- Lap. Penerimaan ATK
  ('ADM', 'generalaffair.report.stationery-receipt', 'view'),
  ('GA', 'generalaffair.report.stationery-receipt', 'view'),
  ('SPVGA', 'generalaffair.report.stationery-receipt', 'view'),
  ('QAC', 'generalaffair.report.stationery-receipt', 'view'),
  -- Lap. Retur ATK
  ('ADM', 'generalaffair.report.stationery-return', 'view'),
  ('GA', 'generalaffair.report.stationery-return', 'view'),
  ('SPVGA', 'generalaffair.report.stationery-return', 'view'),
  ('QAC', 'generalaffair.report.stationery-return', 'view'),
  -- Lap. Pemakaian ATK
  ('ADM', 'generalaffair.report.stationery-usage', 'view'),
  ('GA', 'generalaffair.report.stationery-usage', 'view'),
  ('SPVGA', 'generalaffair.report.stationery-usage', 'view'),
  ('QAC', 'generalaffair.report.stationery-usage', 'view'),
  -- Lap. ATK Hilang/Rusak
  ('ADM', 'generalaffair.report.stationery-disposal', 'view'),
  ('GA', 'generalaffair.report.stationery-disposal', 'view'),
  ('SPVGA', 'generalaffair.report.stationery-disposal', 'view'),
  ('QAC', 'generalaffair.report.stationery-disposal', 'view'),
  -- Lap. Rekap ATK
  ('ADM', 'generalaffair.report.stationery-recap', 'view'),
  ('GA', 'generalaffair.report.stationery-recap', 'view'),
  ('SPVGA', 'generalaffair.report.stationery-recap', 'view'),
  ('QAC', 'generalaffair.report.stationery-recap', 'view')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- ── 3. Bump cache menu BFF ────────────────────────────────────────────────────

UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;
