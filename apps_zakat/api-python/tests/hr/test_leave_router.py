"""Router cuti kerja: kontrak HTTP (ok/err), identitas wajib (require_actor), tier 403, route statis, IDOR 404."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.modules.hr.errors import HrError, error_response
from app.modules.hr.leave import service as svc
from app.modules.hr.leave.router import router
from app.shared.actor import MissingIdentityError
from app.shared.response import err
from tests.hr._leave_fakes import LeaveStore, install

YEAR = str(date.today().year)


@pytest.fixture
def client(monkeypatch):
    st = LeaveStore()
    st.add_employee("E_STAFF", branch="001", supervisor="E_MGR", login="STAFFU")
    st.add_employee("E_MGR", branch="001", login="MGRU")
    st.add_employee("E_OTHER", branch="001", supervisor="E_MGR2")
    st.add_employee("E_BRANCH2", branch="002")
    st.add_employee("E_SPV", branch="001", login="SPVGA1")
    st.add_quota("E_STAFF", year=YEAR, prev=3, cur=10)
    st.add_request(950, emp="E_STAFF", requested_by="STAFFU", sub={"offwork_year": YEAR, "is_allowance_taken": "F",
                                                                   "note": None})
    st.add_request(951, emp="E_BRANCH2", requested_by="X")
    install(monkeypatch, st, service_mod=svc)
    app = FastAPI()
    app.include_router(router, prefix="/api")

    @app.exception_handler(HrError)
    async def _hr(request, exc):  # sama dengan app/main.py
        return error_response(exc)

    @app.exception_handler(MissingIdentityError)
    async def _ident(request, exc):
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", str(exc)))

    c = TestClient(app, raise_server_exceptions=False)
    c.store = st  # type: ignore[attr-defined]
    return c


def _leave_body(actor="STAFFU"):
    return {"actor_user_id": actor, "application_date": "2026-12-01", "offwork_address": "Jl. X", "leave_type": "R",
            "regular": {"offwork_begin": "2026-12-14", "offwork_end": "2026-12-18", "offwork_year": YEAR}}


def test_list_requests_envelope_is_ok_rows_pagination(client):
    r = client.get("/api/hr/leave/requests", params={"stage": "pending_review", "pii_tier": "full",
                                                     "viewer_user_id": "MGRU"})
    assert r.status_code == 200
    data = r.json()["data"]
    assert set(data) == {"rows", "pagination"}
    assert data["pagination"]["page_size"] == 25 and data["pagination"]["total"] == 2


def test_staff_list_mine_filters_to_own_and_hides_address(client):
    r = client.get("/api/hr/leave/requests", params={"stage": "mine", "pii_tier": "self",
                                                     "viewer_user_id": "STAFFU"})
    rows = r.json()["data"]["rows"]
    assert [x["offwork_id"] for x in rows] == [950]
    assert "offwork_address" not in rows[0]  # alamat tidak ada di list


def test_detail_returns_address_and_subtype_for_owner(client):
    r = client.get("/api/hr/leave/requests/950", params={"pii_tier": "self", "viewer_user_id": "STAFFU"})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["offwork_address"] == "Jl. Contoh 1" and data["subtype"]["offwork_year"] == YEAR
    assert data["balance"]["total"] == 13


def test_detail_idor_other_branch_is_404(client):
    r = client.get("/api/hr/leave/requests/951", params={"pii_tier": "full", "viewer_user_id": "SPVGA1",
                                                         "scope_branch": "001"})
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"


def test_self_tier_cannot_open_quota_list(client):
    r = client.get("/api/hr/leave/quotas", params={"pii_tier": "self"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN"


def test_create_request_without_actor_is_400(client):
    r = client.post("/api/hr/leave/requests", json=_leave_body(actor="   "), params={"pii_tier": "self"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_create_request_forces_employee_for_staff_and_returns_201(client):
    body = _leave_body()
    body["employee_id"] = "E_OTHER"  # diabaikan untuk ESS
    body["regular"].update(offwork_begin="2026-12-21", offwork_end="2026-12-22")  # hindari tumpang tindih seed 950
    r = client.post("/api/hr/leave/requests", json=body, params={"pii_tier": "self", "viewer_user_id": "STAFFU"})
    assert r.status_code == 201
    new_id = r.json()["data"]["offwork_id"]
    assert client.store.offwork[new_id]["employee_id"] == "E_STAFF"


def test_create_request_rejects_unknown_fields(client):
    body = _leave_body()
    body["plafond_override"] = 99
    r = client.post("/api/hr/leave/requests", json=body, params={"pii_tier": "self"})
    assert r.status_code == 422


def test_review_rejects_day_override_field(client):
    r = client.post("/api/hr/leave/requests/950/review",
                    json={"actor_user_id": "MGRU", "decision": "S", "interval_day": 1},
                    params={"pii_tier": "supervisor"})
    assert r.status_code == 422


def test_review_then_reject_returns_T_and_keeps_row(client):
    r = client.post("/api/hr/leave/requests/950/review",
                    json={"actor_user_id": "MGRU", "decision": "T", "rejection_reason": "Tidak sesuai"},
                    params={"pii_tier": "supervisor", "viewer_user_id": "MGRU"})
    assert r.status_code == 200
    assert r.json()["data"]["application_status"] == "T"
    assert 950 in client.store.offwork


def test_review_by_self_tier_is_403_and_activation_by_supervisor_is_403(client):
    r = client.post("/api/hr/leave/requests/950/review", json={"actor_user_id": "MGRU", "decision": "S"},
                    params={"pii_tier": "self"})
    assert r.status_code == 403
    r = client.post("/api/hr/leave/requests/950/activate", json={"actor_user_id": "SPVGA1"},
                    params={"pii_tier": "supervisor"})
    assert r.status_code == 403


def test_activate_before_review_is_409(client):
    r = client.post("/api/hr/leave/requests/950/activate", json={"actor_user_id": "SPVGA1"},
                    params={"pii_tier": "full"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_ACTIVATABLE"


def test_review_then_activate_full_flow_over_http(client):
    st = client.store
    r = client.post("/api/hr/leave/requests/950/review", json={"actor_user_id": "SPVGA1", "decision": "S"},
                    params={"pii_tier": "full"})
    assert r.status_code == 200
    r = client.post("/api/hr/leave/requests/950/activate", json={"actor_user_id": "GAHR"},
                    params={"pii_tier": "full"})
    assert r.status_code == 200
    assert r.json()["data"]["attendance_days_created"] == 5
    assert st.quotas["E_STAFF"]["cur"] == 5
    r = client.post("/api/hr/leave/requests/950/activate", json={"actor_user_id": "GAHR"},
                    params={"pii_tier": "full"})
    assert r.status_code == 409


def test_year_rollover_requires_actor_and_hr(client):
    r = client.post("/api/hr/leave/quotas/year-rollover", json={"actor_user_id": "GAHR", "year": YEAR},
                    params={"pii_tier": "full"})
    assert r.status_code == 200 and r.json()["data"]["already_done"] is False
    r = client.post("/api/hr/leave/quotas/year-rollover", json={"actor_user_id": "GAHR", "year": YEAR},
                    params={"pii_tier": "full"})
    assert r.json()["data"]["already_done"] is True
    r = client.post("/api/hr/leave/quotas/year-rollover", json={"actor_user_id": " ", "year": YEAR},
                    params={"pii_tier": "full"})
    assert r.status_code == 400


def test_static_my_route_not_captured_by_param_route(client):
    r = client.get("/api/hr/leave/quotas/my", params={"viewer_user_id": "STAFFU"})
    assert r.status_code == 200
    assert r.json()["data"]["balance"] == 13


def test_my_quota_without_mapping_is_404(client):
    r = client.get("/api/hr/leave/quotas/my", params={"viewer_user_id": "NOBODY"})
    assert r.status_code == 404


def test_invalid_leave_type_query_is_422(client):
    r = client.get("/api/hr/leave/requests", params={"stage": "mine", "leave_type": "X"})
    assert r.status_code == 422


def test_year_rollover_out_of_range_year_is_422(client):
    r = client.post("/api/hr/leave/quotas/year-rollover", json={"actor_user_id": "GAHR", "year": "1999"},
                    params={"pii_tier": "full"})
    assert r.status_code == 422


def test_offwork_id_path_bounded_to_int32(client):
    r = client.get("/api/hr/leave/requests/2147483648", params={"pii_tier": "full"})
    assert r.status_code == 422
