"""Dispatcher `bank`: edit/hapus hanya untuk rekening bank (cashaccounttype='A').

Payload ditentukan maker; tanpa batasan ini pengajuan "hapus bank" dengan accountno Kas/akun lain
akan menghapus cashaccount + financialaccount akun tersebut setelah di-approve.
"""
from __future__ import annotations

import contextlib

import pytest

from app.modules.finance.master.bank import service as bank_service

pytestmark = pytest.mark.asyncio


class Conn:
    def __init__(self, is_bank: bool, has_history: bool = False, branch: str = '001'):
        self.is_bank, self.has_history, self.branch, self.writes = is_bank, has_history, branch, []


def _install(monkeypatch, conn: Conn):
    @contextlib.asynccontextmanager
    async def tx():
        yield conn

    async def fetch_one(query, *args, conn=None):
        if 'cashaccounttype' in query and 'FOR UPDATE' in query:
            return {'accountno': args[0], 'branchcode': conn.branch} if conn.is_bank else None
        if 'accounttransactionitem' in query:
            return {'used': 1} if conn.has_history else None
        return {'bankshortname': 'BCA'}

    async def execute(query, *args, conn=None):
        conn.writes.append(query)

    monkeypatch.setattr(bank_service, 'transaction', tx)
    monkeypatch.setattr(bank_service, 'fetch_one', fetch_one)
    monkeypatch.setattr(bank_service, 'execute', execute)


@pytest.mark.parametrize('action', ['edit', 'delete'])
async def test_non_bank_account_is_refused_without_writes(monkeypatch, action):
    conn = Conn(is_bank=False)
    _install(monkeypatch, conn)
    with pytest.raises(ValueError, match='tidak ditemukan'):
        await bank_service.create_from_payload({'action': action, 'account_no': 'BC.001.IDR'}, 'U', '001')
    assert conn.writes == []


async def test_delete_bank_with_history_is_refused(monkeypatch):
    conn = Conn(is_bank=True, has_history=True)
    _install(monkeypatch, conn)
    with pytest.raises(ValueError, match='sudah memiliki transaksi'):
        await bank_service.create_from_payload({'action': 'delete', 'account_no': 'BANK0001'}, 'U', '001')
    assert conn.writes == []


async def test_delete_unused_bank_scoped_to_bank_type(monkeypatch):
    conn = Conn(is_bank=True)
    _install(monkeypatch, conn)
    await bank_service.create_from_payload({'action': 'delete', 'account_no': 'BANK0001'}, 'U', '001')
    assert any("cashaccounttype = 'A'" in q for q in conn.writes if 'DELETE FROM transaction.cashaccount' in q)


async def test_edit_bank_update_scoped_to_bank_type(monkeypatch):
    conn = Conn(is_bank=True)
    _install(monkeypatch, conn)
    await bank_service.create_from_payload({'action': 'edit', 'account_no': 'BANK0001', 'bank_code': '001'}, 'U', '001')
    assert any("cashaccounttype = 'A'" in q for q in conn.writes if 'UPDATE transaction.cashaccount' in q)


@pytest.mark.parametrize('action', ['edit', 'delete'])
async def test_bank_of_other_branch_is_refused(monkeypatch, action):
    """Rekening bank cabang 002 tidak boleh diubah/dihapus lewat pengajuan cabang 001."""
    conn = Conn(is_bank=True, branch='002')
    _install(monkeypatch, conn)
    with pytest.raises(ValueError, match='tidak ditemukan'):
        await bank_service.create_from_payload({'action': action, 'account_no': 'BANK0007'}, 'U', '001')
    assert conn.writes == []


@pytest.mark.parametrize('action', ['create', 'edit', 'delete'])
async def test_payload_branch_must_match_submission_branch(monkeypatch, action):
    conn = Conn(is_bank=True)
    _install(monkeypatch, conn)
    with pytest.raises(ValueError, match='Cabang rekening tidak sesuai'):
        await bank_service.create_from_payload(
            {'action': action, 'account_no': 'BANK0001', 'branch_code': '002', 'bank_code': '001'}, 'U', '001')
    assert conn.writes == []
