"""BFF — HR Parameter: Jam Kerja & Kode Absensi (Grup 4). Parameter global (tanpa scope cabang)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from app.modules.hr._common import SymbolQuery, audit_hr, relay
from app.services.auth import require_menu
from app.services.proxy import get_api_python, post_api_python

router = APIRouter(prefix="/api/hr/parameter", tags=["hr-parameter"])

_HOURS = "hr.parameter.work-hours"
_CODES = "hr.parameter.attendance-codes"
_B = "/api/hr/parameter"


class WorkHoursIn(BaseModel):
    start_time: str = Field(max_length=5)
    end_time: str = Field(max_length=5)


class AttendanceCodeIn(BaseModel):
    symbol: str = Field(max_length=10)
    description: str = Field(max_length=100)
    attendance_status: str = Field(max_length=1)


class AttendanceCodeEditIn(BaseModel):
    description: str = Field(max_length=100)
    attendance_status: str = Field(max_length=1)


@router.get("/work-hours")
async def get_work_hours(_: str = Depends(require_menu(_HOURS, "view"))):
    return relay(await get_api_python(f"{_B}/work-hours"))


@router.put("/work-hours")
async def update_work_hours(
    body: WorkHoursIn, request: Request, user_id: str = Depends(require_menu(_HOURS, "edit"))
):
    resp = await post_api_python(
        f"{_B}/work-hours", json_body={**body.model_dump(), "updated_by": user_id}, method="PUT"
    )
    if resp.status_code < 300:
        await audit_hr(request, "hr_work_hours_updated", user_id, {"menu_key": _HOURS})
    return relay(resp)


@router.get("/attendance-codes")
async def list_attendance_codes(
    _: str = Depends(require_menu(_CODES, "view")),
    search: str | None = Query(default=None, max_length=100),
    attendance_status: str | None = Query(default=None, pattern="^[HIACTS]$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    params: dict = {"page": page, "page_size": page_size}
    for k, v in (("search", search), ("attendance_status", attendance_status)):
        if v:
            params[k] = v
    return relay(await get_api_python(f"{_B}/attendance-codes", params=params))


@router.get("/attendance-codes/detail")
async def get_attendance_code(symbol: SymbolQuery, _: str = Depends(require_menu(_CODES, "detail"))):
    return relay(await get_api_python(f"{_B}/attendance-codes/detail", params={"symbol": symbol}))


@router.post("/attendance-codes", status_code=201)
async def create_attendance_code(
    body: AttendanceCodeIn, request: Request, user_id: str = Depends(require_menu(_CODES, "tambah"))
):
    resp = await post_api_python(
        f"{_B}/attendance-codes", json_body={**body.model_dump(), "updated_by": user_id}
    )
    if resp.status_code < 300:
        await audit_hr(request, "hr_attendance_code_created", user_id, {"menu_key": _CODES, "symbol": body.symbol.strip().upper()})
    return relay(resp)


@router.put("/attendance-codes/detail")
async def update_attendance_code(
    symbol: SymbolQuery, body: AttendanceCodeEditIn, request: Request,
    user_id: str = Depends(require_menu(_CODES, "edit")),
):
    resp = await post_api_python(
        f"{_B}/attendance-codes/detail", json_body={**body.model_dump(), "updated_by": user_id}, method="PUT",
        params={"symbol": symbol},
    )
    if resp.status_code < 300:
        await audit_hr(request, "hr_attendance_code_updated", user_id, {"menu_key": _CODES, "symbol": symbol.upper()})
    return relay(resp)


@router.delete("/attendance-codes/detail")
async def delete_attendance_code(
    symbol: SymbolQuery, request: Request, user_id: str = Depends(require_menu(_CODES, "hapus"))
):
    resp = await post_api_python(
        f"{_B}/attendance-codes/detail", json_body={}, method="DELETE",
        params={"symbol": symbol, "updated_by": user_id}
    )
    if resp.status_code < 300:
        await audit_hr(request, "hr_attendance_code_deleted", user_id, {"menu_key": _CODES, "symbol": symbol.upper()})
    return relay(resp)
