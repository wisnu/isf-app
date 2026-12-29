"""appadmin branch/user/role (portal wakaf) — service (fake pool) + router (TestClient).

Fake pool mencatat setiap statement per koneksi dan apakah transaksinya commit atau
rollback, sehingga test bisa memastikan tulis multi-tabel/dua-DB benar-benar atomik.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, Callable

import asyncpg
import pytest
from fastapi.testclient import TestClient

from app import main as api_main
from app.modules.appadmin.branch import service as branch_service
from app.modules.appadmin.branch.schema import BranchCreateRequest, BranchDetail
from app.modules.appadmin.role import service as role_service
from app.modules.appadmin.role.schema import RoleCreateRequest, RoleDetail, RoleStatusRequest
from app.modules.appadmin.user import service as user_service
from app.modules.appadmin.user.schema import (
    UserBranchesRequest,
    UserCreateRequest,
    UserDetail,
    UserLimitsUpdateRequest,
    UserPasswordRequest,
    UserRolesRequest,
)

Handler = Callable[[str, str, tuple], Any]


class FakeConn:
    def __init__(self, name: str, handler: Handler, log: list):
        self.name = name
        self.handler = handler
        self.log = log
        self.outcome: str | None = None  # 'commit' | 'rollback'

    @asynccontextmanager
    async def transaction(self):
        try:
            yield
        except BaseException:
            self.outcome = "rollback"
            self.log.append((self.name, "ROLLBACK", ()))
            raise
        self.outcome = "commit"
        self.log.append((self.name, "COMMIT", ()))

    async def _run(self, kind: str, sql: str, args: tuple):
        self.log.append((self.name, sql, args))
        return self.handler(kind, sql, args)

    async def fetchval(self, sql, *args):
        return await self._run("fetchval", sql, args)

    async def fetchrow(self, sql, *args):
        return await self._run("fetchrow", sql, args)

    async def fetch(self, sql, *args):
        return await self._run("fetch", sql, args) or []

    async def execute(self, sql, *args):
        res = await self._run("execute", sql, args)
        return res if isinstance(res, str) else "OK"

    async def executemany(self, sql, rows):
        for r in rows:
            await self._run("execute", sql, tuple(r))


class FakePool:
    def __init__(self, name: str, handler: Handler, log: list):
        self.name, self.handler, self.log = name, handler, log
        self.conns: list[FakeConn] = []

    @asynccontextmanager
    async def acquire(self):
        conn = FakeConn(self.name, self.handler, self.log)
        self.conns.append(conn)
        yield conn


def _default_handler(kind, sql, args):
    if kind == "fetch":
        return []
    return None


@pytest.fixture
def pools(monkeypatch):
    """Pasang fake pool ke ketiga service. `pools.set(biz=..., auth=...)` mengganti handler."""
    log: list = []

    class P:
        biz = FakePool("biz", _default_handler, log)
        auth = FakePool("auth", _default_handler, log)

        @staticmethod
        def set(biz: Handler | None = None, auth: Handler | None = None):
            if biz:
                P.biz.handler = biz
            if auth:
                P.auth.handler = auth

        @staticmethod
        def sql(pool: str | None = None) -> list[str]:
            return [s for (p, s, _a) in log if pool is None or p == pool]

        entries = log

    for mod in (branch_service, role_service, user_service):
        monkeypatch.setattr(mod, "get_pool", lambda: P.biz)
    monkeypatch.setattr(user_service, "get_isf_auth_pool", lambda: P.auth)
    return P


USER_ROW = {
    "id_user": "BUDI", "nama_user": "Budi", "status_profil": "A", "kunci_akses": "F",
    "kode_cabang": "001", "tipe_akses_cabang": "T",
}


def _patch_reads(monkeypatch, *, user=USER_ROW, limits=None):
    async def fetch_one(sql, *args):
        if "FROM enterprise.userapp" in sql:
            return user
        if "COUNT(*)" in sql:
            return {"cnt": 1}
        return None

    async def fetch_all(sql, *args):
        if "FROM enterprise.listperanuser" in sql:
            return [{"id_peran": "ADM", "nama_peran": "Admin", "id_user": "BUDI"}]
        if "FROM enterprise.listcabangdiizinkan" in sql:
            return [{"kode_cabang": "001"}]
        if "FROM enterprise.limittransaksi" in sql:
            return limits or []
        if "FROM enterprise.userapp" in sql:
            return [user] if user else []
        return []

    monkeypatch.setattr(user_service, "fetch_one", fetch_one)
    monkeypatch.setattr(user_service, "fetch_all", fetch_all)


def _known_everything(kind, sql, args):
    """Handler biz: user belum ada, semua role/cabang dikenal."""
    if "FROM enterprise.peran WHERE id_peran = ANY" in sql:
        return [{"id_peran": r} for r in args[0]]
    if "FROM enterprise.cabang WHERE kode_cabang = ANY" in sql:
        return [{"kode_cabang": b} for b in args[0]]
    if kind == "fetch":
        return []
    return None


# ── user service ─────────────────────────────────────────────────────────────


def _create_payload(**kw) -> UserCreateRequest:
    base = dict(
        user_id=" budi ", display_name="Budi", password_hash="$2b$hash", primary_branch="001",
        branch_access="all", roles=["adm"], branches=["002"], created_by="ADMIN",
    )
    base.update(kw)
    return UserCreateRequest(**base)


@pytest.mark.asyncio
async def test_create_user_writes_both_dbs_atomically(pools, monkeypatch):
    _patch_reads(monkeypatch)
    pools.set(
        biz=_known_everything,
        auth=lambda kind, sql, args: args[0] if "INSERT INTO isf_auth.users" in sql else None,
    )
    await user_service.create_user(_create_payload())

    biz = pools.sql("biz")
    assert any("INSERT INTO enterprise.userapp" in s for s in biz)
    userapp = next(a for (p, s, a) in pools.entries if "INSERT INTO enterprise.userapp" in s)
    assert userapp[0] == "BUDI" and userapp[5] == "S"  # uppercase + all → 'S'
    branches = sorted(a[1] for (p, s, a) in pools.entries if "INSERT INTO enterprise.listcabangdiizinkan" in s)
    assert branches == ["001", "002"]  # cabang utama selalu diizinkan
    roles = [a[0] for (p, s, a) in pools.entries if "INSERT INTO enterprise.listperanuser" in s]
    assert roles == ["ADM"]
    # limit default memakai sequence (id_limit_transaksi NOT NULL tanpa default di wakaf)
    assert any("nextval('enterprise.seq_limittransaksi')" in s for s in biz)

    auth = pools.sql("auth")
    assert any("INSERT INTO isf_auth.users" in s for s in auth)
    assert any("INSERT INTO isf_auth.tenant_memberships" in s for s in auth)
    cred = next(a for (p, s, a) in pools.entries if "INSERT INTO isf_auth.user_credentials" in s)
    assert cred == ("BUDI", "$2b$hash")
    # isf_auth commit lebih dulu, di dalam transaksi enterprise
    commits = [p for (p, s, _a) in pools.entries if s == "COMMIT"]
    assert commits == ["auth", "biz"]


@pytest.mark.asyncio
async def test_create_user_auth_failure_rolls_back_enterprise(pools, monkeypatch):
    _patch_reads(monkeypatch)

    def auth(kind, sql, args):
        if "user_credentials" in sql:
            raise RuntimeError("auth db down")
        return "BUDI" if "INSERT INTO isf_auth.users" in sql else None

    pools.set(biz=_known_everything, auth=auth)
    with pytest.raises(RuntimeError):
        await user_service.create_user(_create_payload())
    assert [c.outcome for c in pools.biz.conns] == ["rollback"]
    assert [c.outcome for c in pools.auth.conns] == ["rollback"]


@pytest.mark.asyncio
async def test_create_user_duplicate(pools, monkeypatch):
    _patch_reads(monkeypatch)

    def biz(kind, sql, args):
        if kind == "fetchval" and "FROM enterprise.userapp" in sql:
            return 1
        return _known_everything(kind, sql, args)

    pools.set(biz=biz)
    with pytest.raises(user_service.DuplicateUserError):
        await user_service.create_user(_create_payload())
    assert not any("INSERT" in s for s in pools.sql())


@pytest.mark.asyncio
async def test_create_user_unique_violation_race_is_duplicate(pools, monkeypatch):
    _patch_reads(monkeypatch)

    def biz(kind, sql, args):
        if "INSERT INTO enterprise.userapp" in sql:
            raise asyncpg.UniqueViolationError("dup")
        return _known_everything(kind, sql, args)

    pools.set(biz=biz)
    with pytest.raises(user_service.DuplicateUserError):
        await user_service.create_user(_create_payload())


@pytest.mark.asyncio
async def test_create_user_unknown_role_rejected(pools, monkeypatch):
    _patch_reads(monkeypatch)

    def biz(kind, sql, args):
        if "FROM enterprise.peran WHERE id_peran = ANY" in sql:
            return []
        return _known_everything(kind, sql, args)

    pools.set(biz=biz)
    with pytest.raises(ValueError, match="Role tidak dikenal: ADM"):
        await user_service.create_user(_create_payload())
    assert pools.biz.conns[0].outcome == "rollback"
    assert not any("INSERT" in s for s in pools.sql())


@pytest.mark.asyncio
async def test_reset_password_uses_existing_auth_id_by_username(pools, monkeypatch):
    """User seed (ADMIN) punya isf_auth.users.id acak — kredensial harus ke id itu."""
    _patch_reads(monkeypatch)

    def auth(kind, sql, args):
        if "SELECT id FROM isf_auth.users WHERE username" in sql:
            return "usr_1f0723a8fdba"
        return None

    pools.set(auth=auth)
    await user_service.reset_user_password("BUDI", UserPasswordRequest(password_hash="h", updated_by="ADMIN"))
    cred = next(a for (p, s, a) in pools.entries if "isf_auth.user_credentials" in s)
    assert cred == ("usr_1f0723a8fdba", "h")
    assert not any("INSERT INTO isf_auth.users" in s for s in pools.sql("auth"))


@pytest.mark.asyncio
async def test_reset_password_creates_auth_row_for_legacy_user(pools, monkeypatch):
    _patch_reads(monkeypatch, user={**USER_ROW, "status_profil": "T"})

    def auth(kind, sql, args):
        if "INSERT INTO isf_auth.users" in sql:
            return args[0]
        return None

    pools.set(auth=auth)
    await user_service.reset_user_password("BUDI", UserPasswordRequest(password_hash="h", updated_by="ADMIN"))
    ins = next(a for (p, s, a) in pools.entries if "INSERT INTO isf_auth.users" in s)
    assert ins == ("BUDI", "Budi", "inactive")  # status mengikuti enterprise
    assert pools.auth.conns[0].outcome == "commit"


@pytest.mark.asyncio
async def test_update_roles_replaces_in_one_transaction(pools, monkeypatch):
    _patch_reads(monkeypatch)
    pools.set(biz=_known_everything)
    await user_service.update_user_roles("BUDI", UserRolesRequest(roles=["spv", "adm", "ADM"], updated_by="X"))
    sqls = pools.sql("biz")
    assert any("DELETE FROM enterprise.listperanuser" in s for s in sqls)
    roles = [a[0] for (p, s, a) in pools.entries if "INSERT INTO enterprise.listperanuser" in s]
    assert roles == ["ADM", "SPV"]
    assert pools.biz.conns[0].outcome == "commit"


@pytest.mark.asyncio
async def test_update_branches_keeps_primary_and_rejects_unknown(pools, monkeypatch):
    _patch_reads(monkeypatch)

    def biz(kind, sql, args):
        if "SELECT kode_cabang FROM enterprise.userapp" in sql:
            return "001"
        if "FROM enterprise.cabang WHERE kode_cabang = ANY" in sql:
            return [{"kode_cabang": b} for b in args[0] if b != "999"]
        return None

    pools.set(biz=biz)
    await user_service.update_user_branches("BUDI", UserBranchesRequest(branches=["002"], updated_by="X"))
    inserted = sorted(a[1] for (p, s, a) in pools.entries if "INSERT INTO enterprise.listcabangdiizinkan" in s)
    assert inserted == ["001", "002"]

    pools.entries.clear()
    with pytest.raises(ValueError, match="999"):
        await user_service.update_user_branches("BUDI", UserBranchesRequest(branches=["999"], updated_by="X"))
    assert not any("DELETE" in s for s in pools.sql())


@pytest.mark.asyncio
async def test_limits_wakaf_no_transactiontype_join_and_insert_uses_sequence(pools, monkeypatch):
    seen: list[str] = []

    async def fetch_all(sql, *args):
        seen.append(sql)
        return [{"jenis_limit": "O", "nilai_limit": 5000.0}]

    monkeypatch.setattr(user_service, "fetch_all", fetch_all)
    pools.set(biz=lambda kind, sql, args: "UPDATE 0" if sql.startswith("UPDATE") else None)

    result = await user_service.update_user_limits(
        "BUDI", UserLimitsUpdateRequest(limits=[{"jenis_limit": "O", "nilai_limit": 5000}], updated_by="X")
    )
    assert result[0].nilai_limit == 5000.0 and result[0].entity_labels == []
    assert not any("transactiontype" in s for s in seen)
    ins = next((s, a) for (p, s, a) in pools.entries if "INSERT INTO enterprise.limittransaksi" in s)
    assert "nextval('enterprise.seq_limittransaksi')" in ins[0]
    assert ins[1] == ("BUDI", "O", 5000.0)


def test_limit_payload_validation():
    with pytest.raises(ValueError):
        UserLimitsUpdateRequest(limits=[{"jenis_limit": "X", "nilai_limit": 1}])
    with pytest.raises(ValueError):
        UserLimitsUpdateRequest(limits=[{"jenis_limit": "O", "nilai_limit": -1}])


# ── branch & role service ────────────────────────────────────────────────────


def _branch_payload(**kw) -> BranchCreateRequest:
    base = dict(branch_code="010", branch_name="Cabang X", branch_type="CU", parent_branch_code="001")
    base.update(kw)
    return BranchCreateRequest(**base)


@pytest.mark.asyncio
async def test_create_branch_main_type_forces_no_parent(pools, monkeypatch):
    async def get_branch(code):
        return BranchDetail(branch_code=code, branch_name="Cabang X", is_active=True, created_at=None)

    monkeypatch.setattr(branch_service, "get_branch", get_branch)
    await branch_service.create_branch(_branch_payload(), inputer_id="ADMIN")
    ins = next(a for (p, s, a) in pools.entries if "INSERT INTO enterprise.cabang" in s)
    assert ins[3] == "B" and ins[4] is None and ins[16] == "ADMIN"
    assert pools.biz.conns[0].outcome == "commit"


@pytest.mark.asyncio
async def test_create_branch_duplicate(pools):
    pools.set(biz=lambda kind, sql, args: {"kode_cabang": "010"} if kind == "fetchrow" else None)
    with pytest.raises(ValueError, match="sudah ada"):
        await branch_service.create_branch(_branch_payload(), inputer_id="ADMIN")
    assert not any("INSERT" in s for s in pools.sql())


@pytest.mark.asyncio
async def test_create_role_uppercases_and_detects_duplicate(pools, monkeypatch):
    async def get_role(role_id):
        return RoleDetail(role_id=role_id, role_name="n", description=None, status="active", user_count=0, menu_keys=[])

    monkeypatch.setattr(role_service, "get_role", get_role)
    result = await role_service.create_role(RoleCreateRequest(role_id=" spv ", role_name="Supervisor", created_by="ADMIN"))
    assert result.role_id == "SPV"
    ins = next(a for (p, s, a) in pools.entries if "INSERT INTO enterprise.peran" in s)
    assert ins[0] == "SPV" and ins[3] == "ADMIN"

    pools.set(biz=lambda kind, sql, args: {"id_peran": "SPV"} if kind == "fetchrow" else None)
    with pytest.raises(ValueError, match="sudah terdaftar"):
        await role_service.create_role(RoleCreateRequest(role_id="spv", role_name="x", created_by="ADMIN"))


@pytest.mark.asyncio
async def test_role_menu_keys_from_isf_auth(monkeypatch):
    async def fetch_one(sql, *args):
        return {"id_peran": "SPV", "nama_peran": None, "deskripsi": None, "status_peran": "A", "user_count": 2}

    async def fetch_all_isf_auth(sql, *args):
        assert "isf_auth.role_menu_permission" in sql and args == ("SPV",)
        return [{"menu_key": "appadmin.users"}]

    monkeypatch.setattr(role_service, "fetch_one", fetch_one)
    monkeypatch.setattr(role_service, "fetch_all_isf_auth", fetch_all_isf_auth)
    detail = await role_service.get_role("SPV")
    assert detail.role_name == "SPV" and detail.menu_keys == ["appadmin.users"] and detail.user_count == 2


# ── router ───────────────────────────────────────────────────────────────────


@pytest.fixture
def client():
    return TestClient(api_main.app)


def _user_detail(uid="BUDI") -> UserDetail:
    return UserDetail(
        user_id=uid, display_name="Budi", status="active", is_locked=False, primary_branch="001",
        branch_access="single", roles=[], allowed_branches=["001"],
    )


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("post", "/api/appadmin/users", {"user_id": "X", "display_name": "x", "password_hash": "h", "primary_branch": "001"}),
        ("put", "/api/appadmin/users/BUDI", {"display_name": "x", "primary_branch": "001"}),
        ("patch", "/api/appadmin/users/BUDI/status", {"status": "inactive"}),
        ("put", "/api/appadmin/users/BUDI/password", {"password_hash": "h"}),
        ("put", "/api/appadmin/users/BUDI/roles", {"roles": []}),
        ("put", "/api/appadmin/users/BUDI/profile", {"display_name": "x", "primary_branch": "001", "roles": []}),
        ("put", "/api/appadmin/users/BUDI/branches", {"branches": []}),
        ("put", "/api/appadmin/users/BUDI/limits", {"limits": []}),
        ("post", "/api/appadmin/roles", {"role_id": "R", "role_name": "r"}),
        ("put", "/api/appadmin/roles/R", {"role_name": "r"}),
        ("patch", "/api/appadmin/roles/R/status", {"status": "active"}),
        ("post", "/api/appadmin/branches", {"branch_code": "010", "branch_name": "x", "branch_type": "CP"}),
        ("put", "/api/appadmin/branches/010", {"branch_name": "x", "branch_type": "CP"}),
        ("patch", "/api/appadmin/branches/010/activate", {}),
        ("patch", "/api/appadmin/branches/010/deactivate", {}),
    ],
)
def test_write_endpoints_require_identity(client, monkeypatch, method, path, body):
    async def boom(*a, **k):
        raise AssertionError("service tidak boleh dipanggil tanpa identitas")

    for mod in (user_service, role_service, branch_service):
        for name in dir(mod):
            if name.startswith(("create_", "update_", "reset_", "set_", "get_")) and callable(getattr(mod, name)):
                if name not in ("get_pool", "get_isf_auth_pool"):
                    monkeypatch.setattr(mod, name, boom)
    resp = getattr(client, method)(path, json=body)
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_get_user_404(client, monkeypatch):
    async def get_user(uid):
        return None

    monkeypatch.setattr(user_service, "get_user", get_user)
    resp = client.get("/api/appadmin/users/ghost")
    assert resp.status_code == 404 and resp.json()["error"]["code"] == "NOT_FOUND"


def test_create_user_duplicate_409_and_unknown_role_400(client, monkeypatch):
    body = {
        "user_id": "budi", "display_name": "Budi", "password_hash": "h", "primary_branch": "001",
        "created_by": "ADMIN",
    }

    async def dup(payload):
        raise user_service.DuplicateUserError("ID User 'BUDI' sudah terdaftar")

    monkeypatch.setattr(user_service, "create_user", dup)
    resp = client.post("/api/appadmin/users", json=body)
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "DUPLICATE_USER"

    async def bad(payload):
        raise ValueError("Role tidak dikenal: XYZ")

    monkeypatch.setattr(user_service, "create_user", bad)
    resp = client.post("/api/appadmin/users", json=body)
    assert resp.status_code == 400 and "XYZ" in resp.json()["error"]["message"]


def test_create_user_db_error_not_leaked(monkeypatch):
    client = TestClient(api_main.app, raise_server_exceptions=False)

    async def db_err(payload):
        raise asyncpg.PostgresError("relation enterprise.secret does not exist")

    monkeypatch.setattr(user_service, "create_user", db_err)
    resp = client.post("/api/appadmin/users", json={
        "user_id": "b", "display_name": "B", "password_hash": "h", "primary_branch": "001", "created_by": "A",
    })
    assert resp.status_code == 500
    assert "secret" not in resp.text


def test_user_status_literal_validated(client):
    resp = client.patch("/api/appadmin/users/BUDI/status", json={"status": "deleted", "updated_by": "A"})
    assert resp.status_code == 422


def test_reset_password_ok(client, monkeypatch):
    calls = []

    async def get_user(uid):
        return _user_detail(uid)

    async def reset(uid, payload):
        calls.append((uid, payload.password_hash, payload.updated_by))

    monkeypatch.setattr(user_service, "get_user", get_user)
    monkeypatch.setattr(user_service, "reset_user_password", reset)
    resp = client.put("/api/appadmin/users/budi/password", json={"password_hash": "h", "updated_by": "ADMIN"})
    assert resp.status_code == 200 and resp.json()["data"] == {"reset": True}
    assert calls == [("BUDI", "h", "ADMIN")]


def test_branch_activate_with_identity(client, monkeypatch):
    async def get_branch(code):
        return BranchDetail(branch_code=code, branch_name="X", is_active=False, created_at=None)

    async def set_active(code, active):
        return BranchDetail(branch_code=code, branch_name="X", is_active=active, created_at=None)

    monkeypatch.setattr(branch_service, "get_branch", get_branch)
    monkeypatch.setattr(branch_service, "set_branch_active", set_active)
    resp = client.patch("/api/appadmin/branches/010/activate", json={"user_updated": "ADMIN"})
    assert resp.status_code == 200 and resp.json()["data"]["is_active"] is True


def test_role_status_404(client, monkeypatch):
    async def get_role(rid):
        return None

    monkeypatch.setattr(role_service, "get_role", get_role)
    resp = client.patch("/api/appadmin/roles/nope/status", json={"status": "active", "updated_by": "A"})
    assert resp.status_code == 404
