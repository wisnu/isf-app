"""Bobot parameter kinerja per bidang kerja (`personalia.performanceworkunitparameter`).

Aturan: bobot per grup saudara (induk sama) dalam satu bidang kerja total <= 100, dicek dalam
transaksi dengan advisory lock per work unit + `FOR UPDATE` baris grup.
"""

from __future__ import annotations

from typing import Any

from app.modules.hr.common import pagination
from app.modules.hr.errors import conflict, invalid, not_found, norm_id
from app.modules.hr.performance.unit_weights.schema import UnitWeightCreate, UnitWeightUpdate
from app.shared.db import fetch_all, fetch_one, transaction

LOCK_UNIT_WEIGHT = 8_007_020
MAX_TOTAL = 100

_FROM = (
    "FROM personalia.performanceworkunitparameter w "
    "JOIN personalia.performanceparameter p ON p.parameterid = w.parameterid "
    "LEFT JOIN personalia.performanceparameter pp ON pp.parameterid = p.parentid"
)


def _ids(work_unit_id: str, parameter_id: str) -> tuple[str, str]:
    wid = norm_id(work_unit_id, "ID bidang kerja")
    pid = norm_id(parameter_id, "ID parameter")
    if len(pid) > 20:
        raise invalid("ID parameter maksimal 20 karakter.")
    return wid, pid


async def weight_summary(work_unit_id: str, conn: Any = None) -> list[dict]:
    """Ringkasan bobot per induk (grup saudara): used_weight & remaining_weight."""
    rows = await fetch_all(
        "SELECT p.parentid AS parent_id, pp.parametername AS parent_name, "
        "COALESCE(SUM(w.weightpercentage), 0) AS used_weight "
        f"{_FROM} WHERE w.workunitid = $1 GROUP BY p.parentid, pp.parametername ORDER BY p.parentid NULLS FIRST",
        work_unit_id, conn=conn)
    return [{**r, "used_weight": int(r["used_weight"]), "remaining_weight": MAX_TOTAL - int(r["used_weight"])}
            for r in rows]


async def list_unit_weights(*, work_unit_id: str | None, page: int, page_size: int) -> dict[str, Any]:
    params: list[Any] = []
    where = ""
    wid = None
    if work_unit_id and work_unit_id.strip():
        wid = norm_id(work_unit_id, "ID bidang kerja")
        params.append(wid)
        where = " WHERE w.workunitid = $1"
    total = (await fetch_one(f"SELECT COUNT(*) AS cnt {_FROM}{where}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        "SELECT w.workunitid AS work_unit_id, w.parameterid AS parameter_id, p.parametername AS parameter_name, "
        "p.parentid AS parent_id, pp.parametername AS parent_name, p.level AS level, "
        f"w.weightpercentage AS weight_percentage {_FROM}{where} "
        f"ORDER BY w.workunitid, w.parameterid LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size)
    return {
        "rows": rows,
        "pagination": pagination(page, page_size, total),
        "weight_summary": await weight_summary(wid) if wid else [],
    }


async def _used_in_group(conn: Any, work_unit_id: str, parent_id: str | None, exclude_param: str | None) -> int:
    rows = await fetch_all(
        "SELECT w.parameterid AS parameter_id, w.weightpercentage AS weight "
        f"{_FROM} WHERE w.workunitid = $1 AND p.parentid IS NOT DISTINCT FROM $2 FOR UPDATE OF w",
        work_unit_id, parent_id, conn=conn)
    return sum(int(r["weight"] or 0) for r in rows if r["parameter_id"] != exclude_param)


def _check_total(used: int, new_weight: int) -> None:
    if used + new_weight > MAX_TOTAL:
        raise invalid(f"Total bobot melebihi {MAX_TOTAL}% (terpakai {used}%, sisa {MAX_TOTAL - used}%).")


async def create_unit_weight(body: UnitWeightCreate) -> dict:
    wid, pid = _ids(body.work_unit_id, body.parameter_id)
    async with transaction() as conn:
        await conn.execute("SELECT pg_advisory_xact_lock($1, hashtext($2))", LOCK_UNIT_WEIGHT, wid)
        unit = await fetch_one("SELECT status FROM personalia.workunit WHERE workunitid = $1", wid, conn=conn)
        if not unit:
            raise not_found("Bidang kerja tidak ditemukan.")
        if unit["status"] != "A":
            raise conflict("WORK_UNIT_INACTIVE", "Bidang kerja tidak aktif.")
        param = await fetch_one(
            "SELECT parentid AS parent_id, isactive AS is_active, isdetaillevel AS is_detail_level "
            "FROM personalia.performanceparameter WHERE parameterid = $1", pid, conn=conn)
        if not param:
            raise not_found("Parameter tidak ditemukan.")
        if param["is_active"] != "T" or param["is_detail_level"] != "F":
            raise invalid("Parameter harus aktif dan bukan tingkat detail (indikator).")
        if await fetch_one(
            "SELECT 1 AS x FROM personalia.performanceworkunitparameter WHERE workunitid = $1 AND parameterid = $2",
            wid, pid, conn=conn,
        ):
            raise conflict("DUPLICATE", "Parameter sudah ditetapkan pada bidang kerja ini.")
        _check_total(await _used_in_group(conn, wid, param["parent_id"], None), body.weight_percentage)
        await conn.execute(
            "INSERT INTO personalia.performanceworkunitparameter (workunitid, parameterid, weightpercentage) "
            "VALUES ($1, $2, $3)", wid, pid, body.weight_percentage)
    return {"work_unit_id": wid, "parameter_id": pid, "weight_percentage": body.weight_percentage}


async def update_unit_weight(work_unit_id: str, parameter_id: str, body: UnitWeightUpdate) -> dict:
    wid, pid = _ids(work_unit_id, parameter_id)
    async with transaction() as conn:
        await conn.execute("SELECT pg_advisory_xact_lock($1, hashtext($2))", LOCK_UNIT_WEIGHT, wid)
        row = await fetch_one(
            "SELECT p.parentid AS parent_id FROM personalia.performanceworkunitparameter w "
            "JOIN personalia.performanceparameter p ON p.parameterid = w.parameterid "
            "WHERE w.workunitid = $1 AND w.parameterid = $2 FOR UPDATE OF w", wid, pid, conn=conn)
        if not row:
            raise not_found("Bobot tidak ditemukan.")
        _check_total(await _used_in_group(conn, wid, row["parent_id"], pid), body.weight_percentage)
        await conn.execute(
            "UPDATE personalia.performanceworkunitparameter SET weightpercentage = $1 "
            "WHERE workunitid = $2 AND parameterid = $3", body.weight_percentage, wid, pid)
    return {"work_unit_id": wid, "parameter_id": pid, "weight_percentage": body.weight_percentage}


async def delete_unit_weight(work_unit_id: str, parameter_id: str) -> dict:
    wid, pid = _ids(work_unit_id, parameter_id)
    async with transaction() as conn:
        await conn.execute("SELECT pg_advisory_xact_lock($1, hashtext($2))", LOCK_UNIT_WEIGHT, wid)
        if not await fetch_one(
            "SELECT 1 AS x FROM personalia.performanceworkunitparameter WHERE workunitid = $1 AND parameterid = $2 "
            "FOR UPDATE", wid, pid, conn=conn,
        ):
            raise not_found("Bobot tidak ditemukan.")
        await conn.execute(
            "DELETE FROM personalia.performanceworkunitparameter WHERE workunitid = $1 AND parameterid = $2",
            wid, pid)
    return {"work_unit_id": wid, "parameter_id": pid}
