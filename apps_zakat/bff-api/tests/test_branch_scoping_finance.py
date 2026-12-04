"""Scoping branch route by-id domain finance (S1, S16) — tanpa Postgres / api-python.

- Setiap route by-id finance meneruskan `scope_branch=<primary_branch>` ke
  api-python untuk user single-branch, dan TIDAK mengirimnya untuk all-access.
- S16: create/lookup tidak lagi memakai '001' hard-coded untuk all-access —
  branch diambil dari `resolve_branch` (pilihan request → primary_branch).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from tests.test_security_hardening import _full_client

_SINGLE = {"user_id": "U1", "roles": ["R1"], "branch_access": "single", "primary_branch": "001"}
_ALL = {"user_id": "U2", "roles": ["R1"], "branch_access": "all", "primary_branch": "007"}


def _ok() -> httpx.Response:
    # entity_type dikenal agar route otorisasi lolos cek menu dinamis setelah fetch detail.
    return httpx.Response(200, json={"data": {"entity_type": "bank"}, "meta": {}})


_GET_MODULES = ("transaction", "inquiry", "monitoring", "budget", "master", "upload")


class _Capture:
    """Patch semua jalur downstream (get_api_python per modul + httpx.AsyncClient.*)."""

    def __init__(self):
        self.calls: list[dict] = []
        self._patches = []

    def _rec(self, kind):
        async def _fn(*args, **kwargs):
            # httpx.AsyncClient.<method>(self, url, ...) vs get_api_python(path, params=...)
            url = next((a for a in args if isinstance(a, str) and a.startswith(("/", "http"))), "")
            self.calls.append({"kind": kind, "url": url, "params": kwargs.get("params") or {}})
            return _ok()
        return _fn

    def __enter__(self):
        targets = [f"app.modules.finance.{m}.get_api_python" for m in _GET_MODULES]
        for t in targets:
            self._patches.append(patch(t, new=AsyncMock(side_effect=self._rec("get"))))
        for meth in ("request", "get", "post", "put", "delete"):
            self._patches.append(
                patch(f"httpx.AsyncClient.{meth}", new=AsyncMock(side_effect=self._rec(meth)))
            )
        self._patches.append(patch("app.services.auth.menus_allow", return_value=True))
        for p in self._patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in reversed(self._patches):
            p.stop()


B = "/api/finance"
BY_ID = [
    ("GET", f"{B}/transaction/fund-collection/5", None, "/api/finance/fund-collection/5"),
    ("GET", f"{B}/transaction/fund-distribution/5", None, "/api/finance/fund-distribution/5"),
    ("GET", f"{B}/transaction/amil-income/5", None, "/api/finance/transaction/amil-income/5"),
    ("GET", f"{B}/transaction/amil-expense/5", None, "/api/finance/transaction/amil-expense/5"),
    ("GET", f"{B}/transaction/cash-advance/5", None, "/api/transaction/cash-advance/5"),
    ("GET", f"{B}/transaction/inter-account-transfer/5", None,
     "/api/finance/transaction/inter-account-transfer/5"),
    ("GET", f"{B}/transaction/general/5", None, "/api/transaction/general/5"),
    ("GET", f"{B}/transaction/receivable/5", None, "/api/transaction/receivable/5"),
    ("PUT", f"{B}/transaction/receivable/5", {"debtor_id": 1}, "/api/transaction/receivable/5"),
    ("GET", f"{B}/inquiry/transaction-history/transactions/5", None,
     "/api/finance/inquiry/transaction-history/transactions/5"),
    ("POST", f"{B}/inquiry/transaction-history/transactions/5/delete", None,
     "/api/finance/inquiry/transaction-history/transactions/5/delete"),
    ("POST", f"{B}/inquiry/transaction-history/transactions/5/repost", None,
     "/api/finance/inquiry/transaction-history/transactions/5/repost"),
    ("GET", f"{B}/budget/5", None, "/api/finance/budget/5"),
    ("GET", f"{B}/budget/5/transactions", None, "/api/finance/budget/5/transactions"),
    # Edit anggaran → submission otorisasi `budget_update` (bukan save-and-submit/{budget_id}).
    ("PUT", f"{B}/budget/5", {"amount": 1}, "/api/finance/budget/5/submit-edit"),
    # Hapus anggaran → submission otorisasi `budget_delete`.
    ("DELETE", f"{B}/budget/5", None, "/api/finance/budget/5/submit-delete"),
    ("PUT", f"{B}/budget/parameter/items/5", {"item_code": "I"}, "/api/finance/budget/parameter/items/5"),
    ("DELETE", f"{B}/budget/parameter/items/5", None, "/api/finance/budget/parameter/items/5"),
    ("GET", f"{B}/master/bank/accounts/A1", None, "/api/finance/master/bank/accounts/A1"),
    ("GET", f"{B}/master/petty-cash/accounts/A1", None, "/api/finance/master/petty-cash/accounts/A1"),
    ("PUT", f"{B}/master/petty-cash/accounts/A1", {"account_name": "x"},
     "/api/finance/master/petty-cash/accounts/A1"),
    ("DELETE", f"{B}/master/petty-cash/accounts/A1", None, "/api/finance/master/petty-cash/accounts/A1"),
    ("GET", f"{B}/monitoring/authorization/submission/5", None, "/submission/5"),
    ("PUT", f"{B}/monitoring/authorization/submission/5", {"payload": {}}, "/submission/5"),
    ("DELETE", f"{B}/monitoring/authorization/submission/5", None, "/submission/5"),
    ("POST", f"{B}/monitoring/authorization/submission/5/submit", None, "/submission/5/submit"),
    ("POST", f"{B}/monitoring/authorization/submission/5/approve", None, "/submission/5/approve"),
    ("POST", f"{B}/monitoring/authorization/submission/5/reject", {"notes": "x"}, "/submission/5/reject"),
    ("POST", f"{B}/monitoring/authorization/bulk/approve", {"ids": [5]}, "/bulk/approve"),
    ("POST", f"{B}/monitoring/authorization/bulk/reject", {"ids": [5], "notes": "x"}, "/bulk/reject"),
    ("PUT", f"{B}/monitoring/authorization/save-and-submit/5", {"payload": {}}, "/save-and-submit/5"),
    ("GET", f"{B}/upload/fund-collection/batches/5", None, "/api/finance/upload/fund-collection/batches/5"),
    ("POST", f"{B}/upload/fund-collection/batches/5/approve", None,
     "/api/finance/upload/fund-collection/batches/5/approve"),
    ("GET", f"{B}/upload/hc-zis/batches/5", None, "/api/finance/upload/hc-zis/batches/5"),
    ("PUT", f"{B}/upload/hc-zis/batches/5/date", {"tanggal_transaksi": "2026-01-01"},
     "/api/finance/upload/hc-zis/batches/5/date"),
    ("DELETE", f"{B}/upload/hc-zis/batches/5", None, "/api/finance/upload/hc-zis/batches/5"),
    ("GET", f"{B}/upload/zis-multi-bank/batches/5", None, "/api/finance/upload/zis-multi-bank/batches/5"),
    ("DELETE", f"{B}/upload/zis-multi-bank/batches/5", None, "/api/finance/upload/zis-multi-bank/batches/5"),
]
_IDS = [f"{m} {p}" for m, p, _, _ in BY_ID]


def _run(session, method, path, body):
    with _Capture() as cap:
        c = _full_client([], session)
        r = c.request(method, path, json=body) if body is not None else c.request(method, path)
    return r, cap.calls


@pytest.mark.parametrize("method,path,body,downstream", BY_ID, ids=_IDS)
def test_single_branch_sends_scope_on_every_downstream_call(method, path, body, downstream):
    r, calls = _run(_SINGLE, method, path, body)
    assert r.status_code == 200, r.text
    assert calls, "route harus memanggil api-python"
    for call in calls:
        assert call["params"].get("scope_branch") == "001", call
    # path downstream benar (bukan path usang yang 404 di api-python)
    assert any(c["url"].endswith(downstream) for c in calls), calls


@pytest.mark.parametrize("method,path,body,downstream", BY_ID, ids=_IDS)
def test_all_access_sends_no_scope(method, path, body, downstream):
    r, calls = _run(_ALL, method, path, body)
    assert r.status_code == 200, r.text
    assert calls
    for call in calls:
        assert "scope_branch" not in call["params"], call


def test_single_branch_without_primary_is_denied_before_downstream():
    session = {"user_id": "U1", "roles": ["R1"], "branch_access": "single"}
    r, calls = _run(session, "GET", f"{B}/transaction/general/5", None)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    assert calls == []


# ── S16: tidak ada '001' hard-coded untuk all-access ─────────────────────────

S16_CREATE = [
    # POST fund-collection/ & fund-distribution/ dihapus (FINANCE-FIX): create lewat otorisasi.
    ("POST", f"{B}/transaction/cash-advance/", {}),
    ("POST", f"{B}/transaction/cash-advance-settlement/", {}),
    ("POST", f"{B}/transaction/inter-account-transfer/", {}),
    ("POST", f"{B}/budget/", {}),
    ("POST", f"{B}/monitoring/authorization/submission/", {"entity_type": "bank", "payload": {}}),
    ("POST", f"{B}/monitoring/authorization/save-and-submit/", {"entity_type": "bank", "payload": {}}),
]
S16_LOOKUP = [
    f"{B}/transaction/fund-collection/lookup/product",
    f"{B}/transaction/fund-distribution/lookup/product",
    f"{B}/transaction/fund-distribution/lookup/fund-product-account?bank_account_no=X",
    f"{B}/transaction/cash-advance/lookup/cash-account",
    # Lookup amil (branch `fix/finance-scope2`): all-access dulu tanpa branch_code.
    f"{B}/transaction/amil-income/lookup/kas-account",
    f"{B}/transaction/amil-income/lookup/gl-account",
    f"{B}/transaction/amil-income/next-number",
    f"{B}/transaction/amil-expense/lookup/bank-account",
    f"{B}/transaction/amil-expense/lookup/petty-cash-account",
    f"{B}/transaction/amil-expense/lookup/gl-account",
    f"{B}/transaction/amil-expense/next-number",
]


def _branch_sent(calls) -> str:
    vals = {c["params"].get("branch_code") for c in calls if "branch_code" in c["params"]}
    assert len(vals) == 1, calls
    return vals.pop()


@pytest.mark.parametrize("method,path,body", S16_CREATE, ids=[p for _, p, _ in S16_CREATE])
def test_s16_create_all_access_uses_primary_then_requested_branch(method, path, body):
    r, calls = _run(_ALL, method, path, dict(body))
    assert r.status_code == 200, r.text
    assert _branch_sent(calls) == "007"  # primary_branch session, bukan '001'

    requested = {**body, "branch_code": "009"}
    if "payload" in body:
        requested = {**body, "payload": {"branch_code": "009"}}
    r, calls = _run(_ALL, method, path, requested)
    assert r.status_code == 200, r.text
    assert _branch_sent(calls) == "009"


@pytest.mark.parametrize("method,path,body", S16_CREATE, ids=[p for _, p, _ in S16_CREATE])
def test_s16_create_single_branch_locked(method, path, body):
    r, calls = _run(_SINGLE, method, path, dict(body))
    assert r.status_code == 200, r.text
    assert _branch_sent(calls) == "001"

    requested = {**body, "branch_code": "009"}
    if "payload" in body:
        requested = {**body, "payload": {"branch_code": "009"}}
    r, calls = _run(_SINGLE, method, path, requested)
    assert r.status_code == 403
    assert calls == []


@pytest.mark.parametrize("path", S16_LOOKUP)
def test_s16_lookup_all_access_uses_primary_or_requested(path):
    r, calls = _run(_ALL, "GET", path, None)
    assert r.status_code == 200, r.text
    assert _branch_sent(calls) == "007"
    sep = "&" if "?" in path else "?"
    r, calls = _run(_ALL, "GET", f"{path}{sep}branch_code=009", None)
    assert _branch_sent(calls) == "009"
    r, calls = _run(_SINGLE, "GET", f"{path}{sep}branch_code=009", None)
    assert r.status_code == 403 and calls == []
