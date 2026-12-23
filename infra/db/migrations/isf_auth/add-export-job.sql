-- #52 Fase 2 — Export laporan di belakang layar (auth DB, portal Zakat).
-- Job state di sini; file hasil di volume container bff-api (EXPORT_DIR, default /data/exports).
-- Idempoten: aman dijalankan ulang. Terapkan ke isf_auth_zakat_dev (dev) / isf_auth_zakat (prod).
CREATE TABLE IF NOT EXISTS isf_auth.export_job (
    id            UUID         PRIMARY KEY,
    user_id       VARCHAR(20)  NOT NULL REFERENCES isf_auth.users(id) ON DELETE CASCADE,
    report        VARCHAR(60)  NOT NULL,
    format        VARCHAR(10)  NOT NULL CHECK (format IN ('xlsx', 'csv')),
    title         VARCHAR(300) NOT NULL,
    params        JSONB        NOT NULL DEFAULT CAST('{}' AS jsonb),
    status        VARCHAR(10)  NOT NULL DEFAULT 'QUEUED'
                  CHECK (status IN ('QUEUED', 'RUNNING', 'DONE', 'FAILED', 'EXPIRED')),
    bytes_written BIGINT       NOT NULL DEFAULT 0,
    file_name     VARCHAR(200),
    file_size     BIGINT,
    -- Relatif terhadap EXPORT_DIR (selalu "<id>.<format>"); TIDAK pernah dikirim ke frontend.
    file_path     VARCHAR(200),
    error         VARCHAR(500),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    started_at    TIMESTAMPTZ,
    finished_at   TIMESTAMPTZ,
    expires_at    TIMESTAMPTZ,
    heartbeat_at  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_export_job_user_created ON isf_auth.export_job(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_export_job_status ON isf_auth.export_job(status);
