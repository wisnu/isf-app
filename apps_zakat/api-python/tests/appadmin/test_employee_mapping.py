"""Pemetaan login ↔ karyawan (K7): validasi, 1:1, urutan tulis & kompensasi lintas DB (business + auth)."""

from __future__ import annotations

from contextlib import asynccontextmanager

import pytest

from app.modules.appadmin.user import employee_mapping as em
from app.modules.hr.errors import HrError
from app.shared.actor import MissingIdentityError


class World:
    """Business DB (logincorporate/employee/userapp) + auth DB (users/audit) dalam memori."""

    def __init__(self):
        self.login: dict[str, str] = {}
        self.employees = {"E1": "T", "E2": "T", "OFF": "F"}
        self.userapp = {"BUDI": "A", "OLD": "T", "NOAUTH": "A"}
        self.auth_status = {"BUDI": "active", "OLD": "inactive", "NOAUTH": None}
        self.audits: list[tuple[str, str, dict]] = []
        self.audit_fails = False
        self.restore_fails = False
        self.in_restore = False

    # business
    async def fetch_one(self, sql, *args, conn=None):
        if "FROM enterprise.userapp" in sql:
            return {"status_profil": self.userapp[args[0]]} if args[0] in self.userapp else None
        if "FROM personalia.logincorporate" in sql and "FOR UPDATE" in sql:
            return {"employeeid": self.login[args[0]]} if args[0] in self.login else None
        if "SELECT isactive FROM personalia.employee" in sql:
            return {"isactive": self.employees[args[0]]} if args[0] in self.employees else None
        if "SELECT login FROM personalia.logincorporate WHERE employeeid" in sql:
            for lg, e in self.login.items():
                if e == args[0] and lg != args[1]:
                    return {"login": lg}
            return None
        raise AssertionError(sql)

    async def execute(self, sql, *args, conn=None):
        if "pg_advisory" in sql:
            return
        if self.in_restore and self.restore_fails:
            raise RuntimeError("business db down")
        if sql.startswith("DELETE FROM personalia.logincorporate"):
            self.login.pop(args[0], None)
        elif sql.startswith("INSERT INTO personalia.logincorporate"):
            self.login[args[0]] = args[1]
        elif sql.startswith("UPDATE personalia.logincorporate"):
            self.login[args[1]] = args[0]
        else:
            raise AssertionError(sql)

    @asynccontextmanager
    async def transaction(self):
        yield object()

    async def auth_user_active(self, username):
        status = self.auth_status.get(username)
        return None if status is None else status == "active"

    async def write_audit(self, event, *, user_id, payload=None):
        if self.audit_fails:
            self.in_restore = True  # langkah berikutnya adalah kompensasi
            raise RuntimeError("auth db down")
        self.audits.append((event, user_id, payload or {}))


@pytest.fixture
def world(monkeypatch):
    w = World()
    monkeypatch.setattr(em, "fetch_one", w.fetch_one)
    monkeypatch.setattr(em, "execute", w.execute)
    monkeypatch.setattr(em, "transaction", w.transaction)
    monkeypatch.setattr(em, "_auth_user_active", w.auth_user_active)
    monkeypatch.setattr(em, "write_audit", w.write_audit)
    return w


async def _err(coro, status, code):
    with pytest.raises(HrError) as ei:
        await coro
    assert (ei.value.status, ei.value.code) == (status, code)


@pytest.mark.asyncio
async def test_set_mapping_writes_business_then_audit(world):
    out = await em.set_user_employee("budi", "E1", "ADM1")
    assert out == {"user_id": "BUDI", "employee_id": "E1", "changed": True}
    assert world.login == {"BUDI": "E1"}
    event, actor, payload = world.audits[0]
    assert (event, actor) == ("hr_login_mapping_set", "ADM1")
    assert payload == {"target_user_id": "BUDI", "employee_id": "E1", "previous_employee_id": None}


@pytest.mark.asyncio
async def test_actor_required(world):
    with pytest.raises(MissingIdentityError):
        await em.set_user_employee("BUDI", "E1", " ")
    assert world.login == {}


@pytest.mark.asyncio
async def test_validation_rules(world):
    await _err(em.set_user_employee("GHOST", "E1", "ADM1"), 404, "NOT_FOUND")
    await _err(em.set_user_employee("OLD", "E1", "ADM1"), 409, "USER_INACTIVE")        # nonaktif di business
    await _err(em.set_user_employee("NOAUTH", "E1", "ADM1"), 409, "USER_INACTIVE")     # tak ada di auth DB
    await _err(em.set_user_employee("BUDI", "OFF", "ADM1"), 409, "EMPLOYEE_INACTIVE")  # karyawan nonaktif
    await _err(em.set_user_employee("BUDI", "NOPE", "ADM1"), 404, "NOT_FOUND")
    await _err(em.set_user_employee("BUDI", "E1; DROP", "ADM1"), 422, "VALIDATION_ERROR")
    assert world.login == {} and world.audits == []


@pytest.mark.asyncio
async def test_employee_unique_one_to_one(world):
    world.login["OTHER"] = "E1"
    await _err(em.set_user_employee("BUDI", "E1", "ADM1"), 409, "EMPLOYEE_ALREADY_MAPPED")
    assert world.login == {"OTHER": "E1"}
    # login yang sama boleh menyimpan ulang karyawannya sendiri
    world.login = {"BUDI": "E1"}
    assert (await em.set_user_employee("BUDI", "E1", "ADM1"))["changed"] is True


@pytest.mark.asyncio
async def test_audit_failure_compensates_new_mapping(world):
    world.audit_fails = True
    await _err(em.set_user_employee("BUDI", "E1", "ADM1"), 503, "AUDIT_UNAVAILABLE")
    assert world.login == {}  # dibatalkan


@pytest.mark.asyncio
async def test_audit_failure_restores_previous_mapping(world):
    world.login["BUDI"] = "E1"
    world.audit_fails = True
    await _err(em.set_user_employee("BUDI", "E2", "ADM1"), 503, "AUDIT_UNAVAILABLE")
    assert world.login == {"BUDI": "E1"}


@pytest.mark.asyncio
async def test_audit_failure_restores_removed_mapping(world):
    world.login["BUDI"] = "E1"
    world.audit_fails = True
    await _err(em.set_user_employee("BUDI", None, "ADM1"), 503, "AUDIT_UNAVAILABLE")
    assert world.login == {"BUDI": "E1"}


@pytest.mark.asyncio
async def test_compensation_failure_is_reported_not_swallowed(world, caplog):
    world.audit_fails = True
    world.restore_fails = True
    await _err(em.set_user_employee("BUDI", "E1", "ADM1"), 500, "MAPPING_SYNC_FAILED")
    assert any("KOMPENSASI" in r.getMessage() for r in caplog.records)


@pytest.mark.asyncio
async def test_remove_mapping_and_idempotent(world):
    world.login["BUDI"] = "E1"
    assert (await em.set_user_employee("BUDI", "", "ADM1"))["changed"] is True
    assert world.login == {} and world.audits[0][0] == "hr_login_mapping_removed"
    assert (await em.set_user_employee("BUDI", None, "ADM1"))["changed"] is False
    assert len(world.audits) == 1


@pytest.mark.asyncio
async def test_remove_allowed_even_if_user_inactive(world):
    world.login["OLD"] = "E2"
    assert (await em.set_user_employee("OLD", None, "ADM1"))["changed"] is True
    assert world.login == {}


def test_routes_require_actor():
    from fastapi.testclient import TestClient

    from app.main import app

    r = TestClient(app).put("/api/appadmin/users/BUDI/employee", json={"employee_id": "E1"})
    assert r.status_code == 400
