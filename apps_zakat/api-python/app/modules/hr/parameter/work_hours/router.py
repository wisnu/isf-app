from __future__ import annotations

from fastapi import APIRouter

from app.modules.hr.parameter.work_hours import service
from app.modules.hr.parameter.work_hours.schema import WorkHoursBody
from app.shared.actor import require_actor
from app.shared.response import ok

router = APIRouter(prefix="/hr/parameter/work-hours", tags=["hr-work-hours"])


@router.get("")
async def get_work_hours():
    return ok(await service.get_work_hours())


@router.put("")
async def update_work_hours(body: WorkHoursBody):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.update_work_hours(body))
