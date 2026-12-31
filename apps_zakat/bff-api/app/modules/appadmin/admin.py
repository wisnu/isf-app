from __future__ import annotations

import logging

import bcrypt

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from app.services.server_session import purge_user_sessions
from app.services.auth import bump_menu_cache_version, invalidate_profile_cache, require_menu
from app.shared.response import err, ok
from app.shared.urlpath import seg

logger = logging.getLogger(__name__)

# Defense-in-depth (L-e): kode cabang hanya karakter aman, selain itu 422.
BranchCodePath = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,10}$")]
from app.services.proxy import get_api_python, post_api_python, stream_api_python

router = APIRouter(prefix="/api/appadmin", tags=["appadmin"])

MIN_PASSWORD_LENGTH = 8


class BranchCreateIn(BaseModel):
    branch_code: str
    branch_name: str
    branch_type: str
    parent_branch_code: str | None = None
    office_name: str | None = None
    office_npwp: str | None = None
    office_address: str | None = None
    office_postal_code: str | None = None
    office_phone1: str | None = None
    office_phone2: str | None = None
    office_phone3: str | None = None


class BranchUpdateIn(BaseModel):
    branch_name: str
    branch_type: str
    parent_branch_code: str | None = None
    office_name: str | None = None
    office_npwp: str | None = None
    office_address: str | None = None
    office_postal_code: str | None = None
    office_phone1: str | None = None
    office_phone2: str | None = None
    office_phone3: str | None = None


# ============================================================================
# ROLE-MENU-PERMISSION ENDPOINTS
# ============================================================================


class RoleMenuPermissionIn(BaseModel):
    menu_key: str
    actions: list[str]


class RoleMenuPermissionUpdateIn(BaseModel):
    role_id: str
    permissions: list[RoleMenuPermissionIn]


@router.get("/role-menu-permission")
async def get_role_menu_permission(
    role_id: str,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.role_menu")),
):
    downstream = await get_api_python(
        "/api/appadmin/role-menu-permission", params={"role_id": role_id}
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.put("/role-menu-permission")
async def put_role_menu_permission(
    payload: RoleMenuPermissionUpdateIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.role_menu")),
):
    target_role = _norm(payload.role_id)
    if not _actor_is_admin(request) and (
        target_role in _actor_roles(request) or target_role == ADMIN_ROLE
    ):
        await _audit_blocked(request, user_id, "own_or_admin_role_menu", target_role)
        return _forbidden(
            "FORBIDDEN_OWN_ROLE",
            "Tidak boleh mengubah izin menu role milik sendiri atau role "
            f"{ADMIN_ROLE}; hubungi administrator ({ADMIN_ROLE}).",
        )
    body = {
        "role_id": payload.role_id,
        "permissions": [p.model_dump() for p in payload.permissions],
        "updated_by": user_id,
    }
    downstream = await post_api_python(
        "/api/appadmin/role-menu-permission", json_body=body, method="PUT"
    )
    if downstream.status_code < 400:
        # Izin berubah → buang cache menu di SEMUA worker (S13: versi global di auth DB).
        await bump_menu_cache_version(getattr(request.app.state, "auth_db", None))

    audit = getattr(request.app.state, "audit", None)
    if audit is not None and downstream.status_code == 200:
        try:
            result = downstream.json().get("data", {})
            await audit.log(
                "role_menu_permission_updated",
                user_id=user_id,
                payload={
                    "role_id": payload.role_id,
                    "added_count": result.get("added_count"),
                    "removed_count": result.get("removed_count"),
                },
            )
        except Exception:
            pass

    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/role-menu-permission/export")
async def export_role_menu_permission(
    role_id: str | None = None,
    domain: str | None = None,
    user_id: str = Depends(require_menu("appadmin.role_menu")),
):
    params: dict = {}
    if role_id:
        params["role_id"] = role_id
    if domain:
        params["domain"] = domain
    path = "/api/appadmin/role-menu-permission/export"
    if params:
        from urllib.parse import urlencode
        path = f"{path}?{urlencode(params)}"
    downstream = await stream_api_python(path)
    if downstream.status_code != 200:
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())
    return Response(
        content=downstream.content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=role-menu-permission.xlsx"},
    )


# ============================================================================
# BRANCH MANAGEMENT ENDPOINTS
# ============================================================================


@router.get("/branches")
async def list_branches(
    request: Request,
    status_active: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    limit: int = 25,
    user_id: str = Depends(require_menu("appadmin.branch.list")),
):
    params: dict = {
        "page": page,
        "limit": limit,
    }
    if status_active is not None:
        params["status_aktif"] = status_active
    if keyword is not None:
        params["keyword"] = keyword

    downstream = await get_api_python("/api/appadmin/branches", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/branches/parents")
async def list_parent_branches(
    request: Request,
    user_id: str = Depends(require_menu("appadmin.branch.list")),
):
    downstream = await get_api_python("/api/appadmin/branches/parents")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.post("/branches")
async def create_branch(
    payload: BranchCreateIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.branch.create")),
):
    body = {
        **payload.model_dump(),
        "user_input": user_id,
    }
    downstream = await post_api_python("/api/appadmin/branches", json_body=body)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/branches/{branch_code}")
async def get_branch_detail(
    branch_code: BranchCodePath,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.branch.list")),
):
    downstream = await get_api_python(f"/api/appadmin/branches/{seg(branch_code)}")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.put("/branches/{branch_code}")
async def update_branch(
    branch_code: BranchCodePath,
    payload: BranchUpdateIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.branch.edit")),
):
    body = {
        **payload.model_dump(),
        "user_updated": user_id,
    }
    downstream = await post_api_python(
        f"/api/appadmin/branches/{seg(branch_code)}",
        json_body=body,
        method="PUT"
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.patch("/branches/{branch_code}/deactivate")
async def deactivate_branch(
    branch_code: BranchCodePath,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.branch.edit")),
):
    body = {"user_updated": user_id}
    downstream = await post_api_python(
        f"/api/appadmin/branches/{seg(branch_code)}/deactivate",
        json_body=body,
        method="PATCH"
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.patch("/branches/{branch_code}/activate")
async def activate_branch(
    branch_code: BranchCodePath,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.branch.edit")),
):
    body = {"user_updated": user_id}
    downstream = await post_api_python(
        f"/api/appadmin/branches/{seg(branch_code)}/activate",
        json_body=body,
        method="PATCH"
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ============================================================================
# USER MANAGEMENT ENDPOINTS
# ============================================================================


# ============================================================================
# GUARD ESKALASI HAK (M1)
# ============================================================================

# Role administrator tertinggi. Hanya actor ber-role ini yang boleh memberi/mencabut
# role ini, atau mengubah / mereset password user yang memilikinya.
ADMIN_ROLE = "ADM"


def _norm(value: object) -> str:
    return str(value or "").strip().upper()


def _actor_roles(request: Request) -> set[str]:
    return {_norm(r) for r in (request.session.get("roles") or []) if _norm(r)}


def _actor_is_admin(request: Request) -> bool:
    return ADMIN_ROLE in _actor_roles(request)


def _is_self(request: Request, target_user_id: str) -> bool:
    """True bila target = user session (user_id atau identity_key, upper/trim)."""
    target = _norm(target_user_id)
    mine = {_norm(request.session.get("user_id")), _norm(request.session.get("identity_key"))}
    mine.discard("")
    return target in mine


def _forbidden(code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=403, content=err(code, message))


async def _audit_blocked(request: Request, user_id: str, reason: str, target: str) -> None:
    audit = getattr(request.app.state, "audit", None)
    if audit is None:
        return
    try:
        await audit.log(
            "admin_escalation_blocked",
            user_id=user_id,
            payload={"reason": reason, "target": _norm(target), "endpoint": str(request.url.path)},
        )
    except Exception:
        pass


async def _audit_admin(request: Request, event: str, user_id: str, payload: dict) -> None:
    """Audit aksi admin sukses. Payload HANYA metadata (jangan password / hash)."""
    audit = getattr(request.app.state, "audit", None)
    if audit is None:
        return
    try:
        await audit.log(event, user_id=user_id, payload=payload)
    except Exception:
        pass


async def _fetch_target_roles(target_user_id: str) -> set[str] | None:
    """Role user target dari api-python. None = user tidak ada (404). Error lain
    → AppAdminLookupError (fail-closed)."""
    downstream = await get_api_python(f"/api/appadmin/users/{seg(_norm(target_user_id))}")
    if downstream.status_code == 404:
        return None
    if downstream.status_code >= 400:
        raise _LookupError()
    data = (downstream.json() or {}).get("data") or {}
    return {_norm(r.get("role_id")) for r in (data.get("roles") or []) if isinstance(r, dict)}


class _LookupError(Exception):
    pass


async def _guard_target(
    request: Request,
    actor_id: str,
    target_user_id: str,
    *,
    block_self: bool = True,
) -> tuple[JSONResponse | None, set[str] | None]:
    """Cek target boleh diubah actor. Return (error_response, target_roles).

    - block_self: tolak ubah diri sendiri lewat endpoint admin.
    - target ber-role ADM hanya boleh diubah actor ber-role ADM.
    """
    if block_self and _is_self(request, target_user_id):
        await _audit_blocked(request, actor_id, "self_change", target_user_id)
        return _forbidden(
            "FORBIDDEN_SELF_CHANGE",
            "Tidak boleh mengubah akun sendiri lewat menu admin. "
            "Ganti password sendiri lewat menu Ubah Password.",
        ), None
    if _actor_is_admin(request):
        # ADM boleh mengubah siapa pun (selain diri sendiri) — tak perlu lookup role target.
        return None, None
    try:
        roles = await _fetch_target_roles(target_user_id)
    except _LookupError:
        return JSONResponse(
            status_code=502,
            content=err("UPSTREAM_ERROR", "Gagal memverifikasi role user target"),
        ), None
    if roles and ADMIN_ROLE in roles:
        await _audit_blocked(request, actor_id, "target_is_admin", target_user_id)
        return _forbidden(
            "FORBIDDEN_ADMIN_TARGET",
            f"Hanya role {ADMIN_ROLE} yang boleh mengubah user ber-role {ADMIN_ROLE}.",
        ), roles
    return None, roles


async def _revoke_sessions(request: Request, target_user_id: str, *, passkeys: bool = False) -> int | None:
    """Naikkan session_version user target → semua session aktifnya 401 (S2d), lalu hapus
    baris sesi + push terikat sesi. `passkeys=True` (force-logout, ubah status, reset password)
    juga mencabut semua passkey: pemulihan akun terkompromi tidak boleh menyisakan login biometrik."""
    db = request.app.state.auth_db
    version = await db.bump_session_version(target_user_id)
    invalidate_profile_cache(target_user_id)
    invalidate_profile_cache(target_user_id.upper())
    if version is not None:
        try:
            await purge_user_sessions(target_user_id, passkeys=passkeys)
        except Exception as exc:  # noqa: BLE001 — sv sudah naik: sesi tetap mati
            logger.warning("revoke: purge sesi gagal type=%s", type(exc).__name__)
    return version


async def _proxy_and_revoke(
    request: Request, target_user_id: str, path: str, body: dict, method: str, *, passkeys: bool = False
) -> JSONResponse:
    downstream = await post_api_python(path, json_body=body, method=method)
    if downstream.status_code < 400:
        await _revoke_sessions(request, target_user_id, passkeys=passkeys)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


class UserCreateIn(BaseModel):
    user_id: str
    display_name: str
    password: str
    primary_branch: str
    branch_access: str = "single"
    roles: list[str] = []
    branches: list[str] = []


class UserUpdateIn(BaseModel):
    display_name: str
    primary_branch: str
    branch_access: str = "single"


class UserProfileIn(BaseModel):
    """Koreksi user (data + role) dalam satu request — lihat `update_user_profile`."""
    display_name: str = Field(min_length=1, max_length=100)
    primary_branch: str = Field(pattern=r"^[A-Za-z0-9_-]{1,10}$")
    branch_access: Literal["single", "all"] = "single"
    roles: list[str] = Field(default_factory=list, max_length=100)


class UserPasswordIn(BaseModel):
    new_password: str


class UserStatusIn(BaseModel):
    status: str


class UserRolesIn(BaseModel):
    roles: list[str]


class UserBranchesIn(BaseModel):
    branches: list[str]


@router.get("/users")
async def list_users(
    request: Request,
    page: int = 1,
    limit: int = 25,
    keyword: str | None = None,
    status: str | None = None,
    is_locked: bool | None = None,
    user_id: str = Depends(require_menu("appadmin.users")),
):
    params: dict = {"page": page, "limit": limit}
    if keyword:
        params["keyword"] = keyword
    if status:
        params["status"] = status
    if is_locked is not None:
        params["is_locked"] = str(is_locked).lower()
    downstream = await get_api_python("/api/appadmin/users", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.post("/users")
async def create_user(
    payload: UserCreateIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users.create")),
):
    if ADMIN_ROLE in {_norm(r) for r in payload.roles} and not _actor_is_admin(request):
        await _audit_blocked(request, user_id, "grant_admin_role", payload.user_id)
        return _forbidden(
            "FORBIDDEN_ADMIN_ROLE",
            f"Hanya role {ADMIN_ROLE} yang boleh memberi role {ADMIN_ROLE}.",
        )
    if len(payload.password) < MIN_PASSWORD_LENGTH:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "WEAK_PASSWORD", "message": f"Password minimal {MIN_PASSWORD_LENGTH} karakter"}, "meta": {}},
        )
    password_hash = bcrypt.hashpw(payload.password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    body = {
        "user_id": payload.user_id.strip().upper(),
        "display_name": payload.display_name,
        "password_hash": password_hash,
        "primary_branch": payload.primary_branch,
        "branch_access": payload.branch_access,
        "roles": payload.roles,
        "branches": payload.branches,
        "created_by": user_id,
    }
    downstream = await post_api_python("/api/appadmin/users", json_body=body)
    if downstream.status_code < 400:
        await _audit_admin(
            request, "user_created", user_id,
            {
                "target_user_id": body["user_id"],
                "roles": sorted({_norm(r) for r in payload.roles}),
                "branches": sorted(payload.branches),
                "primary_branch": payload.primary_branch,
                "branch_access": payload.branch_access,
            },
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/users/{target_user_id}")
async def get_user(
    target_user_id: str,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users")),
):
    downstream = await get_api_python(f"/api/appadmin/users/{seg(target_user_id.upper())}")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.put("/users/{target_user_id}")
async def update_user(
    target_user_id: str,
    payload: UserUpdateIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users.edit")),
):
    denied, _ = await _guard_target(request, user_id, target_user_id)
    if denied is not None:
        return denied
    body = {**payload.model_dump(), "updated_by": user_id}
    resp = await _proxy_and_revoke(
        request, target_user_id, f"/api/appadmin/users/{seg(target_user_id.upper())}", body, "PUT"
    )
    if resp.status_code < 400:
        await _audit_admin(
            request, "user_updated", user_id,
            {
                "target_user_id": _norm(target_user_id),
                "primary_branch": payload.primary_branch,
                "branch_access": payload.branch_access,
            },
        )
    return resp


@router.put("/users/{target_user_id}/profile")
async def update_user_profile(
    target_user_id: str,
    payload: UserProfileIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users.edit")),
):
    """Koreksi data user + role sekaligus. Semua guard dijalankan SEBELUM menulis, lalu
    api-python menyimpan dalam satu transaksi → tidak ada simpan sebagian; session target
    dicabut sekali dan audit dicatat sekali."""
    denied, current_roles = await _guard_target(request, user_id, target_user_id)
    if denied is not None:
        return denied
    requested = {_norm(r) for r in payload.roles if _norm(r)}
    before = current_roles or set()
    if ADMIN_ROLE in (requested ^ before) and not _actor_is_admin(request):
        await _audit_blocked(request, user_id, "grant_or_revoke_admin_role", target_user_id)
        return _forbidden(
            "FORBIDDEN_ADMIN_ROLE",
            f"Hanya role {ADMIN_ROLE} yang boleh memberi atau mencabut role {ADMIN_ROLE}.",
        )
    body = {
        "display_name": payload.display_name.strip(),
        "primary_branch": payload.primary_branch,
        "branch_access": payload.branch_access,
        "roles": sorted(requested),
        "updated_by": user_id,
    }
    resp = await _proxy_and_revoke(
        request, target_user_id, f"/api/appadmin/users/{seg(target_user_id.upper())}/profile", body, "PUT"
    )
    if resp.status_code < 400:
        await _audit_admin(
            request, "user_profile_updated", user_id,
            {
                "target_user_id": _norm(target_user_id),
                "primary_branch": payload.primary_branch,
                "branch_access": payload.branch_access,
                "roles": sorted(requested),
            },
        )
    return resp


@router.patch("/users/{target_user_id}/status")
async def update_user_status(
    target_user_id: str,
    payload: UserStatusIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users.edit")),
):
    denied, _ = await _guard_target(request, user_id, target_user_id)
    if denied is not None:
        return denied
    body = {**payload.model_dump(), "updated_by": user_id}
    return await _proxy_and_revoke(
        request, target_user_id, f"/api/appadmin/users/{seg(target_user_id.upper())}/status", body, "PATCH",
        passkeys=True,
    )


@router.put("/users/{target_user_id}/password")
async def reset_user_password(
    target_user_id: str,
    payload: UserPasswordIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users.edit")),
):
    denied, _ = await _guard_target(request, user_id, target_user_id)
    if denied is not None:
        return denied
    if len(payload.new_password) < MIN_PASSWORD_LENGTH:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "WEAK_PASSWORD", "message": f"Password minimal {MIN_PASSWORD_LENGTH} karakter"}, "meta": {}},
        )
    password_hash = bcrypt.hashpw(payload.new_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    body = {"password_hash": password_hash}
    resp = await _proxy_and_revoke(
        request, target_user_id, f"/api/appadmin/users/{seg(target_user_id.upper())}/password", body, "PUT",
        passkeys=True,
    )
    if resp.status_code < 400:
        await _audit_admin(
            request, "user_password_reset", user_id, {"target_user_id": _norm(target_user_id)}
        )
    return resp


@router.post("/users/{target_user_id}/force-logout")
async def force_logout_user(
    target_user_id: str,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users.edit", action="edit")),
):
    denied, _ = await _guard_target(request, user_id, target_user_id, block_self=False)
    if denied is not None:
        return denied
    """Cabut semua session aktif user target (naikkan session_version)."""
    version = await _revoke_sessions(request, target_user_id, passkeys=True)
    if version is None:
        return JSONResponse(
            status_code=404, content=err("NOT_FOUND", "User tidak ditemukan")
        )
    audit = getattr(request.app.state, "audit", None)
    if audit is not None:
        await audit.log(
            "user_force_logout",
            user_id=user_id,
            payload={"target_user_id": target_user_id.upper()},
        )
    return ok({"user_id": target_user_id.upper(), "session_version": version})


@router.put("/users/{target_user_id}/roles")
async def update_user_roles(
    target_user_id: str,
    payload: UserRolesIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users.edit")),
):
    denied, current_roles = await _guard_target(request, user_id, target_user_id)
    if denied is not None:
        return denied
    requested = {_norm(r) for r in payload.roles}
    changed = requested ^ (current_roles or set())
    if ADMIN_ROLE in changed and not _actor_is_admin(request):
        await _audit_blocked(request, user_id, "grant_or_revoke_admin_role", target_user_id)
        return _forbidden(
            "FORBIDDEN_ADMIN_ROLE",
            f"Hanya role {ADMIN_ROLE} yang boleh memberi atau mencabut role {ADMIN_ROLE}.",
        )
    body = {**payload.model_dump(), "updated_by": user_id}
    resp = await _proxy_and_revoke(
        request, target_user_id, f"/api/appadmin/users/{seg(target_user_id.upper())}/roles", body, "PUT"
    )
    if resp.status_code < 400:
        await _audit_admin(
            request, "user_roles_updated", user_id,
            {"target_user_id": _norm(target_user_id), "roles": sorted(requested)},
        )
    return resp


@router.put("/users/{target_user_id}/branches")
async def update_user_branches(
    target_user_id: str,
    payload: UserBranchesIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users.edit")),
):
    denied, _ = await _guard_target(request, user_id, target_user_id)
    if denied is not None:
        return denied
    body = {**payload.model_dump(), "updated_by": user_id}
    resp = await _proxy_and_revoke(
        request, target_user_id, f"/api/appadmin/users/{seg(target_user_id.upper())}/branches", body, "PUT"
    )
    if resp.status_code < 400:
        await _audit_admin(
            request, "user_branches_updated", user_id,
            {"target_user_id": _norm(target_user_id), "branches": sorted(payload.branches)},
        )
    return resp


# ── Pemetaan login ↔ karyawan (K7/O1/O2) ─────────────────────────────────────
# Hanya ADM yang boleh mengubah; tolak self-change & target ber-role ADM oleh non-ADM
# (guard C3/C7). Audit ditulis api-python (wajib, fail-closed + kompensasi lintas DB).

EmployeeIdPattern = r"^[A-Za-z0-9_-]{1,20}$"


class UserEmployeeIn(BaseModel):
    employee_id: str | None = Field(default=None, max_length=20, pattern=EmployeeIdPattern)


@router.get("/users/lookup/employees")
async def lookup_employees(
    request: Request,
    search: str | None = Query(default=None, max_length=100),
    user_id: str = Depends(require_menu("appadmin.users.edit", action="edit")),
):
    params: dict = {}
    if search:
        params["search"] = search
    downstream = await get_api_python("/api/appadmin/users/lookup/employees", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/users/{target_user_id}/employee")
async def get_user_employee(
    target_user_id: str,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users")),
):
    downstream = await get_api_python(f"/api/appadmin/users/{seg(target_user_id.upper())}/employee")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


async def _mutate_employee_mapping(
    request: Request, target_user_id: str, actor_id: str, employee_id: str | None
) -> JSONResponse:
    if not _actor_is_admin(request):
        await _audit_blocked(request, actor_id, "employee_mapping_non_admin", target_user_id)
        return _forbidden(
            "FORBIDDEN_ADMIN_ONLY",
            f"Hanya role {ADMIN_ROLE} yang boleh mengubah pemetaan login karyawan.",
        )
    denied, _ = await _guard_target(request, actor_id, target_user_id)
    if denied is not None:
        return denied
    downstream = await post_api_python(
        f"/api/appadmin/users/{seg(target_user_id.upper())}/employee",
        json_body={"employee_id": employee_id, "updated_by": actor_id},
        method="PUT",
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.put("/users/{target_user_id}/employee")
async def set_user_employee(
    target_user_id: str,
    payload: UserEmployeeIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users.edit")),
):
    return await _mutate_employee_mapping(request, target_user_id, user_id, payload.employee_id)


@router.delete("/users/{target_user_id}/employee")
async def delete_user_employee(
    target_user_id: str,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users.edit", action="edit")),
):
    return await _mutate_employee_mapping(request, target_user_id, user_id, None)


class UserLimitsIn(BaseModel):
    limits: list[dict]


@router.get("/users/{target_user_id}/limits")
async def get_user_limits(
    target_user_id: str,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users")),
):
    downstream = await get_api_python(f"/api/appadmin/users/{seg(target_user_id.upper())}/limits")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.put("/users/{target_user_id}/limits")
async def update_user_limits(
    target_user_id: str,
    payload: UserLimitsIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.users.edit")),
):
    denied, _ = await _guard_target(request, user_id, target_user_id)
    if denied is not None:
        return denied
    body = {**payload.model_dump(), "updated_by": user_id}
    downstream = await post_api_python(
        f"/api/appadmin/users/{seg(target_user_id.upper())}/limits", json_body=body, method="PUT"
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ============================================================================
# ROLE MANAGEMENT ENDPOINTS
# ============================================================================


class RoleCreateIn(BaseModel):
    role_id: str
    role_name: str
    description: str | None = None


class RoleUpdateIn(BaseModel):
    role_name: str
    description: str | None = None


class RoleStatusIn(BaseModel):
    status: str


@router.get("/roles")
async def list_roles(
    request: Request,
    page: int = 1,
    limit: int = 25,
    keyword: str | None = None,
    status: str | None = None,
    user_id: str = Depends(require_menu("appadmin.roles")),
):
    params: dict = {"page": page, "limit": limit}
    if keyword:
        params["keyword"] = keyword
    if status:
        params["status"] = status
    downstream = await get_api_python("/api/appadmin/roles", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.post("/roles")
async def create_role(
    payload: RoleCreateIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.roles.create")),
):
    body = {**payload.model_dump(), "created_by": user_id}
    downstream = await post_api_python("/api/appadmin/roles", json_body=body)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/roles/{role_id}")
async def get_role(
    role_id: str,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.roles")),
):
    downstream = await get_api_python(f"/api/appadmin/roles/{seg(role_id.upper())}")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.put("/roles/{role_id}")
async def update_role(
    role_id: str,
    payload: RoleUpdateIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.roles.edit")),
):
    body = {**payload.model_dump(), "updated_by": user_id}
    downstream = await post_api_python(
        f"/api/appadmin/roles/{seg(role_id.upper())}", json_body=body, method="PUT"
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.patch("/roles/{role_id}/status")
async def update_role_status(
    role_id: str,
    payload: RoleStatusIn,
    request: Request,
    user_id: str = Depends(require_menu("appadmin.roles.edit")),
):
    body = {**payload.model_dump(), "updated_by": user_id}
    downstream = await post_api_python(
        f"/api/appadmin/roles/{seg(role_id.upper())}/status", json_body=body, method="PATCH"
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())
