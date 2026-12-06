from __future__ import annotations

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import FileResponse

from app.core import uploads
from app.modules.hr.master.positions import service
from app.modules.hr.master.positions.schema import (
    ActorBody,
    DeactivateBody,
    PositionCreate,
    PositionUpdate,
)
from app.shared.actor import require_actor
from app.shared.response import ok

router = APIRouter(prefix="/hr/master/positions", tags=["hr-positions"])


@router.get("")
async def list_positions(
    search: str | None = Query(default=None, max_length=100),
    status: str | None = Query(default=None, max_length=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    return ok(await service.list_positions(search=search, status=status, page=page, page_size=page_size))


@router.get("/lookup")
async def lookup_positions():
    return ok(await service.lookup_positions())


@router.get("/{position_id}")
async def get_position(position_id: str):
    return ok(await service.get_position_detail(position_id))


@router.post("", status_code=201)
async def create_position(body: PositionCreate):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.create_position(body))


@router.put("/{position_id}")
async def update_position(position_id: str, body: PositionUpdate):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.update_position(position_id, body))


@router.post("/{position_id}/jobdesk")
async def upload_jobdesk(position_id: str, updated_by: str = Form(default=""), file: UploadFile = File(...)):
    require_actor(updated_by, "updated_by")
    data, ext = await uploads.read_upload(file)
    return ok(await service.set_jobdesk(position_id, data, ext))


@router.get("/{position_id}/jobdesk")
async def download_jobdesk(position_id: str):
    path, stored = await service.get_jobdesk_path(position_id)
    return FileResponse(
        path,
        media_type=uploads.media_type_for(stored),
        headers=uploads.download_headers(f"jobdesk-{position_id}", stored),
    )


@router.patch("/{position_id}/deactivate")
async def deactivate_position(position_id: str, body: DeactivateBody):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.deactivate_position(position_id, body))


@router.patch("/{position_id}/activate")
async def activate_position(position_id: str, body: ActorBody):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.activate_position(position_id))
