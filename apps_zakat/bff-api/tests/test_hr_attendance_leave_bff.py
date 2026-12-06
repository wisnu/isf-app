"""BFF gate & kontrak Kehadiran + Cuti Kerja (Grup 6): menu per aksi, identitas/scope dari session,
whitelist body, tier PII, maker-checker passthrough, audit tanpa PII. Tanpa api-python (proxy di-mock)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from tests.test_security_hardening import _full_client

ATT = "/api/hr/attendance"
LV = "/api/hr/leave"
CLOCK = "hr.attendance.clock"
LIST = "hr.attendance.list"
MANUAL = "hr.attendance.manual"
IMPORT = "hr.attendance.import"
QUOTA = "hr.leave.quota"
REQUEST = "hr.leave.request"
REVIEW = "hr.leave.review"
ACTIVATION = "hr.leave.activation"
HISTORY = "hr.leave.history"

_OK = httpx.Response(200, json={"data": {"attendance_id": 5, "offwork_id": 7}, "meta": {}})
_CREATED = httpx.Response(201, json={"data": {"attendance_id": 5, "offwork_id": 7}, "meta": {}})
_LIST_OK = httpx.Response(200, json={"data": [], "pagination": {"page": 1, "page_size": 25, "total": 0}, "meta": {}})


def _m(menu_key: str, *actions: str) -> dict:
    return {"menu_key": menu_key, "actions": list(actions)}


def _client(menus: list[dict], *, roles=("STAFF",), branch_access="single", primary="001"):
    session = {"user_id": "U1", "roles": list(roles), "branch_access": branch_access}
    if primary is not None:
        session["primary_branch"] = primary
    return _full_client(menus, session)


class _FakeAudit:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str | None, dict]] = []

    async def log(self, event, user_id=None, payload=None):
        self.calls.append((event, user_id, payload or {}))


def _sent(mock: AsyncMock) -> dict:
    return mock.await_args.kwargs


# ── Menu gate per aksi (Kehadiran) ───────────────────────────────────────────


@pytest.mark.parametrize(
    "method,path,menus,body",
    [
        ("GET", f"{ATT}", [], None),                                            # tanpa menu list
        ("GET", f"{ATT}/7", [_m(LIST, "view")], None),                          # detail butuh 'detail'
        ("GET", f"{ATT}/today", [], None),                                      # clock view
        ("POST", f"{ATT}/clock", [_m(CLOCK, "view")], {"clock_type": "IN"}),    # clock butuh 'tambah'
        ("POST", f"{ATT}/manual", [_m(MANUAL, "view")], {"employee_id": "E1"}), # manual butuh 'tambah'
        ("PUT", f"{ATT}/7", [_m(MANUAL, "tambah")], {"attendance_status": "H"}),  # update butuh 'edit'
        ("POST", f"{ATT}/import/commit", [_m(IMPORT, "view")], {"preview_token": "x"}),  # commit = tambah
        ("GET", f"{ATT}/lookups/symbols", [], None),
    ],
)
def test_attendance_menu_gate_denies_without_action(method, path, menus, body):
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.attendance.get_api_python", new=mock), \
         patch("app.modules.hr.attendance.post_api_python", new=mock):
        c = _client(menus)
        r = c.request(method, path, json=body) if body is not None else c.request(method, path)
    assert r.status_code == 403, r.text
    assert r.json()["error"]["code"] == "MENU_DENIED"
    mock.assert_not_called()


def test_attendance_import_preview_needs_view_and_hr_admin():
    """Preview = action view; STAFF yang punya menu import tetapi bukan HRD → 403 FORBIDDEN (sebelum baca file)."""
    with patch("app.modules.hr.attendance.post_multipart_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _client([_m(IMPORT, "view")])  # tanpa menu manual → bukan HRD
        r = c.post(f"{ATT}/import/preview", files={"file": ("a.xlsx", b"PK\x03\x04x", "application/octet-stream")})
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "FORBIDDEN"
        m.assert_not_called()


# ── Identitas, scope, dan is_hr_admin dari session ───────────────────────────


def test_staff_is_never_hr_admin_and_scope_comes_from_session():
    mock = AsyncMock(return_value=_LIST_OK)
    with patch("app.modules.hr.attendance.get_api_python", new=mock):
        c = _client([_m(LIST, "view")], roles=("STAFF",))
        r = c.get(f"{ATT}?date_from=2026-12-01&date_to=2026-12-06&scope_branch=009&is_hr_admin=true"
                  "&viewer_user_id=EVIL")
        assert r.status_code == 200, r.text
        params = _sent(mock)["params"]
        assert params["is_hr_admin"] is False
        assert params["viewer_user_id"] == "U1"
        assert params["scope_branch"] == "001"


def test_hr_admin_flag_only_when_manual_menu_held():
    mock = AsyncMock(return_value=_LIST_OK)
    with patch("app.modules.hr.attendance.get_api_python", new=mock):
        c = _client([_m(LIST, "view"), _m(MANUAL, "view")], roles=("ADM",))
        assert c.get(f"{ATT}?date_from=2026-12-01&date_to=2026-12-06").status_code == 200
        assert _sent(mock)["params"]["is_hr_admin"] is True


def test_list_rejects_inverted_date_range():
    mock = AsyncMock(return_value=_LIST_OK)
    with patch("app.modules.hr.attendance.get_api_python", new=mock):
        c = _client([_m(LIST, "view")])
        assert c.get(f"{ATT}?date_from=2026-12-06&date_to=2026-12-01").status_code == 422
        mock.assert_not_called()


def test_clock_body_is_whitelisted_and_identity_locked():
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.attendance.post_api_python", new=mock):
        c = _client([_m(CLOCK, "view", "tambah")])
        # STAFF tidak boleh mengirim tanggal/status → 422 di BFF, api-python tidak dipanggil
        r = c.post(f"{ATT}/clock", json={"clock_type": "IN", "attendance_status": "H"})
        assert r.status_code == 422
        mock.assert_not_called()

        r = c.post(f"{ATT}/clock", json={"clock_type": "OUT", "notes": "pulang", "viewer_user_id": "EVIL"})
        assert r.status_code == 200, r.text
        sent = _sent(mock)
        assert sent["json_body"] == {"clock_type": "OUT", "notes": "pulang"}
        assert sent["params"]["viewer_user_id"] == "U1"


def test_manual_create_strips_identity_and_audits_without_pii():
    mock = AsyncMock(return_value=_CREATED)
    with patch("app.modules.hr.attendance.post_api_python", new=mock):
        c = _client([_m(MANUAL, "view", "tambah")], roles=("ADM",))
        audit = _FakeAudit()
        c.app.state.audit = audit
        r = c.post(f"{ATT}/manual", json={
            "employee_id": "E1", "attendance_date": "2026-12-05", "attendance_status": "S",
            "notes": "sakit rahasia", "updated_by": "EVIL", "scope_branch": "009",
        })
        assert r.status_code == 201, r.text
        sent = _sent(mock)
        assert "updated_by" not in sent["json_body"] and "scope_branch" not in sent["json_body"]
        assert sent["params"]["scope_branch"] == "001"
        assert sent["params"]["is_hr_admin"] is True
        assert len(audit.calls) == 1
        event, user_id, payload = audit.calls[0]
        assert event == "attendance_manual_created" and user_id == "U1"
        assert payload["employee_id"] == "E1" and payload["attendance_id"] == 5
        assert "notes" not in payload and "sakit" not in str(payload)


def test_manual_branch_denied_for_session_without_primary_branch():
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.attendance.post_api_python", new=mock):
        c = _client([_m(MANUAL, "tambah")], roles=("ADM",), primary=None)
        r = c.post(f"{ATT}/manual", json={"employee_id": "E1", "attendance_date": "2026-12-05",
                                           "attendance_status": "H"})
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "BRANCH_DENIED"
        mock.assert_not_called()


def test_update_rejects_immutable_fields():
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.attendance.post_api_python", new=mock):
        c = _client([_m(MANUAL, "edit")], roles=("ADM",))
        r = c.put(f"{ATT}/7", json={"attendance_status": "H", "employee_id": "E9", "attendance_date": "2026-01-01"})
        assert r.status_code == 422
        mock.assert_not_called()
        r = c.put(f"{ATT}/7", json={"attendance_status": "H", "arrive_time": "07:30"})
        assert r.status_code == 200
        assert _sent(mock)["method"] == "PUT"
        assert _sent(mock)["json_body"] == {"attendance_status": "H", "arrive_time": "07:30"}


def test_static_routes_are_not_shadowed_by_attendance_id():
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.attendance.get_api_python", new=mock):
        c = _client([_m(CLOCK, "view")])
        assert c.get(f"{ATT}/today").status_code == 200
        assert mock.await_args.args[0] == f"{ATT}/today"


def test_by_id_path_must_be_int():
    with patch("app.modules.hr.attendance.get_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _client([_m(LIST, "detail")])
        assert c.get(f"{ATT}/abc").status_code == 422
        m.assert_not_called()


# ── Upload import (preview → commit) ─────────────────────────────────────────

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def test_import_preview_rejects_extension_signature_and_size():
    menus = [_m(IMPORT, "view"), _m(MANUAL, "view")]
    with patch("app.modules.hr.attendance.post_multipart_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _client(menus, roles=("ADM",))
        r = c.post(f"{ATT}/import/preview", files={"file": ("a.csv", b"a,b\n1,2", "text/csv")})
        assert r.status_code == 415 and r.json()["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"

        r = c.post(f"{ATT}/import/preview", files={"file": ("a.xlsx", b"bukan-zip-sama-sekali", _XLSX)})
        assert r.status_code == 415

        big = b"PK\x03\x04" + b"0" * (2 * 1024 * 1024 + 16)
        r = c.post(f"{ATT}/import/preview", files={"file": ("a.xlsx", big, _XLSX)})
        assert r.status_code == 413 and r.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"

        r = c.post(f"{ATT}/import/preview", files={"file": ("a.xlsx", b"", _XLSX)})
        assert r.status_code == 422
        m.assert_not_called()


def test_import_preview_sends_sanitized_filename_and_session_scope():
    body = {"data": {"preview_token": "00000000-0000-4000-8000-000000000000", "summary": {}}, "meta": {}}
    with patch("app.modules.hr.attendance.post_multipart_api_python",
               new=AsyncMock(return_value=httpx.Response(200, json=body))) as m:
        c = _client([_m(IMPORT, "view"), _m(MANUAL, "view")], roles=("ADM",))
        r = c.post(f"{ATT}/import/preview",
                   files={"file": ("../../rahasia.xlsx", b"PK\x03\x04isi", _XLSX)})
        assert r.status_code == 200, r.text
        kw = m.await_args.kwargs
        assert kw["filename"] == "import.xlsx"
        assert kw["params"]["is_hr_admin"] is True and kw["params"]["viewer_user_id"] == "U1"
        assert kw["params"]["scope_branch"] == "001"


def test_import_commit_whitelist_and_counts_only_audit():
    commit = httpx.Response(200, json={"data": {"succeeded_count": 3, "failed_count": 1,
                                                 "succeeded": [{"name": "PII"}]}, "meta": {}})
    with patch("app.modules.hr.attendance.post_api_python", new=AsyncMock(return_value=commit)) as m:
        c = _client([_m(IMPORT, "tambah")], roles=("ADM",))
        audit = _FakeAudit()
        c.app.state.audit = audit
        r = c.post(f"{ATT}/import/commit", json={"preview_token": "00000000-0000-4000-8000-000000000000",
                                                 "employee_id": "X"})
        assert r.status_code == 422
        assert m.await_count == 0
        r = c.post(f"{ATT}/import/commit", json={"preview_token": "00000000-0000-4000-8000-000000000000"})
        assert r.status_code == 200
        assert _sent(m)["json_body"] == {"preview_token": "00000000-0000-4000-8000-000000000000"}
        event, _uid, payload = audit.calls[0]
        assert event == "attendance_import_committed"
        assert payload == {"menu_key": IMPORT, "succeeded_count": 3, "failed_count": 1}


def test_lookups_employees_accepts_any_of_three_menus():
    mock = AsyncMock(return_value=_LIST_OK)
    with patch("app.modules.hr.attendance.get_api_python", new=mock):
        assert _client([_m(REQUEST, "view")]).get(f"{ATT}/lookups/employees").status_code == 200
        assert _client([]).get(f"{ATT}/lookups/employees").status_code == 403


# ── Cuti kerja ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "method,path,menus,body",
    [
        ("GET", f"{LV}/quotas", [], None),
        ("POST", f"{LV}/quotas", [_m(QUOTA, "view")], {"employee_id": "E1", "current_year": "2026", "current_year_plafond": 12}),
        ("PUT", f"{LV}/quotas/E1", [_m(QUOTA, "view", "tambah")], {"previous_year_plafond": 1, "current_year_plafond": 12}),
        ("POST", f"{LV}/quotas/sync-missing", [_m(QUOTA, "view", "edit")], None),
        ("POST", f"{LV}/quotas/reset-previous", [_m(QUOTA, "tambah")], None),
        ("POST", f"{LV}/quotas/year-rollover", [_m(QUOTA, "tambah")], {"year": "2026"}),
        ("POST", f"{LV}/requests", [_m(REQUEST, "view")], {"application_date": "2026-12-06"}),
        ("GET", f"{LV}/requests", [], None),
        ("GET", f"{LV}/requests/7", [_m(REQUEST, "tambah")], None),
        ("POST", f"{LV}/requests/7/review", [_m(REVIEW, "view", "detail")], {"decision": "S"}),
        ("POST", f"{LV}/requests/7/activate", [_m(REVIEW, "edit")], {}),
        ("GET", f"{LV}/quotas/my", [], None),
    ],
)
def test_leave_menu_gate_denies_without_action(method, path, menus, body):
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.leave.get_api_python", new=mock), \
         patch("app.modules.hr.leave.post_api_python", new=mock):
        c = _client(menus)
        r = c.request(method, path, json=body) if body is not None else c.request(method, path)
    assert r.status_code == 403, r.text
    assert r.json()["error"]["code"] == "MENU_DENIED"
    mock.assert_not_called()


def test_leave_pii_tier_and_scope_from_session_roles():
    mock = AsyncMock(return_value=_LIST_OK)
    with patch("app.modules.hr.leave.get_api_python", new=mock):
        c = _client([_m(QUOTA, "view")], roles=("STAFF",))
        assert c.get(f"{LV}/quotas?year=2026&pii_tier=full&scope_branch=009").status_code == 200
        assert _sent(mock)["params"]["pii_tier"] == "self"
        assert _sent(mock)["params"]["scope_branch"] == "001"

        c = _client([_m(QUOTA, "view")], roles=("ADM",))
        c.get(f"{LV}/quotas")
        assert _sent(mock)["params"]["pii_tier"] == "full"

        c = _client([_m(QUOTA, "view")], roles=("MGR",))
        c.get(f"{LV}/quotas")
        assert _sent(mock)["params"]["pii_tier"] == "supervisor"


def test_leave_review_overrides_actor_and_rejects_unknown_fields():
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.leave.post_api_python", new=mock):
        c = _client([_m(REVIEW, "edit")], roles=("MGR",))
        r = c.post(f"{LV}/requests/7/review", json={"decision": "S", "days": 99})
        assert r.status_code == 422
        mock.assert_not_called()

        r = c.post(f"{LV}/requests/7/review", json={"decision": "S", "actor_user_id": "EVIL"})
        assert r.status_code == 200, r.text
        assert _sent(mock)["json_body"] == {"decision": "S", "actor_user_id": "U1"}
        assert _sent(mock)["params"]["pii_tier"] == "supervisor"


def test_leave_request_forces_employee_for_non_hr_and_hides_address_in_audit():
    mock = AsyncMock(return_value=_CREATED)
    with patch("app.modules.hr.leave.post_api_python", new=mock):
        c = _client([_m(REQUEST, "tambah")], roles=("STAFF",))
        audit = _FakeAudit()
        c.app.state.audit = audit
        body = {
            "employee_id": "OTHER", "application_date": "2026-12-06", "leave_type": "R",
            "offwork_address": "Jl. Rahasia No. 1", "regular": {
                "offwork_begin": "2026-12-10", "offwork_end": "2026-12-11", "offwork_year": "2026"},
        }
        assert c.post(f"{LV}/requests", json=body).status_code == 201
        sent = _sent(mock)["json_body"]
        assert "employee_id" not in sent and sent["actor_user_id"] == "U1"
        _event, _uid, payload = audit.calls[0]
        assert payload.get("offwork_id") == 7 and payload.get("leave_type") == "R"
        assert "Rahasia" not in str(payload)

        mock.reset_mock()
        hr = _client([_m(REQUEST, "tambah"), _m(QUOTA, "view")], roles=("ADM",))
        assert hr.post(f"{LV}/requests", json=body).status_code == 201
        assert _sent(mock)["json_body"]["employee_id"] == "OTHER"


def test_leave_request_strict_body():
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.leave.post_api_python", new=mock):
        c = _client([_m(REQUEST, "tambah")])
        r = c.post(f"{LV}/requests", json={"application_date": "2026-12-06", "leave_type": "R",
                                           "unexpected": 1})
        assert r.status_code == 422
        mock.assert_not_called()


def test_leave_requests_list_any_of_stage_menus():
    mock = AsyncMock(return_value=_LIST_OK)
    with patch("app.modules.hr.leave.get_api_python", new=mock):
        assert _client([_m(HISTORY, "view")]).get(f"{LV}/requests?stage=history").status_code == 200
        assert _sent(mock)["params"]["stage"] == "history"
        assert _client([]).get(f"{LV}/requests").status_code == 403


def test_leave_request_detail_allowed_for_requester_and_reviewers():
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.leave.get_api_python", new=mock):
        assert _client([_m(REQUEST, "view")]).get(f"{LV}/requests/7").status_code == 200
        assert _client([_m(ACTIVATION, "detail")]).get(f"{LV}/requests/7").status_code == 200
        assert _client([_m(ACTIVATION, "view")]).get(f"{LV}/requests/7").status_code == 403


def test_leave_activate_passes_actor_and_audits_ids_only():
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.leave.post_api_python", new=mock):
        c = _client([_m(ACTIVATION, "edit")], roles=("GA",))
        audit = _FakeAudit()
        c.app.state.audit = audit
        r = c.post(f"{LV}/requests/7/activate", json={"allowance_taken_date": "2026-12-10", "actor_user_id": "X"})
        assert r.status_code == 200, r.text
        assert _sent(mock)["json_body"] == {"allowance_taken_date": "2026-12-10", "actor_user_id": "U1"}
        event, uid, payload = audit.calls[0]
        assert event == "leave_request_activated" and uid == "U1"
        assert payload == {"menu_key": ACTIVATION, "offwork_id": 7}


def test_leave_quota_path_is_validated():
    with patch("app.modules.hr.leave.post_api_python", new=AsyncMock(return_value=_OK)) as m:
        c = _client([_m(QUOTA, "edit")], roles=("ADM",))
        r = c.put(f"{LV}/quotas/E%20X", json={"previous_year_plafond": 1, "current_year_plafond": 12})
        assert r.status_code == 422
        m.assert_not_called()


def test_year_rollover_body_whitelisted():
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.leave.post_api_python", new=mock):
        c = _client([_m(QUOTA, "edit")], roles=("ADM",))
        assert c.post(f"{LV}/quotas/year-rollover", json={"year": "2026", "scope_branch": "009"}).status_code == 200
        assert _sent(mock)["json_body"] == {"year": "2026", "actor_user_id": "U1"}
        assert _sent(mock)["params"]["scope_branch"] == "001"
        assert c.post(f"{LV}/quotas/year-rollover", json={"year": "2026", "x": 1}).status_code == 422


@pytest.mark.parametrize(
    "method,path,menu,body",
    [
        ("POST", f"{LV}/quotas", QUOTA, {"employee_id": "E1", "current_year": "2026", "current_year_plafond": 12}),
        ("PUT", f"{LV}/quotas/E1", QUOTA, {"previous_year_plafond": 1, "current_year_plafond": 12}),
        ("POST", f"{LV}/quotas/sync-missing", QUOTA, None),
        ("POST", f"{LV}/quotas/reset-previous", QUOTA, None),
        ("POST", f"{LV}/quotas/year-rollover", QUOTA, {"year": "2026"}),
        ("POST", f"{LV}/requests", REQUEST, {"application_date": "2026-12-06", "leave_type": "R",
                                             "offwork_address": "x", "regular": {
                                                 "offwork_begin": "2026-12-10", "offwork_end": "2026-12-11",
                                                 "offwork_year": "2026"}}),
        ("POST", f"{LV}/requests/7/review", REVIEW, {"decision": "S"}),
        ("POST", f"{LV}/requests/7/activate", ACTIVATION, None),
    ],
)
def test_every_leave_write_injects_actor_from_session(method, path, menu, body):
    """Schema api-python mewajibkan actor_user_id; UI tidak mengirimnya → BFF selalu menyuntik dari session."""
    mock = AsyncMock(return_value=_CREATED)
    with patch("app.modules.hr.leave.post_api_python", new=mock):
        c = _client([_m(menu, "view", "tambah", "edit")], roles=("ADM",))
        r = c.request(method, path, json=body if body is not None else {})
        assert r.status_code in (200, 201), r.text
        sent = _sent(mock)["json_body"]
        assert sent["actor_user_id"] == "U1"


def test_leave_offwork_id_path_bounded_to_int32():
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.leave.get_api_python", new=mock), \
            patch("app.modules.hr.leave.post_api_python", new=mock):
        c = _client([_m(REQUEST, "view"), _m(REVIEW, "edit")], roles=("ADM",))
        assert c.get(f"{LV}/requests/2147483648").status_code == 422
        assert c.post(f"{LV}/requests/2147483648/review", json={"decision": "T"}).status_code == 422
        assert c.get(f"{LV}/requests/0").status_code == 422
        mock.assert_not_called()
