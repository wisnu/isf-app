"""L-g/L-k (A11): dashboard per cabang dari session + Dashboard Konsolidasi (all-access saja).

Tanpa Postgres / report-api: `get_report_api` & `get_api_python` di-mock.
Specs: docs/todos/2026-12-04-003-dashboard-consolidation/specs.md §3.5
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from tests.test_security_hardening import _full_client

_DASH = [
    {"menu_key": "dashboard.overview", "actions": ["view"]},
    {"menu_key": "dashboard.finance", "actions": ["view"]},
    {"menu_key": "dashboard.distribution", "actions": ["view"]},
]
_CONS = _DASH + [{"menu_key": "dashboard.consolidated", "actions": ["view"]}]

_SINGLE = {"user_id": "U1", "roles": ["R1"], "branch_access": "single", "primary_branch": "001"}
_SINGLE_NO_PRIMARY = {"user_id": "U3", "roles": ["R1"], "branch_access": "single"}
_ALL = {"user_id": "U2", "roles": ["R1"], "branch_access": "all", "primary_branch": "001"}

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


def _ok() -> httpx.Response:
    return httpx.Response(200, json={"data": {"x": 1}, "meta": {}})


@pytest.fixture
def report():
    with patch("app.modules.finance.dashboard.get_report_api",
               new=AsyncMock(side_effect=lambda *a, **k: _ok())) as m:
        yield m


@pytest.mark.parametrize("path", BRANCHED)
def test_single_always_primary(report, path):
    c = _full_client(_DASH, _SINGLE)
    for params in ({}, {"branch": "001"}, {"branch": "ALL"}):
        r = c.get(path, params=params)
        assert r.status_code == 200, (path, params, r.text)
        assert report.call_args.kwargs["params"]["branch"] == "001"
        assert r.json()["data"]["branch"] == "001"


@pytest.mark.parametrize("path", BRANCHED)
def test_single_other_branch_denied(report, path):
    c = _full_client(_DASH, _SINGLE)
    r = c.get(path, params={"branch": "002"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    report.assert_not_called()


def test_single_without_primary_denied(report):
    c = _full_client(_DASH, _SINGLE_NO_PRIMARY)
    for path in BRANCHED:
        assert c.get(path).status_code == 403
    report.assert_not_called()


@pytest.mark.parametrize("path", BRANCHED)
def test_all_access_default_primary_and_choice(report, path):
    c = _full_client(_DASH, _ALL)
    for params, expected in (({}, "001"), ({"branch": "ALL"}, "001"), ({"branch": "002"}, "002")):
        assert c.get(path, params=params).status_code == 200
        assert report.call_args.kwargs["params"]["branch"] == expected


def test_all_access_without_primary_uses_default_branch(report):
    c = _full_client(_DASH, {"user_id": "U4", "roles": ["R1"], "branch_access": "all"})
    assert c.get(f"{B}/finance/kpis").status_code == 200
    assert report.call_args.kwargs["params"]["branch"] == "001"  # session_ctx.DEFAULT_BRANCH


def test_malformed_branch_rejected(report):
    c = _full_client(_DASH, _ALL)
    r = c.get(f"{B}/finance/kpis", params={"branch": "1;DROP"})
    assert r.status_code == 422
    report.assert_not_called()


def test_period_forwarded(report):
    c = _full_client(_DASH, _SINGLE)
    c.get(f"{B}/finance/kpis", params={"month": 5, "year": 2026})
    assert report.call_args.kwargs["params"] == {"month": 5, "year": 2026, "branch": "001"}
    assert c.get(f"{B}/finance/kpis", params={"month": 13}).status_code == 422


# ── Konsolidasi ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("path", CONSOLIDATED)
def test_consolidated_denied_for_single_even_with_menu(report, path):
    c = _full_client(_CONS, _SINGLE)
    r = c.get(path)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    report.assert_not_called()


@pytest.mark.parametrize("path", CONSOLIDATED)
def test_consolidated_denied_without_menu(report, path):
    c = _full_client(_DASH, _ALL)
    r = c.get(path)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "MENU_DENIED"
    report.assert_not_called()


@pytest.mark.parametrize("path", CONSOLIDATED)
def test_consolidated_all_branches_ignores_client_branch(report, path):
    c = _full_client(_CONS, _ALL)
    r = c.get(path, params={"branch": "002", "month": 5, "year": 2026})
    assert r.status_code == 200
    params = report.call_args.kwargs["params"] or {}
    assert "branch" not in params
    assert "branch" not in r.json()["data"]


def test_consolidated_menu_does_not_open_branch_dashboards(report):
    c = _full_client([{"menu_key": "dashboard.consolidated", "actions": ["view"]}], _ALL)
    assert c.get(f"{B}/finance/kpis").status_code == 403


def test_removed_routes_gone(report):
    c = _full_client(_CONS, _ALL)
    for path in (f"{B}/finance", f"{B}/fund-distribution", f"{B}/finance/anggaran",
                 f"{B}/fund-distribution/anggaran"):
        assert c.get(path).status_code in (404, 405), path


# ── Daftar cabang ────────────────────────────────────────────────────────────

_BRANCHES = httpx.Response(200, json={"data": {"data": [
    {"branch_code": "001", "branch_name": "Pusat"},
    {"branch_code": "002", "branch_name": "Bandung"},
]}, "meta": {}})


def test_branches_single_only_primary():
    with patch("app.modules.finance.dashboard.get_api_python",
               new=AsyncMock(return_value=_BRANCHES)):
        c = _full_client(_DASH, _SINGLE)
        data = c.get(f"{B}/branches").json()["data"]
    assert [b["branch_code"] for b in data["branches"]] == ["001"]
    assert data["default_branch"] == "001" and data["branch_access"] == "single"


def test_branches_all_access_lists_all():
    with patch("app.modules.finance.dashboard.get_api_python",
               new=AsyncMock(return_value=_BRANCHES)):
        c = _full_client(_DASH, _ALL)
        data = c.get(f"{B}/branches").json()["data"]
    assert [b["branch_code"] for b in data["branches"]] == ["001", "002"]
    assert data["default_branch"] == "001" and data["branch_access"] == "all"


def test_branches_requires_dashboard_menu():
    with patch("app.modules.finance.dashboard.get_api_python",
               new=AsyncMock(return_value=_BRANCHES)) as m:
        c = _full_client([{"menu_key": "finance.coa", "actions": ["view"]}], _ALL)
        assert c.get(f"{B}/branches").status_code == 403
        m.assert_not_called()
