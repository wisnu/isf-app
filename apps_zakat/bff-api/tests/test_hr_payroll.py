"""BFF HR Penggajian (Grup 7): gate menu per endpoint+aksi, scope cabang, whitelist payload save-and-submit,
audit tanpa nominal, blokir submission langsung, RBAC per `kind`, tier PII."""

from __future__ import annotations

import json
from contextlib import ExitStack
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.responses import Response as FResponse
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.finance import monitoring as mon
from app.modules.hr.payroll import payroll_tier_for
from app.shared.config import Settings
from tests.test_security_hardening import CSRF_HEADERS, _FakeDB, _full_client

G, I, S, V, SL, RC = (
    "hr.payroll.parameter-groups", "hr.payroll.parameters", "hr.payroll.schemes",
    "hr.payroll.variables", "hr.payroll.slips", "hr.report.payroll-recap")
_FULL = ("view", "detail", "tambah", "edit", "hapus")
_OK = httpx.Response(200, json={"data": {"rows": []}, "meta": {}})
_EMP = httpx.Response(200, json={"data": {"employee_id": "E1", "branch_code": "001"}, "meta": {}})
_SUBMITTED = httpx.Response(200, json={"data": {"submission_id": 7, "status": "PENDING"}, "meta": {}})
_SESSION = {"user_id": "U1", "roles": ["ADM"], "branch_access": "single", "primary_branch": "001"}
_ALL = {"user_id": "U1", "roles": ["ADM"], "branch_access": "all", "primary_branch": "001"}
SAVE = "/api/finance/monitoring/authorization/save-and-submit/"
BASE = "/api/finance/monitoring/authorization"


def _menus(**keys):
    return [{"menu_key": k, "actions": list(v)} for k, v in keys.items()]


ALL = _menus(**{k: _FULL for k in (G, I, S, V, SL, RC)})


def _client(menus=ALL, session=_SESSION):
    return _full_client(menus, session)


def _patch_all(get=_OK, post=_OK, rep=_OK):
    stack = ExitStack()
    g = AsyncMock(return_value=get)
    p = AsyncMock(return_value=post)
    stack.enter_context(patch("app.modules.hr.payroll.get_api_python", new=g))
    stack.enter_context(patch("app.modules.hr.payroll.post_api_python", new=p))
    r = AsyncMock(return_value=rep)
    stack.enter_context(patch("app.modules.hr.payroll.get_report_api", new=r))
    s = AsyncMock(return_value=FResponse(b"x"))
    stack.enter_context(patch("app.modules.hr.payroll.stream_report_export", new=s))
    return stack, g, p, r, s


GRP = {"parameter_group_id": "G1", "description": "Tunjangan"}
ITM = {"parameter_group_id": "G1", "parameter_name": "Pulsa", "description": "M", "item_type": "F",
       "default_value": 100, "period": "B", "default_formula": None, "is_active": "T"}
SCH = {"scheme_name": "Skema", "position_id": "P1", "is_active": "T",
       "items": [{"item_id": 1, "item_name": "Gaji", "description": "M", "item_type": "F",
                  "item_value": 10, "formula": "GP*2", "is_active": "T"}]}
VAR = {"code": "UM", "value": 15000, "description": "Uang makan"}
SLIP = {"employee_id": "E1", "salary_scheme_id": 3, "month_period": 1, "year_period": 2026,
        "description": "x", "items": [{"salary_item_scheme_id": 1, "item_name": "Gaji", "direction": "M",
                                       "item_value": 10, "is_active": "T"}]}

ROUTES = [
    ("get", "/api/hr/payroll/parameter-groups", G, "view", None),
    ("post", "/api/hr/payroll/parameter-groups", G, "tambah", GRP),
    ("put", "/api/hr/payroll/parameter-groups/G1", G, "edit", GRP),
    ("delete", "/api/hr/payroll/parameter-groups/G1", G, "hapus", None),
    ("get", "/api/hr/payroll/parameters", I, "view", None),
    ("post", "/api/hr/payroll/parameters", I, "tambah", ITM),
    ("put", "/api/hr/payroll/parameters/5", I, "edit", ITM),
    ("patch", "/api/hr/payroll/parameters/5/status", I, "edit", {"is_active": "F"}),
    ("delete", "/api/hr/payroll/parameters/5", I, "hapus", None),
    ("get", "/api/hr/payroll/schemes", S, "view", None),
    ("get", "/api/hr/payroll/schemes/5", S, "detail", None),
    ("post", "/api/hr/payroll/schemes", S, "tambah", SCH),
    ("put", "/api/hr/payroll/schemes/5", S, "edit", SCH),
    ("patch", "/api/hr/payroll/schemes/5/status", S, "edit", {"is_active": "F"}),
    ("delete", "/api/hr/payroll/schemes/5", S, "hapus", None),
    ("get", "/api/hr/payroll/variables", V, "view", None),
    ("post", "/api/hr/payroll/variables", V, "tambah", VAR),
    ("put", "/api/hr/payroll/variables/UM", V, "edit", VAR),
    ("delete", "/api/hr/payroll/variables/UM", V, "hapus", None),
    ("get", "/api/hr/payroll/slips/lookups/employees", SL, "tambah", None),
    ("get", "/api/hr/payroll/slips/lookups/schemes?position_id=P1", SL, "tambah", None),
    ("post", "/api/hr/payroll/slips/calculate-preview", SL, "tambah",
     {"employee_id": "E1", "salary_scheme_id": 3, "month_period": 1, "year_period": 2026}),
    ("get", "/api/hr/payroll/slips", SL, "view", None),
    ("post", "/api/hr/payroll/slips", SL, "tambah", SLIP),
    ("get", "/api/hr/payroll/slips/9", SL, "detail", None),
    ("get", "/api/hr/payroll/slips/9/export.xlsx", SL, "detail", None),
    ("get", "/api/hr/report/payroll-recap?month=1&year=2026", RC, "view", None),
    ("get", "/api/hr/report/payroll-recap/export.xlsx?month=1&year=2026", RC, "view", None),
]


def _call(c, method, path, body):
    if body is None:
        return getattr(c, method)(path)
    return getattr(c, method)(path, json=body)


@pytest.mark.parametrize("method,path,menu,action,body", ROUTES)
def test_unauthenticated_401(method, path, menu, action, body):
    c = TestClient(create_app(Settings(app_env="test", session_secret="test-secret-12345")), headers=CSRF_HEADERS)
    c.app.state.auth_db = _FakeDB([])
    stack, *_ = _patch_all(get=_EMP, post=_SUBMITTED)
    with stack:
        assert _call(c, method, path, body).status_code == 401


@pytest.mark.parametrize("method,path,menu,action,body", ROUTES)
def test_menu_gate_denies_missing_action_and_other_menu(method, path, menu, action, body):
    others = [a for a in _FULL if a != action]
    deny_action = _client(_menus(**{menu: tuple(others)}))
    deny_menu = _client(_menus(**{"hr.other": _FULL}))
    stack, g, p, r, s = _patch_all(get=_EMP, post=_SUBMITTED)
    with stack:
        for c in (deny_action, deny_menu):
            resp = _call(c, method, path, body)
            assert resp.status_code == 403, (path, resp.text)
            assert resp.json()["error"]["code"] == "MENU_DENIED"
        for m in (g, p, r, s):
            m.assert_not_called()


@pytest.mark.parametrize("method,path,menu,action,body", ROUTES)
def test_menu_gate_allows_with_exact_action(method, path, menu, action, body):
    c = _client(_menus(**{menu: (action,)}))
    stack, *_ = _patch_all(get=_EMP, post=_SUBMITTED)
    with stack:
        resp = _call(c, method, path, body)
    assert resp.status_code in (200, 201), (path, resp.text)


# ── Route order & path param ─────────────────────────────────────────────────


def test_static_slip_paths_registered_before_dynamic():
    from app.modules.hr import payroll

    paths = [r.path for r in payroll.router.routes]
    for static in ("/payroll/slips/lookups/employees", "/payroll/slips/lookups/schemes",
                   "/payroll/slips/calculate-preview"):
        assert paths.index(f"/api/hr{static}") < paths.index("/api/hr/payroll/slips/{slip_id}")


def test_path_params_validated_and_encoded():
    c = _client()
    stack, g, p, r, s = _patch_all()
    with stack:
        assert c.get("/api/hr/payroll/slips/abc").status_code == 422
        assert c.get("/api/hr/payroll/slips/0").status_code == 422
        assert c.put("/api/hr/payroll/variables/A%2FB", json=VAR).status_code in (404, 422)
        assert c.put("/api/hr/payroll/variables/AAAAAAAAAAA", json=VAR).status_code == 422
        assert c.delete("/api/hr/payroll/parameter-groups/G1;x").status_code == 422
    g.assert_not_called()
    p.assert_not_called()


# ── Tier PII, scope & override param klien ───────────────────────────────────


def _req(roles):
    r = MagicMock()
    r.session = {"roles": roles}
    return r


@pytest.mark.parametrize("roles,tier", [
    (["ADM"], "full"), (["ADMIN"], "full"), (["GA"], "full"), (["SPVGA"], "full"),
    (["SPVKEU"], "full"), (["SPVADM"], "full"), (["spvga"], "full"),
    (["STAFF"], "self"), (["MGR"], "self"), (["DIR"], "self"), ([], "self"), (["KEU", "ACC"], "self"),
    (["STAFF", "SPVKEU"], "full"),
])
def test_pii_tier_mapping(roles, tier):
    assert payroll_tier_for(_req(roles)) == tier


def test_pii_tier_missing_roles_fail_closed():
    r = MagicMock()
    r.session = {}
    assert payroll_tier_for(r) == "self"


@pytest.mark.parametrize("path", [
    "/api/hr/payroll/slips", "/api/hr/payroll/slips/9", "/api/hr/payroll/slips/lookups/employees",
])
def test_client_params_cannot_override_scope_and_tier(path):
    sess = {"user_id": "REAL", "roles": ["STAFF"], "branch_access": "single", "primary_branch": "001"}
    c = _client(_menus(**{SL: _FULL}), sess)
    stack, g, *_ = _patch_all()
    sep = "&" if "?" in path else "?"
    # lookups butuh 'tambah' → STAFF dg menu penuh pada uji ini hanya untuk mengisolasi override param
    with stack:
        r = c.get(f"{path}{sep}pii_tier=full&viewer_user_id=EVIL&scope_branch=999")
    assert r.status_code == 200
    params = g.call_args.kwargs["params"]
    assert params["pii_tier"] == "self" and params["viewer_user_id"] == "REAL" and params["scope_branch"] == "001"


def test_all_access_hr_has_no_scope_branch_and_full_tier():
    c = _client(ALL, _ALL)
    stack, g, *_ = _patch_all()
    with stack:
        c.get("/api/hr/payroll/slips?scope_branch=002")
    params = g.call_args.kwargs["params"]
    assert "scope_branch" not in params and params["pii_tier"] == "full"


def test_slip_list_branch_filter_locked_for_single_branch():
    c = _client()
    stack, g, *_ = _patch_all()
    with stack:
        assert c.get("/api/hr/payroll/slips?branch_code=002").status_code == 403
        g.assert_not_called()
        assert c.get("/api/hr/payroll/slips?branch_code=001&month=2&year=2026").status_code == 200
    params = g.call_args.kwargs["params"]
    assert params["branch_code"] == "001" and params["month"] == 2 and params["year"] == 2026


def test_slip_export_passes_session_scope_to_report_api():
    sess = {"user_id": "REAL", "roles": ["STAFF"], "branch_access": "single", "primary_branch": "001"}
    c = _client(ALL, sess)
    stack, g, p, r, s = _patch_all()
    with stack:
        assert c.get("/api/hr/payroll/slips/9/export.xlsx?pii_tier=full&scope_branch=9").status_code == 200
    assert s.call_args.args[0] == "/api/hr/payroll/slips/9/export.xlsx"
    assert s.call_args.kwargs["params"] == {"scope_branch": "001", "pii_tier": "self", "viewer_user_id": "REAL"}


# ── Laporan rekap ────────────────────────────────────────────────────────────


def test_recap_requires_month_year_and_validates():
    c = _client()
    stack, g, p, r, s = _patch_all()
    with stack:
        assert c.get("/api/hr/report/payroll-recap").status_code == 422
        assert c.get("/api/hr/report/payroll-recap?month=13&year=2026").status_code == 422
        assert c.get("/api/hr/report/payroll-recap/export.xlsx?month=1").status_code == 422
    r.assert_not_called()
    s.assert_not_called()


def test_recap_branch_scope_single_vs_all():
    stack, g, p, r, s = _patch_all()
    with stack:
        c = _client()
        assert c.get("/api/hr/report/payroll-recap?month=1&year=2026&branch_code=002").status_code == 403
        assert c.get("/api/hr/report/payroll-recap/export.xlsx?month=1&year=2026&branch_code=002").status_code == 403
        r.assert_not_called()
        s.assert_not_called()
        assert c.get("/api/hr/report/payroll-recap?month=1&year=2026").status_code == 200
        assert r.call_args.kwargs["params"]["branch"] == "001"  # dikunci ke primary_branch
        assert c.get("/api/hr/report/payroll-recap/export.xlsx?month=1&year=2026").status_code == 200
        assert s.call_args.kwargs["params"]["branch"] == "001"
        ca = _client(ALL, _ALL)
        ca.get("/api/hr/report/payroll-recap?month=1&year=2026")
        assert "branch" not in r.call_args.kwargs["params"]
        ca.get("/api/hr/report/payroll-recap?month=1&year=2026&branch_code=002&work_unit=WU")
        assert r.call_args.kwargs["params"]["branch"] == "002" and r.call_args.kwargs["params"]["work_unit"] == "WU"
        ca.get("/api/hr/report/payroll-recap/export.xlsx?month=1&year=2026&branch_code=002")
        assert s.call_args.args[0] == "/api/hr/report/payroll-recap/export.xlsx"


# ── Payload save-and-submit (whitelist, session identity) ────────────────────


def _sent(p):
    return p.call_args.kwargs["json_body"]


def test_group_create_whitelist_and_session_identity():
    c = _client()
    body = {**GRP, "evil": 1, "created_by": "EVIL", "branch_code": "999", "action": "delete", "kind": "item"}
    stack, g, p, *_ = _patch_all(post=_SUBMITTED)
    with stack:
        assert c.post("/api/hr/payroll/parameter-groups", json=body).status_code == 200
    assert p.call_args.args[0] == SAVE
    sent = _sent(p)
    assert sent["entity_type"] == "hr_payroll_param" and sent["module"] == "hr"
    assert sent["payload"] == {"kind": "group", "action": "create", "target_id": None, "data": GRP}
    assert p.call_args.kwargs["params"] == {"user_id": "U1", "branch_code": "001"}


def test_group_update_path_id_wins_over_body():
    c = _client()
    stack, g, p, *_ = _patch_all(post=_SUBMITTED)
    with stack:
        c.put("/api/hr/payroll/parameter-groups/GP9", json={**GRP, "parameter_group_id": "OTHER"})
    pl = _sent(p)["payload"]
    assert pl["target_id"] == "GP9" and pl["data"]["parameter_group_id"] == "GP9" and pl["action"] == "edit"


@pytest.mark.parametrize("method,path,menu,kind,action,body,target,data", [
    ("delete", "/api/hr/payroll/parameter-groups/G1", G, "group", "delete", None, "G1", {}),
    ("post", "/api/hr/payroll/parameters", I, "item", "create", ITM, None, ITM),
    ("patch", "/api/hr/payroll/parameters/5/status", I, "item", "set_status", {"is_active": "F", "x": 1}, 5,
     {"is_active": "F"}),
    ("delete", "/api/hr/payroll/parameters/5", I, "item", "delete", None, 5, {}),
    ("put", "/api/hr/payroll/schemes/5", S, "scheme", "edit", {**SCH, "evil": 1}, 5, SCH),
    ("patch", "/api/hr/payroll/schemes/5/status", S, "scheme", "set_status", {"is_active": "T"}, 5,
     {"is_active": "T"}),
    ("delete", "/api/hr/payroll/schemes/5", S, "scheme", "delete", None, 5, {}),
    ("put", "/api/hr/payroll/variables/UM", V, "variable", "edit", {**VAR, "code": "EVIL"}, "UM", VAR),
    ("delete", "/api/hr/payroll/variables/UM", V, "variable", "delete", None, "UM", {}),
])
def test_param_payload_shape(method, path, menu, kind, action, body, target, data):
    c = _client()
    stack, g, p, *_ = _patch_all(post=_SUBMITTED)
    with stack:
        assert _call(c, method, path, body).status_code == 200
    payload = _sent(p)["payload"]
    assert payload == {"kind": kind, "action": action, "target_id": target, "data": data}


@pytest.mark.parametrize("path,body", [
    ("/api/hr/payroll/parameters", {**ITM, "default_value": -1}),
    ("/api/hr/payroll/parameters", {**ITM, "default_formula": "x" * 201}),
    ("/api/hr/payroll/parameters", {**ITM, "description": "X"}),
    ("/api/hr/payroll/parameters", {**ITM, "item_type": "Z"}),
    ("/api/hr/payroll/parameter-groups", {"parameter_group_id": "G" * 21, "description": "x"}),
    ("/api/hr/payroll/schemes", {**SCH, "items": SCH["items"] * 61}),
    ("/api/hr/payroll/variables", {**VAR, "code": "A" * 11}),
    ("/api/hr/payroll/variables", {**VAR, "value": "NaN"}),
])
def test_param_validation_422_no_submit(path, body):
    c = _client()
    stack, g, p, *_ = _patch_all(post=_SUBMITTED)
    with stack:
        assert c.post(path, json=body).status_code == 422
    p.assert_not_called()


def test_scheme_item_extra_fields_dropped():
    c = _client()
    sch = {**SCH, "items": [{**SCH["items"][0], "salary_scheme_id": 99, "evil": 1}]}
    stack, g, p, *_ = _patch_all(post=_SUBMITTED)
    with stack:
        c.post("/api/hr/payroll/schemes", json=sch)
    assert _sent(p)["payload"]["data"]["items"] == SCH["items"]


def test_slip_create_payload_is_client_inputs_only_and_branch_from_employee_scope():
    c = _client()
    body = {**SLIP, "totals": {"net_salary": 999}, "created_by": "EVIL", "approved_by": "EVIL",
            "branch_code": "999", "net_salary": 1,
            "items": [{**SLIP["items"][0], "evil": 1}]}
    stack, g, p, *_ = _patch_all(get=_EMP, post=_SUBMITTED)
    with stack:
        assert c.post("/api/hr/payroll/slips", json=body).status_code == 200
    pre = g.call_args
    assert pre.args[0] == "/api/hr/employees/E1"
    assert pre.kwargs["params"]["scope_branch"] == "001" and pre.kwargs["params"]["pii_tier"] == "full"
    sent = _sent(p)
    assert sent["entity_type"] == "hr_salary_slip"
    assert sent["payload"] == {
        "action": "create", "employee_id": "E1", "salary_scheme_id": 3, "month_period": 1, "year_period": 2026,
        "description": "x", "items": SLIP["items"],
    }
    assert "totals" not in sent["payload"]
    assert p.call_args.kwargs["params"] == {"user_id": "U1", "branch_code": "001"}


def test_slip_create_out_of_scope_employee_404_no_submit():
    c = _client()
    nf = httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "x"}, "meta": {}})
    stack, g, p, *_ = _patch_all(get=nf, post=_SUBMITTED)
    with stack:
        assert c.post("/api/hr/payroll/slips", json=SLIP).status_code == 404
    p.assert_not_called()


def test_slip_all_access_uses_employee_branch():
    c = _client(ALL, _ALL)
    emp = httpx.Response(200, json={"data": {"employee_id": "E1", "branch_code": "007"}, "meta": {}})
    stack, g, p, *_ = _patch_all(get=emp, post=_SUBMITTED)
    with stack:
        c.post("/api/hr/payroll/slips", json=SLIP)
    assert p.call_args.kwargs["params"]["branch_code"] == "007"


@pytest.mark.parametrize("patch_item", [
    {"item_value": -1}, {"item_value": "NaN"}, {"item_value": "Infinity"}, {"item_value": 1e20},
    {"direction": "X"}, {"is_active": "Y"},
])
def test_slip_item_invalid_422(patch_item):
    c = _client()
    stack, g, p, *_ = _patch_all(get=_EMP, post=_SUBMITTED)
    with stack:
        r = c.post("/api/hr/payroll/slips", json={**SLIP, "items": [{**SLIP["items"][0], **patch_item}]})
    assert r.status_code == 422
    p.assert_not_called()


@pytest.mark.parametrize("patch_body", [
    {"month_period": 0}, {"month_period": 13}, {"year_period": 99}, {"employee_id": "E1/../x"},
])
def test_slip_period_and_employee_validated(patch_body):
    c = _client()
    stack, g, p, *_ = _patch_all(get=_EMP, post=_SUBMITTED)
    with stack:
        assert c.post("/api/hr/payroll/slips", json={**SLIP, **patch_body}).status_code == 422
        assert c.post("/api/hr/payroll/slips/calculate-preview", json={
            "employee_id": "E1", "salary_scheme_id": 3, "month_period": 1, "year_period": 2026, **patch_body,
        }).status_code == 422
    p.assert_not_called()


def test_preview_sends_only_whitelisted_with_session_scope():
    c = _client()
    stack, g, p, *_ = _patch_all()
    with stack:
        c.post("/api/hr/payroll/slips/calculate-preview", json={
            "employee_id": "E1", "salary_scheme_id": 3, "month_period": 1, "year_period": 2026,
            "items": [1], "pii_tier": "x"})
    assert p.call_args.args[0] == "/api/hr/payroll/slips/calculate-preview"
    assert p.call_args.kwargs["json_body"] == {
        "employee_id": "E1", "salary_scheme_id": 3, "month_period": 1, "year_period": 2026}
    assert p.call_args.kwargs["params"]["pii_tier"] == "full"


# ── Audit tanpa nominal ──────────────────────────────────────────────────────


def test_audit_metadata_only_no_amounts():
    c = _client()
    audit = MagicMock()
    audit.log = AsyncMock()
    c.app.state.audit = audit
    stack, g, p, *_ = _patch_all(get=_EMP, post=_SUBMITTED)
    with stack:
        c.post("/api/hr/payroll/slips", json={**SLIP, "items": [{**SLIP["items"][0], "item_value": 987654}]})
        c.post("/api/hr/payroll/variables", json={**VAR, "value": 123456, "description": "RAHASIA"})
        c.post("/api/hr/payroll/parameters", json={**ITM, "default_value": 555555, "default_formula": "GP*2"})
    assert audit.log.await_count == 3
    for call in audit.log.await_args_list:
        dumped = json.dumps(call.kwargs, default=str)
        for secret in ("987654", "123456", "555555", "RAHASIA", "GP*2", "account", "item_value"):
            assert secret not in dumped
        assert call.kwargs["payload"]["submission_id"] == 7
    events = [c.args[0] for c in audit.log.await_args_list]
    assert events == ["hr_salary_slip_submitted", "hr_payroll_param_submitted", "hr_payroll_param_submitted"]
    first = audit.log.await_args_list[0].kwargs["payload"]
    assert first["employee_id"] == "E1" and first["month_period"] == 1 and first["year_period"] == 2026


def test_audit_not_written_on_downstream_error():
    c = _client()
    audit = MagicMock()
    audit.log = AsyncMock()
    c.app.state.audit = audit
    bad = httpx.Response(409, json={"error": {"code": "CONFLICT", "message": "x"}, "meta": {}})
    stack, g, p, *_ = _patch_all(get=_EMP, post=bad)
    with stack:
        assert c.post("/api/hr/payroll/slips", json=SLIP).status_code == 409
    audit.log.assert_not_awaited()


# ── monitoring.py: entity map, blokir submission langsung, RBAC per kind, view needs write ──


def test_entity_maps_payroll():
    assert mon._ENTITY_MENU["hr_payroll_param"] == "hr.payroll.parameters"
    assert mon._ENTITY_MENU["hr_salary_slip"] == "hr.payroll.slips"
    assert mon._ENTITY_APPROVER_MENU["hr_payroll_param"] == mon._APPROVER_MENU_HR_PAYROLL == "hr.approval.payroll_param"
    assert mon._ENTITY_APPROVER_MENU["hr_salary_slip"] == mon._APPROVER_MENU_HR_SALARY_SLIP == "hr.approval.salary_slip"
    assert {"hr_payroll_param", "hr_salary_slip"} <= mon._ENTITY_VIEW_NEEDS_WRITE
    assert {"hr_payroll_param", "hr_salary_slip"} <= mon._DIRECT_BLOCKED


@pytest.mark.parametrize("entity,menu", [("hr_payroll_param", I), ("hr_salary_slip", SL)])
def test_direct_submission_blocked(entity, menu):
    c = _client(_menus(**{menu: _FULL, G: _FULL}))
    payload = {"kind": "group", "action": "create"} if entity == "hr_payroll_param" else {"action": "create"}
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as post, \
         patch("httpx.AsyncClient.put", new=AsyncMock(return_value=_OK)) as put:
        r = c.post(f"{BASE}/submission/", json={"entity_type": entity, "payload": payload})
        assert r.status_code == 400 and r.json()["error"]["code"] == "DIRECT_SUBMISSION_DISABLED"
        post.assert_not_called()
        det = httpx.Response(200, json={"data": {"id": 3, "entity_type": entity, "payload": {}}, "meta": {}})
        with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=det)):
            r = c.put(f"{BASE}/submission/3", json={"payload": {}})
        assert r.status_code == 400 and r.json()["error"]["code"] == "DIRECT_SUBMISSION_DISABLED"
        put.assert_not_called()


def test_direct_submission_maker_menu_still_enforced():
    c = _client(_menus(**{SL: ("view",)}))
    r = c.post(f"{BASE}/submission/", json={"entity_type": "hr_salary_slip", "payload": {"action": "create"}})
    assert r.status_code == 403


@pytest.mark.parametrize("kind,menu", [("group", G), ("item", I), ("scheme", S), ("variable", V)])
def test_save_and_submit_param_rbac_per_kind(kind, menu):
    body = {"entity_type": "hr_payroll_param", "module": "hr",
            "payload": {"kind": kind, "action": "create", "target_id": None, "data": {}}}
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as post:
        # menu kind yang tepat + tambah → lolos
        assert _client(_menus(**{menu: ("tambah",)})).post(f"{BASE}/save-and-submit/", json=body).status_code == 200
        post.reset_mock()
        # menu kind lain (semua aksi) → ditolak
        others = {k: _FULL for k in (G, I, S, V) if k != menu}
        r = _client(_menus(**others)).post(f"{BASE}/save-and-submit/", json=body)
        assert r.status_code == 403 and r.json()["error"]["code"] == "MENU_DENIED"
        # menu benar tapi aksi salah → ditolak
        r = _client(_menus(**{menu: ("view", "edit", "hapus")})).post(f"{BASE}/save-and-submit/", json=body)
        assert r.status_code == 403
        post.assert_not_called()


@pytest.mark.parametrize("action,needed", [("edit", "edit"), ("set_status", "edit"), ("delete", "hapus"),
                                           ("aneh", "edit")])
def test_save_and_submit_param_action_maps_to_menu_action(action, needed):
    body = {"entity_type": "hr_payroll_param", "module": "hr",
            "payload": {"kind": "item", "action": action, "target_id": 1, "data": {}}}
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)):
        assert _client(_menus(**{I: (needed,)})).post(f"{BASE}/save-and-submit/", json=body).status_code == 200
        wrong = tuple(a for a in _FULL if a != needed)
        assert _client(_menus(**{I: wrong})).post(f"{BASE}/save-and-submit/", json=body).status_code == 403


@pytest.mark.parametrize("payload", [{}, {"kind": "xx"}, {"kind": None}, {"kind": ["item"]}, None])
def test_save_and_submit_param_unknown_kind_422(payload):
    body = {"entity_type": "hr_payroll_param", "module": "hr", "payload": payload}
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as post:
        r = _client(_menus(**{k: _FULL for k in (G, I, S, V)})).post(f"{BASE}/save-and-submit/", json=body)
        assert r.status_code == 422
        post.assert_not_called()


def test_save_and_submit_slip_menu_gate():
    body = {"entity_type": "hr_salary_slip", "module": "hr", "payload": {"action": "create"}}
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)):
        assert _client(_menus(**{SL: ("tambah",)})).post(f"{BASE}/save-and-submit/", json=body).status_code == 200
        assert _client(_menus(**{SL: ("view", "detail")})).post(f"{BASE}/save-and-submit/", json=body).status_code == 403


def test_save_and_submit_param_unauthenticated_401():
    c = TestClient(create_app(Settings(app_env="test", session_secret="test-secret-12345")), headers=CSRF_HEADERS)
    c.app.state.auth_db = _FakeDB([])
    body = {"entity_type": "hr_payroll_param", "payload": {"kind": "zzz"}}
    assert c.post(f"{BASE}/save-and-submit/", json=body).status_code == 401


def test_update_and_submit_revision_cannot_switch_kind():
    det = httpx.Response(200, json={"data": {"id": 3, "entity_type": "hr_payroll_param",
                                              "payload": {"kind": "item", "action": "edit"}}, "meta": {}})
    body = {"payload": {"kind": "scheme", "action": "edit", "target_id": 1, "data": {}}}
    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=det)), \
         patch("httpx.AsyncClient.put", new=AsyncMock(return_value=_OK)) as put:
        # pemegang menu item saja → revisi ke kind scheme ditolak
        r = _client(_menus(**{I: _FULL})).put(f"{BASE}/save-and-submit/3", json=body)
        assert r.status_code == 403
        put.assert_not_called()
        # pemegang kedua menu → lolos
        r = _client(_menus(**{I: ("edit",), S: ("edit",)})).put(f"{BASE}/save-and-submit/3", json=body)
        assert r.status_code == 200


def test_view_detail_needs_write_for_payroll_entities():
    """STAFF memegang hr.payroll.slips:view/detail → tak boleh melihat payload submission slip (nominal)."""
    for entity, menu in (("hr_salary_slip", SL), ("hr_payroll_param", I)):
        row = httpx.Response(200, json={"data": {"id": 9, "entity_type": entity, "payload": {}}, "meta": {}})
        with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=row)):
            c = _client(_menus(**{menu: ("view", "detail")}))
            assert c.get(f"{BASE}/submission/9").status_code == 403
            c = _client(_menus(**{menu: ("view", "tambah")}))
            assert c.get(f"{BASE}/submission/9").status_code == 200


def test_payroll_approvers_are_gated():
    c = _client(_menus(**{"finance.monitoring.authorization": ("view", "edit")}))  # approver finance tanpa hr.approval.*
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as p:
        r = c.post(f"{BASE}/submission/1/approve", json={})
    assert r.status_code == 200
    deny = p.call_args.kwargs["params"]["deny_entity_type"]
    assert "hr_payroll_param" in deny and "hr_salary_slip" in deny
    spv = _client(_menus(**{"hr.approval.salary_slip": ("view", "edit")}))
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as p:
        r = spv.post(f"{BASE}/submission/1/approve", json={})
    assert r.status_code == 200
    assert p.call_args.kwargs["params"]["allow_entity_type"] == ["hr_salary_slip"]
