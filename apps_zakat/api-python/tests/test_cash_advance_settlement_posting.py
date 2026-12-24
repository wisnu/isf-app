"""Dispatcher LPJ Uang Muka (`create_from_payload`): kasus A/B/C/D, budget return, keseimbangan jurnal."""
from __future__ import annotations

import asyncio
from decimal import Decimal

import pytest

from app.modules.finance.transaction.cash_advance_settlement import service
from tests.cash_advance_settlement_fakes import (
    CA_ITEM_ID, FakeConn, base_payload, ca_row, cash_row, inserts, install, item_d, item_g,
)


def run(monkeypatch, payload: dict, *, user='rais', branch='001', **conn_kw):
    conn = FakeConn(**conn_kw)
    state = install(monkeypatch, conn)
    tx_id = asyncio.run(service.create_from_payload(payload, user, branch))
    return conn, state, tx_id


def balances(state) -> tuple[Decimal, Decimal]:
    dr = sum((i.amount for i in state['posting_items'] if i.mutation_type == 'D'), Decimal(0))
    cr = sum((i.amount for i in state['posting_items'] if i.mutation_type == 'C'), Decimal(0))
    return dr, cr


def item_rows(conn):
    return inserts(conn, 'transactionitem')


def test_case_a_full_return(monkeypatch):
    conn, state, tx_id = run(monkeypatch, base_payload())
    assert len(item_rows(conn)) == 2                     # UM + kas
    dr, cr = balances(state)
    assert dr == cr == Decimal('6000000.00')
    kinds = [i.source_class_id for i in state['posting_items']]
    assert kinds == ['CAReturnTransactItem', 'AccountTransactionItem']
    info = inserts(conn, 'cashadvancereturninfo')[0][1]
    assert info[3] == 6000000.0                          # returnamount = kas
    hdr = inserts(conn, 'transaction')[0][1]
    assert 6000000 == hdr[9]                             # transaction.amount = ref_amount
    assert state['journal_written']


def test_header_stores_paidto_and_receivedfrom_from_db_not_body(monkeypatch):
    conn, _, _ = run(monkeypatch, base_payload(paid_to='', employee_name='ATTACKER NAME'))
    hdr = inserts(conn, 'transaction')[0][1]
    assert hdr[-2] == 'RAIS' and hdr[-1] == 'Budi Santoso'
    conn2, _, _ = run(monkeypatch, base_payload(paid_to='Pak Dedi'))
    assert inserts(conn2, 'transaction')[0][1][-2] == 'Pak Dedi'


def test_inputer_is_session_user_uppercased(monkeypatch):
    conn, _, _ = run(monkeypatch, base_payload(), user='rais')
    assert inserts(conn, 'transaction')[0][1][6] == 'RAIS'


def test_um_credit_uses_db_amount_and_ca_fund_entity(monkeypatch):
    conn, state, _ = run(monkeypatch, base_payload(ref_amount=1, amount=1, fund_entity=5))
    um = state['posting_items'][0]
    assert um.amount == Decimal('6000000.00') and um.mutation_type == 'C'
    ati_um = [e for e in inserts(conn, 'accounttransactionitem') if "'C'" in e[0] and 'cattype' in e[0]][0]
    assert ati_um[1][-1] == 2                            # fundentity dari CA asal


def test_case_b_partial_with_gl_item(monkeypatch):
    conn, state, _ = run(monkeypatch, base_payload(items=[item_g(5981800)]))
    assert len(item_rows(conn)) == 3
    dr, cr = balances(state)
    assert dr == cr == Decimal('6000000.00')
    cash_item = [i for i in state['posting_items'] if i.source_class_id == 'AccountTransactionItem'][0]
    assert cash_item.amount == Decimal('18200.00')
    g = [i for i in state['posting_items'] if i.source_class_id == 'GLTransactionItem'][0]
    assert (g.account_code, g.ref_account_no, g.mutation_type) == ('530310', '530310', 'D')
    # item G: type 'G', glnumber = accountcode = refaccountno, TANPA accounttransactionitem
    g_sql, g_args = [r for r in item_rows(conn) if "'G'" in r[0]][0]
    assert 'glnumber' in g_sql and g_args[6] == '530310'
    assert len(inserts(conn, 'accounttransactionitem')) == 2   # UM + kas saja
    assert inserts(conn, 'cashadvancereturninfo')[0][1][3] == 18200.0


def test_case_c_everything_spent_no_cash_item(monkeypatch):
    conn, state, _ = run(monkeypatch, base_payload(items=[item_g(4000000), item_g(2000000)]), budget_id=1100)
    assert [i.source_class_id for i in state['posting_items']].count('AccountTransactionItem') == 0
    dr, cr = balances(state)
    assert dr == cr == Decimal('6000000.00')
    assert inserts(conn, 'cashadvancereturninfo')[0][1][3] == 0.0   # returnamount 0, tetap dibuat
    assert inserts(conn, 'budgettransaction') == []                  # tanpa budget return
    assert not any('UPDATE transaction.budget ' in s for s, _ in conn.executed)
    assert any('SET returntransactionitemid' in s for s, _ in conn.executed)  # penanda LPJ tetap


def test_case_d_distribution_item(monkeypatch):
    conn, state, _ = run(monkeypatch, base_payload(items=[item_d(2163000, ashnaf='S', fund_entity=1)]))
    assert state['dist_calls'] == [('SD.001', 'PRD.001', 'S')]
    d = [i for i in state['posting_items'] if i.source_class_id == 'ZakahDistTransactItem'][0]
    assert (d.account_code, d.amount, d.mutation_type) == ('GL-DIST', Decimal('2163000.00'), 'D')
    z = [e for e in inserts(conn, 'accounttransactionitem') if "'Z'" in e[0]][0]
    assert z[1][1:] == ('PRD.001', 'S', 1, 'SD.001')
    assert any('balance = COALESCE(balance, 0) - $2' in s and a == ('PRD.001', 2163000.0) for s, a in conn.executed)
    dr, cr = balances(state)
    assert dr == cr
    cash = [i for i in state['posting_items'] if i.source_class_id == 'AccountTransactionItem'][0]
    assert cash.amount == Decimal('3837000.00')


def test_distribution_non_zakat_uses_ashnaf_L(monkeypatch):
    _, state, _ = run(monkeypatch, base_payload(items=[item_d(1000, ashnaf='F', fund_entity=2)]))
    assert state['dist_calls'][0][2] == 'L'


def test_budget_return_only_on_cash_item_with_cash_amount(monkeypatch):
    conn, _, _ = run(monkeypatch, base_payload(items=[item_g(5981800)]), budget_id=1100)
    bt = inserts(conn, 'budgettransaction')
    assert len(bt) == 1 and bt[0][1][1] == 1100
    assert "'R'" in bt[0][0]
    upd = [a for s, a in conn.executed if 'UPDATE transaction.budget ' in s]
    assert upd == [(1100, 18200.0)]                      # kurangi realization sebesar KAS saja


def test_no_budget_return_when_ca_has_no_budget(monkeypatch):
    conn, _, _ = run(monkeypatch, base_payload(), budget_id=None)
    assert inserts(conn, 'budgettransaction') == []


def test_balance_updates(monkeypatch):
    conn, _, _ = run(monkeypatch, base_payload(items=[item_g(1000)]))
    upd = [(s, a) for s, a in conn.executed if 'UPDATE transaction.financialaccount' in s]
    assert ('UM.E0012', 6000000.0) in [a for _, a in upd if '- $2' in _]
    assert ('KAS.001', 5999000.0) in [a for _, a in upd if '+ $2' in _]


def test_double_approve_second_call_rejected_and_writes_nothing(monkeypatch):
    conn = FakeConn(ca=ca_row(returntransactionitemid=77))
    install(monkeypatch, conn)
    with pytest.raises(ValueError, match='sudah memiliki pengembalian'):
        asyncio.run(service.create_from_payload(base_payload(), 'rais', '001'))
    assert conn.executed == []


def test_race_marker_update_zero_rows_aborts(monkeypatch):
    conn = FakeConn(mark_result='UPDATE 0')
    install(monkeypatch, conn)
    with pytest.raises(ValueError, match='sudah memiliki pengembalian'):
        asyncio.run(service.create_from_payload(base_payload(), 'rais', '001'))


def test_dispatcher_revalidates_branch_and_amount_tampering(monkeypatch):
    conn = FakeConn(ca=ca_row(ca_branchcode='002'))
    install(monkeypatch, conn)
    with pytest.raises(ValueError, match='bukan milik cabang Anda'):
        asyncio.run(service.create_from_payload(base_payload(), 'rais', '001'))
    assert conn.executed == []
    conn2 = FakeConn()
    install(monkeypatch, conn2)
    with pytest.raises(ValueError, match='melebihi outstanding'):
        asyncio.run(service.create_from_payload(base_payload(items=[item_g(7000000)]), 'rais', '001'))


def test_requires_actor_and_branch(monkeypatch):
    install(monkeypatch, FakeConn())
    with pytest.raises(ValueError):
        asyncio.run(service.create_from_payload(base_payload(), '', '001'))
    with pytest.raises(ValueError):
        asyncio.run(service.create_from_payload(base_payload(), 'rais', ''))


def test_transaction_number_uses_cashcode_even_without_cash_item(monkeypatch):
    conn, _, _ = run(monkeypatch, base_payload(items=[item_g(6000000)]), cash=cash_row(cashcode='BSI'))
    assert inserts(conn, 'transaction')[0][1][10].startswith('KK-2026-001-BSI-')


def test_distribution_item_sets_legacy_rc_code(monkeypatch):
    """Parity GAP-3: legacy ZakahDistTransactItem mengisi RC_Code per ashnaf (S → ASH006)."""
    conn, _, _ = run(monkeypatch, base_payload(items=[item_d(1000, ashnaf='S', fund_entity=1)]))
    rc = [a for s, a in conn.executed if 'SET rc_code' in s]
    assert len(rc) == 1 and rc[0][1] == 'ASH006'


def test_distribution_non_zakat_has_no_rc_code(monkeypatch):
    conn, _, _ = run(monkeypatch, base_payload(items=[item_d(1000, ashnaf='F', fund_entity=2)]))
    assert not any('SET rc_code' in s for s, _ in conn.executed)
