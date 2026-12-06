"""Kontrak HTTP kehadiran: validasi body (STAFF tak bisa set tanggal/status), kode status, format error,
route statis sebelum /{id}, dan gate HRD di router."""

from __future__ import annotations

import io
from datetime import date, datetime, time

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.core.uploads import UploadError
from app.modules.hr.attendance import router as att_router
from app.modules.hr.errors import HrError, error_response
from app.shared.actor import MissingIdentityError
from app.shared.response import err
from tests.hr._attendance_fakes import AttendanceStore
from tests.hr.test_attendance_import import _xlsx


@pytest.fixture
def client(monkeypatch):
    store = AttendanceStore(now=datetime(2026, 12, 7, 8, 5, 0)).install(monkeypatch)
    store.add_employee("E1", branch="001", name="Budi", login="STAFF1")
    store.add_employee("E2", branch="001", name="Sari", login="HRD1")
    store.employees["E2"]["nip"] = "1234"
    app = FastAPI()
    app.add_exception_handler(HrError, lambda r, e: error_response(e))
    app.add_exception_handler(UploadError, lambda r, e: error_response(e))
    app.add_exception_handler(MissingIdentityError, lambda r, e: JSONResponse(
        status_code=400, content=err("VALIDATION_ERROR", str(e))))
    app.include_router(att_router.router, prefix="/api")
    c = TestClient(app, raise_server_exceptions=False)
    c.store = store  # type: ignore[attr-defined]
    return c


def test_staff_cannot_send_attendance_date_or_status_in_clock(client):
    r = client.post("/api/hr/attendance/clock?viewer_user_id=STAFF1",
                    json={"clock_type": "IN", "attendance_date": "2026-11-01", "attendance_status": "C"})
    assert r.status_code == 422
    assert client.store.writes == []


def test_clock_in_then_out_status_codes(client):
    r = client.post("/api/hr/attendance/clock?viewer_user_id=STAFF1", json={"clock_type": "IN"})
    assert r.status_code == 201 and r.json()["data"]["attendance_status"] == "H"
    client.store.now = datetime(2026, 12, 7, 17, 45, 0)
    r = client.post("/api/hr/attendance/clock?viewer_user_id=STAFF1", json={"clock_type": "OUT"})
    assert r.status_code == 200 and r.json()["data"]["return_time"] == "17:45"


def test_clock_unlinked_user_returns_explicit_error_code(client):
    r = client.post("/api/hr/attendance/clock?viewer_user_id=NOBODY", json={"clock_type": "IN"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "EMPLOYEE_NOT_LINKED"


def test_clock_missing_identity_is_400(client):
    r = client.post("/api/hr/attendance/clock", json={"clock_type": "IN"})
    assert r.status_code == 400


def test_invalid_clock_type_is_422(client):
    r = client.post("/api/hr/attendance/clock?viewer_user_id=STAFF1", json={"clock_type": "SIDE"})
    assert r.status_code == 422


def test_list_requires_date_range_and_validates_status_pattern(client):
    assert client.get("/api/hr/attendance?viewer_user_id=HRD1&is_hr_admin=true").status_code == 422
    r = client.get("/api/hr/attendance?date_from=2026-12-01&date_to=2026-12-07&status=Z&viewer_user_id=HRD1"
                   "&is_hr_admin=true")
    assert r.status_code == 422


def test_list_envelope_has_rows_summary_and_pagination(client):
    client.store.add_row(emp="E1", day=date(2026, 12, 1), arrive=time(8, 0))
    r = client.get("/api/hr/attendance?date_from=2026-12-01&date_to=2026-12-07&viewer_user_id=STAFF1")
    body = r.json()["data"]
    assert set(body) == {"rows", "summary_by_employee", "pagination"}
    assert body["pagination"]["total"] == 1


def test_manual_is_forbidden_for_staff_with_error_shape(client):
    r = client.post("/api/hr/attendance/manual?viewer_user_id=STAFF1",
                    json={"employee_id": "E1", "attendance_date": "2026-12-01", "attendance_status": "A"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN"
    assert client.store.writes == []


def test_put_cannot_change_employee_or_date(client):
    aid = client.store.add_row(emp="E1", day=date(2026, 12, 1), arrive=time(8, 0))
    r = client.put(f"/api/hr/attendance/{aid}?viewer_user_id=HRD1&is_hr_admin=true",
                   json={"attendance_status": "H", "employee_id": "E2"})
    assert r.status_code == 422


def test_import_preview_rejects_non_excel_and_staff(client):
    files = {"file": ("absen.pdf", io.BytesIO(b"%PDF-1.4"), "application/pdf")}
    r = client.post("/api/hr/attendance/import/preview?viewer_user_id=HRD1&is_hr_admin=true", files=files)
    assert r.status_code == 415
    files = {"file": ("absen.xlsx", io.BytesIO(_xlsx(nip="1234", rows=[("01/12/2026", "08:00", "17:00", "H")])),
                      "application/octet-stream")}
    r = client.post("/api/hr/attendance/import/preview?viewer_user_id=STAFF1", files=files)
    assert r.status_code == 403


def test_import_preview_then_commit_over_http(client):
    data = _xlsx(nip="1234", rows=[("01/12/2026", "08:00", "17:00", "H")])
    files = {"file": ("absen.xlsx", io.BytesIO(data), "application/octet-stream")}
    r = client.post("/api/hr/attendance/import/preview?viewer_user_id=HRD1&is_hr_admin=true", files=files)
    assert r.status_code == 200
    token = r.json()["data"]["preview_token"]
    assert token
    r = client.post("/api/hr/attendance/import/commit?viewer_user_id=HRD1&is_hr_admin=true",
                    json={"preview_token": token})
    assert r.status_code == 200 and r.json()["data"]["succeeded_count"] == 1
    r = client.post("/api/hr/attendance/import/commit?viewer_user_id=HRD1&is_hr_admin=true",
                    json={"preview_token": token})
    assert r.status_code == 409 and r.json()["error"]["code"] == "PREVIEW_INVALID"


def test_commit_rejects_non_uuid_token(client):
    r = client.post("/api/hr/attendance/import/commit?viewer_user_id=HRD1&is_hr_admin=true",
                    json={"preview_token": "abc"})
    assert r.status_code == 422


def test_static_routes_are_not_shadowed_by_id_route(client):
    assert client.get("/api/hr/attendance/lookups/symbols").status_code == 200
    assert client.get("/api/hr/attendance/today?viewer_user_id=STAFF1").status_code == 200
    assert client.get("/api/hr/attendance/notanumber").status_code == 422


def test_detail_other_branch_is_404_over_http(client):
    client.store.add_employee("E9", branch="002", name="Jauh")
    aid = client.store.add_row(emp="E9", day=date(2026, 12, 1), arrive=time(8, 0))
    r = client.get(f"/api/hr/attendance/{aid}?viewer_user_id=HRD1&is_hr_admin=true&scope_branch=001")
    assert r.status_code == 404


def test_attendance_id_path_bounded_to_int32(client):
    assert client.get("/api/hr/attendance/2147483648").status_code == 422
    assert client.get("/api/hr/attendance/0").status_code == 422
