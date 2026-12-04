"""H2 — limit otorisasi ZIS Multi Bank tidak boleh di-bypass lewat `amount` client.

Tanpa DB: extractor, validasi service, router, dan dispatcher (validasi awal) dites langsung.
"""
from __future__ import annotations

import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.finance.monitoring.authorization import service as auth_svc
from app.modules.finance.upload.zis_multi_bank import commit, router as bsz_router, service
from app.modules.finance.upload.zis_multi_bank.schema import ParsedRow, SubmitRequest


def _row(**kw) -> dict:
    base = {
        'row_no': 1, 'bank_account_no': '123', 'transaction_date': '2026-01-01',
        'description': 'x', 'reference_no': 'r1', 'amount': 100.0, 'donor_id': 1,
        'is_donor_registered': 'F', 'is_valid': True, 'process_message': 'Valid',
    }
    base.update(kw)
    return base


def _extract(rows):
    return auth_svc.ENTITY_AMOUNT_EXTRACTOR['zis_multi_bank_upload']({'rows': rows})


def test_extractor_uses_product_sum_not_client_amount():
    # Eksploit: amount=1 tetapi produk 5 miliar
    assert _extract([_row(amount=1, zakat_maal=5_000_000_000)]) == 5_000_000_000


def test_extractor_sums_all_products_across_rows():
    rows = [_row(amount=30, zakat_maal=10, infaq=20), _row(amount=5, fidyah=5)]
    assert _extract(rows) == 35


@pytest.mark.parametrize('bad', [-1, float('nan'), float('inf'), 'abc', True, [1]])
def test_extractor_fail_closed_on_bad_product(bad):
    assert _extract([_row(amount=10, infaq=10, zakat_maal=bad)]) is None


def test_extractor_fail_closed_on_empty_or_non_dict():
    assert auth_svc.ENTITY_AMOUNT_EXTRACTOR['zis_multi_bank_upload']({'rows': []}) is None
    assert auth_svc.ENTITY_AMOUNT_EXTRACTOR['zis_multi_bank_upload']({}) is None
    assert _extract(['x']) is None


def _req(rows):
    return SubmitRequest(filename='f.xlsx', description='d', rows=[ParsedRow(**r) for r in rows])


def test_submit_rejects_exploit_payload(monkeypatch):
    called = []

    async def fake_save(**kw):
        called.append(kw)
        return {'id': 1, 'status': 'PENDING'}

    from app.modules.finance.monitoring.authorization import service as svc
    monkeypatch.setattr(svc, 'save_and_submit', fake_save)
    req = _req([_row(amount=1, zakat_maal=5_000_000_000)])
    with pytest.raises(service.RowValidationError):
        asyncio.run(service.submit_upload(req, 'U', '001'))
    assert not called


@pytest.mark.parametrize('kw', [
    {'amount': 10, 'infaq': -10},
    {'amount': float('nan')},
    {'amount': 10, 'infaq': float('inf')},
    {'amount': -5, 'infaq': -5},
    {'amount': 10, 'infaq': 9.99},
])
def test_submit_rejects_inconsistent_rows(kw):
    with pytest.raises(service.RowValidationError):
        asyncio.run(service.submit_upload(_req([_row(**kw)]), 'U', '001'))


def test_submit_rejects_is_valid_false():
    with pytest.raises(service.RowValidationError):
        asyncio.run(service.submit_upload(_req([_row(is_valid=False, amount=10, infaq=10)]), 'U', '001'))


def test_submit_accepts_consistent_payload(monkeypatch):
    captured = {}

    async def fake_save(**kw):
        captured.update(kw)
        return {'id': 7, 'status': 'PENDING'}

    from app.modules.finance.monitoring.authorization import service as svc
    monkeypatch.setattr(svc, 'save_and_submit', fake_save)
    req = _req([_row(amount=30, zakat_maal=10, infaq=20.004)])  # selisih < 0.005
    res = asyncio.run(service.submit_upload(req, 'U', '001'))
    assert res['id'] == 7
    assert captured['entity_type'] == 'zis_multi_bank_upload'


def test_router_returns_422_validation_error():
    app = FastAPI()
    app.include_router(bsz_router.router)
    body = {'filename': 'f.xlsx', 'description': 'd', 'rows': [_row(amount=1, zakat_maal=5_000_000_000)]}
    r = TestClient(app).post(bsz_router.router.prefix + '/submit', json=body)
    assert r.status_code == 422
    assert r.json()['error']['code'] == 'VALIDATION_ERROR'


def test_dispatcher_rejects_inconsistent_payload_before_db(monkeypatch):
    def boom():
        raise AssertionError('DB tidak boleh disentuh')

    monkeypatch.setattr(commit, 'get_pool', boom)
    payload = {'filename': 'f', 'description': 'd', 'rows': [_row(amount=1, zakat_maal=500)]}
    with pytest.raises(ValueError, match='jumlah'):
        asyncio.run(commit.create_from_payload(payload, 'U', '001'))
