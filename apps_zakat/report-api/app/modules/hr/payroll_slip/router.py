"""Router ekspor slip gaji. Scope cabang, tier & viewer di-resolve BFF dari session (IDOR → 404)."""

from __future__ import annotations

import asyncio
from datetime import datetime

from fastapi import APIRouter, Path, Query, Response
from fastapi.responses import JSONResponse

from app.modules.hr.payroll_slip import service
from app.modules.hr.payroll_slip.export import build_slip_xlsx
from app.modules.hr.report.schema import PiiTier, ViewerUserId
from app.shared.response import err

router = APIRouter(prefix="/hr/payroll", tags=["hr-payroll-slip"])

_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/slips/{slip_id}/export.xlsx")
async def export_slip(
    slip_id: int = Path(ge=1, le=2_147_483_647),
    pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
    scope_branch: str | None = Query(default=None, max_length=10),
):
    slip = await service.get_slip(
        slip_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id,
    )
    if slip is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", "Slip gaji tidak ditemukan."))
    content = await asyncio.to_thread(build_slip_xlsx, slip)
    filename = f"slip-gaji-{datetime.now():%Y%m%d-%H%M%S}.xlsx"
    return Response(
        content=content, media_type=_XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{filename}"',
                 "Cache-Control": "private, no-store"},
    )
