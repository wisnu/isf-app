"""Otorisasi master Kas: `cash_branch` (Kas Besar, 'R') & `petty_cash` (Kas Kecil, 'P').

Tanpa Postgres — fetch_one/execute/transaction di-mock. Yang diuji: kanonisasi payload, dispatcher
(create/edit/delete, duplikat, GL/cabang/valuta/pemegang tak valid, tipe salah, referensi/saldo saat hapus,
cabang dikunci), submit guard (409 hold, 422 pra-validasi, normalisasi), registrasi, resolver display.
"""
from __future__ import annotations

import contextlib
import inspect
import re

import pytest
from fastapi import HTTPException

from app.modules.finance.master import cash_authz as cz
from app.modules.finance.master.cash_branch import router as cash_branch_router_mod
from app.modules.finance.master.cash_branch import service as cash_branch_service
from app.modules.finance.master.petty_cash import router as petty_router_mod
from app.modules.finance.master.petty_cash import service as petty_service
from app.modules.finance.monitoring.authorization import display as disp
from app.modules.finance.monitoring.authorization import service as svc

pytestmark = pytest.mark.asyncio

BR, CUR = '001', 'IDR'


class Conn:
    def __init__(self):
        self.locks: list[str] = []

    async def execute(self, sql, *args):
        assert 'pg_advisory_xact_lock' in sql
        self.locks.append(args[0])


class Db:
    """Keadaan DB tiruan; `fetch_one` menjawab per fragmen SQL."""

    def __init__(self, **kw):
        self.account = kw.get('account')              # baris terkunci (None = tak ada/tipe salah)
        self.branch_ok = kw.get('branch_ok', True)
        self.currency_ok = kw.get('currency_ok', True)
        self.dup_branch_cash = kw.get('dup_branch_cash', False)
        self.gl_ok = kw.get('gl_ok', True)
        self.cash_code_used = kw.get('cash_code_used', False)
        self.holder_ok = kw.get('holder_ok', True)
        self.has_history = kw.get('has_history', False)
        self.hold = kw.get('hold')                    # substring pesan hold yang memicu
        self.account_no_exists = kw.get('account_no_exists', False)
        self.seq = kw.get('seq', 19)
        self.writes: list[tuple[str, tuple]] = []
        self.queries: list[tuple[str, tuple]] = []
        self.conn = Conn()


def install(monkeypatch, db: Db):
    @contextlib.asynccontextmanager
    async def tx():
        yield db.conn

    async def fetch_one(query, *args, conn=None):
        q = ' '.join(query.split())
        db.queries.append((q, args))
        assert '::' not in q
        if 'FROM otorisasi.submission' in q:
            return {'id': 1} if db.hold else None
        if 'FOR UPDATE' in q:
            return db.account
        if 'accounttransactionitem' in q:
            return {'used': 1} if db.has_history else None
        if 'FROM transaction.branch' in q:
            return {'ok': 1} if db.branch_ok else None
        if 'FROM transaction.currency' in q:
            return {'ok': 1} if db.currency_ok else None
        if "ca.cashaccounttype = 'R'" in q and 'fa.branchcode' in q:
            return {'accountno': 'BC.001.IDR'} if db.dup_branch_cash else None
        if 'FROM transaction.account WHERE' in q:
            return {'ok': 1} if db.gl_ok else None
        if 'WHERE cashcode' in q:
            return {'accountno': 'X'} if db.cash_code_used else None
        if 'enterprise.userapp' in q:
            return {'ok': 1} if db.holder_ok else None
        if 'nextval' in q:
            return {'seq': db.seq}
        if 'FROM transaction.financialaccount WHERE accountno' in q:
            return {'used': 1} if db.account_no_exists else None
        raise AssertionError(f'query tak terduga: {q}')

    async def execute(query, *args, conn=None):
        assert '::' not in query
        db.writes.append((' '.join(query.split()), args))

    monkeypatch.setattr(cz, 'transaction', tx)
    monkeypatch.setattr(cz, 'fetch_one', fetch_one)
    monkeypatch.setattr(cz, 'execute', execute)


def acct(branch=BR, currency=CUR, balance=0):
    return {'accountno': 'X', 'branchcode': branch, 'currencycode': currency, 'balance': balance}


def create_payload(**kw):
    p = {'action': 'create', 'account_name': 'Kas Besar Pusat', 'branch_code': BR,
         'currency_code': CUR, 'account_interface': '110101'}
    p.update(kw)
    return p


# ── kanonisasi ────────────────────────────────────────────────────────────────

async def test_canonical_create_strips_and_whitelists():
    clean = cz.canonical_payload('petty_cash', create_payload(
        account_name='  Petty  ', cash_code=' ', holder_username='ulan', fund_category='z',
        is_valid=True, total=1,
    ))
    assert clean['account_name'] == 'Petty'
    assert clean['cash_code'] is None
    assert clean['holder_username'] == 'ULAN' and clean['fund_category'] == 'Z'
    assert 'is_valid' not in clean and 'total' not in clean


@pytest.mark.parametrize('payload,msg', [
    ({'action': 'purge'}, 'tidak dikenal'),
    (create_payload(account_name=''), 'wajib'),
    (create_payload(account_name='x' * 51), 'maksimal 50'),
    (create_payload(cash_code='x' * 11), 'maksimal 10'),
    (create_payload(account_interface=''), 'wajib'),
    (create_payload(branch_code=''), 'wajib'),
    (create_payload(currency_code=None), 'wajib'),
    (create_payload(opening_date='31-12-2026'), 'YYYY-MM-DD'),
    ({'action': 'edit', 'account_name': 'x', 'account_interface': '1'}, 'No. Rekening'),
    ({'action': 'delete'}, 'No. Rekening'),
])
async def test_canonical_rejects_invalid(payload, msg):
    with pytest.raises(ValueError, match=msg):
        cz.canonical_payload('cash_branch', payload)


async def test_canonical_fund_category_only_known_values():
    for code in 'ZIWANT':
        assert cz.canonical_payload('petty_cash', create_payload(fund_category=code))['fund_category'] == code
    with pytest.raises(ValueError, match='Jenis Dana'):
        cz.canonical_payload('petty_cash', create_payload(fund_category='K'))


async def test_cash_branch_ignores_petty_only_fields():
    clean = cz.canonical_payload('cash_branch', create_payload(holder_username='ULAN', fund_category='Z'))
    assert 'holder_username' not in clean and 'fund_category' not in clean


async def test_normalize_in_place_drops_foreign_keys_keeps_display():
    p = create_payload(inputer_id='EVIL', _display={'v': 1, 'labels': {}})
    cz.normalize_in_place('cash_branch', p)
    assert 'inputer_id' not in p and p['_display'] == {'v': 1, 'labels': {}}
    assert p['account_name'] == 'Kas Besar Pusat'


# ── dispatcher: create ────────────────────────────────────────────────────────

async def test_create_cash_branch_inserts_both_tables_with_fixed_account_no(monkeypatch):
    db = Db(); install(monkeypatch, db)
    assert await cash_branch_service.create_from_payload(create_payload(), 'MAKER', BR) is None
    fa, ca = db.writes
    assert 'INSERT INTO transaction.financialaccount' in fa[0] and fa[1][0] == 'BC.001.IDR'
    assert "'C', 'A', 0, 0" in fa[0]
    assert 'INSERT INTO transaction.cashaccount' in ca[0]
    assert ca[1][1] == 'R' and ca[1][2] == '110101'
    assert 'cash:branch:001:IDR' in db.conn.locks


async def test_create_cash_branch_duplicate_branch_currency_refused(monkeypatch):
    db = Db(dup_branch_cash=True); install(monkeypatch, db)
    with pytest.raises(ValueError, match='1 Kas Besar per valuta'):
        await cash_branch_service.create_from_payload(create_payload(), 'MAKER', BR)
    assert db.writes == []


async def test_create_petty_uses_sequence_and_stores_holder_and_fund(monkeypatch):
    db = Db(seq=19); install(monkeypatch, db)
    await petty_service.create_from_payload(
        create_payload(holder_username='ulan', fund_category='A', cash_code='K1'), 'MAKER', BR)
    fa, ca = db.writes
    assert fa[1][0] == 'PC.001.IDR.0019'
    assert ca[1][1] == 'P' and ca[1][3] == 'K1' and ca[1][5] == 'ULAN' and ca[1][6] == 'A'
    assert 'cash:code:K1' in db.conn.locks
    assert not any(k.startswith('cash:branch') for k in db.conn.locks)  # Kas Kecil: banyak per cabang


@pytest.mark.parametrize('kw,msg', [
    ({'branch_ok': False}, 'tidak ditemukan atau tidak aktif'),
    ({'currency_ok': False}, 'Valuta'),
    ({'gl_ok': False}, 'GL Interface'),
    ({'cash_code_used': True}, 'telah digunakan'),
    ({'holder_ok': False}, 'Pemegang'),
    ({'account_no_exists': True}, 'sudah ada'),
])
async def test_create_petty_validation_failures_do_not_write(monkeypatch, kw, msg):
    db = Db(**kw); install(monkeypatch, db)
    with pytest.raises(ValueError, match=msg):
        await petty_service.create_from_payload(
            create_payload(cash_code='K1', holder_username='ULAN'), 'MAKER', BR)
    assert db.writes == []


async def test_create_for_other_branch_than_submission_refused(monkeypatch):
    db = Db(); install(monkeypatch, db)
    with pytest.raises(ValueError, match='Cabang pengajuan'):
        await cash_branch_service.create_from_payload(create_payload(branch_code='002'), 'MAKER', BR)
    assert db.writes == []


# ── dispatcher: edit ──────────────────────────────────────────────────────────

def edit_payload(**kw):
    p = {'action': 'edit', 'account_no': 'BC.001.IDR', 'account_name': 'Baru',
         'account_interface': '110101', 'branch_code': BR}
    p.update(kw)
    return p


async def test_edit_wrong_type_or_missing_is_refused_without_writes(monkeypatch):
    db = Db(account=None); install(monkeypatch, db)   # lock query berfilter cashaccounttype → tak ketemu
    with pytest.raises(ValueError, match='tidak ditemukan'):
        await cash_branch_service.create_from_payload(edit_payload(), 'MAKER', BR)
    assert db.writes == []
    lock_q = [q for q in db.queries if 'FOR UPDATE' in q[0]][0]
    assert 'cashaccounttype = $2' in lock_q[0] and lock_q[1] == ('BC.001.IDR', 'R')


async def test_edit_account_of_other_branch_is_not_found(monkeypatch):
    db = Db(account=acct(branch='002')); install(monkeypatch, db)
    with pytest.raises(ValueError, match='tidak ditemukan'):
        await cash_branch_service.create_from_payload(edit_payload(), 'MAKER', BR)
    assert db.writes == []


async def test_edit_cash_branch_locks_branch_and_currency(monkeypatch):
    db = Db(account=acct()); install(monkeypatch, db)
    with pytest.raises(ValueError, match='Valuta rekening tidak dapat diubah'):
        await cash_branch_service.create_from_payload(edit_payload(currency_code='USD'), 'MAKER', BR)
    assert db.writes == []

    await cash_branch_service.create_from_payload(edit_payload(), 'MAKER', BR)
    sql = ' '.join(w[0] for w in db.writes)
    assert 'SET accountname' in sql and 'SET accountinterface' in sql
    assert 'branchcode' not in sql and 'currencycode' not in sql
    assert "cashaccounttype = 'R'" in sql
    assert 'cash:acct:BC.001.IDR' in db.conn.locks


async def test_edit_petty_updates_holder_and_fund(monkeypatch):
    db = Db(account=acct()); install(monkeypatch, db)
    await petty_service.create_from_payload(
        edit_payload(account_no='PC.001.IDR.0015', holder_username='suyatin', fund_category='N'), 'MAKER', BR)
    upd = [w for w in db.writes if 'UPDATE transaction.cashaccount' in w[0]][0]
    assert "cashaccounttype = 'P'" in upd[0]
    assert upd[1][2] == 'SUYATIN' and upd[1][3] == 'N'


async def test_edit_duplicate_cash_code_excludes_self(monkeypatch):
    db = Db(account=acct(), cash_code_used=True); install(monkeypatch, db)
    with pytest.raises(ValueError, match='telah digunakan'):
        await cash_branch_service.create_from_payload(edit_payload(cash_code='K1'), 'MAKER', BR)
    q = [q for q in db.queries if 'WHERE cashcode' in q[0]][0]
    assert 'accountno <> $2' in q[0] and q[1] == ('K1', 'BC.001.IDR')


# ── dispatcher: delete ────────────────────────────────────────────────────────

def delete_payload(**kw):
    p = {'action': 'delete', 'account_no': 'PC.001.IDR.0015', 'branch_code': BR}
    p.update(kw)
    return p


async def test_delete_with_transactions_refused(monkeypatch):
    db = Db(account=acct(), has_history=True); install(monkeypatch, db)
    with pytest.raises(ValueError, match='referensi'):
        await petty_service.create_from_payload(delete_payload(), 'MAKER', BR)
    assert db.writes == []


async def test_delete_with_balance_refused(monkeypatch):
    db = Db(account=acct(balance=1500)); install(monkeypatch, db)
    with pytest.raises(ValueError, match='saldo'):
        await petty_service.create_from_payload(delete_payload(), 'MAKER', BR)
    assert db.writes == []


async def test_delete_unused_removes_cashaccount_then_financialaccount_scoped_by_type(monkeypatch):
    db = Db(account=acct(balance=0)); install(monkeypatch, db)
    await petty_service.create_from_payload(delete_payload(), 'MAKER', BR)
    assert [w[0].split(' WHERE')[0] for w in db.writes] == [
        'DELETE FROM transaction.cashaccount', 'DELETE FROM transaction.financialaccount',
    ]
    assert db.writes[0][1] == ('PC.001.IDR.0015', 'P')


async def test_delete_wrong_type_refused(monkeypatch):
    db = Db(account=None); install(monkeypatch, db)   # mis. rekening bank/Kas Besar dikirim sebagai petty_cash
    with pytest.raises(ValueError, match='tidak ditemukan'):
        await petty_service.create_from_payload(delete_payload(account_no='BANK0001'), 'MAKER', BR)
    assert db.writes == []


async def test_dispatch_runs_in_single_transaction(monkeypatch):
    db = Db(); install(monkeypatch, db)
    opened = []
    orig = cz.transaction

    @contextlib.asynccontextmanager
    async def counting():
        opened.append(1)
        async with orig() as c:
            yield c

    monkeypatch.setattr(cz, 'transaction', counting)
    await cash_branch_service.create_from_payload(create_payload(), 'MAKER', BR)
    assert len(opened) == 1


# ── submit guard ──────────────────────────────────────────────────────────────

async def test_guard_conflict_with_pending_submission_is_409(monkeypatch):
    db = Db(account=acct(), hold=True); install(monkeypatch, db)
    with pytest.raises(HTTPException) as ei:
        async with cz.submit_guard('petty_cash', delete_payload(), BR):
            pass
    assert ei.value.status_code == 409


async def test_guard_prevalidation_failure_is_422_and_safe_message(monkeypatch):
    db = Db(gl_ok=False); install(monkeypatch, db)
    with pytest.raises(HTTPException) as ei:
        async with cz.submit_guard('cash_branch', create_payload(), BR):
            pass
    assert ei.value.status_code == 422 and 'GL Interface' in ei.value.detail


async def test_guard_bad_payload_is_422(monkeypatch):
    db = Db(); install(monkeypatch, db)
    with pytest.raises(HTTPException) as ei:
        async with cz.submit_guard('cash_branch', {'action': 'nuke'}, BR):
            pass
    assert ei.value.status_code == 422


async def test_guard_ok_normalizes_payload_and_takes_sorted_locks(monkeypatch):
    db = Db(); install(monkeypatch, db)
    p = create_payload(cash_code='K1', inputer_id='EVIL')
    async with cz.submit_guard('cash_branch', p, BR):
        pass
    assert 'inputer_id' not in p
    assert db.conn.locks == sorted(db.conn.locks) and len(db.conn.locks) == 2
    hold_q = [q for q in db.queries if 'FROM otorisasi.submission' in q[0]]
    assert hold_q and all("PENDING" not in q[0] for q in hold_q)  # status lewat parameter, bukan literal


async def test_guard_revision_excludes_own_submission(monkeypatch):
    db = Db(account=acct()); install(monkeypatch, db)
    async with cz.submit_guard('cash_branch', edit_payload(), BR, exclude_submission_id=77):
        pass
    q = [q for q in db.queries if 'FROM otorisasi.submission' in q[0]][0]
    assert 's.id <> $3' in q[0] and 77 in q[1]


# ── registrasi ────────────────────────────────────────────────────────────────

async def test_registered_in_dispatchers_and_hold_guards(monkeypatch):
    monkeypatch.setattr(svc, '_DISPATCHERS', {})
    monkeypatch.setattr(svc, '_DISPLAY_RESOLVERS', {})
    svc._register_defaults()
    assert svc._DISPATCHERS['cash_branch'] is cash_branch_service.create_from_payload
    assert svc._DISPATCHERS['petty_cash'] is petty_service.create_from_payload
    assert 'kas' not in svc._DISPATCHERS
    for et in ('cash_branch', 'petty_cash'):
        assert et in svc.HOLD_GUARDED_ENTITIES          # tak pernah bypass limit
        assert et not in svc.ENTITY_TRANSACTION_CODE     # tanpa limit nominal → selalu PENDING
        assert et in svc._DISPLAY_RESOLVERS
    assert svc._HOLD_GUARD_PROVIDERS['cash_branch'].endswith('cash_branch.service:submit_guard')
    assert svc._HOLD_GUARD_PROVIDERS['petty_cash'].endswith('petty_cash.service:submit_guard')


async def test_direct_write_routes_removed():
    for mod in (petty_router_mod, cash_branch_router_mod):
        methods = {m for r in mod.router.routes for m in r.methods}
        assert methods == {'GET'}


async def test_no_double_colon_cast_in_cash_sql():
    for mod in (cz, petty_service, cash_branch_service):
        code = [ln for ln in inspect.getsource(mod).splitlines() if not ln.strip().startswith('#')]
        assert not [ln for ln in code if re.search(r'::\s*\w', ln)], mod.__name__


# ── display resolver ──────────────────────────────────────────────────────────

class FakeConn:
    def __init__(self, before_rows=None):
        self.before_rows = before_rows or []
        self.sql: list[tuple[str, tuple]] = []

    async def fetch(self, sql, *args):
        flat = ' '.join(sql.split())
        self.sql.append((flat, args))
        if 'cashaccounttype = $2' in flat:
            return self.before_rows
        if 'FROM transaction.branch' in flat:
            return [{'branchcode': '001', 'branchname': 'Pusat'}]
        if 'FROM transaction.financialaccount WHERE accountno = ANY' in flat:
            return []
        if 'FROM transaction.account WHERE' in flat:
            return [{'account_code': '110101', 'account_name': 'KAS BESAR'}]
        return []


async def test_display_labels_and_before_snapshot_for_edit():
    row = {'accountno': 'PC.001.IDR.0015', 'accountname': 'Petty Cash Amil', 'branchcode': '001',
           'currencycode': 'IDR', 'balance': 0, 'status': 'A', 'openingdate': None,
           'accountinterface': '110102', 'cashcode': None, 'username': 'SUYATIN', 'fundcategory': 'A'}
    conn = FakeConn([row])
    resolver = disp.make_resolver(disp._w_cash, disp._before_cash('P'), disp._wb_cash)
    labels, before = await resolver(conn, {'action': 'edit', 'account_no': 'PC.001.IDR.0015',
                                           'branch_code': '001', 'account_interface': '110101'}, '001')
    assert labels['branch']['001'] == 'Pusat' and labels['account']['110101'] == 'KAS BESAR'
    assert before['holder_username'] == 'SUYATIN' and before['fund_category'] == 'A'
    q = [s for s in conn.sql if 'cashaccounttype = $2' in s[0]][0]
    assert q[1] == ('PC.001.IDR.0015', 'P')  # discriminator dipakai juga pada snapshot


async def test_display_before_skipped_for_create():
    conn = FakeConn()
    assert await disp._before_cash('R')(conn, {'action': 'create'}) is None
    assert conn.sql == []
