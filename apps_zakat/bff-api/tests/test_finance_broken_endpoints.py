"""Endpoint finance yang rusak sejak sebelumnya (branch `fix/finance-broken`, tag FINANCE-FIX).

Tanpa Postgres / api-python: memastikan BFF memanggil path & param api-python yang benar-benar
ada (paritas penuh terhadap `app.openapi()` api-python ada di
`apps_zakat/api-python/tests/test_bff_finance_path_parity.py`).

1. Fund-collection/distribution: lookup/list ke router `upload/collection` api-python
   (`/api/finance/fund-{collection,distribution}/...`); lookup rekening memakai branch session;
   POST create langsung dihapus (create lewat otorisasi save-and-submit).
2. Path usang non-by-id: amil-income/expense, cash-advance(+settlement), inter-account-transfer
   create, budget parameter items/periods & revise, master petty-cash create & export COA.
4. Histori transaksi delete/repost: `branch_code` = `resolve_branch(<branch transaksi>)`, bukan `''`.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from tests.test_branch_scoping_finance import _ALL, _SINGLE, _run
from tests.test_security_hardening import _full_client

B = "/api/finance"


def _only(calls):
    assert len(calls) == 1, calls
    return calls[0]


# ── 1. fund-collection / fund-distribution ──────────────────────────────────

@pytest.mark.parametrize("path,downstream", [
    (f"{B}/transaction/fund-collection/lookup/account?type=petty", "/api/finance/fund-collection/lookup/account"),
    (f"{B}/transaction/fund-distribution/lookup/account?type=petty", "/api/finance/fund-distribution/lookup/account"),
])
def test_lookup_account_uses_working_router_and_session_branch(path, downstream):
    r, calls = _run(_SINGLE, "GET", path + "&branch=009", None)
    assert r.status_code == 200, r.text
    call = _only(calls)
    assert call["url"] == downstream
    assert call["params"] == {"type": "petty", "branch": "001"}  # branch client diabaikan

    r, calls = _run(_ALL, "GET", path, None)
    assert _only(calls)["params"] == {"type": "petty"}


@pytest.mark.parametrize("path,downstream", [
    (f"{B}/transaction/fund-collection/lookup/product", "/api/finance/fund-collection/lookup/product"),
    (f"{B}/transaction/fund-distribution/lookup/product", "/api/finance/fund-distribution/lookup/product"),
    (f"{B}/transaction/fund-distribution/lookup/fund-product-account?bank_account_no=X",
     "/api/finance/fund-distribution/lookup/fund-product-account"),
    (f"{B}/transaction/fund-distribution/lookup/ashnaf", "/api/finance/fund-distribution/lookup/ashnaf"),
])
def test_fund_lookups_target_upload_collection_router(path, downstream):
    r, calls = _run(_SINGLE, "GET", path, None)
    assert r.status_code == 200, r.text
    assert _only(calls)["url"] == downstream


@pytest.mark.parametrize("kind", ["fund-collection", "fund-distribution"])
def test_fund_list_targets_upload_collection_router(kind):
    qs = "?begin=2026-01-01&end=2026-01-31&page=2&page_size=25"
    r, calls = _run(_SINGLE, "GET", f"{B}/transaction/{kind}/{qs}", None)
    assert r.status_code == 200, r.text
    call = _only(calls)
    assert call["url"] == f"/api/finance/{kind}/"
    assert call["params"] == {"begin": "2026-01-01", "end": "2026-01-31", "page": 2,
                              "page_size": 25, "branch": "001"}
    r, calls = _run(_ALL, "GET", f"{B}/transaction/{kind}/{qs}", None)
    assert "branch" not in _only(calls)["params"]


@pytest.mark.parametrize("kind", ["fund-collection", "fund-distribution"])
def test_fund_direct_create_removed(kind):
    """Create langsung (tanpa maker-checker) tidak lagi diekspos BFF."""
    r, calls = _run(_ALL, "POST", f"{B}/transaction/{kind}/", {"items": []})
    assert r.status_code == 405
    assert calls == []


# ── 2. path usang non-by-id ──────────────────────────────────────────────────

_PATHS = [
    ("GET", f"{B}/transaction/amil-income/", None, "/api/finance/transaction/amil-income", {"branch_code": "001"}),
    ("GET", f"{B}/transaction/amil-income/lookup/kas-account", None,
     "/api/finance/transaction/amil-income/lookup/kas-account", {"branch_code": "001"}),
    ("GET", f"{B}/transaction/amil-income/lookup/gl-account", None,
     "/api/finance/transaction/amil-income/lookup/gl-account", {"branch_code": "001"}),
    ("GET", f"{B}/transaction/amil-income/next-number", None,
     "/api/finance/transaction/amil-income/next-number", {"branch_code": "001"}),
    ("POST", f"{B}/transaction/amil-income/save-and-submit", {"items": []},
     "/api/finance/transaction/amil-income/save-and-submit", {}),
    ("GET", f"{B}/transaction/amil-expense/", None, "/api/finance/transaction/amil-expense", {"branch_code": "001"}),
    ("GET", f"{B}/transaction/amil-expense/lookup/bank-account", None,
     "/api/finance/transaction/amil-expense/lookup/bank-account", {"branch_code": "001"}),
    ("GET", f"{B}/transaction/amil-expense/lookup/petty-cash-account", None,
     "/api/finance/transaction/amil-expense/lookup/petty-cash-account", {"branch_code": "001"}),
    ("GET", f"{B}/transaction/amil-expense/lookup/gl-account", None,
     "/api/finance/transaction/amil-expense/lookup/gl-account", {"branch_code": "001"}),
    ("GET", f"{B}/transaction/amil-expense/lookup/budget", None,
     "/api/finance/transaction/amil-expense/lookup/budget", {}),
    ("GET", f"{B}/transaction/amil-expense/next-number", None,
     "/api/finance/transaction/amil-expense/next-number", {"branch_code": "001"}),
    ("POST", f"{B}/transaction/amil-expense/save-and-submit", {"items": []},
     "/api/finance/transaction/amil-expense/save-and-submit", {}),
    ("GET", f"{B}/transaction/cash-advance/", None, "/api/transaction/cash-advance", {"branch_code": "001"}),
    ("GET", f"{B}/transaction/cash-advance/lookup/employee", None,
     "/api/transaction/cash-advance/lookup/employee", {"branch_code": "001"}),
    ("GET", f"{B}/transaction/cash-advance/lookup/cash-account", None,
     "/api/transaction/cash-advance/lookup/cash-account", {"branch_code": "001"}),
    ("GET", f"{B}/transaction/cash-advance/lookup/budget?actual_date=2026-01-01", None,
     "/api/transaction/cash-advance/lookup/budget", {}),
    ("POST", f"{B}/transaction/cash-advance/", {"amount": 1},
     "/api/transaction/cash-advance", {"user_id": "U1", "branch_code": "001"}),
    ("GET", f"{B}/transaction/cash-advance-settlement/", None,
     "/api/transaction/cash-advance-settlement", {"branch_code": "001"}),
    ("GET", f"{B}/transaction/cash-advance-settlement/lookup/open-cash-advance?employee_id=3", None,
     "/api/transaction/cash-advance-settlement/lookup/open-cash-advance", {"branch_code": "001"}),
    ("POST", f"{B}/transaction/cash-advance-settlement/", {"amount": 1},
     "/api/transaction/cash-advance-settlement", {"user_id": "U1", "branch_code": "001"}),
    ("POST", f"{B}/transaction/inter-account-transfer/", {"amount": 1},
     "/api/finance/transaction/inter-account-transfer", {"user_id": "U1", "branch_code": "001"}),
    ("POST", f"{B}/budget/parameter/items", {"item_code": "I", "item_description": "x"},
     "/api/finance/budget/parameter/items", {}),
    ("POST", f"{B}/budget/parameter/periods?year=2027", None,
     "/api/finance/budget/parameter/periods", {"year": 2027}),
    ("POST", f"{B}/budget/revise", {"items": []}, "/api/finance/budget/revise", {"user_id": "U1"}),
    ("POST", f"{B}/master/petty-cash/accounts", {"account_name": "x"},
     "/api/finance/master/petty-cash/accounts", {}),
]


@pytest.mark.parametrize("method,path,body,downstream,params", _PATHS, ids=[f"{m} {p}" for m, p, *_ in _PATHS])
def test_bff_calls_current_api_python_path(method, path, body, downstream, params):
    r, calls = _run(_SINGLE, method, path, body)
    assert r.status_code in (200, 201), r.text
    call = _only(calls)
    assert call["url"].endswith(downstream), call
    for k, v in params.items():
        assert call["params"].get(k) == v, call


def test_coa_export_uses_finance_master_path():
    xlsx = httpx.Response(200, content=b"PK..", headers={"content-type": "application/octet-stream"})
    mock = AsyncMock(return_value=xlsx)
    with patch("app.modules.finance.master.get_api_python", new=mock), \
            patch("app.services.auth.menus_allow", return_value=True):
        r = _full_client([], _SINGLE).get(f"{B}/master/coa/accounts.xlsx")
    assert r.status_code == 200, r.text
    assert mock.await_args.args[0] == "/api/finance/master/coa/accounts.xlsx"


# ── 4. histori transaksi delete/repost ───────────────────────────────────────

_TH = "/api/finance/inquiry/transaction-history"
_TX = f"{_TH}/transactions"


def _histori(session, action, detail: httpx.Response | None = None, body=None):
    posted: list[dict] = []

    async def _req(method, url, **kw):
        posted.append({"url": url, "json": kw.get("json"), "params": kw.get("params") or {}})
        return httpx.Response(200, json={"data": {"deleted": True}, "meta": {}})

    detail_mock = AsyncMock(return_value=detail or httpx.Response(
        200, json={"data": {"transaction_id": 5, "branch_code": "009"}, "meta": {}}))
    with patch("httpx.AsyncClient.request", new=AsyncMock(side_effect=_req)), \
            patch("app.modules.finance.inquiry.get_api_python", new=detail_mock), \
            patch("app.services.auth.menus_allow", return_value=True):
        r = _full_client([], session).post(f"{_TX}/5/{action}", json=body or {})
    return r, posted, detail_mock


_ALL_SPV = {**_ALL, "user_id": "S2", "roles": ["R1", "SPVKEU"]}


@pytest.mark.parametrize("action", ["delete", "repost"])
def test_all_access_non_spv_locked_to_primary_branch(action):
    # Keputusan 2026-12-04: hanya SPV yang boleh hapus/repost lintas cabang.
    r, posted, detail = _histori(_ALL, action)
    assert r.status_code == 200, r.text
    detail.assert_not_awaited()
    (call,) = posted
    assert call["url"].endswith(f"{_TX}/5/{action}")
    assert call["json"] == {"user_id": "U2", "branch_code": "007", "is_spv": False}


@pytest.mark.parametrize("action", ["delete", "repost"])
def test_all_access_non_spv_without_primary_denied(action):
    r, posted, _ = _histori({**_ALL, "primary_branch": None}, action)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    assert posted == []


@pytest.mark.parametrize("action", ["delete", "repost"])
def test_all_access_spv_sends_transaction_branch(action):
    r, posted, detail = _histori(_ALL_SPV, action)
    assert r.status_code == 200, r.text
    detail.assert_awaited_once()
    assert detail.await_args.args[0] == f"{_TX}/5"
    assert detail.await_args.kwargs["params"] == {}
    (call,) = posted
    assert call["json"] == {"user_id": "S2", "branch_code": "009", "is_spv": True}
    assert call["params"] == {}


@pytest.mark.parametrize("action", ["delete", "repost"])
def test_all_access_ignores_client_branch(action):
    r, posted, _ = _histori(_ALL_SPV, action, body={"branch_code": "777", "is_spv": False})
    assert r.status_code == 200, r.text
    assert posted[0]["json"] == {"user_id": "S2", "branch_code": "009", "is_spv": True}


@pytest.mark.parametrize("action", ["delete", "repost"])
def test_single_branch_uses_primary_without_detail_fetch(action):
    r, posted, detail = _histori(_SINGLE, action)
    assert r.status_code == 200, r.text
    detail.assert_not_awaited()
    assert posted[0]["json"]["branch_code"] == "001"
    assert posted[0]["params"] == {"scope_branch": "001"}


@pytest.mark.parametrize("action", ["delete", "repost"])
def test_all_access_missing_transaction_is_404_without_mutation(action):
    nf = httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "x", "details": None}, "meta": {}})
    r, posted, _ = _histori(_ALL_SPV, action, detail=nf)
    assert r.status_code == 404
    assert posted == []
