"""Test fixtures untuk BFF.

Auth DB sekarang Postgres (isf_auth schema). Fixture men-setup DB test
`isf_auth_test_zakat` sekali per session (create DB + schema + tables), lalu
truncate semua tabel sebelum tiap test supaya isolasi tetap kuat.
"""

from __future__ import annotations

import asyncio
import os

import asyncpg
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
# S10: client test = browser web-vue → selalu kirim header CSRF.
CSRF_HEADERS = {"X-Requested-With": "XMLHttpRequest"}
from app.services.identity_client import IdentityUnavailable, IdentityUserNotFound
from app.shared.config import Settings


# DSN untuk admin (maintenance) connection — buat DB test kalau belum ada.
def _default_admin_dsn() -> str:
    return os.getenv(
        "PG_ADMIN_DATABASE_URL",
        "postgresql://transaction:CHANGE_ME@host.containers.internal:5432/postgres",
    )


def _default_test_dsn() -> str:
    return os.getenv(
        "ISF_AUTH_TEST_DATABASE_URL",
        "postgresql://transaction:CHANGE_ME@host.containers.internal:5432/isf_auth_test_zakat",
    )


# DDL inlined supaya test tidak bergantung ke infra/ di host filesystem (container BFF
# tidak mount infra/). Harus tetap sinkron dengan infra/db/migrations/isf_auth/006-008
# + add-menu-cache-version.sql + add-role-menu-permission.sql (tanpa trigger versi cache).
_SCHEMA_DDL = """
CREATE TABLE isf_auth.users (
    id            VARCHAR(20)  PRIMARY KEY,
    username      VARCHAR(120) UNIQUE NOT NULL,
    display_name  VARCHAR(200) NOT NULL,
    status        VARCHAR(20)  NOT NULL DEFAULT 'active',
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    session_version INTEGER    NOT NULL DEFAULT 0
);
CREATE TABLE isf_auth.user_credentials (
    user_id        VARCHAR(20)  PRIMARY KEY REFERENCES isf_auth.users(id) ON DELETE CASCADE,
    password_hash  TEXT         NOT NULL,
    updated_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE TABLE isf_auth.user_provider_links (
    user_id      VARCHAR(20)  NOT NULL REFERENCES isf_auth.users(id) ON DELETE CASCADE,
    provider     VARCHAR(40)  NOT NULL,
    external_id  TEXT         NOT NULL,
    email        VARCHAR(255),
    linked_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, provider),
    UNIQUE (provider, external_id)
);
CREATE TABLE isf_auth.tenants (
    id          VARCHAR(40)  PRIMARY KEY,
    name        VARCHAR(120) NOT NULL,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE TABLE isf_auth.tenant_memberships (
    user_id     VARCHAR(20) NOT NULL REFERENCES isf_auth.users(id) ON DELETE CASCADE,
    tenant_id   VARCHAR(40) NOT NULL REFERENCES isf_auth.tenants(id) ON DELETE CASCADE,
    is_default  BOOLEAN     NOT NULL DEFAULT FALSE,
    PRIMARY KEY (user_id, tenant_id)
);
CREATE TABLE isf_auth.audit_log (
    id         BIGSERIAL    PRIMARY KEY,
    ts         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    event      VARCHAR(80)  NOT NULL,
    user_id    VARCHAR(20),
    tenant_id  VARCHAR(40),
    ip         VARCHAR(64),
    ua         TEXT,
    payload    JSONB
);
CREATE INDEX idx_audit_user_ts  ON isf_auth.audit_log(user_id, ts);
CREATE INDEX idx_audit_event_ts ON isf_auth.audit_log(event, ts);
-- infra/db/migrations/isf_auth/add-session-version-and-login-failure.sql
CREATE TABLE isf_auth.login_failure (
    id         BIGSERIAL    PRIMARY KEY,
    username   VARCHAR(255) NOT NULL,
    ip         VARCHAR(64)  NOT NULL DEFAULT '',
    failed_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_login_failure_key_ts ON isf_auth.login_failure(username, ip, failed_at);
CREATE TABLE isf_auth.menu_cache_version (
    id         SMALLINT    PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    version    BIGINT      NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
INSERT INTO isf_auth.menu_cache_version (id, version) VALUES (1, 0);
-- infra/db/migrations/isf_auth/add-role-menu-permission.sql — sumber menu+aksi session.
CREATE TABLE isf_auth.role_menu_permission (
    id          SERIAL PRIMARY KEY,
    role_id     VARCHAR(50)  NOT NULL,
    menu_key    VARCHAR(100) NOT NULL,
    action      VARCHAR(20)  NOT NULL
                CHECK (action IN ('view','tambah','edit','hapus','detail')),
    updated_by  VARCHAR(100),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_role_menu_action UNIQUE (role_id, menu_key, action)
);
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
-- infra/db/migrations/isf_auth/add-export-job.sql (#52 Fase 2)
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

"""


async def _bootstrap_test_db() -> str:
    """Buat DB test (jika belum ada), drop+recreate schema isf_auth, apply migrations."""
    test_dsn = _default_test_dsn()
    admin_dsn = _default_admin_dsn()

    # Extract DB name dari test DSN
    db_name = test_dsn.rsplit("/", 1)[-1].split("?")[0]

    # Step 1: ensure DB exists (admin connection)
    admin = await asyncpg.connect(admin_dsn)
    try:
        exists = await admin.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", db_name
        )
        if not exists:
            await admin.execute(f'CREATE DATABASE "{db_name}"')
    finally:
        await admin.close()

    # Step 2: drop+create schema, apply inlined DDL
    conn = await asyncpg.connect(test_dsn)
    try:
        await conn.execute("DROP SCHEMA IF EXISTS isf_auth CASCADE")
        await conn.execute("CREATE SCHEMA isf_auth")
        await conn.execute(_SCHEMA_DDL)
    finally:
        await conn.close()

    return test_dsn


@pytest.fixture(autouse=True)
def _reset_auth_caches():
    """Cache menu & profil bersifat global per proses — jangan bocor antar test."""
    from app.services.auth import invalidate_menu_cache, invalidate_profile_cache

    invalidate_menu_cache()
    invalidate_profile_cache()
    yield
    invalidate_menu_cache()
    invalidate_profile_cache()


@pytest.fixture(scope="session")
def isf_auth_test_dsn() -> str:
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(_bootstrap_test_db())
    finally:
        loop.close()


async def _truncate_all(dsn: str) -> None:
    conn = await asyncpg.connect(dsn)
    try:
        await conn.execute(
            "TRUNCATE isf_auth.users, isf_auth.tenants, isf_auth.audit_log, "
            "isf_auth.login_failure, isf_auth.role_menu_permission "
            "RESTART IDENTITY CASCADE"
        )
    finally:
        await conn.close()


@pytest.fixture
def fresh_isf_auth(isf_auth_test_dsn) -> str:
    """Function-scope sync fixture: truncate semua tabel + return DSN.
    Sync agar tidak bergantung pada event loop pytest-asyncio yang mungkin
    conflicts dengan TestClient's anyio loop."""
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(_truncate_all(isf_auth_test_dsn))
    finally:
        loop.close()
    return isf_auth_test_dsn


async def _grant(dsn: str, rows: list[tuple[str, str, str]]) -> None:
    conn = await asyncpg.connect(dsn)
    try:
        await conn.executemany(
            "INSERT INTO isf_auth.role_menu_permission (role_id, menu_key, action) "
            "VALUES ($1, $2, $3) ON CONFLICT DO NOTHING",
            rows,
        )
    finally:
        await conn.close()


@pytest.fixture
def grant_menus(fresh_isf_auth):
    """Beri izin menu ke role di `isf_auth.role_menu_permission` (sumber menu session).

    `grant_menus("ADM", "finance.coa", actions=("view", "edit"))`. Session hanya
    membawa `roles`; menu+aksi dibaca live dari tabel ini oleh `require_menu`.
    """
    from app.services.auth import invalidate_menu_cache

    def _grant_menus(role_id: str, *menu_keys: str, actions=("view",)) -> None:
        rows = [(role_id, k, a) for k in menu_keys for a in actions]
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(_grant(fresh_isf_auth, rows))
        finally:
            loop.close()
        invalidate_menu_cache()

    return _grant_menus


@pytest.fixture
def settings(fresh_isf_auth):
    return Settings(
        app_env="test",
        seed_dev_users=True,
        api_python_base_url="http://api-python:8000",
        session_secret="test-secret-12345",
        cors_origin="http://localhost:5173",
        auth_providers="password,google",
        isf_auth_database_url=fresh_isf_auth,
        google_oauth_client_id="",
        google_oauth_client_secret="",
        google_oauth_redirect_url="http://localhost:7000/api/auth/google/callback",
        google_allowed_domains="ihsansolusi.co.id",
        google_allowed_emails="",
        frontend_base_url="http://localhost:5173",
    )


@pytest.fixture
def app(settings):
    return create_app(settings)


class _MockIdentityClient:
    """Mock IdentityClient untuk test BFF tanpa api-python real.

    Demo users (ADMIN, FINANCE.A, FINANCE.B) tidak ada di enterprise.usertbl
    di test environment, jadi mock ini seed profile mereka supaya existing
    auth/dashboard tests tetap jalan. Lookup case-insensitive — selaras dengan
    konvensi BFF (storage uppercase, comparison normalized).
    """

    def __init__(self):
        self.profiles: dict[str, dict] = {}
        self.behavior: str = "normal"  # "normal" | "unavailable"

    def set_profile(self, username: str, *, roles=None, branches=None, menus=None, status="active"):
        key = (username or "").strip().upper()
        self.profiles[key] = {
            "user_id": key,
            "status": status,
            "roles": roles or [],
            "branches": branches or [],
            "menus": menus or [],
        }

    def set_unavailable(self):
        self.behavior = "unavailable"

    async def fetch_profile(self, user_id: str) -> dict:
        if self.behavior == "unavailable":
            raise IdentityUnavailable("mocked")
        key = (user_id or "").strip().upper()
        if key not in self.profiles:
            raise IdentityUserNotFound(user_id)
        return self.profiles[key]


@pytest.fixture
def mock_identity():
    """Default mock dengan 3 demo user pre-seeded (ADMIN full akses,
    FINANCE.A/FINANCE.B terbatas dashboard.overview + dashboard.keuangan)."""
    m = _MockIdentityClient()
    m.set_profile(
        "ADMIN",
        menus=[
            "dashboard.overview", "dashboard.keuangan",
            "dashboard.penyaluran", "dashboard.penghimpunan",
            "keuangan.coa", "keuangan.kas", "keuangan.bank",
        ],
    )
    m.set_profile("FINANCE.A", menus=["dashboard.overview", "dashboard.keuangan"])
    m.set_profile("FINANCE.B", menus=["dashboard.overview", "dashboard.keuangan"])
    return m


@pytest.fixture
def client(app, mock_identity):
    """TestClient dengan mock_identity terinject ke app.state.identity_client
    (replace IdentityClient real yang biasanya dibuat di lifespan)."""
    with TestClient(app, headers=CSRF_HEADERS) as c:
        app.state.identity_client = mock_identity
        yield c
