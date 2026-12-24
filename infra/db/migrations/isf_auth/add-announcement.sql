-- Pengumuman setelah login (auth DB, portal-neutral: Zakat/Wakaf).
-- Fitur: docs/todos/2026-12-24-001-announcement
-- Idempoten. Terapkan ke isf_auth_*_dev dahulu; prod lewat prosedur deploy terpisah.
-- Catatan: pakai CAST(), bukan operator '::'.
-- Tanpa BEGIN/COMMIT: di-\ir oleh legacy-migration/zakat/auth/14 yang berjalan dalam satu transaksi.
-- Apply manual: psql --single-transaction -f add-announcement.sql


CREATE TABLE IF NOT EXISTS isf_auth.announcement (
    id          BIGSERIAL PRIMARY KEY,
    tenant_id   VARCHAR(40)   NOT NULL REFERENCES isf_auth.tenants(id),
    title       VARCHAR(120)  NOT NULL,
    body        VARCHAR(2000) NOT NULL,            -- plain text (tanpa markdown/HTML)
    level       VARCHAR(10)   NOT NULL DEFAULT 'info'
                CHECK (level IN ('info', 'warning', 'critical')),
    target_type VARCHAR(10)   NOT NULL DEFAULT 'all'
                CHECK (target_type IN ('all', 'roles')),
    start_date  DATE          NOT NULL DEFAULT CURRENT_DATE,
    end_date    DATE          NULL,                -- inklusif; NULL = tanpa batas akhir
    is_active   BOOLEAN       NOT NULL DEFAULT TRUE,
    created_by  VARCHAR(20)   NOT NULL,
    updated_by  VARCHAR(20),
    created_at  TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_announcement_period CHECK (end_date IS NULL OR end_date >= start_date)
);
CREATE INDEX IF NOT EXISTS ix_announcement_tenant_active
    ON isf_auth.announcement (tenant_id, is_active, start_date);

CREATE TABLE IF NOT EXISTS isf_auth.announcement_role (
    announcement_id BIGINT      NOT NULL REFERENCES isf_auth.announcement(id) ON DELETE CASCADE,
    role_id         VARCHAR(50) NOT NULL,          -- = id_peran / role_menu_permission.role_id
    PRIMARY KEY (announcement_id, role_id)
);
CREATE INDEX IF NOT EXISTS ix_announcement_role_role
    ON isf_auth.announcement_role (role_id);

CREATE TABLE IF NOT EXISTS isf_auth.announcement_read (
    announcement_id BIGINT      NOT NULL REFERENCES isf_auth.announcement(id) ON DELETE CASCADE,
    user_id         VARCHAR(20) NOT NULL REFERENCES isf_auth.users(id) ON DELETE CASCADE,
    read_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (announcement_id, user_id)
);
CREATE INDEX IF NOT EXISTS ix_announcement_read_user
    ON isf_auth.announcement_read (user_id);

