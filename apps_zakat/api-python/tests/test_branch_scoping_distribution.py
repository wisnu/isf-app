"""S1 — scoping branch endpoint by-id: distribution, fundraising, generalaffair.

Tanpa Postgres: `db.fetch_one` dan `ping` di-monkeypatch.

- `scope_branch` terisi + baris milik cabang lain → 404 NOT_FOUND, service tidak dipanggil
- tanpa `scope_branch` (all-access) → guard tidak query DB
- create mustahiq/mitra menyimpan `branchcode` agar data baru bisa di-scope
"""

from __future__ import annotations

import importlib
import re
import typing
from types import SimpleNamespace

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.modules.distribution import scope_guard
from app.shared import db as db_mod

MODULES = [
    "app.modules.distribution.mustahiq.router",
    "app.modules.distribution.monitoring.router",
    "app.modules.distribution.non_regular_program.router",
    "app.modules.distribution.partner.router",
    "app.modules.distribution.proposal.router",
    "app.modules.distribution.realization.router",
    "app.modules.distribution.realization_memo.router",
    "app.modules.distribution.realization_return.router",
    "app.modules.distribution.regular_program.router",
    "app.modules.fundraising.bsz.router",
    "app.modules.fundraising.donation_confirm_router",
    "app.modules.fundraising.donors.router",
    "app.modules.fundraising.donors.extras_router",  # FUND-MIGRATION 010
    "app.modules.generalaffair.document.router",
]

# Master nasional tanpa kolom branch → sengaja tidak di-scope.
UNSCOPED = ("/api/generalaffair/document-types/",)


def _routers() -> list[APIRouter]:
    seen: dict[int, APIRouter] = {}
    for name in MODULES:
        for obj in vars(importlib.import_module(name)).values():
            if isinstance(obj, APIRouter):
                seen.setdefault(id(obj), obj)
    return list(seen.values())


def _app() -> FastAPI:
    app = FastAPI()
    for r in _routers():
        app.include_router(r, prefix="/api")
    return app


def _dummy(tp, min_len: int = 0):
    origin = typing.get_origin(tp)
    if origin in (typing.Union, getattr(__import__("types"), "UnionType", None)):
        args = [a for a in typing.get_args(tp) if a is not type(None)]
        return _dummy(args[0], min_len)
    if origin in (list, typing.List):
        (inner,) = typing.get_args(tp) or (str,)
        return [_dummy(inner) for _ in range(min_len)]
    if origin is dict:
        return {}
    if isinstance(tp, type) and issubclass(tp, BaseModel):
        return _body(tp)
    if tp is int:
        return 1
    if tp is float:
        return 1.0
    if tp is bool:
        return False
    return "2026-01-01"


def _body(model: type[BaseModel]) -> dict:
    def min_len(f) -> int:
        return max([getattr(m, "min_length", 0) or 0 for m in f.metadata] + [0])

    return {
        name: _dummy(f.annotation, min_len(f))
        for name, f in model.model_fields.items()
        if f.is_required()
    }


def _by_id_endpoints():
    out = []
    for router in _routers():
        for r in router.routes:
            if "{" not in r.path:
                continue
            body_model = None
            if r.body_field is not None:
                body_model = r.body_field.field_info.annotation
            for m in r.methods:
                out.append((m, "/api" + r.path, body_model))
    return out


@pytest.fixture
def patched(monkeypatch):
    calls: list[tuple[str, tuple]] = []

    async def fake_ping():
        return True

    for name in MODULES:
        mod = importlib.import_module(name)
        if hasattr(mod, "ping"):
            monkeypatch.setattr(mod, "ping", fake_ping)

    state = SimpleNamespace(row=None, calls=calls)

    async def fake_fetch_one(sql, *args):
        calls.append((sql, args))
        return state.row

    monkeypatch.setattr(db_mod, "fetch_one", fake_fetch_one)
    return state


# ── helper ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_in_scope_without_scope_skips_db(patched):
    assert await scope_guard.in_scope(scope_guard.PROPOSAL, 7, None) is True
    assert await scope_guard.in_scope(scope_guard.PROPOSAL, 7, "") is True
    assert patched.calls == []


@pytest.mark.asyncio
async def test_in_scope_filters_branch(patched):
    assert await scope_guard.in_scope(scope_guard.MUSTAHIQ, 7, "001") is False
    sql, args = patched.calls[-1]
    assert sql.endswith("AND c.branchcode = $2")
    assert args == (7, "001")
    patched.row = {"?column?": 1}
    assert await scope_guard.in_scope(scope_guard.MUSTAHIQ, 7, "001") is True


def test_every_entity_sql_is_parameterised():
    for name in dir(scope_guard):
        ent = getattr(scope_guard, name)
        if name.isupper() and isinstance(ent, tuple):
            sql, col = ent
            assert sql.startswith("SELECT 1 FROM ") and sql.endswith("= $1"), name
            assert re.fullmatch(r"[a-zA-Z_.(), ]+", col), name


# ── router ────────────────────────────────────────────────────────────────────

def test_inventory_size():
    eps = [e for e in _by_id_endpoints() if not e[1].startswith(UNSCOPED)]
    # 50 endpoint di source; realization & memo dipasang 2× (regular/non-regular).
    # +1 detail donation-confirm, +4 donor extras (grup 010); FUND-011: PUT donor individual/corporate
    # dihapus (tulis lewat otorisasi) → 62 - 2 = 60.
    assert len(eps) == 60


def test_other_branch_returns_404_on_every_by_id_endpoint(patched):
    c = TestClient(_app(), raise_server_exceptions=False)
    checked = 0
    for method, path, body_model in _by_id_endpoints():
        if path.startswith(UNSCOPED):
            continue
        url = re.sub(r"\{[^}]+\}", "7", path)
        kw = {"params": {"scope_branch": "001"}}
        if body_model is not None:
            kw["json"] = _body(body_model)
        patched.calls.clear()
        r = c.request(method, url, **kw)
        assert r.status_code == 404, (method, path, r.status_code, r.text)
        assert r.json()["error"]["code"] == "NOT_FOUND", (method, path)
        # guard benar-benar mem-filter branch
        assert patched.calls and patched.calls[0][1][-1] == "001", (method, path)
        checked += 1
    assert checked == 60


def test_same_branch_passes_guard(patched, monkeypatch):
    from app.modules.distribution.proposal import router as proposal_router

    patched.row = {"?column?": 1}

    async def fake_get(pid):
        return SimpleNamespace(model_dump=lambda: {"proposal_id": pid})

    monkeypatch.setattr(proposal_router, "get_proposal", fake_get)
    c = TestClient(_app())
    r = c.get("/api/distribution/proposal/7", params={"scope_branch": "001"})
    assert r.status_code == 200
    assert r.json()["data"]["proposal_id"] == 7


def test_all_access_no_guard_query(patched, monkeypatch):
    from app.modules.distribution.proposal import router as proposal_router

    async def fake_get(pid):
        return SimpleNamespace(model_dump=lambda: {"proposal_id": pid})

    monkeypatch.setattr(proposal_router, "get_proposal", fake_get)
    c = TestClient(_app())
    r = c.get("/api/distribution/proposal/7")
    assert r.status_code == 200
    assert patched.calls == []


# ── create menyimpan branchcode ───────────────────────────────────────────────

class _FakeConn:
    def __init__(self):
        self.executed: list[tuple[str, tuple]] = []
        self._seq = 100

    async def fetchval(self, sql, *args):
        self._seq += 1
        return self._seq

    async def fetch(self, sql, *args):
        return []

    async def execute(self, sql, *args):
        self.executed.append((sql, args))

    def transaction(self):
        conn = self

        class _Tx:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *a):
                return False

        return _Tx()


class _FakePool:
    def __init__(self, conn):
        self.conn = conn

    def acquire(self):
        conn = self.conn

        class _Acq:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *a):
                return False

        return _Acq()


def _inserted(conn: _FakeConn, table: str) -> tuple[str, tuple]:
    for sql, args in conn.executed:
        if f"INSERT INTO {table}" in sql and f"INSERT INTO {table}corporate" not in sql \
                and f"INSERT INTO {table}personal" not in sql:
            return sql, args
    raise AssertionError(f"tidak ada INSERT ke {table}")


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["corporate", "personal"])
async def test_create_mustahiq_stores_branch(monkeypatch, kind):
    from app.modules.distribution.mustahiq import service
    from app.modules.distribution.mustahiq.schema import (
        CreateUpdateCorporateBody,
        CreateUpdatePersonalBody,
    )

    conn = _FakeConn()
    monkeypatch.setattr(service, "get_pool", lambda: _FakePool(conn))
    if kind == "corporate":
        await service.create_corporate(CreateUpdateCorporateBody(name="X", branch_code="002"))
    else:
        await service.create_personal(CreateUpdatePersonalBody(name="X", branch_code="002"))
    sql, args = _inserted(conn, "program.customer")
    assert "branchcode" in sql
    assert args[-1] == "002"


@pytest.mark.asyncio
async def test_create_partner_stores_branch(monkeypatch):
    from app.modules.distribution.partner import service
    from app.modules.distribution.partner.schema import CreateUpdatePartnerBody

    conn = _FakeConn()
    monkeypatch.setattr(service, "get_pool", lambda: _FakePool(conn))
    await service.create_partner(CreateUpdatePartnerBody(name="X", branch_code="002"))
    for table in ("program.customer", "program.partner"):
        sql, args = _inserted(conn, table)
        assert "branchcode" in sql, table
        assert args[-1] == "002", table
