from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.appadmin.user import employee_mapping, service
from app.modules.appadmin.user.schema import (
    UserBranchesRequest,
    UserCreateRequest,
    UserEmployeeRequest,
    UserLimitsUpdateRequest,
    UserPasswordRequest,
    UserProfileUpdateRequest,
    UserRolesRequest,
    UserStatusRequest,
    UserUpdateRequest,
)
from app.shared.actor import require_actor
from app.shared.response import err, ok
from app.shared.errors import safe_error

router = APIRouter(prefix="/users", tags=["users"])


@router.get("")
async def list_users(
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=100),
    keyword: str | None = Query(None),
    status: str | None = Query(None),
    is_locked: bool | None = Query(None),
):
    rows, total = await service.list_users(
        page=page, limit=limit, keyword=keyword, status=status, is_locked=is_locked
    )
    return ok({
        "rows": [r.model_dump() for r in rows],
        "pagination": {"page": page, "limit": limit, "total": total, "total_pages": (total + limit - 1) // limit},
    })


@router.post("")
async def create_user(payload: UserCreateRequest):
    payload.created_by = require_actor(payload.created_by, "created_by")
    try:
        result = await service.create_user(payload)
        return ok(result.model_dump())
    except ValueError as e:
        return JSONResponse(status_code=409, content=err("DUPLICATE_USER", safe_error(e)))


@router.get("/lookup/employees")
async def lookup_employees(search: str | None = Query(None, max_length=100), limit: int = Query(50, ge=1, le=200)):
    return ok(await employee_mapping.lookup_employees(search, limit))


@router.get("/{user_id}/employee")
async def get_user_employee(user_id: str):
    return ok(await employee_mapping.get_user_employee(user_id))


@router.put("/{user_id}/employee")
async def set_user_employee(user_id: str, payload: UserEmployeeRequest):
    return ok(await employee_mapping.set_user_employee(user_id, payload.employee_id, payload.updated_by))


@router.get("/{user_id}")
async def get_user(user_id: str):
    result = await service.get_user(user_id.upper())
    if result is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", f"User '{user_id}' tidak ditemukan"))
    return ok(result.model_dump())


@router.put("/{user_id}")
async def update_user(user_id: str, payload: UserUpdateRequest):
    payload.updated_by = require_actor(payload.updated_by, "updated_by")
    existing = await service.get_user(user_id.upper())
    if existing is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", f"User '{user_id}' tidak ditemukan"))
    result = await service.update_user(user_id.upper(), payload)
    return ok(result.model_dump())


@router.put("/{user_id}/profile")
async def update_profile(user_id: str, payload: UserProfileUpdateRequest):
    payload.updated_by = require_actor(payload.updated_by, "updated_by")
    if payload.branch_access not in ("single", "all"):
        return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", "Tipe akses cabang tidak valid"))
    if not payload.display_name.strip() or not payload.primary_branch.strip():
        return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", "Nama dan cabang utama wajib diisi"))
    existing = await service.get_user(user_id.upper())
    if existing is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", f"User '{user_id}' tidak ditemukan"))
    try:
        result = await service.update_user_profile(user_id.upper(), payload)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err("VALIDATION_ERROR", safe_error(e)))
    return ok(result.model_dump())


@router.patch("/{user_id}/status")
async def update_status(user_id: str, payload: UserStatusRequest):
    payload.updated_by = require_actor(payload.updated_by, "updated_by")
    existing = await service.get_user(user_id.upper())
    if existing is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", f"User '{user_id}' tidak ditemukan"))
    result = await service.update_user_status(user_id.upper(), payload)
    return ok(result.model_dump())


@router.put("/{user_id}/password")
async def reset_password(user_id: str, payload: UserPasswordRequest):
    existing = await service.get_user(user_id.upper())
    if existing is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", f"User '{user_id}' tidak ditemukan"))
    await service.reset_user_password(user_id.upper(), payload)
    return ok({"reset": True})


@router.put("/{user_id}/roles")
async def update_roles(user_id: str, payload: UserRolesRequest):
    payload.updated_by = require_actor(payload.updated_by, "updated_by")
    existing = await service.get_user(user_id.upper())
    if existing is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", f"User '{user_id}' tidak ditemukan"))
    result = await service.update_user_roles(user_id.upper(), payload)
    return ok(result.model_dump())


@router.put("/{user_id}/branches")
async def update_branches(user_id: str, payload: UserBranchesRequest):
    payload.updated_by = require_actor(payload.updated_by, "updated_by")
    existing = await service.get_user(user_id.upper())
    if existing is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", f"User '{user_id}' tidak ditemukan"))
    result = await service.update_user_branches(user_id.upper(), payload)
    return ok(result.model_dump())


@router.get("/{user_id}/limits")
async def get_limits(user_id: str):
    existing = await service.get_user(user_id.upper())
    if existing is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", f"User '{user_id}' tidak ditemukan"))
    result = await service.get_user_limits(user_id.upper())
    return ok([r.model_dump() for r in result])


@router.put("/{user_id}/limits")
async def update_limits(user_id: str, payload: UserLimitsUpdateRequest):
    payload.updated_by = require_actor(payload.updated_by, "updated_by")
    existing = await service.get_user(user_id.upper())
    if existing is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", f"User '{user_id}' tidak ditemukan"))
    result = await service.update_user_limits(user_id.upper(), payload)
    return ok([r.model_dump() for r in result])
