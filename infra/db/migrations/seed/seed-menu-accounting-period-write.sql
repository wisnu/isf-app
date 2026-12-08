-- Seed: Menu & Role Permission — Periode Akuntansi tahap 2 (Buat Tahun & Tandai Hari Libur/Kerja)
-- Portal: Zakat. Target DB: isf_auth_zakat_dev (JANGAN apply ke isf_auth_zakat produksi / isf_auth_wakaf
-- tanpa instruksi eksplisit). Idempotent (ON CONFLICT).
-- Spec: docs/todos/2026-12-08-001-periode-akuntansi-tahap2/specs.md (bagian "Keputusan user revisi 2026-12-08")
--
-- 3-Way Consistency:
--   menu-keys.ts : finance.parameter.accounting_period.create_year
--                  finance.parameter.accounting_period.edit_day
--                  finance.approval.accounting_period   (izin approver, tanpa halaman/route)
--   BFF          : require_menu(...create_year, 'tambah') / require_menu(...edit_day, 'edit')  (accounting_period.py)
--                  _ENTITY_MENU / _ENTITY_APPROVER_MENU (monitoring.py)
--   seed SQL     : [x] FILE INI
--
-- Keputusan:
--   - Maker  = ACC, KEU  → sub-key create_year (view, tambah) & edit_day (view, edit).
--              (Syarat cabang maker — branch_access='all' ATAU primary_branch='001' — ditegakkan BFF, bukan seed.)
--   - Approver = SPVACC, ADM → finance.approval.accounting_period (view, edit, detail).
--              ADM BUKAN maker. SPVKEU/SPVADM sengaja TIDAK diberi menu approver → ditolak untuk 2 entity ini.
--   - SPVACC diberi `view` halaman finance.parameter.accounting_period (menu halaman sudah ada dari seed tahap 1).
--   - SPVACC & ADM sudah memegang finance.monitoring.authorization:edit (tidak diubah di sini).
-- sort_order: diverifikasi SELECT di isf_auth_zakat_dev — max(sort_order)=1167, jadi 1168..1170 belum terpakai
--   (209/210 sudah dipakai tahap 1 / Pemilik Anggaran). Cek ulang SELECT sebelum apply bila DB berubah.
-- Role baru berlaku setelah user logout + login (menus[] adalah snapshot sesi).

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('finance.parameter.accounting_period.create_year', 'Buat Tahun Akuntansi',
   'Parameter', NULL, 1168, 'A'),
  ('finance.parameter.accounting_period.edit_day', 'Ubah Hari Akuntansi (Libur/Kerja)',
   'Parameter', NULL, 1169, 'A'),
  ('finance.approval.accounting_period', 'Otorisasi Periode Akuntansi',
   'Keuangan / Otorisasi', NULL, 1170, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by)
VALUES
  -- Maker: Buat Tahun
  ('ACC',    'finance.parameter.accounting_period.create_year', 'view',   'system'),
  ('ACC',    'finance.parameter.accounting_period.create_year', 'tambah', 'system'),
  ('KEU',    'finance.parameter.accounting_period.create_year', 'view',   'system'),
  ('KEU',    'finance.parameter.accounting_period.create_year', 'tambah', 'system'),
  -- Maker: Ubah Hari (libur/kerja)
  ('ACC',    'finance.parameter.accounting_period.edit_day', 'view', 'system'),
  ('ACC',    'finance.parameter.accounting_period.edit_day', 'edit', 'system'),
  ('KEU',    'finance.parameter.accounting_period.edit_day', 'view', 'system'),
  ('KEU',    'finance.parameter.accounting_period.edit_day', 'edit', 'system'),
  -- Approver: SPVACC, ADM
  ('SPVACC', 'finance.approval.accounting_period', 'view',   'system'),
  ('SPVACC', 'finance.approval.accounting_period', 'edit',   'system'),
  ('SPVACC', 'finance.approval.accounting_period', 'detail', 'system'),
  ('ADM',    'finance.approval.accounting_period', 'view',   'system'),
  ('ADM',    'finance.approval.accounting_period', 'edit',   'system'),
  ('ADM',    'finance.approval.accounting_period', 'detail', 'system'),
  -- SPVACC: lihat halaman Periode Akuntansi (keputusan user #3)
  ('SPVACC', 'finance.parameter.accounting_period', 'view', 'system')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Paksa cache menu sesi dimuat ulang lintas worker
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;

-- VERIFIKASI (jalankan manual setelah apply):
--   SELECT current_database();   -- harus isf_auth_zakat_dev
--   SELECT rmp.role_id, rmp.menu_key, rmp.action
--   FROM isf_auth.role_menu_permission rmp
--   WHERE rmp.menu_key LIKE 'finance.parameter.accounting_period%' OR rmp.menu_key = 'finance.approval.accounting_period'
--   ORDER BY rmp.menu_key, rmp.role_id, rmp.action;
