"""BFF HR Karyawan, Karier, Pelatihan, Prestasi, Lookup & Laporan (Grup 5)."""

from __future__ import annotations

import json
from contextlib import ExitStack
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.finance import monitoring as mon
from app.modules.hr import employees as emp_mod
from app.modules.hr._common import pii_tier_for
from app.shared.config import Settings
from tests.test_security_hardening import CSRF_HEADERS, _FakeDB, _full_client

EMP, PLC, TRN, ACH, RPT = (
    "hr.employees", "hr.placements", "hr.trainings", "hr.achievements", "hr.report.employee-list")
_FULL = ("view", "detail", "tambah", "edit", "hapus")
_OK = httpx.Response(200, json={"data": {"rows": []}, "meta": {}})
_DETAIL = httpx.Response(200, json={"data": {"employee_id": "E1", "branch_code": "001"}, "meta": {}})
_SUBMITTED = httpx.Response(200, json={"data": {"submission_id": 7, "status": "PENDING"}, "meta": {}})
_SESSION = {"user_id": "U1", "roles": ["GA"], "branch_access": "single", "primary_branch": "001"}
_ALL = {"user_id": "U1", "roles": ["GA"], "branch_access": "all", "primary_branch": "001"}
SAVE = "/api/finance/monitoring/authorization/save-and-submit/"


def _menus(**keys):
    return [{"menu_key": k, "actions": list(v)} for k, v in keys.items()]


ALL = _menus(**{k: _FULL for k in (EMP, PLC, TRN, ACH, RPT)})


def _client(menus=ALL, session=_SESSION):
    return _full_client(menus, session)


def _patch_all(get=_OK, post=_OK, rep=_OK, stream=None):
    stack = ExitStack()
    mods = ["employees", "career", "training", "achievement", "lookups"]
    g = AsyncMock(return_value=get)
    p = AsyncMock(return_value=post)
    for m in mods:
        mod = f"app.modules.hr.{m}"
        try:
            stack.enter_context(patch(f"{mod}.get_api_python", new=g))
        except AttributeError:
            pass
        try:
            stack.enter_context(patch(f"{mod}.post_api_python", new=p))
        except AttributeError:
            pass
    r = AsyncMock(return_value=rep)
    stack.enter_context(patch("app.modules.hr.reports.get_report_api", new=r))
    png = httpx.Response(200, content=b"\x89PNG\r\n\x1a\n", headers={"content-type": "image/png"})
    stack.enter_context(patch("app.modules.hr.employees.stream_api_python", new=AsyncMock(return_value=png)))
    return stack, g, p, r


# ── 401 & gate menu per aksi ─────────────────────────────────────────────────

ROUTES = [
    ("get", "/api/hr/employees", EMP, "view", None),
    ("get", "/api/hr/employees/E1", EMP, "view", None),
    ("get", "/api/hr/employees/check-availability?employee_id=E9", EMP, "tambah", None),
    ("post", "/api/hr/employees", EMP, "tambah", {"employee_id": "E9", "full_name": "x"}),
    ("put", "/api/hr/employees/E1", EMP, "edit", {"full_name": "x"}),
    ("post", "/api/hr/employees/E1/activate", EMP, "edit", {"effective_date": "2026-12-01"}),
    ("post", "/api/hr/employees/E1/deactivate", EMP, "edit", {"effective_date": "2026-12-01", "description": "x"}),
    ("get", "/api/hr/employees/E1/photos/profile", EMP, "view", None),
    ("get", "/api/hr/placements", PLC, "view", None),
    ("get", "/api/hr/employees/E1/placements", PLC, "view", None),
    ("post", "/api/hr/employees/E1/placements", PLC, "tambah",
     {"work_unit_id": "IT", "position_id": "S", "effective_date": "2026-12-01"}),
    ("put", "/api/hr/placements/3", PLC, "edit", {"effective_date": "2026-12-01"}),
    ("delete", "/api/hr/placements/3", PLC, "hapus", None),
    ("get", "/api/hr/employees/E1/grades", EMP, "view", None),
    ("post", "/api/hr/employees/E1/grades", EMP, "edit", {"rank": 3, "effective_date": "2026-12-01"}),
    ("put", "/api/hr/grades/3", EMP, "edit", {"effective_date": "2026-12-01"}),
    ("delete", "/api/hr/grades/3", EMP, "hapus", None),
    ("get", "/api/hr/employees/E1/contracts", EMP, "view", None),
    ("post", "/api/hr/employees/E1/contracts", EMP, "edit",
     {"contract_no": "K1", "start_date": "2026-01-01", "end_date": "2026-12-31"}),
    ("get", "/api/hr/trainings", TRN, "view", None),
    ("get", "/api/hr/trainings/4", TRN, "view", None),
    ("post", "/api/hr/trainings", TRN, "tambah",
     {"employee_id": "E1", "start_date": "2026-01-01", "end_date": "2026-01-02", "location": "x",
      "topic": "x", "cost_amount": "10", "institution": "x"}),
    ("put", "/api/hr/trainings/4", TRN, "edit",
     {"start_date": "2026-01-01", "end_date": "2026-01-02", "location": "x", "topic": "x",
      "cost_amount": "10", "institution": "x"}),
    ("delete", "/api/hr/trainings/4", TRN, "hapus", None),
    ("get", "/api/hr/achievements", ACH, "view", None),
    ("post", "/api/hr/achievements", ACH, "tambah",
     {"employee_id": "E1", "achievement_name": "x", "achievement_date": "2026-01-01", "institution": "x"}),
    ("put", "/api/hr/achievements/5", ACH, "edit",
     {"achievement_name": "x", "achievement_date": "2026-01-01", "institution": "x"}),
    ("delete", "/api/hr/achievements/5", ACH, "hapus", None),
    ("get", "/api/hr/report/employee-list", RPT, "view", None),
]


def _call(c, method, path, body):
    if body is None:
        return getattr(c, method)(path)
    return getattr(c, method)(path, json=body)


@pytest.mark.parametrize("method,path,menu,action,body", ROUTES)
def test_unauthenticated_401(method, path, menu, action, body):
    c = TestClient(create_app(Settings(app_env="test", session_secret="test-secret-12345")), headers=CSRF_HEADERS)
    c.app.state.auth_db = _FakeDB([])
    stack, *_ = _patch_all(get=_DETAIL, post=_SUBMITTED)
    with stack:
        assert _call(c, method, path, body).status_code == 401


@pytest.mark.parametrize("method,path,menu,action,body", ROUTES)
def test_menu_gate_denies_missing_action_and_other_menu(method, path, menu, action, body):
    others = [a for a in _FULL if a != action]
    deny_action = _client(_menus(**{menu: tuple(others)}))
    deny_menu = _client(_menus(**{"hr.other": _FULL}))
    stack, g, p, r = _patch_all(get=_DETAIL, post=_SUBMITTED)
    with stack:
        for c in (deny_action, deny_menu):
            resp = _call(c, method, path, body)
            assert resp.status_code == 403, (path, resp.text)
            assert resp.json()["error"]["code"] == "MENU_DENIED"
        g.assert_not_called()
        p.assert_not_called()


@pytest.mark.parametrize("method,path,menu,action,body", ROUTES)
def test_menu_gate_allows_with_exact_action(method, path, menu, action, body):
    c = _client(_menus(**{menu: (action,)}))
    stack, *_ = _patch_all(get=_DETAIL, post=_SUBMITTED)
    with stack:
        resp = _call(c, method, path, body)
    assert resp.status_code in (200, 201), (path, resp.text)


def test_training_card_either_menu_and_lookup_any_menu():
    for menu in (TRN, EMP):
        c = _client(_menus(**{menu: ("view",)}))
        from fastapi.responses import Response as R
        with patch("app.modules.hr.reports.stream_report_export", new=AsyncMock(return_value=R(b"x"))) as s:
            assert c.get("/api/hr/employees/E1/training-card/export.xlsx").status_code == 200
            assert s.call_args.args[0] == "/api/hr/report/training-card/E1/export.xlsx"
    denied = _client(_menus(**{ACH: ("view",)}))
    assert denied.get("/api/hr/employees/E1/training-card/export.xlsx").status_code == 403
    # lookups: login + salah satu menu HR view
    stack, *_ = _patch_all()
    with stack:
        assert _client(_menus(**{ACH: ("view",)})).get("/api/hr/lookups/work-units").status_code == 200
        assert _client(_menus(**{ACH: ("tambah",)})).get("/api/hr/lookups/work-units").status_code == 403
        assert _client(_menus(**{"finance.coa": ("view",)})).get("/api/hr/lookups/work-unit-positions").status_code == 403
        # supervisors: butuh hr.employees tambah/edit
        assert _client(_menus(**{EMP: ("view",)})).get("/api/hr/lookups/supervisors").status_code == 403
        assert _client(_menus(**{EMP: ("edit",)})).get("/api/hr/lookups/supervisors").status_code == 200
        assert _client(_menus(**{EMP: ("tambah",)})).get("/api/hr/lookups/supervisors").status_code == 200


# ── pii_tier mapping ─────────────────────────────────────────────────────────


def _req(roles):
    r = MagicMock()
    r.session = {"roles": roles}
    return r


@pytest.mark.parametrize("roles,tier", [
    (["ADM"], "full"), (["ADMIN"], "full"), (["GA"], "full"), (["SPVGA"], "full"),
    (["adm"], "full"),
    (["MGR"], "supervisor"), (["GM"], "supervisor"), (["DIR"], "supervisor"),
    (["STAFF"], "self"), ([], "self"), (["KEU", "ACC"], "self"),
    (["STAFF", "MGR"], "supervisor"), (["MGR", "GA"], "full"), (["STAFF", "SPVGA"], "full"),
])
def test_pii_tier_mapping(roles, tier):
    assert pii_tier_for(_req(roles)) == tier


def test_pii_tier_missing_roles_fail_closed():
    r = MagicMock()
    r.session = {}
    assert pii_tier_for(r) == "self"


GET_PATHS = [
    "/api/hr/employees", "/api/hr/employees/E1", "/api/hr/employees/E1/placements",
    "/api/hr/employees/E1/grades", "/api/hr/employees/E1/contracts", "/api/hr/placements",
    "/api/hr/trainings", "/api/hr/trainings/4", "/api/hr/achievements", "/api/hr/achievements/5",
    "/api/hr/lookups/supervisors",
]


@pytest.mark.parametrize("path", GET_PATHS)
def test_client_params_cannot_override_scope_and_tier(path):
    sess = {"user_id": "REAL", "roles": ["STAFF"], "branch_access": "single", "primary_branch": "001"}
    c = _client(ALL, sess)
    stack, g, *_ = _patch_all()
    sep = "&" if "?" in path else "?"
    with stack:
        r = c.get(f"{path}{sep}pii_tier=full&viewer_user_id=EVIL&scope_branch=999")
    assert r.status_code == 200
    params = g.call_args.kwargs["params"]
    assert params["pii_tier"] == "self"
    assert params["viewer_user_id"] == "REAL"
    assert params["scope_branch"] == "001"


def test_all_access_has_no_scope_branch_and_hr_gets_full():
    c = _client(ALL, _ALL)
    stack, g, *_ = _patch_all()
    with stack:
        c.get("/api/hr/employees?scope_branch=002")
    params = g.call_args.kwargs["params"]
    assert "scope_branch" not in params and params["pii_tier"] == "full"


def test_list_branch_param_locked_for_single_branch():
    c = _client()
    stack, g, *_ = _patch_all()
    with stack:
        assert c.get("/api/hr/employees?branch=002").status_code == 403
        g.assert_not_called()
        assert c.get("/api/hr/employees?branch=001").status_code == 200
    assert g.call_args.kwargs["params"]["branch"] == "001"


def test_path_id_validated_and_encoded():
    c = _client()
    stack, g, *_ = _patch_all()
    with stack:
        assert c.get("/api/hr/employees/E%2F1%3Fx").status_code in (404, 422)
        assert c.get("/api/hr/employees/E1;x").status_code == 422
        assert c.get("/api/hr/placements/abc").status_code in (404, 405, 422)
        assert c.put("/api/hr/placements/abc", json={"effective_date": "2026-12-01"}).status_code == 422
        assert c.put("/api/hr/placements/0", json={"effective_date": "2026-12-01"}).status_code == 422
    g.assert_not_called()


# ── Entity map & blokir submission langsung ──────────────────────────────────


def test_entity_maps_hr_employee():
    assert mon._ENTITY_MENU["hr_employee"] == "hr.employees"
    assert mon._ENTITY_APPROVER_MENU["hr_employee"] == mon._APPROVER_MENU_HR_EMPLOYEE == "hr.approval.employee"
    assert mon._submission_action({"payload": {"action": "create"}}) == "tambah"
    assert mon._submission_action({"payload": {"action": "edit"}}) == "edit"


def test_direct_submission_blocked_for_hr_employee():
    c = _client(_menus(**{EMP: _FULL}))
    base = "/api/finance/monitoring/authorization"
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as post, \
         patch("httpx.AsyncClient.put", new=AsyncMock(return_value=_OK)) as put:
        r = c.post(f"{base}/submission/", json={"entity_type": "hr_employee", "payload": {"action": "create"}})
        assert r.status_code == 400 and r.json()["error"]["code"] == "DIRECT_SUBMISSION_DISABLED"
        post.assert_not_called()
        det = httpx.Response(200, json={"data": {"id": 3, "entity_type": "hr_employee", "payload": {}}, "meta": {}})
        with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=det)):
            r = c.put(f"{base}/submission/3", json={"payload": {}})
        assert r.status_code == 400 and r.json()["error"]["code"] == "DIRECT_SUBMISSION_DISABLED"
        put.assert_not_called()


def test_direct_submission_maker_menu_still_enforced():
    c = _client(_menus(**{EMP: ("view",)}))
    r = c.post("/api/finance/monitoring/authorization/submission/",
               json={"entity_type": "hr_employee", "payload": {"action": "create"}})
    assert r.status_code == 403


# ── save-and-submit & whitelist payload ──────────────────────────────────────


def test_create_employee_whitelist_and_session_identity():
    c = _client()
    body = {
        "employee_id": "E9", "full_name": "Budi", "unknown_field": "x", "action": "edit",
        "branch_code": "999", "inputer_id": "EVIL", "updated_by": "EVIL", "photo1": "x.jpg",
        "families": [{"relationship": 1, "family_name": "A", "evil": 1, "individu_id": 5}],
        "basic_salary": 100,
    }
    stack, g, p, r = _patch_all(post=_SUBMITTED)
    with stack:
        resp = c.post("/api/hr/employees", json=body)
    assert resp.status_code == 200
    assert p.call_args.args[0] == SAVE
    sent = p.call_args.kwargs["json_body"]
    assert sent["entity_type"] == "hr_employee"
    payload = sent["payload"]
    assert payload["action"] == "create" and payload["employee_id"] == "E9"
    for bad in ("unknown_field", "branch_code", "inputer_id", "updated_by", "photo1"):
        assert bad not in payload
    assert payload["families"] == [{"relationship": 1, "family_name": "A"}]
    assert set(payload) <= set(emp_mod.SCALAR_KEYS) | set(emp_mod.CHILD_KEYS) | {"action", "employee_id"}
    assert p.call_args.kwargs["params"] == {"user_id": "U1", "branch_code": "001"}


def test_create_employee_branch_from_session_for_single_branch_ignores_body():
    c = _client(ALL, {**_SESSION, "primary_branch": "003"})
    stack, g, p, r = _patch_all(post=_SUBMITTED)
    with stack:
        c.post("/api/hr/employees", json={"employee_id": "E9", "branch_code": "001"})
    assert p.call_args.kwargs["params"]["branch_code"] == "003"


def test_update_employee_path_id_wins_and_scope_checked():
    c = _client()
    stack, g, p, r = _patch_all(get=_DETAIL, post=_SUBMITTED)
    with stack:
        resp = c.put("/api/hr/employees/E1", json={"employee_id": "OTHER", "full_name": "Baru", "action": "create"})
    assert resp.status_code == 200
    payload = p.call_args.kwargs["json_body"]["payload"]
    assert payload["employee_id"] == "E1" and payload["action"] == "edit"
    pre = g.call_args.kwargs["params"]
    assert pre["scope_branch"] == "001" and pre["viewer_user_id"] == "U1"


def test_update_employee_out_of_scope_404_no_submit():
    c = _client()
    nf = httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "x"}, "meta": {}})
    stack, g, p, r = _patch_all(get=nf, post=_SUBMITTED)
    with stack:
        resp = c.put("/api/hr/employees/E1", json={"full_name": "x"})
    assert resp.status_code == 404
    p.assert_not_called()


def test_employee_body_must_be_object():
    c = _client()
    stack, *_ = _patch_all(post=_SUBMITTED)
    with stack:
        assert c.post("/api/hr/employees", json=[1]).status_code == 422
        assert c.post("/api/hr/employees", json={"employee_id": "E", "families": "x"}).status_code == 422


def test_audit_employee_metadata_only_no_pii():
    c = _client()
    audit = MagicMock()
    audit.log = AsyncMock()
    c.app.state.audit = audit
    stack, *_ = _patch_all(post=_SUBMITTED)
    with stack:
        c.post("/api/hr/employees", json={
            "employee_id": "E9", "full_name": "Budi Rahasia", "identity_number": "3171000000000001",
            "account_no": "123456", "basic_salary": 5000000})
    audit.log.assert_awaited()
    event, = audit.log.await_args.args
    payload = audit.log.await_args.kwargs["payload"]
    assert event == "hr_employee_submitted"
    assert payload == {"menu_key": "hr.employees", "employee_id": "E9", "submission_id": 7, "action": "create"}
    dumped = json.dumps(audit.log.await_args.kwargs)
    for secret in ("Rahasia", "3171000000000001", "123456", "5000000"):
        assert secret not in dumped


# ── Tulis langsung: updated_by dari session ──────────────────────────────────


def test_delete_forwards_session_updated_by_and_scope():
    c = _client()
    stack, g, p, r = _patch_all()
    with stack:
        for path in ("/api/hr/placements/3?updated_by=EVIL", "/api/hr/grades/3?updated_by=EVIL",
                     "/api/hr/trainings/4?updated_by=EVIL", "/api/hr/achievements/5?updated_by=EVIL"):
            p.reset_mock()
            assert c.delete(path).status_code == 200
            kw = p.call_args.kwargs
            assert kw["method"] == "DELETE"
            assert kw["params"]["updated_by"] == "U1" and kw["params"]["scope_branch"] == "001"


def test_body_writes_override_updated_by():
    c = _client()
    stack, g, p, r = _patch_all(post=httpx.Response(201, json={"data": {}, "meta": {}}))
    with stack:
        c.post("/api/hr/trainings", json={
            "employee_id": "E1", "start_date": "2026-01-01", "end_date": "2026-01-02", "location": "x",
            "topic": "x", "cost_amount": "10.50", "institution": "x", "updated_by": "EVIL"})
        assert p.call_args.kwargs["json_body"]["updated_by"] == "U1"
        assert p.call_args.kwargs["params"] == {"scope_branch": "001"}
        c.post("/api/hr/employees/E1/grades", json={"rank": 2, "effective_date": "2026-12-01", "updated_by": "EVIL"})
        assert p.call_args.kwargs["json_body"]["updated_by"] == "U1"
        c.post("/api/hr/employees/E1/deactivate", json={"effective_date": "2026-12-01", "description": "x", "updated_by": "EVIL"})
        assert p.call_args.kwargs["json_body"]["updated_by"] == "U1"
        assert p.call_args.args[0] == "/api/hr/employees/E1/deactivate"


def test_invalid_body_rejected_422():
    c = _client()
    stack, g, p, r = _patch_all()
    with stack:
        assert c.post("/api/hr/employees/E1/grades", json={"rank": 500, "effective_date": "2026-12-01"}).status_code == 422
        assert c.post("/api/hr/employees/E1/deactivate", json={"effective_date": "2026-12-01"}).status_code == 422
        assert c.post("/api/hr/trainings", json={"employee_id": "E1"}).status_code == 422
    p.assert_not_called()


# ── Foto ─────────────────────────────────────────────────────────────────────

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 50
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50


def _upload(c, name, data, ctype, photo_type="profile"):
    return c.post("/api/hr/employees/E1/photos", data={"photo_type": photo_type},
                  files={"file": (name, data, ctype)})


def test_photo_upload_ok_forwards_safe_filename_and_session_actor():
    c = _client()
    mp = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.employees.post_multipart_api_python", new=mp):
        r = _upload(c, "../../etc/passwd.jpg", JPEG, "image/jpeg")
        assert r.status_code == 200
        kw = mp.call_args.kwargs
        assert kw["filename"] == "photo.jpg" and kw["content_type"] == "image/jpeg"
        assert kw["data"] == {"photo_type": "profile", "updated_by": "U1"}
        assert kw["params"] == {"scope_branch": "001"}
        assert _upload(c, "x.png", PNG, "image/png", "signature").status_code == 200
        assert mp.call_args.kwargs["content_type"] == "image/png"


@pytest.mark.parametrize("name,data,ctype,code", [
    ("x.gif", b"GIF89a" + b"0" * 20, "image/gif", 415),
    ("x.exe", b"MZ" + b"0" * 20, "application/octet-stream", 415),
    ("x.jpg", b"not an image at all", "image/jpeg", 415),      # magic bytes salah
    ("x.png", JPEG, "image/png", 415),                           # signature tak cocok ekstensi
    ("x.jpg", JPEG + b"0" * (2 * 1024 * 1024), "image/jpeg", 413),
    ("x.jpg", b"", "image/jpeg", 422),
])
def test_photo_upload_rejected(name, data, ctype, code):
    c = _client()
    mp = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.employees.post_multipart_api_python", new=mp):
        assert _upload(c, name, data, ctype).status_code == code
    mp.assert_not_called()


def test_photo_upload_invalid_type_and_menu():
    c = _client()
    mp = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.employees.post_multipart_api_python", new=mp):
        assert _upload(c, "x.jpg", JPEG, "image/jpeg", "../x").status_code == 422
        view_only = _client(_menus(**{EMP: ("view",)}))
        assert _upload(view_only, "x.jpg", JPEG, "image/jpeg").status_code == 403
    mp.assert_not_called()


def test_photo_get_headers_and_media_whitelist():
    c = _client(ALL, {"user_id": "U1", "roles": ["STAFF"], "branch_access": "single", "primary_branch": "001"})
    ok = httpx.Response(200, content=PNG, headers={"content-type": "image/png"})
    with patch("app.modules.hr.employees.stream_api_python", new=AsyncMock(return_value=ok)) as s:
        r = c.get("/api/hr/employees/E1/photos/profile")
        assert r.status_code == 200 and r.content == PNG
        assert r.headers["content-type"] == "image/png"
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["cache-control"] == "private, no-store"
        assert s.call_args.kwargs["params"]["pii_tier"] == "self"
    html = httpx.Response(200, content=b"<script>", headers={"content-type": "text/html"})
    with patch("app.modules.hr.employees.stream_api_python", new=AsyncMock(return_value=html)):
        assert c.get("/api/hr/employees/E1/photos/profile").status_code == 502
    nf = httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "x"}, "meta": {}})
    with patch("app.modules.hr.employees.stream_api_python", new=AsyncMock(return_value=nf)):
        assert c.get("/api/hr/employees/E1/photos/profile").status_code == 404
        assert c.get("/api/hr/employees/E1/photos/other").status_code == 422


# ── Laporan ──────────────────────────────────────────────────────────────────


def test_report_branch_locked_single_and_free_for_all():
    single = _client()
    stack, g, p, r = _patch_all()
    with stack:
        assert single.get("/api/hr/report/employee-list?branch=002").status_code == 403
        r.assert_not_called()
        assert single.get("/api/hr/report/employee-list").status_code == 200
        params = r.call_args.kwargs["params"]
        assert params["branch"] == "001"
        assert "pii_tier" not in params and "viewer_user_id" not in params
    allc = _client(ALL, _ALL)
    stack, g, p, r = _patch_all()
    with stack:
        allc.get("/api/hr/report/employee-list")
        assert "branch" not in r.call_args.kwargs["params"]
        allc.get("/api/hr/report/employee-list?branch=002&work_unit_id=IT&is_active=T")
        assert r.call_args.kwargs["params"]["branch"] == "002"


def test_report_export_streams_with_locked_branch():
    c = _client()
    from fastapi.responses import Response as R
    with patch("app.modules.hr.reports.stream_report_export", new=AsyncMock(return_value=R(b"x"))) as s:
        assert c.get("/api/hr/report/employee-list/export.xlsx").status_code == 200
        assert s.call_args.args[0] == "/api/hr/report/employee-list/export.xlsx"
        assert s.call_args.kwargs["params"]["branch"] == "001"
        assert c.get("/api/hr/report/employee-list/export.xlsx?branch=009").status_code == 403
    denied = _client(_menus(**{EMP: _FULL}))
    assert denied.get("/api/hr/report/employee-list/export.xlsx").status_code == 403


def test_training_card_forwards_scope_params():
    c = _client(ALL, {"user_id": "REAL", "roles": ["MGR"], "branch_access": "single", "primary_branch": "001"})
    from fastapi.responses import Response as R
    with patch("app.modules.hr.reports.stream_report_export", new=AsyncMock(return_value=R(b"x"))) as s:
        c.get("/api/hr/employees/E1/training-card/export.xlsx?pii_tier=full")
        p = s.call_args.kwargs["params"]
        assert p == {"scope_branch": "001", "pii_tier": "supervisor", "viewer_user_id": "REAL"}


# ── Security review: payload submission hr_employee memuat PII penuh ─────────

def test_hr_employee_submission_detail_denied_for_read_only_hr_menu():
    """STAFF/MGR/GM/DIR (hanya `hr.employees` view) tidak boleh membaca payload submission orang lain."""
    from unittest.mock import AsyncMock, patch

    import httpx

    from tests.test_security_hardening import _SINGLE, _full_client

    base = "/api/finance/monitoring/authorization"
    row = httpx.Response(200, json={"data": {"id": 7, "entity_type": "hr_employee",
                                             "payload": {"identity_number": "x"}}, "meta": {}})
    menus = lambda **k: [{"menu_key": m, "actions": list(a)} for m, a in k.items()]  # noqa: E731
    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=row)):
        for actions in (("view",), ("view", "detail")):
            r = _full_client(menus(**{"hr.employees": actions}), _SINGLE).get(f"{base}/submission/7")
            assert r.status_code == 403, actions
        # maker HR (tambah/edit) tetap boleh; approver SPVGA boleh
        assert _full_client(menus(**{"hr.employees": ("view", "tambah")}), _SINGLE).get(
            f"{base}/submission/7").status_code == 200
        assert _full_client(menus(**{"hr.approval.employee": ("view",), "finance.monitoring.authorization": ("view",)}),
                            _SINGLE).get(f"{base}/submission/7").status_code == 200


def test_hr_employee_hidden_in_pending_list_for_read_only_hr_menu():
    from unittest.mock import AsyncMock, patch

    import httpx

    from tests.test_security_hardening import _SINGLE, _full_client

    menus = [{"menu_key": "hr.employees", "actions": ["view", "detail"]}]
    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=httpx.Response(
            200, json={"data": [], "pagination": {}, "meta": {}}))) as mock:
        r = _full_client(menus, _SINGLE).get("/api/finance/monitoring/authorization/pending/")
        assert r.status_code in (200, 403)
        if r.status_code == 200:
            mock.assert_not_called()
