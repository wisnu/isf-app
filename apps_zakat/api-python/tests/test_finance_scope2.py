"""Celah scope finance tersisa (branch `fix/finance-scope2`) — tanpa Postgres.

1. Inquiry uang muka / piutang: `scope_branch` → list akun difilter `fa.branchcode`, mutasi
   rekening cabang lain → 404 (meta rekening tidak ditemukan, mutasi tidak dibaca); jenis
   rekening dibatasi (uang muka 'C', piutang 'E'/'D'). Tanpa scope → tanpa filter.
2. `POST /finance/budget/revise`: satu budget_id di luar scope / tidak ada → 404, tidak ada tulis.
   `POST|PUT /finance/budget/parameter/items`: parent_item_id cabang lain → 404.
3. Route posting langsung tanpa maker-checker dihapus; dispatcher otorisasi
   `penghimpunan`/`penyaluran` memanggil service create yang benar (dulu NameError).
"""

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import app as main_app
from app.modules.finance.budget import router as budget_router
from app.modules.finance.budget import service as budget_svc
from app.modules.finance.inquiry.cash_advance import router as ca_router
from app.modules.finance.inquiry.cash_advance import service as ca_svc
from app.modules.finance.inquiry.receivable import router as ar_router
from app.modules.finance.inquiry.receivable import service as ar_svc
from app.modules.finance.transaction.fund_collection import service as fc_svc
from app.modules.finance.transaction.fund_distribution import service as fd_svc

BRANCH = "002"


def _branch_param(sql: str, args: tuple, column: str):
    m = re.search(re.escape(column) + r" = \$(\d+)", sql)
    return args[int(m.group(1)) - 1] if m else None


def _assert_placeholders(sql: str, args: tuple) -> None:
    assert max((int(n) for n in re.findall(r"\$(\d+)", sql)), default=0) == len(args)


# ── 1. Inquiry uang muka / piutang ────────────────────────────────────────────

class _Pool:
    """Pool palsu: `fetchrow` (meta rekening) mengembalikan baris hanya bila rekening
    milik `owner_branch` dan filter branch (bila ada) cocok."""

    def __init__(self, owner_branch: str = BRANCH):
        self.calls: list[tuple[str, str, tuple]] = []
        self.owner_branch = owner_branch

    def acquire(self):
        pool = self

        class _Conn:
            async def fetch(self, sql, *args):
                pool.calls.append(("fetch", sql, args))
                return []

            async def fetchrow(self, sql, *args):
                pool.calls.append(("fetchrow", sql, args))
                b = _branch_param(sql, args, "fa.branchcode")
                if b is not None and b != pool.owner_branch:
                    return None
                return {"account_name": "A", "branch_code": pool.owner_branch,
                        "ar_type": "E", "beginning_balance": 0}

        class _Acq:
            async def __aenter__(self):
                return _Conn()

            async def __aexit__(self, *exc):
                return False

        return _Acq()


SVCS = [ca_svc, ar_svc]


@pytest.fixture
def pool(monkeypatch):
    p = _Pool()
    for svc in SVCS:
        monkeypatch.setattr(svc, "get_pool", lambda: p)
    return p


@pytest.mark.asyncio
@pytest.mark.parametrize("svc", SVCS, ids=["cash_advance", "receivable"])
async def test_list_accounts_scope_overrides_client_branch(pool, svc):
    await svc.list_accounts(branch_code="009", scope_branch=BRANCH)
    (_, sql, args), = pool.calls
    assert args == (BRANCH,)
    pool.calls.clear()
    await svc.list_accounts(branch_code="", scope_branch=None)  # all-access: tanpa filter
    assert pool.calls[0][2] == ("",)


@pytest.mark.asyncio
@pytest.mark.parametrize("svc", SVCS, ids=["cash_advance", "receivable"])
async def test_history_other_branch_returns_none_without_reading_rows(pool, svc):
    res = await svc.get_history("AR-9", "2026-01-01", "2026-12-31", scope_branch="009")
    assert res is None
    assert [k for k, _, _ in pool.calls] == ["fetchrow"]  # mutasi tidak dibaca
    _, sql, args = pool.calls[0]
    assert _branch_param(sql, args, "fa.branchcode") == "009"
    _assert_placeholders(sql, args)


@pytest.mark.asyncio
@pytest.mark.parametrize("svc", SVCS, ids=["cash_advance", "receivable"])
async def test_history_own_branch_and_all_access(pool, svc):
    assert await svc.get_history("AR-9", "2026-01-01", "2026-12-31", scope_branch=BRANCH)
    assert await svc.get_history("AR-9", "2026-01-01", "2026-12-31")
    meta_sqls = [(s, a) for k, s, a in pool.calls if k == "fetchrow"]
    assert _branch_param(*meta_sqls[0], "fa.branchcode") == BRANCH
    assert _branch_param(*meta_sqls[1], "fa.branchcode") is None
    for s, a in meta_sqls:
        _assert_placeholders(s, a)


@pytest.mark.asyncio
@pytest.mark.parametrize("svc,clause", [
    (ca_svc, "ar.accountreceivabletype = 'C'"),
    (ar_svc, "ar.accountreceivabletype IN ('E', 'D')"),
], ids=["cash_advance", "receivable"])
async def test_history_restricted_to_module_account_type(pool, svc, clause):
    await svc.get_history("BANK-1", "2026-01-01", "2026-12-31")
    _, sql, _ = pool.calls[0]
    assert "JOIN transaction.accountreceivable ar" in sql and clause in sql


@pytest.fixture
def inquiry_client(monkeypatch, pool):
    async def fake_ping():
        return True

    app = FastAPI()
    for r in (ca_router, ar_router):
        monkeypatch.setattr(r, "ping", fake_ping)
        app.include_router(r.router, prefix="/api")
    return TestClient(app, raise_server_exceptions=False)


_Q = {"account_no": "AR-9", "begin": "2026-01-01", "end": "2026-12-31"}


@pytest.mark.parametrize("path", [
    "/api/finance/inquiry/cash-advance/history",
    "/api/finance/inquiry/cash-advance/history/export.xlsx",
    "/api/finance/inquiry/receivable/history",
    "/api/finance/inquiry/receivable/history/export.xlsx",
])
def test_history_routes_other_branch_404(inquiry_client, path):
    r = inquiry_client.get(path, params={**_Q, "scope_branch": "009"})
    assert r.status_code == 404
    r = inquiry_client.get(path, params={**_Q, "scope_branch": BRANCH})
    assert r.status_code == 200, r.text
    r = inquiry_client.get(path, params=_Q)  # all-access
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("path", [
    "/api/finance/inquiry/cash-advance/accounts",
    "/api/finance/inquiry/receivable/accounts",
])
def test_accounts_route_scope(inquiry_client, pool, path):
    r = inquiry_client.get(path, params={"branch": "009", "scope_branch": BRANCH})
    assert r.status_code == 200
    assert pool.calls[-1][2] == (BRANCH,)


# ── 2. Budget revise / parameter items ────────────────────────────────────────

@pytest.mark.asyncio
async def test_budgets_in_scope_sql(monkeypatch):
    seen = []

    async def fake_fetch_one(sql, *args):
        seen.append((sql, args))
        return {"c": 2}

    monkeypatch.setattr(budget_svc, "fetch_one", fake_fetch_one)
    assert await budget_svc.budgets_in_scope([5, 6, 5], BRANCH) is True
    sql, args = seen[-1]
    assert args[0] == [5, 6] and _branch_param(sql, args, "b.branchcode") == BRANCH
    _assert_placeholders(sql, args)
    assert await budget_svc.budgets_in_scope([5, 6, 7], None) is False  # satu tidak ada
    assert _branch_param(*seen[-1], "b.branchcode") is None


@pytest.fixture
def budget(monkeypatch):
    owned = {5: BRANCH, 6: "009"}  # budget_id → branch
    items = {9: BRANCH, 10: "009"}  # item_id → branch
    revised: list = []
    created: list = []

    async def fake_ping():
        return True

    async def fake_budgets_in_scope(ids, scope_branch):
        return all(i in owned and (not scope_branch or owned[i] == scope_branch) for i in ids)

    async def fake_item_in_scope(item_id, scope_branch):
        return item_id in items and (not scope_branch or items[item_id] == scope_branch)

    async def fake_revise(payload, user_id):
        revised.append(payload)
        return {"revised_count": len(payload.items)}

    async def fake_create(payload):
        created.append(payload)
        return {"item_id": 1}

    async def fake_update(item_id, payload):
        created.append(payload)
        return {"item_id": item_id}

    monkeypatch.setattr(budget_router, "ping", fake_ping)
    monkeypatch.setattr(budget_svc, "budgets_in_scope", fake_budgets_in_scope)
    monkeypatch.setattr(budget_svc, "budget_item_in_scope", fake_item_in_scope)
    monkeypatch.setattr(budget_svc, "revise_budget", fake_revise)
    monkeypatch.setattr(budget_svc, "create_master_item", fake_create)
    monkeypatch.setattr(budget_svc, "update_master_item", fake_update)
    app = FastAPI()
    app.include_router(budget_router.router, prefix="/api")
    return SimpleNamespace(client=TestClient(app), revised=revised, created=created)


def _revise(c, ids, **params):
    return c.post("/api/finance/budget/revise",
                  json={"items": [{"budget_id": i, "amount": 10} for i in ids]},
                  params={"user_id": "U1", **params})


def test_revise_other_branch_budget_404_nothing_written(budget):
    r = _revise(budget.client, [5, 6], scope_branch=BRANCH)
    assert r.status_code == 404
    assert budget.revised == []


def test_revise_own_branch_ok(budget):
    r = _revise(budget.client, [5], scope_branch=BRANCH)
    assert r.status_code == 200, r.text
    assert len(budget.revised) == 1


def test_revise_all_access_no_filter_but_unknown_id_404(budget):
    assert _revise(budget.client, [5, 6]).status_code == 200
    assert _revise(budget.client, [5, 999]).status_code == 404
    assert len(budget.revised) == 1


def _item(parent):
    return {"item_code": "I", "item_description": "d", "parent_item_id": parent}


def test_parameter_item_parent_other_branch_404(budget):
    c = budget.client
    assert c.post("/api/finance/budget/parameter/items", json=_item(10),
                  params={"scope_branch": BRANCH}).status_code == 404
    assert c.put("/api/finance/budget/parameter/items/9", json=_item(10),
                 params={"scope_branch": BRANCH}).status_code == 404
    assert budget.created == []
    assert c.post("/api/finance/budget/parameter/items", json=_item(9),
                  params={"scope_branch": BRANCH}).status_code == 200
    assert c.post("/api/finance/budget/parameter/items", json=_item(10)).status_code == 200  # all-access
    assert c.put("/api/finance/budget/parameter/items/9", json=_item(10)).status_code == 200


# ── 3. Posting langsung tanpa maker-checker dihapus ───────────────────────────

@pytest.mark.parametrize("path", [
    "/api/finance/fund-collection/",
    "/api/finance/fund-distribution/",
])
def test_direct_post_removed_get_kept(path):
    ops = main_app.openapi()["paths"].get(path, {})
    assert "post" not in ops
    assert "get" in ops  # list tetap dipakai BFF


def test_fund_collection_save_and_submit_route_removed():
    assert "/api/finance/transaction/fund-collection/save-and-submit" not in main_app.openapi()["paths"]


@pytest.mark.asyncio
@pytest.mark.parametrize("svc,fn,payload", [
    (fc_svc, "create_fund_collection", {}),
    (fd_svc, "create_fund_distribution", {}),
], ids=["penghimpunan", "penyaluran"])
async def test_dispatcher_calls_existing_create(monkeypatch, svc, fn, payload):
    seen = []

    async def fake_create(req, user_id, branch_code):
        seen.append((user_id, branch_code))
        return SimpleNamespace(transaction_id=77)

    class _Req:
        def __init__(self, **kw):
            pass

    monkeypatch.setattr(svc, fn, fake_create)
    for name in ("PenghimpunanCreate", "PenyaluranCreate"):
        if hasattr(svc, name):
            monkeypatch.setattr(svc, name, _Req)
    assert await svc.create_from_payload(payload, "U1", BRANCH) == 77
    assert seen == [("U1", BRANCH)]
