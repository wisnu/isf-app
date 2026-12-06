from __future__ import annotations

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import FileResponse, Response

from app.core import uploads
from app.modules.hr.access import PiiTier, ViewerUserId
from app.modules.hr.performance.appraisals import service
from app.modules.hr.performance.appraisals.schema import AppraisalCreate, AppraisalReview
from app.shared.actor import require_actor
from app.shared.response import ok
from app.shared.scope import ScopeBranch

router = APIRouter(prefix="/hr/performance/appraisals", tags=["hr-performance-appraisals"])

XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("")
async def list_appraisals(
    employee_id: str | None = Query(default=None, max_length=50),
    year_period: str | None = Query(default=None, pattern=r"^\d{4}$"),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    return ok(await service.list_appraisals(
        employee_id=employee_id, year_period=year_period, search=search, page=page, page_size=page_size,
        scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id,
    ))


@router.get("/form-items")
async def form_items(
    employee_id: str = Query(min_length=1, max_length=20),
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    return ok(await service.form_items(
        employee_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.post("", status_code=201)
async def create_appraisal(
    body: AppraisalCreate,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    actor = require_actor(body.updated_by, "updated_by")
    return ok(await service.create_appraisal(
        body, actor_user=actor, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.get("/{appraisal_id}")
async def get_appraisal(
    appraisal_id: int,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    return ok(await service.get_appraisal(
        appraisal_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.post("/{appraisal_id}/review")
async def review_appraisal(
    appraisal_id: int, body: AppraisalReview,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    actor = require_actor(body.updated_by, "updated_by")
    return ok(await service.review_appraisal(
        appraisal_id, body, actor_user=actor,
        scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.get("/{appraisal_id}/export")
async def export_appraisal(
    appraisal_id: int,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    data = await service.export_appraisal(
        appraisal_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    return Response(
        content=data, media_type=XLSX_MEDIA,
        headers={
            "Content-Disposition": f'attachment; filename="appraisal-{appraisal_id}.xlsx"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.put("/{appraisal_id}/legal-file")
async def upload_legal_file(
    appraisal_id: int,
    updated_by: str = Form(default=""), file: UploadFile = File(...),
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    actor = require_actor(updated_by, "updated_by")
    data, ext = await uploads.read_upload(file, allowed_ext=service.LEGAL_EXT)
    return ok(await service.set_legal_file(
        appraisal_id, data, ext, actor_user=actor,
        scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.get("/{appraisal_id}/legal-file")
async def download_legal_file(
    appraisal_id: int,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    path, stored = await service.get_legal_path(
        appraisal_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    return FileResponse(
        path, media_type=uploads.media_type_for(stored),
        headers=uploads.download_headers(f"appraisal-{appraisal_id}-legal", stored),
    )
