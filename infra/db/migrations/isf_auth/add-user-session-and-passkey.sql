BEGIN;
CREATE TABLE IF NOT EXISTS isf_auth.user_session (
    id BIGSERIAL PRIMARY KEY,
    token_hash BYTEA NOT NULL UNIQUE,
    user_id VARCHAR(20) REFERENCES isf_auth.users(id) ON DELETE CASCADE,
    data JSONB NOT NULL DEFAULT '{}',
    auth_method VARCHAR(20),
    user_agent VARCHAR(300),
    ip VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_user_session_user ON isf_auth.user_session(user_id);
CREATE INDEX IF NOT EXISTS ix_user_session_expiry ON isf_auth.user_session(expires_at);

CREATE TABLE IF NOT EXISTS isf_auth.webauthn_user (
    user_id VARCHAR(20) PRIMARY KEY REFERENCES isf_auth.users(id) ON DELETE CASCADE,
    user_handle BYTEA NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS isf_auth.webauthn_credential (
    id BIGSERIAL PRIMARY KEY,
    user_id VARCHAR(20) NOT NULL REFERENCES isf_auth.users(id) ON DELETE CASCADE,
    credential_id BYTEA NOT NULL UNIQUE,
    public_key BYTEA NOT NULL,
    sign_count BIGINT NOT NULL DEFAULT 0,
    transports TEXT[],
    rp_id VARCHAR(255) NOT NULL,
    name VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_used_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_webauthn_credential_user ON isf_auth.webauthn_credential(user_id);
ALTER TABLE isf_auth.push_subscription ADD COLUMN IF NOT EXISTS session_id BIGINT;
CREATE INDEX IF NOT EXISTS ix_push_subscription_session ON isf_auth.push_subscription(session_id);
COMMIT;
