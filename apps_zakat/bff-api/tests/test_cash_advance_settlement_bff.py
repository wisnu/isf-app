"""BFF LPJ uang muka (cash-advance-settlement) — tanpa Postgres / api-python.

Cakupan: branch forcing single vs all, identitas dari sesi (body & items[] dibersihkan),
409/422 diteruskan, RBAC MENU_DENIED, urutan route lookup vs `/{id}`, scope by-id & kwitansi.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from tests.test_branch_scoping_finance import _ALL, _SINGLE
from tests.test_security_hardening import _full_client

B = "/api/finance/transaction/cash-advance-settlement"
D = "/api/transaction/cash-advance-settlement"
MENU = "finance.transactions.cash_advance_lpj"


class _Cap:
    def __init__(self, status=200, payload=None):
        self.calls: list[dict] = []
        self.status = status
        self.payload = payload or {"data": {}, "meta": {}}
        self._p = []

    def _rec(self, kind):
        async def _fn(*args, **kwargs):
            url = next((a for a in args if isinstance(a, str) and a.startswith(("/", "http"))), "")
            self.calls.append({"kind": kind, "url": url, "params": kwargs.get("params") or {},
                               "json": kwargs.get("json")})
            return httpx.Response(self.status, json=self.payload)
        return _fn

    def __enter__(self):
        self._p.append(patch("app.modules.finance.transaction.get_api_python",
                             new=AsyncMock(side_effect=self._rec("get"))))
        for m in ("request", "get", "post"):
            self._p.append(patch(f"httpx.AsyncClient.{m}", new=AsyncMock(side_effect=self._rec(m))))
        self._p.append(patch("app.services.auth.menus_allow", return_value=True))
        for p in self._p:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in reversed(self._p):
            p.stop()


def _call(session, method, path, body=None, status=200):
    with _Cap(status) as cap:
        c = _full_client([], session)
        r = c.request(method, path, json=body) if body is not None else c.request(method, path)
    return r, cap.calls


def _one(calls):
    assert len(calls) == 1, calls
    return calls[0]


_LOOKUPS = [
    ("/lookup/open-cash-advance?employee_id=3", "/lookup/open-cash-advance", {"employee_id": "3"}),
    ("/lookup/cash-account?search=kas", "/lookup/cash-account", {"search": "kas"}),
    ("/lookup/fund-product-account?cash_account_no=K1", "/lookup/fund-product-account", {"cash_account_no": "K1"}),
    ("/lookup/dist-product?search=x", "/lookup/dist-product", {"search": "x"}),
]


@pytest.mark.parametrize("qs,down,extra", _LOOKUPS)
def test_lookup_single_branch_locked_to_primary(qs, down, extra):
    sep = "&" if "?" in qs else "?"
    r, calls = _call(_SINGLE, "GET", f"{B}{qs}{sep}branch_code=001")
    assert r.status_code == 200, r.text
    c = _one(calls)
    assert c["url"] == f"{D}{down}"
    assert c["params"]["branch_code"] == "001"
    for k, v in extra.items():
        assert c["params"][k] == v


@pytest.mark.parametrize("qs,down,extra", _LOOKUPS)
def test_lookup_single_branch_other_branch_denied(qs, down, extra):
    sep = "&" if "?" in qs else "?"
    r, calls = _call(_SINGLE, "GET", f"{B}{qs}{sep}branch_code=009")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    assert calls == []


@pytest.mark.parametrize("qs,down,extra", _LOOKUPS)
def test_lookup_all_access_requested_or_primary(qs, down, extra):
    sep = "&" if "?" in qs else "?"
    r, calls = _call(_ALL, "GET", f"{B}{qs}{sep}branch_code=003")
    assert _one(calls)["params"]["branch_code"] == "003"
    r, calls = _call(_ALL, "GET", f"{B}{qs}")
    assert _one(calls)["params"]["branch_code"] == "007"  # default = primary


def test_gl_account_lookup_has_no_branch():
    r, calls = _call(_SINGLE, "GET", f"{B}/lookup/gl-account?search=bia")
    assert r.status_code == 200, r.text
    c = _one(calls)
    assert c["url"] == f"{D}/lookup/gl-account"
    assert c["params"] == {"search": "bia"}


def test_query_param_length_validated():
    r, calls = _call(_SINGLE, "GET", f"{B}/lookup/dist-product?search={'a' * 101}")
    assert r.status_code == 422
    assert calls == []


def test_lookup_routes_not_captured_by_id_route():
    # Jika /{transaction_id} (int) menangkap 'lookup', hasilnya 422 / url by-id.
    r, calls = _call(_SINGLE, "GET", f"{B}/lookup/gl-account")
    assert r.status_code == 200
    assert _one(calls)["url"].endswith("/lookup/gl-account")


_BODY = {
    "actual_date": "2026-12-01", "employee_id": "3", "ref_transaction_item_id": 9,
    "branch_code": "999", "user_id": "EVIL", "inputer": "EVIL",
    "items": [
        {"item_type": "D", "product_account_no": "P1", "fund_entity": 4, "amount": 10,
         "branch_code": "999", "user_id": "EVIL", "inputer": "EVIL"},
        {"item_type": "G", "gl_code": "510101", "amount": 5, "created_by": "EVIL"},
    ],
}


def _post(session, body):
    with _Cap() as cap:
        c = _full_client([], session)
        r = c.post(B, json=body)
    return r, cap.calls


def test_post_identity_from_session_and_body_stripped_single():
    body = {**_BODY, "branch_code": "001"}
    r, calls = _post(_SINGLE, body)
    assert r.status_code == 200, r.text
    c = _one(calls)
    assert c["url"].endswith(D)
    assert c["params"] == {"user_id": "U1", "branch_code": "001"}
    sent = c["json"]
    for k in ("branch_code", "user_id", "inputer", "inputer_id"):
        assert k not in sent
    for it in sent["items"]:
        assert not ({"branch_code", "user_id", "inputer", "created_by"} & set(it))
    assert sent["items"][0]["product_account_no"] == "P1"


def test_post_single_branch_other_branch_denied():
    r, calls = _post(_SINGLE, _BODY)  # branch_code=999
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    assert calls == []


def test_post_all_access_uses_requested_else_primary():
    r, calls = _post(_ALL, {**_BODY, "branch_code": "003"})
    assert _one(calls)["params"] == {"user_id": "U2", "branch_code": "003"}
    body = {k: v for k, v in _BODY.items() if k != "branch_code"}
    r, calls = _post(_ALL, body)
    assert _one(calls)["params"] == {"user_id": "U2", "branch_code": "007"}


@pytest.mark.parametrize("status,code", [(409, "CONFLICT"), (422, "VALIDATION_ERROR")])
def test_post_forwards_downstream_409_422(status, code):
    payload = {"error": {"code": code, "message": "x", "details": None}, "meta": {}}
    with _Cap(status, payload):
        c = _full_client([], _SINGLE)
        r = c.post(B, json={**_BODY, "branch_code": "001"})
    assert r.status_code == status
    assert r.json()["error"]["code"] == code


def test_rbac_menu_denied_without_menu():
    other = [{"menu_key": "finance.coa", "actions": ["view"]}]
    with patch("app.modules.finance.transaction.get_api_python", new=AsyncMock()) as g, \
            patch("httpx.AsyncClient.post", new=AsyncMock()) as p:
        c = _full_client(other, _SINGLE)
        for method, path in [("GET", f"{B}/lookup/cash-account"), ("GET", f"{B}/lookup/gl-account"),
                             ("GET", f"{B}/5"), ("GET", f"{B}/5/receipt"), ("POST", B)]:
            r = c.request(method, path, json={} if method == "POST" else None)
            assert r.status_code == 403, (method, path, r.text)
            assert r.json()["error"]["code"] == "MENU_DENIED"
        g.assert_not_awaited()
        p.assert_not_awaited()


def test_detail_scope_single_and_all():
    r, calls = _call(_SINGLE, "GET", f"{B}/5")
    c = _one(calls)
    assert c["url"] == f"{D}/5" and c["params"] == {"scope_branch": "001"}
    r, calls = _call(_ALL, "GET", f"{B}/5")
    assert _one(calls)["params"] == {}


def test_receipt_scope_and_printed_by_from_session():
    r, calls = _call(_SINGLE, "GET", f"{B}/5/receipt?printed_by=EVIL&scope_branch=999")
    c = _one(calls)
    assert c["url"] == f"{D}/5/receipt"
    assert c["params"] == {"scope_branch": "001", "printed_by": "U1"}
    r, calls = _call(_ALL, "GET", f"{B}/5/receipt")
    assert _one(calls)["params"] == {"printed_by": "U2"}


def test_by_id_non_int_rejected():
    r, calls = _call(_SINGLE, "GET", f"{B}/abc")
    assert r.status_code == 422
    assert calls == []
