"""BFF Notifikasi (fund gateway Opsi A): RBAC per menu_key+aksi, identitas dari session, scope cabang.

Tanpa Postgres / api-python: router asli di app kecil, proxy di-monkeypatch.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.modules.fundraising import notification as mod
from app.services import auth as auth_mod
from app.services.auth import establish_session, register_exception_handlers

CSRF = {"X-Requested-With": "XMLHttpRequest"}

T_SMS = "fundraising.sms.template-donation"
T_EMAIL = "fundraising.email.template-donation"
LOG = "fundraising.sms.log"
SENDER = "fundraising.email.sender-setting"


class _Resp:
    status_code = 200

    def json(self):
        return {"data": {"changed": True}, "meta": {}}


class _FakeDB:
    session_version = 0
    menus: list[dict] = []

    async def get_user_by_id(self, user_id):
        return {"id": user_id, "username": user_id, "session_version": 0}

    async def get_menus_by_roles(self, roles):
        return self.menus


@pytest.fixture
def calls(monkeypatch):
    rec: list[dict] = []

    async def fake_get(path, params=None):
        rec.append({"method": "GET", "path": path, "params": dict(params or {})})
        return _Resp()

    async def fake_post(path, *, json_body, method="POST", params=None):
        rec.append({"method": method, "path": path, "body": json_body, "params": dict(params or {})})
        return _Resp()

    monkeypatch.setattr(mod, "get_api_python", fake_get)
    monkeypatch.setattr(mod, "post_api_python", fake_post)
    auth_mod.invalidate_menu_cache()
    yield rec
    auth_mod.invalidate_menu_cache()


class _Audit:
    def __init__(self):
        self.events: list[tuple] = []

    async def log(self, event, **kw):
        self.events.append((event, kw))


def _client(session: dict, menus: list[dict]) -> tuple[TestClient, _Audit]:
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    register_exception_handlers(app)
    db = _FakeDB()
    db.menus = menus
    audit = _Audit()
    app.state.auth_db = db
    app.state.audit = audit

    @app.post("/__login")
    async def _login(request: Request):
        s = await request.json()
        primary = s.get("primary_branch")
        profile = {
            "roles": [{"role_id": r} for r in s["roles"]],
            "branches": [{"branch_code": primary, "is_primary": True}],
            "primary_branch": primary,
            "branch_access": s["branch_access"],
            "menus": [],
        }

        class _Ident:
            async def fetch_profile(self, key):
                return profile

        request.app.state.identity_client = _Ident()
        establish_session(request, user_id=s["user_id"], identity_key=s["user_id"], profile=profile,
                          session_version=0, active_tenant_id=None)
        return {"ok": True}

    app.include_router(mod.router)
    c = TestClient(app, headers=CSRF)
    c.post("/__login", json=session)
    return c, audit


ALL = {"user_id": "SPV1", "roles": ["SPVPHP"], "branch_access": "all", "primary_branch": "001"}
SINGLE = {"user_id": "PHP1", "roles": ["PHP"], "branch_access": "single", "primary_branch": "002"}


def _m(key, *actions):
    return {"menu_key": key, "actions": list(actions)}


def test_unauthenticated_is_401(calls):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="t")
    register_exception_handlers(app)
    app.state.auth_db = _FakeDB()
    app.state.audit = None
    app.include_router(mod.router)
    r = TestClient(app, headers=CSRF).get("/api/fundraising/notification/templates/sms-donation")
    assert r.status_code == 401 and calls == []


def test_template_view_does_not_allow_edit(calls):
    c, audit = _client(SINGLE, [_m(T_SMS, "view")])
    assert c.get("/api/fundraising/notification/templates/sms-donation").status_code == 200
    r = c.put("/api/fundraising/notification/templates/sms-donation", json={"body": "x"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "MENU_DENIED"
    assert [x for x in calls if x["method"] == "PUT"] == []
    # Hanya audit penolakan; tidak ada audit update template.
    assert [e[0] for e in audit.events] == ["menu_denied"]


def test_template_menu_is_per_kind(calls):
    c, _ = _client(ALL, [_m(T_SMS, "view", "edit")])
    r = c.get("/api/fundraising/notification/templates/email-donation")
    assert r.status_code == 403
    assert c.get("/api/fundraising/notification/templates/nope").status_code == 404


def test_put_injects_session_identity_and_audits_without_body(calls):
    c, audit = _client(ALL, [_m(T_EMAIL, "view", "edit")])
    r = c.put(
        "/api/fundraising/notification/templates/email-donation",
        json={"body": "isi rahasia", "subject": "S", "inputer_id": "ATTACKER", "extra": 1},
    )
    assert r.status_code == 200
    put = next(x for x in calls if x["method"] == "PUT")
    assert put["path"] == "/api/fundraising/notification/templates/email-donation"
    assert put["body"] == {"body": "isi rahasia", "subject": "S", "inputer_id": "SPV1"}
    assert audit.events == [
        ("notification_template_update", {"user_id": "SPV1", "payload": {"kind": "email-donation", "changed": True}})
    ]
    assert "isi rahasia" not in str(audit.events)


def test_logs_scope_single_vs_all(calls):
    q = "?date_from=2026-01-01&date_to=2026-01-02"
    c, _ = _client(SINGLE, [_m(LOG, "view")])
    assert c.get(f"/api/fundraising/notification/sms/logs{q}").status_code == 200
    assert calls[-1]["params"]["scope_branch"] == "002"
    assert calls[-1]["params"]["page"] == 1 and calls[-1]["params"]["limit"] == 25
    c2, _ = _client(ALL, [_m(LOG, "view")])
    assert c2.get(f"/api/fundraising/notification/sms/logs{q}").status_code == 200
    assert "scope_branch" not in calls[-1]["params"]


def test_logs_require_dates_and_deleted_needs_own_menu(calls):
    c, _ = _client(ALL, [_m(LOG, "view")])
    assert c.get("/api/fundraising/notification/sms/logs").status_code == 422
    r = c.get("/api/fundraising/notification/sms/logs/deleted?date_from=2026-01-01&date_to=2026-01-02")
    assert r.status_code == 403


def test_sender_requires_menu_and_is_get_only(calls):
    c, _ = _client(ALL, [_m(SENDER, "view")])
    assert c.get("/api/fundraising/notification/email/sender").status_code == 200
    assert c.put("/api/fundraising/notification/email/sender", json={}).status_code == 405
