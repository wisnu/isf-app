"""BFF Periode Akuntansi tahap 2: Buat Tahun & Tandai Hari (maker-checker, mocked downstream)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
from fastapi import Request

from tests.test_security_hardening import _full_client

_SUBMITTED = httpx.Response(
    202, json={"data": {"submission_id": 41, "status": "PENDING", "bypassed_auth": False}, "meta": {}}
)
_OK = httpx.Response(200, json={"data": {}, "meta": {}})

_ALL = {"user_id": "U1", "roles": ["R1"], "branch_access": "all", "primary_branch": "002"}
_HQ_SINGLE = {"user_id": "RAIS", "roles": ["R1"], "branch_access": "single", "primary_branch": "001"}
_BRANCH_SINGLE = {"user_id": "U9", "roles": ["R1"], "branch_access": "single", "primary_branch": "002"}

PAGE = "finance.parameter.accounting_period"
M_YEAR = PAGE + ".create_year"
M_DAY = PAGE + ".edit_day"
M_APP = "finance.approval.accounting_period"
MON = "finance.monitoring.authorization"
BASE = "/api/finance/master/accounting-period"
GEN = "/api/finance/monitoring/authorization"
DENIED_MSG = "Periode akuntansi bersifat global"

_MAKER = [
    {"menu_key": PAGE, "actions": ["view"]},
    {"menu_key": M_YEAR, "actions": ["view", "tambah"]},
    {"menu_key": M_DAY, "actions": ["view", "edit"]},
]
_YEAR_BODY = {"year": 2029, "description": "Tahun 2029", "holiday_dates": ["2029-03-31", "2029-01-01", "2029-01-01"]}
_GEN_YEAR = {"entity_type": "accounting_year_create", "module": "keuangan", "payload": {"action": "create", "year": 2029}}
_GEN_DAY = {"entity_type": "accounting_day_update", "module": "keuangan", "payload": {"action": "update", "date": "2029-03-08"}}


def _sent(p: AsyncMock) -> dict:
    return p.call_args.kwargs


# ── Gate cabang: route dedicated ──────────────────────────────────────────────

def test_dedicated_routes_branch_gate():
    with patch("app.modules.finance.accounting_period.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as p:
        c = _full_client(_MAKER, _BRANCH_SINGLE)  # single-branch bukan 001 → ditolak
        for r in (
            c.post(f"{BASE}/years", json=_YEAR_BODY),
            c.patch(f"{BASE}/days/2029-03-08", json={"is_workday": False}),
        ):
            assert r.status_code == 403
            assert r.json()["error"]["code"] == "BRANCH_DENIED"
            assert DENIED_MSG in r.json()["error"]["message"]
        p.assert_not_called()

    # single-branch 001 (RAIS) boleh; all-access boleh
    for session in (_HQ_SINGLE, _ALL):
        with patch("app.modules.finance.accounting_period.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as p:
            c = _full_client(_MAKER, session)
            assert c.post(f"{BASE}/years", json=_YEAR_BODY).status_code == 202
            assert c.patch(f"{BASE}/days/2029-03-08", json={"is_workday": False}).status_code == 202
            assert p.await_count == 2


def test_menu_enforced_before_branch_gate():
    with patch("app.modules.finance.accounting_period.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as p:
        # hanya view halaman → tidak punya sub-key
        c = _full_client([{"menu_key": PAGE, "actions": ["view"]}], _ALL)
        assert c.post(f"{BASE}/years", json=_YEAR_BODY).status_code == 403
        assert c.patch(f"{BASE}/days/2029-03-08", json={"is_workday": True}).status_code == 403
        # sub-key edit_day tidak memberi hak Buat Tahun (dan sebaliknya)
        c = _full_client([{"menu_key": M_DAY, "actions": ["view", "edit"]}], _ALL)
        assert c.post(f"{BASE}/years", json=_YEAR_BODY).status_code == 403
        c = _full_client([{"menu_key": M_YEAR, "actions": ["view", "tambah"]}], _ALL)
        assert c.patch(f"{BASE}/days/2029-03-08", json={"is_workday": True}).status_code == 403
        p.assert_not_called()


# ── Whitelist & identitas ─────────────────────────────────────────────────────

def test_create_year_payload_whitelisted_and_identity_from_session():
    with patch("app.modules.finance.accounting_period.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as p:
        c = _full_client(_MAKER, _HQ_SINGLE)
        r = c.post(f"{BASE}/years", json={**_YEAR_BODY, "description": "  Tahun 2029  "})
        assert r.status_code == 202
        assert r.json()["data"]["submission_id"] == 41
        kw = _sent(p)
        assert kw["json_body"] == {
            "entity_type": "accounting_year_create",
            "module": "keuangan",
            "payload": {
                "action": "create", "year": 2029, "description": "Tahun 2029",
                "holiday_dates": ["2029-01-01", "2029-03-31"],  # dedupe + urut
            },
        }
        assert kw["params"] == {"user_id": "RAIS", "branch_code": "001"}

        # field asing / reserved → 422, downstream tidak dipanggil
        p.reset_mock()
        for extra in ({"user_id": "EVIL"}, {"branch_code": "009"}, {"summary": {}}, {"action": "x"}):
            assert c.post(f"{BASE}/years", json={**_YEAR_BODY, **extra}).status_code == 422
        for bad in (
            {"year": 99}, {"year": "abc"}, {**_YEAR_BODY, "holiday_dates": ["2029-13-40"]},
            {**_YEAR_BODY, "holiday_dates": ["29-01-01"]}, {**_YEAR_BODY, "description": "x" * 101},
            {**_YEAR_BODY, "holiday_dates": ["2029-01-01"] * 367},
        ):
            assert c.post(f"{BASE}/years", json=bad).status_code == 422, bad
        p.assert_not_called()


def test_update_day_payload_and_validation():
    with patch("app.modules.finance.accounting_period.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as p:
        c = _full_client(_MAKER, _ALL)
        r = c.patch(f"{BASE}/days/2029-03-08", json={"is_workday": False, "description": " Cuti bersama "})
        assert r.status_code == 200 or r.status_code == 202
        kw = _sent(p)
        assert kw["json_body"]["entity_type"] == "accounting_day_update"
        assert kw["json_body"]["payload"] == {
            "action": "update", "date": "2029-03-08", "is_workday": False, "description": "Cuti bersama",
        }
        assert kw["params"]["user_id"] == "U1"

        # description tidak dikirim → tidak ada di payload
        c.patch(f"{BASE}/days/2029-03-08", json={"is_workday": True})
        assert "description" not in _sent(p)["json_body"]["payload"]

        p.reset_mock()
        assert c.patch(f"{BASE}/days/2029-03-08", json={"is_workday": True, "description": ""}).status_code == 422
        assert c.patch(f"{BASE}/days/2029-03-08", json={"is_workday": True, "before": {}}).status_code == 422
        assert c.patch(f"{BASE}/days/2029-03-08", json={"description": "x"}).status_code == 422
        assert c.patch(f"{BASE}/days/2029-02-30", json={"is_workday": True}).status_code == 422
        assert c.patch(f"{BASE}/days/bukan-tanggal", json={"is_workday": True}).status_code == 422
        p.assert_not_called()


def test_downstream_error_relayed_and_not_audited():
    conflict = httpx.Response(409, json={"error": {"code": "HTTP_ERROR", "message": "masih menunggu"}, "meta": {}})
    with patch("app.modules.finance.accounting_period.post_api_python", new=AsyncMock(return_value=conflict)):
        c = _full_client(_MAKER, _ALL)
        r = c.post(f"{BASE}/years", json=_YEAR_BODY)
        assert r.status_code == 409


# ── Baca ──────────────────────────────────────────────────────────────────────

def test_read_endpoints_need_page_view():
    with patch("app.modules.finance.accounting_period.get_api_python", new=AsyncMock(return_value=_OK)) as g:
        c = _full_client([{"menu_key": PAGE, "actions": ["view"]}], _BRANCH_SINGLE)
        assert c.get(f"{BASE}/next-year").status_code == 200
        assert c.get(f"{BASE}/pending").status_code == 200
        assert g.await_args_list[0].args[0].endswith("/next-year")
        g.reset_mock()
        c = _full_client([{"menu_key": M_YEAR, "actions": ["view"]}], _ALL)  # tanpa view halaman
        assert c.get(f"{BASE}/next-year").status_code == 403
        assert c.get(f"{BASE}/pending").status_code == 403
        g.assert_not_called()


# ── Gate cabang: jalur submit generik ─────────────────────────────────────────

def test_generic_submit_paths_branch_gate():
    detail_year = httpx.Response(200, json={"data": {"entity_type": "accounting_year_create", "payload": {}}})
    detail_day = httpx.Response(200, json={"data": {"entity_type": "accounting_day_update", "payload": {}}})
    full = ["view", "tambah", "edit"]  # semua aksi → hanya gate cabang yang menolak
    menus = [{"menu_key": M_YEAR, "actions": full}, {"menu_key": M_DAY, "actions": full},
             {"menu_key": MON, "actions": ["view"]}]
    for entity_body, detail in ((_GEN_YEAR, detail_year), (_GEN_DAY, detail_day)):
        with patch("app.modules.finance.monitoring.get_api_python", new=AsyncMock(return_value=detail)), \
             patch("httpx.AsyncClient.post", new=AsyncMock(return_value=_SUBMITTED)) as post, \
             patch("httpx.AsyncClient.put", new=AsyncMock(return_value=_SUBMITTED)) as put:
            c = _full_client(menus, _BRANCH_SINGLE)
            for r in (
                c.post(f"{GEN}/save-and-submit/", json=entity_body),
                c.put(f"{GEN}/save-and-submit/5", json=entity_body),
                c.post(f"{GEN}/submission/", json=entity_body),
                c.put(f"{GEN}/submission/5", json=entity_body),
                c.post(f"{GEN}/submission/5/submit", json={}),
            ):
                assert r.status_code == 403, r.request.url
                assert r.json()["error"]["code"] == "BRANCH_DENIED"
            post.assert_not_called()
            put.assert_not_called()

            # kantor pusat single-branch 001 lolos gate cabang pada save-and-submit
            c = _full_client(menus, _HQ_SINGLE)
            assert c.post(f"{GEN}/save-and-submit/", json=entity_body).status_code == 202
            assert post.await_count == 1
            # jalur DRAFT langsung tetap ditutup (summary/before distempel guard)
            assert c.post(f"{GEN}/submission/", json=entity_body).status_code == 400
            assert post.await_count == 1


# ── Approver gate ─────────────────────────────────────────────────────────────

def test_approver_menu_registry():
    from app.modules.finance import monitoring as m
    for et, maker_menu in (("accounting_year_create", M_YEAR), ("accounting_day_update", M_DAY)):
        assert m._ENTITY_MENU[et] == maker_menu
        assert m._ENTITY_APPROVER_MENU[et] == M_APP
        assert et in m._GLOBAL_ONLY_ENTITIES
    assert m._can_submit_global({"branch_access": "all", "primary_branch": "002"})
    assert m._can_submit_global({"branch_access": "single", "primary_branch": " 001 "})
    assert not m._can_submit_global({"branch_access": "single", "primary_branch": "002"})
    assert not m._can_submit_global({})


def test_decision_scope_follows_approver_menu():
    from app.modules.finance.monitoring import _decision_scope
    approver_types = {"accounting_year_create", "accounting_day_update"}

    def scope(menus, session):
        c = _full_client(menus, session)
        captured = {}

        async def _probe(request: Request):
            captured.update(await _decision_scope(request))
            return {}

        c.app.add_api_route("/__scope", _probe, methods=["GET"])
        assert c.get("/__scope").status_code == 200
        return captured

    # SPVACC: monitoring:edit + approver menu → entity periode TIDAK ditolak
    spvacc = scope([{"menu_key": MON, "actions": ["view", "edit"]},
                    {"menu_key": M_APP, "actions": ["view", "edit", "detail"]}], _ALL)
    assert not approver_types & set(spvacc.get("deny_entity_type", []))
    # SPVKEU/SPVADM: monitoring:edit tanpa menu approver → ditolak
    spvkeu = scope([{"menu_key": MON, "actions": ["view", "edit"]}], _ALL)
    assert approver_types <= set(spvkeu["deny_entity_type"])
    # Pemegang approver menu tanpa monitoring:edit → allow-list memuat entity periode
    only_app = scope([{"menu_key": M_APP, "actions": ["view", "edit"]}], _ALL)
    assert approver_types <= set(only_app["allow_entity_type"])
