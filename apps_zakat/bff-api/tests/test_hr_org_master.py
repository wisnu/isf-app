"""BFF — HR Master & Parameter (Grup 4): 401, MENU_DENIED per aksi, identitas dari session,
upload/download Job Desk aman, dan guard pemetaan login↔karyawan (ADM-only, self-change)."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from app.shared.config import Settings
from tests.test_security_hardening import CSRF_HEADERS, _full_client

M = "app.modules.hr.master"
P = "app.modules.hr.parameter"
C = "app.modules.hr._common"
WU, POS, WUP = "hr.master.work-unit", "hr.master.position", "hr.master.work-unit-position"
HOURS, CODES = "hr.parameter.work-hours", "hr.parameter.attendance-codes"
_FULL = ("view", "detail", "tambah", "edit", "hapus")
_VIEW = ("view", "detail")

PDF = b"%PDF-1.4 hello"
_OK = httpx.Response(200, json={"data": {"rows": []}, "meta": {}})
_SESSION = {"user_id": "U1", "roles": ["ADM"], "branch_access": "single", "primary_branch": "001"}


def _menus(**keys):
    return [{"menu_key": k, "actions": list(v)} for k, v in keys.items()]


def _client(menus, session=_SESSION):
    return _full_client(menus, session)


ALL_MENUS = _menus(**{k: _FULL for k in (WU, POS, WUP, HOURS, CODES)})

ROUTES = [
    ("get", "/api/hr/master/work-units", None),
    ("get", "/api/hr/master/work-units/lookup", None),
    ("get", "/api/hr/master/work-units/IT", None),
    ("post", "/api/hr/master/work-units", {"work_unit_id": "X", "description": "x"}),
    ("put", "/api/hr/master/work-units/IT", {"description": "x"}),
    ("patch", "/api/hr/master/work-units/IT/deactivate", {"nonactive_date": "2026-12-01"}),
    ("patch", "/api/hr/master/work-units/IT/activate", {}),
    ("get", "/api/hr/master/positions", None),
    ("get", "/api/hr/master/positions/STAFF", None),
    ("post", "/api/hr/master/positions", {"position_id": "X", "description": "x"}),
    ("put", "/api/hr/master/positions/STAFF", {"description": "x"}),
    ("get", "/api/hr/master/positions/STAFF/jobdesk", None),
    ("patch", "/api/hr/master/positions/STAFF/deactivate", {"nonactive_date": "2026-12-01"}),
    ("patch", "/api/hr/master/positions/STAFF/activate", {}),
    ("get", "/api/hr/master/work-unit-positions", None),
    ("get", "/api/hr/master/work-unit-positions/IT/STAFF", None),
    ("post", "/api/hr/master/work-unit-positions", {"work_unit_id": "IT", "position_id": "STAFF"}),
    ("get", "/api/hr/master/work-unit-positions/IT/STAFF/jobdesk", None),
    ("delete", "/api/hr/master/work-unit-positions/IT/STAFF", None),
    ("get", "/api/hr/parameter/work-hours", None),
    ("put", "/api/hr/parameter/work-hours", {"start_time": "08:00", "end_time": "17:00"}),
    ("get", "/api/hr/parameter/attendance-codes", None),
    ("get", "/api/hr/parameter/attendance-codes/detail?symbol=H", None),
    ("post", "/api/hr/parameter/attendance-codes", {"symbol": "ZZ", "description": "x", "attendance_status": "H"}),
    ("put", "/api/hr/parameter/attendance-codes/detail?symbol=ZZ", {"description": "x", "attendance_status": "H"}),
    ("delete", "/api/hr/parameter/attendance-codes/detail?symbol=ZZ", None),
]


def _call(c, method, path, body):
    kwargs = {"json": body} if body is not None else {}
    return getattr(c, method)(path, **kwargs)


def test_unauthenticated_401_everywhere():
    c = TestClient(create_app(Settings(app_env="test", session_secret="test-secret-12345")), headers=CSRF_HEADERS)
    for method, path, body in ROUTES:
        r = _call(c, method, path, body)
        assert r.status_code == 401, f"{method} {path} -> {r.status_code}"
        assert r.json()["error"]["code"] == "UNAUTHORIZED"


def test_menu_denied_without_any_permission():
    c = _client([])
    with patch(f"{M}.get_api_python", new=AsyncMock(return_value=_OK)) as g, \
         patch(f"{M}.post_api_python", new=AsyncMock(return_value=_OK)) as p, \
         patch(f"{P}.get_api_python", new=AsyncMock(return_value=_OK)), \
         patch(f"{P}.post_api_python", new=AsyncMock(return_value=_OK)):
        for method, path, body in ROUTES:
            r = _call(c, method, path, body)
            assert r.status_code == 403, f"{method} {path} -> {r.status_code}"
            assert r.json()["error"]["code"] == "MENU_DENIED"
        g.assert_not_called()
        p.assert_not_called()


def test_view_only_cannot_mutate_and_menus_are_isolated():
    menus = _menus(**{WU: _VIEW, POS: _VIEW, WUP: _VIEW, HOURS: _VIEW, CODES: _VIEW})
    c = _client(menus)
    with patch(f"{M}.get_api_python", new=AsyncMock(return_value=_OK)), \
         patch(f"{M}.post_api_python", new=AsyncMock(return_value=_OK)) as pm, \
         patch(f"{P}.get_api_python", new=AsyncMock(return_value=_OK)), \
         patch(f"{C}.stream_api_python", new=AsyncMock(return_value=httpx.Response(200, content=PDF, headers={"content-type": "application/pdf"}))), \
         patch(f"{P}.post_api_python", new=AsyncMock(return_value=_OK)) as pp:
        for method, path, body in ROUTES:
            r = _call(c, method, path, body)
            if method == "get":
                assert r.status_code == 200, f"{path} -> {r.status_code}"
            else:
                assert r.status_code == 403, f"{method} {path} -> {r.status_code}"
        pm.assert_not_called()
        pp.assert_not_called()
        # upload jobdesk (aksi edit) juga ditolak untuk view-only
        r = c.post("/api/hr/master/positions/STAFF/jobdesk", files={"file": ("a.pdf", PDF, "application/pdf")})
        assert r.status_code == 403
    # izin menu lain tidak membuka menu ini
    c2 = _client(_menus(**{WU: _FULL}))
    with patch(f"{M}.get_api_python", new=AsyncMock(return_value=_OK)):
        assert c2.get("/api/hr/master/work-units").status_code == 200
        assert c2.get("/api/hr/master/positions").status_code == 403
        assert c2.get("/api/hr/parameter/work-hours").status_code == 403


def test_actor_comes_from_session_not_body():
    c = _client(ALL_MENUS)
    with patch(f"{M}.post_api_python", new=AsyncMock(return_value=httpx.Response(201, json={"data": {}, "meta": {}}))) as p:
        r = c.post(
            "/api/hr/master/work-units",
            json={"work_unit_id": "NEW", "description": "Baru", "updated_by": "HACKER", "status": "N"},
        )
        assert r.status_code == 201
        sent = p.call_args.kwargs["json_body"]
        assert sent["updated_by"] == "U1"
        assert "status" not in sent
    with patch(f"{P}.post_api_python", new=AsyncMock(return_value=_OK)) as p:
        c.delete("/api/hr/parameter/attendance-codes/detail", params={"symbol": "ZZ"})
        assert p.call_args.kwargs["params"] == {"symbol": "ZZ", "updated_by": "U1"}


def test_path_params_are_validated():
    c = _client(ALL_MENUS)
    with patch(f"{M}.get_api_python", new=AsyncMock(return_value=_OK)) as g:
        assert c.get("/api/hr/master/work-units/bad%20id").status_code == 422
        assert c.get("/api/hr/master/positions/a%3Fb").status_code == 422
        assert c.get("/api/hr/master/work-unit-positions/IT/%2E%2E").status_code == 422
        g.assert_not_called()


def test_attendance_code_legacy_symbols_via_query_param():
    # Kode legacy memuat * ? / , dan spasi — harus bisa dibuka/diubah/dihapus.
    from app.modules.hr import parameter as param_mod  # noqa: F401
    c = _client(ALL_MENUS)
    P_ = "app.modules.hr.parameter"
    for sym in ("*", "?", "I/PC", "H, I/DT", "?, I/LA"):
        with patch(f"{P_}.get_api_python", new=AsyncMock(return_value=_OK)) as g:
            assert c.get("/api/hr/parameter/attendance-codes/detail", params={"symbol": sym}).status_code == 200
            assert g.call_args.kwargs["params"] == {"symbol": sym}
            assert g.call_args.args[0].endswith("/attendance-codes/detail")
        with patch(f"{P_}.post_api_python", new=AsyncMock(return_value=_OK)) as p:
            r = c.put("/api/hr/parameter/attendance-codes/detail", params={"symbol": sym},
                      json={"description": "x", "attendance_status": "H"})
            assert r.status_code == 200 and p.call_args.kwargs["params"] == {"symbol": sym}
    with patch(f"{P_}.get_api_python", new=AsyncMock(return_value=_OK)) as g:
        for bad in ("", "A;DROP", "TOO-LONG-CODE", "a\\b", "<x>"):
            assert c.get("/api/hr/parameter/attendance-codes/detail", params={"symbol": bad}).status_code == 422
        assert c.get("/api/hr/parameter/attendance-codes/detail").status_code == 422
        g.assert_not_called()


def test_upload_rejects_bad_ext_magic_and_size():
    c = _client(ALL_MENUS)
    url = "/api/hr/master/positions/STAFF/jobdesk"
    with patch(f"{C}.post_multipart_api_python", new=AsyncMock(return_value=_OK)) as up:
        r = c.post(url, files={"file": ("evil.exe", PDF, "application/pdf")})
        assert r.status_code == 415
        r = c.post(url, files={"file": ("a.pdf", b"MZ\x90 not pdf", "application/pdf")})
        assert r.status_code == 415
        r = c.post(url, files={"file": ("a.pdf", b"", "application/pdf")})
        assert r.status_code == 422
        with patch(f"{C}.JOBDESK_MAX_BYTES", 1024):
            r = c.post(url, files={"file": ("a.pdf", PDF + b"0" * 2048, "application/pdf")})
            assert r.status_code == 413
        up.assert_not_called()


def test_upload_forwards_sanitized_name_and_session_actor():
    c = _client(ALL_MENUS)
    with patch(f"{C}.post_multipart_api_python", new=AsyncMock(return_value=_OK)) as up:
        r = c.post(
            "/api/hr/master/work-unit-positions/IT/STAFF/jobdesk",
            files={"file": ("../../etc/passwd.PDF", PDF, "application/pdf")},
        )
        assert r.status_code == 200
        kw = up.call_args.kwargs
        assert kw["filename"] == "jobdesk.pdf"
        assert kw["data"] == {"updated_by": "U1"}
        assert kw["file_content"] == PDF
        assert up.call_args.args[0] == "/api/hr/master/work-unit-positions/IT/STAFF/jobdesk"


def test_download_sets_safe_headers_and_whitelists_media_type():
    c = _client(ALL_MENUS)
    up = httpx.Response(
        200,
        content=PDF,
        headers={"content-type": "text/html", "content-disposition": "inline; filename=x.html"},
    )
    with patch(f"{C}.stream_api_python", new=AsyncMock(return_value=up)):
        r = c.get("/api/hr/master/positions/STAFF/jobdesk")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/octet-stream")
    assert r.headers["content-disposition"].startswith("attachment")
    assert r.headers["x-content-type-options"] == "nosniff"
    pdf = httpx.Response(200, content=PDF, headers={"content-type": "application/pdf", "content-disposition": 'attachment; filename="jobdesk-STAFF.pdf"'})
    with patch(f"{C}.stream_api_python", new=AsyncMock(return_value=pdf)):
        r = c.get("/api/hr/master/positions/STAFF/jobdesk")
    assert r.headers["content-type"] == "application/pdf"
    nf = httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "File tidak ditemukan."}, "meta": {}})
    with patch(f"{C}.stream_api_python", new=AsyncMock(return_value=nf)):
        assert c.get("/api/hr/master/positions/STAFF/jobdesk").status_code == 404


# ── Pemetaan login ↔ karyawan di appadmin/users (K7) ──────────────────────────

ADM_MENUS = _menus(**{"appadmin.users": ("view",), "appadmin.users.edit": ("view", "edit")})
_AD = "app.modules.appadmin.admin"


def test_employee_mapping_requires_admin_role():
    c = _client(ADM_MENUS, {**_SESSION, "roles": ["SPVADM"]})
    with patch(f"{_AD}.post_api_python", new=AsyncMock(return_value=_OK)) as p, \
         patch(f"{_AD}.get_api_python", new=AsyncMock(return_value=_OK)):
        r = c.put("/api/appadmin/users/BUDI/employee", json={"employee_id": "E1"})
        assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN_ADMIN_ONLY"
        r = c.delete("/api/appadmin/users/BUDI/employee")
        assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN_ADMIN_ONLY"
        p.assert_not_called()


def test_employee_mapping_blocks_self_change():
    c = _client(ADM_MENUS)  # session user_id = U1, ADM
    with patch(f"{_AD}.post_api_python", new=AsyncMock(return_value=_OK)) as p:
        for r in (
            c.put("/api/appadmin/users/u1/employee", json={"employee_id": "E1"}),
            c.delete("/api/appadmin/users/U1/employee"),
        ):
            assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN_SELF_CHANGE"
        p.assert_not_called()


def test_employee_mapping_admin_forwards_with_session_actor():
    c = _client(ADM_MENUS)
    with patch(f"{_AD}.post_api_python", new=AsyncMock(return_value=_OK)) as p:
        r = c.put("/api/appadmin/users/budi/employee", json={"employee_id": "E1", "updated_by": "HACKER"})
        assert r.status_code == 200
        assert p.call_args.args[0] == "/api/appadmin/users/BUDI/employee"
        assert p.call_args.kwargs["json_body"] == {"employee_id": "E1", "updated_by": "U1"}
        c.delete("/api/appadmin/users/budi/employee")
        assert p.call_args.kwargs["json_body"] == {"employee_id": None, "updated_by": "U1"}
        assert c.put("/api/appadmin/users/budi/employee", json={"employee_id": "E1; DROP"}).status_code == 422


def test_employee_mapping_menu_gate():
    # tanpa appadmin.users.edit
    c = _client(_menus(**{"appadmin.users": ("view",)}))
    with patch(f"{_AD}.post_api_python", new=AsyncMock(return_value=_OK)) as p, \
         patch(f"{_AD}.get_api_python", new=AsyncMock(return_value=_OK)) as g:
        assert c.put("/api/appadmin/users/BUDI/employee", json={"employee_id": "E1"}).status_code == 403
        assert c.delete("/api/appadmin/users/BUDI/employee").status_code == 403
        assert c.get("/api/appadmin/users/lookup/employees").status_code == 403
        assert c.get("/api/appadmin/users/BUDI/employee").status_code == 200
        p.assert_not_called()
        assert g.call_count == 1
    assert _client([]).get("/api/appadmin/users/BUDI/employee").status_code == 403
