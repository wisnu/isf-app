from __future__ import annotations

from fastapi import APIRouter, Query

from app.modules.hr.master.work_units import service
from app.modules.hr.master.work_units.schema import (
    ActorBody,
    DeactivateBody,
    WorkUnitCreate,
    WorkUnitUpdate,
)
from app.shared.actor import require_actor
from app.shared.response import ok

router = APIRouter(prefix="/hr/master/work-units", tags=["hr-work-units"])


@router.get("")
async def list_work_units(
    search: str | None = Query(default=None, max_length=100),
    status: str | None = Query(default=None, max_length=1),
    parent_id: str | None = Query(default=None, max_length=50),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    return ok(
        await service.list_work_units(
            search=search, status=status, parent_id=parent_id, page=page, page_size=page_size
        )
    )


@router.get("/lookup")
async def lookup_work_units():
    return ok(await service.lookup_work_units())


@router.get("/{work_unit_id}")
async def get_work_unit(work_unit_id: str):
    return ok(await service.get_work_unit_detail(work_unit_id))


@router.post("", status_code=201)
async def create_work_unit(body: WorkUnitCreate):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.create_work_unit(body))


@router.put("/{work_unit_id}")
async def update_work_unit(work_unit_id: str, body: WorkUnitUpdate):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.update_work_unit(work_unit_id, body))


@router.patch("/{work_unit_id}/deactivate")
async def deactivate_work_unit(work_unit_id: str, body: DeactivateBody):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.deactivate_work_unit(work_unit_id, body))


@router.patch("/{work_unit_id}/activate")
async def activate_work_unit(work_unit_id: str, body: ActorBody):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.activate_work_unit(work_unit_id))
