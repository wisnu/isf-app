"""Service otorisasi (mock repo) — diperbarui ke API modul
`app.modules.finance.monitoring.authorization` (start_approve / execute_dispatch)."""
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from app.modules.finance.monitoring.authorization import service

SVC = 'app.modules.finance.monitoring.authorization.service'


@pytest.mark.asyncio
async def test_save_draft_unknown_entity_type():
    with patch(f'{SVC}.repo.get_entity_config', AsyncMock(return_value=None)):
        with pytest.raises(HTTPException) as exc:
            await service.save_draft('unknown', 'keuangan', {}, 'RAIS', '001')
    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_submit_rejects_already_pending():
    mock_sub = {'submitted_by': 'RAIS', 'status': 'PENDING'}
    with patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=mock_sub)):
        with pytest.raises(HTTPException) as exc:
            await service.submit_for_auth(1, 'RAIS')
    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_execute_dispatch_single_level_calls_dispatcher():
    mock_sub = {
        'status': 'PROCESSING', 'entity_type': 'penghimpunan', 'submitted_by': 'RAIS',
        'branch_code': '001', 'payload': {'actual_date': '2026-06-08'},
        'result_entity_id': None, 'dispatch_error': None,
        'dispatch_started_at': None, 'dispatched_at': None,
    }
    mock_dispatcher = AsyncMock(return_value=42)
    finalize = AsyncMock(return_value=True)
    with patch(f'{SVC}.repo.get_submission', AsyncMock(return_value=mock_sub)), \
         patch(f'{SVC}.repo.claim_dispatch', AsyncMock(return_value=True)), \
         patch(f'{SVC}.repo.finalize_authorized', finalize), \
         patch.dict(f'{SVC}._DISPATCHERS', {'penghimpunan': mock_dispatcher}):
        await service.execute_dispatch(
            1, 'penghimpunan', {'actual_date': '2026-06-08'}, 'RAIS', '001',
        )
    mock_dispatcher.assert_called_once_with(
        payload={'actual_date': '2026-06-08'}, user_id='RAIS', branch_code='001',
    )
    finalize.assert_awaited_once_with(1, 42)


@pytest.mark.asyncio
async def test_reject_requires_pending():
    mock_sub = {'status': 'DRAFT', 'level_current': 0}

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def tx():
        yield object()

    with patch(f'{SVC}.repo.transaction', tx), \
         patch(f'{SVC}.repo.lock_submission', AsyncMock(return_value=mock_sub)):
        with pytest.raises(HTTPException) as exc:
            await service.reject(1, 'SPVDIST', 'Alasan penolakan')
    assert exc.value.status_code == 409


def _limit_patches(limit: float, sub_id: int):
    return [
        patch(f'{SVC}.repo.get_entity_config', AsyncMock(return_value={'entity_type': 'x'})),
        patch(f'{SVC}.repo.get_user_limit', AsyncMock(return_value=limit)),
        patch(f'{SVC}.repo.create_submission', AsyncMock(return_value=sub_id)),
        patch(f'{SVC}.repo.submit_submission', AsyncMock()),
        patch(f'{SVC}.repo.claim_for_bypass_dispatch', AsyncMock(return_value=True)),
        patch(f'{SVC}.repo.insert_approval_log', AsyncMock(return_value=1)),
        patch(f'{SVC}.repo.finalize_authorized', AsyncMock(return_value=True)),
    ]


async def _save_and_submit(limit, sub_id, entity_type, payload, dispatcher=None):
    ps = _limit_patches(limit, sub_id)
    for p in ps:
        p.start()
    try:
        with patch.dict(f'{SVC}._DISPATCHERS', {entity_type: dispatcher or AsyncMock()}):
            return await service.save_and_submit(entity_type, 'keuangan', payload, 'RAIS', '001')
    finally:
        for p in reversed(ps):
            p.stop()


@pytest.mark.asyncio
async def test_save_and_submit_below_limit_dispatches():
    """Total ≤ limit → AUTHORIZED, dispatcher dipanggil."""
    mock_dispatcher = AsyncMock(return_value=999)
    result = await _save_and_submit(
        500000.0, 42, 'penyaluran', {'items': [{'amount': 100000}]}, mock_dispatcher,
    )
    assert result['status'] == 'AUTHORIZED'
    assert result['bypassed_auth'] is True
    assert result['transaction_id'] == 999
    mock_dispatcher.assert_called_once_with(
        payload={'items': [{'amount': 100000}]}, user_id='RAIS', branch_code='001',
    )


@pytest.mark.asyncio
async def test_save_and_submit_above_limit_goes_pending():
    """Total > limit → PENDING, dispatcher TIDAK dipanggil."""
    mock_dispatcher = AsyncMock(return_value=999)
    result = await _save_and_submit(
        50000.0, 43, 'penyaluran', {'items': [{'amount': 100000}]}, mock_dispatcher,
    )
    assert result['status'] == 'PENDING'
    assert result['bypassed_auth'] is False
    assert result['transaction_id'] is None
    mock_dispatcher.assert_not_called()


@pytest.mark.asyncio
async def test_save_and_submit_zero_limit_goes_pending():
    """nilai_limit = 0 (belum diset) → selalu PENDING."""
    result = await _save_and_submit(0.0, 44, 'penghimpunan', {'items': [{'amount': 1}]})
    assert result['status'] == 'PENDING'
    assert result['bypassed_auth'] is False
