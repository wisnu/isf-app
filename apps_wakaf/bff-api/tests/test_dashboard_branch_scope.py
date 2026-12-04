"""L-g/L-k (A11) — WAKAF: dashboard per cabang dari session + Dashboard Konsolidasi (all-access saja).

Mirror `apps_zakat/bff-api/tests/test_dashboard_branch_scope.py`. Tanpa Postgres / report-api:
`get_report_api` di-mock; app minimal (router dashboard + session) seperti
`tests/test_cash_mutation_scope.py`.
Specs: docs/todos/2026-12-04-005-dashboard-consolidation/specs.md §3.5 + § Wakaf
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.modules.finance import dashboard as dashboard_mod
from app.services import auth as auth_mod
from app.services.auth import establish_session, register_exception_handlers

CSRF_HEADERS = {"X-Requested-With": "XMLHttpRequest"}

_DASH = [
    {"menu_key": "dashboard.overview", "actions": ["view"]},
    {"menu_key": "dashboard.finance", "actions": ["view"]},
    {"menu_key": "dashboard.distribution", "actions": ["view"]},
]
_CONS = _DASH + [{"menu_key": "dashboard.consolidated", "actions": ["view"]}]

_SINGLE = ("single", "001")
_SINGLE_NO_PRIMARY = ("single", None)
_ALL = ("all", "001")

B = "/api/finance/dashboard"
BRANCHED = [
    f"{B}/finance/kpis", f"{B}/finance/trend", f"{B}/finance/asnaf", f"{B}/finance/budget",
    f"{B}/finance/account", f"{B}/finance/rekening",
    f"{B}/fund-distribution/kpis", f"{B}/fund-distribution/budget", f"{B}/fund-distribution/memo",
]
CONSOLIDATED = [
    f"{B}/consolidated/kpis", f"{B}/consolidated/trend", f"{B}/consolidated/asnaf",
    f"{B}/consolidated/budget", f"{B}/consolidated/by-branch",
]


class _FakeDB:
    def __init__(self, menus: list[dict]):
        self._menus = menus

    async def get_user_by_id(self, user_id):
        return {"id": user_id, "session_version": 0}

    async def get_menus_by_roles(self, roles):
        return self._menus


class _FakeIdentity:
    def __init__(self, profile: dict):
        self._profile = profile

    async def fetch_profile(self, key):
        return self._profile


def _client(menus: list[dict], scope: tuple[str, str | None]) -> TestClient:
    access, primary = scope
    auth_mod._menu_cache.clear()
    auth_mod.invalidate_profile_cache()
    app = FastAPI()
    register_exception_handlers(app)
    app.add_middleware(SessionMiddleware, secret_key="test-secret-12345")
    app.state.auth_db = _FakeDB(menus)
    profile = {
        "roles": [{"id_peran": "R1"}], "branches": [], "menus": [],
        "primary_branch": primary, "branch_access": access,
    }
    app.state.identity_client = _FakeIdentity(profile)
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


def _ok() -> httpx.Response:
    return httpx.Response(200, json={"data": {"x": 1}, "meta": {}})


@pytest.fixture
def report():
    with patch.object(dashboard_mod, "get_report_api",
                      new=AsyncMock(side_effect=lambda *a, **k: _ok())) as m:
        yield m


def test_requires_login(report):
    app = FastAPI()
    register_exception_handlers(app)
    app.add_middleware(SessionMiddleware, secret_key="test-secret-12345")
    app.state.auth_db = _FakeDB(_CONS)
    app.include_router(dashboard_mod.router)
    c = TestClient(app, headers=CSRF_HEADERS)
    for path in BRANCHED + CONSOLIDATED + [f"{B}/branches"]:
        assert c.get(path).status_code == 401, path
    report.assert_not_called()


@pytest.mark.parametrize("path", BRANCHED)
def test_single_always_primary(report, path):
    c = _client(_DASH, _SINGLE)
    for params in ({}, {"branch": "001"}, {"branch": "ALL"}):
        r = c.get(path, params=params)
        assert r.status_code == 200, (path, params, r.text)
        assert report.call_args.kwargs["params"]["branch"] == "001"
        assert r.json()["data"]["branch"] == "001"


@pytest.mark.parametrize("path", BRANCHED)
def test_single_other_branch_denied(report, path):
    c = _client(_DASH, _SINGLE)
    r = c.get(path, params={"branch": "002"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    report.assert_not_called()


def test_single_without_primary_denied(report):
    c = _client(_DASH, _SINGLE_NO_PRIMARY)
    for path in BRANCHED:
        assert c.get(path).status_code == 403, path
    report.assert_not_called()


@pytest.mark.parametrize("path", BRANCHED)
def test_all_access_default_primary_and_choice(report, path):
    c = _client(_DASH, _ALL)
    for params, expected in (({}, "001"), ({"branch": "ALL"}, "001"), ({"branch": "002"}, "002")):
        assert c.get(path, params=params).status_code == 200
        assert report.call_args.kwargs["params"]["branch"] == expected


def test_all_access_without_primary_uses_default_branch(report):
    c = _client(_DASH, ("all", None))
    assert c.get(f"{B}/finance/kpis").status_code == 200
    assert report.call_args.kwargs["params"]["branch"] == "001"  # session_ctx.DEFAULT_BRANCH


def test_malformed_branch_rejected(report):
    c = _client(_DASH, _ALL)
    r = c.get(f"{B}/finance/kpis", params={"branch": "1;DROP"})
    assert r.status_code == 422
    report.assert_not_called()


def test_period_forwarded(report):
    c = _client(_DASH, _SINGLE)
    c.get(f"{B}/finance/kpis", params={"month": 5, "year": 2026})
    assert report.call_args.kwargs["params"] == {"month": 5, "year": 2026, "branch": "001"}
    assert c.get(f"{B}/finance/kpis", params={"month": 13}).status_code == 422


def test_finance_widgets_need_finance_or_overview_menu(report):
    c = _client([{"menu_key": "dashboard.distribution", "actions": ["view"]}], _ALL)
    assert c.get(f"{B}/finance/kpis").status_code == 403
    assert c.get(f"{B}/fund-distribution/kpis").status_code == 200
    c = _client([{"menu_key": "dashboard.finance", "actions": ["view"]}], _ALL)
    assert c.get(f"{B}/fund-distribution/kpis").status_code == 403


# ── Konsolidasi ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("path", CONSOLIDATED)
def test_consolidated_denied_for_single_even_with_menu(report, path):
    c = _client(_CONS, _SINGLE)
    r = c.get(path)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    report.assert_not_called()


@pytest.mark.parametrize("path", CONSOLIDATED)
def test_consolidated_denied_without_menu(report, path):
    c = _client(_DASH, _ALL)
    r = c.get(path)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "MENU_DENIED"
    report.assert_not_called()


@pytest.mark.parametrize("path", CONSOLIDATED)
def test_consolidated_all_branches_ignores_client_branch(report, path):
    c = _client(_CONS, _ALL)
    r = c.get(path, params={"branch": "002", "month": 5, "year": 2026})
    assert r.status_code == 200
    params = report.call_args.kwargs["params"] or {}
    assert "branch" not in params
    assert "branch" not in r.json()["data"]


def test_consolidated_menu_does_not_open_branch_dashboards(report):
    c = _client([{"menu_key": "dashboard.consolidated", "actions": ["view"]}], _ALL)
    assert c.get(f"{B}/finance/kpis").status_code == 403


def test_removed_routes_gone(report):
    c = _client(_CONS, _ALL)
    for path in (
        f"{B}/keuangan", f"{B}/keuangan/kpis", f"{B}/keuangan/rekening", f"{B}/keuangan/anggaran",
        f"{B}/penyaluran", f"{B}/penyaluran/kpis", f"{B}/penyaluran/anggaran",
        f"{B}/penyaluran/memo", f"{B}/penghimpunan", f"{B}/penghimpunan/kpis",
        f"{B}/finance", f"{B}/fund-distribution",
    ):
        assert c.get(path).status_code in (404, 405), path
    report.assert_not_called()


# ── Daftar cabang ────────────────────────────────────────────────────────────

_BRANCHES = httpx.Response(200, json={"data": {"branches": [
    {"branch_code": "001", "branch_name": "Pusat"},
    {"branch_code": "002", "branch_name": "Cabang 2"},
]}, "meta": {}})


def test_branches_single_only_primary():
    with patch.object(dashboard_mod, "get_report_api", new=AsyncMock(return_value=_BRANCHES)) as m:
        c = _client(_DASH, _SINGLE)
        data = c.get(f"{B}/branches").json()["data"]
    assert m.call_args.args[0] == "/api/finance/dashboard/branches"
    assert [b["branch_code"] for b in data["data"]] == ["001"]
    assert data["default_branch"] == "001" and data["branch_access"] == "single"


def test_branches_all_access_lists_all():
    with patch.object(dashboard_mod, "get_report_api", new=AsyncMock(return_value=_BRANCHES)):
        c = _client(_DASH, _ALL)
        data = c.get(f"{B}/branches").json()["data"]
    assert [b["branch_code"] for b in data["data"]] == ["001", "002"]
    assert data["default_branch"] == "001" and data["branch_access"] == "all"


def test_branches_requires_dashboard_menu():
    with patch.object(dashboard_mod, "get_report_api", new=AsyncMock(return_value=_BRANCHES)) as m:
        c = _client([{"menu_key": "finance.coa", "actions": ["view"]}], _ALL)
        assert c.get(f"{B}/branches").status_code == 403
        m.assert_not_called()


def test_branches_upstream_error_not_leaked():
    with patch.object(dashboard_mod, "get_report_api",
                      new=AsyncMock(side_effect=httpx.ConnectError("boom"))):
        c = _client(_DASH, _ALL)
        r = c.get(f"{B}/branches")
    assert r.status_code == 502
    assert "boom" not in r.text
