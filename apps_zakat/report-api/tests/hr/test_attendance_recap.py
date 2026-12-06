"""Tests laporan rekap absensi (report-api): agregasi, scope cabang, validasi tanggal, paginasi, xlsx safe_cell."""

from __future__ import annotations

import io
from unittest.mock import AsyncMock, patch

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.hr.attendance_recap import export as export_mod
from app.modules.hr.attendance_recap import service as svc

client = TestClient(app)
URL = "/api/hr/report/attendance-recap"
EXPORT_URL = "/api/hr/report/attendance-recap/export.xlsx"
Q = "date_from=2026-11-01&date_to=2026-11-30"

ROW = {
    "employee_id": "E001", "full_name": "=CMD()", "work_unit_id": "WU1", "work_unit_name": "-Unit",
    "position_name": "+Staff", "branch_code": "001", "present_count": 20, "leave_count": 1,
    "permit_count": 2, "sick_count": 1, "ineffective_count": 0, "absent_count": 3,
    "total_overtime_hours": 4.5, "total_days": 27,
}


def _patches(rows=None, total=1, ping=True):
    return (
        patch.object(svc, "ping_dwh", AsyncMock(return_value=ping)),
        patch.object(svc, "fetch_one_dwh", AsyncMock(return_value={"total": total})),
        patch.object(svc, "fetch_all_dwh", AsyncMock(return_value=rows if rows is not None else [ROW])),
    )


# ---------- agregasi ----------

def test_aggregate_counts_each_status_once_and_tanpa_keterangan_fixed():
    sql = svc._AGG_COLS
    for status, alias in (("H", "present_count"), ("C", "leave_count"), ("I", "permit_count"),
                          ("S", "sick_count"), ("T", "ineffective_count"), ("A", "absent_count")):
        assert f"attendance_status = '{status}' THEN 1 ELSE 0 END) AS {alias}" in sql
    # bug legacy: Tanpa_Keterangan ditimpa total baris -> alias ganda. Tidak boleh ada alias dobel.
    aliases = [part.split(" AS ")[-1].strip() for part in sql.split(",") if " AS " in part]
    assert len(aliases) == len(set(aliases))


def test_aggregate_group_by_employee_and_no_rupiah_column():
    assert "GROUP BY employee_id" in svc._GROUP_ORDER
    lowered = svc._AGG_COLS.lower()
    for forbidden in ("salary", "gaji", "rupiah", "allowance", "upah", "makan", "nominal"):
        assert forbidden not in lowered


def test_list_returns_rows_and_pagination():
    p1, p2, p3 = _patches(total=51)
    with p1, p2, p3:
        r = client.get(f"{URL}?{Q}&page=2&page_size=25")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["rows"][0]["employee_id"] == "E001"
    assert data["pagination"] == {"page": 2, "page_size": 25, "total": 51, "total_pages": 3}


def test_list_empty_total_gives_zero_pages():
    p1, p2, p3 = _patches(rows=[], total=0)
    with p1, p2, p3:
        r = client.get(f"{URL}?{Q}")
    assert r.status_code == 200
    assert r.json()["data"]["pagination"]["total_pages"] == 0


def test_list_db_unavailable_returns_503():
    p1, p2, p3 = _patches(ping=False)
    with p1, p2, p3:
        r = client.get(f"{URL}?{Q}")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "DB_UNAVAILABLE"


# ---------- scope cabang ----------

def test_scope_branch_is_parameterised_and_applied():
    p1, p2, p3 = _patches()
    with p1, p2, p3 as all_m:
        r = client.get(f"{URL}?{Q}&scope_branch=001")
    assert r.status_code == 200
    sql = all_m.await_args.args[0]
    assert "branch_code = $3" in sql
    assert all_m.await_args.args[3] == "001"


def test_scope_and_requested_branch_are_both_anded_fail_closed():
    p1, p2, p3 = _patches()
    with p1, p2, p3 as all_m:
        client.get(f"{URL}?{Q}&scope_branch=001&branch_code=002")
    sql = all_m.await_args.args[0]
    assert "branch_code = $3" in sql and "branch_code = $4" in sql
    assert all_m.await_args.args[3:5] == ("001", "002")


def test_no_scope_no_branch_means_no_branch_condition():
    p1, p2, p3 = _patches()
    with p1, p2, p3 as all_m:
        client.get(f"{URL}?{Q}")
    assert "branch_code = $" not in all_m.await_args.args[0]


# ---------- validasi tanggal ----------

@pytest.mark.parametrize("qs", [
    "", "date_from=2026-11-01", "date_to=2026-11-01",
    "date_from=2026-11-30&date_to=2026-11-01",
    "date_from=2026-13-01&date_to=2026-13-31",
    "date_from=01-11-2026&date_to=30-11-2026",
    "date_from=2026-01-01&date_to=2027-06-01",
])
def test_invalid_or_missing_dates_rejected(qs):
    p1, p2, p3 = _patches()
    with p1, p2, p3:
        r = client.get(f"{URL}?{qs}")
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_single_day_range_is_valid():
    p1, p2, p3 = _patches()
    with p1, p2, p3:
        r = client.get(f"{URL}?date_from=2026-11-01&date_to=2026-11-01")
    assert r.status_code == 200


# ---------- parameterisasi & paginasi ----------

def test_user_input_never_inlined_in_sql():
    payload = "E1' OR '1'='1"
    p1, p2, p3 = _patches()
    with p1, p2, p3 as all_m:
        r = client.get(f"{URL}?{Q}&employee_id=E1%27%20OR%20%271%27%3D%271")
    assert r.status_code == 200
    sql = all_m.await_args.args[0]
    assert payload not in sql and "OR '1'" not in sql
    assert payload in all_m.await_args.args


@pytest.mark.parametrize("ps", ["0", "501"])
def test_page_size_cap(ps):
    r = client.get(f"{URL}?{Q}&page_size={ps}")
    assert r.status_code == 422


# ---------- export xlsx ----------

def test_export_returns_xlsx_with_safe_cells():
    p1, p2, p3 = _patches(rows=[ROW])
    with p1, p2, p3:
        r = client.get(f"{EXPORT_URL}?{Q}")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert "attachment" in r.headers["content-disposition"]
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
    headers = [c.value for c in ws[4]]
    assert not any("RP" in str(h).upper() or "GAJI" in str(h).upper() for h in headers)
    assert ws["C5"].value == "'=CMD()"
    assert ws["D5"].value == "'-Unit"
    assert ws["E5"].value == "'+Staff"
    assert ws["C5"].data_type != "f" and ws["E5"].data_type != "f"


def test_export_totals_sum_rows():
    rows = [dict(ROW), dict(ROW, employee_id="E002", present_count=5, total_overtime_hours=1.0)]
    p1, p2, p3 = _patches(rows=rows)
    with p1, p2, p3:
        r = client.get(f"{EXPORT_URL}?{Q}")
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
    total_row = 4 + len(rows) + 1
    assert ws.cell(row=total_row, column=7).value == 25
    assert ws.cell(row=total_row, column=12).value == 6
    assert ws.cell(row=total_row, column=13).value == pytest.approx(5.5)


def test_export_validates_dates():
    r = client.get(f"{EXPORT_URL}?date_from=2026-11-30&date_to=2026-11-01")
    assert r.status_code == 422


def test_export_db_unavailable_503():
    p1, p2, p3 = _patches(ping=False)
    with p1, p2, p3:
        r = client.get(f"{EXPORT_URL}?{Q}")
    assert r.status_code == 503


def test_build_xlsx_quotes_formula_like_text_in_all_text_cells():
    rows = [dict(ROW, employee_id="=E", full_name="@x", work_unit_name="+u", position_name="-p", branch_code="=B")]
    data = export_mod.build_attendance_recap_xlsx(rows, "=label")
    ws = openpyxl.load_workbook(io.BytesIO(data)).active
    assert ws["B5"].value == "'=E"
    assert ws["C5"].value == "'@x"
    assert ws["D5"].value == "'+u"
    assert ws["E5"].value == "'-p"
    assert ws["F5"].value == "'=B"
    assert ws["A2"].value == "'=label"
    for row in ws.iter_rows():
        for c in row:
            assert c.data_type != "f"
