"""Periode Akuntansi (read-only) — tahun → bulan → hari dari transaction.accounting{year,periode,day}.

Legacy: menu Parameter → Periode Akuntansi (dialog master/AccountingYear_query, AccountingPeriode,
AccountingDay). Status: O = Buka, A = Aktif, C = Tutup. Tabel `accounting.*` usang (berhenti 2013)
— selalu pakai schema `transaction`.
"""

from __future__ import annotations

from app.shared.db import fetch_all, fetch_one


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
