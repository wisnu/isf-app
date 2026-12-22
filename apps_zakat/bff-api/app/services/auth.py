"""Shared auth helpers (session lookup, public user shape, menu gating)."""

from __future__ import annotations

import json
import logging
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.services.auth_db import AuthDB
from app.shared.response import err

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# In-process menu cache keyed by frozenset(roles), TTL 5 minutes.
# Avoids storing menus in the session cookie (which can exceed 4096 bytes for
# users with many roles such as ADM).
#
# S13 — invalidasi lintas worker: versi global di `isf_auth.menu_cache_version`
# (dinaikkan BFF saat role-menu diubah + trigger DB pada role_menu_permission).
# Tiap proses membaca versi itu paling sering sekali per
# `_MENU_VERSION_CHECK_INTERVAL` detik; bila berubah, cache lokal dibuang.
# Bila versi tidak terbaca (tabel belum dimigrasi / DB error) → fallback TTL.
# ---------------------------------------------------------------------------
_menu_cache: dict[frozenset, tuple[list[dict], float]] = {}
_CACHE_TTL = 300.0  # seconds
_MENU_VERSION_CHECK_INTERVAL = 5.0  # seconds
_menu_version: int | None = None
_menu_version_checked_at: float | None = None


async def _sync_menu_cache_version(db: AuthDB) -> None:
    """Buang cache menu lokal bila versi global di auth DB berubah (S13)."""
    global _menu_version, _menu_version_checked_at
    now = time.monotonic()
    if (
        _menu_version_checked_at is not None
        and now - _menu_version_checked_at < _MENU_VERSION_CHECK_INTERVAL
    ):
        return
    _menu_version_checked_at = now
    getter = getattr(db, "get_menu_cache_version", None)
    if getter is None:
        return
    try:
        version = await getter()
    except Exception as exc:  # noqa: BLE001 — fallback ke TTL, jangan gagalkan request
        logger.warning("menu_cache_version tidak terbaca (fallback TTL): %s", type(exc).__name__)
        return
    if not isinstance(version, int):
        return
    if version != _menu_version:
        _menu_cache.clear()
        _menu_version = version


async def get_menus_for_roles(roles: list[str], db: AuthDB) -> list[dict]:
    await _sync_menu_cache_version(db)
    key = frozenset(roles)
    now = time.monotonic()
    cached = _menu_cache.get(key)
    if cached is not None and now - cached[1] < _CACHE_TTL:
        return cached[0]
    menus = await db.get_menus_by_roles(list(roles))
    _menu_cache[key] = (menus, now)
    return menus


def invalidate_menu_cache() -> None:
    """Kosongkan cache menu proses ini dan paksa cek versi global di request
    berikutnya. Untuk worker lain pakai `bump_menu_cache_version` (S13)."""
    global _menu_version_checked_at
    _menu_cache.clear()
    _menu_version_checked_at = None


async def bump_menu_cache_version(db: AuthDB | None) -> None:
    """Panggil setelah role_menu_permission berubah: kosongkan cache lokal dan
    naikkan versi global agar worker/container BFF lain ikut membuang cache."""
    global _menu_version
    invalidate_menu_cache()
    bump = getattr(db, "bump_menu_cache_version", None)
    if bump is None:
        return
    try:
        version = await bump()
    except Exception as exc:  # noqa: BLE001 — perubahan izin sudah tersimpan; worker lain → TTL
        logger.warning("Gagal menaikkan menu_cache_version: %s", type(exc).__name__)
        return
    if isinstance(version, int):
        _menu_version = version


# ---------------------------------------------------------------------------
# Action mapping — SATU sumber aturan HTTP method → action role_menu_permission.
# Aksi valid: view, tambah, edit, hapus, detail.
# Route yang method-nya tidak mencerminkan aksinya (mis. POST read-only untuk
# preview/parse, atau POST approve/repost) wajib memberi `action=` eksplisit
# ke `require_menu`.
# ---------------------------------------------------------------------------
VALID_ACTIONS = frozenset({"view", "tambah", "edit", "hapus", "detail"})

METHOD_ACTION: dict[str, str] = {
    "GET": "view",
    "HEAD": "view",
    "OPTIONS": "view",
    "POST": "tambah",
    "PUT": "edit",
    "PATCH": "edit",
    "DELETE": "hapus",
}


def action_for_method(method: str) -> str:
    """Turunkan action dari HTTP method. Method tak dikenal → 'edit' (fail-closed)."""
    return METHOD_ACTION.get((method or "").upper(), "edit")


def menus_allow(menus: list[dict], menu_key: str, action: str) -> bool:
    return any(
        m.get("menu_key") == menu_key and action in (m.get("actions") or [])
        for m in menus
    )


async def has_menu(request: Request, menu_key: str, action: str = "view") -> bool:
    """True jika role session punya `action` untuk `menu_key` (tanpa audit/raise)."""
    if not request.session.get("user_id"):
        return False
    roles = request.session.get("roles") or []
    db: AuthDB = request.app.state.auth_db
    menus = await get_menus_for_roles(roles, db)
    return menus_allow(menus, menu_key, action)


class AppHTTPError(Exception):
    """Raise dari FastAPI dependency untuk short-circuit dengan body envelope kita.

    FastAPI default `HTTPException` mengirim `{"detail": ...}`, tidak match
    dengan envelope `{"error": {"code", "message"}, "meta": ...}`. Pakai exception
    custom ini, lalu register handler-nya via `register_exception_handlers(app)`
    di factory `create_app()`.
    """

    def __init__(self, status_code: int, content: dict) -> None:
        self.status_code = status_code
        self.content = content


async def _app_http_error_handler(request: Request, exc: AppHTTPError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=exc.content)


def register_exception_handlers(app: FastAPI) -> None:
    """Daftarkan handler untuk AppHTTPError. Panggil sekali di create_app()."""
    app.add_exception_handler(AppHTTPError, _app_http_error_handler)


async def build_user_public(
    db: AuthDB,
    user_id: str,
    *,
    roles: list[str] | None = None,
    branches: list[str] | None = None,
    primary_branch: str | None = None,
    menus: list[dict] | None = None,
    branch_access: str = "single",
) -> dict | None:
    """Build the public user payload returned to the frontend.

    `menus` can be supplied by the caller (e.g. freshly fetched from identity).
    When omitted, it is resolved from the cache / DB via `roles`.
    """
    user = await db.get_user_by_id(user_id)
    if not user:
        return None
    tenants = await db.get_user_tenants(user_id)
    default_tenant = next(
        (t["id"] for t in tenants if t.get("is_default")),
        tenants[0]["id"] if tenants else None,
    )
    resolved_menus = menus if menus is not None else await get_menus_for_roles(roles or [], db)
    return {
        "username": user["username"],
        "name": user["display_name"],
        "tenants": [{"id": t["id"], "name": t["name"]} for t in tenants],
        "default_tenant": default_tenant,
        "roles": roles or [],
        "branches": branches or [],
        "primary_branch": primary_branch,
        "menus": resolved_menus,
        "branch_access": branch_access,
    }


# ---------------------------------------------------------------------------
# Session lifecycle (S2): absolute max-age, idle timeout, session_version, dan
# penyegaran roles/branch per request (cache per user ≤ TTL detik).
#
# Key session:
#   user_id, active_tenant_id, roles, branches, primary_branch, branch_access
#   identity_key — kunci lookup profil identity (username / email SSO)
#   sv           — isf_auth.users.session_version saat login
#   iat          — epoch login (batas absolut; SessionMiddleware me-resign cookie
#                  tiap response sehingga max_age cookie saja bersifat sliding)
#   last_seen    — epoch request terakhir (idle timeout)
# ---------------------------------------------------------------------------

SESSION_EXPIRED_MSG = "Sesi berakhir, silakan login kembali"

DEFAULT_SESSION_MAX_AGE = 8 * 3600
DEFAULT_SESSION_IDLE_TIMEOUT = 30 * 60
DEFAULT_PROFILE_TTL = 60

# user_id → (field session hasil profil identity, epoch fetch)
_profile_cache: dict[str, tuple[dict, float]] = {}


def _now() -> float:
    """Jam dinding (epoch detik). Di-monkeypatch oleh test."""
    return time.time()


def _setting(request: Request, name: str, default: int) -> int:
    cfg = getattr(request.app.state, "settings", None)
    value = getattr(cfg, name, None)
    return int(value) if value is not None else default


def profile_session_fields(profile: dict) -> dict:
    """Ubah profil identity (api-python) → field session roles/branch."""
    branches = profile.get("branches") or []
    primary = profile.get("primary_branch") or next(
        (b["branch_code"] for b in branches if b.get("is_primary")), None
    )
    return {
        "roles": [r["role_id"] for r in profile.get("roles") or []],
        "branches": [b["branch_code"] for b in branches],
        "primary_branch": primary,
        "branch_access": profile.get("branch_access", "single"),
    }


def invalidate_profile_cache(user_id: str | None = None) -> None:
    """Buang cache profil (satu user, atau semua jika None)."""
    if user_id is None:
        _profile_cache.clear()
    else:
        _profile_cache.pop(user_id, None)


def establish_session(
    request: Request,
    *,
    user_id: str,
    identity_key: str,
    profile: dict,
    session_version: int,
    active_tenant_id: str | None,
    auth_method: str = "password",
) -> dict:
    """Mulai session baru setelah login sukses (password / Google).

    Membuang state lama (anti session-fixation), menyimpan versi session, waktu
    login, dan field profil. Return field profil (roles/branches/...)."""
    fields = profile_session_fields(profile)
    now = _now()
    request.state.rotate_session = True
    request.state.auth_method = auth_method
    request.session.clear()
    request.session.update(fields)
    request.session["user_id"] = user_id
    request.session["active_tenant_id"] = active_tenant_id
    request.session["identity_key"] = identity_key
    request.session["sv"] = int(session_version or 0)
    request.session["iat"] = int(now)
    request.session["last_seen"] = int(now)
    _profile_cache[user_id] = (fields, now)
    return fields


def _unauthorized(request: Request, message: str) -> JSONResponse:
    request.session.clear()
    return JSONResponse(status_code=401, content=err("UNAUTHORIZED", message))


async def _refresh_profile_fields(request: Request, user_id: str) -> JSONResponse | None:
    """Segarkan roles/branch dari identity store (cache per user ≤ TTL) dan tulis
    ulang ke session — `session_ctx` & gate menu otomatis memakai nilai terbaru."""
    from app.services.identity_client import IdentityError, IdentityUserNotFound

    ttl = _setting(request, "session_profile_ttl_seconds", DEFAULT_PROFILE_TTL)
    now = _now()
    cached = _profile_cache.get(user_id)
    if cached is not None and now - cached[1] < ttl:
        fields = cached[0]
    else:
        identity = getattr(request.app.state, "identity_client", None)
        key = request.session.get("identity_key")
        if identity is None or not key:
            return _unauthorized(request, SESSION_EXPIRED_MSG)
        try:
            profile = await identity.fetch_profile(key)
        except IdentityUserNotFound:
            return _unauthorized(request, SESSION_EXPIRED_MSG)
        except IdentityError:
            # Fail-closed: tanpa profil terbaru, role lama tidak dipakai.
            return JSONResponse(
                status_code=503,
                content=err("IDENTITY_UNAVAILABLE", "Identity service tidak tersedia"),
            )
        fields = profile_session_fields(profile)
        _profile_cache[user_id] = (fields, now)
    for k, v in fields.items():
        if request.session.get(k) != v:
            request.session[k] = v
    return None


async def current_user_id_or_401(request: Request) -> tuple[str | None, JSONResponse | None]:
    """Titik tunggal validasi session untuk semua route terautentikasi.

    401 bila: tidak login, user nonaktif, umur session > max_age, idle > idle
    timeout, atau session_version berbeda (password/role/branch diubah, force
    logout). Setelah lolos: `last_seen` diperbarui dan roles/branch disegarkan.
    """
    user_id = request.session.get("user_id")
    if not user_id:
        # Cookie sesi ada tapi barisnya sudah dicabut/kedaluwarsa → pesan "sesi berakhir".
        stale = getattr(request.state, "session_token_stale", False)
        return None, JSONResponse(
            status_code=401,
            content=err("UNAUTHORIZED", SESSION_EXPIRED_MSG if stale else "Not authenticated"),
        )
    now = _now()
    max_age = _setting(request, "session_max_age_seconds", DEFAULT_SESSION_MAX_AGE)
    idle = _setting(request, "session_idle_timeout_seconds", DEFAULT_SESSION_IDLE_TIMEOUT)
    iat = request.session.get("iat")
    last_seen = request.session.get("last_seen")
    if (
        not isinstance(iat, (int, float))
        or not isinstance(last_seen, (int, float))
        or now - iat > max_age
        or now - last_seen > idle
    ):
        return None, _unauthorized(request, SESSION_EXPIRED_MSG)

    db: AuthDB = request.app.state.auth_db
    user = await db.get_user_by_id(user_id)
    if not user:
        return None, _unauthorized(request, "Session invalid")
    if int(user.get("session_version") or 0) != request.session.get("sv"):
        return None, _unauthorized(request, SESSION_EXPIRED_MSG)

    error_response = await _refresh_profile_fields(request, user_id)
    if error_response is not None:
        return None, error_response
    request.session["last_seen"] = int(now)
    return user_id, None


def require_menu(menu_key: str, action: str | None = None):
    """FastAPI dependency factory.

    `action` = aksi role_menu_permission yang dibutuhkan (view/tambah/edit/hapus/
    detail). Jika None, diturunkan dari HTTP method request via `action_for_method`
    (GET→view, POST→tambah, PUT/PATCH→edit, DELETE→hapus).

    Returns dependency yang:
      - 401 kalau user tidak login (delegate ke current_user_id_or_401)
      - 403 MENU_DENIED kalau role session tidak punya `action` untuk menu_key
        (audit_log: menu_denied)
      - else return user_id
    """
    if action is not None and action not in VALID_ACTIONS:
        raise ValueError(f"action tidak valid: {action!r}")

    async def _check(request: Request):
        user_id, error_response = await current_user_id_or_401(request)
        if error_response is not None:
            raise AppHTTPError(
                status_code=error_response.status_code,
                content=json.loads(error_response.body),
            )
        roles = request.session.get("roles") or []
        db: AuthDB = request.app.state.auth_db
        menus = await get_menus_for_roles(roles, db)
        required = action or action_for_method(request.method)
        if not menus_allow(menus, menu_key, required):
            audit = getattr(request.app.state, "audit", None)
            if audit is not None:
                await audit.log(
                    "menu_denied",
                    user_id=user_id,
                    payload={
                        "menu_key": menu_key,
                        "action": required,
                        "endpoint": str(request.url.path),
                    },
                )
            raise AppHTTPError(
                status_code=403,
                content=err(
                    "MENU_DENIED",
                    f"Menu '{menu_key}' (aksi '{required}') tidak diizinkan",
                ),
            )
        return user_id

    return _check


def require_any_menu(*menu_keys: str, action: str | None = None):
    """Seperti `require_menu`, tetapi lolos jika role punya `action` di SALAH SATU
    `menu_keys` (mis. widget dashboard yang dipakai beberapa halaman dashboard)."""
    if not menu_keys:
        raise ValueError("menu_keys wajib diisi")
    if action is not None and action not in VALID_ACTIONS:
        raise ValueError(f"action tidak valid: {action!r}")

    async def _check(request: Request):
        user_id, error_response = await current_user_id_or_401(request)
        if error_response is not None:
            raise AppHTTPError(
                status_code=error_response.status_code,
                content=json.loads(error_response.body),
            )
        roles = request.session.get("roles") or []
        db: AuthDB = request.app.state.auth_db
        menus = await get_menus_for_roles(roles, db)
        required = action or action_for_method(request.method)
        if any(menus_allow(menus, key, required) for key in menu_keys):
            return user_id
        audit = getattr(request.app.state, "audit", None)
        if audit is not None:
            await audit.log(
                "menu_denied",
                user_id=user_id,
                payload={
                    "menu_key": list(menu_keys),
                    "action": required,
                    "endpoint": str(request.url.path),
                },
            )
        raise AppHTTPError(
            status_code=403,
            content=err("MENU_DENIED", "Menu tidak diizinkan"),
        )

    return _check
