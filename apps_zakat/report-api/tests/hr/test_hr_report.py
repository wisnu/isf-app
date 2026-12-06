"""Tests laporan HR report-api: filter, parameterisasi, safe_cell, tanpa PII, scope cabang, tier kartu pelatihan."""

from __future__ import annotations

import io
from unittest.mock import AsyncMock, patch

import openpyxl
from fastapi.testclient import TestClient

from app.main import app
from app.modules.hr.report import export as export_mod
from app.modules.hr.report import service as svc

client = TestClient(app)

ROW = {
    "employee_id": "E001", "full_name": "=CMD()", "gender": "L", "mobile_phone": "+62812",
    "rank": 3, "address_city": "@Kota", "work_unit_id": "WU1", "work_unit_name": "-Unit",
    "position_id": "P1", "position_name": "Staff", "employment_status": "T", "is_active": "T",
    "entry_date": "2020-01-31", "branch_code": "001",
}
PII = ("BASICSALARY", "IDENTITY", "ACCOUNT", "REKENING", "KTP", "GAJI")


def _list_patches(rows=None, total=1):
    return (
        patch.object(svc, "ping_dwh", AsyncMock(return_value=True)),
        patch.object(svc, "fetch_one_dwh", AsyncMock(return_value={"total": total})),
        patch.object(svc, "fetch_all_dwh", AsyncMock(return_value=rows if rows is not None else [ROW])),
    )


def test_list_applies_filters_branch_and_parameters():
    p1, p2, p3 = _list_patches()
    with p1, p2 as one_m, p3 as all_m:
        r = client.get(
            "/api/hr/report/employee-list?work_unit_id=WU1&employment_status=k&is_active=T&branch=001&page=2&page_size=10"
        )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["pagination"] == {"page": 2, "page_size": 10, "total": 1, "total_pages": 1}
    sql = all_m.await_args.args[0]
    for col in ("work_unit_id = $", "employment_status = $", "is_active = $", "branch_code = $"):
        assert col in sql
    assert "WU1" in all_m.await_args.args[1:] and "K" in all_m.await_args.args[1:]
    assert "001" in one_m.await_args.args[1:]
    assert all_m.await_args.args[-2:] == (10, 10)


def test_list_sql_has_no_user_input_and_no_sensitive_columns():
    p1, p2, p3 = _list_patches()
    with p1, p2, p3 as all_m:
        client.get("/api/hr/report/employee-list?work_unit_id=X'%3BDROP%20TABLE%20a--")
    sql = all_m.await_args.args[0]
    assert "DROP" not in sql
    assert "X'" in all_m.await_args.args[1:][0]
    assert "::" not in sql
    low = sql.lower()
    for bad in ("basicsalary", "basic_salary", "identity", "account_no", "accountno"):
        assert bad not in low


def test_list_rejects_invalid_enum():
    with patch.object(svc, "ping_dwh", AsyncMock(return_value=True)):
        assert client.get("/api/hr/report/employee-list?employment_status=Z").status_code == 422
        assert client.get("/api/hr/report/employee-list?is_active=X").status_code == 422


def test_list_db_unavailable():
    with patch.object(svc, "ping_dwh", AsyncMock(return_value=False)):
        assert client.get("/api/hr/report/employee-list").status_code == 503


def test_export_xlsx_safe_cell_and_no_pii_headers():
    p1, p2, p3 = _list_patches()
    with p1, p2, p3:
        r = client.get("/api/hr/report/employee-list/export.xlsx?branch=001")
    assert r.status_code == 200
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
    headers = [str(c.value).upper() for c in ws[4]]
    assert headers == [h.upper() for h in export_mod.EMPLOYEE_LIST_HEADERS]
    assert not any(p in h for h in headers for p in PII)
    assert ws.cell(row=5, column=2).value == "'=CMD()"      # nama
    assert ws.cell(row=5, column=4).value == "'+62812"      # HP
    assert ws.cell(row=5, column=6).value == "'-Unit"       # bidang kerja
    assert ws.cell(row=5, column=11).value == "'@Kota"      # kota
    for row in ws.iter_rows(min_row=1):
        for c in row:
            assert not (c.data_type == "f"), "tidak boleh ada formula"


CARD_EMP = {
    "employee_id": "E010", "supervisor_id": "E002", "full_name": "=EVIL",
    "work_unit_name": "Unit", "position_name": "+Pos",
}
CARD_TR = [{
    "start_date": "2024-01-02", "end_date": "2024-01-03", "location": "@Lok", "topic": "=Topik",
    "institution": None, "certificate": "-Sert", "cost_amount": "150000",
}]


def _card(emp_rows, viewer_row, tr=CARD_TR):
    one = AsyncMock(side_effect=[emp_rows, viewer_row] if viewer_row is not False else [emp_rows])
    return (
        patch.object(svc, "fetch_one", one),
        patch.object(svc, "fetch_all", AsyncMock(return_value=tr)),
    )


def test_training_card_full_scope_and_safe_cell():
    p1, p2 = _card(CARD_EMP, False)
    with p1 as one_m, p2 as all_m:
        r = client.get("/api/hr/report/training-card/E010/export.xlsx?pii_tier=full&scope_branch=001")
    assert r.status_code == 200
    sql = one_m.await_args_list[0].args[0]
    assert "i.branchcode = $2" in sql and "001" in one_m.await_args_list[0].args
    tsql = all_m.await_args.args[0]
    assert "LEFT JOIN personalia.training" in tsql and "trainingtype = 'E'" in tsql and "::" not in tsql
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
    assert ws["B3"].value == "'=EVIL"
    assert ws["B5"].value == "'+Pos"
    assert ws.cell(row=8, column=4).value == "'=Topik"
    assert ws.cell(row=8, column=6).value == "'@Lok"
    assert ws.cell(row=8, column=7).value == "'-Sert"
    assert ws.cell(row=8, column=8).value == 150000.0
    assert ws.cell(row=8, column=5).value in (None, "")  # orphan-safe (institution NULL)


def test_training_card_cross_branch_404():
    p1, p2 = _card(None, False)
    with p1, p2:
        r = client.get("/api/hr/report/training-card/E010/export.xlsx?pii_tier=full&scope_branch=002")
    assert r.status_code == 404


def test_training_card_self_tier_own_only():
    p1, p2 = _card(CARD_EMP, {"employee_id": "E010"})
    with p1, p2:
        ok_r = client.get("/api/hr/report/training-card/E010/export.xlsx?pii_tier=self&viewer_user_id=u1")
    assert ok_r.status_code == 200
    p1, p2 = _card(CARD_EMP, {"employee_id": "E099"})
    with p1, p2:
        r = client.get("/api/hr/report/training-card/E010/export.xlsx?pii_tier=self&viewer_user_id=u1")
    assert r.status_code == 404


def test_training_card_supervisor_tier_direct_report_only():
    p1, p2 = _card(CARD_EMP, {"employee_id": "E002"})
    with p1, p2:
        r = client.get("/api/hr/report/training-card/E010/export.xlsx?pii_tier=supervisor&viewer_user_id=boss")
    assert r.status_code == 200
    p1, p2 = _card(CARD_EMP, {"employee_id": "E777"})
    with p1, p2:
        r = client.get("/api/hr/report/training-card/E010/export.xlsx?pii_tier=supervisor&viewer_user_id=boss")
    assert r.status_code == 404


def test_training_card_fail_closed_without_mapping_or_default_tier():
    p1, p2 = _card(CARD_EMP, None)
    with p1, p2:
        assert client.get(
            "/api/hr/report/training-card/E010/export.xlsx?pii_tier=supervisor&viewer_user_id=ghost"
        ).status_code == 404
    # tanpa pii_tier -> default self; tanpa viewer -> fail-closed tanpa query mapping
    p1, p2 = _card(CARD_EMP, False)
    with p1, p2:
        assert client.get("/api/hr/report/training-card/E010/export.xlsx").status_code == 404


def test_training_card_invalid_tier_422():
    assert client.get("/api/hr/report/training-card/E010/export.xlsx?pii_tier=root").status_code == 422
