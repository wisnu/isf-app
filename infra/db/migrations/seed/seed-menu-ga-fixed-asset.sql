-- Seed: Menu & Role Permission — Aset Tetap & Depresiasi (`generalaffair`, Portal Zakat)
-- Target DB: isf_auth_zakat[_dev]. JANGAN apply ke isf_auth_wakaf.
--
-- 3-Way Consistency:
--   menu-keys.ts : generalaffair.parameter.asset-type
--                  generalaffair.asset.list
--                  generalaffair.asset.depreciation
--                  generalaffair.report.asset-list
--                  generalaffair.approval.asset (izin approver, tanpa halaman/route)
--   routes.ts    : /generalaffair/parameter/asset-type
--                  /generalaffair/asset/list (+ /new, /:id, /:id/edit)
--                  /generalaffair/asset/depreciation
--                  /generalaffair/report/asset-list
--   seed SQL     : [x] FILE INI
--
-- Keputusan O3=(b) & O5=(a):
--   - ADM, GA : view, detail, tambah, edit pada asset-type, asset.list, asset.depreciation
--   - SPVGA   : view, detail pada menu aset + view, edit, detail pada generalaffair.approval.asset
--               + view pada finance.monitoring.authorization (gate approver ADR-0003)
--   - SPVADM  : view, edit, detail pada generalaffair.approval.asset + view pada finance.monitoring.authorization
--   - QAC     : view pada generalaffair.report.asset-list (bersama ADM, GA, SPVGA)

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  (
    'generalaffair.parameter.asset-type',
    'Jenis Asset',
    'Parameter',
    '/generalaffair/parameter/asset-type',
    1006,
    'A'
  ),
  (
    'generalaffair.asset.list',
    'Daftar Asset',
    'Aset Tetap',
    '/generalaffair/asset/list',
    1007,
    'A'
  ),
  (
    'generalaffair.asset.depreciation',
    'Proses Depresiasi Asset',
    'Aset Tetap',
    '/generalaffair/asset/depreciation',
    1008,
    'A'
  ),
  (
    'generalaffair.report.asset-list',
    'Laporan Daftar Aset',
    'Laporan',
    '/generalaffair/report/asset-list',
    1009,
    'A'
  ),
  (
    'generalaffair.approval.asset',
    'Otorisasi Aset Tetap',
    'Aset Tetap / Otorisasi',
    NULL,
    1010,
    'A'
  )
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  -- 1. Jenis Asset (ADM, GA: full non-hapus; SPVGA: view, detail)
  ('ADM',   'generalaffair.parameter.asset-type', 'view'),
  ('ADM',   'generalaffair.parameter.asset-type', 'detail'),
  ('ADM',   'generalaffair.parameter.asset-type', 'tambah'),
  ('ADM',   'generalaffair.parameter.asset-type', 'edit'),
  ('GA',    'generalaffair.parameter.asset-type', 'view'),
  ('GA',    'generalaffair.parameter.asset-type', 'detail'),
  ('GA',    'generalaffair.parameter.asset-type', 'tambah'),
  ('GA',    'generalaffair.parameter.asset-type', 'edit'),
  ('SPVGA', 'generalaffair.parameter.asset-type', 'view'),
  ('SPVGA', 'generalaffair.parameter.asset-type', 'detail'),

  -- 2. Daftar Asset (ADM, GA: view, detail, tambah, edit; SPVGA: view, detail)
  ('ADM',   'generalaffair.asset.list', 'view'),
  ('ADM',   'generalaffair.asset.list', 'detail'),
  ('ADM',   'generalaffair.asset.list', 'tambah'),
  ('ADM',   'generalaffair.asset.list', 'edit'),
  ('GA',    'generalaffair.asset.list', 'view'),
  ('GA',    'generalaffair.asset.list', 'detail'),
  ('GA',    'generalaffair.asset.list', 'tambah'),
  ('GA',    'generalaffair.asset.list', 'edit'),
  ('SPVGA', 'generalaffair.asset.list', 'view'),
  ('SPVGA', 'generalaffair.asset.list', 'detail'),

  -- 3. Proses Depresiasi Asset (ADM, GA: view, detail, tambah, edit; SPVGA: view, detail)
  ('ADM',   'generalaffair.asset.depreciation', 'view'),
  ('ADM',   'generalaffair.asset.depreciation', 'detail'),
  ('ADM',   'generalaffair.asset.depreciation', 'tambah'),
  ('ADM',   'generalaffair.asset.depreciation', 'edit'),
  ('GA',    'generalaffair.asset.depreciation', 'view'),
  ('GA',    'generalaffair.asset.depreciation', 'detail'),
  ('GA',    'generalaffair.asset.depreciation', 'tambah'),
  ('GA',    'generalaffair.asset.depreciation', 'edit'),
  ('SPVGA', 'generalaffair.asset.depreciation', 'view'),
  ('SPVGA', 'generalaffair.asset.depreciation', 'detail'),

  -- 4. Laporan Daftar Aset (O5: ADM, GA, SPVGA, QAC)
  ('ADM',   'generalaffair.report.asset-list', 'view'),
  ('GA',    'generalaffair.report.asset-list', 'view'),
  ('SPVGA', 'generalaffair.report.asset-list', 'view'),
  ('QAC',   'generalaffair.report.asset-list', 'view'),

  -- 5. Gate Approver Aset Tetap (SPVGA, SPVADM)
  ('SPVGA',  'generalaffair.approval.asset', 'view'),
  ('SPVGA',  'generalaffair.approval.asset', 'edit'),
  ('SPVGA',  'generalaffair.approval.asset', 'detail'),
  ('SPVADM', 'generalaffair.approval.asset', 'view'),
  ('SPVADM', 'generalaffair.approval.asset', 'edit'),
  ('SPVADM', 'generalaffair.approval.asset', 'detail'),

  -- SPVGA & SPVADM perlu membuka halaman Otorisasi (HANYA view; edit tidak diberikan agar tidak bisa approve entity finance)
  ('SPVGA',  'finance.monitoring.authorization', 'view'),
  ('SPVADM', 'finance.monitoring.authorization', 'view')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Bump cache versi menu agar BFF me-reload permission lintas worker.
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;
