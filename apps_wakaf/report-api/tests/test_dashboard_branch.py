"""L-g/L-k (A11) — query dashboard wajib memfilter cabang via parameter asyncpg (mock DB)."""
from __future__ import annotations

import asyncio
from datetime import date
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.modules.finance.dashboard import service as dash


def _run_with_mocks(coro_factory):
    one = AsyncMock(return_value={"total": 0})
    many = AsyncMock(return_value=[])
    with patch.object(dash, "ping", new=AsyncMock(return_value=True)), \
         patch.object(dash, "fetch_one", new=one), patch.object(dash, "fetch_all", new=many):
        asyncio.run(coro_factory())
    return one.call_args_list + many.call_args_list


_BRANCHED = [
    lambda b: dash.get_finance_kpis(5, 2026, b),
    lambda b: dash.get_finance_trend(5, 2026, b),
    lambda b: dash.get_finance_asnaf(5, 2026, b),
    lambda b: dash.get_finance_budget(2026, b),
    lambda b: dash.get_finance_account(b),
    lambda b: dash.get_fund_distribution_kpis(5, 2026, b),
    lambda b: dash.get_fund_distribution_budget(2026, b),
    lambda b: dash.get_fund_distribution_memo(b),
]


def test_every_dashboard_query_filters_branch_as_parameter():
    for fn in _BRANCHED:
        calls = _run_with_mocks(lambda: fn("001"))
        assert calls, fn
        for c in calls:
            sql = c.args[0]
            assert "branch_code = $" in sql or "branchcode = $" in sql, sql
            assert "001" in c.args[1:]
            assert "'001'" not in sql  # nilai tidak pernah diinterpolasi


def test_branch_none_means_all_branches():
    for fn in _BRANCHED:
        for c in _run_with_mocks(lambda: fn(None)):
            sql = c.args[0]
            assert "branch_code = $" not in sql and "branchcode = $" not in sql, sql
            assert None not in c.args[1:]


def test_dashboard_uses_branch_aware_views_not_legacy():
    for fn in _BRANCHED:
        for c in _run_with_mocks(lambda: fn("001")):
            assert "dashboard.v_" not in c.args[0]


def test_consolidated_by_branch_merges_per_branch():
    fetch_all = AsyncMock(side_effect=[
        [{"branchcode": "001", "branchname": "Pusat"}, {"branchcode": "002", "branchname": "Bdg"}],
        [{"branch_code": "001", "total": 100}],
        [{"branch_code": "002", "total": 40}],
        [{"branchcode": "001", "total": 7}, {"branchcode": "009", "total": 1}],
        [{"branchcode": "002", "total": 3}],
    ])
    with patch.object(dash, "ping", new=AsyncMock(return_value=True)), \
         patch.object(dash, "fetch_all", new=fetch_all):
        out = asyncio.run(dash.get_consolidated_by_branch(5, 2026))
    rows = {r["branch_code"]: r for r in out["branches"]}
    assert rows["001"]["collection"] == 100 and rows["001"]["balance"] == 7
    assert rows["002"]["distribution"] == 40 and rows["002"]["authorization_pending"] == 3
    assert rows["009"]["branch_name"] is None  # cabang di luar master tetap tampil
    assert out["period"] == "2026-05"


def test_default_period_is_evaluated_per_request():
    today = date.today()
    assert dash.resolve_period(None, None) == (today.month, today.year)
    assert dash.resolve_period(3, 2025) == (3, 2025)


def test_router_rejects_malformed_branch():
    from app.main import app

    c = TestClient(app, headers={"X-Internal-Token": "x"})
    r = c.get("/api/finance/dashboard/finance/kpis", params={"branch": "1' OR 1=1"})
    # 422 (pola branch) atau 401/403 bila token internal ditegakkan lebih dulu — bukan 200
    assert r.status_code in (401, 403, 422)


def test_branch_list_only_active_branches():
    fetch_all = AsyncMock(return_value=[
        {"branchcode": "001", "branchname": "Pusat"},
        {"branchcode": None, "branchname": "x"},
    ])
    with patch.object(dash, "ping", new=AsyncMock(return_value=True)), \
         patch.object(dash, "fetch_all", new=fetch_all):
        out = asyncio.run(dash.get_branch_list())
    assert "isactive = 'T'" in fetch_all.call_args.args[0]
    assert out == {"branches": [{"branch_code": "001", "branch_name": "Pusat"}]}


def test_wakaf_unused_fundraising_endpoints_removed():
    from app.main import app

    paths = set(app.openapi()["paths"])
    assert not any(p.startswith("/api/finance/dashboard/penghimpunan") for p in paths)
    assert not any("/keuangan" in p or "/penyaluran" in p for p in paths if "/dashboard/" in p)
    assert "/api/finance/dashboard/consolidated/by-branch" in paths
    assert "/api/finance/dashboard/branches" in paths
