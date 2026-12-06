-- Seed: menu & izin Data Karyawan, Karier, Pelatihan, Prestasi & Laporan HR (`hr` — Grup 5) — portal ZAKAT
-- Portal: Zakat (`isf_auth_zakat_dev` dulu, lalu `isf_auth_zakat`) — JANGAN diterapkan ke portal wakaf.
-- APPLY TO isf_auth_zakat_dev dulu; JANGAN wakaf.
-- Date: 2026-12-06  (tag [PERSONALIA-MIGRATION])
--
-- 3-Way Consistency Check:
--   menu-keys.ts : hr.employees, hr.placements, hr.trainings, hr.achievements, hr.report.employee-list
--   routes.ts    : /hr/employees, /hr/placements, /hr/trainings, /hr/achievements, /hr/reports/employee-list
--   seed SQL     : [x] FILE INI
--
-- Keputusan: D1 — tambah/ubah karyawan lewat save-and-submit; approver hanya SPVGA via `hr.approval.employee`
--   (sudah di seed-menu-hr-otorisasi.sql; TIDAK di-seed ulang di sini).
--   D2 — role MGR/GM/DIR/STAFF (seed-roles-hr-parity.sql) hanya `view`+`detail` pada hr.employees; tier PII
--   (full/supervisor/self) ditegakkan di api-python dari role session. Aksi `detail` ikut agar GET /{id} lolos.
--   Laporan: aksi yang valid hanya view/tambah/edit/hapus/detail (tidak ada `export`) → export memakai `view`.
--   Aktif/nonaktif karyawan, grade, kontrak = `edit` pada hr.employees.
--   sort_order 1111–1115 (1101–1105 dipakai Grup 4 master/parameter).
-- Setelah apply: user logout + login (menus[] adalah snapshot sesi). Idempoten.

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('hr.employees', 'Data Karyawan', 'HR / Karyawan', '/hr/employees', 1111, 'A'),
  ('hr.placements', 'Penempatan Karyawan', 'HR / Karyawan', '/hr/placements', 1112, 'A'),
  ('hr.trainings', 'Pelatihan Karyawan', 'HR / Karyawan', '/hr/trainings', 1113, 'A'),
  ('hr.achievements', 'Prestasi Karyawan', 'HR / Karyawan', '/hr/achievements', 1114, 'A'),
  ('hr.report.employee-list', 'Laporan Daftar Karyawan', 'HR / Laporan', '/hr/reports/employee-list', 1115, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  ('ADM', 'hr.employees', 'view'),
  ('ADM', 'hr.employees', 'detail'),
  ('ADM', 'hr.employees', 'tambah'),
  ('ADM', 'hr.employees', 'edit'),
  ('ADM', 'hr.employees', 'hapus'),
  ('ADMIN', 'hr.employees', 'view'),
  ('ADMIN', 'hr.employees', 'detail'),
  ('ADMIN', 'hr.employees', 'tambah'),
  ('ADMIN', 'hr.employees', 'edit'),
  ('ADMIN', 'hr.employees', 'hapus'),
  ('GA', 'hr.employees', 'view'),
  ('GA', 'hr.employees', 'detail'),
  ('GA', 'hr.employees', 'tambah'),
  ('GA', 'hr.employees', 'edit'),
  ('GA', 'hr.employees', 'hapus'),
  ('SPVGA', 'hr.employees', 'view'),
  ('SPVGA', 'hr.employees', 'detail'),
  ('SPVGA', 'hr.employees', 'tambah'),
  ('SPVGA', 'hr.employees', 'edit'),
  ('SPVGA', 'hr.employees', 'hapus'),
  ('ADM', 'hr.placements', 'view'),
  ('ADM', 'hr.placements', 'detail'),
  ('ADM', 'hr.placements', 'tambah'),
  ('ADM', 'hr.placements', 'edit'),
  ('ADM', 'hr.placements', 'hapus'),
  ('ADMIN', 'hr.placements', 'view'),
  ('ADMIN', 'hr.placements', 'detail'),
  ('ADMIN', 'hr.placements', 'tambah'),
  ('ADMIN', 'hr.placements', 'edit'),
  ('ADMIN', 'hr.placements', 'hapus'),
  ('GA', 'hr.placements', 'view'),
  ('GA', 'hr.placements', 'detail'),
  ('GA', 'hr.placements', 'tambah'),
  ('GA', 'hr.placements', 'edit'),
  ('GA', 'hr.placements', 'hapus'),
  ('SPVGA', 'hr.placements', 'view'),
  ('SPVGA', 'hr.placements', 'detail'),
  ('SPVGA', 'hr.placements', 'tambah'),
  ('SPVGA', 'hr.placements', 'edit'),
  ('SPVGA', 'hr.placements', 'hapus'),
  ('ADM', 'hr.trainings', 'view'),
  ('ADM', 'hr.trainings', 'detail'),
  ('ADM', 'hr.trainings', 'tambah'),
  ('ADM', 'hr.trainings', 'edit'),
  ('ADM', 'hr.trainings', 'hapus'),
  ('ADMIN', 'hr.trainings', 'view'),
  ('ADMIN', 'hr.trainings', 'detail'),
  ('ADMIN', 'hr.trainings', 'tambah'),
  ('ADMIN', 'hr.trainings', 'edit'),
  ('ADMIN', 'hr.trainings', 'hapus'),
  ('GA', 'hr.trainings', 'view'),
  ('GA', 'hr.trainings', 'detail'),
  ('GA', 'hr.trainings', 'tambah'),
  ('GA', 'hr.trainings', 'edit'),
  ('GA', 'hr.trainings', 'hapus'),
  ('SPVGA', 'hr.trainings', 'view'),
  ('SPVGA', 'hr.trainings', 'detail'),
  ('SPVGA', 'hr.trainings', 'tambah'),
  ('SPVGA', 'hr.trainings', 'edit'),
  ('SPVGA', 'hr.trainings', 'hapus'),
  ('ADM', 'hr.achievements', 'view'),
  ('ADM', 'hr.achievements', 'detail'),
  ('ADM', 'hr.achievements', 'tambah'),
  ('ADM', 'hr.achievements', 'edit'),
  ('ADM', 'hr.achievements', 'hapus'),
  ('ADMIN', 'hr.achievements', 'view'),
  ('ADMIN', 'hr.achievements', 'detail'),
  ('ADMIN', 'hr.achievements', 'tambah'),
  ('ADMIN', 'hr.achievements', 'edit'),
  ('ADMIN', 'hr.achievements', 'hapus'),
  ('GA', 'hr.achievements', 'view'),
  ('GA', 'hr.achievements', 'detail'),
  ('GA', 'hr.achievements', 'tambah'),
  ('GA', 'hr.achievements', 'edit'),
  ('GA', 'hr.achievements', 'hapus'),
  ('SPVGA', 'hr.achievements', 'view'),
  ('SPVGA', 'hr.achievements', 'detail'),
  ('SPVGA', 'hr.achievements', 'tambah'),
  ('SPVGA', 'hr.achievements', 'edit'),
  ('SPVGA', 'hr.achievements', 'hapus'),
  ('MGR', 'hr.employees', 'view'),
  ('MGR', 'hr.employees', 'detail'),
  ('GM', 'hr.employees', 'view'),
  ('GM', 'hr.employees', 'detail'),
  ('DIR', 'hr.employees', 'view'),
  ('DIR', 'hr.employees', 'detail'),
  ('STAFF', 'hr.employees', 'view'),
  ('STAFF', 'hr.employees', 'detail'),
  ('ADM', 'hr.report.employee-list', 'view'),
  ('ADM', 'hr.report.employee-list', 'detail'),
  ('ADMIN', 'hr.report.employee-list', 'view'),
  ('ADMIN', 'hr.report.employee-list', 'detail'),
  ('GA', 'hr.report.employee-list', 'view'),
  ('GA', 'hr.report.employee-list', 'detail'),
  ('SPVGA', 'hr.report.employee-list', 'view'),
  ('SPVGA', 'hr.report.employee-list', 'detail')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Bump cache menu BFF agar profil di semua worker dimuat ulang.
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;

-- Verifikasi (read-only):
-- SELECT menu_key, label, group_label, route_path, sort_order FROM isf_auth.menu WHERE menu_key LIKE 'hr.%' ORDER BY sort_order;
-- SELECT role_id, menu_key, string_agg(action, ',' ORDER BY action) FROM isf_auth.role_menu_permission
-- WHERE menu_key IN ('hr.employees','hr.placements','hr.trainings','hr.achievements','hr.report.employee-list') GROUP BY 1,2 ORDER BY 2,1;
