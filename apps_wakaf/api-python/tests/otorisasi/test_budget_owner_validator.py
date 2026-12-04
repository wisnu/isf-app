"""Validator + hold guard `budget_owner` (fake conn, tanpa DB)."""
from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException

from app.modules.finance.master.parameter import service
from tests.fake_db import install_fake_pool


@pytest.fixture
def db(monkeypatch):
    return install_fake_pool(monkeypatch)


def _row(owner_id=5, code="OWN01", name="Nama", level=2, is_detail="T", status="A"):
    return {"ownerid": owner_id, "ownercode": code, "ownername": name, "level": level,
            "is_detail": is_detail, "status": status}


def make_handler(*, dup=None, owner=None, has_child=False, has_budget=False):
    def handler(kind, sql, args):
        if "UPPER(ownercode)" in sql:
            return dup
        if "transaction.budget WHERE" in sql:
            return {"x": has_budget}
        if "parentownerid = $1" in sql:
            return {"x": has_child}
        if "FROM transaction.budgetowner WHERE ownerid" in sql:
            return owner(args[0]) if callable(owner) else owner
        return None
    return handler


def validate(payload, branch="001"):
    return asyncio.run(service.validate_payload(payload, branch))


def code_of(exc_info):
    return exc_info.value.status_code


# ── action & allowlist ───────────────────────────────────────────────────────

@pytest.mark.parametrize("action", ["update", "remove", "", None, 5])
def test_unknown_action_422(db, action):
    with pytest.raises(HTTPException) as e:
        validate({"action": action, "owner_id": 1})
    assert code_of(e) == 422


def test_missing_action_422(db):
    with pytest.raises(HTTPException) as e:
        validate({"owner_code": "A", "owner_name": "A"})
    assert code_of(e) == 422


def test_create_drops_foreign_keys_and_derives_server_fields(db):
    db.handler = make_handler(owner=_row(owner_id=3, code="P", name="Induk", level=1, is_detail="F"))
    out = validate({
        "action": "create", "owner_code": " NEW1 ", "owner_name": " Baru ", "is_detail": "T",
        "parent_owner_id": 3, "status": "A",
        "level": 99, "userpengubah": "HACKER", "submitted_by": "X", "before": {"x": 1},
        "parent_owner_code": "SPOOF",
    })
    assert set(out) == {"action", "owner_code", "owner_name", "is_detail", "status",
                        "parent_owner_id", "level", "parent_owner_code", "parent_owner_name"}
    assert out["owner_code"] == "NEW1" and out["owner_name"] == "Baru"
    assert out["level"] == 2
    assert out["parent_owner_code"] == "P" and out["parent_owner_name"] == "Induk"


def test_edit_drops_foreign_keys_and_snapshots_before(db):
    db.handler = make_handler(owner=_row(code="OWN01", name="Lama", status="A"))
    out = validate({"action": "edit", "owner_id": 5, "owner_name": "Baru", "status": "N",
                    "owner_code": "GANTI", "is_detail": "F", "parent_owner_id": 1})
    assert out == {"action": "edit", "owner_id": 5, "owner_name": "Baru", "status": "N",
                   "before": {"owner_code": "OWN01", "owner_name": "Lama", "status": "A"}}


def test_delete_snapshot_before(db):
    db.handler = make_handler(owner=_row(code="OWN01", name="Lama", level=2, is_detail="T", status="A"))
    out = validate({"action": "delete", "owner_id": 5, "owner_name": "x"})
    assert out == {"action": "delete", "owner_id": 5,
                   "before": {"owner_code": "OWN01", "owner_name": "Lama", "is_detail": "T",
                              "level": 2, "status": "A"}}


# ── panjang & format ─────────────────────────────────────────────────────────

def test_owner_code_over_10_chars_422(db):
    db.handler = make_handler(owner=_row(level=1, is_detail="F"))
    with pytest.raises(HTTPException) as e:
        validate({"action": "create", "owner_code": "X" * 11, "owner_name": "N", "is_detail": "F"})
    assert code_of(e) == 422


def test_owner_code_exactly_10_ok(db):
    db.handler = make_handler()
    out = validate({"action": "create", "owner_code": "X" * 10, "owner_name": "N", "is_detail": "F"})
    assert out["level"] == 1 and out["parent_owner_id"] is None


def test_owner_name_over_100_chars_422(db):
    db.handler = make_handler()
    with pytest.raises(HTTPException) as e:
        validate({"action": "create", "owner_code": "A", "owner_name": "N" * 101, "is_detail": "F"})
    assert code_of(e) == 422


@pytest.mark.parametrize("bad", [
    {"owner_code": "  ", "owner_name": "N"},
    {"owner_code": "A", "owner_name": ""},
    {"owner_code": 5, "owner_name": "N"},
    {"owner_code": "A", "owner_name": "N", "status": "X"},
    {"owner_code": "A", "owner_name": "N", "is_detail": "Y"},
])
def test_create_field_errors_422(db, bad):
    db.handler = make_handler()
    with pytest.raises(HTTPException) as e:
        validate({"action": "create", "is_detail": "F", **bad})
    assert code_of(e) == 422


def test_detail_without_parent_422(db):
    db.handler = make_handler()
    with pytest.raises(HTTPException) as e:
        validate({"action": "create", "owner_code": "A", "owner_name": "N", "is_detail": "T"})
    assert code_of(e) == 422


# ── aturan domain ────────────────────────────────────────────────────────────

def test_duplicate_code_409(db):
    db.handler = make_handler(dup={"ownerid": 1})
    with pytest.raises(HTTPException) as e:
        validate({"action": "create", "owner_code": "dup", "owner_name": "N", "is_detail": "F"})
    assert code_of(e) == 409


def test_parent_not_found_422(db):
    db.handler = make_handler(owner=None)
    with pytest.raises(HTTPException) as e:
        validate({"action": "create", "owner_code": "A", "owner_name": "N", "is_detail": "T",
                  "parent_owner_id": 99})
    assert code_of(e) == 422


def test_parent_must_be_group_422(db):
    db.handler = make_handler(owner=_row(is_detail="T"))
    with pytest.raises(HTTPException) as e:
        validate({"action": "create", "owner_code": "A", "owner_name": "N", "is_detail": "T",
                  "parent_owner_id": 5})
    assert code_of(e) == 422


@pytest.mark.parametrize("action,extra", [("edit", {"owner_name": "N"}), ("delete", {})])
def test_owner_not_found_404(db, action, extra):
    db.handler = make_handler(owner=None)
    with pytest.raises(HTTPException) as e:
        validate({"action": action, "owner_id": 99, **extra})
    assert code_of(e) == 404


def test_owner_id_invalid_422(db):
    db.handler = make_handler(owner=_row())
    for bad in (None, "abc", -1, 0, True, 1.5):
        with pytest.raises(HTTPException) as e:
            validate({"action": "delete", "owner_id": bad})
        assert code_of(e) == 422


def test_delete_with_children_409(db):
    db.handler = make_handler(owner=_row(), has_child=True)
    with pytest.raises(HTTPException) as e:
        validate({"action": "delete", "owner_id": 5})
    assert code_of(e) == 409


def test_delete_with_budget_409(db):
    db.handler = make_handler(owner=_row(), has_budget=True)
    with pytest.raises(HTTPException) as e:
        validate({"action": "delete", "owner_id": 5})
    assert code_of(e) == 409
    assert any("transaction.budget WHERE ownerid" in s for s in db.sqls())


def test_validator_is_idempotent_on_its_own_output(db):
    db.handler = make_handler(owner=_row(code="OWN01", name="Lama"))
    first = validate({"action": "edit", "owner_id": 5, "owner_name": "B", "status": "A"})
    second = validate(first)
    assert first == second


# ── hold guard ───────────────────────────────────────────────────────────────

def run_guard(payload, exclude=None):
    async def go():
        async with service.hold_guard(payload, "001", exclude):
            return "entered"
    return asyncio.run(go())


def test_hold_guard_free_takes_advisory_lock_and_enters(db):
    db.handler = lambda k, s, a: {"x": False} if k == "fetchrow" else None
    assert run_guard({"action": "edit", "owner_id": 5}) == "entered"
    lock_sql, lock_args = db.log[0]
    assert "pg_advisory_xact_lock(hashtext($1))" in lock_sql
    assert lock_args == ("otorisasi:budget_owner:5",)
    q_sql, q_args = db.log[1]
    assert "payload->>'owner_id' = $1" in q_sql and "PENDING" in q_sql and "PROCESSING" in q_sql
    assert q_args == ("5", -1)
    assert db.conns[0].outcome == "commit"


def test_hold_guard_conflict_409(db):
    db.handler = lambda k, s, a: {"x": True} if k == "fetchrow" else None
    with pytest.raises(HTTPException) as e:
        run_guard({"action": "delete", "owner_id": 5}, exclude=12)
    assert e.value.status_code == 409
    assert "menunggu otorisasi" in e.value.detail
    assert db.log[1][1] == ("5", 12)
    assert db.conns[0].outcome == "rollback"


def test_hold_guard_create_keyed_by_upper_code(db):
    db.handler = lambda k, s, a: {"x": False} if k == "fetchrow" else None
    run_guard({"action": "create", "owner_code": " ab1 "})
    assert db.log[0][1] == ("otorisasi:budget_owner:AB1",)
    assert "upper(payload->>'owner_code') = $1" in db.log[1][0]
    assert db.log[1][1] == ("AB1", -1)


def test_hold_guard_without_key_422(db):
    with pytest.raises(HTTPException) as e:
        run_guard({"action": "edit"})
    assert e.value.status_code == 422
