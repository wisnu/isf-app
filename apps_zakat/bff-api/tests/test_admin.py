"""Admin role-menu-permission (`/api/appadmin/role-menu-permission`) — gate `appadmin.role_menu`."""

from __future__ import annotations

import asyncio
import json

import asyncpg
import httpx
import pytest

from app.modules.appadmin import admin as admin_mod

URL = "/api/appadmin/role-menu-permission"


def _login_as(client, mock_identity, username: str, password: str, role_id: str) -> None:
    mock_identity.set_profile(username, roles=[{"role_id": role_id, "role_name": role_id}])
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text


def _user_id(dsn: str, username: str) -> str:
    async def _q():
        conn = await asyncpg.connect(dsn)
        try:
            return await conn.fetchval("SELECT id FROM isf_auth.users WHERE username = $1", username)
        finally:
            await conn.close()

    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(_q())
    finally:
        loop.close()


@pytest.fixture
def fake_post(monkeypatch):
    captured: dict = {}

    async def _post(path, *, json_body, method="POST", params=None):
        captured.update(path=path, body=json_body, method=method)
        return httpx.Response(
            200,
            json={"data": {"added_count": 1, "removed_count": 2}, "meta": {"request_id": "x"}},
        )

    monkeypatch.setattr(admin_mod, "post_api_python", _post)
    return captured


def test_admin_get_denied_when_not_authenticated(client):
    assert client.get(URL, params={"role_id": "ADM"}).status_code == 401


def test_admin_get_denied_when_role_lacks_menu(client, mock_identity, grant_menus):
    grant_menus("KEU", "dashboard.overview")
    _login_as(client, mock_identity, "finance.a", "finance123", "KEU")
    response = client.get(URL, params={"role_id": "ADM"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "MENU_DENIED"


def test_admin_get_allowed_with_view(client, mock_identity, grant_menus, monkeypatch):
    calls = []

    async def fake_get(path, params=None):
        calls.append((path, params))
        return httpx.Response(200, json={"data": {"permissions": []}, "meta": {"request_id": "x"}})

    monkeypatch.setattr(admin_mod, "get_api_python", fake_get)
    grant_menus("ADM", "appadmin.role_menu")
    _login_as(client, mock_identity, "admin", "admin123", "ADM")
    response = client.get(URL, params={"role_id": "KEU"})
    assert response.status_code == 200
    assert response.json()["data"] == {"permissions": []}
    assert calls == [("/api/appadmin/role-menu-permission", {"role_id": "KEU"})]


def test_admin_put_requires_edit_action(client, mock_identity, grant_menus, fake_post):
    grant_menus("ADM", "appadmin.role_menu")  # hanya view → PUT butuh edit
    _login_as(client, mock_identity, "admin", "admin123", "ADM")
    response = client.put(URL, json={"role_id": "KEU", "permissions": []})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "MENU_DENIED"
    assert fake_post == {}


def test_admin_put_injects_updated_by_from_session(client, mock_identity, grant_menus, fake_post, settings):
    grant_menus("ADM", "appadmin.role_menu", actions=("view", "edit"))
    _login_as(client, mock_identity, "admin", "admin123", "ADM")
    user_id = _user_id(settings.isf_auth_database_url, "ADMIN")
    response = client.put(
        URL,
        json={
            "role_id": "KEU",
            "permissions": [{"menu_key": "dashboard.overview", "actions": ["view"]}],
            "updated_by": "SPOOFED",
        },
    )
    assert response.status_code == 200
    assert fake_post["method"] == "PUT"
    assert fake_post["path"] == "/api/appadmin/role-menu-permission"
    # updated_by di-inject BFF dari session, bukan dari client.
    assert user_id
    assert fake_post["body"]["updated_by"] == user_id


def test_admin_put_audits_on_success(client, mock_identity, grant_menus, fake_post, settings):
    grant_menus("ADM", "appadmin.role_menu", actions=("view", "edit"))
    _login_as(client, mock_identity, "admin", "admin123", "ADM")
    response = client.put(URL, json={"role_id": "KEU", "permissions": []})
    assert response.status_code == 200

    async def get_audit():
        conn = await asyncpg.connect(settings.isf_auth_database_url)
        try:
            return await conn.fetchrow(
                "SELECT event, payload FROM isf_auth.audit_log "
                "WHERE event='role_menu_permission_updated' ORDER BY ts DESC LIMIT 1"
            )
        finally:
            await conn.close()

    loop = asyncio.new_event_loop()
    try:
        row = loop.run_until_complete(get_audit())
    finally:
        loop.close()
    assert row is not None
    payload = row["payload"]
    if isinstance(payload, str):
        payload = json.loads(payload)
    assert payload == {"role_id": "KEU", "added_count": 1, "removed_count": 2}
