"""BFF otorisasi wakaf (maker-checker budget_owner) — tanpa DB.

Auth DB, identity, dan api-python di-fake: menu role diatur per test, panggilan
internal ditangkap lewat `httpx.MockTransport`.
"""
from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from app.modules.finance import master as master_mod
from app.modules.finance import monitoring as mon
from app.services import auth as auth_mod
from app.services.auth import establish_session, register_exception_handlers

CSRF = {"X-Requested-With": "XMLHttpRequest"}
BASE = "/api/finance/monitoring/authorization"
MON = "finance.monitoring.authorization"
HIST = "finance.monitoring.history"
BO = "finance.parameter.budget_owner"
BO_CREATE, BO_EDIT, BO_DELETE = BO + ".create", BO + ".edit", BO + ".delete"


class _FakeDB:
    def __init__(self):
        self.menus: list[dict] = []

    async def get_user_by_id(self, user_id):
        return {"id": user_id, "session_version": 0}

    async def get_menus_by_roles(self, roles):
        return self.menus


class _FakeIdentity:
    async def fetch_profile(self, key):
        return {"roles": [{"id_peran": "R1"}], "branches": [], "menus": [], "primary_branch": "001"}


class _Audit:
    def __init__(self):
        self.events: list = []
        self.fail = False

    async def log(self, event, **kw):
        if self.fail:
            raise RuntimeError("audit down")
        self.events.append((event, kw))


def _menus(**grants: list[str]) -> list[dict]:
    return [{"menu_key": k.replace("__", "."), "actions": v} for k, v in grants.items()]


@pytest.fixture
def env(monkeypatch):
    auth_mod._menu_cache.clear()
    auth_mod.invalidate_profile_cache()
    db, audit = _FakeDB(), _Audit()
    app = FastAPI()
    register_exception_handlers(app)
    app.add_middleware(SessionMiddleware, secret_key="test-secret-12345")
    app.state.auth_db = db
    app.state.identity_client = _FakeIdentity()
    app.state.audit = audit
    app.include_router(mon.router)
    app.include_router(master_mod.parameter_router)

    @app.post("/_login")
    async def _login(request: Request):
        body = await request.json()
        establish_session(
            request, user_id=body.get("user", "BUDI"), identity_key="BUDI",
            profile={
                "roles": [{"id_peran": "R1"}], "branches": [],
                "primary_branch": body.get("branch", "001"),
                "branch_access": body.get("access", "all"),
            },
            session_version=0, active_tenant_id="T1",
        )
        return {}

    calls: list[dict] = []  # tulis via internal_client
    gets: list[tuple] = []  # baca via get_api_python
    state = {"write": {"data": {"submission_id": 9, "status": "PENDING"}}, "write_status": 200,
             "get": httpx.Response(200, json={"data": {}}), "bulk": None}

    def handler(req: httpx.Request) -> httpx.Response:
        import json as _json
        body = _json.loads(req.content) if req.content else None
        calls.append({"method": req.method, "path": req.url.path,
                      "params": dict(req.url.params), "json": body})
        return httpx.Response(state["write_status"], json=state["write"])

    monkeypatch.setattr(
        mon, "internal_client",
        lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )

    async def fake_get(path, params=None):
        gets.append((path, params))
        return state["get"]

    monkeypatch.setattr(mon, "get_api_python", fake_get)
    monkeypatch.setattr(master_mod, "get_api_python", fake_get)

    class Env:
        pass

    e = Env()
    e.client = TestClient(app, headers=CSRF)
    e.db, e.audit, e.calls, e.gets, e.state = db, audit, calls, gets, state

    def login(menus, **kw):
        db.menus = menus
        auth_mod._menu_cache.clear()
        assert e.client.post("/_login", json=kw).status_code == 200

    e.login = login
    return e


FULL = _menus(**{
    MON: ["view", "edit", "detail"], HIST: ["view"], BO: ["view"],
    BO_CREATE: ["tambah"], BO_EDIT: ["edit"], BO_DELETE: ["hapus"],
})
VIEWER = _menus(**{MON: ["view"], HIST: ["view"], BO: ["view"]})


def _body(action="create", **extra):
    return {"entity_type": "budget_owner", "module": "keuangan",
            "payload": {"action": action, "owner_code": "X1", "owner_name": "X", **extra}}


# ── 401 ───────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("method,path", [
    ("get", "/pending/"), ("get", "/entity-config/"), ("get", "/my-submissions/"),
    ("get", "/submission/1"), ("post", "/submission/1/approve"), ("post", "/submission/1/reject"),
    ("post", "/bulk/approve"), ("post", "/bulk/reject"), ("post", "/save-and-submit/"),
    ("put", "/save-and-submit/1"), ("delete", "/submission/1"),
])
def test_requires_login(env, method, path):
    r = getattr(env.client, method)(BASE + path)
    assert r.status_code == 401
    assert env.calls == [] and env.gets == []


# ── 403 monitoring edit ──────────────────────────────────────────────────────

@pytest.mark.parametrize("path,body", [
    ("/submission/1/approve", {}), ("/submission/1/reject", {"notes": "x"}),
    ("/bulk/approve", {"ids": [1]}), ("/bulk/reject", {"ids": [1], "notes": "x"}),
])
def test_checker_routes_need_monitoring_edit(env, path, body):
    env.login(VIEWER)
    r = env.client.post(BASE + path, json=body)
    assert r.status_code == 403 and r.json()["error"]["code"] == "MENU_DENIED"
    assert env.calls == []


def test_pending_needs_monitoring_view(env):
    env.login(_menus(**{BO: ["view"]}))
    assert env.client.get(BASE + "/pending/").status_code == 403


# ── entity_type / action asing → 403 ─────────────────────────────────────────

def test_unknown_entity_type_denied(env):
    env.login(FULL)
    b = _body()
    b["entity_type"] = "penghimpunan"
    r = env.client.post(BASE + "/save-and-submit/", json=b)
    assert r.status_code == 403 and r.json()["error"]["code"] == "MENU_DENIED"
    assert env.calls == []


@pytest.mark.parametrize("action", ["update", "CREATE", "_view", "", None, 5])
def test_unknown_action_denied(env, action):
    env.login(FULL)
    b = _body()
    b["payload"]["action"] = action
    r = env.client.post(BASE + "/save-and-submit/", json=b)
    assert r.status_code == 403
    assert env.calls == []


def test_missing_action_denied(env):
    env.login(FULL)
    b = _body()
    del b["payload"]["action"]
    assert env.client.post(BASE + "/save-and-submit/", json=b).status_code == 403


# ── pemetaan sub-key ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("action,key,perm", [
    ("create", BO_CREATE, "tambah"), ("edit", BO_EDIT, "edit"), ("delete", BO_DELETE, "hapus"),
])
def test_action_maps_to_subkey(env, action, key, perm):
    # hanya sub-key yang tepat → lolos
    env.login(_menus(**{key: [perm]}))
    assert env.client.post(BASE + "/save-and-submit/", json=_body(action)).status_code == 200
    # semua sub-key lain + parent, tanpa sub-key ini → ditolak
    others = {k: v for k, v in {BO: ["view", "tambah", "edit", "hapus"], BO_CREATE: ["tambah"],
                                BO_EDIT: ["edit"], BO_DELETE: ["hapus"]}.items() if k != key}
    env.calls.clear()
    env.login(_menus(**others))
    assert env.client.post(BASE + "/save-and-submit/", json=_body(action)).status_code == 403
    assert env.calls == []


def test_subkey_with_wrong_permission_denied(env):
    env.login(_menus(**{BO_DELETE: ["tambah"]}))
    assert env.client.post(BASE + "/save-and-submit/", json=_body("delete")).status_code == 403


# ── sanitasi identitas ───────────────────────────────────────────────────────

def test_identity_stripped_and_user_from_session(env):
    env.login(FULL, user="BUDI")
    b = _body(owner_id=3, submitted_by="EVIL", user_id="EVIL", updated_by="EVIL",
              authorizer_id="EVIL", created_by="EVIL")
    b.update({"user_id": "EVIL", "submitted_by": "EVIL", "status": "AUTHORIZED"})
    r = env.client.post(BASE + "/save-and-submit/", json=b)
    assert r.status_code == 200
    call = env.calls[0]
    assert call["params"]["user_id"] == "BUDI"
    assert set(call["json"]) == {"entity_type", "module", "payload"}
    assert not (set(call["json"]["payload"]) & mon.IDENTITY_FIELDS)
    assert call["json"]["payload"]["owner_id"] == 3 and call["json"]["payload"]["action"] == "create"


def test_approve_reject_authorizer_from_session(env):
    env.login(FULL, user="SPV")
    env.state["write"] = {"data": {"id": 5, "status": "PROCESSING"}}
    env.client.post(BASE + "/submission/5/approve", json={"authorizer_id": "EVIL", "notes": "ok"})
    env.client.post(BASE + "/bulk/reject", json={"ids": [5], "notes": "no", "authorizer_id": "EVIL"})
    assert [c["params"]["authorizer_id"] for c in env.calls] == ["SPV", "SPV"]
    assert "authorizer_id" not in env.calls[0]["json"] and "authorizer_id" not in env.calls[1]["json"]


# ── cabang ───────────────────────────────────────────────────────────────────

def test_single_branch_locks_branch_code(env):
    env.login(FULL, access="single", branch="001")
    r = env.client.post(BASE + "/save-and-submit/", json=_body(branch_code="002"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "BRANCH_DENIED"
    assert env.calls == []
    assert env.client.post(BASE + "/save-and-submit/", json=_body()).status_code == 200
    assert env.calls[0]["params"]["branch_code"] == "001"


def test_all_branch_uses_requested_branch(env):
    env.login(FULL, access="all", branch="001")
    env.client.post(BASE + "/save-and-submit/", json=_body(branch_code="002"))
    assert env.calls[0]["params"]["branch_code"] == "002"


def test_single_branch_sends_scope_branch(env):
    env.login(FULL, access="single", branch="001")
    env.state["write"] = {"data": []}
    env.client.post(BASE + "/submission/5/approve", json={})
    env.client.post(BASE + "/submission/5/reject", json={"notes": "x"})
    env.client.post(BASE + "/bulk/approve", json={"ids": [5]})
    env.client.post(BASE + "/bulk/reject", json={"ids": [5], "notes": "x"})
    assert [c["params"]["scope_branch"] for c in env.calls] == ["001"] * 4
    env.state["get"] = httpx.Response(200, json={"data": {
        "entity_type": "budget_owner", "payload": {"action": "edit"}}})
    env.client.get(BASE + "/submission/5")
    assert env.gets[-1][1] == {"scope_branch": "001"}


def test_all_branch_has_no_scope_branch(env):
    env.login(FULL, access="all")
    env.state["write"] = {"data": []}
    env.client.post(BASE + "/bulk/approve", json={"ids": [5]})
    assert "scope_branch" not in env.calls[0]["params"]


# ── validasi input ───────────────────────────────────────────────────────────

def test_bulk_ids_over_limit_422(env):
    env.login(FULL)
    for path, extra in (("/bulk/approve", {}), ("/bulk/reject", {"notes": "x"})):
        r = env.client.post(BASE + path, json={"ids": list(range(1, 102)), **extra})
        assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
        assert env.client.post(BASE + path, json={"ids": [], **extra}).status_code == 422
        assert env.client.post(BASE + path, json={"ids": ["1"], **extra}).status_code == 422
        assert env.client.post(BASE + path, json={"ids": [True], **extra}).status_code == 422
    assert env.calls == []


def test_bulk_100_ids_ok(env):
    env.login(FULL)
    env.state["write"] = {"data": []}
    assert env.client.post(BASE + "/bulk/approve", json={"ids": list(range(1, 101))}).status_code == 200


@pytest.mark.parametrize("path", ["/submission/1/reject", "/bulk/reject"])
@pytest.mark.parametrize("notes", [None, "", "   ", "x" * 501, 5])
def test_reject_notes_required(env, path, notes):
    env.login(FULL)
    b = {"ids": [1]} if path == "/bulk/reject" else {}
    if notes is not None:
        b["notes"] = notes
    r = env.client.post(BASE + path, json=b)
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert env.calls == []


def test_approve_notes_max_500(env):
    env.login(FULL)
    assert env.client.post(BASE + "/submission/1/approve", json={"notes": "x" * 501}).status_code == 422
    env.state["write"] = {"data": {"id": 1, "status": "PROCESSING"}}
    assert env.client.post(BASE + "/submission/1/approve", json={"notes": "x" * 500}).status_code == 200


# ── by-id: pre-check, entity check, PUT/DELETE ───────────────────────────────

def test_by_id_precheck_before_fetch(env):
    env.login(_menus(**{"other.menu": ["view", "edit", "hapus"]}))
    assert env.client.get(BASE + "/submission/1").status_code == 403
    assert env.client.put(BASE + "/save-and-submit/1", json={"payload": {"action": "edit"}}).status_code == 403
    assert env.client.delete(BASE + "/submission/1").status_code == 403
    assert env.gets == [] and env.calls == []


def _stored(action, entity="budget_owner"):
    return httpx.Response(200, json={"data": {"entity_type": entity, "payload": {"action": action}}})


def test_get_detail_entity_view_or_monitoring(env):
    env.state["get"] = _stored("edit")
    env.login(_menus(**{BO: ["view"]}))
    assert env.client.get(BASE + "/submission/1").status_code == 200
    env.login(_menus(**{MON: ["view"]}))
    assert env.client.get(BASE + "/submission/1").status_code == 200
    env.state["get"] = _stored("edit", entity="penghimpunan")
    env.login(_menus(**{BO: ["view"]}))
    assert env.client.get(BASE + "/submission/1").status_code == 403


def test_delete_uses_stored_action_menu(env):
    env.state["get"] = _stored("create")
    env.login(_menus(**{BO_DELETE: ["hapus"]}))  # pre-check lolos, tapi tak punya .create
    assert env.client.delete(BASE + "/submission/7").status_code == 403
    assert env.calls == []
    env.login(_menus(**{BO_CREATE: ["tambah"]}))
    env.state["write"] = {"data": {"id": 7}}
    assert env.client.delete(BASE + "/submission/7").status_code == 200
    assert env.calls[0]["method"] == "DELETE" and env.calls[0]["params"]["user_id"] == "BUDI"


def test_delete_stored_entity_unknown_denied(env):
    env.state["get"] = _stored("create", entity="coa")
    env.login(FULL)
    assert env.client.delete(BASE + "/submission/7").status_code == 403


def test_put_action_change_422(env):
    env.state["get"] = _stored("create")
    env.login(FULL)
    r = env.client.put(BASE + "/save-and-submit/7", json={"payload": {"action": "delete", "owner_id": 1}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert env.calls == []


def test_put_requires_new_and_stored_action_permission(env):
    env.state["get"] = _stored("create")
    env.login(_menus(**{BO_EDIT: ["edit"]}))  # tak boleh membuat → tak boleh merevisi create
    r = env.client.put(BASE + "/save-and-submit/7", json={"payload": {"action": "create"}})
    assert r.status_code == 403 and env.calls == []


def test_put_sanitizes_and_forwards(env):
    env.state["get"] = _stored("create")
    env.login(FULL, user="BUDI")
    r = env.client.put(BASE + "/save-and-submit/7", json={
        "payload": {"action": "create", "owner_name": "Z", "submitted_by": "EVIL", "user_id": "EVIL"},
        "user_id": "EVIL"})
    assert r.status_code == 200
    c = env.calls[0]
    assert c["method"] == "PUT" and c["path"].endswith("/save-and-submit/7")
    assert c["params"]["user_id"] == "BUDI"
    assert c["json"] == {"payload": {"action": "create", "owner_name": "Z"}}


def test_path_param_is_quoted(env):
    assert mon._seg("1/../x") == "1%2F..%2Fx"


# ── my-submissions / entity-config ───────────────────────────────────────────

def test_my_submissions_gate_and_submitted_by(env):
    env.state["get"] = httpx.Response(200, json={"data": [{"id": 1}], "pagination": {"total": 1}})
    env.login(_menus(**{HIST: ["view"]}), user="BUDI")
    r = env.client.get(BASE + "/my-submissions/")
    assert r.status_code == 200 and r.json()["data"]["rows"] == [{"id": 1}]
    assert env.gets[-1][1]["submitted_by"] == "BUDI"
    assert env.client.get(BASE + "/my-submissions/", params={"entity_type": "budget_owner"}).status_code == 403
    assert env.client.get(BASE + "/my-submissions/", params={"entity_type": "coa"}).status_code == 403
    env.login(_menus(**{BO: ["view"]}))
    assert env.client.get(BASE + "/my-submissions/", params={"entity_type": "budget_owner"}).status_code == 200
    assert env.client.get(BASE + "/my-submissions/").status_code == 403


def test_pending_status_and_repack(env):
    env.state["get"] = httpx.Response(200, json={"data": {"rows": [{"id": 1}], "pagination": {"total": 1}}})
    env.login(VIEWER, access="single", branch="001")
    r = env.client.get(BASE + "/pending/")
    assert r.status_code == 200 and r.json()["data"]["rows"] == [{"id": 1}]
    params = env.gets[-1][1]
    assert params["status"] == "PENDING,PROCESSING" and params["branch"] == "001"


# ── audit ────────────────────────────────────────────────────────────────────

def test_submit_audit_metadata_only(env):
    env.login(FULL)
    env.client.post(BASE + "/save-and-submit/", json=_body(owner_name="SECRET-NAME"))
    ev, kw = env.audit.events[0]
    assert ev == "authorization_submit"
    assert kw["payload"] == {"entity_type": "budget_owner", "action": "create",
                             "submission_id": 9, "status": "PENDING"}


def test_approve_reject_audit_no_notes(env):
    env.login(FULL)
    env.state["write"] = {"data": [{"id": 1, "status": "PROCESSING"}, {"id": 2, "error": {"code": "FORBIDDEN"}}]}
    env.client.post(BASE + "/bulk/approve", json={"ids": [1, 2], "notes": "rahasia"})
    env.client.post(BASE + "/bulk/reject", json={"ids": [1, 2], "notes": "rahasia"})
    assert [e for e, _ in env.audit.events] == ["authorization_approve", "authorization_reject"]
    p = env.audit.events[0][1]["payload"]
    assert p == {"submission_ids": [1, 2], "results": [{"id": 1, "status": "PROCESSING"},
                                                       {"id": 2, "error": "FORBIDDEN"}]}
    assert "rahasia" not in str(env.audit.events)


def test_audit_failure_does_not_break_response(env):
    env.login(FULL)
    env.audit.fail = True
    assert env.client.post(BASE + "/save-and-submit/", json=_body()).status_code == 200


# ── endpoint yang TIDAK di-port ──────────────────────────────────────────────

@pytest.mark.parametrize("method,path", [
    ("post", "/submission/"), ("put", "/submission/1"),
    ("post", "/submission/1/submit"), ("get", "/user-limit/"),
])
def test_unported_endpoints_unreachable(env, method, path):
    env.login(FULL)
    r = getattr(env.client, method)(BASE + path)
    assert r.status_code in (404, 405)
    assert env.calls == []


# ── budget-owner: read-only + path baru ──────────────────────────────────────

OWNER = "/api/finance/master/parameter"


@pytest.mark.parametrize("method,path", [
    ("post", "/pemilik-anggaran"), ("put", "/pemilik-anggaran/1"), ("delete", "/pemilik-anggaran/1"),
    ("post", "/budget-owner"), ("put", "/budget-owner/1"), ("delete", "/budget-owner/1"),
    ("patch", "/budget-owner/1"),
])
def test_direct_owner_writes_removed(env, method, path):
    env.login(FULL)
    r = env.client.request(method.upper(), OWNER + path, json={"owner_name": "X"})
    assert r.status_code in (404, 405)
    assert env.calls == [] and env.gets == []


def test_budget_owner_read_paths(env):
    env.state["get"] = httpx.Response(200, json={"data": []})
    env.login(_menus(**{BO: ["view"]}))
    assert env.client.get(OWNER + "/budget-owner", params={"q": "a"}).status_code == 200
    assert env.client.get(OWNER + "/budget-owner/lookup").status_code == 200
    assert env.client.get(OWNER + "/budget-owner/5").status_code == 200
    assert [g[0] for g in env.gets] == [
        "/api/finance/master/parameter/budget-owner",
        "/api/finance/master/parameter/budget-owner/lookup",
        "/api/finance/master/parameter/budget-owner/5",
    ]
    env.login(_menus(**{"x": ["view"]}))
    assert env.client.get(OWNER + "/budget-owner").status_code == 403
    assert env.client.get(OWNER + "/pemilik-anggaran").status_code == 404


def test_require_menu_rejects_invalid_action():
    with pytest.raises(ValueError):
        auth_mod.require_menu("x", action="approve")
    assert {"view", "tambah", "edit", "hapus", "detail"} == set(auth_mod.VALID_ACTIONS)


# ── Review keamanan 2026-12-04: gate manual wajib validasi session penuh ──────

@pytest.mark.parametrize("method,path", [
    ("get", "/submission/1"), ("put", "/save-and-submit/1"), ("delete", "/submission/1"),
])
def test_revoked_session_rejected_on_manual_gates(env, method, path):
    """Session basi (session_version dinaikkan: force logout / role dicabut) → 401
    sebelum fetch detail, walau cookie masih memegang roles lama."""
    env.state["get"] = _stored("edit")
    env.login(FULL)

    async def revoked(user_id):
        return {"id": user_id, "session_version": 5}

    env.db.get_user_by_id = revoked
    kwargs = {"json": {"payload": {"action": "edit"}}} if method == "put" else {}
    r = getattr(env.client, method)(BASE + path, **kwargs)
    assert r.status_code == 401
    assert env.gets == [] and env.calls == []


def test_pending_single_branch_without_primary_denied(env):
    env.login(FULL, access="single", branch="")
    r = env.client.get(BASE + "/pending/")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "BRANCH_DENIED"
    assert env.gets == []
