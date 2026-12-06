"""Penggajian (baca): variabel formula, kalkulasi, scope cabang/IDOR, tier `self` (fail-closed), lookup tanpa PII, router.

Angka sintetis/anonim. Query diperiksa pada string SQL (INNER JOIN orphan, tanpa rekening di list, tanpa `::`).
"""

from __future__ import annotations

from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.hr import access
from app.modules.hr.errors import HrError, error_response
from app.modules.hr.payroll import repo, router as payroll_router, service as svc
from app.modules.hr.payroll.schema import CalculatePreviewBody, payroll_tier
from tests.hr._fakes import FakeDB

EMP = {
    "employee_id": "E1", "employee_name": "Fulan", "position_id": "STAFF", "work_unit_id": "IT", "is_active": "T",
    "basic_salary": 3_000_000.0, "rank": None, "employment_status": "K", "entry_date": datetime(2024, 1, 5),
    "marital": "KN", "branch_code": "001",
}


def handler(*, mapping: str | None = "E1", slip_row: dict | None = None, att: dict | None = None):
    def h(sql, args):
        if "logincorporate" in sql:
            return {"employee_id": mapping} if mapping else None
        if "SELECT COUNT(*) AS cnt" in sql:
            return {"cnt": 2}
        if "FROM personalia.attendance" in sql:
            return att or {"he": 10, "hte": 12, "ot1": 1, "ot2": 2, "ot3": 0, "ot4": 0, "ot5": 0, "ott": 3, "uml": 2}
        if "FROM personalia.salaryitemhistory ih" in sql:
            return [
                {"salary_item_scheme_id": 1, "item_name": "Gaji Pokok", "direction": "M", "item_value": 3_000_000.0},
                {"salary_item_scheme_id": 2, "item_name": "Dana Pensiun", "direction": "M;P", "item_value": 250_000.0},
                {"salary_item_scheme_id": 3, "item_name": "Pajak", "direction": "P", "item_value": 50_000.0},
            ]
        if "sh.salaryhistoryid AS salary_history_id" in sql and "$1" in sql and "salaryhistoryid = $1" in sql:
            return slip_row
        if "sh.salaryhistoryid AS salary_history_id" in sql:
            return [{"salary_history_id": 1, "employee_id": "E1"}]
        if "FROM personalia.employee e JOIN personalia.individu i" in sql and "e.isactive = 'T'" in sql:
            return [{"employee_id": "E1", "full_name": "Fulan"}]
        if "FROM personalia.employee e JOIN personalia.individu i" in sql:
            return EMP
        if "FROM personalia.salaryscheme WHERE salaryschemeid" in sql:
            return {"scheme_id": 9, "scheme_name": "S", "position_id": "STAFF", "is_active": "T"}
        if "isactive = 'T' ORDER BY" in sql:
            return [
                {"item_id": 1, "item_name": "Gaji Pokok", "direction": "M", "item_value": 0.0, "formula": "GP", "is_active": "T"},
                {"item_id": 2, "item_name": "Hadir", "direction": "M", "item_value": 0.0, "formula": "KS=K:HE*40Rb", "is_active": "T"},
                {"item_id": 3, "item_name": "Pajak", "direction": "P", "item_value": 50_000.0, "formula": None, "is_active": "T"},
            ]
        return []
    return h


SLIP_ROW = {
    "salary_history_id": 5, "employee_id": "E1", "employee_name": "Fulan", "work_unit": "IT", "position": "STAFF",
    "month_period": 3, "year_period": 2025, "scheme_name": "S", "net_salary": 3_200_000.0, "received_date": "2025-03-25",
    "description": None, "branch_code": "001", "account_no_raw": "1234567890", "created_by": "M", "approved_by": "A",
}


def install(monkeypatch, **kw) -> FakeDB:
    db = FakeDB(handler(**kw))
    db.install(monkeypatch, svc, repo, access)
    return db


# ── util ──────────────────────────────────────────────────────────────────────

def test_mask_account_and_tier():
    assert svc.mask_account("1234567890") == "****7890"
    assert svc.mask_account("12") == "****" and svc.mask_account(None) is None and svc.mask_account("") is None
    assert payroll_tier("full") == "full"
    for t in ("supervisor", "self", "", "admin", "FULL"):
        assert payroll_tier(t) == "self"  # fail-closed


def test_split_items_mp_counts_both_sides_and_inactive_excluded():
    items = [
        {"direction": "M", "item_value": 1000, "is_active": "T"},
        {"direction": "M;P", "item_value": 200, "is_active": "T"},
        {"direction": "P", "item_value": 50, "is_active": "T"},
        {"direction": "M", "item_value": 9999, "is_active": "F"},
    ]
    income, deduction, totals = svc.split_items(items)
    assert len(income) == 3 and len(deduction) == 2
    assert totals == {"gross_total": 1200.0, "deduction_total": 250.0, "net_salary": 950.0}


def test_compute_item_value_formula_and_fixed_and_errors():
    env = {"GP": 100.0, "HE": 3.0, "KS": "T"}
    assert svc.compute_item_value({"item_name": "a", "formula": "GP*2"}, env) == 200.0
    assert svc.compute_item_value({"item_name": "a", "formula": None, "item_value": 75.5}, env) == 75.5
    assert svc.compute_item_value({"item_name": "a", "formula": "", "item_value": None}, env) == 0.0
    with pytest.raises(ValueError):
        svc.compute_item_value({"item_name": "a", "formula": "0-GP"}, env)  # negatif
    with pytest.raises(ValueError) as ei:
        svc.compute_item_value({"item_name": "a", "formula": "__import__('os')"}, env)
    assert "__import__" not in str(ei.value)


def test_period_bounds_december_rolls_year():
    s, e = svc.period_bounds(2025, 12)
    assert s == datetime(2025, 12, 1) and e == datetime(2026, 1, 1)


# ── variabel formula (parity ParameterPenggajian) ─────────────────────────────

@pytest.mark.asyncio
async def test_load_variables_parity(monkeypatch):
    install(monkeypatch)
    # entry 2024-01-05; periode 2025-03 → 10 Mar 2025 − 5 Jan 2024 = 430 hari → mk_raw = 14
    v = await svc.load_variables(object(), EMP, 3, 2025)
    assert v["bk"] == 14.0 and v["mk"] == 12.0                       # mk dicap 12
    assert v["tk"] == 1.0                                             # 14 // 12 (int division legacy)
    assert v["GP"] == 3_000_000.0 and v["Rk"] == 1.0                  # rank kosong → 1
    assert v["HE"] == 10.0 and v["HTE"] == 12.0 and v["OTT"] == 3.0 and v["UML"] == 2.0
    assert v["SPK"] == "KN" and v["KS"] == "K" and v["JBT"] == "STAFF"
    assert "Cuti" not in v and "reimburse" not in v and "PLAFOND" not in v  # tetap nonaktif


@pytest.mark.asyncio
async def test_load_variables_future_entry_clamped_and_attendance_range_exclusive_end(monkeypatch):
    db = install(monkeypatch)
    v = await svc.load_variables(object(), {**EMP, "entry_date": datetime(2026, 1, 1), "basic_salary": None}, 3, 2025)
    assert v["bk"] == 0.0 and v["mk"] == 0.0 and v["GP"] == 0.0
    sql, args = next(r for r in db.reads if "FROM personalia.attendance" in r[0])
    assert "attendancedate >= $2 AND attendancedate < $3" in sql
    assert args[1:] == (datetime(2025, 3, 1), datetime(2025, 4, 1))
    assert "$1" in sql and "'" not in sql.replace("'H'", "").replace("'T'", "")  # tanpa interpolasi literal user


# ── preview ───────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_calculate_preview_full_tier(monkeypatch):
    install(monkeypatch)
    body = CalculatePreviewBody(employee_id="e1", salary_scheme_id=9, month_period=3, year_period=2025)
    out = await svc.calculate_preview(body, scope_branch="001", pii_tier="full")
    assert [i["item_name"] for i in out["income_items"]] == ["Gaji Pokok", "Hadir"]
    assert [i["item_name"] for i in out["deduction_items"]] == ["Pajak"]
    assert out["totals"] == {"gross_total": 3_400_000.0, "deduction_total": 50_000.0, "net_salary": 3_350_000.0}
    assert all(i["is_active"] == "T" for i in out["income_items"]) and "variables" in out


@pytest.mark.asyncio
async def test_calculate_preview_self_tier_is_404_and_branch_scoped(monkeypatch):
    db = install(monkeypatch)
    body = CalculatePreviewBody(employee_id="E1", salary_scheme_id=9, month_period=3, year_period=2025)
    with pytest.raises(HrError) as ei:
        await svc.calculate_preview(body, scope_branch="001", pii_tier="self")
    assert ei.value.status == 404
    await svc.calculate_preview(body, scope_branch="001", pii_tier="full")
    sql, args = next(r for r in db.reads if "e.positionid AS position_id" in r[0])
    assert "i.branchcode = $2" in sql and args == ("E1", "001")


@pytest.mark.asyncio
async def test_calculate_preview_period_validation():
    with pytest.raises(Exception):
        CalculatePreviewBody(employee_id="E1", salary_scheme_id=9, month_period=13, year_period=2025)
    with pytest.raises(HrError):
        await svc.calculate_preview(
            CalculatePreviewBody(employee_id="E1", salary_scheme_id=9, month_period=1, year_period=2100),
            scope_branch=None, pii_tier="full")


# ── lookup tanpa PII/nominal ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_lookup_employees_has_no_salary_or_account_and_is_branch_scoped(monkeypatch):
    db = install(monkeypatch)
    rows = await svc.lookup_employees(search="fu_lan", scope_branch="001", pii_tier="full")
    assert rows == [{"employee_id": "E1", "full_name": "Fulan"}]
    sql, args = db.reads[-1]
    for banned in ("basicsalary", "basic_salary", "accountno", "account_no", "identitynumber"):
        assert banned not in sql
    assert "i.branchcode" in sql and "001" in args and "%fu\\_lan%" in args
    assert await svc.lookup_employees(search=None, scope_branch="001", pii_tier="self") == []


# ── list slip ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_slips_full_tier_branch_filter_no_account_column(monkeypatch):
    db = install(monkeypatch)
    out = await svc.list_slips(
        search="x", month=3, year=2025, branch_code=None, page=2, page_size=10,
        scope_branch="001", pii_tier="full", viewer_user_id="")
    assert out["pagination"] == {"page": 2, "page_size": 10, "total": 2, "total_pages": 1}
    sql, args = db.reads[-1]
    assert "i.branchcode = $" in sql and "001" in args
    assert "accountno" not in sql and "account_no" not in sql          # list tanpa rekening
    assert "ORDER BY CAST(sh.yearperiod AS INTEGER) DESC" in sql       # ORDER BY whitelist konstan
    assert "::" not in sql and "logincorporate" not in " ".join(r[0] for r in db.reads)  # full: tanpa filter viewer


@pytest.mark.asyncio
async def test_list_slips_self_tier_restricts_to_own_employee(monkeypatch):
    db = install(monkeypatch, mapping="E7")
    await svc.list_slips(
        search=None, month=None, year=None, branch_code=None, page=1, page_size=25,
        scope_branch=None, pii_tier="self", viewer_user_id="staff1")
    sql, args = db.reads[-1]
    assert "e.employeeid = $" in sql and "E7" in args


@pytest.mark.asyncio
async def test_list_slips_self_tier_without_mapping_is_empty_fail_closed(monkeypatch):
    db = install(monkeypatch, mapping=None)
    await svc.list_slips(
        search=None, month=None, year=None, branch_code=None, page=1, page_size=25,
        scope_branch=None, pii_tier="supervisor", viewer_user_id="staff1")  # supervisor diperlakukan self
    assert "AND FALSE" in db.reads[-1][0]


@pytest.mark.asyncio
async def test_list_slips_rejects_bad_month():
    with pytest.raises(HrError):
        await svc.list_slips(search=None, month=13, year=None, branch_code=None, page=1, page_size=25,
                             scope_branch=None, pii_tier="full", viewer_user_id="")


# ── detail slip ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_slip_detail_masks_account_and_splits_items(monkeypatch):
    db = install(monkeypatch, slip_row=dict(SLIP_ROW))
    out = await svc.get_slip(5, scope_branch="001", pii_tier="full", viewer_user_id="")
    assert out["account_no_masked"] == "****7890" and "account_no_raw" not in out and "account_no" not in out
    assert [i["item_name"] for i in out["income_items"]] == ["Gaji Pokok", "Dana Pensiun"]
    assert [i["item_name"] for i in out["deduction_items"]] == ["Dana Pensiun", "Pajak"]  # M;P di kedua sisi
    assert out["totals"] == {"gross_total": 3_250_000.0, "deduction_total": 300_000.0, "net_salary": 2_950_000.0}
    assert out["created_by"] == "M" and out["approved_by"] == "A"
    sql = db.reads[0][0]
    assert "i.branchcode = $2" in sql
    assert "1234567890" not in repr(out)


@pytest.mark.asyncio
async def test_get_slip_idor_returns_404(monkeypatch):
    install(monkeypatch, slip_row=None)  # lintas cabang / milik orang lain → baris tak ditemukan
    with pytest.raises(HrError) as ei:
        await svc.get_slip(5, scope_branch="002", pii_tier="full", viewer_user_id="")
    assert ei.value.status == 404


@pytest.mark.asyncio
async def test_get_slip_self_tier_ownership_filter_and_fail_closed(monkeypatch):
    db = install(monkeypatch, slip_row=None, mapping="E7")
    with pytest.raises(HrError) as ei:
        await svc.get_slip(5, scope_branch=None, pii_tier="self", viewer_user_id="staff1")
    assert ei.value.status == 404                                     # slip orang lain → 404
    sql, args = next(r for r in db.reads if "salaryhistoryid = $1" in r[0])
    assert "e.employeeid = $2" in sql and args == (5, "E7")
    db2 = install(monkeypatch, slip_row=dict(SLIP_ROW), mapping=None)  # tanpa mapping login→employee
    await svc.get_slip(5, scope_branch=None, pii_tier="self", viewer_user_id="x")
    assert "AND FALSE" in next(r for r in db2.reads if "salaryhistoryid = $1" in r[0])[0]


# ── SQL hygiene ───────────────────────────────────────────────────────────────

def test_item_history_queries_inner_join_salaryhistory_to_skip_orphans():
    sql = repo.SLIP_ITEMS_SQL
    assert "JOIN personalia.salaryhistory sh ON sh.salaryhistoryid = ih.salaryitemhistory" not in sql
    assert "JOIN personalia.salaryhistory sh ON sh.salaryhistoryid = ih.salaryhistoryid" in sql
    assert "LEFT JOIN personalia.salaryhistory" not in sql and "LEFT JOIN personalia.salaryitemhistory" not in sql
    assert "LEFT JOIN personalia.salaryitemhistory" not in repo.SLIP_FROM


def test_individu_projection_is_explicit():
    for sql in (repo.EMPLOYEE_PAYROLL_SQL, repo.SLIP_FROM, repo.SLIP_DETAIL_COLS):
        assert "i.*" not in sql and "SELECT *" not in sql.upper()
    assert "account_no_raw" in repo.SLIP_DETAIL_COLS and "accountno" not in repo.SLIP_LIST_COLS


# ── router ────────────────────────────────────────────────────────────────────

def make_client() -> TestClient:
    app = FastAPI()
    app.include_router(payroll_router.router, prefix="/api")

    @app.exception_handler(HrError)
    async def _h(request, exc):
        return error_response(exc)

    return TestClient(app, raise_server_exceptions=False)


def test_router_only_exposes_reads_and_preview_and_static_before_dynamic():
    routes = [(sorted(r.methods - {"HEAD"}), r.path) for r in payroll_router.router.routes]
    for methods, path in routes:
        assert methods == ["GET"] or path.endswith("/slips/calculate-preview"), f"endpoint tulis tak diizinkan: {path}"
    paths = [p for _m, p in routes]
    assert paths.index("/hr/payroll/slips/lookups/employees") < paths.index("/hr/payroll/slips/{salary_history_id}")
    assert paths.index("/hr/payroll/slips/calculate-preview") < paths.index("/hr/payroll/slips/{salary_history_id}")
    assert paths.index("/hr/payroll/slips/lookups/schemes") < paths.index("/hr/payroll/slips/{salary_history_id}")


def test_router_validation_and_tier_param(monkeypatch):
    c = make_client()
    assert c.post("/api/hr/payroll/slips/calculate-preview",
                  json={"employee_id": "E1", "salary_scheme_id": 1, "month_period": 13, "year_period": 2025}
                  ).status_code == 422
    assert c.get("/api/hr/payroll/slips?pii_tier=root").status_code == 422
    assert c.get("/api/hr/payroll/slips?page_size=9999").status_code == 422
    assert c.get("/api/hr/payroll/slips?month=0").status_code == 422
    for method, path in (("post", "/api/hr/payroll/slips"), ("put", "/api/hr/payroll/schemes/1"),
                         ("delete", "/api/hr/payroll/parameters/1"), ("patch", "/api/hr/payroll/schemes/1/status")):
        assert getattr(c, method)(path).status_code in (404, 405)  # tidak ada jalur tulis langsung


def test_router_slip_detail_404_envelope(monkeypatch):
    install(monkeypatch, slip_row=None)
    r = make_client().get("/api/hr/payroll/slips/5?pii_tier=full")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_router_list_envelope_and_default_tier_is_self_fail_closed(monkeypatch):
    db = install(monkeypatch, mapping=None)
    r = make_client().get("/api/hr/payroll/slips")
    assert r.status_code == 200 and r.json()["data"]["pagination"]["page_size"] == 25
    assert "AND FALSE" in db.reads[-1][0]  # tanpa pii_tier → default self; tanpa viewer → kosong
