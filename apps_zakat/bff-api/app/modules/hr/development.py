"""BFF — HR Pengembangan Karyawan / EDP (Grup 8). Identitas & scope dari session; audit ID saja."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Path, Query, Request, UploadFile

from app.modules.hr._common import IdPath, IntId, audit_hr, read_scope, relay
from app.modules.hr.performance import YearPath, download_file, upload_file
from app.services.auth import require_menu
from app.services.proxy import get_api_python
from app.services.upload import EDP_EXT, PDF_EXT
from app.shared.urlpath import seg
router = APIRouter(prefix="/api/hr/development/plans", tags=["hr-development"])

_MENU = "hr.development.plans"
_B = "/api/hr/development/plans"
EdpSlot = Annotated[str, Path(pattern=r"^(edp|edp_legal)$")]
_SLOT_EXT = {"edp": EDP_EXT, "edp_legal": PDF_EXT}


@router.get("")
async def list_plans(
    request: Request, _: str = Depends(require_menu(_MENU, "view")),
    period_year: str | None = Query(default=None, pattern=r"^\d{4}$"),
    employee_id: str | None = Query(default=None, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    params: dict = {**read_scope(request), "page": page, "page_size": page_size}
    for k, v in (("period_year", period_year), ("employee_id", employee_id), ("search", search)):
        if v:
            params[k] = v
    return relay(await get_api_python(_B, params=params))


@router.get("/template")
async def plan_template(
    request: Request, _: str = Depends(require_menu(_MENU, "view")),
    employee_id: str = Query(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
    period_year: str = Query(pattern=r"^\d{4}$"),
):
    return await download_file(
        f"{_B}/template", {**read_scope(request), "employee_id": employee_id, "period_year": period_year},
        "edp-template.xlsx")


@router.put("/{employee_id}/{period_year}/files/{slot}")
async def upload_plan_file(
    employee_id: IdPath, period_year: YearPath, slot: EdpSlot, request: Request,
    file: UploadFile = File(...), document_date: date = Form(...),
    user_id: str = Depends(require_menu(_MENU, "edit")),
):
    resp = await upload_file(
        f"{_B}/{seg(employee_id)}/{seg(period_year)}/files/{seg(slot)}", user_id, file,
        _SLOT_EXT[slot], document_date=document_date, params=read_scope(request))
    if resp.status_code < 300:
        await audit_hr(request, "hr_development_plan_file_uploaded", user_id,
                       {"menu_key": _MENU, "employee_id": employee_id, "period_year": period_year, "slot": slot})
    return relay(resp)


@router.get("/{edp_id}/files/{slot}")
async def download_plan_file(
    edp_id: IntId, slot: EdpSlot, request: Request, _: str = Depends(require_menu(_MENU, "detail")),
):
    return await download_file(f"{_B}/{edp_id}/files/{seg(slot)}", read_scope(request), f"{slot}-{edp_id}")
