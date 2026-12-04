"""M3 — list batch upload penghimpunan ter-scope cabang (tanpa DB: fetch_all di-capture)."""
from __future__ import annotations

import asyncio

from app.modules.finance.transaction._shared import repository as repo


def _run(**kw):
    seen = {}

    async def fake_fetch_all(sql, *args):
        seen['sql'], seen['args'] = sql, args
        return []

    orig = repo.fetch_all
    repo.fetch_all = fake_fetch_all
    try:
        asyncio.run(repo.list_batches(**kw))
    finally:
        repo.fetch_all = orig
    return seen


def test_scope_branch_adds_filter_before_order():
    s = _run(begin='2026-01-01', end=None, status='P', scope_branch='001')
    assert 'branchcode = $3' in s['sql']
    assert s['args'] == ('2026-01-01', 'P', '001')
    assert s['sql'].index('branchcode = $3') < s['sql'].index('ORDER BY')
    assert '::' not in s['sql']


def test_no_scope_branch_no_filter():
    s = _run(begin=None, end=None, status=None, scope_branch=None)
    assert 'branchcode =' not in s['sql']
    assert s['args'] == ()


def test_router_passes_scope_branch(monkeypatch):
    from app.modules.finance.upload.collection import router as r
    got = {}

    async def fake(begin, end, status, scope_branch=None):
        got['scope'] = scope_branch
        return []

    monkeypatch.setattr(r.service, 'list_batches', fake)
    asyncio.run(r.batches_endpoint(begin=None, end=None, status=None, scope_branch='002'))
    assert got['scope'] == '002'
