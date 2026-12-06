-- Seed: menu izin approver HR/GA + perbaikan hak SPVGA (Grup 9, O1=A, O2=A) — portal ZAKAT (isf_auth_zakat)
-- Date: 2026-12-06  (tag [PERSONALIA-MIGRATION])
--
-- APPLY TO: isf_auth_zakat (dev lalu prod), lalu user logout + login (menus[] snapshot sesi).
-- JANGAN apply ke isf_auth_wakaf.
--
-- 3-Way Consistency:
--   menu-keys.ts : hr.approval.employee, hr.approval.payroll_param, generalaffair.approval.asset → ADDED ([HR-AUTHZ])
--   route        : tidak ada (menu izin approver saja, route_path = NULL) — memakai halaman
--                  finance.monitoring.authorization yang sudah ada
--   seed SQL     : [x] FILE INI
--
-- Keputusan aktif:
--   O1 = A : pisah 3 menu izin approver (hr.approval.employee, hr.approval.payroll_param,
--            generalaffair.approval.asset), semuanya di-assign ke SPVGA.
--   O2 = A : hanya SPVGA (bukan SPVADM) yang diberi menu izin approver HR/GA.
--            Hak berlebih SPVGA (edit, tambah, hapus, detail) pada finance.monitoring.authorization
--            DICABUT — pertahankan hanya `view` agar SPVGA tidak dapat menyetujui entity keuangan.
--            SPVGA juga diberi finance.monitoring.history (view, detail) untuk parity histori otorisasi.
--
-- Idempoten.

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  (
    'hr.approval.employee',
    'Otorisasi Data Karyawan',
    'HR & Kepegawaian / Otorisasi',
    NULL,
    510,
    'A'
  ),
  (
    'hr.approval.payroll_param',
    'Otorisasi Parameter Penggajian',
    'HR & Kepegawaian / Otorisasi',
    NULL,
    511,
    'A'
  ),
  (
    'generalaffair.approval.asset',
    'Otorisasi Aset Tetap',
    'Administrasi & Umum / Otorisasi',
    NULL,
    1090,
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
  ('SPVGA', 'hr.approval.employee',           'view'),
  ('SPVGA', 'hr.approval.employee',           'edit'),
  ('SPVGA', 'hr.approval.employee',           'detail'),

  ('SPVGA', 'hr.approval.payroll_param',      'view'),
  ('SPVGA', 'hr.approval.payroll_param',      'edit'),
  ('SPVGA', 'hr.approval.payroll_param',      'detail'),

  ('SPVGA', 'generalaffair.approval.asset',   'view'),
  ('SPVGA', 'generalaffair.approval.asset',   'edit'),
  ('SPVGA', 'generalaffair.approval.asset',   'detail'),

  ('SPVGA', 'finance.monitoring.authorization', 'view'),

  ('SPVGA', 'finance.monitoring.history',     'view'),
  ('SPVGA', 'finance.monitoring.history',     'detail')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Cabut hak berlebih SPVGA pada finance.monitoring.authorization; sisakan hanya `view`.
DELETE FROM isf_auth.role_menu_permission
WHERE role_id = 'SPVGA'
  AND menu_key = 'finance.monitoring.authorization'
  AND action IN ('edit', 'tambah', 'hapus', 'detail');

-- Bump cache menu BFF agar profil di semua worker dimuat ulang.
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;

-- Verifikasi (read-only):
-- SELECT menu_key, label, group_label, route_path, sort_order, status
-- FROM isf_auth.menu
-- WHERE menu_key IN ('hr.approval.employee', 'hr.approval.payroll_param', 'generalaffair.approval.asset')
-- ORDER BY sort_order;
--
-- SELECT role_id, menu_key, string_agg(action, ',' ORDER BY action) AS actions
-- FROM isf_auth.role_menu_permission
-- WHERE menu_key IN (
--   'hr.approval.employee',
--   'hr.approval.payroll_param',
--   'generalaffair.approval.asset',
--   'finance.monitoring.authorization',
--   'finance.monitoring.history'
-- )
--   AND role_id IN ('SPVGA', 'SPVACC', 'SPVKEU', 'SPVADM')
-- GROUP BY 1, 2
-- ORDER BY 2, 1;
-- Pastikan SPVGA hanya memiliki `view` pada finance.monitoring.authorization, dan SPVACC/SPVKEU/SPVADM
-- tidak memiliki hr.approval.* atau generalaffair.approval.asset.
