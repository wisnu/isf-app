"""Otorisasi `hr_employee`: kanonikalisasi, guard (hold/validasi), dispatcher create/edit, registrasi core."""

from __future__ import annotations

import copy

import pytest
from fastapi import HTTPException

from app.modules.finance.monitoring.authorization import service as core
from app.modules.hr.employees import authorization as auth
from tests.hr._fakes import FakeDB

BRANCH = "001"


def create_payload(**over) -> dict:
    p = {
        "action": "create", "employee_id": "nip-100", "full_name": "  Budi Santoso ", "initial_name": "bsa",
        "gender": "l", "employment_status": "k", "entry_date": "2026-01-05", "work_unit_id": "it",
        "position_id": "staff", "mobile_personal": "0812", "basic_salary": "5000000", "rank": 3,
        "rank_effective_date": "2026-01-05", "attendance_id": "att1", "supervisor_id": "boss1",
        "identity_number": "3171000000000001", "account_no": "123456",
        "families": [{"id": 999, "relationship": 2, "family_name": "Ani", "birth_date": "2020-02-02"}],
        "formal_educations": [{"edu_year": "2010", "institution": "SMA 1", "education_level": 3}],
        "nonformal_educations": [{"name": "Kursus", "edu_year": "2012"}],
        "work_experiences": [{"year": "2015", "institution": "PT A", "position": "Dev"}],
        "organization_experiences": [{"year": "2016", "institution": "Org B"}],
        "training_seminars": [{"year": "2018", "topic": "Excel", "institution": "LP", "status": "Lulus"}],
        # kolom klien/meta yang HARUS dibuang:
        "before": {"x": 1}, "summary": {"y": 2}, "rows": [1], "total_amount": 9, "branch_code": "999",
        "photos": {"profile": "../../etc/passwd"}, "photo1": "x.jpg", "is_valid": True,
    }
    p.update(over)
    return p


def db_ok(**flags):
    """Handler: DB 'sehat' untuk validasi create/edit; flags menyalakan kondisi gagal."""

    def handler(sql, args):
        if "otorisasi.submission" in sql:
            return {"id": 7} if flags.get("hold") else None
        if "upper(employeeid) = $1" in sql and "FROM personalia.employee WHERE" in sql:
            return {"x": 1} if flags.get("dup_nip") else None
        if "workunitposition wup" in sql:
            return None if flags.get("bad_wup") else {"x": 1}
        if "FOR UPDATE OF e" in sql:
            if flags.get("cross_branch"):
                return None
            return {"employee_id": "NIP-100", "individu_id": 55, "is_active": flags.get("is_active", "T")}
        if "upper(attendanceid)" in sql:
            return {"x": 1} if flags.get("dup_att") else None
        if "JOIN personalia.individu si" in sql:
            return None if flags.get("bad_sup") else {"employee_id": "BOSS1"}
        if "FROM personalia.family WHERE individuid" in sql:
            return [{"id": 10}, {"id": 11}]
        if "FROM personalia.education WHERE individuid" in sql:
            return [{"id": 20}, {"id": 21}]
        return []

    return handler


def edit_payload(**over) -> dict:
    p = {"action": "edit", "employee_id": "NIP-100", "full_name": "Budi S", "mobile_personal": "0899"}
    p.update(over)
    return p


# ── canonicalize ──────────────────────────────────────────────────────────────

def test_canonicalize_create_strips_meta_and_normalizes():
    c = auth.canonicalize(create_payload(), BRANCH)
    for k in ("before", "summary", "rows", "total_amount", "branch_code", "photos", "photo1", "is_valid"):
        assert k not in c
    assert c["employee_id"] == "NIP-100" and c["full_name"] == "Budi Santoso"
    assert c["employment_status"] == "K" and c["gender"] == "L" and c["basic_salary"] == 5000000.0
    assert c["attendance_id"] == "ATT1" and c["work_unit_id"] == "IT"
    assert "id" not in c["families"][0]  # create: id klien dibuang
    assert c["entry_date"] == "2026-01-05"


@pytest.mark.parametrize("over,needle", [
    ({"employment_status": "X"}, "employment_status"),
    ({"gender": "Z"}, "gender"),
    ({"identity_type": "Q"}, "identity_type"),
    ({"basic_salary": -1}, "basic_salary"),
    ({"basic_salary": "abc"}, "basic_salary"),
    ({"basic_salary": float("nan")}, "basic_salary"),
    ({"entry_date": "not-a-date"}, "entry_date"),
    ({"employee_id": "bad id!"}, "employee_id"),
    ({"initial_name": "ABCD"}, "initial_name"),
    ({"supervisor_id": "nip-100"}, "Atasan"),
    ({"families": [{"relationship": 9, "family_name": "x"}]}, "families"),
    ({"formal_educations": [{"education_level": 99}]}, "formal_educations"),
    ({"work_experiences": [{"year": "20x5", "institution": "A"}]}, "work_experiences"),
    ({"families": [{"relationship": 2, "family_name": "x"}] * 21}, "maksimal"),
    ({"personal_email": "bukan-email"}, "personal_email"),
    ({"full_name": "Bud\x00i"}, "full_name"),
])
def test_canonicalize_rejects_invalid(over, needle):
    with pytest.raises(ValueError) as ei:
        auth.canonicalize(create_payload(**over), BRANCH)
    assert needle in str(ei.value)


def test_canonicalize_error_does_not_echo_input_values():
    with pytest.raises(ValueError) as ei:
        auth.canonicalize(create_payload(identity_type="RAHASIA-KTP-999", account_no="x" * 40), BRANCH)
    assert "RAHASIA-KTP-999" not in str(ei.value)


def test_canonicalize_create_requires_fields_and_salary():
    p = create_payload()
    del p["basic_salary"]
    with pytest.raises(ValueError, match="basic_salary"):
        auth.canonicalize(p, BRANCH)
    p = create_payload()
    del p["mobile_personal"]
    with pytest.raises(ValueError, match="mobile_personal"):
        auth.canonicalize(p, BRANCH)


def test_canonicalize_branch_required():
    with pytest.raises(ValueError):
        auth.canonicalize(create_payload(), " ")
    with pytest.raises(ValueError):
        auth.canonicalize(create_payload(), "TOOLONG")


def test_canonicalize_edit_drops_locked_fields_and_is_sparse():
    c = auth.canonicalize(edit_payload(rank=9, work_unit_id="X", position_id="Y", rank_effective_date="2026-01-01",
                                       placement_date="2026-01-01"), BRANCH)
    for k in ("rank", "work_unit_id", "position_id", "rank_effective_date", "placement_date"):
        assert k not in c
    assert c["full_name"] == "Budi S" and "basic_salary" not in c and "families" not in c


def test_canonicalize_edit_null_required_rejected_optional_cleared():
    with pytest.raises(ValueError, match="full_name"):
        auth.canonicalize(edit_payload(full_name=""), BRANCH)
    c = auth.canonicalize(edit_payload(personal_email="", supervisor_id=None), BRANCH)
    assert c["personal_email"] is None and c["supervisor_id"] is None


def test_canonicalize_edit_duplicate_child_ids_rejected_and_idempotent():
    with pytest.raises(ValueError, match="ganda"):
        auth.canonicalize(edit_payload(families=[
            {"id": 10, "relationship": 2, "family_name": "a"}, {"id": 10, "relationship": 2, "family_name": "b"}]), BRANCH)
    c = auth.canonicalize(edit_payload(families=[{"id": 10, "relationship": 2, "family_name": "a"}]), BRANCH)
    assert auth.canonicalize(copy.deepcopy(c), BRANCH) == c


# ── guard ─────────────────────────────────────────────────────────────────────

async def _run_guard(payload, branch=BRANCH, exclude=None):
    async with auth.employee_submit_guard(payload, branch, exclude):
        return payload


@pytest.mark.asyncio
async def test_guard_create_persists_canonical_payload(monkeypatch):
    FakeDB(db_ok()).install(monkeypatch, auth)
    payload = create_payload()
    await _run_guard(payload)
    assert "before" not in payload and "summary" not in payload and "photos" not in payload
    assert payload["employee_id"] == "NIP-100" and payload["basic_salary"] == 5000000.0
    assert payload["supervisor_id"] == "BOSS1"


@pytest.mark.asyncio
async def test_guard_validation_error_is_422_with_code(monkeypatch):
    FakeDB(db_ok()).install(monkeypatch, auth)
    with pytest.raises(HTTPException) as ei:
        await _run_guard(create_payload(basic_salary=-5))
    assert ei.value.status_code == 422 and ei.value.code == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_guard_hold_pending_409(monkeypatch):
    FakeDB(db_ok(hold=True)).install(monkeypatch, auth)
    with pytest.raises(HTTPException) as ei:
        await _run_guard(edit_payload())
    assert ei.value.status_code == 409 and ei.value.code == "PENDING_SUBMISSION"


@pytest.mark.asyncio
async def test_guard_hold_excludes_own_submission(monkeypatch):
    db = FakeDB(db_ok())
    db.install(monkeypatch, auth)
    await _run_guard(edit_payload(), exclude=42)
    sql, args = next(r for r in db.reads if "otorisasi.submission" in r[0])
    assert "s.id <> $4" in sql and args[-1] == 42 and args[1] == ["PENDING", "PROCESSING"]


@pytest.mark.asyncio
@pytest.mark.parametrize("flag,status,code", [
    ("dup_nip", 409, "DUPLICATE"), ("bad_wup", 422, "VALIDATION_ERROR"),
    ("dup_att", 409, "DUPLICATE"), ("bad_sup", 422, "VALIDATION_ERROR"),
])
async def test_guard_create_db_conflicts(monkeypatch, flag, status, code):
    FakeDB(db_ok(**{flag: True})).install(monkeypatch, auth)
    with pytest.raises(HTTPException) as ei:
        await _run_guard(create_payload())
    assert (ei.value.status_code, ei.value.code) == (status, code)


@pytest.mark.asyncio
async def test_guard_edit_inactive_409_and_cross_branch_404(monkeypatch):
    FakeDB(db_ok(is_active="F")).install(monkeypatch, auth)
    with pytest.raises(HTTPException) as ei:
        await _run_guard(edit_payload())
    assert ei.value.status_code == 409 and ei.value.code == "EMPLOYEE_INACTIVE"
    db = FakeDB(db_ok(cross_branch=True))
    db.install(monkeypatch, auth)
    with pytest.raises(HTTPException) as ei:
        await _run_guard(edit_payload())
    assert ei.value.status_code == 404
    sql, args = next(r for r in db.reads if "FOR UPDATE OF e" in r[0])
    assert "i.branchcode = $2" in sql and args == ("NIP-100", "001")


@pytest.mark.asyncio
async def test_guard_edit_rejects_child_id_of_other_person_idor(monkeypatch):
    FakeDB(db_ok()).install(monkeypatch, auth)
    with pytest.raises(HTTPException) as ei:
        await _run_guard(edit_payload(families=[{"id": 777, "relationship": 2, "family_name": "x"}]))
    assert ei.value.status_code == 422
    payload = edit_payload(families=[{"id": 10, "relationship": 2, "family_name": "x"}])
    await _run_guard(payload)
    assert payload["families"][0]["id"] == 10


@pytest.mark.asyncio
async def test_guard_edit_strips_client_columns_and_locked(monkeypatch):
    FakeDB(db_ok()).install(monkeypatch, auth)
    payload = edit_payload(before={"a": 1}, summary="x", rank=4, work_unit_id="ZZ", branch_code="999", photos={"profile": "a"})
    await _run_guard(payload)
    assert set(payload) == {"action", "employee_id", "full_name", "mobile_personal"}


# ── dispatcher ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_dispatch_create_insert_order_and_values(monkeypatch):
    db = FakeDB(db_ok())
    db.install(monkeypatch, auth)
    canon = auth.canonicalize(create_payload(), BRANCH)
    individu_id = await auth.dispatch_employee(payload=canon, user_id="MAKER", branch_code=BRANCH)
    assert individu_id == 101
    order = [w[0].split("(")[0].strip() for w in db.writes]
    assert order[:5] == [
        "INSERT INTO personalia.individu", "INSERT INTO personalia.employee",
        "INSERT INTO personalia.careerhistory", "INSERT INTO personalia.rankhistory",
        "UPDATE personalia.employee SET careerhistoryid = $1, rankhistoryid = $2 WHERE employeeid = $3",
    ]
    assert db.ids[:3] == ["individu", "careerhistory", "rankhistory"]
    ind_sql, ind_args = db.writes[0]
    assert ind_args[0] == 101 and ind_args[1] == "001" and ind_args[2] == "A"  # branch dari submission, status A
    emp_args = db.writes[1][1]
    assert emp_args[0] == "NIP-100" and emp_args[1] == 101 and emp_args[5] == "T"  # isactive T
    upd = db.writes[4][1]
    assert upd == (db.writes[2][1][0], db.writes[3][1][0], "NIP-100")
    tables = " ".join(w[0] for w in db.writes[5:])
    for t in ("personalia.family", "personalia.education", "personalia.formaleducation",
              "personalia.nonformaleducation", "personalia.workexperience",
              "personalia.organizationexperience", "personalia.training ", "personalia.trainingseminar"):
        assert t in tables, t
    assert "'S')" in " ".join(w[0] for w in db.writes if w[0].startswith("INSERT INTO personalia.training "))
    edu = [w for w in db.writes if w[0].startswith("INSERT INTO personalia.education")]
    assert [w[1][-1] for w in edu] == ["F", "N"]
    # semua ID child lewat ids.next_id, bukan id klien (999)
    fam = next(w for w in db.writes if w[0].startswith("INSERT INTO personalia.family"))
    assert fam[1][0] != 999 and "family" in db.ids


@pytest.mark.asyncio
async def test_dispatch_create_revalidates_and_recomputes(monkeypatch):
    FakeDB(db_ok(dup_nip=True)).install(monkeypatch, auth)
    canon = auth.canonicalize(create_payload(), BRANCH)
    with pytest.raises(ValueError, match="NIP sudah"):
        await auth.dispatch_employee(payload=canon, user_id="M", branch_code=BRANCH)
    # payload yang dimanipulasi setelah guard (gaji negatif) ditolak ulang
    FakeDB(db_ok()).install(monkeypatch, auth)
    canon["basic_salary"] = -1
    with pytest.raises(ValueError):
        await auth.dispatch_employee(payload=canon, user_id="M", branch_code=BRANCH)


@pytest.mark.asyncio
async def test_dispatch_create_without_rank_skips_rank_history(monkeypatch):
    db = FakeDB(db_ok())
    db.install(monkeypatch, auth)
    p = create_payload()
    del p["rank"]
    await auth.dispatch_employee(payload=auth.canonicalize(p, BRANCH), user_id="M", branch_code=BRANCH)
    assert not db.wrote("INSERT INTO personalia.rankhistory")
    assert "rankhistory" not in db.ids


@pytest.mark.asyncio
async def test_dispatch_edit_updates_only_sent_keys_and_deletes_missing_children_scoped(monkeypatch):
    db = FakeDB(db_ok())
    db.install(monkeypatch, auth)
    canon = auth.canonicalize(edit_payload(
        basic_salary=7000000, rank=9, work_unit_id="ZZ",
        families=[{"id": 10, "relationship": 2, "family_name": "Keep"},
                  {"relationship": 3, "family_name": "Baru"}],
        formal_educations=[],
    ), BRANCH)
    rid = await auth.dispatch_employee(payload=canon, user_id="M", branch_code=BRANCH)
    assert rid == 55
    ind = db.wrote("UPDATE personalia.individu")[0]
    assert "individuname = $1" in ind[0] and "mobilenumberpersonal = $2" in ind[0] and ind[1][-1] == 55
    emp = db.wrote("UPDATE personalia.employee")[0]
    assert "basicsalary = $1" in emp[0] and "rank" not in emp[0] and "workunitid" not in emp[0]
    assert emp[1] == (7000000.0, "NIP-100")
    # keluarga: update id 10 (scoped individuid), insert baru, hapus id 11 (tak ada di payload) scoped
    fam_upd = db.wrote("UPDATE personalia.family")[0]
    assert "individuid = $9" in fam_upd[0] and fam_upd[1][-2:] == (10, 55)
    assert db.wrote("INSERT INTO personalia.family")
    fam_del = db.wrote("DELETE FROM personalia.family")[0]
    assert fam_del[1] == ([11], 55) and "individuid = $2" in fam_del[0]
    # pendidikan formal [] → semua baris milik individu dihapus, scoped (child dulu lalu induk)
    dels = db.wrote("DELETE FROM personalia.formaleducation") + db.wrote("DELETE FROM personalia.education")
    assert len(dels) == 2 and all(d[1][1] == 55 and d[1][2] == "F" for d in dels[:1]) and dels[1][1][1:] == (55, "F")
    assert dels[0][1][0] == [20, 21]
    # array lain tidak dikirim → tak disentuh
    assert not db.wrote("DELETE FROM personalia.workexperience")


@pytest.mark.asyncio
async def test_dispatch_edit_child_id_of_other_person_rejected(monkeypatch):
    FakeDB(db_ok()).install(monkeypatch, auth)
    canon = auth.canonicalize(edit_payload(families=[{"id": 500, "relationship": 2, "family_name": "x"}]), BRANCH)
    with pytest.raises(ValueError):
        await auth.dispatch_employee(payload=canon, user_id="M", branch_code=BRANCH)


@pytest.mark.asyncio
async def test_dispatch_edit_inactive_or_cross_branch_fails(monkeypatch):
    FakeDB(db_ok(is_active="F")).install(monkeypatch, auth)
    with pytest.raises(ValueError, match="non-aktif"):
        await auth.dispatch_employee(payload=edit_payload(), user_id="M", branch_code=BRANCH)
    FakeDB(db_ok(cross_branch=True)).install(monkeypatch, auth)
    with pytest.raises(ValueError, match="tidak ditemukan"):
        await auth.dispatch_employee(payload=edit_payload(), user_id="M", branch_code=BRANCH)


# ── registrasi + maker != checker (core) ──────────────────────────────────────

def test_hr_employee_registered_in_hold_guard_and_no_limit_code():
    assert core._HOLD_GUARD_PROVIDERS["hr_employee"] == "app.modules.hr.employees.authorization:employee_submit_guard"
    assert "hr_employee" in core.HOLD_GUARDED_ENTITIES
    assert "hr_employee" not in core.ENTITY_TRANSACTION_CODE  # tanpa limit bypass


def test_register_defaults_registers_dispatcher(monkeypatch):
    monkeypatch.setattr(core, "_DISPATCHERS", {})
    core._register_defaults()
    assert core._DISPATCHERS["hr_employee"] is auth.dispatch_employee


@pytest.mark.asyncio
async def test_core_start_approve_rejects_maker_equals_checker_for_hr_employee(monkeypatch):
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def tx():
        yield object()

    async def lock(conn, sid):
        return {"id": sid, "entity_type": "hr_employee", "status": "PENDING", "submitted_by": "maker1",
                "dispatched_at": None, "level_current": 1, "level_required": 1, "payload": {}, "branch_code": "001"}

    monkeypatch.setattr(core.repo, "transaction", tx)
    monkeypatch.setattr(core.repo, "lock_submission", lock)
    with pytest.raises(HTTPException) as ei:
        await core.start_approve(1, " MAKER1 ", allow_entity_types=["hr_employee"])
    assert ei.value.status_code == 403
    with pytest.raises(HTTPException) as ei:  # approver tanpa hak atas entity ini
        await core.start_approve(1, "spvga1", allow_entity_types=["ga_asset_mutation"])
    assert ei.value.status_code == 403


@pytest.mark.asyncio
async def test_core_save_and_submit_persists_guarded_payload(monkeypatch):
    """Payload yang dipersist core = payload kanonik hasil guard (bukan payload mentah klien)."""
    # Core fail-closed: entity tanpa dispatcher ditolak → daftarkan dispatcher palsu.
    monkeypatch.setitem(core._DISPATCHERS, "hr_employee", lambda **kw: None)
    FakeDB(db_ok()).install(monkeypatch, auth)
    persisted: dict = {}

    async def get_cfg(et):
        return {"entity_type": et}

    async def create_sub(entity_type, module, branch, payload, user):
        persisted.update(copy.deepcopy(payload))
        return 5

    async def submit(sid, **kw):
        return True

    async def limit(user, code):
        return 0.0

    monkeypatch.setattr(core.repo, "get_entity_config", get_cfg)
    monkeypatch.setattr(core.repo, "create_submission", create_sub)
    monkeypatch.setattr(core.repo, "submit_submission", submit)
    monkeypatch.setattr(core.repo, "get_user_limit", limit)
    res = await core.save_and_submit("hr_employee", "hr.employees", create_payload(), "maker1", BRANCH)
    assert res["status"] == "PENDING" and res["bypassed_auth"] is False
    assert "before" not in persisted and "photos" not in persisted and persisted["basic_salary"] == 5000000.0
