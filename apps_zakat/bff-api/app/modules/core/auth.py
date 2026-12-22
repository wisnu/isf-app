from __future__ import annotations

import logging

import bcrypt
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.modules.core import login_rate_limit
from app.services.auth import (
    build_user_public,
    current_user_id_or_401,
    establish_session,
    get_menus_for_roles,
    invalidate_profile_cache,
)
from app.services.auth_db import normalize_username
from app.services.identity_client import IdentityTimeout, IdentityUnavailable, IdentityUserNotFound
from app.shared.response import err, ok
from app.services.push_notifier import delete_device_subscription
from app.services.server_session import purge_user_sessions

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

MIN_PASSWORD_LENGTH = 8


class LoginPayload(BaseModel):
    username: str
    password: str


class ChangePasswordPayload(BaseModel):
    current_password: str
    new_password: str


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")


@router.get("/providers")
def list_providers(request: Request):
    password = request.app.state.password_provider
    google = request.app.state.google_provider
    return ok(
        {
            "password": password.is_available,
            "google": google.is_available,
        }
    )


@router.post("/login")
async def login(payload: LoginPayload, request: Request):
    password_provider = request.app.state.password_provider
    audit = request.app.state.audit
    username = normalize_username(payload.username)

    if await login_rate_limit.is_limited(request, username):
        await audit.log(
            "login_rate_limited",
            payload={"username": username, "provider": "password"},
            ip=_client_ip(request),
            ua=_user_agent(request),
        )
        return JSONResponse(
            status_code=429,
            content=err(login_rate_limit.RATE_LIMIT_CODE, login_rate_limit.RATE_LIMIT_MSG),
        )

    result = await password_provider.authenticate(username, payload.password)
    if result is None:
        await login_rate_limit.record_failure(request, username)
        await audit.log(
            "login_failed",
            payload={"username": username, "provider": "password"},
            ip=_client_ip(request),
            ua=_user_agent(request),
        )
        return JSONResponse(
            status_code=401,
            content=err("INVALID_CREDENTIALS", "Username or password is incorrect"),
        )
    await login_rate_limit.clear_failures(request, username)

    return await admit_login(request, result.user_id, username, "password")


async def admit_login(request: Request, user_id: str, username: str, auth_method: str):
    """Shared admission and public response for password and passkey."""
    db = request.app.state.auth_db
    audit = request.app.state.audit
    memberships = await db.get_user_tenants(user_id)
    if not memberships:
        await audit.log(
            "login_blocked_no_tenant",
            user_id=user_id,
            payload={"provider": auth_method},
        )
        return JSONResponse(
            status_code=403,
            content=err("NO_TENANT", "Account has no tenant access. Contact administrator."),
        )

    default = next((t for t in memberships if t.get("is_default")), memberships[0])

    # Fetch profile (roles + branches + menus) dari api-python — fail-closed
    # Gunakan username sebagai identity key (matches enterprise.userapp.id_user)
    identity = request.app.state.identity_client
    try:
        profile = await identity.fetch_profile(username)
    except IdentityUserNotFound:
        await audit.log(
            "profile_fetch_failed",
            user_id=user_id,
            payload={"reason": "unknown_user"},
        )
        return JSONResponse(
            status_code=403,
            content=err("UNKNOWN_IDENTITY", "User tidak ditemukan di identity store"),
        )
    except IdentityTimeout:
        await audit.log(
            "profile_fetch_failed",
            user_id=user_id,
            payload={"reason": "timeout"},
        )
        return JSONResponse(
            status_code=503,
            content=err("IDENTITY_TIMEOUT", "Identity service timeout"),
        )
    except IdentityUnavailable:
        await audit.log(
            "profile_fetch_failed",
            user_id=user_id,
            payload={"reason": "unreachable"},
        )
        return JSONResponse(
            status_code=503,
            content=err("IDENTITY_UNAVAILABLE", "Identity service tidak tersedia"),
        )

    user_row = await db.get_user_by_id(user_id)
    if not user_row or profile.get("status", "active") != "active":
        return JSONResponse(status_code=403, content=err("UNKNOWN_IDENTITY", "User tidak aktif"))
    # establish_session membuang state session lama (anti session-fixation,
    # tidak mewarisi branch_access/roles dari user sebelumnya di browser yang sama).
    fields = establish_session(
        request,
        user_id=user_id,
        identity_key=username,
        profile=profile,
        session_version=user_row.get("session_version") or 0,
        active_tenant_id=default["id"],
        auth_method=auth_method,
    )

    user_public = await build_user_public(
        db, user_id,
        roles=fields["roles"],
        branches=fields["branches"],
        primary_branch=fields["primary_branch"],
        menus=list(profile["menus"]),
        branch_access=fields["branch_access"],
    )
    await audit.log(
        "login_success",
        user_id=user_id,
        tenant_id=default["id"],
        ip=_client_ip(request),
        ua=_user_agent(request),
        payload={
            "provider": auth_method,
            "role_count": len(profile["roles"]),
            "menu_count": len(profile["menus"]),
            "branch_count": len(profile["branches"]),
        },
    )
    return ok({"user": user_public, "active_tenant_id": default["id"]})


async def _logout_push_endpoint(request: Request) -> str | None:
    """`push_endpoint` opsional di body logout; body kosong/tidak valid diabaikan."""
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001 — body kosong / bukan JSON
        return None
    value = body.get("push_endpoint") if isinstance(body, dict) else None
    if isinstance(value, str) and value.startswith("https://") and len(value) <= 1000:
        return value
    return None


@router.post("/logout")
async def logout(request: Request):
    user_id = request.session.get("user_id")
    audit = request.app.state.audit
    revoked = False
    if user_id:
        # L-b + #21: logout membatalkan sesi PERANGKAT INI di server (baris user_session
        # dihapus → cookie curian tidak berlaku lagi). Perangkat lain tetap login;
        # "keluarkan semua perangkat" tersedia di /api/auth/sessions/revoke-others.
        session_id = getattr(request.state, "session_id", None)
        try:
            if session_id is None:
                raise RuntimeError("no server session id")
            await request.state.session_store.revoke(user_id, session_id)
            revoked = True
        except Exception as exc:  # noqa: BLE001 — fail-safe: cabut semua sesi user
            logger.warning("logout: revoke sesi gagal type=%s, fallback bump session_version", type(exc).__name__)
            try:
                revoked = (await request.app.state.auth_db.bump_session_version(user_id)) is not None
                invalidate_profile_cache(user_id)
            except Exception:  # noqa: BLE001 — cookie tetap dibersihkan walau DB gagal
                logger.exception("logout: gagal menaikkan session_version")
        push_endpoint = await _logout_push_endpoint(request)
        try:
            if push_endpoint:
                await delete_device_subscription(user_id, push_endpoint)
        except Exception as exc:
            logger.warning("logout: push subscription cleanup failed type=%s", type(exc).__name__)
    request.session.clear()
    if user_id:
        await audit.log(
            "logout",
            user_id=user_id,
            payload={"sessions_revoked": revoked},
            ip=_client_ip(request),
            ua=_user_agent(request),
        )
    return ok({"logged_out": True})


@router.post("/refresh-profile")
async def refresh_profile(request: Request):
    # Paksa ambil ulang profil identity (lewati cache TTL), lalu tulis ke session
    # lewat current_user_id_or_401.
    user_id = request.session.get("user_id")
    if user_id:
        invalidate_profile_cache(user_id)
    user_id, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    db = request.app.state.auth_db
    audit = request.app.state.audit
    roles = request.session.get("roles") or []
    menus = await get_menus_for_roles(roles, db)
    await audit.log(
        "profile_refreshed",
        user_id=user_id,
        payload={
            "role_count": len(roles),
            "menu_count": len(menus),
            "branch_count": len(request.session.get("branches") or []),
        },
    )
    return ok({"refreshed": True, "menu_count": len(menus)})


@router.post("/change-password")
async def change_password(payload: ChangePasswordPayload, request: Request):
    # Personal action — setiap authenticated user dapat akses, tanpa menu gating.
    user_id, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    db = request.app.state.auth_db
    audit = request.app.state.audit
    user = await db.get_user_by_id(user_id)
    if not user:
        request.session.clear()
        return JSONResponse(status_code=401, content=err("UNAUTHORIZED", "Session invalid"))

    # L-f: verifikasi password lama dibatasi seperti login (kunci per user).
    rl_key = f"change_password:{user_id}"
    if await login_rate_limit.is_limited(request, rl_key):
        await audit.log(
            "password_change_rate_limited",
            user_id=user_id,
            ip=_client_ip(request),
            ua=_user_agent(request),
        )
        return JSONResponse(
            status_code=429,
            content=err(
                login_rate_limit.RATE_LIMIT_CODE,
                "Terlalu banyak percobaan ganti password gagal. Silakan coba lagi dalam 15 menit.",
            ),
        )

    password_provider = request.app.state.password_provider
    verified = await password_provider.authenticate(user["username"], payload.current_password)
    if verified is None:
        await login_rate_limit.record_failure(request, rl_key)
        await audit.log(
            "password_change_failed",
            user_id=user_id,
            payload={"reason": "invalid_current"},
            ip=_client_ip(request),
            ua=_user_agent(request),
        )
        return JSONResponse(
            status_code=401,
            content=err("INVALID_CURRENT_PASSWORD", "Password lama tidak sesuai"),
        )

    await login_rate_limit.clear_failures(request, rl_key)

    if len(payload.new_password) < MIN_PASSWORD_LENGTH:
        return JSONResponse(
            status_code=400,
            content=err(
                "WEAK_PASSWORD",
                f"Password baru minimal {MIN_PASSWORD_LENGTH} karakter",
            ),
        )
    if payload.new_password == payload.current_password:
        return JSONResponse(
            status_code=400,
            content=err("SAME_PASSWORD", "Password baru harus berbeda dari password lama"),
        )

    new_hash = bcrypt.hashpw(payload.new_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    await db.set_password(user_id, new_hash)
    # Semua session lain milik user ini (perangkat/browser lain) jadi tidak berlaku.
    await db.bump_session_version(user_id)
    invalidate_profile_cache(user_id)
    try:
        await purge_user_sessions(user_id)
    except Exception as exc:  # noqa: BLE001 — sv sudah naik: sesi lain tetap mati
        logger.warning("change_password: purge sesi gagal type=%s", type(exc).__name__)
    await audit.log(
        "password_changed",
        user_id=user_id,
        ip=_client_ip(request),
        ua=_user_agent(request),
    )
    request.session.clear()
    return ok({"changed": True, "logged_out": True})


@router.get("/me")
async def me(request: Request):
    user_id, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    db = request.app.state.auth_db
    roles = request.session.get("roles") or []
    menus = await get_menus_for_roles(roles, db)
    user_public = await build_user_public(
        db, user_id,
        roles=roles,
        branches=request.session.get("branches") or [],
        primary_branch=request.session.get("primary_branch"),
        menus=menus,
        branch_access=request.session.get("branch_access", "single"),
    )
    if user_public is None:
        request.session.clear()
        return JSONResponse(status_code=401, content=err("UNAUTHORIZED", "Session invalid"))
    return ok(
        {
            "user": user_public,
            "active_tenant_id": request.session.get("active_tenant_id"),
        }
    )
