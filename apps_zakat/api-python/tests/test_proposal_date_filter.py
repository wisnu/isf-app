"""#45 — daftar Proposal dengan filter tanggal tidak boleh 500.

asyncpg menolak `str` untuk parameter yang dibandingkan dengan DATE
(DataError: 'str' object has no attribute 'toordinal'). Router kini bertipe `date`:
- service menerima & meneruskan `datetime.date` ke query (bukan string),
- format tanggal salah → 422 dari validasi FastAPI, bukan 500.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from app.modules.distribution.proposal import router as proposal_router
from app.modules.distribution.proposal import service as proposal_svc


def _client() -> TestClient:
    app = FastAPI()
    for obj in vars(proposal_router).values():
        if isinstance(obj, APIRouter):
            app.include_router(obj, prefix="/api")
    return TestClient(app)


def _patch_db(monkeypatch, calls: list):
    async def fetch_one(sql, *args):
        calls.append(args)
        return {"c": 0}

    async def fetch_all(sql, *args):
        calls.append(args)
        return []

    async def ping():
        return True

    monkeypatch.setattr(proposal_svc, "fetch_one", fetch_one)
    monkeypatch.setattr(proposal_svc, "fetch_all", fetch_all)
    monkeypatch.setattr(proposal_router, "ping", ping)


def test_list_with_date_filter_passes_date_objects(monkeypatch):
    calls: list = []
    _patch_db(monkeypatch, calls)

    res = _client().get("/api/distribution/proposal?date_from=2026-12-01&date_to=2026-12-22&page=1&page_size=25")

    assert res.status_code == 200, res.text
    assert calls, "query tidak dijalankan"
    for args in calls:
        assert date(2026, 12, 1) in args and date(2026, 12, 22) in args
        assert not any(isinstance(a, str) and a.startswith("2026-12") for a in args)


def test_list_with_invalid_date_is_422(monkeypatch):
    _patch_db(monkeypatch, [])

    res = _client().get("/api/distribution/proposal?date_from=01-12-2026")

    assert res.status_code == 422
