"""Periode Akuntansi — tahun → bulan → hari dari transaction.accounting{year,periode,day}.

Baca: overview/periods/days + `get_next_year()`. Tulis (maker-checker) ada di `authorization.py`;
modul ini hanya memuat helper murni kalender (`build_calendar`) dan pembacaan parameter periode.

Legacy: menu Parameter → Periode Akuntansi (dialog master/AccountingYear_query, AccountingPeriode,
AccountingDay). Status: O = Buka, A = Aktif, C = Tutup. Tabel `accounting.*` usang (berhenti 2013)
— selalu pakai schema `transaction`.
"""

from __future__ import annotations

import calendar
from datetime import date

from app.shared.db import fetch_all, fetch_one

MONTH_NAMES_ID = (
    'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
    'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember',
)
DEFAULT_END_OF_MONTH = 31
DEFAULT_END_OF_YEAR = 12


def _status(v: object) -> str:
    return str(v or '').strip().upper()


async def get_active_day() -> dict | None:
    """Tanggal akuntansi aktif (accountingday.periode_status = 'A'). Legacy: 'Periode Aktif'."""
    row = await fetch_one(
        """
        SELECT to_char(datevalue, 'YYYY-MM-DD') AS active_date,
               fl_accountingyear                AS year,
               fl_accountingperiode             AS period,
               periode_code                     AS day
        FROM transaction.accountingday
        WHERE periode_status = 'A'
        ORDER BY datevalue DESC
        LIMIT 1
        """
    )
    if row is None:
        return None
    return {
        'active_date': row['active_date'],
        'year': str(row['year']).strip(),
        'period': row['period'],
        'day': row['day'],
    }


async def list_years() -> list[dict]:
    rows = await fetch_all(
        """
        SELECT y.periode_code       AS year,
               y.description        AS description,
               y.periode_status     AS status,
               y.fl_current_periode AS current_period,
               COUNT(p.periode_code)                                    AS period_count,
               COUNT(p.periode_code) FILTER (WHERE p.periode_status = 'C') AS closed_count
        FROM transaction.accountingyear y
        LEFT JOIN transaction.accountingperiode p ON p.fl_accountingyear = y.periode_code
        GROUP BY y.periode_code, y.description, y.periode_status, y.fl_current_periode
        ORDER BY y.periode_code DESC
        """
    )
    return [
        {
            'year': str(r['year']).strip(),
            'description': (r['description'] or '').strip(),
            'status': _status(r['status']),
            'current_period': r['current_period'],
            'period_count': int(r['period_count'] or 0),
            'closed_count': int(r['closed_count'] or 0),
        }
        for r in rows
    ]


async def get_overview() -> dict:
    return {'active': await get_active_day(), 'years': await list_years()}


async def list_periods(year: str) -> list[dict] | None:
    """Bulan-bulan dalam satu tahun + ringkasan hari. None bila tahun tidak ada."""
    exists = await fetch_one(
        'SELECT 1 AS x FROM transaction.accountingyear WHERE periode_code = $1', year
    )
    if exists is None:
        return None
    rows = await fetch_all(
        """
        SELECT p.periode_code        AS period,
               p.description         AS description,
               p.periode_status      AS status,
               p.is_lastyearperiode  AS is_last_period,
               COUNT(d.periode_code)                                          AS day_count,
               COUNT(d.periode_code) FILTER (WHERE d.isworkday = 'T')           AS workday_count,
               COUNT(d.periode_code) FILTER (WHERE d.periode_status = 'C')      AS closed_day_count,
               to_char(MIN(d.datevalue), 'YYYY-MM-DD') AS start_date,
               to_char(MAX(d.datevalue), 'YYYY-MM-DD') AS end_date
        FROM transaction.accountingperiode p
        LEFT JOIN transaction.accountingday d
               ON d.fl_accountingyear = p.fl_accountingyear
              AND d.fl_accountingperiode = p.periode_code
        WHERE p.fl_accountingyear = $1
        GROUP BY p.periode_code, p.description, p.periode_status, p.is_lastyearperiode
        ORDER BY p.periode_code
        """,
        year,
    )
    return [
        {
            'period': r['period'],
            'description': (r['description'] or '').strip(),
            'status': _status(r['status']),
            'is_last_period': _status(r['is_last_period']) == 'T',
            'day_count': int(r['day_count'] or 0),
            'workday_count': int(r['workday_count'] or 0),
            'closed_day_count': int(r['closed_day_count'] or 0),
            'start_date': r['start_date'],
            'end_date': r['end_date'],
        }
        for r in rows
    ]


async def list_days(year: str, period: int) -> list[dict]:
    rows = await fetch_all(
        """
        SELECT periode_code                       AS day,
               to_char(datevalue, 'YYYY-MM-DD')   AS date,
               description,
               periode_status                     AS status,
               isworkday                          AS is_workday,
               islastperiod                       AS is_last_day
        FROM transaction.accountingday
        WHERE fl_accountingyear = $1 AND fl_accountingperiode = $2
        ORDER BY periode_code
        """,
        year,
        period,
    )
    return [
        {
            'day': r['day'],
            'date': r['date'],
            'description': (r['description'] or '').strip(),
            'status': _status(r['status']),
            'is_workday': _status(r['is_workday']) == 'T',
            'is_last_day': _status(r['is_last_day']) == 'T',
        }
        for r in rows
    ]


# ── Tahap 2: helper kalender & parameter ─────────────────────────────────────

async def read_period_params(conn=None) -> tuple[int, int]:
    """(EndOfMonth, EndOfYear) dari transaction.parameter; fallback 31/12. Validasi Y7."""
    rows = await fetch_all(
        "SELECT parametercode, parametervalue FROM transaction.parameter "
        "WHERE parametercode IN ('EndOfMonth', 'EndOfYear')",
        conn=conn,
    )
    values = {str(r['parametercode']).strip(): r['parametervalue'] for r in rows}
    eom_raw = values.get('EndOfMonth')
    eoy_raw = values.get('EndOfYear')
    eom = DEFAULT_END_OF_MONTH if eom_raw is None else int(eom_raw)
    eoy = DEFAULT_END_OF_YEAR if eoy_raw is None else int(eoy_raw)
    if not 28 <= eom <= 31 or not 1 <= eoy <= 12:
        raise ValueError('Parameter periode tidak valid (EndOfMonth 28-31, EndOfYear 1-12)')
    return eom, eoy


async def get_max_year(conn=None) -> int | None:
    row = await fetch_one(
        'SELECT MAX(CAST(periode_code AS INTEGER)) AS max_year FROM transaction.accountingyear',
        conn=conn,
    )
    return int(row['max_year']) if row and row['max_year'] is not None else None


def build_calendar(year: int, eom: int, eoy: int, holidays: set[date] | frozenset[date] = frozenset()) -> dict:
    """Kalender setahun (murni, tanpa DB): 1 tahun, 12 bulan, 365/366 hari. Parity legacy AfterApplyNewRow."""
    year_row = {
        'periode_code': str(year),
        'periode_status': 'O',
        'pcode_accper_start': 1,
        'pcode_accper_end': eoy,
        'fl_accountingyear_start': str(year),
    }
    periods: list[dict] = []
    days: list[dict] = []
    for m in range(1, 13):
        periods.append({
            'fl_accountingyear': str(year),
            'periode_code': m,
            'description': f'{MONTH_NAMES_ID[m - 1]} {year}',
            'periode_status': 'O',
            'is_lastyearperiode': 'T' if m == eoy else 'F',
            'pcode_accday_start': 1,
            'pcode_accday_end': eom,
            'fl_accountingperiode_start': m,
            'fl_accountingyear_start': str(year),
        })
        month_days = calendar.monthrange(year, m)[1]
        last_day = min(eom, month_days)
        for d in range(1, month_days + 1):
            current = date(year, m, d)
            is_holiday = current in holidays
            days.append({
                'fl_accountingyear': str(year),
                'fl_accountingperiode': m,
                'periode_code': d,
                'date': current,
                'description': f'{d} {MONTH_NAMES_ID[m - 1]} {year}',
                'periode_status': 'C' if is_holiday else 'O',
                'isworkday': 'F' if is_holiday else 'T',
                'islastperiod': 'T' if d == last_day else 'F',
            })
    return {'year': year_row, 'periods': periods, 'days': days}


async def get_next_year() -> dict | None:
    """Prefill dialog Buat Tahun. None bila belum ada tahun akuntansi sama sekali."""
    max_year = await get_max_year()
    if max_year is None:
        return None
    eom, eoy = await read_period_params()
    year = max_year + 1
    budget = await fetch_one(
        'SELECT 1 AS x FROM transaction.budgetperiod WHERE periodvalue = $1 AND parentperiodid IS NULL',
        year,
    )
    pending = await fetch_one(
        'SELECT id FROM otorisasi.submission '
        "WHERE entity_type = 'accounting_year_create' AND status IN ('PENDING', 'PROCESSING') "
        'ORDER BY id DESC LIMIT 1'
    )
    return {
        'year': year,
        'max_year': max_year,
        'end_of_month': eom,
        'end_of_year': eoy,
        'day_count': 366 if calendar.isleap(year) else 365,
        'budget_period_exists': budget is not None,
        'pending_submission_id': pending['id'] if pending else None,
    }
