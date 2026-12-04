"""Budget owner (wakaf) — dispatcher otorisasi (maker = userpengubah, atomik) dan router read-only.

Fake conn, tanpa DB. Tulis langsung (create_owner/update_owner/delete_owner) sudah dihapus:
satu-satunya jalur tulis = dispatcher `create_from_payload` via otorisasi maker-checker.
"""
from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import main as api_main
from app.modules.finance.master.parameter import router as param_router
from app.modules.finance.master.parameter import service
from tests.fake_db import install_fake_pool

BASE = "/api/finance/master/parameter"


@pytest.fixture
def db(monkeypatch):
    return install_fake_pool(monkeypatch)


def _parent(is_detail="F", level=1):
    return {"ownerid": 3, "ownercode": "P", "ownername": "Induk", "level": level,
            "is_detail": is_detail, "status": "A"}


def test_direct_write_functions_removed():
    for name in ("create_owner", "update_owner", "delete_owner"):
        assert not hasattr(service, name)


def test_dispatcher_create_writes_maker_in_one_transaction(db):
    def handler(kind, sql, args):
        if "UPPER(ownercode)" in sql:
            return None
        if "FROM transaction.budgetowner WHERE ownerid" in sql:
            return _parent()
        if "INSERT INTO transaction.budgetowner\n" in sql:
            return {"ownerid": 7}
        return None

    db.handler = handler
    owner_id = asyncio.run(service.create_from_payload(
        {"action": "create", "owner_code": "X1", "owner_name": "X", "is_detail": "T",
         "parent_owner_id": 3}, "BUDI", "001"))
    assert owner_id == 7
    assert len(db.conns) == 1 and db.conns[0].outcome == "commit"
    insert = next(a for s, a in db.log if "INSERT INTO transaction.budgetowner\n" in s)
    assert insert[6] == "BUDI" and insert[7] == "001"      # userpengubah = maker, terminalubah = cabang
    assert insert[2] == 2                                    # level = parent + 1
    assert any("budgetownerhierarchy" in s for s in db.sqls())
    # PK legacy tanpa default/identity → sequence legacy eksplisit
    assert any("nextval('transaction.seq_budgetowner')" in s for s in db.sqls())
    hier = [s for s in db.sqls() if "INSERT INTO transaction.budgetownerhierarchy" in s]
    assert hier and all("nextval('transaction.seq_budgetownerhierarchy')" in s for s in hier)
    # parent dikunci FOR UPDATE di dalam transaksi
    assert any("FOR UPDATE" in s and "ownerid = $1" in s for s in db.sqls())


def test_dispatcher_rolls_back_when_hierarchy_fails(db):
    def handler(kind, sql, args):
        if "UPPER(ownercode)" in sql:
            return None
        if "budgetownerhierarchy" in sql and kind == "execute":
            return RuntimeError("boom")
        if "INSERT INTO transaction.budgetowner\n" in sql:
            return {"ownerid": 9}

    db.handler = handler
    with pytest.raises(RuntimeError):
        asyncio.run(service.create_from_payload(
            {"action": "create", "owner_code": "X1", "owner_name": "X", "is_detail": "F"}, "BUDI", "001"))
    assert len(db.conns) == 1 and db.conns[0].outcome == "rollback"


def test_dispatcher_edit_uses_maker_and_locks_row(db):
    def handler(kind, sql, args):
        if "FROM transaction.budgetowner WHERE ownerid" in sql:
            return {"ownerid": 5, "ownercode": "A", "ownername": "Lama", "level": 1,
                    "is_detail": "T", "status": "A"}

    db.handler = handler
    assert asyncio.run(service.create_from_payload(
        {"action": "edit", "owner_id": 5, "owner_name": "Baru", "status": "N"}, "BUDI", "002")) is None
    upd = next(a for s, a in db.log if "UPDATE transaction.budgetowner" in s)
    assert upd[:5] == ("Baru", "N", "BUDI", "002", 5)
    assert any("FOR UPDATE" in s for s in db.sqls())
    assert db.conns[0].outcome == "commit"


def test_dispatcher_delete_single_transaction(db):
    def handler(kind, sql, args):
        if "EXISTS" in sql:
            return {"x": False}
        if "FROM transaction.budgetowner WHERE ownerid" in sql:
            return {"ownerid": 5, "ownercode": "A", "ownername": "N", "level": 2,
                    "is_detail": "T", "status": "A"}

    db.handler = handler
    asyncio.run(service.create_from_payload({"action": "delete", "owner_id": 5}, "BUDI", "001"))
    assert len(db.conns) == 1 and db.conns[0].outcome == "commit"
    sqls = db.sqls()
    assert any("DELETE FROM transaction.budgetownerhierarchy" in s for s in sqls)
    assert any("DELETE FROM transaction.budgetowner " in s for s in sqls)


def test_dispatcher_delete_blocked_by_budget_uses_real_column(db):
    """T2: cek memakai transaction.budget.ownerid dan tidak menelan error."""
    def handler(kind, sql, args):
        if "FROM transaction.budget WHERE ownerid" in sql:
            return {"x": True}
        if "parentownerid = $1" in sql:
            return {"x": False}
        if "FROM transaction.budgetowner WHERE ownerid" in sql:
            return {"ownerid": 5, "ownercode": "A", "ownername": "N", "level": 2,
                    "is_detail": "T", "status": "A"}

    db.handler = handler
    with pytest.raises(HTTPException) as e:
        asyncio.run(service.create_from_payload({"action": "delete", "owner_id": 5}, "BUDI", "001"))
    assert e.value.status_code == 409
    assert db.conns[0].outcome == "rollback"
    assert not any("DELETE FROM" in s for s in db.sqls())
    assert not any("budgetownerid" in s for s in db.sqls())


def test_dispatcher_delete_blocked_by_children_rolls_back(db):
    def handler(kind, sql, args):
        if "parentownerid = $1" in sql:
            return {"x": True}
        if "FROM transaction.budgetowner WHERE ownerid" in sql:
            return {"ownerid": 5, "ownercode": "A", "ownername": "N", "level": 1,
                    "is_detail": "F", "status": "A"}

    db.handler = handler
    with pytest.raises(HTTPException) as e:
        asyncio.run(service.create_from_payload({"action": "delete", "owner_id": 5}, "BUDI", "001"))
    assert e.value.status_code == 409
    assert db.conns[0].outcome == "rollback"


# ── router: read-only ────────────────────────────────────────────────────────

@pytest.fixture
def client(monkeypatch):
    async def ping():
        return True

    monkeypatch.setattr(param_router, "ping", ping)
    return TestClient(api_main.app)


@pytest.mark.parametrize("method,url", [
    ("post", f"{BASE}/budget-owner"),
    ("put", f"{BASE}/budget-owner/1"),
    ("delete", f"{BASE}/budget-owner/1"),
    ("patch", f"{BASE}/budget-owner/1"),
])
def test_write_methods_not_allowed(client, method, url):
    r = client.request(method.upper(), url, json={"owner_code": "A", "owner_name": "A", "updated_by": "X"})
    assert r.status_code == 405


def test_old_indonesian_path_gone(client):
    assert client.get(f"{BASE}/pemilik-anggaran").status_code == 404


def test_db_unavailable_returns_503(monkeypatch):
    """L-l: JSONResponse(status_code=503, ...) — bukan 503 sebagai body."""
    async def ping():
        return False

    monkeypatch.setattr(param_router, "ping", ping)
    r = TestClient(api_main.app).get(f"{BASE}/budget-owner")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "DB_UNAVAILABLE"
