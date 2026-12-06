"""Router karyawan. Prefix `/hr/employees` (main.py menambah `/api`).

Tambah/ubah profil TIDAK ada di sini: BFF memanggil `save-and-submit` (entity `hr_employee`).
Route statis (`check-availability`) didefinisikan sebelum `/{employee_id}`.
"""

from __future__ import annotations

from fastapi import APIRouter, File, Form, Query, Response, UploadFile

from app.modules.hr.access import PiiTier, ViewerUserId
from app.modules.hr.employees import service
from app.modules.hr.employees.schema import ActivateBody, DeactivateBody
from app.shared.actor import require_actor
from app.shared.response import ok
from app.shared.scope import ScopeBranch

router = APIRouter(prefix="/hr/employees", tags=["hr-employees"])


@router.get("")
async def list_employees(
    search: str | None = Query(default=None, max_length=100),
    work_unit_id: str | None = Query(default=None, max_length=50),
    position_id: str | None = Query(default=None, max_length=50),
    employment_status: str | None = Query(default=None, max_length=1),
    is_active: str | None = Query(default=None, max_length=1),
    branch: str | None = Query(default=None, max_length=5),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    sort: str = Query(default="full_name", max_length=20),
    order: str = Query(default="asc", pattern="^(asc|desc)$"),
    scope_branch: ScopeBranch = None,
    pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    return ok(await service.list_employees(
        search=search, work_unit_id=work_unit_id, position_id=position_id,
        employment_status=employment_status, is_active=is_active, branch=branch, page=page,
        page_size=page_size, sort=sort, order=order, scope_branch=scope_branch,
        pii_tier=pii_tier, viewer_user_id=viewer_user_id,
    ))


@router.get("/check-availability")
async def check_availability(
    employee_id: str | None = Query(default=None, max_length=20),
    attendance_id: str | None = Query(default=None, max_length=20),
    exclude_employee_id: str | None = Query(default=None, max_length=20),
):
    return ok(await service.check_availability(
        employee_id=employee_id, attendance_id=attendance_id, exclude_employee_id=exclude_employee_id))


@router.get("/{employee_id}")
async def get_employee(
    employee_id: str, scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    return ok(await service.get_employee(
        employee_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.post("/{employee_id}/activate")
async def activate_employee(employee_id: str, body: ActivateBody, scope_branch: ScopeBranch = None):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.activate(employee_id, body, scope_branch=scope_branch))


@router.post("/{employee_id}/deactivate")
async def deactivate_employee(employee_id: str, body: DeactivateBody, scope_branch: ScopeBranch = None):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.deactivate(employee_id, body, scope_branch=scope_branch))


@router.post("/{employee_id}/photos")
async def upload_photo(
    employee_id: str,
    photo_type: str = Form(...),
    updated_by: str = Form(default=""),
    file: UploadFile = File(...),
    scope_branch: ScopeBranch = None,
):
    require_actor(updated_by, "updated_by")
    data, ext = await service.read_image_upload(file)
    return ok(await service.upload_photo(employee_id, photo_type, data, ext, scope_branch=scope_branch))


@router.get("/{employee_id}/photos/{photo_type}")
async def get_photo(
    employee_id: str, photo_type: str, scope_branch: ScopeBranch = None,
    pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    data, media_type = await service.get_photo(
        employee_id, photo_type, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    return Response(
        content=data, media_type=media_type,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store",
                 "Content-Disposition": "inline"},
    )
