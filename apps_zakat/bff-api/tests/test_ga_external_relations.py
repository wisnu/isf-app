"""BFF tests — Hubungan Eksternal (`generalaffair`): 401, 403 MENU_DENIED, branch stamp, audit tanpa PII."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from app.shared.config import Settings
from tests.test_security_hardening import CSRF_HEADERS, _SINGLE, _full_client

_MOD = "app.modules.generalaffair.external_relations"
BASE = "/api/generalaffair/external-relations"
M_REGION = "generalaffair.external-relations.region"
M_ISLAM = "generalaffair.external-relations.islamic-org"
M_NEWS = "generalaffair.external-relations.news-agency"
_FULL = ("view", "tambah", "edit", "hapus")

_OK = httpx.Response(200, json={"data": {"rows": [], "pagination": {"page": 1, "page_size": 25, "total": 0, "total_pages": 0}}, "meta": {}})
_CREATED_REGION = httpx.Response(201, json={"data": {"region_area_id": 11, "region_area_code": "JKT", "region_area_name": "Jakarta"}, "meta": {}})
_CREATED_REP = httpx.Response(201, json={"data": {"region_representation_id": 22, "region_area_id": 11, "individu_id": 33, "name": "Budi"}, "meta": {}})
_CREATED_ORG = httpx.Response(201, json={"data": {"ext_org_id": 44, "name": "BAZNAS"}, "meta": {}})
_CREATED_CONTACT = httpx.Response(201, json={"data": {"ext_contact_id": 55, "ext_org_id": 44, "individu_id": 66, "name": "Sari"}, "meta": {}})


def _menus(**keys):
    return [{"menu_key": k, "actions": list(v)} for k, v in keys.items()]


def test_unauthenticated_returns_401():
    c = TestClient(create_app(Settings(app_env="test", session_secret="test-secret-12345")), headers=CSRF_HEADERS)
    for method, path in (
        ("get", f"{BASE}/regions"),
        ("post", f"{BASE}/regions"),
        ("get", f"{BASE}/islamic-organizations"),
        ("put", f"{BASE}/islamic-organizations/1"),
        ("delete", f"{BASE}/islamic-organizations/1"),
        ("get", f"{BASE}/news-agencies"),
        ("post", f"{BASE}/news-agencies/1/journalists"),
        ("delete", f"{BASE}/news-agencies/1/journalists/2"),
    ):
        kwargs = {"json": {}} if method in ("post", "put") else {}
        resp = getattr(c, method)(path, **kwargs)
        assert resp.status_code == 401, f"{method} {path} -> {resp.status_code}"
        assert resp.json()["error"]["code"] == "UNAUTHORIZED"


def test_menu_denied_403_per_submodule_and_action():
    with patch(f"{_MOD}.get_api_python", new=AsyncMock(return_value=_OK)) as g, \
         patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_OK)) as p:
        # Role tanpa izin sama sekali
        c_none = _full_client(_menus(), _SINGLE)
        for path in (f"{BASE}/regions", f"{BASE}/islamic-organizations", f"{BASE}/news-agencies"):
            r = c_none.get(path)
            assert r.status_code == 403 and r.json()["error"]["code"] == "MENU_DENIED"

        # Punya region view-only: tidak boleh POST/PUT/DELETE, dan tidak boleh akses islamic-org/news-agency
        c_view = _full_client(_menus(**{M_REGION: ("view",)}), _SINGLE)
        assert c_view.get(f"{BASE}/regions").status_code == 200
        assert c_view.post(f"{BASE}/regions", json={"region_area_code": "A", "region_area_name": "B"}).status_code == 403
        assert c_view.put(f"{BASE}/regions/1", json={"region_area_code": "A", "region_area_name": "B"}).status_code == 403
        assert c_view.delete(f"{BASE}/regions/1").status_code == 403
        assert c_view.post(f"{BASE}/regions/1/representatives", json={"name": "X"}).status_code == 403
        assert c_view.get(f"{BASE}/islamic-organizations").status_code == 403
        assert c_view.get(f"{BASE}/news-agencies").status_code == 403

        # Punya islamic-org penuh: tetap tidak bisa akses news-agency
        c_islam = _full_client(_menus(**{M_ISLAM: _FULL}), _SINGLE)
        assert c_islam.get(f"{BASE}/islamic-organizations").status_code == 200
        assert c_islam.get(f"{BASE}/news-agencies").status_code == 403
        p.assert_not_called()
        assert g.call_count == 2


def test_create_contact_stamps_branch_from_session_and_rejects_missing_branch():
    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_CREATED_REP)) as p:
        c = _full_client(_menus(**{M_REGION: _FULL, M_ISLAM: _FULL, M_NEWS: _FULL}), _SINGLE)
        r = c.post(
            f"{BASE}/regions/11/representatives",
            json={"name": "Budi", "branch_code": "999"},
        )
        assert r.status_code == 201
        assert p.call_args.kwargs["json_body"]["branch_code"] == "001"

        # Organisasi Islam & Kantor Berita juga mengisi branch_code dari session
        assert c.post(f"{BASE}/islamic-organizations/44/contacts", json={"name": "Sari", "branch_code": "888"}).status_code == 201
        assert p.call_args.kwargs["json_body"]["branch_code"] == "001"
        assert c.post(f"{BASE}/news-agencies/44/journalists", json={"name": "Tono", "branch_code": "777"}).status_code == 201
        assert p.call_args.kwargs["json_body"]["branch_code"] == "001"

        # Single-branch tanpa primary_branch -> 403 BRANCH_DENIED
        no_branch = {"user_id": "U2", "roles": ["GA"], "branch_access": "single", "primary_branch": None}
        c_nob = _full_client(_menus(**{M_REGION: _FULL}), no_branch)
        r_nob = c_nob.post(f"{BASE}/regions/11/representatives", json={"name": "Budi"})
        assert r_nob.status_code == 403
        assert r_nob.json()["error"]["code"] == "BRANCH_DENIED"


def test_audit_log_records_metadata_only_without_pii():
    pii_payload = {
        "name": "Rahasia Nama Kontak",
        "address_street": "Jl. Rahasia No 99",
        "address_kecamatan": "Kecamatan X",
        "address_kelurahan": "Kelurahan Y",
        "address_city": "Kota Z",
        "phone_number": "081299998888",
    }

    c = _full_client(_menus(**{M_REGION: _FULL, M_ISLAM: _FULL, M_NEWS: _FULL}), _SINGLE)
    c.app.state.audit = AsyncMock()

    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_CREATED_REGION)):
        r = c.post(f"{BASE}/regions", json={"region_area_code": "BDG", "region_area_name": "Kanwil Bandung"})
        assert r.status_code == 201
    ev = c.app.state.audit.log.await_args
    assert ev.args[0] == "ga_region_created"
    assert ev.kwargs["payload"] == {
        "menu_key": M_REGION,
        "action": "create",
        "resource": "region",
        "entity_id": 11,
    }

    c.app.state.audit.reset_mock()
    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_CREATED_CONTACT)):
        r = c.post(f"{BASE}/islamic-organizations/44/contacts", json=pii_payload)
        assert r.status_code == 201
    ev = c.app.state.audit.log.await_args
    assert ev.args[0] == "ga_islamic_org_contact_created"
    audit_payload = ev.kwargs["payload"]
    assert audit_payload == {
        "menu_key": M_ISLAM,
        "action": "create",
        "resource": "islamic_org_contact",
        "entity_id": 44,
        "contact_id": 55,
    }
    serialized = json.dumps(audit_payload)
    for pii_val in pii_payload.values():
        assert pii_val not in serialized

    # Put & Delete jurnalis + error 409 tidak mencatat audit
    c.app.state.audit.reset_mock()
    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_OK)):
        assert c.put(f"{BASE}/news-agencies/44/journalists/55", json=pii_payload).status_code == 200
        assert c.app.state.audit.log.await_args.kwargs["payload"] == {
            "menu_key": M_NEWS,
            "action": "update",
            "resource": "journalist",
            "entity_id": 44,
            "contact_id": 55,
        }
        c.app.state.audit.reset_mock()
        assert c.delete(f"{BASE}/news-agencies/44/journalists/55").status_code == 200
        assert c.app.state.audit.log.await_args.kwargs["payload"] == {
            "menu_key": M_NEWS,
            "action": "delete",
            "resource": "journalist",
            "entity_id": 44,
            "contact_id": 55,
        }

    c.app.state.audit.reset_mock()
    err_resp = httpx.Response(409, json={"error": {"code": "IN_USE", "message": "Masih dipakai"}, "meta": {}})
    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=err_resp)):
        assert c.delete(f"{BASE}/islamic-organizations/44").status_code == 409
        c.app.state.audit.log.assert_not_called()
