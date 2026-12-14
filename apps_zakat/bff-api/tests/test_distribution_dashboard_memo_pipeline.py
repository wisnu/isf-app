"""BFF Dashboard Program — memo-pipeline: gate any-of, paksa memo_type & cabang, 422."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.modules.distribution import dashboard as mod
from app.services import auth as auth_mod
from app.services.auth import establish_session, register_exception_handlers

CSRF = {"X-Requested-With": "XMLHttpRequest"}
URL = "/api/distribution/dashboard/memo-pipeline"
Q = {"date_from": "2026-01-01", "date_to": "2026-12-14"}


class _Resp:
    status_code = 200

    def json(self):
        return {"data": {"stages": []}}


class _FakeDB:
    session_version = 0

    async def get_user_by_id(self, user_id):
        return {"id": user_id, "username": user_id, "session_version": 0}

    async def get_menus_by_roles(self, roles):
        return []


def _client(session: dict) -> TestClient:
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    register_exception_handlers(app)
    app.state.auth_db = _FakeDB()
    app.state.audit = None

    @app.post("/__login")
    async def _login(request: Request):
        s = await request.json()
        primary = s.get("primary_branch")
        profile = {
            "roles": [{"role_id": "X"}],
            "branches": [{"branch_code": primary, "is_primary": True}],
            "primary_branch": primary,
            "branch_access": s["branch_access"],
            "menus": [],
        }

        class _Ident:
            async def fetch_profile(self, key):
                return profile

        request.app.state.identity_client = _Ident()
        establish_session(
            request, user_id=s["user_id"], identity_key=s["user_id"],
            profile=profile, session_version=0, active_tenant_id=None,
        )
        return {"ok": True}

    app.include_router(mod.router)
    c = TestClient(app, headers=CSRF)
    c.post("/__login", json=session)
    return c


@pytest.fixture
def setup(monkeypatch):
    rec: list[dict] = []
    granted: set[str] = set()

    async def fake_get(path, params=None):
        rec.append({"path": path, "params": dict(params or {})})
        return _Resp()

    monkeypatch.setattr(mod, "get_api_python", fake_get)
    monkeypatch.setattr(
        auth_mod, "menus_allow", lambda menus, key, action: key in granted
    )

    async def fake_has_menu(request, key, action="view"):
        return key in granted

    monkeypatch.setattr(mod, "has_menu", fake_has_menu)
    auth_mod.invalidate_menu_cache()
    yield rec, granted
    auth_mod.invalidate_menu_cache()


ALL = {"user_id": "HADI", "branch_access": "all", "primary_branch": "001"}
SINGLE = {"user_id": "RAIS", "branch_access": "single", "primary_branch": "001"}
REG, NON = mod._MENU_REGULAR, mod._MENU_NON_REGULAR


def test_denied_without_any_menu(setup):
    rec, _ = setup
    r = _client(ALL).get(URL, params=Q)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "MENU_DENIED"
    assert rec == []


def test_one_key_passes_and_forces_memo_type(setup):
    rec, granted = setup
    granted.add(REG)
    assert _client(ALL).get(URL, params={**Q, "memo_type": "N"}).status_code == 200
    assert rec[-1]["params"]["memo_type"] == "R"
    granted.clear()
    granted.add(NON)
    _client(ALL).get(URL, params=Q)
    assert rec[-1]["params"]["memo_type"] == "N"


def test_both_keys_param_free(setup):
    rec, granted = setup
    granted.update({REG, NON})
    _client(ALL).get(URL, params=Q)
    assert "memo_type" not in rec[-1]["params"]
    _client(ALL).get(URL, params={**Q, "memo_type": "N", "branch_code": "002"})
    assert rec[-1]["params"]["memo_type"] == "N"
    assert rec[-1]["params"]["branch_code"] == "002"
    assert "scope_branch" not in rec[-1]["params"]


def test_single_branch_forced(setup):
    rec, granted = setup
    granted.update({REG, NON})
    _client(SINGLE).get(URL, params={**Q, "branch_code": "999"})
    p = rec[-1]["params"]
    assert p["branch_code"] == "001"
    assert p["scope_branch"] == "001"


@pytest.mark.parametrize(
    "params",
    [
        {"date_to": "2026-12-14"},
        {"date_from": "2026-01-01"},
        {**Q, "memo_type": "X"},
    ],
)
def test_validation_422_without_downstream(setup, params):
    rec, granted = setup
    granted.update({REG, NON})
    r = _client(ALL).get(URL, params=params)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert rec == []


# ── Detail memo (panel kartu) ────────────────────────────────────────────────

def test_detail_denied_without_any_menu(setup):
    rec, _ = setup
    r = _client(ALL).get(f"{URL}/7")
    assert r.status_code == 403 and rec == []


def test_detail_forces_memo_type_and_branch(setup):
    rec, granted = setup
    granted.add(NON)
    assert _client(SINGLE).get(f"{URL}/7", params={"memo_type": "R", "scope_branch": "999"}).status_code == 200
    assert rec[-1]["path"].endswith("/memo-pipeline/7")
    assert rec[-1]["params"] == {"memo_type": "N", "scope_branch": "001"}


def test_detail_all_branch_both_keys_no_params(setup):
    rec, granted = setup
    granted.update({REG, NON})
    _client(ALL).get(f"{URL}/7", params={"memo_type": "R", "scope_branch": "002"})
    assert rec[-1]["params"] == {}


def test_detail_non_int_id_422(setup):
    rec, granted = setup
    granted.update({REG, NON})
    assert _client(ALL).get(f"{URL}/abc").status_code == 422
    assert rec == []
