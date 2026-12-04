"""Ganti donatur (Konfirmasi Donasi): kontrak item→donor baru, status, IDOR, header ikut diubah."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.modules.fundraising import donation_confirm_service as svc
from app.shared.actor import MissingIdentityError
from tests.fundraising.fakes import FakeConn, FakePool


def _item(**kw):
    base = {"transactionid": 10, "transactionno": "SD-10", "authstatus": "F", "isposted": "F",
            "old_donor_id": 5, "fundentity": 1, "amount": 100000.0}
    base.update(kw)
    return base


def _donor(**kw):
    base = {"donorid": 7, "donorno": "P0000007", "donorname": "BARU", "status": "A"}
    base.update(kw)
    return base


def _install(monkeypatch, rows):
    conn = FakeConn(rows=rows)
    monkeypatch.setattr(svc, "get_pool", lambda: FakePool(conn))
    return conn


async def _call(**kw):
    args = dict(transaction_item_id=1, new_donor_id=7, user_id="rais", scope_branch="001")
    args.update(kw)
    return await svc.update_donor(**args)


@pytest.mark.asyncio
async def test_unauthorized_unposted_updates_item_and_header_and_logs(monkeypatch):
    conn = _install(monkeypatch, [_item(), _donor(), None, None, None, None])
    res = await _call()
    assert res == {"transaction_item_id": 1, "transaction_id": 10, "donor_id": 7}
    assert "FOR UPDATE" in conn.sql[0]
    assert conn.wrote("UPDATE transaction.accounttransactionitem SET donorid")
    # header transaksi ikut diperbarui (donorid/donorno/donorname)
    hdr = [a for s, a in zip(conn.sql, conn.args) if "UPDATE transaction.transaction SET" in s][0]
    assert hdr[0] == 7 and hdr[1] == "P0000007" and hdr[2] == "BARU" and hdr[4] == 10
    assert conn.wrote("transhistoryofchanges")
    assert any("'E'" in s for s in conn.sql)


@pytest.mark.asyncio
@pytest.mark.parametrize("kw", [{"authstatus": "T"}, {"isposted": "T"}])
async def test_authorized_or_posted_blocked_409_no_write(monkeypatch, kw):
    conn = _install(monkeypatch, [_item(**kw)])
    with pytest.raises(HTTPException) as e:
        await _call()
    assert e.value.status_code == 409
    assert "Histori Transaksi" in e.value.detail
    assert not conn.wrote("UPDATE transaction")


@pytest.mark.asyncio
async def test_item_other_branch_or_not_donation_404(monkeypatch):
    conn = _install(monkeypatch, [None])
    with pytest.raises(HTTPException) as e:
        await _call()
    assert e.value.status_code == 404
    assert conn.args[0] == (1, "001")  # filter cabang ikut query


@pytest.mark.asyncio
async def test_new_donor_other_branch_is_404(monkeypatch):
    conn = _install(monkeypatch, [_item(), None])
    with pytest.raises(HTTPException) as e:
        await _call()
    assert e.value.status_code == 404
    assert conn.args[1] == (7, "001")  # donor baru dicari dalam cabang user (IDOR)
    assert not conn.wrote("UPDATE transaction")


@pytest.mark.asyncio
async def test_same_donor_422(monkeypatch):
    _install(monkeypatch, [_item(old_donor_id=7), _donor()])
    with pytest.raises(HTTPException) as e:
        await _call()
    assert e.value.status_code == 422
    assert "tidak boleh sama" in e.value.detail


@pytest.mark.asyncio
async def test_anonymous_donor_target_rejected(monkeypatch):
    _install(monkeypatch, [_item(), _donor(donorid=1)])
    with pytest.raises(HTTPException) as e:
        await _call(new_donor_id=1)
    assert e.value.status_code == 422


@pytest.mark.asyncio
async def test_inactive_donor_rejected(monkeypatch):
    _install(monkeypatch, [_item(), _donor(status="N")])
    with pytest.raises(HTTPException) as e:
        await _call()
    assert e.value.status_code == 422


@pytest.mark.asyncio
async def test_missing_user_id_rejected(monkeypatch):
    _install(monkeypatch, [_item(), _donor()])
    with pytest.raises(MissingIdentityError):
        await _call(user_id=None)


@pytest.mark.asyncio
async def test_donortotalfund_only_adjusted_when_rows_exist(monkeypatch):
    # item, donor baru, lalu 4 lookup donortotalfund (lama/baru × entity 0 & 1): hanya donor lama entity 0 ada.
    conn = _install(monkeypatch, [_item(), _donor(), {"totalfundid": 3}, None, None, None, None])
    await _call()
    adj = [a for s, a in zip(conn.sql, conn.args) if "UPDATE fund.donortotalfund" in s]
    assert adj == [(-100000.0, 3)]
