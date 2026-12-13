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
