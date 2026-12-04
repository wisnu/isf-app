"""Celah scope finance tersisa (branch `fix/finance-scope2`) — tanpa Postgres / api-python.

- Inquiry uang muka / piutang: `/accounts`, `/history`, `/history/export.xlsx` meneruskan
  `scope_branch=<primary_branch>` untuk single-branch (api-python: rekening cabang lain → 404)
  dan TIDAK mengirimnya untuk all-access. Param `branch` lama tidak lagi dikirim.
- `POST /budget/revise` & `POST /budget/parameter/items`: `scope_branch` diteruskan
  (api-python menolak budget_id / parent_item_id cabang lain).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from tests.test_security_hardening import _full_client

_SINGLE = {"user_id": "U1", "roles": ["R1"], "branch_access": "single", "primary_branch": "001"}
_ALL = {"user_id": "U2", "roles": ["R1"], "branch_access": "all", "primary_branch": "007"}

_XLSX = b"PK\x03\x04xlsx"


class _Capture:
    def __init__(self):
        self.calls: list[dict] = []
        self._patches = []

    def _rec(self, kind):
        async def _fn(path, *args, **kwargs):
            self.calls.append({"kind": kind, "url": path, "params": dict(kwargs.get("params") or {}),
                               "json": kwargs.get("json_body")})
            if kind == "stream":
                return httpx.Response(200, content=_XLSX)
            return httpx.Response(200, json={"data": {"rows": []}, "meta": {}})
        return _fn

    def __enter__(self):
        for target, kind in (
            ("app.modules.finance.inquiry.get_api_python", "get"),
            ("app.modules.finance.inquiry.stream_api_python", "stream"),
            ("app.modules.finance.budget.post_api_python", "post"),
        ):
            self._patches.append(patch(target, new=AsyncMock(side_effect=self._rec(kind))))
        self._patches.append(patch("app.services.auth.menus_allow", return_value=True))
        for p in self._patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in reversed(self._patches):
            p.stop()


def _run(session, method, path, body=None):
    with _Capture() as cap:
        c = _full_client([], session)
        r = c.request(method, path, json=body) if body is not None else c.request(method, path)
    return r, cap.calls


_Q = "account_no=AR-9&begin=2026-01-01&end=2026-12-31"
INQUIRY = [
    ("/api/finance/inquiry/cash-advance/accounts", "/api/finance/inquiry/cash-advance/accounts"),
    (f"/api/finance/inquiry/cash-advance/history?{_Q}", "/api/finance/inquiry/cash-advance/history"),
    (f"/api/finance/inquiry/cash-advance/history/export.xlsx?{_Q}",
     "/api/finance/inquiry/cash-advance/history/export.xlsx"),
    ("/api/finance/inquiry/receivable/accounts", "/api/finance/inquiry/receivable/accounts"),
    (f"/api/finance/inquiry/receivable/history?{_Q}", "/api/finance/inquiry/receivable/history"),
    (f"/api/finance/inquiry/receivable/history/export.xlsx?{_Q}",
     "/api/finance/inquiry/receivable/history/export.xlsx"),
]


@pytest.mark.parametrize("path,downstream", INQUIRY, ids=[d for _, d in INQUIRY])
def test_inquiry_single_branch_sends_scope(path, downstream):
    r, calls = _run(_SINGLE, "GET", path)
    assert r.status_code == 200, r.text
    assert [c["url"] for c in calls] == [downstream]
    params = calls[0]["params"]
    assert params.get("scope_branch") == "001"
    assert "branch" not in params  # filter lama dari session diganti scope_branch
    if "account_no" in path:
        assert params["account_no"] == "AR-9"


@pytest.mark.parametrize("path,downstream", INQUIRY, ids=[d for _, d in INQUIRY])
def test_inquiry_all_access_no_filter(path, downstream):
    r, calls = _run(_ALL, "GET", path)
    assert r.status_code == 200, r.text
    params = calls[0]["params"]
    assert "scope_branch" not in params and "branch" not in params


def test_inquiry_client_cannot_inject_scope_branch():
    # scope_branch dari query client tidak dibaca BFF (bukan param route) → tetap primary.
    r, calls = _run(_SINGLE, "GET", f"/api/finance/inquiry/receivable/history?{_Q}&scope_branch=009")
    assert r.status_code == 200
    assert calls[0]["params"]["scope_branch"] == "001"


def test_inquiry_single_branch_without_primary_denied():
    r, calls = _run({**_SINGLE, "primary_branch": ""}, "GET",
                    f"/api/finance/inquiry/cash-advance/history?{_Q}")
    assert r.status_code == 403 and calls == []


@pytest.mark.parametrize("session,expected", [(_SINGLE, "001"), (_ALL, None)], ids=["single", "all"])
def test_budget_revise_forwards_scope(session, expected):
    body = {"items": [{"budget_id": 5, "amount": 10}]}
    r, calls = _run(session, "POST", "/api/finance/budget/revise", body)
    assert r.status_code == 200, r.text
    assert len(calls) == 1 and calls[0]["url"] == "/api/finance/budget/revise"
    params = calls[0]["params"]
    assert params.get("scope_branch") == expected
    assert params["user_id"] == session["user_id"]


@pytest.mark.parametrize("session,expected", [(_SINGLE, "001"), (_ALL, None)], ids=["single", "all"])
def test_budget_parameter_item_create_forwards_scope(session, expected):
    r, calls = _run(session, "POST", "/api/finance/budget/parameter/items",
                    {"item_code": "I", "item_description": "d", "parent_item_id": 9})
    assert r.status_code == 200, r.text
    assert (calls[0]["params"] or {}).get("scope_branch") == expected
