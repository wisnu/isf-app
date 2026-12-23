"""#52 Buku Besar — ringkasan, detail berpaging + saldo berjalan, export tanpa CAP.

Tanpa DB: SQL diperiksa strukturnya, perakitan payload & writer xlsx/CSV diuji
dengan data palsu; router diuji dengan sesi export palsu."""
from __future__ import annotations

import asyncio
import csv
import io
from datetime import date
from unittest.mock import AsyncMock, patch

import openpyxl
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.finance.reports import general_ledger as gl
from app.modules.finance.reports import gl_export
from app.modules.finance.reports.router import router
from app.modules.finance.reports.service import ReportValidationError

_GL = "app.modules.finance.reports.general_ledger"
BASE = "/finance/report/general-ledger"


def _acc(code="420102", atype="I", opening=1000.0, d=0.0, c=0.0, n=0, name=None):
    net = d - c if atype in ("A", "X") else c - d
    return {
        "account_code": code, "account_name": name or f"Akun {code}", "account_type": atype,
        "opening_balance": opening, "total_debit": d, "total_credit": c, "net": net,
        "closing_balance": opening + net, "row_count": n,
    }


def _sqlrow(rn, cnt, net, cum, tail=False, d=0.0, c=0.0, day="2026-01-05", desc="ket"):
    return {
        "account_code": "420102", "journal_date": day, "transactionno": f"TX{rn}",
        "description": desc, "additionaldescription": None, "subaccountcode": "S1",
        "subaccountname": "Sub", "debit_ekuiv": d, "credit_ekuiv": c,
        "cum": cum, "cum_before": cum - net, "is_mirror": False,
        "lawan_code": "310202", "lawan_name": "Dana", "rn": rn, "cnt": cnt, "tail": tail,
    }


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app, raise_server_exceptions=False)


# ── assemble_detail: saldo berjalan & saldo awal halaman ─────────────────────
def test_halaman_pertama_tanpa_filter_saldo_awal_halaman_sama_dengan_saldo_awal():
    acc = _acc(opening=1000.0)
    rows = [_sqlrow(1, 3, 50.0, 50.0, c=50.0), _sqlrow(2, 3, 20.0, 70.0, c=20.0)]
    out = gl.assemble_detail(acc, rows, 1, 25)
    assert out["page_opening_balance"] == 1000.0
    assert [r["running_balance"] for r in out["rows"]] == [1050.0, 1070.0]
    assert out["total"] == 3 and out["page"] == 1 and out["page_size"] == 25
    assert out["account"] is acc
    r0 = out["rows"][0]
    assert r0["subaccount"] == "S1 - Sub" and r0["lawan"] == "310202 - Dana"
    assert r0["is_mirror"] is False and r0["credit"] == 50.0


def test_halaman_n_saldo_awal_halaman_dari_seluruh_baris_sebelumnya():
    # cum dihitung SQL atas seluruh baris akun; halaman 3 mulai di cum_before=500
    acc = _acc(opening=1000.0)
    rows = [_sqlrow(51, 120, 10.0, 510.0), _sqlrow(52, 120, -5.0, 505.0)]
    out = gl.assemble_detail(acc, rows, 3, 25)
    assert out["page_opening_balance"] == 1500.0
    # saldo berjalan baris = saldo awal halaman + net baris
    assert out["rows"][0]["running_balance"] == 1510.0
    assert out["rows"][1]["running_balance"] == 1505.0


def test_filter_aktif_saldo_awal_halaman_tetap_dari_saldo_berjalan_penuh():
    # q/month memilih baris; cum tetap dari urutan penuh → baris terfilter pertama
    # bisa berada di tengah akun (cum_before != 0) walau halaman 1.
    acc = _acc(opening=1000.0)
    rows = [_sqlrow(1, 2, 40.0, 340.0), _sqlrow(2, 2, 60.0, 900.0)]
    out = gl.assemble_detail(acc, rows, 1, 25)
    assert out["page_opening_balance"] == 1300.0
    assert [r["running_balance"] for r in out["rows"]] == [1340.0, 1900.0]
    assert out["total"] == 2


def test_halaman_di_luar_jangkauan_pakai_baris_tail():
    acc = _acc(opening=1000.0)
    out = gl.assemble_detail(acc, [_sqlrow(7, 7, 5.0, 75.0, tail=True)], 9, 25)
    assert out["rows"] == [] and out["total"] == 7
    assert out["page_opening_balance"] == 1075.0


def test_tanpa_baris_sama_sekali():
    out = gl.assemble_detail(_acc(opening=12.5), [], 1, 25)
    assert out == {**out, "rows": [], "total": 0, "page_opening_balance": 12.5}


# ── detail_sql: struktur ─────────────────────────────────────────────────────
def test_detail_sql_saldo_berjalan_sebelum_filter_dan_bind():
    sql, args = gl.detail_sql("001", "420102", "50%_a", (date(2026, 3, 1), date(2026, 4, 1)), 3, 50)
    assert args[2:] == ["001", "420102", "%50\\%\\_a%", date(2026, 3, 1), date(2026, 4, 1), 100, 50]
    assert "ai.branch_code = $3" in sql and "ai.account_code = $4" in sql
    # cum (r) dihitung sebelum CTE f yang menerapkan filter
    i_cum = sql.index("SUM(w.net) OVER")
    i_f = sql.index("f AS (")
    i_q = sql.index("ILIKE $5")
    i_m = sql.index("r.jdate >= $6 AND r.jdate < $7")
    assert i_cum < i_f < i_q and i_f < i_m
    assert "x.rn > $8 AND x.rn <= $8 + $9" in sql
    # urutan deterministik sama dengan _gl_rows_sql
    assert "ORDER BY jdate, transactionno, journal_no, journalitem_no, is_mirror" in sql
    assert "fl_cpa_accountinstance" in sql and "::" not in sql


def test_detail_sql_tanpa_q_tidak_sort_kolom_teks():
    sql, args = gl.detail_sql(None, "420102", None, None, 1, 25)
    assert args[2:] == ["420102", 0, 25]
    assert "x.description" not in sql.split("r AS (")[0]
    assert "JOIN transaction.journalitem ti" in sql
    assert "ILIKE" not in sql and "::" not in sql


def test_export_sql_urut_per_akun_partisi_saldo():
    sql, extra = gl.export_rows_sql("001", None)
    assert extra == ["001"]
    assert "PARTITION BY w.account_code" in sql
    assert "ORDER BY x.account_code, x.jdate, x.transactionno" in sql
    assert "LIMIT" not in sql and "::" not in sql


# ── Validasi parameter ───────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "kwargs",
    [
        {"account": ""},
        {"account": None},
        {"page_size": 30},
        {"page_size": "x"},
        {"page": 0},
        {"page": "-1"},
        {"month": "2026-13"},
        {"month": "03-2026"},
        {"month": "2025-12"},  # di luar periode
        {"q": "x" * 101},
        {"begin": "2026-02-30"},
        {"begin": "2026-12-31", "end": "2026-01-01"},
    ],
)
def test_detail_validasi_raise(kwargs):
    base = {"begin": "2026-01-01", "end": "2026-12-23", "account": "420102"}
    base.update(kwargs)
    b, e, a = base.pop("begin"), base.pop("end"), base.pop("account")
    with pytest.raises(ReportValidationError):
        asyncio.run(gl.gl_detail("001", b, e, a, **base))


def test_parse_month_dan_page():
    assert gl.parse_month("2026-12", date(2026, 1, 1), date(2026, 12, 23)) == (
        date(2026, 12, 1), date(2027, 1, 1)
    )
    assert gl.parse_page(None, None) == (1, 25)
    assert gl.parse_page("4", "100") == (4, 100)


def test_akun_tidak_dikenal_422_dan_akun_idle_nol():
    async def go(stub):
        with patch(f"{_GL}._svc._gl_balances", new=AsyncMock(return_value=[])), \
             patch(f"{_GL}._svc.fetch_one_dwh", new=AsyncMock(return_value=stub)):
            return await gl.resolve_account("001", date(2026, 1, 1), date(2026, 1, 31), "999", None)

    with pytest.raises(ReportValidationError):
        asyncio.run(go(None))
    acc = asyncio.run(go({"account_code": "110101", "account_name": "Kas", "account_type": "A"}))
    assert acc["row_count"] == 0 and acc["opening_balance"] == 0.0 == acc["closing_balance"]


# ── Router: summary & detail ─────────────────────────────────────────────────
def test_router_summary_payload_dan_totals():
    accs = [_acc("110101", "A", opening=5.0), _acc("420102", "I", d=1.0, c=10.0, n=3)]
    with patch(f"{_GL}._svc.gl_account_balances", new=AsyncMock(return_value=accs)) as m:
        r = _client().get(f"{BASE}/summary", params={
            "begin": "2026-01-01", "end": "2026-12-23", "branch": "001", "include_idle": "false"})
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert m.await_args.args == ("001", "2026-01-01", "2026-12-23", None, False)
    assert d["begin"] == "2026-01-01" and d["end"] == "2026-12-23" and d["consolidated"] is False
    assert d["totals"] == {"total_debit": 1.0, "total_credit": 10.0, "row_count": 3, "account_count": 2}
    assert d["accounts"][1]["closing_balance"] == 1009.0


def test_router_summary_konsolidasi_dan_db_down():
    with patch(f"{_GL}._svc.gl_account_balances", new=AsyncMock(return_value=[])):
        r = _client().get(f"{BASE}/summary", params={"begin": "2026-01-01", "end": "2026-01-31"})
    assert r.json()["data"]["consolidated"] is True
    with patch(f"{_GL}._svc.gl_account_balances", new=AsyncMock(return_value=None)):
        r = _client().get(f"{BASE}/summary", params={"begin": "2026-01-01", "end": "2026-01-31"})
    assert r.status_code == 503


@pytest.mark.parametrize("params", [
    {"begin": "2026-01-01", "end": "2026-01-31"},                        # tanpa account
    {"begin": "2026-01-01", "end": "2026-01-31", "account": "1", "page_size": "10"},
    {"begin": "2026-01-01", "end": "2026-01-31", "account": "1", "page": "0"},
    {"begin": "2026-01-31", "end": "2026-01-01", "account": "1"},
])
def test_router_detail_422(params):
    r = _client().get(f"{BASE}/detail", params=params)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "INVALID_PARAM"


def test_router_detail_ok_dan_503():
    acc = _acc(opening=100.0, n=1, c=5.0)
    with patch(f"{_GL}._svc.ping_dwh", new=AsyncMock(return_value=True)), \
         patch(f"{_GL}._svc._last_closed_date", new=AsyncMock(return_value=None)), \
         patch(f"{_GL}.resolve_account", new=AsyncMock(return_value=acc)), \
         patch(f"{_GL}._fetch_tuned", new=AsyncMock(return_value=[_sqlrow(1, 1, 5.0, 5.0, c=5.0)])) as f:
        r = _client().get(f"{BASE}/detail", params={
            "begin": "2026-01-01", "end": "2026-12-23", "account": "420102", "branch": "001",
            "page_size": "50", "month": "2026-01", "q": "tx"})
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert d["page_size"] == 50 and d["total"] == 1 and d["page_opening_balance"] == 100.0
    assert d["rows"][0]["running_balance"] == 105.0
    assert f.await_args.args[1:3] == (date(2026, 1, 1), date(2026, 12, 23))
    with patch(f"{_GL}._svc.ping_dwh", new=AsyncMock(return_value=False)):
        r = _client().get(f"{BASE}/detail", params={
            "begin": "2026-01-01", "end": "2026-12-23", "account": "420102"})
    assert r.status_code == 503


# ── Writer xlsx ──────────────────────────────────────────────────────────────
def _line(code, i, d=0.0, c=0.0, rb=0.0, desc="ket"):
    return {
        "account_code": code, "account_name": f"Akun {code}", "journal_date": f"2026-01-{i:02d}",
        "transactionno": f"TX{i}", "description": desc, "subaccount": "", "lawan": "",
        "debit": d, "credit": c, "running_balance": rb, "is_mirror": False,
    }


def _load(path):
    return openpyxl.load_workbook(path)


def test_flat_dibagi_ke_sheet_berikutnya_tanpa_memotong(tmp_path):
    accs = [_acc("110101", "A", opening=0.0, d=5.0, n=5)]
    w = gl_export.GlXlsxWriter("flat", accs, "001 - Pusat", "2026-01-01", "2026-01-31", sheet_rows=2)
    w.start()
    w.write_rows([_line("110101", i, d=1.0, rb=float(i)) for i in range(1, 4)])
    w.write_rows([_line("110101", i, d=1.0, rb=float(i)) for i in range(4, 6)])
    path = w.finish()
    wb = _load(path)
    assert wb.sheetnames == ["Ringkasan", "Detail", "Detail (2)", "Detail (3)"]
    assert w.rows_written == w.expected_rows == 5
    data = []
    for name in wb.sheetnames[1:]:
        ws = wb[name]
        assert [c.value for c in ws[1]][:3] == ["Kode Akun", "Nama Akun", "Tanggal"]
        assert ws.freeze_panes == "A2" and ws.auto_filter.ref.startswith("A1:J")
        data += [r for r in ws.iter_rows(min_row=2, values_only=True)]
    assert [r[3] for r in data] == ["TX1", "TX2", "TX3", "TX4", "TX5"]
    assert [r[9] for r in data] == [1.0, 2.0, 3.0, 4.0, 5.0]


def test_ringkasan_header_dan_total(tmp_path):
    accs = [_acc("110101", "A", opening=1.0, d=10.0, c=2.0, n=4),
            _acc("420102", "I", opening=0.0, d=1.0, c=7.0, n=3)]
    w = gl_export.GlXlsxWriter("summary", accs, "KONSOLIDASI", "2026-01-01", "2026-12-23")
    w.start()
    wb = _load(w.finish())
    assert wb.sheetnames == ["Ringkasan"]
    rows = list(wb["Ringkasan"].iter_rows(values_only=True))
    head = {r[0]: r[1] for r in rows[:6]}
    assert head["Cabang"] == "KONSOLIDASI" and head["Periode"] == "01-01-2026 s/d 23-12-2026"
    assert head["Jumlah Akun"] == 2 and head["Jumlah Baris Transaksi"] == 7
    assert "Waktu Cetak" in head
    total = rows[-1]
    assert total[0] == "TOTAL" and total[4] == 11.0 and total[5] == 9.0 and total[8] == 7


def test_blok_satu_akun_saldo_awal_baris_total_saldo_akhir():
    acc = _acc("420102", "I", opening=100.0, d=1.0, c=11.0, n=2)
    w = gl_export.GlXlsxWriter("block", [acc], "001", "2026-01-01", "2026-01-31")
    w.start()
    w.write_rows([_line("420102", 1, c=11.0, rb=111.0, desc="=HYPERLINK(1)"),
                  _line("420102", 2, d=1.0, rb=110.0)])
    wb = _load(w.finish())
    rows = [r for r in wb.worksheets[0].iter_rows(values_only=True)]
    flat = [r for r in rows if r and any(v is not None for v in r)]
    labels = [r[2] for r in flat if r[2] in ("Saldo Awal", "Total / Mutasi Bersih", "Saldo Akhir")]
    assert labels == ["Saldo Awal", "Total / Mutasi Bersih", "Saldo Akhir"]
    saldo_awal = next(r for r in flat if r[2] == "Saldo Awal")
    assert saldo_awal[7] == 100.0
    data = [r for r in flat if r[1] in ("TX1", "TX2")]
    assert [r[7] for r in data] == [111.0, 110.0]
    assert data[0][2] == "'=HYPERLINK(1)"  # safe_cell
    total = next(r for r in flat if r[2] == "Total / Mutasi Bersih")
    assert (total[5], total[6], total[7]) == (1.0, 11.0, 10.0)
    assert next(r for r in flat if r[2] == "Saldo Akhir")[7] == 110.0
    assert {r[0]: r[1] for r in flat[:6]}["Jumlah Baris Transaksi"] == 2


def test_blok_juga_dibagi_bila_melebihi_batas():
    acc = _acc("420102", "I", opening=0.0, c=3.0, n=3)
    w = gl_export.GlXlsxWriter("block", [acc], "001", "2026-01-01", "2026-01-31", sheet_rows=2)
    w.start()
    w.write_rows([_line("420102", i, c=1.0, rb=float(i)) for i in range(1, 4)])
    wb = _load(w.finish())
    assert wb.sheetnames == ["Buku Besar", "Buku Besar (2)"]
    assert w.rows_written == 3


@pytest.mark.parametrize("args,expected", [
    (("001", "2026-01-01", "2026-12-23", None, "xlsx"), "bukubesar-001-20260101-20261223.xlsx"),
    ((None, "2026-01-01", "2026-12-23", "420102", "xlsx"),
     "bukubesar-KONSOLIDASI-20260101-20261223-420102.xlsx"),
    (("001", "2026-01-01", "2026-12-23", None, "xlsx", True),
     "bukubesar-001-20260101-20261223-ringkasan.xlsx"),
    (('0"1', "2026-01-01", "2026-12-23", "4/2", "csv"), "bukubesar-01-20260101-20261223-42.csv"),
])
def test_nama_file(args, expected):
    assert gl_export.gl_filename(*args) == expected


# ── CSV ──────────────────────────────────────────────────────────────────────
def test_csv_format_bom_titik_koma_angka_tanggal_iso():
    head = gl_export.csv_header()
    body = gl_export.csv_rows([
        _line("420102", 5, d=1234567.5, rb=-0.1, desc="a;b \"c\""),
        _line("420102", 6, c=2.0, rb=1e12, desc="+cmd"),
    ])
    assert head.startswith("﻿Kode Akun;Nama Akun;Tanggal;No. Transaksi;Keterangan;")
    rows = list(csv.reader(io.StringIO(head[1:] + body), delimiter=";"))
    assert rows[0][-3:] == ["Debet", "Kredit", "Saldo Berjalan"]
    r1, r2 = rows[1], rows[2]
    assert r1[2] == "2026-01-05" and r1[4] == 'a;b "c"'
    assert (r1[7], r1[8], r1[9]) == ("1234567.50", "0.00", "-0.10")
    assert r2[9] == "1000000000000.00" and r2[4] == "'+cmd"


# ── Router export (sesi palsu) ───────────────────────────────────────────────
class _FakeSession:
    def __init__(self, accounts, batches):
        self.accounts = accounts
        self._batches = batches
        self.closed = 0

    @property
    def expected_rows(self):
        return sum(a["row_count"] for a in self.accounts)

    async def rows(self):
        for b in self._batches:
            yield b

    async def close(self):
        self.closed += 1


def _export(path, params, session):
    opened = AsyncMock(return_value=session)
    with patch("app.modules.finance.reports.router.dwh_health", new=AsyncMock(return_value=True)), \
         patch("app.modules.finance.reports.router.list_branches",
               new=AsyncMock(return_value=[{"code": "001", "name": "Pusat"}])), \
         patch(f"{_GL}.ExportSession.open", new=opened):
        r = _client().get(f"{BASE}/{path}", params=params)
    return r, opened


_P = {"begin": "2026-01-01", "end": "2026-12-23", "branch": "001"}


def test_export_xlsx_detail_datar_header_dan_isi():
    accs = [_acc("110101", "A", opening=0.0, d=3.0, n=3)]
    s = _FakeSession(accs, [[_line("110101", 1, d=1.0, rb=1.0)],
                            [_line("110101", 2, d=1.0, rb=2.0), _line("110101", 3, d=1.0, rb=3.0)]])
    r, opened = _export("export.xlsx", _P, s)
    assert r.status_code == 200, r.text
    assert r.headers["content-disposition"] == 'attachment; filename="bukubesar-001-20260101-20261223.xlsx"'
    assert r.headers["x-row-count"] == "3"
    assert opened.await_args.args == ("001", date(2026, 1, 1), date(2026, 12, 23), None)
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Ringkasan", "Detail"]
    assert wb["Detail"].max_row == 4 and s.closed >= 1


def test_export_xlsx_akun_blok_dan_ringkasan():
    acc = [_acc("420102", "I", opening=5.0, c=1.0, n=1)]
    s = _FakeSession(acc, [[_line("420102", 1, c=1.0, rb=6.0)]])
    r, _ = _export("export.xlsx", {**_P, "account": "420102"}, s)
    assert r.headers["content-disposition"].endswith('-20261223-420102.xlsx"')
    assert openpyxl.load_workbook(io.BytesIO(r.content)).sheetnames == ["Buku Besar"]

    s = _FakeSession(acc, [])
    r, _ = _export("export.xlsx", {**_P, "scope": "summary"}, s)
    assert r.headers["content-disposition"].endswith('-20261223-ringkasan.xlsx"')
    assert openpyxl.load_workbook(io.BytesIO(r.content)).sheetnames == ["Ringkasan"]


def test_export_xlsx_jumlah_baris_tidak_cocok_gagal():
    s = _FakeSession([_acc("110101", "A", n=2, d=2.0)], [[_line("110101", 1, d=1.0)]])
    r, _ = _export("export.xlsx", _P, s)
    assert r.status_code == 500


def test_export_csv_streaming_header_dan_baris():
    accs = [_acc("110101", "A", opening=0.0, d=2.0, n=2)]
    s = _FakeSession(accs, [[_line("110101", 1, d=1.0, rb=1.0)], [_line("110101", 2, d=1.0, rb=2.0)]])
    r, _ = _export("export.csv", {**_P, "branch": ""}, s)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert r.headers["content-disposition"] == \
        'attachment; filename="bukubesar-KONSOLIDASI-20260101-20261223.csv"'
    text = r.content.decode("utf-8")
    assert text.startswith("﻿")
    lines = text[1:].strip().split("\r\n")
    assert len(lines) == 3 and lines[2].endswith(";1.00;0.00;2.00")
    assert s.closed >= 1


@pytest.mark.parametrize("path,params", [
    ("export.xlsx", {"begin": "2026-02-30", "end": "2026-03-01"}),
    ("export.xlsx", {"begin": "2026-01-01", "end": "2026-03-01", "scope": "all"}),
    ("export.csv", {"begin": "2026-03-02", "end": "2026-03-01"}),
])
def test_export_422(path, params):
    r = _client().get(f"{BASE}/{path}", params=params)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_PARAM"


def test_export_db_down_503():
    with patch("app.modules.finance.reports.router.dwh_health", new=AsyncMock(return_value=False)):
        r = _client().get(f"{BASE}/export.csv", params=_P)
    assert r.status_code == 503
