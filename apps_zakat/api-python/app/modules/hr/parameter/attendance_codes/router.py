from __future__ import annotations

from fastapi import APIRouter, Query

from app.modules.hr.parameter.attendance_codes import service
from app.modules.hr.parameter.attendance_codes.schema import (
    SYMBOL_PATTERN,
    AttendanceCodeCreate,
    AttendanceCodeUpdate,
)
from app.shared.actor import require_actor
from app.shared.response import ok

router = APIRouter(prefix="/hr/parameter/attendance-codes", tags=["hr-attendance-codes"])


@router.get("")
async def list_codes(
    search: str | None = Query(default=None, max_length=100),
    attendance_status: str | None = Query(default=None, max_length=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    return ok(
        await service.list_codes(
            search=search, attendance_status=attendance_status, page=page, page_size=page_size
        )
    )


# Kode via query param (bukan segmen path): kode legacy memuat '/' (mis. 'I/PC').
@router.get("/detail")
async def get_code(symbol: str = Query(pattern=SYMBOL_PATTERN)):
    return ok(await service.get_code(symbol))


@router.post("", status_code=201)
async def create_code(body: AttendanceCodeCreate):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.create_code(body))


@router.put("/detail")
async def update_code(body: AttendanceCodeUpdate, symbol: str = Query(pattern=SYMBOL_PATTERN)):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.update_code(symbol, body))


@router.delete("/detail")
async def delete_code(symbol: str = Query(pattern=SYMBOL_PATTERN), updated_by: str = Query(default="")):
    require_actor(updated_by, "updated_by")
    return ok(await service.delete_code(symbol))
