"""Opaque, revocable HTTP sessions stored in the portal auth database."""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie

from starlette.datastructures import MutableHeaders
from starlette.requests import HTTPConnection

logger = logging.getLogger(__name__)


def now():
    return datetime.now(timezone.utc)


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def decode(row):
    if row is None:
        return None
    result = dict(row)
    if isinstance(result["data"], str):
        result["data"] = json.loads(result["data"])
    return result


class PostgresSessionStore:
    def __init__(self, pool):
        self.pool = pool

    async def load(self, digest, idle):
        return decode(await self.pool.fetchrow(
            """SELECT * FROM isf_auth.user_session WHERE token_hash=$1
               AND expires_at > NOW() AND last_seen_at > NOW()-$2::interval""",
            digest, timedelta(seconds=idle),
        ))

    async def create(self, digest, data, method, agent, ip, expires, old_id=None):
        async with self.pool.acquire() as conn, conn.transaction():
            if old_id is not None:
                await conn.execute("DELETE FROM isf_auth.user_session WHERE id=$1", old_id)
            return await conn.fetchval(
                """INSERT INTO isf_auth.user_session
                   (token_hash,user_id,data,auth_method,user_agent,ip,expires_at)
                   VALUES ($1,$2,$3::jsonb,$4,$5,$6,$7) RETURNING id""",
                digest, data.get("user_id"), json.dumps(data), method, agent, ip, expires,
            )

    async def update(self, session_id, changes, removed, touch):
        await self.pool.execute(
            """UPDATE isf_auth.user_session SET
               data=(data-$2::text[]) || CASE
                   WHEN $4 AND last_seen_at<=NOW()-INTERVAL '60 seconds' THEN $3::jsonb
                   ELSE $3::jsonb-'last_seen' END,
               last_seen_at=CASE WHEN $4 AND last_seen_at<=NOW()-INTERVAL '60 seconds'
                   THEN NOW() ELSE last_seen_at END
               WHERE id=$1 AND expires_at>NOW()
                 AND (cardinality($2::text[])>0 OR ($3::jsonb-'last_seen')<>'{}'::jsonb
                      OR ($4 AND last_seen_at<=NOW()-INTERVAL '60 seconds'))""",
            session_id, removed, json.dumps(changes), touch,
        )

    async def consume(self, session_id, key, expected):
        return await self.pool.fetchval(
            """UPDATE isf_auth.user_session SET data=data-$2::text
               WHERE id=$1 AND expires_at>NOW() AND data->$2::text=$3::jsonb
               RETURNING id""", session_id, key, json.dumps(expected),
        ) is not None

    async def delete(self, session_id):
        await self.pool.execute("DELETE FROM isf_auth.user_session WHERE id=$1", session_id)

    async def list_active(self, user_id, idle):
        return await self.pool.fetch(
            """SELECT s.* FROM isf_auth.user_session s JOIN isf_auth.users u ON u.id=s.user_id
               WHERE s.user_id=$1 AND s.expires_at>NOW() AND s.last_seen_at>NOW()-$2::interval
               AND u.status='active' AND s.data->>'sv'=u.session_version::text ORDER BY s.last_seen_at DESC""",
            user_id, timedelta(seconds=idle),
        )

    async def revoke(self, user_id, session_id, others=False):
        async with self.pool.acquire() as conn, conn.transaction():
            rows = await conn.fetch(
                """DELETE FROM isf_auth.user_session WHERE user_id=$1
                   AND ((NOT $3 AND id=$2) OR ($3 AND id<>$2)) RETURNING id""",
                user_id, session_id, others,
            )
            ids = [row["id"] for row in rows]
            await conn.execute(
                "DELETE FROM isf_auth.push_subscription WHERE user_id=$1 AND session_id=ANY($2::bigint[])",
                user_id, ids,
            )
            return ids

    async def count_recent_anonymous(self, ip, seconds):
        return await self.pool.fetchval(
            """SELECT COUNT(*) FROM isf_auth.user_session
               WHERE user_id IS NULL AND ip=$1 AND created_at>NOW()-$2::interval""",
            ip, timedelta(seconds=seconds),
        )

    async def cleanup(self, idle):
        await self.pool.execute(
            "DELETE FROM isf_auth.user_session WHERE expires_at<=NOW() OR last_seen_at<=NOW()-$1::interval",
            timedelta(seconds=idle),
        )


class MemorySessionStore:
    """Test store with the same lifecycle and no external dependencies."""
    def __init__(self):
        self.rows = {}
        self.next_id = 1

    def active(self, row, idle):
        return row["expires_at"] > now() and row["last_seen_at"] > now()-timedelta(seconds=idle)

    async def load(self, digest, idle):
        return next((copy.deepcopy(r) for r in self.rows.values()
                     if r["token_hash"] == digest and self.active(r, idle)), None)

    async def create(self, digest, data, method, agent, ip, expires, old_id=None):
        self.rows.pop(old_id, None)
        session_id = self.next_id
        self.next_id += 1
        self.rows[session_id] = dict(id=session_id, token_hash=digest, data=copy.deepcopy(data),
                                     user_id=data.get("user_id"), auth_method=method,
                                     user_agent=agent, ip=ip, expires_at=expires,
                                     created_at=now(), last_seen_at=now())
        return session_id

    async def update(self, session_id, changes, removed, touch):
        row = self.rows.get(session_id)
        if row and row["expires_at"] > now():
            for key in removed:
                row["data"].pop(key, None)
            changes = copy.deepcopy(changes)
            if touch and (now()-row["last_seen_at"]).total_seconds() >= 60:
                row["last_seen_at"] = now()
            else:
                changes.pop("last_seen", None)
            row["data"].update(changes)

    async def consume(self, session_id, key, expected):
        row = self.rows.get(session_id)
        if row and row["expires_at"] > now() and row["data"].get(key) == expected:
            del row["data"][key]
            return True
        return False

    async def delete(self, session_id):
        self.rows.pop(session_id, None)

    async def list_active(self, user_id, idle):
        return sorted((copy.deepcopy(r) for r in self.rows.values()
                       if r["user_id"] == user_id and self.active(r, idle)),
                      key=lambda r: r["last_seen_at"], reverse=True)

    async def revoke(self, user_id, session_id, others=False):
        ids = [r["id"] for r in self.rows.values()
               if r["user_id"] == user_id and (r["id"] != session_id if others else r["id"] == session_id)]
        for item in ids:
            await self.delete(item)
        return ids

    async def count_recent_anonymous(self, ip, seconds):
        since = now()-timedelta(seconds=seconds)
        return sum(1 for r in self.rows.values()
                   if r["user_id"] is None and r["ip"] == ip and r["created_at"] > since)

    async def cleanup(self, idle):
        for row in list(self.rows.values()):
            if not self.active(row, idle):
                await self.delete(row["id"])


ANON_SESSIONS_PER_IP_PER_MINUTE = 30


async def anonymous_session_allowed(request) -> bool:
    """Batasi pembuatan sesi anonim (challenge passkey / state OAuth) per IP: cegah DoS tabel sesi."""
    if getattr(request.state, "session_id", None) is not None:
        return True  # memakai baris sesi yang sudah ada
    store = getattr(request.state, "session_store", None)
    if store is None:
        return True
    ip = request.client.host[:64] if request.client else None
    return await store.count_recent_anonymous(ip, 60) < ANON_SESSIONS_PER_IP_PER_MINUTE


async def purge_user_sessions(user_ref: str, *, passkeys: bool = False) -> None:
    """Hapus semua baris sesi user (+ push terikat sesi) dan, bila diminta, semua passkey-nya.

    Dipakai setelah bump session_version (ganti/reset password, force-logout, nonaktif)
    agar tidak tersisa baris mati/push perangkat lama, dan untuk pemulihan akun terkompromi."""
    from app.services.auth_db import normalize_username
    from app.shared import db

    async with db.get_pool().acquire() as conn, conn.transaction():
        user_id = await conn.fetchval(
            "SELECT id FROM isf_auth.users WHERE id=$1 OR username=$2", user_ref, normalize_username(user_ref),
        )
        if user_id is None:
            return
        ids = [r["id"] for r in await conn.fetch(
            "DELETE FROM isf_auth.user_session WHERE user_id=$1 RETURNING id", user_id,
        )]
        if ids:
            await conn.execute(
                "DELETE FROM isf_auth.push_subscription WHERE user_id=$1 AND session_id=ANY($2::bigint[])",
                user_id, ids,
            )
        if passkeys:
            await conn.execute("DELETE FROM isf_auth.webauthn_credential WHERE user_id=$1", user_id)


async def cleanup_sessions(store, idle):
    while True:
        await asyncio.sleep(300)
        try:
            await store.cleanup(idle)
        except Exception as exc:
            logger.warning("Session cleanup failed type=%s", type(exc).__name__)


class ServerSessionMiddleware:
    def __init__(self, app, *, max_age, idle, secure, require_store=False):
        self.app = app
        self.require_store = require_store
        self.max_age = max_age
        self.idle = idle
        self.secure = secure
        self.fallback = MemorySessionStore()

    def cookie(self, name, value, age):
        cookie = SimpleCookie()
        cookie[name] = value
        item = cookie[name]
        item["path"] = "/"
        item["httponly"] = True
        item["samesite"] = "Lax"
        item["secure"] = self.secure
        item["max-age"] = age
        return item.OutputString()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = HTTPConnection(scope)
        store = getattr(request.app.state, "session_store", None)
        if store is None:
            if self.require_store:
                # Production tanpa store Postgres: fail-closed (sesi kosong, tidak disimpan),
                # bukan diam-diam memakai store memori per proses (revoke tidak lintas worker).
                scope["session"] = {}
                request.state.session_id = None
                request.state.session_store = None
                return await self.app(scope, receive, send)
            store = self.fallback
        token = request.cookies.get("isf_sid")
        row = await store.load(token_hash(token), self.idle) if token else None
        original = copy.deepcopy(row["data"]) if row else {}
        scope["session"] = copy.deepcopy(original)
        request.state.session_id = row["id"] if row else None
        request.state.session_token_stale = bool(token) and row is None  # dicabut / kedaluwarsa
        request.state.session_store = store

        async def send_response(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                data = scope["session"]
                rotate = getattr(request.state, "rotate_session", False)
                if data and (rotate or row is None):
                    new_token = secrets.token_urlsafe(32)
                    lifetime = self.max_age if data.get("user_id") else 600
                    request.state.session_id = await store.create(
                        token_hash(new_token), data, getattr(request.state, "auth_method", None),
                        request.headers.get("user-agent", "")[:300],
                        request.client.host[:64] if request.client else None,
                        now()+timedelta(seconds=lifetime), row["id"] if row else None,
                    )
                    headers.append("set-cookie", self.cookie("isf_sid", new_token, lifetime))
                elif row and not data:
                    await store.delete(row["id"])
                    headers.append("set-cookie", self.cookie("isf_sid", "", 0))
                elif row:
                    changes = {k: v for k, v in data.items() if original.get(k) != v}
                    removed = list(original.keys()-data.keys())
                    consumed = getattr(request.state, "consumed_challenge", None)
                    if consumed in removed:
                        removed.remove(consumed)
                    activity = "last_seen" in changes or (not data.get("user_id") and bool(changes))
                    touch = activity and (now()-row["last_seen_at"]).total_seconds() >= 60
                    if not touch:
                        changes.pop("last_seen", None)
                    if changes or removed or touch:
                        await store.update(row["id"], changes, removed, touch)
                elif token:
                    headers.append("set-cookie", self.cookie("isf_sid", "", 0))
                if "isf_session" in request.cookies:
                    headers.append("set-cookie", self.cookie("isf_session", "", 0))
            await send(message)

        await self.app(scope, receive, send_response)
