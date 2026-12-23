"""#35 Buku Besar — basis saldo = Trial Balance (accountinstance + cermin CPA),
akun tanpa mutasi tampil, total tidak terpengaruh CAP, tanggal invalid → 422."""
from __future__ import annotations

import asyncio
from datetime import date
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.finance.reports import service as svc
from app.modules.finance.reports.router import router

_SVC = "app.modules.finance.reports.service"
L = date(2025, 12, 31)


def _bal(code, atype, cum=0.0, pre_d=0.0, pre_c=0.0, d=0.0, c=0.0, n=0, name=None):
    return {
        "account_code": code, "account_name": name or f"Akun {code}", "account_type": atype,
        "cum_balance": cum, "pre_debit": pre_d, "pre_credit": pre_c,
        "debit": d, "credit": c, "row_count": n,
    }


def _line(code, d=0.0, c=0.0, day="2026-01-05"):
    return {
        "account_code": code, "journal_date": day, "transactionno": "TX1",
        "additionaldescription": None, "description": "ket", "subaccountcode": None,
        "subaccountname": None, "debit_ekuiv": d, "credit_ekuiv": c,
        "lawan_code": None, "lawan_name": None,
    }


def _run(coro_fn, many, last_closed=L):
    async def _go():
        with patch(f"{_SVC}.ping_dwh", new=AsyncMock(return_value=True)), \
             patch(f"{_SVC}._last_closed_date", new=AsyncMock(return_value=last_closed)), \
             patch(f"{_SVC}.fetch_all_dwh", new=many):
            return await coro_fn()

    return asyncio.run(_go())


# ── _gl_assemble_balances (murni) ────────────────────────────────────────────
def test_akun_tanpa_mutasi_bersaldo_tetap_muncul():
    out = svc._gl_assemble_balances([_bal("110101", "A", cum=500.0)], include_idle=True)
    assert len(out) == 1
    a = out[0]
    assert a["row_count"] == 0 and a["net"] == 0.0
    assert a["opening_balance"] == a["closing_balance"] == 500.0


def test_akun_tanpa_mutasi_bisa_disembunyikan_dan_nol_dilewati():
    rows = [_bal("110101", "A", cum=500.0), _bal("110102", "A"), _bal("510101", "X", d=1.0, n=1)]
    assert [a["account_code"] for a in svc._gl_assemble_balances(rows, include_idle=True)] == [
        "110101", "510101"
    ]
    assert [a["account_code"] for a in svc._gl_assemble_balances(rows, include_idle=False)] == [
        "510101"
    ]


@pytest.mark.parametrize(
    "atype,expected_net",
    [("A", 70.0), ("X", 70.0), ("L", -70.0), ("E", -70.0), ("I", -70.0)],
)
def test_closing_opening_plus_net_sesuai_saldo_normal(atype, expected_net):
    # pre_* = jurnal (L, begin-1] ikut saldo awal dengan arah yang sama
    r = _bal("X1", atype, cum=1000.0, pre_d=20.0, pre_c=5.0, d=100.0, c=30.0, n=3)
    a = svc._gl_assemble_balances([r], include_idle=True)[0]
    pre = 15.0 if atype in ("A", "X") else -15.0
    assert a["opening_balance"] == 1000.0 + pre
    assert a["net"] == expected_net
    assert a["closing_balance"] == a["opening_balance"] + expected_net
    assert (a["total_debit"], a["total_credit"], a["row_count"]) == (100.0, 30.0, 3)


# ── SQL: scope cabang/akun & bind tanggal ────────────────────────────────────
def test_gl_balances_bind_dan_scope_instance():
    many = AsyncMock(return_value=[])
    _run(lambda: svc.gl_account_balances("001", "2026-02-01", "2026-02-28", "310101"), many)
    sql, *args = many.call_args.args
    # $1 cum@min(begin-1,L), $2 jurnal dari L+1 (opening delta), $3 begin, $4 end
    assert args == [L, date(2026, 1, 1), date(2026, 2, 1), date(2026, 2, 28), "001", "310101"]
    assert "ai.branch_code = $5" in sql and "ai.account_code = $6" in sql
    # cermin CPA ikut (basis sama dengan Trial Balance) + dailybalance dibatasi scope
    assert "fl_cpa_accountinstance" in sql
    assert "WHERE d.accountinstance_id = i.accountinstance_id" in sql
    assert "SELECT DISTINCT ON" not in sql and "::" not in sql


def test_gl_balances_begin_tepat_setelah_L_jurnal_mulai_begin():
    many = AsyncMock(return_value=[])
    _run(lambda: svc.gl_account_balances(None, "2026-01-01", "2026-11-30"), many)
    _, *args = many.call_args.args
    assert args == [L, date(2026, 1, 1), date(2026, 1, 1), date(2026, 11, 30)]


# ── general_ledger: total dari agregat, bukan dari baris terpotong CAP ────────
def test_total_tidak_terpengaruh_cap_dan_akun_tanpa_mutasi_ikut(monkeypatch):
    monkeypatch.setattr(svc, "CAP", 2)
    balances = [
        _bal("110101", "A", cum=50.0),                       # tanpa mutasi
        _bal("310101", "E", cum=1000.0, d=10.0, c=40.0, n=2),  # cermin CPA
        _bal("510101", "X", d=300.0, n=3),
    ]
    lines = [
        _line("310101", d=10.0), _line("310101", c=40.0),
        _line("510101", d=100.0),  # baris ke-3 = CAP+1 → dibuang
    ]
    many = AsyncMock(side_effect=[balances, lines])
    res = _run(lambda: svc.general_ledger("001", "2026-01-01", "2026-11-30", None), many)

    assert res["capped"] is True
    accs = {a["account_code"]: a for a in res["accounts"]}
    assert list(accs) == ["110101", "310101", "510101"]
    assert accs["110101"]["rows"] == [] and accs["110101"]["closing_balance"] == 50.0
    assert accs["310101"]["closing_balance"] == 1030.0  # E: kredit-normal
    # akun terakhir tidak punya baris (terpotong) tetapi total tetap lengkap
    x = accs["510101"]
    assert x["rows"] == [] and x["row_count"] == 3
    assert (x["total_debit"], x["net"], x["closing_balance"]) == (300.0, 300.0, 300.0)
    rows_sql = many.call_args_list[1].args[0]
    assert "LIMIT 3" in rows_sql and "fl_cpa_accountinstance" in rows_sql


def test_general_ledger_tanpa_cap():
    many = AsyncMock(side_effect=[[_bal("510101", "X", d=5.0, n=1)], [_line("510101", d=5.0)]])
    res = _run(lambda: svc.general_ledger(None, "2026-01-01", "2026-01-31", None), many)
    assert res["capped"] is False and res["consolidated"] is True
    a = res["accounts"][0]
    assert a["rows"][0]["debit"] == 5.0 and a["closing_balance"] == 5.0


# ── Validasi tanggal → 422 INVALID_PARAM ─────────────────────────────────────
@pytest.mark.parametrize("begin,end", [("2026-13-01", "2026-12-31"), ("abc", "2026-01-31"),
                                       ("2026-02-01", "2026-01-31")])
def test_service_tanggal_invalid_raise_validation(begin, end):
    with pytest.raises(svc.ReportValidationError):
        asyncio.run(svc.general_ledger("001", begin, end, None))
    with pytest.raises(svc.ReportValidationError):
        asyncio.run(svc.gl_account_balances("001", begin, end))


@pytest.mark.parametrize("path", ["/finance/report/general-ledger",
                                  "/finance/report/general-ledger/export.xlsx"])
def test_router_tanggal_invalid_422(path):
    app = FastAPI()
    app.include_router(router)
    c = TestClient(app, raise_server_exceptions=False)
    with patch(f"{_SVC}.ping_dwh", new=AsyncMock(return_value=True)):
        r = c.get(path, params={"begin": "2026-02-30", "end": "2026-03-01", "branch": "001"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "INVALID_PARAM"
