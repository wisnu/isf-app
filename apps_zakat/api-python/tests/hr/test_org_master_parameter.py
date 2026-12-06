"""Grup 4 — Parameter Organisasi & Master HR (`hr`): guard bisnis, upload aman, kode absensi, jam kerja."""

from __future__ import annotations

import io
from contextlib import asynccontextmanager
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.core import uploads
from app.main import app
from app.modules.hr.errors import HrError
from app.modules.hr.master.positions import service as pos_svc
from app.modules.hr.master.positions.schema import DeactivateBody
from app.modules.hr.master.work_unit_positions import service as wup_svc
from app.modules.hr.master.work_units import service as wu_svc
from app.modules.hr.master.work_units.schema import WorkUnitCreate, WorkUnitUpdate
from app.modules.hr.master.work_units.schema import DeactivateBody as WuDeactivate
from app.modules.hr.parameter.attendance_codes import service as att_svc
from app.modules.hr.parameter.work_hours import service as wh_svc
from app.modules.hr.parameter.work_hours.schema import WorkHoursBody
from app.shared.actor import MissingIdentityError

PDF = b"%PDF-1.4 test"
DOCX = b"PK\x03\x04rest"
DOC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1rest"


class FakeDB:
    """Handler SQL sederhana: `handler(sql, args) -> row | list | None`; mencatat statement tulis."""

    def __init__(self, handler):
        self.handler = handler
        self.writes: list[tuple[str, tuple]] = []

    def install(self, monkeypatch, *services):
        async def fetch_one(sql, *args, conn=None):
            r = self.handler(sql, args)
            return r[0] if isinstance(r, list) and r else (None if isinstance(r, list) else r)

        async def fetch_all(sql, *args, conn=None):
            r = self.handler(sql, args)
            return r if isinstance(r, list) else ([r] if r else [])

        async def execute(sql, *args, conn=None):
            if "pg_advisory" not in sql:
                self.writes.append((sql, args))

        @asynccontextmanager
        async def transaction():
            yield object()

        for svc in services:
            for name, fn in (("fetch_one", fetch_one), ("fetch_all", fetch_all), ("execute", execute), ("transaction", transaction)):
                if hasattr(svc, name):
                    monkeypatch.setattr(svc, name, fn)

    def wrote(self, prefix: str) -> list:
        return [w for w in self.writes if w[0].lstrip().startswith(prefix)]


async def _expect(coro, status: int, code: str):
    with pytest.raises(HrError) as ei:
        await coro
    assert ei.value.status == status and ei.value.code == code


# ── Work units ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_work_unit_duplicate_409(monkeypatch):
    FakeDB(lambda sql, a: {"x": 1} if "upper(workunitid)" in sql else None).install(monkeypatch, wu_svc)
    await _expect(wu_svc.create_work_unit(WorkUnitCreate(work_unit_id="it", description="IT")), 409, "DUPLICATE")


@pytest.mark.asyncio
async def test_work_unit_self_parent_and_cycle_rejected(monkeypatch):
    tree = {"A": ("A", None), "B": ("A", "A"), "C": ("A", "B")}  # C → B → A

    def handler(sql, a):
        if "SELECT parentid FROM" in sql:
            return {"parentid": tree[a[0]][1]}
        if "SELECT status FROM personalia.workunit" in sql:
            return {"status": "A"}
        if "LEFT JOIN personalia.workunit p" in sql:  # get_work_unit
            return {"work_unit_id": a[0], "parent_id": tree[a[0]][1]}
        return None

    FakeDB(handler).install(monkeypatch, wu_svc)
    # parent = diri sendiri
    await _expect(wu_svc.update_work_unit("A", WorkUnitUpdate(description="x", parent_id="A")), 422, "VALIDATION_ERROR")
    # A dijadikan anak C (C turunan A) → melingkar
    await _expect(wu_svc.update_work_unit("A", WorkUnitUpdate(description="x", parent_id="C")), 422, "VALIDATION_ERROR")


@pytest.mark.asyncio
async def test_work_unit_inactive_parent_rejected(monkeypatch):
    def handler(sql, a):
        if "upper(workunitid)" in sql:
            return None
        if "SELECT status FROM personalia.workunit" in sql:
            return {"status": "N"}
        return None

    FakeDB(handler).install(monkeypatch, wu_svc)
    await _expect(
        wu_svc.create_work_unit(WorkUnitCreate(work_unit_id="X1", description="X", parent_id="OLD")), 422, "VALIDATION_ERROR"
    )


def _deactivate_handler(children=0, employees=0, status="A"):
    def handler(sql, a):
        if "FOR UPDATE" in sql:
            return {"status": status}
        if "parentid = $1 AND status = 'A'" in sql:
            return {"cnt": children}
        if "isactive = 'T'" in sql:
            return {"cnt": employees}
        return None

    return handler


@pytest.mark.asyncio
async def test_deactivate_work_unit_guards_o4(monkeypatch):
    body = WuDeactivate(nonactive_date=date(2026, 12, 1))
    FakeDB(_deactivate_handler(children=2)).install(monkeypatch, wu_svc)
    await _expect(wu_svc.deactivate_work_unit("IT", body), 409, "HAS_ACTIVE_CHILDREN")
    FakeDB(_deactivate_handler(employees=3)).install(monkeypatch, wu_svc)
    await _expect(wu_svc.deactivate_work_unit("IT", body), 409, "HAS_ACTIVE_EMPLOYEES")
    FakeDB(_deactivate_handler(status="N")).install(monkeypatch, wu_svc)
    await _expect(wu_svc.deactivate_work_unit("IT", body), 409, "ALREADY_INACTIVE")


@pytest.mark.asyncio
async def test_deactivate_work_unit_ok(monkeypatch):
    db = FakeDB(_deactivate_handler())
    db.install(monkeypatch, wu_svc)
    out = await wu_svc.deactivate_work_unit("it", WuDeactivate(nonactive_date=date(2026, 12, 1)))
    assert out == {"work_unit_id": "IT", "status": "N"}
    assert db.wrote("UPDATE personalia.workunit")


@pytest.mark.asyncio
async def test_deactivate_position_blocked_by_active_employee(monkeypatch):
    def handler(sql, a):
        if "FOR UPDATE" in sql:
            return {"status": "A"}
        if "isactive = 'T'" in sql:
            return {"cnt": 1}
        return None

    FakeDB(handler).install(monkeypatch, pos_svc)
    await _expect(pos_svc.deactivate_position("STAFF", DeactivateBody(nonactive_date=date(2026, 12, 1))), 409, "HAS_ACTIVE_EMPLOYEES")


@pytest.mark.asyncio
async def test_work_unit_position_delete_in_use_409(monkeypatch):
    def handler(sql, a):
        if "FOR UPDATE" in sql:
            return {"jobdeskfile": None}
        if "FROM personalia.employee" in sql:
            return {"cnt": 1}
        if "FROM personalia.careerhistory" in sql:
            return {"cnt": 0}
        return None

    FakeDB(handler).install(monkeypatch, wup_svc)
    await _expect(wup_svc.delete_assignment("IT", "STAFF"), 409, "IN_USE")


# ── Kode absensi ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_attendance_code_delete_guard(monkeypatch):
    def handler_used(sql, a):
        if "FOR UPDATE" in sql:
            return {"x": 1}
        if "EXISTS" in sql:
            return {"used": True}
        return None

    FakeDB(handler_used).install(monkeypatch, att_svc)
    await _expect(att_svc.delete_code("h"), 409, "IN_USE")

    db = FakeDB(lambda sql, a: {"x": 1} if "FOR UPDATE" in sql else {"used": False})
    db.install(monkeypatch, att_svc)
    assert (await att_svc.delete_code("zz"))["symbol"] == "ZZ"
    assert db.wrote("DELETE FROM personalia.attendancesymbols")


def test_attendance_code_schema_validation():
    from pydantic import ValidationError

    from app.modules.hr.parameter.attendance_codes.schema import AttendanceCodeCreate

    ok_body = AttendanceCodeCreate(symbol="cb", description=" Cuti  Besar ", attendance_status="c")
    assert (ok_body.symbol, ok_body.description, ok_body.attendance_status) == ("CB", "Cuti Besar", "C")
    # set karakter legacy diterima (parity: '*', '?', 'I/PC', 'H, I/DT')
    for legacy in ("*", "?", "i/pc", "H, I/DT"):
        assert AttendanceCodeCreate(symbol=legacy, description="x", attendance_status="H").symbol == legacy.upper()
    for bad in (
        {"symbol": "TOO-LONG-CODE", "description": "x", "attendance_status": "H"},
        {"symbol": "A;B", "description": "x", "attendance_status": "H"},
        {"symbol": "<X>", "description": "x", "attendance_status": "H"},
        {"symbol": "OK", "description": "x", "attendance_status": "Z"},
    ):
        with pytest.raises(ValidationError):
            AttendanceCodeCreate(**bad)


# ── Jam kerja (O6) ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_work_hours_get_returns_hhmm(monkeypatch):
    FakeDB(
        lambda sql, a: [
            {"kode_parameter": "BEGINTIME", "nilai_parameter_string": "08.00"},
            {"kode_parameter": "ENDTIME", "nilai_parameter_string": "17.30"},
        ]
    ).install(monkeypatch, wh_svc)
    assert await wh_svc.get_work_hours() == {"start_time": "08:00", "end_time": "17:30"}


@pytest.mark.asyncio
async def test_work_hours_put_stores_dot_format_and_validates(monkeypatch):
    db = FakeDB(lambda sql, a: None)
    db.install(monkeypatch, wh_svc)
    await wh_svc.update_work_hours(WorkHoursBody(start_time="07:30", end_time="16:00"))
    stored = {w[1][0]: w[1][2] for w in db.wrote("INSERT INTO personalia.parameterglobal")}
    assert stored == {"BEGINTIME": "07.30", "ENDTIME": "16.00"}
    await _expect(wh_svc.update_work_hours(WorkHoursBody(start_time="10:00", end_time="10:00")), 422, "VALIDATION_ERROR")
    from pydantic import ValidationError

    for bad in ("24:00", "8:00", "12:60", "abc"):
        with pytest.raises(ValidationError):
            WorkHoursBody(start_time=bad, end_time="23:00")


# ── Upload helper (O3/K8) ─────────────────────────────────────────────────────


class _Upload:
    def __init__(self, filename: str, data: bytes):
        self.filename = filename
        self._buf = io.BytesIO(data)

    async def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)


@pytest.mark.asyncio
@pytest.mark.parametrize("name,data,ext", [("a.pdf", PDF, "pdf"), ("A.DOCX", DOCX, "docx"), ("x.doc", DOC, "doc")])
async def test_read_upload_accepts_valid(name, data, ext):
    got, got_ext = await uploads.read_upload(_Upload(name, data))
    assert got == data and got_ext == ext


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "name,data,status",
    [
        ("a.exe", PDF, 415),          # ekstensi tak diizinkan
        ("a.pdf", DOCX, 415),         # magic bytes tidak cocok ekstensi
        ("a.docx", b"MZ\x90\x00", 415),
        ("a.pdf", b"", 422),          # kosong
        ("noext", PDF, 415),
    ],
)
async def test_read_upload_rejects_invalid(name, data, status):
    with pytest.raises(uploads.UploadError) as ei:
        await uploads.read_upload(_Upload(name, data))
    assert ei.value.status == status


@pytest.mark.asyncio
async def test_read_upload_rejects_oversize():
    with pytest.raises(uploads.UploadError) as ei:
        await uploads.read_upload(_Upload("a.pdf", PDF + b"0" * 2048), max_bytes=1024)
    assert ei.value.status == 413
    # tepat di batas masih diterima
    await uploads.read_upload(_Upload("a.pdf", PDF + b"0" * (1024 - len(PDF))), max_bytes=1024)


def test_save_and_resolve_stay_inside_base(tmp_path):
    name = uploads.save_file(tmp_path, PDF, "pdf")
    assert uploads.STORED_NAME_RE.fullmatch(name)
    assert uploads.resolve_stored(tmp_path, name).read_bytes() == PDF


@pytest.mark.parametrize(
    "stored",
    ["../../etc/passwd", "..%2f..%2fetc%2fpasswd", "/etc/passwd", "a.pdf", "x" * 32 + ".pdf", "", None, "0" * 32 + ".exe", "0" * 32 + ".pdf/../../x"],
)
def test_resolve_stored_rejects_traversal_and_unknown_names(tmp_path, stored):
    with pytest.raises(uploads.UploadError) as ei:
        uploads.resolve_stored(tmp_path, stored)
    assert ei.value.status == 404


def test_resolve_stored_blocks_symlink_escape(tmp_path):
    base = tmp_path / "repo"
    base.mkdir()
    secret = tmp_path / "secret.pdf"
    secret.write_bytes(PDF)
    name = "0" * 32 + ".pdf"
    (base / name).symlink_to(secret)
    with pytest.raises(uploads.UploadError) as ei:
        uploads.resolve_stored(base, name)
    assert ei.value.status == 404


def test_download_headers_safe():
    h = uploads.download_headers('jobdesk-"x";\r\nSet-Cookie: a=b', "0" * 32 + ".pdf")
    assert h["X-Content-Type-Options"] == "nosniff"
    disp = h["Content-Disposition"]
    assert disp.startswith("attachment; filename=\"") and "\r" not in disp and "\n" not in disp and disp.count('"') == 2


@pytest.mark.asyncio
async def test_position_jobdesk_stored_value_traversal_is_404(monkeypatch, tmp_path):
    monkeypatch.setattr(pos_svc.settings, "jobdesk_repo_dir", str(tmp_path))
    FakeDB(lambda sql, a: {"jobdescription": "../../etc/passwd"}).install(monkeypatch, pos_svc)
    with pytest.raises(uploads.UploadError) as ei:
        await pos_svc.get_jobdesk_path("STAFF")
    assert ei.value.status == 404


@pytest.mark.asyncio
async def test_position_set_jobdesk_writes_uuid_name_and_replaces_old(monkeypatch, tmp_path):
    monkeypatch.setattr(pos_svc.settings, "jobdesk_repo_dir", str(tmp_path))
    old = uploads.save_file(tmp_path, PDF, "pdf")
    db = FakeDB(lambda sql, a: {"jobdescription": old})
    db.install(monkeypatch, pos_svc)
    out = await pos_svc.set_jobdesk("staff", PDF + b"new", "pdf")
    assert out["has_jobdesk"] is True
    new_name = db.wrote("UPDATE personalia.position")[0][1][0]
    assert uploads.STORED_NAME_RE.fullmatch(new_name) and new_name != old
    assert (tmp_path / new_name).exists() and not (tmp_path / old).exists()


@pytest.mark.asyncio
async def test_set_jobdesk_db_failure_removes_new_file(monkeypatch, tmp_path):
    monkeypatch.setattr(wup_svc.settings, "jobdesk_repo_dir", str(tmp_path))

    async def fetch_one(sql, *a, conn=None):
        return {"jobdeskfile": None}

    async def execute(sql, *a, conn=None):
        raise RuntimeError("db down")

    monkeypatch.setattr(wup_svc, "fetch_one", fetch_one)
    monkeypatch.setattr(wup_svc, "execute", execute)
    with pytest.raises(RuntimeError):
        await wup_svc.set_jobdesk("IT", "STAFF", PDF, "pdf")
    assert list(tmp_path.iterdir()) == []


# ── HTTP-level (router) ───────────────────────────────────────────────────────


def _client() -> TestClient:
    return TestClient(app)


def test_jobdesk_upload_route_rejects_bad_extension_and_magic():
    c = _client()
    url = "/api/hr/master/positions/STAFF/jobdesk"
    r = c.post(url, data={"updated_by": "ADM1"}, files={"file": ("evil.exe", PDF, "application/pdf")})
    assert r.status_code == 415 and r.json()["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"
    r = c.post(url, data={"updated_by": "ADM1"}, files={"file": ("a.pdf", b"MZ not a pdf", "application/pdf")})
    assert r.status_code == 415


def test_jobdesk_upload_route_requires_actor():
    r = _client().post("/api/hr/master/work-unit-positions/IT/STAFF/jobdesk", files={"file": ("a.pdf", PDF, "application/pdf")})
    assert r.status_code == 400  # MissingIdentityError → VALIDATION_ERROR


def test_mutation_routes_require_actor():
    c = _client()
    assert c.post("/api/hr/master/work-units", json={"work_unit_id": "X", "description": "x"}).status_code == 400
    assert c.delete("/api/hr/parameter/attendance-codes/detail", params={"symbol": "ZZ"}).status_code == 400
    # kode legacy ber-'/' tetap mencapai route (bukan 404) — gagal hanya karena actor kosong
    assert c.delete("/api/hr/parameter/attendance-codes/detail", params={"symbol": "I/PC"}).status_code == 400
    assert c.delete("/api/hr/parameter/attendance-codes/detail", params={"symbol": "A;B"}).status_code == 422
    assert c.put("/api/hr/parameter/work-hours", json={"start_time": "08:00", "end_time": "17:00"}).status_code == 400


def test_missing_actor_error_type():
    from app.shared.actor import require_actor

    with pytest.raises(MissingIdentityError):
        require_actor("  ", "updated_by")
