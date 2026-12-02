"""Unit tests for Piutang (EAR/PEAR) posting, cancellation, and validation."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from app.modules.finance.transaction.receivable import posting
from app.modules.finance.transaction.receivable.schema import ReceivableCreate


def _sql_calls(mock_fn: AsyncMock) -> list[tuple[str, tuple]]:
    return [(c.args[0], c.args[1:]) for c in mock_fn.call_args_list]


@pytest.mark.asyncio
async def test_ear_auto_creates_ar_account_and_balances_journal():
    batch_date = date(2026, 6, 15)
    conn = AsyncMock()

    async def fake_fetchrow(sql: str, *args):
        if 'FROM transaction.transactionbatch' in sql:
            return {'batchid': 77, 'batchdate': batch_date}
        if 'FROM transaction.debtor_all' in sql:
            return {
                'debtorid': 10,
                'debtorcode': 'EMP001',
                'debtorname': 'Budi Santoso',
                'debtortype': 'E',
            }
        if 'FROM transaction.accountreceivable' in sql:
            return None  # AR account does not exist yet
        if 'FROM transaction.cashaccount' in sql:
            return {
                'accountno': '101.001',
                'gl_code': '110101',
                'account_name': 'Kas Besar',
                'cash_code': 'KAS',
            }
        raise AssertionError(f'Unexpected fetchrow SQL: {sql}')

    seq_values = iter([12, 13, 5001, 6001, 7001, 7002, 8001])

    async def fake_fetchval(sql: str, *args):
        return next(seq_values)

    conn.fetchrow = AsyncMock(side_effect=fake_fetchrow)
    conn.fetchval = AsyncMock(side_effect=fake_fetchval)
    conn.execute = AsyncMock()

    payload = {
        'actual_date': '2026-06-15',
        'transaction_type': 'P',
        'channel_type': 'C',
        'cash_account_no': '101.001',
        'debtor_id': 10,
        'debtor_type': 'E',
        'amount': Decimal('500000'),
        'reference_no': 'REF-01',
        'description': 'Pinjaman karyawan',
        'casher': 'KASIR1',
    }

    tx_id = await posting.post_receivable(conn, payload, 'rais', '001')
    assert tx_id == 5001

    execs = _sql_calls(conn.execute)

    # 1. Auto-created financialaccount (type 'R', status 'A', accountcode '110201')
    fa_inserts = [c for c in execs if 'INSERT INTO transaction.financialaccount' in c[0]]
    assert len(fa_inserts) == 1
    assert fa_inserts[0][1][0] == 'AR.001.IDR.EMP001'
    assert fa_inserts[0][1][1] == 'Budi Santoso'
    assert fa_inserts[0][1][2] == '001'
    assert fa_inserts[0][1][3] == batch_date
    assert fa_inserts[0][1][4] == '110201'

    # 2. Auto-created accountreceivable (type 'E', employeeid='EMP001')
    ar_inserts = [c for c in execs if 'INSERT INTO transaction.accountreceivable' in c[0]]
    assert len(ar_inserts) == 1
    assert ar_inserts[0][1] == ('AR.001.IDR.EMP001', 'EMP001')

    # 3. Transaction header (EAR, KK-..., EAR001...., actualdate=batch_date, authstatus='T', isposted='T')
    tx_inserts = [c for c in execs if 'INSERT INTO transaction.transaction\n' in c[0]]
    assert len(tx_inserts) == 1
    tx_args = tx_inserts[0][1]
    assert tx_args[0] == 5001
    assert tx_args[1] == 'KK-2026-001-KAS-0000012'
    assert tx_args[2] == 'EAR'
    assert tx_args[5] == batch_date
    assert tx_args[10] == 'KASIR1'       # receivedfrom
    assert tx_args[11] == 'Budi Santoso'  # paidto
    assert tx_args[13] == 500000.0
    assert tx_args[16] == 77              # batchid
    assert tx_args[17] == 'EAR001.2026.06.0000013'

    # 4. 2 transactionitem rows (AR 'D'/'A' and Cash 'C'/'A')
    ti_inserts = [c for c in execs if 'INSERT INTO transaction.transactionitem' in c[0]]
    assert len(ti_inserts) == 2
    assert ti_inserts[0][1][3] == 'D'  # AR debit
    assert ti_inserts[0][1][6] == 'AR.001.IDR.EMP001'
    assert ti_inserts[0][1][8] == '110201'
    assert ti_inserts[0][1][9] == '10'
    assert ti_inserts[1][1][3] == 'C'  # Cash credit
    assert ti_inserts[1][1][6] == '101.001'
    assert ti_inserts[1][1][8] == '110101'
    assert ti_inserts[1][1][9] == '10'

    # 5. 2 accounttransactionitem rows (AR fundentity=4, Cash fundentity=0)
    ati_inserts = [c for c in execs if 'INSERT INTO transaction.accounttransactionitem' in c[0]]
    assert len(ati_inserts) == 2
    assert ati_inserts[0][1] == (7001, 'AR.001.IDR.EMP001', 4)
    assert ati_inserts[1][1] == (7002, '101.001')

    # 6. Balance updates: AR +500000, Cash -500000
    bal_updates = [c for c in execs if 'UPDATE transaction.financialaccount' in c[0]]
    assert len(bal_updates) == 2
    assert bal_updates[0][1] == (500000.0, 'AR.001.IDR.EMP001')
    assert bal_updates[1][1] == (-500000.0, '101.001')

    # 7. Balanced journalitems: sum(debit) == sum(credit)
    ji_inserts = [c for c in execs if 'INSERT INTO transaction.journalitem' in c[0]]
    assert len(ji_inserts) == 2
    total_debit = sum(c[1][3] for c in ji_inserts)
    total_credit = sum(c[1][4] for c in ji_inserts)
    assert total_debit == 500000.0
    assert total_credit == 500000.0
    assert total_debit == total_credit

    # 8. History log 'I'
    hist_inserts = [c for c in execs if 'INSERT INTO transaction.transhistoryofchanges' in c[0]]
    assert len(hist_inserts) == 1
    assert "'I'" in hist_inserts[0][0]


@pytest.mark.asyncio
async def test_ear_external_debtor_creates_ext_ar_account():
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(return_value=None)
    conn.execute = AsyncMock()

    ar_acc, ar_gl = await posting.ensure_ar_account(
        conn,
        tx_code='EAR',
        debtor_type='X',
        debtor_id=42,
        debtor_code='EXT042',
        debtor_name='CV Mitra Amanah',
        branch_code='001',
        actual_date=date(2026, 6, 15),
    )

    assert ar_acc == 'EXT.AR.0000042'
    assert ar_gl == '110201'
    execs = _sql_calls(conn.execute)
    ar_inserts = [c for c in execs if 'INSERT INTO transaction.accountreceivable' in c[0]]
    assert len(ar_inserts) == 1
    assert ar_inserts[0][1] == ('EXT.AR.0000042', 42)


@pytest.mark.asyncio
async def test_pear_without_ar_account_raises_value_error():
    batch_date = date(2026, 6, 15)
    conn = AsyncMock()

    async def fake_fetchrow(sql: str, *args):
        if 'FROM transaction.transactionbatch' in sql:
            return {'batchid': 77, 'batchdate': batch_date}
        if 'FROM transaction.debtor_all' in sql:
            return {
                'debtorid': 10,
                'debtorcode': 'EMP001',
                'debtorname': 'Budi Santoso',
                'debtortype': 'E',
            }
        if 'FROM transaction.accountreceivable' in sql:
            return None
        raise AssertionError(f'Unexpected fetchrow SQL: {sql}')

    conn.fetchrow = AsyncMock(side_effect=fake_fetchrow)
    conn.fetchval = AsyncMock()
    conn.execute = AsyncMock()

    payload = {
        'actual_date': '2026-06-15',
        'transaction_type': 'B',  # PEAR
        'channel_type': 'C',
        'cash_account_no': '101.001',
        'debtor_id': 10,
        'debtor_type': 'E',
        'amount': Decimal('100000'),
    }

    with pytest.raises(ValueError, match='Rekening piutang belum dibuat'):
        await posting.post_receivable(conn, payload, 'RAIS', '001')

    conn.execute.assert_not_called()


@pytest.mark.asyncio
async def test_pear_channel_g_posts_balanced_journal_without_cash_ati():
    batch_date = date(2026, 6, 15)
    conn = AsyncMock()

    async def fake_fetchrow(sql: str, *args):
        if 'FROM transaction.transactionbatch' in sql:
            return {'batchid': 88, 'batchdate': batch_date}
        if 'FROM transaction.debtor_all' in sql:
            return {
                'debtorid': 42,
                'debtorcode': 'EXT042',
                'debtorname': 'CV Mitra Amanah',
                'debtortype': 'X',
            }
        if 'FROM transaction.accountreceivable' in sql:
            return {'accountno': 'EXT.AR.0000042', 'ar_gl_code': '110201'}
        if 'FROM transaction.account' in sql:
            return {'account_code': '510101', 'account_name': 'Beban Penyesuaian'}
        raise AssertionError(f'Unexpected fetchrow SQL: {sql}')

    seq_values = iter([21, 22, 5100, 6100, 7101, 7102, 8100])
    conn.fetchrow = AsyncMock(side_effect=fake_fetchrow)
    conn.fetchval = AsyncMock(side_effect=lambda *a: next(seq_values))
    conn.execute = AsyncMock()

    payload = {
        'actual_date': '2026-06-15',
        'transaction_type': 'B',  # PEAR
        'channel_type': 'G',      # GL Account
        'gl_account_code': '510101',
        'debtor_id': 42,
        'debtor_type': 'X',
        'amount': Decimal('250000'),
        'description': 'Pelunasan via GL',
    }

    tx_id = await posting.post_receivable(conn, payload, 'RAIS', '001')
    assert tx_id == 5100

    execs = _sql_calls(conn.execute)

    # Transaction header uses KM and GL cash_code
    tx_inserts = [c for c in execs if 'INSERT INTO transaction.transaction\n' in c[0]]
    assert len(tx_inserts) == 1
    assert tx_inserts[0][1][1] == 'KM-2026-001-GL-0000021'
    assert tx_inserts[0][1][2] == 'PEAR'
    assert tx_inserts[0][1][8] == 'G'
    assert tx_inserts[0][1][9] == '510101'
    assert tx_inserts[0][1][17] == 'PEAR001.2026.06.0000022'

    # 2 transactionitems: AR is 'C'/'A', GL is 'D'/'G'
    ti_inserts = [c for c in execs if 'INSERT INTO transaction.transactionitem' in c[0]]
    assert len(ti_inserts) == 2
    assert ti_inserts[0][1][3] == 'C'
    assert "'A'" in ti_inserts[0][0]
    assert ti_inserts[1][1][3] == 'D'
    assert "'G'" in ti_inserts[1][0]

    # Only AR writes accounttransactionitem and updates financialaccount.balance
    ati_inserts = [c for c in execs if 'INSERT INTO transaction.accounttransactionitem' in c[0]]
    assert len(ati_inserts) == 1
    assert ati_inserts[0][1] == (7101, 'EXT.AR.0000042', 4)

    bal_updates = [c for c in execs if 'UPDATE transaction.financialaccount' in c[0]]
    assert len(bal_updates) == 1
    assert bal_updates[0][1] == (-250000.0, 'EXT.AR.0000042')

    # Balanced journal D == C
    ji_inserts = [c for c in execs if 'INSERT INTO transaction.journalitem' in c[0]]
    assert len(ji_inserts) == 2
    assert sum(c[1][3] for c in ji_inserts) == 250000.0
    assert sum(c[1][4] for c in ji_inserts) == 250000.0
    assert ji_inserts[0][1][2] == '110201'
    assert ji_inserts[0][1][4] == 250000.0  # AR credited
    assert ji_inserts[1][1][2] == '510101'
    assert ji_inserts[1][1][3] == 250000.0  # GL debited


@pytest.mark.asyncio
async def test_cancel_receivable_reverses_balances_and_deletes_journal():
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(return_value={
        'transactionid': 900,
        'transactionno': 'KK-2026-001-KAS-0000009',
        'transactioncode': 'EAR',
        'authstatus': 'T',
        'isposted': 'T',
        'journalno': 'EAR001.2026.06.0000009',
    })
    conn.fetch = AsyncMock(return_value=[
        {
            'transactionitemid': 1,
            'amount': Decimal('300000'),
            'mutationtype': 'D',
            'accountno': 'AR.001.IDR.EMP001',
            'isupdatebalance': 'T',
        },
        {
            'transactionitemid': 2,
            'amount': Decimal('300000'),
            'mutationtype': 'C',
            'accountno': '101.001',
            'isupdatebalance': 'T',
        },
    ])
    conn.fetchval = AsyncMock(return_value=9901)
    conn.execute = AsyncMock()

    await posting.cancel_receivable(conn, 900, 'SPV1')

    execs = _sql_calls(conn.execute)

    bal_updates = [c for c in execs if 'UPDATE transaction.financialaccount' in c[0]]
    assert len(bal_updates) == 2
    assert bal_updates[0][1] == (-300000.0, 'AR.001.IDR.EMP001')
    assert bal_updates[1][1] == (300000.0, '101.001')

    deletes = [c for c in execs if c[0].startswith('DELETE FROM transaction.')]
    assert [c[0] for c in deletes] == [
        'DELETE FROM transaction.journalblock WHERE journal_no = $1',
        'DELETE FROM transaction.journalitem WHERE fl_journal = $1',
        'DELETE FROM transaction.journal WHERE journal_no = $1',
    ]
    assert all(c[1] == ('EAR001.2026.06.0000009',) for c in deletes)

    tx_updates = [c for c in execs if 'UPDATE transaction.transaction' in c[0]]
    assert len(tx_updates) == 1
    assert "authstatus = 'C'" in tx_updates[0][0]
    assert "authoperationmode = 'E'" in tx_updates[0][0]
    assert "isposted = 'F'" in tx_updates[0][0]

    hist_inserts = [c for c in execs if 'INSERT INTO transaction.transhistoryofchanges' in c[0]]
    assert len(hist_inserts) == 1
    assert "'E'" in hist_inserts[0][0]
    assert hist_inserts[0][1][3] == 'SPV1'


@pytest.mark.asyncio
async def test_cancel_receivable_already_cancelled_raises():
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(return_value={
        'transactionid': 900,
        'transactionno': 'KK-2026-001-KAS-0000009',
        'transactioncode': 'EAR',
        'authstatus': 'C',
        'isposted': 'F',
        'journalno': None,
    })

    with pytest.raises(ValueError, match='sudah dibatalkan'):
        await posting.cancel_receivable(conn, 900, 'SPV1')


@pytest.mark.asyncio
async def test_post_receivable_with_original_transaction_id_cancels_first():
    batch_date = date(2026, 6, 15)
    conn = AsyncMock()

    async def fake_fetchrow(sql: str, *args):
        if 'FROM transaction.transaction\n' in sql:
            return {
                'transactionid': 888,
                'transactionno': 'KK-2026-001-KAS-0000001',
                'transactioncode': 'EAR',
                'authstatus': 'T',
                'isposted': 'T',
                'journalno': 'EAR001.2026.06.0000001',
            }
        if 'FROM transaction.transactionbatch' in sql:
            return {'batchid': 77, 'batchdate': batch_date}
        if 'FROM transaction.debtor_all' in sql:
            return {
                'debtorid': 10,
                'debtorcode': 'EMP001',
                'debtorname': 'Budi Santoso',
                'debtortype': 'E',
            }
        if 'FROM transaction.accountreceivable' in sql:
            return {'accountno': 'AR.001.IDR.EMP001', 'ar_gl_code': '110201'}
        if 'FROM transaction.cashaccount' in sql:
            return {
                'accountno': '101.001',
                'gl_code': '110101',
                'account_name': 'Kas Besar',
                'cash_code': 'KAS',
            }
        raise AssertionError(f'Unexpected fetchrow SQL: {sql}')

    conn.fetchrow = AsyncMock(side_effect=fake_fetchrow)
    conn.fetch = AsyncMock(return_value=[])
    seq_values = iter([9001, 30, 31, 5200, 6200, 7201, 7202, 9002])
    conn.fetchval = AsyncMock(side_effect=lambda *a: next(seq_values))
    conn.execute = AsyncMock()

    payload = {
        'original_transaction_id': 888,
        'actual_date': '2026-06-15',
        'transaction_type': 'P',
        'channel_type': 'C',
        'cash_account_no': '101.001',
        'debtor_id': 10,
        'debtor_type': 'E',
        'amount': Decimal('150000'),
    }

    new_id = await posting.post_receivable(conn, payload, 'RAIS', '001')
    assert new_id == 5200

    execs = _sql_calls(conn.execute)
    sql_texts = [c[0] for c in execs]
    cancel_idx = next(i for i, s in enumerate(sql_texts) if 'UPDATE transaction.transaction' in s)
    insert_idx = next(i for i, s in enumerate(sql_texts) if 'INSERT INTO transaction.transaction\n' in s)
    assert cancel_idx < insert_idx


def test_schema_rejects_non_4_fund_entity():
    with pytest.raises(ValidationError, match='fund_entity harus 4'):
        ReceivableCreate(
            debtor_id=10,
            actual_date='2026-06-15',
            transaction_type='P',
            channel_type='C',
            cash_account_no='101.001',
            amount=Decimal('100000'),
            fund_entity=1,
        )


@pytest.mark.asyncio
async def test_post_receivable_rejects_non_4_fund_entity():
    conn = AsyncMock()
    with pytest.raises(ValueError, match='fund_entity harus 4'):
        await posting.post_receivable(
            conn,
            {
                'actual_date': '2026-06-15',
                'transaction_type': 'P',
                'channel_type': 'C',
                'cash_account_no': '101.001',
                'debtor_id': 10,
                'amount': Decimal('100000'),
                'fund_entity': 2,
            },
            'RAIS',
            '001',
        )
