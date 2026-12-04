"""Branch router — manajemen cabang (portal wakaf). Path = zakat; dipanggil BFF
`apps_wakaf/bff-api/app/modules/appadmin/admin.py`."""

from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.appadmin.branch import service
from app.modules.appadmin.branch.schema import (
    BranchActorRequest,
    BranchCreateRequest,
    BranchUpdateRequest,
)
from app.shared.actor import require_actor
from app.shared.errors import safe_error
from app.shared.response import err, ok

router = APIRouter(prefix="/branches", tags=["branches"])


def _not_found(branch_code: str) -> JSONResponse:
    return JSONResponse(status_code=404, content=err("NOT_FOUND", f"Cabang '{branch_code}' tidak ditemukan"))


@router.get("")
async def list_branches(
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=100),
    status_aktif: str | None = Query("T"),
    keyword: str | None = Query(None),
):
    rows, total = await service.list_branches(page=page, limit=limit, status_aktif=status_aktif, keyword=keyword)
    return ok({
        "rows": [r.model_dump() for r in rows],
        "pagination": {"page": page, "limit": limit, "total": total, "total_pages": (total + limit - 1) // limit},
    })


@router.get("/parents")
async def list_parent_branches():
    rows = await service.list_parent_branches()
    return ok({"rows": [r.model_dump() for r in rows]})


@router.post("")
async def create_branch(payload: BranchCreateRequest):
    inputer_id = require_actor(payload.user_input, "user_input")
    try:
        result = await service.create_branch(payload, inputer_id=inputer_id)
    except ValueError as e:
        return JSONResponse(status_code=409, content=err("DUPLICATE_CODE", safe_error(e)))
    return ok(result.model_dump())


@router.get("/{branch_code}")
async def get_branch(branch_code: str):
    result = await service.get_branch(branch_code)
    if result is None:
        return _not_found(branch_code)
    return ok(result.model_dump())


@router.put("/{branch_code}")
async def update_branch(branch_code: str, payload: BranchUpdateRequest):
    require_actor(payload.user_updated, "user_updated")
    if await service.get_branch(branch_code) is None:
        return _not_found(branch_code)
    result = await service.update_branch(branch_code, payload)
    if result is None:
        return _not_found(branch_code)
    return ok(result.model_dump())


async def _set_active(branch_code: str, payload: BranchActorRequest, active: bool):
    require_actor(payload.user_updated, "user_updated")
    if await service.get_branch(branch_code) is None:
        return _not_found(branch_code)
    result = await service.set_branch_active(branch_code, active)
    if result is None:
        return _not_found(branch_code)
    return ok(result.model_dump())


@router.patch("/{branch_code}/deactivate")
async def deactivate_branch(branch_code: str, payload: BranchActorRequest):
    return await _set_active(branch_code, payload, active=False)


@router.patch("/{branch_code}/activate")
async def activate_branch(branch_code: str, payload: BranchActorRequest):
    return await _set_active(branch_code, payload, active=True)
