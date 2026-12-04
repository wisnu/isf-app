"""H4 — batch upload penghimpunan: pembuat batch tidak boleh approve batch sendiri."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.modules.finance.upload.collection import router as r


class _BG:
    def __init__(self) -> None:
        self.tasks: list = []

    def add_task(self, *a, **k) -> None:
        self.tasks.append(a)


def _req(user='SPV'):
    return r.ApproveRequest(authorized_user=user, branch_code='001', inputer=user)


@pytest.mark.asyncio
@pytest.mark.parametrize('approver', ['rais', 'RAIS', '  Rais ', 'RAIS'])
async def test_self_approve_forbidden_before_claim(approver):
    bg = _BG()
    claim = AsyncMock(return_value=True)
    hdr = {'batchid': 1, 'authstatus': 'P', 'uploaduser': 'RAIS'}
    with patch.object(r.txrepo, 'get_batch_header', AsyncMock(return_value=hdr)), \
         patch.object(r.txrepo, 'claim_batch_processing', claim):
        resp = await r.approve_endpoint(1, _req(approver), bg)
    assert resp.status_code == 403
    assert b'tidak boleh menyetujui batch sendiri' in resp.body
    claim.assert_not_awaited()
    assert bg.tasks == []


@pytest.mark.asyncio
async def test_other_user_approves_and_inputer_is_uploader():
    bg = _BG()
    hdr = {'batchid': 1, 'authstatus': 'P', 'uploaduser': 'RAIS'}
    with patch.object(r.txrepo, 'get_batch_header', AsyncMock(return_value=hdr)), \
         patch.object(r.txrepo, 'claim_batch_processing', AsyncMock(return_value=True)):
        resp = await r.approve_endpoint(1, _req('SPV'), bg)
    assert resp['data']['status'] == 'PROCESSING'
    (_fn, batch_id, authorized_user, branch_code, inputer), = bg.tasks
    assert (batch_id, authorized_user, inputer) == (1, 'SPV', 'RAIS')


def test_get_batch_header_selects_uploaduser():
    import inspect
    from app.modules.finance.transaction._shared import repository
    assert 'uploaduser' in inspect.getsource(repository.get_batch_header)
