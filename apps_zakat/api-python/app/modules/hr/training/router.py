from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query

from app.modules.hr.access import PiiTier, ViewerUserId
from app.modules.hr.training import service
from app.modules.hr.training.schema import TrainingCreate, TrainingUpdate
from app.shared.actor import require_actor
from app.shared.response import ok
from app.shared.scope import ScopeBranch

router = APIRouter(prefix="/hr/trainings", tags=["hr-trainings"])


@router.get("")
async def list_trainings(
    employee_id: str | None = Query(default=None, max_length=50),
    search: str | None = Query(default=None, max_length=100),
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    scope_branch: ScopeBranch = None,
    pii_tier: PiiTier = "self",
    viewer_user_id: ViewerUserId = "",
):
    return ok(await service.list_trainings(
        employee_id=employee_id, search=search, date_from=date_from, date_to=date_to,
        page=page, page_size=page_size,
        scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id,
    ))


@router.get("/employees/{employee_id}/card")
async def training_card(
    employee_id: str,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    return ok(await service.get_training_card(
        employee_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.get("/{training_id}")
async def get_training(
    training_id: int,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    return ok(await service.get_training(
        training_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id))


@router.post("", status_code=201)
async def create_training(
    body: TrainingCreate,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.create_training(body, scope_branch=scope_branch))


@router.put("/{training_id}")
async def update_training(
    training_id: int, body: TrainingUpdate,
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    require_actor(body.updated_by, "updated_by")
    return ok(await service.update_training(training_id, body, scope_branch=scope_branch))


@router.delete("/{training_id}")
async def delete_training(
    training_id: int, updated_by: str = Query(default="", max_length=50),
    scope_branch: ScopeBranch = None, pii_tier: PiiTier = "self", viewer_user_id: ViewerUserId = "",
):
    require_actor(updated_by, "updated_by")
    return ok(await service.delete_training(training_id, scope_branch=scope_branch))
