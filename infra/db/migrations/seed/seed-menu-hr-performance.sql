-- Seed: menu & izin Kinerja & Pengembangan (`hr` — Grup 8: Parameter, Bobot Unit, Target/Pencapaian, PPK/EDP, PA, Persetujuan, File Legal) — portal ZAKAT
-- Portal: Zakat (`isf_auth_zakat_dev` dulu, lalu `isf_auth_zakat`) — JANGAN diterapkan ke portal wakaf.
-- APPLY TO isf_auth_zakat_dev dulu; JANGAN wakaf.
-- Date: 2026-12-06  (tag [PERSONALIA-MIGRATION])
--
-- 3-Way Consistency Check:
--   menu-keys.ts : hr.performance.parameters, hr.performance.unit-weights, hr.performance.targets, hr.development.plans,
--                  hr.performance.appraisals, hr.performance.appraisal-reviews, hr.performance.legal-files
--   routes.ts    : /hr/performance/parameters, /hr/performance/unit-weights, /hr/performance/targets, /hr/development/plans,
--                  /hr/performance/appraisals, /hr/performance/appraisal-reviews, /hr/performance/legal-files
--   seed SQL     : [x] FILE INI
--
-- Keputusan terkunci (Grup 8): O2 — persetujuan PA oleh karyawan yang dinilai 1x final; HR (ADM/ADMIN/GA/SPVGA) TIDAK
--   mendapat `edit` pada hr.performance.appraisal-reviews (hanya view/detail). `edit` hanya STAFF/MGR/GM/DIR; kepemilikan
--   (yang dinilai = pengguna login) ditegakkan di api-python.
--   Parameter/bobot unit: tambah/edit/hapus hanya ADM/ADMIN/GA/SPVGA; SPVADM view/detail.
--   Target/PPK: HR penuh (view,detail,tambah,edit); STAFF/MGR/GM/DIR sama, tier akses data dibatasi di api-python.
--   PA: tambah (buat penilaian) = ADM/ADMIN/GA/SPVGA/MGR/GM/DIR; penilai harus atasan langsung/berjenjang atau HR, bukan diri sendiri.
--   File legal PA: edit (upload) hanya HR; STAFF/MGR/GM/DIR view/detail.
--   Slot legal Target/Pencapaian/PPK (`*_legal`): upload hanya HR (tier full) — ditegakkan api-python
--     (performance/_common.py require_legal_writer), walau STAFF/MGR/GM/DIR punya `edit` targets/plans (keputusan user 2026-12-06).
--   Role MGR/GM/DIR/STAFF berasal dari seed-roles-hr-parity.sql (prasyarat; tidak diubah di sini).
--   sort_order 1161-1167 (rentang Grup 8: 1161-1179).
-- Setelah apply: user logout + login (menus[] adalah snapshot sesi). Idempoten.

BEGIN;

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('hr.performance.parameters', 'Parameter Kinerja', 'HR / Kinerja & Pengembangan', '/hr/performance/parameters', 1161, 'A'),
  ('hr.performance.unit-weights', 'Bobot Parameter per Bidang Kerja', 'HR / Kinerja & Pengembangan', '/hr/performance/unit-weights', 1162, 'A'),
  ('hr.performance.targets', 'Sasaran Kerja & Pencapaian', 'HR / Kinerja & Pengembangan', '/hr/performance/targets', 1163, 'A'),
  ('hr.development.plans', 'Program Pengembangan Karyawan (PPK)', 'HR / Kinerja & Pengembangan', '/hr/development/plans', 1164, 'A'),
  ('hr.performance.appraisals', 'Penilaian Kinerja', 'HR / Kinerja & Pengembangan', '/hr/performance/appraisals', 1165, 'A'),
  ('hr.performance.appraisal-reviews', 'Persetujuan Penilaian Kinerja', 'HR / Kinerja & Pengembangan', '/hr/performance/appraisal-reviews', 1166, 'A'),
  ('hr.performance.legal-files', 'File Legal Penilaian Kinerja', 'HR / Kinerja & Pengembangan', '/hr/performance/legal-files', 1167, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  ('ADM', 'hr.performance.parameters', 'view'),
  ('ADM', 'hr.performance.parameters', 'detail'),
  ('ADM', 'hr.performance.parameters', 'tambah'),
  ('ADM', 'hr.performance.parameters', 'edit'),
  ('ADM', 'hr.performance.parameters', 'hapus'),
  ('ADMIN', 'hr.performance.parameters', 'view'),
  ('ADMIN', 'hr.performance.parameters', 'detail'),
  ('ADMIN', 'hr.performance.parameters', 'tambah'),
  ('ADMIN', 'hr.performance.parameters', 'edit'),
  ('ADMIN', 'hr.performance.parameters', 'hapus'),
  ('GA', 'hr.performance.parameters', 'view'),
  ('GA', 'hr.performance.parameters', 'detail'),
  ('GA', 'hr.performance.parameters', 'tambah'),
  ('GA', 'hr.performance.parameters', 'edit'),
  ('GA', 'hr.performance.parameters', 'hapus'),
  ('SPVGA', 'hr.performance.parameters', 'view'),
  ('SPVGA', 'hr.performance.parameters', 'detail'),
  ('SPVGA', 'hr.performance.parameters', 'tambah'),
  ('SPVGA', 'hr.performance.parameters', 'edit'),
  ('SPVGA', 'hr.performance.parameters', 'hapus'),
  ('ADM', 'hr.performance.unit-weights', 'view'),
  ('ADM', 'hr.performance.unit-weights', 'detail'),
  ('ADM', 'hr.performance.unit-weights', 'tambah'),
  ('ADM', 'hr.performance.unit-weights', 'edit'),
  ('ADM', 'hr.performance.unit-weights', 'hapus'),
  ('ADMIN', 'hr.performance.unit-weights', 'view'),
  ('ADMIN', 'hr.performance.unit-weights', 'detail'),
  ('ADMIN', 'hr.performance.unit-weights', 'tambah'),
  ('ADMIN', 'hr.performance.unit-weights', 'edit'),
  ('ADMIN', 'hr.performance.unit-weights', 'hapus'),
  ('GA', 'hr.performance.unit-weights', 'view'),
  ('GA', 'hr.performance.unit-weights', 'detail'),
  ('GA', 'hr.performance.unit-weights', 'tambah'),
  ('GA', 'hr.performance.unit-weights', 'edit'),
  ('GA', 'hr.performance.unit-weights', 'hapus'),
  ('SPVGA', 'hr.performance.unit-weights', 'view'),
  ('SPVGA', 'hr.performance.unit-weights', 'detail'),
  ('SPVGA', 'hr.performance.unit-weights', 'tambah'),
  ('SPVGA', 'hr.performance.unit-weights', 'edit'),
  ('SPVGA', 'hr.performance.unit-weights', 'hapus'),
  ('SPVADM', 'hr.performance.parameters', 'view'),
  ('SPVADM', 'hr.performance.parameters', 'detail'),
  ('SPVADM', 'hr.performance.unit-weights', 'view'),
  ('SPVADM', 'hr.performance.unit-weights', 'detail'),
  ('ADM', 'hr.performance.targets', 'view'),
  ('ADM', 'hr.performance.targets', 'detail'),
  ('ADM', 'hr.performance.targets', 'tambah'),
  ('ADM', 'hr.performance.targets', 'edit'),
  ('ADMIN', 'hr.performance.targets', 'view'),
  ('ADMIN', 'hr.performance.targets', 'detail'),
  ('ADMIN', 'hr.performance.targets', 'tambah'),
  ('ADMIN', 'hr.performance.targets', 'edit'),
  ('GA', 'hr.performance.targets', 'view'),
  ('GA', 'hr.performance.targets', 'detail'),
  ('GA', 'hr.performance.targets', 'tambah'),
  ('GA', 'hr.performance.targets', 'edit'),
  ('SPVGA', 'hr.performance.targets', 'view'),
  ('SPVGA', 'hr.performance.targets', 'detail'),
  ('SPVGA', 'hr.performance.targets', 'tambah'),
  ('SPVGA', 'hr.performance.targets', 'edit'),
  ('STAFF', 'hr.performance.targets', 'view'),
  ('STAFF', 'hr.performance.targets', 'detail'),
  ('STAFF', 'hr.performance.targets', 'tambah'),
  ('STAFF', 'hr.performance.targets', 'edit'),
  ('MGR', 'hr.performance.targets', 'view'),
  ('MGR', 'hr.performance.targets', 'detail'),
  ('MGR', 'hr.performance.targets', 'tambah'),
  ('MGR', 'hr.performance.targets', 'edit'),
  ('GM', 'hr.performance.targets', 'view'),
  ('GM', 'hr.performance.targets', 'detail'),
  ('GM', 'hr.performance.targets', 'tambah'),
  ('GM', 'hr.performance.targets', 'edit'),
  ('DIR', 'hr.performance.targets', 'view'),
  ('DIR', 'hr.performance.targets', 'detail'),
  ('DIR', 'hr.performance.targets', 'tambah'),
  ('DIR', 'hr.performance.targets', 'edit'),
  ('ADM', 'hr.development.plans', 'view'),
  ('ADM', 'hr.development.plans', 'detail'),
  ('ADM', 'hr.development.plans', 'tambah'),
  ('ADM', 'hr.development.plans', 'edit'),
  ('ADMIN', 'hr.development.plans', 'view'),
  ('ADMIN', 'hr.development.plans', 'detail'),
  ('ADMIN', 'hr.development.plans', 'tambah'),
  ('ADMIN', 'hr.development.plans', 'edit'),
  ('GA', 'hr.development.plans', 'view'),
  ('GA', 'hr.development.plans', 'detail'),
  ('GA', 'hr.development.plans', 'tambah'),
  ('GA', 'hr.development.plans', 'edit'),
  ('SPVGA', 'hr.development.plans', 'view'),
  ('SPVGA', 'hr.development.plans', 'detail'),
  ('SPVGA', 'hr.development.plans', 'tambah'),
  ('SPVGA', 'hr.development.plans', 'edit'),
  ('STAFF', 'hr.development.plans', 'view'),
  ('STAFF', 'hr.development.plans', 'detail'),
  ('STAFF', 'hr.development.plans', 'tambah'),
  ('STAFF', 'hr.development.plans', 'edit'),
  ('MGR', 'hr.development.plans', 'view'),
  ('MGR', 'hr.development.plans', 'detail'),
  ('MGR', 'hr.development.plans', 'tambah'),
  ('MGR', 'hr.development.plans', 'edit'),
  ('GM', 'hr.development.plans', 'view'),
  ('GM', 'hr.development.plans', 'detail'),
  ('GM', 'hr.development.plans', 'tambah'),
  ('GM', 'hr.development.plans', 'edit'),
  ('DIR', 'hr.development.plans', 'view'),
  ('DIR', 'hr.development.plans', 'detail'),
  ('DIR', 'hr.development.plans', 'tambah'),
  ('DIR', 'hr.development.plans', 'edit'),
  ('ADM', 'hr.performance.appraisals', 'view'),
  ('ADM', 'hr.performance.appraisals', 'detail'),
  ('ADM', 'hr.performance.appraisals', 'tambah'),
  ('ADMIN', 'hr.performance.appraisals', 'view'),
  ('ADMIN', 'hr.performance.appraisals', 'detail'),
  ('ADMIN', 'hr.performance.appraisals', 'tambah'),
  ('GA', 'hr.performance.appraisals', 'view'),
  ('GA', 'hr.performance.appraisals', 'detail'),
  ('GA', 'hr.performance.appraisals', 'tambah'),
  ('SPVGA', 'hr.performance.appraisals', 'view'),
  ('SPVGA', 'hr.performance.appraisals', 'detail'),
  ('SPVGA', 'hr.performance.appraisals', 'tambah'),
  ('MGR', 'hr.performance.appraisals', 'view'),
  ('MGR', 'hr.performance.appraisals', 'detail'),
  ('MGR', 'hr.performance.appraisals', 'tambah'),
  ('GM', 'hr.performance.appraisals', 'view'),
  ('GM', 'hr.performance.appraisals', 'detail'),
  ('GM', 'hr.performance.appraisals', 'tambah'),
  ('DIR', 'hr.performance.appraisals', 'view'),
  ('DIR', 'hr.performance.appraisals', 'detail'),
  ('DIR', 'hr.performance.appraisals', 'tambah'),
  ('ADM', 'hr.performance.appraisal-reviews', 'view'),
  ('ADM', 'hr.performance.appraisal-reviews', 'detail'),
  ('ADMIN', 'hr.performance.appraisal-reviews', 'view'),
  ('ADMIN', 'hr.performance.appraisal-reviews', 'detail'),
  ('GA', 'hr.performance.appraisal-reviews', 'view'),
  ('GA', 'hr.performance.appraisal-reviews', 'detail'),
  ('SPVGA', 'hr.performance.appraisal-reviews', 'view'),
  ('SPVGA', 'hr.performance.appraisal-reviews', 'detail'),
  ('MGR', 'hr.performance.appraisal-reviews', 'view'),
  ('MGR', 'hr.performance.appraisal-reviews', 'detail'),
  ('GM', 'hr.performance.appraisal-reviews', 'view'),
  ('GM', 'hr.performance.appraisal-reviews', 'detail'),
  ('DIR', 'hr.performance.appraisal-reviews', 'view'),
  ('DIR', 'hr.performance.appraisal-reviews', 'detail'),
  ('STAFF', 'hr.performance.appraisal-reviews', 'view'),
  ('STAFF', 'hr.performance.appraisal-reviews', 'detail'),
  ('STAFF', 'hr.performance.appraisal-reviews', 'edit'),
  ('MGR', 'hr.performance.appraisal-reviews', 'edit'),
  ('GM', 'hr.performance.appraisal-reviews', 'edit'),
  ('DIR', 'hr.performance.appraisal-reviews', 'edit'),
  ('ADM', 'hr.performance.legal-files', 'view'),
  ('ADM', 'hr.performance.legal-files', 'detail'),
  ('ADM', 'hr.performance.legal-files', 'edit'),
  ('ADMIN', 'hr.performance.legal-files', 'view'),
  ('ADMIN', 'hr.performance.legal-files', 'detail'),
  ('ADMIN', 'hr.performance.legal-files', 'edit'),
  ('GA', 'hr.performance.legal-files', 'view'),
  ('GA', 'hr.performance.legal-files', 'detail'),
  ('GA', 'hr.performance.legal-files', 'edit'),
  ('SPVGA', 'hr.performance.legal-files', 'view'),
  ('SPVGA', 'hr.performance.legal-files', 'detail'),
  ('SPVGA', 'hr.performance.legal-files', 'edit'),
  ('STAFF', 'hr.performance.legal-files', 'view'),
  ('STAFF', 'hr.performance.legal-files', 'detail'),
  ('MGR', 'hr.performance.legal-files', 'view'),
  ('MGR', 'hr.performance.legal-files', 'detail'),
  ('GM', 'hr.performance.legal-files', 'view'),
  ('GM', 'hr.performance.legal-files', 'detail'),
  ('DIR', 'hr.performance.legal-files', 'view'),
  ('DIR', 'hr.performance.legal-files', 'detail')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Bump cache menu BFF agar profil di semua worker dimuat ulang.
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;

-- Verifikasi (read-only):
-- SELECT menu_key, label, group_label, route_path, sort_order FROM isf_auth.menu WHERE menu_key LIKE 'hr.performance.%' OR menu_key = 'hr.development.plans' ORDER BY sort_order;
-- SELECT role_id, menu_key, string_agg(action, ',' ORDER BY action) FROM isf_auth.role_menu_permission
-- WHERE menu_key LIKE 'hr.performance.%' OR menu_key = 'hr.development.plans' GROUP BY 1,2 ORDER BY 2,1;
-- Harus 0 baris (HR tidak boleh edit appraisal-reviews):
-- SELECT role_id FROM isf_auth.role_menu_permission WHERE menu_key='hr.performance.appraisal-reviews' AND action='edit' AND role_id IN ('ADM','ADMIN','GA','SPVGA','SPVADM');
