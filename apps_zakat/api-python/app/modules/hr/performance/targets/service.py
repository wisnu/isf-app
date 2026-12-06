"""Sasaran & Pencapaian Kerja (`personalia.targetachievement`) — dokumen per karyawan/tahun.

Tanpa `last_salary` (O8). Visibilitas: tier akses (`hr/access.py`) + scope cabang (`individu.branchcode`).
File disimpan di `<hr-files>/performance/` dengan nama uuid; kolom DB hanya berisi nama tersimpan.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from app.core import uploads
from app.modules.hr import ids
from app.modules.hr.access import employee_level, visibility_clause
from app.modules.hr.common import like_pattern, pagination
from app.modules.hr.errors import conflict, not_found
from app.modules.hr.performance import _common as common
from app.shared.db import fetch_all, fetch_one, transaction

_FROM = (
    "FROM personalia.targetachievement t "
    "JOIN personalia.employee e ON e.employeeid = t.employeeid "
    "JOIN personalia.individu i ON i.individuid = e.individuid"
)
# Kolom eksplisit; TIDAK memuat lastsalary.
_SELECT = (
    "SELECT t.targetachievementid AS target_id, t.employeeid AS employee_id, i.individuname AS full_name, "
    "t.periodyear AS period_year, t.workunit AS work_unit_id, t.positionid AS position_id, t.rank AS rank, "
    "t.evaluatoremployee AS evaluator_employee_id, "
    "to_char(t.targetdate, 'YYYY-MM-DD') AS target_date, to_char(t.achievementdate, 'YYYY-MM-DD') AS achievement_date, "
    "(COALESCE(t.targetfile, '') <> '') AS has_target_file, "
    "(COALESCE(t.targetlegalfile, '') <> '') AS has_target_legal_file, "
    "(COALESCE(t.achievementfile, '') <> '') AS has_achievement_file, "
    "(COALESCE(t.achievementlegalfile, '') <> '') AS has_achievement_legal_file "
)


def _ts(d: date) -> datetime:
    return datetime.combine(d, time.min)


async def list_targets(
    *, period_year: str | None, employee_id: str | None, work_unit_id: str | None, search: str | None,
    page: int, page_size: int, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict[str, Any]:
    params: list[Any] = []
    where = " WHERE TRUE"
    if scope_branch:
        params.append(scope_branch)
        where += f" AND i.branchcode = ${len(params)}"
    where += await visibility_clause(pii_tier, viewer_user_id, params, "e")
    if period_year and period_year.strip():
        params.append(common.norm_year(period_year))
        where += f" AND t.periodyear = ${len(params)}"
    if employee_id and employee_id.strip():
        params.append(employee_id.strip())
        where += f" AND t.employeeid = ${len(params)}"
    if work_unit_id and work_unit_id.strip():
        params.append(work_unit_id.strip().upper())
        where += f" AND upper(t.workunit) = ${len(params)}"
    if search and search.strip():
        params.append(like_pattern(search))
        n = len(params)
        where += f" AND (t.employeeid ILIKE ${n} ESCAPE '\\' OR i.individuname ILIKE ${n} ESCAPE '\\')"
    total = (await fetch_one(f"SELECT COUNT(*) AS cnt {_FROM}{where}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{_SELECT}{_FROM}{where} ORDER BY t.periodyear DESC, t.employeeid, t.targetachievementid DESC "
        f"LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size)
    return {"rows": rows, "pagination": pagination(page, page_size, total)}


async def get_target(target_id: int, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None) -> dict:
    row = await fetch_one(f"{_SELECT}{_FROM} WHERE t.targetachievementid = $1", target_id)
    if not row:
        raise not_found("Sasaran kerja tidak ditemukan.")
    await employee_level(row["employee_id"], scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    return row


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
    cols = ["No", "Sasaran Kerja", "Indikator", "Bobot (%)", "Target", "Pencapaian"]
    return await asyncio.to_thread(common.build_template_xlsx, f"Sasaran Kerja {year}", info, cols)


async def set_file(
    employee_id: str, period_year: str, slot: str, data: bytes, ext: str, document_date: date, *,
    actor: str, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict:
    """Upsert record (employee, tahun) + simpan file slot; file lama dihapus setelah commit."""
    common.require_legal_writer(slot, pii_tier)  # sebelum file disimpan ke disk
    year = common.norm_year(period_year)
    column, date_col, _kind = common.slot_spec(common.TARGET_SLOTS, slot)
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
                f"SELECT targetachievementid AS target_id, {column} AS stored FROM personalia.targetachievement "  # noqa: S608
                "WHERE employeeid = $1 AND periodyear = $2 ORDER BY targetachievementid DESC LIMIT 1 FOR UPDATE",
                eid, year, conn=conn)
            if cur is None and slot.startswith("achievement"):
                raise conflict("TARGET_REQUIRED", "Sasaran kerja tahun ini belum diunggah.")
            if cur is None:
                target_id = await ids.next_id(conn, "targetachievement")
                await conn.execute(
                    "INSERT INTO personalia.targetachievement "
                    "(targetachievementid, employeeid, periodyear, evaluatoremployee, inputdate, inputuser, "
                    f"workunit, positionid, rank, {column}, {date_col}) "  # noqa: S608
                    "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)",
                    target_id, eid, year, snap["supervisor_id"], datetime.now(), actor[:20],
                    snap["work_unit_id"], snap["position_id"], snap["rank"], new_name, _ts(document_date))
            else:
                target_id = cur["target_id"]
                old_name = cur["stored"]
                await conn.execute(
                    f"UPDATE personalia.targetachievement SET {column} = $1, {date_col} = $2 "  # noqa: S608
                    "WHERE targetachievementid = $3", new_name, _ts(document_date), target_id)
            await conn.execute(
                "UPDATE personalia.employee SET targetachievementid = $1 WHERE employeeid = $2", target_id, eid)
    except BaseException:
        uploads.delete_stored(base, new_name)
        raise
    if old_name:
        uploads.delete_stored(base, old_name)
    return {"target_id": target_id, "employee_id": eid, "period_year": year, "slot": slot}


async def get_file_path(
    target_id: int, slot: str, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> tuple[Path, str, dict]:
    column, _d, _k = common.slot_spec(common.TARGET_SLOTS, slot)
    row = await fetch_one(
        f"SELECT t.employeeid AS employee_id, t.periodyear AS period_year, t.{column} AS stored "  # noqa: S608
        "FROM personalia.targetachievement t WHERE t.targetachievementid = $1", target_id)
    if not row:
        raise not_found("Sasaran kerja tidak ditemukan.")
    await employee_level(row["employee_id"], scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    stored = row["stored"]
    return uploads.resolve_stored(common.perf_dir(), stored), stored, row
