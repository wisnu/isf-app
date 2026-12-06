"""Tests report-api Grup 7: rekap gaji (filter, parameterisasi, total, safe_cell, tanpa PII) & ekspor slip (scope/tier)."""

from __future__ import annotations

import io
from unittest.mock import AsyncMock, patch

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.hr.payroll_recap import export as rexp
from app.modules.hr.payroll_recap import service as rsvc
from app.modules.hr.payroll_slip import service as ssvc
from app.modules.hr.payroll_slip.export import build_slip_xlsx

client = TestClient(app)
EVIL = ["=cmd|' /C calc'!A0", "+SUM(1)", "@SUM(1)", "-2+3", "\t=1", "\r=1"]


def _row(**over):
    base = {c: 100.0 for c in rsvc.AMOUNT_COLS}
    base.update({
        "salary_history_id": 1, "employee_id": "E1", "employee_name": "Ani", "position_name": "Staf",
        "work_unit_name": "IT", "branch_code": "001", "branch_name": "Pusat", "month_period": 1, "year_period": "2026",
    })
    base.update(over)
    return base


def _patch(rows, agg=None):
    agg = agg or {"total": len(rows), **{c: 100.0 * len(rows) for c in rsvc.AMOUNT_COLS}}
    return (
        patch.object(rsvc, "ping_dwh", AsyncMock(return_value=True)),
        patch.object(rsvc, "fetch_one_dwh", AsyncMock(return_value=agg)),
        patch.object(rsvc, "fetch_all_dwh", AsyncMock(return_value=rows)),
    )


def test_recap_requires_month_and_year():
    assert client.get("/api/hr/report/payroll-recap").status_code == 422
    assert client.get("/api/hr/report/payroll-recap?month=13&year=2026").status_code == 422
    assert client.get("/api/hr/report/payroll-recap?month=1&year=99").status_code == 422


def test_recap_filters_are_parameterised_and_summary_returned():
    p1, p2, p3 = _patch([_row()])
    with p1, p2 as one_m, p3 as all_m:
        r = client.get("/api/hr/report/payroll-recap?month=1&year=2026&branch=001&work_unit=WU1&page=2&page_size=10")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["pagination"]["page"] == 2 and data["pagination"]["total"] == 1
    assert data["summary"]["net_salary"] == 100.0
    sql = all_m.await_args.args[0]
    for frag in ("month_period", "year_period", "branch_code = $3", "work_unit_id = $4"):
        assert frag in sql
    assert "::" not in sql
    assert all_m.await_args.args[1:5] == ("1", "2026", "001", "WU1")
    assert "001" in one_m.await_args.args[1:]


def test_recap_sql_has_no_user_input_and_no_sensitive_columns():
    p1, p2, p3 = _patch([])
    with p1, p2, p3 as all_m:
        client.get("/api/hr/report/payroll-recap?month=1&year=2026&work_unit=X'%3BDROP%20TABLE%20a--")
    sql = all_m.await_args.args[0]
    assert "DROP" not in sql
    low = sql.lower()
    for bad in ("identity", "accountno", "account_no", "select *"):
        assert bad not in low


def test_recap_db_unavailable_503():
    with patch.object(rsvc, "ping_dwh", AsyncMock(return_value=False)):
        assert client.get("/api/hr/report/payroll-recap?month=1&year=2026").status_code == 503
        assert client.get("/api/hr/report/payroll-recap/export.xlsx?month=1&year=2026").status_code == 503


def test_recap_export_neutralises_every_text_cell():
    rows = [_row(employee_id=EVIL[0], employee_name=EVIL[1], position_name=EVIL[2], work_unit_name=EVIL[3],
                 branch_code=EVIL[4])]
    p1, p2, p3 = _patch(rows)
    with p1, p2, p3:
        r = client.get("/api/hr/report/payroll-recap/export.xlsx?month=1&year=2026&work_unit=" + "%3DCMD")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, str):
                assert not cell.value.startswith(("=", "+", "-", "@", "\t", "\r")), cell.value
                assert cell.data_type != "f"
    assert ws["B6"].value == "'" + EVIL[1]
    assert ws["A3"].value.startswith("Cabang") or ws["A3"].value.startswith("Bidang")


def test_recap_export_totals_match_rows():
    rows = [_row(net_salary=10.5, gross_salary=20), _row(salary_history_id=2, net_salary=4.5, gross_salary=5)]
    content = rexp.build_payroll_recap_xlsx(rows, 3, 2026)
    ws = openpyxl.load_workbook(io.BytesIO(content)).active
    assert ws["A8"].value == "TOTAL"
    header = [c.value for c in ws[5]]
    assert ws.cell(row=8, column=header.index("GAJI BERSIH") + 1).value == 15.0
    assert ws.cell(row=8, column=header.index("JUMLAH PENGHASILAN") + 1).value == 25.0
    assert rsvc.sum_rows(rows)["net_salary"] == 15.0
    assert "Maret 2026" in ws["A2"].value


def test_recap_export_has_no_pii_headers():
    content = rexp.build_payroll_recap_xlsx([_row()], 1, 2026)
    ws = openpyxl.load_workbook(io.BytesIO(content)).active
    headers = " ".join(str(c.value).upper() for c in ws[5])
    for bad in ("KTP", "NIK", "REKENING", "IDENTITY"):
        assert bad not in headers


# ── Slip ─────────────────────────────────────────────────────────────────────

SLIP_ROW = {
    "salary_history_id": 5, "employee_id": "E1", "employee_name": "Ani", "work_unit": "IT", "position": "Staf",
    "month_period": 1, "year_period": "2026", "scheme_name": "Skema", "net_salary": 90.0,
    "received_date": "2026-01-25", "description": None, "branch_code": "001", "account_no": "1234567890",
}
ITEMS = [
    {"salary_item_scheme_id": 1, "item_name": "Gaji Pokok", "direction": "M", "item_value": 100.0},
    {"salary_item_scheme_id": 2, "item_name": "Jamsostek", "direction": "M;P", "item_value": 5.0},
    {"salary_item_scheme_id": 3, "item_name": "Pajak", "direction": "P", "item_value": 10.0},
    {"salary_item_scheme_id": 4, "item_name": "Jumlah Penghasilan", "direction": "M", "item_value": 999.0},
]


def test_split_items_mp_in_both_and_dummy_dropped():
    income, deduction, totals = ssvc.split_items(ITEMS)
    assert [i["item_name"] for i in income] == ["Gaji Pokok", "Jamsostek"]
    assert [i["item_name"] for i in deduction] == ["Jamsostek", "Pajak"]
    assert totals == {"gross_total": 105.0, "deduction_total": 15.0}


def test_mask_account():
    assert ssvc.mask_account("1234567890") == "****7890"
    assert ssvc.mask_account("") is None and ssvc.mask_account(None) is None


def _slip_patches(row=SLIP_ROW, viewer=None):
    return (
        patch.object(ssvc, "fetch_one", AsyncMock(side_effect=[dict(row)] if row else [None]) if viewer is None
                     else AsyncMock(side_effect=[dict(row), viewer])),
        patch.object(ssvc, "fetch_all", AsyncMock(return_value=ITEMS)),
    )


def test_slip_export_full_tier_masks_account_and_scopes_branch():
    p1, p2 = _slip_patches()
    with p1 as one_m, p2:
        r = client.get("/api/hr/payroll/slips/5/export.xlsx?pii_tier=full&scope_branch=001")
    assert r.status_code == 200, r.text
    sql = one_m.await_args.args[0]
    assert "i.branchcode = $2" in sql and one_m.await_args.args[1:] == (5, "001")
    assert "::" not in sql
    text = " ".join(str(c.value) for row in openpyxl.load_workbook(io.BytesIO(r.content)).active.iter_rows()
                    for c in row if c.value is not None)
    assert "****7890" in text and "1234567890" not in text


def test_slip_items_query_uses_inner_join_salaryhistory():
    p1, p2 = _slip_patches()
    with p1, p2 as all_m:
        client.get("/api/hr/payroll/slips/5/export.xlsx?pii_tier=full")
    assert "INNER JOIN personalia.salaryhistory" in all_m.await_args.args[0]


def test_slip_not_found_or_other_branch_404():
    p1, p2 = _slip_patches(row=None)
    with p1, p2:
        r = client.get("/api/hr/payroll/slips/5/export.xlsx?pii_tier=full&scope_branch=999")
    assert r.status_code == 404


def test_slip_self_tier_fail_closed_without_mapping_and_other_employee():
    # tanpa mapping logincorporate → 404
    p1, p2 = _slip_patches(viewer=None)
    with patch.object(ssvc, "fetch_one", AsyncMock(side_effect=[dict(SLIP_ROW), None])), p2:
        assert client.get("/api/hr/payroll/slips/5/export.xlsx?viewer_user_id=u1").status_code == 404
    # mapping ke karyawan lain → 404
    with patch.object(ssvc, "fetch_one", AsyncMock(side_effect=[dict(SLIP_ROW), {"employee_id": "E2"}])), p2:
        assert client.get("/api/hr/payroll/slips/5/export.xlsx?pii_tier=self&viewer_user_id=u1").status_code == 404
    # milik sendiri → 200
    with patch.object(ssvc, "fetch_one", AsyncMock(side_effect=[dict(SLIP_ROW), {"employee_id": "E1"}])), p2:
        assert client.get("/api/hr/payroll/slips/5/export.xlsx?pii_tier=self&viewer_user_id=u1").status_code == 200
    # default tier = self (fail-closed) dan viewer kosong → 404
    with patch.object(ssvc, "fetch_one", AsyncMock(side_effect=[dict(SLIP_ROW)])), p2:
        assert client.get("/api/hr/payroll/slips/5/export.xlsx").status_code == 404


def test_slip_id_validated():
    assert client.get("/api/hr/payroll/slips/abc/export.xlsx").status_code == 422
    assert client.get("/api/hr/payroll/slips/0/export.xlsx").status_code == 422
    assert client.get("/api/hr/payroll/slips/5/export.xlsx?pii_tier=admin").status_code == 422


@pytest.mark.parametrize("evil", EVIL)
def test_slip_xlsx_safe_cell_all_text(evil):
    slip = {
        **SLIP_ROW, "employee_id": evil, "employee_name": evil, "work_unit": evil, "position": evil,
        "scheme_name": evil, "account_no_masked": evil,
        "income_items": [{"item_name": evil, "item_value": 1}], "deduction_items": [{"item_name": evil, "item_value": 1}],
        "totals": {"gross_total": 1, "deduction_total": 1, "net_salary": 0},
    }
    ws = openpyxl.load_workbook(io.BytesIO(build_slip_xlsx(slip))).active
    seen = 0
    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, str):
                assert not cell.value.startswith(("=", "+", "-", "@", "\t", "\r")), cell.value
                assert cell.data_type != "f"
                seen += cell.value.startswith("'")
    assert seen >= 4
