"""Periode Akuntansi (read-only) — normalisasi status & bentuk data service."""

from __future__ import annotations

import asyncio

from app.modules.finance.master.accounting_period import service


def _run(coro):
    return asyncio.run(coro)


def test_overview_normalizes_status_and_trims(monkeypatch):
    async def fake_one(query, *args):
        assert "periode_status = 'A'" in query
        return {'active_date': '2026-01-01', 'year': '2026', 'period': 1, 'day': 1}

    async def fake_all(query, *args):
        return [
            {'year': '2026', 'description': None, 'status': 'a', 'current_period': None,
             'period_count': 12, 'closed_count': 0},
            {'year': '2025', 'description': ' Tahun 2025 ', 'status': 'C ', 'current_period': 12,
             'period_count': 12, 'closed_count': 12},
        ]

    monkeypatch.setattr(service, 'fetch_one', fake_one)
    monkeypatch.setattr(service, 'fetch_all', fake_all)
    data = _run(service.get_overview())
    assert data['active'] == {'active_date': '2026-01-01', 'year': '2026', 'period': 1, 'day': 1}
    assert [y['status'] for y in data['years']] == ['A', 'C']
    assert data['years'][1]['description'] == 'Tahun 2025'
    assert data['years'][0]['description'] == ''


def test_no_active_day_returns_none(monkeypatch):
    async def fake_one(query, *args):
        return None

    monkeypatch.setattr(service, 'fetch_one', fake_one)
    assert _run(service.get_active_day()) is None


def test_list_periods_unknown_year_returns_none(monkeypatch):
    async def fake_one(query, *args):
        return None

    async def fake_all(query, *args):  # pragma: no cover - tidak boleh dipanggil
        raise AssertionError('tidak boleh query bulan untuk tahun yang tidak ada')

    monkeypatch.setattr(service, 'fetch_one', fake_one)
    monkeypatch.setattr(service, 'fetch_all', fake_all)
    assert _run(service.list_periods('1999')) is None


def test_list_days_flags(monkeypatch):
    async def fake_all(query, *args):
        assert args == ('2026', 1)
        return [{'day': 3, 'date': '2026-01-03', 'description': '3 Januari 2026', 'status': 'C',
                 'is_workday': 'F', 'is_last_day': None}]

    monkeypatch.setattr(service, 'fetch_all', fake_all)
    (d,) = _run(service.list_days('2026', 1))
    assert d['is_workday'] is False and d['is_last_day'] is False and d['status'] == 'C'
