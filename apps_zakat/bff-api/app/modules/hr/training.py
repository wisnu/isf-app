"""BFF — HR Pelatihan (Grup 5). Tulis langsung (RBAC + audit ID saja)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from app.modules.hr._common import IntId, audit_hr, read_scope, relay
from app.services.auth import require_menu
from app.services.proxy import get_api_python, post_api_python
from app.services.session_ctx import branch_scope

router = APIRouter(prefix="/api/hr/trainings", tags=["hr-trainings"])

_MENU = "hr.trainings"
_B = "/api/hr/trainings"


class TrainingBase(BaseModel):
    start_date: date
    end_date: date
    location: str = Field(min_length=1, max_length=100)
    topic: str = Field(min_length=1, max_length=100)
    cost_amount: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    certificate: str | None = Field(default=None, max_length=30)
    institution: str = Field(min_length=1, max_length=100)


class TrainingCreateIn(TrainingBase):
    employee_id: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")


@router.get("")
async def list_trainings(
    request: Request,
    _: str = Depends(require_menu(_MENU, "view")),
    employee_id: str | None = Query(default=None, max_length=50, pattern=r"^[A-Za-z0-9_-]+$"),
    search: str | None = Query(default=None, max_length=100),
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    params: dict = {**read_scope(request), "page": page, "page_size": page_size}
    for k, v in (("employee_id", employee_id), ("search", search)):
        if v:
            params[k] = v
    if date_from:
        params["date_from"] = date_from.isoformat()
    if date_to:
        params["date_to"] = date_to.isoformat()
    return relay(await get_api_python(_B, params=params))


@router.get("/{training_id}")
async def get_training(training_id: IntId, request: Request, _: str = Depends(require_menu(_MENU, "view"))):
    return relay(await get_api_python(f"{_B}/{training_id}", params=read_scope(request)))


@router.post("", status_code=201)
async def create_training(
    body: TrainingCreateIn, request: Request, user_id: str = Depends(require_menu(_MENU, "tambah")),
):
    resp = await post_api_python(
        _B, json_body={**body.model_dump(mode="json"), "updated_by": user_id}, params=branch_scope(request))
    if resp.status_code < 300:
        await audit_hr(request, "hr_training_created", user_id, {"menu_key": _MENU, "employee_id": body.employee_id})
    return relay(resp)


@router.put("/{training_id}")
async def update_training(
    training_id: IntId, body: TrainingBase, request: Request, user_id: str = Depends(require_menu(_MENU, "edit")),
):
    resp = await post_api_python(
        f"{_B}/{training_id}", json_body={**body.model_dump(mode="json"), "updated_by": user_id},
        method="PUT", params=branch_scope(request))
    if resp.status_code < 300:
        await audit_hr(request, "hr_training_updated", user_id, {"menu_key": _MENU, "training_id": training_id})
    return relay(resp)


@router.delete("/{training_id}")
async def delete_training(
    training_id: IntId, request: Request, user_id: str = Depends(require_menu(_MENU, "hapus")),
):
    resp = await post_api_python(
        f"{_B}/{training_id}", json_body={}, method="DELETE",
        params={**branch_scope(request), "updated_by": user_id})
    if resp.status_code < 300:
        await audit_hr(request, "hr_training_deleted", user_id, {"menu_key": _MENU, "training_id": training_id})
    return relay(resp)
