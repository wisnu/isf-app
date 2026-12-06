"""Karyawan & profil: tier PII, scope cabang/IDOR, daftar, aktivasi, ketersediaan, foto, lookup, router."""

from __future__ import annotations

import io
import uuid
from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.uploads import UploadError
from app.modules.hr import access
from app.modules.hr.employees import authorization as emp_auth
from app.modules.hr.employees import router as emp_router
from app.modules.hr.employees import service as svc
from app.modules.hr.employees.schema import ActivateBody, DeactivateBody
from app.modules.hr.errors import HrError, error_response
from app.modules.hr.lookups import router as lk_router
from app.modules.hr.lookups import service as lk_svc
from app.shared.actor import MissingIdentityError
from app.shared.config import settings
from tests.hr._fakes import FakeDB

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 50
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50

PROFILE = {
    "employee_id": "E1", "_individu_id": 55, "full_name": "Budi", "birth_date": "1990-01-01", "birth_place": "X",
    "basic_salary": 5e6, "identity_type": "K", "identity_number": "317", "account_no": "999",
    "personal_phone": "021", "personal_email": "a@b.co", "mobile_personal": "08", "address_street": "Jl",
    "address_kelurahan": "k", "address_kecamatan": "c", "address_city": "d", "address_postal_code": "1",
    "has_signature": True, "has_initial_paraf": True, "has_profile_photo": True, "work_unit_id": "IT",
    "employment_status": "K", "is_active": "T", "branch_code": "001",
}


def emp_handler(*, supervisor_of: dict[str, str] | None = None, mapping: dict[str, str] | None = None,
                known: tuple[str, ...] = ("E1", "E2")):
    supervisor_of = supervisor_of or {}
    mapping = mapping or {}

    def handler(sql, args):
        if "personalia.logincorporate" in sql:
            m = mapping.get(args[0])
            return {"employee_id": m} if m else None
        if "e.supervisorid AS supervisor_id" in sql and "WHERE e.employeeid = $1" in sql and "SELECT e.employeeid AS employee_id, e.supervisorid" in sql:
            if args[0] not in known:
                return None
            if len(args) > 1 and args[1] != "001":  # scope cabang: karyawan ada di cabang 001
                return None
            return {"employee_id": args[0], "supervisor_id": supervisor_of.get(args[0])}
        if "AS _individu_id" in sql:
            return dict(PROFILE, employee_id=args[0])
        if sql.startswith("SELECT COUNT"):
            return {"cnt": 0}
        return []

    return handler


def install(monkeypatch, handler):
    db = FakeDB(handler)
    db.install(monkeypatch, svc, access, emp_auth)
    return db


# ── tier PII ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_full_tier_sees_everything_with_children_and_access_level(monkeypatch):
    install(monkeypatch, emp_handler())
    r = await svc.get_employee("E1", scope_branch=None, pii_tier="full", viewer_user_id="hr")
    assert r["access_level"] == "full" and r["basic_salary"] == 5e6 and r["identity_number"] == "317"
    for k in ("families", "formal_educations", "nonformal_educations", "work_experiences",
              "organization_experiences", "training_seminars", "career_histories", "rank_histories",
              "contract_histories", "active_histories", "trainings", "achievements"):
        assert k in r and r[k] == []
    assert "_individu_id" not in r
    assert not any(k.startswith("photo") for k in r)  # nama berkas foto tak pernah diekspos


@pytest.mark.asyncio
async def test_owner_sees_own_full_profile_staff_via_logincorporate(monkeypatch):
    install(monkeypatch, emp_handler(mapping={"STAFF1": "E1"}))
    r = await svc.get_employee("E1", scope_branch=None, pii_tier="self", viewer_user_id="staff1")
    assert r["access_level"] == "owner" and r["basic_salary"] == 5e6 and r["account_no"] == "999"


@pytest.mark.asyncio
async def test_staff_cannot_open_other_employee_404(monkeypatch):
    install(monkeypatch, emp_handler(mapping={"STAFF1": "E1"}))
    with pytest.raises(HrError) as ei:
        await svc.get_employee("E2", scope_branch=None, pii_tier="self", viewer_user_id="STAFF1")
    assert ei.value.status == 404


@pytest.mark.asyncio
async def test_no_login_mapping_is_fail_closed_404(monkeypatch):
    install(monkeypatch, emp_handler(mapping={}))
    for tier in ("self", "supervisor"):
        with pytest.raises(HrError) as ei:
            await svc.get_employee("E1", scope_branch=None, pii_tier=tier, viewer_user_id="NOBODY")
        assert ei.value.status == 404
    with pytest.raises(HrError):
        await svc.get_employee("E1", scope_branch=None, pii_tier="self", viewer_user_id="")


@pytest.mark.asyncio
async def test_supervisor_sees_subordinate_masked_but_not_others(monkeypatch):
    install(monkeypatch, emp_handler(mapping={"MGR1": "M1"}, supervisor_of={"E1": "M1", "E2": "OTHER"}))
    r = await svc.get_employee("E1", scope_branch=None, pii_tier="supervisor", viewer_user_id="mgr1")
    assert r["access_level"] == "limited"
    for k in ("basic_salary", "identity_number", "account_no", "personal_phone", "personal_email",
              "address_street", "families", "has_signature", "has_initial_paraf", "birth_date",
              "religion", "marital", "dependent", "nonactive_description", "active_histories"):
        assert k not in r, k
    assert r["full_name"] == "Budi" and r["work_unit_id"] == "IT"
    with pytest.raises(HrError) as ei:
        await svc.get_employee("E2", scope_branch=None, pii_tier="supervisor", viewer_user_id="mgr1")
    assert ei.value.status == 404


@pytest.mark.asyncio
async def test_branch_scope_idor_returns_404(monkeypatch):
    db = install(monkeypatch, emp_handler())
    with pytest.raises(HrError) as ei:
        await svc.get_employee("E1", scope_branch="002", pii_tier="full", viewer_user_id="hr")
    assert ei.value.status == 404
    sql, args = next(r for r in db.reads if "i.branchcode = $2" in r[0])
    assert args == ("E1", "002")


@pytest.mark.asyncio
async def test_invalid_employee_id_is_404(monkeypatch):
    install(monkeypatch, emp_handler())
    for bad in ("../x", "a b", "", "x" * 30):
        with pytest.raises(HrError) as ei:
            await svc.get_employee(bad, scope_branch=None, pii_tier="full", viewer_user_id="hr")
        assert ei.value.status == 404


@pytest.mark.asyncio
async def test_orphan_safe_child_queries():
    sql = {k: v[0] for k, v in svc._CHILD_SQL.items()}
    assert "LEFT JOIN personalia.formaleducation" in sql["formal_educations"]
    assert "educationtype = 'F'" in sql["formal_educations"] and "educationtype = 'N'" in sql["nonformal_educations"]
    assert "LEFT JOIN personalia.training t" in sql["trainings"] and "t.trainingtype = 'E'" in sql["trainings"]
    assert "trainingtype = 'S'" in sql["training_seminars"]
    for q, _ in svc._CHILD_SQL.values():
        assert "::" not in q and "SELECT *" not in q


# ── daftar ───────────────────────────────────────────────────────────────────

async def _list(monkeypatch, **kw):
    db = install(monkeypatch, emp_handler(mapping={"MGR1": "M1"}))
    args = dict(search=None, work_unit_id=None, position_id=None, employment_status=None, is_active=None,
                branch=None, page=2, page_size=10, sort="full_name", order="asc", scope_branch=None,
                pii_tier="full", viewer_user_id="hr")
    args.update(kw)
    res = await svc.list_employees(**args)
    return db, res


@pytest.mark.asyncio
async def test_list_has_no_pii_columns_and_pagination(monkeypatch):
    db, res = await _list(monkeypatch)
    sql = next(r[0] for r in db.reads if "ORDER BY" in r[0])
    for col in ("identitynumber", "accountno", "basicsalary", "phonenumber", "address"):
        assert col not in sql.lower()
    assert res["pagination"] == {"page": 2, "page_size": 10, "total": 0, "total_pages": 0}
    assert "ESCAPE" not in sql


@pytest.mark.asyncio
async def test_list_scope_branch_filters_and_search_is_escaped_and_parameterized(monkeypatch):
    db, _ = await _list(monkeypatch, scope_branch="001", search="50%_x';--", branch="001")
    sql, args = next(r for r in db.reads if "ORDER BY" in r[0])
    assert "i.branchcode = $" in sql and "001" in args
    assert "50\\%\\_x';--" in args[0] and "DROP" not in sql and "';--" not in sql
    assert "ESCAPE" in sql


@pytest.mark.asyncio
async def test_list_order_by_whitelist(monkeypatch):
    db, _ = await _list(monkeypatch, sort="1; DROP TABLE personalia.employee", order="desc")
    sql = next(r[0] for r in db.reads if "ORDER BY" in r[0])
    assert "ORDER BY i.individuname DESC, e.employeeid ASC" in sql and "DROP" not in sql
    db, _ = await _list(monkeypatch, sort="entry_date")
    assert "ORDER BY e.employeeid".replace("e.employeeid", "e.employeeentrydate") in next(r[0] for r in db.reads if "ORDER BY" in r[0])


@pytest.mark.asyncio
async def test_list_non_full_tier_applies_visibility_and_fail_closed(monkeypatch):
    db, _ = await _list(monkeypatch, pii_tier="supervisor", viewer_user_id="mgr1")
    sql, args = next(r for r in db.reads if "ORDER BY" in r[0])
    assert "e.employeeid = $1 OR e.supervisorid = $1" in sql.replace("$2", "$1").replace("$3", "$1") or "e.supervisorid" in sql
    assert "M1" in args
    db, _ = await _list(monkeypatch, pii_tier="self", viewer_user_id="ghost")
    assert "AND FALSE" in next(r[0] for r in db.reads if "ORDER BY" in r[0])


@pytest.mark.asyncio
async def test_list_invalid_filters_422(monkeypatch):
    with pytest.raises(HrError) as ei:
        await _list(monkeypatch, employment_status="Z")
    assert ei.value.status == 422


# ── cek ketersediaan ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_check_availability(monkeypatch):
    install(monkeypatch, lambda sql, a: {"x": 1} if a[0] == "TAKEN" else None)
    assert await svc.check_availability(employee_id="taken", attendance_id=None, exclude_employee_id=None) == {"available": False}
    assert await svc.check_availability(employee_id="free1", attendance_id=None, exclude_employee_id=None) == {"available": True}
    assert (await svc.check_availability(employee_id=None, attendance_id="free", exclude_employee_id="E1"))["available"]
    for kw in ({"employee_id": None, "attendance_id": None}, {"employee_id": "a", "attendance_id": "b"},
               {"employee_id": "bad id!", "attendance_id": None}):
        with pytest.raises(HrError) as ei:
            await svc.check_availability(exclude_employee_id=None, **kw)
        assert ei.value.status == 422


# ── aktivasi ─────────────────────────────────────────────────────────────────

def lock_handler(*, is_active="T", pending=False, external=None, found=True):
    def h(sql, args):
        if "FOR UPDATE OF e" in sql:
            return {"employee_id": "E1", "individu_id": 55, "is_active": is_active} if found else None
        if "otorisasi.submission" in sql:
            return {"id": 1} if pending else None
        if "regionrepresentation" in sql:
            return {"x": 1} if external == "region" else None
        if "externalcontact" in sql:
            return {"x": 1} if external == "contact" else None
        if "fund.marketer" in sql:
            return {"x": 1} if external == "am" else None
        return None
    return h


def deact(desc="Resign"):
    return DeactivateBody(updated_by="hr1", effective_date=date(2026, 3, 1), description=desc)


@pytest.mark.asyncio
async def test_deactivate_ok_sets_individu_n_and_history(monkeypatch):
    db = install(monkeypatch, lock_handler())
    r = await svc.deactivate("E1", deact(), scope_branch="001")
    assert r == {"employee_id": "E1", "is_active": "F", "individu_deactivated": True}
    assert db.wrote("UPDATE personalia.employee SET isactive = 'F'")
    assert db.wrote("UPDATE personalia.individu SET individustatus = 'N'")
    h = db.wrote("INSERT INTO personalia.employeeactivehistory")[0]
    assert h[1][2] == "F" and h[1][3] == "Resign" and db.ids == ["employeeactivehistory"]
    lock_sql, lock_args = next(x for x in db.reads if "FOR UPDATE OF e" in x[0])
    assert "i.branchcode = $2" in lock_sql and lock_args == ("E1", "001")


@pytest.mark.asyncio
@pytest.mark.parametrize("ext", ["region", "contact", "am"])
async def test_deactivate_keeps_individu_when_external_role_active(monkeypatch, ext):
    db = install(monkeypatch, lock_handler(external=ext))
    r = await svc.deactivate("E1", deact(), scope_branch=None)
    assert r["individu_deactivated"] is False
    assert not db.wrote("UPDATE personalia.individu")
    assert db.wrote("UPDATE personalia.employee SET isactive = 'F'")


@pytest.mark.asyncio
async def test_activate_deactivate_conflicts(monkeypatch):
    install(monkeypatch, lock_handler(is_active="F"))
    with pytest.raises(HrError) as ei:
        await svc.deactivate("E1", deact(), scope_branch=None)
    assert (ei.value.status, ei.value.code) == (409, "ALREADY_INACTIVE")
    install(monkeypatch, lock_handler(is_active="T"))
    with pytest.raises(HrError) as ei:
        await svc.activate("E1", ActivateBody(updated_by="hr1", effective_date=date(2026, 3, 1)), scope_branch=None)
    assert (ei.value.status, ei.value.code) == (409, "ALREADY_ACTIVE")


@pytest.mark.asyncio
async def test_activate_ok(monkeypatch):
    db = install(monkeypatch, lock_handler(is_active="F"))
    r = await svc.activate("E1", ActivateBody(updated_by="hr1", effective_date=date(2026, 3, 1)), scope_branch=None)
    assert r["is_active"] == "T"
    assert db.wrote("UPDATE personalia.individu SET individustatus = 'A'")
    assert db.wrote("INSERT INTO personalia.employeeactivehistory")[0][1][2] == "T"


@pytest.mark.asyncio
async def test_activate_deactivate_blocked_by_pending_submission(monkeypatch):
    install(monkeypatch, lock_handler(pending=True))
    with pytest.raises(HrError) as ei:
        await svc.deactivate("E1", deact(), scope_branch=None)
    assert (ei.value.status, ei.value.code) == (409, "PENDING_SUBMISSION")


@pytest.mark.asyncio
async def test_activate_cross_branch_404(monkeypatch):
    install(monkeypatch, lock_handler(found=False))
    with pytest.raises(HrError) as ei:
        await svc.activate("E1", ActivateBody(updated_by="h", effective_date=date(2026, 1, 1)), scope_branch="002")
    assert ei.value.status == 404


def test_deactivate_requires_description_and_actor():
    with pytest.raises(ValueError):
        DeactivateBody(updated_by="hr", effective_date=date(2026, 1, 1), description="  ")
    with pytest.raises(ValueError):
        DeactivateBody(updated_by="hr", effective_date=date(2026, 1, 1))


# ── foto ─────────────────────────────────────────────────────────────────────

class _Upload:
    def __init__(self, filename, data):
        self.filename, self._b = filename, io.BytesIO(data)

    async def read(self, n=-1):
        return self._b.read(n)


@pytest.mark.asyncio
@pytest.mark.parametrize("name,data,status", [
    ("a.jpg", PNG, 422), ("a.png", JPEG, 422), ("a.jpg", b"GIF89a" + b"0" * 20, 422),
    ("a.jpg", b"<?php echo 1;", 422), ("a.jpg", b"", 422), ("a.gif", JPEG, 415), ("a.exe", JPEG, 415),
    ("a.jpg", JPEG + b"0" * (2 * 1024 * 1024), 413),
])
async def test_read_image_upload_rejects(name, data, status):
    with pytest.raises(UploadError) as ei:
        await svc.read_image_upload(_Upload(name, data))
    assert ei.value.status == status


@pytest.mark.asyncio
async def test_read_image_upload_accepts():
    assert await svc.read_image_upload(_Upload("x.JPEG", JPEG)) == (JPEG, "jpg")
    assert await svc.read_image_upload(_Upload("../../x.png", PNG)) == (PNG, "png")


@pytest.mark.asyncio
async def test_upload_photo_server_generated_name_updates_column(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "jobdesk_repo_dir", str(tmp_path))
    db = install(monkeypatch, lambda sql, a: {"employee_id": "E1", "individu_id": 55, "old_photo": None})
    r = await svc.upload_photo("E1", "signature", JPEG, "jpg", scope_branch="001")
    assert r == {"employee_id": "E1", "photo_type": "signature"}
    upd = db.wrote("UPDATE personalia.individu SET photo2")[0]
    name = upd[1][0]
    assert svc._PHOTO_NAME_RE.fullmatch(name) and name.startswith("E1_signature_") and upd[1][1] == 55
    saved = tmp_path / "employee-photos" / name
    assert saved.is_file() and saved.read_bytes() == JPEG
    sel_sql, sel_args = db.reads[0]
    assert "i.branchcode = $2" in sel_sql and sel_args == ("E1", "001")


@pytest.mark.asyncio
async def test_upload_photo_replaces_old_file_and_rolls_back_on_db_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "jobdesk_repo_dir", str(tmp_path))
    d = tmp_path / "employee-photos"
    d.mkdir()
    old = f"E1_profile_{uuid.uuid4().hex}.jpg"
    (d / old).write_bytes(JPEG)
    install(monkeypatch, lambda sql, a: {"employee_id": "E1", "individu_id": 55, "old_photo": old})
    await svc.upload_photo("E1", "profile", PNG, "png", scope_branch=None)
    assert not (d / old).exists() and len(list(d.iterdir())) == 1

    db = install(monkeypatch, lambda sql, a: {"employee_id": "E1", "individu_id": 55, "old_photo": None})

    async def boom(sql, *a, conn=None):
        raise RuntimeError("db down")

    monkeypatch.setattr(svc, "execute", boom)
    before = set(d.iterdir())
    with pytest.raises(RuntimeError):
        await svc.upload_photo("E1", "profile", JPEG, "jpg", scope_branch=None)
    assert set(d.iterdir()) == before  # berkas baru dibersihkan


@pytest.mark.asyncio
async def test_upload_photo_bad_type_and_unknown_employee(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "jobdesk_repo_dir", str(tmp_path))
    install(monkeypatch, lambda sql, a: None)
    with pytest.raises(HrError) as ei:
        await svc.upload_photo("E1", "../../etc", JPEG, "jpg", scope_branch=None)
    assert ei.value.status == 422
    with pytest.raises(HrError) as ei:
        await svc.upload_photo("E1", "profile", JPEG, "jpg", scope_branch="002")
    assert ei.value.status == 404


def test_photo_path_traversal_rejected(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "jobdesk_repo_dir", str(tmp_path))
    d = tmp_path / "employee-photos"
    d.mkdir()
    (tmp_path / "secret.jpg").write_bytes(JPEG)
    good = f"E1_profile_{uuid.uuid4().hex}.jpg"
    (d / good).write_bytes(JPEG)
    assert svc._safe_photo_path(good) == (d / good).resolve()
    for bad in ("../secret.jpg", "..%2Fsecret.jpg", "/etc/passwd", "E1_profile_../../secret.jpg",
                f"../E1_profile_{uuid.uuid4().hex}.jpg", "secret.jpg", None, "", "E1_profile_x.jpg"):
        assert svc._safe_photo_path(bad) is None


def test_photo_symlink_escape_rejected(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "jobdesk_repo_dir", str(tmp_path))
    d = tmp_path / "employee-photos"
    d.mkdir()
    outside = tmp_path / "outside.jpg"
    outside.write_bytes(JPEG)
    name = f"E1_profile_{uuid.uuid4().hex}.jpg"
    (d / name).symlink_to(outside)
    assert svc._safe_photo_path(name) is None


def _photo_handler(name, supervisor="M1"):
    def h(sql, args):
        if "logincorporate" in sql:
            return {"employee_id": "M1"} if args[0] == "MGR1" else ({"employee_id": "E1"} if args[0] == "E1USER" else None)
        if "SELECT e.employeeid AS employee_id, e.supervisorid" in sql:
            return {"employee_id": args[0], "supervisor_id": supervisor}
        if "AS photo" in sql:
            return {"photo": name}
        return None
    return h


@pytest.mark.asyncio
async def test_get_photo_tiers_and_content_type(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "jobdesk_repo_dir", str(tmp_path))
    d = tmp_path / "employee-photos"
    d.mkdir()
    n_prof, n_sig = f"E1_profile_{uuid.uuid4().hex}.png", f"E1_signature_{uuid.uuid4().hex}.jpg"
    (d / n_prof).write_bytes(PNG)
    (d / n_sig).write_bytes(JPEG)
    db = install(monkeypatch, _photo_handler(n_prof))
    data, ct = await svc.get_photo("E1", "profile", scope_branch=None, pii_tier="supervisor", viewer_user_id="mgr1")
    assert data == PNG and ct == "image/png"  # limited boleh profil
    install(monkeypatch, _photo_handler(n_sig))
    with pytest.raises(HrError) as ei:  # limited tak boleh TTD
        await svc.get_photo("E1", "signature", scope_branch=None, pii_tier="supervisor", viewer_user_id="mgr1")
    assert ei.value.status == 403
    with pytest.raises(HrError) as ei:
        await svc.get_photo("E1", "initial_paraf", scope_branch=None, pii_tier="supervisor", viewer_user_id="mgr1")
    assert ei.value.status == 403
    data, ct = await svc.get_photo("E1", "signature", scope_branch=None, pii_tier="self", viewer_user_id="e1user")
    assert ct == "image/jpeg"  # pemilik
    data, ct = await svc.get_photo("E1", "signature", scope_branch=None, pii_tier="full", viewer_user_id="hr")
    assert data == JPEG
    with pytest.raises(HrError) as ei:  # bukan bawahan & bukan pemilik
        await svc.get_photo("E1", "profile", scope_branch=None, pii_tier="self", viewer_user_id="mgr1")
    assert ei.value.status == 404


@pytest.mark.asyncio
async def test_get_photo_tampered_db_value_is_404(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "jobdesk_repo_dir", str(tmp_path))
    install(monkeypatch, _photo_handler("../../etc/passwd"))
    with pytest.raises(HrError) as ei:
        await svc.get_photo("E1", "profile", scope_branch=None, pii_tier="full", viewer_user_id="hr")
    assert ei.value.status == 404


@pytest.mark.asyncio
async def test_get_photo_non_image_content_not_served(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "jobdesk_repo_dir", str(tmp_path))
    d = tmp_path / "employee-photos"
    d.mkdir()
    n = f"E1_profile_{uuid.uuid4().hex}.jpg"
    (d / n).write_bytes(b"<html><script>alert(1)</script>")
    install(monkeypatch, _photo_handler(n))
    with pytest.raises(HrError) as ei:
        await svc.get_photo("E1", "profile", scope_branch=None, pii_tier="full", viewer_user_id="hr")
    assert ei.value.status == 404


# ── lookups ──────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_lookup_supervisors_scoped_minimal_and_tier_aware(monkeypatch):
    db = FakeDB(lambda sql, a: [{"employee_id": "E1", "full_name": "A", "work_unit_name": "IT", "position_name": "S"}]
                if "logincorporate" not in sql else {"employee_id": "M1"})
    db.install(monkeypatch, lk_svc, access)
    rows = await lk_svc.list_supervisors(search="a%", exclude_employee_id="e9", scope_branch="001",
                                         pii_tier="self", viewer_user_id="x")
    sql, args = next(r for r in db.reads if "ORDER BY" in r[0])
    assert "i.branchcode = $" in sql and "e.isactive = 'T'" in sql and "e.employeeid = $" in sql
    assert "identitynumber" not in sql and "basicsalary" not in sql and "accountno" not in sql
    assert "%a\\%%" in args and "E9" in args and "001" in args and args[-1] == lk_svc.SUPERVISOR_LIMIT
    assert set(rows[0]) == {"employee_id", "full_name", "work_unit_name", "position_name"}


@pytest.mark.asyncio
async def test_lookup_work_units_and_positions_active_only(monkeypatch):
    db = FakeDB(lambda sql, a: [])
    db.install(monkeypatch, lk_svc)
    await lk_svc.list_work_units(search=None, include_inactive=False)
    await lk_svc.list_work_unit_positions(work_unit_id="it", include_inactive=False)
    assert "w.status = 'A'" in db.reads[0][0]
    assert "w.status = 'A' AND p.status = 'A'" in db.reads[1][0] and db.reads[1][1][0] == "IT"
    await lk_svc.list_work_units(search=None, include_inactive=True)
    assert "status = 'A'" not in db.reads[2][0]


# ── router ───────────────────────────────────────────────────────────────────

def _app() -> TestClient:
    app = FastAPI()
    app.add_exception_handler(HrError, lambda r, e: error_response(e))
    app.add_exception_handler(UploadError, lambda r, e: error_response(e))
    from fastapi.responses import JSONResponse
    from app.shared.response import err
    app.add_exception_handler(MissingIdentityError, lambda r, e: JSONResponse(status_code=400, content=err("VALIDATION_ERROR", str(e))))
    app.include_router(emp_router.router, prefix="/api")
    app.include_router(lk_router.router, prefix="/api")
    return TestClient(app, raise_server_exceptions=False)


def test_router_prefixes_and_paging_limits():
    assert emp_router.router.prefix == "/hr/employees" and lk_router.router.prefix == "/hr/lookups"
    c = _app()
    assert c.get("/api/hr/employees?page_size=201").status_code == 422
    assert c.get("/api/hr/employees?page=0").status_code == 422
    assert c.get("/api/hr/employees?pii_tier=admin").status_code == 422
    assert c.get("/api/hr/employees?order=sideways").status_code == 422


def test_router_check_availability_route_is_not_shadowed_by_id(monkeypatch):
    install(monkeypatch, lambda sql, a: None)
    r = _app().get("/api/hr/employees/check-availability?employee_id=NEW1")
    assert r.status_code == 200 and r.json()["data"] == {"available": True}


def test_router_write_requires_actor_and_description(monkeypatch):
    install(monkeypatch, lock_handler())
    c = _app()
    r = c.post("/api/hr/employees/E1/deactivate", json={"effective_date": "2026-03-01", "description": "x"})
    assert r.status_code == 400  # tanpa updated_by → identitas wajib
    r = c.post("/api/hr/employees/E1/deactivate", json={"effective_date": "2026-03-01", "updated_by": "hr1"})
    assert r.status_code == 422
    r = c.post("/api/hr/employees/E1/deactivate",
               json={"effective_date": "2026-03-01", "updated_by": "hr1", "description": "Resign"})
    assert r.status_code == 200 and r.json()["data"]["is_active"] == "F"


def test_router_photo_upload_wrong_magic_422_and_headers(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "jobdesk_repo_dir", str(tmp_path))
    install(monkeypatch, lambda sql, a: {"employee_id": "E1", "individu_id": 55, "old_photo": None})
    c = _app()
    r = c.post("/api/hr/employees/E1/photos", data={"photo_type": "profile", "updated_by": "hr1"},
               files={"file": ("a.jpg", PNG, "image/jpeg")})
    assert r.status_code == 422
    r = c.post("/api/hr/employees/E1/photos", data={"photo_type": "profile", "updated_by": ""},
               files={"file": ("a.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 400
    r = c.post("/api/hr/employees/E1/photos", data={"photo_type": "profile", "updated_by": "hr1"},
               files={"file": ("a.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 200


def test_router_photo_get_headers(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "jobdesk_repo_dir", str(tmp_path))
    d = tmp_path / "employee-photos"
    d.mkdir()
    n = f"E1_profile_{uuid.uuid4().hex}.png"
    (d / n).write_bytes(PNG)
    install(monkeypatch, _photo_handler(n))
    r = _app().get("/api/hr/employees/E1/photos/profile?pii_tier=full&viewer_user_id=hr")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert r.headers["x-content-type-options"] == "nosniff" and "no-store" in r.headers["cache-control"]
    assert _app().get("/api/hr/employees/E1/photos/..%2Fx").status_code in (404, 422)


def test_no_pii_logging_or_double_colon_in_sources():
    import pathlib
    root = pathlib.Path(svc.__file__).parent
    for p in [*root.glob("*.py"), *pathlib.Path(lk_svc.__file__).parent.glob("*.py")]:
        src = p.read_text()
        assert "logger." not in src and "print(" not in src, p.name
        assert "::" not in src, p.name
