"""Guard periode akuntansi (setara legacy CheckDatePermit) — Tutup Buku P1."""
from __future__ import annotations

from datetime import date, datetime

import pytest

from app.shared.accounting import close_lock, period_guard
from app.shared.accounting.period_guard import (
    PeriodClosedError, assert_posting_date_open, posting_datetime, to_posting_date,
)
from tests.accounting_fakes import FakeLedgerConn

ACTIVE = date(2026, 6, 10)


def _conn(**cal) -> FakeLedgerConn:
    return FakeLedgerConn(active=ACTIVE, calendar=cal.get('calendar'))


@pytest.mark.asyncio
async def test_date_not_in_calendar_rejected():
    conn = _conn()
    with pytest.raises(PeriodClosedError, match='tidak tersedia pada periode akuntansi'):
        await assert_posting_date_open(conn, date(2030, 1, 2))


@pytest.mark.asyncio
async def test_closed_past_day_rejected():
    conn = _conn()
    with pytest.raises(PeriodClosedError, match=r'09-06-2026 sudah ditutup'):
        await assert_posting_date_open(conn, date(2026, 6, 9))


@pytest.mark.asyncio
async def test_closed_holiday_after_active_rejected():
    holiday = date(2026, 6, 14)
    conn = _conn(calendar={holiday: 'C'})
    with pytest.raises(PeriodClosedError, match='sudah ditutup'):
        await assert_posting_date_open(conn, holiday)


@pytest.mark.asyncio
async def test_active_day_ok_returns_period():
    conn = _conn()
    info = await assert_posting_date_open(conn, ACTIVE)
    assert info == {'fl_accountingyear': '2026', 'fl_accountingperiode': 6, 'periode_code': 10}


@pytest.mark.asyncio
async def test_open_future_day_ok_backdate_period_from_tx_date():
    conn = _conn()
    info = await assert_posting_date_open(conn, date(2026, 7, 3))
    assert info['fl_accountingperiode'] == 7 and info['periode_code'] == 3


@pytest.mark.asyncio
async def test_open_status_before_active_day_still_rejected():
    """Status data 'O' tapi < hari aktif (data tidak konsisten) → tetap ditolak."""
    d = date(2026, 6, 1)
    conn = _conn(calendar={d: 'O'})
    with pytest.raises(PeriodClosedError, match='sudah ditutup'):
        await assert_posting_date_open(conn, d)


@pytest.mark.asyncio
async def test_shared_lock_acquired_first():
    conn = _conn()
    await assert_posting_date_open(conn, ACTIVE)
    first = conn.calls[0]
    assert first[0] == 'execute'
    assert 'pg_advisory_xact_lock_shared(hashtext($1))' in first[1]
    assert first[2] == (close_lock.CLOSE_LOCK_NAME,)


@pytest.mark.asyncio
async def test_query_binds_midnight_timestamp():
    conn = _conn()
    await assert_posting_date_open(conn, ACTIVE)
    q = [c for c in conn.calls if 'FROM transaction.accountingday' in c[1]][0]
    assert q[2] == (datetime(2026, 6, 10, 0, 0),)


@pytest.mark.asyncio
async def test_datetime_argument_rejected():
    with pytest.raises(TypeError):
        await assert_posting_date_open(_conn(), datetime(2026, 6, 10, 8, 0))


@pytest.mark.asyncio
async def test_emergency_switch_skips_check(monkeypatch):
    monkeypatch.setattr(period_guard.settings, 'accounting_period_check_enabled', False)
    conn = _conn()
    info = await assert_posting_date_open(conn, date(2026, 6, 1))
    assert info['fl_accountingperiode'] == 6
    # lock tetap diambil
    assert 'pg_advisory_xact_lock_shared' in conn.calls[0][1]


@pytest.mark.asyncio
async def test_close_lock_exclusive():
    conn = _conn()
    await close_lock.acquire_close_lock(conn)
    assert conn.calls[0][1] == 'SELECT pg_advisory_xact_lock(hashtext($1))'
    assert close_lock.CLOSE_LOCK_NAME == 'isf:accounting_close'


def test_period_closed_error_is_value_error():
    assert issubclass(PeriodClosedError, ValueError)


def test_to_posting_date_variants():
    assert to_posting_date('2026-06-10') == date(2026, 6, 10)
    assert to_posting_date('2026-06-10T08:00:00') == date(2026, 6, 10)
    assert to_posting_date(datetime(2026, 6, 10, 23, 59)) == date(2026, 6, 10)
    assert posting_datetime(date(2026, 6, 10)) == datetime(2026, 6, 10)
    with pytest.raises(PeriodClosedError):
        to_posting_date('')
    with pytest.raises(PeriodClosedError):
        to_posting_date(None)
