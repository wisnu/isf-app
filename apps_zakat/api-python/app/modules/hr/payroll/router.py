"""Router BACA penggajian. Prefix `/hr/payroll` (main.py menambah `/api`).

TIDAK ada endpoint tulis parameter/slip: BFF memanggil `save-and-submit` (entity `hr_payroll_param` /
`hr_salary_slip`) dan penulisan dilakukan dispatcher setelah otorisasi. Route statis (`lookups/*`,
`calculate-preview`) didefinisikan sebelum `/{id}`.
"""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.modules.hr.access import PiiTier, ViewerUserId
from app.modules.hr.payroll import service
from app.modules.hr.payroll.schema import CalculatePreviewBody, PageQuery, PageSizeQuery
from app.shared.response import ok
from app.shared.scope import ScopeBranch

router = APIRouter(prefix="/hr/payroll", tags=["hr-payroll"])


@router.get("/parameter-groups")
async def list_parameter_groups(
    search: str | None = Query(default=None, max_length=100), page: PageQuery = 1, page_size: PageSizeQuery = 25,
):
    return ok(await service.list_parameter_groups(search=search, page=page, page_size=page_size))


@router.get("/parameters")
async def list_parameters(
    search: str | None = Query(default=None, max_length=100),
    group_id: str | None = Query(default=None, max_length=20),
    is_active: str | None = Query(default=None, max_length=1),
    period: str | None = Query(default=None, max_length=1),
    page: PageQuery = 1, page_size: PageSizeQuery = 25,
):
    return ok(await service.list_parameters(
        search=search, group_id=group_id, is_active=is_active, period=period, page=page, page_size=page_size))


@router.get("/schemes")
async def list_schemes(
    search: str | None = Query(default=None, max_length=100),
    position_id: str | None = Query(default=None, max_length=50),
    is_active: str | None = Query(default=None, max_length=1),
    page: PageQuery = 1, page_size: PageSizeQuery = 25,
):
    return ok(await service.list_schemes(
        search=search, position_id=position_id, is_active=is_active, page=page, page_size=page_size))


@router.get("/schemes/{scheme_id}")
async def get_scheme(scheme_id: int):
    return ok(await service.get_scheme_detail(scheme_id))


@router.get("/variables")
async def list_variables():
    return ok({"rows": await service.list_variables()})


@router.get("/slips/lookups/employees")
async def lookup_employees(
    search: str | None = Query(default=None, max_length=100),
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self",
):
    return ok({"rows": await service.lookup_employees(search=search, scope_branch=scope_branch, pii_tier=pii_tier)})


@router.get("/slips/lookups/schemes")
async def lookup_schemes(position_id: str | None = Query(default=None, max_length=50)):
    return ok({"rows": await service.lookup_schemes(position_id=position_id)})


@router.post("/slips/calculate-preview")
async def calculate_preview(body: CalculatePreviewBody, scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self"):
    return ok(await service.calculate_preview(body, scope_branch=scope_branch, pii_tier=pii_tier))


@router.get("/slips")
async def list_slips(
    search: str | None = Query(default=None, max_length=100),
    month: int | None = Query(default=None, ge=1, le=12),
    year: int | None = Query(default=None, ge=2000, le=2100),
    branch_code: str | None = Query(default=None, max_length=5),
    page: PageQuery = 1, page_size: PageSizeQuery = 25,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    return ok(await service.list_slips(
        search=search, month=month, year=year, branch_code=branch_code, page=page, page_size=page_size,
        scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.get("/slips/{salary_history_id}")
async def get_slip(
    salary_history_id: int, scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    return ok(await service.get_slip(
        salary_history_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))
