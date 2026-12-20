"""Preflight konfigurasi HC-ZIS tanpa Postgres."""
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from app.modules.finance.upload.hc_zis import commit, service
from app.modules.finance.upload.hc_zis.schema import HCZisSubmitRequest


class FakeConn:
    def __init__(self):
        self.params = {'BANKINFAQ': 'BANK0003'}
        self.cash = {'BANK0003': {'accountno': 'CASH-1', 'cashcode': 'KM', 'productid': 95}}
        self.collections = {(95, '001'): 'COLL-1'}
        self.calls = []

    async def fetch(self, sql, *args):
        self.calls.append((sql, args))
        assert 'parameterglobal' in sql
        return [
            {'kode_parameter': key, 'nilai_parameter_string': self.params[key]}
            for key in args[0] if key in self.params
        ]

    async def fetchrow(self, sql, *args):
        self.calls.append((sql, args))
        if 'FROM transaction.cashaccount' in sql:
            assert 'ORDER BY' in sql
            return self.cash.get(args[0])
        if 'FROM transaction.productaccount' in sql:
            assert "fa.currencycode = 'IDR'" in sql
            assert "fa.financialaccounttype = 'P'" in sql
            assert "COALESCE(fa.status, 'A') = 'A'" in sql
            return {'accountno': self.collections[args]} if args in self.collections else None
        raise AssertionError(sql)

    async def fetchval(self, sql, *args):
        self.calls.append((sql, args))
        raise AssertionError(sql)

    async def execute(self, sql, *args):
        self.calls.append((sql, args))
        raise AssertionError(sql)

    @asynccontextmanager
    async def transaction(self):
        yield

    @asynccontextmanager
    async def acquire(self):
        yield self


@pytest.fixture
def conn(monkeypatch):
    conn = FakeConn()
    monkeypatch.setattr(commit, 'account_info', AsyncMock(return_value={
        'branch_code': '001', 'account_name': 'Rekening', 'currency_code': 'IDR',
    }))
    monkeypatch.setattr(commit, 'gl_for_cash_account', AsyncMock(return_value='110101'))
    monkeypatch.setattr(commit, 'gl_for_collection', AsyncMock(return_value='410101'))
    return conn


@pytest.mark.asyncio
@pytest.mark.parametrize('missing, message', [
    ('param', 'BANKINFAQ'),
    ('cash', 'cashaccount'),
    ('product', 'productid'),
    ('collection', 'rekening produk 95 di cabang 001'),
])
async def test_missing_config(conn, missing, message):
    if missing == 'param':
        conn.params['BANKINFAQ'] = ' '
    elif missing == 'cash':
        conn.cash.clear()
    elif missing == 'product':
        conn.cash['BANK0003']['productid'] = None
    else:
        conn.collections.clear()
    with pytest.raises(ValueError, match=message):
        await commit.resolve_fund_configs(conn, [{'infaq_amount': 100}])


@pytest.mark.asyncio
async def test_collects_all_missing_funds(conn):
    conn.collections.clear()
    conn.params['BANKQURBAN'] = 'BANK0099'
    with pytest.raises(ValueError) as exc:
        await commit.resolve_fund_configs(conn, [
            {'infaq_amount': 100}, {'taqurma_amount': 200}, {'zakat_amount': 50},
        ])
    for message in ('BANKINFAQ=BANK0003', 'rekening produk 95 di cabang 001',
                    'BANKQURBAN=BANK0099', 'cashaccount', 'BANKZAKAT'):
        assert message in str(exc.value)


@pytest.mark.asyncio
async def test_unused_funds_not_validated(conn):
    assert await commit.resolve_fund_configs(conn, [{'wakaf_amount': 100}]) == {}
    assert conn.calls == []


@pytest.mark.asyncio
async def test_missing_gl_reported_with_bank_context(conn, monkeypatch):
    from app.shared.accounting import PostingConfigError

    monkeypatch.setattr(commit, 'gl_for_collection', AsyncMock(
        side_effect=PostingConfigError('GL interface PHP_INFAQ belum diset'),
    ))
    with pytest.raises(ValueError, match='BANKINFAQ=BANK0003 GL interface PHP_INFAQ'):
        await commit.resolve_fund_configs(conn, [{'infaq_amount': 100}])


@pytest.mark.asyncio
async def test_resolves_collection_using_bank_branch(conn, monkeypatch):
    # Batch cabang 002, rekening bank cabang 001.
    conn.collections[(95, '002')] = 'WRONG-COLL'
    monkeypatch.setattr(commit, 'get_pool', lambda: conn)
    check_period = AsyncMock(side_effect=RuntimeError('stop before header'))
    monkeypatch.setattr(commit, 'assert_posting_date_open', check_period)

    configs = await commit.resolve_fund_configs(conn, [{'infaq_amount': 100}])
    assert configs['amountinfaq']['collection_accountno'] == 'COLL-1'
    assert configs['amountinfaq']['product_id'] == 95
    assert configs['amountinfaq']['fund_entity'] == 2
    assert conn.calls[0][1] == (['BANKINFAQ'],)
    conn.calls.clear()
    with pytest.raises(RuntimeError, match='stop before header'):
        await commit.create_from_payload({
            'tanggal_transaksi': '2026-12-01',
            'items': [{'infaq_amount': 100}],
        }, 'MAKER', '002')
    assert any(args == (95, '001') for _, args in conn.calls)
    assert not any(args == (95, '002') for _, args in conn.calls)


@pytest.mark.asyncio
async def test_invalid_config_prevents_batch_inserts(conn, monkeypatch):
    conn.collections.clear()
    monkeypatch.setattr(commit, 'get_pool', lambda: conn)
    check_period = AsyncMock()
    monkeypatch.setattr(commit, 'assert_posting_date_open', check_period)
    with pytest.raises(ValueError, match='BANKINFAQ'):
        await commit.create_from_payload({
            'tanggal_transaksi': '2026-12-01',
            'items': [{'infaq_amount': 100}],
        }, 'MAKER', '002')
    check_period.assert_not_awaited()
    assert not any('INSERT INTO' in sql for sql, _ in conn.calls)


@pytest.mark.asyncio
async def test_invalid_config_prevents_submit(conn, monkeypatch):
    from app.modules.finance.monitoring.authorization import service as authorization

    conn.cash.clear()
    monkeypatch.setattr(service, 'get_pool', lambda: conn)
    monkeypatch.setattr(service, '_is_duplicate_period', AsyncMock(return_value=False))
    submit = AsyncMock()
    monkeypatch.setattr(authorization, 'save_and_submit', submit)
    req = HCZisSubmitRequest(
        batch_period_desc='2026-12', tanggal_transaksi='2026-12-01',
        namafile='test.xlsx', totals={},
        items=[{'data_no': 1, 'business_area_code': 'A', 'employee_number': '1',
                'employee_name': 'Budi', 'infaq_amount': 100}],
    )
    with pytest.raises(ValueError, match='BANKINFAQ'):
        await service.submit_upload(req, 'MAKER', '002')
    submit.assert_not_awaited()
