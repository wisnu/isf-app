"""Tutup Buku & BackDate — baca status, rencana chunk, riwayat run (read-only).

Tulis (maker-checker) ada di `authorization.py`; precheck di `precheck.py`.
Legacy: menu Transaksi → Tutup Buku (`TR0037`), `scripts/Tools/L_CloseDay.py`, `L_BackDate.py`,
`script_modules/ClassHelper.py:216-220` (GetLastCloseDate = hari aktif − 1).
"""

from __future__ import annotations

import calendar as _calendar
from datetime import date, datetime, timedelta
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from app.shared.config import settings
from app.shared.db import fetch_all, fetch_one

ENTITY_CLOSE = 'accounting_close_day'
ENTITY_BACKDATE = 'accounting_backdate'
CLOSING_ENTITIES = (ENTITY_BACKDATE, ENTITY_CLOSE)
HOLD_STATUSES = ('PENDING', 'PROCESSING')

# Semua query tutup buku berat → timeout eksplisit (pool default command_timeout=15 dtk).
HEAVY_TIMEOUT = 600

RUN_TABLE = 'transaction.accounting_close_run'

_WIB = ZoneInfo('Asia/Jakarta')


def is_enabled() -> bool:
    """Saklar `ACCOUNTING_CLOSE_ENABLED` (dibaca saat dipanggil agar bisa diuji/ganti runtime).

    Tutup Buku/BackDate juga nonaktif bila saklar darurat `ACCOUNTING_PERIOD_CHECK_ENABLED`
    dimatikan: tanpa cek periode, jurnal bisa masuk ke hari tertutup dan daily balance basi
    (security review N4)."""
    return bool(settings.accounting_close_enabled) and bool(settings.accounting_period_check_enabled)


def today_wib() -> date:
    return datetime.now(_WIB).date()


def fmt(d: date) -> str:
    return d.strftime('%d-%m-%Y')


def ts(d: date) -> datetime:
    """Bind tanggal ke kolom `timestamp` (00:00), pola accounting_period/authorization.py."""
    return datetime.combine(d, datetime.min.time())


def as_date(v: Any) -> date | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


def last_closed_date(active: date) -> date:
    """`ClassHelper.GetLastCloseDate` (ClassHelper.py:219-220): hari aktif − 1 hari kalender."""
    return active - timedelta(days=1)


# ── Kalender (murni) ──────────────────────────────────────────────────────────

Calendar = list[tuple[date, bool]]  # (tanggal, is_workday) urut naik


def next_workday_after(cal: Iterable[tuple[date, bool]], d: date) -> date | None:
    """`AccountingDay.NextWorkDay` (accounting_period.py:194-225) — kalender kontigu → cukup
    hari kerja pertama dengan tanggal > d. None = 'Tidak ada hari berikutnya!'."""
    for day, workday in cal:
        if day > d and workday:
            return day
    return None


def _month_end(d: date) -> date:
    return date(d.year, d.month, _calendar.monthrange(d.year, d.month)[1])


def plan_chunks(active: date, process_date: date, cal: Calendar) -> list[tuple[date, date]]:
    """Rencana chunk [c_start, c_end] per bulan kalender (spec §SQL Port, Persiapan #4).

    - chunk pertama mulai di hari aktif; chunk berikut mulai di hari kerja berikut setelah c_end;
    - c_end = akhir bulan c_start, diperluas ke (hari kerja berikut − 1) agar hari libur awal
      bulan berikutnya ikut chunk ini (tanpa celah), dibatasi `process_date`;
    - chunk terakhir berakhir tepat di `process_date`;
    - harus ada hari kerja setelah `process_date` (V6) — else ValueError.
    """
    if process_date < active:
        raise ValueError('Tanggal proses lebih kecil dari hari aktif')
    final_next = next_workday_after(cal, process_date)
    if final_next is None:
        raise ValueError(
            f'Tidak ada hari kerja berikutnya setelah {fmt(process_date)}. '
            f'Buat tahun akuntansi {process_date.year + 1} terlebih dahulu.'
        )
    chunks: list[tuple[date, date]] = []
    c_start = active
    while True:
        c_end = min(process_date, _month_end(c_start))
        if c_end < process_date:
            nxt = next_workday_after(cal, c_end)
            if nxt is None:  # tidak terjadi bila final_next ada (kalender kontigu)
                raise ValueError(f'Tidak ada hari kerja berikutnya setelah {fmt(c_end)}')
            c_end = min(nxt - timedelta(days=1), process_date)
        chunks.append((c_start, c_end))
        if c_end >= process_date:
            return chunks
        nxt = next_workday_after(cal, c_end)
        if nxt is None:
            raise ValueError(f'Tidak ada hari kerja berikutnya setelah {fmt(c_end)}')
        c_start = nxt


# ── Pembacaan DB ──────────────────────────────────────────────────────────────

async def read_active_dates(conn: Any = None, *, for_update: bool = False) -> list[date]:
    """`PeriodHelper.GetCurrentDate` (accounting_period.py:15-33)."""
    lock = ' FOR UPDATE' if for_update else ''
    rows = await fetch_all(
        "SELECT datevalue FROM transaction.accountingday WHERE periode_status = 'A'" + lock,
        conn=conn,
    )
    return [as_date(r['datevalue']) for r in rows if r.get('datevalue') is not None]


async def get_active_date(conn: Any = None, *, for_update: bool = False) -> date:
    """V2: tepat satu hari aktif."""
    dates = await read_active_dates(conn, for_update=for_update)
    if len(dates) != 1:
        raise ValueError('Hari aktif tidak ditemukan / lebih dari satu')
    return dates[0]


async def read_day(conn: Any, d: date) -> dict | None:
    return await fetch_one(
        'SELECT fl_accountingyear, fl_accountingperiode, periode_code, periode_status, isworkday '
        'FROM transaction.accountingday WHERE datevalue = $1',
        ts(d), conn=conn,
    )


async def read_calendar(conn: Any, from_date: date) -> Calendar:
    rows = await fetch_all(
        'SELECT datevalue, isworkday FROM transaction.accountingday '
        'WHERE datevalue >= $1 ORDER BY datevalue',
        ts(from_date), conn=conn,
    )
    return [
        (as_date(r['datevalue']), str(r.get('isworkday') or '').strip().upper() == 'T')
        for r in rows if r.get('datevalue') is not None
    ]


async def run_table_exists(conn: Any = None) -> bool:
    row = await fetch_one(
        'SELECT to_regclass($1) IS NOT NULL AS ok', RUN_TABLE, conn=conn,
    )
    return bool(row and row.get('ok'))


def _run_view(r: dict) -> dict:
    return {
        'id': r['id'],
        'action': r['action'],
        'status': r['status'],
        'from_date': r['from_date'],
        'process_date': r['process_date'],
        'last_done_date': r['last_done_date'],
        'chunks_done': r['chunks_done'],
        'chunks_total': r['chunks_total'],
        'inputer_id': r['inputer_id'],
        'approver_id': r['approver_id'],
        'started_at': r['started_at'],
        'finished_at': r['finished_at'],
        'error': r['error'],
    }


_RUN_COLS = (
    "r.id, r.action, r.status, CAST(r.from_date AS TEXT) AS from_date, "
    "CAST(r.process_date AS TEXT) AS process_date, CAST(r.last_done_date AS TEXT) AS last_done_date, "
    "r.chunks_done, r.chunks_total, r.inputer_id, r.approver_id, "
    "to_char(r.started_at, 'YYYY-MM-DD HH24:MI:SS') AS started_at, "
    "to_char(r.finished_at, 'YYYY-MM-DD HH24:MI:SS') AS finished_at, r.error"
)


async def list_runs(limit: int = 10) -> list[dict]:
    """10 run terakhir — tanpa `notes`/`reason` (spec §Keamanan)."""
    if not await run_table_exists():
        return []
    rows = await fetch_all(
        f'SELECT {_RUN_COLS} FROM {RUN_TABLE} r ORDER BY r.started_at DESC, r.id DESC LIMIT $1',
        int(limit),
    )
    return [_run_view(r) for r in rows]


async def list_pending() -> list[dict]:
    """Submission Tutup Buku/BackDate PENDING/PROCESSING (+ progres run bila ada)."""
    has_runs = await run_table_exists()
    run_join = (
        f"LEFT JOIN LATERAL (SELECT {_RUN_COLS} FROM {RUN_TABLE} r "
        "WHERE CAST(r.run_token AS TEXT) = s.payload->>'run_token' LIMIT 1) run ON TRUE"
        if has_runs else ''
    )
    run_cols = (
        ', run.id AS run_id, run.status AS run_status, run.last_done_date AS run_last_done_date, '
        'run.chunks_done AS run_chunks_done, run.chunks_total AS run_chunks_total'
        if has_runs else ''
    )
    rows = await fetch_all(
        'SELECT s.id AS submission_id, s.entity_type, s.status, '
        "s.payload->>'process_date' AS process_date, "
        "s.payload->>'expected_active_date' AS expected_active_date, "
        "s.submitted_by, to_char(s.submitted_at, 'YYYY-MM-DD HH24:MI:SS') AS submitted_at, "
        's.dispatch_error' + run_cols + ' '
        'FROM otorisasi.submission s ' + run_join + ' '
        'WHERE s.entity_type = ANY(CAST($1 AS TEXT[])) AND s.status = ANY(CAST($2 AS TEXT[])) '
        'ORDER BY s.id DESC LIMIT 50',
        list(CLOSING_ENTITIES), list(HOLD_STATUSES),
    )
    out: list[dict] = []
    for r in rows:
        run = None
        if r.get('run_id') is not None:
            run = {
                'id': r['run_id'],
                'status': r['run_status'],
                'last_done_date': r['run_last_done_date'],
                'chunks_done': r['run_chunks_done'],
                'chunks_total': r['run_chunks_total'],
            }
        out.append({
            'submission_id': r['submission_id'],
            'entity_type': r['entity_type'],
            'status': r['status'],
            'process_date': r.get('process_date'),
            'expected_active_date': r.get('expected_active_date'),
            'submitted_by': r.get('submitted_by'),
            'submitted_at': r.get('submitted_at'),
            'dispatch_error': r.get('dispatch_error'),
            'run': run,
        })
    return out


async def get_status() -> dict:
    today = today_wib()
    active_dates = await read_active_dates()
    active = active_dates[0] if len(active_dates) == 1 else None
    agg = await fetch_one(
        'SELECT (SELECT MAX(datevalue) FROM transaction.accountingday) AS max_day, '
        '       (SELECT MAX(datevalue) FROM transaction.dailybalance) AS max_db'
    ) or {}
    max_day = as_date(agg.get('max_day'))
    max_db = as_date(agg.get('max_db'))
    next_year_exists = False
    if active is not None:
        row = await fetch_one(
            'SELECT 1 AS x FROM transaction.accountingyear WHERE periode_code = $1',
            str(active.year + 1),
        )
        next_year_exists = row is not None
    max_process = min(today, max_day) if max_day else today
    return {
        'enabled': is_enabled(),
        'active_date': active.isoformat() if active else None,
        'last_closed_date': last_closed_date(active).isoformat() if active else None,
        'last_dailybalance_date': max_db.isoformat() if max_db else None,
        'today': today.isoformat(),
        'max_process_date': max_process.isoformat(),
        'next_year_exists': next_year_exists,
        'pending': await list_pending(),
        'runs': await list_runs(10),
    }
