"""Resolver GL + accountinstance + mesin parameterjournal — Tutup Buku P1."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.shared.accounting import (
    JournalLine, PostingConfigError, PostingItem, assert_balanced, build_lines, gl_for_account,
    gl_for_cash_account,
    gl_for_collection, gl_for_distribution, gl_for_receivable, resolve_lines, write_journal,
)
from app.shared.accounting.journal_writer import journal_state
from tests.accounting_fakes import (
    JI_CREDIT, JI_DEBIT, JI_GL, JI_INSTANCE, JI_KODE_KURS, JI_NILAI_KURS, JI_SOURCE_CLASS,
    JI_SUBACC, standard_ledger,
)


def _line(gl, br='001', d=0, c=0):
    return JournalLine(gl_account_code=gl, branch_code=br, debit=Decimal(d), credit=Decimal(c))


@pytest.mark.asyncio
async def test_resolve_valid_detail_gl_sets_instance_and_kurs():
    conn = standard_ledger()
    out = await resolve_lines(conn, [_line('110101', d=100), _line('410101', c=100)], default_branch='001')
    assert out[0].accountinstance_id == conn.instances[('110101', '001', 'IDR')]
    assert out[1].accountinstance_id == conn.instances[('410101', '001', 'IDR')]
    assert all(o.nilai_kurs == Decimal(1) and o.kode_kurs == 'BOOKING' and o.journalitemtype == 'V'
               for o in out)


@pytest.mark.asyncio
async def test_resolve_rejects_non_detail_gl():
    conn = standard_ledger()
    with pytest.raises(PostingConfigError, match="Kode akun GL '1101' tidak valid / bukan akun detail"):
        await resolve_lines(conn, [_line('1101', d=1)], default_branch='001')


@pytest.mark.asyncio
async def test_resolve_missing_instance_legacy_message_no_autocreate():
    conn = standard_ledger()
    with pytest.raises(PostingConfigError, match=r'Account instance untuk \(110101, 009, IDR\) tidak tersedia'):
        await resolve_lines(conn, [_line('110101', br='009', d=1)], default_branch='001')
    assert not conn.wrote_anything()


@pytest.mark.asyncio
async def test_resolve_batch_lookup_single_query():
    conn = standard_ledger()
    await resolve_lines(conn, [_line('110101', d=1), _line('110101', br='002', c=1),
                               _line('410101', c=1)], default_branch='001')
    inst_q = [c for c in conn.calls if 'FROM transaction.accountinstance' in c[1]]
    assert len(inst_q) == 1
    accs, brs, curs = inst_q[0][2]
    assert sorted(zip(accs, brs, curs)) == [('110101', '001', 'IDR'), ('110101', '002', 'IDR'),
                                            ('410101', '001', 'IDR')]
    assert len([c for c in conn.calls if 'is_detail' in c[1]]) == 1


@pytest.mark.asyncio
async def test_resolve_empty_gl_rejected():
    with pytest.raises(PostingConfigError, match='Kode akun GL kosong'):
        await resolve_lines(standard_ledger(), [_line('', d=1)], default_branch='001')


@pytest.mark.asyncio
async def test_cash_interface_empty_rejected():
    conn = standard_ledger(cash_gl={'BC.001.IDR': None})
    with pytest.raises(PostingConfigError, match='account interface'):
        await gl_for_cash_account(conn, 'BC.001.IDR')
    assert await gl_for_cash_account(standard_ledger(), 'BC.001.IDR') == '110101'


@pytest.mark.asyncio
@pytest.mark.parametrize('fe,acct,gl', [(1, 'P01.001.IDR', '410101'), (2, 'P02.001.IDR', '420101')])
async def test_collection_gl_per_fund_entity(fe, acct, gl):
    assert await gl_for_collection(standard_ledger(), acct, fe) == gl


@pytest.mark.asyncio
async def test_collection_missing_interface_rejected():
    with pytest.raises(PostingConfigError, match='GL interface PHP_INFAQ pada produk P01'):
        await gl_for_collection(standard_ledger(), 'P01.001.IDR', 2)
    with pytest.raises(PostingConfigError, match='Jenis dana 9'):
        await gl_for_collection(standard_ledger(), 'P01.001.IDR', 9)


@pytest.mark.asyncio
async def test_distribution_gl_zakat_uses_ashnaf_and_fund_product():
    conn = standard_ledger()
    assert await gl_for_distribution(conn, 'P01.001.IDR', 'D01.001.IDR', 'F') == '510101'
    assert await gl_for_distribution(conn, 'P02.001.IDR', 'D01.001.IDR', None) == '520101'
    with pytest.raises(PostingConfigError, match='Identifier GL penyaluran'):
        await gl_for_distribution(conn, 'P01.001.IDR', 'D01.001.IDR', 'X')


@pytest.mark.asyncio
async def test_receivable_and_account_gl():
    conn = standard_ledger()
    assert await gl_for_receivable(conn, 'CA.001.IDR.E1') == '110602'
    assert await gl_for_receivable(conn, 'AR.001.IDR.E1') == '110201'
    assert await gl_for_account(conn, 'KC.001.IDR') == '110102'
    assert await gl_for_account(conn, 'CA.001.IDR.E1') == '110602'
    with pytest.raises(PostingConfigError, match='tidak dapat ditentukan'):
        await gl_for_account(conn, 'P01.001.IDR')


# ── mesin parameterjournal ────────────────────────────────────────────────────

def _item(code, mut, amount, gl='410101', branch='001', **kw):
    return PostingItem(transaction_item_id=kw.pop('tid', 1), journal_code=code, account_code=gl,
                       branch_code=branch, mutation_type=mut, amount=Decimal(amount), **kw)


@pytest.mark.asyncio
async def test_engine_code_10_single_leg_item_branch():
    lines = await build_lines(standard_ledger(), [_item('10', 'C', 500, branch='002')], tx_branch_code='001')
    assert len(lines) == 1
    assert (lines[0].gl_account_code, lines[0].branch_code, lines[0].credit, lines[0].debit) == \
        ('410101', '002', Decimal(500), Decimal(0))


@pytest.mark.asyncio
async def test_engine_code_15_adds_rak_leg_opposite_sign():
    lines = await build_lines(standard_ledger(), [_item('15', 'C', 500, branch='002')], tx_branch_code='001')
    assert [(l.gl_account_code, l.branch_code, l.debit, l.credit) for l in lines] == [
        ('410101', '002', Decimal(0), Decimal(500)),
        ('1910101', '002', Decimal(500), Decimal(0)),
    ]


@pytest.mark.asyncio
async def test_engine_code_15_fails_like_legacy_when_rak_missing():
    conn = standard_ledger()
    lines = await build_lines(conn, [_item('15', 'C', 500, branch='002')], tx_branch_code='001')
    with pytest.raises(PostingConfigError, match="'1910101'"):
        await resolve_lines(conn, lines, default_branch='001')


@pytest.mark.asyncio
async def test_engine_c20_amil_source_leg():
    lines = await build_lines(standard_ledger(), [_item('C20', 'C', 300, gl='110113', product_id=11)],
                              tx_branch_code='001')
    assert [(l.gl_account_code, l.debit, l.credit) for l in lines] == [
        ('110113', Decimal(0), Decimal(300)),
        ('510336', Decimal(300), Decimal(0)),
    ]


@pytest.mark.asyncio
async def test_engine_c10_amil_legs():
    conn = standard_ledger()
    conn.glinterface.update({(11, 'AMIL_ZAKAT'): '430201', (11, 'PDG_ZAKAT'): '550101'})
    with pytest.raises(PostingConfigError, match='Persentase amil'):
        await build_lines(conn, [_item('C10', 'C', 1000, product_id=11)], tx_branch_code='001')
    lines = await build_lines(conn, [_item('C10', 'C', 1000, product_id=11,
                                           percentage_of_amil=Decimal('12.5'))], tx_branch_code='001')
    assert [(l.gl_account_code, l.debit, l.credit) for l in lines] == [
        ('410101', Decimal(0), Decimal(1000)),
        ('430201', Decimal(0), Decimal('125')),
        ('550101', Decimal('125'), Decimal(0)),
    ]


@pytest.mark.asyncio
async def test_engine_unknown_journal_code_rejected():
    with pytest.raises(PostingConfigError, match='Parameter jurnal ZZ tidak ditemukan'):
        await build_lines(standard_ledger(), [_item('ZZ', 'C', 1)], tx_branch_code='001')


def test_journal_state_checkbalance():
    from app.shared.accounting import ResolvedLine
    bal = [ResolvedLine(gl_account_code='a', branch_code='001', debit=Decimal(10), credit=Decimal(0)),
           ResolvedLine(gl_account_code='b', branch_code='001', debit=Decimal(0), credit=Decimal('10.03'))]
    assert journal_state(bal) == 'C'
    cross = [ResolvedLine(gl_account_code='a', branch_code='001', debit=Decimal(10), credit=Decimal(0)),
             ResolvedLine(gl_account_code='b', branch_code='002', debit=Decimal(0), credit=Decimal(10))]
    assert journal_state(cross) == 'I'


@pytest.mark.asyncio
async def test_write_journal_period_and_items():
    conn = standard_ledger()
    period = {'periode_code': 10, 'fl_accountingperiode': 6, 'fl_accountingyear': '2026'}
    lines = await build_lines(conn, [
        _item('10', 'D', 100, gl='110101', tid=1, ref_account_no='BC.001.IDR', source_class_id='AccountTransactionItem'),
        _item('10', 'C', 100, gl='410101', tid=2, ref_account_no='P01.001.IDR', source_class_id='DonorTransactionItem'),
    ], tx_branch_code='001')
    await write_journal(conn, journal_no='J1', journal_type='SD001', tx_date=date(2026, 6, 10),
                        period=period, description='x', userid='RAIS', branch_code='001',
                        source_app_ref='9', block_id=5, lines=lines)
    hdr = conn.executes('INSERT INTO transaction.journal\n')[0]
    assert hdr[-3:] == (10, 6, '2026')
    ji = conn.journal_items()
    assert [(r[JI_GL], r[JI_DEBIT], r[JI_CREDIT], r[JI_SUBACC], r[JI_SOURCE_CLASS]) for r in ji] == [
        ('110101', Decimal(100), Decimal(0), 'BC.001.IDR', 'AccountTransactionItem'),
        ('410101', Decimal(0), Decimal(100), 'P01.001.IDR', 'DonorTransactionItem'),
    ]
    assert all(r[JI_INSTANCE] and r[JI_NILAI_KURS] == 1 and r[JI_KODE_KURS] == 'BOOKING' for r in ji)


_PERIOD = {'periode_code': 10, 'fl_accountingperiode': 6, 'fl_accountingyear': '2026'}


async def _write(conn, lines):
    await write_journal(conn, journal_no='J1', journal_type='SD001', tx_date=date(2026, 6, 10),
                        period=_PERIOD, description='x', userid='RAIS', branch_code='001',
                        source_app_ref='9', block_id=5, lines=lines)


@pytest.mark.asyncio
async def test_write_journal_rejects_unbalanced_before_any_insert():
    conn = standard_ledger()
    with pytest.raises(PostingConfigError, match='Jurnal tidak seimbang'):
        await _write(conn, [_line('110101', d=100), _line('410101', c=90)])
    assert conn.executes('INSERT INTO transaction.journal') == []
    assert conn.journal_items() == []


@pytest.mark.asyncio
async def test_write_journal_accepts_cross_branch_balanced_total():
    """Lintas cabang tanpa RAK: total seimbang → tetap ditulis (journal_state 'I', paritas legacy)."""
    conn = standard_ledger()
    await _write(conn, [_line('110101', br='001', d=100), _line('410101', br='002', c=100)])
    assert len(conn.journal_items()) == 2


def test_assert_balanced_tolerance():
    assert_balanced([_line('110101', d=Decimal('100.04')), _line('410101', c=100)])
    with pytest.raises(PostingConfigError):
        assert_balanced([_line('110101', d=Decimal('100.05')), _line('410101', c=100)])
