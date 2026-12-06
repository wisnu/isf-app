"""Tests for GA Fixed Asset List report-api (branch filter, validation, safe_cell)."""

from __future__ import annotations

import io
from unittest.mock import AsyncMock, patch

import openpyxl
from fastapi.testclient import TestClient

from app.main import app
from app.modules.generalaffair.assets import export as export_mod
from app.modules.generalaffair.assets import service as report_svc

client = TestClient(app)


def test_list_asset_report_applies_branch_and_filters():
    with patch.object(report_svc, "ping_dwh", AsyncMock(return_value=True)), \
         patch.object(report_svc, "fetch_one_dwh", AsyncMock(return_value={
             "total_assets": 1,
             "total_init_value": 10000000.0,
             "total_accum_value": 2000000.0,
             "total_book_value": 8000000.0,
         })) as one_m, \
         patch.object(report_svc, "fetch_all_dwh", AsyncMock(return_value=[
             {
                 "deprasset_id": 1,
                 "register_number": "INV-001",
                 "asset_name": "LAPTOP",
                 "asset_type_id": 5,
                 "asset_type_name": "PERALATAN",
                 "category": "T",
                 "register_date": "2026-01-10",
                 "init_value": 10000000.0,
                 "depreciation_accum_value": 2000000.0,
                 "book_value": 8000000.0,
                 "status": "1",
                 "branch_code": "001",
                 "branch_name": "PUSAT",
             }
         ])) as all_m:
        r = client.get(
            "/api/generalaffair/report/assets?category=T&status=1&branch=001"
            "&register_date_from=2026-01-01&register_date_to=2026-12-31"
        )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["summary"]["total_assets"] == 1
    assert data["summary"]["total_book_value"] == 8000000.0
    sql = all_m.await_args.args[0]
    assert "branch_code = $" in sql
    assert "001" in all_m.await_args.args[1:]
    assert "001" in one_m.await_args.args[1:]


def test_list_asset_report_rejects_inverted_date_range():
    with patch.object(report_svc, "ping_dwh", AsyncMock(return_value=True)):
        r = client.get(
            "/api/generalaffair/report/assets?register_date_from=2026-12-31&register_date_to=2026-01-01"
        )
    assert r.status_code == 422


def test_export_xlsx_uses_safe_cell_formula_injection_guard():
    evil_rows = [
        {
            "asset_type_name": "=CMD('calc')",
            "register_number": "+1+1",
            "asset_name": "-2+3",
            "category": "T",
            "model": "@SUM(A1:A5)",
            "register_date": "2026-01-15",
            "init_value": 5000000,
            "depreciation_accum_value": 1000000,
            "book_value": 4000000,
            "status": "1",
            "branch_code": "001",
            "branch_name": "PUSAT",
            "description": "\t=HYPERLINK(\"http://evil\",\"click\")",
        }
    ]
    with patch.object(report_svc, "ping_dwh", AsyncMock(return_value=True)), \
         patch.object(report_svc, "fetch_all_dwh", AsyncMock(return_value=evil_rows)):
        r = client.get("/api/generalaffair/report/assets/export.xlsx?branch=001")

    assert r.status_code == 200
    assert "spreadsheetml" in r.headers["content-type"]

    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    ws = wb.active
    # Row 5 is first data row (header is row 4)
    for col in (2, 3, 4, 6, 13):
        cell = ws.cell(row=5, column=col)
        assert cell.data_type != "f", f"col {col} became formula!"
        assert str(cell.value).startswith("'")


def test_export_xlsx_offloads_to_thread():
    async def fake_to_thread(fn, *args, **kwargs):
        return fn(*args, **kwargs)

    with patch.object(report_svc, "ping_dwh", AsyncMock(return_value=True)), \
         patch.object(report_svc, "fetch_all_dwh", AsyncMock(return_value=[])), \
         patch("app.modules.generalaffair.assets.router.asyncio.to_thread", AsyncMock(side_effect=fake_to_thread)) as t_mock:
        r = client.get("/api/generalaffair/report/assets/export.xlsx")
    assert r.status_code == 200
    t_mock.assert_awaited_once()
    assert t_mock.await_args.args[0] is export_mod.build_asset_list_xlsx
