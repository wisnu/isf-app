from __future__ import annotations

from fastapi import APIRouter, Query

from app.modules.hr.performance.parameters import service
from app.modules.hr.performance.parameters.schema import ParameterCreate, ParameterStatus, ParameterUpdate
from app.shared.actor import require_actor
from app.shared.response import ok

router = APIRouter(prefix="/hr/performance/parameters", tags=["hr-performance-parameters"])


@router.get("")
async def list_parameters(
    search: str | None = Query(default=None, max_length=100),
    is_active: str | None = Query(default=None, pattern=r"^[TF]$"),
    parent_id: str | None = Query(default=None, max_length=20),
    is_detail_level: str | None = Query(default=None, pattern=r"^[TF]$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    return ok(await service.list_parameters(
        search=search, is_active=is_active, parent_id=parent_id, is_detail_level=is_detail_level,
        page=page, page_size=page_size))


@router.get("/lookup")
async def lookup_parameters():
    return ok(await service.lookup_parameters())


@router.get("/{parameter_id}")
async def get_parameter(parameter_id: str):
    return ok(await service.get_parameter(parameter_id))


@router.post("", status_code=201)
async def create_parameter(body: ParameterCreate):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.create_parameter(body))


@router.put("/{parameter_id}")
async def update_parameter(parameter_id: str, body: ParameterUpdate):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.update_parameter(parameter_id, body))


@router.patch("/{parameter_id}/status")
async def set_status(parameter_id: str, body: ParameterStatus):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.set_status(parameter_id, body))


@router.delete("/{parameter_id}")
async def delete_parameter(parameter_id: str, updated_by: str = Query(default="", max_length=50)):
    require_actor(updated_by, "updated_by")
    return ok(await service.delete_parameter(parameter_id))
