"""Jabatan per Bidang Kerja (`personalia.workunitposition`) + Job Desk khusus (O7: assignment manual)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core import uploads
from app.modules.hr.errors import conflict, invalid, not_found
from app.modules.hr.master.work_unit_positions.schema import AssignBody
from app.shared.config import settings
from app.shared.db import execute, fetch_all, fetch_one, transaction

LOCK_WUP = 8_004_003

_SELECT = (
    "SELECT wup.workunitid AS work_unit_id, w.description AS work_unit_name, "
    "wup.positionid AS position_id, p.description AS position_name, "
    "(wup.jobdeskfile IS NOT NULL AND wup.jobdeskfile <> '') AS has_jobdesk "
    "FROM personalia.workunitposition wup "
    "JOIN personalia.workunit w ON w.workunitid = wup.workunitid "
    "JOIN personalia.position p ON p.positionid = wup.positionid"
)


async def list_assignments(
    *, search: str | None, work_unit_id: str | None, position_id: str | None, page: int, page_size: int
) -> dict[str, Any]:
    where: list[str] = []
    params: list[Any] = []
    if search and search.strip():
        params.append(f"%{search.strip()}%")
        i = len(params)
        where.append(
            f"(w.workunitid ILIKE ${i} OR w.description ILIKE ${i} OR p.positionid ILIKE ${i} OR p.description ILIKE ${i})"
        )
    if work_unit_id:
        params.append(work_unit_id.strip().upper())
        where.append(f"wup.workunitid = ${len(params)}")
    if position_id:
        params.append(position_id.strip().upper())
        where.append(f"wup.positionid = ${len(params)}")
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    count_sql = (
        "SELECT COUNT(*) AS cnt FROM personalia.workunitposition wup "
        "JOIN personalia.workunit w ON w.workunitid = wup.workunitid "
        f"JOIN personalia.position p ON p.positionid = wup.positionid{clause}"
    )
    total = (await fetch_one(count_sql, *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{_SELECT}{clause} ORDER BY wup.workunitid, wup.positionid LIMIT ${n + 1} OFFSET ${n + 2}",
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


async def get_assignment(work_unit_id: str, position_id: str) -> dict:
    wid, pid = work_unit_id.strip().upper(), position_id.strip().upper()
    row = await fetch_one(f"{_SELECT} WHERE wup.workunitid = $1 AND wup.positionid = $2", wid, pid)
    if not row:
        raise not_found("Jabatan bidang kerja tidak ditemukan.")
    return row


async def create_assignment(body: AssignBody) -> dict:
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock($1)", LOCK_WUP, conn=conn)
        wu = await fetch_one(
            "SELECT status FROM personalia.workunit WHERE workunitid = $1", body.work_unit_id, conn=conn
        )
        pos = await fetch_one(
            "SELECT status FROM personalia.position WHERE positionid = $1", body.position_id, conn=conn
        )
        if not wu or not pos:
            raise invalid("Bidang kerja atau jabatan tidak ditemukan.")
        if wu["status"] != "A" or pos["status"] != "A":
            raise invalid("Bidang kerja dan jabatan harus berstatus aktif.")
        dup = await fetch_one(
            "SELECT 1 AS x FROM personalia.workunitposition WHERE workunitid = $1 AND positionid = $2",
            body.work_unit_id,
            body.position_id,
            conn=conn,
        )
        if dup:
            raise conflict("DUPLICATE", "Pasangan bidang kerja dan jabatan sudah terdaftar.")
        await execute(
            "INSERT INTO personalia.workunitposition (workunitid, positionid) VALUES ($1, $2)",
            body.work_unit_id,
            body.position_id,
            conn=conn,
        )
    return {"work_unit_id": body.work_unit_id, "position_id": body.position_id}


async def delete_assignment(work_unit_id: str, position_id: str) -> dict:
    wid, pid = work_unit_id.strip().upper(), position_id.strip().upper()
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock($1)", LOCK_WUP, conn=conn)
        row = await fetch_one(
            "SELECT jobdeskfile FROM personalia.workunitposition WHERE workunitid = $1 AND positionid = $2 FOR UPDATE",
            wid,
            pid,
            conn=conn,
        )
        if not row:
            raise not_found("Jabatan bidang kerja tidak ditemukan.")
        used_emp = await fetch_one(
            "SELECT COUNT(*) AS cnt FROM personalia.employee WHERE workunitid = $1 AND positionid = $2",
            wid,
            pid,
            conn=conn,
        )
        used_career = await fetch_one(
            "SELECT COUNT(*) AS cnt FROM personalia.careerhistory WHERE workunitid = $1 AND positionid = $2",
            wid,
            pid,
            conn=conn,
        )
        if used_emp["cnt"] or used_career["cnt"]:
            raise conflict(
                "IN_USE", "Pasangan bidang kerja dan jabatan sudah dipakai data karyawan/riwayat karier."
            )
        await execute(
            "DELETE FROM personalia.workunitposition WHERE workunitid = $1 AND positionid = $2",
            wid,
            pid,
            conn=conn,
        )
    uploads.delete_stored(settings.jobdesk_repo_dir, row["jobdeskfile"])
    return {"work_unit_id": wid, "position_id": pid}


async def set_jobdesk(work_unit_id: str, position_id: str, data: bytes, ext: str) -> dict:
    wid, pid = work_unit_id.strip().upper(), position_id.strip().upper()
    base = settings.jobdesk_repo_dir
    row = await fetch_one(
        "SELECT jobdeskfile FROM personalia.workunitposition WHERE workunitid = $1 AND positionid = $2", wid, pid
    )
    if not row:
        raise not_found("Jabatan bidang kerja tidak ditemukan.")
    new_name = uploads.save_file(base, data, ext)
    try:
        await execute(
            "UPDATE personalia.workunitposition SET jobdeskfile = $1 WHERE workunitid = $2 AND positionid = $3",
            new_name,
            wid,
            pid,
        )
    except Exception:
        uploads.delete_stored(base, new_name)
        raise
    uploads.delete_stored(base, row["jobdeskfile"])
    return {"work_unit_id": wid, "position_id": pid, "has_jobdesk": True}


async def get_jobdesk_path(work_unit_id: str, position_id: str) -> tuple[Path, str]:
    wid, pid = work_unit_id.strip().upper(), position_id.strip().upper()
    row = await fetch_one(
        "SELECT jobdeskfile FROM personalia.workunitposition WHERE workunitid = $1 AND positionid = $2", wid, pid
    )
    if not row:
        raise not_found("Jabatan bidang kerja tidak ditemukan.")
    stored = row["jobdeskfile"]
    return uploads.resolve_stored(settings.jobdesk_repo_dir, stored), stored
