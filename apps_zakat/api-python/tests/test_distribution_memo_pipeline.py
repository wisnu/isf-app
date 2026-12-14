"""Dashboard Program — kanban posisi penyaluran (memo pipeline). Tanpa Postgres."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.distribution.dashboard import router as router_mod
from app.modules.distribution.dashboard import service
from app.modules.distribution.dashboard.router import router
from app.modules.distribution.dashboard.service import classify_stage

D = Decimal


@pytest.mark.parametrize(
    'count,realized,memo,lpj,expected',
    [
        (0, D(0), D(100), False, 'memo'),
        (0, D(0), D(100), True, 'memo'),
        (2, D(50), D(100), False, 'partial'),
        (2, D(50), D(100), True, 'partial'),  # partial menang atas LPJ
        (1, D(100), D(100), False, 'done'),   # nominal sama persis bukan partial
        (1, D(120), D(100), True, 'awaiting_lpj'),
        (1, D(100), D(100), True, 'awaiting_lpj'),
    ],
)
def test_classify_stage(count, realized, memo, lpj, expected):
    assert classify_stage(count, realized, memo, lpj) == expected


def test_sql_case_matches_classify_stage():
    sql, _ = service._build_query(None, None)
    case = re.search(r'CASE(.*?)END AS stage', sql, re.S).group(1)
    whens = re.findall(r"WHEN (.*?) THEN '(\w+)'", case)
    assert whens == [
        ('a.realization_count = 0', 'memo'),
        ('a.realized_amount < b.realmemoamount', 'partial'),
        ('a.has_pending_lpj', 'awaiting_lpj'),
    ]
    assert "ELSE 'done'" in case


def test_sql_no_pg_cast_and_window_before_limit():
    sql, params = service._build_query('R', 'B01')
    assert '::' not in sql
    assert sql.index('stage_count') < sql.index('WHERE rn <=')
    assert sql.index('COUNT(*) OVER') < sql.index('WHERE rn <=')
    assert 'rm.realizationmemotype = $3' in sql and 'rm.branchcode = $4' in sql
    assert params[2:] == ['R', 'B01']


def _row(stage, i, count, total):
    return {
        'stage': stage, 'memo_id': i, 'memo_number': f'M{i}', 'memo_subject': 's',
        'memo_date': date(2026, 3, 1), 'memo_type': 'R', 'branch_code': '001',
        'memo_amount': D('100.5'), 'realized_amount': D(0), 'realization_count': 0,
        'age_days': 12, 'has_return': False, 'stage_count': count, 'stage_total': total,
    }


@pytest.mark.asyncio
async def test_assemble_four_columns_with_defaults(monkeypatch):
    rows = [_row('memo', i, 245, D('47981036150')) for i in range(50, 0, -1)]
    rows.append(_row('done', 9, 197, D('8044252248.8')))

    async def fake(sql, *args, **kw):
        return rows

    monkeypatch.setattr(service, 'fetch_all', fake)
    res = await service.get_memo_pipeline(date(2026, 1, 1), date(2026, 12, 14))
    assert [s.stage for s in res.stages] == ['memo', 'partial', 'awaiting_lpj', 'done']
    memo, partial, lpj, done = res.stages
    assert memo.count == 245 and len(memo.items) == 50
    assert memo.total_amount == 47981036150
    assert partial.count == 0 and partial.items == [] and partial.total_amount == 0
    assert lpj.count == 0
    assert done.count == 197 and done.total_amount == pytest.approx(8044252248.8)
    assert res.item_limit == 50 and res.date_from == '2026-01-01'
    assert memo.items[0].memo_date == '2026-03-01'


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(router, prefix='/api')
    calls: list[tuple] = []

    async def fake_ping():
        return True

    async def fake_service(d_from, d_to, memo_type, branch):
        calls.append((d_from, d_to, memo_type, branch))
        return await _real(d_from, d_to, memo_type, branch)

    async def fake_fetch(sql, *a, **k):
        return []

    _real = service.get_memo_pipeline
    monkeypatch.setattr(service, 'fetch_all', fake_fetch)
    monkeypatch.setattr(router_mod, 'ping', fake_ping)
    monkeypatch.setattr(router_mod.service, 'get_memo_pipeline', fake_service)
    c = TestClient(app)
    c.calls = calls
    return c


URL = '/api/distribution/dashboard/memo-pipeline'


@pytest.mark.parametrize(
    'qs',
    [
        '',
        'date_from=2026-01-01',
        'date_from=2026-13-01&date_to=2026-12-01',
        'date_from=2026-02-01&date_to=2026-01-01',
        'date_from=2025-01-01&date_to=2026-01-03',  # 367 hari
        'date_from=2026-01-01&date_to=2026-12-14&memo_type=X',
    ],
)
def test_validation_422(client, qs):
    r = client.get(f'{URL}?{qs}')
    assert r.status_code == 422
    assert r.json()['error']['code'] == 'VALIDATION_ERROR'
    assert client.calls == []


def test_range_366_ok_and_four_stages(client):
    r = client.get(f'{URL}?date_from=2025-01-01&date_to=2026-01-02')
    assert r.status_code == 200
    assert len(r.json()['data']['stages']) == 4


def test_scope_branch_overrides_branch_code(client):
    r = client.get(f'{URL}?date_from=2026-01-01&date_to=2026-12-14&branch_code=999&scope_branch=001&memo_type=N')
    assert r.status_code == 200
    assert client.calls[-1] == (date(2026, 1, 1), date(2026, 12, 14), 'N', '001')


def test_branch_code_used_without_scope(client):
    client.get(f'{URL}?date_from=2026-01-01&date_to=2026-12-14&branch_code=002')
    assert client.calls[-1][3] == '002'


# ── Detail memo (panel kartu) ────────────────────────────────────────────────

_HEAD = {
    'memo_id': 7, 'memo_number': 'M7', 'memo_subject': 's', 'memo_date': date(2026, 3, 1),
    'memo_type': 'N', 'memo_from': 'A', 'memo_to': 'B', 'branch_code': '001',
    'user_input': 'U', 'memo_amount': D('0.3'), 'age_days': 5,
}


def _real(i, amt, rec='T', lpj=None, ret=D(0), n=0):
    return {
        'realization_id': i, 'realization_date': date(2026, 3, 2), 'realization_description': 'd',
        'realization_location': 'l', 'realization_amount': amt, 'status_receivables': rec,
        'status_reclpj': lpj, 'return_amount': ret, 'return_count': n,
    }


def _patch_detail(monkeypatch, head, reals, details=()):
    seen: list = []

    async def fake_one(sql, *a):
        seen.append(('one', sql, a))
        return head

    async def fake_all(sql, *a):
        seen.append(('all', sql, a))
        return list(reals) if 'program.realization r' in sql else list(details)

    monkeypatch.setattr(service, 'fetch_one', fake_one)
    monkeypatch.setattr(service, 'fetch_all', fake_all)
    return seen


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'reals,expected',
    [
        ([], 'memo'),
        ([_real(1, D('0.1'))], 'partial'),
        # 0.1 + 0.2 == 0.3 dengan Decimal (float akan 0.30000000000000004 → beda dengan SQL)
        ([_real(1, D('0.1')), _real(2, D('0.2'))], 'done'),
        ([_real(1, D('0.3'), rec='Y', lpj=None)], 'awaiting_lpj'),
        ([_real(1, D('0.3'), rec='Y', lpj='Y', ret=D('0.05'), n=1)], 'done'),
    ],
)
async def test_detail_stage_matches_kanban(monkeypatch, reals, expected):
    _patch_detail(monkeypatch, _HEAD, reals)
    res = await service.get_memo_pipeline_detail(7)
    assert res.stage == expected
    assert res.stage_label == dict(service.STAGES)[expected]
    assert res.memo_date == '2026-03-01'
    assert len(res.realizations) == len(reals)


@pytest.mark.asyncio
async def test_detail_memo_type_filter_parameterized(monkeypatch):
    seen = _patch_detail(monkeypatch, None, [])
    assert await service.get_memo_pipeline_detail(7, 'R') is None
    kind, sql, args = seen[0]
    assert 'rm.realizationmemotype = $2' in sql and args == (7, 'R')
    assert '::' not in sql


@pytest.fixture
def detail_client(monkeypatch):
    app = FastAPI()
    app.include_router(router, prefix='/api')
    state = {'in_scope': True, 'calls': []}

    async def fake_ping():
        return True

    async def fake_in_scope(entity, memo_id, scope_branch):
        state['calls'].append(('scope', memo_id, scope_branch))
        return state['in_scope']

    async def fake_detail(memo_id, memo_type):
        state['calls'].append(('detail', memo_id, memo_type))
        return None if memo_id == 404 else service.MemoPipelineDetail(
            memo_id=memo_id, stage='memo', stage_label='Memo')

    monkeypatch.setattr(router_mod, 'ping', fake_ping)
    monkeypatch.setattr(router_mod, 'in_scope', fake_in_scope)
    monkeypatch.setattr(router_mod.service, 'get_memo_pipeline_detail', fake_detail)
    c = TestClient(app)
    c.state_ = state
    return c


def test_detail_ok_passes_memo_type(detail_client):
    r = detail_client.get(f'{URL}/7?memo_type=N&scope_branch=001')
    assert r.status_code == 200 and r.json()['data']['memo_id'] == 7
    assert detail_client.state_['calls'] == [('scope', 7, '001'), ('detail', 7, 'N')]


def test_detail_out_of_scope_404_without_query(detail_client):
    detail_client.state_['in_scope'] = False
    r = detail_client.get(f'{URL}/7?scope_branch=002')
    assert r.status_code == 404 and r.json()['error']['code'] == 'NOT_FOUND'
    assert [c[0] for c in detail_client.state_['calls']] == ['scope']


def test_detail_not_found_and_bad_type(detail_client):
    assert detail_client.get(f'{URL}/404').status_code == 404
    r = detail_client.get(f'{URL}/7?memo_type=X')
    assert r.status_code == 422
