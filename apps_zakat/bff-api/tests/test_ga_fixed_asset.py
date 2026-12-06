"""BFF tests for GA Fixed Assets, Depreciation, Report & Approver Gate (mocked downstream)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx

from tests.test_security_hardening import _SINGLE, _full_client

_OK = httpx.Response(200, json={"data": {"rows": []}, "meta": {}})
_CREATED = httpx.Response(201, json={"data": {"asset_id": 10}, "meta": {}})
_SUBMITTED = httpx.Response(
    202,
    json={"data": {"submission_id": 77, "status": "PENDING"}, "meta": {}},
)
_ALL = {"user_id": "U1", "roles": ["R1"], "branch_access": "all", "primary_branch": "001"}

M_TYPE = "generalaffair.parameter.asset-type"
M_LIST = "generalaffair.asset.list"
M_DEPR = "generalaffair.asset.depreciation"
M_RPT = "generalaffair.report.asset-list"
M_APP = "generalaffair.approval.asset"
MON = "finance.monitoring.authorization"
BASE_MON = "/api/finance/monitoring/authorization"


def _menus(**keys):
    return [{"menu_key": k, "actions": list(v)} for k, v in keys.items()]


# ── 1. 401 Unauthenticated ────────────────────────────────────────────────────


def test_unauthenticated_requests_return_401():
    from fastapi.testclient import TestClient
    from app.main import create_app
    from app.shared.config import Settings
    from tests.conftest import CSRF_HEADERS

    cfg = Settings(
        app_env="test",
        seed_dev_users=False,
        api_python_base_url="http://api-python:8000",
        session_secret="test-secret-12345",
        cors_origin="http://localhost:5173",
        auth_providers="password",
        isf_auth_database_url="postgresql://transaction:CHANGE_ME@localhost:5432/unused",
    )
    anon = TestClient(create_app(cfg), headers=CSRF_HEADERS)
    for method, path in (
        ("get", "/api/generalaffair/asset-types"),
        ("get", "/api/generalaffair/assets"),
        ("post", "/api/generalaffair/assets"),
        ("get", "/api/generalaffair/assets/depreciation/preview?year=2026"),
        ("post", "/api/generalaffair/assets/depreciation"),
        ("get", "/api/generalaffair/report/assets"),
        ("get", "/api/generalaffair/report/assets/export.xlsx"),
    ):
        r = getattr(anon, method)(path, json={}) if method == "post" else getattr(anon, method)(path)
        assert r.status_code == 401, (method, path, r.status_code)


# ── 2. Menu Permissions (403 MENU_DENIED & QAC Report Access) ────────────────


def test_menu_actions_enforced_per_role():
    with patch("app.modules.generalaffair.assets.get_api_python", new=AsyncMock(return_value=_OK)), \
         patch("app.modules.generalaffair.assets.post_api_python", new=AsyncMock(return_value=_CREATED)):
        # SPVGA has view + detail only on assets -> cannot POST/PUT
        spvga = _full_client(_menus(**{M_LIST: ("view", "detail"), M_DEPR: ("view",)}), _SINGLE)
        assert spvga.get("/api/generalaffair/assets").status_code == 200
        assert spvga.get("/api/generalaffair/assets/10").status_code == 200
        assert spvga.post("/api/generalaffair/assets", json={"name": "X"}).status_code == 403
        assert spvga.put("/api/generalaffair/assets/10", json={"name": "X"}).status_code == 403
        assert spvga.post("/api/generalaffair/assets/depreciation", json={"year": 2026}).status_code == 403

        # GA without report menu -> 403 on report & export
        ga_no_rpt = _full_client(_menus(**{M_LIST: ("view", "tambah")}), _SINGLE)
        assert ga_no_rpt.get("/api/generalaffair/report/assets").status_code == 403
        assert ga_no_rpt.get("/api/generalaffair/report/assets/export.xlsx").status_code == 403

    # QAC with report menu -> 200 on report
    with patch("app.modules.generalaffair.assets.get_report_api", new=AsyncMock(return_value=_OK)):
        qac = _full_client(_menus(**{M_RPT: ("view",)}), _SINGLE)
        assert qac.get("/api/generalaffair/report/assets").status_code == 200


# ── 3. Branch Isolation (403 BRANCH_DENIED & scope_branch) ───────────────────


def test_single_branch_cannot_query_or_mutate_other_branch():
    c = _full_client(_menus(**{M_LIST: ("view", "tambah", "edit", "detail"), M_DEPR: ("view", "tambah"), M_RPT: ("view",)}), _SINGLE)
    with patch("app.modules.generalaffair.assets.get_api_python", new=AsyncMock(return_value=_OK)) as g, \
         patch("app.modules.generalaffair.assets.post_api_python", new=AsyncMock(return_value=_CREATED)) as p, \
         patch("app.modules.generalaffair.assets.get_report_api", new=AsyncMock(return_value=_OK)) as rpt:
        # Other branch requested -> 403
        assert c.get("/api/generalaffair/assets?branch=002").status_code == 403
        assert c.post("/api/generalaffair/assets", json={"name": "X", "branch_code": "002"}).status_code == 403
        assert c.get("/api/generalaffair/assets/depreciation/preview?year=2026&branch_code=002").status_code == 403
        assert c.post("/api/generalaffair/assets/depreciation", json={"year": 2026, "branch_code": "002"}).status_code == 403
        assert c.get("/api/generalaffair/report/assets?branch=002").status_code == 403
        assert c.get("/api/generalaffair/report/assets/export.xlsx?branch=002").status_code == 403
        g.assert_not_called()
        p.assert_not_called()
        rpt.assert_not_called()

        # By-id forwards scope_branch=001
        assert c.get("/api/generalaffair/assets/99").status_code == 200
        assert g.await_args.kwargs["params"] == {"scope_branch": "001"}


# ── 4. Reserved Key Stripping & B12 Server-Side Recalc Payload ───────────────


def test_reserved_keys_stripped_and_depreciation_forwards_only_year_branch_user():
    with patch("app.modules.generalaffair.assets.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as p:
        c = _full_client(_menus(**{M_LIST: ("view", "edit"), M_DEPR: ("view", "tambah")}), _SINGLE)

        # PUT /assets/{id} strips before, asset_id, action, entity_type, module, user_id
        r1 = c.put("/api/generalaffair/assets/42", json={
            "register_number": "INV-42",
            "asset_type_id": 2,
            "name": "SERVER",
            "before": {"init_value": 1},
            "asset_id": 999,
            "action": "retire",
            "entity_type": "bank",
            "module": "finance",
            "user_id": "EVIL",
        })
        assert r1.status_code == 202
        sent1 = p.await_args.kwargs["json_body"]
        for forbidden in ("before", "asset_id", "action", "entity_type", "module"):
            assert forbidden not in sent1
        assert sent1["user_id"] == "U1"
        assert p.await_args.kwargs["params"] == {"scope_branch": "001"}

        # POST /assets/depreciation strips rows, total_amount, summary (B12)
        p.reset_mock()
        r2 = c.post("/api/generalaffair/assets/depreciation", json={
            "year": 2026,
            "rows": [{"amount": 1}],
            "total_amount": 1,
            "summary": {"total_amount": 1},
            "user_id": "EVIL",
        })
        assert r2.status_code == 202
        sent2 = p.await_args.kwargs["json_body"]
        assert sent2 == {"year": 2026, "branch_code": "001", "user_id": "U1"}


# ── 5. Approver Gate: SPVGA vs SPVACC/SPVKEU ──────────────────────────────────


def test_approver_gate_spvga_vs_spvacc_on_ga_entities():
    # SPVACC / SPVKEU (monitoring:edit without generalaffair.approval.asset:edit)
    spvacc = _full_client(_menus(**{MON: ("view", "edit")}), _SINGLE)
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=httpx.Response(200, json={"data": {}, "meta": {}}))) as p:
        r = spvacc.post(f"{BASE_MON}/submission/1/approve", json={})
        assert r.status_code == 200
        deny = p.await_args.kwargs["params"]["deny_entity_type"]
        assert "ga_asset_depreciation" in deny
        assert "ga_asset_mutation" in deny

    # SPVACC cannot view detail of ga_asset_depreciation
    detail_resp = httpx.Response(200, json={"data": {"id": 5, "entity_type": "ga_asset_depreciation", "payload": {}}, "meta": {}})
    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=detail_resp)):
        r_det = spvacc.get(f"{BASE_MON}/submission/5")
        assert r_det.status_code == 403

    # SPVGA (monitoring:view + generalaffair.approval.asset:view,edit) -> allow_entity_type only GA entities
    spvga = _full_client(_menus(**{MON: ("view",), M_APP: ("view", "edit", "detail")}), _SINGLE)
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=httpx.Response(200, json={"data": {}, "meta": {}}))) as p:
        r2 = spvga.post(f"{BASE_MON}/submission/1/approve", json={})
        assert r2.status_code == 200
        params = p.await_args.kwargs["params"]
        assert params["allow_entity_type"] == ["ga_asset_depreciation", "ga_asset_mutation"]
        assert "deny_entity_type" not in params

    with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=detail_resp)):
        assert spvga.get(f"{BASE_MON}/submission/5").status_code == 200


def test_direct_submission_draft_and_edit_blocked_for_ga_asset_entities():
    maker = _full_client(_menus(**{M_DEPR: ("view", "tambah", "edit"), M_LIST: ("view", "tambah", "edit")}), _SINGLE)
    for et in ("ga_asset_depreciation", "ga_asset_mutation"):
        r_post = maker.post(
            f"{BASE_MON}/submission/",
            json={"entity_type": et, "module": "generalaffair", "payload": {"year": 2026}},
        )
        assert r_post.status_code == 400
        assert r_post.json()["error"]["code"] == "DIRECT_SUBMISSION_DISABLED"

        detail_resp = httpx.Response(200, json={"data": {"id": 88, "entity_type": et, "payload": {}}, "meta": {}})
        with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=detail_resp)):
            r_put = maker.put(f"{BASE_MON}/submission/88", json={"payload": {"year": 2026}})
            assert r_put.status_code == 400
            assert r_put.json()["error"]["code"] == "DIRECT_SUBMISSION_DISABLED"
