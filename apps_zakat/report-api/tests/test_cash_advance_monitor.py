"""Monitoring Uang Muka — build_monitor (fungsi murni) + query cash_advance_monitor (mock DB)."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

from app.modules.finance.reports import service as svc

_SVC = "app.modules.finance.reports.service"


def _row(i, age, acc="CA.001.A", name="ANI", ekuiv=1000.0, **kw):
    r = {
        "transactionitemid": i, "transactionno": f"CA-{i}", "referenceno": "REF", "description": "d",
        "actual_date": "2026-10-01", "age_days": age, "branch_code": "001", "accountno": acc,
        "accountname": name, "employee_id": "E1", "amount": ekuiv, "ekuiv": ekuiv, "currency_name": "IDR",
    }
    r.update(kw)
    return r


def _bk(res):
    return {b["key"]: b for b in res["buckets"]}


def test_bucket_boundaries():
    rows = [_row(1, 0), _row(2, 30), _row(3, 31), _row(4, 60), _row(5, 61)]
    res = svc.build_monitor(rows, "2026-12-23", None)
    by = {i["transaction_item_id"]: i["bucket"] for i in res["items"]}
    assert by == {1: "d0_30", 2: "d0_30", 3: "d31_60", 4: "d31_60", 5: "d60_plus"}
    b = _bk(res)
    assert (b["d0_30"]["count"], b["d31_60"]["count"], b["d60_plus"]["count"]) == (2, 2, 1)
    assert [x["key"] for x in res["buckets"]] == ["d0_30", "d31_60", "d60_plus"]


def test_negative_age_clamped_to_zero():
    res = svc.build_monitor([_row(1, -5)], "2026-12-23", None)
    assert res["items"][0]["age_days"] == 0
    assert res["items"][0]["bucket"] == "d0_30"


def test_follow_up_and_distinct_employees():
    rows = [
        _row(1, 10, acc="A", name="ANI", ekuiv=100),
        _row(2, 45, acc="A", name="ANI", ekuiv=200),
        _row(3, 90, acc="B", name="BUDI", ekuiv=300),
    ]
    s = svc.build_monitor(rows, "2026-12-23", "001")["summary"]
    assert s["outstanding_count"] == 3
    assert s["outstanding_amount"] == 600
    assert s["employee_count"] == 2
    assert s["follow_up"] == {"count": 2, "amount": 500, "employee_count": 2}


def test_percent_and_zero_total():
    res = svc.build_monitor([_row(1, 5, ekuiv=100), _row(2, 70, ekuiv=300)], "2026-12-23", None)
    b = _bk(res)
    assert b["d0_30"]["percent"] == 25.0 and b["d60_plus"]["percent"] == 75.0 and b["d31_60"]["percent"] == 0.0
    empty = svc.build_monitor([], "2026-12-23", None)
    assert empty["summary"]["outstanding_count"] == 0
    assert all(x["percent"] == 0 for x in empty["buckets"])
    zero = svc.build_monitor([_row(1, 5, ekuiv=0)], "2026-12-23", None)
    assert all(x["percent"] == 0 for x in zero["buckets"])


def test_ordering_and_no_inputer_and_truncated():
    rows = [
        _row(3, 5, name="BUDI", actual_date="2026-11-01", inputer="secret"),
        _row(2, 5, name="ANI", actual_date="2026-12-01"),
        _row(1, 5, name="ANI", actual_date="2026-10-01"),
    ]
    res = svc.build_monitor(rows, "2026-12-23", None, truncated=True)
    assert [i["transaction_item_id"] for i in res["items"]] == [1, 2, 3]
    assert all("inputer" not in i for i in res["items"])
    assert res["truncated"] is True


def test_query_binds_branch_and_filters():
    async def _run(branch):
        many = AsyncMock(return_value=[_row(1, 10)])
        with patch(f"{_SVC}.ping_dwh", new=AsyncMock(return_value=True)), patch(f"{_SVC}.fetch_all_dwh", new=many):
            res = await svc.cash_advance_monitor(branch)
        return res, many.call_args

    res, call = asyncio.run(_run("001"))
    sql, args = call.args[0], call.args[1:]
    assert "has_lpj = false" in sql and "authstatus = 'T'" in sql and "branch_code = $1" in sql
    assert "::" not in sql and args == ("001",)
    assert res["branch"] == "001" and res["truncated"] is False
    _, call = asyncio.run(_run(None))
    assert "branch_code" not in call.args[0].split("WHERE")[1] and call.args[1:] == ()


def test_query_truncates_over_cap():
    async def _run():
        rows = [_row(i, 1) for i in range(svc._MONITOR_CAP + 1)]
        with patch(f"{_SVC}.ping_dwh", new=AsyncMock(return_value=True)), \
             patch(f"{_SVC}.fetch_all_dwh", new=AsyncMock(return_value=rows)):
            return await svc.cash_advance_monitor(None)

    res = asyncio.run(_run())
    assert res["truncated"] is True and res["summary"]["outstanding_count"] == svc._MONITOR_CAP


def test_query_none_when_dwh_down():
    async def _run():
        with patch(f"{_SVC}.ping_dwh", new=AsyncMock(return_value=False)):
            return await svc.cash_advance_monitor(None)

    assert asyncio.run(_run()) is None
