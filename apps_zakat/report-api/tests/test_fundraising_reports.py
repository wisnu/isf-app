"""8 laporan penghimpunan (report-api): validasi param, scope cabang, authstatus 'T', ringkasan, CAP, xlsx.

DB di-mock: SQL + args yang dikirim ke DWH direkam dan diperiksa (tanpa Postgres).
"""
from __future__ import annotations

import io
from datetime import date
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.modules.fundraising import export as exp
from app.modules.fundraising import router as router_mod
from app.modules.fundraising import service as svc
from app.shared.errors import install_error_handling

BASE = "/api/fundraising/report"
D = {"date_from": "2026-01-01", "date_to": "2026-01-31"}

# (path, query wajib)
REPORTS = [
    ("donor-data", {}),
    ("top-donor", D),
    ("donor-transaction", D),
    ("collection-target", {"year": 2026}),
    ("hc-upload", {"batch_id": 7}),
    ("hc-recap", D),
    ("marketer-data", {"marketer_type": "I"}),
    ("marketer-target", {"year": 2026}),
]


def _generic_all(q, a):
    if "v_fund_collection_by_product" in q:
        return []
    return [{"product_id": 1, "product_name": "P", "target_amount": 1}]


@pytest.fixture
def db(monkeypatch):
    st = {"calls": [], "one": None, "all": None, "ping": True}

    async def fake_all(q, *a):
        st["calls"].append((q, a))
        h = st["all"]
        return h(q, a) if callable(h) else (h if h is not None else [])

    async def fake_one(q, *a):
        st["calls"].append((q, a))
        h = st["one"]
        if callable(h):
            return h(q, a)
        base = {"n": 0, "total_routine": 0, "total_non_routine": 0, "total": 0,
                "batch_id": 7, "batch_period_desc": "Batch Jan", "batch_date": "2026-01-31",
                "total_target": 0, "total_realization": 0}
        base.update(h or {})
        return base

    async def fake_ping():
        return st["ping"]

    monkeypatch.setattr(svc, "fetch_all_dwh", fake_all)
    monkeypatch.setattr(svc, "fetch_one_dwh", fake_one)
    monkeypatch.setattr(svc, "ping_dwh", fake_ping)
    return st


@pytest.fixture
def client(db):
    app = FastAPI()
    install_error_handling(app)
    app.include_router(router_mod.router, prefix="/api")
    return TestClient(app, raise_server_exceptions=True)


def _err(r):
    return r.json()["error"]["code"]


# ── validasi parameter ───────────────────────────────────────────────────────

@pytest.mark.parametrize("name", ["top-donor", "donor-transaction", "hc-recap"])
@pytest.mark.parametrize("suffix", ["", "/export.xlsx"])
def test_reversed_range_422(client, name, suffix):
    r = client.get(f"{BASE}/{name}{suffix}", params={"date_from": "2026-02-01", "date_to": "2026-01-01"})
    assert r.status_code == 422 and _err(r) == "VALIDATION_ERROR"


@pytest.mark.parametrize("name", ["top-donor", "donor-transaction", "hc-recap"])
@pytest.mark.parametrize("suffix", ["", "/export.xlsx"])
def test_range_over_366_days_422(client, name, suffix):
    r = client.get(f"{BASE}/{name}{suffix}", params={"date_from": "2026-01-01", "date_to": "2027-01-02"})
    assert r.status_code == 422 and _err(r) == "VALIDATION_ERROR"


@pytest.mark.parametrize("name", ["top-donor", "donor-transaction", "hc-recap"])
def test_range_exactly_366_days_ok(client, name):
    # 2027-01-01 → 366 hari inklusif
    r = client.get(f"{BASE}/{name}", params={"date_from": "2026-01-01", "date_to": "2027-01-01"})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("name", ["top-donor", "donor-transaction", "hc-recap", "collection-target", "hc-upload", "marketer-target"])
def test_required_params_missing_422(client, name):
    r = client.get(f"{BASE}/{name}")
    assert r.status_code == 422 and _err(r) == "VALIDATION_ERROR"


@pytest.mark.parametrize("name", ["collection-target", "marketer-target"])
@pytest.mark.parametrize("year", [1999, 2101])
def test_year_range_422(client, name, year):
    r = client.get(f"{BASE}/{name}", params={"year": year})
    assert r.status_code == 422 and _err(r) == "VALIDATION_ERROR"


def test_donor_type_allowlist(client, db):
    assert client.get(f"{BASE}/donor-data", params={"donor_type": "X"}).status_code == 422
    assert client.get(f"{BASE}/donor-data", params={"donor_type": "I"}).status_code == 200
    r = client.get(f"{BASE}/donor-data", params={"donor_type": "I' OR '1'='1"})
    assert r.status_code == 422
    assert all("OR '1'" not in q for q, _ in db["calls"])


def test_marketer_type_allowlist_and_required(client):
    assert client.get(f"{BASE}/marketer-data").status_code == 422
    assert client.get(f"{BASE}/marketer-data", params={"marketer_type": "Z"}).status_code == 422
    assert client.get(f"{BASE}/marketer-data", params={"marketer_type": "E"}).status_code == 200


@pytest.mark.parametrize("name,extra", [("donor-data", {}), ("marketer-data", {"marketer_type": "I"})])
def test_join_date_must_be_pair_and_ordered(client, name, extra):
    r = client.get(f"{BASE}/{name}", params={**extra, "join_date_from": "2026-01-01"})
    assert r.status_code == 422
    r = client.get(f"{BASE}/{name}", params={**extra, "join_date_from": "2026-02-01", "join_date_to": "2026-01-01"})
    assert r.status_code == 422
    r = client.get(f"{BASE}/{name}", params={**extra, "join_date_from": "2026-01-01", "join_date_to": "2026-02-01"})
    assert r.status_code == 200


@pytest.mark.parametrize("limit", [0, 1001, -5])
def test_top_donor_limit_bounds(client, limit):
    assert client.get(f"{BASE}/top-donor", params={**D, "limit": limit}).status_code == 422


def test_top_donor_limit_is_bind_param(client, db):
    assert client.get(f"{BASE}/top-donor", params={**D, "limit": 10}).status_code == 200
    q, a = db["calls"][-1]
    assert "rank <= $" in q and 10 in a


def test_hc_upload_invalid_tab_422(client):
    assert client.get(f"{BASE}/hc-upload", params={"batch_id": 7, "tab": "nope"}).status_code == 422


# ── scope cabang ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name,query", REPORTS)
def test_branch_filter_applied(client, db, name, query):
    db["all"] = _generic_all
    db["one"] = {"period_id": 1, "period_year": 2026, "period_code": "2026"}
    r = client.get(f"{BASE}/{name}", params={**query, "branch": "001"})
    assert r.status_code == 200, r.text
    scoped = [(q, a) for q, a in db["calls"] if "branch_code = $" in q]
    assert scoped, f"{name}: tidak ada query ter-scope cabang"
    for q, a in scoped:
        idx = int(q.split("branch_code = $")[1].split()[0].rstrip(")"))
        assert a[idx - 1] == "001"


@pytest.mark.parametrize("name,query", REPORTS)
def test_no_branch_means_all(client, db, name, query):
    db["one"] = {"period_id": 1, "period_year": 2026, "period_code": "2026"}
    db["all"] = _generic_all
    assert client.get(f"{BASE}/{name}", params=query).status_code == 200
    assert all("branch_code = $" not in q for q, _ in db["calls"])


def test_collection_target_branch_only_on_realization_not_target(client, db):
    db["one"] = {"period_id": 1, "period_year": 2026, "period_code": "2026"}
    db["all"] = lambda q, a: [{"product_id": 1, "product_name": "P", "target_amount": Decimal("100")}] \
        if "v_fund_collection_target" in q else []
    client.get(f"{BASE}/collection-target", params={"year": 2026, "branch": "002"})
    for q, a in db["calls"]:
        if "v_fund_collection_target" in q:
            assert "branch_code" not in q  # target global (Q8)
        if "v_fund_collection_by_product" in q:
            assert "branch_code = $" in q and "002" in a


def test_lookup_donors_scoped_and_escaped(client, db):
    r = client.get(f"{BASE}/lookup/donors", params={"q": "50%_x'; DROP TABLE", "branch": "001"})
    assert r.status_code == 200
    q, a = db["calls"][-1]
    assert "branch_code = $" in q and "001" in a
    assert "LIMIT 20" in q and "NOT is_default_donor" in q
    assert "DROP" not in q  # nilai user hanya lewat bind
    assert a[0] == "%50\\%\\_x'; DROP TABLE%"


def test_lookup_donors_min_2_chars(client):
    r = client.get(f"{BASE}/lookup/donors", params={"q": "a"})
    assert r.status_code == 422 and _err(r) == "VALIDATION_ERROR"


# ── authstatus 'T' ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("name", ["top-donor", "donor-transaction"])
@pytest.mark.parametrize("suffix", ["", "/export.xlsx"])
def test_posted_only_in_transaction_reports(client, db, name, suffix):
    client.get(f"{BASE}/{name}{suffix}", params=D)
    qs = [(q, a) for q, a in db["calls"] if "v_fund_donor_transaction" in q]
    assert qs
    for q, a in qs:
        assert "authstatus = $" in q and "T" in a


def test_collection_target_realization_posted_and_per_year(client, db):
    db["one"] = {"period_id": 1, "period_year": 2026, "period_code": "2026"}
    db["all"] = lambda q, a: [{"product_id": 1, "product_name": "P", "target_amount": 1}] \
        if "v_fund_collection_target" in q else []
    client.get(f"{BASE}/collection-target", params={"year": 2026})
    q, a = [c for c in db["calls"] if "v_fund_collection_by_product" in c[0]][-1]
    assert "year = $" in q and 2026 in a
    assert "authstatus = $" in q and "T" in a
    assert "SUM(signed_amount)" in q


def test_top_donor_excludes_default_donor_and_ranks(client, db):
    client.get(f"{BASE}/top-donor", params=D)
    q, _ = db["calls"][-1]
    assert "NOT is_default_donor" in q and "ROW_NUMBER()" in q and "ORDER BY rank" in q


# ── B3 ringkasan Rutin / Non Rutin ───────────────────────────────────────────

def test_donor_transaction_summary_routine_non_routine(client, db):
    db["one"] = {"n": 3, "total_routine": Decimal("300"), "total_non_routine": Decimal("50.5"), "total": Decimal("350.5")}
    db["all"] = [
        {"donor_no": "P1", "donor_name": "A", "work_identity_number": None, "transaction_date": "2026-01-05",
         "amount": Decimal("100"), "account_name": "Zakat", "donor_kind": "Rutin"},
    ]
    r = client.get(f"{BASE}/donor-transaction", params={**D, "donor_id": 5})
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["summary"] == {"total_routine": 300.0, "total_non_routine": 50.5, "total": 350.5}
    assert d["total"] == 3 and d["rows"][0]["donor_kind"] == "Rutin"
    sums = [q for q, _ in db["calls"] if "total_non_routine" in q][0]
    assert "FILTER (WHERE donor_group = 'R')" in sums and "IS DISTINCT FROM 'R'" in sums
    # kolom Jenis di detail
    detail = [q for q, a in db["calls"] if "donor_kind" in q and "LIMIT" in q][0]
    assert "CASE WHEN donor_group = 'R' THEN 'Rutin' ELSE 'Non Rutin' END" in detail
    assert "donor_id = $" in detail


def test_donor_transaction_amount_is_raw_not_signed(client, db):
    client.get(f"{BASE}/donor-transaction", params=D)
    q = [q for q, _ in db["calls"] if "donor_kind" in q][0]
    assert "signed_amount" not in q  # B3 jumlah mentah (Q3)


# ── B4 ───────────────────────────────────────────────────────────────────────

def test_collection_target_rows_and_totals(client, db):
    db["one"] = {"period_id": 1, "period_year": 2026, "period_code": "2026"}

    def all_h(q, a):
        if "v_fund_collection_target" in q:
            return [{"product_id": 1, "product_name": "Zakat", "target_amount": Decimal("1000")},
                    {"product_id": 2, "product_name": "Infaq", "target_amount": Decimal("0")}]
        return [{"product_id": 1, "realization_amount": Decimal("250")},
                {"product_id": 2, "realization_amount": Decimal("40")}]
    db["all"] = all_h
    r = client.get(f"{BASE}/collection-target", params={"year": 2026})
    d = r.json()["data"]
    assert d["rows"][0]["achievement_percent"] == 25.0
    assert d["rows"][1]["achievement_percent"] is None  # target 0
    assert d["summary"] == {"total_target": 1000.0, "total_realization": 290.0, "achievement_percent": 29.0}
    assert d["total"] == 2


def test_collection_target_no_period_404(client, db):
    db["one"] = lambda q, a: None
    r = client.get(f"{BASE}/collection-target", params={"year": 2031})
    assert r.status_code == 404 and _err(r) == "NOT_FOUND"
    assert "2031" in r.json()["error"]["message"]


# ── B5: 4 daftar ─────────────────────────────────────────────────────────────

def test_hc_upload_returns_four_lists(client, db):
    db["one"] = lambda q, a: ({"batch_id": 7, "batch_period_desc": "Jan", "batch_date": "2026-01-31"}
                              if "humancapitalbatch" in q else {"n": 2, "amount_zakat": 5})
    db["all"] = [{"donor_no": "P1"}]
    r = client.get(f"{BASE}/hc-upload", params={"batch_id": 7})
    d = r.json()["data"]
    assert set(svc.HC_TABS) <= set(d)
    for t in svc.HC_TABS:
        assert d[t]["rows"] == [{"donor_no": "P1"}] and d[t]["total"] == 2
    assert d["batch"]["batch_period_desc"] == "Jan" and d["summary"]["total"] == 5.0
    sqls = " ".join(q for q, _ in db["calls"])
    for frag in ("is_create_employee_data = 'T'", "amount_zakat < 0", "v_hc_passed_report", "DISTINCT ON (donor_no)"):
        assert frag in sqls


def test_hc_upload_single_tab_only(client, db):
    db["one"] = lambda q, a: ({"batch_id": 7, "batch_period_desc": "Jan", "batch_date": "2026-01-31"}
                              if "humancapitalbatch" in q else {"n": 9})
    r = client.get(f"{BASE}/hc-upload", params={"batch_id": 7, "tab": "not_yet_si", "page": 2})
    d = r.json()["data"]
    assert d["not_yet_si"]["total"] == 9 and d["donation_rows"] is None and d["new_donors"] is None
    q, a = db["calls"][-1]
    assert "v_hc_passed_report" in q and a[-1] == 25  # offset halaman 2


def test_hc_upload_batch_not_found_404(client, db):
    db["one"] = lambda q, a: None
    r = client.get(f"{BASE}/hc-upload", params={"batch_id": 999})
    assert r.status_code == 404 and _err(r) == "NOT_FOUND"


# ── B6: batas akhir inklusif ─────────────────────────────────────────────────

def test_hc_recap_end_date_inclusive(client, db):
    client.get(f"{BASE}/hc-recap", params={"date_from": "2026-01-01", "date_to": "2026-01-31"})
    q, a = db["calls"][-1]
    assert "batch_date < CAST($2 AS DATE) + INTERVAL '1 day'" in q
    assert a[0] == date(2026, 1, 1) and a[1] == date(2026, 1, 31)  # to_date inklusif (+1 hari di SQL)
    assert "GROUP BY donor_id, donor_no, donor_name, employee_number" in q


# ── DB tidak tersedia ────────────────────────────────────────────────────────

@pytest.mark.parametrize("name,query", [r for r in REPORTS if r[0] != "hc-upload"])
def test_db_unavailable_503(client, db, name, query):
    db["ping"] = False
    r = client.get(f"{BASE}/{name}", params=query)
    assert r.status_code == 503 and _err(r) == "DB_UNAVAILABLE"


# ── export: CAP + xlsx ───────────────────────────────────────────────────────

EXPORTS = [
    ("donor-data", {}), ("top-donor", D), ("donor-transaction", D),
    ("hc-recap", D), ("marketer-data", {"marketer_type": "I"}), ("marketer-target", {"year": 2026}),
]


@pytest.mark.parametrize("name,query", EXPORTS)
def test_export_too_large_422(client, db, name, query):
    db["one"] = {"n": svc.CAP + 1}
    r = client.get(f"{BASE}/{name}/export.xlsx", params=query)
    assert r.status_code == 422 and _err(r) == "REPORT_TOO_LARGE"
    assert not any("LIMIT 100000" in q for q, _ in db["calls"])  # belum menarik baris


def test_export_at_cap_allowed(client, db):
    db["one"] = {"n": svc.CAP}
    assert client.get(f"{BASE}/top-donor/export.xlsx", params=D).status_code == 200


def test_hc_upload_export_too_large_422(client, db):
    db["one"] = lambda q, a: ({"batch_id": 7, "batch_period_desc": "J", "batch_date": "2026-01-31"}
                              if "humancapitalbatch" in q else {"n": svc.CAP + 1})
    r = client.get(f"{BASE}/hc-upload/export.xlsx", params={"batch_id": 7})
    assert r.status_code == 422 and _err(r) == "REPORT_TOO_LARGE"


def _sheets(content: bytes):
    return load_workbook(io.BytesIO(content), read_only=False)


def test_donor_data_export_xlsx_and_formula_injection(client, db):
    db["one"] = {"n": 1}
    db["all"] = [{"donor_no": "P1", "donor_type_label": "Donatur Individu", "donor_name": "=HYPERLINK(\"http://x\",\"a\")",
                  "email": "+cmd|calc", "address_street": "@SUM(1)", "join_date": "2026-01-02"}]
    r = client.get(f"{BASE}/donor-data/export.xlsx")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert "attachment" in r.headers["content-disposition"] and ".xlsx" in r.headers["content-disposition"]
    wb = _sheets(r.content)
    assert wb.sheetnames == ["DataDonatur"]
    ws = wb["DataDonatur"]
    cells = {c.value for row in ws.iter_rows() for c in row if isinstance(c.value, str)}
    assert "'=HYPERLINK(\"http://x\",\"a\")" in cells and "'+cmd|calc" in cells and "'@SUM(1)" in cells
    assert not any(c.data_type == "f" for row in ws.iter_rows() for c in row)
    assert "02-01-2026" in cells  # tanggal ditampilkan DD-MM-YYYY
    hdr = [c.value for row in ws.iter_rows() for c in row]
    assert "JENIS DONATUR" in hdr and "TANGGAL BERGABUNG" in hdr


def test_donor_transaction_export_has_detail_and_rekap(client, db):
    db["one"] = {"n": 2, "total": Decimal("30"), "total_routine": Decimal("10"), "total_non_routine": Decimal("20")}
    db["all"] = [
        {"donor_no": "P1", "donor_name": "A", "work_identity_number": None, "transaction_date": "2026-01-05",
         "amount": Decimal("10"), "account_name": "Zakat", "donor_kind": "Rutin"},
        {"donor_no": "P1", "donor_name": "A", "work_identity_number": None, "transaction_date": "2026-01-06",
         "amount": Decimal("20"), "account_name": "Infaq", "donor_kind": "Non Rutin"},
    ]
    r = client.get(f"{BASE}/donor-transaction/export.xlsx", params=D)
    wb = _sheets(r.content)
    assert wb.sheetnames == ["Detail", "Rekap"]
    rekap = [[c.value for c in row] for row in wb["Rekap"].iter_rows()]
    assert any(30.0 in row for row in rekap)  # total per donor


def test_hc_upload_export_four_sheets(client, db):
    db["one"] = lambda q, a: ({"batch_id": 7, "batch_period_desc": "Jan", "batch_date": "2026-01-31"}
                              if "humancapitalbatch" in q else {"n": 1, "amount_zakat": 1})
    db["all"] = [{"donor_no": "P1", "donor_name": "=1+1", "employee_number": "E1", "amount_zakat": 1}]
    r = client.get(f"{BASE}/hc-upload/export.xlsx", params={"batch_id": 7})
    assert r.status_code == 200
    wb = _sheets(r.content)
    assert wb.sheetnames == ["DataDonasi", "DonaturBaru", "DonaturResign", "DonaturBelumSI"]
    assert "'=1+1" in {c.value for row in wb["DonaturBaru"].iter_rows() for c in row}


def test_collection_target_and_marketer_exports(client, db):
    db["one"] = {"period_id": 1, "period_year": 2026, "period_code": "2026", "n": 1,
                 "total_target": Decimal("5"), "total_realization": Decimal("2")}
    def all_h(q, a):
        if "v_fund_collection_target" in q:
            return [{"product_id": 1, "product_name": "Zakat", "target_amount": Decimal("5")}]
        if "v_fund_collection_by_product" in q:
            return []
        return [{"marketer_name": "M", "marketer_type_label": "Internal", "target_amount": 5, "realization_amount": 2}]
    db["all"] = all_h
    for name, q in (("collection-target", {"year": 2026}), ("marketer-target", {"year": 2026})):
        r = client.get(f"{BASE}/{name}/export.xlsx", params=q)
        assert r.status_code == 200, r.text
        assert _sheets(r.content).sheetnames == ["Target"]
    r = client.get(f"{BASE}/marketer-data/export.xlsx", params={"marketer_type": "E"})
    assert _sheets(r.content).sheetnames == ["DataMarketer"]


# ── builder langsung: safe_cell di semua kolom string ────────────────────────

def test_builders_sanitize_titles_and_cells():
    content = exp.build_top_donor_xlsx(
        [{"donor_no": "-1", "donor_name": "=evil()", "donor_type_label": "@x", "work_identity_number": "\tX", "total_donation": 5}],
        "=periode", "+cabang")
    ws = _sheets(content)["Detail"]
    values = {c.value for row in ws.iter_rows() for c in row if isinstance(c.value, str)}
    assert {"'=evil()", "'@x", "'-1", "'=periode", "'+cabang"} <= values
    assert not any(c.data_type == "f" for row in ws.iter_rows() for c in row)


def test_no_user_value_interpolated_into_sql(client, db):
    marker = "zz_marker_zz"
    client.get(f"{BASE}/lookup/donors", params={"q": marker})
    client.get(f"{BASE}/donor-data", params={"donor_type": "I", "branch": marker})
    client.get(f"{BASE}/marketer-data", params={"marketer_type": "I", "branch": marker})
    assert all(marker not in q for q, _ in db["calls"])
    assert any(marker in str(a) for _, a in db["calls"])


def test_lookup_hc_batches(client, db):
    db["all"] = [{"batch_id": 7, "batch_period_desc": "Jan", "batch_date": "2026-01-31"}]
    r = client.get(f"{BASE}/lookup/hc-batches")
    assert r.status_code == 200 and r.json()["data"][0]["batch_id"] == 7
    q, _ = db["calls"][-1]
    assert "ORDER BY transactiondate DESC" in q
