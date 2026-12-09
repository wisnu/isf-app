"""Guard submit, dispatcher & query pending untuk Periode Akuntansi tahap 2 (maker-checker).

Entity (FROZEN):
  - `accounting_year_create` : Buat Tahun Akuntansi (kalender 12 bulan + 365/366 hari + budgetperiod)
  - `accounting_day_update`  : Tandai hari libur / hari kerja (+ keterangan) untuk hari setelah tanggal aktif

Keduanya didaftarkan di `_HOLD_GUARD_PROVIDERS` dan TIDAK ada di `ENTITY_TRANSACTION_CODE`
(tanpa limit → tidak pernah auto-AUTHORIZED). Dispatcher selalu memvalidasi ulang (tidak
mempercayai payload tersimpan) dan tidak pernah menyentuh hari ≤ tanggal aktif, dailybalance,
journal, dsb. (koeksistensi dengan Tutup Buku legacy).
"""

from __future__ import annotations

from contextlib import asynccontextmanager
import calendar
from datetime import date, datetime, timedelta
from typing import Any, AsyncIterator

from fastapi import HTTPException

from app.shared.accounting.close_lock import acquire_posting_lock
from app.shared.db import execute, fetch_all, fetch_one, transaction
from app.shared.errors import safe_error

from . import service

ENTITY_YEAR = 'accounting_year_create'
ENTITY_DAY = 'accounting_day_update'
ACCOUNTING_PERIOD_ENTITIES = frozenset({ENTITY_YEAR, ENTITY_DAY})
HOLD_STATUSES = ('PENDING', 'PROCESSING')

_MAX_DESCRIPTION = 100
_MAX_HOLIDAYS = 366
_LOCK_YEAR = 'acc_period:year'


def _fmt(d: date) -> str:
    return d.strftime('%d-%m-%Y')


# ── Kanonisasi payload ────────────────────────────────────────────────────────

def _parse_date(raw: Any, field: str) -> date:
    if isinstance(raw, datetime):
        raise ValueError(f'{field} harus berformat YYYY-MM-DD')
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str) and len(raw.strip()) == 10:
        try:
            return date.fromisoformat(raw.strip())
        except ValueError:
            pass
    raise ValueError(f'{field} harus berformat YYYY-MM-DD')


def _canonical_description(raw: Any, *, allow_none: bool) -> str | None:
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise ValueError('Keterangan harus berupa teks')
    text = raw.strip()
    if not text:
        if allow_none:
            return None
        raise ValueError('Keterangan tidak boleh kosong')
    if len(text) > _MAX_DESCRIPTION:
        raise ValueError(f'Keterangan maksimal {_MAX_DESCRIPTION} karakter')
    return text


def canonical_year_payload(payload: dict) -> tuple[int, str | None, list[date]]:
    """Kanonkan payload `accounting_year_create` in-place; buang semua kunci reserved/asing (B12)."""
    src = dict(payload or {})
    raw_year = src.get('year')
    if isinstance(raw_year, bool):
        raise ValueError('Tahun wajib berupa angka 4 digit')
    try:
        year = int(raw_year)
    except (TypeError, ValueError):
        raise ValueError('Tahun wajib berupa angka 4 digit') from None
    if not 1000 <= year <= 9999:
        raise ValueError('Tahun wajib berupa angka 4 digit')

    description = _canonical_description(src.get('description'), allow_none=True)

    raw_holidays = src.get('holiday_dates') or []
    if not isinstance(raw_holidays, (list, tuple)):
        raise ValueError('holiday_dates harus berupa daftar tanggal')
    if len(raw_holidays) > _MAX_HOLIDAYS:
        raise ValueError(f'Daftar hari libur maksimal {_MAX_HOLIDAYS} tanggal')
    holidays = sorted({_parse_date(h, 'Tanggal libur') for h in raw_holidays})
    outside = [h for h in holidays if h.year != year]
    if outside:
        raise ValueError(f'Tanggal libur {_fmt(outside[0])} berada di luar tahun {year}')

    payload.clear()
    payload.update({
        'action': 'create',
        'year': year,
        'description': description,
        'holiday_dates': [h.isoformat() for h in holidays],
    })
    return year, description, holidays


def canonical_day_payload(payload: dict) -> tuple[date, bool, str | None, bool]:
    """Kanonkan payload `accounting_day_update`. Return (date, is_workday, description, has_description)."""
    src = dict(payload or {})
    target = _parse_date(src.get('date'), 'Tanggal')
    is_workday = src.get('is_workday')
    if not isinstance(is_workday, bool):
        raise ValueError('is_workday wajib berupa true/false')
    has_description = src.get('description') is not None
    description = _canonical_description(src.get('description'), allow_none=False)

    payload.clear()
    payload.update({
        'action': 'update',
        'date': target.isoformat(),
        'is_workday': is_workday,
    })
    if has_description:
        payload['description'] = description
    return target, is_workday, description, has_description


# ── Validasi bersama (guard + dispatcher) ─────────────────────────────────────

async def _validate_year(conn: Any, year: int) -> tuple[int, int, bool]:
    """Y2, Y3, Y7. Return (eom, eoy, budget_period_exists). Panggil setelah advisory lock."""
    eom, eoy = await service.read_period_params(conn)
    exists = await fetch_one(
        'SELECT 1 AS x FROM transaction.accountingyear WHERE periode_code = $1',
        str(year), conn=conn,
    )
    if exists:
        raise ValueError(f'Tahun akuntansi {year} sudah ada')
    max_year = await service.get_max_year(conn)
    if max_year is None:
        raise ValueError('Belum ada tahun akuntansi')
    if year != max_year + 1:
        raise ValueError(f'Tahun yang dapat dibuat berikutnya adalah {max_year + 1}')
    budget = await fetch_one(
        'SELECT 1 AS x FROM transaction.budgetperiod WHERE periodvalue = $1 AND parentperiodid IS NULL',
        year, conn=conn,
    )
    return eom, eoy, budget is not None


async def _lock_day_rows(conn: Any, target: date, *, for_update: bool) -> tuple[dict, dict]:
    """D1–D4: baca hari aktif & hari target (opsional FOR UPDATE). Raise ValueError bila tak lolos."""
    lock = ' FOR UPDATE' if for_update else ''
    # Baris hari aktif milik proses Tutup Buku legacy → dibaca TANPA FOR UPDATE agar tidak
    # menahan legacy; hanya baris hari target (> aktif) yang dikunci.
    active = await fetch_all(
        "SELECT datevalue FROM transaction.accountingday WHERE periode_status = 'A'",
        conn=conn,
    )
    if len(active) != 1 or active[0]['datevalue'] is None:
        raise ValueError('Hari aktif tidak ditemukan')
    active_date = active[0]['datevalue'].date()

    row = await fetch_one(
        'SELECT fl_accountingyear, fl_accountingperiode, periode_code, description, '
        'periode_status, isworkday FROM transaction.accountingday '
        'WHERE datevalue = CAST($1 AS TIMESTAMP)' + lock,
        datetime.combine(target, datetime.min.time()), conn=conn,
    )
    if row is None:
        raise ValueError('Tanggal tidak ada di kalender akuntansi')
    if target <= active_date:
        raise ValueError(f'Hanya hari setelah tanggal aktif ({_fmt(active_date)}) yang dapat diubah')
    status = str(row['periode_status'] or '').strip().upper()
    workday = str(row['isworkday'] or '').strip().upper() == 'T'
    if not (status == 'O' or (status == 'C' and not workday)):
        raise ValueError(f"Hari berstatus '{status or '-'}' tidak dapat diubah")
    return {'active_date': active_date}, row


async def _has_journal_on(conn: Any, target: date) -> bool:
    start = datetime.combine(target, datetime.min.time())
    end = start + timedelta(days=1)  # batas atas eksklusif (bug legacy inklusif)
    row = await fetch_one(
        'SELECT 1 AS x FROM transaction.journal '
        'WHERE (journal_date >= $1 AND journal_date < $2) '
        '   OR (journal_date_posting >= $1 AND journal_date_posting < $2) LIMIT 1',
        start, end, conn=conn,
    )
    return row is not None


async def _validate_day(
    conn: Any, target: date, is_workday: bool, description: str | None,
    has_description: bool, *, for_update: bool,
) -> dict:
    """D1–D6. Return baris hari target. Raise ValueError bila tak lolos."""
    _, row = await _lock_day_rows(conn, target, for_update=for_update)
    current_workday = str(row['isworkday'] or '').strip().upper() == 'T'
    current_desc = (row['description'] or '').strip()
    changed = is_workday != current_workday or (has_description and description != current_desc)
    if not changed:
        raise ValueError('Tidak ada perubahan')
    if current_workday and not is_workday and await _has_journal_on(conn, target):
        raise ValueError(
            f'Sudah ada jurnal pada tanggal {_fmt(target)}; tidak dapat dijadikan hari libur'
        )
    return row


async def _hold_exists(
    conn: Any, entity_type: str, exclude_submission_id: int | None, date_key: str | None = None,
) -> bool:
    params: list[Any] = [entity_type, list(HOLD_STATUSES)]
    sql = (
        'SELECT s.id FROM otorisasi.submission s '
        'WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[]))'
    )
    if date_key is not None:
        params.append(date_key)
        sql += f" AND s.payload->>'date' = ${len(params)}"
    if exclude_submission_id is not None:
        params.append(int(exclude_submission_id))
        sql += f' AND s.id <> ${len(params)}'
    return await fetch_one(sql + ' LIMIT 1', *params, conn=conn) is not None


# ── Hold guards ───────────────────────────────────────────────────────────────

@asynccontextmanager
async def year_create_submit_guard(
    payload: dict, branch_code: str, exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    """Validasi Y1–Y7, tolak 409 bila ada pembuatan tahun lain tertunda, stempel summary server."""
    try:
        year, _, holidays = canonical_year_payload(payload)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, safe_error(e)) from e

    async with transaction() as conn:
        await conn.execute('SELECT pg_advisory_xact_lock(hashtext($1))', _LOCK_YEAR)
        if await _hold_exists(conn, ENTITY_YEAR, exclude_submission_id):
            raise HTTPException(
                409,
                'Pembuatan tahun akuntansi masih menunggu otorisasi. '
                'Selesaikan (otorisasi/tolak) terlebih dahulu.',
            )
        try:
            eom, eoy, budget_exists = await _validate_year(conn, year)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(422, safe_error(e)) from e
        payload['summary'] = {
            'end_of_month': eom,
            'end_of_year': eoy,
            'day_count': 366 if calendar.isleap(year) else 365,
            'holiday_count': len(holidays),
            'budget_period': 'exists' if budget_exists else 'create',
        }
        yield


@asynccontextmanager
async def day_update_submit_guard(
    payload: dict, branch_code: str, exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    """Validasi D1–D8 (FOR UPDATE), tolak 409 bila hari sama tertunda, stempel `before` dari DB."""
    try:
        target, is_workday, description, has_desc = canonical_day_payload(payload)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, safe_error(e)) from e

    async with transaction() as conn:
        await conn.execute(
            'SELECT pg_advisory_xact_lock(hashtext($1))', f'acc_period:day:{target.isoformat()}'
        )
        # [TUTUP-BUKU] kunci K shared: tidak berjalan bersamaan dengan chunk Tutup Buku/BackDate.
        await acquire_posting_lock(conn)
        if await _hold_exists(conn, ENTITY_DAY, exclude_submission_id, target.isoformat()):
            raise HTTPException(
                409,
                f'Hari {_fmt(target)} masih memiliki perubahan yang menunggu otorisasi. '
                'Selesaikan (otorisasi/tolak) terlebih dahulu.',
            )
        try:
            row = await _validate_day(
                conn, target, is_workday, description, has_desc, for_update=True,
            )
        except Exception as e:  # noqa: BLE001
            raise HTTPException(422, safe_error(e)) from e
        payload['before'] = {
            'is_workday': str(row['isworkday'] or '').strip().upper() == 'T',
            'status': str(row['periode_status'] or '').strip().upper(),
            'description': (row['description'] or '').strip(),
        }
        yield


# ── Dispatchers (dipanggil otorisasi setelah approve) ─────────────────────────

async def dispatch_year_create(payload: dict, user_id: str, branch_code: str) -> int:
    """Insert tahun + 12 bulan + 365/366 hari (+ budgetperiod bila belum ada) dalam satu transaksi."""
    del user_id, branch_code  # data global; maker tercatat di otorisasi.submission
    year, description, holidays = canonical_year_payload(dict(payload or {}))
    async with transaction() as conn:
        await conn.execute('SELECT pg_advisory_xact_lock(hashtext($1))', _LOCK_YEAR)
        eom, eoy, budget_exists = await _validate_year(conn, year)
        cal = service.build_calendar(year, eom, eoy, frozenset(holidays))

        y = cal['year']
        await execute(
            'INSERT INTO transaction.accountingyear '
            '(periode_code, description, periode_status, fl_current_periode, '
            ' pcode_accper_start, pcode_accper_end, fl_accountingyear_start) '
            'VALUES ($1, $2, $3, NULL, $4, $5, $6)',
            y['periode_code'], description, y['periode_status'],
            y['pcode_accper_start'], y['pcode_accper_end'], y['fl_accountingyear_start'],
            conn=conn,
        )
        for p in cal['periods']:
            await execute(
                'INSERT INTO transaction.accountingperiode '
                '(fl_accountingyear, periode_code, description, periode_status, is_lastyearperiode, '
                ' pcode_accday_start, pcode_accday_end, fl_accountingperiode_start, fl_accountingyear_start) '
                'VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)',
                p['fl_accountingyear'], p['periode_code'], p['description'], p['periode_status'],
                p['is_lastyearperiode'], p['pcode_accday_start'], p['pcode_accday_end'],
                p['fl_accountingperiode_start'], p['fl_accountingyear_start'],
                conn=conn,
            )
        await conn.executemany(
            'INSERT INTO transaction.accountingday '
            '(fl_accountingyear, fl_accountingperiode, periode_code, datevalue, description, '
            ' periode_status, isworkday, islastperiod) '
            'VALUES ($1, $2, $3, $4, $5, $6, $7, $8)',
            [
                (
                    d['fl_accountingyear'], d['fl_accountingperiode'], d['periode_code'],
                    datetime.combine(d['date'], datetime.min.time()), d['description'],
                    d['periode_status'], d['isworkday'], d['islastperiod'],
                )
                for d in cal['days']
            ],
        )
        if not budget_exists:
            root = await fetch_one(
                "INSERT INTO transaction.budgetperiod (periodid, periodvalue, isopen, parentperiodid) "
                "VALUES (nextval('transaction.seq_budgetperiod'), $1, 'T', NULL) RETURNING periodid",
                year, conn=conn,
            )
            for month in range(1, 13):
                await execute(
                    "INSERT INTO transaction.budgetperiod (periodid, periodvalue, isopen, parentperiodid) "
                    "VALUES (nextval('transaction.seq_budgetperiod'), $1, 'T', $2)",
                    month, root['periodid'], conn=conn,
                )
    return year


async def dispatch_day_update(payload: dict, user_id: str, branch_code: str) -> int:
    """Ubah satu hari (libur ↔ kerja, keterangan) dengan validasi ulang + FOR UPDATE."""
    del user_id, branch_code
    target, is_workday, description, has_desc = canonical_day_payload(dict(payload or {}))
    async with transaction() as conn:
        await conn.execute(
            'SELECT pg_advisory_xact_lock(hashtext($1))', f'acc_period:day:{target.isoformat()}'
        )
        await acquire_posting_lock(conn)  # [TUTUP-BUKU] kunci K shared
        row = await _validate_day(conn, target, is_workday, description, has_desc, for_update=True)
        status = 'O' if is_workday else 'C'
        flag = 'T' if is_workday else 'F'
        sets = ['isworkday = $1', 'periode_status = $2']
        params: list[Any] = [flag, status]
        if has_desc:
            params.append(description)
            sets.append(f'description = ${len(params)}')
        params.extend([row['periode_code'], row['fl_accountingperiode'], row['fl_accountingyear']])
        n = len(params)
        await execute(
            'UPDATE transaction.accountingday SET ' + ', '.join(sets) +
            f' WHERE periode_code = ${n - 2} AND fl_accountingperiode = ${n - 1}'
            f' AND fl_accountingyear = ${n}',
            *params, conn=conn,
        )
    return int(target.strftime('%Y%m%d'))


# ── Pending ───────────────────────────────────────────────────────────────────

async def list_pending() -> list[dict]:
    rows = await fetch_all(
        'SELECT s.id AS submission_id, s.entity_type, s.status, '
        "s.payload->>'year' AS year, s.payload->>'date' AS date, "
        "s.payload->>'is_workday' AS is_workday, "
        'CAST(s.submitted_at AS TEXT) AS submitted_at '
        'FROM otorisasi.submission s '
        'WHERE s.entity_type = ANY(CAST($1 AS TEXT[])) AND s.status = ANY(CAST($2 AS TEXT[])) '
        'ORDER BY s.id DESC LIMIT 500',
        sorted(ACCOUNTING_PERIOD_ENTITIES), list(HOLD_STATUSES),
    )
    out: list[dict] = []
    for r in rows:
        yr = r.get('year')
        iw = r.get('is_workday')
        date_s = r.get('date')
        if not yr and date_s:
            yr = str(date_s)[:4]
        out.append({
            'submission_id': r['submission_id'],
            'entity_type': r['entity_type'],
            'status': r['status'],
            'year': int(yr) if yr and str(yr).isdigit() else None,
            'date': date_s,
            'is_workday': None if iw is None else str(iw).lower() == 'true',
            'submitted_at': r.get('submitted_at'),
        })
    return out
