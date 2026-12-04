"""BFF laporan penghimpunan (FUND-009 B): 401, MENU_DENIED, scope cabang, allowlist param, audit non-PII, proxy xlsx.

Tanpa Postgres / report-api: router asli dipasang di app kecil; pemanggilan report-api di-monkeypatch.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.modules.fundraising import reports as reports_mod
from app.services import auth as auth_mod
from app.services.auth import establish_session, register_exception_handlers

CSRF_HEADERS = {"X-Requested-With": "XMLHttpRequest"}
DATES = {"date_from": "2026-01-01", "date_to": "2026-01-31"}
BASE = "/api/fundraising/report"

REPORTS = [
    ("donor-data", {}),
    ("top-donor", DATES),
    ("donor-transaction", DATES),
    ("collection-target", {"year": "2026"}),
    ("hc-upload", {"batch_id": "7"}),
    ("hc-recap", DATES),
    ("marketer-data", {"marketer_type": "I"}),
    ("marketer-target", {"year": "2026"}),
]
URLS = [(f"{BASE}/{n}{s}", q) for n, q in REPORTS for s in ("", "/export.xlsx")]

SINGLE = {"user_id": "RAIS", "roles": ["PHP"], "branch_access": "single", "primary_branch": "001"}
ALL = {"user_id": "HADI", "roles": ["PHP"], "branch_access": "all", "primary_branch": "001"}


class _Resp:
    status_code = 200

    def json(self):
        return {"data": {}}


class _FakeDB:
    session_version = 0

    async def get_user_by_id(self, user_id):
        return {"id": user_id, "username": user_id, "session_version": 0}

    async def get_menus_by_roles(self, roles):
        return []


class _Audit:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    async def log(self, event, *, user_id=None, payload=None, **kw):
        self.events.append((event, {"user_id": user_id, **(payload or {})}))


class _Calls(list):
    """Rekaman panggilan ke report-api + state kendali stub stream."""

    state: dict


@pytest.fixture
def calls(monkeypatch):
    rec = _Calls()
    rec.state = {"stream_status": 200}
    state = rec.state

    async def fake_get(path, params=None):
        rec.append({"path": path, "params": dict(params or {})})
        return _Resp()

    async def fake_stream(path, params=None, **kw):
        rec.append({"path": path, "params": dict(params or {}), "kw": kw})
        if state["stream_status"] != 200:
            return JSONResponse(status_code=state["stream_status"],
                                content={"error": {"code": "REPORT_TOO_LARGE", "message": "x", "details": None}})
        return Response(content=b"xlsx", media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": 'attachment; filename="r.xlsx"'})

    monkeypatch.setattr(reports_mod, "get_report_api", fake_get)
    monkeypatch.setattr(reports_mod, "stream_report_export", fake_stream)
    monkeypatch.setattr(auth_mod, "menus_allow", lambda *a, **k: True)
    auth_mod.invalidate_menu_cache()
    yield rec
    auth_mod.invalidate_menu_cache()


@pytest.fixture
def calls_state(calls):
    return calls.state


def _client(session: dict | None, audit: _Audit | None = None) -> TestClient:
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    register_exception_handlers(app)
    app.state.auth_db = _FakeDB()
    app.state.audit = audit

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

    app.include_router(reports_mod.router)
    c = TestClient(app, headers=CSRF_HEADERS)
    if session is not None:
        assert c.post("/__login", json=session).status_code == 200
    return c


# ── 401 ──────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("url,query", URLS + [(f"{BASE}/lookup/donors", {"q": "ab"}), (f"{BASE}/lookup/hc-batches", {})])
def test_unauthenticated_401(calls, url, query):
    r = _client(None).get(url, params=query)
    assert r.status_code == 401
    assert calls == []


# ── 403 MENU_DENIED ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("url,query", URLS)
def test_menu_denied_403(calls, monkeypatch, url, query):
    monkeypatch.setattr(auth_mod, "menus_allow", lambda *a, **k: False)
    r = _client(SINGLE).get(url, params=query)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "MENU_DENIED"
    assert calls == []


def _menu_gate(monkeypatch, allowed_key: str):
    seen: list[str] = []

    def allow(menus, key, action):
        seen.append(key)
        return key == allowed_key
    monkeypatch.setattr(auth_mod, "menus_allow", allow)
    return seen


@pytest.mark.parametrize("name,query", REPORTS)
def test_each_report_requires_its_own_menu_key(calls, monkeypatch, name, query):
    seen = _menu_gate(monkeypatch, f"fundraising.report.{name}")
    c = _client(SINGLE)
    assert c.get(f"{BASE}/{name}", params=query).status_code == 200
    assert seen[-1] == f"fundraising.report.{name}"
    assert c.get(f"{BASE}/{name}/export.xlsx", params=query).status_code == 200


def test_lookups_gated_by_owning_report_menu(calls, monkeypatch):
    c = _client(SINGLE)
    _menu_gate(monkeypatch, "fundraising.report.donor-transaction")
    assert c.get(f"{BASE}/lookup/donors", params={"q": "ab"}).status_code == 200
    assert c.get(f"{BASE}/lookup/hc-batches").status_code == 403
    _menu_gate(monkeypatch, "fundraising.report.hc-upload")
    assert c.get(f"{BASE}/lookup/hc-batches").status_code == 200
    assert c.get(f"{BASE}/lookup/donors", params={"q": "ab"}).status_code == 403


# ── scope cabang ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("url,query", URLS)
def test_single_branch_locked_to_primary(calls, url, query):
    assert _client(SINGLE).get(url, params=query).status_code == 200
    assert calls[-1]["params"].get("branch") == "001"


@pytest.mark.parametrize("url,query", URLS)
def test_single_branch_other_branch_denied(calls, url, query):
    r = _client(SINGLE).get(url, params={**query, "branch": "002"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "BRANCH_DENIED"
    assert calls == []


@pytest.mark.parametrize("url,query", URLS)
def test_all_access_scoping(calls, url, query):
    c = _client(ALL)
    assert c.get(url, params=query).status_code == 200
    assert "branch" not in calls[-1]["params"]
    assert c.get(url, params={**query, "branch": "ALL"}).status_code == 200
    assert "branch" not in calls[-1]["params"]
    assert c.get(url, params={**query, "branch": "002"}).status_code == 200
    assert calls[-1]["params"]["branch"] == "002"


def test_lookup_donors_scoped(calls):
    c = _client(SINGLE)
    assert c.get(f"{BASE}/lookup/donors", params={"q": "ab"}).status_code == 200
    assert calls[-1]["params"] == {"q": "ab", "branch": "001"}
    assert c.get(f"{BASE}/lookup/donors", params={"q": "ab", "branch": "009"}).status_code == 403


# ── allowlist param & routing ke report-api ──────────────────────────────────

def test_only_allowlisted_params_forwarded(calls):
    c = _client(ALL)
    c.get(f"{BASE}/top-donor", params={**DATES, "limit": "10", "page": "2", "page_size": "50",
                                       "evil": "1", "donor_id": "5", "year": "2026"})
    assert calls[-1]["path"] == "/api/fundraising/report/top-donor"
    assert calls[-1]["params"] == {**DATES, "limit": "10", "page": "2", "page_size": "50"}


def test_empty_params_dropped_and_tab_forwarded_for_json_only(calls):
    c = _client(ALL)
    c.get(f"{BASE}/hc-upload", params={"batch_id": "7", "tab": "new_donors", "page": "3"})
    assert calls[-1]["params"] == {"batch_id": "7", "tab": "new_donors", "page": "3"}
    c.get(f"{BASE}/hc-upload/export.xlsx", params={"batch_id": "7", "tab": "new_donors"})
    assert calls[-1]["path"] == "/api/fundraising/report/hc-upload/export.xlsx"
    assert calls[-1]["params"] == {"batch_id": "7"}
    c.get(f"{BASE}/donor-data", params={"donor_type": "", "join_date_from": ""})
    assert calls[-1]["params"] == {}


# ── proxy xlsx ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("name,query", REPORTS)
def test_export_streams_xlsx_with_headers(calls, name, query):
    r = _client(SINGLE).get(f"{BASE}/{name}/export.xlsx", params=query)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    assert "attachment" in r.headers["content-disposition"]
    assert calls[-1]["path"] == f"/api/fundraising/report/{name}/export.xlsx"
    assert calls[-1]["kw"]["default_disposition"] == f'attachment; filename="laporan-{name}.xlsx"'


def test_export_error_from_report_api_passthrough(calls, calls_state):
    calls_state["stream_status"] = 422
    r = _client(SINGLE).get(f"{BASE}/top-donor/export.xlsx", params=DATES)
    assert r.status_code == 422 and r.json()["error"]["code"] == "REPORT_TOO_LARGE"


# ── audit non-PII ────────────────────────────────────────────────────────────

def test_audit_has_report_name_and_non_pii_filters_only(calls):
    audit = _Audit()
    c = _client(SINGLE, audit)
    c.get(f"{BASE}/donor-transaction", params={**DATES, "donor_id": "123"})
    c.get(f"{BASE}/donor-transaction/export.xlsx", params={**DATES, "donor_id": "123"})
    c.get(f"{BASE}/lookup/donors", params={"q": "Budi Santoso"})
    events = {e for e, _ in audit.events}
    assert events == {"report_viewed", "report_exported"}
    for _e, payload in audit.events:
        assert payload["report"] == "donor-transaction"
        assert payload["user_id"] == "RAIS" and payload["branch"] == "001"
        assert "donor_id" not in payload and "q" not in payload
        assert payload["donor_scope"] == "single"
        assert "123" not in str(payload) and "Budi" not in str(payload)


def test_audit_view_only_first_page_and_failure_does_not_break(calls):
    audit = _Audit()
    c = _client(SINGLE, audit)
    c.get(f"{BASE}/hc-recap", params={**DATES, "page": "2"})
    assert audit.events == []

    class _Broken:
        async def log(self, *a, **k):
            raise RuntimeError("audit down")

    assert _client(SINGLE, _Broken()).get(f"{BASE}/hc-recap", params=DATES).status_code == 200
