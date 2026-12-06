"""Prestasi karyawan (`personalia.achievement`)."""

from __future__ import annotations

from typing import Any

from app.modules.hr import ids
from app.modules.hr.access import employee_level, visibility_clause
from app.modules.hr.achievement.schema import AchievementCreate, AchievementUpdate
from app.modules.hr.common import like_pattern, lock_employee, pagination, to_ts
from app.modules.hr.errors import not_found
from app.shared.db import fetch_all, fetch_one, transaction

_FROM = (
    "FROM personalia.achievement a "
    "JOIN personalia.employee e ON e.employeeid = a.employeeid "
    "JOIN personalia.individu i ON i.individuid = e.individuid"
)
_SELECT = (
    "SELECT a.achievementid AS achievement_id, a.employeeid AS employee_id, i.individuname AS full_name, "
    "a.achievementname AS achievement_name, to_char(a.achievementdate, 'YYYY-MM-DD') AS achievement_date, "
    "a.institution AS institution "
)


async def list_achievements(
    *, employee_id: str | None, search: str | None, page: int, page_size: int,
    scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict[str, Any]:
    params: list[Any] = []
    where = " WHERE TRUE"
    if scope_branch:
        params.append(scope_branch)
        where += f" AND i.branchcode = ${len(params)}"
    where += await visibility_clause(pii_tier, viewer_user_id, params, "e")
    if employee_id and employee_id.strip():
        params.append(employee_id.strip())
        where += f" AND a.employeeid = ${len(params)}"
    if search and search.strip():
        params.append(like_pattern(search))
        n = len(params)
        where += (
            f" AND (a.employeeid ILIKE ${n} ESCAPE '\\' OR i.individuname ILIKE ${n} ESCAPE '\\' "
            f"OR a.achievementname ILIKE ${n} ESCAPE '\\' OR a.institution ILIKE ${n} ESCAPE '\\')"
        )
    total = (await fetch_one(f"SELECT COUNT(*) AS cnt {_FROM}{where}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{_SELECT}{_FROM}{where} ORDER BY a.achievementdate DESC, a.achievementid DESC "
        f"LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size,
    )
    return {"rows": rows, "pagination": pagination(page, page_size, total)}


async def get_achievement(
    achievement_id: int, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> dict:
    row = await fetch_one(f"{_SELECT}{_FROM} WHERE a.achievementid = $1", achievement_id)
    if not row:
        raise not_found("Prestasi tidak ditemukan.")
    await employee_level(row["employee_id"], scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    return row


async def _owner(conn: Any, achievement_id: int, scope_branch: str | None) -> dict:
    row = await fetch_one(
        "SELECT employeeid AS employee_id FROM personalia.achievement WHERE achievementid = $1",
        achievement_id, conn=conn,
    )
    if not row:
        raise not_found("Prestasi tidak ditemukan.")
    await lock_employee(conn, row["employee_id"], scope_branch, require_active=False)
    return row


async def create_achievement(body: AchievementCreate, *, scope_branch: str | None) -> dict:
    async with transaction() as conn:
        emp = await lock_employee(conn, body.employee_id, scope_branch)
        new_id = await ids.next_id(conn, "achievement")
        await conn.execute(
            "INSERT INTO personalia.achievement "
            "(achievementid, employeeid, achievementname, achievementdate, institution) "
            "VALUES ($1, $2, $3, $4, $5)",
            new_id, emp["employee_id"], body.achievement_name.strip(),
            to_ts(body.achievement_date), body.institution.strip(),
        )
    return {"achievement_id": new_id}


async def update_achievement(achievement_id: int, body: AchievementUpdate, *, scope_branch: str | None) -> dict:
    async with transaction() as conn:
        await _owner(conn, achievement_id, scope_branch)
        await conn.execute(
            "UPDATE personalia.achievement SET achievementname = $1, achievementdate = $2, institution = $3 "
            "WHERE achievementid = $4",
            body.achievement_name.strip(), to_ts(body.achievement_date), body.institution.strip(), achievement_id,
        )
    return {"achievement_id": achievement_id}


async def delete_achievement(achievement_id: int, *, scope_branch: str | None) -> dict:
    async with transaction() as conn:
        await _owner(conn, achievement_id, scope_branch)
        await conn.execute("DELETE FROM personalia.achievement WHERE achievementid = $1", achievement_id)
    return {"achievement_id": achievement_id}
