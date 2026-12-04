"""Fase 6 hardening: S11 (docs mati di production), S10 (CSRF header custom +
CORS dipersempit), S13 (invalidasi cache menu lintas worker via versi global)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import auth as auth_mod
from app.shared.config import Settings

ORIGIN = "http://localhost:5173"


def _settings(app_env: str = "test") -> Settings:
    return Settings(
        app_env=app_env,
        session_secret="a-very-strong-secret-for-tests-123",
        internal_api_token="internal-token-for-tests-1234567890",
        cors_origin=ORIGIN,
    )


def _client(app_env: str = "test", **kw) -> TestClient:
    # Tanpa context manager → lifespan (auth DB) tidak dijalankan.
    return TestClient(create_app(_settings(app_env)), raise_server_exceptions=False, **kw)


# --------------------------------------------------------------------------- S11

@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_docs_disabled_in_production(path):
    assert _client("production").get(path).status_code == 404


@pytest.mark.parametrize("path", ["/docs", "/openapi.json"])
def test_docs_enabled_outside_production(path):
    assert _client("test").get(path).status_code == 200


def test_openapi_schema_still_generatable_in_production():
    app = create_app(_settings("production"))
    assert app.openapi_url is None
    assert "/api/auth/login" in app.openapi()["paths"]


# --------------------------------------------------------------------------- S10

@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_mutation_without_csrf_header_rejected(method):
    r = getattr(_client(), method)("/api/auth/logout")
    assert r.status_code == 403
    body = r.json()
    assert body["error"]["code"] == "CSRF_REJECTED"
    assert body["meta"]["request_id"]
    assert r.headers.get("x-request-id") == body["meta"]["request_id"]


def test_mutation_with_wrong_csrf_value_rejected():
    r = _client().post("/api/auth/logout", headers={"X-Requested-With": "fetch"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "CSRF_REJECTED"


def test_mutation_with_csrf_header_passes_middleware():
    # Lolos CSRF → sampai ke validasi body (422), bukan 403.
    r = _client().post("/api/auth/login", json={}, headers={"X-Requested-With": "XMLHttpRequest"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_safe_methods_and_non_api_paths_not_checked():
    c = _client()
    assert c.get("/health").status_code == 200
    # GET (termasuk callback OAuth Google) tidak butuh header.
    assert c.get("/api/auth/me").status_code == 401
    # Path di luar /api/ tidak diperiksa (405 dari router, bukan 403 CSRF).
    assert c.post("/health").status_code == 405


def test_csrf_rejection_carries_cors_headers_for_allowed_origin():
    r = _client().post("/api/auth/logout", headers={"Origin": ORIGIN})
    assert r.status_code == 403
    assert r.headers.get("access-control-allow-origin") == ORIGIN
    assert r.headers.get("access-control-allow-credentials") == "true"


def test_cors_preflight_allows_only_used_headers_and_methods():
    c = _client()
    ok = c.options(
        "/api/auth/login",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-requested-with,x-request-id",
        },
    )
    assert ok.status_code == 200
    allowed = ok.headers["access-control-allow-methods"]
    assert set(m.strip() for m in allowed.split(",")) == {
        "GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"
    }

    bad_header = c.options(
        "/api/auth/login",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-evil",
        },
    )
    assert bad_header.status_code == 400

    bad_method = c.options(
        "/api/auth/login",
        headers={"Origin": ORIGIN, "Access-Control-Request-Method": "TRACE"},
    )
    assert bad_method.status_code == 400


# --------------------------------------------------------------------------- S13

class _FakeDB:
    def __init__(self, version: int | None = 0):
        self.version = version
        self.menu_calls = 0
        self.version_calls = 0
        self.fail_version = False

    async def get_menus_by_roles(self, roles):
        self.menu_calls += 1
        return [{"menu_key": "m.x", "actions": ["view"], "v": self.version}]

    async def get_menu_cache_version(self):
        self.version_calls += 1
        if self.fail_version:
            raise RuntimeError("relation does not exist")
        return self.version

    async def bump_menu_cache_version(self):
        self.version = (self.version or 0) + 1
        return self.version


@pytest.fixture
def clock(monkeypatch):
    now = {"t": 1000.0}
    monkeypatch.setattr(auth_mod.time, "monotonic", lambda: now["t"])
    monkeypatch.setattr(auth_mod, "_menu_version", None)
    monkeypatch.setattr(auth_mod, "_menu_version_checked_at", None)
    auth_mod.invalidate_menu_cache()
    return now


async def test_menu_cache_dropped_when_global_version_changes(clock):
    db = _FakeDB(version=0)
    await auth_mod.get_menus_for_roles(["R"], db)
    await auth_mod.get_menus_for_roles(["R"], db)
    assert db.menu_calls == 1

    # Worker lain menaikkan versi (mis. admin ubah role-menu di worker lain).
    db.version = 1
    clock["t"] += 1  # masih dalam interval cek → cache lama dipakai
    await auth_mod.get_menus_for_roles(["R"], db)
    assert db.menu_calls == 1

    clock["t"] += auth_mod._MENU_VERSION_CHECK_INTERVAL
    menus = await auth_mod.get_menus_for_roles(["R"], db)
    assert db.menu_calls == 2
    assert menus[0]["v"] == 1


async def test_version_checked_at_most_once_per_interval(clock):
    db = _FakeDB(version=3)
    for _ in range(10):
        await auth_mod.get_menus_for_roles(["R"], db)
    assert db.version_calls == 1
    clock["t"] += auth_mod._MENU_VERSION_CHECK_INTERVAL + 0.1
    await auth_mod.get_menus_for_roles(["R"], db)
    assert db.version_calls == 2
    assert db.menu_calls == 1  # versi sama → cache tetap


async def test_version_unreadable_falls_back_to_ttl(clock):
    db = _FakeDB(version=0)
    db.fail_version = True
    await auth_mod.get_menus_for_roles(["R"], db)
    clock["t"] += 10
    await auth_mod.get_menus_for_roles(["R"], db)
    assert db.menu_calls == 1  # cache tetap dipakai, request tidak gagal
    clock["t"] += auth_mod._CACHE_TTL
    await auth_mod.get_menus_for_roles(["R"], db)
    assert db.menu_calls == 2


async def test_db_without_version_support_still_works(clock):
    class _Legacy:
        async def get_menus_by_roles(self, roles):
            return []

    assert await auth_mod.get_menus_for_roles(["R"], _Legacy()) == []


async def test_bump_menu_cache_version_clears_local_and_bumps_global(clock):
    db = _FakeDB(version=5)
    await auth_mod.get_menus_for_roles(["R"], db)
    await auth_mod.bump_menu_cache_version(db)
    assert db.version == 6
    assert auth_mod._menu_cache == {}
    assert auth_mod._menu_version == 6
    # Worker ini tidak membuang cache dua kali untuk bump miliknya sendiri.
    await auth_mod.get_menus_for_roles(["R"], db)
    await auth_mod.get_menus_for_roles(["R"], db)
    assert db.menu_calls == 2


async def test_bump_failure_does_not_raise(clock):
    class _Broken(_FakeDB):
        async def bump_menu_cache_version(self):
            raise RuntimeError("db down")

    await auth_mod.bump_menu_cache_version(_Broken())
    await auth_mod.bump_menu_cache_version(None)
    assert auth_mod._menu_cache == {}


# S13 — lapisan DB (tabel isf_auth.menu_cache_version di DB test).

@pytest.fixture
async def auth_db(fresh_isf_auth):
    from app.services.auth_db import AuthDB
    from app.shared.db import close_pool, init_pool

    await init_pool(fresh_isf_auth)
    try:
        yield AuthDB()
    finally:
        await close_pool()


async def test_auth_db_menu_cache_version_bump(auth_db):
    before = await auth_db.get_menu_cache_version()
    assert isinstance(before, int)
    assert await auth_db.bump_menu_cache_version() == before + 1
    assert await auth_db.get_menu_cache_version() == before + 1
