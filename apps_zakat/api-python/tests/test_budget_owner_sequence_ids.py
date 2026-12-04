"""Pemilik anggaran zakat: PK legacy `transaction.budgetowner.ownerid` dan
`transaction.budgetownerhierarchy.hierarchyid` tidak punya default/identity di DB.

INSERT wajib mengisi PK dari sequence (`transaction.seq_budgetowner` /
`transaction.seq_budgetownerhierarchy`) — bukan mengandalkan default (NOT NULL violation)
atau MAX+1 (race). Seluruh INSERT harus dalam satu transaksi dispatcher.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

import pytest

from app.shared import db
from app.modules.finance.master.parameter import service as parameter_service


class _Tx:
    def __init__(self, conn):
        self.conn = conn

    async def __aenter__(self):
        self.conn.depth += 1
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self.conn.depth -= 1
        self.conn.tx_log.append("rollback" if exc_type else "commit")
        return False


class _Conn:
    def __init__(self, parent: dict | None, ancestors: list[dict]):
        self.parent = parent
        self.ancestors = ancestors
        self.depth = 0
        self.tx_log: list[str] = []
        self.calls: list[tuple[str, tuple, bool]] = []

    def transaction(self):
        return _Tx(self)

    def _log(self, query, args):
        self.calls.append((query, args, self.depth > 0))

    async def fetchrow(self, query, *args):
        self._log(query, args)
        if "WHERE ownercode = $1" in query:
            return None
        if "SELECT level, is_detail" in query:
            return self.parent
        if "INSERT INTO transaction.budgetowner" in query:
            return {"ownerid": 41}
        return None

    async def fetch(self, query, *args):
        self._log(query, args)
        if "FROM transaction.budgetownerhierarchy" in query:
            return self.ancestors
        return []

    async def fetchval(self, query, *args):
        self._log(query, args)
        return None

    async def execute(self, query, *args):
        self._log(query, args)
        return "INSERT 0 1"


class _Pool:
    def __init__(self, conn):
        self.conn = conn

    def acquire(self):
        conn = self.conn

        @asynccontextmanager
        async def _cm():
            yield conn

        return _cm()


def _inserts(conn: _Conn, table: str) -> list[tuple[str, tuple, bool]]:
    """INSERT ke tabel persis `table` (budgetowner ≠ budgetownerhierarchy)."""
    marker = f"INSERT INTO transaction.{table}"
    return [c for c in conn.calls if marker in c[0] and f"{marker}hierarchy" not in c[0]]


@pytest.mark.asyncio
async def test_create_child_uses_sequences_for_all_pks(monkeypatch):
    conn = _Conn(
        parent={"level": 1, "is_detail": "F"},
        ancestors=[{"parentownerid": 9, "level": 0}, {"parentownerid": 1, "level": 1}],
    )
    monkeypatch.setattr(db, "_pool", _Pool(conn))

    new_id = await parameter_service.create_from_payload(
        {"action": "create", "owner_code": "X01", "owner_name": "Unit X",
         "is_detail": "T", "parent_owner_id": 9, "status": "A"},
        "USER1", "001",
    )
    assert new_id == 41

    owner_ins = _inserts(conn, "budgetowner")
    assert len(owner_ins) == 1
    q, args, in_tx = owner_ins[0]
    assert "nextval('transaction.seq_budgetowner')" in q
    assert "(ownerid, ownercode" in q
    assert "MAX(" not in q.upper()
    # ownerid tidak pernah dikirim dari client/payload sebagai parameter
    assert args == ("X01", "Unit X", 2, "T", 9, "A", "USER1", "001")
    assert in_tx

    hier_ins = _inserts(conn, "budgetownerhierarchy")
    # self (level 0) + 2 leluhur
    assert len(hier_ins) == 3
    for q, _args, in_tx in hier_ins:
        assert "nextval('transaction.seq_budgetownerhierarchy')" in q
        assert "hierarchyid" in q
        assert "MAX(" not in q.upper()
        assert in_tx
    assert [a for _q, a, _t in hier_ins] == [(41,), (41, 9, 1), (41, 1, 2)]

    # Satu transaksi luar, ter-commit sekali.
    assert conn.tx_log == ["commit"]
    assert not any("::" in q for q, _a, _t in conn.calls)


@pytest.mark.asyncio
async def test_create_root_uses_sequences(monkeypatch):
    conn = _Conn(parent=None, ancestors=[])
    monkeypatch.setattr(db, "_pool", _Pool(conn))

    await parameter_service.create_from_payload(
        {"action": "create", "owner_code": "R01", "owner_name": "Root",
         "is_detail": "F", "status": "A"},
        "USER1", "001",
    )

    owner_ins = _inserts(conn, "budgetowner")
    assert len(owner_ins) == 1
    assert "nextval('transaction.seq_budgetowner')" in owner_ins[0][0]
    hier_ins = _inserts(conn, "budgetownerhierarchy")
    assert len(hier_ins) == 1
    assert "nextval('transaction.seq_budgetownerhierarchy')" in hier_ins[0][0]
    assert conn.tx_log == ["commit"]
