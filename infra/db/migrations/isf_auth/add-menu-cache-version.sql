-- Security hardening Fase 6 (S13) — isf_auth_zakat & isf_auth_wakaf.
-- Idempoten: aman dijalankan berulang.
--
-- isf_auth.menu_cache_version: satu baris (id=1) berisi versi global cache menu.
-- BFF menyimpan cache menu per proses (keyed by roles). Setiap worker/container
-- membaca versi ini paling sering sekali per 5 detik dan membuang cache lokalnya
-- bila versi berubah, sehingga perubahan role_menu_permission berlaku di semua
-- worker dalam ≤ 5 detik (sebelumnya: hanya worker penerima request; lainnya
-- menunggu TTL 5 menit).
--
-- Versi dinaikkan oleh:
--   1. BFF `PUT /api/appadmin/role-menu-permission` (AuthDB.bump_menu_cache_version)
--   2. Trigger statement-level pada isf_auth.role_menu_permission — menangkap juga
--      perubahan lewat seed SQL / psql manual.

BEGIN;

CREATE TABLE IF NOT EXISTS isf_auth.menu_cache_version (
    id         SMALLINT    PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    version    BIGINT      NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO isf_auth.menu_cache_version (id, version)
VALUES (1, 0)
ON CONFLICT (id) DO NOTHING;

CREATE OR REPLACE FUNCTION isf_auth.bump_menu_cache_version()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    INSERT INTO isf_auth.menu_cache_version (id, version, updated_at)
    VALUES (1, 1, NOW())
    ON CONFLICT (id) DO UPDATE
    SET version = isf_auth.menu_cache_version.version + 1,
        updated_at = NOW();
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_role_menu_permission_cache_version
    ON isf_auth.role_menu_permission;
CREATE TRIGGER trg_role_menu_permission_cache_version
    AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE
    ON isf_auth.role_menu_permission
    FOR EACH STATEMENT
    EXECUTE FUNCTION isf_auth.bump_menu_cache_version();

COMMIT;
