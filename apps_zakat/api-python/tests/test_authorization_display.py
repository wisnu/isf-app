"""Display-resolver otorisasi (`payload._display` v1) — tanpa Postgres (DB di-mock).

Yang diuji:
- `_display` kiriman klien selalu dibuang/ditimpa di semua jalur tulis;
- resolver gagal tidak menggagalkan submit (lanjut tanpa `_display`);
- bentuk output sesuai kontrak (v=1, resolved_at, labels[ns][kode string] = nama string);
- query resolver parameterized & tanpa cast `::`;
- dispatcher / limit-check tidak terpengaruh key `_display`.
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from datetime import datetime
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from app.modules.finance.monitoring.authorization import display as disp
from app.modules.finance.monitoring.authorization import service as svc

FORGED = {'v': 1, 'labels': {'account': {'X': 'Nama Palsu'}}}


class FakeConn:
    """Menjawab fetch() per tabel sumber; mencatat SQL."""

    def __init__(self, data: dict[str, list[dict]] | None = None):
        self.data = data or {}
        self.sql: list[tuple[str, tuple]] = []

    async def fetch(self, sql, *args):
        flat = ' '.join(sql.split())
        self.sql.append((flat, args))
        for table, rows in self.data.items():
            if f'FROM {table}' in flat:
                return rows
        return []


class FakePool:
    def __init__(self, conn):
        self.conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self.conn


@pytest.fixture
def clean_registry(monkeypatch):
    monkeypatch.setattr(svc, '_DISPLAY_RESOLVERS', {})
    return svc._DISPLAY_RESOLVERS


def _use_conn(monkeypatch, conn):
    monkeypatch.setattr('app.shared.db.get_pool', lambda: FakePool(conn))


# ── (a) _display klien dibuang / ditimpa ───────────────────────────────────────

@pytest.mark.asyncio
async def test_client_display_dropped_when_no_resolver(clean_registry):
    payload = {'a': 1, '_display': FORGED}
    out = await svc._attach_display('tanpa_resolver', payload, '001')
    assert '_display' not in out
    assert payload is out  # in-place


@pytest.mark.asyncio
async def test_client_display_overwritten_by_server(monkeypatch, clean_registry):
    async def resolver(conn, payload, branch):
        return {'account': {'110101': 'Kas Besar'}}

    svc.register_display_resolver('x', resolver)
    _use_conn(monkeypatch, FakeConn())
    payload = {'_display': FORGED}
    await svc._attach_display('x', payload, '001')
    assert payload['_display']['labels'] == {'account': {'110101': 'Kas Besar'}}
    assert 'Nama Palsu' not in json.dumps(payload)


# ── (b) resolver gagal tidak menggagalkan submit ──────────────────────────────

@pytest.mark.asyncio
async def test_resolver_failure_continues_without_display(monkeypatch, clean_registry, caplog):
    async def boom(conn, payload, branch):
        raise RuntimeError('rahasia-isi-payload-9999')

    svc.register_display_resolver('x', boom)
    _use_conn(monkeypatch, FakeConn())
    payload = {'secret': 'rahasia-isi-payload-9999', '_display': FORGED}
    out = await svc._attach_display('x', payload, '001')
    assert '_display' not in out
    # log hanya nama tipe exception, bukan isi payload/pesan
    assert 'rahasia-isi-payload-9999' not in caplog.text
    assert 'RuntimeError' in caplog.text


@pytest.mark.asyncio
async def test_pool_unavailable_does_not_fail(monkeypatch, clean_registry):
    async def ok(conn, payload, branch):
        return {}

    svc.register_display_resolver('x', ok)

    def no_pool():
        raise RuntimeError('Database pool not initialized')

    monkeypatch.setattr('app.shared.db.get_pool', no_pool)
    out = await svc._attach_display('x', {'_display': FORGED}, '001')
    assert '_display' not in out


@pytest.mark.asyncio
async def test_save_and_submit_survives_resolver_failure_and_strips_forged(monkeypatch, clean_registry):
    # Core fail-closed: entity tanpa dispatcher ditolak → daftarkan dispatcher palsu.
    monkeypatch.setitem(svc._DISPATCHERS, 'x', AsyncMock())
    async def boom(conn, payload, branch):
        raise RuntimeError('x')

    svc.register_display_resolver('x', boom)
    _use_conn(monkeypatch, FakeConn())
    monkeypatch.setattr(svc.repo, 'get_entity_config', AsyncMock(return_value={'entity_type': 'x'}))
    monkeypatch.setattr(svc, 'get_user_limit_for_entity', AsyncMock(return_value=0.0))
    create = AsyncMock(return_value=7)
    monkeypatch.setattr(svc.repo, 'create_submission', create)
    monkeypatch.setattr(svc.repo, 'submit_submission', AsyncMock(return_value=True))

    res = await svc.save_and_submit('x', 'm', {'amount': 5, '_display': FORGED}, 'U', '001')
    assert res['status'] == 'PENDING'
    stored = create.await_args.args[3]
    assert '_display' not in stored


@pytest.mark.asyncio
async def test_all_write_paths_attach_display(monkeypatch, clean_registry):
    # Core fail-closed: entity tanpa dispatcher ditolak → daftarkan dispatcher palsu.
    monkeypatch.setitem(svc._DISPATCHERS, 'x', AsyncMock())
    async def resolver(conn, payload, branch):
        return {'branch': {'001': 'Pusat'}}

    svc.register_display_resolver('x', resolver)
    _use_conn(monkeypatch, FakeConn())
    monkeypatch.setattr(svc.repo, 'get_entity_config', AsyncMock(return_value={'entity_type': 'x'}))
    monkeypatch.setattr(svc, 'get_user_limit_for_entity', AsyncMock(return_value=0.0))

    # save_draft
    create = AsyncMock(return_value=1)
    monkeypatch.setattr(svc.repo, 'create_submission', create)
    await svc.save_draft('x', 'm', {'_display': FORGED}, 'U', '001')
    assert create.await_args.args[3]['_display']['labels'] == {'branch': {'001': 'Pusat'}}

    # submit_for_auth (resubmit): payload tersimpan lama berisi _display palsu → ditimpa & disimpan ulang
    monkeypatch.setattr(svc.repo, 'get_submission', AsyncMock(return_value={
        'submitted_by': 'U', 'status': 'REJECTED', 'entity_type': 'x', 'branch_code': '001',
        'payload': {'k': 1, '_display': FORGED},
    }))
    submit = AsyncMock(return_value=True)
    monkeypatch.setattr(svc.repo, 'submit_submission', submit)
    await svc.submit_for_auth(3, 'U')
    saved = submit.await_args.kwargs['payload']
    assert saved['_display']['labels'] == {'branch': {'001': 'Pusat'}}

    # update_and_submit
    upd = AsyncMock(return_value=True)
    monkeypatch.setattr(svc.repo, 'update_payload_if_status', upd)
    await svc.update_and_submit(3, {'_display': FORGED}, 'U')
    assert upd.await_args.args[1]['_display']['labels'] == {'branch': {'001': 'Pusat'}}


# ── (c) bentuk output sesuai kontrak ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_output_shape_matches_contract(monkeypatch, clean_registry):
    async def resolver(conn, payload, branch):
        return {'product': {1: 'Zakat Maal'}, 'budget': {5: 'B-1 — Ops'}, 'donor': {}}

    svc.register_display_resolver('x', resolver)
    _use_conn(monkeypatch, FakeConn())
    out = await svc._attach_display('x', {}, '001')
    d = out['_display']
    assert d['v'] == 1
    assert d['resolved_at'].endswith('+07:00')
    assert d['labels'] == {'product': {'1': 'Zakat Maal'}, 'budget': {'5': 'B-1 — Ops'}}
    assert set(d) == {'v', 'resolved_at', 'labels'}


def test_all_p1_entities_registered():
    reg: dict = {}
    disp.register_defaults(lambda et, fn: reg.__setitem__(et, fn))
    assert set(reg) == {
        'penghimpunan', 'penyaluran', 'transaksi_umum', 'transfer_antar_rekening',
        'uang_muka', 'uang_muka_pengembalian', 'piutang', 'amil_income', 'amil_expense',
        # P2 anggaran + P3
        'budget_owner', 'budget', 'budget_update', 'budget_delete', 'budget_import', 'bank',
        'hc_zis_delete', 'hc_zis_update_date', 'zis_multi_bank_delete',
        'coa',  # [COA-KAS] coa
        # [COA-KAS]
        'cash_branch', 'petty_cash',
    }


@pytest.mark.asyncio
async def test_penghimpunan_resolver_namespaces():
    conn = FakeConn({
        'transaction.cashaccount': [{'accountno': 'BCA1', 'cashaccountno': 'BCA1', 'accountname': 'Bank BCA'}],
        'transaction.financialaccount': [{'accountno': '0101.001', 'accountname': 'Zakat Maal'}],
        'transaction.product': [{'productid': 11, 'productname': 'Zakat Penghasilan'}],
        'fund.donor': [{'donorid': 9, 'donorname': 'Budi'}],
        'transaction.branch': [
            {'branchcode': '001', 'branchname': 'Pusat'}, {'branchcode': '002', 'branchname': 'Bandung'},
        ],
    })
    reg: dict = {}
    disp.register_defaults(lambda et, fn: reg.__setitem__(et, fn))
    labels = await reg['penghimpunan'](conn, {
        'payment_account_no': 'BCA1', 'donor_id': 9, 'product_branch_code': '002',
        'items': [{'product_id': 11, 'account_no': '0101.001'}],
    }, '001')
    assert labels['cash_account'] == {'BCA1': 'Bank BCA'}
    assert labels['account'] == {'0101.001': 'Zakat Maal'}
    assert labels['product'] == {'11': 'Zakat Penghasilan'}
    assert labels['donor'] == {'9': 'Budi'}
    assert labels['branch']['002'] == 'Bandung'
    for sql, _ in conn.sql:
        assert '::' not in sql
        assert 'ANY($1)' in sql


@pytest.mark.asyncio
async def test_transaksi_umum_extracts_each_item_type():
    w = disp.Wants()
    disp._w_transaksi_umum({'items': [
        {'item_type': 'G', 'account_code': '110101'},
        {'item_type': 'B', 'account_no': 'BANK1'},
        {'item_type': 'C', 'product_account_no': '0101.001', 'donor_id': 0},
        {'item_type': 'C', 'product_account_no': '0102.001', 'donor_id': 4},
        {'item_type': 'D', 'dist_account_no': '0201.001', 'fund_account_no': '0101.002'},
        'bukan-dict',
    ]}, w)
    assert w.codes['account'] == {'110101', 'BANK1', '0101.001', '0102.001', '0201.001', '0101.002'}
    assert w.codes['cash_account'] == {'BANK1'}
    assert w.codes['donor'] == {'4'}  # 0 = anonim, tidak di-resolve


def test_wants_ignores_empty_and_nonpositive():
    w = disp.Wants()
    w.add('budget', 0, positive_int=True)
    w.add('budget', '', positive_int=True)
    w.add('budget', None)
    w.add('budget', 'abc', positive_int=True)
    w.add('budget', '12', positive_int=True)
    assert w.codes['budget'] == {'12'}


@pytest.mark.asyncio
async def test_debtor_ambiguous_without_type_is_skipped_and_hint_resolves():
    rows = [
        {'debtorid': 5, 'debtortype': 'E', 'debtorname': 'Pegawai A'},
        {'debtorid': 5, 'debtortype': 'X', 'debtorname': 'Eksternal B'},
    ]
    reg: dict = {}
    disp.register_defaults(lambda et, fn: reg.__setitem__(et, fn))
    no_hint = await reg['piutang'](FakeConn({'transaction.debtor_all': rows}), {'debtor_id': 5}, None)
    assert 'debtor' not in no_hint
    hinted = await reg['piutang'](
        FakeConn({'transaction.debtor_all': rows}), {'debtor_id': 5, 'debtor_type': 'x'}, None,
    )
    assert hinted['debtor'] == {'5': 'Eksternal B'}


@pytest.mark.asyncio
async def test_account_falls_back_to_ledger_account():
    conn = FakeConn({'transaction.account': [{'account_code': '430101', 'account_name': 'Pendapatan Amil'}]})
    reg: dict = {}
    disp.register_defaults(lambda et, fn: reg.__setitem__(et, fn))
    labels = await reg['amil_income'](conn, {'items': [{'account_code': '430101'}]}, None)
    assert labels['account'] == {'430101': 'Pendapatan Amil'}


# ── (d) dispatcher / limit tidak terpengaruh `_display` ───────────────────────

_DISPLAY = {'v': 1, 'resolved_at': 'x', 'labels': {'account': {'A': 'B'}}}


def test_penghimpunan_and_penyaluran_models_ignore_display():
    from app.modules.finance.transaction.fund_collection.schema import PenghimpunanCreate
    from app.modules.finance.transaction.fund_distribution.schema import PenyaluranCreate

    pg = {
        'actual_date': '2026-12-01', 'payment_type': 'B', 'payment_account_no': 'B1',
        'product_branch_code': '001', '_display': _DISPLAY,
        'items': [{'product_id': 1, 'account_no': 'A', 'amount': 10, 'fund_entity': 1}],
    }
    assert PenghimpunanCreate(**pg).items[0].amount == 10
    py = {
        'actual_date': '2026-12-01', 'payment_type': 'B', 'fund_account_no': 'F',
        'product_branch_code': '001', '_display': _DISPLAY,
        'items': [{'product_id': 1, 'account_no': 'A', 'ashnaf': 'F', 'amount': 10, 'fund_entity': 1}],
    }
    assert PenyaluranCreate(**py).items[0].amount == 10


def test_amount_extractor_ignores_display():
    base = {'items': [{'amount': 10}, {'amount': 5}], 'amount': 15}
    with_display = {**base, '_display': _DISPLAY}
    for et in ('penghimpunan', 'penyaluran', 'uang_muka', 'piutang', 'amil_income', 'amil_expense'):
        assert svc.compute_total_amount(et, with_display) == svc.compute_total_amount(et, base)


@pytest.mark.asyncio
async def test_transaksi_umum_dispatcher_reads_payload_with_display(monkeypatch):
    from app.modules.finance.transaction.general import service as general

    class Stop(Exception):
        pass

    class StopPool:
        def acquire(self):
            raise Stop

    monkeypatch.setattr(general, 'get_pool', lambda: StopPool())
    payload = {
        'actual_date': '2026-12-01', 'description': 'd', '_display': _DISPLAY,
        'items': [
            {'item_type': 'G', 'account_code': '1', 'account_name': 'n', 'mutation_type': 'D', 'amount': 5},
            {'item_type': 'G', 'account_code': '2', 'account_name': 'n', 'mutation_type': 'C', 'amount': 5},
        ],
    }
    with pytest.raises(Stop):  # lolos parsing payload, baru berhenti di akses DB
        await general.create_from_payload(payload=payload, user_id='u', branch_code='001')


def test_general_create_schema_ignores_display():
    from app.modules.finance.transaction.general.schema import GeneralCreate

    m = GeneralCreate(**{
        'actual_date': '2026-12-01', 'description': 'd', '_display': _DISPLAY,
        'items': [
            {'item_type': 'G', 'account_code': '1', 'account_name': 'n', 'mutation_type': 'D', 'amount': 5},
            {'item_type': 'G', 'account_code': '2', 'account_name': 'n', 'mutation_type': 'C', 'amount': 5},
        ],
    })
    assert len(m.items) == 2


# ── P2 anggaran / P3: namespace baru + snapshot "sebelum" ─────────────────────

def _reg() -> dict:
    reg: dict = {}
    disp.register_defaults(lambda et, fn: reg.__setitem__(et, fn))
    return reg


@pytest.mark.asyncio
async def test_budget_labels_owner_and_period():
    # urutan: tabel spesifik dulu (FakeConn mencocokkan substring "FROM <tabel>")
    conn = FakeConn({
        'transaction.budgetowner': [{'ownerid': 19, 'ownercode': '01', 'ownername': 'PENGHIMPUNAN'}],
        'transaction.budgetperiod': [{'periodid': 3, 'label': '2024'}],
    })
    labels = await _reg()['budget'](conn, {'owner_id': 19, 'period_id': 3}, '001')
    assert labels['budget_owner'] == {'19': '01 — PENGHIMPUNAN'}
    assert labels['budget_period'] == {'3': '2024'}


@pytest.mark.asyncio
async def test_budget_import_resolves_owner_codes():
    conn = FakeConn({'transaction.budgetowner': [{'ownercode': '01', 'ownername': 'PENGHIMPUNAN'}]})
    labels = await _reg()['budget_import'](
        conn, {'period_id': 0, 'rows': [{'owner_code': '01'}, {'owner_code': '01'}, 'x']}, None,
    )
    assert labels['budget_owner_code'] == {'01': 'PENGHIMPUNAN'}
    for sql, _ in conn.sql:
        assert '::' not in sql and 'ANY($1)' in sql


@pytest.mark.asyncio
async def test_budget_delete_returns_before_snapshot_from_db():
    conn = FakeConn({
        'transaction.budgetowner': [{'ownerid': 23, 'ownercode': '03', 'ownername': 'KEUANGAN'}],
        'transaction.budgetperiod': [{'periodid': 1, 'label': '2013'}],
        'transaction.budget b': [{
            'budgetid': 7, 'periodid': 1, 'ownerid': 23, 'branchcode': '001', 'budgetcode': '0101.1',
            'amount': Decimal('20000000'), 'item_name': 'Flyer', 'item_group': 'Media',
        }],
    })
    labels, before = await _reg()['budget_delete'](conn, {'budget_id': 7, 'amount': '1'}, '001')
    assert before['budget_code'] == '0101.1' and before['amount'] == '20000000'
    assert before['owner_id'] == 23
    assert labels['budget_owner'] == {'23': '03 — KEUANGAN'}  # label dari id di snapshot
    assert labels['budget_period'] == {'1': '2013'}


@pytest.mark.asyncio
async def test_before_failure_keeps_labels():
    class BoomConn(FakeConn):
        async def fetch(self, sql, *args):
            if 'budgetitem' in sql:
                raise RuntimeError('kolom salah')
            return await super().fetch(sql, *args)
    conn = BoomConn({'transaction.budgetowner': [{'ownerid': 23, 'ownercode': '03', 'ownername': 'K'}]})
    labels, before = await _reg()['budget_update'](conn, {'budget_id': 7, 'owner_id': 23}, None)
    assert before is None
    assert labels['budget_owner'] == {'23': '03 — K'}


@pytest.mark.asyncio
async def test_bank_edit_before_and_labels():
    conn = FakeConn({
        'transaction.bank': [{'bankcode': '001', 'bankshortname': 'Mandiri', 'bankname': 'Bank Mandiri'}],
        'transaction.cashaccount': [{
            'accountno': 'BANK0038', 'accountname': 'YYS MAI', 'branchcode': '001', 'currencycode': 'IDR',
            'openingdate': datetime(2023, 5, 12, 23, 34, 41), 'bankaccountno': '130', 'bankcode': '001',
            'accountinterface': '110129', 'cashcode': None, 'productid': None, 'isamilaccount': 'F',
        }],
        'transaction.branch': [{'branchcode': '001', 'branchname': 'Pusat'}],
    })
    labels, before = await _reg()['bank'](
        conn, {'action': 'edit', 'account_no': 'BANK0038', 'bank_code': '002'}, '001',
    )
    assert before['account_name'] == 'YYS MAI' and before['is_amil_account'] is False
    assert before['opening_date'] == '2023-05-12T23:34:41'
    assert labels['bank'] == {'001': 'Mandiri'}
    assert labels['branch'] == {'001': 'Pusat'}


@pytest.mark.asyncio
async def test_bank_create_has_no_before():
    labels, before = await _reg()['bank'](FakeConn(), {'action': 'create', 'bank_code': '001'}, '001')
    assert before is None


@pytest.mark.asyncio
async def test_hc_zis_batch_before():
    conn = FakeConn({'transaction.humancapitalbatch': [{
        'batchid': 1, 'batchperioddesc': 'PERIODE JAN 2013', 'description': None,
        'uploaddate': datetime(2013, 1, 25), 'uploaduserid': 'MIGRASI', 'transactiondate': datetime(2013, 1, 25),
        'branchcode': '001', 'grandtotal': Decimal('0.0000'), 'totalrecord': 0,
    }]})
    _, before = await _reg()['hc_zis_update_date'](conn, {'batch_id': 1}, '001')
    assert before['upload_date'] == '2013-01-25' and before['total_rows'] == 0


@pytest.mark.asyncio
async def test_attach_display_stores_before(monkeypatch, clean_registry):
    async def resolver(conn, payload, branch):
        return {'budget_owner': {'1': 'X'}}, {'budget_code': 'A'}
    svc.register_display_resolver('x', resolver)
    _use_conn(monkeypatch, FakeConn())
    out = await svc._attach_display('x', {}, '001')
    assert out['_display']['before'] == {'budget_code': 'A'}
    assert out['_display']['labels'] == {'budget_owner': {'1': 'X'}}


# ── review keamanan 2026-12-18: snapshot rekening cabang lain tidak boleh terbaca ──

@pytest.mark.asyncio
async def test_branch_scoped_before_drops_snapshot_of_other_branch():
    from app.modules.finance.monitoring.authorization import display as d

    async def before(conn, p):
        return {'account_no': 'BC.002.IDR', 'branch_code': '002', 'balance': 999}

    class C:
        async def fetch(self, *a, **k):
            return []

    scoped = d.make_resolver(lambda p, w: None, before, None, branch_scoped=True)
    _, b = await scoped(C(), {'action': 'edit'}, '001')
    assert b is None
    _, b_same = await scoped(C(), {'action': 'edit'}, '002')
    assert b_same and b_same['balance'] == 999
    unscoped = d.make_resolver(lambda p, w: None, before, None)
    _, b_unscoped = await unscoped(C(), {'action': 'edit'}, '001')
    assert b_unscoped is not None
    assert {'bank', 'cash_branch', 'petty_cash'} <= d.BRANCH_SCOPED_BEFORE
