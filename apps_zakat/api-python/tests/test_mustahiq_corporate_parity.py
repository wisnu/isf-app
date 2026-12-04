"""Parity Mustahiq Lembaga vs legacy QMustahiq / fDeleteMustahiqLembaga.

- G1: hapus mustahiq yang sudah direferensikan → ditolak (padanan `CheckForDelete()`),
  tidak ada DELETE yang dijalankan.
- G8: kriteria pencarian list corporate (id/name/address/city/cp_name/cp_phone).

Tanpa Postgres: fetch_one/fetch_all/get_pool di-monkeypatch.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.distribution.mustahiq import router as mustahiq_router
from app.modules.distribution.mustahiq import service as svc


# ── Delete guard ──────────────────────────────────────────────────────────────

class _Conn:
    def __init__(self, referenced_labels: list[str]) -> None:
        self.referenced = referenced_labels
        self.executed: list[str] = []
        self.fetched: list[str] = []

    async def fetch(self, sql, *args):
        self.fetched.append(sql)
        if 'to_regclass' in sql:
            return [{'t': t} for t in args[0]]
        if 'UNION ALL' in sql or 'WHERE EXISTS' in sql:
            return [{'label': lbl} for lbl in self.referenced]
        return []

    async def execute(self, sql, *args):
        self.executed.append(sql)

    def transaction(self):
        class _Tx:
            async def __aenter__(self_inner):
                return None

            async def __aexit__(self_inner, *exc):
                return False

        return _Tx()


def _patch_pool(monkeypatch, conn: _Conn) -> None:
    class _Acq:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, *exc):
            return False

    monkeypatch.setattr(svc, 'get_pool', lambda: SimpleNamespace(acquire=lambda: _Acq()))

    async def fake_fetch_one(sql, *args):
        return {'customerid': 77}

    monkeypatch.setattr(svc, 'fetch_one', fake_fetch_one)


@pytest.mark.asyncio
async def test_delete_blocked_when_referenced(monkeypatch):
    conn = _Conn(['transaksi keuangan', 'proposal'])
    _patch_pool(monkeypatch, conn)

    with pytest.raises(ValueError) as exc:
        await svc.delete_mustahiq(123, 'MC')

    msg = str(exc.value)
    assert 'tidak dapat dihapus' in msg
    assert 'transaksi keuangan' in msg and 'proposal' in msg
    assert not any(sql.lstrip().upper().startswith('DELETE') for sql in conn.executed)


@pytest.mark.asyncio
async def test_delete_proceeds_when_unreferenced(monkeypatch):
    conn = _Conn([])
    _patch_pool(monkeypatch, conn)

    await svc.delete_mustahiq(123, 'MC')

    deletes = [sql for sql in conn.executed if sql.lstrip().upper().startswith('DELETE')]
    assert any('program.mustahiqcorporate' in d for d in deletes)
    assert any('FROM program.customer WHERE' in d for d in deletes)


@pytest.mark.asyncio
async def test_reference_tables_cover_transactions_and_proposals():
    tables = {t for t, _ in svc._MUSTAHIQ_REFERENCES}
    assert 'transaction.accounttransactionitem' in tables
    assert 'program.proposal' in tables
    assert 'program.mustahiqproduct' in tables


# ── Search criteria ───────────────────────────────────────────────────────────

@pytest.mark.parametrize('criteria, expected', [
    ('name', 'c.customername'),
    ('address', 'c.addressstreet'),
    ('city', 'c.addresscity'),
    ('cp_name', 'COALESCE(cc.cpname, mc.cpname)'),
    ('cp_phone', 'COALESCE(cc.cpmobilenumber, mc.cpmobilenumber)'),
])
def test_criteria_targets_single_column(criteria, expected):
    where, params = svc._build_search_where('MC', 'Abc', None, criteria)
    assert expected in where
    if criteria != 'cp_phone':
        assert ' OR ' not in where
    assert params[-1] == '%abc%'


def test_criteria_id_exact_numeric():
    where, params = svc._build_search_where('MC', ' 42 ', None, 'id')
    assert 'm.mustahiqid = $2' in where
    assert params == ['MC', 42]


def test_criteria_id_non_numeric_matches_nothing():
    where, params = svc._build_search_where('MC', '42; drop', None, 'id')
    assert 'FALSE' in where
    assert params == ['MC']


def test_criteria_all_includes_city_and_cp():
    where, _ = svc._build_search_where('MC', 'x', None, 'all')
    assert 'c.addresscity' in where and 'cc.cpname' in where


def test_personal_search_unchanged():
    where, _ = svc._build_search_where('MP', 'x', None)
    assert 'cc.' not in where and 'c.customername' in where


def test_unknown_criteria_rejected_in_service():
    with pytest.raises(ValueError):
        svc._build_search_where('MP', 'x', None, 'city')


@pytest.mark.asyncio
async def test_list_corporate_selects_city_and_cp(monkeypatch):
    seen: list[str] = []

    async def fake_fetch_one(sql, *args):
        seen.append(sql)
        return {'c': 1}

    async def fake_fetch_all(sql, *args):
        seen.append(sql)
        return [{
            'mustahiqid': 1, 'no_mustahiq': 'X', 'name': 'N', 'address': 'A', 'city': 'BDG',
            'phone_number': None, 'cp_name': 'CP', 'cp_mobile_number': '08', 'status': 'A',
        }]

    monkeypatch.setattr(svc, 'fetch_one', fake_fetch_one)
    monkeypatch.setattr(svc, 'fetch_all', fake_fetch_all)

    result = await svc.list_corporate(search='bdg', criteria='city')
    row = result.rows[0]
    assert (row.city, row.cp_name, row.cp_mobile_number) == ('BDG', 'CP', '08')
    # COUNT dan SELECT memakai JOIN cc/mc yang sama (kriteria CP valid di keduanya).
    assert all('LEFT JOIN program.customercorporate cc' in q for q in seen)


def test_router_rejects_unknown_criteria(monkeypatch):
    async def fake_ping():
        return True

    monkeypatch.setattr(mustahiq_router, 'ping', fake_ping)
    app = FastAPI()
    app.include_router(mustahiq_router.router, prefix='/api')
    resp = TestClient(app).get('/api/distribution/mustahiq/corporate?criteria=bogus&search=x')
    assert resp.status_code == 422


def test_router_forwards_criteria(monkeypatch):
    seen: dict = {}

    async def fake_ping():
        return True

    async def fake_list(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(model_dump=lambda: {'rows': [], 'pagination': {}})

    monkeypatch.setattr(mustahiq_router, 'ping', fake_ping)
    monkeypatch.setattr(mustahiq_router, 'list_corporate', fake_list)
    app = FastAPI()
    app.include_router(mustahiq_router.router, prefix='/api')
    resp = TestClient(app).get('/api/distribution/mustahiq/corporate?criteria=cp_name&search=x')
    assert resp.status_code == 200, resp.text
    assert seen['criteria'] == 'cp_name'
