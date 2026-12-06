"""Router laporan HR. Scope cabang (`branch`/`scope_branch`) & tier PII di-resolve BFF dari session."""

from __future__ import annotations

import asyncio
from datetime import datetime

from fastapi import APIRouter, Query, Response
from fastapi.responses import JSONResponse

from app.modules.hr.report import service
from app.modules.hr.report.export import build_employee_list_xlsx, build_training_card_xlsx
from app.modules.hr.report.schema import PiiTier, ViewerUserId
from app.shared.errors import safe_error
from app.shared.response import err, ok

router = APIRouter(prefix="/hr/report", tags=["hr-report"])

_DB_UNAVAILABLE = err("DB_UNAVAILABLE", "Database tidak tersedia")
_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _bad(e: ValueError) -> JSONResponse:
    return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", safe_error(e)))


@router.get("/employee-list")
async def get_employee_list(
    work_unit_id: str | None = Query(default=None, max_length=20),
    employment_status: str | None = Query(default=None, max_length=1),
    is_active: str | None = Query(default=None, max_length=1),
    branch: str | None = Query(default=None, max_length=10),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    try:
        result = await service.list_employee_report(
            work_unit_id=work_unit_id, employment_status=employment_status, is_active=is_active,
            branch=branch, page=page, page_size=page_size,
        )
    except ValueError as e:
        return _bad(e)
    if result is None:
        return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
    return ok(result)


@router.get("/employee-list/export.xlsx")
async def export_employee_list(
    work_unit_id: str | None = Query(default=None, max_length=20),
    employment_status: str | None = Query(default=None, max_length=1),
    is_active: str | None = Query(default=None, max_length=1),
    branch: str | None = Query(default=None, max_length=10),
):
    try:
        rows = await service.export_employee_rows(
            work_unit_id=work_unit_id, employment_status=employment_status, is_active=is_active, branch=branch,
        )
    except ValueError as e:
        return _bad(e)
    if rows is None:
        return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
    parts = []
    if branch:
        parts.append(f"Cabang: {branch.upper()}")
    if work_unit_id:
        parts.append(f"Bidang Kerja: {work_unit_id}")
    content = await asyncio.to_thread(build_employee_list_xlsx, rows, " | ".join(parts))
    filename = f"laporan-daftar-karyawan-{datetime.now():%Y%m%d-%H%M%S}.xlsx"
    return Response(
        content=content, media_type=_XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/training-card/{employee_id}/export.xlsx")
async def export_training_card(
    employee_id: str,
    pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
    scope_branch: str | None = Query(default=None, max_length=10),
):
    card = await service.get_training_card(
        employee_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id,
    )
    if card is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", "Karyawan tidak ditemukan."))
    content = await asyncio.to_thread(build_training_card_xlsx, card)
    filename = f"kartu-pelatihan-{datetime.now():%Y%m%d-%H%M%S}.xlsx"
    return Response(
        content=content, media_type=_XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
