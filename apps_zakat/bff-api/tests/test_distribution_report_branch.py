"""M2 — 7 laporan penyaluran wajib ter-scope cabang di BFF (list + export).

Tanpa Postgres / report-api: router asli dipasang di app kecil, pemanggilan ke
report-api di-monkeypatch untuk merekam params.

- user single-branch → `branch=<primary_branch>` dikirim; branch lain → 403 BRANCH_DENIED
- user all-access    → `branch` hanya dikirim bila diminta eksplisit (ALL/kosong = semua)
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import Response
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.modules.distribution import reports as reports_mod
from app.services import auth as auth_mod
from app.services.auth import establish_session, register_exception_handlers

CSRF_HEADERS = {"X-Requested-With": "XMLHttpRequest"}
DATES = {"date_from": "2026-01-01", "date_to": "2026-01-31"}

# (path, query wajib)
REPORTS = [
    ("proposal-incoming", DATES),
    ("mustahiq-list", {}),
    ("realization-regular", DATES),
    ("realization-non-regular", DATES),
    ("realization-receivable", DATES),
    ("realization-return", DATES),
    ("realization-by-mustahiq", DATES),
]
URLS = [(f"/api/distribution/report/{n}{suffix}", q)
        for n, q in REPORTS for suffix in ("", "/export.xlsx")]

SINGLE = {"user_id": "RAIS", "roles": ["ACC"], "branch_access": "single", "primary_branch": "001"}
ALL = {"user_id": "HADI", "roles": ["DIST"], "branch_access": "all", "primary_branch": "001"}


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


@pytest.fixture
def calls(monkeypatch):
    rec: list[dict] = []

    async def fake_get(path, params=None):
        rec.append({"path": path, "params": dict(params or {})})
        return _Resp()

    async def fake_stream(path, params=None, **kw):
        rec.append({"path": path, "params": dict(params or {})})
        return Response(content=b"x")

    monkeypatch.setattr(reports_mod, "get_report_api", fake_get)
    monkeypatch.setattr(reports_mod, "stream_report_export", fake_stream)
    monkeypatch.setattr(auth_mod, "menus_allow", lambda *a, **k: True)
    auth_mod.invalidate_menu_cache()
    yield rec
    auth_mod.invalidate_menu_cache()


def _client(session: dict) -> TestClient:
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

    app.include_router(reports_mod.router)
    c = TestClient(app, headers=CSRF_HEADERS)
    assert c.post("/__login", json=session).status_code == 200
    return c


@pytest.mark.parametrize("url,query", URLS)
def test_single_branch_locked_to_primary(calls, url, query):
    c = _client(SINGLE)
    r = c.get(url, params=query)
    assert r.status_code == 200, r.text
    assert calls[-1]["params"].get("branch") == "001"


@pytest.mark.parametrize("url,query", URLS)
def test_single_branch_explicit_own_branch_ok(calls, url, query):
    c = _client(SINGLE)
    assert c.get(url, params={**query, "branch": "001"}).status_code == 200
    assert calls[-1]["params"]["branch"] == "001"


@pytest.mark.parametrize("url,query", URLS)
def test_single_branch_other_branch_denied(calls, url, query):
    c = _client(SINGLE)
    r = c.get(url, params={**query, "branch": "002"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    assert calls == []  # tidak sampai ke report-api


@pytest.mark.parametrize("url,query", URLS)
def test_all_access_no_branch_means_all(calls, url, query):
    c = _client(ALL)
    assert c.get(url, params=query).status_code == 200
    assert "branch" not in calls[-1]["params"]
    assert c.get(url, params={**query, "branch": "ALL"}).status_code == 200
    assert "branch" not in calls[-1]["params"]


@pytest.mark.parametrize("url,query", URLS)
def test_all_access_explicit_branch_forwarded(calls, url, query):
    c = _client(ALL)
    assert c.get(url, params={**query, "branch": "002"}).status_code == 200
    assert calls[-1]["params"]["branch"] == "002"


@pytest.mark.parametrize("primary", [None, "", "   "])
@pytest.mark.parametrize("url,query", URLS)
def test_single_branch_without_primary_denied(calls, url, query, primary):
    c = _client({**SINGLE, "primary_branch": primary})
    r = c.get(url, params=query)
    assert r.status_code == 403, r.text
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    assert calls == []
