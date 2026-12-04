"""L-a (hapus histori transaksi: lock + cek ulang) & L-i (transisi submission atomik). Tanpa DB."""
from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient


from app.modules.finance.inquiry.transaction_history import delete as del_mod
from app.modules.finance.monitoring.authorization import repo, router as auth_router


# ── L-a ──────────────────────────────────────────────────────────────────────

class FakeConn:
    def __init__(self, tx_row):
        self.tx_row, self.sql, self.in_tx = tx_row, [], False

    @asynccontextmanager
    async def transaction(self):
        self.in_tx = True
        try:
            yield
        finally:
            self.in_tx = False

    async def fetchrow(self, sql, *a):
        self.sql.append(sql)
        if "FROM transaction.transaction" in sql:
            assert self.in_tx, "baca transaksi harus di dalam transaction()"
            return self.tx_row
        return None  # externaltransaction

    async def fetch(self, sql, *a):
        return []

    async def fetchval(self, sql, *a):
        return 1

    async def execute(self, sql, *a):
        self.sql.append(sql)


class FakePool:
    def __init__(self, conn):
        self.conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self.conn


def _tx(**kw):
    base = dict(transactionid=1, transactionno='T1', branchcode='001', inputer='HADI',
                authstatus='F', authoperationmode=None, isposted='F', journalno=None)
    base.update(kw)
    return base


async def _run(conn, **kw):
    args = dict(transaction_id=1, user_id='hadi', branch_code='001', is_spv=False)
    args.update(kw)
    with patch.object(del_mod, 'get_pool', return_value=FakePool(conn)):
        return await del_mod.delete_transaction(**args)


@pytest.mark.asyncio
async def test_delete_locks_row_for_update():
    conn = FakeConn(_tx())
    res = await _run(conn)
    assert res.deleted is True
    assert any('FOR UPDATE' in s for s in conn.sql)


@pytest.mark.asyncio
async def test_second_request_after_lock_row_gone_is_404():
    with pytest.raises(LookupError):
        await _run(FakeConn(None))


@pytest.mark.asyncio
async def test_status_changed_after_lock_rejected():
    # request pertama sudah menandai antre-hapus → request kedua (setelah lock) ditolak
    with pytest.raises(ValueError, match='ALREADY_PENDING_DELETE'):
        await _run(FakeConn(_tx(authoperationmode='D')))


@pytest.mark.asyncio
async def test_non_spv_cannot_delete_others_transaction():
    with pytest.raises(PermissionError, match='INPUTER_FORBIDDEN'):
        await _run(FakeConn(_tx(inputer='LAIN')))


@pytest.mark.asyncio
async def test_spv_can_delete_others_transaction():
    res = await _run(FakeConn(_tx(inputer='LAIN')), is_spv=True)
    assert res.deleted is True


# ── L-i ──────────────────────────────────────────────────────────────────────

class RowConn:
    def __init__(self, row):
        self.row, self.sql = row, []

    async def fetchrow(self, sql, *a):
        self.sql.append(sql)
        return self.row


def _pool(row):
    conn = RowConn(row)
    return conn, patch.object(repo, 'get_pool', return_value=FakePool(conn))


@pytest.mark.asyncio
@pytest.mark.parametrize("fn,args", [
    (repo.submit_submission, (1,)),
    (repo.update_payload, (1, {}, 'U')),
    (repo.delete_submission, (1, 'U')),
])
@pytest.mark.asyncio
async def test_repo_transitions_are_conditional(fn, args):
    conn, p = _pool({'id': 1})
    with p:
        assert await fn(*args) is True
    assert "status IN ('DRAFT', 'REJECTED')" in conn.sql[0]
    conn, p = _pool(None)
    with p:
        assert await fn(*args) is False


_SUB = {'submitted_by': 'U', 'status': 'DRAFT', 'branch_code': '001'}


def test_router_update_and_delete_409_when_status_changed():
    from fastapi import FastAPI
    app = FastAPI()
    app.include_router(auth_router.router)
    c = TestClient(app)
    with patch.object(auth_router.repo, 'get_submission', AsyncMock(return_value=_SUB)), \
         patch.object(auth_router.repo, 'update_payload', AsyncMock(return_value=False)), \
         patch.object(auth_router.repo, 'delete_submission', AsyncMock(return_value=False)):
        r = c.put('/finance/monitoring/authorization/submission/1?user_id=U', json={'payload': {}})
        assert r.status_code == 409
        r = c.delete('/finance/monitoring/authorization/submission/1?user_id=U')
        assert r.status_code == 409


def test_router_success_preserved():
    from fastapi import FastAPI
    app = FastAPI()
    app.include_router(auth_router.router)
    c = TestClient(app)
    with patch.object(auth_router.repo, 'get_submission', AsyncMock(return_value=_SUB)), \
         patch.object(auth_router.repo, 'update_payload', AsyncMock(return_value=True)), \
         patch.object(auth_router.repo, 'delete_submission', AsyncMock(return_value=True)):
        assert c.put('/finance/monitoring/authorization/submission/1?user_id=U',
                     json={'payload': {}}).status_code == 200
        assert c.delete('/finance/monitoring/authorization/submission/1?user_id=U').status_code == 200
