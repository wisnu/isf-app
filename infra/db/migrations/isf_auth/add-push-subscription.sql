-- Web Push subscriptions (auth DB, Zakat/Wakaf).
CREATE TABLE IF NOT EXISTS isf_auth.push_subscription (
    id BIGSERIAL PRIMARY KEY,
    user_id VARCHAR(20) NOT NULL REFERENCES isf_auth.users(id) ON DELETE CASCADE,
    endpoint TEXT NOT NULL UNIQUE,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    user_agent VARCHAR(300),
    last_seen_max_id BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_used_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_push_subscription_user ON isf_auth.push_subscription(user_id);

-- Shared test-send throttle across BFF instances, including users with no subscriptions.
CREATE TABLE IF NOT EXISTS isf_auth.push_test_rate (
    user_id VARCHAR(20) PRIMARY KEY REFERENCES isf_auth.users(id) ON DELETE CASCADE,
    last_test_at TIMESTAMPTZ NOT NULL
);
