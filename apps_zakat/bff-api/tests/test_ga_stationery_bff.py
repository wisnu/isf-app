"""BFF tests GA Stationery (ATK): menu gate, branch lock, identitas dari session (downstream mock)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from tests.test_security_hardening import _SINGLE, _full_client

MOD = "app.modules.generalaffair.stationery"
B = "/api/generalaffair/stationery"
R = "/api/generalaffair/report"

_OK = httpx.Response(200, json={"data": {"rows": []}, "meta": {}})
_CREATED = httpx.Response(201, json={"data": {"transaction_id": 5}, "meta": {}})
_ALL = {"user_id": "U1", "roles": ["R1"], "branch_access": "all", "primary_branch": "001"}

M_UNIT = "generalaffair.parameter.stationery-unit"
M_ITEM = "generalaffair.parameter.stationery-item"
M_TX = {
    "receipts": "generalaffair.stationery.receipt",
    "returns": "generalaffair.stationery.return",
    "usages": "generalaffair.stationery.usage",
    "disposals": "generalaffair.stationery.disposal",
    "stock-opnames": "generalaffair.stationery.stock-opname",
}
M_RPT = {
    n: f"generalaffair.report.stationery-{n}"
    for n in ("receipt", "return", "usage", "disposal", "recap")
}
RPT_QS = "date_from=2026-12-01&date_to=2026-12-31"


def _menus(**keys):
    return [{"menu_key": k, "actions": list(v)} for k, v in keys.items()]


def _full_menus():
    keys = {M_UNIT: ("view", "tambah", "edit"), M_ITEM: ("view", "tambah", "edit")}
    keys.update({k: ("view", "tambah", "edit") for k in M_TX.values()})
    keys.update({k: ("view",) for k in M_RPT.values()})
    return _menus(**keys)


def _patched(get=_OK, post=_OK, rpt=_OK):
    from contextlib import ExitStack

    stack = ExitStack()
    g = stack.enter_context(patch(f"{MOD}.get_api_python", new=AsyncMock(return_value=get)))
    p = stack.enter_context(patch(f"{MOD}.post_api_python", new=AsyncMock(return_value=post)))
    r = stack.enter_context(patch(f"{MOD}.get_report_api", new=AsyncMock(return_value=rpt)))
    return stack, g, p, r


# ── 401 ───────────────────────────────────────────────────────────────────────


def test_unauthenticated_returns_401():
    from fastapi.testclient import TestClient

    from app.main import create_app
    from app.shared.config import Settings
    from tests.conftest import CSRF_HEADERS

    anon = TestClient(
        create_app(Settings(app_env="test", session_secret="test-secret-12345")),
        headers=CSRF_HEADERS,
    )
    paths = [
        ("get", f"{B}/units"), ("get", f"{B}/units/lookup"), ("post", f"{B}/units"),
        ("get", f"{B}/items"), ("get", f"{B}/items/lookup"), ("post", f"{B}/items"),
        ("get", f"{B}/receipts"), ("get", f"{B}/receipts/1"), ("post", f"{B}/usages"),
        ("put", f"{B}/stock-opnames/1"), ("get", f"{B}/bogus"),
        ("get", f"{R}/stationery-recap?{RPT_QS}"),
        ("get", f"{R}/stationery-usage/export.xlsx?{RPT_QS}"),
    ]
    for method, path in paths:
        r = anon.post(path, json={}) if method == "post" else getattr(anon, method)(path)
        if method == "put":
            r = anon.put(path, json={})
        assert r.status_code == 401, (method, path, r.status_code)


# ── Menu gate ─────────────────────────────────────────────────────────────────


def test_qac_report_only_cannot_mutate_or_read_master():
    stack, g, p, r = _patched()
    with stack:
        qac = _full_client(_menus(**{k: ("view",) for k in M_RPT.values()}), _SINGLE)
        for name in M_RPT:
            assert qac.get(f"{R}/stationery-{name}?{RPT_QS}").status_code == 200
        for tx in M_TX:
            assert qac.get(f"{B}/{tx}").status_code == 403
            assert qac.post(f"{B}/{tx}", json={"items": []}).status_code == 403
            assert qac.put(f"{B}/{tx}/1", json={"items": []}).status_code == 403
        assert qac.post(f"{B}/units", json={"inv_unit_code": "X"}).status_code == 403
        assert qac.post(f"{B}/items", json={"inv_code": "X"}).status_code == 403
        assert qac.get(f"{B}/items").status_code == 403
        g.assert_not_called()
        p.assert_not_called()


def test_each_tx_type_checked_against_its_own_menu():
    stack, g, p, r = _patched()
    with stack:
        # hanya menu 'receipt' → usage ditolak
        c = _full_client(_menus(**{M_TX["receipts"]: ("view", "tambah", "edit")}), _SINGLE)
        assert c.get(f"{B}/receipts").status_code == 200
        assert c.get(f"{B}/usages").status_code == 403
        assert c.post(f"{B}/usages", json={"items": []}).status_code == 403
        assert c.get(f"{B}/stock-opnames/1").status_code == 403


def test_view_only_cannot_write_and_each_report_has_own_key():
    stack, g, p, r = _patched()
    with stack:
        c = _full_client(_menus(**{M_TX["usages"]: ("view",), M_RPT["usage"]: ("view",)}), _SINGLE)
        assert c.get(f"{B}/usages").status_code == 200
        assert c.post(f"{B}/usages", json={"items": []}).status_code == 403
        assert c.put(f"{B}/usages/1", json={"items": []}).status_code == 403
        assert c.get(f"{R}/stationery-usage?{RPT_QS}").status_code == 200
        assert c.get(f"{R}/stationery-recap?{RPT_QS}").status_code == 403
        assert c.get(f"{R}/stationery-return/export.xlsx?{RPT_QS}").status_code == 403


def test_unknown_tx_type_404():
    stack, g, p, r = _patched()
    with stack:
        c = _full_client(_full_menus(), _SINGLE)
        assert c.get(f"{B}/bogus").status_code == 404
        assert c.post(f"{B}/bogus", json={}).status_code == 404
        g.assert_not_called()
        p.assert_not_called()


def test_lookup_requires_login_only():
    stack, g, p, r = _patched()
    with stack:
        c = _full_client([], _SINGLE)
        assert c.get(f"{B}/units/lookup").status_code == 200
        assert c.get(f"{B}/items/lookup").status_code == 200
        assert g.await_args_list[-1].kwargs["params"] == {"branch": "001"}


# ── Branch lock ───────────────────────────────────────────────────────────────


def test_single_branch_denied_other_or_all_everywhere():
    stack, g, p, r = _patched()
    with stack:
        c = _full_client(_full_menus(), _SINGLE)
        for bad in ("002", "ALL"):
            assert c.get(f"{B}/items?branch={bad}").status_code == 403
            assert c.get(f"{B}/items/lookup?branch={bad}").status_code == 403
            assert c.get(f"{B}/receipts?branch={bad}").status_code == 403
            for name in M_RPT:
                resp = c.get(f"{R}/stationery-{name}?{RPT_QS}&branch={bad}")
                assert resp.status_code == 403, (name, bad)
                assert resp.json()["error"]["code"] == "BRANCH_DENIED"
                assert c.get(f"{R}/stationery-{name}/export.xlsx?{RPT_QS}&branch={bad}").status_code == 403
        assert c.post(f"{B}/receipts", json={"branch_code": "002", "items": []}).status_code == 403
        assert c.post(f"{B}/items", json={"branch_code": "002", "inv_code": "X"}).status_code == 403
        g.assert_not_called()
        p.assert_not_called()
        r.assert_not_called()


def test_single_branch_locked_to_primary_and_byid_scoped():
    stack, g, p, r = _patched()
    with stack:
        c = _full_client(_full_menus(), _SINGLE)
        assert c.get(f"{B}/receipts").status_code == 200
        assert g.await_args.kwargs["params"]["branch"] == "001"
        assert c.get(f"{R}/stationery-receipt?{RPT_QS}").status_code == 200
        assert r.await_args.kwargs["params"]["branch"] == "001"
        assert c.get(f"{B}/receipts/9").status_code == 200
        assert g.await_args.kwargs["params"] == {"scope_branch": "001"}
        assert c.put(f"{B}/receipts/9", json={"items": [{"inv_id": 1, "qty": 1}]}).status_code == 200
        assert p.await_args.kwargs["params"] == {"scope_branch": "001"}
        assert c.put(f"{B}/items/3", json={"inv_name": "X"}).status_code == 200
        assert p.await_args.kwargs["params"] == {"scope_branch": "001"}


def test_all_access_can_choose_branch_or_aggregate():
    stack, g, p, r = _patched()
    with stack:
        c = _full_client(_full_menus(), _ALL)
        assert c.get(f"{B}/items").status_code == 200
        assert "branch" not in g.await_args.kwargs["params"]
        assert c.get(f"{B}/items?branch=ALL").status_code == 200
        assert "branch" not in g.await_args.kwargs["params"]
        assert c.get(f"{B}/items?branch=002").status_code == 200
        assert g.await_args.kwargs["params"]["branch"] == "002"
        assert c.get(f"{R}/stationery-recap?{RPT_QS}&branch=003").status_code == 200
        assert r.await_args.kwargs["params"]["branch"] == "003"
        assert c.get(f"{B}/items/lookup").status_code == 200
        assert g.await_args.kwargs["params"]["branch"] == "001"
        assert c.get(f"{B}/items/lookup?branch=ALL").status_code == 200
        assert g.await_args.kwargs["params"]["branch"] == "001"


# ── Identitas dari session & whitelist body ───────────────────────────────────


def test_create_identity_and_branch_from_session_and_body_whitelisted():
    stack, g, p, r = _patched(post=_CREATED)
    with stack:
        c = _full_client(_full_menus(), _SINGLE)
        resp = c.post(f"{B}/receipts", json={
            "transaction_date": "2026-12-06",
            "po_number": "PO-1",
            "receive_by": "Budi",
            "description": "x",
            "inputuser": "EVIL",
            "inputer_id": "EVIL",
            "created_by": "EVIL",
            "transaction_id": 999,
            "transaction_no": "FORGED",
            "branch_code": "001",
            "items": [{"inv_id": 1, "qty": 2, "qty_before": 100, "inv_stock_id": 7}],
        })
        assert resp.status_code == 201
        sent = p.await_args.kwargs["json_body"]
        assert sent["inputuser"] == "U1"
        assert sent["branch_code"] == "001"
        for k in ("inputer_id", "created_by", "transaction_id", "transaction_no"):
            assert k not in sent
        assert sent["items"] == [{"inv_id": 1, "qty": 2}]
        assert sent["po_number"] == "PO-1" and sent["receive_by"] == "Budi"


def test_create_without_branch_in_body_still_forced():
    stack, g, p, r = _patched(post=_CREATED)
    with stack:
        c = _full_client(_full_menus(), _SINGLE)
        assert c.post(f"{B}/usages", json={"items": [{"inv_id": 1, "qty": 1}], "po_number": "P"}).status_code == 201
        sent = p.await_args.kwargs["json_body"]
        assert sent["branch_code"] == "001"
        assert "po_number" not in sent  # hanya untuk receipts


def test_update_identity_edituser_from_session():
    stack, g, p, r = _patched()
    with stack:
        c = _full_client(_full_menus(), _SINGLE)
        resp = c.put(f"{B}/returns/4", json={
            "edituser": "EVIL", "updated_by": "EVIL", "branch_code": "999",
            "items": [{"inv_id": 2, "qty": 1}],
        })
        assert resp.status_code == 200
        sent = p.await_args.kwargs["json_body"]
        assert sent["edituser"] == "U1"
        assert "updated_by" not in sent
        assert "branch_code" not in sent
        assert p.await_args.kwargs["method"] == "PUT"


def test_master_writes_use_session_identity():
    stack, g, p, r = _patched(post=_CREATED)
    with stack:
        c = _full_client(_full_menus(), _SINGLE)
        c.post(f"{B}/units", json={"inv_unit_code": "PCS", "inv_unit_name": "Pcs", "inputuser": "EVIL", "status": "N"})
        sent = p.await_args.kwargs["json_body"]
        assert sent == {"inv_unit_code": "PCS", "inv_unit_name": "Pcs", "inputuser": "U1"}

        c.post(f"{B}/items", json={"inv_code": "K1", "inv_name": "Kertas", "inv_unit_id": 1,
                                     "invtype": "A", "inputuser": "EVIL"})
        sent = p.await_args.kwargs["json_body"]
        assert sent["inputuser"] == "U1" and sent["branch_code"] == "001"
        assert "invtype" not in sent

        c.patch(f"{B}/units/3/status", json={"status": "N", "edituser": "EVIL"})
        assert p.await_args.kwargs["json_body"] == {"status": "N", "edituser": "U1"}
        assert p.await_args.kwargs["method"] == "PATCH"
        assert c.patch(f"{B}/units/3/status", json={"status": "X"}).status_code == 422


# ── Validasi input ────────────────────────────────────────────────────────────


@pytest.mark.parametrize("items", ["x", {"a": 1}, [1], [{"inv_id": 1, "qty": 1}] * 501])
def test_invalid_items_rejected_422(items):
    stack, g, p, r = _patched()
    with stack:
        c = _full_client(_full_menus(), _SINGLE)
        assert c.post(f"{B}/receipts", json={"items": items}).status_code == 422
        p.assert_not_called()


def test_report_param_validation():
    stack, g, p, r = _patched()
    with stack:
        c = _full_client(_full_menus(), _SINGLE)
        assert c.get(f"{R}/stationery-recap").status_code == 422
        assert c.get(f"{R}/stationery-recap?date_from=2026-12-31&date_to=2026-12-01").status_code == 422
        assert c.get(f"{R}/stationery-recap?date_from=bukan&date_to=2026-12-01").status_code == 422
        assert c.get(f"{R}/stationery-usage?{RPT_QS}&page_size=201").status_code == 422
        r.assert_not_called()


def test_report_forwards_params_and_export_streams():
    stack, g, p, r = _patched()
    with stack, patch(f"{MOD}.stream_report_export", new=AsyncMock(return_value=httpx.Response(200))) as ex:
        c = _full_client(_full_menus(), _SINGLE)
        c.get(f"{R}/stationery-usage?{RPT_QS}&inv_id=5&page=2&page_size=50")
        assert r.await_args.args[0] == "/api/generalaffair/report/stationery-usage"
        assert r.await_args.kwargs["params"] == {
            "date_from": "2026-12-01", "date_to": "2026-12-31", "branch": "001",
            "inv_id": 5, "page": 2, "page_size": 50,
        }
        c.get(f"{R}/stationery-recap?{RPT_QS}&search=kertas")
        assert r.await_args.kwargs["params"]["search"] == "kertas"
        assert "inv_id" not in r.await_args.kwargs["params"]
        c.get(f"{R}/stationery-disposal/export.xlsx?{RPT_QS}")
        assert ex.await_args.args[0] == "/api/generalaffair/report/stationery-disposal/export.xlsx"
        assert ex.await_args.kwargs["params"]["branch"] == "001"


def test_audit_metadata_only():
    stack, g, p, r = _patched(post=_CREATED)
    with stack:
        c = _full_client(_full_menus(), _SINGLE)
        audit = MagicMock()
        audit.log = AsyncMock()
        c.app.state.audit = audit
        c.post(f"{B}/receipts", json={"receive_by": "Budi", "description": "rahasia",
                                       "items": [{"inv_id": 1, "qty": 2}]})
        event, = audit.log.await_args.args
        assert event == "ga_stationery_tx_created"
        payload = audit.log.await_args.kwargs["payload"]
        assert payload == {"tx_type": "receipts", "transaction_id": 5, "branch_code": "001", "item_count": 1}


def test_downstream_non_json_gives_502():
    stack, g, p, r = _patched(get=httpx.Response(500, content=b"<html>boom</html>"))
    with stack:
        c = _full_client(_full_menus(), _SINGLE)
        resp = c.get(f"{B}/receipts")
        assert resp.status_code == 502
        assert "boom" not in resp.text


def test_branch_lookup_allows_report_only_role_and_denies_others():
    stack, g, p, r = _patched()
    with stack:
        qac = _full_client(_menus(**{k: ("view",) for k in M_RPT.values()}), _SINGLE)
        assert qac.get(f"{B}/branches/lookup").status_code == 200
        none = _full_client(_menus(), _SINGLE)
        assert none.get(f"{B}/branches/lookup").status_code == 403
