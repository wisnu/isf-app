"""Regresi jalur posting (Tutup Buku P1): setiap INSERT journalitem membawa GL legacy,
accountinstance_id, nilai_kurs=1, periode dari tanggal transaksi; tanggal tertutup ditolak
sebelum menulis apa pun."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.modules.finance.transaction._shared import commit as shared_commit
from app.modules.finance.transaction.fund_collection import service as fc_service
from app.modules.finance.transaction.fund_collection.schema import PenghimpunanCreate
from app.modules.finance.transaction.fund_distribution import service as fd_service
from app.modules.finance.transaction.fund_distribution.schema import PenyaluranCreate
from app.modules.finance.transaction.general import service as gt_service
from app.shared.accounting import PeriodClosedError, PostingConfigError
from tests.accounting_fakes import (
    JI_BRANCH, JI_CREDIT, JI_DEBIT, JI_GL, JI_INSTANCE, JI_KODE_KURS, JI_NILAI_KURS,
    JI_SOURCE_CLASS, JI_SUBACC, install_pool, standard_ledger,
)

TX_DATE = date(2026, 6, 15)


def _assert_items_resolved(conn):
    ji = conn.journal_items()
    assert ji, 'tidak ada journalitem'
    for r in ji:
        assert r[JI_INSTANCE] == conn.instances[(r[JI_GL], r[JI_BRANCH], 'IDR')]
        assert r[JI_NILAI_KURS] == 1 and r[JI_KODE_KURS] == 'BOOKING'
    assert sum(r[JI_DEBIT] for r in ji) == sum(r[JI_CREDIT] for r in ji)
    hdr = conn.executes('INSERT INTO transaction.journal\n')
    assert len(hdr) == 1 and hdr[0][-3:] == (TX_DATE.day, TX_DATE.month, str(TX_DATE.year))
    return ji


def _cash(accountno):
    async def _get(_no):
        return {'accountno': accountno, 'accountinterface': 'IGNORED', 'cashcode': 'BCA'}
    return _get


# ── Penghimpunan (SD001) ──────────────────────────────────────────────────────

def _fc_req(**kw):
    base = dict(actual_date='2026-06-15', payment_type='B', payment_account_no='BC.001.IDR',
                product_branch_code='001', donor_id=1, donor_name='Hamba Allah',
                items=[{'product_id': 11, 'account_no': 'P01.001.IDR', 'amount': 150000,
                        'fund_entity': 1}])
    base.update(kw)
    return PenghimpunanCreate(**base)


@pytest.mark.asyncio
async def test_fund_collection_gl_mapping(monkeypatch):
    conn = standard_ledger(active=date(2026, 6, 1))
    install_pool(monkeypatch, fc_service, conn)
    monkeypatch.setattr(fc_service, 'get_cashaccount', _cash('BC.001.IDR'))
    await fc_service.create_fund_collection(_fc_req(), 'rais', '001')
    ji = _assert_items_resolved(conn)
    got = sorted((r[JI_GL], r[JI_SUBACC], r[JI_DEBIT], r[JI_CREDIT], r[JI_SOURCE_CLASS]) for r in ji)
    assert got == sorted([
        ('410101', 'P01.001.IDR', Decimal(0), Decimal(150000), 'DonorTransactionItem'),
        ('110101', 'BC.001.IDR', Decimal(150000), Decimal(0), 'AccountTransactionItem'),
    ])
    # transactionitem.accountcode = GL (legacy), bukan nomor rekening
    ti = conn.executes('INSERT INTO transaction.transactionitem')
    assert any('410101' in a for a in ti) and any('110101' in a for a in ti)


@pytest.mark.asyncio
async def test_fund_collection_closed_date_rejected(monkeypatch):
    conn = standard_ledger(active=date(2026, 6, 20))
    install_pool(monkeypatch, fc_service, conn)
    monkeypatch.setattr(fc_service, 'get_cashaccount', _cash('BC.001.IDR'))
    with pytest.raises(PeriodClosedError, match='15-06-2026 sudah ditutup'):
        await fc_service.create_fund_collection(_fc_req(), 'rais', '001')
    assert not conn.wrote_anything()


@pytest.mark.asyncio
async def test_fund_collection_missing_instance_rejected(monkeypatch):
    conn = standard_ledger(active=date(2026, 6, 1))
    del conn.instances[('410101', '001', 'IDR')]
    install_pool(monkeypatch, fc_service, conn)
    monkeypatch.setattr(fc_service, 'get_cashaccount', _cash('BC.001.IDR'))
    with pytest.raises(PostingConfigError, match=r'Account instance untuk \(410101, 001, IDR\)'):
        await fc_service.create_fund_collection(_fc_req(), 'rais', '001')
    assert conn.journal_items() == []
    assert conn.tx_log[-1] == 'rollback'


# ── Penyaluran (DD001) ────────────────────────────────────────────────────────

def _fd_req(**kw):
    base = dict(actual_date='2026-06-15', payment_type='B', payment_account_no='BC.001.IDR',
                fund_account_no='P01.001.IDR', product_branch_code='001',
                items=[{'product_id': 21, 'account_no': 'D01.001.IDR', 'ashnaf': 'F',
                        'amount': 75000, 'fund_entity': 1}])
    base.update(kw)
    return PenyaluranCreate(**base)


@pytest.mark.asyncio
async def test_fund_distribution_gl_mapping(monkeypatch):
    conn = standard_ledger(active=date(2026, 6, 1))
    install_pool(monkeypatch, fd_service, conn)
    monkeypatch.setattr(fd_service, 'get_cashaccount', _cash('BC.001.IDR'))
    await fd_service.create_fund_distribution(_fd_req(), 'rais', '001')
    ji = _assert_items_resolved(conn)
    got = sorted((r[JI_GL], r[JI_SUBACC], r[JI_DEBIT], r[JI_CREDIT], r[JI_SOURCE_CLASS]) for r in ji)
    assert got == sorted([
        ('510101', 'D01.001.IDR', Decimal(75000), Decimal(0), 'ZakahDistTransactItem'),
        ('110101', 'BC.001.IDR', Decimal(0), Decimal(75000), 'AccountTransactionItem'),
    ])


@pytest.mark.asyncio
async def test_fund_distribution_closed_date_rejected(monkeypatch):
    conn = standard_ledger(active=date(2026, 6, 20))
    install_pool(monkeypatch, fd_service, conn)
    monkeypatch.setattr(fd_service, 'get_cashaccount', _cash('BC.001.IDR'))
    with pytest.raises(PeriodClosedError):
        await fd_service.create_fund_distribution(_fd_req(), 'rais', '001')
    assert not conn.wrote_anything()


# ── Transaksi Umum (GT) ───────────────────────────────────────────────────────

def _gt_payload():
    return {
        'actual_date': '2026-06-15', 'description': 'Jurnal umum',
        'items': [
            {'item_type': 'G', 'account_code': '510121', 'account_name': 'Biaya',
             'mutation_type': 'D', 'amount': 1000},
            {'item_type': 'B', 'account_no': 'KC.001.IDR', 'account_name': 'Kas',
             'mutation_type': 'C', 'amount': 1000},
        ],
    }


@pytest.mark.asyncio
async def test_general_gl_mapping(monkeypatch):
    conn = standard_ledger(active=date(2026, 6, 1))
    install_pool(monkeypatch, gt_service, conn)
    await gt_service.create_from_payload(_gt_payload(), 'rais', '001')
    ji = _assert_items_resolved(conn)
    got = sorted((r[JI_GL], r[JI_SUBACC], r[JI_DEBIT], r[JI_CREDIT], r[JI_SOURCE_CLASS]) for r in ji)
    assert got == sorted([
        ('510121', '510121', Decimal(1000), Decimal(0), 'GLTransactionItem'),
        ('110102', 'KC.001.IDR', Decimal(0), Decimal(1000), 'AccountTransactionItem'),
    ])


@pytest.mark.asyncio
async def test_general_non_detail_gl_rejected(monkeypatch):
    conn = standard_ledger(active=date(2026, 6, 1))
    install_pool(monkeypatch, gt_service, conn)
    p = _gt_payload()
    p['items'][0]['account_code'] = '5101'
    with pytest.raises(PostingConfigError, match="'5101' tidak valid"):
        await gt_service.create_from_payload(p, 'rais', '001')
    assert conn.journal_items() == []


@pytest.mark.asyncio
async def test_general_closed_date_rejected(monkeypatch):
    conn = standard_ledger(active=date(2026, 6, 20))
    install_pool(monkeypatch, gt_service, conn)
    with pytest.raises(PeriodClosedError):
        await gt_service.create_from_payload(_gt_payload(), 'rais', '001')
    assert not conn.wrote_anything()


# ── Upload penghimpunan (_shared/commit, SDMULTI) ─────────────────────────────

def _upload_ledger(active):
    conn = standard_ledger(active=active, rules=[
        ('fetchrow', "fa.financialaccounttype = 'P'", {'accountno': 'ZP.001.IDR'}),
        ('fetchrow', 'WHERE bankaccountno = $1 OR accountno = $1',
         {'accountno': 'BC.001.IDR', 'bankaccountno': '123', 'cashcode': 'BCA',
          'productid': None, 'fundcategory': None}),
        ('fetchrow', 'FROM fund.donortotalfund', None),
        ('fetchrow', 'FROM transaction.donor', None),
    ])
    conn.accounts['ZP.001.IDR'] = {'branch': '001', 'name': 'Zakat Profesi Upload'}
    conn.products['ZP.001.IDR'] = {'productid': 518, 'productcode': 'ZP', 'fundcategory': 'Z',
                                   'programcategory': None, 'programtype': None}
    conn.glinterface[(518, 'PHP_ZAKAT')] = '410101'
    return conn


def _upload_item(**kw):
    item = {'batchitemid': 1, 'transactiondate': date(2026, 6, 15), 'description': 'TRF',
            'bankaccountno': '123', 'amountzakatprofesi': 200000}
    item.update(kw)
    return item


@pytest.mark.asyncio
async def test_upload_shared_commit_gl_mapping():
    conn = _upload_ledger(date(2026, 6, 1))
    await shared_commit._commit_item(conn, _upload_item(), branch_code='001', inputer='RAIS',
                                     default_donor=(1, 'Hamba Allah'), year=2026)
    ji = _assert_items_resolved(conn)
    got = sorted((r[JI_GL], r[JI_SUBACC], r[JI_DEBIT], r[JI_CREDIT]) for r in ji)
    assert got == sorted([
        ('410101', 'ZP.001.IDR', Decimal(0), Decimal(200000)),
        ('110101', 'BC.001.IDR', Decimal(200000), Decimal(0)),
    ])


@pytest.mark.asyncio
async def test_upload_shared_commit_closed_or_missing_date_rejected():
    conn = _upload_ledger(date(2026, 6, 20))
    with pytest.raises(PeriodClosedError):
        await shared_commit._commit_item(conn, _upload_item(), branch_code='001', inputer='RAIS',
                                         default_donor=(1, 'Hamba Allah'), year=2026)
    assert not conn.wrote_anything()
    with pytest.raises(PeriodClosedError, match='kosong'):
        await shared_commit._commit_item(conn, _upload_item(transactiondate=None), branch_code='001',
                                         inputer='RAIS', default_donor=(1, 'Hamba Allah'), year=2026)


# ── Repost jurnal (histori transaksi) ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_repost_journal_gl_mapping_and_columns(monkeypatch):
    from app.modules.finance.inquiry.transaction_history import service as th_service
    conn = standard_ledger(active=date(2026, 6, 1), rules=[
        ('fetchrow', 'FROM transaction.transaction WHERE transactionid = $1', {
            'transactionid': 55, 'transactionno': 'SD-1', 'transactiondate': TX_DATE,
            'actualdate': TX_DATE, 'transactioncode': 'SD001', 'description': 'x',
            'branchcode': '001', 'isposted': 'F'}),
        ('fetch', 'FROM transaction.transactionitem ti', [
            {'transactionitemid': 1, 'amount': 500, 'mutationtype': 'C', 'branchcode': '001',
             'currencycode': 'IDR', 'rate': 1, 'parameterjournalid': '10', 'accountcode': 'P01.001.IDR',
             'refaccountno': 'P01.001.IDR', 'refaccountname': 'Zakat', 'description': 'x',
             'transactionitemtype': 'A', 'accounttitype': 'D', 'accountno': 'P01.001.IDR',
             'fundentity': 1, 'ashnaf': None, 'fundaccountno': None, 'percentageofamil': None,
             'product_id': 11, 'fund_product_id': None},
            {'transactionitemid': 2, 'amount': 500, 'mutationtype': 'D', 'branchcode': '001',
             'currencycode': 'IDR', 'rate': 1, 'parameterjournalid': None, 'accountcode': 'BC.001.IDR',
             'refaccountno': 'BC.001.IDR', 'refaccountname': 'Bank', 'description': 'x',
             'transactionitemtype': 'A', 'accounttitype': 'C', 'accountno': 'BC.001.IDR',
             'fundentity': None, 'ashnaf': None, 'fundaccountno': None, 'percentageofamil': None,
             'product_id': None, 'fund_product_id': None},
        ]),
    ])
    install_pool(monkeypatch, th_service, conn)
    await th_service.repost_journal(55, 'spv1', '001', True)
    ji = _assert_items_resolved(conn)
    assert sorted((r[JI_GL], r[JI_DEBIT], r[JI_CREDIT]) for r in ji) == sorted([
        ('410101', Decimal(0), Decimal(500)), ('110101', Decimal(500), Decimal(0)),
    ])
    upd = [s for k, s, _ in conn.calls if k == 'execute' and 'UPDATE transaction.transaction' in s]
    assert upd and 'isposted' in upd[0] and 'WHERE transactionid' in upd[0]
    assert 'is_posted' not in upd[0] and 'transaction_id' not in upd[0]


# ── HC ZIS: tanggal jurnal = tanggal transaksi payload ────────────────────────

@pytest.mark.asyncio
async def test_hc_zis_journal_date_from_payload_and_closed_rejected():
    from app.modules.finance.upload.hc_zis import commit as hc_commit
    conn = standard_ledger(active=date(2026, 6, 1), rules=[
        ('fetch', 'FROM transaction.parameterglobal', [{'kode_parameter': 'BANKZAKAT', 'nilai_parameter_string': '123'}]),
        ('fetchrow', "fa.financialaccounttype = 'P'", {'accountno': 'ZP.001.IDR'}),
        ('fetchrow', 'WHERE bankaccountno = $1 OR accountno = $1',
         {'accountno': 'BC.001.IDR', 'cashcode': 'BCA', 'productid': 518}),
        ('fetchrow', 'FROM fund.donortotalfund', None),
    ])
    conn.accounts['ZP.001.IDR'] = {'branch': '001', 'name': 'Zakat Profesi'}
    conn.products['ZP.001.IDR'] = {'productid': 518, 'productcode': 'ZP', 'fundcategory': 'Z',
                                   'programcategory': None, 'programtype': None}
    conn.glinterface[(518, 'PHP_ZAKAT')] = '410101'
    item = {'batchitemid': 9, 'name': 'Budi', 'amountzakat': 100000}
    configs = await hc_commit.resolve_fund_configs(conn, [{'zakat_amount': 100000}])
    kw = dict(donor_id=1, branch_code='001', inputer='RAIS', fund_configs=configs,
              year=2026, batch_id=3)
    await hc_commit._commit_hc_item(conn, item, tx_date=TX_DATE, **kw)
    _assert_items_resolved(conn)
    hdr = conn.executes('INSERT INTO transaction.journal\n')[0]
    from datetime import datetime
    assert hdr[2] == datetime(2026, 6, 15)  # journal_date = tanggal transaksi, bukan now()

    closed = standard_ledger(active=date(2026, 6, 20))
    with pytest.raises(PeriodClosedError):
        await hc_commit._commit_hc_item(closed, item, tx_date=TX_DATE, **kw)
    assert not closed.wrote_anything()
