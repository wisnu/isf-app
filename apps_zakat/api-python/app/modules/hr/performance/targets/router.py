from __future__ import annotations

from datetime import date

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import FileResponse, Response

from app.core import uploads
from app.modules.hr.access import PiiTier, ViewerUserId
from app.modules.hr.performance import _common as common
from app.modules.hr.performance.targets import service
from app.shared.actor import require_actor
from app.shared.response import ok
from app.shared.scope import ScopeBranch

router = APIRouter(prefix="/hr/performance/targets", tags=["hr-performance-targets"])


@router.get("")
async def list_targets(
    period_year: str | None = Query(default=None, max_length=4),
    employee_id: str | None = Query(default=None, max_length=20),
    work_unit_id: str | None = Query(default=None, max_length=50),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    return ok(await service.list_targets(
        period_year=period_year, employee_id=employee_id, work_unit_id=work_unit_id, search=search,
        page=page, page_size=page_size, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.get("/template")
async def download_template(
    employee_id: str = Query(min_length=1, max_length=20),
    period_year: str = Query(max_length=4),
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    data = await service.build_template(
        employee_id, period_year, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    return Response(
        content=data, media_type=common.XLSX_MEDIA,
        headers=uploads.download_headers(f"target-template-{period_year}", "template.xlsx"))


@router.put("/{employee_id}/{period_year}/files/{slot}")
async def upload_file(
    employee_id: str, period_year: str, slot: str,
    file: UploadFile = File(...), document_date: date = Form(...), updated_by: str = Form(default=""),
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    actor = require_actor(updated_by, "updated_by")
    _col, _d, kind = common.slot_spec(common.TARGET_SLOTS, slot)
    data, ext = await common.read_slot_upload(file, kind)
    return ok(await service.set_file(
        employee_id, period_year, slot, data, ext, document_date, actor=actor,
        scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.get("/{target_id}")
async def get_target(
    target_id: int, scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    return ok(await service.get_target(
        target_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.get("/{target_id}/files/{slot}")
async def download_file(
    target_id: int, slot: str,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    path, stored, row = await service.get_file_path(
        target_id, slot, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    return FileResponse(
        path, media_type=uploads.media_type_for(stored),
        headers=uploads.download_headers(f"{slot}-{row['employee_id']}-{row['period_year']}", stored))
