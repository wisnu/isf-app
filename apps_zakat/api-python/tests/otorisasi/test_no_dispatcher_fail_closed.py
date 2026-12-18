"""Entity tanpa dispatcher (mis. coa/kas) tidak boleh masuk antrian atau disetujui.

Dulu: approve → AUTHORIZED tanpa menulis apa pun ("sukses palsu"). Kini: 422, status tidak berubah.
"""
from __future__ import annotations

import contextlib
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.modules.finance.monitoring.authorization import service as svc

pytestmark = pytest.mark.asyncio

ENTITY = 'coa_tanpa_dispatcher'


@pytest.fixture(autouse=True)
def _no_dispatcher(monkeypatch):
    monkeypatch.delitem(svc._DISPATCHERS, ENTITY, raising=False)
    monkeypatch.setattr(svc.repo, 'get_entity_config', AsyncMock(return_value={'entity_type': ENTITY}))
    monkeypatch.setattr(svc, 'get_user_limit_for_entity', AsyncMock(return_value=10_000_000.0))


async def test_save_and_submit_rejected_before_any_write(monkeypatch):
    create = AsyncMock(return_value=1)
    monkeypatch.setattr(svc.repo, 'create_submission', create)
    with pytest.raises(HTTPException) as exc:
        await svc.save_and_submit(ENTITY, 'keuangan', {'amount': 5}, 'MAKER', '001')
    assert exc.value.status_code == 422
    create.assert_not_awaited()


async def test_save_draft_rejected(monkeypatch):
    create = AsyncMock(return_value=1)
    monkeypatch.setattr(svc.repo, 'create_submission', create)
    with pytest.raises(HTTPException) as exc:
        await svc.save_draft(ENTITY, 'keuangan', {}, 'MAKER', '001')
    assert exc.value.status_code == 422
    create.assert_not_awaited()


async def test_submit_existing_draft_rejected(monkeypatch):
    monkeypatch.setattr(svc.repo, 'get_submission', AsyncMock(return_value={
        'id': 3, 'entity_type': ENTITY, 'status': 'DRAFT', 'submitted_by': 'MAKER', 'branch_code': '001', 'payload': {},
    }))
    submit = AsyncMock(return_value=True)
    monkeypatch.setattr(svc.repo, 'submit_submission', submit)
    with pytest.raises(HTTPException) as exc:
        await svc.submit_for_auth(3, 'MAKER')
    assert exc.value.status_code == 422
    submit.assert_not_awaited()


async def test_approve_pending_legacy_row_does_not_authorize(monkeypatch):
    """Baris PENDING lama (dibuat sebelum pengaman) → approve 422, tidak ada log/transisi; masih bisa ditolak."""
    sub = {
        'id': 9, 'entity_type': ENTITY, 'status': 'PENDING', 'submitted_by': 'MAKER',
        'branch_code': '001', 'payload': {}, 'level_current': 1, 'level_required': 1, 'dispatched_at': None,
    }

    @contextlib.asynccontextmanager
    async def tx():
        yield object()

    monkeypatch.setattr(svc.repo, 'transaction', tx)
    monkeypatch.setattr(svc.repo, 'lock_submission', AsyncMock(return_value=sub))
    monkeypatch.setattr(svc.repo, 'has_approved_in_current_round_tx', AsyncMock(return_value=False))
    log = AsyncMock()
    authorize = AsyncMock(return_value=True)
    monkeypatch.setattr(svc.repo, 'insert_approval_log_tx', log)
    monkeypatch.setattr(svc.repo, 'authorize_tx', authorize)

    with pytest.raises(HTTPException) as exc:
        await svc.start_approve(9, 'CHECKER')
    assert exc.value.status_code == 422
    log.assert_not_awaited()
    authorize.assert_not_awaited()


async def test_entity_with_dispatcher_still_submits(monkeypatch):
    monkeypatch.setitem(svc._DISPATCHERS, ENTITY, AsyncMock(return_value=1))
    monkeypatch.setattr(svc, 'get_user_limit_for_entity', AsyncMock(return_value=0.0))
    monkeypatch.setattr(svc.repo, 'create_submission', AsyncMock(return_value=11))
    monkeypatch.setattr(svc.repo, 'submit_submission', AsyncMock(return_value=True))
    res = await svc.save_and_submit(ENTITY, 'keuangan', {'amount': 5}, 'MAKER', '001')
    assert res['status'] == 'PENDING'
