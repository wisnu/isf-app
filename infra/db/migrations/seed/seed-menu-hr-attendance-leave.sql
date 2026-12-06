-- Seed: menu & izin Kehadiran, Cuti Kerja & Laporan Absensi (`hr` — Grup 6) — portal ZAKAT
-- Portal: Zakat (`isf_auth_zakat_dev` dulu, lalu `isf_auth_zakat`) — JANGAN diterapkan ke portal wakaf.
-- APPLY TO isf_auth_zakat_dev dulu; JANGAN wakaf. Prasyarat: role STAFF/MGR/GM/DIR (seed-roles-hr-parity.sql).
-- Date: 2026-12-06  (tag [PERSONALIA-MIGRATION])
--
-- Keputusan terkunci (AGENT-BRIEF): O1/K5 — STAFF hanya self-service (clock, request, history, list own-only);
--   O3/K8 — review & aktivasi cuti dua tahap; O9 — QAC hanya view laporan rekap absensi.
--   sort_order 1121–1130 (rentang Grup 6: 1121–1139; sisa 1131–1139 dicadangkan).
--   Aksi valid: view/tambah/edit/hapus/detail (tidak ada `export`; export laporan memakai `view`).
--
-- ============================================================================
-- DAFTAR FINAL menu_key & route_path (dipakai UI / BFF — harus sinkron dengan menu-keys.ts & routes.ts)
-- ----------------------------------------------------------------------------
--   menu_key                      | route_path                  | group_label      | sort_order | aksi (ADM/GA/SPVGA)
--   hr.attendance.clock           | /hr/attendance/clock        | HR / Kehadiran   | 1121       | view, tambah
--   hr.attendance.list            | /hr/attendance/list         | HR / Kehadiran   | 1122       | view, detail, edit
--   hr.attendance.manual          | /hr/attendance/manual       | HR / Kehadiran   | 1123       | view, tambah, edit
--   hr.attendance.import          | /hr/attendance/import       | HR / Kehadiran   | 1124       | view, tambah
--   hr.leave.quota                | /hr/leave/quotas            | HR / Cuti Kerja  | 1125       | view, tambah, edit
--   hr.leave.request              | /hr/leave/requests/new      | HR / Cuti Kerja  | 1126       | view, tambah
--   hr.leave.review               | /hr/leave/review            | HR / Cuti Kerja  | 1127       | view, detail, edit
--   hr.leave.activation           | /hr/leave/activation        | HR / Cuti Kerja  | 1128       | view, detail, edit
--   hr.leave.history              | /hr/leave/history           | HR / Cuti Kerja  | 1129       | view, detail
--   hr.report.attendance-recap    | /hr/report/attendance-recap | HR / Laporan     | 1130       | view
--
-- 3-Way Consistency Check:
--   menu-keys.ts : hr.attendance.clock, hr.attendance.list, hr.attendance.manual, hr.attendance.import,
--                  hr.leave.quota, hr.leave.request, hr.leave.review, hr.leave.activation, hr.leave.history,
--                  hr.report.attendance-recap
--   routes.ts    : route_path di tabel di atas (meta.menu_key wajib sama dengan menu_key)
--   seed SQL     : [x] FILE INI
--
-- Matriks izin per role:
--   ADM, ADMIN, GA, SPVGA : seluruh 10 menu, aksi penuh sesuai tabel di atas (tanpa hapus).
--                    (ADMIN ditambahkan 2026-12-06 atas keputusan user, selaras Grup 5 & 7.)
--   QAC            : hr.report.attendance-recap (view) saja.
--   STAFF          : hr.attendance.clock (view, tambah); hr.attendance.list (view, detail; own-only di BFF/API);
--                    hr.leave.request (view, tambah); hr.leave.history (view, detail; own-only).
--   MGR, GM, DIR   : hr.leave.review (view, detail, edit); hr.leave.request (view, tambah);
--                    hr.leave.history (view, detail) — hanya bawahan (supervisorid) di BFF/API.
--
-- Setelah apply: user logout + login (menus[] adalah snapshot sesi). Idempoten.
-- ============================================================================

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('hr.attendance.clock',        'Absensi Harian',                 'HR / Kehadiran',  '/hr/attendance/clock',        1121, 'A'),
  ('hr.attendance.list',         'Daftar & Rekap Kehadiran',       'HR / Kehadiran',  '/hr/attendance/list',         1122, 'A'),
  ('hr.attendance.manual',       'Absensi Manual HRD',             'HR / Kehadiran',  '/hr/attendance/manual',       1123, 'A'),
  ('hr.attendance.import',       'Import Absensi Excel',           'HR / Kehadiran',  '/hr/attendance/import',       1124, 'A'),
  ('hr.leave.quota',             'Plafond & Tutup Tahun Cuti',     'HR / Cuti Kerja', '/hr/leave/quotas',            1125, 'A'),
  ('hr.leave.request',           'Pengajuan Cuti Kerja',           'HR / Cuti Kerja', '/hr/leave/requests/new',      1126, 'A'),
  ('hr.leave.review',            'Tinjauan Pengajuan Cuti',        'HR / Cuti Kerja', '/hr/leave/review',            1127, 'A'),
  ('hr.leave.activation',        'Aktivasi Cuti Kerja',            'HR / Cuti Kerja', '/hr/leave/activation',        1128, 'A'),
  ('hr.leave.history',           'Riwayat Cuti Kerja',             'HR / Cuti Kerja', '/hr/leave/history',           1129, 'A'),
  ('hr.report.attendance-recap', 'Laporan Rekapitulasi Absensi',   'HR / Laporan',    '/hr/report/attendance-recap', 1130, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  -- ADM / GA / SPVGA: penuh
  ('ADM', 'hr.attendance.clock', 'view'),
  ('ADM', 'hr.attendance.clock', 'tambah'),
  ('ADM', 'hr.attendance.list', 'view'),
  ('ADM', 'hr.attendance.list', 'detail'),
  ('ADM', 'hr.attendance.list', 'edit'),
  ('ADM', 'hr.attendance.manual', 'view'),
  ('ADM', 'hr.attendance.manual', 'tambah'),
  ('ADM', 'hr.attendance.manual', 'edit'),
  ('ADM', 'hr.attendance.import', 'view'),
  ('ADM', 'hr.attendance.import', 'tambah'),
  ('ADM', 'hr.leave.quota', 'view'),
  ('ADM', 'hr.leave.quota', 'tambah'),
  ('ADM', 'hr.leave.quota', 'edit'),
  ('ADM', 'hr.leave.request', 'view'),
  ('ADM', 'hr.leave.request', 'tambah'),
  ('ADM', 'hr.leave.review', 'view'),
  ('ADM', 'hr.leave.review', 'detail'),
  ('ADM', 'hr.leave.review', 'edit'),
  ('ADM', 'hr.leave.activation', 'view'),
  ('ADM', 'hr.leave.activation', 'detail'),
  ('ADM', 'hr.leave.activation', 'edit'),
  ('ADM', 'hr.leave.history', 'view'),
  ('ADM', 'hr.leave.history', 'detail'),
  ('ADM', 'hr.report.attendance-recap', 'view'),
  -- ADMIN: sama dengan ADM (keputusan user 2026-12-06, selaras Grup 5 & 7)
  ('ADMIN', 'hr.attendance.clock', 'view'),
  ('ADMIN', 'hr.attendance.clock', 'tambah'),
  ('ADMIN', 'hr.attendance.list', 'view'),
  ('ADMIN', 'hr.attendance.list', 'detail'),
  ('ADMIN', 'hr.attendance.list', 'edit'),
  ('ADMIN', 'hr.attendance.manual', 'view'),
  ('ADMIN', 'hr.attendance.manual', 'tambah'),
  ('ADMIN', 'hr.attendance.manual', 'edit'),
  ('ADMIN', 'hr.attendance.import', 'view'),
  ('ADMIN', 'hr.attendance.import', 'tambah'),
  ('ADMIN', 'hr.leave.quota', 'view'),
  ('ADMIN', 'hr.leave.quota', 'tambah'),
  ('ADMIN', 'hr.leave.quota', 'edit'),
  ('ADMIN', 'hr.leave.request', 'view'),
  ('ADMIN', 'hr.leave.request', 'tambah'),
  ('ADMIN', 'hr.leave.review', 'view'),
  ('ADMIN', 'hr.leave.review', 'detail'),
  ('ADMIN', 'hr.leave.review', 'edit'),
  ('ADMIN', 'hr.leave.activation', 'view'),
  ('ADMIN', 'hr.leave.activation', 'detail'),
  ('ADMIN', 'hr.leave.activation', 'edit'),
  ('ADMIN', 'hr.leave.history', 'view'),
  ('ADMIN', 'hr.leave.history', 'detail'),
  ('ADMIN', 'hr.report.attendance-recap', 'view'),
  ('GA', 'hr.attendance.clock', 'view'),
  ('GA', 'hr.attendance.clock', 'tambah'),
  ('GA', 'hr.attendance.list', 'view'),
  ('GA', 'hr.attendance.list', 'detail'),
  ('GA', 'hr.attendance.list', 'edit'),
  ('GA', 'hr.attendance.manual', 'view'),
  ('GA', 'hr.attendance.manual', 'tambah'),
  ('GA', 'hr.attendance.manual', 'edit'),
  ('GA', 'hr.attendance.import', 'view'),
  ('GA', 'hr.attendance.import', 'tambah'),
  ('GA', 'hr.leave.quota', 'view'),
  ('GA', 'hr.leave.quota', 'tambah'),
  ('GA', 'hr.leave.quota', 'edit'),
  ('GA', 'hr.leave.request', 'view'),
  ('GA', 'hr.leave.request', 'tambah'),
  ('GA', 'hr.leave.review', 'view'),
  ('GA', 'hr.leave.review', 'detail'),
  ('GA', 'hr.leave.review', 'edit'),
  ('GA', 'hr.leave.activation', 'view'),
  ('GA', 'hr.leave.activation', 'detail'),
  ('GA', 'hr.leave.activation', 'edit'),
  ('GA', 'hr.leave.history', 'view'),
  ('GA', 'hr.leave.history', 'detail'),
  ('GA', 'hr.report.attendance-recap', 'view'),
  ('SPVGA', 'hr.attendance.clock', 'view'),
  ('SPVGA', 'hr.attendance.clock', 'tambah'),
  ('SPVGA', 'hr.attendance.list', 'view'),
  ('SPVGA', 'hr.attendance.list', 'detail'),
  ('SPVGA', 'hr.attendance.list', 'edit'),
  ('SPVGA', 'hr.attendance.manual', 'view'),
  ('SPVGA', 'hr.attendance.manual', 'tambah'),
  ('SPVGA', 'hr.attendance.manual', 'edit'),
  ('SPVGA', 'hr.attendance.import', 'view'),
  ('SPVGA', 'hr.attendance.import', 'tambah'),
  ('SPVGA', 'hr.leave.quota', 'view'),
  ('SPVGA', 'hr.leave.quota', 'tambah'),
  ('SPVGA', 'hr.leave.quota', 'edit'),
  ('SPVGA', 'hr.leave.request', 'view'),
  ('SPVGA', 'hr.leave.request', 'tambah'),
  ('SPVGA', 'hr.leave.review', 'view'),
  ('SPVGA', 'hr.leave.review', 'detail'),
  ('SPVGA', 'hr.leave.review', 'edit'),
  ('SPVGA', 'hr.leave.activation', 'view'),
  ('SPVGA', 'hr.leave.activation', 'detail'),
  ('SPVGA', 'hr.leave.activation', 'edit'),
  ('SPVGA', 'hr.leave.history', 'view'),
  ('SPVGA', 'hr.leave.history', 'detail'),
  ('SPVGA', 'hr.report.attendance-recap', 'view'),
  -- QAC: laporan rekap absensi saja (O9)
  ('QAC', 'hr.report.attendance-recap', 'view'),
  -- STAFF: self-service (K5); own-only ditegakkan di BFF/API
  ('STAFF', 'hr.attendance.clock', 'view'),
  ('STAFF', 'hr.attendance.clock', 'tambah'),
  ('STAFF', 'hr.attendance.list', 'view'),
  ('STAFF', 'hr.attendance.list', 'detail'),
  ('STAFF', 'hr.leave.request', 'view'),
  ('STAFF', 'hr.leave.request', 'tambah'),
  ('STAFF', 'hr.leave.history', 'view'),
  ('STAFF', 'hr.leave.history', 'detail'),
  -- MGR / GM / DIR: tinjauan bawahan + pengajuan + riwayat
  ('MGR', 'hr.leave.review', 'view'),
  ('MGR', 'hr.leave.review', 'detail'),
  ('MGR', 'hr.leave.review', 'edit'),
  ('MGR', 'hr.leave.request', 'view'),
  ('MGR', 'hr.leave.request', 'tambah'),
  ('MGR', 'hr.leave.history', 'view'),
  ('MGR', 'hr.leave.history', 'detail'),
  ('GM', 'hr.leave.review', 'view'),
  ('GM', 'hr.leave.review', 'detail'),
  ('GM', 'hr.leave.review', 'edit'),
  ('GM', 'hr.leave.request', 'view'),
  ('GM', 'hr.leave.request', 'tambah'),
  ('GM', 'hr.leave.history', 'view'),
  ('GM', 'hr.leave.history', 'detail'),
  ('DIR', 'hr.leave.review', 'view'),
  ('DIR', 'hr.leave.review', 'detail'),
  ('DIR', 'hr.leave.review', 'edit'),
  ('DIR', 'hr.leave.request', 'view'),
  ('DIR', 'hr.leave.request', 'tambah'),
  ('DIR', 'hr.leave.history', 'view'),
  ('DIR', 'hr.leave.history', 'detail')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Bump cache menu BFF agar profil di semua worker dimuat ulang.
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;

-- Verifikasi (read-only):
-- SELECT menu_key, label, group_label, route_path, sort_order FROM isf_auth.menu WHERE menu_key LIKE 'hr.attendance.%' OR menu_key LIKE 'hr.leave.%' OR menu_key = 'hr.report.attendance-recap' ORDER BY sort_order;
-- SELECT role_id, menu_key, string_agg(action, ',' ORDER BY action) FROM isf_auth.role_menu_permission
-- WHERE menu_key LIKE 'hr.attendance.%' OR menu_key LIKE 'hr.leave.%' OR menu_key = 'hr.report.attendance-recap' GROUP BY 1,2 ORDER BY 2,1;
