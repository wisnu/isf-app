"""BFF laporan rekap absensi (Grup 6): menu view, scope cabang single/all-access, export xlsx via stream_report_export."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
from fastapi import Response

from tests.test_security_hardening import _full_client

REPORT = "/api/hr/report/attendance-recap"
MENU = "hr.report.attendance-recap"
_OK = httpx.Response(200, json={"data": {"rows": [], "pagination": {"page": 1}}, "meta": {}})


def _client(menus, *, branch_access="single", primary="001"):
    session = {"user_id": "U1", "roles": ["GA"], "branch_access": branch_access}
    if primary is not None:
        session["primary_branch"] = primary
    return _full_client(menus, session)


_Q = "date_from=2026-12-01&date_to=2026-12-06"


def test_report_requires_view_menu_and_never_calls_downstream_without_it():
    with patch("app.modules.hr.attendance_report.get_report_api", new=AsyncMock(return_value=_OK)) as m:
        c = _client([])
        assert c.get(f"{REPORT}?{_Q}").status_code == 403
        assert c.get(f"{REPORT}/export.xlsx?{_Q}").status_code == 403
        m.assert_not_called()


def test_report_date_params_required_and_ordered():
    with patch("app.modules.hr.attendance_report.get_report_api", new=AsyncMock(return_value=_OK)) as m:
        c = _client([{"menu_key": MENU, "actions": ["view"]}])
        assert c.get(REPORT).status_code == 422
        assert c.get(f"{REPORT}?date_from=2026-12-06&date_to=2026-12-01").status_code == 422
        m.assert_not_called()


def test_single_branch_scope_locked_and_other_branch_denied():
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.attendance_report.get_report_api", new=mock):
        c = _client([{"menu_key": MENU, "actions": ["view"]}])
        r = c.get(f"{REPORT}?{_Q}&branch=009")
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "BRANCH_DENIED"
        mock.assert_not_called()

        r = c.get(f"{REPORT}?{_Q}&scope_branch=009&employee_id=E1&page_size=25")
        assert r.status_code == 200, r.text
        params = mock.await_args.kwargs["params"]
        assert params["scope_branch"] == "001"
        assert params["branch_code"] == "001"
        assert params["employee_id"] == "E1"


def test_all_access_may_filter_branch_and_sees_all_without_scope():
    mock = AsyncMock(return_value=_OK)
    with patch("app.modules.hr.attendance_report.get_report_api", new=mock):
        c = _client([{"menu_key": MENU, "actions": ["view"]}], branch_access="all", primary=None)
        assert c.get(f"{REPORT}?{_Q}&branch=002").status_code == 200
        params = mock.await_args.kwargs["params"]
        assert params["branch_code"] == "002"
        assert "scope_branch" not in params


def test_export_streams_through_helper_with_scope_and_no_pagination():
    mock = AsyncMock(return_value=Response(content=b"PK", media_type="application/octet-stream"))
    with patch("app.modules.hr.attendance_report.stream_report_export", new=mock):
        c = _client([{"menu_key": MENU, "actions": ["view"]}])
        r = c.get(f"{REPORT}/export.xlsx?{_Q}")
        assert r.status_code == 200
        args, kwargs = mock.await_args.args, mock.await_args.kwargs
        assert args[0] == f"{REPORT}/export.xlsx"
        assert kwargs["params"]["scope_branch"] == "001"
        assert "page" not in kwargs["params"]
        assert kwargs["default_disposition"].startswith('attachment; filename="rekap-absensi')


def _branch_page(rows, page=1, total_pages=1):
    return httpx.Response(200, json={"data": {"rows": rows, "pagination": {
        "page": page, "limit": 100, "total": len(rows), "total_pages": total_pages}}, "meta": {}})


def test_branch_lookup_requires_report_menu_and_returns_data_array():
    with patch("app.modules.hr.attendance_report.get_api_python", new=AsyncMock(return_value=_branch_page([]))) as m:
        assert _client([]).get("/api/hr/lookups/branches").status_code == 403
        m.assert_not_called()


def test_branch_lookup_single_branch_sees_only_primary():
    rows = [{"branch_code": "001", "branch_name": "Pusat"}, {"branch_code": "002", "branch_name": "Cabang 2"}]
    with patch("app.modules.hr.attendance_report.get_api_python", new=AsyncMock(return_value=_branch_page(rows))):
        c = _client([{"menu_key": MENU, "actions": ["view"]}])
        r = c.get("/api/hr/lookups/branches")
        assert r.status_code == 200, r.text
        assert r.json()["data"] == [{"branch_code": "001", "branch_name": "Pusat"}]


def test_branch_lookup_all_access_pages_through_all_branches():
    page1 = _branch_page([{"branch_code": "001", "branch_name": "Pusat"}], page=1, total_pages=2)
    page2 = _branch_page([{"branch_code": "002", "branch_name": "Cabang 2"}], page=2, total_pages=2)
    mock = AsyncMock(side_effect=[page1, page2])
    with patch("app.modules.hr.attendance_report.get_api_python", new=mock):
        c = _client([{"menu_key": MENU, "actions": ["view"]}], branch_access="all", primary=None)
        r = c.get("/api/hr/lookups/branches")
        assert [x["branch_code"] for x in r.json()["data"]] == ["001", "002"]
        assert mock.await_count == 2
