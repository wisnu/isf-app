"""BFF dashboard penghimpunan: 401, MENU_DENIED, gate berlapis top-donors (D7), flag antrean per menu (D8),
scope cabang (single dipaksa / all opsional), allowlist param, 422.

Tanpa Postgres / report-api: router asli dipasang di app kecil; pemanggilan report-api di-monkeypatch.
"""

from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.modules.fundraising import dashboard as dash_mod
from app.services import auth as auth_mod
from app.services.auth import establish_session, register_exception_handlers

CSRF_HEADERS = {"X-Requested-With": "XMLHttpRequest"}
BASE = "/api/fundraising/dashboard"
ENDPOINTS = ["kpis", "trend", "composition", "top-donors", "queue"]
PERIOD = {"month": "10", "year": "2026"}

SINGLE = {"user_id": "RAIS", "roles": ["PHP"], "branch_access": "single", "primary_branch": "001"}
ALL = {"user_id": "HADI", "roles": ["PHP"], "branch_access": "all", "primary_branch": "001"}


class _Resp:
    status_code = 200

    def json(self):
        return {"data": {"branch": None}, "meta": {"request_id": "r"}}


class _FakeDB:
    session_version = 0

    async def get_user_by_id(self, user_id):
        return {"id": user_id, "username": user_id, "session_version": 0}

    async def get_menus_by_roles(self, roles):
        return []


@pytest.fixture
def calls(monkeypatch):
    rec: list[dict] = []
    state = {"exc": None, "resp": _Resp()}

    async def fake_get(path, params=None):
        rec.append({"path": path, "params": dict(params or {})})
        if state["exc"]:
            raise state["exc"]
        return state["resp"]

    monkeypatch.setattr(dash_mod, "get_report_api", fake_get)
    monkeypatch.setattr(auth_mod, "menus_allow", lambda *a, **k: True)
    auth_mod.invalidate_menu_cache()
    yield type("Calls", (), {"rec": rec, "state": state})
    auth_mod.invalidate_menu_cache()


def _client(session: dict | None) -> TestClient:
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    register_exception_handlers(app)
    app.state.auth_db = _FakeDB()
    app.state.audit = None

    @app.post("/__login")
    async def _login(request: Request):
        s = await request.json()
        primary = s.get("primary_branch")
        profile = {
            "roles": [{"role_id": r} for r in s.get("roles") or []],
            "branches": [{"branch_code": primary, "is_primary": True}] if primary else [],
            "primary_branch": primary,
            "branch_access": s.get("branch_access", "single"),
            "menus": [],
        }

        class _Ident:
            async def fetch_profile(self, key):
                return profile

        request.app.state.identity_client = _Ident()
        establish_session(
            request, user_id=s["user_id"], identity_key=s["user_id"], profile=profile,
            session_version=0, active_tenant_id=None,
        )
        return {"ok": True}

    app.include_router(dash_mod.router)
    c = TestClient(app, headers=CSRF_HEADERS)
    if session is not None:
        assert c.post("/__login", json=session).status_code == 200
    return c


def _gate(monkeypatch, allowed: set[str]):
    seen: list[str] = []

    def allow(menus, key, action):
        seen.append(key)
        return key in allowed
    monkeypatch.setattr(auth_mod, "menus_allow", allow)
    return seen


# ── 401 / 403 ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name", ENDPOINTS)
def test_unauthenticated_401(calls, name):
    assert _client(None).get(f"{BASE}/{name}", params=PERIOD).status_code == 401
    assert calls.rec == []


@pytest.mark.parametrize("name", ENDPOINTS)
def test_without_dashboard_menu_403(calls, monkeypatch, name):
    _gate(monkeypatch, {"fundraising.report.top-donor"})
    r = _client(SINGLE).get(f"{BASE}/{name}", params=PERIOD)
    assert r.status_code == 403 and r.json()["error"]["code"] == "MENU_DENIED"
    assert calls.rec == []


def test_top_donors_needs_both_menus(calls, monkeypatch):
    c = _client(SINGLE)
    _gate(monkeypatch, {"dashboard.collection"})
    r = c.get(f"{BASE}/top-donors", params=PERIOD)
    assert r.status_code == 403 and "fundraising.report.top-donor" in r.json()["error"]["message"]
    assert calls.rec == []
    _gate(monkeypatch, {"fundraising.report.top-donor"})
    assert c.get(f"{BASE}/top-donors", params=PERIOD).status_code == 403
    _gate(monkeypatch, {"dashboard.collection", "fundraising.report.top-donor"})
    assert c.get(f"{BASE}/top-donors", params=PERIOD).status_code == 200
    assert calls.rec[-1]["path"] == "/api/fundraising/dashboard/top-donors"


def test_other_endpoints_do_not_require_top_donor_menu(calls, monkeypatch):
    _gate(monkeypatch, {"dashboard.collection"})
    c = _client(SINGLE)
    for name in ("kpis", "trend", "composition", "queue"):
        assert c.get(f"{BASE}/{name}", params=PERIOD).status_code == 200, name


# ── scope cabang ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name", ENDPOINTS)
def test_single_branch_forced_to_primary(calls, name):
    c = _client(SINGLE)
    assert c.get(f"{BASE}/{name}", params=PERIOD).status_code == 200
    assert calls.rec[-1]["params"]["branch"] == "001"
    assert c.get(f"{BASE}/{name}", params={**PERIOD, "branch": "001"}).status_code == 200
    assert c.get(f"{BASE}/{name}", params={**PERIOD, "branch": "ALL"}).status_code == 200
    assert calls.rec[-1]["params"]["branch"] == "001"  # ALL tidak membuka seluruh cabang


@pytest.mark.parametrize("name", ENDPOINTS)
def test_single_branch_other_branch_denied(calls, name):
    r = _client(SINGLE).get(f"{BASE}/{name}", params={**PERIOD, "branch": "002"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "BRANCH_DENIED"
    assert calls.rec == []


def test_single_without_primary_denied(calls):
    r = _client({**SINGLE, "primary_branch": None}).get(f"{BASE}/kpis", params=PERIOD)
    assert r.status_code == 403 and r.json()["error"]["code"] == "BRANCH_DENIED"


@pytest.mark.parametrize("name", ENDPOINTS)
def test_all_access_scoping(calls, name):
    c = _client(ALL)
    assert c.get(f"{BASE}/{name}", params=PERIOD).status_code == 200
    assert "branch" not in calls.rec[-1]["params"]
    assert c.get(f"{BASE}/{name}", params={**PERIOD, "branch": "ALL"}).status_code == 200
    assert "branch" not in calls.rec[-1]["params"]
    assert c.get(f"{BASE}/{name}", params={**PERIOD, "branch": "002"}).status_code == 200
    assert calls.rec[-1]["params"]["branch"] == "002"


@pytest.mark.parametrize("bad", ["bad!", "1' OR 1=1", "a" * 21, "../x"])
def test_invalid_branch_422_for_all_access(calls, bad):
    r = _client(ALL).get(f"{BASE}/kpis", params={**PERIOD, "branch": bad})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert calls.rec == []


# ── allowlist param & validasi ───────────────────────────────────────────────

def test_unknown_params_dropped(calls):
    _client(ALL).get(f"{BASE}/kpis", params={**PERIOD, "evil": "1", "limit": "5", "include_submissions": "1"})
    assert calls.rec[-1]["params"] == {"month": 10, "year": 2026}


def test_top_donors_forwards_limit_only_there(calls):
    c = _client(ALL)
    c.get(f"{BASE}/top-donors", params={**PERIOD, "limit": "5", "evil": "x"})
    assert calls.rec[-1]["params"] == {"month": 10, "year": 2026, "limit": 5}


@pytest.mark.parametrize("name,params", [
    ("kpis", {"month": "13"}), ("kpis", {"month": "0"}), ("trend", {"year": "abc"}),
    ("composition", {"year": "1800"}), ("top-donors", {"limit": "11"}), ("top-donors", {"limit": "0"}),
])
def test_invalid_params_422(calls, name, params):
    r = _client(ALL).get(f"{BASE}/{name}", params=params)
    assert r.status_code == 422
    assert calls.rec == []


# ── queue: flag per sumber dari menu (D8) ────────────────────────────────────

def test_queue_flags_follow_menu_and_ignore_client_flags(calls, monkeypatch):
    _gate(monkeypatch, {"dashboard.collection", "fundraising.donation.confirm"})  # profil PHP
    _client(ALL).get(f"{BASE}/queue", params={"include_submissions": "1", "include_batches": "1"})
    p = calls.rec[-1]["params"]
    assert p == {"include_donation_confirm": 1}
    assert calls.rec[-1]["path"] == "/api/fundraising/dashboard/queue"


def test_queue_all_sources_when_all_menus(calls):
    _client(SINGLE).get(f"{BASE}/queue")
    assert calls.rec[-1]["params"] == {
        "branch": "001", "include_submissions": 1, "include_batches": 1, "include_donation_confirm": 1,
    }


def test_queue_finance_profile_gets_submissions_and_batches_only(calls, monkeypatch):
    _gate(monkeypatch, {"dashboard.collection", "finance.monitoring.authorization",
                        "finance.upload.collection.approve"})
    _client(ALL).get(f"{BASE}/queue")
    assert calls.rec[-1]["params"] == {"include_submissions": 1, "include_batches": 1}


# ── proxy error handling ─────────────────────────────────────────────────────

def test_timeout_504_and_upstream_502(calls):
    c = _client(ALL)
    calls.state["exc"] = httpx.ReadTimeout("slow")
    r = c.get(f"{BASE}/kpis", params=PERIOD)
    assert r.status_code == 504 and r.json()["error"]["code"] == "UPSTREAM_TIMEOUT"
    calls.state["exc"] = httpx.ConnectError("secret-host:8010 down")
    r = c.get(f"{BASE}/kpis", params=PERIOD)
    assert r.status_code == 502 and r.json()["error"]["code"] == "UPSTREAM_ERROR"
    assert "secret-host" not in r.text


def test_non_json_upstream_masked(calls):
    class Bad:
        status_code = 500

        def json(self):
            raise ValueError("<html>stack</html>")

    calls.state["resp"] = Bad()
    r = _client(ALL).get(f"{BASE}/kpis", params=PERIOD)
    assert r.status_code == 500 and r.json()["error"]["code"] == "UPSTREAM_ERROR"
    assert "stack" not in r.text


def test_upstream_status_and_body_passthrough(calls):
    class R503(_Resp):
        status_code = 503

        def json(self):
            return {"error": {"code": "DB_UNAVAILABLE", "message": "x", "details": None}, "meta": {}}

    calls.state["resp"] = R503()
    r = _client(ALL).get(f"{BASE}/kpis", params=PERIOD)
    assert r.status_code == 503 and r.json()["error"]["code"] == "DB_UNAVAILABLE"


# ── hc-status (Addendum B) ───────────────────────────────────────────────────

def test_hc_status_unauthenticated_401(calls):
    assert _client(None).get(f"{BASE}/hc-status", params={"year": "2026"}).status_code == 401
    assert calls.rec == []


def test_hc_status_without_dashboard_menu_403(calls, monkeypatch):
    _gate(monkeypatch, set())
    r = _client(ALL).get(f"{BASE}/hc-status", params={"year": "2026"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "MENU_DENIED"
    assert calls.rec == []


def test_hc_status_allowed_with_finance_dashboard_only(calls, monkeypatch):
    # Operator upload HC (ACC/KEU) hanya punya dashboard.finance.
    _gate(monkeypatch, {"dashboard.finance"})
    r = _client(ALL).get(f"{BASE}/hc-status", params={"year": "2026"})
    assert r.status_code == 200
    assert calls.rec[-1]["path"] == "/api/fundraising/dashboard/hc-status"


def test_hc_status_allowed_with_overview_dashboard_only(calls, monkeypatch):
    _gate(monkeypatch, {"dashboard.overview"})
    r = _client(ALL).get(f"{BASE}/hc-status", params={"year": "2026"})
    assert r.status_code == 200
    assert calls.rec[-1]["path"] == "/api/fundraising/dashboard/hc-status"


@pytest.mark.parametrize("menu", ["dashboard.finance", "dashboard.overview"])
def test_finance_dashboard_menu_does_not_open_other_endpoints(calls, monkeypatch, menu):
    _gate(monkeypatch, {menu})
    for ep in ("kpis", "trend", "composition", "queue"):
        r = _client(ALL).get(f"{BASE}/{ep}", params={"month": "10", "year": "2026"})
        assert r.status_code == 403, ep
    assert calls.rec == []


def test_hc_status_single_branch_gets_amounts_flag(calls):
    _client(SINGLE).get(f"{BASE}/hc-status", params={"year": "2026"})
    assert calls.rec[-1]["path"] == "/api/fundraising/dashboard/hc-status"
    assert calls.rec[-1]["params"] == {"year": 2026, "include_amounts": 1}


def test_hc_status_all_branch_gets_amounts_flag(calls):
    _client(ALL).get(f"{BASE}/hc-status", params={"year": "2026"})
    assert calls.rec[-1]["params"] == {"year": 2026, "include_amounts": 1}


def test_hc_status_client_flag_and_branch_ignored(calls):
    _client(SINGLE).get(f"{BASE}/hc-status",
                        params={"year": "2026", "include_amounts": "0", "branch": "002", "evil": "x"})
    assert calls.rec[-1]["params"] == {"year": 2026, "include_amounts": 1}


@pytest.mark.parametrize("params", [{"year": "abc"}, {"year": "1800"}, {"year": "3000"}, {}])
def test_hc_status_invalid_year_422(calls, params):
    assert _client(ALL).get(f"{BASE}/hc-status", params=params).status_code == 422
    assert calls.rec == []
