"""service.py Periode Akuntansi tahap 2: read_period_params & get_next_year (DB di-mock)."""

from __future__ import annotations

import pytest

from app.modules.finance.master.accounting_period import service


# Fungsi sync (build_calendar, kanonisasi) tetap jalan; marker hanya dipakai test async.


def _patch(monkeypatch, *, params, max_year=2028, budget=None, pending=None):
    async def fetch_all(sql, *args, conn=None):
        return params

    async def fetch_one(sql, *args, conn=None):
        if 'MAX(CAST(periode_code' in sql:
            return {'max_year': max_year}
        if 'budgetperiod' in sql:
            return budget
        if 'otorisasi.submission' in sql:
            return pending
        raise AssertionError(sql)

    monkeypatch.setattr(service, 'fetch_all', fetch_all)
    monkeypatch.setattr(service, 'fetch_one', fetch_one)


@pytest.mark.asyncio
async def test_read_period_params_fallback_and_values(monkeypatch):
    _patch(monkeypatch, params=[])
    assert await service.read_period_params() == (31, 12)
    _patch(monkeypatch, params=[{'parametercode': 'EndOfMonth', 'parametervalue': 30.0},
                                {'parametercode': 'EndOfYear', 'parametervalue': 6.0}])
    assert await service.read_period_params() == (30, 6)


@pytest.mark.asyncio
async def test_read_period_params_invalid(monkeypatch):
    _patch(monkeypatch, params=[{'parametercode': 'EndOfYear', 'parametervalue': 13.0}])
    with pytest.raises(ValueError):
        await service.read_period_params()


@pytest.mark.asyncio
async def test_get_next_year(monkeypatch):
    _patch(monkeypatch, params=[], pending={'id': 41})
    data = await service.get_next_year()
    assert data == {
        'year': 2029, 'max_year': 2028, 'end_of_month': 31, 'end_of_year': 12, 'day_count': 365,
        'budget_period_exists': False, 'pending_submission_id': 41,
    }
    _patch(monkeypatch, params=[], max_year=2027, budget={'x': 1})
    data = await service.get_next_year()
    assert data['year'] == 2028 and data['day_count'] == 366 and data['budget_period_exists'] is True
    assert data['pending_submission_id'] is None


@pytest.mark.asyncio
async def test_get_next_year_empty_table(monkeypatch):
    _patch(monkeypatch, params=[], max_year=None)
    assert await service.get_next_year() is None
