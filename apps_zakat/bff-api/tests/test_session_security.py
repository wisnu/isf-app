"""Fase 1 security hardening — session lifecycle & login (S2a–S2d, S4, S12).

Bagian pertama tanpa DB (auth DB & identity palsu), bagian kedua memakai DB test
(`client` fixture dari conftest) untuk login password nyata.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.modules.core.auth_google import mask_email
from app.services import auth as auth_mod
from app.services.auth import establish_session, register_exception_handlers, require_menu
from app.services.session_ctx import resolve_branch

# S10: client test = browser web-vue → kirim header CSRF.
CSRF_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


class _Clock:
    def __init__(self, start: float = 1_800_000_000.0):
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


@pytest.fixture
def clock(monkeypatch):
    c = _Clock()
    monkeypatch.setattr(auth_mod, "_now", c)
    return c


# ---------------------------------------------------------------------------
# Tanpa DB
# ---------------------------------------------------------------------------

class _FakeDB:
    def __init__(self):
        self.session_version = 0
        self.role_menus = {"R1": [{"menu_key": "m.x", "actions": ["view"]}]}

    async def get_user_by_id(self, user_id):
        return {"id": user_id, "username": user_id, "session_version": self.session_version}

    async def get_menus_by_roles(self, roles):
        out: list[dict] = []
        for r in roles:
            out.extend(self.role_menus.get(r, []))
        return out


class _FakeIdentity:
    def __init__(self):
        self.roles = ["R1"]
        self.branch_access = "single"
        self.primary = "001"
        self.calls = 0

    async def fetch_profile(self, key):
        self.calls += 1
        return {
            "roles": [{"role_id": r} for r in self.roles],
            "branches": [{"branch_code": self.primary, "is_primary": True}],
            "primary_branch": self.primary,
            "branch_access": self.branch_access,
            "menus": [],
        }


def _app(settings: SimpleNamespace | None = None):
    auth_mod.invalidate_menu_cache()
    auth_mod.invalidate_profile_cache()
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    register_exception_handlers(app)
    db, ident = _FakeDB(), _FakeIdentity()
    app.state.auth_db = db
    app.state.identity_client = ident
    app.state.audit = None
    app.state.settings = settings or SimpleNamespace(
        session_max_age_seconds=8 * 3600,
        session_idle_timeout_seconds=30 * 60,
        session_profile_ttl_seconds=60,
    )

    @app.post("/login")
    async def _login(request: Request):
        profile = await ident.fetch_profile("U1")
        establish_session(
            request, user_id="U1", identity_key="U1", profile=profile,
            session_version=db.session_version, active_tenant_id="T1",
        )
        return {"ok": True}

    @app.get("/r")
    async def _r(request: Request, _: str = Depends(require_menu("m.x"))):
        return {"branch": resolve_branch(request), "access": request.session["branch_access"]}

    c = TestClient(app, headers=CSRF_HEADERS)
    c.post("/login")
    return c, db, ident


def test_idle_timeout_expires_session(clock):
    c, _, _ = _app()
    assert c.get("/r").status_code == 200
    clock.advance(29 * 60)
    assert c.get("/r").status_code == 200  # aktivitas memperbarui last_seen
    clock.advance(29 * 60)
    assert c.get("/r").status_code == 200
    clock.advance(31 * 60)
    r = c.get("/r")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"
    assert r.json()["error"]["message"] == "Sesi berakhir, silakan login kembali"
    # session sudah dibersihkan — tetap 401 walau jam mundur
    clock.advance(-31 * 60)
    assert c.get("/r").status_code == 401


def test_absolute_max_age_even_when_active(clock):
    c, _, _ = _app()
    for _ in range(16):  # 16 × 29 menit ≈ 7,7 jam, selalu aktif
        clock.advance(29 * 60)
        assert c.get("/r").status_code == 200
    clock.advance(29 * 60)  # > 8 jam sejak login
    assert c.get("/r").status_code == 401


def test_session_without_lifecycle_fields_rejected(clock):
    """Cookie lama (sebelum hardening) tanpa iat/last_seen/sv → login ulang."""
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    register_exception_handlers(app)
    app.state.auth_db = _FakeDB()
    app.state.identity_client = _FakeIdentity()

    @app.post("/legacy")
    async def _legacy(request: Request):
        request.session.update({"user_id": "U1", "roles": ["R1"]})
        return {}

    @app.get("/r")
    async def _r(_: str = Depends(require_menu("m.x"))):
        return {}

    c = TestClient(app, headers=CSRF_HEADERS)
    c.post("/legacy")
    assert c.get("/r").status_code == 401


def test_session_version_bump_revokes(clock):
    c, db, _ = _app()
    assert c.get("/r").status_code == 200
    db.session_version += 1  # ganti password / role / force logout
    r = c.get("/r")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


def test_role_revocation_applies_after_ttl_without_logout(clock):
    c, _, ident = _app()
    assert c.get("/r").status_code == 200
    ident.roles = []  # role dicabut di identity store
    clock.advance(30)
    assert c.get("/r").status_code == 200  # masih dalam TTL cache
    clock.advance(31)
    r = c.get("/r")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "MENU_DENIED"


def test_branch_change_rewritten_into_session(clock):
    c, _, ident = _app()
    assert c.get("/r").json() == {"branch": "001", "access": "single"}
    ident.primary = "002"
    ident.branch_access = "all"
    clock.advance(61)
    assert c.get("/r").json() == {"branch": "002", "access": "all"}


def test_profile_cache_limits_identity_calls(clock):
    c, _, ident = _app()
    calls = ident.calls
    for _ in range(5):
        assert c.get("/r").status_code == 200
    assert ident.calls == calls
    clock.advance(61)
    c.get("/r")
    assert ident.calls == calls + 1


def test_identity_unavailable_fails_closed(clock):
    from app.services.identity_client import IdentityUnavailable

    c, _, ident = _app()

    async def _boom(key):
        raise IdentityUnavailable("down")

    ident.fetch_profile = _boom
    clock.advance(61)
    assert c.get("/r").status_code == 503


@pytest.mark.parametrize(
    "value,expected",
    [
        ("wisnu@ihsansolusi.co.id", "w***@ihsansolusi.co.id"),
        ("a@x.com", "a***@x.com"),
        ("", ""),
        (None, None),
        ("noatsign", "n***"),
    ],
)
def test_mask_email(value, expected):
    assert mask_email(value) == expected


def test_cookie_has_max_age():
    from app.main import create_app
    from app.shared.config import Settings

    app = create_app(Settings(app_env="test", session_secret="test-secret-12345"))

    async def _set(request: Request):
        request.session["x"] = 1
        return {}

    app.add_api_route("/__set", _set, methods=["GET"])
    r = TestClient(app).get("/__set")  # tanpa lifespan → tanpa DB
    assert "Max-Age=600" in r.headers["set-cookie"]  # sesi anonim (belum login) = 10 menit


def test_session_max_age_from_env(monkeypatch):
    from app.shared.config import Settings

    monkeypatch.setenv("SESSION_MAX_AGE_SECONDS", "3600")
    monkeypatch.setenv("SESSION_IDLE_TIMEOUT_SECONDS", "600")
    s = Settings()
    assert s.session_max_age_seconds == 3600
    assert s.session_idle_timeout_seconds == 600


# ---------------------------------------------------------------------------
# Dengan DB test (login password nyata)
# ---------------------------------------------------------------------------

def _login(client, password="admin123"):
    return client.post("/api/auth/login", json={"username": "ADMIN", "password": password})


def _audit_rows(dsn: str, event: str) -> list[dict]:
    import asyncio

    import asyncpg

    async def _q():
        conn = await asyncpg.connect(dsn)
        try:
            return [dict(r) for r in await conn.fetch(
                "SELECT event, ip, payload::text AS payload FROM isf_auth.audit_log WHERE event = $1",
                event,
            )]
        finally:
            await conn.close()

    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(_q())
    finally:
        loop.close()


def test_login_sets_cookie_max_age(client):
    r = _login(client)
    assert r.status_code == 200
    assert f"Max-Age={8 * 3600}" in r.headers["set-cookie"]  # absolut 8 jam sejak login


def test_login_rate_limit_then_success_after_window(client, clock, settings):
    for _ in range(5):
        assert _login(client, "wrong-password").status_code == 401
    r = _login(client, "wrong-password")
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "TOO_MANY_ATTEMPTS"
    # password benar pun ditolak selama window
    assert _login(client).status_code == 429
    rows = _audit_rows(settings.isf_auth_database_url, "login_rate_limited")
    assert len(rows) == 2 and '"username": "ADMIN"' in rows[0]["payload"]

    clock.advance(15 * 60 + 1)
    assert _login(client).status_code == 200


def test_login_success_resets_failure_count(client, clock):
    for _ in range(4):
        assert _login(client, "wrong-password").status_code == 401
    assert _login(client).status_code == 200
    for _ in range(4):
        assert _login(client, "wrong-password").status_code == 401
    assert _login(client).status_code == 200


def _rotate_ip(monkeypatch):
    """Simulasikan penyerang yang merotasi IP: IP klien diambil dari header X-Test-IP."""
    from app.modules.core import login_rate_limit

    monkeypatch.setattr(
        login_rate_limit, "client_ip", lambda request: request.headers.get("x-test-ip", "")
    )


def _login_from(client, ip: str, password="wrong-password"):
    return client.post(
        "/api/auth/login",
        json={"username": "ADMIN", "password": password},
        headers={"x-test-ip": ip},
    )


def test_login_rate_limit_per_username_across_ips(client, clock, monkeypatch):
    _rotate_ip(monkeypatch)
    # 20 gagal dari 20 IP berbeda — tiap IP jauh di bawah batas per-IP (5)
    for i in range(20):
        assert _login_from(client, f"203.0.113.{i}").status_code == 401
    # IP baru pun ditolak, termasuk dengan password benar (lockout per akun)
    r = _login_from(client, "198.51.100.1")
    assert r.status_code == 429 and r.json()["error"]["code"] == "TOO_MANY_ATTEMPTS"
    assert _login_from(client, "198.51.100.2", "admin123").status_code == 429

    clock.advance(15 * 60 + 1)
    assert _login_from(client, "198.51.100.2", "admin123").status_code == 200


def test_login_rate_limit_per_username_can_be_disabled(client, clock, monkeypatch, settings):
    _rotate_ip(monkeypatch)
    monkeypatch.setattr(settings, "login_rate_limit_user_max", 0)
    for i in range(25):
        assert _login_from(client, f"203.0.113.{i}").status_code == 401
    assert _login_from(client, "198.51.100.2", "admin123").status_code == 200


def _as(client, cookie: str):
    """Pakai satu TestClient (satu event loop → satu pool asyncpg) untuk beberapa
    'browser' dengan menukar cookie session."""
    client.cookies.clear()
    client.cookies.set("isf_sid", cookie)
    return client


def _login_cookie(client, username="ADMIN", password="admin123") -> str:
    client.cookies.clear()
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return client.cookies.get("isf_sid")


def test_change_password_revokes_other_sessions(client):
    a = _login_cookie(client)
    b = _login_cookie(client)
    assert _as(client, b).get("/api/auth/me").status_code == 200

    r = _as(client, a).post(
        "/api/auth/change-password",
        json={"current_password": "admin123", "new_password": "admin12345"},
    )
    assert r.status_code == 200
    r = _as(client, b).get("/api/auth/me")
    assert r.status_code == 401
    assert r.json()["error"]["message"] == "Sesi berakhir, silakan login kembali"


def test_force_logout_bumps_session_version(client, monkeypatch):
    """Endpoint admin force-logout menaikkan versi → session target 401."""
    target = _login_cookie(client)
    admin = _login_cookie(client, "FINANCE.A", "finance123")

    # Lewati gate menu (role_menu_permission tidak ada di schema test).
    async def _menus(roles, db):
        return [{"menu_key": "appadmin.users.edit", "actions": ["edit"]}]

    monkeypatch.setattr(auth_mod, "get_menus_for_roles", _menus)

    # M1: actor non-ADM memverifikasi role target ke api-python (tidak ada di test) —
    # target diperlakukan non-ADM; user tak dikenal → None (lanjut ke 404).
    from app.modules.appadmin import admin as admin_mod

    async def _target_roles(target_user_id):
        return None if target_user_id.upper() == "NOPE" else set()

    monkeypatch.setattr(admin_mod, "_fetch_target_roles", _target_roles)
    r = _as(client, admin).post("/api/appadmin/users/admin/force-logout")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["session_version"] == 1
    assert _as(client, admin).post("/api/appadmin/users/NOPE/force-logout").status_code == 404

    r = _as(client, target).get("/api/auth/me")
    assert r.status_code == 401


def test_force_logout_requires_edit_action(client, monkeypatch):
    admin = _login_cookie(client, "FINANCE.A", "finance123")

    async def _menus(roles, db):
        return [{"menu_key": "appadmin.users.edit", "actions": ["view", "tambah"]}]

    monkeypatch.setattr(auth_mod, "get_menus_for_roles", _menus)
    r = _as(client, admin).post("/api/appadmin/users/ADMIN/force-logout")
    assert r.status_code == 403


def _google_callback(app, client, settings, monkeypatch, email: str):
    from unittest.mock import patch
    from urllib.parse import parse_qs, urlparse

    monkeypatch.setattr(settings, "google_oauth_client_id", "fake-client")
    monkeypatch.setattr(settings, "google_oauth_client_secret", "fake-secret")
    app.state.google_provider.settings = settings
    start = client.get("/api/auth/google/start", follow_redirects=False)
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    claims = {"sub": "sub-" + email, "email": email, "email_verified": True, "name": "X"}
    with patch(
        "app.services.auth_providers.google.GoogleOAuthProvider.exchange_code",
        return_value={"id_token": "fake.id.token"},
    ), patch(
        "app.services.auth_providers.google.GoogleOAuthProvider.verify_id_token",
        return_value=claims,
    ):
        return client.get(
            f"/api/auth/google/callback?code=c&state={state}", follow_redirects=False
        )


def test_google_blocked_email_masked_in_audit(app, client, settings, monkeypatch):
    cb = _google_callback(app, client, settings, monkeypatch, "intruder@evil.com")
    assert "sso_error=email_not_allowed" in cb.headers["location"]
    rows = _audit_rows(settings.isf_auth_database_url, "sso_login_blocked")
    assert len(rows) == 1
    assert "intruder@" not in rows[0]["payload"]
    assert "i***@evil.com" in rows[0]["payload"]


def test_google_callback_rate_limited(app, client, settings, monkeypatch, clock):
    for _ in range(5):
        cb = _google_callback(app, client, settings, monkeypatch, "intruder@evil.com")
        assert "sso_error=email_not_allowed" in cb.headers["location"]
    cb = _google_callback(app, client, settings, monkeypatch, "intruder@evil.com")
    assert "sso_error=too_many_attempts" in cb.headers["location"]
    rows = _audit_rows(settings.isf_auth_database_url, "login_rate_limited")
    assert len(rows) == 1 and "i***@evil.com" in rows[0]["payload"]
    clock.advance(15 * 60 + 1)
    cb = _google_callback(app, client, settings, monkeypatch, "intruder@evil.com")
    assert "sso_error=email_not_allowed" in cb.headers["location"]
