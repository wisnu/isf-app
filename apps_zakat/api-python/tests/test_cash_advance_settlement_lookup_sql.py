"""Lookup LPJ Uang Muka: filter cabang wajib, GL non-6xxx, tanpa `::`, parameterized."""
from __future__ import annotations

import asyncio
import inspect
import re

import pytest

from app.modules.finance.transaction.cash_advance_settlement import service


@pytest.fixture
def captured(monkeypatch):
    calls: list[tuple[str, tuple]] = []

    async def fake_fetch_all(sql, *args, conn=None):
        calls.append((sql, args))
        return []

    async def fake_fetch_one(sql, *args, conn=None):
        calls.append((sql, args))
        return {'fundcategory': 'T', 'productid': 7}

    monkeypatch.setattr(service, 'fetch_all', fake_fetch_all)
    monkeypatch.setattr(service, 'fetch_one', fake_fetch_one)
    return calls


def test_no_double_colon_casts_in_service_sql():
    assert '::' not in inspect.getsource(service)


@pytest.mark.parametrize('fn,args', [
    (service.lookup_open_cash_advance, ('E1', '')),
    (service.lookup_cash_account, ('', '')),
    (service.lookup_fund_product_account, ('', 'KAS')),
    (service.lookup_dist_product, ('', '')),
])
def test_branch_is_mandatory(captured, fn, args):
    with pytest.raises(ValueError, match='Cabang wajib diisi'):
        asyncio.run(fn(*args))
    assert captured == []


def test_open_cash_advance_filters(captured):
    asyncio.run(service.lookup_open_cash_advance('E1', '001'))
    sql, args = captured[0]
    assert 't.branchcode = $2' in sql and "t.authstatus = 'T'" in sql
    assert 'returntransactionitemid IS NULL' in sql
    assert 'otorisasi.submission' in sql and "'uang_muka_pengembalian'" in sql
    assert args[:2] == ('E1', '001') and args[2] == ['PENDING', 'PROCESSING']


def test_cash_account_filters_and_shape(captured):
    asyncio.run(service.lookup_cash_account('001', 'kas'))
    sql, args = captured[0]
    for frag in ("fa.status = 'A'", 'fa.branchcode = $1', "fa.currencycode = 'IDR'", 'LIMIT 100',
                 'is_amil_account', 'fund_account_no', 'fund_category'):
        assert frag in sql
    assert args == ('001', 'kas')                         # search sebagai param, bukan interpolasi
    assert 'kas' not in sql


def test_search_is_parameterized_and_has_no_like_wildcards(captured):
    evil = "x'; DROP TABLE transaction.account; --"
    asyncio.run(service.lookup_gl_account(evil))
    sql, args = captured[0]
    assert evil not in sql and args == (evil,)
    assert 'LIKE' not in sql.replace("NOT LIKE '6%'", '')


def test_gl_account_excludes_6xxx_and_requires_detail(captured):
    asyncio.run(service.lookup_gl_account(''))
    sql, args = captured[0]
    assert "is_detail = 'T'" in sql and "NOT LIKE '6%'" in sql and 'LIMIT 100' in sql
    assert args == ()


def test_dist_product_matches_legacy_vproduct(captured):
    asyncio.run(service.lookup_dist_product('001', ''))
    sql, _ = captured[0]
    assert "p.status = 'A'" in sql and 'fa.branchcode = $1' in sql
    assert "((fa.currencycode = 'IDR' AND p.producttype = 'G') OR p.producttype = 'J')" in sql


def test_dist_product_suggested_fund_entity(monkeypatch):
    async def fake(sql, *a, conn=None):
        return [{'fund_category': c} for c in ('Z', 'T', 'I', 'W', 'A', 'N', None)]
    monkeypatch.setattr(service, 'fetch_all', fake)
    rows = asyncio.run(service.lookup_dist_product('001', ''))
    assert [r['suggested_fund_entity'] for r in rows] == [1, 2, 2, 3, 4, 5, None]


def test_fund_product_account_category_derived_server_side(captured):
    asyncio.run(service.lookup_fund_product_account('001', 'KAS.001'))
    sql, args = captured[1]
    assert "p.producttype IN ('C', 'Z')" in sql and "p.status = 'A'" in sql
    assert 'pa.productid = $3' in sql
    assert args == ('001', 'I', 7)                           # T ≡ I, diturunkan dari kas


def test_fund_product_account_unknown_or_foreign_cash_returns_empty(monkeypatch):
    async def none(sql, *a, conn=None):
        return None
    monkeypatch.setattr(service, 'fetch_one', none)
    assert asyncio.run(service.lookup_fund_product_account('001', 'OTHER-BRANCH-KAS')) == []


def test_all_sql_literals_use_placeholders_not_fstring_user_input():
    src = inspect.getsource(service)
    # f-string SQL hanya boleh menyisipkan konstanta/fragmen internal
    allowed = {'lock', 'search_sql', 'ENTITY_TYPE', 'idx', 'where', 'idx + 1', 'branch_filter'}
    for m in re.finditer(r'f"""[^"]*?"""', src, re.S):
        for expr in re.findall(r'\{([^}]+)\}', m.group(0)):
            assert expr.strip() in allowed, expr


def test_cash_fund_category_comes_from_cash_product(captured):
    """Parity GAP-1: legacy `LCashAccount.FundCategory` = `P.FundCategory` (produk kas);
    cashaccount.fundcategory hampir selalu NULL, jadi kategori produk didahulukan."""
    asyncio.run(service.lookup_cash_account('001', ''))
    sql, _ = captured[0]
    assert 'LEFT JOIN transaction.product cp ON cp.productid = ca.productid' in sql
    assert "COALESCE(NULLIF(TRIM(cp.fundcategory), ''), NULLIF(TRIM(ca.fundcategory), '')) AS fund_category" in sql

    captured.clear()
    asyncio.run(service.lookup_fund_product_account('001', 'KAS'))
    cash_sql = captured[0][0]
    assert 'LEFT JOIN transaction.product cp ON cp.productid = ca.productid' in cash_sql
    assert 'AS fundcategory' in cash_sql


def test_validate_cash_query_uses_product_category():
    src = inspect.getsource(service._validate)
    assert 'LEFT JOIN transaction.product cp ON cp.productid = ca.productid' in src
