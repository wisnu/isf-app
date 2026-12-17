"""Upload ZIS Non Rutin (batchuploadtype='B', SDULBA) — parser per bank, revalidasi submit,
duplikat per rekening, guard periode hapus, extractor limit, discriminator, dispatcher.

Tanpa DB: repository/otorisasi di-monkeypatch; dispatcher diuji dengan koneksi palsu perekam.
Test integrasi file mutasi asli hanya bila env `ZNR_FIXTURE_DIR` diisi (file asli tidak di-commit).
"""
from __future__ import annotations

import asyncio
import csv
import io
import os
import threading
from contextlib import asynccontextmanager
from datetime import date, datetime
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.modules.finance.monitoring.authorization import service as auth_svc
from app.modules.finance.upload.zis_non_routine import commit, parse, repository as repo, service
from app.modules.finance.upload.zis_non_routine import router as znr_router
from app.modules.finance.upload.zis_non_routine.schema import SubmitRequest
from app.shared.accounting import PeriodClosedError
from app.shared.actor import MissingIdentityError

MANDIRI_HEADER = ['Tgl.', 'Tgl. Val.', 'Rincian Transaksi ', 'No. Referensi', 'Debit', 'Kredit', 'Saldo', 'Branch Code']
BSI_HEADER = ['Date', 'FT Number', 'Description', 'Currency', 'Amount', 'DB', 'CR', 'Balance']


def _mandiri_rows(data: list[list]) -> list[list]:
    return [MANDIRI_HEADER, *data]


def _bsi_rows(data: list[list]) -> list[list]:
    info = [['ISF SINTETIS', None], ['Account', 1234567890], ['Date Period', 'x'], ['Opening Balance', '0'],
            ['Closing Balance', '0'], ['Total Debit Amount', '0'], ['Total Debit Record', 0],
            ['Total Credit Amount', '0'], ['Total Credit Record', 0], ['Branch', 'X'], [None]]
    return [*info, BSI_HEADER, *data]


def _xlsx(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _csv_bytes(lines: list[list[str]], *, bom: bool = True, encoding: str = 'utf-8') -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator='\n')
    for ln in lines:
        w.writerow(ln)
    raw = buf.getvalue().encode(encoding)
    return (b'\xef\xbb\xbf' + raw) if bom else raw


def _bsm_lines(data: list[list[str]]) -> list[list[str]]:
    info = [[], ['REK SINTETIS'], ['Nama', 'ISF'], ['Alamat', 'X'], ['Periode', '20200201 - 20200229'],
            ['Saldo Awal', '1.00', ''], ['Saldo Akhir', '1.00', ''], ['Mutasi', '0.00', ''], ['Kredit', '0'], ['Info']]
    return [*info, ['TrxId', ' Tgl', ' Trx Time', ' D/K', ' Mutasi', ' Saldo', ' Keterangan'], *data]


# ── Parser: mapper per bank (baris sintetis) ──────────────────────────────────

def test_mandiri_only_credit_value_date_and_thousand_separator():
    rows = parse.map_rows('001', 'sheet', _mandiri_rows([
        ['01/11/2021 00:00:01', '02/11/2021', 'TRANSFER DARI BUDI SANTOSO', 'R1', '0.00', '1,000,000.00', '9', '07000'],
        ['01/11/2021 00:00:02', '01/11/2021', 'BIAYA ADM', 'R2', '15,000.00', '0.00', '9', '07000'],
        ['01/11/2021 00:00:03', '03/11/2021', '   ', 'R3', None, '25,000.00', '9', '07000'],
    ]))
    assert [r.row_no for r in rows] == [2, 4]
    assert rows[0].transaction_date == '2021-11-02'  # kolom Tgl. Val., bukan Tgl.
    assert rows[0].amount == Decimal('1000000.00')
    assert rows[0].error is None
    assert rows[1].description == ''  # kosong → diisi nama produk oleh build_preview


def test_mandiri_stops_after_two_empty_rows():
    rows = parse.map_rows('001', 'sheet', _mandiri_rows([
        ['x', '01/11/2021', 'A', '', '0', '10.00'],
        ['', '', '', '', '', ''],
        [None, None, None, None, None, None],
        ['x', '02/11/2021', 'SESUDAH 2 KOSONG', '', '0', '20.00'],
    ]))
    assert len(rows) == 1


def test_mandiri_defensive_bad_cells_become_invalid_rows():
    rows = parse.map_rows('001', 'sheet', _mandiri_rows([
        ['x', '01/11/2021', 'NOMINAL TEKS', '', None, 'abc'],
        ['x', '99/99/2021', 'TANGGAL RUSAK', '', None, '10.00'],
        ['x', '01/11/2021', 'LOKAL INDONESIA', '', None, '1.234,56'],
        ['x', '01/11/2021', 'OK', '', None, 50],
    ]))
    assert len(rows) == 4
    for r in rows[:3]:
        assert r.error and r.error.startswith('Format baris tidak valid')
    assert rows[3].error is None and rows[3].amount == Decimal('50')


def test_mandiri_header_fallback_to_legacy_index():
    rows = parse.map_rows('001', 'sheet', [
        ['judul tanpa header'],
        ['x', '05/12/2026', 'TRF DARI AGUS', '', '0', '7,500.00'],
    ])
    assert len(rows) == 1 and rows[0].transaction_date == '2026-12-05'


def test_bsi_sheet_only_cr_iso_date_and_mixed_amount_types():
    rows = parse.map_rows('002', 'sheet', _bsi_rows([
        ['2024-10-01 04:59:07', 'FT1', 'TRANSFER DARI SITI', 'IDR', '10,000.00', None, 'CR', '1'],
        ['2024-10-02 05:00:00', 'FT2', 'BIAYA', 'IDR', '5,000.00', 'DB', None, '1'],
        ['2024-10-31 04:16:00', 'FT3', 'INT', 'IDR', 50, None, 'CR', '1'],
    ]))
    assert [r.row_no for r in rows] == [13, 15]
    assert rows[0].transaction_date == '2024-10-01'
    assert rows[0].amount == Decimal('10000.00')
    assert rows[1].amount == Decimal('50')


def test_bsm_csv_rows_only_k_with_spaces_and_quotes():
    data = _csv_bytes(_bsm_lines([
        ['T1', ' 20200202', ' 05.47', ' K', ' 50000.00', ' 1', ' TRANSFER DARI BUDI, SANTOSO'],
        ['T2', ' 20200203', ' 05.48', ' D', ' 1000.00', ' 1', ' BIAYA'],
        ['T3', ' 20200204', ' 05.49', ' K', ' 20000.00', ' 1', ' SETORAN'],
        [' '],
        ['T4', ' 20200205', ' 05.50', ' K', ' 1.00', ' 1', ' SESUDAH STOP'],
    ]))
    res = parse.parse_statement('002', 'csv', data)
    assert [r.transaction_date for r in res] == ['2020-02-02', '2020-02-04']
    assert res[0].description == 'TRANSFER DARI BUDI, SANTOSO'
    assert res[0].amount == Decimal('50000.00')
    assert res[0].row_no == 12


def test_csv_latin1_fallback_and_binary_rejected():
    data = _csv_bytes(_bsm_lines([['T1', ' 20200202', ' 05.47', ' K', ' 10.00', ' 1', ' DONASI CAFÉ']]),
                      bom=False, encoding='latin-1')
    res = parse.parse_statement('002', 'csv', data)
    assert res[0].description == 'DONASI CAFÉ'
    with pytest.raises(parse.ParseError):
        parse.parse_statement('002', 'csv', b'\x00\x01\x02binary')


def test_xlsx_synthetic_end_to_end_bsi_and_mandiri():
    bsi = parse.parse_statement('002', 'xlsx', _xlsx(_bsi_rows([
        ['2024-10-01 04:59:07', 'FT1', 'TRANSFER DARI SITI', 'IDR', '10,000.00', None, 'CR', '1'],
    ])))
    assert len(bsi) == 1 and bsi[0].amount == Decimal('10000.00')
    mandiri = parse.parse_statement('001', 'xlsx', _xlsx(_mandiri_rows([
        ['01/11/2021 00:00:01', '01/11/2021', 'TRF DARI ANI', '', '0.00', '2,500.00', '1', '07000'],
    ])))
    assert len(mandiri) == 1 and mandiri[0].transaction_date == '2021-11-01'


def test_extension_per_bank_and_unsupported_bank():
    fmt = parse.get_bank_format('001', 'Bank Mandiri')
    with pytest.raises(parse.UnsupportedFormatError, match='Bank Mandiri hanya mendukung'):
        parse.ensure_extension(fmt, 'csv')
    parse.ensure_extension(parse.get_bank_format('002', 'BSI'), 'csv')
    for code in ('003', '004', '005', '006', ''):
        with pytest.raises(parse.UnsupportedFormatError, match='Format mutasi bank Bank X belum didukung'):
            parse.get_bank_format(code, 'Bank X')
    assert parse.accepted_extensions('001') == ['xls', 'xlsx']
    assert parse.accepted_extensions('002') == ['csv', 'xls', 'xlsx']
    assert parse.accepted_extensions('003') == []


def test_corrupt_files_raise_parse_error_not_crash():
    with pytest.raises(parse.ParseError):
        parse.parse_statement('001', 'xls', b'\xd0\xcf\x11\xe0bukan-xls')
    with pytest.raises(parse.ParseError):
        parse.parse_statement('001', 'xlsx', b'PK\x03\x04rusak')


def test_data_row_limit(monkeypatch):
    monkeypatch.setattr(parse, 'MAX_DATA_ROWS', 2)
    with pytest.raises(parse.ParseError, match='batas'):
        parse.map_rows('001', 'sheet', _mandiri_rows([['x', '01/11/2021', 'A', '', '0', '1.00']] * 3))


def test_parse_async_offloads_to_thread(monkeypatch):
    calls = []
    sentinel = object()

    def spy(*args):
        calls.append((threading.get_ident(), args))
        return sentinel

    monkeypatch.setattr(parse, 'parse_statement', spy)

    async def main():
        return threading.get_ident(), await parse.parse_statement_async('001', 'xls', b'd')

    loop_thread, res = asyncio.run(main())
    assert res is sentinel
    (thread, args), = calls
    assert thread != loop_thread and args == ('001', 'xls', b'd')


# ── build_preview: deskripsi, donor, periode, duplikat ────────────────────────

def _srow(row_no, d, desc, amt, error=None):
    return parse.StatementRow(row_no=row_no, transaction_date=d, description=desc,
                              amount=None if amt is None else Decimal(str(amt)), error=error)


def _preview(rows, **kw):
    base = dict(filename='m.xls', bank_code='001', bank_name='Bank Mandiri', bank_account_no='123',
                product_name='ZAKAT PROFESI', existing_keys=set(), period_errors={},
                donor_map={}, default_donor_id=1)
    base.update(kw)
    return parse.build_preview(rows, **base)


def test_preview_description_cleanup_and_donor_status():
    res = _preview([
        _srow(2, '2026-12-01', 'TRANSFER DARI\nBUDI `SANTOSO`', 100),
        _srow(3, '2026-12-01', '', 200),
        _srow(4, '2026-12-01', 'TRF DARI ANI', 300),
    ], donor_map={'BUDI SANTOSO': 120})
    r0, r1, r2 = res.rows
    assert r0.description == 'TRANSFER DARI BUDI SANTOSO'
    assert (r0.donor_id, r0.is_donor_registered, r0.donor_name_from_desc) == (120, 'T', 'BUDI SANTOSO')
    assert r1.description == 'ZAKAT PROFESI'
    assert (r1.donor_id, r1.is_donor_registered, r1.donor_name_from_desc) == (1, 'F', '')
    assert (r2.donor_id, r2.is_donor_registered, r2.donor_name_from_desc) == (1, 'F', 'ANI')
    assert res.summary.total_record == 3 and res.summary.total_valid == 3
    assert res.summary.total_amount == 600
    assert res.rows[0].bank_account_no == '123' and res.bank_code == '001'


def test_preview_duplicate_vs_db_but_not_within_file_and_overrides_period():
    key = parse.dup_key('2026-12-01', 'TRANSFER KEMBAR', Decimal('100'))
    res = _preview([
        _srow(2, '2026-12-02', 'TRANSFER KEMBAR', 100),
        _srow(3, '2026-12-02', 'TRANSFER KEMBAR', 100),  # kembar dalam file: sah (A6)
        _srow(4, '2026-12-01', 'TRANSFER KEMBAR', 100),  # sudah ada di DB
        _srow(5, '2026-11-01', 'LAMA', 50),               # periode tertutup
        _srow(6, '2026-12-01', 'X', None, error='Format baris tidak valid: nominal'),
        _srow(7, '2026-12-01', 'NOL', 0),
    ], existing_keys={key, parse.dup_key('2026-11-01', 'LAMA', Decimal('50.00'))},
        period_errors={'2026-11-01': 'Tanggal posting 01-11-2026 sudah ditutup'})
    msgs = {r.row_no: r.process_message for r in res.rows}
    assert msgs[2] == 'Valid' and msgs[3] == 'Valid'
    assert msgs[4] == 'Data sudah pernah di upload'
    assert msgs[5] == 'Data sudah pernah di upload'  # duplikat menimpa pesan periode
    assert msgs[6].startswith('Format baris tidak valid')
    assert msgs[7] == 'Nominal tidak valid'
    assert res.summary.total_invalid == 4
    assert [i.row_no for i in res.invalid_rows] == [4, 5, 6, 7]


def test_preview_period_error_message():
    res = _preview([_srow(2, '2026-11-01', 'A', 10)], period_errors={'2026-11-01': 'Periode ditutup'})
    assert not res.rows[0].is_valid and res.rows[0].process_message == 'Periode ditutup'


# ── Repository: duplikat per rekening + discriminator ─────────────────────────

@pytest.fixture
def capture_sql(monkeypatch):
    calls: list[tuple[str, tuple]] = []
    state = {'all': [], 'one': None}

    async def fake_all(sql, *args, conn=None):
        calls.append((sql, args))
        return state['all']

    async def fake_one(sql, *args, conn=None):
        calls.append((sql, args))
        return state['one']

    monkeypatch.setattr(repo, 'fetch_all', fake_all)
    monkeypatch.setattr(repo, 'fetch_one', fake_one)
    return calls, state


def test_existing_keys_scoped_per_account_and_multi_bank_items(capture_sql):
    calls, state = capture_sql
    state['all'] = [{'tdate': '2026-12-01', 'description': ' A ', 'amount': Decimal('100.0')}]
    keys = asyncio.run(repo.get_existing_keys('BANK0001', '0700', date(2026, 12, 1), date(2026, 12, 3)))
    assert keys == {parse.dup_key('2026-12-01', 'A', Decimal('100'))}
    sql, args = calls[0]
    assert "b.batchuploadtype = 'B'" in sql and 'b.accountno = $1' in sql
    assert "b.batchuploadtype = 'M'" in sql and 'i.bankaccountno = $2' in sql
    assert '::' not in sql
    assert args == ('BANK0001', '0700', date(2026, 12, 1), date(2026, 12, 4))


def test_list_detail_delete_queries_hardcode_type_b(capture_sql):
    calls, state = capture_sql
    state['one'] = {'cnt': 0}
    asyncio.run(repo.list_batches(page=1, limit=25, begin='2026-01-01', end=None, search='x',
                                  scope_branch='002'))
    asyncio.run(repo.get_batch_by_id(5, scope_branch='002'))
    asyncio.run(repo.has_pending_delete_submission(5))
    for sql, _ in calls[:3]:
        assert "batchuploadtype = 'B'" in sql and '::' not in sql
    assert 'b.branchcode = $' in calls[0][0] and '002' in calls[0][1]
    assert 'b.branchcode = $' in calls[2][0]
    assert "entity_type = 'zis_non_routine_delete'" in calls[3][0]


# ── Service: revalidasi submit ────────────────────────────────────────────────

BANK = {'accountno': 'BANK0001', 'bank_account_no': '0700', 'account_name': 'ZAKAT', 'bank_code': '001',
        'bank_name': 'Bank Mandiri', 'productid': 518, 'branch_code': '001'}
PRODUCT = {'productid': 518, 'productname': 'ZAKAT PROFESI', 'fundcategory': 'Z', 'percentageofamilfunds': 0,
           'product_accountno': 'C01.002'}


@pytest.fixture
def fake_repo(monkeypatch):
    state = {
        'bank': dict(BANK), 'product': dict(PRODUCT), 'keys': set(), 'period': {},
        'donors': {'BUDI SANTOSO': 120}, 'default_donor': 1, 'product_calls': [], 'saved': [],
        'batch': None, 'pending': False, 'dates': [],
        'integrity': {'totalrecord': 2, 'item_count': 2, 'tx_count': 2},
    }

    async def get_integrity(batch_id, conn=None):
        return state['integrity']

    async def get_bank_account(account_no, scope_branch=None, conn=None):
        state['bank_call'] = (account_no, scope_branch)
        return state['bank']

    async def get_default_product(bank, branch_code, conn=None):
        state['product_calls'].append(branch_code)
        if bank.get('productid') is None:
            raise repo.DefaultProductError('Bank yang dipilih belum memiliki produk default')
        if state['product'] is None:
            raise repo.DefaultProductError('Rekening produk untuk cabang X belum tersedia')
        return state['product']

    async def get_existing_keys(account_no, bank_account_no, dmin, dmax, conn=None):
        return state['keys']

    async def check_dates_open(dates):
        return {d: m for d, m in state['period'].items() if d in dates}

    async def find_donors(names, conn=None):
        return {n: i for n, i in state['donors'].items() if n in names}

    async def get_default_donor_id():
        return state['default_donor']

    async def get_batch_by_id(batch_id, scope_branch=None):
        return state['batch']

    async def has_pending(batch_id):
        return state['pending']

    async def get_dates(batch_id, conn=None):
        return state['dates']

    async def fake_save(**kw):
        state['saved'].append(kw)
        return {'submission_id': 9, 'status': 'PENDING'}

    monkeypatch.setattr(repo, 'get_bank_account', get_bank_account)
    monkeypatch.setattr(repo, 'get_default_product', get_default_product)
    monkeypatch.setattr(repo, 'get_existing_keys', get_existing_keys)
    monkeypatch.setattr(repo, 'check_dates_open', check_dates_open)
    monkeypatch.setattr(repo, 'find_individual_donors_by_names', find_donors)
    monkeypatch.setattr(repo, 'get_default_donor_id', get_default_donor_id)
    monkeypatch.setattr(repo, 'get_batch_by_id', get_batch_by_id)
    monkeypatch.setattr(repo, 'has_pending_delete_submission', has_pending)
    monkeypatch.setattr(repo, 'get_batch_transaction_dates', get_dates)
    monkeypatch.setattr(repo, 'get_batch_integrity', get_integrity)
    monkeypatch.setattr(auth_svc, 'save_and_submit', fake_save)
    return state


def _row(**kw) -> dict:
    base = {'row_no': 2, 'transaction_date': '2026-12-01', 'description': 'TRANSFER DARI BUDI SANTOSO',
            'amount': 500000, 'donor_id': 120, 'donor_name_from_desc': 'BUDI SANTOSO',
            'is_donor_registered': 'T', 'is_valid': True, 'process_message': 'Valid'}
    base.update(kw)
    return base


def _req(rows=None, **kw) -> SubmitRequest:
    body = {'filename': 'mutasi.xls', 'description': 'zis desember', 'account_no': 'BANK0001',
            'rows': [_row()] if rows is None else rows}
    body.update(kw)
    return SubmitRequest(**body)


def _submit(req, user='RAIS', branch='002', scope=None):
    return asyncio.run(service.submit_upload(req, user, branch, scope_branch=scope))


def test_submit_success_payload_built_by_server(fake_repo):
    req = _req(rows=[_row(amount=100, donor_id=999, is_donor_registered='T', donor_name_from_desc='PALSU'),
                     _row(row_no=3, description='TRF DARI ANI', amount=50.5, is_valid=True)],
               total_amount=1)
    res = _submit(req, scope='002')
    assert res['submission_id'] == 9
    saved, = fake_repo['saved']
    assert saved['entity_type'] == 'zis_non_routine_upload'
    assert saved['user_id'] == 'RAIS' and saved['branch_code'] == '002'
    p = saved['payload']
    assert p['description'] == 'ZIS DESEMBER'
    assert p['bank_code'] == '001' and p['product_id'] == 518 and p['account_no'] == 'BANK0001'
    assert p['total_amount'] == 150.5 and p['total_rows'] == 2
    assert p['scope_branch'] == '002'  # m8: dicek ulang dispatcher
    r0, r1 = p['rows']
    assert (r0['donor_id'], r0['is_donor_registered'], r0['donor_name_from_desc']) == (120, 'T', 'BUDI SANTOSO')
    assert (r1['donor_id'], r1['is_donor_registered'], r1['donor_name_from_desc']) == (1, 'F', 'ANI')
    assert 'is_valid' not in r0
    assert fake_repo['product_calls'] == ['002']  # cabang inputer saja, tanpa fallback '001'
    assert fake_repo['bank_call'] == ('BANK0001', '002')


@pytest.mark.parametrize('bad', [0, -5, float('nan'), float('inf'), 1.001])
def test_submit_rejects_bad_amount(fake_repo, bad):
    with pytest.raises(service.RowValidationError):
        _submit(_req(rows=[_row(amount=bad)]))
    assert not fake_repo['saved']


@pytest.mark.parametrize('kw', [{'transaction_date': '2026-13-40'}, {'transaction_date': ''},
                                {'is_valid': False, 'process_message': 'Data sudah pernah di upload'}])
def test_submit_rejects_bad_rows(fake_repo, kw):
    with pytest.raises(service.RowValidationError):
        _submit(_req(rows=[_row(**kw)]))
    assert not fake_repo['saved']


def test_submit_rejects_empty_description_and_rows(fake_repo):
    with pytest.raises(ValueError, match='Keterangan'):
        _submit(_req(description='   '))
    with pytest.raises(ValueError, match='Tidak ada data'):
        _submit(_req(rows=[]))
    assert not fake_repo['saved']


def test_submit_requires_actor_and_branch(fake_repo):
    with pytest.raises(MissingIdentityError):
        _submit(_req(), user='')
    with pytest.raises(ValueError, match='Cabang'):
        _submit(_req(), branch='')


def test_submit_account_out_of_scope_is_lookup_error(fake_repo):
    fake_repo['bank'] = None
    with pytest.raises(LookupError):
        _submit(_req(), scope='009')


def test_submit_unsupported_bank(fake_repo):
    fake_repo['bank'] = dict(BANK, bank_code='003', bank_name='Bank Mandiri Taspen')
    with pytest.raises(parse.UnsupportedFormatError, match='belum didukung'):
        _submit(_req())


def test_submit_product_missing_no_fallback(fake_repo):
    fake_repo['product'] = None
    with pytest.raises(repo.DefaultProductError):
        _submit(_req())
    assert fake_repo['product_calls'] == ['002']


def test_submit_rechecks_period_and_duplicate(fake_repo):
    fake_repo['period'] = {'2026-12-01': 'Tanggal posting 01-12-2026 sudah ditutup'}
    with pytest.raises(service.RowValidationError, match='ditutup'):
        _submit(_req())
    fake_repo['period'] = {}
    fake_repo['keys'] = {parse.dup_key('2026-12-01', 'TRANSFER DARI BUDI SANTOSO', Decimal('500000'))}
    with pytest.raises(service.RowValidationError, match='pernah di upload'):
        _submit(_req())
    assert not fake_repo['saved']


def test_submit_within_file_twins_allowed(fake_repo):
    _submit(_req(rows=[_row(), _row(row_no=3)]))
    assert len(fake_repo['saved']) == 1


# ── Service: guard hapus (K2) ─────────────────────────────────────────────────

BATCH = {'batchid': 77, 'filename': 'm.xls', 'description': 'D', 'accountno': 'BANK0001', 'totalrecord': 2,
         'totalamount': Decimal('150'), 'authstatus': 'A', 'branchcode': '001'}


def _delete(user='RAIS', branch='001', scope=None):
    return asyncio.run(service.submit_delete(77, user, branch, scope_branch=scope))


def test_delete_not_found_or_out_of_scope(fake_repo):
    with pytest.raises(LookupError):
        _delete(scope='009')


def test_delete_pending_conflict(fake_repo):
    fake_repo['batch'] = dict(BATCH)
    fake_repo['pending'] = True
    with pytest.raises(service.DeleteConflictError, match='pengajuan hapus'):
        _delete()


def test_delete_requires_authorized_batch(fake_repo):
    fake_repo['batch'] = dict(BATCH, authstatus='P')
    with pytest.raises(service.DeleteConflictError):
        _delete()


def test_delete_blocked_when_period_closed(fake_repo):
    fake_repo['batch'] = dict(BATCH)
    fake_repo['dates'] = [date(2025, 2, 28), date(2026, 12, 1)]
    fake_repo['period'] = {'2025-02-28': 'Tanggal posting 28-02-2025 sudah ditutup'}
    with pytest.raises(service.DeleteConflictError, match='Periode akuntansi 2025-02 sudah ditutup'):
        _delete()
    assert not fake_repo['saved']


def test_delete_blocked_on_integrity_anomaly(fake_repo):  # m7
    fake_repo['batch'] = dict(BATCH)
    fake_repo['dates'] = [date(2026, 12, 1)]
    fake_repo['integrity'] = {'totalrecord': 2, 'item_count': 2, 'tx_count': 1}
    with pytest.raises(service.DeleteConflictError, match='tidak konsisten'):
        _delete()
    assert not fake_repo['saved']


def test_detail_can_delete_false_on_anomaly(fake_repo, monkeypatch):
    fake_repo['batch'] = dict(BATCH, uploaddate='2026-12-01', uploaduser='RAIS', authorizeduser='HADI')
    fake_repo['integrity'] = {'totalrecord': 3, 'item_count': 2, 'tx_count': 2}

    async def items(batch_id):
        return []

    monkeypatch.setattr(repo, 'get_batch_items', items)
    d = asyncio.run(service.get_batch_detail(77))
    assert d.can_delete is False and 'tidak konsisten' in d.delete_blocked_reason


def test_delete_submits_server_payload(fake_repo):
    fake_repo['batch'] = dict(BATCH)
    fake_repo['dates'] = [date(2026, 12, 1)]
    res = _delete()
    assert res['submission_id'] == 9
    saved, = fake_repo['saved']
    assert saved['entity_type'] == 'zis_non_routine_delete'
    assert saved['payload'] == {
        'batch_id': 77, 'filename': 'm.xls', 'description': 'D', 'account_no': 'BANK0001',
        'total_rows': 2, 'total_amount': 150.0, 'journal_dates': ['2026-12-01'],
    }


def test_detail_reports_can_delete(fake_repo, monkeypatch):
    fake_repo['batch'] = dict(BATCH, uploaddate='2026-12-01', uploaduser='RAIS', authorizeduser='HADI',
                              bank_account_no='0700', account_name='ZAKAT', bank_name='Bank Mandiri')
    fake_repo['dates'] = [date(2025, 2, 28)]
    fake_repo['period'] = {'2025-02-28': 'x'}

    async def items(batch_id):
        return [{'batchitemid': 1, 'transactiondate': '2025-02-28', 'description': 'A', 'amount': Decimal('5'),
                 'tx_no': 'KM-1', 'donorid': 1, 'donornamefromdesc': '', 'iscreatenewdonor': 'F'}]

    monkeypatch.setattr(repo, 'get_batch_items', items)
    d = asyncio.run(service.get_batch_detail(77, scope_branch=None))
    assert d.can_delete is False and '2025-02' in d.delete_blocked_reason
    assert d.items[0].donor_status == '0' and d.items[0].transaction_no == 'KM-1'


# ── Otorisasi: extractor/limit & registry ─────────────────────────────────────

def _extract(rows):
    return auth_svc.ENTITY_AMOUNT_EXTRACTOR['zis_non_routine_upload']({'rows': rows})


def test_extractor_sums_server_amounts():
    assert _extract([{'amount': 100}, {'amount': 50.5}]) == 150.5


@pytest.mark.parametrize('bad', [-1, 0, float('nan'), float('inf'), 'abc', True, None, [1]])
def test_extractor_fail_closed(bad):
    assert _extract([{'amount': 10}, {'amount': bad}]) is None


def test_extractor_fail_closed_empty():
    assert _extract([]) is None
    assert auth_svc.ENTITY_AMOUNT_EXTRACTOR['zis_non_routine_upload']({}) is None
    assert _extract(['x']) is None


def test_transaction_codes_and_dispatchers_registered():
    assert auth_svc.ENTITY_TRANSACTION_CODE['zis_non_routine_upload'] == 'SDULBA'
    assert auth_svc.ENTITY_TRANSACTION_CODE['upload_penghimpunan'] == 'SDULBA'
    assert 'zis_non_routine_delete' not in auth_svc.ENTITY_TRANSACTION_CODE
    assert 'zis_non_routine_upload' not in auth_svc.HOLD_GUARDED_ENTITIES
    auth_svc._register_defaults()
    assert auth_svc._DISPATCHERS['zis_non_routine_upload'] is commit.create_from_payload
    assert auth_svc._DISPATCHERS['zis_non_routine_delete'] is commit.delete_from_payload


def test_closing_precheck_knows_new_entities():
    from app.modules.finance.closing import precheck
    today = date(2026, 12, 18)
    up = precheck.POSTING_ENTITY_DATE['zis_non_routine_upload']
    assert up({'rows': [{'transaction_date': '2026-12-02'}, {'transaction_date': '2026-12-01'}]}, today) == date(2026, 12, 1)
    de = precheck.POSTING_ENTITY_DATE['zis_non_routine_delete']
    assert de({'journal_dates': ['2026-12-01']}, today) == date(2026, 12, 1)


# ── Router ────────────────────────────────────────────────────────────────────

@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(znr_router.router)
    return TestClient(app)


P = znr_router.router.prefix


def test_router_prefix():
    assert P == '/finance/upload/zis-non-routine'


def test_router_parse_maps_errors(client, monkeypatch):
    async def unsupported(**kw):
        raise parse.UnsupportedFormatError('Bank Mandiri hanya mendukung file .xls, .xlsx')

    monkeypatch.setattr(service, 'parse_upload', unsupported)
    files = {'file': ('a.csv', b'x,y\n', 'text/csv')}
    r = client.post(P + '/parse', data={'account_no': 'BANK0001', 'branch_code': '001'}, files=files)
    assert r.status_code == 422 and r.json()['error']['code'] == 'INVALID_FORMAT'

    async def broken(**kw):
        raise parse.ParseError('File tidak dapat dibaca')

    monkeypatch.setattr(service, 'parse_upload', broken)
    r = client.post(P + '/parse', data={'account_no': 'BANK0001', 'branch_code': '001'}, files=files)
    assert r.status_code == 400 and r.json()['error']['code'] == 'PARSE_ERROR'

    async def missing(**kw):
        raise LookupError('Rekening bank tidak ditemukan')

    monkeypatch.setattr(service, 'parse_upload', missing)
    r = client.post(P + '/parse', data={'account_no': 'X', 'branch_code': '001'}, files=files)
    assert r.status_code == 404


def test_router_parse_rejects_bad_extension_and_size(client, monkeypatch):
    r = client.post(P + '/parse', data={'account_no': 'A', 'branch_code': '001'},
                    files={'file': ('a.exe', b'MZ', 'application/octet-stream')})
    assert r.status_code == 422 and r.json()['error']['code'] == 'INVALID_FORMAT'
    monkeypatch.setattr(znr_router, 'MAX_FILE_BYTES', 10)
    r = client.post(P + '/parse', data={'account_no': 'A', 'branch_code': '001'},
                    files={'file': ('a.csv', b'x' * 11, 'text/csv')})
    assert r.status_code == 413


def test_router_submit_and_delete_error_codes(client, fake_repo):
    body = {'filename': 'm.xls', 'description': 'd', 'account_no': 'BANK0001', 'rows': [_row(amount=-1)]}
    r = client.post(P + '/submit', params={'user_id': 'RAIS', 'branch_code': '001'}, json=body)
    assert r.status_code == 422 and r.json()['error']['code'] == 'VALIDATION_ERROR'
    r = client.post(P + '/submit', params={'user_id': 'RAIS', 'branch_code': '001'}, json={**body, 'rows': []})
    assert r.status_code == 400 and r.json()['error']['code'] == 'SUBMIT_ERROR'
    r = client.post(P + '/submit', params={'branch_code': '001'}, json={**body, 'rows': [_row()]})
    assert r.status_code == 400
    r = client.post(P + '/submit', params={'user_id': 'RAIS', 'branch_code': '001'}, json={**body, 'rows': [_row()]})
    assert r.status_code == 200 and r.json()['data']['entity_type'] == 'zis_non_routine_upload'

    r = client.delete(P + '/batches/77', params={'user_id': 'RAIS', 'branch_code': '001'})
    assert r.status_code == 404
    fake_repo['batch'] = dict(BATCH)
    fake_repo['pending'] = True
    r = client.delete(P + '/batches/77', params={'user_id': 'RAIS', 'branch_code': '001'})
    assert r.status_code == 409 and r.json()['error']['code'] == 'DELETE_CONFLICT'


def test_router_detail_404_for_non_b_batch(client, fake_repo):
    r = client.get(P + '/batches/5', params={'scope_branch': '001'})
    assert r.status_code == 404 and r.json()['error']['code'] == 'NOT_FOUND'


def test_router_defaults_422_without_product(client, fake_repo):
    fake_repo['bank'] = dict(BANK, productid=None)
    r = client.get(P + '/banks/BANK0001/defaults', params={'branch_code': '001'})
    assert r.status_code == 422 and 'produk default' in r.json()['error']['message']


# ── Dispatcher (koneksi palsu perekam) ────────────────────────────────────────

class FakeConn:
    def __init__(self, fetchrow_handler=None, fetch_handler=None, taken_numbers=()):
        self.calls: list[tuple[str, str, tuple]] = []
        self.seq = 1000
        self.fetchrow_handler = fetchrow_handler or (lambda sql, args: None)
        self.fetch_handler = fetch_handler or (lambda sql, args: [])
        self.taken = set(taken_numbers)

    def transaction(self):
        @asynccontextmanager
        async def tx():
            yield self
        return tx()

    async def execute(self, sql, *args):
        self.calls.append(('execute', sql, args))
        return 'OK'

    async def fetchval(self, sql, *args):
        self.calls.append(('fetchval', sql, args))
        if 'nextval' in sql:
            self.seq += 1
            return self.seq
        if 'SELECT EXISTS' in sql:
            return args[0] in self.taken
        return None

    def _fetch_taken(self, sql, args):
        if 'transactionno LIKE' in sql:
            return [{'transactionno': n} for n in self.taken if n.startswith(args[0].rstrip('%'))]
        return None

    async def fetchrow(self, sql, *args):
        self.calls.append(('fetchrow', sql, args))
        return self.fetchrow_handler(sql, args)

    async def fetch(self, sql, *args):
        self.calls.append(('fetch', sql, args))
        taken = self._fetch_taken(sql, args)
        return taken if taken is not None else self.fetch_handler(sql, args)

    def inserts(self, table):
        return [c for c in self.calls if c[0] == 'execute' and f'INSERT INTO {table}' in c[1]]

    def updates(self, fragment):
        return [c for c in self.calls if c[0] == 'execute' and fragment in c[1]]


class FakePool:
    def __init__(self, conn):
        self.conn = conn

    def acquire(self):
        conn = self.conn

        @asynccontextmanager
        async def acq():
            yield conn
        return acq()


@pytest.fixture
def dispatch_env(monkeypatch):
    state = {'keys': set(), 'closed': set(), 'donors': {'BUDI SANTOSO': 120}, 'created': [],
             'bank': dict(BANK)}
    conn = FakeConn(fetchrow_handler=lambda sql, args: {'donorid': args[0], 'donorno': 'P1', 'donorname': 'X'}
                    if 'FROM fund.donor WHERE' in sql else None)
    monkeypatch.setattr(commit, 'get_pool', lambda: FakePool(conn))

    async def bank(account_no, scope_branch=None, conn=None):
        return state['bank']

    async def product(bank_row, branch_code, conn=None):
        assert branch_code == '002'
        return dict(PRODUCT)

    async def keys(*a, **kw):
        return state['keys']

    async def donors(names, conn=None):
        return {n: i for n, i in state['donors'].items() if n in names}

    async def period(c, d):
        if d in state['closed']:
            raise PeriodClosedError(f'Tanggal posting {d} sudah ditutup')
        return {'fl_accountingyear': d.year, 'fl_accountingperiode': d.month, 'periode_code': 'X'}

    async def default_donor(c):
        return (1, 'P0000001', 'HAMBA ALLAH')

    async def create_donor(c, *, donor_name, join_date, branch_code):
        state['created'].append((donor_name, join_date, branch_code))
        return (500, 'P0000500', donor_name)

    async def gl_cash(c, acct):
        return '1110101'

    async def info(c, acct):
        return {'branch_code': '001', 'account_name': acct}

    async def gl_coll(c, acct, fe):
        return '4110101'

    async def lines(c, items, tx_branch_code):
        state.setdefault('posting', []).append(items)
        return []

    async def journal(c, **kw):
        state.setdefault('journals', []).append(kw)

    monkeypatch.setattr(repo, 'get_bank_account', bank)
    monkeypatch.setattr(repo, 'get_default_product', product)
    monkeypatch.setattr(repo, 'get_existing_keys', keys)
    monkeypatch.setattr(repo, 'find_individual_donors_by_names', donors)
    monkeypatch.setattr(commit, 'assert_posting_date_open', period)
    monkeypatch.setattr(commit, '_get_default_donor', default_donor)
    monkeypatch.setattr(commit, '_create_nonemployee_individual_donor', create_donor)
    monkeypatch.setattr(commit, 'gl_for_cash_account', gl_cash)
    monkeypatch.setattr(commit, 'account_info', info)
    monkeypatch.setattr(commit, 'gl_for_collection', gl_coll)
    monkeypatch.setattr(commit, 'build_lines', lines)
    monkeypatch.setattr(commit, 'write_journal', journal)
    monkeypatch.setattr(commit, '_now_wib', lambda: datetime(2026, 12, 18, 16, 11, 43))
    state['conn'] = conn
    return state


def _payload(rows=None, **kw):
    p = {'filename': 'm.xls', 'description': 'ZIS DES', 'account_no': 'BANK0001', 'bank_code': '999',
         'product_id': 1, 'rows': rows or [
             {'row_no': 2, 'transaction_date': '2026-12-01', 'description': 'TRANSFER DARI BUDI SANTOSO',
              'amount': 100, 'donor_id': 777, 'is_donor_registered': 'T'},
             {'row_no': 3, 'transaction_date': '2026-12-03', 'description': 'TRF DARI ANI', 'amount': 50.5},
             {'row_no': 4, 'transaction_date': '2026-12-02', 'description': 'TRF DARI ANI', 'amount': 10},
         ]}
    p.update(kw)
    return p


def _create(payload=None, branch='002', authorized_by='SPVKEU1'):
    return asyncio.run(commit.create_from_payload(payload or _payload(), 'RAIS', branch,
                                                  authorized_by=authorized_by))


# Indeks argumen INSERT transaction.transaction (lihat commit.create_from_payload)
TX_ID, TX_DATE, TX_TIME, TX_ACTUAL, TX_DESC, TX_INPUTER, TX_CHANNEL_ACCT, TX_BRANCH, TX_BATCH, TX_DONOR = range(10)


def test_dispatcher_posts_batch_b_sdulba_journal(dispatch_env):
    batch_id = _create()
    conn = dispatch_env['conn']
    hdr, = conn.inserts('transaction.batchupload ')
    assert "'B'" in hdr[1] and hdr[2][0] == batch_id
    assert hdr[2][3:7] == ('002', 'BANK0001', 'RAIS', 'SPVKEU1')  # branch, accountno, uploaduser, authorizeduser
    items = conn.inserts('transaction.batchuploaditem')
    assert len(items) == 3 and all("'T'" in i[1] for i in items)  # validationstatus 'T'
    txs = conn.inserts('transaction.transaction ')
    assert len(txs) == 3 and all("'SDULBA'" in t[1] for t in txs)
    tx_no = next(a for a in txs[0][2] if isinstance(a, str) and a.startswith('KM-'))
    assert tx_no.startswith('KM-2026-002-LAZ-')
    ti = conn.inserts('transaction.transactionitem')
    assert [("'C'" in t[1]) for t in ti[:2]] == [True, False]  # kredit produk lalu debet bank
    ati = conn.inserts('transaction.accounttransactionitem')
    assert "'D'" in ati[0][1] and ati[0][2][2] == 1  # fundentity Z → 1
    assert dispatch_env['created'] == [('ANI', date(2026, 12, 2), '002')]
    assert txs[0][2][TX_DONOR] == 120  # donor terdaftar di-resolve ulang dari deskripsi
    assert len(dispatch_env['journals']) == 3
    assert dispatch_env['journals'][0]['journal_type'] == 'SDULBA'
    lock = [c for c in conn.calls if 'pg_advisory_xact_lock' in c[1]]
    assert lock and 'BANK0001' in lock[0][2][0]


def test_dispatcher_rate_and_ekuivalen_amount(dispatch_env):  # B1
    _create()
    conn = dispatch_env['conn']
    for t in conn.inserts('transaction.transactionitem'):
        # ekuivalenamount (double) memakai $4 amount (numeric) → wajib CAST agar asyncpg tidak ambigu
        assert 'rate, ekuivalenamount' in t[1] and "1, CAST($4 AS numeric), 'A'" in t[1]
    tx = conn.inserts('transaction.transaction ')[0]
    assert 'currencycode, rate' in tx[1] and "'IDR', 1," in tx[1]


def test_dispatcher_dates_audit_channel_parity(dispatch_env):  # M2, m2, m3
    _create()
    conn = dispatch_env['conn']
    tx = conn.inserts('transaction.transaction ')[0]
    args = tx[2]
    assert args[TX_DATE] == date(2026, 12, 18)          # tanggal proses (WIB)
    assert args[TX_ACTUAL] == date(2026, 12, 1)         # tanggal mutasi
    assert args[TX_TIME] == datetime(2026, 12, 18, 16, 11, 43)
    assert "'SDULBA', NULL," in tx[1]                   # channelcode NULL
    assert 'AUTO APPROVAL' in args and "'A', $3, 'I', $3" in tx[1]
    assert dispatch_env['journals'][0]['tx_date'] == date(2026, 12, 1)  # journal_date = mutasi
    jupd = conn.updates('UPDATE transaction.journal SET transaction_date')
    assert len(jupd) == 3 and jupd[0][2][1] == datetime(2026, 12, 18, 16, 11, 43)


def test_dispatcher_sets_journalblockid(dispatch_env):  # M3
    _create()
    conn = dispatch_env['conn']
    blocks = conn.inserts('transaction.journalblock')
    upd = conn.updates('SET journalblockid')
    assert len(upd) == 3
    tx_ids = [t[2][TX_ID] for t in conn.inserts('transaction.transaction ')]
    assert [(u[2][0], u[2][1]) for u in upd] == [(tx, b[2][0]) for tx, b in zip(tx_ids, blocks)]


def test_dispatcher_bank_item_accounttitype_null(dispatch_env):  # m1
    _create()
    ati = dispatch_env['conn'].inserts('transaction.accounttransactionitem')
    assert 'VALUES ($1, NULL, $2' in ati[1][1]


def test_dispatcher_transaction_batch_per_mutation_date(dispatch_env):  # m4
    _create()
    conn = dispatch_env['conn']
    tb = conn.inserts('transaction.transactionbatch')
    assert len(tb) == 3  # 3 tanggal mutasi berbeda
    assert tb[0][2][1] == date(2026, 12, 1) and tb[0][2][3] == 'SPVKEU1'
    assert tb[0][2][2] == 'SPVKEU1_01/12/2026'
    txs = conn.inserts('transaction.transaction ')
    assert txs[0][2][TX_BATCH] == tb[0][2][0]


def test_dispatcher_skips_taken_transaction_numbers(dispatch_env, monkeypatch):  # M4
    taken = {f'KM-2026-002-LAZ-{n:07d}' for n in range(1001, 1010)} | {'SDULBA.2026.12.0001011'}
    conn = FakeConn(fetchrow_handler=dispatch_env['conn'].fetchrow_handler, taken_numbers=taken)
    monkeypatch.setattr(commit, 'get_pool', lambda: FakePool(conn))
    rows = [{'row_no': i, 'transaction_date': '2026-12-01', 'description': f'A{i}', 'amount': 1} for i in (1, 2)]
    _create(_payload(rows=rows))
    txs = conn.inserts('transaction.transaction ')
    tx_nos = [next(a for a in t[2] if isinstance(a, str) and a.startswith('KM-')) for t in txs]
    j_nos = [next(a for a in t[2] if isinstance(a, str) and a.startswith('SDULBA.')) for t in txs]
    assert tx_nos[0] == 'KM-2026-002-LAZ-0001010'          # 1001..1009 dilewati
    assert j_nos[0] == 'SDULBA.2026.12.0001012'            # 1011 terpakai di journal
    assert len(set(tx_nos)) == 2 and not set(tx_nos) & taken
    like = [c for c in conn.calls if c[0] == 'fetch' and 'transactionno LIKE' in c[1]]
    assert len(like) == 1  # nomor terpakai dimuat sekali per prefix per batch


def test_unique_number_gives_up_with_clear_error(monkeypatch):
    monkeypatch.setattr(commit, 'MAX_NUMBER_ATTEMPTS', 5)
    conn = FakeConn(taken_numbers={f'X-{n:07d}' for n in range(1001, 1100)})
    with pytest.raises(ValueError, match='nomor unik'):
        asyncio.run(commit._next_transaction_no(conn, {}, 'X-'))

    class AlwaysTaken(FakeConn):
        async def fetchval(self, sql, *args):
            return True if 'EXISTS' in sql else 1

    with pytest.raises(ValueError, match='nomor unik'):
        asyncio.run(commit._next_journal_no(AlwaysTaken(), 'J.'))


def test_dispatcher_auto_approved_uses_system_approver(dispatch_env):  # M1 auto
    _create(authorized_by=commit.AUTO_APPROVER)
    conn = dispatch_env['conn']
    hdr, = conn.inserts('transaction.batchupload ')
    assert hdr[2][6] == 'SYSTEM_AUTO' == auth_svc.AUTO_APPROVER
    tb = conn.inserts('transaction.transactionbatch')
    assert tb[0][2][3] == 'RAIS'  # transactionbatch: user nyata (maker) bila tanpa approver


def test_dispatcher_requires_authorizer(monkeypatch):
    monkeypatch.setattr(commit, 'get_pool', lambda: (_ for _ in ()).throw(AssertionError('no DB')))
    with pytest.raises(ValueError, match='pengotorisasi'):
        _create(authorized_by=None)


def test_dispatcher_scope_branch_defense(dispatch_env):  # m8
    with pytest.raises(ValueError, match='scope cabang'):
        _create(_payload(scope_branch='001'))  # submission cabang 002, scope user 001
    dispatch_env['bank'] = dict(BANK, branch_code='001')
    with pytest.raises(ValueError, match='di luar cabang'):
        _create(_payload(scope_branch='002'))
    assert not dispatch_env['conn'].inserts('transaction.batchupload ')
    _create(_payload(scope_branch=''))  # akses semua cabang: rekening cabang lain sah


def test_dispatcher_rejects_duplicate_vs_db(dispatch_env):
    dispatch_env['keys'] = {parse.dup_key('2026-12-03', 'TRF DARI ANI', Decimal('50.5'))}
    with pytest.raises(ValueError, match='pernah di upload'):
        _create()
    assert not dispatch_env['conn'].inserts('transaction.batchupload ')


def test_dispatcher_rejects_closed_period(dispatch_env):
    dispatch_env['closed'] = {date(2026, 12, 2)}
    with pytest.raises(PeriodClosedError):
        _create()
    assert not dispatch_env['conn'].inserts('transaction.batchupload ')


@pytest.mark.parametrize('branch,rows,match', [
    ('', None, 'Cabang'),
    ('002', [{'row_no': 1, 'transaction_date': '2026-12-01', 'description': 'x', 'amount': -1}], 'tidak valid'),
    ('002', [{'row_no': 1, 'transaction_date': 'rusak', 'description': 'x', 'amount': 1}], 'tidak valid'),
])
def test_dispatcher_validates_before_db(monkeypatch, branch, rows, match):
    def boom():
        raise AssertionError('DB tidak boleh disentuh')

    monkeypatch.setattr(commit, 'get_pool', boom)
    with pytest.raises(ValueError, match=match):
        _create(_payload(rows), branch=branch)


GOOD_INTEGRITY = {'totalrecord': 2, 'item_count': 2, 'tx_count': 2}


def _delete_env(monkeypatch, *, integrity=GOOD_INTEGRITY, period_ok=True):
    def row_handler(sql, args):
        if 'FROM transaction.batchupload' in sql:
            assert "batchuploadtype = 'B'" in sql and 'FOR UPDATE NOWAIT' in sql
            return {'batchid': 77, 'authstatus': 'A'}
        return None

    conn = FakeConn(fetchrow_handler=row_handler,
                    fetch_handler=lambda sql, args: [{'transactionid': 5, 'transactionno': 'KM-1'}]
                    if 'tmp_znr_tx_group' in sql else [])
    monkeypatch.setattr(commit, 'get_pool', lambda: FakePool(conn))

    async def dates(batch_id, conn=None):
        return [date(2025, 2, 28)]

    async def period(c, d):
        if not period_ok:
            raise PeriodClosedError('Tanggal posting 28-02-2025 sudah ditutup')
        return {}

    async def integ(batch_id, conn=None):
        return integrity

    monkeypatch.setattr(repo, 'get_batch_transaction_dates', dates)
    monkeypatch.setattr(repo, 'get_batch_integrity', integ)
    monkeypatch.setattr(commit, 'assert_posting_date_open', period)
    return conn


def _no_delete(conn):
    assert not [c for c in conn.calls if c[0] == 'execute' and 'DELETE' in c[1]]


def test_delete_dispatcher_rechecks_period(monkeypatch):
    conn = _delete_env(monkeypatch, period_ok=False)
    with pytest.raises(PeriodClosedError):
        asyncio.run(commit.delete_from_payload({'batch_id': 77}, 'RAIS', '001', authorized_by='SPV'))
    _no_delete(conn)


@pytest.mark.parametrize('integrity', [
    {'totalrecord': 3, 'item_count': 2, 'tx_count': 2},
    {'totalrecord': 2, 'item_count': 2, 'tx_count': 1},
])
def test_delete_dispatcher_blocks_anomaly(monkeypatch, integrity):  # m7
    conn = _delete_env(monkeypatch, integrity=integrity)
    with pytest.raises(ValueError, match='tidak konsisten'):
        asyncio.run(commit.delete_from_payload({'batch_id': 77}, 'RAIS', '001', authorized_by='SPV'))
    _no_delete(conn)


def test_delete_dispatcher_filters_b_and_sdulba_history_by_approver(monkeypatch):
    conn = _delete_env(monkeypatch)
    assert asyncio.run(commit.delete_from_payload({'batch_id': 77}, 'RAIS', '001', authorized_by='SPV')) == 77
    sqls = ' '.join(c[1] for c in conn.calls)
    assert "t.transactioncode = 'SDULBA'" in sqls and "ati.accounttitype = 'D'" in sqls
    assert "DELETE FROM transaction.batchupload WHERE batchid = $1 AND batchuploadtype = 'B'" in sqls
    assert sqls.count('FOR UPDATE NOWAIT') >= 3
    assert '::' not in sqls
    hist, = conn.inserts('transaction.transhistoryofchanges')
    assert hist[2][3] == 'SPV'  # history 'D' = approver hapus (M1)


# ── Core otorisasi: approver diteruskan hanya ke dispatcher opt-in (M1) ───────

@pytest.fixture
def core_env(monkeypatch):
    from app.modules.finance.monitoring.authorization import repo as auth_repo
    state = {'calls': [], 'finalized': [], 'reverted': []}

    async def get_submission(sid):
        return {'status': 'PROCESSING', 'dispatched_at': None, 'result_entity_id': None,
                'dispatch_error': None, 'dispatch_started_at': None}

    async def claim(sid):
        return True

    async def revert(sid, status, msg):
        state['reverted'].append((sid, status, msg))

    async def finalize(sid, rid):
        state['finalized'].append((sid, rid))

    async def approver(sid):
        return 'SPVKEU1'

    monkeypatch.setattr(auth_repo, 'get_submission', get_submission)
    monkeypatch.setattr(auth_repo, 'claim_dispatch', claim)
    monkeypatch.setattr(auth_repo, 'revert_processing', revert)
    monkeypatch.setattr(auth_svc, '_finalize_after_dispatch', finalize)
    monkeypatch.setattr(auth_svc, '_last_approver', approver)
    saved = dict(auth_svc._DISPATCHERS), set(auth_svc._AUTHORIZER_AWARE)
    yield state
    auth_svc._DISPATCHERS.clear()
    auth_svc._DISPATCHERS.update(saved[0])
    auth_svc._AUTHORIZER_AWARE.clear()
    auth_svc._AUTHORIZER_AWARE.update(saved[1])


def test_execute_dispatch_passes_approver_only_to_aware(core_env):
    async def aware(payload, user_id, branch_code, authorized_by=None):
        core_env['calls'].append(('aware', authorized_by))
        return 1

    async def legacy(payload, user_id, branch_code):
        core_env['calls'].append(('legacy', None))
        return 2

    auth_svc.register_dispatcher('t_aware', aware, pass_authorizer=True)
    auth_svc.register_dispatcher('t_legacy', legacy)
    asyncio.run(auth_svc.execute_dispatch(1, 't_aware', {}, 'RAIS', '001'))
    asyncio.run(auth_svc.execute_dispatch(2, 't_legacy', {}, 'RAIS', '001'))
    assert core_env['calls'] == [('aware', 'SPVKEU1'), ('legacy', None)]
    assert core_env['finalized'] == [(1, 1), (2, 2)] and not core_env['reverted']


def test_bypass_dispatch_passes_auto_approver(core_env, monkeypatch):
    from app.modules.finance.monitoring.authorization import repo as auth_repo

    async def claim_bypass(sid, status):
        return True

    async def log(*a, **kw):
        return 1

    monkeypatch.setattr(auth_repo, 'claim_for_bypass_dispatch', claim_bypass)
    monkeypatch.setattr(auth_repo, 'insert_approval_log', log)

    async def aware(payload, user_id, branch_code, authorized_by=None):
        core_env['calls'].append(authorized_by)
        return 9

    auth_svc.register_dispatcher('t_aware', aware, pass_authorizer=True)
    res = asyncio.run(auth_svc._decide_and_finalize(5, 't_aware', {'items': [{'amount': 10}]},
                                                    'RAIS', '001', 100.0))
    assert res['status'] == 'AUTHORIZED' and core_env['calls'] == ['SYSTEM_AUTO']


def test_non_routine_dispatchers_registered_as_authorizer_aware():
    auth_svc._register_defaults()
    assert {'zis_non_routine_upload', 'zis_non_routine_delete'} <= auth_svc._AUTHORIZER_AWARE
    assert 'zis_multi_bank_upload' not in auth_svc._AUTHORIZER_AWARE


# ── Integrasi file mutasi asli (opsional) ─────────────────────────────────────

FIXTURE_DIR = os.environ.get('ZNR_FIXTURE_DIR')
needs_fixture = pytest.mark.skipif(not FIXTURE_DIR, reason='ZNR_FIXTURE_DIR tidak diset (file mutasi asli tidak di-commit)')


def _fixture(name: str) -> bytes:
    path = os.path.join(FIXTURE_DIR or '', name)
    if not os.path.exists(path):
        pytest.skip(f'{name} tidak ada di ZNR_FIXTURE_DIR')
    with open(path, 'rb') as fh:
        return fh.read()


def _assert_clean(rows):
    assert rows, 'tidak ada baris kredit terbaca'
    assert all(r.error is None for r in rows), [r.error for r in rows if r.error][:3]
    assert all(r.amount > 0 for r in rows)
    assert all(len(r.transaction_date) == 10 and r.transaction_date[4] == '-' for r in rows)


@needs_fixture
def test_fixture_mandiri_xls():
    rows = parse.parse_statement('001', 'xls', _fixture('zis-accountstatement-mandiri.xls'))
    _assert_clean(rows)
    assert len(rows) == 809
    assert rows[0].row_no == 2 and rows[0].transaction_date == '2021-11-01'


@needs_fixture
def test_fixture_bsi_xlsx():
    rows = parse.parse_statement('002', 'xlsx', _fixture('zis-accountstatement-bsi.xlsx'))
    _assert_clean(rows)
    assert len(rows) == 147
    assert rows[0].row_no == 13 and rows[0].transaction_date == '2024-10-01'


@needs_fixture
def test_fixture_bsm_csv():
    rows = parse.parse_statement('002', 'csv', _fixture('zis-accountstatement-bsm-csv.csv'))
    _assert_clean(rows)
    assert rows[0].row_no == 12 and rows[0].transaction_date == '2020-02-02'
