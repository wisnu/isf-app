"""BFF — HR Lookup (Grup 5): login + salah satu menu HR `view`; supervisors butuh hr.employees tambah/edit."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.modules.hr._common import read_scope, relay, require_any_menu_actions
from app.services.proxy import get_api_python

router = APIRouter(prefix="/api/hr/lookups", tags=["hr-lookups"])

_HR_VIEW_MENUS = (
    "hr.employees", "hr.placements", "hr.trainings", "hr.achievements", "hr.report.employee-list",
)
_view_gate = require_any_menu_actions(*[(m, "view") for m in _HR_VIEW_MENUS])
_supervisor_gate = require_any_menu_actions(("hr.employees", "tambah"), ("hr.employees", "edit"))
_B = "/api/hr/lookups"


@router.get("/work-units")
async def work_units(_: str = Depends(_view_gate), search: str | None = Query(default=None, max_length=100)):
    return relay(await get_api_python(f"{_B}/work-units", params={"search": search} if search else None))


@router.get("/work-unit-positions")
async def work_unit_positions(
    _: str = Depends(_view_gate), work_unit_id: str | None = Query(default=None, max_length=50),
):
    return relay(await get_api_python(
        f"{_B}/work-unit-positions", params={"work_unit_id": work_unit_id} if work_unit_id else None))


@router.get("/supervisors")
async def supervisors(
    request: Request,
    _: str = Depends(_supervisor_gate),
    search: str | None = Query(default=None, max_length=100),
    exclude_employee_id: str | None = Query(default=None, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
):
    params = dict(read_scope(request))
    for k, v in (("search", search), ("exclude_employee_id", exclude_employee_id)):
        if v:
            params[k] = v
    return relay(await get_api_python(f"{_B}/supervisors", params=params))
