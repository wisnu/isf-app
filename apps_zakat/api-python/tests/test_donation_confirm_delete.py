"""[H3] Hapus Konfirmasi Donasi: hanya donasi (SD001/SD002), belum diotorisasi/diposting,
dalam cabang user, di dalam satu transaksi + FOR UPDATE, dan tercatat di history."""

from __future__ import annotations

from contextlib import asynccontextmanager

import pytest
from fastapi import HTTPException

from app.modules.fundraising import donation_confirm_service as svc
from app.shared.actor import MissingIdentityError


class Conn:
    def __init__(self, row):
        self.row = row
        self.sql: list[str] = []
        self.fetchrow_args = None

    @asynccontextmanager
    async def transaction(self):
        yield self

    async def fetchrow(self, sql, *args):
        self.sql.append(sql)
        self.fetchrow_args = args
        return self.row

    async def fetch(self, sql, *args):
        self.sql.append(sql)
        return []

    async def fetchval(self, sql, *args):
        self.sql.append(sql)
        return 99

    async def execute(self, sql, *args):
        self.sql.append(sql)


class Pool:
    def __init__(self, conn):
        self.conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self.conn


def _install(monkeypatch, row):
    conn = Conn(row)
    monkeypatch.setattr(svc, "get_pool", lambda: Pool(conn))
    return conn


def _row(**kw):
    base = {"transactionid": 1, "transactionno": "SD-1", "branchcode": "001",
            "authstatus": "F", "isposted": "F"}
    base.update(kw)
    return base


async def _delete(**kw):
    args = dict(transaction_id=1, user_branch_code="001", user_branch_access="single",
                user_roles=[], scope_branch="001", user_id="rais")
    args.update(kw)
    await svc.delete_transaction(**args)


@pytest.mark.asyncio
async def test_unconfirmed_donation_is_deleted_and_logged(monkeypatch):
    conn = _install(monkeypatch, _row())
    await _delete()
    joined = "\n".join(conn.sql)
    assert "FOR UPDATE" in conn.sql[0]
    assert "'SD001', 'SD002'" in conn.sql[0] and "mutationtype = 'C'" in conn.sql[0]
    assert "DELETE FROM transaction.transaction WHERE" in joined
    assert "transhistoryofchanges" in joined


@pytest.mark.asyncio
@pytest.mark.parametrize("kw", [{"authstatus": "A"}, {"authstatus": "T"}, {"isposted": "T"}])
async def test_authorized_or_posted_rejected_409(monkeypatch, kw):
    conn = _install(monkeypatch, _row(**kw))
    with pytest.raises(HTTPException) as e:
        await _delete()
    assert e.value.status_code == 409
    assert not any("DELETE" in s for s in conn.sql)


@pytest.mark.asyncio
async def test_non_donation_or_other_branch_is_404(monkeypatch):
    conn = _install(monkeypatch, None)  # query diskriminator + cabang tidak menemukan baris
    with pytest.raises(HTTPException) as e:
        await _delete()
    assert e.value.status_code == 404
    assert not any("DELETE" in s for s in conn.sql)
    assert conn.fetchrow_args == (1, "001")


@pytest.mark.asyncio
async def test_authorized_donation_points_to_histori_transaksi(monkeypatch):
    """authstatus='T' tidak diselesaikan di layar ini (tanpa role SPVFUND) → 409 + arahan."""
    conn = _install(monkeypatch, _row(authstatus="T"))
    with pytest.raises(HTTPException) as e:
        await _delete(user_roles=["SPVPHP", "SPVFUND"])
    assert e.value.status_code == 409
    assert "Histori Transaksi" in e.value.detail
    assert not any("DELETE" in s for s in conn.sql)


@pytest.mark.asyncio
async def test_single_user_without_branch_is_forbidden(monkeypatch):
    _install(monkeypatch, _row())
    with pytest.raises(HTTPException) as e:
        await _delete(scope_branch=None, user_branch_code=None)
    assert e.value.status_code == 403


@pytest.mark.asyncio
async def test_missing_user_id_rejected(monkeypatch):
    _install(monkeypatch, _row())
    with pytest.raises(MissingIdentityError):
        await _delete(user_id=None)
