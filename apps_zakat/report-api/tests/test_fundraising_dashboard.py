"""Dashboard penghimpunan (report-api): fungsi murni, scope cabang terparameter, antrean, validasi router.

DB di-mock (tanpa Postgres): SQL + args yang dikirim ke DWH/business pool direkam dan diperiksa.
"""
from __future__ import annotations

import inspect
import re
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.fundraising.dashboard import router as router_mod
from app.modules.fundraising.dashboard import service as svc
from app.shared.errors import install_error_handling

BASE = "/api/fundraising/dashboard"


# ── fungsi murni ─────────────────────────────────────────────────────────────

def test_delta_pct_prev_zero_is_none():
    assert svc.delta_pct(100.0, 0.0) is None
    assert svc.delta_pct(80.0, 100.0) == -20.0
    assert svc.delta_pct(1031556272.28, 1243722967.67) == -17.06


def test_period_bounds_january_prev_is_december_last_year():
    b = svc.period_bounds(1, 2026)
    assert b["start"] == datetime(2026, 1, 1) and b["end"] == datetime(2026, 2, 1)
    assert b["prev_start"] == datetime(2025, 12, 1)
    assert b["ytd_start"] == datetime(2026, 1, 1)
    assert b["trend_start"] == datetime(2025, 2, 1)


def test_period_bounds_december_end_is_next_january():
    b = svc.period_bounds(12, 2026)
    assert b["end"] == datetime(2027, 1, 1) and b["prev_start"] == datetime(2026, 11, 1)


def test_resolve_period_defaults_to_current_month():
    from datetime import date
    today = date.today()
    assert svc.resolve_period(None, None) == (today.month, today.year)
    assert svc.resolve_period(3, 2025) == (3, 2025)


def test_trend_buckets_cross_year_empty_months_zero():
    pts = svc.build_trend_buckets(2, 2026, {(2025, 12): 600.0, (2026, 2): 5.5}, {}, None)
    assert len(pts) == 12
    assert [p.month for p in pts][0] == "2025-03" and pts[-1].month == "2026-02"
    assert [p.month for p in pts] == sorted(p.month for p in pts)
    by = {p.month: p.realized for p in pts}
    assert by["2025-12"] == 600.0 and by["2026-02"] == 5.5 and by["2026-01"] == 0.0
    assert all(p.target is None for p in pts)


def test_trend_target_is_year_target_div_12_across_years():
    pts = svc.build_trend_buckets(2, 2026, {}, {2025: 1200.0, 2026: 2400.0}, None)
    by = {p.month: p.target for p in pts}
    assert by["2025-12"] == 100.0 and by["2026-01"] == 200.0


def test_trend_target_hidden_when_branch_selected():
    pts = svc.build_trend_buckets(2, 2026, {}, {2026: 2400.0}, "001")
    assert all(p.target is None for p in pts)


def test_share_and_achievement_pct():
    assert svc.share_pct(25, 100) == 25.0 and svc.share_pct(5, 0) == 0.0
    assert svc.achievement_pct(150, 100) == 150.0  # tanpa cap
    assert svc.achievement_pct(10, 0) is None


@pytest.mark.parametrize("amount,prev,new,expected", [
    (10, 0, True, "new"), (10, 5, False, "up"), (5, 10, False, "down"),
    (10, 10, False, "same"), (10, 0, False, "up"), (10, 20, True, "new"),
])
def test_classify_donor_trend(amount, prev, new, expected):
    assert svc.classify_donor_trend(amount, prev, new) == expected


# ── DB mock ──────────────────────────────────────────────────────────────────

@pytest.fixture
def db(monkeypatch):
    st = {"calls": [], "one": None, "all": None, "ping": True, "biz_one": None, "biz_calls": []}

    async def fake_all(q, *a):
        st["calls"].append((q, a))
        h = st["all"]
        return h(q, a) if callable(h) else (h or [])

    async def fake_one(q, *a):
        st["calls"].append((q, a))
        h = st["one"]
        return h(q, a) if callable(h) else (h or {})

    async def fake_biz_one(q, *a):
        st["biz_calls"].append((q, a))
        h = st["biz_one"]
        if isinstance(h, Exception):
            raise h
        return h(q, a) if callable(h) else (h or {})

    async def fake_ping():
        return st["ping"]

    monkeypatch.setattr(svc, "fetch_all_dwh", fake_all)
    monkeypatch.setattr(svc, "fetch_one_dwh", fake_one)
    monkeypatch.setattr(svc, "fetch_one", fake_biz_one)
    monkeypatch.setattr(svc, "ping_dwh", fake_ping)
    monkeypatch.setattr(svc, "ping", fake_ping)
    return st


@pytest.fixture
def client(db):
    app = FastAPI()
    install_error_handling(app)
    app.include_router(router_mod.router, prefix="/api")
    return TestClient(app, raise_server_exceptions=True)


def _run(coro):
    import asyncio
    return asyncio.run(coro)


def _kpi_one(q, a):
    if "v_fund_collection_target" in q:
        return {"total": 0}
    if "v_fund_donor" in q and "COUNT(*)" in q:
        return {"total": 7}
    return {"realized": 200.0, "prev_realized": 100.0, "ytd_realized": 900.0, "trx_count": 4, "unique_donors": 3}


# ── kpis ─────────────────────────────────────────────────────────────────────

def test_kpis_values_and_target_unavailable_when_zero(db):
    db["one"] = _kpi_one
    out = _run(svc.get_kpis(10, 2026, None))
    assert out["realized"] == {"amount": 200.0, "prev_amount": 100.0, "delta_pct": 100.0}
    assert out["transactions"] == {"count": 4, "unique_donors": 3, "average_amount": 50.0}
    assert out["new_donors"]["count"] == 7
    assert out["target"]["available"] is False and out["target"]["achievement_pct"] is None
    assert out["branch"] is None


def test_kpis_target_available_all_branches_with_target(db):
    db["one"] = lambda q, a: {"total": 1000} if "v_fund_collection_target" in q else _kpi_one(q, a)
    out = _run(svc.get_kpis(10, 2026, None))
    assert out["target"] == {"available": True, "year_target": 1000.0, "ytd_realized": 900.0, "achievement_pct": 90.0}


def test_kpis_target_unavailable_when_branch_selected(db):
    db["one"] = lambda q, a: {"total": 1000} if "v_fund_collection_target" in q else _kpi_one(q, a)
    out = _run(svc.get_kpis(10, 2026, "001"))
    assert out["target"]["available"] is False and out["target"]["achievement_pct"] is None
    # Target global tidak boleh bocor ke respons ter-scope cabang (security review MEDIUM).
    assert out["target"]["year_target"] is None
    assert not any("v_fund_collection_target" in q for q, _ in db["calls"])
    assert out["branch"] == "001"


def test_kpis_zero_count_average_zero_and_prev_zero_delta_none(db):
    db["one"] = lambda q, a: ({"total": 0} if "v_fund_" in q else
                              {"realized": 0, "prev_realized": 0, "ytd_realized": 0, "trx_count": 0, "unique_donors": 0})
    out = _run(svc.get_kpis(12, 2026, None))
    assert out["transactions"]["average_amount"] == 0.0 and out["realized"]["delta_pct"] is None


def test_kpis_branch_is_parameter_not_in_sql(db):
    db["one"] = _kpi_one
    _run(svc.get_kpis(10, 2026, "001"))
    for q, a in db["calls"]:
        if "agg_collection_daily_meta" in q or "v_fund_collection_target" in q:
            continue
        if "FROM dwh.v_collection" in q or "FROM dwh.agg_collection_daily" in q:
            assert re.search(r"branch_code = \$\d+", q) and a[-1] == "001"
        elif "FROM dwh.v_fund_donor" in q:
            assert "branch_code = $3" in q and a[-1] == "001"
        assert "'001'" not in q


def test_kpis_no_branch_no_branch_clause(db):
    db["one"] = _kpi_one
    _run(svc.get_kpis(10, 2026, None))
    for q, a in db["calls"]:
        assert "branch_code = $" not in q and None not in a


def test_kpis_excludes_default_donor_and_posted_only(db):
    db["one"] = _kpi_one
    _run(svc.get_kpis(10, 2026, None))
    sqls = [q for q, _ in db["calls"]]
    assert any("is_default_donor" in q and "NOT IN" in q for q in sqls)
    assert any("NOT is_default_donor" in q for q in sqls)
    assert all("authstatus = 'T'" in q for q in sqls if "v_collection" in q)


def test_db_unavailable_returns_none(db):
    db["ping"] = False
    for coro in (svc.get_kpis(10, 2026, None), svc.get_trend(10, 2026, None),
                 svc.get_composition(10, 2026, None), svc.get_top_donors(10, 2026, None),
                 svc.get_queue(None, True, True, True)):
        assert _run(coro) is None


# ── trend / composition / top donors ─────────────────────────────────────────

def test_trend_12_points_and_branch_param(db):
    db["all"] = lambda q, a: ([{"y": 2026, "m": 10, "realized": 50.0}] if "v_collection" in q
                              else [{"y": 2026, "total": 1200}])
    out = _run(svc.get_trend(10, 2026, "001"))
    assert len(out["points"]) == 12 and out["points"][-1]["month"] == "2026-10"
    assert out["points"][-1]["realized"] == 50.0
    assert out["target_available"] is False  # cabang terpilih (D6)
    q, a = next(c for c in db["calls"] if "v_collection" in c[0])
    assert "branch_code = $3" in q and a[-1] == "001"


def test_trend_target_available_all_branches(db):
    db["all"] = lambda q, a: [] if "v_collection" in q else [{"y": 2026, "total": 1200}]
    out = _run(svc.get_trend(10, 2026, None))
    assert out["target_available"] is True and out["points"][-1]["target"] == 100.0


def test_composition_labels_shares_and_negative_kept(db):
    db["all"] = [{"fund_entity": 1, "amount": 75.0}, {"fund_entity": 2, "amount": 25.0},
                 {"fund_entity": 9, "amount": -5.0}]
    out = _run(svc.get_composition(10, 2026, None))
    assert out["total"] == 95.0
    labels = {i["fund_entity"]: i["label"] for i in out["items"]}
    assert labels == {1: "Zakat", 2: "Infaq", 9: "Lainnya"}
    assert out["items"][2]["amount"] == -5.0
    assert abs(sum(i["amount"] for i in out["items"]) - out["total"]) < 0.01


def test_top_donors_trend_rank_and_branch_param(db):
    db["all"] = [
        {"donor_id": 5, "donor_name": "A", "donor_type": "I", "amount": 90, "trx_count": 2, "prev_amount": 0, "is_new": True},
        {"donor_id": 6, "donor_name": "B", "donor_type": "C", "amount": 80, "trx_count": 1, "prev_amount": 100, "is_new": False},
        {"donor_id": 7, "donor_name": "C", "donor_type": "I", "amount": 70, "trx_count": 1, "prev_amount": 0, "is_new": False},
    ]
    out = _run(svc.get_top_donors(10, 2026, "002", 5))
    assert [(i["rank"], i["trend"]) for i in out["items"]] == [(1, "new"), (2, "down"), (3, "up")]
    q, a = db["calls"][0]
    assert q.count("branch_code = $7") == 2 and a[-1] == "002" and a[2] == 5
    assert "NOT d.is_default_donor" in q and "c.donorid ASC" in q and "'002'" not in q


def test_top_donors_no_branch_binds_exactly_six_params(db):
    _run(svc.get_top_donors(10, 2026, None, 10))
    q, a = db["calls"][0]
    assert len(a) == 6 and "$7" not in q


def test_top_donors_limit_clamped(db):
    _run(svc.get_top_donors(10, 2026, None, 99))
    assert db["calls"][0][1][2] == 10


# ── queue ────────────────────────────────────────────────────────────────────

def test_queue_sources_without_flag_are_null_and_not_queried(db):
    out = _run(svc.get_queue(None, include_submissions=False, include_batches=False,
                             include_donation_confirm=True))
    assert out["submissions"] is None and out["batches"] is None
    assert out["donation_confirm"]["unconfirmed"] == 0
    assert len(db["biz_calls"]) == 1 and "transaction.transaction" in db["biz_calls"][0][0]


def test_queue_values_and_branch_parameter(db):
    def h(q, a):
        if "otorisasi.submission" in q:
            return {"pending": 3, "processing": 1}
        if "batchupload" in q:
            return {"pending": 1, "processing": 2, "failed": 4}
        return {"total": 9}
    db["biz_one"] = h
    out = _run(svc.get_queue("001", True, True, True))
    assert out["submissions"] == {"pending": 3, "processing": 1,
                                  "link_menu_key": "finance.monitoring.authorization", "error": False}
    assert out["batches"]["failed"] == 4 and out["donation_confirm"]["unconfirmed"] == 9
    assert out["branch"] == "001"
    for q, a in db["biz_calls"]:
        assert a == ("001",) and "$1" in q and "'001'" not in q


def test_queue_one_source_failure_is_isolated(db):
    def h(q, a):
        if "batchupload" in q:
            raise RuntimeError("permission denied for table batchupload")
        return {"pending": 2, "processing": 0, "total": 5}
    db["biz_one"] = h
    out = _run(svc.get_queue(None, True, True, True))
    assert out["batches"]["error"] is True and out["batches"]["pending"] is None
    assert out["submissions"]["pending"] == 2 and out["submissions"]["error"] is False
    assert out["donation_confirm"]["unconfirmed"] == 5
    assert "permission denied" not in str(out)  # detail error tidak bocor


# ── router ───────────────────────────────────────────────────────────────────

def _err(r):
    return r.json()["error"]["code"]


@pytest.mark.parametrize("path,params", [
    ("kpis", {"month": 13}), ("kpis", {"month": 0}), ("trend", {"year": "abc"}),
    ("trend", {"year": 1800}), ("composition", {"branch": "bad!"}),
    ("kpis", {"branch": "1' OR 1=1"}), ("top-donors", {"limit": 11}), ("top-donors", {"limit": 0}),
    ("queue", {"branch": "a" * 21}),
])
def test_invalid_params_422(client, path, params):
    r = client.get(f"{BASE}/{path}", params=params)
    assert r.status_code == 422 and _err(r) == "VALIDATION_ERROR"


@pytest.mark.parametrize("path", ["kpis", "trend", "composition", "top-donors", "queue"])
def test_endpoints_ok_envelope_and_503_when_db_down(client, db, path):
    db["one"] = _kpi_one
    r = client.get(f"{BASE}/{path}", params={"month": 10, "year": 2026})
    assert r.status_code == 200 and "data" in r.json() and "meta" in r.json()
    db["ping"] = False
    r = client.get(f"{BASE}/{path}", params={"month": 10, "year": 2026})
    assert r.status_code == 503 and _err(r) == "DB_UNAVAILABLE"


def test_queue_router_passes_flags(client, db):
    r = client.get(f"{BASE}/queue", params={"include_batches": 1})
    d = r.json()["data"]
    assert d["submissions"] is None and d["donation_confirm"] is None and d["batches"] is not None


def test_valid_branch_forwarded_as_arg(client, db):
    client.get(f"{BASE}/composition", params={"month": 10, "year": 2026, "branch": "001"})
    q, a = next(c for c in db["calls"] if "v_collection" in c[0])
    assert a[-1] == "001"


# ── statis: tanpa `::` dan tanpa interpolasi input user ───────────────────────

def test_sql_has_no_double_colon_cast_and_only_constant_fstrings():
    src = inspect.getsource(svc)
    code_sql = re.findall(r'"""(.*?)"""', src, flags=re.S)
    assert code_sql
    for s in code_sql:
        assert "::" not in s
        # satu-satunya interpolasi: konstanta kode (clause cabang / POSTED / filter default donor)
        for expr in re.findall(r"\{([^}]*)\}", s):
            assert expr in {"clause", "dclause", "POSTED", "_NOT_DEFAULT_DONOR", "source",
                            "n", "n + 1", "n + 2"}, expr


# ── hybrid: ringkasan harian + live (Addendum A) ─────────────────────────────

from datetime import date as _date  # noqa: E402

CUTOFF = _date(2026, 10, 15)
AS_OF = datetime(2026, 12, 16, 4, 30, 20)


def _with_meta(inner, cutoff=CUTOFF, as_of=AS_OF):
    """Handler `one`: baris meta untuk query meta, selain itu delegasi ke `inner`."""
    def h(q, a):
        if "agg_collection_daily_meta" in q:
            return {"cutoff_date": cutoff, "refreshed_at": as_of}
        return inner(q, a)
    return h


def _source_sql(db, marker="UNION ALL"):
    return next((q, a) for q, a in db["calls"] if marker in q)


def test_split_range_cutoff_inside_range():
    s, e = datetime(2026, 1, 1), datetime(2026, 11, 1)
    agg, live = svc.split_range(s, e, datetime(2026, 10, 15))
    assert agg == (s, datetime(2026, 10, 15)) and live == (datetime(2026, 10, 15), e)


def test_split_range_cutoff_after_range_is_agg_only_and_before_is_live_only():
    s, e = datetime(2026, 1, 1), datetime(2026, 11, 1)
    assert svc.split_range(s, e, datetime(2026, 12, 16)) == ((s, e), None)
    assert svc.split_range(s, e, datetime(2025, 12, 1)) == (None, (s, e))
    assert svc.split_range(s, e, s) == (None, (s, e))
    assert svc.split_range(s, e, None) == (None, (s, e))


def test_kpis_hybrid_cutoff_mid_range_uses_both_sources_with_split_bounds(db):
    db["one"] = _with_meta(_kpi_one)
    out = _run(svc.get_kpis(10, 2026, None))
    q, a = _source_sql(db)
    assert "dwh.agg_collection_daily WHERE actual_date >= $5 AND actual_date < $6" in q
    assert "dwh.v_collection WHERE authstatus = 'T' AND actualdate >= $7 AND actualdate < $8" in q
    # scan mulai = 1 Jan (YTD), agg s.d. cutoff, live dari cutoff s.d. akhir bulan
    assert a[4:] == (_date(2026, 1, 1), _date(2026, 10, 15), datetime(2026, 10, 15), datetime(2026, 11, 1))
    assert out["data_as_of"] == AS_OF.isoformat()
    assert out["realized"]["amount"] == 200.0  # nilai dari hasil query, bukan dihitung ulang


def test_kpis_counts_query_is_live_month_only_not_ytd(db):
    db["one"] = _with_meta(_kpi_one)
    _run(svc.get_kpis(10, 2026, None))
    q, a = next(c for c in db["calls"] if "COUNT(DISTINCT transactionno)" in c[0])
    assert "dwh.v_collection" in q and "agg_collection_daily" not in q
    assert a == (datetime(2026, 10, 1), datetime(2026, 11, 1))


def test_kpis_meta_empty_falls_back_to_full_live(db):
    db["one"] = _kpi_one  # meta query dijawab dict tanpa cutoff_date → fallback
    out = _run(svc.get_kpis(10, 2026, None))
    q, a = _source_sql(db, "FROM (")
    assert "agg_collection_daily WHERE" not in q and "dwh.v_collection" in q
    assert a[4:] == (datetime(2026, 1, 1), datetime(2026, 11, 1))
    assert out["data_as_of"] is None


def test_meta_table_missing_falls_back_not_error(db, monkeypatch):
    async def fake_one(q, *a):
        db["calls"].append((q, a))
        if "agg_collection_daily_meta" in q:
            raise RuntimeError('relation "dwh.agg_collection_daily_meta" does not exist')
        return _kpi_one(q, a)
    monkeypatch.setattr(svc, "fetch_one_dwh", fake_one)
    out = _run(svc.get_kpis(10, 2026, None))
    assert out["data_as_of"] is None and out["realized"]["amount"] == 200.0
    assert not any("agg_collection_daily WHERE" in q for q, _ in db["calls"])


def test_hybrid_branch_is_bind_parameter_in_both_halves(db):
    db["one"] = _with_meta(_kpi_one)
    _run(svc.get_kpis(10, 2026, "001"))
    q, a = _source_sql(db)
    assert q.count("branch_code = $") == 2 and "'001'" not in q
    assert a.count("001") == 2
    assert re.search(r"agg_collection_daily WHERE actual_date >= \$5 AND actual_date < \$6 AND branch_code = \$7", q)
    assert re.search(r"actualdate >= \$8 AND actualdate < \$9 AND branch_code = \$10", q)


def test_hybrid_no_branch_no_branch_param(db):
    db["one"] = _with_meta(_kpi_one)
    _run(svc.get_kpis(10, 2026, None))
    q, a = _source_sql(db)
    assert "branch_code = $" not in q and None not in a


def test_trend_hybrid_split_and_data_as_of(db):
    db["one"] = _with_meta(lambda q, a: {})
    db["all"] = lambda q, a: ([{"y": 2026, "m": 10, "realized": 50.0}] if "src" in q else [{"y": 2026, "total": 0}])
    out = _run(svc.get_trend(10, 2026, None))
    q, a = next(c for c in db["calls"] if "GROUP BY 1, 2" in c[0])
    assert "agg_collection_daily" in q and "v_collection" in q
    assert a == (_date(2025, 11, 1), CUTOFF, datetime(2026, 10, 15), datetime(2026, 11, 1))
    assert len(out["points"]) == 12 and out["points"][-1]["realized"] == 50.0
    assert out["data_as_of"] == AS_OF.isoformat()


def test_composition_hybrid_agg_only_when_cutoff_after_range(db):
    db["one"] = _with_meta(lambda q, a: {}, cutoff=_date(2026, 12, 16))
    db["all"] = [{"fund_entity": 1, "amount": 10.0}]
    out = _run(svc.get_composition(10, 2026, None))
    q, a = _source_sql(db, "FROM (")
    assert "agg_collection_daily WHERE" in q and "v_collection" not in q
    assert a == (_date(2026, 10, 1), _date(2026, 11, 1))
    assert out["total"] == 10.0 and out["data_as_of"] == AS_OF.isoformat()


def test_composition_meta_empty_fallback_full_live(db):
    db["all"] = [{"fund_entity": 2, "amount": 5.0}]
    out = _run(svc.get_composition(10, 2026, None))
    q, _ = _source_sql(db, "FROM (")
    assert "agg_collection_daily WHERE" not in q and "COALESCE(fund_entity, 0)" in q
    assert out["data_as_of"] is None


def test_data_as_of_present_in_router_response(client, db):
    db["one"] = _with_meta(_kpi_one)
    d = client.get(f"{BASE}/kpis", params={"month": 10, "year": 2026}).json()["data"]
    assert d["data_as_of"] == AS_OF.isoformat()


def test_top_donors_and_queue_unchanged_do_not_read_agg(db):
    _run(svc.get_top_donors(10, 2026, None, 5))
    _run(svc.get_queue(None, True, True, True))
    assert not any("agg_collection_daily" in q for q, _ in db["calls"] + db["biz_calls"])


def test_service_module_has_no_double_colon_anywhere():
    assert "::" not in inspect.getsource(svc)
