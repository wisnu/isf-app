"""Periode Akuntansi tahap 2: build_calendar, kanonisasi, guard & dispatcher (DB di-mock)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date, datetime

import pytest
from fastapi import HTTPException

from app.modules.finance.master.accounting_period import authorization as auth
from app.modules.finance.master.accounting_period import service
from app.modules.finance.monitoring.authorization import service as otorisasi_service


# Fungsi sync (build_calendar, kanonisasi) tetap jalan; marker hanya dipakai test async.


# ── build_calendar (murni) ────────────────────────────────────────────────────

def test_calendar_leap_vs_common_year():
    assert len(service.build_calendar(2028, 31, 12)['days']) == 366
    assert len(service.build_calendar(2029, 31, 12)['days']) == 365
    assert len(service.build_calendar(2029, 31, 12)['periods']) == 12


def test_calendar_islastperiod_uses_min_eom_month_days():
    days = service.build_calendar(2028, 31, 12)['days']
    feb = [d for d in days if d['fl_accountingperiode'] == 2]
    assert [d['periode_code'] for d in feb if d['islastperiod'] == 'T'] == [29]
    apr = [d for d in days if d['fl_accountingperiode'] == 4]
    assert [d['periode_code'] for d in apr if d['islastperiod'] == 'T'] == [30]
    jan = [d for d in days if d['fl_accountingperiode'] == 1]
    assert [d['periode_code'] for d in jan if d['islastperiod'] == 'T'] == [31]
    # EOM=28 → tanggal 28 tiap bulan
    days28 = service.build_calendar(2029, 28, 12)['days']
    assert {d['periode_code'] for d in days28 if d['islastperiod'] == 'T'} == {28}


def test_calendar_period_fields_and_names():
    cal = service.build_calendar(2029, 31, 12)
    periods = cal['periods']
    assert [p['is_lastyearperiode'] for p in periods].count('T') == 1
    assert periods[11]['is_lastyearperiode'] == 'T'
    assert periods[0]['description'] == 'Januari 2029'
    assert periods[7]['description'] == 'Agustus 2029'
    assert all(p['pcode_accday_start'] == 1 and p['pcode_accday_end'] == 31 for p in periods)
    assert cal['year']['periode_code'] == '2029' and cal['year']['pcode_accper_end'] == 12
    # EndOfYear lain
    p6 = service.build_calendar(2029, 31, 6)['periods']
    assert [p['periode_code'] for p in p6 if p['is_lastyearperiode'] == 'T'] == [6]


def test_calendar_day_description_and_holidays():
    cal = service.build_calendar(2029, 31, 12, frozenset({date(2029, 1, 1), date(2029, 3, 31)}))
    by_date = {d['date']: d for d in cal['days']}
    first = by_date[date(2029, 1, 1)]
    assert first['description'] == '1 Januari 2029'  # tanpa nol di depan
    assert (first['isworkday'], first['periode_status']) == ('F', 'C')
    assert (by_date[date(2029, 1, 2)]['isworkday'], by_date[date(2029, 1, 2)]['periode_status']) == ('T', 'O')
    assert sum(1 for d in cal['days'] if d['isworkday'] == 'F') == 2


# ── Kanonisasi ────────────────────────────────────────────────────────────────

def test_canonical_year_strips_reserved_and_dedupes():
    payload = {
        'year': '2029', 'description': '  Tahun 2029 ', 'user_id': 'X', 'summary': {'hack': 1},
        'holiday_dates': ['2029-03-31', '2029-01-01', '2029-01-01'], 'entity_type': 'z',
    }
    year, desc, holidays = auth.canonical_year_payload(payload)
    assert (year, desc) == (2029, 'Tahun 2029')
    assert payload == {
        'action': 'create', 'year': 2029, 'description': 'Tahun 2029',
        'holiday_dates': ['2029-01-01', '2029-03-31'],
    }
    assert holidays == [date(2029, 1, 1), date(2029, 3, 31)]


@pytest.mark.parametrize('payload', [
    {'year': True},
    {'year': 99},
    {'year': 2029, 'holiday_dates': ['2030-01-01']},
    {'year': 2029, 'holiday_dates': ['bukan-tanggal']},
    {'year': 2029, 'description': 'x' * 101},
    {'year': 2029, 'holiday_dates': ['2029-01-01'] * 0 + [f'2029-01-{i:02d}' for i in range(1, 29)] * 14},
])
def test_canonical_year_rejects(payload):
    with pytest.raises(ValueError):
        auth.canonical_year_payload(dict(payload))


def test_canonical_day_rules():
    p = {'date': '2029-03-08', 'is_workday': False, 'before': {'x': 1}, 'user_id': 'Z'}
    target, wd, desc, has = auth.canonical_day_payload(p)
    assert (target, wd, desc, has) == (date(2029, 3, 8), False, None, False)
    assert p == {'action': 'update', 'date': '2029-03-08', 'is_workday': False}
    for bad in ({'date': '2029-03-08', 'is_workday': 'false'},
                {'date': '2029-03-08', 'is_workday': True, 'description': ''},
                {'date': '08-03-2029', 'is_workday': True}):
        with pytest.raises(ValueError):
            auth.canonical_day_payload(dict(bad))


# ── Fake DB ───────────────────────────────────────────────────────────────────

class FakeConn:
    def __init__(self):
        self.executed: list[tuple[str, tuple]] = []

    async def execute(self, sql, *args):
        self.executed.append((sql, args))

    async def executemany(self, sql, rows):
        self.executed.append((sql, tuple(rows)))


class FakeDB:
    """Routing berdasarkan substring SQL; mencatat semua tulis."""

    def __init__(self, monkeypatch):
        self.conn = FakeConn()
        self.writes: list[tuple[str, tuple]] = []
        self.max_year = 2028
        self.years: set[str] = {'2028'}
        self.budget_years: set[int] = {2028}
        self.params = [{'parametercode': 'EndOfMonth', 'parametervalue': 31.0},
                       {'parametercode': 'EndOfYear', 'parametervalue': 12.0}]
        self.hold_ids: list[int] = []
        self.active: list[dict] = [{'datevalue': datetime(2027, 3, 1)}]
        self.day_row: dict | None = {
            'fl_accountingyear': '2027', 'fl_accountingperiode': 3, 'periode_code': 8,
            'description': '8 Maret 2027', 'periode_status': 'O', 'isworkday': 'T',
        }
        self.journal = False
        self.journal_args: tuple = ()
        self.fail_at: str | None = None
        self.seq = 208
        self.rolled_back = False
        self.committed = False

        db = self

        @asynccontextmanager
        async def fake_tx():
            snapshot = len(db.writes)
            try:
                yield db.conn
                db.committed = True
            except BaseException:
                db.rolled_back = True
                del db.writes[snapshot:]
                raise

        async def fetch_one(sql, *args, conn=None):
            if 'MAX(CAST(periode_code' in sql:
                return {'max_year': db.max_year}
            if 'FROM transaction.accountingyear WHERE periode_code' in sql:
                return {'x': 1} if args[0] in db.years else None
            if 'FROM transaction.budgetperiod WHERE periodvalue' in sql:
                return {'x': 1} if args[0] in db.budget_years else None
            if 'FROM otorisasi.submission' in sql:
                return {'id': db.hold_ids[0]} if db.hold_ids else None
            if 'FROM transaction.accountingday' in sql and 'datevalue = ' in sql:
                return db.day_row
            if 'FROM transaction.journal' in sql:
                db.journal_args = args
                return {'x': 1} if db.journal else None
            if 'INSERT INTO transaction.budgetperiod' in sql:
                db.writes.append((sql, args))
                db.seq += 1
                return {'periodid': db.seq}
            raise AssertionError(f'fetch_one tak terduga: {sql}')

        async def fetch_all(sql, *args, conn=None):
            if 'transaction.parameter' in sql:
                return db.params
            if "periode_status = 'A'" in sql:
                return db.active
            raise AssertionError(f'fetch_all tak terduga: {sql}')

        async def execute(sql, *args, conn=None):
            if db.fail_at and db.fail_at in sql:
                raise RuntimeError('boom')
            db.writes.append((sql, args))

        async def executemany(sql, rows):
            if db.fail_at and db.fail_at in sql:
                raise RuntimeError('boom')
            db.writes.append((sql, tuple(rows)))

        db.conn.executemany = executemany
        for mod in (auth,):
            monkeypatch.setattr(mod, 'transaction', fake_tx)
            monkeypatch.setattr(mod, 'fetch_one', fetch_one)
            monkeypatch.setattr(mod, 'fetch_all', fetch_all)
            monkeypatch.setattr(mod, 'execute', execute)
        monkeypatch.setattr(service, 'fetch_all', fetch_all)
        monkeypatch.setattr(service, 'fetch_one', fetch_one)

    def writes_to(self, table: str):
        return [w for w in self.writes if f'INTO transaction.{table}' in w[0]
                or f'UPDATE transaction.{table}' in w[0]]


@pytest.fixture
def db(monkeypatch):
    return FakeDB(monkeypatch)


# ── dispatch_year_create ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_dispatch_year_inserts_everything(db):
    result = await auth.dispatch_year_create(
        {'year': 2029, 'description': 'T29', 'holiday_dates': ['2029-01-01']}, 'RAIS', '001')
    assert result == 2029
    assert len(db.writes_to('accountingyear')) == 1
    assert len(db.writes_to('accountingperiode')) == 12
    days = db.writes_to('accountingday')
    assert len(days) == 1 and len(days[0][1]) == 365
    first = days[0][1][0]
    assert first[3] == datetime(2029, 1, 1) and (first[5], first[6]) == ('C', 'F')
    bp = db.writes_to('budgetperiod')
    assert len(bp) == 13
    assert all("nextval('transaction.seq_budgetperiod')" in w[0] for w in bp)
    assert [w[1][0] for w in bp] == [2029, *range(1, 13)]
    assert all(w[1][-1] == 209 for w in bp[1:])  # parent = id tahun


@pytest.mark.asyncio
async def test_dispatch_year_leap_year_366(db):
    db.max_year, db.years = 2027, {'2027'}
    await auth.dispatch_year_create({'year': 2028}, 'RAIS', '001')
    assert len(db.writes_to('accountingday')[0][1]) == 366


@pytest.mark.asyncio
async def test_dispatch_year_skips_budgetperiod_when_exists(db):
    db.budget_years.add(2029)
    await auth.dispatch_year_create({'year': 2029}, 'RAIS', '001')
    assert db.writes_to('budgetperiod') == []
    assert len(db.writes_to('accountingyear')) == 1


@pytest.mark.asyncio
async def test_dispatch_year_rejects_not_next(db):
    with pytest.raises(ValueError, match='2029'):
        await auth.dispatch_year_create({'year': 2031}, 'RAIS', '001')
    assert db.writes == []


@pytest.mark.asyncio
async def test_dispatch_year_rejects_existing_without_insert(db):
    with pytest.raises(ValueError, match='sudah ada'):
        await auth.dispatch_year_create({'year': 2028}, 'RAIS', '001')
    assert db.writes == []


@pytest.mark.asyncio
async def test_dispatch_year_invalid_parameter(db):
    db.params = [{'parametercode': 'EndOfMonth', 'parametervalue': 27.0}]
    with pytest.raises(ValueError, match='Parameter periode'):
        await auth.dispatch_year_create({'year': 2029}, 'RAIS', '001')


@pytest.mark.asyncio
async def test_dispatch_year_rollback_on_failure(db):
    db.fail_at = 'accountingday'
    with pytest.raises(RuntimeError):
        await auth.dispatch_year_create({'year': 2029}, 'RAIS', '001')
    assert db.rolled_back and db.writes == []


# ── guard tahun ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_year_guard_stamps_summary(db):
    payload = {'year': 2029, 'holiday_dates': ['2029-01-01'], 'summary': {'x': 1}}
    async with auth.year_create_submit_guard(payload, '001'):
        pass
    assert payload['summary'] == {'end_of_month': 31, 'end_of_year': 12, 'day_count': 365,
                                  'holiday_count': 1, 'budget_period': 'create'}
    db.budget_years.add(2029)
    payload = {'year': 2029}
    async with auth.year_create_submit_guard(payload, '001'):
        pass
    assert payload['summary']['budget_period'] == 'exists'


@pytest.mark.asyncio
async def test_year_guard_409_when_pending(db):
    db.hold_ids = [7]
    with pytest.raises(HTTPException) as e:
        async with auth.year_create_submit_guard({'year': 2029}, '001'):
            pass
    assert e.value.status_code == 409


@pytest.mark.asyncio
async def test_year_guard_422_cases(db):
    for payload in ({'year': 2029, 'holiday_dates': ['2030-01-01']}, {'year': 2035}, {'year': 2028}):
        with pytest.raises(HTTPException) as e:
            async with auth.year_create_submit_guard(dict(payload), '001'):
                pass
        assert e.value.status_code == 422


# ── hari ──────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_day_guard_stamps_before_and_409_hold(db):
    payload = {'date': '2027-03-08', 'is_workday': False, 'before': {'forged': 1}}
    async with auth.day_update_submit_guard(payload, '001'):
        pass
    assert payload['before'] == {'is_workday': True, 'status': 'O', 'description': '8 Maret 2027'}
    db.hold_ids = [3]
    with pytest.raises(HTTPException) as e:
        async with auth.day_update_submit_guard({'date': '2027-03-08', 'is_workday': False}, '001'):
            pass
    assert e.value.status_code == 409 and '08-03-2027' in e.value.detail


@pytest.mark.parametrize('target', ['2027-03-01', '2027-02-20'])  # = aktif, < aktif
@pytest.mark.asyncio
async def test_day_rejects_not_after_active(db, target):
    with pytest.raises(ValueError, match='setelah tanggal aktif'):
        await auth.dispatch_day_update({'date': target, 'is_workday': False}, 'U', '001')
    assert db.writes == []


@pytest.mark.parametrize('status,workday', [('A', 'F'), ('C', 'T')])
@pytest.mark.asyncio
async def test_day_rejects_status_a_and_closed_workday(db, status, workday):
    db.day_row = {**db.day_row, 'periode_status': status, 'isworkday': workday}
    with pytest.raises(ValueError, match='tidak dapat diubah'):
        await auth.dispatch_day_update({'date': '2027-03-08', 'is_workday': True}, 'U', '001')
    assert db.writes == []


@pytest.mark.asyncio
async def test_day_rejects_missing_date_and_active(db):
    db.day_row = None
    with pytest.raises(ValueError, match='tidak ada di kalender'):
        await auth.dispatch_day_update({'date': '2027-03-08', 'is_workday': False}, 'U', '001')
    db.active = []
    with pytest.raises(ValueError, match='Hari aktif'):
        await auth.dispatch_day_update({'date': '2027-03-08', 'is_workday': False}, 'U', '001')


@pytest.mark.asyncio
async def test_day_noop_rejected(db):
    with pytest.raises(ValueError, match='Tidak ada perubahan'):
        await auth.dispatch_day_update({'date': '2027-03-08', 'is_workday': True}, 'U', '001')


@pytest.mark.asyncio
async def test_day_to_holiday_blocked_by_journal_exclusive_upper_bound(db):
    db.journal = True
    with pytest.raises(ValueError, match='Sudah ada jurnal'):
        await auth.dispatch_day_update({'date': '2027-03-08', 'is_workday': False}, 'U', '001')
    assert db.journal_args == (datetime(2027, 3, 8), datetime(2027, 3, 9))
    assert db.writes == []


@pytest.mark.asyncio
async def test_day_workday_to_holiday_updates(db):
    result = await auth.dispatch_day_update(
        {'date': '2027-03-08', 'is_workday': False, 'description': 'Cuti bersama'}, 'U', '001')
    assert result == 20270308
    (sql, args), = db.writes_to('accountingday')
    assert args == ('F', 'C', 'Cuti bersama', 8, 3, '2027')
    assert 'description = $3' in sql


@pytest.mark.asyncio
async def test_day_holiday_to_workday_keeps_description(db):
    db.day_row = {**db.day_row, 'periode_status': 'C', 'isworkday': 'F'}
    db.journal = True  # cek jurnal hanya untuk T→F
    await auth.dispatch_day_update({'date': '2027-03-08', 'is_workday': True}, 'U', '001')
    (sql, args), = db.writes_to('accountingday')
    assert args == ('T', 'O', 8, 3, '2027') and 'description' not in sql


@pytest.mark.asyncio
async def test_dispatchers_never_touch_forbidden_tables(db):
    await auth.dispatch_year_create({'year': 2029}, 'U', '001')
    await auth.dispatch_day_update({'date': '2027-03-08', 'is_workday': False}, 'U', '001')
    forbidden = ('dailybalance', 'accountinstance', 'journal', 'snapshot_')
    assert not any(t in sql for sql, _ in db.writes for t in forbidden)


# ── registrasi otorisasi ──────────────────────────────────────────────────────

def test_registered_in_hold_guards_and_no_limit_code():
    for entity in ('accounting_year_create', 'accounting_day_update'):
        assert entity in otorisasi_service.HOLD_GUARDED_ENTITIES
        assert entity not in otorisasi_service.ENTITY_TRANSACTION_CODE
    for entity, fn in (('accounting_year_create', 'year_create_submit_guard'),
                       ('accounting_day_update', 'day_update_submit_guard')):
        ref = otorisasi_service._HOLD_GUARD_PROVIDERS[entity]
        assert ref.endswith(f'accounting_period.authorization:{fn}')
        assert callable(getattr(auth, fn))


def test_dispatchers_registered():
    otorisasi_service._register_defaults()
    assert otorisasi_service._DISPATCHERS['accounting_year_create'] is auth.dispatch_year_create
    assert otorisasi_service._DISPATCHERS['accounting_day_update'] is auth.dispatch_day_update
