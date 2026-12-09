"""Tutup Buku: rencana chunk per bulan (fungsi murni `plan_chunks`) + helper kalender."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.modules.finance.closing import service


def _cal(start: date, end: date, holidays: set[date] = frozenset()) -> list[tuple[date, bool]]:
    out = []
    d = start
    while d <= end:
        out.append((d, d not in holidays))
        d += timedelta(days=1)
    return out


CAL = _cal(date(2026, 1, 1), date(2027, 12, 31))


def test_single_day():
    assert service.plan_chunks(date(2026, 1, 1), date(2026, 1, 1), CAL) == [
        (date(2026, 1, 1), date(2026, 1, 1)),
    ]


def test_within_month():
    assert service.plan_chunks(date(2026, 1, 5), date(2026, 1, 20), CAL) == [
        (date(2026, 1, 5), date(2026, 1, 20)),
    ]


def test_cross_month():
    assert service.plan_chunks(date(2026, 1, 15), date(2026, 3, 10), CAL) == [
        (date(2026, 1, 15), date(2026, 1, 31)),
        (date(2026, 2, 1), date(2026, 2, 28)),
        (date(2026, 3, 1), date(2026, 3, 10)),
    ]


def test_holiday_start_of_month_joins_previous_chunk():
    cal = _cal(date(2026, 1, 1), date(2027, 12, 31), {date(2026, 2, 1), date(2026, 2, 2)})
    chunks = service.plan_chunks(date(2026, 1, 1), date(2026, 2, 27), cal)
    assert chunks == [
        (date(2026, 1, 1), date(2026, 2, 2)),
        (date(2026, 2, 3), date(2026, 2, 27)),
    ]
    # tanpa celah: setiap chunk berikut dimulai sehari setelah chunk sebelumnya
    for (_, prev_end), (nxt_start, _) in zip(chunks, chunks[1:]):
        assert nxt_start == prev_end + timedelta(days=1)


def test_holiday_extension_capped_at_process_date():
    cal = _cal(date(2026, 1, 1), date(2027, 12, 31), {date(2026, 2, 1), date(2026, 2, 2)})
    assert service.plan_chunks(date(2026, 1, 10), date(2026, 2, 1), cal) == [
        (date(2026, 1, 10), date(2026, 2, 1)),
    ]


def test_cross_year():
    cal = _cal(date(2026, 1, 1), date(2027, 12, 31), {date(2026, 12, 25), date(2027, 1, 1)})
    chunks = service.plan_chunks(date(2026, 11, 20), date(2027, 1, 15), cal)
    assert chunks == [
        (date(2026, 11, 20), date(2026, 11, 30)),
        (date(2026, 12, 1), date(2027, 1, 1)),
        (date(2027, 1, 2), date(2027, 1, 15)),
    ]


def test_full_year_twelve_chunks():
    chunks = service.plan_chunks(date(2026, 1, 1), date(2026, 12, 31), CAL)
    assert len(chunks) == 12
    assert chunks[-1] == (date(2026, 12, 1), date(2026, 12, 31))


def test_no_next_workday_raises():
    cal = _cal(date(2026, 1, 1), date(2026, 12, 31))
    with pytest.raises(ValueError, match='Buat tahun akuntansi 2027'):
        service.plan_chunks(date(2026, 12, 1), date(2026, 12, 31), cal)


def test_no_next_workday_when_rest_of_calendar_is_holiday():
    cal = _cal(date(2026, 1, 1), date(2026, 1, 10), {date(2026, 1, 9), date(2026, 1, 10)})
    with pytest.raises(ValueError, match='Tidak ada hari kerja berikutnya'):
        service.plan_chunks(date(2026, 1, 1), date(2026, 1, 8), cal)


def test_process_before_active_raises():
    with pytest.raises(ValueError):
        service.plan_chunks(date(2026, 1, 5), date(2026, 1, 4), CAL)


def test_next_workday_after_skips_holidays():
    cal = _cal(date(2026, 12, 20), date(2026, 12, 31), {date(2026, 12, 25), date(2026, 12, 26)})
    assert service.next_workday_after(cal, date(2026, 12, 24)) == date(2026, 12, 27)
    assert service.next_workday_after(cal, date(2026, 12, 31)) is None


def test_last_closed_date_is_active_minus_one():
    assert service.last_closed_date(date(2026, 1, 1)) == date(2025, 12, 31)
