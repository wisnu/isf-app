"""M1 — guard eskalasi hak di endpoint admin user/role-menu (tanpa DB / api-python).

Endpoint dipanggil langsung (fungsi async) dengan Request palsu; downstream
api-python di-monkeypatch.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.modules.appadmin import admin as admin_mod


class _Audit:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    async def log(self, event, *, user_id=None, payload=None, **_):
        self.events.append((event, {"user_id": user_id, "payload": payload}))


class _AuthDB:
    async def bump_session_version(self, _uid):
        return 2


class _Resp:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self._data = data if data is not None else {"data": {}}

    def json(self):
        return self._data


def _request(roles, user_id="ACTOR", identity_key=None):
    audit = _Audit()
    session = {"roles": roles, "user_id": user_id}
    if identity_key:
        session["identity_key"] = identity_key
    req = SimpleNamespace(
        session=session,
        app=SimpleNamespace(state=SimpleNamespace(audit=audit, auth_db=_AuthDB())),
        url=SimpleNamespace(path="/api/appadmin/users/X"),
    )
    return req, audit


@pytest.fixture
def downstream(monkeypatch):
    """Target user: roles dari `state['roles']`; catat write ke api-python."""
    state = {"roles": [], "writes": [], "detail_status": 200}

    async def _get(path, params=None):
        if state["detail_status"] != 200:
            return _Resp(state["detail_status"], {"error": {}})
        return _Resp(200, {"data": {"roles": [{"role_id": r} for r in state["roles"]]}})

    async def _post(path, json_body=None, method="POST"):
        state["writes"].append((method, path, json_body))
        return _Resp(200, {"data": {}})

    monkeypatch.setattr(admin_mod, "get_api_python", _get)
    monkeypatch.setattr(admin_mod, "post_api_python", _post)
    return state


def _code(resp):
    return json.loads(resp.body)["error"]["code"]


UPDATE = admin_mod.UserUpdateIn(display_name="X", primary_branch="001", branch_access="all")


async def test_self_update_blocked(downstream):
    req, audit = _request(["SPVADM"], user_id="BUDI")
    resp = await admin_mod.update_user("budi ", UPDATE, req, user_id="BUDI")
    assert resp.status_code == 403 and _code(resp) == "FORBIDDEN_SELF_CHANGE"
    assert downstream["writes"] == []
    assert audit.events[0][0] == "admin_escalation_blocked"


async def test_self_blocked_via_identity_key(downstream):
    req, _ = _request(["SPVADM"], user_id="U1", identity_key="budi@x.id")
    resp = await admin_mod.update_user_roles(
        "BUDI@X.ID", admin_mod.UserRolesIn(roles=["ADM"]), req, user_id="U1"
    )
    assert resp.status_code == 403 and _code(resp) == "FORBIDDEN_SELF_CHANGE"


@pytest.mark.parametrize(
    "call",
    [
        lambda r: admin_mod.update_user_branches("BUDI", admin_mod.UserBranchesIn(branches=["001"]), r, user_id="BUDI"),
        lambda r: admin_mod.reset_user_password("BUDI", admin_mod.UserPasswordIn(new_password="longenough1"), r, user_id="BUDI"),
        lambda r: admin_mod.update_user_status("BUDI", admin_mod.UserStatusIn(status="A"), r, user_id="BUDI"),
        lambda r: admin_mod.update_user_limits("BUDI", admin_mod.UserLimitsIn(limits=[]), r, user_id="BUDI"),
    ],
)
async def test_self_change_blocked_all_endpoints(downstream, call):
    req, _ = _request(["ADM"], user_id="BUDI")  # ADM pun tidak boleh ubah diri sendiri
    resp = await call(req)
    assert resp.status_code == 403 and _code(resp) == "FORBIDDEN_SELF_CHANGE"
    assert downstream["writes"] == []


async def test_non_admin_cannot_touch_admin_target(downstream):
    downstream["roles"] = ["ADM"]
    req, _ = _request(["SPVADM"])
    resp = await admin_mod.reset_user_password(
        "BOSS", admin_mod.UserPasswordIn(new_password="longenough1"), req, user_id="ACTOR"
    )
    assert resp.status_code == 403 and _code(resp) == "FORBIDDEN_ADMIN_TARGET"
    assert downstream["writes"] == []


async def test_admin_can_reset_other_admin_and_audit_has_no_secret(downstream):
    downstream["roles"] = ["ADM"]
    req, audit = _request(["ADM"])
    resp = await admin_mod.reset_user_password(
        "BOSS", admin_mod.UserPasswordIn(new_password="longenough1"), req, user_id="ACTOR"
    )
    assert resp.status_code == 200
    assert downstream["writes"]
    event, data = audit.events[-1]
    assert event == "user_password_reset"
    assert data["payload"] == {"target_user_id": "BOSS"}
    assert "longenough1" not in json.dumps(data)


async def test_non_admin_cannot_grant_adm_role(downstream):
    downstream["roles"] = ["KEU"]
    req, _ = _request(["SPVADM"])
    resp = await admin_mod.update_user_roles(
        "ANI", admin_mod.UserRolesIn(roles=["KEU", "adm"]), req, user_id="ACTOR"
    )
    assert resp.status_code == 403 and _code(resp) == "FORBIDDEN_ADMIN_ROLE"
    assert downstream["writes"] == []


async def test_non_admin_can_change_other_roles_and_is_audited(downstream):
    downstream["roles"] = ["KEU"]
    req, audit = _request(["SPVADM"])
    resp = await admin_mod.update_user_roles(
        "ANI", admin_mod.UserRolesIn(roles=["KEU", "ACC"]), req, user_id="ACTOR"
    )
    assert resp.status_code == 200
    assert audit.events[-1] == (
        "user_roles_updated",
        {"user_id": "ACTOR", "payload": {"target_user_id": "ANI", "roles": ["ACC", "KEU"]}},
    )


async def test_admin_can_grant_adm(downstream):
    downstream["roles"] = []
    req, _ = _request(["ADM"])
    resp = await admin_mod.update_user_roles(
        "ANI", admin_mod.UserRolesIn(roles=["ADM"]), req, user_id="ACTOR"
    )
    assert resp.status_code == 200


async def test_lookup_failure_fails_closed(downstream):
    downstream["detail_status"] = 500
    req, _ = _request(["SPVADM"])
    resp = await admin_mod.update_user_branches(
        "ANI", admin_mod.UserBranchesIn(branches=["001"]), req, user_id="ACTOR"
    )
    assert resp.status_code == 502
    assert downstream["writes"] == []


async def test_create_user_with_adm_by_non_admin_blocked(downstream):
    req, _ = _request(["SPVADM"])
    payload = admin_mod.UserCreateIn(
        user_id="new", display_name="N", password="longenough1",
        primary_branch="001", roles=["ADM"],
    )
    resp = await admin_mod.create_user(payload, req, user_id="ACTOR")
    assert resp.status_code == 403 and _code(resp) == "FORBIDDEN_ADMIN_ROLE"
    assert downstream["writes"] == []


async def test_create_user_audit_excludes_password(downstream):
    req, audit = _request(["ADM"])
    payload = admin_mod.UserCreateIn(
        user_id="new", display_name="N", password="longenough1",
        primary_branch="001", roles=["KEU"], branches=["001"],
    )
    resp = await admin_mod.create_user(payload, req, user_id="ACTOR")
    assert resp.status_code == 200
    event, data = audit.events[-1]
    assert event == "user_created" and data["payload"]["target_user_id"] == "NEW"
    dumped = json.dumps(data)
    assert "longenough1" not in dumped and "$2" not in dumped


async def test_role_menu_own_role_blocked_for_non_admin(downstream):
    req, _ = _request(["SPVADM"])
    payload = admin_mod.RoleMenuPermissionUpdateIn(role_id="spvadm", permissions=[])
    resp = await admin_mod.put_role_menu_permission(payload, req, user_id="ACTOR")
    assert resp.status_code == 403 and _code(resp) == "FORBIDDEN_OWN_ROLE"
    assert downstream["writes"] == []


async def test_role_menu_other_role_allowed_for_non_admin(downstream, monkeypatch):
    async def _bump(_db):
        return None

    monkeypatch.setattr(admin_mod, "bump_menu_cache_version", _bump)
    req, _ = _request(["SPVADM"])
    payload = admin_mod.RoleMenuPermissionUpdateIn(role_id="KEU", permissions=[])
    resp = await admin_mod.put_role_menu_permission(payload, req, user_id="ACTOR")
    assert resp.status_code == 200


async def test_role_menu_own_role_allowed_for_admin(downstream, monkeypatch):
    async def _bump(_db):
        return None

    monkeypatch.setattr(admin_mod, "bump_menu_cache_version", _bump)
    req, _ = _request(["ADM"])
    payload = admin_mod.RoleMenuPermissionUpdateIn(role_id="ADM", permissions=[])
    resp = await admin_mod.put_role_menu_permission(payload, req, user_id="ACTOR")
    assert resp.status_code == 200


# ── PUT /users/{id}/profile — data + role dalam satu request ─────────────────

def _profile(roles):
    return admin_mod.UserProfileIn(display_name="Ani", primary_branch="001", branch_access="single", roles=roles)


async def test_profile_self_change_blocked(downstream):
    req, _ = _request(["ADM"], user_id="BUDI")
    resp = await admin_mod.update_user_profile("BUDI", _profile(["KEU"]), req, user_id="BUDI")
    assert resp.status_code == 403 and _code(resp) == "FORBIDDEN_SELF_CHANGE"
    assert downstream["writes"] == []


async def test_profile_non_admin_cannot_grant_adm_nothing_written(downstream):
    downstream["roles"] = ["KEU"]
    req, _ = _request(["SPVADM"])
    resp = await admin_mod.update_user_profile("ANI", _profile(["KEU", "adm"]), req, user_id="ACTOR")
    assert resp.status_code == 403 and _code(resp) == "FORBIDDEN_ADMIN_ROLE"
    assert downstream["writes"] == []  # data user pun tidak ikut tersimpan


async def test_profile_non_admin_cannot_touch_admin_target(downstream):
    downstream["roles"] = ["ADM"]
    req, _ = _request(["SPVADM"])
    resp = await admin_mod.update_user_profile("BOSS", _profile(["ADM"]), req, user_id="ACTOR")
    assert resp.status_code == 403 and _code(resp) == "FORBIDDEN_ADMIN_TARGET"
    assert downstream["writes"] == []


async def test_profile_lookup_failure_fails_closed(downstream):
    downstream["detail_status"] = 500
    req, _ = _request(["SPVADM"])
    resp = await admin_mod.update_user_profile("ANI", _profile(["KEU"]), req, user_id="ACTOR")
    assert resp.status_code == 502
    assert downstream["writes"] == []


async def test_profile_single_write_and_single_audit(downstream):
    downstream["roles"] = ["KEU"]
    req, audit = _request(["SPVADM"])
    resp = await admin_mod.update_user_profile("ani", _profile(["acc", "KEU", " "]), req, user_id="ACTOR")
    assert resp.status_code == 200
    assert downstream["writes"] == [(
        "PUT", "/api/appadmin/users/ANI/profile",
        {"display_name": "Ani", "primary_branch": "001", "branch_access": "single",
         "roles": ["ACC", "KEU"], "updated_by": "ACTOR"},
    )]
    assert [e for e, _ in audit.events] == ["user_profile_updated"]
    assert audit.events[0][1]["payload"]["roles"] == ["ACC", "KEU"]


def test_profile_rejects_bad_branch_access_and_branch_code():
    with pytest.raises(Exception):
        admin_mod.UserProfileIn(display_name="A", primary_branch="001", branch_access="x", roles=[])
    with pytest.raises(Exception):
        admin_mod.UserProfileIn(display_name="A", primary_branch="0'1", roles=[])
