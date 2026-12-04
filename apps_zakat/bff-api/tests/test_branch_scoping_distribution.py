"""S1 — scoping branch route by-id BFF: distribution, fundraising, generalaffair.

Tanpa Postgres / api-python: router asli dipasang di app kecil, proxy ke api-python
di-monkeypatch untuk merekam path + params.

- user single-branch → setiap route `/{id}` mengirim `scope_branch=<primary_branch>`
- user all-access     → tidak mengirim `scope_branch`
- master nasional (parameter distribusi, jenis dokumen) → tidak di-scope
- path downstream selalu berprefix `/api/` (bug lama mustahiq update/delete/status & document)
"""

from __future__ import annotations

import importlib
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import APIRouter, FastAPI, Request
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.services import auth as auth_mod
from app.services.auth import establish_session, register_exception_handlers

MODULES = [
    "app.modules.distribution.mustahiq",
    "app.modules.distribution.monitoring",
    "app.modules.distribution.non_regular_program",
    "app.modules.distribution.parameter",
    "app.modules.distribution.partner",
    "app.modules.distribution.proposal",
    "app.modules.distribution.realization",
    "app.modules.distribution.realization_memo",
    "app.modules.distribution.realization_return",
    "app.modules.distribution.regular_program",
    "app.modules.fundraising.bsz",
    "app.modules.fundraising.donation_confirm",
    "app.modules.fundraising.donors",
    "app.modules.generalaffair.document",
]

# Master data nasional tanpa kolom branch → sengaja tidak di-scope.
UNSCOPED_PREFIXES = (
    "/api/distribution/parameter/",
    "/api/generalaffair/document-types/",
)

# S10: client test = browser web-vue → kirim header CSRF.
CSRF_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


class _Resp:
    status_code = 200
    content = b""
    headers: dict = {}

    def json(self):
        return {"data": {}}


class _FakeDB:
    session_version = 0

    async def get_user_by_id(self, user_id):
        return {"id": user_id, "username": user_id, "session_version": self.session_version}

    async def get_menus_by_roles(self, roles):
        return []


@pytest.fixture
def calls(monkeypatch):
    rec: list[dict] = []

    async def fake_get(path, params=None):
        rec.append({"path": path, "params": dict(params or {})})
        return _Resp()

    async def fake_post(path, *, json_body, method="POST", params=None):
        q = parse_qs(urlsplit(path).query)
        rec.append({
            "path": urlsplit(path).path,
            "params": {**{k: v[0] for k, v in q.items()}, **dict(params or {})},
            "body": json_body,
        })
        return _Resp()

    for name in MODULES:
        mod = importlib.import_module(name)
        for attr, fake in (
            ("get_api_python", fake_get),
            ("stream_api_python", fake_get),
            ("post_api_python", fake_post),
        ):
            if hasattr(mod, attr):
                monkeypatch.setattr(mod, attr, fake)
    # Semua menu/aksi diizinkan: test ini fokus pada scoping, bukan RBAC menu.
    monkeypatch.setattr(auth_mod, "menus_allow", lambda *a, **k: True)
    auth_mod.invalidate_menu_cache()
    yield rec
    auth_mod.invalidate_menu_cache()


def _routers() -> list[APIRouter]:
    seen: dict[int, APIRouter] = {}
    for name in MODULES:
        mod = importlib.import_module(name)
        for obj in vars(mod).values():
            if isinstance(obj, APIRouter):
                seen.setdefault(id(obj), obj)
    return list(seen.values())


def _app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    register_exception_handlers(app)
    app.state.auth_db = _FakeDB()
    app.state.audit = None

    @app.post("/__login")
    async def _login(request: Request):
        # Login palsu lewat jalur produksi (`establish_session`, Fase 1: iat/last_seen/sv)
        # + identity palsu agar refresh profil per request (S2c) mengembalikan data yang sama.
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
            request,
            user_id=s["user_id"],
            identity_key=s["user_id"],
            profile=profile,
            session_version=request.app.state.auth_db.session_version,
            active_tenant_id=None,
        )
        return {"ok": True}

    for router in _routers():
        app.include_router(router)
    return app


def _by_id_routes() -> list[tuple[str, str]]:
    """(method, path lengkap) semua route ber-path-parameter di modul target."""
    out = []
    for r in (route for router in _routers() for route in router.routes):
        path = getattr(r, "path", "")
        if "{" not in path:
            continue
        for m in sorted(getattr(r, "methods", ()) or ()):
            if m in ("HEAD", "OPTIONS"):
                continue
            out.append((m, path))
    return out


def _fill(path: str) -> str:
    import re

    return re.sub(r"\{[^}]+\}", "7", path)


def _client(session: dict) -> TestClient:
    c = TestClient(_app(), headers=CSRF_HEADERS)
    c.post("/__login", json=session)
    return c


SINGLE = {"user_id": "RAIS", "roles": ["ACC"], "branch_access": "single", "primary_branch": "001"}
ALL = {"user_id": "HADI", "roles": ["DIST"], "branch_access": "all", "primary_branch": "001"}


def _call(c: TestClient, method: str, url: str):
    if method in ("POST", "PUT", "PATCH"):
        return c.request(method, url, json={"name": "x", "status": "A"})
    return c.request(method, url)


def test_by_id_routes_inventory_not_empty():
    routes = _by_id_routes()
    # mustahiq 8 + monitoring 3 + program 6 + partner 3 + proposal 3 + realization 8
    # + memo 6 + return 4 + bsz 2 + donation-confirm 4 + donors 6 + document 4 (+ master)
    assert len(routes) >= 57


def test_single_branch_sends_scope_on_every_by_id_route(calls):
    c = _client(SINGLE)
    app_routes = _by_id_routes()
    checked = 0
    for method, path in app_routes:
        calls.clear()
        url = _fill(path)
        r = _call(c, method, url)
        # FUND-011: PUT donor = pengajuan otorisasi → 202 (scope dicek di GET detail sebelum submit).
        ok_codes = (200, 202) if path.startswith("/api/fundraising/donors/") and method == "PUT" else (200,)
        assert r.status_code in ok_codes, (method, path, r.status_code, r.text)
        assert calls, (method, path, "tidak memanggil downstream")
        if ok_codes == (200, 202):
            assert any(x["params"].get("scope_branch") == "001" for x in calls), (method, path, calls)
            checked += 1
            continue
        down = calls[-1]
        assert down["path"].startswith("/api/"), (method, path, down["path"])
        if path.startswith(UNSCOPED_PREFIXES):
            assert "scope_branch" not in down["params"], (method, path)
            continue
        assert down["params"].get("scope_branch") == "001", (method, path, down)
        checked += 1
    assert checked >= 50


def test_all_access_sends_no_scope(calls):
    c = _client(ALL)
    for method, path in _by_id_routes():
        calls.clear()
        r = _call(c, method, _fill(path))
        assert r.status_code in (200, 202), (method, path, r.text)
        assert "scope_branch" not in calls[-1]["params"], (method, path, calls[-1])


def test_single_branch_without_primary_branch_denied(calls):
    c = _client({"user_id": "X", "roles": ["R"], "branch_access": "single"})
    r = c.get("/api/distribution/proposal/7")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    assert calls == []


@pytest.mark.parametrize(
    "method,url,down",
    [
        ("PUT", "/api/distribution/mustahiq/corporate/7", "/api/distribution/mustahiq/corporate/7"),
        ("DELETE", "/api/distribution/mustahiq/corporate/7", "/api/distribution/mustahiq/corporate/7"),
        ("PUT", "/api/distribution/mustahiq/corporate/7/status", "/api/distribution/mustahiq/corporate/7/status"),
        ("PUT", "/api/distribution/mustahiq/personal/7", "/api/distribution/mustahiq/personal/7"),
        ("DELETE", "/api/distribution/mustahiq/personal/7", "/api/distribution/mustahiq/personal/7"),
        ("PUT", "/api/distribution/mustahiq/personal/7/status", "/api/distribution/mustahiq/personal/7/status"),
    ],
)
def test_mustahiq_write_paths_have_api_prefix(calls, method, url, down):
    c = _client(ALL)
    assert _call(c, method, url).status_code == 200
    assert calls[-1]["path"] == down


@pytest.mark.parametrize(
    "url",
    ["/api/distribution/mustahiq/corporate", "/api/distribution/mustahiq/personal", "/api/distribution/partner"],
)
def test_create_master_sets_branch_from_session(calls, url):
    c = _client(SINGLE)
    r = c.post(url, json={"name": "x", "branch_code": "001"})
    assert r.status_code == 200
    assert calls[-1]["body"]["branch_code"] == "001"
    # single-branch tidak boleh membuat data untuk cabang lain
    r = c.post(url, json={"name": "x", "branch_code": "002"})
    assert r.status_code == 403
    # tanpa branch_code → dipaksa ke primary_branch
    c.post(url, json={"name": "x"})
    assert calls[-1]["body"]["branch_code"] == "001"


def test_donation_confirm_delete_keeps_legacy_params_and_scope(calls):
    c = _client(SINGLE)
    assert c.delete("/api/fundraising/donation-confirm/7").status_code == 200
    params = calls[-1]["params"]
    assert params["scope_branch"] == "001"
    assert params["user_branch_code"] == "001"
    assert params["user_branch_access"] == "single"
