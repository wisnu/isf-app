-- Seed: menu & izin Parameter Organisasi & Master HR (`hr` — Grup 4) — portal ZAKAT
-- Portal: Zakat (`isf_auth_zakat_dev` dulu, lalu `isf_auth_zakat`) — JANGAN diterapkan ke portal wakaf.
-- Date: 2026-12-06  (tag [PERSONALIA-MIGRATION])
--
-- 3-Way Consistency Check:
--   menu-keys.ts : hr.master.work-unit, hr.master.position, hr.master.work-unit-position,
--                  hr.parameter.work-hours, hr.parameter.attendance-codes
--   routes.ts    : /hr/master/work-units, /hr/master/positions, /hr/master/work-unit-positions,
--                  /hr/parameter/work-hours, /hr/parameter/attendance-codes
--   seed SQL     : [x] FILE INI
--
-- Keputusan: O2/K7 — mutasi master (tambah/edit/hapus/aktif/nonaktif/jobdesk) hanya ADM;
--   GA/SPVGA/SPVADM view-only pada master. Jam Kerja: ADM/GA/SPVGA/SPVADM boleh edit.
--   Kode Absensi: ADM/GA/SPVGA penuh. `hr.master.login-mapping` DIHAPUS dari rencana (K7:
--   pemetaan login via appadmin/users, hanya ADM). sort_order 1101–1105.
-- Aksi `detail` ikut diberikan agar GET /{id} & download jobdesk lolos `require_menu(..., "detail")`.
-- Setelah apply: user logout + login (menus[] adalah snapshot sesi). Idempoten.

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('hr.master.work-unit', 'Bidang Kerja', 'HR / Master', '/hr/master/work-units', 1101, 'A'),
  ('hr.master.position', 'Level Jabatan', 'HR / Master', '/hr/master/positions', 1102, 'A'),
  ('hr.master.work-unit-position', 'Jabatan Bidang Kerja', 'HR / Master', '/hr/master/work-unit-positions', 1103, 'A'),
  ('hr.parameter.work-hours', 'Jam Kerja', 'HR / Parameter', '/hr/parameter/work-hours', 1104, 'A'),
  ('hr.parameter.attendance-codes', 'Kode Absensi', 'HR / Parameter', '/hr/parameter/attendance-codes', 1105, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  ('ADM', 'hr.master.work-unit', 'view'),
  ('ADM', 'hr.master.work-unit', 'detail'),
  ('ADM', 'hr.master.work-unit', 'tambah'),
  ('ADM', 'hr.master.work-unit', 'edit'),
  ('ADM', 'hr.master.work-unit', 'hapus'),
  ('GA', 'hr.master.work-unit', 'view'),
  ('GA', 'hr.master.work-unit', 'detail'),
  ('SPVGA', 'hr.master.work-unit', 'view'),
  ('SPVGA', 'hr.master.work-unit', 'detail'),
  ('SPVADM', 'hr.master.work-unit', 'view'),
  ('SPVADM', 'hr.master.work-unit', 'detail'),
  ('ADM', 'hr.master.position', 'view'),
  ('ADM', 'hr.master.position', 'detail'),
  ('ADM', 'hr.master.position', 'tambah'),
  ('ADM', 'hr.master.position', 'edit'),
  ('ADM', 'hr.master.position', 'hapus'),
  ('GA', 'hr.master.position', 'view'),
  ('GA', 'hr.master.position', 'detail'),
  ('SPVGA', 'hr.master.position', 'view'),
  ('SPVGA', 'hr.master.position', 'detail'),
  ('SPVADM', 'hr.master.position', 'view'),
  ('SPVADM', 'hr.master.position', 'detail'),
  ('ADM', 'hr.master.work-unit-position', 'view'),
  ('ADM', 'hr.master.work-unit-position', 'detail'),
  ('ADM', 'hr.master.work-unit-position', 'tambah'),
  ('ADM', 'hr.master.work-unit-position', 'edit'),
  ('ADM', 'hr.master.work-unit-position', 'hapus'),
  ('GA', 'hr.master.work-unit-position', 'view'),
  ('GA', 'hr.master.work-unit-position', 'detail'),
  ('SPVGA', 'hr.master.work-unit-position', 'view'),
  ('SPVGA', 'hr.master.work-unit-position', 'detail'),
  ('SPVADM', 'hr.master.work-unit-position', 'view'),
  ('SPVADM', 'hr.master.work-unit-position', 'detail'),
  ('ADM', 'hr.parameter.work-hours', 'view'),
  ('ADM', 'hr.parameter.work-hours', 'detail'),
  ('ADM', 'hr.parameter.work-hours', 'edit'),
  ('GA', 'hr.parameter.work-hours', 'view'),
  ('GA', 'hr.parameter.work-hours', 'detail'),
  ('GA', 'hr.parameter.work-hours', 'edit'),
  ('SPVGA', 'hr.parameter.work-hours', 'view'),
  ('SPVGA', 'hr.parameter.work-hours', 'detail'),
  ('SPVGA', 'hr.parameter.work-hours', 'edit'),
  ('SPVADM', 'hr.parameter.work-hours', 'view'),
  ('SPVADM', 'hr.parameter.work-hours', 'detail'),
  ('SPVADM', 'hr.parameter.work-hours', 'edit'),
  ('ADM', 'hr.parameter.attendance-codes', 'view'),
  ('ADM', 'hr.parameter.attendance-codes', 'detail'),
  ('ADM', 'hr.parameter.attendance-codes', 'tambah'),
  ('ADM', 'hr.parameter.attendance-codes', 'edit'),
  ('ADM', 'hr.parameter.attendance-codes', 'hapus'),
  ('GA', 'hr.parameter.attendance-codes', 'view'),
  ('GA', 'hr.parameter.attendance-codes', 'detail'),
  ('GA', 'hr.parameter.attendance-codes', 'tambah'),
  ('GA', 'hr.parameter.attendance-codes', 'edit'),
  ('GA', 'hr.parameter.attendance-codes', 'hapus'),
  ('SPVGA', 'hr.parameter.attendance-codes', 'view'),
  ('SPVGA', 'hr.parameter.attendance-codes', 'detail'),
  ('SPVGA', 'hr.parameter.attendance-codes', 'tambah'),
  ('SPVGA', 'hr.parameter.attendance-codes', 'edit'),
  ('SPVGA', 'hr.parameter.attendance-codes', 'hapus')
ON CONFLICT DO NOTHING;

COMMIT;
