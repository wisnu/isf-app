"""Authenticated Web Push subscription endpoints."""

from __future__ import annotations

import json
import logging
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator

from app.modules.finance.monitoring import _visibility
from app.services.auth import AppHTTPError, current_user_id_or_401, get_menus_for_roles
from app.services.push_notifier import is_allowed_push_endpoint, send_push
from app.shared import db
from app.shared.response import err, ok

router = APIRouter(prefix="/api/push", tags=["push"])
logger = logging.getLogger(__name__)


class Endpoint(BaseModel):
    endpoint: str = Field(max_length=1000)

    @field_validator("endpoint")
    @classmethod
    def https_endpoint(cls, value: str) -> str:
        try:
            parsed = urlsplit(value)
            _ = parsed.port
        except ValueError:
            raise ValueError("Endpoint harus berupa URL HTTPS") from None
        if (
            not value.startswith("https://") or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or parsed.fragment
            or any(char.isspace() or ord(char) < 32 for char in value)
        ):
            raise ValueError("Endpoint harus berupa URL HTTPS")
        return value


class SubscriptionKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9_-]+={0,2}$")
    auth: str = Field(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9_-]+={0,2}$")


class Subscription(Endpoint):
    keys: SubscriptionKeys


async def require_user(request: Request) -> str:
    user_id, error = await current_user_id_or_401(request)
    if error is not None:
        raise AppHTTPError(error.status_code, json.loads(error.body))
    return user_id


async def eligible(request: Request) -> bool:
    menus = await get_menus_for_roles(request.session.get("roles") or [], request.app.state.auth_db)
    _, include = _visibility(menus)
    return include is None or bool(include)


def require_enabled(request: Request) -> None:
    if not request.app.state.settings.push_enabled:
        raise AppHTTPError(503, err("PUSH_DISABLED", "Notifikasi push tidak aktif"))


@router.get("/config")
async def config(request: Request, user_id: str = Depends(require_user)):
    cfg = request.app.state.settings
    return ok({
        "enabled": cfg.push_enabled,
        "public_key": cfg.vapid_public_key if cfg.push_enabled else None,
        "eligible": await eligible(request),
    })


@router.post("/subscription")
async def subscribe(payload: Subscription, request: Request, user_id: str = Depends(require_user)):
    require_enabled(request)
    if not await eligible(request):
        raise AppHTTPError(403, err("MENU_DENIED", "Menu otorisasi tidak diizinkan"))
    cfg = request.app.state.settings
    if not is_allowed_push_endpoint(payload.endpoint, cfg.push_allowed_hosts):
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Layanan push browser tidak didukung"))
    try:
        others = await db.fetch_one(
            """SELECT COUNT(*) AS n FROM isf_auth.push_subscription
               WHERE user_id = $1 AND endpoint <> $2""",
            user_id, payload.endpoint,
        )
    except Exception as exc:
        logger.warning("Push subscription count failed type=%s", type(exc).__name__)
        raise AppHTTPError(503, err("PUSH_UNAVAILABLE", "Notifikasi push tidak tersedia")) from None
    if others and int(others["n"]) >= cfg.push_max_devices_per_user:
        raise AppHTTPError(422, err(
            "PUSH_DEVICE_LIMIT",
            f"Maksimal {cfg.push_max_devices_per_user} perangkat. Nonaktifkan notifikasi di perangkat lain dulu.",
        ))
    try:
        result = await db.execute(
            """INSERT INTO isf_auth.push_subscription (user_id, endpoint, p256dh, auth, user_agent, session_id)
               SELECT CAST($1 AS VARCHAR), CAST($2 AS TEXT), CAST($3 AS TEXT), CAST($4 AS TEXT),
                      CAST($5 AS TEXT), CAST($6 AS BIGINT) FROM isf_auth.user_session
               WHERE id=CAST($6 AS BIGINT) AND user_id=CAST($1 AS VARCHAR) AND expires_at>NOW() FOR KEY SHARE
               ON CONFLICT (endpoint) DO UPDATE SET
                 last_seen_max_id = CASE WHEN push_subscription.user_id = EXCLUDED.user_id
                                         THEN push_subscription.last_seen_max_id ELSE NULL END,
                 user_id = EXCLUDED.user_id, p256dh = EXCLUDED.p256dh,
                 auth = EXCLUDED.auth, user_agent = EXCLUDED.user_agent, session_id = EXCLUDED.session_id""",
            user_id, payload.endpoint, payload.keys.p256dh, payload.keys.auth,
            request.headers.get("user-agent", "")[:300], request.state.session_id,
        )
    except Exception as exc:
        logger.warning("Push subscription write failed type=%s", type(exc).__name__)
        raise AppHTTPError(503, err("PUSH_UNAVAILABLE", "Notifikasi push tidak tersedia")) from None
    if result == "INSERT 0 0":
        raise AppHTTPError(401, err("UNAUTHORIZED", "Sesi tidak valid"))
    return ok({"subscribed": True})


@router.delete("/subscription")
async def unsubscribe(payload: Endpoint, user_id: str = Depends(require_user)):
    try:
        await db.execute(
            "DELETE FROM isf_auth.push_subscription WHERE endpoint = $1 AND user_id = $2",
            payload.endpoint, user_id,
        )
    except Exception as exc:
        logger.warning("Push subscription delete failed type=%s", type(exc).__name__)
        raise AppHTTPError(503, err("PUSH_UNAVAILABLE", "Notifikasi push tidak tersedia")) from None
    return ok({"subscribed": False})


@router.post("/test")
async def test_push(request: Request, user_id: str = Depends(require_user)):
    require_enabled(request)
    try:
        reserved = await db.fetch_one(
            """INSERT INTO isf_auth.push_test_rate (user_id, last_test_at)
               VALUES ($1, NOW())
               ON CONFLICT (user_id) DO UPDATE SET last_test_at = NOW()
               WHERE push_test_rate.last_test_at <= NOW() - INTERVAL '30 seconds'
               RETURNING user_id""",
            user_id,
        )
    except Exception as exc:
        logger.warning("Push test rate check failed type=%s", type(exc).__name__)
        raise AppHTTPError(503, err("PUSH_UNAVAILABLE", "Notifikasi push tidak tersedia")) from None
    if reserved is None:
        raise AppHTTPError(429, err("RATE_LIMITED", "Tunggu 30 detik sebelum mengirim tes"))
    sent = 0
    try:
        async with db.get_pool().acquire() as conn:
            rows = await conn.fetch("SELECT id FROM isf_auth.push_subscription WHERE user_id = $1", user_id)
            for row in rows:
                async with conn.transaction():
                    sub = await conn.fetchrow(
                        "SELECT * FROM isf_auth.push_subscription WHERE id = $1 AND user_id = $2 FOR UPDATE",
                        row["id"], user_id,
                    )
                    if sub and await send_push(conn, sub, {
                        "title": "Otorisasi", "body": "Notifikasi aktif",
                        "url": "/finance/monitoring/authorization", "tag": "authz-test",
                    }, request.app.state.settings):
                        await conn.execute(
                            "UPDATE isf_auth.push_subscription SET last_used_at = NOW() WHERE id = $1", sub["id"],
                        )
                        sent += 1
    except Exception as exc:
        logger.warning("Push test failed type=%s", type(exc).__name__)
        raise AppHTTPError(503, err("PUSH_UNAVAILABLE", "Notifikasi push tidak tersedia")) from None
    return ok({"sent": sent})
