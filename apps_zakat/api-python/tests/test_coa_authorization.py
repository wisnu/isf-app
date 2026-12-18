"""Master COA maker-checker: kanonisasi, guard submit, dispatcher create/edit/delete (DB di-mock in-memory)."""

from __future__ import annotations

from contextlib import asynccontextmanager

import pytest
from fastapi import HTTPException

from app.modules.finance.master.coa import authorization as auth
from app.modules.finance.master.coa.schema import TYPE_LABELS
from app.modules.finance.monitoring.authorization import display as disp
from app.modules.finance.monitoring.authorization import service as svc


def _acc(code, name, typ, detail, parent=None, level=0, cpa=None, system=None):
    return {
        'account_code': code, 'account_name': name, 'account_type': typ,
        'is_detail': 'T' if detail else 'F', 'account_level': level,
        'fl_parent_account': parent, 'fl_cpa_accountcode': cpa, 'is_system': system,
    }


class FakeConn:
    def __init__(self):
        self.locks: list[str] = []

    async def execute(self, sql, *args):
        if 'pg_advisory_xact_lock' in sql:
            self.locks.append(args[0])


class FakeDB:
    """Model in-memory minimal tabel yang disentuh modul; mencatat urutan DML."""

    def __init__(self, monkeypatch):
        self.conn = FakeConn()
        self.accounts = {
            '100000': _acc('100000', 'ASET', 'A', False, None, 0),
            '110000': _acc('110000', 'ASET LANCAR', 'A', False, '100000', 1),
            '110101': _acc('110101', 'KAS', 'A', True, '110000', 2),
            '200000': _acc('200000', 'LIABILITAS', 'L', False, None, 0),
            '210101': _acc('210101', 'HUTANG', 'L', True, '200000', 1),
            '500000': _acc('500000', 'BIAYA', 'X', False, None, 0),
            '510000': _acc('510000', 'BIAYA OPS', 'X', False, '500000', 1),
            '990000': _acc('990000', 'SISTEM', 'A', True, '110000', 2, system='T'),
        }
        self.hierarchy: list[tuple[str, str]] = [
            ('100000', '100000'), ('100000', '110000'), ('110000', '110000'),
            ('500000', '500000'), ('500000', '510000'), ('510000', '510000'),
        ]
        self.instances: list[dict] = [
            {'id': 1, 'account_code': '210101', 'branch_code': '001', 'currency_code': 'IDR', 'cpa': None},
            {'id': 2, 'account_code': '210101', 'branch_code': '002', 'currency_code': 'IDR', 'cpa': None},
        ]
        self.branches = ['001', '002']
        self.currencies = ['IDR']
        self.refs: set[str] = set()          # kode rekening yang "dipakai" (label referensi apa pun)
        self.ref_labels: set[str] = set()    # kosong = semua cek referensi bersih
        self.pending: list[dict] = []        # submission PENDING/PROCESSING
        self.dml: list[str] = []
        self.seq = 100

        monkeypatch.setattr(auth, 'transaction', self._tx)
        monkeypatch.setattr(auth, 'fetch_one', self.fetch_one)
        monkeypatch.setattr(auth, 'fetch_all', self.fetch_all)
        monkeypatch.setattr(auth, 'execute', self.execute)

    @asynccontextmanager
    async def _tx(self):
        yield self.conn

    async def fetch_one(self, sql, *args, conn=None):
        s = ' '.join(sql.split())
        if s.startswith('SELECT account_code, account_name, account_level'):
            return self.accounts.get(args[0])
        if 'FROM otorisasi.submission' in s:
            for sub in self.pending:
                if sub['payload'].get('account_code') == args[2] and sub['id'] != (args[3] if len(args) > 3 else None):
                    return {'id': sub['id']}
            return None
        # cek referensi hapus: (SQL dari _DELETE_REFERENCE_CHECKS) → hit bila kode ∈ self.refs & cek terpilih
        code = args[0]
        for label, ref_sql in auth._DELETE_REFERENCE_CHECKS:
            if s == ' '.join((ref_sql + ' LIMIT 1').split()):
                if label in self.ref_labels and code in self.refs:
                    return {'x': 1}
                if label.startswith('masih menjadi induk') and any(
                    a['fl_parent_account'] == code for a in self.accounts.values()
                ):
                    return {'x': 1}
                return None
        raise AssertionError(f'SQL tak dikenal: {s}')

    async def fetch_all(self, sql, *args, conn=None):
        s = ' '.join(sql.split())
        if 'FROM transaction.accounthierarchy' in s:
            return [{'ancestor': p} for p, c in self.hierarchy if c == args[0]]
        if 'FROM enterprise.cabang' in s:
            return [{'kode_cabang': b} for b in self.branches]
        if 'FROM transaction.currency' in s:
            return [{'currency_code': c} for c in self.currencies]
        raise AssertionError(f'SQL tak dikenal: {s}')

    async def execute(self, sql, *args, conn=None):
        s = ' '.join(sql.split())
        if s.startswith('INSERT INTO transaction.account '):
            code, name, typ, det, level, parent, cpa, actor = args
            self.accounts[code] = _acc(code, name, typ, det == 'T', parent, level, cpa)
            self.accounts[code]['actor'] = actor
            self.dml.append('account+')
        elif s.startswith('INSERT INTO transaction.accounthierarchy'):
            self.hierarchy.append((args[0], args[1]))
            self.dml.append('hierarchy+')
        elif s.startswith('INSERT INTO transaction.accountinstance'):
            self.seq += 1
            self.instances.append({
                'id': self.seq, 'account_code': args[0], 'branch_code': args[1],
                'currency_code': args[2], 'cpa': None,
            })
            self.dml.append('instance+')
        elif s.startswith('UPDATE transaction.accountinstance'):
            code, cpa_code = args
            for i in self.instances:
                if i['account_code'] != code:
                    continue
                for c in self.instances:
                    if c['account_code'] == cpa_code and c['branch_code'] == i['branch_code']:
                        i['cpa'] = c['id']
            self.dml.append('cpa-link')
        elif s.startswith('UPDATE transaction.account SET account_name'):
            name, actor, code = args
            self.accounts[code]['account_name'] = name
            self.accounts[code]['actor'] = actor
            self.dml.append('account~')
        elif s.startswith('DELETE FROM transaction.accounthierarchy'):
            self.hierarchy = [h for h in self.hierarchy if args[0] not in h]
            self.dml.append('hierarchy-')
        elif s.startswith('DELETE FROM transaction.accountinstance'):
            self.instances = [i for i in self.instances if i['account_code'] != args[0]]
            self.dml.append('instance-')
        elif s.startswith('DELETE FROM transaction.account WHERE'):
            self.accounts.pop(args[0], None)
            self.dml.append('account-')
        else:
            raise AssertionError(f'DML tak dikenal: {s}')


@pytest.fixture
def db(monkeypatch):
    return FakeDB(monkeypatch)


def _create(**kw):
    p = {
        'action': 'create', 'account_code': '510101', 'account_name': 'Biaya ATK', 'account_type': 'X',
        'parent_account_code': '510000', 'is_detail': True, 'cpa_account_code': '210101',
    }
    p.update(kw)
    return p


# ── Skema / label ─────────────────────────────────────────────────────────────

def test_type_labels_follow_legacy():
    assert TYPE_LABELS == {'A': 'Harta', 'L': 'Hutang', 'E': 'Saldo Dana', 'I': 'Pendapatan', 'X': 'Biaya'}


# ── Kanonisasi ────────────────────────────────────────────────────────────────

def test_canonical_create_strips_foreign_keys_and_keeps_display():
    p = _create(account_code=' 510101 ', user_id='HACK', is_off_balance_asset=True, branch_code='999',
                _display={'v': 1})
    out = auth.canonical_payload(p)
    assert out == {
        'action': 'create', 'account_code': '510101', 'account_name': 'Biaya ATK', 'account_type': 'X',
        'parent_account_code': '510000', 'is_detail': True, 'cpa_account_code': '210101', '_display': {'v': 1},
    }


@pytest.mark.parametrize('patch', [
    {'action': 'upsert'}, {'account_code': ''}, {'account_code': '5101 01'}, {'account_code': 'A' * 21},
    {'account_name': '  '}, {'account_name': 'x' * 101}, {'account_type': 'M'}, {'account_type': 'Z'},
    {'parent_account_code': None}, {'parent_account_code': '510101'},       # induk wajib & ≠ diri sendiri
    {'is_detail': 'T'},                                                       # harus bool
    {'cpa_account_code': None},                                               # X detail wajib CPA
    {'is_detail': False},                                                     # CPA tak boleh pada non-detail
    {'account_type': 'A', 'cpa_account_code': '210101'},                      # CPA hanya I/X detail
])
def test_canonical_create_rejects_invalid(patch):
    with pytest.raises(ValueError):
        auth.canonical_payload(_create(**patch))


def test_canonical_edit_delete_minimal():
    assert auth.canonical_payload({'action': 'edit', 'account_code': '110101', 'account_name': ' Baru ', 'x': 1}) == {
        'action': 'edit', 'account_code': '110101', 'account_name': 'Baru',
    }
    assert auth.canonical_payload({'action': 'delete', 'account_code': '110101', 'account_name': 'abaikan'}) == {
        'action': 'delete', 'account_code': '110101',
    }
    with pytest.raises(ValueError):
        auth.canonical_payload({'action': 'edit', 'account_code': '110101'})  # nama wajib


# ── Dispatcher: create ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_detail_writes_account_hierarchy_instances_and_cpa(db):
    result = await auth.create_from_payload(_create(), 'MAKER01', '001')
    assert result is None
    acc = db.accounts['510101']
    assert (acc['account_level'], acc['fl_parent_account'], acc['is_detail']) == (2, '510000', 'T')
    assert acc['fl_cpa_accountcode'] == '210101' and acc['actor'] == 'MAKER01'
    # hierarki: leluhur (500000, 510000) + self
    assert sorted(p for p, c in db.hierarchy if c == '510101') == ['500000', '510000', '510101']
    # instance per cabang × valuta, tertaut ke instance CPA cabang yang sama
    inst = [i for i in db.instances if i['account_code'] == '510101']
    assert sorted(i['branch_code'] for i in inst) == ['001', '002']
    assert sorted(i['cpa'] for i in inst) == [1, 2]
    assert db.conn.locks == ['coa:tree']
    # urutan: account → hierarchy → instance → link CPA
    assert db.dml[0] == 'account+' and db.dml[-1] == 'cpa-link'


@pytest.mark.asyncio
async def test_create_header_account_has_no_instances(db):
    p = _create(account_code='510200', is_detail=False, cpa_account_code=None)
    await auth.create_from_payload(p, 'MAKER01', '001')
    assert db.accounts['510200']['is_detail'] == 'F'
    assert not [i for i in db.instances if i['account_code'] == '510200']
    assert 'instance+' not in db.dml


@pytest.mark.asyncio
@pytest.mark.parametrize('patch,msg', [
    ({'account_code': '110101'}, 'sudah ada'),                                       # duplikat
    ({'parent_account_code': '999999'}, 'induk'),                                    # induk tak ada
    ({'parent_account_code': '110101', 'account_type': 'A', 'cpa_account_code': None, 'is_detail': False}, 'detail'),
    ({'parent_account_code': '110000'}, 'Tipe rekening induk'),                      # tipe beda
    ({'cpa_account_code': '110101'}, 'CPA'),                                         # CPA bertipe A
    ({'cpa_account_code': '999999'}, 'CPA'),
])
async def test_create_rejects_and_writes_nothing(db, patch, msg):
    with pytest.raises(ValueError, match=msg):
        await auth.create_from_payload(_create(**patch), 'MAKER01', '001')
    assert db.dml == []


# ── Dispatcher: edit ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_edit_updates_name_only(db):
    await auth.create_from_payload({'action': 'edit', 'account_code': '110101', 'account_name': 'KAS BESAR'}, 'U1', '001')
    assert db.accounts['110101']['account_name'] == 'KAS BESAR'
    assert db.dml == ['account~']


@pytest.mark.asyncio
async def test_edit_unknown_or_system_rejected(db):
    with pytest.raises(ValueError, match='tidak ditemukan'):
        await auth.create_from_payload({'action': 'edit', 'account_code': '777777', 'account_name': 'x'}, 'U1', '001')
    with pytest.raises(ValueError, match='sistem'):
        await auth.create_from_payload({'action': 'edit', 'account_code': '990000', 'account_name': 'x'}, 'U1', '001')
    assert db.dml == []


# ── Dispatcher: delete ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_delete_removes_hierarchy_instances_then_account(db):
    await auth.create_from_payload(_create(), 'M', '001')
    db.dml.clear()
    await auth.create_from_payload({'action': 'delete', 'account_code': '510101'}, 'M', '001')
    assert '510101' not in db.accounts
    assert not [h for h in db.hierarchy if '510101' in h]
    assert not [i for i in db.instances if i['account_code'] == '510101']
    assert db.dml == ['hierarchy-', 'instance-', 'account-']  # instance yatim ikut dihapus


@pytest.mark.asyncio
async def test_delete_rejects_account_with_children(db):
    with pytest.raises(ValueError, match='induk'):
        await auth.create_from_payload({'action': 'delete', 'account_code': '110000'}, 'M', '001')
    assert db.dml == []


@pytest.mark.asyncio
@pytest.mark.parametrize('label', [lbl for lbl, _ in auth._DELETE_REFERENCE_CHECKS if not lbl.startswith('masih menjadi induk')])
async def test_delete_rejects_each_reference(db, label):
    db.refs = {'110101'}
    db.ref_labels = {label}
    with pytest.raises(ValueError, match='tidak dapat dihapus'):
        await auth.create_from_payload({'action': 'delete', 'account_code': '110101'}, 'M', '001')
    assert db.dml == [] and '110101' in db.accounts


@pytest.mark.asyncio
async def test_delete_rejects_system_account(db):
    with pytest.raises(ValueError, match='sistem'):
        await auth.create_from_payload({'action': 'delete', 'account_code': '990000'}, 'M', '001')


@pytest.mark.asyncio
async def test_unknown_action_rejected(db):
    with pytest.raises(ValueError):
        await auth.create_from_payload({'action': 'purge', 'account_code': '110101'}, 'M', '001')


# ── Guard submit ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_guard_canonicalizes_and_locks(db):
    payload = _create(user_id='HACK')
    async with auth.submit_guard(payload, '001'):
        pass
    assert 'user_id' not in payload and db.conn.locks == ['coa:tree']


@pytest.mark.asyncio
@pytest.mark.parametrize('payload', [
    _create(account_type='M'), _create(account_code='110101'), _create(parent_account_code='999999'),
    {'action': 'edit', 'account_code': '110101', 'account_name': 'KAS'},        # nama sama → tak ada perubahan
    {'action': 'edit', 'account_code': '990000', 'account_name': 'x'},          # akun sistem
    {'action': 'delete', 'account_code': '110000'},                             # punya anak
])
async def test_guard_rejects_422(db, payload):
    with pytest.raises(HTTPException) as e:
        async with auth.submit_guard(payload, '001'):
            pytest.fail('tidak boleh lolos')
    assert e.value.status_code == 422


@pytest.mark.asyncio
async def test_guard_one_pending_per_account_409(db):
    db.pending = [{'id': 5, 'payload': {'account_code': '110101'}}]
    with pytest.raises(HTTPException) as e:
        async with auth.submit_guard({'action': 'edit', 'account_code': '110101', 'account_name': 'BARU'}, '001'):
            pytest.fail('tidak boleh lolos')
    assert e.value.status_code == 409
    # revisi submission yang sama (exclude id) diizinkan
    async with auth.submit_guard({'action': 'edit', 'account_code': '110101', 'account_name': 'BARU'}, '001', 5):
        pass


# ── Registrasi core ───────────────────────────────────────────────────────────

def test_registered_in_core():
    assert svc._HOLD_GUARD_PROVIDERS['coa'] == 'app.modules.finance.master.coa.authorization:submit_guard'
    assert 'coa' in svc.HOLD_GUARDED_ENTITIES      # tak pernah bypass limit
    saved = dict(svc._DISPATCHERS)
    try:
        svc._register_defaults()
        assert svc._DISPATCHERS['coa'] is auth.create_from_payload
    finally:
        svc._DISPATCHERS.clear()
        svc._DISPATCHERS.update(saved)


def test_sql_has_no_postgres_cast_operator():
    import inspect
    assert '::' not in inspect.getsource(auth)


# ── Display resolver ──────────────────────────────────────────────────────────

class _DispConn:
    def __init__(self, rows_by_table):
        self.rows = rows_by_table
        self.sql: list[str] = []

    async def fetch(self, sql, *args):
        s = ' '.join(sql.split())
        self.sql.append(s)
        for table, rows in self.rows.items():
            if f'FROM {table}' in s:
                return rows
        return []


@pytest.mark.asyncio
async def test_display_resolver_create_labels_parent_and_cpa():
    conn = _DispConn({'transaction.account': [
        {'account_code': '510000', 'account_name': 'BIAYA OPS'}, {'account_code': '210101', 'account_name': 'HUTANG'},
    ]})
    labels, before = await disp.make_resolver(disp._w_coa, disp._before_coa, disp._wb_coa)(conn, _create(), '001')
    assert labels['account'] == {'510000': 'BIAYA OPS', '210101': 'HUTANG'}
    assert before is None  # create tak punya snapshot "sebelum"


@pytest.mark.asyncio
async def test_display_before_snapshot_for_edit_delete():
    row = {
        'account_code': '110101', 'account_name': 'KAS', 'account_type': 'A', 'is_detail': 'T', 'account_level': 2,
        'fl_parent_account': '110000', 'fl_cpa_accountcode': None, 'is_system': 'F',
    }
    conn = _DispConn({'transaction.account': [row]})
    snap = await disp._before_coa(conn, {'action': 'delete', 'account_code': '110101'})
    assert snap == {
        'account_code': '110101', 'account_name': 'KAS', 'account_type': 'A', 'is_detail': True, 'level': 2,
        'parent_account_code': '110000', 'cpa_account_code': None, 'is_system': False,
    }
    assert await disp._before_coa(conn, {'action': 'create', 'account_code': '110101'}) is None
    assert all('::' not in q for q in conn.sql)


def test_display_registered_with_before():
    assert 'coa' in disp._WITH_BEFORE
