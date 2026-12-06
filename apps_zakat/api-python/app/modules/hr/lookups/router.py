from __future__ import annotations

from fastapi import APIRouter, Query

from app.modules.hr.access import PiiTier, ViewerUserId
from app.modules.hr.lookups import service
from app.shared.response import ok
from app.shared.scope import ScopeBranch

router = APIRouter(prefix="/hr/lookups", tags=["hr-lookups"])


@router.get("/work-units")
async def work_units(
    search: str | None = Query(default=None, max_length=100), include_inactive: bool = False,
):
    return ok({"rows": await service.list_work_units(search=search, include_inactive=include_inactive)})


@router.get("/work-unit-positions")
async def work_unit_positions(
    work_unit_id: str | None = Query(default=None, max_length=50), include_inactive: bool = False,
):
    return ok({"rows": await service.list_work_unit_positions(
        work_unit_id=work_unit_id, include_inactive=include_inactive)})


@router.get("/supervisors")
async def supervisors(
    search: str | None = Query(default=None, max_length=100),
    exclude_employee_id: str | None = Query(default=None, max_length=20),
    scope_branch: ScopeBranch = None,
    pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    return ok({"rows": await service.list_supervisors(
        search=search, exclude_employee_id=exclude_employee_id, scope_branch=scope_branch,
        pii_tier=pii_tier, viewer_user_id=viewer_user_id)})
