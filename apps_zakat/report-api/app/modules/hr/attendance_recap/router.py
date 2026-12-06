"""Router laporan rekap absensi. `scope_branch` di-inject BFF dari session (branch RBAC)."""

from __future__ import annotations

import asyncio
from datetime import datetime

from fastapi import APIRouter, Query, Response
from fastapi.responses import JSONResponse

from app.modules.hr.attendance_recap import service
from app.modules.hr.attendance_recap.export import build_attendance_recap_xlsx
from app.shared.errors import safe_error
from app.shared.response import err, ok

router = APIRouter(prefix="/hr/report/attendance-recap", tags=["hr-attendance-recap"])

_DB_UNAVAILABLE = err("DB_UNAVAILABLE", "Database tidak tersedia")
_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _bad(e: ValueError) -> JSONResponse:
    return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", safe_error(e)))


@router.get("")
async def get_attendance_recap(
    date_from: str = Query(..., max_length=10),
    date_to: str = Query(..., max_length=10),
    branch_code: str | None = Query(default=None, max_length=10),
    scope_branch: str | None = Query(default=None, max_length=10),
    work_unit_id: str | None = Query(default=None, max_length=20),
    employee_id: str | None = Query(default=None, max_length=20),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    try:
        result = await service.list_attendance_recap(
            date_from=date_from, date_to=date_to, branch_code=branch_code, scope_branch=scope_branch,
            work_unit_id=work_unit_id, employee_id=employee_id, page=page, page_size=page_size,
        )
    except ValueError as e:
        return _bad(e)
    if result is None:
        return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
    return ok(result)


@router.get("/export.xlsx")
async def export_attendance_recap(
    date_from: str = Query(..., max_length=10),
    date_to: str = Query(..., max_length=10),
    branch_code: str | None = Query(default=None, max_length=10),
    scope_branch: str | None = Query(default=None, max_length=10),
    work_unit_id: str | None = Query(default=None, max_length=20),
    employee_id: str | None = Query(default=None, max_length=20),
):
    try:
        rows = await service.export_attendance_recap_rows(
            date_from=date_from, date_to=date_to, branch_code=branch_code, scope_branch=scope_branch,
            work_unit_id=work_unit_id, employee_id=employee_id,
        )
    except ValueError as e:
        return _bad(e)
    if rows is None:
        return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
    parts = [f"Periode: {date_from} s/d {date_to}"]
    if branch_code:
        parts.append(f"Cabang: {branch_code.upper()}")
    if work_unit_id:
        parts.append(f"Bidang Kerja: {work_unit_id}")
    content = await asyncio.to_thread(build_attendance_recap_xlsx, rows, " | ".join(parts))
    filename = f"laporan-rekap-absensi-{datetime.now():%Y%m%d-%H%M%S}.xlsx"
    return Response(
        content=content, media_type=_XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
