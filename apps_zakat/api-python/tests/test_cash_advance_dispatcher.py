"""Dispatcher Uang Muka (#51): validasi payload ditolak sebelum menyentuh DB.

Jalur DB (jurnal CA seimbang, saldo, LPJ) diverifikasi di dev lewat
`E2E_SEED_CA=1 E2E_CHECKER_USER=SPVACCTEST bash testing/api-e2e/e2e-cash-advance-monitor.sh`.
"""

from __future__ import annotations

import asyncio

import pytest

from app.modules.finance.transaction.cash_advance import service


class _NoDbPool:
    def acquire(self):  # pragma: no cover - tidak boleh terpanggil
        raise AssertionError('DB tidak boleh disentuh saat payload tidak valid')


BASE = {
    'actual_date': '2026-12-01',
    'employee_id': '908081984',
    'cash_account_no': 'BANK0005',
    'amount': 100000,
}


@pytest.mark.parametrize('override,msg', [
    ({'employee_id': ''}, 'Karyawan wajib diisi'),
    ({'cash_account_no': ''}, 'Rekening kas wajib diisi'),
    ({'amount': 0}, 'harus lebih dari 0'),
    ({'budget_id': 7}, 'anggaran belum didukung'),
])
def test_invalid_payload_rejected_before_db(monkeypatch, override, msg):
    monkeypatch.setattr(service, 'get_pool', lambda: _NoDbPool())
    with pytest.raises(ValueError, match=msg):
        asyncio.run(service.create_from_payload({**BASE, **override}, 'rais', '001'))
