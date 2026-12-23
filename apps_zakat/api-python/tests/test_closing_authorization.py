"""Tutup Buku & BackDate: kanonisasi, guard submit, dispatcher, registry & precheck extractor (DB di-mock)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta

import pytest
from fastapi import HTTPException

from app.modules.finance.closing import authorization as auth
from app.modules.finance.closing import precheck as pc
from app.modules.finance.closing import service
from app.modules.finance.monitoring.authorization import service as otorisasi_service
from app.shared.config import settings

TOKEN = '11111111-2222-4333-8444-555555555555'


def _cal(start: date, end: date, holidays=frozenset()):
    out, d = [], start
    while d <= end:
        out.append((d, d not in holidays))
        d += timedelta(days=1)
    return out


class FakeConn:
    def __init__(self, db: 'FakeDB'):
        self.db = db

    async def execute(self, sql, *args, timeout=None):
        self.db.executed.append((' '.join(sql.split()), args))
        if self.db.fail_on and self.db.fail_on in sql:
            raise RuntimeError('boom')
        # simulasi SetActiveDay: hari aktif pindah
        if "SET periode_status = 'A' WHERE datevalue = $1" in sql and 'accountingday' in sql:
            self.db.active = args[0].date()
        if sql.lstrip().startswith('INSERT'):
            return 'INSERT 0 3'
        if sql.lstrip().startswith('DELETE'):
            return 'DELETE 7'
        return 'UPDATE 1'

    async def fetchrow(self, sql, *args, timeout=None):
        self.db.fetched.append((' '.join(sql.split()), args))
        if 'COUNT(*) AS n FROM transaction.dailybalance' in sql:
            return {'n': 42}
        if 'FROM transaction.dailybalance WHERE datevalue >= $1 LIMIT 1' in sql:
            return {'x': 1} if self.db.dailybalance_exists else None
        return None


class FakeDB:
    def __init__(self, monkeypatch):
        self.executed: list = []
        self.fetched: list = []
        self.tx_commits = 0
        self.tx_rollbacks = 0
        self.active = date(2026, 1, 1)
        self.today = date(2026, 12, 9)
        self.calendar = _cal(date(2025, 12, 1), date(2027, 12, 31), {date(2026, 12, 25)})
        self.hold_id = None
        self.issues: list = []
        self.run = None  # baris accounting_close_run (dict) atau None
        self.dailybalance_exists = False
        self.fail_on = None
        self.precheck_calls: list = []
        settings.accounting_close_enabled = True

        db = self

        @asynccontextmanager
        async def fake_tx():
            try:
                yield FakeConn(db)
            except BaseException:
                db.tx_rollbacks += 1
                raise
            db.tx_commits += 1

        async def fetch_one(sql, *args, conn=None):
            s = ' '.join(sql.split())
            db.fetched.append((s, args))
            if 'FROM otorisasi.submission s WHERE s.entity_type = ANY' in s:
                return {'id': db.hold_id} if db.hold_id else None
            if "payload->>'run_token' = $2" in s:
                return {'id': 77}
            if 'approval_log' in s:
                return {'authorizer_id': 'ADM'}
            if s.startswith('SELECT id, action, status') and 'FOR UPDATE' in s:
                return dict(db.run) if db.run else None
            if s.startswith('INSERT INTO transaction.accounting_close_run') and "'CLOSE'" in s:
                db.run = {'id': 5, 'action': 'CLOSE', 'status': 'RUNNING', 'from_date': args[2],
                          'process_date': args[3], 'last_done_date': None, 'chunks_done': 0}
                return dict(db.run)
            if s.startswith('INSERT INTO transaction.accounting_close_run'):
                return {'id': 9}
            if "status = 'DONE'" in s and s.startswith('SELECT id FROM'):
                return None
            raise AssertionError(f'unexpected fetch_one: {s}')

        async def get_active_date(conn=None, *, for_update=False):
            return db.active

        async def read_active_dates(conn=None, *, for_update=False):
            return [db.active]

        async def read_day(conn, d):
            for day, workday in db.calendar:
                if day == d:
                    return {'periode_status': 'O', 'isworkday': 'T' if workday else 'F'}
            return None

        async def read_calendar(conn, from_date):
            return [c for c in db.calendar if c[0] >= from_date]

        async def precheck_close(conn, from_date, process_date):
            db.precheck_calls.append((from_date, process_date))
            return list(db.issues)

        async def run_table_exists(conn=None):
            return True

        monkeypatch.setattr(auth, 'transaction', fake_tx)
        monkeypatch.setattr(auth, 'fetch_one', fetch_one)
        monkeypatch.setattr(service, 'get_active_date', get_active_date)
        monkeypatch.setattr(service, 'read_active_dates', read_active_dates)
        monkeypatch.setattr(service, 'read_day', read_day)
        monkeypatch.setattr(service, 'read_calendar', read_calendar)
        monkeypatch.setattr(service, 'today_wib', lambda: db.today)
        monkeypatch.setattr(service, 'run_table_exists', run_table_exists)
        monkeypatch.setattr(pc, 'precheck_close', precheck_close)

    def sqls(self) -> list[str]:
        return [s for s, _ in self.executed]


@pytest.fixture
def db(monkeypatch):
    original = settings.accounting_close_enabled
    fake = FakeDB(monkeypatch)
    yield fake
    settings.accounting_close_enabled = original


def close_payload(**kw):
    p = {'action': 'close_day', 'process_date': '2026-01-31', 'expected_active_date': '2026-01-01',
         'notes': ' Tutup Januari '}
    p.update(kw)
    return p


def backdate_payload(**kw):
    p = {'action': 'backdate', 'process_date': '2026-01-15', 'expected_active_date': '2026-02-01',
         'reason': 'Koreksi jurnal salah posting 15-01'}
    p.update(kw)
    return p


async def _run_guard(guard, payload, exclude=None):
    async with guard(payload, '001', exclude):
        pass
    return payload


# ── Kanonisasi ────────────────────────────────────────────────────────────────

def test_canonical_close_strips_foreign_keys():
    p = close_payload(user_id='X', branch_code='002', run_token='evil', summary={'a': 1}, extra=1)
    pd, exp, notes = auth.canonical_close_payload(p)
    assert (pd, exp, notes) == (date(2026, 1, 31), date(2026, 1, 1), 'Tutup Januari')
    assert p == {'action': 'close_day', 'process_date': '2026-01-31',
                 'expected_active_date': '2026-01-01', 'notes': 'Tutup Januari'}


@pytest.mark.parametrize('bad', [
    {'process_date': '31-01-2026'}, {'process_date': None}, {'expected_active_date': 'x'},
    {'notes': 'x' * 201}, {'notes': 5}, {'action': 'backdate'},
])
def test_canonical_close_rejects(bad):
    with pytest.raises(ValueError):
        auth.canonical_close_payload(close_payload(**bad))


@pytest.mark.parametrize('reason', [None, '', '   pendek  ', 'x' * 201, 123])
def test_canonical_backdate_reason_required(reason):
    with pytest.raises(ValueError):
        auth.canonical_backdate_payload(backdate_payload(reason=reason))


def test_canonical_backdate_strips_foreign_keys():
    p = backdate_payload(user_id='X', summary={}, run_token=TOKEN, reason='  Koreksi posting ganda  ')
    auth.canonical_backdate_payload(p)
    assert p == {'action': 'backdate', 'process_date': '2026-01-15',
                 'expected_active_date': '2026-02-01', 'reason': 'Koreksi posting ganda'}


# ── Guard Tutup Buku ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_close_guard_disabled_409(db):
    settings.accounting_close_enabled = False
    with pytest.raises(HTTPException) as ei:
        await _run_guard(auth.close_day_submit_guard, close_payload())
    assert ei.value.status_code == 409
    assert 'dinonaktifkan' in ei.value.detail


@pytest.mark.asyncio
async def test_close_guard_disabled_when_period_check_off_409(db):
    """Security review N4: tanpa cek periode, Tutup Buku tidak boleh jalan."""
    original = settings.accounting_period_check_enabled
    settings.accounting_period_check_enabled = False
    try:
        with pytest.raises(HTTPException) as ei:
            await _run_guard(auth.close_day_submit_guard, close_payload())
        assert ei.value.status_code == 409
        with pytest.raises(auth.ClosingDisabledError):
            await auth.dispatch_close_day(close_payload(run_token='00000000-0000-4000-8000-000000000001'), 'ADMX', '001')
    finally:
        settings.accounting_period_check_enabled = original


@pytest.mark.asyncio
async def test_close_guard_stamps_run_token_and_summary(db):
    p = await _run_guard(auth.close_day_submit_guard, close_payload(run_token='evil', summary={'x': 1}))
    assert p['run_token'] != 'evil' and len(p['run_token']) == 36
    assert p['summary'] == {
        'from_date': '2026-01-01', 'last_closed_date': '2025-12-31', 'day_count': 31,
        'chunk_count': 1, 'next_active_date': '2026-02-01',
    }
    assert set(p) == {'action', 'process_date', 'expected_active_date', 'notes', 'run_token', 'summary'}
    assert db.precheck_calls == [(date(2026, 1, 1), date(2026, 1, 31))]
    assert any('acc_close:submit' in str(a) for _, a in db.executed)


@pytest.mark.asyncio
async def test_close_guard_hold_409(db):
    db.hold_id = 120
    with pytest.raises(HTTPException) as ei:
        await _run_guard(auth.close_day_submit_guard, close_payload())
    assert ei.value.status_code == 409 and '#120' in ei.value.detail


@pytest.mark.asyncio
async def test_close_guard_expected_active_changed_409(db):
    db.active = date(2026, 1, 2)
    with pytest.raises(HTTPException) as ei:
        await _run_guard(auth.close_day_submit_guard, close_payload())
    assert ei.value.status_code == 409 and '02-01-2026' in ei.value.detail


@pytest.mark.asyncio
@pytest.mark.parametrize('pd,msg', [
    ('2025-12-31', 'lebih besar dari tanggal tutup buku terakhir (31-12-2025)'),  # V4
    ('2026-12-10', 'tidak boleh lebih besar dari tanggal hari ini'),  # V5
    ('2030-01-01', 'tidak ada di kalender'),  # V1
])
async def test_close_guard_422_rules(db, pd, msg):
    db.calendar = _cal(date(2025, 12, 1), date(2027, 12, 31))
    with pytest.raises(HTTPException) as ei:
        await _run_guard(auth.close_day_submit_guard, close_payload(process_date=pd))
    assert ei.value.status_code == 422 and msg in ei.value.detail


@pytest.mark.asyncio
async def test_close_guard_v6_next_year_missing(db):
    db.calendar = _cal(date(2025, 12, 1), date(2026, 1, 31))
    with pytest.raises(HTTPException) as ei:
        await _run_guard(auth.close_day_submit_guard, close_payload())
    assert ei.value.status_code == 422 and 'Buat tahun akuntansi 2027' in ei.value.detail


@pytest.mark.asyncio
async def test_close_guard_precheck_error_422(db):
    db.issues = [
        {'code': 'INSTANCE_SIGN_NULL', 'severity': 'info', 'message': 'info', 'count': 1, 'samples': []},
        {'code': 'TXN_WITHOUT_JOURNAL', 'severity': 'error', 'message': 'Masih ada transaksi', 'count': 2,
         'samples': []},
    ]
    with pytest.raises(HTTPException) as ei:
        await _run_guard(auth.close_day_submit_guard, close_payload())
    assert ei.value.status_code == 422
    assert ei.value.detail == 'Masih ada transaksi (lihat Periksa)'


@pytest.mark.asyncio
async def test_close_guard_info_issue_does_not_block(db):
    db.issues = [{'code': 'INSTANCE_SIGN_NULL', 'severity': 'info', 'message': 'i', 'count': 1, 'samples': []}]
    p = await _run_guard(auth.close_day_submit_guard, close_payload())
    assert 'run_token' in p


# ── Guard BackDate ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_backdate_guard_disabled_409(db):
    settings.accounting_close_enabled = False
    with pytest.raises(HTTPException) as ei:
        await _run_guard(auth.backdate_submit_guard, backdate_payload())
    assert ei.value.status_code == 409


@pytest.mark.asyncio
async def test_backdate_guard_stamps_summary(db):
    db.active = date(2026, 2, 1)
    p = await _run_guard(auth.backdate_submit_guard, backdate_payload(summary={'hack': 1}))
    assert p['summary'] == {
        'last_closed_date': '2026-01-31', 'snapshot_date': '2026-01-14',
        'dailybalance_rows_deleted': 42, 'days_reopened': 17,
    }
    assert len(p['run_token']) == 36


@pytest.mark.asyncio
async def test_backdate_guard_reason_422(db):
    db.active = date(2026, 2, 1)
    with pytest.raises(HTTPException) as ei:
        await _run_guard(auth.backdate_submit_guard, backdate_payload(reason='singkat'))
    assert ei.value.status_code == 422 and 'minimal 10 karakter' in ei.value.detail


@pytest.mark.asyncio
@pytest.mark.parametrize('active,pd,today,holiday,msg', [
    (date(2026, 2, 1), '2026-02-01', date(2026, 12, 9), None, 'lebih kecil atau sama'),  # B3
    (date(2026, 2, 1), '2026-01-15', date(2026, 1, 10), None, 'tidak boleh lebih besar'),  # B4
    (date(2026, 2, 1), '2026-01-15', date(2026, 12, 9), date(2026, 1, 15), 'harus hari kerja'),  # B7
])
async def test_backdate_guard_rules(db, active, pd, today, holiday, msg):
    db.active, db.today = active, today
    if holiday:
        db.calendar = _cal(date(2025, 12, 1), date(2027, 12, 31), {holiday})
    with pytest.raises(HTTPException) as ei:
        await _run_guard(auth.backdate_submit_guard,
                         backdate_payload(process_date=pd, expected_active_date=active.isoformat()))
    assert ei.value.status_code == 422 and msg in ei.value.detail


@pytest.mark.asyncio
async def test_backdate_guard_expected_active_409_and_hold_409(db):
    db.active = date(2026, 2, 2)
    with pytest.raises(HTTPException) as ei:
        await _run_guard(auth.backdate_submit_guard, backdate_payload())
    assert ei.value.status_code == 409
    db.active, db.hold_id = date(2026, 2, 1), 5
    with pytest.raises(HTTPException) as ei:
        await _run_guard(auth.backdate_submit_guard, backdate_payload())
    assert ei.value.status_code == 409 and '#5' in ei.value.detail


# ── Dispatcher Tutup Buku ─────────────────────────────────────────────────────

def stamped_close(**kw):
    p = close_payload(**kw)
    p['run_token'] = TOKEN
    return p


@pytest.mark.asyncio
async def test_dispatch_close_disabled(db):
    settings.accounting_close_enabled = False
    with pytest.raises(auth.ClosingDisabledError):
        await auth.dispatch_close_day(stamped_close(), 'SPV', '001')
    assert db.executed == []


@pytest.mark.asyncio
async def test_dispatch_close_requires_run_token(db):
    with pytest.raises(ValueError, match='run_token'):
        await auth.dispatch_close_day(close_payload(), 'SPV', '001')


@pytest.mark.asyncio
async def test_dispatch_close_one_month_runs_all_steps(db):
    run_id = await auth.dispatch_close_day(stamped_close(), 'SPV', '001')
    assert run_id == 5
    sqls = db.sqls()
    # urutan langkah S0..S7 pada satu chunk
    idx = {name: next(i for i, s in enumerate(sqls) if marker in s) for name, marker in [
        ('lock', 'pg_advisory_xact_lock(hashtext($1))'),
        ('s1', 'SET balance_sign = -1'),
        ('s2', 'INSERT INTO transaction.dailybalance'),
        ('s4', 'SET trial_balance = db.balancecumulative'),
        ('s5del', 'DELETE FROM transaction.snapshot_accountinstance'),
        ('s5ins', 'INSERT INTO transaction.snapshot_accountinstance'),
        ('s5upd', 'UPDATE transaction.accountinstance ai SET'),
        ('s6', "UPDATE transaction.accountingday SET periode_status = 'C'"),
        ('s7', 'SET last_done_date'),
    ]}
    order = ['lock', 's1', 's2', 's4', 's5del', 's5ins', 's5upd', 's6', 's7']
    assert [idx[k] for k in order] == sorted(idx[k] for k in order)
    assert sum('INSERT INTO transaction.dailybalance' in s for s in sqls) == 2  # S2 + S3 (CPA)
    assert db.active == date(2026, 2, 1)
    assert db.precheck_calls == [(date(2026, 1, 1), date(2026, 1, 31))]
    assert any("status = 'DONE'" in s for s in sqls)
    assert any('UPDATE otorisasi.submission SET updated_at = NOW()' in s for s in sqls)  # S8
    # lock K exclusive dengan nama kontrak
    assert any(a == ('isf:accounting_close',) for s, a in db.executed if 'pg_advisory_xact_lock(' in s)
    # tidak ada '::' cast di SQL yang dijalankan
    assert not any('::' in s for s in sqls)


@pytest.mark.asyncio
async def test_dispatch_close_multi_month_chunks(db):
    run_id = await auth.dispatch_close_day(stamped_close(process_date='2026-03-15'), 'SPV', '001')
    assert run_id == 5
    assert db.precheck_calls == [
        (date(2026, 1, 1), date(2026, 1, 31)),
        (date(2026, 2, 1), date(2026, 2, 28)),
        (date(2026, 3, 1), date(2026, 3, 15)),
    ]
    assert db.active == date(2026, 3, 16)
    assert sum('SET last_done_date' in s for s in db.sqls()) == 3


@pytest.mark.asyncio
async def test_dispatch_close_expected_active_mismatch(db):
    db.active = date(2026, 1, 5)
    with pytest.raises(auth.ActiveDateChangedError):
        await auth.dispatch_close_day(stamped_close(), 'SPV', '001')
    assert not any('INSERT INTO transaction.dailybalance' in s for s in db.sqls())


@pytest.mark.asyncio
async def test_dispatch_close_dailybalance_guard(db):
    db.dailybalance_exists = True
    with pytest.raises(ValueError, match='Daily balance'):
        await auth.dispatch_close_day(stamped_close(), 'SPV', '001')
    assert any("SET status = 'FAILED'" in s for s in db.sqls())


@pytest.mark.asyncio
async def test_dispatch_close_precheck_error_marks_failed(db):
    db.issues = [{'code': 'X', 'severity': 'error', 'message': 'Ada masalah', 'count': 1, 'samples': []}]
    with pytest.raises(ValueError, match='Precheck gagal: Ada masalah'):
        await auth.dispatch_close_day(stamped_close(), 'SPV', '001')
    assert not any('INSERT INTO transaction.dailybalance' in s for s in db.sqls())
    assert any("SET status = 'FAILED'" in s for s in db.sqls())


@pytest.mark.asyncio
async def test_dispatch_close_sql_failure_rolls_back_chunk_and_marks_failed(db):
    db.fail_on = 'INSERT INTO transaction.snapshot_accountinstance'
    with pytest.raises(RuntimeError):
        await auth.dispatch_close_day(stamped_close(), 'SPV', '001')
    assert db.tx_rollbacks >= 1
    failed = [a for s, a in db.executed if "SET status = 'FAILED'" in s]
    assert failed and failed[0][0] == TOKEN
    assert failed[0][1] == 'Terjadi kesalahan pada server. Silakan coba lagi atau hubungi administrator.'


@pytest.mark.asyncio
async def test_dispatch_close_resume_after_partial(db):
    # chunk Januari sudah commit sebelumnya → hari aktif 2026-02-01, run FAILED last_done 01-31
    db.active = date(2026, 2, 1)
    db.run = {'id': 5, 'action': 'CLOSE', 'status': 'FAILED', 'from_date': date(2026, 1, 1),
              'process_date': date(2026, 3, 15), 'last_done_date': date(2026, 1, 31), 'chunks_done': 1}
    run_id = await auth.dispatch_close_day(stamped_close(process_date='2026-03-15'), 'SPV', '001')
    assert run_id == 5
    assert db.precheck_calls == [
        (date(2026, 2, 1), date(2026, 2, 28)),
        (date(2026, 3, 1), date(2026, 3, 15)),
    ]
    assert any("SET status = 'RUNNING'" in s for s in db.sqls())


@pytest.mark.asyncio
async def test_dispatch_close_resume_rejected_when_active_moved_elsewhere(db):
    db.active = date(2026, 2, 10)
    db.run = {'id': 5, 'action': 'CLOSE', 'status': 'FAILED', 'from_date': date(2026, 1, 1),
              'process_date': date(2026, 3, 15), 'last_done_date': date(2026, 1, 31), 'chunks_done': 1}
    with pytest.raises(auth.ActiveDateChangedError):
        await auth.dispatch_close_day(stamped_close(process_date='2026-03-15'), 'SPV', '001')


@pytest.mark.asyncio
async def test_dispatch_close_done_run_is_idempotent(db):
    db.run = {'id': 5, 'action': 'CLOSE', 'status': 'DONE', 'from_date': date(2026, 1, 1),
              'process_date': date(2026, 1, 31), 'last_done_date': date(2026, 1, 31), 'chunks_done': 1}
    db.active = date(2026, 2, 1)
    assert await auth.dispatch_close_day(stamped_close(), 'SPV', '001') == 5
    assert not any('INSERT INTO transaction.dailybalance' in s for s in db.sqls())


# ── Dispatcher BackDate ───────────────────────────────────────────────────────

def stamped_backdate(**kw):
    p = backdate_payload(**kw)
    p['run_token'] = TOKEN
    return p


@pytest.mark.asyncio
async def test_dispatch_backdate_steps(db):
    db.active = date(2026, 2, 1)
    run_id = await auth.dispatch_backdate(stamped_backdate(), 'SPV', '001')
    assert run_id == 9
    sqls = db.sqls()
    snap = [a for s, a in db.executed if 'INSERT INTO transaction.snapshot_accountinstance' in s]
    assert snap == [(datetime(2026, 1, 14),)]
    deleted = [a for s, a in db.executed if s.startswith('DELETE FROM transaction.dailybalance')]
    assert deleted == [(datetime(2026, 1, 14),)]
    assert any(s.startswith('DELETE FROM transaction.dailyprojectbalance') for s in sqls)
    assert db.active == date(2026, 1, 15)
    period = [a for s, a in db.executed if 'UPDATE transaction.accountingperiode' in s]
    assert period == [(1, '2026'), (1, '2026')]
    year = [a for s, a in db.executed if 'UPDATE transaction.accountingyear' in s]
    assert year == [('2026',), ('2026',)]
    assert any("SET status = 'DONE'" in s for s in sqls)
    assert not any('journal' in s and 'DELETE' in s for s in sqls)  # tidak menyentuh jurnal
    assert not any('::' in s for s in sqls)


@pytest.mark.asyncio
async def test_dispatch_backdate_disabled_and_rules(db):
    settings.accounting_close_enabled = False
    with pytest.raises(auth.ClosingDisabledError):
        await auth.dispatch_backdate(stamped_backdate(), 'SPV', '001')
    settings.accounting_close_enabled = True
    db.active = date(2026, 1, 10)  # B2: expected 2026-02-01
    with pytest.raises(auth.ActiveDateChangedError):
        await auth.dispatch_backdate(stamped_backdate(), 'SPV', '001')
    db.active = date(2026, 2, 1)
    db.calendar = _cal(date(2025, 12, 1), date(2027, 12, 31), {date(2026, 1, 15)})
    with pytest.raises(ValueError, match='hari kerja'):
        await auth.dispatch_backdate(stamped_backdate(), 'SPV', '001')
    assert not any(s.startswith('DELETE FROM transaction.dailybalance') for s in db.sqls())


# ── Registry otorisasi ────────────────────────────────────────────────────────

def test_registry_hold_guard_and_dispatchers():
    assert 'accounting_close_day' in otorisasi_service.HOLD_GUARDED_ENTITIES
    assert 'accounting_backdate' in otorisasi_service.HOLD_GUARDED_ENTITIES
    assert 'accounting_close_day' not in otorisasi_service.ENTITY_TRANSACTION_CODE
    assert 'accounting_backdate' not in otorisasi_service.ENTITY_TRANSACTION_CODE
    otorisasi_service._register_defaults()
    assert otorisasi_service._DISPATCHERS['accounting_close_day'] is auth.dispatch_close_day
    assert otorisasi_service._DISPATCHERS['accounting_backdate'] is auth.dispatch_backdate
    guard = otorisasi_service._submit_guard('accounting_close_day', {}, '001')
    assert hasattr(guard, '__aenter__')


# ── Precheck: tanggal submission posting (fail-closed) ────────────────────────

TODAY = date(2026, 12, 9)
PD = date(2026, 1, 31)


@pytest.mark.parametrize('entity,status,payload,expected', [
    ('penghimpunan', 'PENDING', {'actual_date': '2026-01-15'}, (True, date(2026, 1, 15))),
    ('penghimpunan', 'PENDING', {'actual_date': '2026-02-15'}, (False, date(2026, 2, 15))),
    ('penghimpunan', 'PROCESSING', {'actual_date': '2026-02-15'}, (True, date(2026, 2, 15))),
    ('transaksi_umum', 'PENDING', {}, (True, None)),
    ('piutang', 'PENDING', {'actual_date': '2026-01-31'}, (True, date(2026, 1, 31))),
    ('zis_multi_bank_upload', 'PENDING',
     {'rows': [{'transaction_date': '2026-03-01'}, {'transaction_date': '2026-02-10'}]},
     (False, date(2026, 2, 10))),
    ('zis_multi_bank_upload', 'PENDING', {'rows': [{'transaction_date': '2026-03-01'}, {}]},
     (False, date(2026, 3, 1))),
    ('zis_multi_bank_upload', 'PENDING', {'rows': [{}]}, (False, TODAY)),
    ('zis_multi_bank_upload', 'PENDING', {'rows': []}, (True, None)),
    ('hc_zis_upload', 'PENDING', {'tanggal_transaksi': '2026-01-20'}, (True, date(2026, 1, 20))),
    ('hc_zis_upload', 'PENDING', {}, (False, TODAY)),
    ('hc_zis_update_date', 'PENDING', {'tanggal_baru': '2026-03-01'}, (True, None)),
    ('hc_zis_update_date', 'PENDING', {'tanggal_baru': '2026-03-01', 'journal_dates': ['2026-02-05']},
     (False, date(2026, 2, 5))),
    ('hc_zis_delete', 'PENDING', {'batch_id': 1}, (True, None)),
    ('zis_multi_bank_delete', 'PENDING', {'journal_dates': ['2026-01-05']}, (True, date(2026, 1, 5))),
    ('ga_asset_depreciation', 'PENDING',
     {'preview_rows': [{'process_date': '2026-01-15'}, {'process_date': '2026-02-15'}]},
     (True, date(2026, 1, 15))),
    ('ga_asset_depreciation', 'PENDING', {'preview_rows': [{'process_date': 'x'}]}, (True, None)),
    ('uang_muka', 'PENDING', {'actual_date': '2026-01-01'}, (True, date(2026, 1, 1))),
    ('uang_muka', 'PENDING', {'actual_date': '2026-02-01'}, (False, date(2026, 2, 1))),
    ('donor_corporate', 'PENDING', {}, (False, None)),
])
def test_blocking_submission(entity, status, payload, expected):
    assert pc.blocking_submission(entity, status, payload, PD, TODAY) == expected


def test_precheck_helpers():
    issues = [{'severity': 'info', 'message': 'a'}, {'severity': 'error', 'message': 'b'}]
    assert pc.has_errors(issues) and pc.first_error_message(issues) == 'b'
    assert not pc.has_errors(issues[:1]) and pc.first_error_message(issues[:1]) is None
