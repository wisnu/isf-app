"""BFF Tutup Buku & BackDate (maker-checker, mocked downstream)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
from fastapi import Request

from tests.test_security_hardening import _full_client

_SUBMITTED = httpx.Response(
    202, json={"data": {"submission_id": 77, "status": "PENDING", "bypassed_auth": False}, "meta": {}}
)
_OK = httpx.Response(200, json={"data": {}, "meta": {}})

_ALL = {"user_id": "ARIS", "roles": ["R1"], "branch_access": "all", "primary_branch": "002"}
_HQ_SINGLE = {"user_id": "SPV1", "roles": ["R1"], "branch_access": "single", "primary_branch": "001"}
_BRANCH_SINGLE = {"user_id": "QUDRAT", "roles": ["R1"], "branch_access": "single", "primary_branch": "002"}

PAGE = "finance.closing"
M_CLOSE = PAGE + ".close_day"
M_BACK = PAGE + ".backdate"
M_APP = "finance.approval.closing"
MON = "finance.monitoring.authorization"
BASE = "/api/finance/closing"
GEN = "/api/finance/monitoring/authorization"
DENIED_MSG = "Periode akuntansi bersifat global"
_MOD = "app.modules.finance.closing"

_MAKER = [
    {"menu_key": PAGE, "actions": ["view"]},
    {"menu_key": M_CLOSE, "actions": ["view", "edit"]},
    {"menu_key": M_BACK, "actions": ["view", "edit"]},
]
_CLOSE_BODY = {"process_date": "2026-01-31", "expected_active_date": "2026-01-01", "notes": "  Tutup Januari  "}
_BACK_BODY = {"process_date": "2026-01-15", "expected_active_date": "2026-02-01",
              "reason": "  Koreksi jurnal salah posting 15-01  "}


def _sent(p: AsyncMock) -> dict:
    return p.call_args.kwargs


def test_no_menu_403():
    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as p, \
         patch(f"{_MOD}.get_api_python", new=AsyncMock(return_value=_OK)) as g:
        c = _full_client([], _ALL)
        assert c.get(f"{BASE}/status").status_code == 403
        assert c.get(f"{BASE}/pending").status_code == 403
        assert c.get(f"{BASE}/precheck?process_date=2026-01-31").status_code == 403
        assert c.post(f"{BASE}/close-day", json=_CLOSE_BODY).status_code == 403
        assert c.post(f"{BASE}/backdate", json=_BACK_BODY).status_code == 403
        # hanya view halaman → tanpa sub-key tidak boleh submit; sub-key tidak saling menggantikan
        c = _full_client([{"menu_key": PAGE, "actions": ["view"]}], _ALL)
        assert c.post(f"{BASE}/close-day", json=_CLOSE_BODY).status_code == 403
        c = _full_client([{"menu_key": M_CLOSE, "actions": ["view", "edit"]}], _ALL)
        assert c.post(f"{BASE}/backdate", json=_BACK_BODY).status_code == 403
        c = _full_client([{"menu_key": M_BACK, "actions": ["view", "edit"]}], _ALL)
        assert c.post(f"{BASE}/close-day", json=_CLOSE_BODY).status_code == 403
        # aksi view saja di sub-key → tidak cukup (butuh edit)
        c = _full_client([{"menu_key": M_CLOSE, "actions": ["view"]}], _ALL)
        assert c.post(f"{BASE}/close-day", json=_CLOSE_BODY).status_code == 403
        p.assert_not_called()
        g.assert_not_called()


def test_single_branch_non_head_office_denied():
    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as p:
        c = _full_client(_MAKER, _BRANCH_SINGLE)
        for r in (c.post(f"{BASE}/close-day", json=_CLOSE_BODY), c.post(f"{BASE}/backdate", json=_BACK_BODY)):
            assert r.status_code == 403
            assert r.json()["error"]["code"] == "BRANCH_DENIED"
            assert DENIED_MSG in r.json()["error"]["message"]
        p.assert_not_called()
    for session in (_HQ_SINGLE, _ALL):
        with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as p:
            c = _full_client(_MAKER, session)
            assert c.post(f"{BASE}/close-day", json=_CLOSE_BODY).status_code == 202
            assert c.post(f"{BASE}/backdate", json=_BACK_BODY).status_code == 202
            assert p.await_count == 2


def test_close_day_payload_whitelisted_and_identity_from_session():
    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as p:
        c = _full_client(_MAKER, _HQ_SINGLE)
        r = c.post(f"{BASE}/close-day", json=_CLOSE_BODY)
        assert r.status_code == 202
        assert r.json()["data"]["submission_id"] == 77
        kw = _sent(p)
        assert kw["json_body"] == {
            "entity_type": "accounting_close_day",
            "module": "keuangan",
            "payload": {"action": "close_day", "process_date": "2026-01-31",
                        "expected_active_date": "2026-01-01", "notes": "Tutup Januari"},
        }
        assert kw["params"] == {"user_id": "SPV1", "branch_code": "001"}
        assert p.call_args.args[0] == "/api/finance/monitoring/authorization/save-and-submit/"

        # notes opsional/kosong → tidak ada di payload
        c.post(f"{BASE}/close-day", json={"process_date": "2026-01-31", "expected_active_date": "2026-01-01", "notes": "  "})
        assert "notes" not in _sent(p)["json_body"]["payload"]

        p.reset_mock()
        base = {"process_date": "2026-01-31", "expected_active_date": "2026-01-01"}
        for extra in ({"user_id": "EVIL"}, {"branch_code": "009"}, {"run_token": "x"}, {"summary": {}}, {"action": "x"}):
            assert c.post(f"{BASE}/close-day", json={**base, **extra}).status_code == 422, extra
        for bad in (
            {"expected_active_date": "2026-01-01"},
            {**base, "process_date": "2026-13-40"},
            {**base, "process_date": "31-01-2026"},
            {**base, "expected_active_date": "bukan"},
            {**base, "notes": "x" * 201},
        ):
            assert c.post(f"{BASE}/close-day", json=bad).status_code == 422, bad
        p.assert_not_called()


def test_backdate_payload_and_reason_validation():
    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=_SUBMITTED)) as p:
        c = _full_client(_MAKER, _ALL)
        r = c.post(f"{BASE}/backdate", json=_BACK_BODY)
        assert r.status_code == 202
        kw = _sent(p)
        assert kw["json_body"]["entity_type"] == "accounting_backdate"
        assert kw["json_body"]["module"] == "keuangan"
        assert kw["json_body"]["payload"] == {
            "action": "backdate", "process_date": "2026-01-15",
            "expected_active_date": "2026-02-01", "reason": "Koreksi jurnal salah posting 15-01",
        }
        assert kw["params"]["user_id"] == "ARIS"

        p.reset_mock()
        base = {"process_date": "2026-01-15", "expected_active_date": "2026-02-01"}
        for bad in (
            base,                                   # reason hilang
            {**base, "reason": ""},
            {**base, "reason": "          "},       # hanya spasi
            {**base, "reason": "pendek"},           # < 10
            {**base, "reason": "x" * 201},
            {**base, "reason": "alasan cukup panjang", "user_id": "EVIL"},
            {**base, "reason": "alasan cukup panjang", "notes": "x"},
            {"process_date": "2026-02-30", "expected_active_date": "2026-02-01", "reason": "alasan cukup panjang"},
        ):
            assert c.post(f"{BASE}/backdate", json=bad).status_code == 422, bad
        p.assert_not_called()


def test_downstream_error_relayed_and_not_audited():
    conflict = httpx.Response(409, json={"error": {"code": "CONFLICT", "message": "masih menunggu"}, "meta": {}})
    with patch(f"{_MOD}.post_api_python", new=AsyncMock(return_value=conflict)):
        c = _full_client(_MAKER, _ALL)
        r = c.post(f"{BASE}/close-day", json=_CLOSE_BODY)
        assert r.status_code == 409


def test_read_endpoints_proxy():
    with patch(f"{_MOD}.get_api_python", new=AsyncMock(return_value=_OK)) as g:
        c = _full_client([{"menu_key": PAGE, "actions": ["view"]}], _BRANCH_SINGLE)  # baca tanpa gate cabang
        assert c.get(f"{BASE}/status").status_code == 200
        assert c.get(f"{BASE}/pending").status_code == 200
        assert c.get(f"{BASE}/precheck?process_date=2026-01-31").status_code == 200
        assert g.await_args_list[0].args[0] == "/api/finance/closing/status"
        assert g.await_args_list[1].args[0] == "/api/finance/closing/pending"
        assert g.await_args_list[2].args[0] == "/api/finance/closing/precheck"
        assert g.await_args_list[2].kwargs["params"] == {"process_date": "2026-01-31"}
        g.reset_mock()
        for q in ("", "?process_date=31-01-2026", "?process_date=2026-02-30", "?process_date=abc"):
            assert c.get(f"{BASE}/precheck{q}").status_code == 422, q
        g.assert_not_called()


def test_generic_submit_paths_branch_gate():
    detail_close = httpx.Response(200, json={"data": {"entity_type": "accounting_close_day", "payload": {}}})
    detail_back = httpx.Response(200, json={"data": {"entity_type": "accounting_backdate", "payload": {}}})
    full = ["view", "tambah", "edit"]
    menus = [{"menu_key": M_CLOSE, "actions": full}, {"menu_key": M_BACK, "actions": full},
             {"menu_key": MON, "actions": ["view"]}]
    gen_close = {"entity_type": "accounting_close_day", "module": "keuangan", "payload": {"action": "close_day"}}
    gen_back = {"entity_type": "accounting_backdate", "module": "keuangan", "payload": {"action": "backdate"}}
    for entity_body, detail in ((gen_close, detail_close), (gen_back, detail_back)):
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

            c = _full_client(menus, _HQ_SINGLE)
            assert c.post(f"{GEN}/save-and-submit/", json=entity_body).status_code == 202
            assert post.await_count == 1
            # jalur DRAFT langsung ditutup
            assert c.post(f"{GEN}/submission/", json=entity_body).status_code == 400
            assert post.await_count == 1


def test_registry():
    from app.modules.finance import monitoring as m
    for et, maker_menu in (("accounting_close_day", M_CLOSE), ("accounting_backdate", M_BACK)):
        assert m._ENTITY_MENU[et] == maker_menu
        assert m._ENTITY_APPROVER_MENU[et] == M_APP
        assert et in m._GLOBAL_ONLY_ENTITIES
        assert et in m._DIRECT_BLOCKED


def test_decision_scope_follows_approver_menu():
    from app.modules.finance.monitoring import _decision_scope
    types = {"accounting_close_day", "accounting_backdate"}

    def scope(menus, session):
        c = _full_client(menus, session)
        captured = {}

        async def _probe(request: Request):
            captured.update(await _decision_scope(request))
            return {}

        c.app.add_api_route("/__scope", _probe, methods=["GET"])
        assert c.get("/__scope").status_code == 200
        return captured

    # SPVACC (maker): monitoring:edit tanpa menu approver → kedua entity ditolak
    spvacc = scope([{"menu_key": MON, "actions": ["view", "edit"]},
                    {"menu_key": M_CLOSE, "actions": ["view", "edit"]},
                    {"menu_key": M_BACK, "actions": ["view", "edit"]}], _ALL)
    assert types <= set(spvacc["deny_entity_type"])
    # ADM: monitoring:edit + approver menu → tidak ditolak
    adm = scope([{"menu_key": MON, "actions": ["view", "edit"]},
                 {"menu_key": M_APP, "actions": ["view", "edit", "detail"]}], _ALL)
    assert not types & set(adm.get("deny_entity_type", []))
    # approver menu tanpa monitoring:edit → allow-list memuat kedua entity
    only_app = scope([{"menu_key": M_APP, "actions": ["view", "edit"]}], _ALL)
    assert types <= set(only_app["allow_entity_type"])
