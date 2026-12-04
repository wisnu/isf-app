"""Test hardening keamanan BFF zakat (tanpa Postgres / api-python).

- mapping HTTP method → action role_menu_permission (`require_menu`)
- validator redirect pasca-login Google (open redirect)
- override identitas & branch di body dari session (`session_ctx`)
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.modules.core.auth_google import safe_post_login_path
from app.services import auth as auth_mod
from app.services.auth import (
    AppHTTPError,
    action_for_method,
    establish_session,
    invalidate_menu_cache,
    menus_allow,
    register_exception_handlers,
    require_any_menu,
    require_menu,
)
from app.services.session_ctx import apply_session, resolve_branch

# S10: client test = browser web-vue → kirim header CSRF.
CSRF_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


# ---------------------------------------------------------------------------
# Mapping method → action
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "method,expected",
    [
        ("GET", "view"),
        ("get", "view"),
        ("HEAD", "view"),
        ("POST", "tambah"),
        ("PUT", "edit"),
        ("PATCH", "edit"),
        ("DELETE", "hapus"),
        ("PROPFIND", "edit"),  # tak dikenal → fail-closed (bukan view)
        ("", "edit"),
    ],
)
def test_action_for_method(method, expected):
    assert action_for_method(method) == expected


def test_menus_allow():
    menus = [{"menu_key": "a", "actions": ["view", "tambah"]}, {"menu_key": "b", "actions": []}]
    assert menus_allow(menus, "a", "view")
    assert menus_allow(menus, "a", "tambah")
    assert not menus_allow(menus, "a", "hapus")
    assert not menus_allow(menus, "b", "view")
    assert not menus_allow(menus, "c", "view")


def test_require_menu_rejects_invalid_action():
    with pytest.raises(ValueError):
        require_menu("x", action="delete")


class _FakeDB:
    def __init__(self, menus: list[dict]):
        self.menus = menus
        self.session_version = 0

    async def get_user_by_id(self, user_id):
        return {"id": user_id, "username": user_id, "session_version": self.session_version}

    async def get_menus_by_roles(self, roles):
        return self.menus


class _FakeIdentity:
    """Profil identity palsu yang dibangun dari dict gaya session (mutable)."""

    def __init__(self, session: dict | None = None):
        self.session = dict(session or {})

    def profile(self) -> dict:
        s = self.session
        primary = s.get("primary_branch")
        branches = s.get("branches") or ([primary] if primary else [])
        return {
            "roles": [{"role_id": r} for r in s.get("roles") or []],
            "branches": [{"branch_code": b, "is_primary": b == primary} for b in branches],
            "primary_branch": primary,
            "branch_access": s.get("branch_access", "single"),
            "menus": [],
        }

    async def fetch_profile(self, key):
        return self.profile()


def _fake_login(request: Request, session: dict) -> None:
    """Login palsu lewat jalur produksi (`establish_session`) + identity palsu."""
    ident = _FakeIdentity(session)
    request.app.state.identity_client = ident
    establish_session(
        request,
        user_id=session["user_id"],
        identity_key=session["user_id"],
        profile=ident.profile(),
        session_version=request.app.state.auth_db.session_version,
        active_tenant_id=session.get("active_tenant_id"),
    )


def _make_app(menus: list[dict]) -> FastAPI:
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    register_exception_handlers(app)
    app.state.auth_db = _FakeDB(menus)
    app.state.audit = None

    @app.post("/login")
    async def _login(request: Request):
        _fake_login(request, await request.json())
        return {"ok": True}

    gate = require_menu("m.x")

    @app.get("/r")
    async def _get(_: str = Depends(gate)):
        return {"ok": True}

    @app.post("/r")
    async def _post(_: str = Depends(gate)):
        return {"ok": True}

    @app.put("/r")
    async def _put(_: str = Depends(gate)):
        return {"ok": True}

    @app.patch("/r")
    async def _patch(_: str = Depends(gate)):
        return {"ok": True}

    @app.delete("/r")
    async def _delete(_: str = Depends(gate)):
        return {"ok": True}

    @app.post("/preview")
    async def _preview(_: str = Depends(require_menu("m.x", action="view"))):
        return {"ok": True}

    @app.get("/any")
    async def _any(_: str = Depends(require_any_menu("m.y", "m.x", action="view"))):
        return {"ok": True}

    return app


@pytest.fixture(autouse=True)
def _clear_cache():
    invalidate_menu_cache()
    auth_mod.invalidate_profile_cache()
    yield
    invalidate_menu_cache()
    auth_mod.invalidate_profile_cache()


def _client(actions: list[str]) -> TestClient:
    invalidate_menu_cache()  # cache menu keyed by roles → jangan bocor antar-klien
    c = TestClient(_make_app([{"menu_key": "m.x", "actions": actions}]))
    c.post("/login", json={"user_id": "U1", "roles": ["R1"]})
    return c


def test_view_only_role_cannot_write():
    c = _client(["view"])
    assert c.get("/r").status_code == 200
    for m in ("post", "put", "patch", "delete"):
        r = getattr(c, m)("/r")
        assert r.status_code == 403, m
        assert r.json()["error"]["code"] == "MENU_DENIED"
    # POST read-only dengan action eksplisit 'view' tetap lolos
    assert c.post("/preview").status_code == 200


def test_each_action_maps_to_method():
    assert _client(["tambah"]).post("/r").status_code == 200
    assert _client(["tambah"]).put("/r").status_code == 403
    assert _client(["edit"]).put("/r").status_code == 200
    assert _client(["edit"]).patch("/r").status_code == 200
    assert _client(["edit"]).delete("/r").status_code == 403
    assert _client(["hapus"]).delete("/r").status_code == 200
    assert _client(["hapus"]).get("/r").status_code == 403


def test_require_menu_401_without_session():
    c = TestClient(_make_app([]))
    assert c.get("/r").status_code == 401


def test_require_any_menu():
    assert _client(["view"]).get("/any").status_code == 200
    assert _client(["tambah"]).get("/any").status_code == 403


def test_invalidate_menu_cache_clears():
    auth_mod._menu_cache[frozenset({"R"})] = ([], 0.0)
    invalidate_menu_cache()
    assert auth_mod._menu_cache == {}


# ---------------------------------------------------------------------------
# Open redirect
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "value,expected",
    [
        ("/", "/"),
        ("/finance/dashboard", "/finance/dashboard"),
        ("/a?b=1#c", "/a?b=1#c"),
        ("//evil.com", "/"),
        ("//evil.com/path", "/"),
        ("/\\evil.com", "/"),
        ("\\\\evil.com", "/"),
        ("https://evil.com", "/"),
        ("javascript:alert(1)", "/"),
        ("evil.com", "/"),
        ("", "/"),
        (None, "/"),
        ("/foo\r\nSet-Cookie: x=1", "/"),
        ("/\tevil", "/"),
    ],
)
def test_safe_post_login_path(value, expected):
    assert safe_post_login_path(value) == expected


# ---------------------------------------------------------------------------
# Session override body
# ---------------------------------------------------------------------------

def _req(**session) -> SimpleNamespace:
    return SimpleNamespace(session=session)


def test_apply_session_overrides_identity_fields():
    req = _req(user_id="U1", branch_access="single", primary_branch="001")
    body = {
        "created_by": "ATTACKER",
        "updated_by": "ATTACKER",
        "user_id": "ATTACKER",
        "inputer_id": "ATTACKER",
        "authorized_user": "ATTACKER",
        "user_input": "ATTACKER",
        "name": "keep",
    }
    out = apply_session(req, body)
    for k in ("created_by", "updated_by", "user_id", "inputer_id", "authorized_user", "user_input"):
        assert out[k] == "U1", k
    assert out["name"] == "keep"
    # identity eksplisit selalu di-set walau tidak dikirim client
    assert apply_session(req, {}, identity=("inputer_id",), branch_field=None) == {"inputer_id": "U1"}


def test_apply_session_single_branch_locked():
    req = _req(user_id="U1", branch_access="single", primary_branch="001")
    assert apply_session(req, {}, force_branch=True)["branch_code"] == "001"
    assert apply_session(req, {"branch_code": "001"})["branch_code"] == "001"
    # update tanpa branch di body tidak disentuh
    assert "branch_code" not in apply_session(req, {"x": 1})
    with pytest.raises(AppHTTPError) as ei:
        apply_session(req, {"branch_code": "002"})
    assert ei.value.status_code == 403
    assert ei.value.content["error"]["code"] == "BRANCH_DENIED"


def test_apply_session_single_without_primary_denied():
    req = _req(user_id="U1", branch_access="single", primary_branch=None)
    with pytest.raises(AppHTTPError) as ei:
        resolve_branch(req, None)
    assert ei.value.status_code == 403


def test_apply_session_all_access_may_choose_branch():
    req = _req(user_id="U1", branch_access="all", primary_branch="001")
    assert apply_session(req, {"branch_code": "005"})["branch_code"] == "005"
    assert apply_session(req, {}, force_branch=True)["branch_code"] == "001"
    req2 = _req(user_id="U1", branch_access="all", primary_branch=None)
    assert apply_session(req2, {}, force_branch=True)["branch_code"] == "001"


def test_apply_session_requires_login_and_object_body():
    with pytest.raises(AppHTTPError) as ei:
        apply_session(_req(), {"a": 1})
    assert ei.value.status_code == 401
    with pytest.raises(AppHTTPError) as ei:
        apply_session(_req(user_id="U1"), [1, 2])
    assert ei.value.status_code == 422


# ---------------------------------------------------------------------------
# Integrasi: app penuh, auth DB palsu, downstream di-mock
# ---------------------------------------------------------------------------

from unittest.mock import AsyncMock, patch  # noqa: E402

import httpx  # noqa: E402

from app.main import create_app  # noqa: E402
from app.shared.config import Settings  # noqa: E402


def _full_client(menus: list[dict], session: dict) -> TestClient:
    invalidate_menu_cache()
    app = create_app(Settings(app_env="test", session_secret="test-secret-12345"))
    app.state.auth_db = _FakeDB(menus)
    app.state.audit = None

    async def _login(request: Request):
        _fake_login(request, session)
        return {"ok": True}

    app.add_api_route("/__test_login", _login, methods=["POST"])
    c = TestClient(app, headers=CSRF_HEADERS)  # tanpa context manager → lifespan (DB) tidak jalan
    c.post("/__test_login")
    return c


_OK = httpx.Response(200, json={"data": {}, "meta": {}})
_SINGLE = {"user_id": "U1", "roles": ["R1"], "branch_access": "single", "primary_branch": "001"}


def test_dashboard_requires_login_and_menu():
    c = TestClient(create_app(Settings(app_env="test", session_secret="test-secret-12345")), headers=CSRF_HEADERS)
    c.app.state.auth_db = _FakeDB([])
    assert c.get("/api/finance/dashboard/finance/kpis").status_code == 401

    with patch("app.modules.finance.dashboard.get_report_api", new=AsyncMock(return_value=_OK)) as m:
        c = _full_client([{"menu_key": "finance.coa", "actions": ["view"]}], _SINGLE)
        assert c.get("/api/finance/dashboard/finance/kpis").status_code == 403
        assert c.get("/api/finance/dashboard/fund-distribution/kpis").status_code == 403
        m.assert_not_called()

        c = _full_client([{"menu_key": "dashboard.overview", "actions": ["view"]}], _SINGLE)
        assert c.get("/api/finance/dashboard/finance/kpis").status_code == 200
        assert c.get("/api/finance/dashboard/fund-distribution/kpis").status_code == 403

        c = _full_client([{"menu_key": "dashboard.distribution", "actions": ["view"]}], _SINGLE)
        assert c.get("/api/finance/dashboard/fund-distribution/memo").status_code == 200


def test_view_only_role_cannot_write_partner():
    with patch("app.modules.distribution.partner.post_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _full_client([{"menu_key": "distribution.partner.list", "actions": ["view"]}], _SINGLE)
        r = c.post("/api/distribution/partner", json={"name": "x"})
        assert r.status_code == 403
        assert c.delete("/api/distribution/partner/1").status_code == 403
        m.assert_not_called()


def test_write_body_identity_and_branch_overridden():
    with patch("app.modules.distribution.proposal.post_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _full_client(
            [{"menu_key": "distribution.proposal.list", "actions": ["view", "tambah", "edit"]}],
            _SINGLE,
        )
        r = c.post("/api/distribution/proposal", json={"title": "t", "created_by": "EVIL"})
        assert r.status_code == 200
        sent = m.call_args.kwargs["json_body"]
        assert sent["created_by"] == "U1"
        assert sent["branch_code"] == "001"

        m.reset_mock()
        r = c.post("/api/distribution/proposal", json={"title": "t", "branch_code": "009"})
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "BRANCH_DENIED"
        m.assert_not_called()


def test_receivable_no_fallback_to_body_branch_for_single_user():
    with patch("httpx.AsyncClient.request", new=AsyncMock(return_value=_OK)) as m:
        c = _full_client([{"menu_key": "finance.transactions.receivable", "actions": ["tambah"]}], _SINGLE)
        r = c.post("/api/finance/transaction/receivable", json={"branch_code": "002", "inputer_id": "EVIL"})
        assert r.status_code == 403
        m.assert_not_called()
        r = c.post("/api/finance/transaction/receivable", json={"inputer_id": "EVIL"})
        assert r.status_code == 200
        sent = m.call_args.kwargs["json"]
        assert sent["inputer_id"] == "U1" and sent["branch_code"] == "001"


def test_monitoring_unknown_entity_and_precheck_before_downstream():
    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=_OK)) as g, \
         patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as p:
        c = _full_client([{"menu_key": "finance.monitoring.authorization", "actions": ["view", "tambah"]}], _SINGLE)
        r = c.post(
            "/api/finance/monitoring/authorization/save-and-submit/",
            json={"entity_type": "tidak_ada", "module": "keuangan", "payload": {}},
        )
        assert r.status_code == 403
        assert c.get("/api/finance/monitoring/authorization/user-limit/?entity_type=tidak_ada").status_code == 403
        # tidak punya 'edit' di menu entity mana pun → 403 sebelum fetch detail
        assert c.put("/api/finance/monitoring/authorization/submission/1", json={"payload": {}}).status_code == 403
        assert c.delete("/api/finance/monitoring/authorization/submission/1").status_code == 403
        # approve butuh 'edit' di menu monitoring
        assert c.post("/api/finance/monitoring/authorization/submission/1/approve").status_code == 403
        g.assert_not_called()
        p.assert_not_called()


def test_monitoring_payload_action_delete_requires_hapus():
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as p:
        c = _full_client([{"menu_key": "finance.bank", "actions": ["view", "tambah"]}], _SINGLE)
        body = {"entity_type": "bank", "module": "keuangan", "payload": {"action": "delete"}}
        assert c.post("/api/finance/monitoring/authorization/save-and-submit/", json=body).status_code == 403
        body["payload"]["action"] = "create"
        assert c.post("/api/finance/monitoring/authorization/save-and-submit/", json=body).status_code == 200
        assert p.call_args.kwargs["params"]["user_id"] == "U1"


def test_hc_zis_parse_params_not_injected():
    with patch("app.modules.finance.upload.post_multipart_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _full_client([{"menu_key": "finance.upload.zis_routine", "actions": ["view"]}], _SINGLE)
        r = c.post(
            "/api/finance/upload/hc-zis/parse",
            params={"tanggal_transaksi": "2026-01-01&branch_code=999"},
            files={"file": ("a.xlsx", b"PK\x03\x04x")},  # signature xlsx (S5)
        )
        assert r.status_code == 200  # parse = preview → cukup 'view'
        args, kwargs = m.call_args
        assert args[0] == "/api/finance/upload/hc-zis/parse"
        assert kwargs["params"] == {"tanggal_transaksi": "2026-01-01&branch_code=999", "branch_code": "001"}
