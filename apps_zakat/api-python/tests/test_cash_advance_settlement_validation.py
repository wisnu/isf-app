"""Validasi server LPJ Uang Muka (V3–V17): nilai klien tak dipercaya, hitung ulang dari DB."""
from __future__ import annotations

import asyncio
from decimal import Decimal

import pytest

from app.modules.finance.transaction.cash_advance_settlement import service
from tests.cash_advance_settlement_fakes import (
    FakeConn, base_payload, ca_row, cash_row, item_d, item_g,
)


def norm(conn: FakeConn, payload: dict, branch: str = '001', user: str = 'rais') -> dict:
    return asyncio.run(service.normalize_payload(conn, payload, branch, user))


def reject(conn: FakeConn, payload: dict, msg: str, branch: str = '001') -> None:
    with pytest.raises(ValueError, match=msg):
        norm(conn, payload, branch)


def test_full_return_computed_from_db_and_client_values_ignored():
    out = norm(FakeConn(), base_payload(ref_amount=1, amount=999, fund_entity=5, total_amount=3))
    assert out['ref_amount'] == 6000000.0
    assert out['amount'] == 6000000.0          # kas = ref − Σ(0)
    assert out['total_amount'] == 0.0
    assert out['fund_entity_um'] == 2          # dari item CA asal, bukan 4/klien
    assert out['ref_transaction_no'] == 'KK-2026-001-LAZ-0001800'  # dari DB
    assert 'fund_entity' not in out
    assert out['fund_account_no'] is None      # tanpa item D diabaikan
    assert out['employee_name_db'] == 'Budi Santoso'
    assert out['paid_to'] == 'RAIS'            # default = user sesi


def test_partial_with_gl_item_cash_is_remainder():
    out = norm(FakeConn(), base_payload(items=[item_g(5981800)]))
    assert out['total_amount'] == 5981800.0
    assert out['amount'] == 18200.0
    assert out['items'][0]['gl_name'] == 'Biaya Perjalanan'


def test_sum_equal_ref_gives_zero_cash():
    out = norm(FakeConn(), base_payload(items=[item_g(6000000)]))
    assert out['amount'] == 0.0


def test_sum_exceeds_ref_rejected():
    reject(FakeConn(), base_payload(items=[item_g(6000000.01)]), 'melebihi outstanding')


@pytest.mark.parametrize('amount', [0, -5])
def test_non_positive_item_rejected(amount):
    with pytest.raises(ValueError):
        norm(FakeConn(), base_payload(items=[item_g(amount)]))


def test_more_than_two_decimals_rejected():
    reject(FakeConn(), base_payload(items=[item_g(10.123)]), 'maksimal 2 desimal')


@pytest.mark.parametrize('over,msg', [
    ({'employee_id': ''}, 'Karyawan harus dipilih'),
    ({'cash_account_no': ''}, 'Kas/Bank harus dipilih'),
    ({'ref_transaction_item_id': 0}, 'Uang muka harus dipilih'),
    ({'actual_date': ''}, 'Tanggal harus diisi'),
])
def test_required_fields(over, msg):
    reject(FakeConn(), base_payload(**over), msg)


def test_ca_not_found_or_not_authorized():
    reject(FakeConn(ca={}), base_payload(), 'tidak ditemukan')  # falsy dict
    reject(FakeConn(ca=ca_row(ca_authstatus='P')), base_payload(), 'tidak ditemukan')
    reject(FakeConn(ca=ca_row(ca_transactioncode='CAR')), base_payload(), 'tidak ditemukan')


def test_ca_of_other_employee_rejected():
    reject(FakeConn(ca=ca_row(employeeid='E0099')), base_payload(), 'milik karyawan lain')


def test_employee_without_receivable_account_rejected():
    reject(FakeConn(ca=ca_row(employeeid=None)), base_payload(), 'Belum Memiliki Rekening Uang Muka')


def test_ca_of_other_branch_rejected_even_if_caller_all_access():
    reject(FakeConn(ca=ca_row(ca_branchcode='002')), base_payload(), 'bukan milik cabang Anda')


def test_cash_of_other_branch_rejected():
    reject(FakeConn(cash=cash_row(branchcode='002')), base_payload(), 'Kas bukan milik cabang Anda')


def test_cash_not_found_or_inactive():
    reject(FakeConn(cash={}), base_payload(), 'tidak ditemukan')
    reject(FakeConn(cash=cash_row(status='N')), base_payload(), 'tidak aktif')


def test_already_returned_rejected():
    reject(FakeConn(ca=ca_row(returntransactionitemid=77)), base_payload(), 'sudah memiliki pengembalian')


def test_amil_cash_with_distribution_item_rejected():
    conn = FakeConn(cash=cash_row(isamilaccount='T'))
    reject(conn, base_payload(items=[item_d()]), 'Kas amil tidak dapat dipakai')


def test_amil_cash_without_distribution_item_ok():
    out = norm(FakeConn(cash=cash_row(isamilaccount='T')), base_payload(items=[item_g(1000)]))
    assert out['amount'] == 5999000.0


def test_distribution_item_requires_fund_account():
    reject(FakeConn(), base_payload(fund_account_no=None, items=[item_d()]), 'Sumber Dana tidak ditemukan')
    reject(FakeConn(fund_ok=False), base_payload(items=[item_d()]), 'Sumber Dana tidak ditemukan')


def test_distribution_product_must_exist():
    reject(FakeConn(), base_payload(items=[item_d(product_account_no='NOPE')]), 'Rekening produk NOPE tidak ditemukan')


def test_ashnaf_forced_to_L_when_fund_entity_not_zakat():
    out = norm(FakeConn(), base_payload(items=[item_d(fund_entity=2, ashnaf='F')]))
    assert out['items'][0]['ashnaf'] == 'L'
    assert out['items'][0]['fund_entity'] == 2


def test_ashnaf_kept_for_zakat_and_validated():
    out = norm(FakeConn(), base_payload(items=[item_d(ashnaf='s')]))
    assert out['items'][0]['ashnaf'] == 'S'
    for bad in ('A', 'K', 'R', 'L', '', None):
        with pytest.raises(ValueError, match='Ashnaf tidak valid'):
            norm(FakeConn(), base_payload(items=[item_d(ashnaf=bad)]))


def test_fund_entity_out_of_range_rejected():
    with pytest.raises(ValueError):
        norm(FakeConn(), base_payload(items=[item_d(fund_entity=6)]))


def test_gl_must_be_detail_non_6xxx():
    reject(FakeConn(gl={}), base_payload(items=[item_g()]), 'Kode GL tidak valid')


def test_gl_item_requires_code_and_d_requires_product():
    with pytest.raises(ValueError, match='Kode GL wajib diisi'):
        norm(FakeConn(), base_payload(items=[item_g(gl_code='')]))
    with pytest.raises(ValueError, match='Produk penyaluran wajib diisi'):
        norm(FakeConn(), base_payload(items=[item_d(product_account_no='')]))


def test_too_many_items_rejected():
    with pytest.raises(ValueError, match='Maksimal 100'):
        norm(FakeConn(), base_payload(items=[item_g(1)] * 101))


def test_normalize_is_idempotent_on_its_own_output():
    """Hold guard & dispatcher menjalankan ulang pada payload tersimpan (hasil normalisasi)."""
    conn = FakeConn()
    first = norm(conn, base_payload(items=[item_d(fund_entity=3), item_g(1000)]), user='rais')
    second = norm(conn, first, user='someone_else')
    for k in ('ref_amount', 'total_amount', 'amount', 'items', 'paid_to', 'fund_account_no'):
        assert second[k] == first[k]


def test_stored_payload_overwrites_tampered_numbers():
    conn = FakeConn()
    first = norm(conn, base_payload(items=[item_g(1000)]))
    first['ref_amount'] = 1
    first['amount'] = 123456789
    assert norm(conn, first)['ref_amount'] == 6000000.0
    assert norm(conn, first)['amount'] == 5999000.0


def test_decimal_precision_no_float_drift():
    conn = FakeConn(ca=ca_row(ref_amount=Decimal('100.10')))
    out = norm(conn, base_payload(items=[item_g(0.1), item_g(0.2)]))
    assert out['total_amount'] == 0.3 and out['amount'] == 99.8
