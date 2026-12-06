"""Karier (penempatan), grade, kontrak: validasi server, 409 aktif, IDOR cabang, tier PII."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime

import asyncpg
import pytest
from fastapi.testclient import TestClient

from app.modules.hr import access, common, ids
from app.modules.hr.career import service as svc
from app.modules.hr.career.schema import ContractCreate, EffectiveDateBody, GradeCreate, PlacementCreate
from app.modules.hr.errors import HrError


class FakeConn:
    def __init__(self, db):
        self.db = db

    async def execute(self, sql, *args):
        if "pg_advisory" not in sql:
            self.db.writes.append((sql, args))

    async def fetch(self, sql, *args):
        return self.db.handler(sql, args) or []

    async def fetchrow(self, sql, *args):
        r = self.db.handler(sql, args)
        return r[0] if isinstance(r, list) and r else (None if isinstance(r, list) else r)

    async def fetchval(self, sql, *args):
        return None


class FakeDB:
    def __init__(self, handler):
        self.handler = handler
        self.writes: list[tuple[str, tuple]] = []

    def install(self, monkeypatch, *mods):
        async def fetch_one(sql, *args, conn=None):
            r = self.handler(sql, args)
            return r[0] if isinstance(r, list) and r else (None if isinstance(r, list) else r)

        async def fetch_all(sql, *args, conn=None):
            r = self.handler(sql, args)
            return r if isinstance(r, list) else ([r] if r else [])

        @asynccontextmanager
        async def transaction():
            yield FakeConn(self)

        async def next_id(conn, alias):
            self.writes.append((f"NEXT_ID {alias}", ()))
            return 900

        for m in mods:
            for name, fn in (("fetch_one", fetch_one), ("fetch_all", fetch_all), ("transaction", transaction)):
                if hasattr(m, name):
                    monkeypatch.setattr(m, name, fn)
        monkeypatch.setattr(ids, "next_id", next_id)

    def wrote(self, prefix):
        return [w for w in self.writes if w[0].startswith(prefix)]


def employee(**kw):
    base = {"employee_id": "E1", "individu_id": 7, "is_active": "T", "employment_status": "K",
            "career_history_id": 10, "work_unit_id": "WU1", "position_id": "P1",
            "rank_history_id": 20, "rank": 3}
    base.update(kw)
    return base


def make(monkeypatch, handler):
    db = FakeDB(handler)
    db.install(monkeypatch, svc, common, access)
    return db


def run(coro):
    import asyncio
    return asyncio.run(coro)


def ts(y, m, d):
    return datetime(y, m, d)


# ── Penempatan ───────────────────────────────────────────────────────────────

def placement_handler(emp, last=ts(2024, 1, 1), combo=True):
    def h(sql, args):
        if "FROM personalia.employee e JOIN personalia.individu" in sql:
            return emp
        if "workunitposition" in sql:
            return {"x": 1} if combo else None
        if "MAX(effectivedate)" in sql:
            return {"last_date": last, "prev_date": last}
        return None
    return h


def test_placement_create_ok_updates_employee_and_uses_next_id(monkeypatch):
    db = make(monkeypatch, placement_handler(employee()))
    body = PlacementCreate(work_unit_id="wu2", position_id="p2", effective_date="2025-01-01", updated_by="U")
    out = run(svc.create_placement("E1", body, scope_branch=None))
    assert out == {"career_history_id": 900}
    assert db.wrote("NEXT_ID careerhistory")
    ins = db.wrote("INSERT INTO personalia.careerhistory")[0]
    assert ins[1][:4] == (900, "E1", "WU2", "P2")
    upd = db.wrote("UPDATE personalia.employee")[0]
    assert upd[1] == (900, "WU2", "P2", "E1")


def test_placement_inactive_employee_409(monkeypatch):
    make(monkeypatch, placement_handler(employee(is_active="F")))
    body = PlacementCreate(work_unit_id="WU2", position_id="P2", effective_date="2025-01-01")
    with pytest.raises(HrError) as e:
        run(svc.create_placement("E1", body, scope_branch=None))
    assert e.value.status == 409 and e.value.code == "EMPLOYEE_INACTIVE"


def test_placement_combo_not_in_workunitposition(monkeypatch):
    make(monkeypatch, placement_handler(employee(), combo=False))
    body = PlacementCreate(work_unit_id="WU2", position_id="P2", effective_date="2025-01-01")
    with pytest.raises(HrError) as e:
        run(svc.create_placement("E1", body, scope_branch=None))
    assert e.value.status == 422


def test_placement_unchanged_409(monkeypatch):
    make(monkeypatch, placement_handler(employee()))
    body = PlacementCreate(work_unit_id="wu1", position_id="p1", effective_date="2025-01-01")
    with pytest.raises(HrError) as e:
        run(svc.create_placement("E1", body, scope_branch=None))
    assert e.value.status == 409 and e.value.code == "PLACEMENT_UNCHANGED"


def test_placement_effective_not_newer_422(monkeypatch):
    db = make(monkeypatch, placement_handler(employee(), last=ts(2025, 1, 1)))
    body = PlacementCreate(work_unit_id="WU2", position_id="P2", effective_date="2025-01-01")
    with pytest.raises(HrError) as e:
        run(svc.create_placement("E1", body, scope_branch=None))
    assert e.value.status == 422 and not db.writes


def test_placement_cross_branch_404(monkeypatch):
    seen = {}

    def h(sql, args):
        if "FROM personalia.employee e JOIN personalia.individu" in sql:
            seen["sql"], seen["args"] = sql, args
            return None  # filter cabang membuang baris
        return None
    make(monkeypatch, h)
    body = PlacementCreate(work_unit_id="WU2", position_id="P2", effective_date="2025-01-01")
    with pytest.raises(HrError) as e:
        run(svc.create_placement("E1", body, scope_branch="002"))
    assert e.value.status == 404
    assert "i.branchcode = $2" in seen["sql"] and seen["args"] == ("E1", "002")
    assert "FOR UPDATE OF e" in seen["sql"]


def test_placement_delete_active_409(monkeypatch):
    def h(sql, args):
        if "FROM personalia.careerhistory WHERE careerhistoryid" in sql:
            return {"employee_id": "E1", "effective_date": "2024-01-01"}
        if "FROM personalia.employee e JOIN personalia.individu" in sql:
            return employee(career_history_id=10)
    db = make(monkeypatch, h)
    with pytest.raises(HrError) as e:
        run(svc.delete_placement(10, scope_branch=None))
    assert e.value.status == 409 and e.value.code == "ACTIVE_PLACEMENT" and not db.writes
    run(svc.delete_placement(11, scope_branch=None))
    assert db.wrote("DELETE FROM personalia.careerhistory")


def test_placement_mutation_idor_404(monkeypatch):
    def h(sql, args):
        if "FROM personalia.careerhistory WHERE careerhistoryid" in sql:
            return {"employee_id": "E9", "effective_date": "2024-01-01"}
        return None  # karyawan di luar scope
    db = make(monkeypatch, h)
    for fn, a in ((svc.delete_placement, ()), (svc.update_placement, (EffectiveDateBody(effective_date="2025-01-01"),))):
        with pytest.raises(HrError) as e:
            run(fn(10, *a, scope_branch="002"))
        assert e.value.status == 404
    assert not db.writes


def test_placement_update_must_be_newer_than_previous(monkeypatch):
    def h(sql, args):
        if "FROM personalia.careerhistory WHERE careerhistoryid" in sql:
            return {"employee_id": "E1", "effective_date": "2024-06-01"}
        if "FROM personalia.employee e JOIN personalia.individu" in sql:
            return employee()
        if "MAX(effectivedate)" in sql:
            return {"prev_date": ts(2024, 3, 1)}
    db = make(monkeypatch, h)
    with pytest.raises(HrError) as e:
        run(svc.update_placement(10, EffectiveDateBody(effective_date="2024-03-01"), scope_branch=None))
    assert e.value.status == 422
    run(svc.update_placement(10, EffectiveDateBody(effective_date="2024-04-01"), scope_branch=None))
    assert db.wrote("UPDATE personalia.careerhistory")


# ── Grade ────────────────────────────────────────────────────────────────────

def grade_handler(emp, last=ts(2024, 1, 1)):
    def h(sql, args):
        if "FROM personalia.employee e JOIN personalia.individu" in sql:
            return emp
        if "MAX(rankeffectivedate)" in sql:
            return {"last_date": last, "prev_date": last}
        if "FROM personalia.rankhistory WHERE rankhistoryid" in sql:
            return {"employee_id": "E1"}
    return h


def test_grade_create_ok(monkeypatch):
    db = make(monkeypatch, grade_handler(employee()))
    out = run(svc.create_grade("E1", GradeCreate(rank=4, effective_date="2025-01-01"), scope_branch=None))
    assert out == {"rank_history_id": 900} and db.wrote("NEXT_ID rankhistory")
    assert db.wrote("UPDATE personalia.employee")[0][1] == (900, 4, "E1")


def test_grade_unchanged_inactive_and_not_newer(monkeypatch):
    make(monkeypatch, grade_handler(employee()))
    with pytest.raises(HrError) as e:
        run(svc.create_grade("E1", GradeCreate(rank=3, effective_date="2025-01-01"), scope_branch=None))
    assert e.value.code == "GRADE_UNCHANGED"
    with pytest.raises(HrError) as e:
        run(svc.create_grade("E1", GradeCreate(rank=4, effective_date="2024-01-01"), scope_branch=None))
    assert e.value.status == 422
    make(monkeypatch, grade_handler(employee(is_active="F")))
    with pytest.raises(HrError) as e:
        run(svc.create_grade("E1", GradeCreate(rank=4, effective_date="2025-01-01"), scope_branch=None))
    assert e.value.code == "EMPLOYEE_INACTIVE"


def test_grade_delete_active_409_and_idor(monkeypatch):
    db = make(monkeypatch, grade_handler(employee(rank_history_id=20)))
    with pytest.raises(HrError) as e:
        run(svc.delete_grade(20, scope_branch=None))
    assert e.value.status == 409 and e.value.code == "ACTIVE_GRADE" and not db.writes
    run(svc.delete_grade(21, scope_branch=None))
    assert db.wrote("DELETE FROM personalia.rankhistory")
    make(monkeypatch, lambda sql, args: {"employee_id": "E1"} if "FROM personalia.rankhistory WHERE" in sql else None)
    with pytest.raises(HrError) as e:
        run(svc.update_grade(20, EffectiveDateBody(effective_date="2025-01-01"), scope_branch="002"))
    assert e.value.status == 404


# ── Kontrak ──────────────────────────────────────────────────────────────────

def contract_handler(emp, dup=False):
    def h(sql, args):
        if "FROM personalia.employee e JOIN personalia.individu" in sql:
            return emp
        if "upper(contractno)" in sql:
            return {"x": 1} if dup else None
    return h


def cbody(**kw):
    d = {"contract_no": "KTR/2025-01", "start_date": "2025-01-01", "end_date": "2025-12-31", "updated_by": "U"}
    d.update(kw)
    return ContractCreate(**d)


def test_contract_ok(monkeypatch):
    db = make(monkeypatch, contract_handler(employee()))
    assert run(svc.create_contract("E1", cbody(), scope_branch=None)) == {"contract_no": "KTR/2025-01"}
    assert db.wrote("INSERT INTO personalia.contracthistory")


@pytest.mark.parametrize("emp,body,status,code", [
    (employee(employment_status="T"), {}, 409, "NOT_CONTRACT_EMPLOYEE"),
    (employee(is_active="F"), {}, 409, "EMPLOYEE_INACTIVE"),
    (employee(), {"end_date": "2024-12-31"}, 422, "VALIDATION_ERROR"),
    (employee(), {"contract_no": "A; DROP TABLE x"}, 422, "VALIDATION_ERROR"),
])
def test_contract_validation(monkeypatch, emp, body, status, code):
    db = make(monkeypatch, contract_handler(emp))
    with pytest.raises(HrError) as e:
        run(svc.create_contract("E1", cbody(**body), scope_branch=None))
    assert (e.value.status, e.value.code) == (status, code) and not db.writes


def test_contract_duplicate_409(monkeypatch):
    make(monkeypatch, contract_handler(employee(), dup=True))
    with pytest.raises(HrError) as e:
        run(svc.create_contract("E1", cbody(), scope_branch=None))
    assert e.value.status == 409 and e.value.code == "DUPLICATE_CONTRACT_NO"


def test_contract_unique_violation_race_409(monkeypatch):
    make(monkeypatch, contract_handler(employee()))

    class Boom(FakeConn):
        async def execute(self, sql, *args):
            raise asyncpg.UniqueViolationError("dup")

    @asynccontextmanager
    async def tx():
        yield Boom(None)
    monkeypatch.setattr(svc, "transaction", tx)
    with pytest.raises(HrError) as e:
        run(svc.create_contract("E1", cbody(), scope_branch=None))
    assert e.value.code == "DUPLICATE_CONTRACT_NO"


# ── Tier PII pada GET sub-resource ───────────────────────────────────────────

def tier_handler(rows):
    def h(sql, args):
        if "logincorporate" in sql:
            return {"employee_id": "VIEWER"} if args[0] == "STAFF1" else (
                {"employee_id": "MGR1"} if args[0] == "MGR1" else None)
        if "e.supervisorid AS supervisor_id" in sql:
            return {"employee_id": args[0], "supervisor_id": "MGR1" if args[0] == "SUB" else "OTHER"}
        return rows
    return h


@pytest.mark.parametrize("fn", [svc.list_grades, svc.list_contracts, svc.list_employee_placements])
def test_get_subresource_tiers(monkeypatch, fn):
    make(monkeypatch, tier_handler([{"x": 1}]))
    kw = dict(scope_branch=None)
    # STAFF: hanya diri sendiri
    assert run(fn("VIEWER", pii_tier="self", viewer_user_id="STAFF1", **kw)) == [{"x": 1}]
    with pytest.raises(HrError) as e:
        run(fn("SUB", pii_tier="self", viewer_user_id="STAFF1", **kw))
    assert e.value.status == 404
    # MGR: bawahan langsung boleh, non-bawahan 404
    assert run(fn("SUB", pii_tier="supervisor", viewer_user_id="MGR1", **kw)) == [{"x": 1}]
    with pytest.raises(HrError) as e:
        run(fn("PEER", pii_tier="supervisor", viewer_user_id="MGR1", **kw))
    assert e.value.status == 404
    # tanpa mapping login -> fail-closed
    with pytest.raises(HrError):
        run(fn("SUB", pii_tier="supervisor", viewer_user_id="NOBODY", **kw))
    # full
    assert run(fn("PEER", pii_tier="full", viewer_user_id="", **kw)) == [{"x": 1}]


def test_list_placements_applies_visibility_and_branch_and_escape(monkeypatch):
    cap = {}

    def h(sql, args):
        if "logincorporate" in sql:
            return {"employee_id": "VIEWER"}
        if "COUNT(*)" in sql:
            return {"cnt": 0}
        cap["sql"], cap["args"] = sql, args
        return []
    make(monkeypatch, h)
    out = run(svc.list_placements(employee_id=None, search="50%_x", page=2, page_size=10,
                                  scope_branch="001", pii_tier="self", viewer_user_id="STAFF1"))
    assert out["pagination"] == {"page": 1 + 1, "page_size": 10, "total": 0, "total_pages": 0}
    assert "i.branchcode = $1" in cap["sql"] and "e.employeeid = $2" in cap["sql"]
    assert "50\\%\\_x" in cap["args"][2] and cap["args"][-2:] == (10, 10)
    assert "::" not in cap["sql"]


# ── Router ───────────────────────────────────────────────────────────────────

def _client():
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    from app.modules.hr.career.router import router
    from app.modules.hr.errors import error_response
    from app.shared.actor import MissingIdentityError

    a = FastAPI()
    a.include_router(router, prefix="/api")

    @a.exception_handler(MissingIdentityError)
    async def _mi(request, exc):
        return JSONResponse(status_code=400, content={"error": {"code": "VALIDATION_ERROR"}})

    @a.exception_handler(HrError)
    async def _he(request, exc):
        return error_response(exc)
    return TestClient(a, raise_server_exceptions=False)


def test_router_requires_actor_and_page_limit():
    c = _client()
    assert c.post("/api/hr/employees/E1/grades", json={"rank": 4, "effective_date": "2025-01-01"}).status_code == 400
    assert c.delete("/api/hr/placements/10").status_code == 400
    assert c.get("/api/hr/placements", params={"page_size": 500}).status_code == 422
    assert c.get("/api/hr/placements", params={"pii_tier": "root"}).status_code == 422


def test_router_conflict_shape(monkeypatch):
    c = _client()

    async def boom(*a, **k):
        raise HrError(409, "ACTIVE_PLACEMENT", "x")
    monkeypatch.setattr(svc, "delete_placement", boom)
    r = c.delete("/api/hr/placements/10", params={"updated_by": "U"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "ACTIVE_PLACEMENT"
