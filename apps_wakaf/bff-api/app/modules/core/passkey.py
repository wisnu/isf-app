"""Discoverable WebAuthn credentials for the Wakaf portal."""
from __future__ import annotations

import hashlib
import json
import secrets
import time
from urllib.parse import urlsplit

import asyncpg
import webauthn
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from webauthn.helpers import bytes_to_base64url, base64url_to_bytes
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
    ResidentKeyRequirement, UserVerificationRequirement,
)

from app.modules.core import login_rate_limit
from app.modules.core.auth import admit_login
from app.modules.core.push import require_user
from app.modules.core.sessions import device_label
from app.services.auth import AppHTTPError
from app.services.server_session import anonymous_session_allowed
from app.shared import db
from app.shared.response import err, ok

router = APIRouter(prefix="/api/auth", tags=["passkey"])
LIMIT = 10


class RegistrationOptions(BaseModel):
    password: str | None = None


class CredentialPayload(BaseModel):
    credential: dict


class RegistrationPayload(CredentialPayload):
    name: str | None = Field(default=None, max_length=100)


def origins(request):
    return {value.strip() for value in request.app.state.settings.webauthn_origins.split(",") if value.strip()}


def origin_and_rp(request):
    origin = request.headers.get("origin", "")
    if origin not in origins(request):
        raise AppHTTPError(400, err("INVALID_ORIGIN", "Origin tidak diizinkan"))
    rp_id = urlsplit(origin).hostname
    if not rp_id:
        raise AppHTTPError(400, err("INVALID_ORIGIN", "Origin tidak diizinkan"))
    return origin, rp_id


def save_challenge(request, key, challenge, origin, rp_id, user_id=None):
    request.session[key] = {
        "challenge": bytes_to_base64url(challenge),
        "origin": origin, "rp_id": rp_id, "expires": time.time()+300,
        "user_id": user_id,
    }


async def consume_challenge(request, key, user_id=None):
    challenge = request.session.pop(key, None)
    if challenge is None:
        origin_and_rp(request)
        raise ValueError("Missing challenge")
    request.state.consumed_challenge = key
    if not await request.state.session_store.consume(request.state.session_id, key, challenge):
        raise ValueError("Used challenge")
    origin, rp_id = origin_and_rp(request)
    if (challenge["expires"] <= time.time() or challenge["origin"] != origin
            or challenge["rp_id"] != rp_id or challenge["user_id"] != user_id):
        raise ValueError("Invalid challenge")
    return base64url_to_bytes(challenge["challenge"]), origin, rp_id


def rate_key(request, action):
    ip = login_rate_limit.client_ip(request)
    return f"passkey:{action}:{hashlib.sha256(ip.encode()).hexdigest()}"


async def check_rate(request, key):
    if await login_rate_limit.is_limited(request, key):
        await request.app.state.audit.log("login_rate_limited", payload={"provider": "passkey"})
        raise AppHTTPError(429, err(login_rate_limit.RATE_LIMIT_CODE, login_rate_limit.RATE_LIMIT_MSG))


async def failed_login(request, key, reason="invalid_credential"):
    await login_rate_limit.record_failure(request, key)
    await request.app.state.audit.log("login_failed", payload={"provider": "passkey", "reason": reason})
    raise AppHTTPError(401, err("INVALID_CREDENTIALS", "Passkey tidak valid"))


@router.get("/passkey/config")
async def config(request: Request):
    return ok({"enabled": bool(origins(request))})


@router.post("/passkey/login/options")
async def login_options(request: Request):
    origin, rp_id = origin_and_rp(request)
    # Opsi tidak dihitung sebagai kegagalan (banyak staf bisa berbagi satu IP kantor/NAT);
    # IP yang sudah terkena batas verifikasi gagal juga ditolak di sini.
    await check_rate(request, rate_key(request, "verify"))
    if not await anonymous_session_allowed(request):
        raise AppHTTPError(429, err(login_rate_limit.RATE_LIMIT_CODE, "Terlalu banyak permintaan. Coba lagi sebentar."))
    options = webauthn.generate_authentication_options(
        rp_id=rp_id, allow_credentials=[], user_verification=UserVerificationRequirement.REQUIRED,
    )
    save_challenge(request, "passkey_login", options.challenge, origin, rp_id)
    return ok(json.loads(webauthn.options_to_json(options)))


@router.post("/passkey/login/verify")
async def login_verify(payload: CredentialPayload, request: Request):
    key = rate_key(request, "verify")
    await check_rate(request, key)
    try:
        challenge, origin, rp_id = await consume_challenge(request, "passkey_login")
        credential = payload.credential
        raw_id = credential["rawId"]
        user_handle = credential["response"]["userHandle"]
        if not isinstance(raw_id, str) or not isinstance(user_handle, str):
            raise ValueError("Invalid credential")
        credential_id = base64url_to_bytes(raw_id)
        handle = base64url_to_bytes(user_handle)
        if len(handle) != 32 or not 1 <= len(credential_id) <= 1023:
            raise ValueError("Invalid credential")
    except (ValueError, KeyError, TypeError):
        await failed_login(request, key)

    row = await db.fetch_one(
        """SELECT c.*, u.user_handle FROM isf_auth.webauthn_credential c
           JOIN isf_auth.webauthn_user u ON u.user_id=c.user_id
           WHERE c.credential_id=$1 AND c.rp_id=$2""", credential_id, rp_id,
    )
    if not row or not secrets.compare_digest(handle, row["user_handle"]):
        await failed_login(request, key)
    try:
        verified = webauthn.verify_authentication_response(
            credential=credential, expected_challenge=challenge, expected_rp_id=rp_id,
            expected_origin=origin, credential_public_key=row["public_key"],
            credential_current_sign_count=row["sign_count"], require_user_verification=True,
        )
        count = verified.new_sign_count
    except Exception as exc:
        # Library exceptions may include authenticator data; keep audit generic.
        reason = "counter_replay" if "sign count" in str(exc).lower() else "verification_failed"
        await failed_login(request, key, reason)
    if (count or row["sign_count"]) and count <= row["sign_count"]:
        await failed_login(request, key, "counter_replay")
    updated = await db.fetch_one(
        """UPDATE isf_auth.webauthn_credential SET sign_count=$2,last_used_at=NOW()
           WHERE id=$1 AND sign_count=$3 RETURNING id""", row["id"], count, row["sign_count"],
    )
    if not updated:
        await failed_login(request, key, "counter_replay")
    user = await request.app.state.auth_db.get_user_by_id(row["user_id"])
    if not user or user.get("status", "active") != "active":
        await failed_login(request, key, "admission_failed")
    result = await admit_login(request, row["user_id"], user["username"], "passkey")
    if not isinstance(result, dict):
        await failed_login(request, key, "admission_failed")
    await login_rate_limit.clear_failures(request, key)
    return result


@router.post("/passkey/register/options")
async def register_options(
    request: Request, payload: RegistrationOptions = RegistrationOptions(),
    user_id: str = Depends(require_user),
):
    origin, rp_id = origin_and_rp(request)
    user = await request.app.state.auth_db.get_user_by_id(user_id)
    if not user:
        raise AppHTTPError(401, err("UNAUTHORIZED", "Sesi tidak valid"))
    if time.time()-request.session["iat"] > 600:
        key = f"passkey_register:{user_id}"
        await check_rate(request, key)
        verified = await request.app.state.password_provider.authenticate(user["username"], payload.password or "")
        if not verified or verified.user_id != user_id:
            await login_rate_limit.record_failure(request, key)
            raise AppHTTPError(401, err("REAUTH_REQUIRED", "Masukkan password atau login ulang"))
        await login_rate_limit.clear_failures(request, key)
    row = await db.fetch_one(
        """INSERT INTO isf_auth.webauthn_user(user_id,user_handle) VALUES($1,$2)
           ON CONFLICT(user_id) DO UPDATE SET user_id=EXCLUDED.user_id RETURNING user_handle""",
        user_id, secrets.token_bytes(32),
    )
    credentials = await db.fetch_all(
        "SELECT credential_id,rp_id FROM isf_auth.webauthn_credential WHERE user_id=$1", user_id,
    )
    if len(credentials) >= LIMIT:
        raise AppHTTPError(422, err("PASSKEY_LIMIT", "Maksimal 10 passkey"))
    options = webauthn.generate_registration_options(
        rp_id=rp_id, rp_name=request.app.state.settings.webauthn_rp_name or "ISF Wakaf",
        user_id=row["user_handle"], user_name=user["username"],
        exclude_credentials=[PublicKeyCredentialDescriptor(id=c["credential_id"])
                             for c in credentials if c["rp_id"] == rp_id],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
    )
    save_challenge(request, "passkey_register", options.challenge, origin, rp_id, user_id)
    return ok(json.loads(webauthn.options_to_json(options)))


@router.post("/passkey/register/verify")
async def register_verify(payload: RegistrationPayload, request: Request, user_id: str = Depends(require_user)):
    try:
        challenge, origin, rp_id = await consume_challenge(request, "passkey_register", user_id)
        verified = webauthn.verify_registration_response(
            credential=payload.credential, expected_challenge=challenge, expected_origin=origin,
            expected_rp_id=rp_id, require_user_verification=True,
        )
    except AppHTTPError:
        raise
    except Exception:
        raise AppHTTPError(400, err("INVALID_CREDENTIAL", "Registrasi passkey gagal")) from None
    name = ((payload.name or "").strip() or device_label(request.headers.get("user-agent")))[:100]
    transports = payload.credential.get("response", {}).get("transports")
    if not isinstance(transports, list) or not all(
        isinstance(t, str) and t in {"usb", "nfc", "ble", "internal", "hybrid", "smart-card"}
        for t in transports
    ):
        transports = None
    try:
        async with db.get_pool().acquire() as conn, conn.transaction():
            await conn.fetchval("SELECT id FROM isf_auth.users WHERE id=$1 FOR UPDATE", user_id)
            count = await conn.fetchval("SELECT COUNT(*) FROM isf_auth.webauthn_credential WHERE user_id=$1", user_id)
            if count >= LIMIT:
                raise AppHTTPError(422, err("PASSKEY_LIMIT", "Maksimal 10 passkey"))
            item = await conn.fetchrow(
                """INSERT INTO isf_auth.webauthn_credential
                   (user_id,credential_id,public_key,sign_count,transports,rp_id,name)
                   VALUES ($1,$2,$3,$4,$5,$6,$7) RETURNING id,name,created_at,last_used_at""",
                user_id, verified.credential_id, verified.credential_public_key,
                verified.sign_count, transports, rp_id, name,
            )
    except asyncpg.UniqueViolationError:
        raise AppHTTPError(409, err("PASSKEY_EXISTS", "Passkey sudah terdaftar")) from None
    await request.app.state.audit.log(
        "passkey_registered", user_id=user_id, payload={"id": item["id"]},
        ip=login_rate_limit.client_ip(request), ua=(request.headers.get("user-agent") or "")[:300],
    )
    return ok(public_credential(item))


def public_credential(row):
    return {"id": row["id"], "name": row["name"], "created_at": row["created_at"].isoformat(),
            "last_used_at": row["last_used_at"].isoformat() if row["last_used_at"] else None}


@router.get("/passkeys")
async def list_passkeys(user_id: str = Depends(require_user)):
    rows = await db.fetch_all(
        "SELECT id,name,created_at,last_used_at FROM isf_auth.webauthn_credential WHERE user_id=$1 ORDER BY id",
        user_id,
    )
    return ok([public_credential(row) for row in rows])


@router.delete("/passkeys/{credential_id}")
async def delete_passkey(credential_id: int, request: Request, user_id: str = Depends(require_user)):
    row = await db.fetch_one(
        "DELETE FROM isf_auth.webauthn_credential WHERE id=$1 AND user_id=$2 RETURNING id",
        credential_id, user_id,
    )
    if not row:
        raise AppHTTPError(404, err("NOT_FOUND", "Passkey tidak ditemukan"))
    await request.app.state.audit.log("passkey_deleted", user_id=user_id, payload={"id": credential_id})
    return ok({"deleted": True})
