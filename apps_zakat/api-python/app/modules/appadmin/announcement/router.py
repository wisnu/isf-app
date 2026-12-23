from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.appadmin.announcement import service
from app.modules.appadmin.announcement.schema import (
    AnnouncementCreate,
    AnnouncementUpdate,
    ReadIn,
    StatusIn,
)
from app.shared.actor import require_actor
from app.shared.errors import safe_error
from app.shared.response import err, ok

# Admin — di-include ke appadmin router → /api/appadmin/announcements
router = APIRouter(prefix="/announcements", tags=["announcements"])
# User — didaftarkan di main.py → /api/announcements
user_router = APIRouter(prefix="/announcements", tags=["announcements-user"])

_NOT_FOUND = "Pengumuman tidak ditemukan"


def _not_found() -> JSONResponse:
    return JSONResponse(status_code=404, content=err("NOT_FOUND", _NOT_FOUND))


def _invalid(exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", safe_error(exc)))


@router.get("")
async def list_announcements(
    tenant_id: str = Query(..., min_length=1, max_length=40),
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=100),
    keyword: str | None = Query(None, max_length=100),
    state: str | None = Query(None, pattern="^(live|scheduled|expired|inactive)$"),
    level: str | None = Query(None, pattern="^(info|warning|critical)$"),
):
    rows, total = await service.list_announcements(
        tenant_id, page=page, limit=limit, keyword=keyword, state=state, level=level
    )
    # Pola sama dengan /appadmin/roles: pagination di dalam `data` (api.get hanya mengembalikan `data`).
    return ok({
        "rows": [r.model_dump(mode="json") for r in rows],
        "pagination": {
            "page": page, "limit": limit, "total": total,
            "total_pages": (total + limit - 1) // limit,
        },
    })


@router.get("/lookup/roles")
async def lookup_roles():
    return ok(await service.lookup_roles())


@router.post("")
async def create_announcement(payload: AnnouncementCreate):
    actor = require_actor(payload.created_by, "created_by")
    try:
        result = await service.create_announcement(payload, actor)
    except ValueError as e:
        return _invalid(e)
    return ok(result.model_dump(mode="json"))


@router.get("/{ann_id}")
async def get_announcement(ann_id: int, tenant_id: str = Query(..., min_length=1, max_length=40)):
    result = await service.get_announcement(tenant_id, ann_id)
    if result is None:
        return _not_found()
    return ok(result.model_dump(mode="json"))


@router.put("/{ann_id}")
async def update_announcement(ann_id: int, payload: AnnouncementUpdate):
    actor = require_actor(payload.updated_by, "updated_by")
    try:
        result = await service.update_announcement(ann_id, payload, actor)
    except ValueError as e:
        return _invalid(e)
    if result is None:
        return _not_found()
    return ok(result.model_dump(mode="json"))


@router.patch("/{ann_id}/status")
async def update_status(ann_id: int, payload: StatusIn):
    actor = require_actor(payload.updated_by, "updated_by")
    result = await service.set_status(payload.tenant_id, ann_id, payload.is_active, actor)
    if result is None:
        return _not_found()
    return ok(result.model_dump(mode="json"))


@router.delete("/{ann_id}")
async def delete_announcement(ann_id: int, tenant_id: str = Query(..., min_length=1, max_length=40)):
    if not await service.delete_announcement(tenant_id, ann_id):
        return _not_found()
    return ok({"id": ann_id})


# ── User: user_id/tenant_id/roles diisi BFF dari session (kanal internal) ─────

@user_router.get("/active")
async def list_active(
    user_id: str = Query(..., min_length=1, max_length=20),
    tenant_id: str = Query(..., min_length=1, max_length=40),
    roles: list[str] = Query([]),
):
    user = require_actor(user_id, "user_id")
    rows = await service.list_active(user, tenant_id, roles)
    return ok([r.model_dump(mode="json") for r in rows])


@user_router.post("/{ann_id}/read")
async def mark_read(ann_id: int, payload: ReadIn):
    user = require_actor(payload.user_id, "user_id")
    if not await service.mark_read(ann_id, user, payload.tenant_id, payload.roles):
        return _not_found()
    return ok({"id": ann_id, "read": True})
