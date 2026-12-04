-- Security hardening Fase 1 (S2d + S4) — isf_auth_zakat & isf_auth_wakaf.
-- Idempoten: aman dijalankan berulang.
--
-- S2d  isf_auth.users.session_version: dinaikkan BFF saat password diubah,
--      role/branch/status user diubah, atau admin "force logout". Session yang
--      menyimpan versi lama ditolak (401).
-- S4   isf_auth.login_failure: hitungan login gagal per (username, IP) untuk
--      rate limit (maks 5 gagal / 15 menit). Disimpan di DB (bukan in-memory)
--      agar konsisten lintas worker/container BFF dan tahan restart.

BEGIN;

ALTER TABLE isf_auth.users
    ADD COLUMN IF NOT EXISTS session_version INTEGER NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS isf_auth.login_failure (
    id         BIGSERIAL    PRIMARY KEY,
    username   VARCHAR(255) NOT NULL,
    ip         VARCHAR(64)  NOT NULL DEFAULT '',
    failed_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_login_failure_key_ts
    ON isf_auth.login_failure (username, ip, failed_at);
CREATE INDEX IF NOT EXISTS idx_login_failure_ts
    ON isf_auth.login_failure (failed_at);

COMMIT;
