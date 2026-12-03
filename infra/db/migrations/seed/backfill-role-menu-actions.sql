-- =============================================================================
-- Backfill isf_auth.role_menu_permission: tambah/edit/hapus/detail
-- =============================================================================
-- Konteks: BFF `require_menu` kini mengecek action sesuai HTTP method
--   GET→view, POST→tambah, PUT/PATCH→edit, DELETE→hapus
-- (sebelumnya semua method cukup 'view'). Agar perilaku hari ini dipertahankan,
-- setiap (role_id, menu_key) yang sudah punya 'view' diberi juga
-- tambah/edit/hapus/detail. Admin dapat mencabut aksi tulis per role setelahnya
-- lewat halaman Role-Menu (appadmin.role_menu).
--
-- Berlaku untuk KEDUA auth DB (schema identik):
--   isf_auth_zakat, isf_auth_wakaf
--
-- Idempoten: ON CONFLICT (role_id, menu_key, action) DO NOTHING — aman
-- dijalankan berulang; baris yang sudah ada tidak diubah.
--
-- Pakai:
--   psql "$ISF_AUTH_DATABASE_URL_ZAKAT" -v ON_ERROR_STOP=1 -f backfill-role-menu-actions.sql
--   psql "$ISF_AUTH_DATABASE_URL_WAKAF" -v ON_ERROR_STOP=1 -f backfill-role-menu-actions.sql
-- =============================================================================

BEGIN;

INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action, updated_by, updated_at)
SELECT v.role_id, v.menu_key, a.action, 'BACKFILL-ACTIONS', NOW()
FROM isf_auth.role_menu_permission v
CROSS JOIN (VALUES ('tambah'), ('edit'), ('hapus'), ('detail')) AS a(action)
WHERE v.action = 'view'
ON CONFLICT (role_id, menu_key, action) DO NOTHING;

COMMIT;

-- Verifikasi:
-- SELECT action, COUNT(*) FROM isf_auth.role_menu_permission GROUP BY action ORDER BY action;
