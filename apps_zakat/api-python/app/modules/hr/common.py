"""Helper bersama sub-domain karier/pelatihan/prestasi (tanggal, escape LIKE, lock karyawan, paginasi)."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any

from app.modules.hr.errors import conflict, not_found
from app.shared.db import fetch_one


def to_ts(d: date) -> datetime:
    return datetime.combine(d, time.min)


def like_pattern(term: str) -> str:
    esc = term.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{esc}%"


def pagination(page: int, page_size: int, total: int) -> dict[str, int]:
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": (total + page_size - 1) // page_size if total else 0,
    }


async def lock_employee(conn: Any, employee_id: str, scope_branch: str | None, *, require_active: bool = True) -> dict:
    """Kunci baris karyawan (FOR UPDATE) dalam scope cabang; di luar scope/tidak ada = 404."""
    sql = (
        "SELECT e.employeeid AS employee_id, e.individuid AS individu_id, e.isactive AS is_active, e.employeestatus AS employment_status, "
        "e.careerhistoryid AS career_history_id, e.workunitid AS work_unit_id, e.positionid AS position_id, "
        "e.rankhistoryid AS rank_history_id, e.rank AS rank "
        "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
        "WHERE e.employeeid = $1"
    )
    params: list[Any] = [(employee_id or "").strip()]
    if scope_branch:
        params.append(scope_branch)
        sql += f" AND i.branchcode = ${len(params)}"
    sql += " FOR UPDATE OF e"
    row = await fetch_one(sql, *params, conn=conn)
    if not row:
        raise not_found("Karyawan tidak ditemukan.")
    if require_active and row["is_active"] != "T":
        raise conflict("EMPLOYEE_INACTIVE", "Karyawan tidak aktif.")
    return row
