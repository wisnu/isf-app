"""H5 — /cash-mutation + dashboard account wajib scope cabang (tanpa Postgres / report-api)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from tests.test_security_hardening import _full_client

_MENUS = [
    {"menu_key": "finance.reports.daily_cash", "actions": ["view"]},
    {"menu_key": "dashboard.overview", "actions": ["view"]},
]
_SINGLE = {"user_id": "U1", "roles": ["R1"], "branch_access": "single", "primary_branch": "001"}
_ALL = {"user_id": "U2", "roles": ["R1"], "branch_access": "all", "primary_branch": "007"}
_OK = httpx.Response(200, json={"data": {}, "meta": {}})
_CM = "/api/finance/report/cash-mutation"
_BASE = {"account": "A1", "begin": "2026-01-01", "end": "2026-01-31"}


@pytest.fixture
def report_mock():
    with patch("app.modules.finance.reports.get_report_api", new=AsyncMock(return_value=_OK)) as m:
        yield m


def test_single_default_branch_forwarded(report_mock):
    c = _full_client(_MENUS, _SINGLE)
    assert c.get(_CM, params=_BASE).status_code == 200
    assert report_mock.call_args.kwargs["params"]["branch"] == "001"


def test_single_other_branch_denied(report_mock):
    c = _full_client(_MENUS, _SINGLE)
    r = c.get(_CM, params={**_BASE, "branch": "002"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    report_mock.assert_not_called()


def test_all_access_without_branch_requires_branch(report_mock):
    c = _full_client(_MENUS, _ALL)
    r = c.get(_CM, params=_BASE)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "BRANCH_REQUIRED"
    assert c.get(_CM, params={**_BASE, "branch": "ALL"}).status_code == 400
    report_mock.assert_not_called()


def test_all_access_with_branch_forwarded(report_mock):
    c = _full_client(_MENUS, _ALL)
    assert c.get(_CM, params={**_BASE, "branch": "002"}).status_code == 200
    assert report_mock.call_args.kwargs["params"]["branch"] == "002"


def test_export_scope():
    stream = AsyncMock(return_value=_OK)
    with patch("app.modules.finance.reports.stream_report_export", new=stream):
        single = _full_client(_MENUS, _SINGLE)
        assert single.get(f"{_CM}/export.xlsx", params={**_BASE, "branch": "002"}).status_code == 403
        stream.assert_not_called()
        assert single.get(f"{_CM}/export.xlsx", params=_BASE).status_code == 200
        assert stream.call_args.kwargs["params"]["branch"] == "001"

        allc = _full_client(_MENUS, _ALL)
        r = allc.get(f"{_CM}/export.xlsx", params=_BASE)
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "BRANCH_REQUIRED"


def test_dashboard_account_scoped_by_session():
    with patch("app.modules.finance.dashboard.get_report_api", new=AsyncMock(return_value=_OK)) as m:
        single = _full_client(_MENUS, _SINGLE)
        # single: cabang dari session; meminta cabang lain → 403 (L-g/L-k)
        assert single.get("/api/finance/dashboard/finance/account", params={"branch": "002"}).status_code == 403
        assert single.get("/api/finance/dashboard/finance/account").status_code == 200
        assert m.call_args.args[0].endswith("/finance/account")
        assert m.call_args.kwargs["params"] == {"branch": "001"}

        # all-access: default primary_branch (bukan semua cabang); boleh memilih cabang
        allc = _full_client(_MENUS, _ALL)
        assert allc.get("/api/finance/dashboard/finance/account").status_code == 200
        assert m.call_args.kwargs["params"] == {"branch": "007"}
        assert allc.get("/api/finance/dashboard/finance/account", params={"branch": "002"}).status_code == 200
        assert m.call_args.kwargs["params"] == {"branch": "002"}
