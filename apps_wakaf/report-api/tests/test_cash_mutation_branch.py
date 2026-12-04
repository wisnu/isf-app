"""H5 — SQL cash-mutation + dashboard rekening wajib memuat filter cabang (mock DB)."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.modules.finance.dashboard import service as dash
from app.modules.finance.reports import service as svc

_SVC = "app.modules.finance.reports.service"


def _mocks():
    one = AsyncMock(return_value={"bal": 0, "s": 0, "d": 0, "c": 0, "n": 0, "accountname": None})
    many = AsyncMock(return_value=[])
    return one, many


def test_cash_mutation_page_filters_branch_everywhere():
    async def _run():
        one, many = _mocks()
        with patch(f"{_SVC}.ping_dwh", new=AsyncMock(return_value=True)), \
             patch(f"{_SVC}.fetch_one_dwh", new=one), patch(f"{_SVC}.fetch_all_dwh", new=many):
            await svc.cash_mutation_page("A1", "001", "2026-01-01", "2026-01-31", 1, 50)
        # saldo awal, sums, prefix (fetch_one) + rows (fetch_all)
        calls = one.call_args_list + many.call_args_list
        assert len(calls) == 4
        for c in calls:
            sql = c.args[0]
            assert "transaction.cashaccountall" in sql and "branchcode = $2" in sql
            assert "001" in c.args[1:]

    asyncio.run(_run())


def test_cash_mutation_export_count_label_filter_branch():
    async def _run():
        one, many = _mocks()
        with patch(f"{_SVC}.ping_dwh", new=AsyncMock(return_value=True)), \
             patch(f"{_SVC}.fetch_one_dwh", new=one), patch(f"{_SVC}.fetch_all_dwh", new=many):
            await svc.cash_mutation_export("A1", "001", "2026-01-01", "2026-01-31")
            await svc.cash_mutation_item_count("A1", "001", "2026-01-01", "2026-01-31")
            label = await svc.cash_account_label("A1", "001")
        for c in one.call_args_list + many.call_args_list:
            assert "branchcode = $2" in c.args[0]
            assert "001" in c.args[1:]
        assert label == "A1"  # rekening bukan milik cabang → tidak ada nama bocor

    asyncio.run(_run())


def test_cash_mutation_router_requires_branch():
    from app.main import app

    c = TestClient(app, headers={"X-Internal-Token": "x"})
    base = {"account": "A1", "begin": "2026-01-01", "end": "2026-01-31"}
    for path in ("/api/finance/report/cash-mutation", "/api/finance/report/cash-mutation/export.xlsx"):
        r = c.get(path, params=base)
        # 422 (branch wajib) atau 401 bila token internal ditegakkan lebih dulu — bukan 200
        assert r.status_code in (401, 403, 422), (path, r.status_code)


def test_dashboard_accounts_branch_filter():
    async def _run():
        fetch = AsyncMock(return_value=[])
        fn = getattr(dash, "_account_list", None) or getattr(dash, "_rekening_list")
        with patch.object(dash, "fetch_all", new=fetch):
            await fn("001")
            assert "branchcode = $1" in fetch.call_args.args[0]
            assert fetch.call_args.args[1:] == ("001",)
            fetch.reset_mock()
            await fn(None)
            assert "branchcode" not in fetch.call_args.args[0]
            assert fetch.call_args.args[1:] == ()

    asyncio.run(_run())
