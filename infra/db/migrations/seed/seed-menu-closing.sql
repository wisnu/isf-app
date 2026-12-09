-- Seed: Menu & Role Permission — Tutup Buku & BackDate (menu terpisah, grup Transaksi di sidebar)
-- Portal: Zakat. Target DB: isf_auth_zakat_dev (JANGAN apply ke isf_auth_zakat produksi / isf_auth_wakaf
-- tanpa instruksi eksplisit). Idempotent (ON CONFLICT).
-- Spec: docs/todos/2026-12-09-001-tutup-buku-backdate/specs.md (§Menu Key & RBAC)
--
-- 3-Way Consistency:
--   menu-keys.ts : finance.closing, finance.closing.close_day, finance.closing.backdate,
--                  finance.approval.closing   (izin approver, tanpa halaman/route)
--   BFF          : require_menu("finance.closing") (GET) / require_menu(...close_day|backdate, action="edit") (POST)
--                  _ENTITY_MENU / _ENTITY_APPROVER_MENU (modules/finance/monitoring.py)
--   route FE     : /finance/closing meta.menu_key = finance.closing
--   seed SQL     : [x] FILE INI
--
-- Keputusan:
--   - Halaman `finance.closing` : view → SPVACC, ADM.
--   - Maker = SPVACC → sub-key close_day & backdate (view, edit). ADM BUKAN maker.
--     (Syarat cabang maker — branch_access='all' ATAU primary_branch='001' — ditegakkan BFF, bukan seed.)
--   - Approver = ADM → finance.approval.closing (view, edit, detail). SPVACC TIDAK diberi menu approver
--     → masuk deny_entity_type untuk 2 entity ini (approver ≠ maker ditegakkan api-python).
-- group_label: dev DB memakai 'Keuangan' untuk menu transaksi finance (tidak ada group_label 'Transaksi');
--   pengelompokan sidebar ditentukan modules/finance/menu.ts, bukan kolom ini.
-- sort_order: diverifikasi SELECT di isf_auth_zakat_dev 2026-12-09 — max(sort_order)=1170, jadi 1171..1174 bebas.
--   Cek ulang sebelum apply bila DB berubah.
-- Role baru berlaku setelah user logout + login (menus[] adalah snapshot sesi).

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('finance.closing',            'Tutup Buku',                       'Keuangan',             '/finance/closing', 1171, 'A'),
  ('finance.closing.close_day',  'Ajukan Tutup Buku',                'Keuangan',             NULL,               1172, 'A'),
  ('finance.closing.backdate',   'Ajukan BackDate',                  'Keuangan',             NULL,               1173, 'A'),
  ('finance.approval.closing',   'Otorisasi Tutup Buku & BackDate',  'Keuangan / Otorisasi', NULL,               1174, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by)
VALUES
  -- Halaman Tutup Buku: lihat
  ('SPVACC', 'finance.closing', 'view', 'system'),
  ('ADM',    'finance.closing', 'view', 'system'),
  -- Maker: SPVACC
  ('SPVACC', 'finance.closing.close_day', 'view', 'system'),
  ('SPVACC', 'finance.closing.close_day', 'edit', 'system'),
  ('SPVACC', 'finance.closing.backdate',  'view', 'system'),
  ('SPVACC', 'finance.closing.backdate',  'edit', 'system'),
  -- Approver: ADM
  ('ADM',    'finance.approval.closing', 'view',   'system'),
  ('ADM',    'finance.approval.closing', 'edit',   'system'),
  ('ADM',    'finance.approval.closing', 'detail', 'system')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Paksa cache menu sesi dimuat ulang lintas worker
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;

-- VERIFIKASI (jalankan manual setelah apply):
--   SELECT current_database();   -- harus isf_auth_zakat_dev
--   SELECT rmp.role_id, rmp.menu_key, rmp.action
--   FROM isf_auth.role_menu_permission rmp
--   WHERE rmp.menu_key LIKE 'finance.closing%' OR rmp.menu_key = 'finance.approval.closing'
--   ORDER BY rmp.menu_key, rmp.role_id, rmp.action;
