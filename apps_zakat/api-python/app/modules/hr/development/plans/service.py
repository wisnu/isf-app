"""Program Pengembangan Karyawan / PPK (`personalia.employeedevelopmentprogram`) — dokumen per karyawan/tahun."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from app.core import uploads
from app.modules.hr import ids
from app.modules.hr.access import employee_level, visibility_clause
from app.modules.hr.common import like_pattern, pagination
from app.modules.hr.errors import not_found
from app.modules.hr.performance import _common as common
from app.shared.db import fetch_all, fetch_one, transaction

_FROM = (
    "FROM personalia.employeedevelopmentprogram d "
    "JOIN personalia.employee e ON e.employeeid = d.employeeid "
    "JOIN personalia.individu i ON i.individuid = e.individuid"
)
_SELECT = (
    "SELECT d.edpid AS edp_id, d.employeeid AS employee_id, i.individuname AS full_name, "
    "d.periodyear AS period_year, d.evaluatoremployee AS evaluator_employee_id, "
    "to_char(d.edpdate, 'YYYY-MM-DD') AS edp_date, "
    "(COALESCE(d.edpfile, '') <> '') AS has_edp_file, (COALESCE(d.edplegalfile, '') <> '') AS has_edp_legal_file "
)


def _ts(d: date) -> datetime:
    return datetime.combine(d, time.min)


async def list_plans(
    *, period_year: str | None, employee_id: str | None, search: str | None, page: int, page_size: int,
    scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict[str, Any]:
    params: list[Any] = []
    where = " WHERE TRUE"
    if scope_branch:
        params.append(scope_branch)
        where += f" AND i.branchcode = ${len(params)}"
    where += await visibility_clause(pii_tier, viewer_user_id, params, "e")
    if period_year and period_year.strip():
        params.append(common.norm_year(period_year))
        where += f" AND d.periodyear = ${len(params)}"
    if employee_id and employee_id.strip():
        params.append(employee_id.strip())
        where += f" AND d.employeeid = ${len(params)}"
    if search and search.strip():
        params.append(like_pattern(search))
        n = len(params)
        where += f" AND (d.employeeid ILIKE ${n} ESCAPE '\\' OR i.individuname ILIKE ${n} ESCAPE '\\')"
    total = (await fetch_one(f"SELECT COUNT(*) AS cnt {_FROM}{where}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{_SELECT}{_FROM}{where} ORDER BY d.periodyear DESC, d.employeeid, d.edpid DESC "
        f"LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size)
    return {"rows": rows, "pagination": pagination(page, page_size, total)}


async def build_template(
    employee_id: str, period_year: str, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> bytes:
    year = common.norm_year(period_year)
    eid = (employee_id or "").strip()
    await employee_level(eid, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    snap = await common.employee_snapshot(None, eid)
    info = [
        ("Nama", snap["full_name"]), ("NIP", snap["employee_id"]), ("Periode", year),
        ("Bidang Kerja", snap["work_unit_name"] or snap["work_unit_id"]),
        ("Jabatan", snap["position_name"] or snap["position_id"]),
    ]
    cols = ["No", "Kompetensi yang Dikembangkan", "Program / Kegiatan", "Waktu Pelaksanaan", "Keterangan"]
    return await asyncio.to_thread(common.build_template_xlsx, f"Program Pengembangan Karyawan {year}", info, cols)


async def set_file(
    employee_id: str, period_year: str, slot: str, data: bytes, ext: str, document_date: date, *,
    actor: str, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict:
    common.require_legal_writer(slot, pii_tier)  # sebelum file disimpan ke disk
    year = common.norm_year(period_year)
    column, _date_col, _kind = common.slot_spec(common.EDP_SLOTS, slot)
    eid = (employee_id or "").strip()
    base = common.perf_dir()
    new_name = uploads.save_file(base, data, ext)
    old_name: str | None = None
    try:
        async with transaction() as conn:
            await employee_level(
                eid, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id,
                conn=conn, for_update=True)
            snap = await common.employee_snapshot(conn, eid)
            cur = await fetch_one(
                f"SELECT edpid AS edp_id, {column} AS stored FROM personalia.employeedevelopmentprogram "  # noqa: S608
                "WHERE employeeid = $1 AND periodyear = $2 ORDER BY edpid DESC LIMIT 1 FOR UPDATE",
                eid, year, conn=conn)
            if cur is None:
                edp_id = await ids.next_id(conn, "employeedevelopmentprogram")
                await conn.execute(
                    "INSERT INTO personalia.employeedevelopmentprogram "
                    f"(edpid, employeeid, periodyear, evaluatoremployee, inputdate, edpdate, {column}) "  # noqa: S608
                    "VALUES ($1, $2, $3, $4, $5, $6, $7)",
                    edp_id, eid, year, snap["supervisor_id"], datetime.now(), _ts(document_date), new_name)
            else:
                edp_id = cur["edp_id"]
                old_name = cur["stored"]
                await conn.execute(
                    f"UPDATE personalia.employeedevelopmentprogram SET {column} = $1, edpdate = $2 "  # noqa: S608
                    "WHERE edpid = $3", new_name, _ts(document_date), edp_id)
            await conn.execute("UPDATE personalia.employee SET edpid = $1 WHERE employeeid = $2", edp_id, eid)
    except BaseException:
        uploads.delete_stored(base, new_name)
        raise
    if old_name:
        uploads.delete_stored(base, old_name)
    return {"edp_id": edp_id, "employee_id": eid, "period_year": year, "slot": slot}


async def get_file_path(
    edp_id: int, slot: str, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> tuple[Path, str, dict]:
    column, _d, _k = common.slot_spec(common.EDP_SLOTS, slot)
    row = await fetch_one(
        f"SELECT d.employeeid AS employee_id, d.periodyear AS period_year, d.{column} AS stored "  # noqa: S608
        "FROM personalia.employeedevelopmentprogram d WHERE d.edpid = $1", edp_id)
    if not row:
        raise not_found("Program pengembangan tidak ditemukan.")
    await employee_level(row["employee_id"], scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    stored = row["stored"]
    return uploads.resolve_stored(common.perf_dir(), stored), stored, row
