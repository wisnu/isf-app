"""Fase 1 security hardening wakaf — session lifecycle & login (S2a–S2d, S4, S12).

Tanpa DB: auth DB, password provider, identity, dan audit palsu; router asli.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from datetime import datetime, timezone
from app.services import server_session
from app.services.server_session import ServerSessionMiddleware

from app.modules.appadmin.admin import router as admin_router
from app.modules.core.auth import router as auth_router
from app.modules.core.auth_google import mask_email, router as google_router
from app.services import auth as auth_mod
from app.services.auth import register_exception_handlers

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
    monkeypatch.setattr(server_session, "now", lambda: datetime.fromtimestamp(c(), timezone.utc))
    return c


@pytest.fixture(autouse=True)
def _reset():
    auth_mod._menu_cache.clear()
    auth_mod.invalidate_profile_cache()
    yield
    auth_mod._menu_cache.clear()
    auth_mod.invalidate_profile_cache()


class _FakeDB:
    def __init__(self):
        self.users = {"U1": {"id": "U1", "username": "WISNU", "display_name": "W", "session_version": 0}}
        self.role_menus = {
            "KEU": [{"menu_key": "finance.coa", "actions": ["view"]}],
            "ADM": [{"menu_key": "appadmin.users.edit", "actions": ["view", "edit"]}],
        }
        self.failures: list[tuple[str, str, object]] = []

    async def get_user_by_id(self, user_id):
        return self.users.get(user_id)

    async def get_user_tenants(self, user_id):
        return [{"id": "T1", "name": "Wakaf", "is_default": True}]

    async def get_menus_by_roles(self, roles):
        out: list[dict] = []
        for r in roles:
            out.extend(self.role_menus.get(r, []))
        return out

    async def bump_session_version(self, ref):
        for u in self.users.values():
            if u["id"] == ref or u["username"] == ref.upper():
                u["session_version"] += 1
                return u["session_version"]
        return None

    async def count_login_failures(self, username, ip, since):
        return sum(1 for u, i, t in self.failures if u == username and i == ip and t > since)

    async def record_login_failure(self, username, ip, at, prune_before):
        self.failures = [f for f in self.failures if f[2] >= prune_before]
        self.failures.append((username, ip, at))

    async def clear_login_failures(self, username, ip):
        self.failures = [f for f in self.failures if not (f[0] == username and f[1] == ip)]


class _FakePassword:
    is_available = True

    async def authenticate(self, username, password):
        if username == "WISNU" and password == "rahasia123":
            return SimpleNamespace(user_id="U1", provider="password")
        return None


class _FakeIdentity:
    def __init__(self):
        self.roles = ["KEU"]
        self.primary = "001"
        self.branch_access = "single"

    async def fetch_profile(self, key):
        return {
            "roles": [{"id_peran": r} for r in self.roles],
            "branches": [{"kode_cabang": self.primary, "is_primary": True}],
            "branch_access": self.branch_access,
            "menus": [],
        }


class _FakeAudit:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    async def log(self, event, **kw):
        self.events.append((event, kw))


class _FakeGoogle:
    is_available = True

    def __init__(self):
        self.allowed = False
        self.email = "intruder@evil.com"

    def authorization_url(self, state, challenge):
        return "https://accounts.example/auth"

    async def exchange_code(self, code, verifier):
        return {"id_token": "tok"}

    def verify_id_token(self, tok):
        return {"email": self.email, "email_verified": True}

    def email_allowed(self, email):
        return self.allowed

    async def resolve_user(self, claims):
        return "U1", True


def _setup():
    app = FastAPI()
    app.add_middleware(
        ServerSessionMiddleware, secure=False, idle=30 * 60, max_age=8 * 3600
    )
    register_exception_handlers(app)
    st = app.state
    st.auth_db = _FakeDB()
    st.password_provider = _FakePassword()
    st.identity_client = _FakeIdentity()
    st.audit = _FakeAudit()
    st.google_provider = _FakeGoogle()
    st.settings = SimpleNamespace(
        frontend_base_url="http://fe",
        session_max_age_seconds=8 * 3600,
        session_idle_timeout_seconds=30 * 60,
        session_profile_ttl_seconds=60,
        login_rate_limit_max=5,
        login_rate_limit_window_seconds=15 * 60,
    )
    app.include_router(auth_router, prefix="/api")
    app.include_router(google_router, prefix="/api")
    app.include_router(admin_router)

    from fastapi import Depends

    from app.services.auth import require_menu
    @app.get("/r")
    async def _r(request: Request, _: str = Depends(require_menu("finance.coa"))):
        return {"branch": request.session.get("primary_branch")}

    @app.get("/_seed")
    async def _seed(request: Request):
        request.session["stale_key"] = "x"
        return {}

    @app.get("/_dump")
    async def _dump(request: Request):
        return dict(request.session)

    return TestClient(app, follow_redirects=False, headers=CSRF_HEADERS), st


def _login(c, password="rahasia123"):
    return c.post("/api/auth/login", json={"username": "wisnu", "password": password})


def test_login_clears_old_session_and_sets_max_age(clock):
    c, _ = _setup()
    c.get("/_seed")
    r = _login(c)
    assert r.status_code == 200
    assert "Max-Age=28800" in r.headers["set-cookie"]
    s = c.get("/_dump").json()
    assert "stale_key" not in s
    assert s["user_id"] == "U1" and s["sv"] == 0 and s["identity_key"] == "WISNU"


def test_cookie_max_age_from_create_app():
    from app.main import create_app
    from app.shared.config import Settings

    app = create_app(Settings(app_env="test", session_secret="test-secret-12345"))

    async def _set(request: Request):
        request.session["x"] = 1
        return {}

    app.add_api_route("/__set", _set, methods=["GET"])
    assert "Max-Age=600" in TestClient(app).get("/__set").headers["set-cookie"]


def test_idle_timeout(clock):
    c, _ = _setup()
    _login(c)
    clock.advance(29 * 60)
    assert c.get("/r").status_code == 200
    clock.advance(31 * 60)
    r = c.get("/r")
    assert r.status_code == 401
    assert r.json()["error"]["message"] == "Sesi berakhir, silakan login kembali"
    assert c.get("/api/auth/me").status_code == 401


def test_absolute_max_age(clock):
    c, _ = _setup()
    _login(c)
    for _ in range(16):
        clock.advance(29 * 60)
        assert c.get("/r").status_code == 200
    clock.advance(29 * 60)
    assert c.get("/r").status_code == 401


def test_role_revocation_after_ttl(clock):
    c, st = _setup()
    _login(c)
    assert c.get("/r").status_code == 200
    st.identity_client.roles = []
    clock.advance(30)
    assert c.get("/r").status_code == 200
    clock.advance(31)
    assert c.get("/r").status_code == 403


def test_branch_refresh_rewrites_session(clock):
    c, st = _setup()
    _login(c)
    assert c.get("/r").json() == {"branch": "001"}
    st.identity_client.primary = "005"
    clock.advance(61)
    assert c.get("/r").json() == {"branch": "005"}


def test_session_version_bump_401(clock):
    c, st = _setup()
    _login(c)
    assert c.get("/r").status_code == 200
    st.auth_db.users["U1"]["session_version"] += 1
    assert c.get("/r").status_code == 401


def test_change_password_bumps_session_version(clock, monkeypatch):
    c, st = _setup()
    _login(c)
    other = c.cookies.get("isf_sid")

    async def _set_password(uid, h):
        return None

    st.auth_db.set_password = _set_password
    r = c.post(
        "/api/auth/change-password",
        json={"current_password": "rahasia123", "new_password": "rahasia456"},
    )
    assert r.status_code == 200
    assert st.auth_db.users["U1"]["session_version"] == 1
    c.cookies.clear()
    c.cookies.set("isf_sid", other)
    assert c.get("/r").status_code == 401


def test_force_logout(clock):
    c, st = _setup()
    st.identity_client.roles = ["ADM"]
    _login(c)
    r = c.post("/api/appadmin/users/wisnu/force-logout")
    assert r.status_code == 200
    assert r.json()["data"]["session_version"] == 1
    assert ("user_force_logout", {"user_id": "U1", "payload": {"target_user_id": "WISNU"}}) in st.audit.events
    # admin yang me-force-logout dirinya sendiri ikut ter-logout
    assert c.get("/api/auth/me").status_code == 401


def test_force_logout_404_and_requires_edit(clock):
    c, st = _setup()
    st.identity_client.roles = ["ADM"]
    _login(c)
    assert c.post("/api/appadmin/users/NOPE/force-logout").status_code == 404
    st.auth_db.role_menus["ADM"] = [{"menu_key": "appadmin.users.edit", "actions": ["view", "tambah"]}]
    auth_mod._menu_cache.clear()
    assert c.post("/api/appadmin/users/WISNU/force-logout").status_code == 403


def test_reset_password_forwards_actor_and_revokes(clock, monkeypatch):
    """api-python wakaf mewajibkan `updated_by` di PUT /users/{id}/password (require_actor)."""
    import app.modules.appadmin.admin as admin_mod

    sent = {}

    async def fake_post(path, *, json_body, method="POST", params=None):
        sent.update(path=path, body=json_body, method=method)
        return SimpleNamespace(status_code=200, json=lambda: {"data": {"reset": True}, "meta": {}})

    monkeypatch.setattr(admin_mod, "post_api_python", fake_post)
    c, st = _setup()
    st.auth_db.users["U2"] = {"id": "U2", "username": "BUDI", "display_name": "B", "session_version": 0}
    st.identity_client.roles = ["ADM"]
    _login(c)
    r = c.put("/api/appadmin/users/budi/password", json={"new_password": "rahasia-baru-123"})
    assert r.status_code == 200, r.text
    assert sent["path"] == "/api/appadmin/users/BUDI/password" and sent["method"] == "PUT"
    assert sent["body"]["updated_by"] == "U1"
    assert sent["body"]["password_hash"].startswith("$2")
    assert st.auth_db.users["U2"]["session_version"] == 1


def test_login_rate_limit_then_success_after_window(clock):
    c, st = _setup()
    for _ in range(5):
        assert _login(c, "salah").status_code == 401
    r = _login(c, "salah")
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "TOO_MANY_ATTEMPTS"
    assert _login(c).status_code == 429
    assert [e for e, _ in st.audit.events].count("login_rate_limited") == 2
    clock.advance(15 * 60 + 1)
    assert _login(c).status_code == 200
    assert st.auth_db.failures == []  # sukses → hitungan dihapus


def _login_from(c, ip, password="salah"):
    return c.post(
        "/api/auth/login",
        json={"username": "wisnu", "password": password},
        headers={"x-test-ip": ip},
    )


def test_login_rate_limit_per_username_across_ips(clock, monkeypatch):
    from app.modules.core import login_rate_limit

    monkeypatch.setattr(login_rate_limit, "client_ip", lambda r: r.headers.get("x-test-ip", ""))
    c, st = _setup()
    for i in range(20):
        assert _login_from(c, f"203.0.113.{i}").status_code == 401
    assert _login_from(c, "198.51.100.1").status_code == 429
    assert _login_from(c, "198.51.100.2", "rahasia123").status_code == 429
    assert [e for e, _ in st.audit.events].count("login_rate_limited") == 2
    clock.advance(15 * 60 + 1)
    assert _login_from(c, "198.51.100.2", "rahasia123").status_code == 200
    # sukses menghapus hitungan per-username juga
    assert not [f for f in st.auth_db.failures if f[0] == "WISNU" and f[1] == login_rate_limit.ANY_IP]


def test_login_rate_limit_per_username_disabled(clock, monkeypatch):
    from app.modules.core import login_rate_limit

    monkeypatch.setattr(login_rate_limit, "client_ip", lambda r: r.headers.get("x-test-ip", ""))
    c, st = _setup()
    st.settings.login_rate_limit_user_max = 0
    for i in range(25):
        assert _login_from(c, f"203.0.113.{i}").status_code == 401
    assert _login_from(c, "198.51.100.2", "rahasia123").status_code == 200


def test_google_masks_email_and_rate_limits(clock):
    c, st = _setup()

    def _attempt():
        c.get("/api/auth/google/start")
        state = c.get("/_dump").json()["google_state"]
        return c.get("/api/auth/google/callback", params={"code": "x", "state": state})

    for _ in range(5):
        assert "sso_error=email_not_allowed" in _attempt().headers["location"]
    blocked = [kw for e, kw in st.audit.events if e == "sso_login_blocked"]
    assert blocked[0]["payload"]["email"] == "i***@evil.com"
    assert "sso_error=too_many_attempts" in _attempt().headers["location"]
    limited = [kw for e, kw in st.audit.events if e == "login_rate_limited"]
    assert limited[0]["payload"]["email"] == "i***@evil.com"

    # JIT audit juga ter-mask
    clock.advance(15 * 60 + 1)
    st.google_provider.allowed = True
    assert _attempt().headers["location"] == "http://fe/"
    jit = [kw for e, kw in st.audit.events if e == "sso_jit_provisioned"]
    assert jit[0]["payload"]["email"] == "i***@evil.com"
    assert "intruder@evil.com" not in repr(st.audit.events)


def test_mask_email():
    assert mask_email("wisnu@ihsansolusi.co.id") == "w***@ihsansolusi.co.id"
    assert mask_email(None) is None


def _as(client, cookie):
    client.cookies.clear()
    client.cookies.set("isf_sid", cookie)
    return client


def _login_cookie(client, username="ADMIN", password="admin123"):
    client.cookies.clear()
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return client.cookies.get("isf_sid")


def test_google_start_limits_new_anonymous_sessions(clock, monkeypatch):
    monkeypatch.setattr(server_session, "ANON_SESSIONS_PER_IP_PER_MINUTE", 2)
    client, _ = _setup()
    for _ in range(2):
        client.cookies.clear()
        assert client.get("/api/auth/google/start").status_code == 302
    assert client.get("/api/auth/google/start").status_code == 302
    client.cookies.clear()
    assert client.get("/api/auth/google/start").status_code == 429
