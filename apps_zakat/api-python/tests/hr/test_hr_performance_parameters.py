"""Parameter kinerja & bobot unit kerja: circular parent, level server, delete guard, bobot <= 100."""

from __future__ import annotations

import pytest

from app.modules.hr import access, common
from app.modules.hr.errors import HrError
from app.modules.hr.performance.parameters import service as psvc
from app.modules.hr.performance.parameters.schema import ParameterCreate, ParameterStatus, ParameterUpdate
from app.modules.hr.performance.unit_weights import service as wsvc
from app.modules.hr.performance.unit_weights.schema import UnitWeightCreate, UnitWeightUpdate
from tests.hr.test_career import FakeDB, run

TREE = {
    "A": {"parent_id": None, "level": 0, "is_active": "T", "is_detail_level": "F"},
    "B": {"parent_id": "A", "level": 1, "is_active": "T", "is_detail_level": "F"},
    "C": {"parent_id": "B", "level": 2, "is_active": "T", "is_detail_level": "F"},
    "LEAF": {"parent_id": "B", "level": 2, "is_active": "T", "is_detail_level": "T"},
    "OFF": {"parent_id": "A", "level": 1, "is_active": "F", "is_detail_level": "F"},
}


def param_handler(counts=None, tree=None):
    counts = counts or {}
    tree = tree or TREE

    def handler(sql, args):
        if "COUNT(*)" in sql:
            for key, n in counts.items():
                if key in sql:
                    return {"cnt": n}
            return {"cnt": 0}
        if "SELECT parentid AS parent_id, level" in sql:
            return tree.get(args[0])
        if "SELECT parameterid FROM personalia.performanceparameter WHERE parameterid" in sql:
            return {"parameterid": args[0]} if args[0] in tree else None
        if "SELECT 1 AS x FROM personalia.performanceparameter" in sql:
            return {"x": 1} if args[0] in tree else None
        if "SELECT parameterid AS parameter_id FROM personalia.performanceparameter WHERE parentid" in sql:
            return [{"parameter_id": k} for k, v in tree.items() if v["parent_id"] == args[0]]
        return None

    return handler


def make(monkeypatch, handler, *mods):
    db = FakeDB(handler)
    db.install(monkeypatch, *mods)
    return db


def pbody(cls=ParameterUpdate, **kw):
    d = dict(parameter_name="X", updated_by="U")
    d.update(kw)
    return cls(**d)


def test_circular_parent_rejected_on_update(monkeypatch):
    db = make(monkeypatch, param_handler(), psvc)
    with pytest.raises(HrError) as e:  # A -> C -> B -> A
        run(psvc.update_parameter("A", pbody(parent_id="C")))
    assert e.value.status == 422 and "circular" in e.value.message
    with pytest.raises(HrError):  # parent = diri sendiri
        run(psvc.update_parameter("B", pbody(parent_id="B")))
    assert not db.wrote("UPDATE")


def test_level_computed_by_server(monkeypatch):
    db = make(monkeypatch, param_handler(), psvc)
    res = run(psvc.create_parameter(pbody(ParameterCreate, parameter_id="d1", parent_id="B")))
    assert res == {"parameter_id": "D1", "level": 2}
    ins = db.wrote("INSERT INTO personalia.performanceparameter")[0][1]
    assert ins[0] == "D1" and ins[3] == "B" and ins[5] == 2
    root = run(psvc.create_parameter(pbody(ParameterCreate, parameter_id="r1")))
    assert root["level"] == 0


def test_parent_must_be_active_non_detail(monkeypatch):
    make(monkeypatch, param_handler(), psvc)
    for parent in ("LEAF", "OFF", "NOPE"):
        with pytest.raises(HrError) as e:
            run(psvc.create_parameter(pbody(ParameterCreate, parameter_id="z", parent_id=parent)))
        assert e.value.status == 422


def test_create_duplicate_409(monkeypatch):
    make(monkeypatch, param_handler(), psvc)
    with pytest.raises(HrError) as e:
        run(psvc.create_parameter(pbody(ParameterCreate, parameter_id="a")))
    assert e.value.status == 409


def test_update_relevels_descendants(monkeypatch):
    db = make(monkeypatch, param_handler(), psvc)
    run(psvc.update_parameter("B", pbody(parent_id=None)))  # B jadi root → C & LEAF level 1
    levels = {w[1][1]: w[1][0] for w in db.wrote("UPDATE personalia.performanceparameter SET level")}
    assert levels == {"C": 1, "LEAF": 1}


def test_delete_guard_referential_409(monkeypatch):
    for key in ("WHERE parentid", "performanceworkunitparameter", "performanceitem"):
        db = make(monkeypatch, param_handler(counts={key: 2}), psvc)
        with pytest.raises(HrError) as e:
            run(psvc.delete_parameter("B"))
        assert e.value.status == 409 and e.value.code == "IN_USE"
        assert not db.wrote("DELETE")


def test_delete_ok_and_404(monkeypatch):
    db = make(monkeypatch, param_handler(), psvc)
    assert run(psvc.delete_parameter("C")) == {"parameter_id": "C"}
    assert db.wrote("DELETE FROM personalia.performanceparameter")
    with pytest.raises(HrError) as e:
        run(psvc.delete_parameter("NOPE"))
    assert e.value.status == 404


def test_status_toggle(monkeypatch):
    db = make(monkeypatch, param_handler(), psvc)
    assert run(psvc.set_status("a", ParameterStatus(is_active="F", updated_by="U"))) == {
        "parameter_id": "A", "is_active": "F"}
    assert db.wrote("UPDATE personalia.performanceparameter SET isactive")[0][1] == ("F", "A")
    with pytest.raises(Exception):
        ParameterStatus(is_active="X", updated_by="U")


def test_parameter_id_validation(monkeypatch):
    make(monkeypatch, param_handler(), psvc)
    for bad in ("a b", "x" * 21, "a;drop"):
        with pytest.raises(HrError):
            run(psvc.delete_parameter(bad))


# ── bobot unit kerja ──────────────────────────────────────────────────────────

def weight_handler(*, unit_status="A", param=None, dup=False, group=(("P1", 60),), exists=True):
    param = param or {"parent_id": "ROOT", "is_active": "T", "is_detail_level": "F"}

    def handler(sql, args):
        if "FROM personalia.workunit" in sql:
            return {"status": unit_status} if unit_status else None
        if "FROM personalia.performanceparameter WHERE parameterid" in sql:
            return param
        if "WHERE workunitid = $1 AND parameterid = $2" in sql and "SELECT 1" in sql:
            return {"x": 1} if (dup or exists) else None
        if "FOR UPDATE OF w" in sql and "IS NOT DISTINCT" in sql:
            return [{"parameter_id": p, "weight": w} for p, w in group]
        if "FOR UPDATE OF w" in sql:
            return {"parent_id": "ROOT"} if exists else None
        return None

    return handler


def wbody(weight, pid="P2"):
    return UnitWeightCreate(work_unit_id="wu1", parameter_id=pid, weight_percentage=weight, updated_by="U")


def test_weight_over_100_rejected(monkeypatch):
    db = make(monkeypatch, weight_handler(dup=False, exists=False), wsvc)
    with pytest.raises(HrError) as e:
        run(wsvc.create_unit_weight(wbody(41)))
    assert e.value.status == 422 and "100" in e.value.message
    assert not db.wrote("INSERT")
    assert run(wsvc.create_unit_weight(wbody(40)))["weight_percentage"] == 40
    assert db.wrote("INSERT INTO personalia.performanceworkunitparameter")[0][1] == ("WU1", "P2", 40)


def test_weight_schema_bounds():
    for w in (0, 101, -5):
        with pytest.raises(Exception):
            wbody(w)


def test_weight_requires_active_unit_and_valid_param(monkeypatch):
    make(monkeypatch, weight_handler(unit_status="N", exists=False), wsvc)
    with pytest.raises(HrError) as e:
        run(wsvc.create_unit_weight(wbody(10)))
    assert e.value.status == 409
    make(monkeypatch, weight_handler(unit_status=None, exists=False), wsvc)
    with pytest.raises(HrError) as e:
        run(wsvc.create_unit_weight(wbody(10)))
    assert e.value.status == 404
    bad = {"parent_id": "ROOT", "is_active": "T", "is_detail_level": "T"}
    make(monkeypatch, weight_handler(param=bad, exists=False), wsvc)
    with pytest.raises(HrError) as e:
        run(wsvc.create_unit_weight(wbody(10)))
    assert e.value.status == 422


def test_weight_duplicate_409(monkeypatch):
    make(monkeypatch, weight_handler(dup=True), wsvc)
    with pytest.raises(HrError) as e:
        run(wsvc.create_unit_weight(wbody(10)))
    assert e.value.status == 409


def test_weight_update_excludes_self(monkeypatch):
    db = make(monkeypatch, weight_handler(group=(("P1", 60), ("P2", 40))), wsvc)
    run(wsvc.update_unit_weight("wu1", "p2", UnitWeightUpdate(weight_percentage=40, updated_by="U")))
    assert db.wrote("UPDATE personalia.performanceworkunitparameter")
    with pytest.raises(HrError):
        run(wsvc.update_unit_weight("wu1", "p2", UnitWeightUpdate(weight_percentage=41, updated_by="U")))


def test_weight_delete_404(monkeypatch):
    make(monkeypatch, weight_handler(exists=False), wsvc)
    with pytest.raises(HrError) as e:
        run(wsvc.delete_unit_weight("wu1", "p9"))
    assert e.value.status == 404


def test_transactions_take_advisory_lock(monkeypatch):
    # pg_advisory dipanggil lewat conn.execute dan tidak dicatat sbg write oleh fake; pastikan kode memanggilnya.
    import inspect
    assert "pg_advisory_xact_lock" in inspect.getsource(wsvc.create_unit_weight)
    assert "FOR UPDATE OF w" in inspect.getsource(wsvc._used_in_group)
