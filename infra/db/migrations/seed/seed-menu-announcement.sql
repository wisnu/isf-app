-- Seed: menu Pengumuman (Pengaturan Akses) — portal ZAKAT
-- Portal: Zakat (isf_auth_zakat_dev untuk dev; prod lewat prosedur deploy). JANGAN cross-apply ke wakaf.
-- Fitur: docs/todos/2026-12-24-001-announcement
-- Tanggal: 2026-12-24
-- Prasyarat: infra/db/migrations/isf_auth/add-announcement.sql (tabel) — menu ini tidak butuh tabel,
-- tetapi endpoint admin butuh tabel tersebut.
-- Hanya role ADM (keputusan user); role lain ditambah admin lewat Role & Menu.
-- Setelah apply: logout + login (menus[] adalah snapshot sesi).
-- Tanpa BEGIN/COMMIT: di-\ir oleh legacy-migration/zakat/auth/14 (satu transaksi).
-- Apply manual: psql --single-transaction -f seed-menu-announcement.sql

-- 3-Way Consistency Check:
-- menu-keys.ts: appadmin.announcement      → [x]
-- routes.ts:    /appadmin/announcements    → [x]  (name appadmin-announcements, meta.menu_key)
-- menu.ts:      grup "Komunikasi"          → [x]
-- seed SQL:     [x] FILE INI


-- sort_order 940: setelah appadmin.branch.* (930–933).
INSERT INTO isf_auth.menu (menu_key, label, group_label, route_path, sort_order, status)
VALUES (
  'appadmin.announcement',
  'Pengumuman',
  'Komunikasi',
  '/appadmin/announcements',
  940,
  'A'
)
ON CONFLICT (menu_key) DO UPDATE SET
  label       = EXCLUDED.label,
  group_label = EXCLUDED.group_label,
  route_path  = EXCLUDED.route_path,
  sort_order  = EXCLUDED.sort_order,
  status      = EXCLUDED.status;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by)
SELECT 'ADM', 'appadmin.announcement', a.action, 'seed-announcement'
FROM (VALUES ('view'), ('tambah'), ('edit'), ('hapus')) AS a(action)
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

-- Bump cache menu BFF (S13) agar profil di semua worker dimuat ulang.
-- Dijaga to_regclass: tabel dibuat BFF, belum tentu ada saat migrasi legacy (auth DB baru).
DO $$
BEGIN
  IF to_regclass('isf_auth.menu_cache_version') IS NOT NULL THEN
    UPDATE isf_auth.menu_cache_version SET version = version + 1, updated_at = NOW();
  END IF;
END $$;

