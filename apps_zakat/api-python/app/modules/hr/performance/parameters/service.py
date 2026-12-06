"""Master Ukuran Kinerja (`personalia.performanceparameter`): pohon parameter 3 level, guard circular & referensial."""

from __future__ import annotations

from typing import Any

from app.modules.hr.common import like_pattern, pagination
from app.modules.hr.errors import conflict, invalid, not_found, norm_id
from app.modules.hr.performance.parameters.schema import ParameterCreate, ParameterStatus, ParameterUpdate
from app.shared.db import fetch_all, fetch_one, transaction

LOCK_PARAMETER = 8_007_010
MAX_DEPTH = 10  # pengaman loop saat menelusuri leluhur

_SELECT = (
    "SELECT p.parameterid AS parameter_id, p.parametername AS parameter_name, p.description AS description, "
    "p.parentid AS parent_id, pp.parametername AS parent_name, p.isactive AS is_active, p.level AS level, "
    "p.isdetaillevel AS is_detail_level "
    "FROM personalia.performanceparameter p LEFT JOIN personalia.performanceparameter pp ON pp.parameterid = p.parentid"
)


def _pid(value: str) -> str:
    v = norm_id(value, "ID parameter")
    if len(v) > 20:
        raise invalid("ID parameter maksimal 20 karakter.")
    return v


async def list_parameters(
    *, search: str | None, is_active: str | None, parent_id: str | None, is_detail_level: str | None,
    page: int, page_size: int,
) -> dict[str, Any]:
    where: list[str] = []
    params: list[Any] = []
    if search and search.strip():
        params.append(like_pattern(search))
        i = len(params)
        where.append(f"(p.parameterid ILIKE ${i} ESCAPE '\\' OR p.parametername ILIKE ${i} ESCAPE '\\')")
    for value, col, label in ((is_active, "p.isactive", "is_active"), (is_detail_level, "p.isdetaillevel", "is_detail_level")):
        if value:
            if value not in ("T", "F"):
                raise invalid(f"{label} harus 'T' atau 'F'.")
            params.append(value)
            where.append(f"{col} = ${len(params)}")
    if parent_id and parent_id.strip():
        params.append(parent_id.strip().upper())
        where.append(f"p.parentid = ${len(params)}")
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    total = (await fetch_one(
        f"SELECT COUNT(*) AS cnt FROM personalia.performanceparameter p{clause}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{_SELECT}{clause} ORDER BY p.parameterid LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size,
    )
    return {"rows": rows, "pagination": pagination(page, page_size, total)}


async def lookup_parameters() -> list[dict]:
    return await fetch_all(
        "SELECT p.parameterid AS parameter_id, p.parametername AS parameter_name, p.level AS level "
        "FROM personalia.performanceparameter p WHERE p.isactive = 'T' AND p.isdetaillevel = 'F' "
        "ORDER BY p.parameterid"
    )


async def get_parameter(parameter_id: str) -> dict:
    pid = _pid(parameter_id)
    row = await fetch_one(f"{_SELECT} WHERE p.parameterid = $1", pid)
    if not row:
        raise not_found("Parameter tidak ditemukan.")
    row["child_count"] = (await fetch_one(
        "SELECT COUNT(*) AS cnt FROM personalia.performanceparameter WHERE parentid = $1", pid))["cnt"]
    row["work_unit_count"] = (await fetch_one(
        "SELECT COUNT(*) AS cnt FROM personalia.performanceworkunitparameter WHERE parameterid = $1", pid))["cnt"]
    return row


async def _resolve_level(conn: Any, parameter_id: str | None, parent_id: str | None) -> int:
    """Level = level induk + 1 (root = 0). Tolak induk tak ada/nonaktif/detail dan siklus (A→B→A)."""
    if not parent_id:
        return 0
    cur: str | None = parent_id
    parent_level: int | None = None
    seen: set[str] = set()
    depth = 0
    while cur:
        if parameter_id and cur == parameter_id:
            raise invalid("Parameter induk tidak valid: membentuk siklus (circular).")
        if cur in seen or depth > MAX_DEPTH:
            raise invalid("Struktur parameter tidak valid (siklus/terlalu dalam).")
        seen.add(cur)
        row = await fetch_one(
            "SELECT parentid AS parent_id, level AS level, isactive AS is_active, isdetaillevel AS is_detail_level "
            "FROM personalia.performanceparameter WHERE parameterid = $1", cur, conn=conn)
        if not row:
            raise invalid("Parameter induk tidak ditemukan.")
        if depth == 0:
            if row["is_detail_level"] == "T":
                raise invalid("Parameter induk tidak boleh bertipe detail (indikator).")
            if row["is_active"] != "T":
                raise invalid("Parameter induk harus aktif.")
            parent_level = int(row["level"] or 0)
        cur = row["parent_id"]
        depth += 1
    return (parent_level or 0) + 1


async def _relevel_descendants(conn: Any, parameter_id: str, level: int) -> None:
    frontier = [(parameter_id, level)]
    visited = {parameter_id}
    while frontier:
        pid, lvl = frontier.pop()
        kids = await fetch_all(
            "SELECT parameterid AS parameter_id FROM personalia.performanceparameter WHERE parentid = $1",
            pid, conn=conn)
        for kid in kids:
            if kid["parameter_id"] in visited:
                continue
            visited.add(kid["parameter_id"])
            await conn.execute(
                "UPDATE personalia.performanceparameter SET level = $1 WHERE parameterid = $2",
                lvl + 1, kid["parameter_id"])
            frontier.append((kid["parameter_id"], lvl + 1))


def _norm_parent(parent_id: str | None) -> str | None:
    return _pid(parent_id) if parent_id and parent_id.strip() else None


async def create_parameter(body: ParameterCreate) -> dict:
    pid = _pid(body.parameter_id)
    parent = _norm_parent(body.parent_id)
    async with transaction() as conn:
        await conn.execute("SELECT pg_advisory_xact_lock($1)", LOCK_PARAMETER)
        if await fetch_one("SELECT 1 AS x FROM personalia.performanceparameter WHERE parameterid = $1", pid, conn=conn):
            raise conflict("DUPLICATE", "ID parameter sudah dipakai.")
        level = await _resolve_level(conn, pid, parent)
        await conn.execute(
            "INSERT INTO personalia.performanceparameter "
            "(parameterid, parametername, description, parentid, isactive, level, isdetaillevel) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7)",
            pid, body.parameter_name.strip(), (body.description or "").strip() or None, parent,
            body.is_active, level, body.is_detail_level,
        )
    return {"parameter_id": pid, "level": level}


async def update_parameter(parameter_id: str, body: ParameterUpdate) -> dict:
    pid = _pid(parameter_id)
    parent = _norm_parent(body.parent_id)
    async with transaction() as conn:
        await conn.execute("SELECT pg_advisory_xact_lock($1)", LOCK_PARAMETER)
        cur = await fetch_one(
            "SELECT parameterid FROM personalia.performanceparameter WHERE parameterid = $1 FOR UPDATE", pid, conn=conn)
        if not cur:
            raise not_found("Parameter tidak ditemukan.")
        level = await _resolve_level(conn, pid, parent)
        if body.is_detail_level == "T":
            if (await fetch_one(
                "SELECT COUNT(*) AS cnt FROM personalia.performanceparameter WHERE parentid = $1", pid, conn=conn))["cnt"]:
                raise conflict("IN_USE", "Parameter yang memiliki anak tidak boleh dijadikan detail.")
            if (await fetch_one(
                "SELECT COUNT(*) AS cnt FROM personalia.performanceworkunitparameter WHERE parameterid = $1",
                pid, conn=conn))["cnt"]:
                raise conflict("IN_USE", "Parameter yang punya bobot unit kerja tidak boleh dijadikan detail.")
        await conn.execute(
            "UPDATE personalia.performanceparameter SET parametername = $1, description = $2, parentid = $3, "
            "isactive = $4, level = $5, isdetaillevel = $6 WHERE parameterid = $7",
            body.parameter_name.strip(), (body.description or "").strip() or None, parent,
            body.is_active, level, body.is_detail_level, pid,
        )
        await _relevel_descendants(conn, pid, level)
    return {"parameter_id": pid, "level": level}


async def set_status(parameter_id: str, body: ParameterStatus) -> dict:
    pid = _pid(parameter_id)
    async with transaction() as conn:
        row = await fetch_one(
            "SELECT parameterid FROM personalia.performanceparameter WHERE parameterid = $1 FOR UPDATE", pid, conn=conn)
        if not row:
            raise not_found("Parameter tidak ditemukan.")
        await conn.execute(
            "UPDATE personalia.performanceparameter SET isactive = $1 WHERE parameterid = $2", body.is_active, pid)
    return {"parameter_id": pid, "is_active": body.is_active}


async def delete_parameter(parameter_id: str) -> dict:
    """Hapus dengan guard referensial: anak, bobot unit kerja, item penilaian → 409."""
    pid = _pid(parameter_id)
    async with transaction() as conn:
        row = await fetch_one(
            "SELECT parameterid FROM personalia.performanceparameter WHERE parameterid = $1 FOR UPDATE", pid, conn=conn)
        if not row:
            raise not_found("Parameter tidak ditemukan.")
        for sql, msg in (
            ("SELECT COUNT(*) AS cnt FROM personalia.performanceparameter WHERE parentid = $1",
             "Parameter masih memiliki parameter anak."),
            ("SELECT COUNT(*) AS cnt FROM personalia.performanceworkunitparameter WHERE parameterid = $1",
             "Parameter masih dipakai pada bobot bidang kerja."),
            ("SELECT COUNT(*) AS cnt FROM personalia.performanceitem WHERE parameterid = $1",
             "Parameter sudah dipakai pada penilaian kinerja."),
        ):
            if (await fetch_one(sql, pid, conn=conn))["cnt"]:
                raise conflict("IN_USE", msg)
        await conn.execute("DELETE FROM personalia.performanceparameter WHERE parameterid = $1", pid)
    return {"parameter_id": pid}
