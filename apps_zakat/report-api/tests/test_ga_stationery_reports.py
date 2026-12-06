"""Tests 5 laporan ATK report-api (branch filter, discriminator view, rekap, safe_cell, CAP)."""

from __future__ import annotations

import io
from unittest.mock import AsyncMock, patch

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.generalaffair.stationery import export as export_mod
from app.modules.generalaffair.stationery import service as svc

client = TestClient(app)
BASE = "/api/generalaffair/report"
Q = "date_from=2026-01-01&date_to=2026-01-31"

VIEWS = {
    "receipt": "dwh.v_ga_atk_receipt",
    "return": "dwh.v_ga_atk_return",
    "usage": "dwh.v_ga_atk_usage",
    "disposal": "dwh.v_ga_atk_disposal",
}


def _row(**kw):
    r = {
        "transaction_id": 1, "transaction_item_id": 1, "transaction_no": "20261.001.0000001",
        "transaction_date": "2026-01-10", "branch_code": "001", "po_number": "PO-1",
        "receive_by": "BUDI", "inv_id": 5, "inv_code": "ATK-1", "inv_name": "PULPEN",
        "unit_code": "PCS", "qty": 3.0, "item_description": "", "tx_description": "",
        "input_user": "GA1", "_total": 1,
    }
    r.update(kw)
    return r


def _patch(fetch):
    return (
        patch.object(svc, "ping_dwh", AsyncMock(return_value=True)),
        patch.object(svc, "fetch_all_dwh", fetch),
    )


@pytest.mark.parametrize("kind", list(VIEWS))
def test_tx_report_uses_own_view_branch_and_inv_filter(kind):
    fetch = AsyncMock(return_value=[_row()])
    p1, p2 = _patch(fetch)
    with p1, p2:
        r = client.get(f"{BASE}/stationery-{kind}?{Q}&branch=001&inv_id=5")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["pagination"]["total"] == 1 and data["pagination"]["page_size"] == 25
    assert "_total" not in data["rows"][0]
    sql = fetch.await_args.args[0]
    args = fetch.await_args.args[1:]
    assert VIEWS[kind] in sql
    assert "branch_code = $" in sql and "inv_id = $" in sql
    assert "001" in args and 5 in args
    assert "::" not in sql
    assert ("receive_by" in sql) == (kind == "receipt")


def test_tx_report_page_size_capped_at_200():
    r = client.get(f"{BASE}/stationery-receipt?{Q}&page_size=201")
    assert r.status_code == 422


@pytest.mark.parametrize("path", ["stationery-receipt", "stationery-recap"])
def test_inverted_range_and_missing_dates_rejected(path):
    r = client.get(f"{BASE}/{path}?date_from=2026-02-01&date_to=2026-01-01")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert client.get(f"{BASE}/{path}").status_code == 422


def test_recap_sql_params_and_meta_note_in_period_opname():
    rows = [{
        "inv_id": 5, "inv_code": "ATK-1", "inv_name": "PULPEN", "unit_code": "PCS",
        "opening_qty": 10.0, "receipt_qty": 5.0, "return_qty": 1.0, "usage_qty": 2.0,
        "disposal_qty": 0.0, "closing_qty": 12.0, "opname_adjustment_qty": 0.0, "_total": 1,
    }]
    meta = [{"ref_before": "2025-12-31", "in_period_count": 2,
             "in_period_first": "2026-01-15", "in_period_last": "2026-01-20"}]
    fetch = AsyncMock(side_effect=[rows, meta])
    p1, p2 = _patch(fetch)
    with p1, p2:
        r = client.get(f"{BASE}/stationery-recap?{Q}&branch=001&search=pul_pen")
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert d["rows"][0]["receipt_qty"] == 5.0 and d["rows"][0]["return_qty"] == 1.0
    assert d["effective_from"] == "2025-12-31"
    assert "31-12-2025" in d["meta_note"] and "2 Stock Opname dalam periode" in d["meta_note"]
    assert fetch.await_count == 2  # 1 query agregasi + 1 meta (tanpa N+1)
    sql = fetch.await_args_list[0].args[0]
    args = fetch.await_args_list[0].args[1:]
    assert "dwh.v_ga_atk_mutation" in sql and "::" not in sql
    assert "branch_code = $3" in sql
    assert "001" in args and "%pul\\_pen%" in args  # wildcard di-escape


def test_recap_sql_has_correct_rt_mapping_and_same_day_boundary():
    sql, _ = svc._recap_query(
        __import__("datetime").date(2026, 1, 1), __import__("datetime").date(2026, 1, 31), None, None
    )
    # R = penerimaan (+), T = retur (-): tidak tertukar
    assert "WHEN 'R' THEN qty WHEN 'T' THEN -qty" in sql
    assert "inv_trans_type = 'R' AND b.transaction_date >= $1" in sql
    assert "receipt_qty" in sql and "return_qty" in sql
    # batas transaction_id di hari opname yang sama
    assert "(b.transaction_date, b.transaction_id) > (ob.od, ob.oid)" in sql
    assert "(b.transaction_date, b.transaction_id) > (oc.od, oc.oid)" in sql


def test_meta_note_without_opname():
    from datetime import date
    note, eff = svc.build_meta_note({"in_period_count": 0}, date(2026, 1, 1), date(2026, 1, 31))
    assert eff is None and "mulai 0" in note and "dalam periode" not in note


EVIL = "=CMD|' /C calc'!A0"


@pytest.mark.parametrize("kind", list(VIEWS))
def test_tx_export_safe_cell(kind):
    rows = [_row(transaction_no=EVIL, po_number="+1+1", receive_by="-2", inv_code="@SUM(A1)",
                 inv_name=EVIL, unit_code="\t=x", item_description="=1", tx_description="\r=2",
                 input_user=EVIL)]
    fetch = AsyncMock(return_value=rows)
    p1, p2 = _patch(fetch)
    with p1, p2:
        r = client.get(f"{BASE}/stationery-{kind}/export.xlsx?{Q}&branch=001")
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
    for cell in ws[5]:
        assert cell.data_type != "f", cell.coordinate
        if isinstance(cell.value, str) and cell.value[:1] in ("=", "'"):
            assert cell.value.startswith("'")
    assert any(isinstance(c.value, str) and c.value.startswith("'=CMD") for c in ws[5])


def test_recap_export_safe_cell_including_meta_note():
    rows = [{"inv_id": 1, "inv_code": EVIL, "inv_name": "+x", "unit_code": "@u",
             "opening_qty": 1, "receipt_qty": 2, "return_qty": 0, "usage_qty": 0,
             "disposal_qty": 0, "opname_adjustment_qty": 0, "closing_qty": 3, "_total": 1}]
    meta = [{"ref_before": None, "in_period_count": 0}]
    fetch = AsyncMock(side_effect=[rows, meta])
    p1, p2 = _patch(fetch)
    with p1, p2:
        r = client.get(f"{BASE}/stationery-recap/export.xlsx?{Q}")
    assert r.status_code == 200
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
    for cell in ws[6]:
        assert cell.data_type != "f"
    assert ws["B6"].value == "'" + EVIL
    assert ws["C6"].value == "'+x"


def test_export_cap_returns_422():
    over = [_row() for _ in range(svc.CAP + 1)]
    fetch = AsyncMock(return_value=over)
    p1, p2 = _patch(fetch)
    with p1, p2:
        r = client.get(f"{BASE}/stationery-usage/export.xlsx?{Q}")
    assert r.status_code == 422
    assert "LIMIT 50001" in fetch.await_args.args[0]


def test_recap_export_cap_returns_422():
    over = [{"inv_id": i, "_total": 1} for i in range(svc.CAP + 1)]
    fetch = AsyncMock(return_value=over)
    p1, p2 = _patch(fetch)
    with p1, p2:
        r = client.get(f"{BASE}/stationery-recap/export.xlsx?{Q}")
    assert r.status_code == 422


def test_export_offloads_to_thread():
    async def fake(fn, *a, **k):
        return fn(*a, **k)

    fetch = AsyncMock(return_value=[])
    p1, p2 = _patch(fetch)
    with p1, p2, patch(
        "app.modules.generalaffair.stationery.router.asyncio.to_thread", AsyncMock(side_effect=fake)
    ) as t:
        r = client.get(f"{BASE}/stationery-receipt/export.xlsx?{Q}")
    assert r.status_code == 200
    assert t.await_args.args[0] is export_mod.build_tx_xlsx


def test_db_unavailable_503():
    with patch.object(svc, "ping_dwh", AsyncMock(return_value=False)):
        assert client.get(f"{BASE}/stationery-receipt?{Q}").status_code == 503
        assert client.get(f"{BASE}/stationery-recap?{Q}").status_code == 503
