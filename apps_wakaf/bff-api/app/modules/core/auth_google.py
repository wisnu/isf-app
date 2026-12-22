from __future__ import annotations

import secrets
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse

from app.modules.core import login_rate_limit
from app.services.auth import establish_session
from app.services.auth_providers.google import make_pkce
from app.services.server_session import anonymous_session_allowed
from app.services.identity_client import IdentityTimeout, IdentityUnavailable, IdentityUserNotFound
from app.shared.response import err

router = APIRouter(prefix="/auth/google", tags=["auth"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")


def mask_email(email: str | None) -> str | None:
    """Samarkan email untuk audit (S12): `wisnu@domain` → `w***@domain`."""
    if not email:
        return email
    local, sep, domain = email.partition("@")
    if not sep:
        return (local[:1] + "***") if local else "***"
    return f"{local[:1]}***@{domain}"


def safe_post_login_path(redirect: str | None) -> str:
    """Validasi target redirect pasca-login: hanya path relatif same-origin.

    Harus diawali '/', bukan '//' atau '/\\' (protocol-relative), tanpa skema/
    host, tanpa karakter kontrol / backslash. Selain itu → '/'.
    """
    if not redirect or not isinstance(redirect, str):
        return "/"
    if not redirect.startswith("/") or redirect.startswith("//"):
        return "/"
    if "\\" in redirect:
        return "/"
    if any(ord(c) < 0x20 or ord(c) == 0x7F for c in redirect):
        return "/"
    return redirect


# Nama lama (dipakai test wakaf).
_safe_post_login_redirect = safe_post_login_path


# L-d: kode error OAuth standar (RFC 6749 §4.1.2.1 + OIDC) yang boleh
# direfleksikan ke UI. Nilai lain dari query (tanpa auth) → "provider_error".
_KNOWN_PROVIDER_ERRORS = frozenset(
    {
        "access_denied",
        "invalid_request",
        "unauthorized_client",
        "unsupported_response_type",
        "invalid_scope",
        "server_error",
        "temporarily_unavailable",
        "interaction_required",
        "login_required",
        "account_selection_required",
        "consent_required",
    }
)
_AUDIT_ERROR_MAX = 64


def _redirect_with_error(frontend_base: str, code: str) -> RedirectResponse:
    return RedirectResponse(
        f"{frontend_base}/login?sso_error={quote(code, safe='')}", status_code=302
    )


@router.get("/start")
async def google_start(request: Request, redirect: str = "/"):
    provider = request.app.state.google_provider
    if not provider.is_available:
        return JSONResponse(
            status_code=503,
            content=err("GOOGLE_NOT_CONFIGURED", "Google SSO is not configured"),
        )

    if not await anonymous_session_allowed(request):
        return JSONResponse(
            status_code=429,
            content=err("TOO_MANY_ATTEMPTS", "Terlalu banyak permintaan. Coba lagi sebentar."),
        )
    state = secrets.token_urlsafe(32)
    verifier, challenge = make_pkce()

    request.session["google_state"] = state
    request.session["google_pkce_verifier"] = verifier
    request.session["google_post_login_redirect"] = safe_post_login_path(redirect)

    url = provider.authorization_url(state, challenge)
    return RedirectResponse(url, status_code=302)


@router.get("/callback")
async def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    settings = request.app.state.settings
    provider = request.app.state.google_provider
    db = request.app.state.auth_db
    audit = request.app.state.audit
    frontend_base = settings.frontend_base_url

    expected_state = request.session.pop("google_state", None)
    verifier = request.session.pop("google_pkce_verifier", None)
    post_login = safe_post_login_path(
        request.session.pop("google_post_login_redirect", "/")
    )

    if error:
        await audit.log(
            "sso_login_failed",
            payload={"reason": f"provider_error:{error[:_AUDIT_ERROR_MAX]}"},
            ip=_client_ip(request),
        )
        return _redirect_with_error(
            frontend_base, error if error in _KNOWN_PROVIDER_ERRORS else "provider_error"
        )

    if not state or state != expected_state or not verifier or not code:
        await audit.log(
            "sso_login_failed",
            payload={"reason": "invalid_state_or_missing_params"},
            ip=_client_ip(request),
        )
        return _redirect_with_error(frontend_base, "invalid_state")

    try:
        tokens = await provider.exchange_code(code, verifier)
        id_token = tokens.get("id_token")
        if not id_token:
            raise ValueError("missing id_token")
        claims = provider.verify_id_token(id_token)
    except Exception as exc:  # noqa: BLE001 — boundary
        await audit.log(
            "sso_login_failed",
            payload={"reason": f"verify_failed:{type(exc).__name__}"},
            ip=_client_ip(request),
        )
        return _redirect_with_error(frontend_base, "verification_failed")

    email = (claims.get("email") or "").lower()
    # Rate limit per (email, IP) — hanya kegagalan yang terkait email (email tidak
    # diizinkan / tidak dikenal identity) yang dihitung.
    rl_key = f"google:{email}"
    if await login_rate_limit.is_limited(request, rl_key):
        await audit.log(
            "login_rate_limited",
            payload={"email": mask_email(email), "provider": "google"},
            ip=_client_ip(request),
            ua=_user_agent(request),
        )
        return _redirect_with_error(frontend_base, "too_many_attempts")

    # L-d: email yang belum diverifikasi Google tidak boleh dipakai untuk login /
    # menautkan akun (account takeover via email milik orang lain).
    if claims.get("email_verified") is not True:
        await login_rate_limit.record_failure(request, rl_key)
        await audit.log(
            "sso_login_blocked",
            payload={"email": mask_email(email), "reason": "email_not_verified"},
            ip=_client_ip(request),
        )
        return _redirect_with_error(frontend_base, "email_not_verified")

    if not provider.email_allowed(email):
        await login_rate_limit.record_failure(request, rl_key)
        await audit.log(
            "sso_login_blocked",
            payload={"email": mask_email(email), "reason": "email_not_allowed"},
            ip=_client_ip(request),
        )
        return _redirect_with_error(frontend_base, "email_not_allowed")

    user_id, jit = await provider.resolve_user(claims)
    if jit:
        await audit.log(
            "sso_jit_provisioned",
            user_id=user_id,
            payload={"email": mask_email(email)},
            ip=_client_ip(request),
            ua=_user_agent(request),
        )

    memberships = await db.get_user_tenants(user_id)

    # Fetch profile (roles + branches + menus) dari api-python — fail-closed
    # Gunakan email sebagai identity key (matches enterprise.userapp.id_user untuk SSO users)
    identity = request.app.state.identity_client
    try:
        profile = await identity.fetch_profile(email)
    except IdentityUserNotFound:
        await login_rate_limit.record_failure(request, rl_key)
        await audit.log(
            "profile_fetch_failed",
            user_id=user_id,
            payload={"reason": "unknown_user"},
            ip=_client_ip(request),
        )
        return _redirect_with_error(frontend_base, "identity_user_not_found")
    except IdentityTimeout:
        await audit.log(
            "profile_fetch_failed",
            user_id=user_id,
            payload={"reason": "timeout"},
            ip=_client_ip(request),
        )
        return _redirect_with_error(frontend_base, "identity_timeout")
    except IdentityUnavailable:
        await audit.log(
            "profile_fetch_failed",
            user_id=user_id,
            payload={"reason": "unreachable"},
            ip=_client_ip(request),
        )
        return _redirect_with_error(frontend_base, "identity_unavailable")

    await login_rate_limit.clear_failures(request, rl_key)
    # Sama dengan login password: tanpa tenant → tolak SEBELUM session dibuat
    # (tidak ada cookie sah yang diterbitkan untuk user tanpa membership).
    default = (
        next((t for t in memberships if t.get("is_default")), memberships[0])
        if memberships else None
    )
    if default is None:
        await audit.log(
            "login_blocked_no_tenant",
            user_id=user_id,
            payload={"email": mask_email(email), "provider": "google"},
            ip=_client_ip(request),
            ua=_user_agent(request),
        )
        return _redirect_with_error(frontend_base, "no_tenant")

    user_row = await db.get_user_by_id(user_id) or {}
    # Samakan dengan login password: establish_session membuang semua state
    # session lama (anti session-fixation & tidak mewarisi roles user sebelumnya).
    establish_session(
        request,
        user_id=user_id,
        identity_key=email,
        profile=profile,
        session_version=user_row.get("session_version") or 0,
        active_tenant_id=default["id"],
        auth_method="google",
    )

    await audit.log(
        "login_success",
        user_id=user_id,
        tenant_id=default["id"],
        ip=_client_ip(request),
        ua=_user_agent(request),
        payload={
            "provider": "google",
            "role_count": len(profile["roles"]),
            "menu_count": len(profile["menus"]),
            "branch_count": len(profile["branches"]),
        },
    )
    return RedirectResponse(f"{frontend_base}{post_login}", status_code=302)
