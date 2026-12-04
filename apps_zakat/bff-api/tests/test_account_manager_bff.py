"""BFF Account Manager (FUND-ZISAM): save-and-submit, menu per kind, scoping, audit, gate approver."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx

from tests.test_security_hardening import _SINGLE, _full_client

_OK = httpx.Response(200, json={"data": {}, "meta": {}})
_SUBMITTED = httpx.Response(
    200, json={"data": {"submission_id": 9, "status": "PENDING"}, "meta": {}},
)
_ALL = {"user_id": "U1", "roles": ["R1"], "branch_access": "all", "primary_branch": "001"}
INT = "fundraising.account-manager.internal"
EXT = "fundraising.account-manager.external"
APPROVER = "fundraising.approval.master"
MON = "finance.monitoring.authorization"
BASE = "/api/fundraising/account-managers"
AUTH = "/api/finance/monitoring/authorization"
_MOD = "app.modules.fundraising.account_manager"
_FULL = ("view", "tambah", "edit", "hapus", "detail")


def _menus(**keys):
    return [{"menu_key": k, "actions": list(v)} for k, v in keys.items()]


def _detail(branch="001"):
    return httpx.Response(200, json={"data": {"data": {"account_manager_id": 5, "branch_code": branch}}, "meta": {}})


def test_create_payload_clean_and_menu_per_kind():
    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        c = _full_client(_menus(**{INT: ("view", "tambah"), EXT: ("view", "tambah")}), _SINGLE)
        r = c.post(f"{BASE}/internal", json={
            "name": "Budi", "branch_code": "001", "action": "edit", "account_manager_id": 7,
            "before": {"x": 1}, "user_id": "EVIL", "inputer_id": "EVIL", "input_user": "EVIL",
            "submitted_by": "EVIL", "created_by": "EVIL", "updated_by": "EVIL",
            "entity_type": "bank", "module": "keuangan",
            "targets": [{"year": 2026, "target_amount": "1"}],
        })
        assert r.status_code == 202, r.text
        assert m.call_args.args[0] == "/api/finance/monitoring/authorization/save-and-submit/"
        body = m.call_args.kwargs["json_body"]
        assert body["entity_type"] == "zisam_internal" and body["module"] == "penghimpunan"
        p = body["payload"]
        assert p["action"] == "create" and p["name"] == "Budi" and p["branch_code"] == "001"
        assert p["targets"] == [{"year": 2026, "target_amount": "1"}]
        for k in ("account_manager_id", "before", "user_id", "inputer_id", "input_user",
                  "submitted_by", "created_by", "updated_by", "entity_type", "module"):
            assert k not in p, k
        assert m.call_args.kwargs["params"] == {"user_id": "U1", "branch_code": "001"}
        assert c.post(f"{BASE}/external", json={"name": "X"}).status_code == 202
        assert m.call_args.kwargs["json_body"]["entity_type"] == "zisam_external"


def test_menu_exact_per_kind_and_action():
    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m, \
         patch(f"{_MOD}.get_api_python", new=AsyncMock(return_value=_OK)) as g:
        # menu internal tidak cukup untuk external
        c = _full_client(_menus(**{INT: _FULL}), _SINGLE)
        assert c.post(f"{BASE}/external", json={"name": "x"}).status_code == 403
        assert c.get(f"{BASE}/external").status_code == 403
        assert c.get(f"{BASE}/external/pending").status_code == 403
        m.assert_not_called()
        g.assert_not_called()
        # aksi: view-only tak boleh tambah; tanpa detail tak boleh get by id
        c = _full_client(_menus(**{INT: ("view",)}), _SINGLE)
        assert c.post(f"{BASE}/internal", json={"name": "x"}).status_code == 403
        assert c.get(f"{BASE}/internal/5").status_code == 403
        assert c.get(f"{BASE}/internal").status_code == 200
        assert _full_client(_menus(**{INT: ("view", "detail")}), _SINGLE).get(f"{BASE}/internal/5").status_code == 200


def test_invalid_kind_is_404_and_lookup_not_shadowed():
    with patch(f"{_MOD}.get_api_python", new=AsyncMock(return_value=_OK)) as g:
        c = _full_client(_menus(**{INT: _FULL, EXT: _FULL}), _SINGLE)
        assert c.get(f"{BASE}/bogus").status_code == 404
        assert c.post(f"{BASE}/bogus", json={}).status_code == 404
        assert c.get(f"{BASE}/bogus/pending").status_code == 404
        g.assert_not_called()
        assert c.get(f"{BASE}/lookup/employees").status_code == 200
        assert g.call_args.args[0] == f"{BASE}/lookup/employees"
        assert c.get(f"{BASE}/lookup/supervisors").status_code == 200
        assert g.call_args.args[0] == f"{BASE}/lookup/supervisors"


def test_lookup_menu_rules():
    with patch(f"{_MOD}.get_api_python", new=AsyncMock(return_value=_OK)) as g:
        emp = f"{BASE}/lookup/employees"
        assert _full_client(_menus(**{INT: ("view",)}), _SINGLE).get(emp).status_code == 403
        assert _full_client(_menus(**{EXT: _FULL}), _SINGLE).get(emp).status_code == 403
        assert _full_client(_menus(**{INT: ("view", "tambah")}), _SINGLE).get(emp).status_code == 200
        assert _full_client(_menus(**{INT: ("view", "edit")}), _SINGLE).get(emp).status_code == 200
        sup = f"{BASE}/lookup/supervisors"
        assert _full_client(_menus(**{EXT: ("view",)}), _SINGLE).get(sup).status_code == 200
        assert _full_client(_menus(**{INT: ("view",)}), _SINGLE).get(sup).status_code == 200
        assert _full_client(_menus(**{INT: ("tambah",)}), _SINGLE).get(sup).status_code == 403
        assert _full_client(_menus(), _SINGLE).get(sup).status_code == 403
        assert g.call_count == 4


def test_list_params_scoped_and_page_size_capped():
    with patch(f"{_MOD}.get_api_python", new=AsyncMock(return_value=_OK)) as g:
        c = _full_client(_menus(**{INT: ("view",)}), _SINGLE)
        assert c.get(f"{BASE}/internal?search=a&status=A&page=2&page_size=200").status_code == 200
        assert g.call_args.kwargs["params"] == {
            "scope_branch": "001", "page": 2, "page_size": 200, "search": "a", "status": "A"}
        assert c.get(f"{BASE}/internal?page_size=201").status_code == 422
        assert c.get(f"{BASE}/internal/pending").status_code == 200
        assert g.call_args.args[0] == f"{BASE}/internal/pending"
        assert g.call_args.kwargs["params"] == {"scope_branch": "001"}


def test_update_uses_path_id_and_db_branch():
    with patch(f"{_MOD}.get_api_python", new=AsyncMock(return_value=_detail("002"))) as g, \
         patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        r = _full_client(_menus(**{EXT: ("view", "edit")}), _ALL).put(
            f"{BASE}/external/5",
            json={"name": "Baru", "account_manager_id": 99, "branch_code": "007", "action": "create"})
    assert r.status_code == 202, r.text
    assert g.call_args.args[0] == f"{BASE}/external/5"
    body = m.call_args.kwargs["json_body"]
    assert body["entity_type"] == "zisam_external"
    p = body["payload"]
    assert p["action"] == "edit" and p["account_manager_id"] == 5 and p["branch_code"] == "002"
    assert m.call_args.kwargs["params"]["branch_code"] == "002"


def test_update_cross_branch_404_forwarded_and_never_submits():
    nf = httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "x"}, "meta": {}})
    with patch(f"{_MOD}.get_api_python", new=AsyncMock(return_value=nf)) as g, \
         patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        c = _full_client(_menus(**{INT: ("view", "edit")}), _SINGLE)
        assert c.put(f"{BASE}/internal/5", json={"name": "x"}).status_code == 404
        assert g.call_args.kwargs["params"] == {"scope_branch": "001"}
        m.assert_not_called()
    with patch(f"{_MOD}.get_api_python", new=AsyncMock(return_value=_detail("002"))), \
         patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        r = _full_client(_menus(**{INT: ("view", "edit")}), _SINGLE).put(f"{BASE}/internal/5", json={"name": "x"})
        assert r.status_code == 403 and r.json()["error"]["code"] == "BRANCH_DENIED"
        m.assert_not_called()


def test_status_patch_audited_without_pii():
    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _full_client(_menus(**{INT: ("view", "edit")}), _SINGLE)
        c.app.state.audit = AsyncMock()
        r = c.patch(f"{BASE}/internal/5/status",
                    json={"status": "N", "name": "Budi", "mobile_phone": "0812", "address": "Jl X"})
    assert r.status_code == 200
    assert m.call_args.args[0] == f"{BASE}/internal/5/status"
    assert m.call_args.kwargs["method"] == "PATCH"
    assert m.call_args.kwargs["params"] == {"scope_branch": "001", "user_id": "U1"}
    ev = c.app.state.audit.log.await_args
    assert ev.args[0] == "account_manager_status_changed" and ev.kwargs["user_id"] == "U1"
    assert ev.kwargs["payload"] == {"kind": "internal", "account_manager_id": 5, "status": "N"}


def test_status_patch_requires_edit_and_no_audit_on_failure():
    bad = httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "x"}, "meta": {}})
    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=bad)) as m:
        c = _full_client(_menus(**{EXT: ("view", "edit")}), _SINGLE)
        c.app.state.audit = AsyncMock()
        assert c.patch(f"{BASE}/external/5/status", json={"status": "A"}).status_code == 404
        c.app.state.audit.log.assert_not_called()
        m.reset_mock()
        assert _full_client(_menus(**{EXT: ("view",)}), _SINGLE).patch(
            f"{BASE}/external/5/status", json={"status": "A"}).status_code == 403
        m.assert_not_called()


# ── Regresi gate otorisasi ───────────────────────────────────────────────────

_DECISIONS = [("/submission/1/approve", {}), ("/submission/1/reject", {"notes": "x"}),
              ("/bulk/approve", {"ids": [1]}), ("/bulk/reject", {"ids": [1], "notes": "x"})]


def _post(c, path, body=None):
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as p:
        r = c.post(f"{AUTH}{path}", json=body or {})
    return r, p


def test_spvphp_can_approve_zisam_without_monitoring_edit():
    c = _full_client(_menus(**{MON: ("view",), APPROVER: ("view", "edit")}), _SINGLE)
    for path, body in _DECISIONS:
        r, p = _post(c, path, body)
        assert r.status_code == 200, path
        params = p.call_args.kwargs["params"]
        assert {"zisam_internal", "zisam_external"} <= set(params["allow_entity_type"]), path
        assert "deny_entity_type" not in params


def test_monitoring_edit_only_denied_for_zisam():
    c = _full_client(_menus(**{MON: ("view", "edit")}), _SINGLE)  # SPVACC
    for path, body in _DECISIONS:
        r, p = _post(c, path, body)
        assert r.status_code == 200, path
        deny = p.call_args.kwargs["params"]["deny_entity_type"]
        assert {"zisam_internal", "zisam_external"} <= set(deny), path
        assert "allow_entity_type" not in p.call_args.kwargs["params"]


def test_zisam_inputer_menu_mapping_for_save_and_submit():
    body = {"entity_type": "zisam_internal", "module": "penghimpunan",
            "payload": {"action": "create", "name": "x"}}
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as p:
        assert _full_client(_menus(**{INT: ("view", "tambah")}), _SINGLE).post(
            f"{AUTH}/save-and-submit/", json=body).status_code == 200
        p.reset_mock()
        assert _full_client(_menus(**{EXT: ("view", "tambah")}), _SINGLE).post(
            f"{AUTH}/save-and-submit/", json=body).status_code == 403
        p.assert_not_called()
