"""Kode Absensi (`personalia.attendancesymbols`) — guard hapus bila dipakai di `personalia.attendance`."""

from __future__ import annotations

from typing import Any

from app.modules.hr.errors import conflict, invalid, not_found
from app.modules.hr.parameter.attendance_codes.schema import (
    ATTENDANCE_STATUSES,
    AttendanceCodeCreate,
    AttendanceCodeUpdate,
)
from app.shared.db import execute, fetch_all, fetch_one, transaction

LOCK_ATTENDANCE_CODE = 8_004_005

_SELECT = (
    "SELECT s.attendancesymbol AS symbol, s.symboldescription AS description, "
    "s.attendancestatus AS attendance_status FROM personalia.attendancesymbols s"
)


async def list_codes(
    *, search: str | None, attendance_status: str | None, page: int, page_size: int
) -> dict[str, Any]:
    where: list[str] = []
    params: list[Any] = []
    if search and search.strip():
        params.append(f"%{search.strip()}%")
        where.append(f"(s.attendancesymbol ILIKE ${len(params)} OR s.symboldescription ILIKE ${len(params)})")
    if attendance_status:
        if attendance_status not in ATTENDANCE_STATUSES:
            raise invalid("Status absensi tidak valid.")
        params.append(attendance_status)
        where.append(f"s.attendancestatus = ${len(params)}")
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    total = (await fetch_one(f"SELECT COUNT(*) AS cnt FROM personalia.attendancesymbols s{clause}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{_SELECT}{clause} ORDER BY s.attendancesymbol LIMIT ${n + 1} OFFSET ${n + 2}",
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


async def get_code(symbol: str) -> dict:
    sym = symbol.strip().upper()
    row = await fetch_one(f"{_SELECT} WHERE s.attendancesymbol = $1", sym)
    if not row:
        raise not_found("Kode absensi tidak ditemukan.")
    usage = await fetch_one(
        "SELECT COUNT(*) AS cnt FROM personalia.attendance WHERE attendancesymbol = $1", sym
    )
    row["usage_count"] = usage["cnt"]
    return row


async def create_code(body: AttendanceCodeCreate) -> dict:
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock($1)", LOCK_ATTENDANCE_CODE, conn=conn)
        dup = await fetch_one(
            "SELECT 1 AS x FROM personalia.attendancesymbols WHERE upper(attendancesymbol) = $1",
            body.symbol,
            conn=conn,
        )
        if dup:
            raise conflict("DUPLICATE", f"Kode absensi '{body.symbol}' sudah ada.")
        await execute(
            "INSERT INTO personalia.attendancesymbols (attendancesymbol, symboldescription, attendancestatus) "
            "VALUES ($1, $2, $3)",
            body.symbol,
            body.description,
            body.attendance_status,
            conn=conn,
        )
    return {"symbol": body.symbol}


async def update_code(symbol: str, body: AttendanceCodeUpdate) -> dict:
    sym = symbol.strip().upper()
    async with transaction() as conn:
        row = await fetch_one(
            "SELECT 1 AS x FROM personalia.attendancesymbols WHERE attendancesymbol = $1 FOR UPDATE",
            sym,
            conn=conn,
        )
        if not row:
            raise not_found("Kode absensi tidak ditemukan.")
        await execute(
            "UPDATE personalia.attendancesymbols SET symboldescription = $1, attendancestatus = $2 "
            "WHERE attendancesymbol = $3",
            body.description,
            body.attendance_status,
            sym,
            conn=conn,
        )
    return {"symbol": sym}


async def delete_code(symbol: str) -> dict:
    sym = symbol.strip().upper()
    async with transaction() as conn:
        await execute("SELECT pg_advisory_xact_lock($1)", LOCK_ATTENDANCE_CODE, conn=conn)
        row = await fetch_one(
            "SELECT 1 AS x FROM personalia.attendancesymbols WHERE attendancesymbol = $1 FOR UPDATE",
            sym,
            conn=conn,
        )
        if not row:
            raise not_found("Kode absensi tidak ditemukan.")
        used = await fetch_one(
            "SELECT EXISTS (SELECT 1 FROM personalia.attendance WHERE attendancesymbol = $1) AS used",
            sym,
            conn=conn,
        )
        if used["used"]:
            raise conflict("IN_USE", "Kode absensi sudah pernah dipakai pada data kehadiran; tidak dapat dihapus.")
        await execute("DELETE FROM personalia.attendancesymbols WHERE attendancesymbol = $1", sym, conn=conn)
    return {"symbol": sym}
