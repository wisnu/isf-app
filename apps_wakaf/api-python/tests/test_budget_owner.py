"""Budget owner (wakaf) — pelaku wajib dari BFF, transaksi atomik (fake conn, tanpa DB)."""
from __future__ import annotations

from contextlib import asynccontextmanager

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import main as api_main
from app.modules.finance.master.parameter import router as param_router
from app.modules.finance.master.parameter import service


class FakeConn:
    def __init__(self, handler, log):
        self.handler, self.log, self.outcome = handler, log, None

    @asynccontextmanager
    async def transaction(self):
        try:
            yield
        except BaseException:
            self.outcome = "rollback"
            raise
        self.outcome = "commit"

    async def fetchrow(self, sql, *a):
        self.log.append((sql, a))
        return self.handler("fetchrow", sql, a)

    async def fetch(self, sql, *a):
        self.log.append((sql, a))
        return self.handler("fetch", sql, a) or []

    async def execute(self, sql, *a):
        self.log.append((sql, a))
        r = self.handler("execute", sql, a)
        if isinstance(r, Exception):
            raise r
        return "OK"


@pytest.fixture
def db(monkeypatch):
    log: list = []
    conns: list[FakeConn] = []
    state = {"handler": lambda k, s, a: None}

    class Pool:
        @asynccontextmanager
        async def acquire(self):
            c = FakeConn(lambda k, s, a: state["handler"](k, s, a), log)
            conns.append(c)
            yield c

    import app.shared.db as dbmod
    monkeypatch.setattr(dbmod, "get_pool", lambda: Pool())

    class D:
        pass

    d = D()
    d.log, d.conns, d.state = log, conns, state
    return d


@pytest.mark.asyncio
async def test_create_owner_writes_actor_in_one_transaction(db):
    def handler(kind, sql, args):
        if "WHERE ownercode" in sql:
            return None
        if "INSERT INTO transaction.budgetowner " in sql or "INSERT INTO transaction.budgetowner\n" in sql:
            return {"ownerid": 7}
        return None

    db.state["handler"] = handler
    ownerid = await service.create_owner(
        {"ownercode": "X1", "ownername": "X", "is_detail": "F"}, "BUDI", "001"
    )
    assert ownerid == 7
    assert len(db.conns) == 1 and db.conns[0].outcome == "commit"
    insert = next(a for s, a in db.log if "INSERT INTO transaction.budgetowner\n" in s or "INSERT INTO transaction.budgetowner " in s)
    assert "BUDI" in insert and "001" in insert and "system" not in insert
    assert any("budgetownerhierarchy" in s for s, _ in db.log)


@pytest.mark.asyncio
async def test_create_owner_rolls_back_when_hierarchy_fails(db):
    def handler(kind, sql, args):
        if "WHERE ownercode" in sql:
            return None
        if "budgetownerhierarchy" in sql and kind == "execute":
            return RuntimeError("boom")
        if "INSERT INTO transaction.budgetowner" in sql:
            return {"ownerid": 9}

    db.state["handler"] = handler
    with pytest.raises(RuntimeError):
        await service.create_owner({"ownercode": "X1", "ownername": "X", "is_detail": "F"}, "BUDI", "001")
    assert len(db.conns) == 1 and db.conns[0].outcome == "rollback"


@pytest.mark.asyncio
async def test_delete_owner_single_transaction(db):
    def handler(kind, sql, args):
        if "EXISTS" in sql:
            return {"x": False}

    db.state["handler"] = handler
    await service.delete_owner(5)
    assert len(db.conns) == 1 and db.conns[0].outcome == "commit"
    sqls = [s for s, _ in db.log]
    assert any("DELETE FROM transaction.budgetownerhierarchy" in s for s in sqls)
    assert any("DELETE FROM transaction.budgetowner " in s for s in sqls)


@pytest.mark.asyncio
async def test_delete_owner_blocked_by_children_rolls_back(db):
    db.state["handler"] = lambda k, s, a: {"x": True} if "EXISTS" in s else None
    with pytest.raises(HTTPException) as e:
        await service.delete_owner(5)
    assert e.value.status_code == 409
    assert db.conns[0].outcome == "rollback"


# ── router: pelaku wajib ─────────────────────────────────────────────────────

@pytest.fixture
def client(monkeypatch):
    async def ping():
        return True

    calls: list = []

    async def create(payload, user_id, branch_code):
        calls.append(("create", user_id, branch_code))
        return 1

    async def update(ownerid, payload, user_id, branch_code):
        calls.append(("update", user_id, branch_code))

    async def delete(ownerid):
        calls.append(("delete",))

    monkeypatch.setattr(param_router, "ping", ping)
    monkeypatch.setattr(service, "create_owner", create)
    monkeypatch.setattr(service, "update_owner", update)
    monkeypatch.setattr(service, "delete_owner", delete)
    c = TestClient(api_main.app)
    c.calls = calls
    return c


@pytest.mark.parametrize("method,kwargs", [
    ("post", {"json": {"ownercode": "A", "ownername": "A"}}),
    ("put", {"json": {"ownername": "A"}}),
    ("delete", {}),
])
def test_actor_missing_is_422(client, method, kwargs):
    url = "/api/finance/master/parameter/pemilik-anggaran" + ("" if method == "post" else "/1")
    r = getattr(client, method)(url, **kwargs)
    assert r.status_code == 422
    assert client.calls == []


def test_actor_passed_through(client):
    r = client.post(
        "/api/finance/master/parameter/pemilik-anggaran",
        json={"ownercode": "A", "ownername": "A", "updated_by": " BUDI ", "branch_code": "001"},
    )
    assert r.status_code == 200
    assert client.calls == [("create", "BUDI", "001")]


def test_db_unavailable_returns_503(monkeypatch):
    """L-l: JSONResponse(status_code=503, ...) — bukan 503 sebagai body."""
    async def ping():
        return False

    monkeypatch.setattr(param_router, "ping", ping)
    r = TestClient(api_main.app).get("/api/finance/master/parameter/pemilik-anggaran")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "DB_UNAVAILABLE"
