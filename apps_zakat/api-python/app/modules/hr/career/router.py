from __future__ import annotations

from fastapi import APIRouter, Query

from app.modules.hr.access import PiiTier, ViewerUserId
from app.modules.hr.career import service
from app.modules.hr.career.schema import (
    ContractCreate,
    EffectiveDateBody,
    GradeCreate,
    PlacementCreate,
)
from app.shared.actor import require_actor
from app.shared.response import ok
from app.shared.scope import ScopeBranch

router = APIRouter(prefix="/hr", tags=["hr-career"])


@router.get("/placements")
async def list_placements(
    employee_id: str | None = Query(default=None, max_length=50),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    scope_branch: ScopeBranch = None,
    pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    return ok(await service.list_placements(
        employee_id=employee_id, search=search, page=page, page_size=page_size,
        scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id,
    ))


@router.post("/employees/{employee_id}/placements", status_code=201)
async def create_placement(
    employee_id: str, body: PlacementCreate,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.create_placement(employee_id, body, scope_branch=scope_branch))


@router.put("/placements/{career_history_id}")
async def update_placement(
    career_history_id: int, body: EffectiveDateBody,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.update_placement(career_history_id, body, scope_branch=scope_branch))


@router.delete("/placements/{career_history_id}")
async def delete_placement(
    career_history_id: int, updated_by: str = Query(default="", max_length=50),
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    require_actor(updated_by, "updated_by")
    return ok(await service.delete_placement(career_history_id, scope_branch=scope_branch))


@router.get("/employees/{employee_id}/placements")
async def list_employee_placements(
    employee_id: str,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    return ok({"rows": await service.list_employee_placements(
        employee_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)})


@router.get("/employees/{employee_id}/grades")
async def list_grades(
    employee_id: str,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    return ok({"rows": await service.list_grades(
        employee_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)})


@router.post("/employees/{employee_id}/grades", status_code=201)
async def create_grade(
    employee_id: str, body: GradeCreate,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.create_grade(employee_id, body, scope_branch=scope_branch))


@router.put("/grades/{rank_history_id}")
async def update_grade(
    rank_history_id: int, body: EffectiveDateBody,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.update_grade(rank_history_id, body, scope_branch=scope_branch))


@router.delete("/grades/{rank_history_id}")
async def delete_grade(
    rank_history_id: int, updated_by: str = Query(default="", max_length=50),
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    require_actor(updated_by, "updated_by")
    return ok(await service.delete_grade(rank_history_id, scope_branch=scope_branch))


@router.get("/employees/{employee_id}/contracts")
async def list_contracts(
    employee_id: str,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    return ok({"rows": await service.list_contracts(
        employee_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)})


@router.post("/employees/{employee_id}/contracts", status_code=201)
async def create_contract(
    employee_id: str, body: ContractCreate,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.create_contract(employee_id, body, scope_branch=scope_branch))
