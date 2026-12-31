from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.appadmin.user import service
from app.modules.appadmin.user.schema import (
    UserBranchesRequest,
    UserCreateRequest,
    UserLimitsUpdateRequest,
    UserPasswordRequest,
    UserProfileUpdateRequest,
    UserRolesRequest,
    UserStatusRequest,
    UserUpdateRequest,
)
from app.shared.actor import require_actor
from app.shared.errors import safe_error
from app.shared.response import err, ok

router = APIRouter(prefix="/users", tags=["users"])


def _not_found(user_id: str) -> JSONResponse:
    return JSONResponse(status_code=404, content=err("NOT_FOUND", f"User '{user_id}' tidak ditemukan"))


def _invalid(exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(exc)))


@router.get("")
async def list_users(
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=100),
    keyword: str | None = Query(None),
    status: str | None = Query(None),
    is_locked: bool | None = Query(None),
):
    rows, total = await service.list_users(page=page, limit=limit, keyword=keyword, status=status, is_locked=is_locked)
    return ok({
        "rows": [r.model_dump() for r in rows],
        "pagination": {"page": page, "limit": limit, "total": total, "total_pages": (total + limit - 1) // limit},
    })


@router.post("")
async def create_user(payload: UserCreateRequest):
    payload.created_by = require_actor(payload.created_by, "created_by")
    try:
        result = await service.create_user(payload)
    except service.DuplicateUserError as e:
        return JSONResponse(status_code=409, content=err("DUPLICATE_USER", safe_error(e)))
    except ValueError as e:
        return _invalid(e)
    return ok(result.model_dump())


@router.get("/{user_id}")
async def get_user(user_id: str):
    result = await service.get_user(user_id.upper())
    if result is None:
        return _not_found(user_id)
    return ok(result.model_dump())


@router.put("/{user_id}")
async def update_user(user_id: str, payload: UserUpdateRequest):
    payload.updated_by = require_actor(payload.updated_by, "updated_by")
    if await service.get_user(user_id.upper()) is None:
        return _not_found(user_id)
    try:
        result = await service.update_user(user_id.upper(), payload)
    except service.UserNotFoundError:
        return _not_found(user_id)
    except ValueError as e:
        return _invalid(e)
    return ok(result.model_dump())


@router.patch("/{user_id}/status")
async def update_status(user_id: str, payload: UserStatusRequest):
    payload.updated_by = require_actor(payload.updated_by, "updated_by")
    if await service.get_user(user_id.upper()) is None:
        return _not_found(user_id)
    try:
        result = await service.update_user_status(user_id.upper(), payload)
    except service.UserNotFoundError:
        return _not_found(user_id)
    return ok(result.model_dump())


@router.put("/{user_id}/password")
async def reset_password(user_id: str, payload: UserPasswordRequest):
    payload.updated_by = require_actor(payload.updated_by, "updated_by")
    if await service.get_user(user_id.upper()) is None:
        return _not_found(user_id)
    try:
        await service.reset_user_password(user_id.upper(), payload)
    except service.UserNotFoundError:
        return _not_found(user_id)
    return ok({"reset": True})


@router.put("/{user_id}/profile")
async def update_profile(user_id: str, payload: UserProfileUpdateRequest):
    payload.updated_by = require_actor(payload.updated_by, "updated_by")
    if not payload.display_name.strip() or not payload.primary_branch.strip():
        return _invalid(ValueError("Nama dan cabang utama wajib diisi"))
    if await service.get_user(user_id.upper()) is None:
        return _not_found(user_id)
    try:
        result = await service.update_user_profile(user_id.upper(), payload)
    except service.UserNotFoundError:
        return _not_found(user_id)
    except ValueError as e:
        return _invalid(e)
    return ok(result.model_dump())


@router.put("/{user_id}/roles")
async def update_roles(user_id: str, payload: UserRolesRequest):
    payload.updated_by = require_actor(payload.updated_by, "updated_by")
    if await service.get_user(user_id.upper()) is None:
        return _not_found(user_id)
    try:
        result = await service.update_user_roles(user_id.upper(), payload)
    except service.UserNotFoundError:
        return _not_found(user_id)
    except ValueError as e:
        return _invalid(e)
    return ok(result.model_dump())


@router.put("/{user_id}/branches")
async def update_branches(user_id: str, payload: UserBranchesRequest):
    payload.updated_by = require_actor(payload.updated_by, "updated_by")
    if await service.get_user(user_id.upper()) is None:
        return _not_found(user_id)
    try:
        result = await service.update_user_branches(user_id.upper(), payload)
    except service.UserNotFoundError:
        return _not_found(user_id)
    except ValueError as e:
        return _invalid(e)
    return ok(result.model_dump())


@router.get("/{user_id}/limits")
async def get_limits(user_id: str):
    if await service.get_user(user_id.upper()) is None:
        return _not_found(user_id)
    result = await service.get_user_limits(user_id.upper())
    return ok([r.model_dump() for r in result])


@router.put("/{user_id}/limits")
async def update_limits(user_id: str, payload: UserLimitsUpdateRequest):
    payload.updated_by = require_actor(payload.updated_by, "updated_by")
    if await service.get_user(user_id.upper()) is None:
        return _not_found(user_id)
    result = await service.update_user_limits(user_id.upper(), payload)
    return ok([r.model_dump() for r in result])
