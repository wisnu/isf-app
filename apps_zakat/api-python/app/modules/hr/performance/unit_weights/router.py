from __future__ import annotations

from fastapi import APIRouter, Query

from app.modules.hr.performance.unit_weights import service
from app.modules.hr.performance.unit_weights.schema import UnitWeightCreate, UnitWeightUpdate
from app.shared.actor import require_actor
from app.shared.response import ok

router = APIRouter(prefix="/hr/performance/unit-weights", tags=["hr-performance-unit-weights"])


@router.get("")
async def list_unit_weights(
    work_unit_id: str | None = Query(default=None, max_length=50),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    return ok(await service.list_unit_weights(work_unit_id=work_unit_id, page=page, page_size=page_size))


@router.post("", status_code=201)
async def create_unit_weight(body: UnitWeightCreate):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.create_unit_weight(body))


@router.put("/{work_unit_id}/{parameter_id}")
async def update_unit_weight(work_unit_id: str, parameter_id: str, body: UnitWeightUpdate):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.update_unit_weight(work_unit_id, parameter_id, body))


@router.delete("/{work_unit_id}/{parameter_id}")
async def delete_unit_weight(work_unit_id: str, parameter_id: str, updated_by: str = Query(default="", max_length=50)):
    require_actor(updated_by, "updated_by")
    return ok(await service.delete_unit_weight(work_unit_id, parameter_id))
