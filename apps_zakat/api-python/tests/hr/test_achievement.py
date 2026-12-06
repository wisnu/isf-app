"""Prestasi: validasi, ID next_id, IDOR cabang, tier PII."""

from __future__ import annotations

import pytest

from app.modules.hr import access, common
from app.modules.hr.achievement import service as svc
from app.modules.hr.achievement.schema import AchievementCreate, AchievementUpdate
from app.modules.hr.errors import HrError

from tests.hr.test_career import FakeDB, employee, run


def make(monkeypatch, handler):
    db = FakeDB(handler)
    db.install(monkeypatch, svc, common, access)
    return db


def body(**kw):
    d = dict(employee_id="E1", achievement_name="Juara", achievement_date="2025-02-01", institution="Org", updated_by="U")
    d.update(kw)
    return AchievementCreate(**d)


def test_create_ok_next_id(monkeypatch):
    db = make(monkeypatch, lambda s, a: employee() if "FROM personalia.employee e JOIN" in s else None)
    assert run(svc.create_achievement(body(), scope_branch="001")) == {"achievement_id": 900}
    assert db.wrote("NEXT_ID achievement")
    assert db.wrote("INSERT INTO personalia.achievement")[0][1][:3] == (900, "E1", "Juara")


def test_create_inactive_and_cross_branch(monkeypatch):
    make(monkeypatch, lambda s, a: employee(is_active="F") if "FROM personalia.employee e JOIN" in s else None)
    with pytest.raises(HrError) as e:
        run(svc.create_achievement(body(), scope_branch=None))
    assert e.value.status == 409
    make(monkeypatch, lambda s, a: None)
    with pytest.raises(HrError) as e:
        run(svc.create_achievement(body(), scope_branch="002"))
    assert e.value.status == 404


def test_schema_rejects_empty_name():
    with pytest.raises(Exception):
        body(achievement_name="")


def test_update_delete_idor_404(monkeypatch):
    db = make(monkeypatch, lambda s, a: {"employee_id": "E9"} if "FROM personalia.achievement WHERE" in s else None)
    ub = AchievementUpdate(achievement_name="x", achievement_date="2025-01-01", institution="i")
    for call in (svc.update_achievement(1, ub, scope_branch="002"), svc.delete_achievement(1, scope_branch="002")):
        with pytest.raises(HrError) as e:
            run(call)
        assert e.value.status == 404
    assert not db.writes


def test_update_delete_ok(monkeypatch):
    def h(s, a):
        if "FROM personalia.achievement WHERE" in s:
            return {"employee_id": "E1"}
        if "FROM personalia.employee e JOIN" in s:
            return employee()
    db = make(monkeypatch, h)
    ub = AchievementUpdate(achievement_name="x", achievement_date="2025-01-01", institution="i")
    run(svc.update_achievement(1, ub, scope_branch="001"))
    run(svc.delete_achievement(1, scope_branch="001"))
    assert db.wrote("UPDATE personalia.achievement") and db.wrote("DELETE FROM personalia.achievement")


def test_get_and_list_tier(monkeypatch):
    def h(s, a):
        if "logincorporate" in s:
            return {"employee_id": "ME"} if a[0] == "STAFF1" else None
        if "e.supervisorid AS supervisor_id" in s:
            return {"employee_id": a[0], "supervisor_id": "MGR1"}
        if "WHERE a.achievementid" in s:
            return {"achievement_id": 1, "employee_id": "OTHER"}
        if "COUNT(*)" in s:
            return {"cnt": 0}
        return []
    make(monkeypatch, h)
    with pytest.raises(HrError) as e:
        run(svc.get_achievement(1, scope_branch=None, pii_tier="self", viewer_user_id="STAFF1"))
    assert e.value.status == 404
    out = run(svc.list_achievements(employee_id=None, search=None, page=1, page_size=25, scope_branch=None,
                                    pii_tier="self", viewer_user_id="NOBODY"))
    assert out["pagination"]["total"] == 0
