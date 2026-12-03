"""Shared auth helpers (session lookup, public user shape, menu gating)."""

from __future__ import annotations

import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.services.auth_db import AuthDB
from app.shared.response import err

# ---------------------------------------------------------------------------
# In-process menu cache keyed by frozenset(roles), TTL 5 minutes.
# Avoids storing menus in the session cookie (which can exceed 4096 bytes for
# users with many roles such as ADM).
# ---------------------------------------------------------------------------
_menu_cache: dict[frozenset, tuple[list[dict], float]] = {}
_CACHE_TTL = 300.0  # seconds


async def get_menus_for_roles(roles: list[str], db: AuthDB) -> list[dict]:
    key = frozenset(roles)
    now = time.monotonic()
    cached = _menu_cache.get(key)
    if cached is not None and now - cached[1] < _CACHE_TTL:
        return cached[0]
    menus = await db.get_menus_by_roles(list(roles))
    _menu_cache[key] = (menus, now)
    return menus


def invalidate_menu_cache() -> None:
    """Kosongkan cache menu (panggil setelah role_menu_permission berubah)."""
    _menu_cache.clear()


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


async def current_user_id_or_401(request: Request) -> tuple[str | None, JSONResponse | None]:
    user_id = request.session.get("user_id")
    if not user_id:
        return None, JSONResponse(
            status_code=401, content=err("UNAUTHORIZED", "Not authenticated")
        )
    db: AuthDB = request.app.state.auth_db
    user = await db.get_user_by_id(user_id)
    if not user:
        request.session.clear()
        return None, JSONResponse(
            status_code=401, content=err("UNAUTHORIZED", "Session invalid")
        )
    return user_id, None


def require_menu(menu_key: str, action: str | None = None):
    """FastAPI dependency factory.

    `action` = aksi role_menu_permission yang dibutuhkan (view/tambah/edit/hapus/
    detail). Jika None, diturunkan dari HTTP method request via `action_for_method`
    (GET→view, POST→tambah, PUT/PATCH→edit, DELETE→hapus).

    Returns dependency yang:
      - 401 kalau user tidak login (delegate ke current_user_id_or_401)
      - 403 MENU_FORBIDDEN kalau role session tidak punya `action` untuk menu_key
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
                content=err("UNAUTHORIZED", "Not authenticated"),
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
                    "MENU_FORBIDDEN",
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
                content=err("UNAUTHORIZED", "Not authenticated"),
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
            content=err("MENU_FORBIDDEN", "Menu tidak diizinkan"),
        )

    return _check
