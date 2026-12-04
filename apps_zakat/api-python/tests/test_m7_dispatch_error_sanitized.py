"""M7 — dispatch_error (DISPATCHED_OK) tidak boleh memuat pesan exception mentah."""
from __future__ import annotations

import asyncio

from app.modules.finance.monitoring.authorization import service as svc


def test_dispatched_ok_message_has_only_exception_class(monkeypatch):
    saved = {}

    async def fail(*a, **k):
        raise RuntimeError('connection to postgres://user:pw@10.0.0.1/db refused')

    async def mark(submission_id, result_id, msg):
        saved['msg'] = msg

    monkeypatch.setattr(svc.repo, 'finalize_authorized', fail)
    monkeypatch.setattr(svc.repo, 'mark_dispatched_unfinalized', mark)
    monkeypatch.setattr(svc, '_FINALIZE_RETRY_DELAY_S', 0)
    asyncio.run(svc._finalize_after_dispatch(5, 99))
    msg = saved['msg']
    assert msg.startswith(svc.DISPATCHED_MARKER)
    assert 'RuntimeError' in msg
    assert 'postgres://' not in msg and 'pw' not in msg and 'refused' not in msg
