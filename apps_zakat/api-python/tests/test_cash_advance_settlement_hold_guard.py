"""Hold guard `uang_muka_pengembalian`: 1 pengajuan PENDING/PROCESSING per item uang muka."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

import pytest
from fastapi import HTTPException

from app.modules.finance.monitoring.authorization import service as oto
from app.modules.finance.transaction.cash_advance_settlement import service
from tests.cash_advance_settlement_fakes import CA_ITEM_ID, FakeConn, base_payload, ca_row, item_g


class GuardConn(FakeConn):
    def __init__(self, *, pending_id=None, **kw):
        super().__init__(**kw)
        self.pending_id = pending_id

    async def fetchval(self, sql, *args):
        if 'otorisasi.submission' in sql:
            self.queries.append((sql, args))
            return self.pending_id
        return await super().fetchval(sql, *args)


def patch_tx(monkeypatch, conn):
    @asynccontextmanager
    async def tx():
        yield conn
    monkeypatch.setattr(service, 'transaction', tx)


async def enter(payload, exclude=None):
    async with service.hold_guard(payload, '001', exclude):
        return 'entered'


def test_registered_in_hold_guard_providers():
    ref = oto._HOLD_GUARD_PROVIDERS['uang_muka_pengembalian']
    assert ref == 'app.modules.finance.transaction.cash_advance_settlement.service:hold_guard'
    assert 'uang_muka_pengembalian' in oto.HOLD_GUARDED_ENTITIES
    assert callable(oto._submit_guard('uang_muka_pengembalian', base_payload(), '001'))


def test_passes_when_no_other_pending(monkeypatch):
    conn = GuardConn()
    patch_tx(monkeypatch, conn)
    assert asyncio.run(enter(base_payload())) == 'entered'
    sql, args = [q for q in conn.queries if 'otorisasi.submission' in q[0]][0]
    assert args[0] == ['PENDING', 'PROCESSING'] and args[1] == str(CA_ITEM_ID)
    assert 's.id <>' not in sql


def test_conflict_409_when_pending_exists(monkeypatch):
    patch_tx(monkeypatch, GuardConn(pending_id=981))
    with pytest.raises(HTTPException) as e:
        asyncio.run(enter(base_payload()))
    assert e.value.status_code == 409


def test_exclude_current_submission_on_revision(monkeypatch):
    conn = GuardConn()
    patch_tx(monkeypatch, conn)
    asyncio.run(enter(base_payload(), exclude=55))
    sql, args = [q for q in conn.queries if 'otorisasi.submission' in q[0]][0]
    assert 's.id <> $3' in sql and args[2] == 55


def test_invalid_payload_422_before_hold_check(monkeypatch):
    conn = GuardConn(pending_id=1)
    patch_tx(monkeypatch, conn)
    with pytest.raises(HTTPException) as e:
        asyncio.run(enter(base_payload(items=[item_g(99999999)])))
    assert e.value.status_code == 422 and 'melebihi outstanding' in e.value.detail
    assert not any('otorisasi.submission' in q[0] for q in conn.queries)


def test_other_branch_ca_422(monkeypatch):
    patch_tx(monkeypatch, GuardConn(ca=ca_row(ca_branchcode='002')))
    with pytest.raises(HTTPException) as e:
        asyncio.run(enter(base_payload()))
    assert e.value.status_code == 422


def test_missing_ref_item_422(monkeypatch):
    patch_tx(monkeypatch, GuardConn())
    with pytest.raises(HTTPException) as e:
        asyncio.run(enter(base_payload(ref_transaction_item_id=None)))
    assert e.value.status_code == 422


def test_locks_ca_item_for_update(monkeypatch):
    conn = GuardConn()
    patch_tx(monkeypatch, conn)
    asyncio.run(enter(base_payload()))
    assert any('FOR UPDATE OF ati' in q[0] for q in conn.queries)
