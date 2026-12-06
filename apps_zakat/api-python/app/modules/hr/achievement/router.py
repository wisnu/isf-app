from __future__ import annotations

from fastapi import APIRouter, Query

from app.modules.hr.access import PiiTier, ViewerUserId
from app.modules.hr.achievement import service
from app.modules.hr.achievement.schema import AchievementCreate, AchievementUpdate
from app.shared.actor import require_actor
from app.shared.response import ok
from app.shared.scope import ScopeBranch

router = APIRouter(prefix="/hr/achievements", tags=["hr-achievements"])


@router.get("")
async def list_achievements(
    employee_id: str | None = Query(default=None, max_length=50),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    scope_branch: ScopeBranch = None,
    pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    return ok(await service.list_achievements(
        employee_id=employee_id, search=search, page=page, page_size=page_size,
        scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id,
    ))


@router.get("/{achievement_id}")
async def get_achievement(
    achievement_id: int,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    return ok(await service.get_achievement(
        achievement_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.post("", status_code=201)
async def create_achievement(
    body: AchievementCreate,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.create_achievement(body, scope_branch=scope_branch))


@router.put("/{achievement_id}")
async def update_achievement(
    achievement_id: int, body: AchievementUpdate,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.update_achievement(achievement_id, body, scope_branch=scope_branch))


@router.delete("/{achievement_id}")
async def delete_achievement(
    achievement_id: int, updated_by: str = Query(default="", max_length=50),
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    require_actor(updated_by, "updated_by")
    return ok(await service.delete_achievement(achievement_id, scope_branch=scope_branch))
