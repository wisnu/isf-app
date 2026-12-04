"""M2 — service laporan penyaluran: filter `branch_code = $n` (count/rows/page).

DB di-mock: SQL + args yang dikirim ke DWH direkam dan diperiksa.
"""
from __future__ import annotations

import asyncio

import pytest

from app.modules.distribution import service as svc

D = ("2026-01-01", "2026-01-31")

# (nama fungsi dasar, args posisi, kwargs)
CASES = [
    ("proposal_incoming", D, {}),
    ("mustahiq_list", (), {}),
    ("realization_regular", D, {}),
    ("realization_non_regular", D, {}),
    ("realization_receivable", D, {}),
    ("realization_return", D, {}),
    ("realization_by_mustahiq", D, {}),
]


@pytest.fixture
def rec(monkeypatch):
    calls: list[tuple[str, tuple]] = []

    async def fake_all(q, *a):
        calls.append((q, a))
        return []

    async def fake_one(q, *a):
        calls.append((q, a))
        return {"n": 0}

    async def fake_ping():
        return True

    monkeypatch.setattr(svc, "fetch_all_dwh", fake_all)
    monkeypatch.setattr(svc, "fetch_one_dwh", fake_one)
    monkeypatch.setattr(svc, "ping_dwh", fake_ping)
    return calls


def _fn(name, suffix):
    return getattr(svc, f"{name}_{suffix}")


@pytest.mark.parametrize("name,args,kw", CASES)
@pytest.mark.parametrize("suffix", ["count", "rows"])
def test_branch_filter_applied(rec, name, args, kw, suffix):
    asyncio.run(_fn(name, suffix)(*args, branch="001", **kw))
    q, a = rec[-1]
    assert "branch_code = $" in q
    idx = int(q.split("branch_code = $")[1].split()[0].rstrip(")"))
    assert a[idx - 1] == "001"  # placeholder menunjuk ke nilai cabang


@pytest.mark.parametrize("name,args,kw", CASES)
@pytest.mark.parametrize("suffix", ["count", "rows"])
def test_no_branch_means_all(rec, name, args, kw, suffix):
    asyncio.run(_fn(name, suffix)(*args, **kw))
    q, a = rec[-1]
    assert "branch_code = $" not in q
    assert "001" not in a


@pytest.mark.parametrize("name,args,kw", CASES)
def test_page_filters_count_and_rows(rec, name, args, kw):
    asyncio.run(_fn(name, "page")(*args, branch="001", **kw))
    assert len(rec) == 2  # count + rows
    for q, a in rec:
        assert "branch_code = $" in q
        assert "001" in a
    q, a = rec[-1]
    # LIMIT/OFFSET placeholder di belakang branch, tanpa bentrok nomor
    n = len(a)
    assert f"LIMIT ${n - 1} OFFSET ${n}" in q


def test_mustahiq_list_branch_combined_with_other_filters(rec):
    asyncio.run(svc.mustahiq_list_rows("MP", 5, "2026-01-01", "2026-02-01", branch="003"))
    q, a = rec[-1]
    assert a[-1] == "003"
    assert q.count("$") == len(a)
