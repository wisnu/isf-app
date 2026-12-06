"""BFF — HR Laporan Rekapitulasi Absensi (Grup 6, menu `hr.report.attendance-recap`).

- Baca JSON (`/report/attendance-recap`) dan export `.xlsx` (streaming via `stream_report_export`).
- Scope cabang: single-branch dikunci ke `primary_branch` (`scope_branch` dari `branch_scope`, cabang lain → 403
  BRANCH_DENIED); all-access boleh memfilter cabang. report-api juga menerima `scope_branch` dari BFF.
- Tanpa auto-load di UI: endpoint ini hanya dipanggil saat pengguna menekan "Tampilkan".
"""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from app.modules.hr._common import relay
from app.services.auth import AppHTTPError, require_menu
from app.services.proxy import get_api_python, get_report_api, stream_report_export
from app.services.session_ctx import branch_scope, resolve_branch
from app.shared.response import err, ok

router = APIRouter(prefix="/api/hr", tags=["hr-attendance-report"])

_MENU = "hr.report.attendance-recap"
_PATH = "/api/hr/report/attendance-recap"
_XLSX_DISPOSITION = 'attachment; filename="rekap-absensi.xlsx"'
_BRANCH_PAGE_SIZE = 100
_BRANCH_MAX_PAGES = 50


def _report_branch(request: Request, branch: str | None) -> str | None:
    """Single-branch: cabang lain → 403 (resolve_branch). All-access: filter opsional dari klien."""
    if request.session.get("branch_access", "single") == "all":
        return (branch or "").strip() or None
    return resolve_branch(request, branch)


def _params(
    request: Request,
    date_from: date,
    date_to: date,
    branch: str | None,
    work_unit_id: str | None,
    employee_id: str | None,
) -> dict[str, Any]:
    if date_to < date_from:
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Tanggal akhir tidak boleh sebelum tanggal awal"))
    params: dict[str, Any] = {
        **branch_scope(request),
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
    }
    resolved = _report_branch(request, branch)
    if resolved:
        params["branch_code"] = resolved
    if work_unit_id:
        params["work_unit_id"] = work_unit_id
    if employee_id:
        params["employee_id"] = employee_id
    return params


@router.get("/report/attendance-recap")
async def attendance_recap(
    request: Request,
    _: str = Depends(require_menu(_MENU, "view")),
    date_from: date = Query(...),
    date_to: date = Query(...),
    branch: str | None = Query(default=None, max_length=10),
    work_unit_id: str | None = Query(default=None, max_length=20),
    employee_id: str | None = Query(default=None, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    params = {**_params(request, date_from, date_to, branch, work_unit_id, employee_id),
              "page": page, "page_size": page_size}
    return relay(await get_report_api(_PATH, params=params))


@router.get("/report/attendance-recap/export.xlsx")
async def attendance_recap_export(
    request: Request,
    _: str = Depends(require_menu(_MENU, "view")),
    date_from: date = Query(...),
    date_to: date = Query(...),
    branch: str | None = Query(default=None, max_length=10),
    work_unit_id: str | None = Query(default=None, max_length=20),
    employee_id: str | None = Query(default=None, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
):
    return await stream_report_export(
        f"{_PATH}/export.xlsx",
        params=_params(request, date_from, date_to, branch, work_unit_id, employee_id),
        default_disposition=_XLSX_DISPOSITION,
    )


@router.get("/lookups/branches")
async def lookup_branches(request: Request, _: str = Depends(require_menu(_MENU, "view"))):
    """Pilihan cabang untuk filter laporan (BranchSelect). Single-branch hanya melihat cabang utamanya.

    Sumber: daftar cabang aktif api-python (`/api/appadmin/branches`, status aktif). Respons:
    `{data: [{branch_code, branch_name}]}`.
    """
    primary = (request.session.get("primary_branch") or "").strip()
    single = request.session.get("branch_access", "single") != "all"
    items: list[dict[str, str]] = []
    for page in range(1, _BRANCH_MAX_PAGES + 1):
        downstream = await get_api_python(
            "/api/appadmin/branches",
            params={"page": page, "limit": _BRANCH_PAGE_SIZE, "status_aktif": "T"},
        )
        if downstream.status_code != 200:
            return relay(downstream)
        content = downstream.json()
        data = content.get("data") if isinstance(content, dict) else None
        rows = data.get("rows") if isinstance(data, dict) else None
        pagination = data.get("pagination") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            break
        for row in rows:
            code = str(row.get("branch_code") or "").strip()
            if not code or (single and code != primary):
                continue
            items.append({"branch_code": code, "branch_name": str(row.get("branch_name") or "")})
        total_pages = (pagination or {}).get("total_pages") or 0
        if page >= total_pages or not rows:
            break
    return ok(items)
