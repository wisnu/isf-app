-- Seed: Hubungan Eksternal (`generalaffair` — Grup 2)
-- Portal: Zakat (`isf_auth_zakat_dev` / `isf_auth_zakat`) — JANGAN diterapkan ke portal wakaf.
-- Domain: generalaffair
-- Date: 2026-12-06
--
-- 3-Way Consistency Check:
--   menu-keys.ts: generalaffair.external-relations.region
--                 generalaffair.external-relations.islamic-org
--                 generalaffair.external-relations.news-agency
--   routes.ts:    /generalaffair/external-relations/regions
--                 /generalaffair/external-relations/islamic-organizations
--                 /generalaffair/external-relations/news-agencies
--   seed SQL:     [x] FILE INI
--
-- RBAC (Keputusan D2 = A, parity penuh legacy):
--   ADM, GA, SPVGA: view, tambah, edit, hapus untuk ketiga menu key.

BEGIN;

-- ── 1. Menu entries (isf_auth.menu) ───────────────────────────────────────────

INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES
  (
    'generalaffair.external-relations.region',
    'Perwakilan BPZIS & Kanwil',
    'Hubungan Eksternal',
    '/generalaffair/external-relations/regions',
    1011,
    'A'
  ),
  (
    'generalaffair.external-relations.islamic-org',
    'BAZNAS, FOZ & FORSIMTA',
    'Hubungan Eksternal',
    '/generalaffair/external-relations/islamic-organizations',
    1012,
    'A'
  ),
  (
    'generalaffair.external-relations.news-agency',
    'Kantor Berita',
    'Hubungan Eksternal',
    '/generalaffair/external-relations/news-agencies',
    1013,
    'A'
  )
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

-- ── 2. Role permissions (isf_auth.role_menu_permission) ───────────────────────

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action)
VALUES
  -- Perwakilan BPZIS & Kanwil
  ('ADM',   'generalaffair.external-relations.region', 'view'),
  ('ADM',   'generalaffair.external-relations.region', 'tambah'),
  ('ADM',   'generalaffair.external-relations.region', 'edit'),
  ('ADM',   'generalaffair.external-relations.region', 'hapus'),
  ('GA',    'generalaffair.external-relations.region', 'view'),
  ('GA',    'generalaffair.external-relations.region', 'tambah'),
  ('GA',    'generalaffair.external-relations.region', 'edit'),
  ('GA',    'generalaffair.external-relations.region', 'hapus'),
  ('SPVGA', 'generalaffair.external-relations.region', 'view'),
  ('SPVGA', 'generalaffair.external-relations.region', 'tambah'),
  ('SPVGA', 'generalaffair.external-relations.region', 'edit'),
  ('SPVGA', 'generalaffair.external-relations.region', 'hapus'),

  -- BAZNAS, FOZ & FORSIMTA
  ('ADM',   'generalaffair.external-relations.islamic-org', 'view'),
  ('ADM',   'generalaffair.external-relations.islamic-org', 'tambah'),
  ('ADM',   'generalaffair.external-relations.islamic-org', 'edit'),
  ('ADM',   'generalaffair.external-relations.islamic-org', 'hapus'),
  ('GA',    'generalaffair.external-relations.islamic-org', 'view'),
  ('GA',    'generalaffair.external-relations.islamic-org', 'tambah'),
  ('GA',    'generalaffair.external-relations.islamic-org', 'edit'),
  ('GA',    'generalaffair.external-relations.islamic-org', 'hapus'),
  ('SPVGA', 'generalaffair.external-relations.islamic-org', 'view'),
  ('SPVGA', 'generalaffair.external-relations.islamic-org', 'tambah'),
  ('SPVGA', 'generalaffair.external-relations.islamic-org', 'edit'),
  ('SPVGA', 'generalaffair.external-relations.islamic-org', 'hapus'),

  -- Kantor Berita
  ('ADM',   'generalaffair.external-relations.news-agency', 'view'),
  ('ADM',   'generalaffair.external-relations.news-agency', 'tambah'),
  ('ADM',   'generalaffair.external-relations.news-agency', 'edit'),
  ('ADM',   'generalaffair.external-relations.news-agency', 'hapus'),
  ('GA',    'generalaffair.external-relations.news-agency', 'view'),
  ('GA',    'generalaffair.external-relations.news-agency', 'tambah'),
  ('GA',    'generalaffair.external-relations.news-agency', 'edit'),
  ('GA',    'generalaffair.external-relations.news-agency', 'hapus'),
  ('SPVGA', 'generalaffair.external-relations.news-agency', 'view'),
  ('SPVGA', 'generalaffair.external-relations.news-agency', 'tambah'),
  ('SPVGA', 'generalaffair.external-relations.news-agency', 'edit'),
  ('SPVGA', 'generalaffair.external-relations.news-agency', 'hapus')
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- ── 3. Bump cache menu BFF ────────────────────────────────────────────────────

UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();

COMMIT;
