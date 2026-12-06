"""Master Bidang Kerja (`personalia.workunit`) — CRUD, hirarki, aktif/nonaktif (O4)."""

from __future__ import annotations

from typing import Any

from app.modules.hr.errors import HrError, conflict, invalid, not_found
from app.modules.hr.master.work_units.schema import DeactivateBody, WorkUnitCreate, WorkUnitUpdate
from app.shared.db import execute, fetch_all, fetch_one, transaction

LOCK_WORK_UNIT = 8_004_001

_SELECT = (
    "SELECT w.workunitid AS work_unit_id, w.description AS description, w.parentid AS parent_id, "
    "p.description AS parent_description, w.status AS status, "
    "to_char(w.nonactivedate, 'YYYY-MM-DD') AS nonactive_date "
    "FROM personalia.workunit w LEFT JOIN personalia.workunit p ON p.workunitid = w.parentid"
)


async def list_work_units(
    *, search: str | None, status: str | None, parent_id: str | None, page: int, page_size: int
) -> dict[str, Any]:
    where: list[str] = []
    params: list[Any] = []
    if search and search.strip():
        params.append(f"%{search.strip()}%")
        i = len(params)
        where.append(f"(w.workunitid ILIKE ${i} OR w.description ILIKE ${i} OR w.parentid ILIKE ${i})")
    if status:
        if status not in ("A", "N"):
            raise invalid("Status harus 'A' atau 'N'.")
        params.append(status)
        where.append(f"w.status = ${len(params)}")
    if parent_id:
        params.append(parent_id.strip().upper())
        where.append(f"w.parentid = ${len(params)}")
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    total = (
        await fetch_one(
            f"SELECT COUNT(*) AS cnt FROM personalia.workunit w{clause}", *params
        )
    )["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{_SELECT}{clause} ORDER BY w.workunitid LIMIT ${n + 1} OFFSET ${n + 2}",
        *params,
        page_size,
        (page - 1) * page_size,
    )
    return {
        "rows": rows,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size,
        },
    }


async def lookup_work_units() -> list[dict]:
    return await fetch_all(
        "SELECT workunitid AS work_unit_id, description FROM personalia.workunit "
        "WHERE status = 'A' ORDER BY workunitid"
    )


async def get_work_unit(work_unit_id: str, *, conn: Any = None) -> dict | None:
    return await fetch_one(f"{_SELECT} WHERE w.workunitid = $1", work_unit_id, conn=conn)


async def get_work_unit_detail(work_unit_id: str) -> dict:
    row = await get_work_unit(work_unit_id.strip().upper())
    if not row:
        raise not_found("Bidang kerja tidak ditemukan.")
    row["positions"] = await fetch_all(
        "SELECT p.positionid AS position_id, p.description AS description, p.status AS status, "
        "(wup.jobdeskfile IS NOT NULL AND wup.jobdeskfile <> '') AS has_jobdesk "
        "FROM personalia.workunitposition wup JOIN personalia.position p ON p.positionid = wup.positionid "
        "WHERE wup.workunitid = $1 ORDER BY p.positionid",
        row["work_unit_id"],
    )
    return row


async def _creates_cycle(conn: Any, work_unit_id: str, new_parent: str) -> bool:
    """True bila `new_parent` adalah `work_unit_id` sendiri atau salah satu turunannya."""
    seen: set[str] = set()
    cur: str | None = new_parent
    while cur:
        if cur == work_unit_id:
            return True
        if cur in seen:  # data lama sudah siklik — hentikan loop
            return True
        seen.add(cur)
        row = await fetch_one("SELECT parentid FROM personalia.workunit WHERE workunitid = $1", cur, conn=conn)
        cur = (row or {}).get("parentid")
        cur = cur.strip().upper() if cur else None
    return False


async def _check_parent(conn: Any, work_unit_id: str, parent_id: str | None) -> None:
    if not parent_id:
        return
    if parent_id == work_unit_id:
        raise invalid("Bidang kerja tidak boleh menjadi induk dirinya sendiri.")
    parent = await fetch_one(
        "SELECT status FROM personalia.workunit WHERE workunitid = $1", parent_id, conn=conn
    )
    if not parent:
        raise invalid("Bidang kerja induk tidak ditemukan.")
    if parent["status"] != "A":
        raise invalid("Bidang kerja induk harus berstatus aktif.")
    if await _creates_cycle(conn, work_unit_id, parent_id):
        raise invalid("Induk yang dipilih membentuk hirarki melingkar.")


async def create_work_unit(body: WorkUnitCreate) -> dict:
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock($1)", LOCK_WORK_UNIT, conn=conn)
        dup = await fetch_one(
            "SELECT 1 AS x FROM personalia.workunit WHERE upper(workunitid) = $1", body.work_unit_id, conn=conn
        )
        if dup:
            raise conflict("DUPLICATE", f"Kode bidang kerja '{body.work_unit_id}' sudah digunakan.")
        await _check_parent(conn, body.work_unit_id, body.parent_id)
        await execute(
            "INSERT INTO personalia.workunit (workunitid, description, parentid, status) "
            "VALUES ($1, $2, $3, 'A')",
            body.work_unit_id,
            body.description,
            body.parent_id,
            conn=conn,
        )
    return {"work_unit_id": body.work_unit_id}


async def update_work_unit(work_unit_id: str, body: WorkUnitUpdate) -> dict:
    wid = work_unit_id.strip().upper()
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock($1)", LOCK_WORK_UNIT, conn=conn)
        cur = await get_work_unit(wid, conn=conn)
        if not cur:
            raise not_found("Bidang kerja tidak ditemukan.")
        if body.parent_id != (cur["parent_id"] or None):
            await _check_parent(conn, wid, body.parent_id)
        await execute(
            "UPDATE personalia.workunit SET description = $1, parentid = $2 WHERE workunitid = $3",
            body.description,
            body.parent_id,
            wid,
            conn=conn,
        )
    return {"work_unit_id": wid}


async def deactivate_work_unit(work_unit_id: str, body: DeactivateBody) -> dict:
    wid = work_unit_id.strip().upper()
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock($1)", LOCK_WORK_UNIT, conn=conn)
        row = await fetch_one(
            "SELECT status FROM personalia.workunit WHERE workunitid = $1 FOR UPDATE", wid, conn=conn
        )
        if not row:
            raise not_found("Bidang kerja tidak ditemukan.")
        if row["status"] == "N":
            raise conflict("ALREADY_INACTIVE", "Bidang kerja sudah nonaktif.")
        children = await fetch_one(
            "SELECT COUNT(*) AS cnt FROM personalia.workunit WHERE parentid = $1 AND status = 'A'", wid, conn=conn
        )
        if children["cnt"]:
            raise conflict(
                "HAS_ACTIVE_CHILDREN",
                f"Bidang kerja masih memiliki {children['cnt']} bidang kerja turunan aktif.",
            )
        emps = await fetch_one(
            "SELECT COUNT(*) AS cnt FROM personalia.employee WHERE workunitid = $1 AND isactive = 'T'",
            wid,
            conn=conn,
        )
        if emps["cnt"]:
            raise conflict(
                "HAS_ACTIVE_EMPLOYEES", f"Bidang kerja masih memiliki {emps['cnt']} karyawan aktif."
            )
        await execute(
            "UPDATE personalia.workunit SET status = 'N', "
            "nonactivedate = CAST($1 AS timestamp) WHERE workunitid = $2",
            body.nonactive_date,
            wid,
            conn=conn,
        )
    return {"work_unit_id": wid, "status": "N"}


async def activate_work_unit(work_unit_id: str) -> dict:
    wid = work_unit_id.strip().upper()
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock($1)", LOCK_WORK_UNIT, conn=conn)
        row = await fetch_one(
            "SELECT status, parentid FROM personalia.workunit WHERE workunitid = $1 FOR UPDATE", wid, conn=conn
        )
        if not row:
            raise not_found("Bidang kerja tidak ditemukan.")
        if row["status"] == "A":
            raise conflict("ALREADY_ACTIVE", "Bidang kerja sudah aktif.")
        if row["parentid"]:
            parent = await fetch_one(
                "SELECT status FROM personalia.workunit WHERE workunitid = $1", row["parentid"], conn=conn
            )
            if not parent or parent["status"] != "A":
                raise conflict("PARENT_INACTIVE", "Bidang kerja induk tidak aktif; aktifkan induknya dahulu.")
        await execute(
            "UPDATE personalia.workunit SET status = 'A', nonactivedate = NULL WHERE workunitid = $1",
            wid,
            conn=conn,
        )
    return {"work_unit_id": wid, "status": "A"}


__all__ = [
    "HrError",
    "activate_work_unit",
    "create_work_unit",
    "deactivate_work_unit",
    "get_work_unit_detail",
    "list_work_units",
    "lookup_work_units",
    "update_work_unit",
]
