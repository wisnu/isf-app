"""Web Push unit tests with in-memory auth and mocked delivery/downstream."""

import asyncio
from contextlib import asynccontextmanager
import json
import time
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from pywebpush import WebPushException

from app.main import create_app
from app.modules.core import push
from app.modules.finance import monitoring
from app.services import push_notifier as notifier
from app.services.identity_client import IdentityUserNotFound
from app.shared.config import Settings
from tests.conftest import CSRF_HEADERS

MENU = "finance.monitoring.authorization"
SUB = {"endpoint": "https://fcm.googleapis.com/fcm/send/qa-device", "keys": {"p256dh": "example", "auth": "example"}}


def enabled_settings():
    return Settings(
        app_env="test", vapid_public_key="public-placeholder",
        vapid_private_key="private-placeholder", vapid_subject="mailto:test@example.invalid",
    )


@pytest.fixture
def push_client(monkeypatch, mock_identity):
    cfg = enabled_settings()
    app = create_app(cfg)
    mock_identity.set_profile("APPROVER", roles=[{"id_peran": "R"}])
    app.state.identity_client = mock_identity
    app.state.settings = cfg
    app.state.auth_db = Mock(
        get_user_by_id=AsyncMock(return_value={"username": "APPROVER", "session_version": 0}),
        get_menu_cache_version=AsyncMock(return_value=1),
        get_menus_by_roles=AsyncMock(return_value=[{"menu_key": MENU, "actions": ["view", "edit"]}]),
        bump_session_version=AsyncMock(return_value=1),
    )
    app.state.audit = Mock(log=AsyncMock())
    execute = AsyncMock()
    monkeypatch.setattr(push.db, "execute", execute)
    monkeypatch.setattr(push.db, "fetch_one", AsyncMock(return_value={"n": 0}))

    @app.post("/test-login")
    async def login(request: Request):
        request.session.update(user_id="usr_approver", identity_key="APPROVER",
                               iat=time.time(), last_seen=time.time(), sv=0)
        return {}

    # No lifespan: tests use injected state and never initialize a database pool.
    client = TestClient(app, headers=CSRF_HEADERS)
    assert client.post("/test-login").status_code == 200
    yield client, app, execute
    client.close()


def test_config_and_disabled(push_client):
    client, app, _ = push_client
    assert client.get("/api/push/config").json()["data"] == {
        "enabled": True, "eligible": True, "public_key": "public-placeholder",
    }
    app.state.settings.vapid_private_key = ""
    assert client.get("/api/push/config").json()["data"] == {
        "enabled": False, "eligible": True, "public_key": None,
    }
    assert client.post("/api/push/subscription", json=SUB).status_code == 503


def test_subscription_owner_and_validation(push_client):
    client, _, execute = push_client
    assert client.post("/api/push/subscription", json={**SUB, "user_id": "other"}).json()["data"]["subscribed"]
    query, owner, endpoint, *rest = execute.await_args.args
    assert isinstance(rest[-1], int) and "CAST($6 AS BIGINT)" in query
    assert owner == "usr_approver" and endpoint == SUB["endpoint"]
    assert "ON CONFLICT (endpoint)" in query and "ELSE NULL" in query
    assert client.post("/api/push/subscription", json={**SUB, "endpoint": "http://example.invalid"}).status_code == 422
    assert client.request("DELETE", "/api/push/subscription", json={"endpoint": SUB["endpoint"]}).json()["data"] == {"subscribed": False}
    query, endpoint, owner = execute.await_args.args
    assert "AND user_id = $2" in query and owner == "usr_approver"


def test_csrf_auth_logout(push_client):
    client, _, execute = push_client
    assert client.post("/api/push/subscription", json=SUB, headers={"X-Requested-With": ""}).status_code == 403
    execute.reset_mock()
    assert client.post("/api/auth/logout", json={"push_endpoint": SUB["endpoint"]}).status_code == 200
    query, owner, endpoint = execute.await_args.args
    assert "WHERE user_id = $1 AND endpoint = $2" in query
    assert (owner, endpoint) == ("usr_approver", SUB["endpoint"])
    assert client.get("/api/push/config").status_code == 401
    assert client.post("/api/push/subscription", json=SUB).status_code == 401


def test_logout_without_endpoint_keeps_other_devices(push_client):
    client, _, execute = push_client
    execute.reset_mock()
    assert client.post("/api/auth/logout").status_code == 200
    assert not any("push_subscription" in str(call.args[0]) for call in execute.await_args_list)


def test_ineligible(push_client):
    from app.services.auth import invalidate_menu_cache

    client, app, _ = push_client
    app.state.auth_db.get_menus_by_roles.return_value = []
    invalidate_menu_cache()
    assert client.get("/api/push/config").json()["data"]["eligible"] is False
    assert client.post("/api/push/subscription", json=SUB).status_code == 403


def test_rate_limit(push_client, monkeypatch):
    client, _, _ = push_client
    reserve = AsyncMock(side_effect=[{"user_id": "usr_approver"}, None])
    monkeypatch.setattr(push.db, "fetch_one", reserve)
    conn = Mock(fetch=AsyncMock(return_value=[]))

    @asynccontextmanager
    async def acquire():
        yield conn

    monkeypatch.setattr(push.db, "get_pool", lambda: Mock(acquire=acquire))
    assert client.post("/api/push/test").json()["data"] == {"sent": 0}
    assert client.post("/api/push/test").status_code == 429
    assert "INTERVAL '30 seconds'" in reserve.await_args.args[0]


@pytest.mark.parametrize("menus, expected_include", [
    ([], False),
    ([{"menu_key": MENU, "actions": ["edit"]}], True),
    ([{"menu_key": MENU, "actions": ["view"]}], False),
    ([{"menu_key": "finance.parameter.budget_owner.edit", "actions": ["edit"]}], False),
])
def test_visibility(menus, expected_include):
    assert monitoring.can_approve_pending(menus) == expected_include
    scope = monitoring.pending_scope(menus, {"branch_access": "single", "primary_branch": "002"})
    if not expected_include:
        assert scope is None
    else:
        assert scope["branch"] == "002" and scope["branch_access"] == "single"


@pytest.mark.asyncio
async def test_pending_pages_and_payload(monkeypatch):
    downstream = AsyncMock(side_effect=[
        httpx.Response(200, request=httpx.Request("GET", "http://api.invalid"), json={
            "data": {"rows": [{"id": 9, "entity_type": "budget_owner", "status": "PENDING", "submitted_by": "usr_approver"}, {"id": 10, "entity_type": "budget_owner", "status": "PENDING", "submitted_by": "other"}],
                     "pagination": {"total_pages": 2}},
        }),
        httpx.Response(200, request=httpx.Request("GET", "http://api.invalid"), json={
            "data": [{"id": 11, "entity_type": "budget_owner", "status": "PENDING", "submitted_by": "other"}, {"id": 12, "entity_type": "budget_owner", "status": "PENDING", "submitted_by": "APPROVER"}, {"id": 13, "entity_type": "unknown", "status": "PENDING", "submitted_by": "other"}, {"id": 14, "entity_type": "budget_owner", "status": "PROCESSING", "submitted_by": "other"}],
            "pagination": {"total_pages": 2},
        }),
    ])
    monkeypatch.setattr(notifier, "get_api_python", downstream)
    ids = await notifier.pending_ids("usr_approver", {"branch": "002", "branch_access": "single"}, "APPROVER")
    assert ids == {10, 11}
    assert downstream.await_args.kwargs["params"]["page"] == 2
    assert downstream.await_args.kwargs["params"]["status"] == "PENDING"
    assert notifier.pending_payload(ids, 11) is None
    assert notifier.pending_payload(set(), None) is None
    assert notifier.pending_payload(ids, 10) == {
        "title": "Otorisasi", "body": "Ada 2 submission menunggu otorisasi",
        "url": "/finance/monitoring/authorization?id=11", "tag": "authz-pending",
    }
    assert notifier.pending_payload(ids, None)["url"] == "/finance/monitoring/authorization"


@pytest.mark.asyncio
async def test_delivery_and_gone(monkeypatch):
    conn = Mock(execute=AsyncMock())
    sub = {"id": 7, "endpoint": SUB["endpoint"], **SUB["keys"]}
    payload = notifier.pending_payload({3}, None)
    webpush = Mock()
    monkeypatch.setattr(notifier, "webpush", webpush)
    assert await notifier.send_push(conn, sub, payload, enabled_settings())
    assert json.loads(webpush.call_args.kwargs["data"]) == payload
    assert webpush.call_args.kwargs["ttl"] == 3600
    assert webpush.call_args.kwargs["headers"] == {"Urgency": "normal"}
    webpush.side_effect = WebPushException("gone", response=httpx.Response(410))
    assert not await notifier.send_push(conn, sub, payload, enabled_settings())
    conn.execute.assert_awaited_once_with("DELETE FROM isf_auth.push_subscription WHERE id = $1", 7)


@pytest.mark.asyncio
async def test_missing_identity_cleanup():
    conn = Mock(execute=AsyncMock())
    identity = Mock(fetch_profile=AsyncMock(side_effect=IdentityUserNotFound("APPROVER")))
    auth_db = Mock(get_user_by_id=AsyncMock(return_value={"username": "APPROVER"}))
    await notifier.poll_user(conn, "usr_approver", identity, auth_db, enabled_settings())
    identity.fetch_profile.assert_awaited_once_with("APPROVER")
    conn.execute.assert_awaited_once_with("DELETE FROM isf_auth.push_subscription WHERE user_id = $1", "usr_approver")


@pytest.mark.asyncio
async def test_poll_user_updates_watermark(monkeypatch):
    @asynccontextmanager
    async def transaction():
        yield

    sub = {"id": 7, "last_seen_max_id": 4}
    conn = Mock(
        fetch=AsyncMock(side_effect=[[sub], [{**sub, "last_seen_max_id": 8}]]),
        execute=AsyncMock(),
        transaction=transaction,
    )
    identity = Mock(fetch_profile=AsyncMock(return_value={
        "status": "active", "roles": [{"id_peran": "R"}],
        "branch_access": "single", "primary_branch": "002",
    }))
    auth_db = Mock(get_user_by_id=AsyncMock(return_value={"username": "APPROVER"}))
    monkeypatch.setattr(notifier, "get_menus_for_roles", AsyncMock(return_value=[
        {"menu_key": MENU, "actions": ["edit"]},
    ]))
    pending = AsyncMock(return_value={3, 8})
    send = AsyncMock(return_value="ok")
    monkeypatch.setattr(notifier, "pending_ids", pending)
    monkeypatch.setattr(notifier, "deliver", send)
    await notifier.poll_user(conn, "usr_approver", identity, auth_db, enabled_settings())
    await notifier.poll_user(conn, "usr_approver", identity, auth_db, enabled_settings())
    send.assert_awaited_once()
    assert send.await_args.args[1]["url"].endswith("?id=8")
    assert pending.await_args.args[1]["branch"] == "002"
    assert "exclude_entity_type" not in pending.await_args.args[1]
    assert conn.execute.await_count == 1
    assert conn.execute.await_args.args[1:] == (8, 7)


@pytest.mark.parametrize("url, ok", [
    ("https://fcm.googleapis.com/fcm/send/x", True),
    ("https://web.push.apple.com/abc", True),
    ("https://updates.push.services.mozilla.com/wpush/v2/x", True),
    ("https://wns2-par02p.notify.windows.com/w/?token=x", True),
    ("https://fcm.googleapis.com:443/fcm/send/x", True),
    ("https://fcm.googleapis.com:8443/fcm/send/x", False),
    ("http://fcm.googleapis.com/fcm/send/x", False),
    ("https://evil.example/fcm.googleapis.com", False),
    ("https://fcm.googleapis.com.evil.example/x", False),
    ("https://evilpush.apple.com/x", False),
    ("https://push.apple.com/x", False),
    ("https://127.0.0.1/x", False),
    ("https://[::1]/x", False),
    ("https://user@fcm.googleapis.com/x", True),
])
def test_endpoint_allowlist(url, ok):
    assert notifier.is_allowed_push_endpoint(url, enabled_settings().push_allowed_hosts) is ok


def test_subscription_rejects_unknown_host_and_device_limit(push_client, monkeypatch):
    client, app, execute = push_client
    execute.reset_mock()
    bad = {**SUB, "endpoint": "https://evil.example/push"}
    assert client.post("/api/push/subscription", json=bad).status_code == 422
    monkeypatch.setattr(push.db, "fetch_one", AsyncMock(return_value={"n": app.state.settings.push_max_devices_per_user}))
    res = client.post("/api/push/subscription", json=SUB)
    assert res.status_code == 422 and res.json()["error"]["code"] == "PUSH_DEVICE_LIMIT"
    execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_poll_user_parallel_and_gone(monkeypatch):
    @asynccontextmanager
    async def transaction():
        yield

    subs = [{"id": i, "last_seen_max_id": None} for i in (1, 2, 3)]
    conn = Mock(fetch=AsyncMock(return_value=subs), execute=AsyncMock(), transaction=transaction)
    identity = Mock(fetch_profile=AsyncMock(return_value={
        "status": "active", "roles": [{"id_peran": "R"}], "branch_access": "all", "primary_branch": "001",
    }))
    auth_db = Mock(get_user_by_id=AsyncMock(return_value={"username": "APPROVER"}))
    monkeypatch.setattr(notifier, "get_menus_for_roles", AsyncMock(return_value=[{"menu_key": MENU, "actions": ["edit"]}]))
    monkeypatch.setattr(notifier, "pending_ids", AsyncMock(return_value={5}))
    started = []
    gate = asyncio.Event()

    async def slow_deliver(sub, payload, cfg):
        started.append(sub["id"])
        if len(started) == 3:
            gate.set()
        await asyncio.wait_for(gate.wait(), 1)  # serial delivery would time out here
        return {1: "ok", 2: "gone", 3: "failed"}[sub["id"]]

    monkeypatch.setattr(notifier, "deliver", slow_deliver)
    await notifier.poll_user(conn, "usr_approver", identity, auth_db, enabled_settings())
    calls = [c.args for c in conn.execute.await_args_list]
    assert calls[0][1:] == (5, 1) and "last_seen_max_id" in calls[0][0]
    assert calls[1] == ("DELETE FROM isf_auth.push_subscription WHERE id = $1", 2)
    assert len(calls) == 2
