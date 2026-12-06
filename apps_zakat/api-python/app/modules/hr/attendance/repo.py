"""SQL kehadiran (asyncpg, parameter `$n`, `CAST(x AS type)` untuk cast).

Scope cabang selalu lewat `personalia.individu.branchcode` (attendance/offwork tak punya branch_code).
Kolom `personalia.individu` diproyeksi eksplisit (tanpa wildcard kolom). Tidak ada nominal rupiah di sini.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import date, time
from typing import Any

from app.modules.hr.attendance.rules import MEAL_CUTOFF, WorkHours, minutes_to_hours, parse_hhmm
from app.modules.hr.common import to_ts
from app.modules.hr.errors import HrError
from app.shared.db import execute, fetch_all, fetch_one
from app.shared.scope import add_branch_filter

PREVIEW_TTL_MINUTES = 30
LOCK_KEY_ATTENDANCE_ID = 8_005_200  # kunci advisory tunggal generator attendanceid (dipakai juga leave/repo.py)
_EMP_JOIN = (
    "FROM personalia.attendance a "
    "JOIN personalia.employee e ON e.employeeid = a.employeeid "
    "JOIN personalia.individu i ON i.individuid = e.individuid "
    "LEFT JOIN personalia.workunit w ON w.workunitid = e.workunitid "
    "LEFT JOIN personalia.position p ON p.positionid = e.positionid "
)
_LIST_COLUMNS = (
    "SELECT a.attendanceid AS attendance_id, e.employeeid AS employee_id, i.individuname AS full_name, "
    "w.description AS work_unit_name, p.description AS position_name, i.branchcode AS branch_code, "
    "to_char(a.attendancedate, 'YYYY-MM-DD') AS attendance_date, a.attendancestatus AS attendance_status, "
    "a.arrivalstatus AS arrival_status, a.attendancesymbol AS attendance_symbol, "
    "a.arrivetime AS arrive_time, a.returntime AS return_time, "
    "CAST(COALESCE(a.arriveovertime, 0) AS INTEGER) * 60 + COALESCE(a.arriveovertimeminute, 0) AS late_minutes, "
    "COALESCE(a.totalovertime, 0) AS overtime_hours "
)


@dataclass(frozen=True)
class AttendanceWrite:
    """Nilai tulis absensi (sudah dihitung `rules.compute_fields` / diverifikasi service)."""

    attendance_date: date
    attendance_status: str
    arrival_status: str | None
    arrive_time: time | None
    return_time: time | None
    late_minutes: int
    overtime_minutes: int
    symbol: str | None
    notes: str | None
    actor: str


def _overtime_cols(late: int, overtime: int) -> tuple[float, int, float]:
    return float(late // 60), late % 60, minutes_to_hours(overtime)


# ── Parameter & master ──────────────────────────────────────────────────────

async def get_work_hours(conn: Any = None) -> WorkHours:
    rows = await fetch_all(
        "SELECT kode_parameter AS code, nilai_parameter AS numeric_value, "
        "nilai_parameter_string AS text_value FROM personalia.parameterglobal "
        "WHERE kode_parameter IN ('BEGINTIME', 'ENDTIME', 'Lembur1')",
        conn=conn,
    )
    by_code = {r["code"]: r for r in rows}
    try:
        begin = parse_hhmm(by_code["BEGINTIME"]["text_value"]) if "BEGINTIME" in by_code else None
        end = parse_hhmm(by_code["ENDTIME"]["text_value"]) if "ENDTIME" in by_code else None
    except ValueError:
        begin = end = None
    if begin is None or end is None:
        raise HrError(422, "PARAMETER_MISSING", "Parameter jam kerja (BEGINTIME/ENDTIME) belum diatur.")
    meal = by_code.get("Lembur1")
    entitled = bool(meal and (meal["numeric_value"] or 0) > 0)
    return WorkHours(begin=begin, end=end, meal_entitled=entitled)


async def get_symbols(conn: Any = None) -> list[dict]:
    return await fetch_all(
        "SELECT attendancesymbol AS symbol, symboldescription AS description, "
        "attendancestatus AS attendance_status FROM personalia.attendancesymbols ORDER BY attendancesymbol",
        conn=conn,
    )


async def now_ts(conn: Any = None) -> Any:
    """Jam server DB (LOCALTIMESTAMP) — satu-satunya sumber waktu untuk absen mandiri."""
    row = await fetch_one("SELECT LOCALTIMESTAMP AS now_ts", conn=conn)
    return row["now_ts"]


# ── Karyawan ────────────────────────────────────────────────────────────────

async def find_employee_by_nip(nip: str, scope_branch: str | None) -> list[dict]:
    params: list[Any] = [nip]
    sql = (
        "SELECT e.employeeid AS employee_id, i.individuname AS full_name "
        "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
        "WHERE e.attendanceid = $1"
    )
    sql, params = add_branch_filter(sql, params, "i.branchcode", scope_branch)
    return await fetch_all(sql + " LIMIT 2", *params)


async def list_employee_lookup(
    *, search: str | None, scope_branch: str | None, self_employee: str | None, limit: int
) -> list[dict]:
    params: list[Any] = []
    sql = (
        "SELECT e.employeeid AS employee_id, i.individuname AS full_name, p.description AS position_name, "
        "w.description AS work_unit_name, i.branchcode AS branch_code "
        "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
        "LEFT JOIN personalia.workunit w ON w.workunitid = e.workunitid "
        "LEFT JOIN personalia.position p ON p.positionid = e.positionid WHERE e.isactive = 'T'"
    )
    if self_employee:
        params.append(self_employee)
        sql += f" AND e.employeeid = ${len(params)}"
    if search and search.strip():
        esc = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        params.append(f"%{esc}%")
        sql += f" AND (e.employeeid ILIKE ${len(params)} ESCAPE '\\' OR i.individuname ILIKE ${len(params)} ESCAPE '\\')"
    sql, params = add_branch_filter(sql, params, "i.branchcode", scope_branch)
    params.append(limit)
    return await fetch_all(sql + f" ORDER BY i.individuname, e.employeeid LIMIT ${len(params)}", *params)


async def lock_employee_for_attendance(conn: Any, employee_id: str, scope_branch: str | None) -> dict | None:
    """Kunci baris karyawan (FOR UPDATE) → serialisasi absen per karyawan. Di luar scope = None."""
    params: list[Any] = [employee_id]
    sql = (
        "SELECT e.employeeid AS employee_id FROM personalia.employee e "
        "JOIN personalia.individu i ON i.individuid = e.individuid WHERE e.employeeid = $1"
    )
    sql, params = add_branch_filter(sql, params, "i.branchcode", scope_branch)
    return await fetch_one(sql + " FOR UPDATE OF e", *params, conn=conn)


# ── Absensi: baca ───────────────────────────────────────────────────────────

async def get_attendance_on_date(
    employee_id: str, on: date, *, conn: Any = None, for_update: bool = False
) -> dict | None:
    sql = (
        "SELECT a.attendanceid AS attendance_id, a.employeeid AS employee_id, "
        "to_char(a.attendancedate, 'YYYY-MM-DD') AS attendance_date, a.attendancestatus AS attendance_status, "
        "a.arrivalstatus AS arrival_status, a.attendancesymbol AS attendance_symbol, "
        "a.arrivetime AS arrive_time, a.returntime AS return_time "
        "FROM personalia.attendance a WHERE a.employeeid = $1 AND CAST(a.attendancedate AS DATE) = $2"
    )
    if for_update:
        sql += " FOR UPDATE"
    return await fetch_one(sql, employee_id, on, conn=conn)


async def get_attendance_detail(
    attendance_id: int, scope_branch: str | None, *, employee_id: str | None = None,
    conn: Any = None, for_update: bool = False,
) -> dict | None:
    """Detail satu absensi. `employee_id` (non-HR) memfilter kepemilikan di SQL (anti-IDOR)."""
    params: list[Any] = [attendance_id]
    sql = (
        "SELECT a.attendanceid AS attendance_id, e.employeeid AS employee_id, "
        "i.individuname AS full_name, w.description AS work_unit_name, p.description AS position_name, "
        "i.branchcode AS branch_code, to_char(a.attendancedate, 'YYYY-MM-DD') AS attendance_date, "
        "a.attendancestatus AS attendance_status, a.arrivalstatus AS arrival_status, "
        "a.attendancesymbol AS attendance_symbol, a.arrivetime AS arrive_time, a.returntime AS return_time, "
        "CAST(COALESCE(a.arriveovertime, 0) AS INTEGER) * 60 + COALESCE(a.arriveovertimeminute, 0) AS late_minutes, "
        "COALESCE(a.totalovertime, 0) AS overtime_hours, a.description AS notes "
        + _EMP_JOIN + "WHERE a.attendanceid = $1"
    )
    if employee_id is not None:
        params.append(employee_id)
        sql += f" AND a.employeeid = ${len(params)}"
    sql, params = add_branch_filter(sql, params, "i.branchcode", scope_branch)
    if for_update:
        sql += " FOR UPDATE OF a"
    return await fetch_one(sql, *params, conn=conn)


def _where(
    date_from: date, date_to: date, *, employee_id: str | None, status: str | None,
    scope_branch: str | None,
) -> tuple[str, list[Any]]:
    params: list[Any] = [date_from, date_to]
    where = "WHERE CAST(a.attendancedate AS DATE) BETWEEN $1 AND $2"
    if employee_id:
        params.append(employee_id)
        where += f" AND e.employeeid = ${len(params)}"
    if status:
        params.append(status)
        where += f" AND a.attendancestatus = ${len(params)}"
    return add_branch_filter(where, params, "i.branchcode", scope_branch)


async def list_attendance(
    *, date_from: date, date_to: date, employee_id: str | None, status: str | None,
    scope_branch: str | None, page: int, page_size: int,
) -> tuple[list[dict], int]:
    where, params = _where(date_from, date_to, employee_id=employee_id, status=status, scope_branch=scope_branch)
    total = (await fetch_one(f"SELECT COUNT(*) AS cnt {_EMP_JOIN}{where}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{_LIST_COLUMNS}{_EMP_JOIN}{where} ORDER BY a.attendancedate DESC, e.employeeid "
        f"LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size,
    )
    return rows, int(total)


async def summary_by_employee(
    *, date_from: date, date_to: date, employee_id: str | None, status: str | None,
    scope_branch: str | None, limit: int,
) -> list[dict]:
    where, params = _where(date_from, date_to, employee_id=employee_id, status=status, scope_branch=scope_branch)
    params.append(MEAL_CUTOFF)
    k = len(params)
    params.append(limit)
    return await fetch_all(
        "SELECT e.employeeid AS employee_id, i.individuname AS full_name, "
        "COUNT(*) AS total_days, "
        "SUM(CASE WHEN a.attendancestatus = 'H' THEN 1 ELSE 0 END) AS present_count, "
        "SUM(CASE WHEN a.attendancestatus = 'C' THEN 1 ELSE 0 END) AS leave_count, "
        "SUM(CASE WHEN a.attendancestatus = 'I' THEN 1 ELSE 0 END) AS permit_count, "
        "SUM(CASE WHEN a.attendancestatus = 'S' THEN 1 ELSE 0 END) AS sick_count, "
        "SUM(CASE WHEN a.attendancestatus = 'A' THEN 1 ELSE 0 END) AS absent_count, "
        "SUM(CASE WHEN a.attendancestatus = 'T' THEN 1 ELSE 0 END) AS ineffective_count, "
        "SUM(CASE WHEN COALESCE(a.arriveovertime, 0) > 0 OR COALESCE(a.arriveovertimeminute, 0) > 0 "
        "THEN 1 ELSE 0 END) AS late_days, "
        "SUM(CAST(COALESCE(a.arriveovertime, 0) AS INTEGER) * 60 + COALESCE(a.arriveovertimeminute, 0)) "
        "AS late_minutes_total, "
        "SUM(COALESCE(a.totalovertime, 0)) AS overtime_hours_total, "
        f"SUM(CASE WHEN a.returntime > ${k} THEN 1 ELSE 0 END) AS meal_night_days "
        f"{_EMP_JOIN}{where} GROUP BY e.employeeid, i.individuname "
        f"ORDER BY i.individuname, e.employeeid LIMIT ${k + 1}",
        *params,
    )


async def existing_attendance_dates(employee_id: str, date_from: date, date_to: date) -> set[str]:
    rows = await fetch_all(
        "SELECT to_char(a.attendancedate, 'YYYY-MM-DD') AS day FROM personalia.attendance a "
        "WHERE a.employeeid = $1 AND CAST(a.attendancedate AS DATE) BETWEEN $2 AND $3",
        employee_id, date_from, date_to,
    )
    return {r["day"] for r in rows}


# ── Absensi: tulis ──────────────────────────────────────────────────────────

async def next_attendance_id(conn: Any) -> int:
    """nextval('personalia.seq_attendance') di bawah advisory lock; sequence disinkronkan bila tertinggal."""
    await execute("SELECT pg_advisory_xact_lock($1)", LOCK_KEY_ATTENDANCE_ID, conn=conn)
    current = (await fetch_one(
        "SELECT COALESCE(MAX(a.attendanceid), 0) AS cur FROM personalia.attendance a", conn=conn
    ))["cur"]
    val = (await fetch_one("SELECT nextval('personalia.seq_attendance') AS val", conn=conn))["val"]
    if val <= current:
        val = int(current) + 1
        await execute("SELECT setval('personalia.seq_attendance', $1, true)", val, conn=conn)
    return int(val)


async def insert_attendance(conn: Any, attendance_id: int, employee_id: str, w: AttendanceWrite) -> int | None:
    """INSERT dengan `ON CONFLICT DO NOTHING` (tidak pernah menimpa absensi yang sudah ada).

    Return id bila berhasil, None bila sudah ada absensi di tanggal itu.
    """
    late_h, late_m, ot_h = _overtime_cols(w.late_minutes, w.overtime_minutes)
    row = await fetch_one(
        "INSERT INTO personalia.attendance ("
        "attendanceid, employeeid, attendancedate, attendancestatus, arrivalstatus, description, "
        "arrivetime, returntime, arriveovertime, arriveovertimeminute, returnovertime, totalovertime, "
        "arrivaluserinput, returnuserinput, attendancesymbol, statusenum"
        ") VALUES ($1, $2, CAST($3 AS TIMESTAMP), $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $13, $14, $14) "
        "ON CONFLICT (employeeid, CAST(attendancedate AS DATE)) DO NOTHING "
        "RETURNING attendanceid AS attendance_id",
        attendance_id, employee_id, to_ts(w.attendance_date), w.attendance_status, w.arrival_status,
        w.notes, w.arrive_time, w.return_time, late_h, late_m, ot_h, ot_h, w.actor, w.symbol,
        conn=conn,
    )
    return int(row["attendance_id"]) if row else None


async def update_attendance(conn: Any, attendance_id: int, w: AttendanceWrite) -> None:
    late_h, late_m, ot_h = _overtime_cols(w.late_minutes, w.overtime_minutes)
    await execute(
        "UPDATE personalia.attendance SET attendancestatus = $2, arrivalstatus = $3, arrivetime = $4, "
        "returntime = $5, arriveovertime = $6, arriveovertimeminute = $7, returnovertime = $8, "
        "totalovertime = $8, attendancesymbol = $9, statusenum = $9, description = $10, "
        "returnuserinput = $11 WHERE attendanceid = $1",
        attendance_id, w.attendance_status, w.arrival_status, w.arrive_time, w.return_time,
        late_h, late_m, ot_h, w.symbol, w.notes, w.actor,
        conn=conn,
    )


async def set_clock_out(
    conn: Any, attendance_id: int, return_time: time, overtime_minutes: int, actor: str
) -> bool:
    """Isi jam pulang hanya bila belum terisi (guard `returntime IS NULL`)."""
    ot_h = minutes_to_hours(overtime_minutes)
    row = await fetch_one(
        "UPDATE personalia.attendance SET returntime = $2, returnovertime = $3, totalovertime = $3, "
        "returnuserinput = $4 WHERE attendanceid = $1 AND returntime IS NULL RETURNING attendanceid AS attendance_id",
        attendance_id, return_time, ot_h, actor, conn=conn,
    )
    return row is not None


# ── Import preview & commit ─────────────────────────────────────────────────

async def insert_preview(
    token: uuid.UUID, user_id: str, scope_branch: str | None, employee_id: str, payload: list[dict]
) -> None:
    await execute(
        "DELETE FROM personalia.attendance_import_preview WHERE expires_at < now() - INTERVAL '1 day'"
    )
    await execute(
        "INSERT INTO personalia.attendance_import_preview ("
        "preview_token, user_id, branch_scope, employee_id, payload, created_at, expires_at, consumed_at"
        ") VALUES ($1, $2, $3, $4, CAST($5 AS JSONB), now(), "
        f"now() + INTERVAL '{PREVIEW_TTL_MINUTES} minutes', NULL)",
        token, user_id, scope_branch or "", employee_id, json.dumps(payload),
    )


async def claim_preview(conn: Any, token: uuid.UUID, user_id: str, scope_branch: str | None) -> dict | None:
    """Klaim token sekali pakai: hanya bila milik user ini, cabang sama, belum dipakai, dan belum kedaluwarsa."""
    row = await fetch_one(
        "UPDATE personalia.attendance_import_preview SET consumed_at = now() "
        "WHERE preview_token = $1 AND user_id = $2 AND branch_scope = $3 "
        "AND consumed_at IS NULL AND expires_at > now() "
        "RETURNING employee_id, payload",
        token, user_id, scope_branch or "", conn=conn,
    )
    if row is None:
        return None
    payload = row["payload"]
    if isinstance(payload, str):
        payload = json.loads(payload)
    return {"employee_id": row["employee_id"], "payload": payload}
