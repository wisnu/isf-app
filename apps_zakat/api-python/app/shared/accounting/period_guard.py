"""Cek periode akuntansi sebelum posting — setara legacy `PeriodHelper.CheckDatePermit`
(`script_modules/accounting_period.py:35-46`, dipanggil `transaction_handler.internalCreateBatch`).

Dipanggil di dalam transaksi posting yang sama, SEBELUM INSERT/DELETE/UPDATE jurnal.
Tidak digating `ACCOUNTING_CLOSE_ENABLED`; saklar darurat terpisah
`ACCOUNTING_PERIOD_CHECK_ENABLED` (default true).
"""
from __future__ import annotations

from datetime import date, datetime, time
from typing import Any

from app.shared.accounting.close_lock import acquire_posting_lock
from app.shared.config import settings

_OPEN_STATUSES = ('A', 'O')


class PeriodClosedError(ValueError):
    """Tanggal posting tidak ada di kalender akuntansi / sudah ditutup."""


def fmt_dmy(d: date) -> str:
    return d.strftime('%d-%m-%Y')


def to_posting_date(value: Any) -> date:
    """Normalisasi nilai tanggal (date/datetime/str ISO) ke `date` murni."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value.strip():
        return date.fromisoformat(value.strip()[:10])
    raise PeriodClosedError('Tanggal posting tidak valid / kosong')


def posting_datetime(d: date) -> datetime:
    """Tanggal murni 00:00 untuk kolom timestamp jurnal (`journal_date` dsb.)."""
    return datetime.combine(to_posting_date(d), time())


def _not_available_msg(d: date) -> str:
    return (
        f'Tanggal posting {fmt_dmy(d)} tidak tersedia pada periode akuntansi. '
        'Silakan tambahkan pada data periode akuntansi.'
    )


def _closed_msg(d: date) -> str:
    return (
        f'Tanggal posting {fmt_dmy(d)} sudah ditutup (tutup buku/hari libur), '
        'tidak bisa melakukan transaksi.'
    )


async def assert_posting_date_open(conn: Any, tx_date: date) -> dict:
    """Tolak posting bila `tx_date` tidak ada di kalender, statusnya ∉ {A,O}, atau < hari aktif.

    Mengambil advisory lock shared (`acquire_posting_lock`) lebih dulu.
    Mengembalikan `{fl_accountingyear, fl_accountingperiode, periode_code}` tanggal itu untuk
    mengisi kolom periode `transaction.journal`.
    """
    if isinstance(tx_date, datetime) or not isinstance(tx_date, date):
        raise TypeError('tx_date wajib date murni (normalisasi dengan to_posting_date)')

    await acquire_posting_lock(conn)
    row = await conn.fetchrow(
        """
        SELECT periode_status, isworkday, periode_code, fl_accountingperiode, fl_accountingyear
        FROM transaction.accountingday
        WHERE datevalue = $1
        ORDER BY fl_accountingyear, fl_accountingperiode, periode_code
        LIMIT 1
        """,
        posting_datetime(tx_date),
    )
    info = {
        'fl_accountingyear': (row['fl_accountingyear'] if row else None),
        'fl_accountingperiode': (row['fl_accountingperiode'] if row else None),
        'periode_code': (row['periode_code'] if row else None),
    }
    if not settings.accounting_period_check_enabled:
        return info

    if not row:
        raise PeriodClosedError(_not_available_msg(tx_date))
    status = str(row['periode_status'] or '').strip().upper()
    if status not in _OPEN_STATUSES:
        raise PeriodClosedError(_closed_msg(tx_date))

    # Pertahanan berlapis: hari < hari aktif selalu tertutup walau status data tidak konsisten.
    active = await conn.fetchval(
        """
        SELECT CAST(datevalue AS DATE)
        FROM transaction.accountingday
        WHERE periode_status = 'A'
        ORDER BY datevalue
        LIMIT 1
        """
    )
    if isinstance(active, datetime):
        active = active.date()
    if isinstance(active, date) and tx_date < active:
        raise PeriodClosedError(_closed_msg(tx_date))
    return info
