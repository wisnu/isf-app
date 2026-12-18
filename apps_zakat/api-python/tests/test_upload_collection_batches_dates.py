"""Daftar batch Upload Penghimpunan: filter tanggal harus sampai ke asyncpg sebagai `date`.

Regresi (issue #2): `begin`/`end` diterima sebagai `str` lalu dikirim apa adanya ke
`CAST(uploaddate AS DATE) >= $1` → asyncpg menolak ('str' object has no attribute
'toordinal') → 500 INTERNAL_ERROR. Tanpa Postgres: `fetch_all` di-monkeypatch.
"""

from __future__ import annotations

from datetime import date

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.finance.transaction._shared import repository as txrepo
from app.modules.finance.upload.collection import router as collection_router


def _client(monkeypatch, captured: list) -> TestClient:
    async def fake_fetch_all(sql, *params):
        captured.append((sql, params))
        return []

    monkeypatch.setattr(txrepo, "fetch_all", fake_fetch_all)
    app = FastAPI()
    app.include_router(collection_router.router)
    return TestClient(app)


def _path() -> str:
    prefix = collection_router.router.prefix or ""
    return f"{prefix}/upload/fund-collection/batches"


def test_batches_date_filter_passed_as_date(monkeypatch):
    captured: list = []
    res = _client(monkeypatch, captured).get(_path(), params={"begin": "2026-01-01", "end": "2026-12-31"})
    assert res.status_code == 200
    _, params = captured[0]
    assert params[:2] == (date(2026, 1, 1), date(2026, 12, 31))
    assert all(isinstance(p, date) for p in params[:2])


def test_batches_without_filter_ok(monkeypatch):
    captured: list = []
    res = _client(monkeypatch, captured).get(_path())
    assert res.status_code == 200
    assert captured[0][1] == ()


def test_batches_invalid_date_rejected(monkeypatch):
    captured: list = []
    res = _client(monkeypatch, captured).get(_path(), params={"begin": "bukan-tanggal"})
    assert res.status_code == 422
    assert captured == []
