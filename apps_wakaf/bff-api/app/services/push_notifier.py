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

from app.modules.finance.monitoring import _ENTITY_MENU, _flatten_list, pending_scope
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


def _host_allowed(hostname: str, allowed_hosts: str) -> bool:
    host = hostname.lower().rstrip(".")
    for raw in allowed_hosts.split(","):
        pattern = raw.strip().lower()
        if not pattern:
            continue
        if pattern.startswith("*."):
            if host.endswith(pattern[1:]) and host != pattern[2:]:
                return True
        elif host == pattern:
            return True
    return False


def is_allowed_push_endpoint(url: str, allowed_hosts: str) -> bool:
    """Hanya https://<host layanan push resmi>[:443]/... — bukan IP literal, bukan host lain (SSRF/tarpit)."""
    try:
        target = urlsplit(url)
        port = target.port
    except ValueError:
        return False
    if target.scheme != "https" or not target.hostname or port not in (None, 443):
        return False
    try:
        ipaddress.ip_address(target.hostname)
        return False
    except ValueError:
        pass
    return _host_allowed(target.hostname, allowed_hosts)


class PushSession(requests.Session):
    """Reject redirects, non-allowlisted hosts and non-public push destinations."""
    def __init__(self, allowed_hosts: str):
        super().__init__()
        self.trust_env = False
        self.allowed_hosts = allowed_hosts

    def send(self, request, **kwargs):
        target = urlsplit(request.url)
        if not is_allowed_push_endpoint(request.url, self.allowed_hosts):
            raise ValueError("Invalid push destination")
        addresses = socket.getaddrinfo(target.hostname, target.port or 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(addr[4][0]).is_global for addr in addresses):
            raise ValueError("Non-public push destination")
        kwargs["allow_redirects"] = False
        return super().send(request, **kwargs)


def _deliver(subscription, payload, cfg):
    with PushSession(cfg.push_allowed_hosts) as session:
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


_MAX_PARALLEL_DELIVERIES = 5


async def deliver(subscription, payload: dict, cfg) -> str:
    """Kirim satu push tanpa menyentuh DB: 'ok' | 'gone' (endpoint 404/410) | 'failed'."""
    try:
        await asyncio.to_thread(_deliver, subscription, payload, cfg)
    except Exception as exc:
        if isinstance(exc, WebPushException) and exc.response is not None and exc.response.status_code in (404, 410):
            return "gone"
        logger.warning("Push failed subscription_id=%s type=%s", subscription["id"], type(exc).__name__)
        return "failed"
    return "ok"


async def send_push(conn, subscription, payload: dict, cfg) -> bool:
    outcome = await deliver(subscription, payload, cfg)
    if outcome == "gone":
        await conn.execute("DELETE FROM isf_auth.push_subscription WHERE id = $1", subscription["id"])
    return outcome == "ok"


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
            if row.get("entity_type") in _ENTITY_MENU
            and row.get("status") == "PENDING"
            and not row.get("dispatched_at")
            and str(row["submitted_by"]).strip().upper() not in own_ids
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
    if not user or user.get("status", "active") != "active":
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
    # Kunci semua baris user selama pengiriman (pergantian pemilik/hapus menunggu), kirim paralel terbatas
    # agar satu perangkat lambat tidak menahan perangkat lain; hasil dicatat berurutan pada koneksi yang sama.
    async with conn.transaction():
        subscriptions = await conn.fetch(
            "SELECT * FROM isf_auth.push_subscription WHERE user_id = $1 ORDER BY id FOR UPDATE", user_id,
        )
        jobs = [(sub, payload) for sub in subscriptions
                if (payload := pending_payload(ids, sub["last_seen_max_id"]))]
        if not jobs:
            return
        limit = asyncio.Semaphore(_MAX_PARALLEL_DELIVERIES)

        async def bounded(sub, payload):
            async with limit:
                return await deliver(sub, payload, cfg)

        outcomes = await asyncio.gather(*(bounded(sub, payload) for sub, payload in jobs))
        for (sub, _), outcome in zip(jobs, outcomes):
            if outcome == "ok":
                await conn.execute(
                    "UPDATE isf_auth.push_subscription SET last_seen_max_id = $1, last_used_at = NOW() WHERE id = $2",
                    max(ids), sub["id"],
                )
            elif outcome == "gone":
                await conn.execute("DELETE FROM isf_auth.push_subscription WHERE id = $1", sub["id"])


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
