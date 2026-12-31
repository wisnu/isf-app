"""BSZ: transaksi yang sudah masuk BSZ tidak boleh dibuatkan BSZ kedua.

`create_bsz` dijalankan apa adanya di atas koneksi palsu (tanpa DB). Cek duplikat harus terjadi
SETELAH baris `fund.id_gen` 'BSZ' terkunci (`FOR UPDATE`) supaya dua permintaan bersamaan
tidak sama-sama lolos.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.fundraising.bsz import router as bsz_router
from app.modules.fundraising.bsz import service

_BODY = {
    "donor_id": 1, "period_begin": "2026-01-01", "period_end": "2026-12-31",
    "items": [{"item": 1, "year": 2026, "percentage": 2.5, "basic_value": 100, "zakah_value": 2.5}],
    "transactions": [{"transaction_item_id": 11, "zakah_object": "1"}],
}


class FakeConn:
    def __init__(self):
        self.bsz: dict[int, str] = {}
        self.used: dict[int, int] = {}  # transactionitemid → bszid
        self.ids: dict[str, int] = {}
        self.log: list[str] = []

    @asynccontextmanager
    async def transaction(self):
        snapshot = dict(self.bsz), dict(self.used), dict(self.ids)
        try:
            yield
        except BaseException:
            self.bsz, self.used, self.ids = snapshot
            raise

    async def fetchrow(self, sql, *args):
        self.log.append(f"lock:{args[0]}")
        return {"last_id": self.ids.setdefault(args[0], 0)}

    async def fetchval(self, sql, *args):
        assert "fund.bsztransaction" in sql
        self.log.append("cek-duplikat")
        return next((self.bsz[self.used[i]] for i in args[0] if i in self.used), None)

    async def execute(self, sql, *args):
        if "id_gen" in sql or "custom_idgen" in sql:
            self.ids[args[1]] = args[0]
        elif "INTO fund.bsztransaction" in sql:
            self.used[args[2]] = args[1]
        elif "INTO fund.bszdetail" not in sql:
            self.bsz[args[0]] = args[1]


@pytest.fixture
def env(monkeypatch):
    conn = FakeConn()

    @asynccontextmanager
    async def acquire():
        yield conn

    async def fake_detail(bsz_id):
        return SimpleNamespace(model_dump=lambda: {"bsz_id": bsz_id, "bsz_number": conn.bsz[bsz_id]})

    async def yes(*_):
        return True

    monkeypatch.setattr(service, "get_pool", lambda: SimpleNamespace(acquire=acquire))
    monkeypatch.setattr(service, "get_bsz_detail", fake_detail)
    monkeypatch.setattr(bsz_router, "ping", yes)
    monkeypatch.setattr(bsz_router, "in_scope", yes)
    app = FastAPI()
    app.include_router(bsz_router.router, prefix="/api")
    return SimpleNamespace(conn=conn, client=TestClient(app))


def test_second_identical_request_is_rejected(env):
    first = env.client.post("/api/fundraising/bsz", json=_BODY)
    second = env.client.post("/api/fundraising/bsz", json=_BODY)
    assert first.status_code == 200
    assert second.status_code == 400
    assert second.json()["error"]["code"] == "VALIDATION_ERROR"
    assert first.json()["data"]["bsz_number"] in second.json()["error"]["message"]
    assert len(env.conn.bsz) == 1


def test_duplicate_check_runs_after_lock(env):
    env.client.post("/api/fundraising/bsz", json=_BODY)
    assert env.conn.log.index("lock:BSZ") < env.conn.log.index("cek-duplikat")


def test_different_transaction_still_allowed(env):
    other = {**_BODY, "transactions": [{"transaction_item_id": 12, "zakah_object": "1"}]}
    assert env.client.post("/api/fundraising/bsz", json=_BODY).status_code == 200
    assert env.client.post("/api/fundraising/bsz", json=other).status_code == 200
    assert len(env.conn.bsz) == 2
