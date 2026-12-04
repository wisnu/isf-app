from __future__ import annotations

import pytest

from app.modules.fundraising import donation_confirm_service as svc


def _head(**kw):
    base = {
        "transaction_id": 10, "transaction_no": "SD-10", "transaction_date": "2026-01-02",
        "actual_date": "2026-01-02", "branch_code": "001", "branch_name": "Pusat", "inputer": "RAIS",
        "auth_status": "T", "auth_user": "SPV", "auth_date": "2026-01-03", "is_posted": "F",
        "journal_no": None, "description": "Zakat", "reference_no": "R1",
        "channel_account_no": "11001", "channel_account_name": "Kas Besar",
        "donor_id": 5, "donor_no": "P0000005", "donor_name": "AHMAD",
    }
    base.update(kw)
    return base


ITEMS = [
    {"transaction_item_id": 1, "account_no": "4101", "account_name": "Zakat Maal", "fund_entity": 1,
     "amount": 1000000.0, "description": "a", "donor_id": 5},
    {"transaction_item_id": 2, "account_no": "4102", "account_name": "Infaq", "fund_entity": 2,
     "amount": 250000.0, "description": "b", "donor_id": 5},
]


def _patch(monkeypatch, head, items=ITEMS, donor=None, org=None):
    calls: list[str] = []

    async def fetch_one(sql, *args):
        calls.append(sql)
        if "FROM fund.donor" in sql:
            return donor
        if "parameterglobal" in sql:
            return org
        return head

    async def fetch_all(sql, *args):
        return items

    monkeypatch.setattr(svc, "fetch_one", fetch_one)
    monkeypatch.setattr(svc, "fetch_all", fetch_all)
    return calls


@pytest.mark.asyncio
async def test_detail_sums_credit_items(monkeypatch):
    _patch(monkeypatch, _head())
    d = await svc.get_detail(10, scope_branch="001")
    assert d["amount"] == 1250000.0
    assert d["donor"]["donor_name"] == "AHMAD" and d["channel"]["account_name"] == "Kas Besar"
    assert len(d["items"]) == 2


@pytest.mark.asyncio
async def test_detail_not_found_returns_none(monkeypatch):
    _patch(monkeypatch, None)
    assert await svc.get_detail(10, scope_branch="001") is None


@pytest.mark.asyncio
async def test_receipt_fields_and_words(monkeypatch):
    _patch(monkeypatch, _head(), donor={"address": "Jl. Mawar No. 1, Menteng"}, org={"v": "BPZIS"})
    r = await svc.get_receipt(10, scope_branch="001", printed_by="rais")
    assert r["received_from"] == "AHMAD"
    assert r["amount_in_words"] == "satu juta dua ratus lima puluh ribu rupiah"
    assert r["organization_name"] == "BPZIS" and r["printed_by"] == "RAIS"
    assert r["total"] == 1250000.0 and [l["line"] for l in r["lines"]] == [1, 2]
    assert r["cash_account"] == {"name": "Kas Besar", "code": "11001"}
    assert r["address_lines"][0].startswith("Jl. Mawar") and len(r["address_lines"]) == 2


@pytest.mark.asyncio
async def test_receipt_other_branch_none(monkeypatch):
    _patch(monkeypatch, None)
    assert await svc.get_receipt(10, scope_branch="002") is None
