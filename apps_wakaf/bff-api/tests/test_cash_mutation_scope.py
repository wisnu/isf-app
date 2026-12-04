"""H5 — /cash-mutation + dashboard rekening wajib scope cabang (tanpa Postgres / report-api)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.modules.finance import dashboard as dashboard_mod
from app.modules.finance import reports as reports_mod
from app.services import auth as auth_mod
from app.services.auth import establish_session, register_exception_handlers

CSRF_HEADERS = {"X-Requested-With": "XMLHttpRequest"}
_MENUS = [
    {"menu_key": "finance.reports.daily_cash", "actions": ["view"]},
    {"menu_key": "dashboard.finance", "actions": ["view"]},
]
_OK = httpx.Response(200, json={"data": {}, "meta": {}})
_CM = "/api/finance/report/cash-mutation"
_BASE = {"account": "A1", "begin": "2026-01-01", "end": "2026-01-31"}


class _FakeDB:
    async def get_user_by_id(self, user_id):
        return {"id": user_id, "session_version": 0}

    async def get_menus_by_roles(self, roles):
        return _MENUS


class _FakeIdentity:
    def __init__(self, profile: dict):
        self._profile = profile

    async def fetch_profile(self, key):
        return self._profile


def _client(access: str, primary: str) -> TestClient:
    auth_mod._menu_cache.clear()
    auth_mod.invalidate_profile_cache()
    app = FastAPI()
    register_exception_handlers(app)
    app.add_middleware(SessionMiddleware, secret_key="test-secret-12345")
    app.state.auth_db = _FakeDB()
    profile = {
        "roles": [{"id_peran": "R1"}], "branches": [], "menus": [],
        "primary_branch": primary, "branch_access": access,
    }
    app.state.identity_client = _FakeIdentity(profile)
    app.include_router(reports_mod.router)
    app.include_router(dashboard_mod.router)

    @app.post("/_login")
    async def _login(request: Request):
        establish_session(
            request, user_id="U1", identity_key="U1",
            profile=profile, session_version=0, active_tenant_id=None,
        )
        return {}

    c = TestClient(app, headers=CSRF_HEADERS)
    c.post("/_login")
    return c


@pytest.fixture
def report_mock():
    with patch.object(reports_mod, "get_report_api", new=AsyncMock(return_value=_OK)) as m:
        yield m


def test_single_default_branch_forwarded(report_mock):
    c = _client("single", "001")
    assert c.get(_CM, params=_BASE).status_code == 200
    assert report_mock.call_args.kwargs["params"]["branch"] == "001"


def test_single_other_branch_denied(report_mock):
    c = _client("single", "001")
    r = c.get(_CM, params={**_BASE, "branch": "002"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    report_mock.assert_not_called()


def test_all_access_without_branch_requires_branch(report_mock):
    c = _client("all", "001")
    r = c.get(_CM, params=_BASE)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "BRANCH_REQUIRED"
    r = c.get(_CM, params={**_BASE, "branch": "ALL"})
    assert r.status_code == 400
    report_mock.assert_not_called()


def test_all_access_with_branch_forwarded(report_mock):
    c = _client("all", "001")
    assert c.get(_CM, params={**_BASE, "branch": "002"}).status_code == 200
    assert report_mock.call_args.kwargs["params"]["branch"] == "002"


def test_export_scope(report_mock):
    stream = AsyncMock(return_value=_OK)
    with patch.object(reports_mod, "stream_report_export", new=stream):
        single = _client("single", "001")
        assert single.get(f"{_CM}/export.xlsx", params={**_BASE, "branch": "002"}).status_code == 403
        stream.assert_not_called()
        assert single.get(f"{_CM}/export.xlsx", params=_BASE).status_code == 200
        assert stream.call_args.kwargs["params"]["branch"] == "001"

        allc = _client("all", "001")
        r = allc.get(f"{_CM}/export.xlsx", params=_BASE)
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "BRANCH_REQUIRED"


def test_dashboard_account_scoped_by_session():
    with patch.object(dashboard_mod, "get_report_api", new=AsyncMock(return_value=_OK)) as m:
        single = _client("single", "001")
        # single: cabang lain → 403; tanpa param → primary_branch
        r = single.get("/api/finance/dashboard/finance/account", params={"branch": "002"})
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "BRANCH_DENIED"
        assert single.get("/api/finance/dashboard/finance/account").status_code == 200
        assert m.call_args.kwargs["params"] == {"branch": "001"}

        # all-access: default primary_branch (bukan lagi seluruh cabang — specs §3.2)
        allc = _client("all", "001")
        assert allc.get("/api/finance/dashboard/finance/account").status_code == 200
        assert m.call_args.kwargs["params"] == {"branch": "001"}
        assert allc.get("/api/finance/dashboard/finance/account", params={"branch": "002"}).status_code == 200
        assert m.call_args.kwargs["params"] == {"branch": "002"}
