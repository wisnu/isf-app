"""appadmin user service zakat — backport perbaikan dari wakaf (2026-12-04).

1. `enterprise.limittransaksi.id_limit_transaksi` NOT NULL tanpa default → INSERT wajib
   memakai `nextval('enterprise.seq_limittransaksi')` (dulu create user & simpan limit 500).
2. Baris `isf_auth.users` dicari lewat `username` (user seed punya `id` acak `usr_…`), bukan
   `id` — dulu reset password user seed → FK violation di `user_credentials`.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

import pytest

from app.modules.appadmin.user import service as user_service
from app.modules.appadmin.user.schema import (
    UserCreateRequest,
    UserLimitsUpdateRequest,
    UserPasswordRequest,
    UserStatusRequest,
    UserUpdateRequest,
)


class FakeConn:
    def __init__(self, auth_users: dict[str, str] | None = None, update_result: str = "UPDATE 0"):
        self.auth_users = dict(auth_users or {})  # username -> id
        self.update_result = update_result
        self.executed: list[tuple[str, tuple]] = []

    @asynccontextmanager
    async def transaction(self):
        yield self

    async def execute(self, query, *args):
        self.executed.append((query, args))
        if query.lstrip().startswith("INSERT INTO isf_auth.users"):
            self.auth_users[args[1]] = args[0]
        if query.lstrip().startswith("UPDATE enterprise.limittransaksi"):
            return self.update_result
        return "OK"

    async def executemany(self, query, rows):
        self.executed.append((query, tuple(rows)))

    async def fetchval(self, query, *args):
        if "FROM isf_auth.users WHERE username" in query:
            return self.auth_users.get(args[0])
        if "COUNT(*) FROM enterprise.limittransaksi" in query:
            return 0
        return None

    def queries(self, prefix: str) -> list[tuple[str, tuple]]:
        return [(q, a) for q, a in self.executed if q.lstrip().startswith(prefix)]


class FakePool:
    def __init__(self, conn: FakeConn):
        self.conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self.conn


@pytest.fixture
def pools(monkeypatch):
    biz, auth = FakeConn(), FakeConn(auth_users={"SEEDUSER": "usr_ab12"})
    monkeypatch.setattr(user_service, "get_pool", lambda: FakePool(biz))
    monkeypatch.setattr(user_service, "get_isf_auth_pool", lambda: FakePool(auth))

    async def _none(*a, **k):
        return None

    async def _detail(user_id):
        return {"user_id": user_id}

    async def _limits(user_id):
        return []

    monkeypatch.setattr(user_service, "fetch_one", _none)
    monkeypatch.setattr(user_service, "execute", _none)
    monkeypatch.setattr(user_service, "get_user", _detail)
    monkeypatch.setattr(user_service, "get_user_limits", _limits)
    return biz, auth


@pytest.mark.asyncio
async def test_create_user_limit_insert_uses_sequence_and_auth_by_username(pools):
    biz, auth = pools
    await user_service.create_user(UserCreateRequest(
        user_id="newuser", display_name="New", password_hash="h", primary_branch="001",
        created_by="ADMIN",
    ))
    (limit_q, _), = biz.queries("INSERT INTO enterprise.limittransaksi")
    assert "nextval('enterprise.seq_limittransaksi')" in limit_q
    assert "id_limit_transaksi" in limit_q
    # isf_auth: baris baru id = username, kredensial ke id itu
    (cred_q, cred_args), = auth.queries("INSERT INTO isf_auth.user_credentials")
    assert cred_args == ("NEWUSER", "h")


@pytest.mark.asyncio
async def test_update_limits_insert_uses_sequence(pools):
    biz, _ = pools
    await user_service.update_user_limits("U1", UserLimitsUpdateRequest(
        limits=[{"jenis_limit": "T", "nilai_limit": 5}], updated_by="ADMIN"))
    (limit_q, args), = biz.queries("INSERT INTO enterprise.limittransaksi")
    assert "nextval('enterprise.seq_limittransaksi')" in limit_q
    assert args == ("U1", "T", 5.0)


@pytest.mark.asyncio
async def test_reset_password_seed_user_uses_existing_auth_id(pools):
    _, auth = pools
    await user_service.reset_user_password("seeduser", UserPasswordRequest(password_hash="h2"))
    assert auth.queries("INSERT INTO isf_auth.users") == []
    (_, cred_args), = auth.queries("INSERT INTO isf_auth.user_credentials")
    assert cred_args == ("usr_ab12", "h2")


@pytest.mark.asyncio
async def test_reset_password_legacy_user_without_auth_row_is_created(pools):
    _, auth = pools
    await user_service.reset_user_password("LEGACY", UserPasswordRequest(password_hash="h3"))
    (_, user_args), = auth.queries("INSERT INTO isf_auth.users")
    assert user_args[:2] == ("LEGACY", "LEGACY")
    (_, cred_args), = auth.queries("INSERT INTO isf_auth.user_credentials")
    assert cred_args == ("LEGACY", "h3")


@pytest.mark.asyncio
async def test_update_and_status_target_auth_row_by_username(pools):
    _, auth = pools
    await user_service.update_user("seeduser", UserUpdateRequest(
        display_name="Seed", primary_branch="001", updated_by="ADMIN"))
    await user_service.update_user_status("seeduser", UserStatusRequest(status="inactive", updated_by="ADMIN"))
    updates = auth.queries("UPDATE isf_auth.users")
    assert len(updates) == 2
    assert all("WHERE username=" in q and a[-1] == "SEEDUSER" for q, a in updates)
