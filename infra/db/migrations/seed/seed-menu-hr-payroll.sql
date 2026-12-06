-- Seed: menu & izin Penggajian HR (`hr` — Grup 7: parameter gaji, skema, variabel, slip, rekap) — portal ZAKAT
-- Portal: Zakat (`isf_auth_zakat_dev` dulu, lalu `isf_auth_zakat`) — JANGAN diterapkan ke portal wakaf.
-- APPLY TO isf_auth_zakat_dev dulu; JANGAN wakaf.
-- Date: 2026-12-06  (tag [PERSONALIA-MIGRATION])
-- Kontrak: docs/todos/2026-12-06-008-hr-payroll-reimbursement/contract.md §5
--
-- URUTAN APPLY (Grup 7): personalia/006_hr_payroll_guards.sql (mziss_laz_dev) -> dwh/v_hr_payroll_recap.sql (mziss_laz_dev)
--   -> FILE INI (isf_auth_zakat_dev) -> seed-entity-config-hr-payroll.sql (mziss_laz_dev, setelah api-python baru jalan).
--   Contoh: psql "$DSN_AUTH_DEV" -v ON_ERROR_STOP=1 -f infra/db/migrations/seed/seed-menu-hr-payroll.sql
--   (DSN dibaca dari infra/.env saat runtime; jangan di-echo / ditulis ke file).
--
-- 3-Way Consistency Check:
--   menu-keys.ts : hr.payroll.parameter-groups, hr.payroll.parameters, hr.payroll.schemes, hr.payroll.variables,
--                  hr.payroll.slips, hr.report.payroll-recap, hr.approval.salary_slip
--   routes.ts    : /hr/payroll/{parameter-groups,parameters,schemes,variables,slips}, /hr/reports/payroll-recap
--                  (hr.approval.salary_slip tanpa route: menu izin approver, route_path NULL)
--   seed SQL     : [x] FILE INI
--
-- Keputusan:
--   * Parameter/skema/variabel/slip ditulis lewat save-and-submit (K2=K4); approver parameter = SPVGA via
--     `hr.approval.payroll_param` (SUDAH di seed-menu-hr-otorisasi.sql; TIDAK di-seed ulang di sini).
--     Approver slip = SPVGA via `hr.approval.salary_slip` (BARU, sort_order 512, hanya di file ini).
--   * ADM/ADMIN: seluruh aksi pada 4 menu parameter; GA/SPVGA/SPVADM: view+detail saja (maker ADM/ADMIN; SPVGA approver,
--     tidak boleh menjadi maker sekaligus approver dirinya sendiri — ditegakkan core otorisasi).
--   * Slip: ADM/ADMIN/SPVKEU/SPVGA = view+detail+tambah; GA = view+detail; STAFF = view+detail (own-only dipaksa server:
--     tier PII `self` + pemetaan personalia.logincorporate; tanpa mapping -> list kosong / detail 404).
--   * Rekap gaji (nominal sensitif): ADM, ADMIN, GA, SPVGA, SPVKEU = view. Aksi valid hanya view/tambah/edit/hapus/detail
--     (tidak ada `export`) -> export memakai `view`.
--   * sort_order 1141–1146 & 512 (dicek tidak bentrok: dev 0 baris memakai nilai ini; Grup 5 = 1111–1115, Grup 4 = 1101–1105).
--   * group_label mengikuti konvensi Grup 5 ('HR / <Bagian>'); approver mengikuti 'HR & Kepegawaian / Otorisasi'.
-- Setelah apply: user logout + login (menus[] adalah snapshot sesi). Idempoten.

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('hr.payroll.parameter-groups', 'Grup Parameter Gaji',          'HR / Penggajian', '/hr/payroll/parameter-groups', 1141, 'A'),
  ('hr.payroll.parameters',       'Komponen Gaji & Tunjangan',    'HR / Penggajian', '/hr/payroll/parameters',       1142, 'A'),
  ('hr.payroll.schemes',          'Rencana Gaji & Tunjangan',     'HR / Penggajian', '/hr/payroll/schemes',          1143, 'A'),
  ('hr.payroll.variables',        'Variabel Penggajian',          'HR / Penggajian', '/hr/payroll/variables',        1144, 'A'),
  ('hr.payroll.slips',            'Slip & Riwayat Penggajian',    'HR / Penggajian', '/hr/payroll/slips',            1145, 'A'),
  ('hr.report.payroll-recap',     'Laporan Rekap Gaji Karyawan',  'HR / Laporan',    '/hr/reports/payroll-recap',    1146, 'A'),
  ('hr.approval.salary_slip',     'Otorisasi Slip Gaji',          'HR & Kepegawaian / Otorisasi', NULL,              512,  'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  ('ADM', 'hr.payroll.parameter-groups', 'view'),
  ('ADM', 'hr.payroll.parameter-groups', 'detail'),
  ('ADM', 'hr.payroll.parameter-groups', 'tambah'),
  ('ADM', 'hr.payroll.parameter-groups', 'edit'),
  ('ADM', 'hr.payroll.parameter-groups', 'hapus'),
  ('ADMIN', 'hr.payroll.parameter-groups', 'view'),
  ('ADMIN', 'hr.payroll.parameter-groups', 'detail'),
  ('ADMIN', 'hr.payroll.parameter-groups', 'tambah'),
  ('ADMIN', 'hr.payroll.parameter-groups', 'edit'),
  ('ADMIN', 'hr.payroll.parameter-groups', 'hapus'),
  ('GA', 'hr.payroll.parameter-groups', 'view'),
  ('GA', 'hr.payroll.parameter-groups', 'detail'),
  ('SPVGA', 'hr.payroll.parameter-groups', 'view'),
  ('SPVGA', 'hr.payroll.parameter-groups', 'detail'),
  ('SPVADM', 'hr.payroll.parameter-groups', 'view'),
  ('SPVADM', 'hr.payroll.parameter-groups', 'detail'),
  ('ADM', 'hr.payroll.parameters', 'view'),
  ('ADM', 'hr.payroll.parameters', 'detail'),
  ('ADM', 'hr.payroll.parameters', 'tambah'),
  ('ADM', 'hr.payroll.parameters', 'edit'),
  ('ADM', 'hr.payroll.parameters', 'hapus'),
  ('ADMIN', 'hr.payroll.parameters', 'view'),
  ('ADMIN', 'hr.payroll.parameters', 'detail'),
  ('ADMIN', 'hr.payroll.parameters', 'tambah'),
  ('ADMIN', 'hr.payroll.parameters', 'edit'),
  ('ADMIN', 'hr.payroll.parameters', 'hapus'),
  ('GA', 'hr.payroll.parameters', 'view'),
  ('GA', 'hr.payroll.parameters', 'detail'),
  ('SPVGA', 'hr.payroll.parameters', 'view'),
  ('SPVGA', 'hr.payroll.parameters', 'detail'),
  ('SPVADM', 'hr.payroll.parameters', 'view'),
  ('SPVADM', 'hr.payroll.parameters', 'detail'),
  ('ADM', 'hr.payroll.schemes', 'view'),
  ('ADM', 'hr.payroll.schemes', 'detail'),
  ('ADM', 'hr.payroll.schemes', 'tambah'),
  ('ADM', 'hr.payroll.schemes', 'edit'),
  ('ADM', 'hr.payroll.schemes', 'hapus'),
  ('ADMIN', 'hr.payroll.schemes', 'view'),
  ('ADMIN', 'hr.payroll.schemes', 'detail'),
  ('ADMIN', 'hr.payroll.schemes', 'tambah'),
  ('ADMIN', 'hr.payroll.schemes', 'edit'),
  ('ADMIN', 'hr.payroll.schemes', 'hapus'),
  ('GA', 'hr.payroll.schemes', 'view'),
  ('GA', 'hr.payroll.schemes', 'detail'),
  ('SPVGA', 'hr.payroll.schemes', 'view'),
  ('SPVGA', 'hr.payroll.schemes', 'detail'),
  ('SPVADM', 'hr.payroll.schemes', 'view'),
  ('SPVADM', 'hr.payroll.schemes', 'detail'),
  ('ADM', 'hr.payroll.variables', 'view'),
  ('ADM', 'hr.payroll.variables', 'detail'),
  ('ADM', 'hr.payroll.variables', 'tambah'),
  ('ADM', 'hr.payroll.variables', 'edit'),
  ('ADM', 'hr.payroll.variables', 'hapus'),
  ('ADMIN', 'hr.payroll.variables', 'view'),
  ('ADMIN', 'hr.payroll.variables', 'detail'),
  ('ADMIN', 'hr.payroll.variables', 'tambah'),
  ('ADMIN', 'hr.payroll.variables', 'edit'),
  ('ADMIN', 'hr.payroll.variables', 'hapus'),
  ('GA', 'hr.payroll.variables', 'view'),
  ('GA', 'hr.payroll.variables', 'detail'),
  ('SPVGA', 'hr.payroll.variables', 'view'),
  ('SPVGA', 'hr.payroll.variables', 'detail'),
  ('SPVADM', 'hr.payroll.variables', 'view'),
  ('SPVADM', 'hr.payroll.variables', 'detail'),
  ('ADM', 'hr.payroll.slips', 'view'),
  ('ADM', 'hr.payroll.slips', 'detail'),
  ('ADM', 'hr.payroll.slips', 'tambah'),
  ('ADMIN', 'hr.payroll.slips', 'view'),
  ('ADMIN', 'hr.payroll.slips', 'detail'),
  ('ADMIN', 'hr.payroll.slips', 'tambah'),
  ('SPVKEU', 'hr.payroll.slips', 'view'),
  ('SPVKEU', 'hr.payroll.slips', 'detail'),
  ('SPVKEU', 'hr.payroll.slips', 'tambah'),
  ('SPVGA', 'hr.payroll.slips', 'view'),
  ('SPVGA', 'hr.payroll.slips', 'detail'),
  ('SPVGA', 'hr.payroll.slips', 'tambah'),
  ('GA', 'hr.payroll.slips', 'view'),
  ('GA', 'hr.payroll.slips', 'detail'),
  ('STAFF', 'hr.payroll.slips', 'view'),
  ('STAFF', 'hr.payroll.slips', 'detail'),
  ('ADM', 'hr.report.payroll-recap', 'view'),
  ('ADMIN', 'hr.report.payroll-recap', 'view'),
  ('GA', 'hr.report.payroll-recap', 'view'),
  ('SPVGA', 'hr.report.payroll-recap', 'view'),
  ('SPVKEU', 'hr.report.payroll-recap', 'view'),
  ('SPVGA', 'hr.approval.salary_slip', 'view'),
  ('SPVGA', 'hr.approval.salary_slip', 'detail'),
  ('SPVGA', 'hr.approval.salary_slip', 'edit')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Bump cache menu BFF agar profil di semua worker dimuat ulang.
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;

-- Verifikasi (read-only):
-- SELECT menu_key, label, group_label, route_path, sort_order FROM isf_auth.menu
--   WHERE menu_key LIKE 'hr.payroll.%' OR menu_key IN ('hr.report.payroll-recap','hr.approval.salary_slip') ORDER BY sort_order;
-- SELECT menu_key, role_id, string_agg(action, ',' ORDER BY action) FROM isf_auth.role_menu_permission
--   WHERE menu_key LIKE 'hr.payroll.%' OR menu_key IN ('hr.report.payroll-recap','hr.approval.salary_slip') GROUP BY 1,2 ORDER BY 1,2;
-- Harapan: 7 menu baru; hr.approval.payroll_param tetap 1 baris (tidak diubah file ini).
