"""Router laporan rekap gaji. Scope cabang (`branch`) di-resolve BFF dari session."""

from __future__ import annotations

import asyncio
from datetime import datetime

from fastapi import APIRouter, Query, Response
from fastapi.responses import JSONResponse

from app.modules.hr.payroll_recap import service
from app.modules.hr.payroll_recap.export import build_payroll_recap_xlsx
from app.shared.errors import safe_error
from app.shared.response import err, ok

router = APIRouter(prefix="/hr/report", tags=["hr-payroll-recap"])

_DB_UNAVAILABLE = err("DB_UNAVAILABLE", "Database tidak tersedia")
_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _bad(e: ValueError) -> JSONResponse:
    return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", safe_error(e)))


@router.get("/payroll-recap")
async def get_payroll_recap(
    month: int = Query(ge=1, le=12),
    year: int = Query(ge=2000, le=2100),
    branch: str | None = Query(default=None, max_length=10),
    work_unit: str | None = Query(default=None, max_length=50),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    try:
        result = await service.list_recap(
            month=month, year=year, branch=branch, work_unit=work_unit, page=page, page_size=page_size,
        )
    except ValueError as e:
        return _bad(e)
    if result is None:
        return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
    return ok(result)


@router.get("/payroll-recap/export.xlsx")
async def export_payroll_recap(
    month: int = Query(ge=1, le=12),
    year: int = Query(ge=2000, le=2100),
    branch: str | None = Query(default=None, max_length=10),
    work_unit: str | None = Query(default=None, max_length=50),
):
    try:
        rows = await service.export_rows(month=month, year=year, branch=branch, work_unit=work_unit)
    except ValueError as e:
        return _bad(e)
    if rows is None:
        return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
    parts = []
    if branch:
        parts.append(f"Cabang: {branch.upper()}")
    if work_unit:
        parts.append(f"Bidang Kerja: {work_unit}")
    content = await asyncio.to_thread(build_payroll_recap_xlsx, rows, month, year, " | ".join(parts))
    filename = f"rekap-gaji-{year}{month:02d}-{datetime.now():%H%M%S}.xlsx"
    return Response(
        content=content, media_type=_XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
