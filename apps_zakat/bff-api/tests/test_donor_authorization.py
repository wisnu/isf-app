"""BFF donatur via otorisasi + gate approver per-entity (grup FUND-011, K2 hybrid).

- POST/PUT donatur → api-python `save-and-submit` (entity donor_individual/donor_corporate),
  202; identitas & cabang dari session/DB (bukan body); PATCH status tetap langsung + audit.
- approve/reject/bulk meneruskan `deny_entity_type` untuk user tanpa menu approver fund;
  entity finance tidak terdampak. List/detail otorisasi menyembunyikan entity donor dari
  user tanpa hak lihat.
Tanpa api-python (mock).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx

from tests.test_security_hardening import _SINGLE, _full_client

_OK = httpx.Response(200, json={"data": {}, "meta": {}})
_SUBMITTED = httpx.Response(
    200, json={"data": {"submission_id": 9, "status": "PENDING", "transaction_id": None,
                        "bypassed_auth": False}, "meta": {}},
)
_ALL = {"user_id": "U1", "roles": ["R1"], "branch_access": "all", "primary_branch": "001"}
IND = "fundraising.donor.individual"
COR = "fundraising.donor.corporate"
APPROVER = "fundraising.approval.master"
MON = "finance.monitoring.authorization"
DENY = ["donor_individual", "donor_corporate", "zisam_internal", "zisam_external"]  # [FUND-ZISAM]
# [FUND-MIGRATION 009] entity target ikut daftar deny untuk approver tanpa menu approver-nya
# [GA-ASSET] entity aset tetap ikut daftar deny untuk approver finance tanpa menu approver GA
DENY_ALL = DENY + ["collection_target", "ga_asset_depreciation", "ga_asset_mutation", "hr_employee", "hr_payroll_param", "hr_salary_slip", "accounting_year_create", "accounting_day_update", "accounting_close_day", "accounting_backdate"]
BASE = "/api/finance/monitoring/authorization"
_FULL = ("view", "tambah", "edit", "hapus", "detail")


def _menus(**keys):
    return [{"menu_key": k, "actions": list(v)} for k, v in keys.items()]


def _detail(branch="001"):
    return httpx.Response(200, json={"data": {"data": {"donor_id": 42, "branch_code": branch}}, "meta": {}})


# ── Tambah / ubah → save-and-submit ──────────────────────────────────────────


def test_create_individual_submits_entity_with_session_identity():
    with patch("app.modules.fundraising.donors.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        c = _full_client(_menus(**{IND: ("view", "tambah")}), _SINGLE)
        r = c.post("/api/fundraising/donors/individual", json={
            "donor_name": "Budi", "branch_code": "001",
            "action": "update", "donor_id": 7, "before": {"x": 1},
            "user_id": "EVIL", "input_user": "EVIL", "entity_type": "bank", "module": "keuangan",
        })
    assert r.status_code == 202, r.text
    assert r.json()["data"]["status"] == "PENDING"
    assert m.call_args.args[0] == "/api/finance/monitoring/authorization/save-and-submit/"
    body = m.call_args.kwargs["json_body"]
    assert body["entity_type"] == "donor_individual" and body["module"] == "penghimpunan"
    p = body["payload"]
    assert p["action"] == "create" and p["donor_name"] == "Budi" and p["branch_code"] == "001"
    for forbidden in ("donor_id", "before", "user_id", "input_user", "entity_type", "module"):
        assert forbidden not in p, forbidden
    assert m.call_args.kwargs["params"] == {"user_id": "U1", "branch_code": "001"}


def test_create_corporate_entity_and_menu():
    with patch("app.modules.fundraising.donors.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        c = _full_client(_menus(**{COR: ("view", "tambah")}), _SINGLE)
        assert c.post("/api/fundraising/donors/corporate", json={"donor_name": "PT"}).status_code == 202
        assert m.call_args.kwargs["json_body"]["entity_type"] == "donor_corporate"
        # menu individu tidak cukup untuk korporat
        m.reset_mock()
        c = _full_client(_menus(**{IND: _FULL}), _SINGLE)
        assert c.post("/api/fundraising/donors/corporate", json={"donor_name": "PT"}).status_code == 403
        m.assert_not_called()


def test_create_requires_tambah_and_locks_branch():
    with patch("app.modules.fundraising.donors.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        assert _full_client(_menus(**{IND: ("view", "edit")}), _SINGLE).post(
            "/api/fundraising/donors/individual", json={"donor_name": "x"}).status_code == 403
        r = _full_client(_menus(**{IND: ("view", "tambah")}), _SINGLE).post(
            "/api/fundraising/donors/individual", json={"donor_name": "x", "branch_code": "009"})
        assert r.status_code == 403 and r.json()["error"]["code"] == "BRANCH_DENIED"
        m.assert_not_called()


def test_create_passes_downstream_errors_through():
    err = httpx.Response(409, json={"error": {"code": "ERROR", "message": "menunggu otorisasi"}, "meta": {}})
    with patch("app.modules.fundraising.donors.post_api_python", new=AsyncMock(return_value=err)):
        r = _full_client(_menus(**{IND: ("view", "tambah")}), _SINGLE).post(
            "/api/fundraising/donors/individual", json={"donor_name": "x"})
    assert r.status_code == 409


def test_update_uses_donor_branch_from_db_and_url_id():
    with patch("app.modules.fundraising.donors.get_api_python", new=AsyncMock(return_value=_detail("002"))) as g, \
         patch("app.modules.fundraising.donors.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        c = _full_client(_menus(**{IND: ("view", "edit")}), _ALL)
        r = c.put("/api/fundraising/donors/individual/42",
                  json={"donor_name": "Baru", "donor_id": 99, "branch_code": "007", "action": "create"})
    assert r.status_code == 202, r.text
    assert g.call_args.args[0] == "/api/fundraising/donors/individual/42"
    p = m.call_args.kwargs["json_body"]["payload"]
    assert p["action"] == "update" and p["donor_id"] == 42 and p["branch_code"] == "002"
    assert m.call_args.kwargs["params"]["branch_code"] == "002"


def test_update_single_branch_other_branch_donor_is_404_and_never_submits():
    nf = httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "x"}, "meta": {}})
    with patch("app.modules.fundraising.donors.get_api_python", new=AsyncMock(return_value=nf)) as g, \
         patch("app.modules.fundraising.donors.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        r = _full_client(_menus(**{COR: ("view", "edit")}), _SINGLE).put(
            "/api/fundraising/donors/corporate/42", json={"donor_name": "x"})
    assert r.status_code == 404
    assert g.call_args.kwargs["params"] == {"scope_branch": "001"}  # scope session ikut
    m.assert_not_called()


def test_update_requires_edit():
    with patch("app.modules.fundraising.donors.get_api_python", new=AsyncMock(return_value=_detail())) as g, \
         patch("app.modules.fundraising.donors.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        r = _full_client(_menus(**{IND: ("view", "tambah")}), _SINGLE).put(
            "/api/fundraising/donors/individual/42", json={"donor_name": "x"})
    assert r.status_code == 403
    g.assert_not_called()
    m.assert_not_called()


def test_no_direct_write_path_to_api_python_donor_endpoints():
    """POST/PUT donor tidak pernah memanggil endpoint tulis langsung api-python."""
    with patch("app.modules.fundraising.donors.get_api_python", new=AsyncMock(return_value=_detail())), \
         patch("app.modules.fundraising.donors.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        c = _full_client(_menus(**{IND: _FULL, COR: _FULL}), _SINGLE)
        c.post("/api/fundraising/donors/individual", json={"donor_name": "a"})
        c.put("/api/fundraising/donors/individual/42", json={"donor_name": "a"})
        c.post("/api/fundraising/donors/corporate", json={"donor_name": "a"})
        c.put("/api/fundraising/donors/corporate/42", json={"donor_name": "a"})
    assert m.call_count == 4
    assert all(call.args[0] == "/api/finance/monitoring/authorization/save-and-submit/" for call in m.call_args_list)


# ── Toggle status: tetap langsung + audit ────────────────────────────────────


def test_toggle_status_stays_direct_with_actor_and_audit():
    with patch("app.modules.fundraising.donors.post_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _full_client(_menus(**{IND: ("view", "edit")}), _SINGLE)
        c.app.state.audit = AsyncMock()
        r = c.patch("/api/fundraising/donors/individual/42/status", json={"status": "N", "user_id": "EVIL"})
    assert r.status_code == 200
    assert m.call_args.args[0] == "/api/fundraising/donors/individual/42/status"
    assert m.call_args.kwargs["method"] == "PATCH"
    assert m.call_args.kwargs["params"] == {"scope_branch": "001", "user_id": "U1"}
    ev = c.app.state.audit.log.await_args
    assert ev.args[0] == "donor_status_changed" and ev.kwargs["user_id"] == "U1"
    assert ev.kwargs["payload"] == {"donor_type": "individual", "donor_id": 42, "status": "N"}


def test_toggle_status_no_audit_on_failure_and_requires_edit():
    bad = httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "x"}, "meta": {}})
    with patch("app.modules.fundraising.donors.post_api_python", new=AsyncMock(return_value=bad)) as m:
        c = _full_client(_menus(**{COR: ("view", "edit")}), _SINGLE)
        c.app.state.audit = AsyncMock()
        assert c.patch("/api/fundraising/donors/corporate/42/status", json={"status": "A"}).status_code == 404
        c.app.state.audit.log.assert_not_called()
        m.reset_mock()
        assert _full_client(_menus(**{COR: ("view",)}), _SINGLE).patch(
            "/api/fundraising/donors/corporate/42/status", json={"status": "A"}).status_code == 403
        m.assert_not_called()


def test_pending_route_scoped_and_not_shadowed_by_donor_id():
    with patch("app.modules.fundraising.donors.get_api_python", new=AsyncMock(return_value=_OK)) as g:
        c = _full_client(_menus(**{IND: ("view",)}), _SINGLE)
        assert c.get("/api/fundraising/donors/individual/pending").status_code == 200
    assert g.call_args.args[0] == "/api/fundraising/donors/individual/pending"
    assert g.call_args.kwargs["params"] == {"scope_branch": "001"}


# ── Gate approver per-entity ─────────────────────────────────────────────────


def _post(c, path, body=None):
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as p:
        r = c.post(f"{BASE}{path}", json=body or {})
    return r, p


def test_approver_without_fund_menu_gets_deny_list_on_all_decision_routes():
    c = _full_client(_menus(**{MON: ("view", "edit")}), _SINGLE)  # mis. SPVACC/SPVKEU
    for path, body in [("/submission/1/approve", {}), ("/submission/1/reject", {"notes": "x"}),
                       ("/bulk/approve", {"ids": [1]}), ("/bulk/reject", {"ids": [1], "notes": "x"})]:
        r, p = _post(c, path, body)
        assert r.status_code == 200, path
        assert p.call_args.kwargs["params"]["deny_entity_type"] == DENY_ALL, path
        assert p.call_args.kwargs["params"]["authorizer_id"] == "U1"


def test_spvphp_with_approver_menu_has_no_deny_list():
    c = _full_client(_menus(**{MON: ("view", "edit"), APPROVER: ("view", "edit")}), _SINGLE)
    for path, body in [("/submission/1/approve", {}), ("/submission/1/reject", {"notes": "x"}),
                       ("/bulk/approve", {"ids": [1]}), ("/bulk/reject", {"ids": [1], "notes": "x"})]:
        r, p = _post(c, path, body)
        assert r.status_code == 200
        # hanya entity target & GA asset (bukan wewenang SPVPHP) yang tetap ditolak; donor tidak
        assert p.call_args.kwargs["params"]["deny_entity_type"] == [
            "collection_target", "ga_asset_depreciation", "ga_asset_mutation", "hr_employee", "hr_payroll_param", "hr_salary_slip",
            "accounting_year_create", "accounting_day_update",
            "accounting_close_day", "accounting_backdate",
        ], path


def test_approver_view_only_still_denied_for_decision():
    c = _full_client(_menus(**{MON: ("view", "edit"), APPROVER: ("view",)}), _SINGLE)
    _, p = _post(c, "/submission/1/approve")
    assert p.call_args.kwargs["params"]["deny_entity_type"] == DENY_ALL


_DECISIONS = [("/submission/1/approve", {}), ("/submission/1/reject", {"notes": "x"}),
              ("/bulk/approve", {"ids": [1]}), ("/bulk/reject", {"ids": [1], "notes": "x"})]


def test_spvphp_approver_only_gets_allow_list_not_deny_list():
    """SPVPHP: MON view saja + approver edit → boleh memutuskan, tapi HANYA entity donor (allow-list)."""
    c = _full_client(_menus(**{MON: ("view",), APPROVER: ("view", "edit")}), _SINGLE)
    for path, body in _DECISIONS:
        r, p = _post(c, path, body)
        assert r.status_code == 200, path
        params = p.call_args.kwargs["params"]
        assert params["allow_entity_type"] == DENY, path
        assert "deny_entity_type" not in params, path


def test_user_without_any_edit_cannot_decide():
    """Tanpa MON edit dan tanpa approver edit → 403 sebelum downstream."""
    for menus in (_menus(**{MON: ("view",)}), _menus(**{MON: ("view",), APPROVER: ("view",)})):
        c = _full_client(menus, _SINGLE)
        for path, body in _DECISIONS:
            r, p = _post(c, path, body)
            assert r.status_code == 403, path
            p.assert_not_called()


def test_finance_approver_unchanged_no_allow_list():
    """SPVACC/SPVKEU (MON edit): tetap bisa memutuskan entity finance; hanya deny donor."""
    c = _full_client(_menus(**{MON: ("view", "edit")}), _SINGLE)
    for path, body in _DECISIONS:
        r, p = _post(c, path, body)
        assert r.status_code == 200
        assert "allow_entity_type" not in p.call_args.kwargs["params"]
        assert p.call_args.kwargs["params"]["deny_entity_type"] == DENY_ALL


def test_pending_list_visibility_by_role():
    ok_list = httpx.Response(200, json={"data": [], "pagination": {"page": 1, "limit": 25, "total": 0, "total_pages": 0}})
    mock = AsyncMock(return_value=ok_list)
    with patch("app.modules.finance.monitoring.get_api_python", new=mock):
        # SPVACC/SPVKEU: lihat finance, donor disaring
        r = _full_client(_menus(**{MON: ("view", "edit")}), _SINGLE).get(f"{BASE}/pending/")
        assert r.status_code == 200
        assert mock.await_args.kwargs["params"]["exclude_entity_type"] == DENY_ALL
        assert "include_entity_type" not in mock.await_args.kwargs["params"]
        mock.reset_mock()
        # SPVPHP: tanpa MON edit → hanya entity donor (include), finance tak terlihat
        _full_client(_menus(**{MON: ("view",), APPROVER: ("view", "edit")}), _SINGLE).get(f"{BASE}/pending/")
        assert mock.await_args.kwargs["params"]["include_entity_type"] == DENY
        assert "exclude_entity_type" not in mock.await_args.kwargs["params"]
        mock.reset_mock()
        # Pemegang MON view tanpa hak lihat entity apa pun → kosong, tanpa menyentuh downstream
        r = _full_client(_menus(**{MON: ("view",)}), _SINGLE).get(f"{BASE}/pending/")
        assert r.status_code == 200 and r.json()["data"]["rows"] == []
        mock.assert_not_called()


def test_donor_submission_detail_forbidden_for_finance_supervisor():
    row = httpx.Response(200, json={"data": {"id": 3, "entity_type": "donor_individual", "payload": {"donor_name": "X"}},
                                    "meta": {}})
    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=row)):
        r = _full_client(_menus(**{MON: ("view",)}), _SINGLE).get(f"{BASE}/submission/3")
        assert r.status_code == 403 and r.json()["error"]["code"] == "MENU_DENIED"
        assert _full_client(_menus(**{MON: ("view",), APPROVER: ("view",)}), _SINGLE).get(
            f"{BASE}/submission/3").status_code == 200


def test_finance_submission_detail_unchanged_for_finance_supervisor():
    row = httpx.Response(200, json={"data": {"id": 4, "entity_type": "penghimpunan", "payload": {}}, "meta": {}})
    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=row)):
        assert _full_client(_menus(**{MON: ("view", "edit")}), _SINGLE).get(f"{BASE}/submission/4").status_code == 200
        # SPVPHP (tanpa MON edit) tidak boleh melihat detail entity finance
        r = _full_client(_menus(**{MON: ("view",), APPROVER: ("view", "edit")}), _SINGLE).get(f"{BASE}/submission/4")
        assert r.status_code == 403


def test_donor_entities_mapped_for_inputer_menu():
    """Maker (PHP) hanya bisa save-and-submit entity donor lewat menu donor-nya."""
    body = {"entity_type": "donor_individual", "module": "penghimpunan",
            "payload": {"action": "create", "donor_name": "x"}}
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as p:
        assert _full_client(_menus(**{IND: ("view", "tambah")}), _SINGLE).post(
            f"{BASE}/save-and-submit/", json=body).status_code == 200
        assert p.call_args.kwargs["params"]["user_id"] == "U1"
        p.reset_mock()
        assert _full_client(_menus(**{COR: ("view", "tambah")}), _SINGLE).post(
            f"{BASE}/save-and-submit/", json=body).status_code == 403
        p.assert_not_called()
