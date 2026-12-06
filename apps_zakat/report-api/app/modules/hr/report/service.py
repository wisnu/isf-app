"""Query laporan HR. Daftar karyawan dari `dwh.v_hr_employee_list`; kartu pelatihan dari `personalia.*`.

Visibilitas kartu pelatihan setara api-python `hr/access.py`:
  full → semua (dalam scope cabang) | supervisor → diri + bawahan langsung (employee.supervisorid) |
  self → diri sendiri. Mapping login→employee via personalia.logincorporate; tanpa mapping = fail-closed (None).
"""

from __future__ import annotations

from typing import Any

from app.shared.db import fetch_all, fetch_all_dwh, fetch_one, fetch_one_dwh, ping_dwh

CAP = 50_000

# Hanya kolom view non-rahasia (tanpa gaji / NIK / rekening).
_SELECT_COLS = """
    employee_id,
    full_name,
    gender,
    mobile_phone,
    rank,
    address_city,
    work_unit_id,
    work_unit_name,
    position_id,
    position_name,
    employment_status,
    is_active,
    CAST(entry_date AS VARCHAR) AS entry_date,
    branch_code
"""

_ORDER_BY = "ORDER BY work_unit_name ASC NULLS LAST, full_name ASC, employee_id ASC"


def _build_where(
    *,
    work_unit_id: str | None,
    employment_status: str | None,
    is_active: str | None,
    branch: str | None,
) -> tuple[str, list[Any]]:
    conds: list[str] = []
    params: list[Any] = []
    if work_unit_id and work_unit_id.strip():
        params.append(work_unit_id.strip())
        conds.append(f"work_unit_id = ${len(params)}")
    if employment_status and employment_status.strip():
        v = employment_status.strip().upper()
        if v not in ("T", "K", "M", "S"):
            raise ValueError("Status kepegawaian tidak valid")
        params.append(v)
        conds.append(f"employment_status = ${len(params)}")
    if is_active and is_active.strip():
        v = is_active.strip().upper()
        if v not in ("T", "F"):
            raise ValueError("Status aktif tidak valid")
        params.append(v)
        conds.append(f"is_active = ${len(params)}")
    if branch and branch.strip():
        params.append(branch.strip().upper())
        conds.append(f"branch_code = ${len(params)}")
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    return where, params


async def list_employee_report(
    *,
    work_unit_id: str | None = None,
    employment_status: str | None = None,
    is_active: str | None = None,
    branch: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> dict | None:
    if not await ping_dwh():
        return None
    where, params = _build_where(
        work_unit_id=work_unit_id, employment_status=employment_status, is_active=is_active, branch=branch
    )
    agg = await fetch_one_dwh(f"SELECT COUNT(*) AS total FROM dwh.v_hr_employee_list {where}", *params)
    total = int(agg["total"]) if agg else 0
    offset = (page - 1) * page_size
    rows = await fetch_all_dwh(
        f"SELECT {_SELECT_COLS} FROM dwh.v_hr_employee_list {where} {_ORDER_BY} "
        f"LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}",
        *params, page_size, offset,
    )
    return {
        "rows": rows,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": -(-total // page_size) if total else 0,
        },
    }


async def export_employee_rows(
    *,
    work_unit_id: str | None = None,
    employment_status: str | None = None,
    is_active: str | None = None,
    branch: str | None = None,
) -> list[dict] | None:
    if not await ping_dwh():
        return None
    where, params = _build_where(
        work_unit_id=work_unit_id, employment_status=employment_status, is_active=is_active, branch=branch
    )
    return await fetch_all_dwh(
        f"SELECT {_SELECT_COLS} FROM dwh.v_hr_employee_list {where} {_ORDER_BY} LIMIT {CAP}",
        *params,
    )


async def _resolve_viewer_employee(viewer_user_id: str | None) -> str | None:
    login = (viewer_user_id or "").strip().upper()
    if not login:
        return None
    row = await fetch_one(
        "SELECT lc.employeeid AS employee_id FROM personalia.logincorporate lc "
        "WHERE upper(lc.login) = $1 LIMIT 1",
        login,
    )
    return row["employee_id"] if row else None


async def get_training_card(
    employee_id: str,
    *,
    scope_branch: str | None,
    pii_tier: str,
    viewer_user_id: str | None,
) -> dict | None:
    """Identitas minimal + riwayat pelatihan. None bila tidak ada / lintas cabang / di luar visibilitas (404)."""
    sql = (
        "SELECT e.employeeid AS employee_id, e.supervisorid AS supervisor_id, "
        "i.individuname AS full_name, wu.description AS work_unit_name, p.description AS position_name "
        "FROM personalia.employee e "
        "JOIN personalia.individu i ON i.individuid = e.individuid "
        "LEFT JOIN personalia.workunit wu ON wu.workunitid = e.workunitid "
        "LEFT JOIN personalia.position p ON p.positionid = e.positionid "
        "WHERE e.employeeid = $1"
    )
    params: list[Any] = [employee_id]
    if scope_branch:
        params.append(scope_branch)
        sql += f" AND i.branchcode = ${len(params)}"
    emp = await fetch_one(sql, *params)
    if not emp:
        return None
    if pii_tier != "full":
        viewer_emp = await _resolve_viewer_employee(viewer_user_id)
        if viewer_emp is None:
            return None
        allowed = employee_id == viewer_emp or (
            pii_tier == "supervisor" and emp["supervisor_id"] == viewer_emp
        )
        if not allowed:
            return None

    trainings = await fetch_all(
        "SELECT CAST(et.trainingdate AS VARCHAR) AS start_date, "
        "CAST(et.trainingdateend AS VARCHAR) AS end_date, "
        "et.traininglocation AS location, t.materi AS topic, t.institution AS institution, "
        "et.certificate AS certificate, et.trainingvalue AS cost_amount "
        "FROM personalia.employeetraining et "
        "LEFT JOIN personalia.training t ON t.trainingid = et.trainingid AND t.trainingtype = 'E' "
        "WHERE et.employeeid = $1 "
        "ORDER BY et.trainingdate ASC NULLS LAST, et.trainingid ASC",
        employee_id,
    )
    return {
        "employee": {
            "employee_id": emp["employee_id"],
            "full_name": emp["full_name"],
            "work_unit_name": emp["work_unit_name"],
            "position_name": emp["position_name"],
        },
        "trainings": trainings,
    }
