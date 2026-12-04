-- Seed: Dashboard Konsolidasi (dashboard.consolidated) — PORTAL WAKAF
-- Portal: Wakaf SAJA (isf_auth_wakaf). Zakat: seed-menu-dashboard-consolidated.sql (terpisah).
-- Fitur: docs/todos/2026-12-04-005-dashboard-consolidation/specs.md §3.1, §3.7, § Wakaf
-- Tanggal: 2026-12-04
--
-- 3-Way Consistency Check (apps_wakaf/web-vue):
--   menu-keys.ts : 'dashboard.consolidated'                                    [x]
--   routes.ts    : /dashboard/consolidated (name dashboard-consolidated,
--                  meta.menu_key 'dashboard.consolidated', meta.branch_access 'all') [x]
--   menu.ts      : item 'Konsolidasi' (branch_access 'all')                    [x]
--   BFF          : apps_wakaf/bff-api/app/modules/finance/dashboard.py
--                  require_menu('dashboard.consolidated', action='view') + branch_access='all' [x]
--   seed SQL     : FILE INI                                                     [x]
--
-- Gerbang akses = menu ini DAN session branch_access='all' (dicek BFF). Role yang
-- diberi menu tetapi user-nya single-branch tetap ditolak 403 BRANCH_DENIED.
-- Hanya aksi 'view' (dashboard read-only).
--
-- Skema isf_auth_wakaf dicek read-only 2026-12-04: isf_auth.role_menu sudah tidak ada;
-- role_menu_permission UNIQUE (role_id, menu_key, action); menu_cache_version ada;
-- role ADM/SPVADM/SPVKEU/SPVACC sudah punya baris role_menu_permission.
-- Efektif setelah user logout + login (menus[] snapshot saat login).
--
-- Apply (JANGAN otomatis; kredensial dari infra/.env):
--   psql "$ISF_AUTH_DATABASE_URL_WAKAF" -f infra/db/migrations/seed/seed-menu-dashboard-consolidated-wakaf.sql
-- Prasyarat urutan deploy: dwh/v_dashboard_branch.sql di mziss_wakaf → report-api → BFF → seed → web-vue.
-- Idempoten: aman dijalankan ulang.

BEGIN;

-- ── PART 1: Menu ────────────────────────────────────────────────────────────
INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  ('dashboard.consolidated', 'Dashboard Konsolidasi', 'Dashboard', '/dashboard/consolidated', 15, 'A')
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

-- ── PART 2: Role permissions (view saja) ────────────────────────────────────
-- Roles (keputusan user 2026-12-04, Q2): ADM, SPVADM, SPVKEU, SPVACC — tanpa role baru.
INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by)
VALUES
  ('ADM',    'dashboard.consolidated', 'view', 'seed'),
  ('SPVADM', 'dashboard.consolidated', 'view', 'seed'),
  ('SPVKEU', 'dashboard.consolidated', 'view', 'seed'),
  ('SPVACC', 'dashboard.consolidated', 'view', 'seed')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Bump cache menu BFF (S13) agar semua worker memuat ulang (trigger juga menangkap ini).
UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;

-- Verifikasi:
-- SELECT role_id, action FROM isf_auth.role_menu_permission
-- WHERE menu_key = 'dashboard.consolidated' ORDER BY role_id;
