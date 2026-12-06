from __future__ import annotations

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import FileResponse

from app.core import uploads
from app.modules.hr.master.work_unit_positions import service
from app.modules.hr.master.work_unit_positions.schema import AssignBody
from app.shared.actor import require_actor
from app.shared.response import ok

router = APIRouter(prefix="/hr/master/work-unit-positions", tags=["hr-work-unit-positions"])


@router.get("")
async def list_assignments(
    search: str | None = Query(default=None, max_length=100),
    work_unit_id: str | None = Query(default=None, max_length=50),
    position_id: str | None = Query(default=None, max_length=50),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    return ok(
        await service.list_assignments(
            search=search, work_unit_id=work_unit_id, position_id=position_id, page=page, page_size=page_size
        )
    )


@router.get("/{work_unit_id}/{position_id}")
async def get_assignment(work_unit_id: str, position_id: str):
    return ok(await service.get_assignment(work_unit_id, position_id))


@router.post("", status_code=201)
async def create_assignment(body: AssignBody):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.create_assignment(body))


@router.post("/{work_unit_id}/{position_id}/jobdesk")
async def upload_jobdesk(
    work_unit_id: str, position_id: str, updated_by: str = Form(default=""), file: UploadFile = File(...)
):
    require_actor(updated_by, "updated_by")
    data, ext = await uploads.read_upload(file)
    return ok(await service.set_jobdesk(work_unit_id, position_id, data, ext))


@router.get("/{work_unit_id}/{position_id}/jobdesk")
async def download_jobdesk(work_unit_id: str, position_id: str):
    path, stored = await service.get_jobdesk_path(work_unit_id, position_id)
    return FileResponse(
        path,
        media_type=uploads.media_type_for(stored),
        headers=uploads.download_headers(f"jobdesk-{position_id}-{work_unit_id}", stored),
    )


@router.delete("/{work_unit_id}/{position_id}")
async def delete_assignment(work_unit_id: str, position_id: str, updated_by: str = Query(default="")):
    require_actor(updated_by, "updated_by")
    return ok(await service.delete_assignment(work_unit_id, position_id))
