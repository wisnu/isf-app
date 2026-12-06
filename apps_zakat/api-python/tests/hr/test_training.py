"""Pelatihan: validasi, orphan-safe read, cost kanonik, ID next_id, IDOR, tier."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.modules.hr import access, common
from app.modules.hr.errors import HrError
from app.modules.hr.training import service as svc
from app.modules.hr.training.schema import TrainingCreate, TrainingUpdate

from tests.hr.test_career import FakeDB, employee, run


def make(monkeypatch, handler):
    db = FakeDB(handler)
    db.install(monkeypatch, svc, common, access)
    return db


def body(**kw):
    d = dict(employee_id="E1", start_date="2025-01-01", end_date="2025-01-03", location="Jakarta",
             topic="Excel", cost_amount="1500000.50", certificate="C-1", institution="LPK", updated_by="U")
    d.update(kw)
    return TrainingCreate(**d)


def emp_handler(emp):
    return lambda sql, args: emp if "FROM personalia.employee e JOIN personalia.individu" in sql else None


def test_create_uses_next_id_and_canonical_cost(monkeypatch):
    db = make(monkeypatch, emp_handler(employee()))
    out = run(svc.create_training(body(), scope_branch=None))
    assert out == {"training_id": 900} and db.wrote("NEXT_ID training")
    t = db.wrote("INSERT INTO personalia.training")[0]
    assert t[1][0] == 900 and t[1][1] == 7 and "'E'" in t[0]
    et = db.wrote("INSERT INTO personalia.employeetraining")[0]
    assert et[1][0] == 900 and et[1][2] == "1500000.5" and et[1][5] == "E1"


@pytest.mark.parametrize("val,exp", [("0", "0"), ("100", "100"), ("100.00", "100"), ("12.30", "12.3"), ("7.05", "7.05")])
def test_canonical_cost(val, exp):
    assert svc.canonical_cost(Decimal(val)) == exp


def test_cost_invalid_rejected_by_schema():
    for bad in ("-1", "abc", "NaN", "Infinity", "1e30"):
        with pytest.raises(Exception):
            body(cost_amount=bad)


def test_end_before_start_422(monkeypatch):
    db = make(monkeypatch, emp_handler(employee()))
    with pytest.raises(HrError) as e:
        run(svc.create_training(body(end_date="2024-12-31"), scope_branch=None))
    assert e.value.status == 422 and not db.writes


def test_inactive_409_and_cross_branch_404(monkeypatch):
    make(monkeypatch, emp_handler(employee(is_active="F")))
    with pytest.raises(HrError) as e:
        run(svc.create_training(body(), scope_branch=None))
    assert e.value.status == 409
    make(monkeypatch, emp_handler(None))
    with pytest.raises(HrError) as e:
        run(svc.create_training(body(), scope_branch="002"))
    assert e.value.status == 404


def test_update_delete_restrict_type_and_scope(monkeypatch):
    cap = []

    def h(sql, args):
        if "FROM personalia.employeetraining et" in sql and "AS is_orphan" in sql and "SELECT et.employeeid" in sql:
            cap.append(sql)
            return {"employee_id": "E1", "is_orphan": False}
        if "FROM personalia.employee e JOIN personalia.individu" in sql:
            return employee()
    db = make(monkeypatch, h)
    ub = TrainingUpdate(start_date="2025-01-01", end_date="2025-01-02", location="L", topic="T",
                        cost_amount="10", institution="I", updated_by="U")
    run(svc.update_training(5, ub, scope_branch="001"))
    assert "trainingtype = 'E'" in cap[0]
    assert "trainingtype = 'E'" in db.wrote("UPDATE personalia.training")[0][0]
    run(svc.delete_training(5, scope_branch="001"))
    assert db.wrote("DELETE FROM personalia.employeetraining") and db.wrote("DELETE FROM personalia.training")


def test_update_delete_idor_404(monkeypatch):
    def h(sql, args):
        if "SELECT et.employeeid" in sql:
            return {"employee_id": "E9", "is_orphan": False}
    db = make(monkeypatch, h)
    ub = TrainingUpdate(start_date="2025-01-01", end_date="2025-01-02", location="L", topic="T",
                        cost_amount="10", institution="I")
    for call in (svc.update_training(5, ub, scope_branch="002"), svc.delete_training(5, scope_branch="002")):
        with pytest.raises(HrError) as e:
            run(call)
        assert e.value.status == 404
    assert not db.writes


def test_orphan_read_and_update_blocked_delete_allowed(monkeypatch):
    # list/detail memakai LEFT JOIN + guard tipe NULL-safe
    assert "LEFT JOIN personalia.training" in svc._FROM and "t.trainingid IS NULL" in svc._TYPE_OK

    def h(sql, args):
        if "SELECT et.employeeid" in sql:
            return {"employee_id": "E1", "is_orphan": True}
        if "FROM personalia.employee e JOIN personalia.individu" in sql:
            return employee()
        if "logincorporate" in sql:
            return None
        if "COUNT(*)" in sql:
            return {"cnt": 1}
        return [{"training_id": 3, "topic": None, "institution": None, "is_orphan": True, "cost_amount": "abc"}]
    db = make(monkeypatch, h)
    out = run(svc.list_trainings(employee_id=None, search=None, date_from=None, date_to=None, page=1,
                                 page_size=25, scope_branch=None, pii_tier="full", viewer_user_id=""))
    assert out["rows"][0]["is_orphan"] is True and out["pagination"]["total"] == 1
    ub = TrainingUpdate(start_date="2025-01-01", end_date="2025-01-02", location="L", topic="T",
                        cost_amount="10", institution="I")
    with pytest.raises(HrError) as e:
        run(svc.update_training(3, ub, scope_branch=None))
    assert e.value.status == 404
    run(svc.delete_training(3, scope_branch=None))
    assert db.wrote("DELETE FROM personalia.employeetraining")


def tier_handler(sql, args):
    if "logincorporate" in sql:
        return {"employee_id": "ME"} if args[0] == "STAFF1" else None
    if "e.supervisorid AS supervisor_id" in sql:
        return {"employee_id": args[0], "supervisor_id": "X"}
    if "SELECT et.trainingid" in sql:
        return {"training_id": 3, "employee_id": "OTHER"}
    return []


def test_tier_on_detail_card_and_list(monkeypatch):
    make(monkeypatch, tier_handler)
    with pytest.raises(HrError) as e:
        run(svc.get_training(3, scope_branch=None, pii_tier="self", viewer_user_id="STAFF1"))
    assert e.value.status == 404
    with pytest.raises(HrError) as e:
        run(svc.get_training_card("OTHER", scope_branch=None, pii_tier="self", viewer_user_id="STAFF1"))
    assert e.value.status == 404
    cap = {}

    def h(sql, args):
        if "logincorporate" in sql:
            return {"employee_id": "ME"}
        if "COUNT(*)" in sql:
            cap["count"] = (sql, args)
            return {"cnt": 0}
        return []
    make(monkeypatch, h)
    run(svc.list_trainings(employee_id=None, search="a%", date_from=None, date_to=None, page=1, page_size=25,
                           scope_branch="001", pii_tier="self", viewer_user_id="STAFF1"))
    sql, args = cap["count"]
    assert "e.employeeid = $2" in sql and args[:2] == ("001", "ME") and args[2] == "%a\\%%"
    assert "::" not in sql


def test_card_returns_header_and_rows(monkeypatch):
    def h(sql, args):
        if "w.description AS work_unit_name" in sql:
            return {"employee_id": "E1", "full_name": "N", "work_unit_name": "U", "position_name": "P"}
        if "FROM personalia.employee e JOIN personalia.individu" in sql:
            return employee()
        if "ORDER BY et.trainingdate, et.trainingid" in sql:
            return [{"training_id": 1}]
    make(monkeypatch, h)
    out = run(svc.get_training_card("E1", scope_branch=None, pii_tier="full", viewer_user_id=""))
    assert out["employee"]["full_name"] == "N" and out["rows"] == [{"training_id": 1}]
