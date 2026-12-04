"""BFF Target Penghimpunan (grup FUND-009): baca proxy, submit via otorisasi, gate approver.

Tanpa api-python (mock).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx

from tests.test_security_hardening import _SINGLE, _full_client

TARGET = "fundraising.target.collection"
APPROVER = "fundraising.approval.target"
MON = "finance.monitoring.authorization"
BASE = "/api/fundraising/collection-targets"
AUTH = "/api/finance/monitoring/authorization"
_PERIOD = httpx.Response(
    200, json={"data": {"data": {"period_id": 1, "period_year": 2026, "items": []}}, "meta": {}},
)
_OK = httpx.Response(200, json={"data": {}, "meta": {}})
_SUBMITTED = httpx.Response(
    200, json={"data": {"submission_id": 9, "status": "PENDING"}, "meta": {}},
)
_ALL = {"user_id": "U1", "roles": ["R1"], "branch_access": "all", "primary_branch": "001"}


def _menus(**keys):
    return [{"menu_key": k, "actions": list(v)} for k, v in keys.items()]


# ── Baca ──────────────────────────────────────────────────────────────────────


def test_read_requires_login_and_view_menu():
    from app.main import create_app
    from app.shared.config import Settings
    from fastapi.testclient import TestClient
    from tests.test_security_hardening import CSRF_HEADERS, _FakeDB

    c = TestClient(create_app(Settings(app_env="test", session_secret="test-secret-12345")), headers=CSRF_HEADERS)
    c.app.state.auth_db = _FakeDB([])
    assert c.get(f"{BASE}/periods").status_code == 401

    with patch("app.modules.fundraising.collection_target.get_api_python", new=AsyncMock(return_value=_OK)) as g:
        assert _full_client(_menus(**{"fundraising.donor.individual": ("view",)}), _SINGLE).get(
            f"{BASE}/periods").status_code == 403
        g.assert_not_called()
        c = _full_client(_menus(**{TARGET: ("view",)}), _SINGLE)
        assert c.get(f"{BASE}/periods").status_code == 200
        assert g.call_args.args[0] == "/api/fundraising/collection-targets/periods"
        assert c.get(f"{BASE}/periods/3").status_code == 200
        assert g.call_args.args[0] == "/api/fundraising/collection-targets/periods/3"


# ── Submit ────────────────────────────────────────────────────────────────────


def _submit(c, body):
    return c.post(f"{BASE}/periods/1/submit", json=body)


def test_submit_goes_through_save_and_submit_with_clean_payload():
    with patch("app.modules.fundraising.collection_target.get_api_python", new=AsyncMock(return_value=_PERIOD)), \
         patch("app.modules.fundraising.collection_target.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        c = _full_client(_menus(**{TARGET: ("view", "edit")}), _SINGLE)
        r = _submit(c, {
            "items": [{"product_id": 10, "target_amount": 5, "user_id": "EVIL", "x": 1}],
            "action": "create", "period_id": 99, "period_year": 1999, "entity_type": "bank",
            "module": "keuangan", "inputer_id": "EVIL", "submitted_by": "EVIL", "before": {"a": 1},
        })
    assert r.status_code == 202, r.text
    assert r.json()["data"]["status"] == "PENDING"
    assert m.call_args.args[0] == "/api/finance/monitoring/authorization/save-and-submit/"
    body = m.call_args.kwargs["json_body"]
    assert body["entity_type"] == "collection_target" and body["module"] == "penghimpunan"
    assert body["payload"] == {
        "action": "edit", "period_id": 1, "period_year": 2026,   # dari URL/DB, bukan body
        "items": [{"product_id": 10, "target_amount": 5}],
    }
    assert m.call_args.kwargs["params"] == {"user_id": "U1", "branch_code": "001"}


def test_submit_requires_edit_not_just_view():
    with patch("app.modules.fundraising.collection_target.get_api_python", new=AsyncMock(return_value=_PERIOD)) as g, \
         patch("app.modules.fundraising.collection_target.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        for actions in (("view",), ("view", "tambah", "hapus", "detail")):
            r = _submit(_full_client(_menus(**{TARGET: actions}), _SINGLE), {"items": []})
            assert r.status_code == 403 and r.json()["error"]["code"] == "MENU_DENIED"
        # menu approver tanpa menu target pun tidak boleh mengajukan
        assert _submit(_full_client(_menus(**{APPROVER: ("view", "edit")}), _SINGLE), {"items": []}).status_code == 403
    g.assert_not_called()
    m.assert_not_called()


def test_submit_rejects_non_array_items_and_unknown_period_without_submitting():
    nf = httpx.Response(404, json={"error": {"code": "NOT_FOUND", "message": "x"}, "meta": {}})
    with patch("app.modules.fundraising.collection_target.get_api_python", new=AsyncMock(return_value=nf)), \
         patch("app.modules.fundraising.collection_target.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        c = _full_client(_menus(**{TARGET: ("view", "edit")}), _SINGLE)
        assert _submit(c, {"items": "x"}).status_code == 422
        assert _submit(c, {"items": ["x"]}).status_code == 422
        assert _submit(c, {}).status_code == 422
        assert _submit(c, {"items": []}).status_code == 404
    m.assert_not_called()


def test_submit_passes_downstream_409_and_422_through():
    for code in (409, 422):
        down = httpx.Response(code, json={"error": {"code": "ERROR", "message": "m"}, "meta": {}})
        with patch("app.modules.fundraising.collection_target.get_api_python", new=AsyncMock(return_value=_PERIOD)), \
             patch("app.modules.fundraising.collection_target.post_api_python", new=AsyncMock(return_value=down)):
            r = _submit(_full_client(_menus(**{TARGET: ("view", "edit")}), _SINGLE), {"items": []})
        assert r.status_code == code


def test_submit_uses_session_branch_for_all_access_user():
    with patch("app.modules.fundraising.collection_target.get_api_python", new=AsyncMock(return_value=_PERIOD)), \
         patch("app.modules.fundraising.collection_target.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as m:
        _submit(_full_client(_menus(**{TARGET: ("view", "edit")}), _ALL), {"items": []})
    assert m.call_args.kwargs["params"]["branch_code"] == "001"


def test_no_direct_write_path_to_api_python():
    """Tidak ada route tulis langsung: hanya save-and-submit (tak ada PUT/PATCH/DELETE)."""
    c = _full_client(_menus(**{TARGET: ("view", "edit", "hapus", "tambah")}), _SINGLE)
    for path in (f"{BASE}/periods", f"{BASE}/periods/1"):
        for method in ("PUT", "PATCH", "DELETE"):
            assert c.request(method, path, json={}).status_code in (404, 405)


# ── Gate approver (finance/monitoring) ───────────────────────────────────────


def _post(c, path, body=None):
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as p:
        r = c.post(f"{AUTH}{path}", json=body or {})
    return r, p


def test_maker_entity_mapped_to_target_menu():
    body = {"entity_type": "collection_target", "module": "penghimpunan",
            "payload": {"action": "edit", "period_id": 1, "items": []}}
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_OK)) as p:
        assert _full_client(_menus(**{TARGET: ("view", "edit")}), _SINGLE).post(
            f"{AUTH}/save-and-submit/", json=body).status_code == 200
        p.reset_mock()
        assert _full_client(_menus(**{TARGET: ("view",)}), _SINGLE).post(
            f"{AUTH}/save-and-submit/", json=body).status_code == 403
        p.assert_not_called()


def test_deny_entity_type_includes_target_for_finance_approver_without_target_menu():
    c = _full_client(_menus(**{MON: ("view", "edit")}), _SINGLE)  # SPVACC/SPVKEU
    r, p = _post(c, "/submission/1/approve")
    assert r.status_code == 200
    assert "collection_target" in p.call_args.kwargs["params"]["deny_entity_type"]


def test_spvadm_with_target_approver_menu_is_not_denied_and_gets_allow_list():
    # SPVADM: MON view saja + approver target edit -> allow-list hanya collection_target
    c = _full_client(_menus(**{MON: ("view",), APPROVER: ("view", "edit")}), _SINGLE)
    r, p = _post(c, "/submission/1/approve")
    assert r.status_code == 200
    params = p.call_args.kwargs["params"]
    assert params["allow_entity_type"] == ["collection_target"]
    assert "deny_entity_type" not in params


def test_target_approver_view_only_cannot_decide():
    c = _full_client(_menus(**{MON: ("view",), APPROVER: ("view",)}), _SINGLE)
    r, p = _post(c, "/submission/1/approve")
    assert r.status_code == 403
    p.assert_not_called()


def test_target_submission_detail_hidden_from_finance_supervisor():
    row = httpx.Response(200, json={"data": {"id": 3, "entity_type": "collection_target", "payload": {}}, "meta": {}})
    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=row)):
        r = _full_client(_menus(**{MON: ("view",)}), _SINGLE).get(f"{AUTH}/submission/3")
        assert r.status_code == 403 and r.json()["error"]["code"] == "MENU_DENIED"
        assert _full_client(_menus(**{MON: ("view",), APPROVER: ("view",)}), _SINGLE).get(
            f"{AUTH}/submission/3").status_code == 200
