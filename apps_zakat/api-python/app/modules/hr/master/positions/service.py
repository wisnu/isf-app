"""Master Level Jabatan (`personalia.position`) + file Job Desk (disk, K8)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core import uploads
from app.modules.hr.errors import conflict, invalid, not_found
from app.modules.hr.master.positions.schema import DeactivateBody, PositionCreate, PositionUpdate
from app.shared.config import settings
from app.shared.db import execute, fetch_all, fetch_one, transaction

LOCK_POSITION = 8_004_002

_SELECT = (
    "SELECT p.positionid AS position_id, p.description AS description, p.status AS status, "
    "to_char(p.nonactivedate, 'YYYY-MM-DD') AS nonactive_date, "
    "(p.jobdescription IS NOT NULL AND p.jobdescription <> '') AS has_jobdesk "
    "FROM personalia.position p"
)


def _norm(position_id: str) -> str:
    return position_id.strip().upper()


async def list_positions(*, search: str | None, status: str | None, page: int, page_size: int) -> dict[str, Any]:
    where: list[str] = []
    params: list[Any] = []
    if search and search.strip():
        params.append(f"%{search.strip()}%")
        where.append(f"(p.positionid ILIKE ${len(params)} OR p.description ILIKE ${len(params)})")
    if status:
        if status not in ("A", "N"):
            raise invalid("Status harus 'A' atau 'N'.")
        params.append(status)
        where.append(f"p.status = ${len(params)}")
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    total = (await fetch_one(f"SELECT COUNT(*) AS cnt FROM personalia.position p{clause}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{_SELECT}{clause} ORDER BY p.positionid LIMIT ${n + 1} OFFSET ${n + 2}",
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


async def lookup_positions() -> list[dict]:
    return await fetch_all(
        "SELECT positionid AS position_id, description FROM personalia.position "
        "WHERE status = 'A' ORDER BY positionid"
    )


async def get_position_detail(position_id: str) -> dict:
    pid = _norm(position_id)
    row = await fetch_one(f"{_SELECT} WHERE p.positionid = $1", pid)
    if not row:
        raise not_found("Jabatan tidak ditemukan.")
    row["work_units"] = await fetch_all(
        "SELECT w.workunitid AS work_unit_id, w.description AS description, w.status AS status, "
        "(wup.jobdeskfile IS NOT NULL AND wup.jobdeskfile <> '') AS has_jobdesk "
        "FROM personalia.workunitposition wup JOIN personalia.workunit w ON w.workunitid = wup.workunitid "
        "WHERE wup.positionid = $1 ORDER BY w.workunitid",
        pid,
    )
    return row


async def create_position(body: PositionCreate) -> dict:
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock($1)", LOCK_POSITION, conn=conn)
        dup = await fetch_one(
            "SELECT 1 AS x FROM personalia.position WHERE upper(positionid) = $1", body.position_id, conn=conn
        )
        if dup:
            raise conflict("DUPLICATE", f"Kode jabatan '{body.position_id}' sudah digunakan.")
        await execute(
            "INSERT INTO personalia.position (positionid, description, status) VALUES ($1, $2, 'A')",
            body.position_id,
            body.description,
            conn=conn,
        )
    return {"position_id": body.position_id}


async def update_position(position_id: str, body: PositionUpdate) -> dict:
    pid = _norm(position_id)
    async with transaction() as conn:
        if not await fetch_one("SELECT 1 AS x FROM personalia.position WHERE positionid = $1", pid, conn=conn):
            raise not_found("Jabatan tidak ditemukan.")
        await execute(
            "UPDATE personalia.position SET description = $1 WHERE positionid = $2", body.description, pid, conn=conn
        )
    return {"position_id": pid}


async def deactivate_position(position_id: str, body: DeactivateBody) -> dict:
    pid = _norm(position_id)
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock($1)", LOCK_POSITION, conn=conn)
        row = await fetch_one(
            "SELECT status FROM personalia.position WHERE positionid = $1 FOR UPDATE", pid, conn=conn
        )
        if not row:
            raise not_found("Jabatan tidak ditemukan.")
        if row["status"] == "N":
            raise conflict("ALREADY_INACTIVE", "Jabatan sudah nonaktif.")
        emps = await fetch_one(
            "SELECT COUNT(*) AS cnt FROM personalia.employee WHERE positionid = $1 AND isactive = 'T'",
            pid,
            conn=conn,
        )
        if emps["cnt"]:
            raise conflict("HAS_ACTIVE_EMPLOYEES", f"Jabatan masih dipegang {emps['cnt']} karyawan aktif.")
        await execute(
            "UPDATE personalia.position SET status = 'N', nonactivedate = CAST($1 AS timestamp) "
            "WHERE positionid = $2",
            body.nonactive_date,
            pid,
            conn=conn,
        )
    return {"position_id": pid, "status": "N"}


async def activate_position(position_id: str) -> dict:
    pid = _norm(position_id)
    async with transaction() as conn:
        row = await fetch_one(
            "SELECT status FROM personalia.position WHERE positionid = $1 FOR UPDATE", pid, conn=conn
        )
        if not row:
            raise not_found("Jabatan tidak ditemukan.")
        if row["status"] == "A":
            raise conflict("ALREADY_ACTIVE", "Jabatan sudah aktif.")
        await execute(
            "UPDATE personalia.position SET status = 'A', nonactivedate = NULL WHERE positionid = $1",
            pid,
            conn=conn,
        )
    return {"position_id": pid, "status": "A"}


# ── Job Desk (file) ───────────────────────────────────────────────────────────


async def set_jobdesk(position_id: str, data: bytes, ext: str) -> dict:
    pid = _norm(position_id)
    base = settings.jobdesk_repo_dir
    row = await fetch_one("SELECT jobdescription FROM personalia.position WHERE positionid = $1", pid)
    if not row:
        raise not_found("Jabatan tidak ditemukan.")
    new_name = uploads.save_file(base, data, ext)
    try:
        await execute("UPDATE personalia.position SET jobdescription = $1 WHERE positionid = $2", new_name, pid)
    except Exception:
        uploads.delete_stored(base, new_name)
        raise
    uploads.delete_stored(base, row["jobdescription"])
    return {"position_id": pid, "has_jobdesk": True}


async def get_jobdesk_path(position_id: str) -> tuple[Path, str]:
    pid = _norm(position_id)
    row = await fetch_one("SELECT jobdescription FROM personalia.position WHERE positionid = $1", pid)
    if not row:
        raise not_found("Jabatan tidak ditemukan.")
    stored = row["jobdescription"]
    return uploads.resolve_stored(settings.jobdesk_repo_dir, stored), stored
