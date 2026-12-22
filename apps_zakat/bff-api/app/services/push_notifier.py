"""Delivery and periodic polling of pending approval submissions."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import socket
from urllib.parse import urlsplit

import requests
from pywebpush import WebPushException, webpush

from app.modules.finance.monitoring import _flatten_list, pending_scope
from app.services.auth import get_menus_for_roles, profile_session_fields
from app.services.identity_client import IdentityUserNotFound
from app.services.proxy import get_api_python
from app.shared import db

logger = logging.getLogger(__name__)
_LOCK_ID = 203020
_AUTHORIZATION_URL = "/finance/monitoring/authorization"


async def delete_user_subscriptions(user_id: str) -> None:
    await db.execute("DELETE FROM isf_auth.push_subscription WHERE user_id = $1", user_id)


async def delete_device_subscription(user_id: str, endpoint: str) -> None:
    """Logout per perangkat: hanya subscription perangkat yang logout (milik user itu)."""
    await db.execute(
        "DELETE FROM isf_auth.push_subscription WHERE user_id = $1 AND endpoint = $2",
        user_id, endpoint,
    )


class PushSession(requests.Session):
    """Reject redirects and non-public push destinations."""
    def __init__(self):
        super().__init__()
        self.trust_env = False

    def send(self, request, **kwargs):
        target = urlsplit(request.url)
        if target.scheme != "https" or not target.hostname:
            raise ValueError("Invalid push destination")
        addresses = socket.getaddrinfo(target.hostname, target.port or 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(addr[4][0]).is_global for addr in addresses):
            raise ValueError("Non-public push destination")
        kwargs["allow_redirects"] = False
        return super().send(request, **kwargs)


def _deliver(subscription, payload, cfg):
    with PushSession() as session:
        return webpush(
            subscription_info={
                "endpoint": subscription["endpoint"],
                "keys": {"p256dh": subscription["p256dh"], "auth": subscription["auth"]},
            },
            data=json.dumps(payload),
            vapid_private_key=cfg.vapid_private_key,
            vapid_claims={"sub": cfg.vapid_subject},
            ttl=3600,
            headers={"Urgency": "normal"},
            timeout=10,
            requests_session=session,
        )


async def send_push(conn, subscription, payload: dict, cfg) -> bool:
    try:
        await asyncio.to_thread(_deliver, subscription, payload, cfg)
    except Exception as exc:
        if isinstance(exc, WebPushException) and exc.response is not None and exc.response.status_code in (404, 410):
            await conn.execute("DELETE FROM isf_auth.push_subscription WHERE id = $1", subscription["id"])
        else:
            logger.warning("Push failed subscription_id=%s type=%s", subscription["id"], type(exc).__name__)
        return False
    return True


async def pending_ids(user_id: str, scope: dict, identity_key: str | None = None) -> set[int]:
    ids: set[int] = set()
    own_ids = {user_id.strip().upper(), (identity_key or user_id).strip().upper()}
    page = 1
    while True:
        response = await get_api_python(
            "/api/finance/monitoring/authorization/submissions/",
            params={**scope, "status": "PENDING", "page": page, "page_size": 200},
        )
        response.raise_for_status()
        raw = _flatten_list(response.json())
        ids.update(
            int(row["id"]) for row in raw["data"]
            if str(row["submitted_by"]).strip().upper() not in own_ids
        )
        if page >= raw["pagination"]["total_pages"]:
            return ids
        page += 1


def pending_payload(ids: set[int], last_seen: int | None) -> dict | None:
    new_ids = {sid for sid in ids if sid > (last_seen or 0)}
    if not new_ids:
        return None
    url = _AUTHORIZATION_URL
    if len(new_ids) == 1:
        url += f"?id={next(iter(new_ids))}"
    return {
        "title": "Otorisasi",
        "body": f"Ada {len(ids)} submission menunggu otorisasi",
        "url": url,
        "tag": "authz-pending",
    }


async def poll_user(conn, user_id: str, identity, auth_db, cfg) -> None:
    user = await auth_db.get_user_by_id(user_id)
    if not user:
        await conn.execute("DELETE FROM isf_auth.push_subscription WHERE user_id = $1", user_id)
        return
    # Auth IDs can be generated usr_*; identity uses enterprise.userapp.id_user (username).
    identity_key = user["username"]
    try:
        profile = await identity.fetch_profile(identity_key)
    except IdentityUserNotFound:
        await conn.execute("DELETE FROM isf_auth.push_subscription WHERE user_id = $1", user_id)
        return
    if str(profile.get("status", "")).lower() != "active":
        await conn.execute("DELETE FROM isf_auth.push_subscription WHERE user_id = $1", user_id)
        return
    fields = profile_session_fields(profile)
    if fields["branch_access"] != "all" and not fields["primary_branch"]:
        return
    menus = await get_menus_for_roles(fields["roles"], auth_db)
    scope = pending_scope(menus, fields)
    if scope is None:
        return
    ids = await pending_ids(user_id, scope, identity_key)
    if not ids:
        return
    # Lock each current row while delivering so owner changes/deletion serialize with delivery.
    subscriptions = await conn.fetch("SELECT id FROM isf_auth.push_subscription WHERE user_id = $1", user_id)
    for row in subscriptions:
        async with conn.transaction():
            sub = await conn.fetchrow(
                "SELECT * FROM isf_auth.push_subscription WHERE id = $1 AND user_id = $2 FOR UPDATE",
                row["id"], user_id,
            )
            if not sub:
                continue
            payload = pending_payload(ids, sub["last_seen_max_id"])
            if payload and await send_push(conn, sub, payload, cfg):
                await conn.execute(
                    "UPDATE isf_auth.push_subscription SET last_seen_max_id = $1, last_used_at = NOW() WHERE id = $2",
                    max(ids), sub["id"],
                )


async def poll_tick(identity, auth_db, cfg) -> None:
    async with db.get_pool().acquire() as conn:
        if not await conn.fetchval("SELECT pg_try_advisory_lock(CAST($1 AS bigint))", _LOCK_ID):
            return
        try:
            users = await conn.fetch("SELECT DISTINCT user_id FROM isf_auth.push_subscription")
            for row in users:
                try:
                    await poll_user(conn, row["user_id"], identity, auth_db, cfg)
                except Exception as exc:
                    logger.warning("Push user poll failed type=%s", type(exc).__name__)
        finally:
            await conn.execute("SELECT pg_advisory_unlock(CAST($1 AS bigint))", _LOCK_ID)


async def run_poller(identity, auth_db, cfg) -> None:
    while True:
        try:
            await poll_tick(identity, auth_db, cfg)
        except Exception as exc:
            logger.warning("Push tick failed type=%s", type(exc).__name__)
        await asyncio.sleep(max(1, cfg.push_poll_seconds))
