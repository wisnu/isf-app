"""BFF wakaf budget owner: identitas dari session menimpa client + audit metadata (tanpa DB)."""
from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.modules.finance import master as master_mod
from app.services import auth as auth_mod
from app.services.auth import establish_session, register_exception_handlers

CSRF = {"X-Requested-With": "XMLHttpRequest"}
MENUS = [{"menu_key": k, "actions": ["view", "tambah", "edit", "hapus"]} for k in (
    "finance.parameter.budget_owner",
    "finance.parameter.budget_owner.create",
    "finance.parameter.budget_owner.edit",
    "finance.parameter.budget_owner.delete",
)]


class _FakeDB:
    async def get_user_by_id(self, user_id):
        return {"id": user_id, "session_version": 0}

    async def get_menus_by_roles(self, roles):
        return MENUS


class _FakeIdentity:
    async def fetch_profile(self, key):
        return {"roles": [{"id_peran": "R1"}], "branches": [], "menus": [], "primary_branch": "001"}


class _Audit:
    def __init__(self):
        self.events: list = []

    async def log(self, event, **kw):
        self.events.append((event, kw))


@pytest.fixture
def ctx(monkeypatch):
    auth_mod._menu_cache.clear()
    auth_mod.invalidate_profile_cache()
    app = FastAPI()
    register_exception_handlers(app)
    app.add_middleware(SessionMiddleware, secret_key="test-secret-12345")
    app.state.auth_db = _FakeDB()
    app.state.identity_client = _FakeIdentity()
    app.state.audit = _Audit()
    app.include_router(master_mod.parameter_router)

    @app.post("/_login")
    async def _login(request: Request):
        establish_session(
            request, user_id="BUDI", identity_key="BUDI",
            profile={"roles": [{"id_peran": "R1"}], "branches": [], "primary_branch": "001"},
            session_version=0, active_tenant_id="T1",
        )
        return {}

    sent: list = []
    status = {"code": 200}

    async def fake_post(path, *, json_body, method="POST", params=None):
        sent.append((method, path, json_body))
        return httpx.Response(status["code"], json={"data": {"ownerid": 42}})

    monkeypatch.setattr(master_mod, "post_api_python", fake_post)
    client = TestClient(app, headers=CSRF)
    client.post("/_login")
    client.sent, client.audit, client.status = sent, app.state.audit, status
    return client


BASE = "/api/finance/master/parameter/pemilik-anggaran"


def test_create_overrides_client_actor_and_audits(ctx):
    r = ctx.post(BASE, json={"ownercode": "X1", "ownername": "X", "updated_by": "EVIL", "branch_code": "999"})
    assert r.status_code == 200
    _, _, body = ctx.sent[0]
    assert body["updated_by"] == "BUDI" and body["branch_code"] == "001"
    event, kw = ctx.audit.events[0]
    assert event == "budget_owner_create" and kw["user_id"] == "BUDI"
    assert kw["payload"] == {"ownerid": 42, "ownercode": "X1", "action": "create"}


def test_update_and_delete_carry_actor_and_audit(ctx):
    assert ctx.put(f"{BASE}/42", json={"ownername": "Y", "updated_by": "EVIL"}).status_code == 200
    assert ctx.delete(f"{BASE}/42").status_code == 200
    (m1, _, b1), (m2, _, b2) = ctx.sent
    assert (m1, m2) == ("PUT", "DELETE")
    assert b1["updated_by"] == "BUDI" and b2["updated_by"] == "BUDI" and b2["branch_code"] == "001"
    assert [e for e, _ in ctx.audit.events] == ["budget_owner_update", "budget_owner_delete"]
    assert "ownername" not in ctx.audit.events[0][1]["payload"]


def test_no_audit_when_downstream_fails(ctx):
    ctx.status["code"] = 409
    ctx.delete(f"{BASE}/42")
    assert ctx.audit.events == []
