"""Guard submit + dispatcher Tutup Buku (`accounting_close_day`) & BackDate (`accounting_backdate`).

Maker-checker lewat otorisasi generik (`save-and-submit`); kedua entity di `_HOLD_GUARD_PROVIDERS`
(selalu PENDING, tanpa limit). Dispatcher signature tetap `(payload, user_id, branch_code)`;
submission dicari lewat `run_token` yang distempel guard.

SQL di-port baris-per-baris dari legacy (`L:` = docs/legacy-apps/core/):
- Tutup Buku : `L:scripts/BatchProcess/CloseDay.py` + `L:script_modules/accounting_period.py`
- BackDate   : `L:scripts/accounting/BackDate.py`
Deviasi yang disetujui (spec): CPA digabung (S3), precheck seluruh rentang, BackDate hanya ke hari
kerja (B7), snapshot NULL → 0.0 memakai `IS NULL` (S5), chunk per bulan + advisory lock K.
"""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from typing import Any, AsyncIterator

from fastapi import HTTPException

from app.shared.accounting.close_lock import acquire_close_lock
from app.shared.actor import require_actor
from app.shared.db import fetch_one, transaction
from app.shared.errors import safe_error

from . import precheck as _precheck
from . import service
from .service import (
    CLOSING_ENTITIES, ENTITY_BACKDATE, ENTITY_CLOSE, HEAVY_TIMEOUT, HOLD_STATUSES, RUN_TABLE,
    as_date, fmt, ts,
)

logger = logging.getLogger(__name__)

_LOCK_SUBMIT = 'acc_close:submit'
_MAX_NOTES = 200
_MIN_REASON = 10
_MAX_REASON = 200

DISABLED_MESSAGE = (
    'Tutup Buku/BackDate dinonaktifkan di lingkungan ini. '
    'Proses tutup buku masih dijalankan aplikasi lama.'
)


class ClosingDisabledError(ValueError):
    """Saklar ACCOUNTING_CLOSE_ENABLED = false (kode CLOSING_DISABLED, 409)."""

    code = 'CLOSING_DISABLED'

    def __init__(self) -> None:
        super().__init__(DISABLED_MESSAGE)


class ActiveDateChangedError(ValueError):
    """`expected_active_date` ≠ hari aktif (409 CONFLICT)."""

    def __init__(self, active: date) -> None:
        super().__init__(
            f'Hari aktif sudah berubah menjadi {fmt(active)}. Muat ulang halaman dan ajukan kembali.'
        )


def _require_enabled() -> None:
    if not service.is_enabled():
        raise ClosingDisabledError()


# ── Kanonisasi payload ────────────────────────────────────────────────────────

def _parse_date(raw: Any, label: str) -> date:
    if isinstance(raw, datetime):
        raise ValueError(f'{label} harus berformat YYYY-MM-DD')
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str) and len(raw.strip()) == 10:
        try:
            return date.fromisoformat(raw.strip())
        except ValueError:
            pass
    raise ValueError(f'{label} harus berformat YYYY-MM-DD')


def _check_action(src: dict, expected: str) -> None:
    action = src.get('action')
    if action is not None and action != expected:
        raise ValueError(f"Aksi tidak valid (harus '{expected}')")


def _parse_run_token(src: dict) -> str:
    raw = src.get('run_token')
    try:
        return str(uuid.UUID(str(raw)))
    except (TypeError, ValueError, AttributeError):
        raise ValueError('run_token tidak ada / tidak valid pada pengajuan') from None


def canonical_close_payload(payload: dict) -> tuple[date, date, str | None]:
    """Kanonkan payload `accounting_close_day` in-place; buang SEMUA kunci asing/reserved (B12)."""
    src = dict(payload or {})
    _check_action(src, 'close_day')
    process_date = _parse_date(src.get('process_date'), 'Tanggal proses')
    expected = _parse_date(src.get('expected_active_date'), 'Hari aktif yang diharapkan')
    notes = src.get('notes')
    if notes is not None:
        if not isinstance(notes, str):
            raise ValueError('Catatan harus berupa teks')
        notes = notes.strip() or None
        if notes and len(notes) > _MAX_NOTES:
            raise ValueError(f'Catatan maksimal {_MAX_NOTES} karakter')
    payload.clear()
    payload.update({
        'action': 'close_day',
        'process_date': process_date.isoformat(),
        'expected_active_date': expected.isoformat(),
        'notes': notes,
    })
    return process_date, expected, notes


def canonical_backdate_payload(payload: dict) -> tuple[date, date, str]:
    """Kanonkan payload `accounting_backdate` in-place (B5: alasan wajib 10–200 karakter)."""
    src = dict(payload or {})
    _check_action(src, 'backdate')
    process_date = _parse_date(src.get('process_date'), 'Tanggal buka')
    expected = _parse_date(src.get('expected_active_date'), 'Hari aktif yang diharapkan')
    reason = src.get('reason')
    reason = reason.strip() if isinstance(reason, str) else ''
    if len(reason) < _MIN_REASON:
        raise ValueError('Alasan BackDate wajib diisi (minimal 10 karakter)')
    if len(reason) > _MAX_REASON:
        raise ValueError(f'Alasan BackDate maksimal {_MAX_REASON} karakter')
    payload.clear()
    payload.update({
        'action': 'backdate',
        'process_date': process_date.isoformat(),
        'expected_active_date': expected.isoformat(),
        'reason': reason,
    })
    return process_date, expected, reason


# ── Validasi bersama (guard + dispatcher) ─────────────────────────────────────

async def _hold_id(conn: Any, exclude_submission_id: int | None) -> int | None:
    """V8/B6: hold BERSAMA atas kedua entity."""
    params: list[Any] = [list(CLOSING_ENTITIES), list(HOLD_STATUSES)]
    sql = (
        'SELECT s.id FROM otorisasi.submission s '
        'WHERE s.entity_type = ANY(CAST($1 AS TEXT[])) AND s.status = ANY(CAST($2 AS TEXT[]))'
    )
    if exclude_submission_id is not None:
        params.append(int(exclude_submission_id))
        sql += f' AND s.id <> ${len(params)}'
    row = await fetch_one(sql + ' ORDER BY s.id LIMIT 1', *params, conn=conn)
    return int(row['id']) if row else None


async def validate_close(
    conn: Any, active: date, process_date: date, *, today: date,
) -> tuple[list[tuple[date, date]], date]:
    """V1, V4, V5, V6. Return (chunks, next_active_date). Raise ValueError."""
    if await service.read_day(conn, process_date) is None:
        raise ValueError('Tanggal proses tidak ada di kalender akuntansi')  # CloseDay.py:36-37
    last_closed = service.last_closed_date(active)
    if process_date <= last_closed:  # L_CloseDay.py:12-13
        raise ValueError(
            f'Tanggal proses harus lebih besar dari tanggal tutup buku terakhir ({fmt(last_closed)})'
        )
    if process_date > today:  # L_CloseDay.py:15-16
        raise ValueError('Tanggal proses tidak boleh lebih besar dari tanggal hari ini')
    cal = await service.read_calendar(conn, active)
    chunks = service.plan_chunks(active, process_date, cal)  # V6 (accounting_period.py:194-225)
    nxt = service.next_workday_after(cal, process_date)
    assert nxt is not None  # dijamin plan_chunks
    return chunks, nxt


async def validate_backdate(conn: Any, active: date, process_date: date, *, today: date) -> None:
    """B1, B3, B4, B7. Raise ValueError."""
    day = await service.read_day(conn, process_date)
    if day is None:
        raise ValueError('Tanggal tidak ada di kalender akuntansi')
    last_closed = service.last_closed_date(active)
    if process_date > last_closed:  # L_BackDate.py:12-13
        raise ValueError(
            'Tanggal buka harus lebih kecil atau sama dengan tanggal tutup buku terakhir '
            f'({fmt(last_closed)})'
        )
    if process_date > today:  # L_BackDate.py:15-16
        raise ValueError('Tanggal proses tidak boleh lebih besar dari tanggal hari ini')
    if str(day.get('isworkday') or '').strip().upper() != 'T':  # B7 (deviasi; SetActiveDay :72-73)
        raise ValueError('Tanggal buka harus hari kerja')


def _http(e: Exception) -> HTTPException:
    if isinstance(e, HTTPException):
        return e
    if isinstance(e, (ClosingDisabledError, ActiveDateChangedError)):
        return HTTPException(409, str(e))
    return HTTPException(422, safe_error(e))


# ── Hold guards (dipanggil otorisasi pada save-and-submit / submit / revisi) ──

@asynccontextmanager
async def close_day_submit_guard(
    payload: dict, branch_code: str, exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    """V0–V9: saklar, kanonisasi, hold bersama, precheck penuh; stempel run_token + summary."""
    del branch_code  # data global; scope dicek BFF (_GLOBAL_ONLY_ENTITIES)
    try:
        _require_enabled()
        process_date, expected, _ = canonical_close_payload(payload)
    except Exception as e:  # noqa: BLE001
        raise _http(e) from e

    async with transaction() as conn:
        await conn.execute('SELECT pg_advisory_xact_lock(hashtext($1))', _LOCK_SUBMIT)
        hold = await _hold_id(conn, exclude_submission_id)
        if hold is not None:
            raise HTTPException(
                409,
                'Masih ada pengajuan Tutup Buku/BackDate yang menunggu otorisasi atau sedang diproses '
                f'(#{hold}). Selesaikan terlebih dahulu.',
            )
        try:
            active = await service.get_active_date(conn)
            if active != expected:
                raise ActiveDateChangedError(active)
            chunks, nxt = await validate_close(conn, active, process_date, today=service.today_wib())
            issues = await _precheck.precheck_close(conn, active, process_date)
            if _precheck.has_errors(issues):
                raise ValueError(f'{_precheck.first_error_message(issues)} (lihat Periksa)')
        except Exception as e:  # noqa: BLE001
            raise _http(e) from e
        payload['run_token'] = str(uuid.uuid4())
        payload['summary'] = {
            'from_date': active.isoformat(),
            'last_closed_date': service.last_closed_date(active).isoformat(),
            'day_count': (process_date - active).days + 1,
            'chunk_count': len(chunks),
            'next_active_date': nxt.isoformat(),
        }
        yield


@asynccontextmanager
async def backdate_submit_guard(
    payload: dict, branch_code: str, exclude_submission_id: int | None = None,
) -> AsyncIterator[None]:
    """B0–B8: saklar, kanonisasi, hold bersama, aturan legacy + alasan; stempel ringkasan."""
    del branch_code
    try:
        _require_enabled()
        process_date, expected, _ = canonical_backdate_payload(payload)
    except Exception as e:  # noqa: BLE001
        raise _http(e) from e

    async with transaction() as conn:
        await conn.execute('SELECT pg_advisory_xact_lock(hashtext($1))', _LOCK_SUBMIT)
        hold = await _hold_id(conn, exclude_submission_id)
        if hold is not None:
            raise HTTPException(
                409,
                'Masih ada pengajuan Tutup Buku/BackDate yang menunggu otorisasi atau sedang diproses '
                f'(#{hold}). Selesaikan terlebih dahulu.',
            )
        try:
            active = await service.get_active_date(conn)
            if active != expected:
                raise ActiveDateChangedError(active)
            await validate_backdate(conn, active, process_date, today=service.today_wib())
        except Exception as e:  # noqa: BLE001
            raise _http(e) from e
        snapshot = process_date - timedelta(days=1)
        row = await conn.fetchrow(
            'SELECT COUNT(*) AS n FROM transaction.dailybalance WHERE datevalue > $1',
            ts(snapshot), timeout=HEAVY_TIMEOUT,
        )
        payload['run_token'] = str(uuid.uuid4())
        payload['summary'] = {
            'last_closed_date': service.last_closed_date(active).isoformat(),
            'snapshot_date': snapshot.isoformat(),
            'dailybalance_rows_deleted': int(row['n'] or 0) if row else 0,
            'days_reopened': (active - process_date).days,
        }
        yield


# ── SQL port: langkah Tutup Buku ──────────────────────────────────────────────

_DB_COLS = (
    'dailybalance_id, accountinstance_id, datevalue, '
    'fl_accountingyear, fl_accountingperiode, periode_code, '
    'debit, debit_ekuiv, credit, credit_ekuiv, balance, balance_ekuiv, '
    'balancecumulative, balancecumulative_ekuiv, '
    'balance_ratarata, balance_ratarata_ekuiv, '
    'balance_harilalu, balance_harilalu_ekuiv, '
    'trial_balance, trial_balance_ekuiv'
)

# S1 — prepareAccountInstance (CloseDay.py:77-94)
SQL_S1_SIGN_NEG = """
UPDATE transaction.accountinstance a SET balance_sign = -1
WHERE EXISTS (SELECT 1 FROM transaction.account
              WHERE account_code = a.account_code AND account_type IN ('A', 'X'))
  AND balance_sign IS NULL
"""
SQL_S1_SIGN_POS = """
UPDATE transaction.accountinstance a SET balance_sign = 1
WHERE EXISTS (SELECT 1 FROM transaction.account
              WHERE account_code = a.account_code AND account_type IN ('L', 'E', 'I'))
  AND balance_sign IS NULL
"""

# S2 — insertDailyBalance (CloseDay.py:190-226), kecuali instance target CPA (diproses S3).
SQL_S2_INSERT = f"""
INSERT INTO transaction.dailybalance ({_DB_COLS})
SELECT nextval('transaction.seq_dailybalance'), q.accountinstance_id, q.journal_date,
  d.fl_accountingyear, d.fl_accountingperiode, d.periode_code,
  q.debit, q.debit_ekuiv,
  q.credit, q.credit_ekuiv,
  q.balance, q.balance_ekuiv,
  COALESCE(q.lastbalance, 0.0) + SUM(q.balance) OVER (PARTITION BY q.accountinstance_id ORDER BY q.journal_date),
  COALESCE(q.lastbalance_ekuiv, 0.0) + SUM(q.balance_ekuiv) OVER (PARTITION BY q.accountinstance_id ORDER BY q.journal_date),
  0.0, 0.0,
  0.0, 0.0,
  q.balance, q.balance_ekuiv
FROM transaction.accountingday d, (
  SELECT i.accountinstance_id, j.journal_date,
    a.balance AS lastbalance, a.balance_ekuiv AS lastbalance_ekuiv,
    SUM(i.amount_debit) AS debit, SUM(i.amount_debit * i.nilai_kurs) AS debit_ekuiv,
    SUM(i.amount_credit) AS credit, SUM(i.amount_credit * i.nilai_kurs) AS credit_ekuiv,
    SUM((i.amount_credit - i.amount_debit) * a.balance_sign) AS balance,
    SUM((i.amount_credit - i.amount_debit) * a.balance_sign * i.nilai_kurs) AS balance_ekuiv
  FROM transaction.journalitem i
       INNER JOIN transaction.journal j ON i.fl_journal = j.journal_no
       INNER JOIN transaction.accountinstance a ON i.accountinstance_id = a.accountinstance_id
  WHERE j.journal_date >= $1
    AND j.journal_date <= $2
    AND NOT EXISTS (SELECT 1 FROM transaction.accountinstance c
                    WHERE c.fl_cpa_accountinstance = i.accountinstance_id)
  GROUP BY i.accountinstance_id, j.journal_date, a.balance, a.balance_ekuiv
  ) q
WHERE d.datevalue = q.journal_date
"""

# S3 — insertCPADailyBalance (CloseDay.py:269-315) DIGABUNG dengan jurnal langsung ke instance CPA
# (perbaikan bug laten MIGRATION §3.3 #6). Bagian (a) identik legacy; (b) kosong → hasil = legacy.
SQL_S3_INSERT_CPA = f"""
INSERT INTO transaction.dailybalance ({_DB_COLS})
SELECT nextval('transaction.seq_dailybalance'), db.cpa_id,
  db.datevalue, db.fl_accountingyear, db.fl_accountingperiode, db.periode_code,
  db.debit, db.debit_ekuiv, db.credit, db.credit_ekuiv, db.balance, db.balance_ekuiv,
  COALESCE(db.lastbalance, 0.0) + SUM(db.balance) OVER (PARTITION BY db.cpa_id ORDER BY db.datevalue),
  COALESCE(db.lastbalance_ekuiv, 0.0) + SUM(db.balance_ekuiv) OVER (PARTITION BY db.cpa_id ORDER BY db.datevalue),
  db.balance_ratarata, db.balance_ratarata_ekuiv,
  0.0, 0.0,
  db.balance, db.balance_ekuiv
FROM (
  SELECT src.cpa_id, src.datevalue,
    d.periode_code, d.fl_accountingperiode, d.fl_accountingyear,
    aicpa.balance AS lastbalance, aicpa.balance_ekuiv AS lastbalance_ekuiv,
    SUM(src.debit) AS debit, SUM(src.debit_ekuiv) AS debit_ekuiv,
    SUM(src.credit) AS credit, SUM(src.credit_ekuiv) AS credit_ekuiv,
    SUM(src.balance) AS balance, SUM(src.balance_ekuiv) AS balance_ekuiv,
    SUM(src.balance_ratarata) AS balance_ratarata, SUM(src.balance_ratarata_ekuiv) AS balance_ratarata_ekuiv
  FROM (
    -- (a) peserta CPA (akun I/X) — CloseDay.py:287-311
    SELECT ai.fl_cpa_accountinstance AS cpa_id, d1.datevalue,
      d1.debit, d1.debit_ekuiv, d1.credit, d1.credit_ekuiv,
      d1.balance * ai.balance_sign AS balance,
      d1.balance_ekuiv * ai.balance_sign AS balance_ekuiv,
      d1.balance_ratarata * ai.balance_sign AS balance_ratarata,
      d1.balance_ratarata_ekuiv * ai.balance_sign AS balance_ratarata_ekuiv
    FROM transaction.dailybalance d1
      INNER JOIN transaction.accountinstance ai
        ON d1.accountinstance_id = ai.accountinstance_id AND ai.fl_cpa_accountinstance IS NOT NULL
    WHERE d1.datevalue >= $1
      AND d1.datevalue <= $2
    UNION ALL
    -- (b) jurnal langsung ke instance CPA (rumus S2 dengan balance_sign instance CPA)
    SELECT i.accountinstance_id AS cpa_id, j.journal_date AS datevalue,
      i.amount_debit, i.amount_debit * i.nilai_kurs,
      i.amount_credit, i.amount_credit * i.nilai_kurs,
      (i.amount_credit - i.amount_debit) * acpa.balance_sign,
      (i.amount_credit - i.amount_debit) * acpa.balance_sign * i.nilai_kurs,
      0.0, 0.0
    FROM transaction.journalitem i
      INNER JOIN transaction.journal j ON i.fl_journal = j.journal_no
      INNER JOIN transaction.accountinstance acpa ON acpa.accountinstance_id = i.accountinstance_id
    WHERE j.journal_date >= $1
      AND j.journal_date <= $2
      AND EXISTS (SELECT 1 FROM transaction.accountinstance c
                  WHERE c.fl_cpa_accountinstance = i.accountinstance_id)
  ) src
  INNER JOIN transaction.accountingday d ON d.datevalue = src.datevalue
  INNER JOIN transaction.accountinstance aicpa ON aicpa.accountinstance_id = src.cpa_id
  GROUP BY src.cpa_id, src.datevalue, d.periode_code, d.fl_accountingperiode, d.fl_accountingyear,
           aicpa.balance, aicpa.balance_ekuiv
) db
"""

# S4 — updateDailyBalance (CloseDay.py:240-249) + sUpdateCPADailyBalance (:317-328) untuk semua baris
SQL_S4_UPDATE = """
UPDATE transaction.dailybalance db
SET trial_balance = db.balancecumulative
  , trial_balance_ekuiv = db.balancecumulative_ekuiv
  , balance_harilalu = db.balancecumulative - db.balance
  , balance_harilalu_ekuiv = db.balancecumulative_ekuiv - db.balance_ekuiv
WHERE datevalue >= $1
  AND datevalue <= $2
"""

# S5 / D2-D4 — snapshot accountinstance (CloseDay.py:422-512; BackDate.py:9-82).
SQL_SNAPSHOT_DELETE = 'DELETE FROM transaction.snapshot_accountinstance'
SQL_SNAPSHOT_INSERT = """
INSERT INTO transaction.snapshot_accountinstance (
  accountinstance_id, dailybalance_id, balance, balance_ekuiv,
  balance_harilalu, balance_harilalu_ekuiv,
  balance_ratarata, balance_ratarata_ekuiv,
  balancecumulative, balancecumulative_ekuiv,
  trial_balance, trial_balance_ekuiv)
SELECT
  ai.accountinstance_id, dbl.dailybalance_id,
  CASE WHEN dbl.balance IS NULL THEN 0.0 ELSE dbl.balance END,
  CASE WHEN dbl.balance_ekuiv IS NULL THEN 0.0 ELSE dbl.balance_ekuiv END,
  CASE WHEN dbl.balance_harilalu IS NULL THEN 0.0 ELSE dbl.balance_harilalu END,
  CASE WHEN dbl.balance_harilalu_ekuiv IS NULL THEN 0.0 ELSE dbl.balance_harilalu_ekuiv END,
  CASE WHEN dbl.balance_ratarata IS NULL THEN 0.0 ELSE dbl.balance_ratarata END,
  CASE WHEN dbl.balance_ratarata_ekuiv IS NULL THEN 0.0 ELSE dbl.balance_ratarata_ekuiv END,
  CASE WHEN dbl.balancecumulative IS NULL THEN 0.0 ELSE dbl.balancecumulative END,
  CASE WHEN dbl.balancecumulative_ekuiv IS NULL THEN 0.0 ELSE dbl.balancecumulative_ekuiv END,
  CASE WHEN dbl.trial_balance IS NULL THEN 0.0 ELSE dbl.trial_balance END,
  CASE WHEN dbl.trial_balance_ekuiv IS NULL THEN 0.0 ELSE dbl.trial_balance_ekuiv END
FROM transaction.accountinstance ai
  LEFT OUTER JOIN (
    SELECT d1.accountinstance_id, d1.dailybalance_id,
      d1.balance, d1.balance_ekuiv,
      d1.balance_harilalu, d1.balance_harilalu_ekuiv,
      d1.balance_ratarata, d1.balance_ratarata_ekuiv,
      d1.balancecumulative, d1.balancecumulative_ekuiv,
      d1.trial_balance, d1.trial_balance_ekuiv
    FROM transaction.dailybalance d1,
      (SELECT accountinstance_id, MAX(datevalue) AS maxdate
       FROM transaction.dailybalance WHERE datevalue <= $1
       GROUP BY accountinstance_id) d2
    WHERE d1.accountinstance_id = d2.accountinstance_id
      AND d1.datevalue = d2.maxdate) dbl
  ON ai.accountinstance_id = dbl.accountinstance_id
ORDER BY ai.accountinstance_id
"""
SQL_SNAPSHOT_APPLY = """
UPDATE transaction.accountinstance ai SET
    dailybalance_id = q.dailybalance_id
  , dailyprojectbalance_id = NULL
  , periodebalance_id = NULL
  , periodeprojectbalance_id = NULL
  , balance = q.balancecumulative
  , balance_ekuiv = q.balancecumulative_ekuiv
  , balance_harilalu = q.balance_harilalu
  , balance_harilalu_ekuiv = q.balance_harilalu_ekuiv
  , balance_ratarata = q.balance_ratarata
  , balance_ratarata_ekuiv = q.balance_ratarata_ekuiv
  , trial_balance = q.trial_balance
  , trial_balance_ekuiv = q.trial_balance_ekuiv
FROM transaction.snapshot_accountinstance q
WHERE ai.accountinstance_id = q.accountinstance_id
"""

# S6 — PeriodHelper.SetActiveDay (accounting_period.py:62-129)
SQL_SET_ACTIVE_DAY = (
    "UPDATE transaction.accountingday SET periode_status = 'C' WHERE datevalue < $1",
    "UPDATE transaction.accountingday SET periode_status = 'O' WHERE datevalue > $1 AND isworkday = 'T'",
    "UPDATE transaction.accountingday SET periode_status = 'A' WHERE datevalue = $1",
)
SQL_SET_ACTIVE_PERIOD = (
    "UPDATE transaction.accountingperiode SET periode_status = 'C' "
    'WHERE CAST(fl_accountingyear AS INTEGER) * 12 + periode_code < $1',
    "UPDATE transaction.accountingperiode SET periode_status = 'O' "
    'WHERE CAST(fl_accountingyear AS INTEGER) * 12 + periode_code > $1',
)
SQL_SET_ACTIVE_PERIOD_A = (
    "UPDATE transaction.accountingperiode SET periode_status = 'A' "
    'WHERE fl_accountingyear = $1 AND periode_code = $2'
)
SQL_SET_ACTIVE_YEAR = (
    "UPDATE transaction.accountingyear SET periode_status = 'C' WHERE periode_code < $1",
    "UPDATE transaction.accountingyear SET periode_status = 'O' WHERE periode_code > $1",
    "UPDATE transaction.accountingyear SET periode_status = 'A' WHERE periode_code = $1",
)


async def _exec(conn: Any, sql: str, *args: Any) -> str:
    return await conn.execute(sql, *args, timeout=HEAVY_TIMEOUT)


def _rowcount(status: str) -> int:
    try:
        return int(str(status).rsplit(' ', 1)[-1])
    except (TypeError, ValueError):
        return 0


async def snapshot_accountinstance(conn: Any, snapshot_date: date) -> None:
    """S5 (CloseDay.updateAccountInstance) / D2–D4 (BackDate.py:127-140)."""
    await _exec(conn, SQL_SNAPSHOT_DELETE)
    await _exec(conn, SQL_SNAPSHOT_INSERT, ts(snapshot_date))
    await _exec(conn, SQL_SNAPSHOT_APPLY)


async def set_active_day(conn: Any, next_day: date) -> None:
    """S6: SetActiveDay(next) — 9 UPDATE persis legacy."""
    for sql in SQL_SET_ACTIVE_DAY:
        await _exec(conn, sql, ts(next_day))
    calcmonth = next_day.year * 12 + next_day.month
    for sql in SQL_SET_ACTIVE_PERIOD:
        await _exec(conn, sql, calcmonth)
    await _exec(conn, SQL_SET_ACTIVE_PERIOD_A, str(next_day.year), next_day.month)
    for sql in SQL_SET_ACTIVE_YEAR:
        await _exec(conn, sql, str(next_day.year))


async def close_chunk_sql(conn: Any, c_start: date, c_end: date, next_day: date) -> dict:
    """S1–S6 untuk satu chunk, di dalam transaksi `conn` (lock & guard dipanggil caller)."""
    await _exec(conn, SQL_S1_SIGN_NEG)
    await _exec(conn, SQL_S1_SIGN_POS)
    s2 = _rowcount(await _exec(conn, SQL_S2_INSERT, ts(c_start), ts(c_end)))
    s3 = _rowcount(await _exec(conn, SQL_S3_INSERT_CPA, ts(c_start), ts(c_end)))
    await _exec(conn, SQL_S4_UPDATE, ts(c_start), ts(c_end))
    await snapshot_accountinstance(conn, c_end)
    await set_active_day(conn, next_day)
    return {'rows': s2, 'cpa_rows': s3}


# ── Run log (transaction.accounting_close_run) ────────────────────────────────

async def _submission_and_approver(conn: Any, entity_type: str, run_token: str) -> tuple[int | None, str | None]:
    sub = await fetch_one(
        'SELECT id FROM otorisasi.submission WHERE entity_type = $1 '
        "AND payload->>'run_token' = $2 ORDER BY id DESC LIMIT 1",
        entity_type, run_token, conn=conn,
    )
    if not sub:
        return None, None
    appr = await fetch_one(
        "SELECT authorizer_id FROM otorisasi.approval_log WHERE submission_id = $1 AND status = 'APPROVED' "
        'ORDER BY id DESC LIMIT 1',
        int(sub['id']), conn=conn,
    )
    return int(sub['id']), (appr['authorizer_id'] if appr else None)


async def _mark_run_failed(run_token: str, message: str) -> None:
    try:
        async with transaction() as conn:
            await conn.execute(
                f"UPDATE {RUN_TABLE} SET status = 'FAILED', error = $2, heartbeat_at = NOW() "
                "WHERE run_token = CAST($1 AS UUID) AND status <> 'DONE'",
                run_token, message[:500],
            )
    except Exception:  # noqa: BLE001
        logger.exception('accounting_close_run %s: gagal menandai FAILED', run_token)


async def _heartbeat_submission(submission_id: int | None) -> None:
    """S8: cegah sweeper (15 menit) menandai PERLU_CEK_MANUAL di tengah proses."""
    if submission_id is None:
        return
    try:
        async with transaction() as conn:
            await conn.execute(
                "UPDATE otorisasi.submission SET updated_at = NOW() WHERE id = $1 AND status = 'PROCESSING'",
                submission_id,
            )
    except Exception:  # noqa: BLE001
        logger.exception('heartbeat submission %s gagal', submission_id)


# ── Dispatcher Tutup Buku ─────────────────────────────────────────────────────

async def _prepare_close_run(
    run_token: str, process_date: date, expected: date, notes: str | None, user_id: str,
) -> tuple[dict, list[tuple[date, date]] | None]:
    """Persiapan (transaksi terpisah): upsert run, resume rule, V1–V6, rencana chunk.

    Return (run, chunks). chunks None = run sudah selesai (idempoten)."""
    async with transaction() as conn:
        await acquire_close_lock(conn)
        _require_enabled()
        sub_id, approver = await _submission_and_approver(conn, ENTITY_CLOSE, run_token)
        active = await service.get_active_date(conn)
        run = await fetch_one(
            f'SELECT id, action, status, from_date, process_date, last_done_date, chunks_done '
            f'FROM {RUN_TABLE} WHERE run_token = CAST($1 AS UUID) FOR UPDATE',
            run_token, conn=conn,
        )
        if run is None:
            if active != expected:  # V3
                raise ActiveDateChangedError(active)
            run = await fetch_one(
                f'INSERT INTO {RUN_TABLE} (run_token, action, submission_id, from_date, process_date, '
                "  status, notes, inputer_id, approver_id, heartbeat_at) "
                "VALUES (CAST($1 AS UUID), 'CLOSE', $2, $3, $4, 'RUNNING', $5, $6, $7, NOW()) "
                'ON CONFLICT (run_token) DO NOTHING '
                'RETURNING id, action, status, from_date, process_date, last_done_date, chunks_done',
                run_token, sub_id, active, process_date, notes, user_id[:30],
                (approver or None) and approver[:30], conn=conn,
            )
            if run is None:
                raise ValueError('Run tutup buku sedang dibuat proses lain; coba lagi')
        else:
            if run['action'] != 'CLOSE' or as_date(run['process_date']) != process_date:
                raise ValueError('run_token tidak cocok dengan pengajuan Tutup Buku')
            last_done = as_date(run['last_done_date'])
            if run['status'] == 'DONE':
                return dict(run), None
            if last_done == process_date:
                # chunk terakhir sudah commit, hanya status run yang belum DONE
                await conn.execute(
                    f"UPDATE {RUN_TABLE} SET status = 'DONE', error = NULL, finished_at = NOW() WHERE id = $1",
                    run['id'],
                )
                return dict(run), None
            # Resume rule: hari aktif = expected ATAU = hari kerja setelah last_done_date.
            resumed_ok = active == expected
            if not resumed_ok and last_done is not None:
                cal = await service.read_calendar(conn, last_done)
                resumed_ok = active == service.next_workday_after(cal, last_done)
            if not resumed_ok:
                raise ActiveDateChangedError(active)
            await conn.execute(
                f"UPDATE {RUN_TABLE} SET status = 'RUNNING', error = NULL, heartbeat_at = NOW(), "
                '  approver_id = COALESCE($2, approver_id), submission_id = COALESCE(submission_id, $3) '
                'WHERE id = $1',
                run['id'], (approver or None) and approver[:30], sub_id,
            )
        chunks, _ = await validate_close(conn, active, process_date, today=service.today_wib())
        await conn.execute(
            f'UPDATE {RUN_TABLE} SET chunks_total = chunks_done + $2 WHERE id = $1',
            run['id'], len(chunks),
        )
        run = dict(run)
        run['submission_id'] = sub_id
        return run, chunks


async def _close_one_chunk(run_id: int, c_start: date, c_end: date) -> dict:
    async with transaction() as conn:
        await acquire_close_lock(conn)  # S0
        _require_enabled()
        active = await service.get_active_date(conn, for_update=True)  # S0b
        if active != c_start:
            raise ValueError(
                f'Hari aktif {fmt(active)} tidak sesuai awal chunk {fmt(c_start)}; proses dihentikan'
            )
        exists = await conn.fetchrow(  # S0c
            'SELECT 1 AS x FROM transaction.dailybalance WHERE datevalue >= $1 LIMIT 1',
            ts(c_start), timeout=HEAVY_TIMEOUT,
        )
        if exists:
            raise ValueError(f'Daily balance untuk tanggal ≥ {fmt(c_start)} sudah ada')
        issues = await _precheck.precheck_close(conn, c_start, c_end)  # S0d (CloseDay.py:51-55)
        if _precheck.has_errors(issues):
            raise ValueError(f'Precheck gagal: {_precheck.first_error_message(issues)}')
        cal = await service.read_calendar(conn, c_end)
        next_day = service.next_workday_after(cal, c_end)  # NextWorkDay (accounting_period.py:219-225)
        if next_day is None:
            raise ValueError(
                f'Tidak ada hari kerja berikutnya setelah {fmt(c_end)}. '
                f'Buat tahun akuntansi {c_end.year + 1} terlebih dahulu.'
            )
        stats = await close_chunk_sql(conn, c_start, c_end, next_day)  # S1–S6
        await conn.execute(  # S7
            f'UPDATE {RUN_TABLE} SET last_done_date = $2, chunks_done = chunks_done + 1, '
            'heartbeat_at = NOW() WHERE id = $1',
            run_id, c_end,
        )
        stats['next_day'] = next_day
        return stats


async def dispatch_close_day(payload: dict, user_id: str, branch_code: str) -> int:
    """Tutup Buku [hari aktif, process_date] per chunk bulanan (satu transaksi + lock K per chunk)."""
    del branch_code  # data global
    _require_enabled()  # V0
    src = dict(payload or {})
    run_token = _parse_run_token(src)
    process_date, expected, notes = canonical_close_payload(src)
    actor = require_actor(user_id, 'user_id')

    try:
        run, chunks = await _prepare_close_run(run_token, process_date, expected, notes, actor)
    except Exception as e:  # noqa: BLE001 — jangan biarkan run resume tertinggal RUNNING (review N5)
        await _mark_run_failed(run_token, safe_error(e))
        raise
    run_id = int(run['id'])
    if chunks is None:
        return run_id
    sub_id = run.get('submission_id')
    try:
        for c_start, c_end in chunks:
            t0 = time.monotonic()
            stats = await _close_one_chunk(run_id, c_start, c_end)
            logger.info(
                'accounting_close_run %s: chunk %s..%s selesai (%s baris, %s baris CPA) %.1f dtk',
                run_id, c_start, c_end, stats['rows'], stats['cpa_rows'], time.monotonic() - t0,
            )
            await _heartbeat_submission(sub_id)  # S8
        async with transaction() as conn:
            await conn.execute(
                f"UPDATE {RUN_TABLE} SET status = 'DONE', error = NULL, finished_at = NOW(), "
                'heartbeat_at = NOW() WHERE id = $1',
                run_id,
            )
    except Exception as e:  # noqa: BLE001
        await _mark_run_failed(run_token, safe_error(e))
        raise
    return run_id


# ── Dispatcher BackDate ───────────────────────────────────────────────────────

SQL_BACKDATE_DELETE_DB = 'DELETE FROM transaction.dailybalance WHERE datevalue > $1'
SQL_BACKDATE_DELETE_DPB = 'DELETE FROM transaction.dailyprojectbalance WHERE datevalue > $1'
# D6 (BackDate.py:150-155)
SQL_BACKDATE_DAY = (
    "UPDATE transaction.accountingday SET periode_status = 'O' "
    "WHERE ((periode_status = 'C' AND isworkday = 'T') OR periode_status = 'A') AND datevalue > $1",
    "UPDATE transaction.accountingday SET periode_status = 'A' WHERE datevalue = $1",
)
# D7 (BackDate.py:157-162)
SQL_BACKDATE_PERIOD = (
    "UPDATE transaction.accountingperiode SET periode_status = 'O' "
    'WHERE (periode_code > $1 AND fl_accountingyear = $2) OR (fl_accountingyear > $2)',
    "UPDATE transaction.accountingperiode SET periode_status = 'A' "
    'WHERE periode_code = $1 AND fl_accountingyear = $2',
)
# D8 (BackDate.py:164-168)
SQL_BACKDATE_YEAR = (
    "UPDATE transaction.accountingyear SET periode_status = 'O' WHERE periode_code > $1",
    "UPDATE transaction.accountingyear SET periode_status = 'A' WHERE periode_code = $1",
)


async def backdate_sql(conn: Any, process_date: date) -> dict:
    """D2–D8 (BackDate.doProcess) di dalam transaksi `conn`."""
    snapshot = process_date - timedelta(days=1)  # BackDate.py:116
    await snapshot_accountinstance(conn, snapshot)  # D2–D4
    deleted = _rowcount(await _exec(conn, SQL_BACKDATE_DELETE_DB, ts(snapshot)))  # D5
    await _exec(conn, SQL_BACKDATE_DELETE_DPB, ts(snapshot))
    for sql in SQL_BACKDATE_DAY:  # D6
        await _exec(conn, sql, ts(process_date))
    for sql in SQL_BACKDATE_PERIOD:  # D7
        await _exec(conn, sql, process_date.month, str(process_date.year))
    for sql in SQL_BACKDATE_YEAR:  # D8
        await _exec(conn, sql, str(process_date.year))
    return {'deleted': deleted}


async def dispatch_backdate(payload: dict, user_id: str, branch_code: str) -> int:
    """BackDate ke X dalam SATU transaksi (lock K). Return accounting_close_run.id."""
    del branch_code
    _require_enabled()  # B0
    src = dict(payload or {})
    run_token = _parse_run_token(src)
    process_date, expected, reason = canonical_backdate_payload(src)
    actor = require_actor(user_id, 'user_id')
    try:
        async with transaction() as conn:
            await acquire_close_lock(conn)  # D0
            _require_enabled()
            done = await fetch_one(
                f"SELECT id FROM {RUN_TABLE} WHERE run_token = CAST($1 AS UUID) AND status = 'DONE'",
                run_token, conn=conn,
            )
            if done:
                return int(done['id'])
            active = await service.get_active_date(conn, for_update=True)
            if active != expected:  # B2
                raise ActiveDateChangedError(active)
            await validate_backdate(conn, active, process_date, today=service.today_wib())
            sub_id, approver = await _submission_and_approver(conn, ENTITY_BACKDATE, run_token)
            run = await fetch_one(  # D1
                f'INSERT INTO {RUN_TABLE} (run_token, action, submission_id, from_date, process_date, '
                '  chunks_total, status, notes, inputer_id, approver_id, heartbeat_at) '
                "VALUES (CAST($1 AS UUID), 'BACKDATE', $2, $3, $4, 1, 'RUNNING', $5, $6, $7, NOW()) "
                'ON CONFLICT (run_token) DO UPDATE SET status = EXCLUDED.status, error = NULL, '
                '  from_date = EXCLUDED.from_date, approver_id = EXCLUDED.approver_id, '
                '  heartbeat_at = NOW() '
                'RETURNING id',
                run_token, sub_id, active, process_date, reason, actor[:30],
                (approver or None) and approver[:30], conn=conn,
            )
            stats = await backdate_sql(conn, process_date)  # D2–D8
            await conn.execute(  # D9
                f"UPDATE {RUN_TABLE} SET status = 'DONE', last_done_date = $2, chunks_done = 1, "
                'finished_at = NOW(), heartbeat_at = NOW() WHERE id = $1',
                run['id'], process_date,
            )
        logger.info(
            'accounting_close_run %s: BackDate ke %s selesai (%s baris dailybalance dihapus)',
            run['id'], process_date, stats['deleted'],
        )
        return int(run['id'])
    except Exception as e:  # noqa: BLE001
        await _record_backdate_failure(run_token, process_date, reason, actor, safe_error(e))
        raise


async def _record_backdate_failure(
    run_token: str, process_date: date, reason: str, actor: str, message: str,
) -> None:
    """Transaksi BackDate ter-rollback → catat run FAILED terpisah (audit)."""
    try:
        async with transaction() as conn:
            if not await service.run_table_exists(conn):
                return
            active_rows = await service.read_active_dates(conn)
            from_date = active_rows[0] if len(active_rows) == 1 else process_date
            await conn.execute(
                f'INSERT INTO {RUN_TABLE} (run_token, action, from_date, process_date, status, error, '
                '  notes, inputer_id, heartbeat_at) '
                "VALUES (CAST($1 AS UUID), 'BACKDATE', $2, $3, 'FAILED', $4, $5, $6, NOW()) "
                "ON CONFLICT (run_token) DO UPDATE SET status = 'FAILED', error = EXCLUDED.error, "
                '  heartbeat_at = NOW() '
                f"WHERE {RUN_TABLE}.status <> 'DONE'",
                run_token, from_date, process_date, message[:500], reason, actor[:30],
            )
    except Exception:  # noqa: BLE001
        logger.exception('accounting_close_run %s: gagal mencatat FAILED', run_token)
