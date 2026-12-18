"""BFF entity `coa` (maker-checker): gate menu per payload.action + gate cabang (master global)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx

from tests.test_security_hardening import _full_client

_SUBMITTED = httpx.Response(
    202, json={"data": {"submission_id": 7, "status": "PENDING", "bypassed_auth": False}, "meta": {}}
)
_ALL = {"user_id": "U1", "roles": ["R1"], "branch_access": "all", "primary_branch": "002"}
_HQ_SINGLE = {"user_id": "RAIS", "roles": ["R1"], "branch_access": "single", "primary_branch": "001"}
_BRANCH_SINGLE = {"user_id": "U9", "roles": ["R1"], "branch_access": "single", "primary_branch": "002"}

GEN = "/api/finance/monitoring/authorization"
MENU = "finance.coa"


def _body(action: str) -> dict:
    return {"entity_type": "coa", "module": "keuangan", "payload": {"action": action, "account_code": "510101"}}


def test_registry():
    from app.modules.finance import monitoring as m
    assert m._ENTITY_MENU["coa"] == MENU
    assert "coa" in m._GLOBAL_ONLY_ENTITIES
    assert "coa" not in m._ENTITY_APPROVER_MENU  # approver = finance.monitoring.authorization:edit


def test_submit_requires_action_matching_menu_permission():
    # create→tambah, edit→edit, delete→hapus (fail-closed bila aksi menu tak dimiliki)
    for action, needed in (("create", "tambah"), ("edit", "edit"), ("delete", "hapus")):
        others = [a for a in ("view", "tambah", "edit", "hapus") if a != needed]
        with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_SUBMITTED)) as post:
            c = _full_client([{"menu_key": MENU, "actions": others}], _ALL)
            r = c.post(f"{GEN}/save-and-submit/", json=_body(action))
            assert r.status_code == 403, action
            post.assert_not_called()
            c = _full_client([{"menu_key": MENU, "actions": [needed]}], _ALL)
            assert c.post(f"{GEN}/save-and-submit/", json=_body(action)).status_code == 202, action


def test_branch_gate_global_master():
    menus = [{"menu_key": MENU, "actions": ["view", "tambah", "edit", "hapus"]}]
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_SUBMITTED)) as post:
        c = _full_client(menus, _BRANCH_SINGLE)
        r = c.post(f"{GEN}/save-and-submit/", json=_body("create"))
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "BRANCH_DENIED"
        assert "Master COA bersifat global" in r.json()["error"]["message"]
        post.assert_not_called()

        c = _full_client(menus, _HQ_SINGLE)
        assert c.post(f"{GEN}/save-and-submit/", json=_body("create")).status_code == 202
        # jalur DRAFT mentah ditutup (payload tidak distempel guard server)
        assert c.post(f"{GEN}/submission/", json=_body("create")).status_code == 400
        assert post.await_count == 1
