"""Scoping branch untuk endpoint by-id finance (S1, docs/todos/2026-12-04-001-security-hardening).

BFF mengirim `scope_branch=<primary_branch>` untuk user single-branch. Data milik
cabang lain HARUS diperlakukan tidak ada (404 `NOT_FOUND`) dan tidak boleh ada
tulis (UPDATE/DELETE/INSERT) yang terjadi. Tanpa `scope_branch` (all-access)
query tidak difilter.

DB disimulasikan dengan `FakePool`: setiap baris milik cabang `002`; filter
`... branchcode = $n` / `branch_code = $n` di akhir WHERE dievaluasi terhadap
argumen ke-n — sama seperti Postgres memfilter barisnya.
"""
from __future__ import annotations

import re
from contextlib import asynccontextmanager

import pytest
from fastapi.testclient import TestClient

from app.shared import db as shared_db
from app.shared.scope import add_branch_filter

ROW_BRANCH = '002'
_FILTER_RE = re.compile(r'(?:branchcode|branch_code)\s*=\s*\$(\d+)\)?\s*(?:LIMIT\s+\d+)?\s*$', re.I)


def _row() -> dict:
    """Baris generik milik cabang 002 (kolom yang dibaca jalur 'tidak ditemukan')."""
    return {
        'id': 5, 'batchid': 5, 'transactionid': 5, 'branchcode': ROW_BRANCH,
        'branch_code': ROW_BRANCH, 'status': 'DRAFT', 'submitted_by': 'U1',
        'authstatus': 'P', 'isposted': 'F', 'itemid': 5, 'c': 0,
    }


class FakeConn:
    def __init__(self, log: list):
        self.log = log

    def _visible(self, sql: str, args: tuple) -> bool:
        m = _FILTER_RE.search(sql.strip())
        if not m:
            return True
        return args[int(m.group(1)) - 1] == ROW_BRANCH

    async def fetchrow(self, sql, *args):
        self.log.append(('fetchrow', sql, args))
        if re.match(r'\s*(UPDATE|DELETE|INSERT)', sql, re.I):
            return None
        return _row() if self._visible(sql, args) else None

    async def fetch(self, sql, *args):
        self.log.append(('fetch', sql, args))
        return [_row()] if self._visible(sql, args) else []

    async def fetchval(self, sql, *args):
        self.log.append(('fetchval', sql, args))
        return 1

    async def execute(self, sql, *args):
        self.log.append(('execute', sql, args))
        return 'OK'

    @asynccontextmanager
    async def transaction(self):
        yield self


class FakePool:
    def __init__(self):
        self.log: list = []

    @asynccontextmanager
    async def acquire(self):
        yield FakeConn(self.log)

    async def fetchrow(self, sql, *args):
        return await FakeConn(self.log).fetchrow(sql, *args)

    async def fetch(self, sql, *args):
        return await FakeConn(self.log).fetch(sql, *args)

    async def fetchval(self, sql, *args):
        return await FakeConn(self.log).fetchval(sql, *args)

    async def execute(self, sql, *args):
        return await FakeConn(self.log).execute(sql, *args)

    def writes(self) -> list:
        return [
            q for q in self.log
            if q[0] == 'execute' or re.match(r'\s*(UPDATE|DELETE|INSERT)', q[1], re.I)
        ]


@pytest.fixture
def pool(monkeypatch):
    p = FakePool()
    monkeypatch.setattr(shared_db, '_pool', p)
    return p


@pytest.fixture
def client(pool):
    from app.main import app
    # tanpa context manager → lifespan (DB asli) tidak jalan; baris palsu boleh
    # memicu 500 di jalur sukses (test tanpa scope hanya memeriksa SQL).
    return TestClient(app, raise_server_exceptions=False)


# ── unit: add_branch_filter ──────────────────────────────────────────────────

def test_add_branch_filter_noop_without_scope():
    sql, params = add_branch_filter('SELECT 1 FROM t WHERE t.id = $1', [7], 't.branchcode', None)
    assert sql == 'SELECT 1 FROM t WHERE t.id = $1' and params == [7]
    sql, params = add_branch_filter('SELECT 1 FROM t WHERE t.id = $1', [7], 't.branchcode', '')
    assert params == [7]


def test_add_branch_filter_appends_next_placeholder():
    sql, params = add_branch_filter('SELECT 1 FROM t WHERE t.id = $1', [7], 't.branchcode', '001')
    assert sql.endswith('AND t.branchcode = $2')
    assert params == [7, '001']


# ── endpoint by-id: cabang lain → 404 tanpa tulis ────────────────────────────

_RECEIVABLE = {
    'debtor_id': 1, 'actual_date': '2026-01-01', 'transaction_type': 'P',
    'channel_type': 'C', 'cash_account_no': 'X', 'amount': '10',
}
_PETTY = {'account_name': 'x', 'account_interface': 'x', 'currency_code': 'IDR'}

BY_ID = [
    ('GET', '/api/finance/transaction/amil-income/5', None),
    ('GET', '/api/finance/transaction/amil-expense/5', None),
    ('GET', '/api/transaction/general/5', None),
    ('GET', '/api/transaction/cash-advance/5', None),
    ('GET', '/api/finance/transaction/inter-account-transfer/5', None),
    ('GET', '/api/transaction/receivable/5', None),
    ('PUT', '/api/transaction/receivable/5', _RECEIVABLE),
    ('GET', '/api/finance/fund-collection/5', None),
    ('GET', '/api/finance/fund-distribution/5', None),
    ('GET', '/api/finance/upload/fund-collection/batches/5', None),
    ('POST', '/api/finance/upload/fund-collection/batches/5/approve',
     {'authorized_user': 'U1', 'branch_code': '001', 'inputer': 'U1'}),
    ('GET', '/api/finance/upload/hc-zis/batches/5', None),
    ('PUT', '/api/finance/upload/hc-zis/batches/5/date?user_id=U1&branch_code=001',
     {'tanggal_transaksi': '2026-01-01'}),
    ('DELETE', '/api/finance/upload/hc-zis/batches/5?user_id=U1&branch_code=001', None),
    ('GET', '/api/finance/upload/zis-multi-bank/batches/5', None),
    ('DELETE', '/api/finance/upload/zis-multi-bank/batches/5?user_id=U1&branch_code=001', None),
    ('GET', '/api/finance/inquiry/transaction-history/transactions/5', None),
    ('POST', '/api/finance/inquiry/transaction-history/transactions/5/delete',
     {'user_id': 'U1', 'branch_code': '001', 'is_spv': True}),
    ('POST', '/api/finance/inquiry/transaction-history/transactions/5/repost',
     {'user_id': 'U1', 'branch_code': '001', 'is_spv': True}),
    ('GET', '/api/finance/budget/5', None),
    ('GET', '/api/finance/budget/5/transactions', None),
    # Edit anggaran = submission otorisasi `budget_update` (branch `fix/budget-single`).
    ('POST', '/api/finance/budget/5/submit-edit?user_id=U1',
     {'budget_code': 'B', 'item_group': 'G', 'item_name': 'N', 'amount': '10'}),
    # Hapus anggaran = submission otorisasi `budget_delete` (branch `fix/budget-delete-hold`).
    ('POST', '/api/finance/budget/5/submit-delete?user_id=U1', None),
    ('PUT', '/api/finance/budget/parameter/items/5', {'item_code': 'I', 'item_description': 'D'}),
    ('DELETE', '/api/finance/budget/parameter/items/5', None),
    ('GET', '/api/finance/master/bank/accounts/5', None),
    ('GET', '/api/finance/master/petty-cash/accounts/5', None),
    ('PUT', '/api/finance/master/petty-cash/accounts/5', _PETTY),
    ('DELETE', '/api/finance/master/petty-cash/accounts/5', None),
    ('GET', '/api/finance/monitoring/authorization/submission/5', None),
    ('PUT', '/api/finance/monitoring/authorization/submission/5?user_id=U1', {'payload': {}}),
    ('DELETE', '/api/finance/monitoring/authorization/submission/5?user_id=U1', None),
    ('POST', '/api/finance/monitoring/authorization/submission/5/submit?user_id=U1', None),
    ('POST', '/api/finance/monitoring/authorization/submission/5/approve?authorizer_id=SPV', {}),
    ('POST', '/api/finance/monitoring/authorization/submission/5/reject?authorizer_id=SPV',
     {'notes': 'x'}),
    ('PUT', '/api/finance/monitoring/authorization/save-and-submit/5?user_id=U1', {'payload': {}}),
]


def _call(client, method, path, body, scope):
    sep = '&' if '?' in path else '?'
    url = f'{path}{sep}scope_branch={scope}' if scope else path
    return client.request(method, url, json=body)


@pytest.mark.parametrize('method,path,body', BY_ID, ids=[f'{m} {p}' for m, p, _ in BY_ID])
def test_by_id_other_branch_is_404_without_writes(client, pool, method, path, body):
    r = _call(client, method, path, body, '001')
    assert r.status_code == 404, r.text
    assert r.json()['error']['code'] == 'NOT_FOUND'
    assert pool.writes() == []


@pytest.mark.parametrize('method,path,body', [b for b in BY_ID if b[0] == 'GET'],
                         ids=[p for m, p, _ in BY_ID if m == 'GET'])
def test_by_id_without_scope_is_not_filtered(client, pool, method, path, body):
    """All-access (tanpa scope_branch): query header tidak mendapat filter branch."""
    _call(client, method, path, body, None)
    assert pool.log, 'endpoint harus membaca DB'
    assert not any(_FILTER_RE.search(q[1].strip()) for q in pool.log)


def test_same_branch_scope_is_allowed(client, pool):
    r = _call(client, 'GET', '/api/finance/monitoring/authorization/submission/5', None, ROW_BRANCH)
    assert r.status_code == 200, r.text
    assert r.json()['data']['branch_code'] == ROW_BRANCH

    # Hapus anggaran cabang sendiri: lihat tests/test_budget_delete_hold.py (submission otorisasi).


def test_scope_filter_param_is_the_scope_value(client, pool):
    _call(client, 'GET', '/api/finance/transaction/amil-income/5', None, '001')
    sql, args = pool.log[0][1], pool.log[0][2]
    assert 't.branchcode = $2' in sql and args == (5, '001')


@pytest.mark.parametrize('kind', ['approve', 'reject'])
def test_bulk_out_of_scope_ids_are_not_processed(client, pool, monkeypatch, kind):
    from app.modules.finance.monitoring.authorization import router as auth_router
    from app.modules.finance.monitoring.authorization import service as auth_service

    seen: list = []

    async def _fake_bulk(ids, *a, **k):
        seen.extend(ids)
        return [{'id': i, 'status': 'AUTHORIZED', 'needs_dispatch': False} for i in ids]

    async def _in_scope(ids, scope):
        return {i for i in ids if i == 1}  # hanya id 1 milik cabang scope

    monkeypatch.setattr(auth_service, f'bulk_{kind}', _fake_bulk)
    monkeypatch.setattr(auth_router.repo, 'submission_ids_in_scope', _in_scope)
    body = {'ids': [1, 2], 'notes': 'x'}
    r = client.post(
        f'/api/finance/monitoring/authorization/bulk/{kind}?authorizer_id=SPV&scope_branch=001',
        json=body,
    )
    assert r.status_code == 200, r.text
    assert seen == [1]
    by_id = {d['id']: d for d in r.json()['data']}
    assert 'error' not in by_id[1]
    assert by_id[2]['error'] == 'Submission tidak ditemukan'

    # tanpa scope (all-access) → semua id diteruskan
    seen.clear()
    client.post(f'/api/finance/monitoring/authorization/bulk/{kind}?authorizer_id=SPV', json=body)
    assert seen == [1, 2]


@pytest.mark.asyncio
async def test_budget_item_global_null_branch_is_in_scope(monkeypatch):
    """budgetitem.branchcode NULL/'' = master global → boleh untuk user single-branch."""
    from app.modules.finance.budget import service as budget_service

    seen: list = []

    async def _fetch_one(sql, *args):
        seen.append((sql, args))
        return {'x': 1}

    monkeypatch.setattr(budget_service, 'fetch_one', _fetch_one)
    assert await budget_service.budget_item_in_scope(5, '001')
    sql, args = seen[-1]
    assert "COALESCE(bi.branchcode, '') = ''" in sql and 'bi.branchcode = $2' in sql
    assert args == (5, '001')
    await budget_service.budget_item_in_scope(5, None)
    assert 'branchcode' not in seen[-1][0] and seen[-1][1] == (5,)
