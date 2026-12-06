"""BFF — HR Penempatan/Karier, Grade & Kontrak (Grup 5). Tulis langsung (RBAC + audit ID saja)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from app.modules.hr._common import IdPath, IntId, audit_hr, read_scope, relay
from app.services.auth import require_menu
from app.services.proxy import get_api_python, post_api_python
from app.services.session_ctx import branch_scope
from app.shared.urlpath import seg

router = APIRouter(prefix="/api/hr", tags=["hr-career"])

_EMP = "hr.employees"
_PLC = "hr.placements"
_B = "/api/hr"


class PlacementIn(BaseModel):
    work_unit_id: str = Field(min_length=1, max_length=50)
    position_id: str = Field(min_length=1, max_length=50)
    effective_date: date


class EffectiveDateIn(BaseModel):
    effective_date: date


class GradeIn(BaseModel):
    rank: int = Field(ge=0, le=99)
    effective_date: date


class ContractIn(BaseModel):
    contract_no: str = Field(min_length=1, max_length=100)
    start_date: date
    end_date: date
    description: str | None = Field(default=None, max_length=100)


async def _write(request: Request, path: str, body: dict | None, user_id: str, method: str, event: str,
                 menu: str, audit_payload: dict):
    if method == "DELETE":
        resp = await post_api_python(
            path, json_body={}, method="DELETE", params={**branch_scope(request), "updated_by": user_id})
    else:
        resp = await post_api_python(
            path, json_body={**(body or {}), "updated_by": user_id}, method=method, params=branch_scope(request))
    if resp.status_code < 300:
        await audit_hr(request, event, user_id, {"menu_key": menu, **audit_payload})
    return relay(resp)


# ── Penempatan ───────────────────────────────────────────────────────────────


@router.get("/placements")
async def list_placements(
    request: Request,
    _: str = Depends(require_menu(_PLC, "view")),
    employee_id: str | None = Query(default=None, max_length=50, pattern=r"^[A-Za-z0-9_-]+$"),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    params: dict = {**read_scope(request), "page": page, "page_size": page_size}
    for k, v in (("employee_id", employee_id), ("search", search)):
        if v:
            params[k] = v
    return relay(await get_api_python(f"{_B}/placements", params=params))


@router.get("/employees/{employee_id}/placements")
async def list_employee_placements(
    employee_id: IdPath, request: Request, _: str = Depends(require_menu(_PLC, "view")),
):
    return relay(await get_api_python(f"{_B}/employees/{seg(employee_id)}/placements", params=read_scope(request)))


@router.post("/employees/{employee_id}/placements", status_code=201)
async def create_placement(
    employee_id: IdPath, body: PlacementIn, request: Request,
    user_id: str = Depends(require_menu(_PLC, "tambah")),
):
    return await _write(request, f"{_B}/employees/{seg(employee_id)}/placements", body.model_dump(mode="json"),
                        user_id, "POST", "hr_placement_created", _PLC, {"employee_id": employee_id})


@router.put("/placements/{career_history_id}")
async def update_placement(
    career_history_id: IntId, body: EffectiveDateIn, request: Request,
    user_id: str = Depends(require_menu(_PLC, "edit")),
):
    return await _write(request, f"{_B}/placements/{career_history_id}", body.model_dump(mode="json"),
                        user_id, "PUT", "hr_placement_updated", _PLC, {"career_history_id": career_history_id})


@router.delete("/placements/{career_history_id}")
async def delete_placement(
    career_history_id: IntId, request: Request, user_id: str = Depends(require_menu(_PLC, "hapus")),
):
    return await _write(request, f"{_B}/placements/{career_history_id}", None,
                        user_id, "DELETE", "hr_placement_deleted", _PLC, {"career_history_id": career_history_id})


# ── Grade ────────────────────────────────────────────────────────────────────


@router.get("/employees/{employee_id}/grades")
async def list_grades(employee_id: IdPath, request: Request, _: str = Depends(require_menu(_EMP, "view"))):
    return relay(await get_api_python(f"{_B}/employees/{seg(employee_id)}/grades", params=read_scope(request)))


@router.post("/employees/{employee_id}/grades", status_code=201)
async def create_grade(
    employee_id: IdPath, body: GradeIn, request: Request, user_id: str = Depends(require_menu(_EMP, "edit")),
):
    return await _write(request, f"{_B}/employees/{seg(employee_id)}/grades", body.model_dump(mode="json"),
                        user_id, "POST", "hr_grade_created", _EMP, {"employee_id": employee_id})


@router.put("/grades/{rank_history_id}")
async def update_grade(
    rank_history_id: IntId, body: EffectiveDateIn, request: Request,
    user_id: str = Depends(require_menu(_EMP, "edit")),
):
    return await _write(request, f"{_B}/grades/{rank_history_id}", body.model_dump(mode="json"),
                        user_id, "PUT", "hr_grade_updated", _EMP, {"rank_history_id": rank_history_id})


@router.delete("/grades/{rank_history_id}")
async def delete_grade(
    rank_history_id: IntId, request: Request, user_id: str = Depends(require_menu(_EMP, "hapus")),
):
    return await _write(request, f"{_B}/grades/{rank_history_id}", None,
                        user_id, "DELETE", "hr_grade_deleted", _EMP, {"rank_history_id": rank_history_id})


# ── Kontrak ──────────────────────────────────────────────────────────────────


@router.get("/employees/{employee_id}/contracts")
async def list_contracts(employee_id: IdPath, request: Request, _: str = Depends(require_menu(_EMP, "view"))):
    return relay(await get_api_python(f"{_B}/employees/{seg(employee_id)}/contracts", params=read_scope(request)))


@router.post("/employees/{employee_id}/contracts", status_code=201)
async def create_contract(
    employee_id: IdPath, body: ContractIn, request: Request, user_id: str = Depends(require_menu(_EMP, "edit")),
):
    return await _write(request, f"{_B}/employees/{seg(employee_id)}/contracts", body.model_dump(mode="json"),
                        user_id, "POST", "hr_contract_created", _EMP, {"employee_id": employee_id})
