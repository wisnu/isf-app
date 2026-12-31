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
from app.shared.errors import install_error_handling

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


def test_sql_bound_filters():
    search = "x' OR 1=1 --"
    sql, params = service._build_query('R', 'B01', 'open', search, True, True)
    assert '::' not in sql
    assert 'rm.realizationmemotype = $7' in sql and 'rm.branchcode = $8' in sql
    assert "rm.realmemonumber ILIKE $9 ESCAPE '\\' OR rm.realmemosubject ILIKE $9 ESCAPE '\\'" in sql
    assert search not in sql
    assert params[2:] == ['open', True, True, None, 'R', 'B01', f'%{search}%']
    assert "CAST($6 AS DATE) IS NULL OR CAST(rm.realmemodate AS DATE) >= CAST($6 AS DATE)" in sql
    assert "WHEN $3 = 'open' AND stage <> 'done'" in sql
    assert "THEN CAST($6 AS DATE) IS NULL OR memo_date >= CAST($6 AS DATE)" in sql
    assert "ELSE memo_date BETWEEN $1 AND $2 END" in sql
    assert "NOT $4 OR stage NOT IN ('memo', 'partial') OR age_days > 90" in sql
    assert 'NOT $5 OR over_realized' in sql
    assert 'GREATEST(b.realmemoamount - a.realized_amount, 0)' in sql
    assert 'a.realized_amount > b.realmemoamount' in sql
    assert "CURRENT_DATE - MIN(CAST(r.realizationdate AS DATE)) FILTER" in sql
    assert "WHERE r.statusreceivables = 'Y' AND COALESCE(r.statusreclpj, 'T') <> 'Y'" in sql
    assert service._build_query(None, None, 'range')[1][2] == 'range'


def test_open_since_is_bound_param():
    since = date(2025, 1, 1)
    sql, params = service._build_query(None, None, 'open', None, False, False, since)
    assert params[5] == since
    assert '2025-01-01' not in sql


def _row(stage, i, count, total):
    return {
        'stage': stage, 'memo_id': i, 'memo_number': f'M{i}', 'memo_subject': 's',
        'memo_date': date(2026, 3, 1), 'memo_type': 'R', 'branch_code': '001',
        'memo_amount': D('100.5'), 'realized_amount': D(0), 'realization_count': 0,
        'age_days': 12, 'has_return': False, 'stage_count': count, 'stage_total': total,
        'remaining_amount': D('100.5'), 'over_realized': False, 'lpj_pending_days': None,
        'stage_remaining': total, 'stage_aged_count': 4 if stage == 'memo' else 0,
        'open_count': 245, 'open_remaining_amount': D('47981036150'), 'aged_count': 4,
        'awaiting_lpj_count': 1, 'over_realized_count': 2,
    }


@pytest.mark.asyncio
async def test_assemble_four_columns_with_defaults(monkeypatch):
    rows = [_row('memo', i, 245, D('47981036150')) for i in range(50, 0, -1)]
    rows.append(_row('done', 9, 197, D('8044252248.8')))

    async def fake(sql, *args, **kw):
        assert '::' not in sql
        assert sql.index('COUNT(*) OVER') < sql.index('ON rn <=')
        assert 'FROM scoped' in sql.split('summary AS (')[1].split('), ranked')[0]
        assert 'FROM filtered' in sql.split('ranked AS (')[1]
        assert service.ORDER_BY['kanban'] in sql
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
    assert res.mode == 'open'
    assert [s.default_sort for s in res.stages] == ['oldest', 'oldest', 'oldest', 'newest']
    assert memo.remaining_amount == 47981036150 and memo.aged_count == 4
    assert res.summary.open_count == 245 and res.summary.aged_count == 4
    assert res.summary.open_remaining_amount == 47981036150
    assert res.summary.awaiting_lpj_count == 1 and res.summary.over_realized_count == 2


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    install_error_handling(app)
    app.include_router(router, prefix='/api')
    calls: list[tuple] = []

    async def fake_ping():
        return True

    async def fake_fetch(sql, *a, **k):
        calls.append((sql, a))
        return []

    monkeypatch.setattr(service, 'fetch_all', fake_fetch)
    monkeypatch.setattr(router_mod, 'ping', fake_ping)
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
    assert client.calls[-1][1] == (date(2026, 1, 1), date(2026, 12, 14), 'open', False, False, None, 'N', '001')


def test_branch_code_used_without_scope(client):
    client.get(f'{URL}?date_from=2026-01-01&date_to=2026-12-14&branch_code=002')
    assert client.calls[-1][1][-1] == '002'


DATES = 'date_from=2026-01-01&date_to=2026-12-14'


@pytest.mark.parametrize('path', ['', '/stage/memo'])
@pytest.mark.parametrize('query', [
    'mode=invalid', 'search=' + 'x' * 101, 'aged_only=maybe', 'over_realized_only=maybe',
    'open_since=2025-13-01', 'open_since=' + 'x' * 11,
])
def test_new_filter_validation(client, path, query):
    r = client.get(f'{URL}{path}?{DATES}&{query}')
    assert r.status_code == 422 and r.json()['error']['code'] == 'VALIDATION_ERROR'
    assert client.calls == []


@pytest.mark.parametrize('path,query', [
    ('/stage/invalid', ''), ('/stage/memo', 'sort=kanban'),
    ('/stage/memo', 'sort=oldest%3BSELECT'), ('/stage/memo', 'page=0'),
    ('/stage/memo', 'page_size=0'), ('/stage/memo', 'page_size=101'),
    ('/stage/memo', 'page=10001'),
])
def test_stage_validation(client, path, query):
    r = client.get(f'{URL}{path}?{DATES}&{query}')
    assert r.status_code == 422 and r.json()['error']['code'] == 'VALIDATION_ERROR'
    assert client.calls == []


def test_new_filters_passed(client):
    r = client.get(f'{URL}?{DATES}&mode=range&search=abc&aged_only=true&over_realized_only=true')
    assert r.status_code == 200 and r.json()['data']['mode'] == 'range'
    assert client.calls[-1][1][2:] == ('range', True, True, None, '%abc%')


@pytest.mark.parametrize('stage,sort,expected', [
    ('memo', '', 'oldest'), ('partial', '', 'oldest'),
    ('awaiting_lpj', '', 'oldest'), ('done', '', 'newest'),
    ('done', 'oldest', 'oldest'), ('memo', 'newest', 'newest'),
    ('partial', 'amount', 'amount'), ('done', 'amount', 'amount'),
])
def test_stage_sort_and_scope(client, stage, sort, expected):
    query = f'&sort={sort}' if sort else ''
    r = client.get(f'{URL}/stage/{stage}?{DATES}&mode=range&branch_code=999&scope_branch=001'
                   f'&memo_type=N&search=abc&aged_only=true&over_realized_only=true{query}')
    assert r.status_code == 200
    assert r.json()['data'] == {
        'rows': [], 'pagination': {'page': 1, 'page_size': 25, 'total': 0, 'total_pages': 1},
    }
    sql, args = client.calls[-1]
    assert '::' not in sql and service.ORDER_BY[expected] in sql
    assert 'WHERE stage = $10' in sql and 'LIMIT $11 OFFSET $12' in sql
    assert args[2:] == ('range', True, True, None, 'N', '001', '%abc%', stage, 25, 0)


def test_stage_page_response(client, monkeypatch):
    async def fake(sql, *args):
        assert args[-4:] == ('002', 'done', 100, 100)
        return [dict(_row('done', 7, 110, 100), total=110,
                     realized_amount=D('120.6'), remaining_amount=D(0), over_realized=True)]

    monkeypatch.setattr(service, 'fetch_all', fake)
    r = client.get(f'{URL}/stage/done?{DATES}&branch_code=002&page=2&page_size=100')
    assert r.status_code == 200
    data = r.json()['data']
    assert data['pagination'] == {'page': 2, 'page_size': 100, 'total': 110, 'total_pages': 2}
    assert data['rows'][0]['memo_id'] == 7
    assert data['rows'][0]['realized_pct'] == 120.0
    assert data['rows'][0]['over_realized'] is True
    assert data['rows'][0]['remaining_amount'] == 0


@pytest.mark.asyncio
async def test_summary_survives_all_cards_filtered(monkeypatch):
    async def fake(sql, *args):
        assert args[3:5] == (True, True)
        assert 'FROM scoped' in sql.split('summary AS (')[1].split('), ranked')[0]
        assert 'FROM filtered' in sql.split('ranked AS (')[1]
        return [dict(_row(None, None, 0, 0), open_count=9, aged_count=6)]

    monkeypatch.setattr(service, 'fetch_all', fake)
    res = await service.get_memo_pipeline(date(2026, 1, 1), date(2026, 12, 14),
                                          aged_only=True, over_realized_only=True)
    assert all(stage.count == 0 and not stage.items for stage in res.stages)
    assert res.summary.open_count == 9 and res.summary.aged_count == 6


@pytest.mark.parametrize('memo,realized,remaining,over,pct,lpj', [
    ('100', '33.35', '66.65', False, 33.4, None),
    ('100', '125', '0', True, 125.0, 42),
    ('0', '5', '0', True, 0, None),
    ('-1', '0', '0', True, 0, None),
    ('100', '-1', '101', False, 0, None),
])
def test_card_metrics(memo, realized, remaining, over, pct, lpj):
    row = dict(_row('partial', 1, 1, D(memo)), memo_amount=D(memo), realized_amount=D(realized),
               remaining_amount=D(remaining), over_realized=over, lpj_pending_days=lpj)
    card = service._card(row)
    assert card.remaining_amount == float(remaining)
    assert card.realized_pct == pct
    assert card.over_realized is over
    assert card.lpj_pending_days == lpj


@pytest.mark.asyncio
@pytest.mark.parametrize('page,has_rows', [(2, True), (4, False)])
async def test_stage_pagination_keeps_total_for_empty_page(monkeypatch, page, has_rows):
    async def fake(sql, *args):
        assert args[-3:] == ('partial', 25, (page - 1) * 25)
        assert 'SELECT COUNT(*) AS total FROM selected' in sql
        assert 'FROM totals LEFT JOIN paged ON TRUE' in sql
        return [dict(_row('partial', 1 if has_rows else None, 60, 100), total=60)]

    monkeypatch.setattr(service, 'fetch_all', fake)
    res = await service.get_memo_pipeline_stage('partial', date(2026, 1, 1), date(2026, 12, 14),
                                                page=page)
    assert len(res.rows) == int(has_rows)
    assert res.pagination.model_dump() == {'page': page, 'page_size': 25, 'total': 60, 'total_pages': 3}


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


def test_open_since_passed_and_echoed(client):
    r = client.get(f'{URL}?{DATES}&open_since=2025-12-23')
    assert r.status_code == 200 and r.json()['data']['open_since'] == '2025-12-23'
    assert client.calls[-1][1][5] == date(2025, 12, 23)


def test_search_wildcards_escaped():
    _, params = service._build_query(None, None, 'open', '50%_a\\b')
    assert params[-1] == '%50\\%\\_a\\\\b%'
