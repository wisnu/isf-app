"""Unit test (tanpa DB) untuk require_menu action check + sanitasi redirect Google SSO."""

from __future__ import annotations

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.modules.core.auth_google import _safe_post_login_redirect
from app.services import auth as auth_mod
from app.services.auth import establish_session, register_exception_handlers, require_menu

# S10: client test = browser web-vue → kirim header CSRF.
CSRF_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


class _FakeDB:
    def __init__(self, menus: list[dict]):
        self._menus = menus

    async def get_user_by_id(self, user_id):
        return {"id": user_id, "session_version": 0}

    async def get_menus_by_roles(self, roles):
        return self._menus


class _FakeRoleIdentity:
    async def fetch_profile(self, key):
        return {"roles": [{"id_peran": "R1"}], "branches": [], "menus": []}


def _make_client(menus: list[dict]) -> TestClient:
    auth_mod._menu_cache.clear()
    auth_mod.invalidate_profile_cache()
    app = FastAPI()
    register_exception_handlers(app)
    app.add_middleware(SessionMiddleware, secret_key="test-secret-12345")
    app.state.auth_db = _FakeDB(menus)
    app.state.identity_client = _FakeRoleIdentity()

    @app.post("/_login")
    async def _login(request: Request):
        establish_session(
            request, user_id="U1", identity_key="U1",
            profile={"roles": [{"id_peran": "R1"}], "branches": []},
            session_version=0, active_tenant_id=None,
        )
        return {}

    @app.get("/x")
    async def get_x(_: str = Depends(require_menu("m.key"))):
        return {"ok": True}

    @app.post("/x")
    async def post_x(_: str = Depends(require_menu("m.key"))):
        return {"ok": True}

    @app.put("/x")
    async def put_x(_: str = Depends(require_menu("m.key"))):
        return {"ok": True}

    @app.patch("/x")
    async def patch_x(_: str = Depends(require_menu("m.key"))):
        return {"ok": True}

    @app.delete("/x")
    async def delete_x(_: str = Depends(require_menu("m.key"))):
        return {"ok": True}

    @app.post("/x/search")
    async def search_x(_: str = Depends(require_menu("m.key", action="view"))):
        return {"ok": True}

    client = TestClient(app, headers=CSRF_HEADERS)
    client.post("/_login")
    return client


def test_require_menu_unauthenticated_401():
    auth_mod._menu_cache.clear()
    client = _make_client([{"menu_key": "m.key", "actions": ["view"]}])
    client.cookies.clear()
    assert client.get("/x").status_code == 401


def test_view_only_cannot_write():
    client = _make_client([{"menu_key": "m.key", "actions": ["view"]}])
    assert client.get("/x").status_code == 200
    assert client.post("/x/search").status_code == 200  # explicit action="view"
    for method in ("post", "put", "patch", "delete"):
        r = getattr(client, method)("/x")
        assert r.status_code == 403, method
        assert r.json()["error"]["code"] == "MENU_DENIED"


@pytest.mark.parametrize(
    "action,method",
    [("tambah", "post"), ("edit", "put"), ("edit", "patch"), ("hapus", "delete")],
)
def test_method_maps_to_action(action, method):
    client = _make_client([{"menu_key": "m.key", "actions": [action]}])
    assert getattr(client, method)("/x").status_code == 200
    # aksi lain tetap ditolak
    assert client.get("/x").status_code == 403


def test_other_menu_key_does_not_grant():
    client = _make_client([{"menu_key": "other", "actions": ["view", "tambah", "edit", "hapus"]}])
    assert client.get("/x").status_code == 403


@pytest.mark.parametrize(
    "value,expected",
    [
        ("/", "/"),
        ("/finance/coa?x=1", "/finance/coa?x=1"),
        ("//evil.com", "/"),
        ("/\\evil.com", "/"),
        ("/foo\\bar", "/"),
        ("https://evil.com", "/"),
        ("evil.com", "/"),
        ("", "/"),
        (None, "/"),
        ("/a\r\nSet-Cookie: x", "/"),
        ("/\tevil", "/"),
    ],
)
def test_safe_post_login_redirect(value, expected):
    assert _safe_post_login_redirect(value) == expected


# --- Google callback: session.clear() + branch_access + redirect aman ---------

class _FakeGoogle:
    is_available = True

    def authorization_url(self, state, challenge):
        return "https://accounts.example/auth"

    async def exchange_code(self, code, verifier):
        return {"id_token": "tok"}

    def verify_id_token(self, tok):
        return {"email": "a@ihsansolusi.co.id", "email_verified": True}

    def email_allowed(self, email):
        return True

    async def resolve_user(self, claims):
        return "A@IHSANSOLUSI.CO.ID", False


class _FakeAudit:
    async def log(self, *a, **kw):
        return None


class _FakeIdentity:
    async def fetch_profile(self, key):
        return {
            "roles": [{"id_peran": "KEU"}],
            "branches": [{"kode_cabang": "001", "is_primary": True}],
            "menus": [],
            "branch_access": "all",
        }


class _FakeTenantDB:
    async def get_user_tenants(self, user_id):
        return [{"id": "T1", "is_default": True}]

    async def get_user_by_id(self, user_id):
        return {"id": user_id, "session_version": 0}

    async def count_login_failures(self, username, ip, since):
        return 0

    async def record_login_failure(self, username, ip, at, prune_before):
        return None

    async def clear_login_failures(self, username, ip):
        return None


def _google_client(captured: dict) -> TestClient:
    from types import SimpleNamespace

    from app.modules.core.auth_google import router as google_router

    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="test-secret-12345")
    app.state.settings = SimpleNamespace(frontend_base_url="http://fe")
    app.state.google_provider = _FakeGoogle()
    app.state.auth_db = _FakeTenantDB()
    app.state.audit = _FakeAudit()
    app.state.identity_client = _FakeIdentity()
    app.include_router(google_router, prefix="/api")

    @app.get("/_seed")
    async def _seed(request: Request):
        request.session["stale_key"] = "from-previous-user"
        return {}

    @app.get("/_dump")
    async def _dump(request: Request):
        captured.update(dict(request.session))
        return {}

    return TestClient(app, follow_redirects=False, headers=CSRF_HEADERS)


@pytest.mark.parametrize(
    "redirect,expected_location",
    [("/finance/coa", "http://fe/finance/coa"), ("//evil.com", "http://fe/"), ("/\\evil.com", "http://fe/")],
)
def test_google_callback_clears_session_and_sanitizes_redirect(redirect, expected_location):
    captured: dict = {}
    client = _google_client(captured)
    client.get("/_seed")
    r = client.get("/api/auth/google/start", params={"redirect": redirect})
    assert r.status_code == 302
    # ambil state dari session via dump
    client.get("/_dump")
    state = captured["google_state"]
    captured.clear()

    r = client.get("/api/auth/google/callback", params={"code": "c", "state": state})
    assert r.status_code == 302
    assert r.headers["location"] == expected_location

    client.get("/_dump")
    assert "stale_key" not in captured
    assert captured["user_id"] == "A@IHSANSOLUSI.CO.ID"
    assert captured["branch_access"] == "all"
    assert captured["primary_branch"] == "001"
    assert captured["active_tenant_id"] == "T1"
