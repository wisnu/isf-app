from __future__ import annotations

import pytest

from app.modules.fundraising.donors import history_service as svc
from app.modules.fundraising.donors.extras_common import ServiceError


def test_period_validation():
    b, e = svc.parse_period("2026-01-01", "2026-01-01")
    assert b == e  # rentang satu hari valid (inklusif)
    with pytest.raises(ServiceError) as err:
        svc.parse_period("2026-02-01", "2026-01-01")
    assert err.value.status == 422
    with pytest.raises(ServiceError):
        svc.parse_period("01-01-2026", "2026-01-02")


@pytest.mark.asyncio
async def test_list_filters_branch_and_summarises(monkeypatch):
    seen: list[tuple[str, tuple]] = []

    async def fetch_one(sql, *args):
        seen.append((sql, args))
        if "COUNT(*)" in sql:
            return {"c": 2}
        return {"s": 500.0 if len(args) == 4 else 900.0}

    async def fetch_all(sql, *args):
        seen.append((sql, args))
        return [{"transaction_item_id": 1, "amount": 100.0}]

    monkeypatch.setattr(svc, "fetch_one", fetch_one)
    monkeypatch.setattr(svc, "fetch_all", fetch_all)
    res = await svc.list_transactions(5, "2026-01-01", "2026-01-31", 1, 25, scope_branch="001")
    assert res["pagination"]["total"] == 2 and res["pagination"]["total_pages"] == 1
    assert res["summary"] == {"period_total": 500.0, "grand_total": 900.0}
    # end eksklusif (+1 hari) & cabang ikut di semua query
    assert all("TRIM(t.branchcode)" in sql for sql, _ in seen)
    assert "CAST($3 AS date) + 1" in seen[1][0]
    period_sql = [sql for sql, a in seen if "NOT IN (4, 5)" in sql]
    assert len(period_sql) == 1  # hanya total periode yang mengecualikan fund_entity 4,5


@pytest.mark.asyncio
async def test_no_scope_no_branch_filter(monkeypatch):
    seen = []

    async def fetch_one(sql, *args):
        seen.append(sql)
        return {"c": 0, "s": 0}

    async def fetch_all(sql, *args):
        seen.append(sql)
        return []

    monkeypatch.setattr(svc, "fetch_one", fetch_one)
    monkeypatch.setattr(svc, "fetch_all", fetch_all)
    res = await svc.list_transactions(5, "2026-01-01", "2026-01-31", 1, 25, scope_branch=None)
    assert res["pagination"]["total_pages"] == 0
    assert not any("TRIM(t.branchcode)" in s for s in seen)


@pytest.mark.asyncio
async def test_search_requires_two_chars():
    assert await svc.search_donors("a", None) == []


def test_xlsx_sanitises_formula():
    from io import BytesIO

    import openpyxl

    data = svc.build_xlsx(
        {"donor_no": "P1", "donor_name": "=CMD()"}, "2026-01-01", "2026-01-31",
        [{"actual_date": "01-01-2026", "amount": 1.0, "mutation_type": "C",
          "description": "+x", "transaction_no": "T1"}],
    )
    ws = openpyxl.load_workbook(BytesIO(data)).active
    assert ws["B2"].value == "'=CMD()" and ws["E6"].value == "'+x"
