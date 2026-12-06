"""BFF — HR Laporan (Grup 5): Daftar Karyawan (JSON + xlsx) & Kartu Pelatihan (xlsx). Tanpa PII."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.modules.hr._common import IdPath, read_scope, relay, require_any_menu_actions
from app.services.auth import require_menu
from app.services.proxy import get_report_api, stream_report_export
from app.services.session_ctx import resolve_branch
from app.shared.urlpath import seg

router = APIRouter(prefix="/api/hr", tags=["hr-report"])

_MENU = "hr.report.employee-list"
_card_gate = require_any_menu_actions(("hr.trainings", "view"), ("hr.employees", "view"))


def _report_branch(request: Request, branch: str | None) -> str | None:
    """Single-branch dikunci ke primary_branch (cabang lain → 403); all-access boleh param klien / semua."""
    if request.session.get("branch_access", "single") == "all":
        return (branch or "").strip() or None
    return resolve_branch(request, branch)


def _params(request: Request, work_unit_id, employment_status, is_active, branch) -> dict:
    params: dict = {}
    for k, v in (("work_unit_id", work_unit_id), ("employment_status", employment_status),
                 ("is_active", is_active)):
        if v:
            params[k] = v
    resolved = _report_branch(request, branch)
    if resolved:
        params["branch"] = resolved
    return params


@router.get("/report/employee-list")
async def employee_list(
    request: Request,
    _: str = Depends(require_menu(_MENU, "view")),
    work_unit_id: str | None = Query(default=None, max_length=20),
    employment_status: str | None = Query(default=None, max_length=1),
    is_active: str | None = Query(default=None, pattern="^[TF]$"),
    branch: str | None = Query(default=None, max_length=10),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    params = {**_params(request, work_unit_id, employment_status, is_active, branch),
              "page": page, "page_size": page_size}
    return relay(await get_report_api("/api/hr/report/employee-list", params=params))


@router.get("/report/employee-list/export.xlsx")
async def employee_list_export(
    request: Request,
    _: str = Depends(require_menu(_MENU, "view")),
    work_unit_id: str | None = Query(default=None, max_length=20),
    employment_status: str | None = Query(default=None, max_length=1),
    is_active: str | None = Query(default=None, pattern="^[TF]$"),
    branch: str | None = Query(default=None, max_length=10),
):
    return await stream_report_export(
        "/api/hr/report/employee-list/export.xlsx",
        params=_params(request, work_unit_id, employment_status, is_active, branch),
        default_disposition='attachment; filename="daftar-karyawan.xlsx"',
    )


@router.get("/employees/{employee_id}/training-card/export.xlsx")
async def training_card_export(employee_id: IdPath, request: Request, _: str = Depends(_card_gate)):
    return await stream_report_export(
        f"/api/hr/report/training-card/{seg(employee_id)}/export.xlsx",
        params=read_scope(request),
        default_disposition='attachment; filename="kartu-pelatihan.xlsx"',
    )
