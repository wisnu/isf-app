"""Lookup HR untuk form karyawan: unit kerja, kombinasi unit-jabatan, calon atasan (field minimal)."""

from __future__ import annotations

from typing import Any

from app.modules.hr import access
from app.shared.db import fetch_all
from app.shared.scope import add_branch_filter

_LIMIT = 500
SUPERVISOR_LIMIT = 50


def _like(s: str) -> str:
    return "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


async def list_work_units(*, search: str | None, include_inactive: bool) -> list[dict]:
    params: list[Any] = []
    sql = "SELECT w.workunitid AS work_unit_id, w.description AS work_unit_name, w.status AS status " \
          "FROM personalia.workunit w WHERE TRUE"
    if not include_inactive:
        sql += " AND w.status = 'A'"
    if search and search.strip():
        params.append(_like(search.strip()))
        sql += f" AND (w.workunitid ILIKE ${len(params)} ESCAPE '\\' OR w.description ILIKE ${len(params)} ESCAPE '\\')"
    params.append(_LIMIT)
    return await fetch_all(f"{sql} ORDER BY w.workunitid LIMIT ${len(params)}", *params)


async def list_work_unit_positions(*, work_unit_id: str | None, include_inactive: bool) -> list[dict]:
    params: list[Any] = []
    sql = (
        "SELECT wup.workunitid AS work_unit_id, w.description AS work_unit_name, "
        "wup.positionid AS position_id, p.description AS position_name "
        "FROM personalia.workunitposition wup "
        "JOIN personalia.workunit w ON w.workunitid = wup.workunitid "
        "JOIN personalia.position p ON p.positionid = wup.positionid WHERE TRUE"
    )
    if not include_inactive:
        sql += " AND w.status = 'A' AND p.status = 'A'"
    if work_unit_id and work_unit_id.strip():
        params.append(work_unit_id.strip().upper())
        sql += f" AND wup.workunitid = ${len(params)}"
    params.append(_LIMIT)
    return await fetch_all(f"{sql} ORDER BY wup.workunitid, wup.positionid LIMIT ${len(params)}", *params)


async def list_supervisors(
    *, search: str | None, exclude_employee_id: str | None, scope_branch: str | None,
    pii_tier: str, viewer_user_id: str | None,
) -> list[dict]:
    """Karyawan aktif ter-scope cabang; tier non-full hanya melihat diri/bawahannya (visibility_clause)."""
    params: list[Any] = []
    sql = (
        "SELECT e.employeeid AS employee_id, i.individuname AS full_name, "
        "w.description AS work_unit_name, p.description AS position_name "
        "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
        "LEFT JOIN personalia.workunit w ON w.workunitid = e.workunitid "
        "LEFT JOIN personalia.position p ON p.positionid = e.positionid WHERE e.isactive = 'T'"
    )
    if search and search.strip():
        params.append(_like(search.strip()))
        sql += f" AND (e.employeeid ILIKE ${len(params)} ESCAPE '\\' OR i.individuname ILIKE ${len(params)} ESCAPE '\\')"
    if exclude_employee_id and exclude_employee_id.strip():
        params.append(exclude_employee_id.strip().upper())
        sql += f" AND upper(e.employeeid) <> ${len(params)}"
    sql, params = add_branch_filter(sql, params, "i.branchcode", scope_branch)
    sql += await access.visibility_clause(pii_tier, viewer_user_id, params, "e")
    params.append(SUPERVISOR_LIMIT)
    return await fetch_all(f"{sql} ORDER BY i.individuname, e.employeeid LIMIT ${len(params)}", *params)
