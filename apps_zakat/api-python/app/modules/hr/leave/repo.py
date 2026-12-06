"""SQL cuti kerja (asyncpg, parameter `$n`, cast eksplisit lewat CAST()). Semua fungsi menerima `conn` dari `transaction()`.

Kontrak DB yang diandalkan (migrasi `infra/db/migrations/personalia/005_hr_attendance_leave.sql`):
  - `personalia.offwork.rejection_reason`, `personalia.offwork.updated_at`
  - `personalia.attendance` unique `(employeeid, CAST(attendancedate AS DATE))`
  - `personalia.offwork_rollover_log (id, rollover_year INTEGER, scope_branch, executed_by, executed_at)`
    UNIQUE(rollover_year, scope_branch); `scope_branch = '*'` untuk semua cabang.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from app.modules.hr.attendance.repo import LOCK_KEY_ATTENDANCE_ID
from app.modules.hr.common import like_pattern
from app.shared.db import fetch_all, fetch_one

# alias → (tabel, kolom PK, sequence, kunci advisory). Whitelist konstan (bukan input user).
_ID_SOURCES: dict[str, tuple[str, str, str, int]] = {
    "offwork": ("personalia.offwork", "offworkid", "personalia.seq_offwork", 8_006_001),
    "attendance": ("personalia.attendance", "attendanceid", "personalia.seq_attendance",
                   LOCK_KEY_ATTENDANCE_ID),  # sama dengan attendance/repo.py agar clock-in & aktivasi cuti tidak bentrok
}


class _Params:
    """Kumpulan parameter SQL dengan placeholder `$n` berurutan."""

    def __init__(self) -> None:
        self.values: list[Any] = []

    def add(self, value: Any) -> str:
        self.values.append(value)
        return f"${len(self.values)}"


def _scope_sql(p: _Params, scope_branch: str | None) -> str:
    if not scope_branch:
        return ""
    return f" AND i.branchcode = {p.add(scope_branch)}"


def to_ts(d: date) -> datetime:
    return datetime.combine(d, datetime.min.time())


async def reserve_ids(conn: Any, alias: str, n: int) -> list[int]:
    """Cadangkan `n` ID berurutan. Di bawah advisory lock, sequence disinkronkan ke MAX(pk) (K9)."""
    table, pk, seq, lock_key = _ID_SOURCES[alias]
    await conn.execute("SELECT pg_advisory_xact_lock($1)", lock_key)
    last = await conn.fetchval(
        f"SELECT setval('{seq}', GREATEST(COALESCE((SELECT MAX({pk}) FROM {table}), 0), "  # noqa: S608 (konstan)
        f"(SELECT last_value FROM {seq})) + $1, true)",
        n,
    )
    last = int(last)
    return list(range(last - n + 1, last + 1))


# ── Plafond cuti (personalia.offworkplafond) ─────────────────────────────────

_QUOTA_SELECT = (
    "SELECT op.employeeid AS employee_id, i.individuname AS full_name, i.branchcode AS branch_code, "
    "op.currentyear AS current_year, op.previousyearplafond AS previous_year_plafond, "
    "op.currentyearplafond AS current_year_plafond, "
    "op.ispreviousallowancetaken AS is_previous_allowance_taken, "
    "to_char(op.previousallowancedate, 'YYYY-MM-DD') AS previous_allowance_date, "
    "op.iscurrentallowancetaken AS is_current_allowance_taken, "
    "to_char(op.currentallowancedate, 'YYYY-MM-DD') AS current_allowance_date, "
    "(op.iscutibesar = 'B') AS is_cuti_besar, to_char(op.cutibesarbegin, 'YYYY-MM-DD') AS cuti_besar_begin, "
    "op.allowance AS allowance, to_char(e.employeeentrydate, 'YYYY-MM-DD') AS entry_date "
    "FROM personalia.offworkplafond op "
    "JOIN personalia.employee e ON e.employeeid = op.employeeid "
    "JOIN personalia.individu i ON i.individuid = e.individuid"
)


async def list_quotas(
    *, year: str | None, search: str | None, allowance_taken: str | None, scope_branch: str | None,
    page: int, page_size: int,
) -> tuple[list[dict], int]:
    p = _Params()
    where = " WHERE TRUE" + _scope_sql(p, scope_branch)
    if year:
        where += f" AND op.currentyear = {p.add(year)}"
    if allowance_taken in ("T", "F"):
        where += f" AND op.iscurrentallowancetaken = {p.add(allowance_taken)}"
    if search and search.strip():
        n = p.add(like_pattern(search))
        where += f" AND (op.employeeid ILIKE {n} ESCAPE '\\' OR i.individuname ILIKE {n} ESCAPE '\\')"
    total = (await fetch_one(
        "SELECT COUNT(*) AS cnt FROM personalia.offworkplafond op "
        "JOIN personalia.employee e ON e.employeeid = op.employeeid "
        "JOIN personalia.individu i ON i.individuid = e.individuid" + where, *p.values,
    ))["cnt"]
    rows = await fetch_all(
        f"{_QUOTA_SELECT}{where} ORDER BY op.employeeid LIMIT {p.add(page_size)} OFFSET {p.add((page - 1) * page_size)}",
        *p.values,
    )
    return rows, int(total)


async def get_quota(conn: Any, employee_id: str) -> dict | None:
    return await fetch_one(f"{_QUOTA_SELECT} WHERE op.employeeid = $1", employee_id, conn=conn)


async def lock_quota(conn: Any, employee_id: str, scope_branch: str | None = None) -> dict | None:
    """Kunci baris plafond karyawan (FOR UPDATE) dalam scope cabang sebelum potong/ubah saldo."""
    p = _Params()
    n = p.add(employee_id)
    sql = (
        "SELECT op.employeeid AS employee_id, op.currentyear AS current_year, "
        "op.previousyearplafond AS previous_year_plafond, op.currentyearplafond AS current_year_plafond "
        "FROM personalia.offworkplafond op "
        "JOIN personalia.employee e ON e.employeeid = op.employeeid "
        "JOIN personalia.individu i ON i.individuid = e.individuid "
        f"WHERE op.employeeid = {n}"
    )
    sql += _scope_sql(p, scope_branch) + " FOR UPDATE OF op"
    return await fetch_one(sql, *p.values, conn=conn)


async def insert_quota(
    conn: Any, *, employee_id: str, current_year: str, current_year_plafond: int, previous_year_plafond: int,
    is_previous_allowance_taken: str, is_cuti_besar: bool, allowance: str,
) -> bool:
    row = await fetch_one(
        "INSERT INTO personalia.offworkplafond (employeeid, empid, currentyear, previousyearplafond, "
        "currentyearplafond, ispreviousallowancetaken, iscurrentallowancetaken, iscutibesar, allowance) "
        "VALUES ($1, $1, $2, $3, $4, $5, 'F', $6, $7) ON CONFLICT (employeeid) DO NOTHING RETURNING employeeid",
        employee_id, current_year, previous_year_plafond, current_year_plafond,
        is_previous_allowance_taken, "B" if is_cuti_besar else "T", allowance, conn=conn,
    )
    return row is not None


async def update_quota(conn: Any, employee_id: str, v: dict) -> bool:
    row = await fetch_one(
        "UPDATE personalia.offworkplafond SET previousyearplafond = $2, currentyearplafond = $3, "
        "ispreviousallowancetaken = $4, previousallowancedate = $5, iscurrentallowancetaken = $6, "
        "currentallowancedate = $7 WHERE employeeid = $1 RETURNING employeeid",
        employee_id, v["previous_year_plafond"], v["current_year_plafond"], v["is_previous_allowance_taken"],
        to_ts(v["previous_allowance_date"]) if v.get("previous_allowance_date") else None,
        v["is_current_allowance_taken"],
        to_ts(v["current_allowance_date"]) if v.get("current_allowance_date") else None,
        conn=conn,
    )
    return row is not None


async def list_missing_quota_candidates(
    conn: Any, *, cutoff: date, scope_branch: str | None
) -> list[dict]:
    """Karyawan aktif, masa kerja ≥ 1 tahun (entry ≤ cutoff), belum punya baris plafond."""
    p = _Params()
    sql = (
        "SELECT e.employeeid AS employee_id, e.employeeentrydate AS entry_date "
        "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
        "WHERE e.isactive = 'T' AND e.employeeentrydate IS NOT NULL "
        f"AND CAST(e.employeeentrydate AS DATE) <= {p.add(cutoff)} "
        "AND NOT EXISTS (SELECT 1 FROM personalia.offworkplafond op WHERE op.employeeid = e.employeeid)"
    )
    sql += _scope_sql(p, scope_branch) + " ORDER BY e.employeeid"
    return await fetch_all(sql, *p.values, conn=conn)


async def reset_previous(conn: Any, scope_branch: str | None) -> int:
    p = _Params()
    inner = (
        "SELECT e.employeeid FROM personalia.employee e "
        "JOIN personalia.individu i ON i.individuid = e.individuid WHERE TRUE"
    )
    inner += _scope_sql(p, scope_branch)
    rows = await fetch_all(
        "UPDATE personalia.offworkplafond op SET previousyearplafond = 0, ispreviousallowancetaken = 'T' "
        f"WHERE op.employeeid IN ({inner}) RETURNING op.employeeid",
        *p.values, conn=conn,
    )
    return len(rows)


async def claim_rollover(conn: Any, *, year: str, scope_key: str, actor: str) -> bool:
    """Klaim idempoten per (tahun, cabang) di `offwork_rollover_log`. False = sudah pernah dijalankan."""
    row = await fetch_one(
        "INSERT INTO personalia.offwork_rollover_log (rollover_year, scope_branch, executed_by, executed_at) "
        "VALUES (CAST($1 AS INTEGER), $2, $3, NOW()) "
        "ON CONFLICT (rollover_year, scope_branch) DO NOTHING RETURNING id",
        int(year), scope_key, actor, conn=conn,
    )
    return row is not None


async def list_rollover_rows(conn: Any, *, year: str, scope_branch: str | None) -> list[dict]:
    """Baris plafond tahun `year` dalam scope, dikunci FOR UPDATE untuk diproses per karyawan."""
    p = _Params()
    sql = (
        "SELECT op.employeeid AS employee_id, op.currentyearplafond AS current_year_plafond, "
        "op.iscurrentallowancetaken AS is_current_allowance_taken, op.currentallowancedate AS current_allowance_date, "
        "e.employeeentrydate AS entry_date "
        "FROM personalia.offworkplafond op "
        "JOIN personalia.employee e ON e.employeeid = op.employeeid "
        "JOIN personalia.individu i ON i.individuid = e.individuid "
        f"WHERE op.currentyear = {p.add(year)}"
    )
    sql += _scope_sql(p, scope_branch) + " ORDER BY op.employeeid FOR UPDATE OF op"
    return await fetch_all(sql, *p.values, conn=conn)


async def apply_rollover(conn: Any, *, employee_id: str, from_year: str, v: dict) -> bool:
    """Geser saldo tahun berjalan ke tahun sebelumnya & reset plafond baru (WHERE per karyawan, O8)."""
    row = await fetch_one(
        "UPDATE personalia.offworkplafond SET previousyearplafond = $3, ispreviousallowancetaken = $4, "
        "previousallowancedate = $5, currentyear = $6, currentyearplafond = $7, iscurrentallowancetaken = 'F', "
        "currentallowancedate = NULL, iscutibesar = $8, allowance = $9, cutibesarbegin = $10 "
        "WHERE employeeid = $1 AND currentyear = $2 RETURNING employeeid",
        employee_id, from_year, v["previous_year_plafond"], v["is_previous_allowance_taken"],
        v["previous_allowance_date"], v["new_year"], v["current_year_plafond"], v["iscutibesar"],
        v["allowance"], v["cutibesarbegin"], conn=conn,
    )
    return row is not None


async def set_plafond(conn: Any, employee_id: str, previous: int, current: int) -> None:
    await conn.execute(
        "UPDATE personalia.offworkplafond SET previousyearplafond = $2, currentyearplafond = $3 "
        "WHERE employeeid = $1",
        employee_id, previous, current,
    )


async def set_allowance_taken(conn: Any, employee_id: str, bucket: str, taken_on: date) -> None:
    """Tandai tunjangan terpakai di bucket tahun (`previous` | `current`). SQL konstan per bucket."""
    if bucket == "previous":
        sql = ("UPDATE personalia.offworkplafond SET ispreviousallowancetaken = 'T', previousallowancedate = $2 "
               "WHERE employeeid = $1")
    else:
        sql = ("UPDATE personalia.offworkplafond SET iscurrentallowancetaken = 'T', currentallowancedate = $2 "
               "WHERE employeeid = $1")
    await conn.execute(sql, employee_id, to_ts(taken_on))


# ── Pengajuan cuti (personalia.offwork + subtipe) ────────────────────────────

_REQ_FROM = (
    "FROM personalia.offwork ow "
    "JOIN personalia.employee e ON e.employeeid = ow.employeeid "
    "JOIN personalia.individu i ON i.individuid = e.individuid"
)

_STAGE_SQL = {
    "pending_review": "ow.applicationstatus = 'B' AND ow.offworkstatus = 'B'",
    "pending_activation": "ow.applicationstatus = 'S' AND ow.offworkstatus = 'B'",
    "history": "((ow.applicationstatus = 'S' AND ow.offworkstatus IN ('A', 'K')) OR ow.applicationstatus = 'T')",
    "mine": "TRUE",
}


async def list_requests(
    *, stage: str, search: str | None, leave_type: str | None, mode: str, viewer_emp: str | None,
    scope_branch: str | None, page: int, page_size: int,
) -> tuple[list[dict], int]:
    """`mode`: all (HR) | supervised (atasan: diri sendiri + bawahan) | self. Stage `mine` = milik viewer."""
    p = _Params()
    where = f" WHERE {_STAGE_SQL[stage]}" + _scope_sql(p, scope_branch)
    if stage == "mine" or mode in ("self", "supervised"):
        if not viewer_emp:
            where += " AND FALSE"
        elif stage == "mine" or mode == "self":
            where += f" AND ow.employeeid = {p.add(viewer_emp)}"
        else:
            n = p.add(viewer_emp)
            where += f" AND (ow.employeeid = {n} OR e.supervisorid = {n})"
    if leave_type in ("R", "M", "P"):
        where += f" AND ow.offworktype = {p.add(leave_type)}"
    if search and search.strip():
        n = p.add(like_pattern(search))
        where += f" AND (ow.employeeid ILIKE {n} ESCAPE '\\' OR i.individuname ILIKE {n} ESCAPE '\\')"
    total = (await fetch_one(f"SELECT COUNT(*) AS cnt {_REQ_FROM}{where}", *p.values))["cnt"]
    rows = await fetch_all(
        "SELECT ow.offworkid AS offwork_id, ow.employeeid AS employee_id, i.individuname AS full_name, "
        "i.branchcode AS branch_code, ow.offworktype AS leave_type, "
        "to_char(ow.applicationdate, 'YYYY-MM-DD') AS application_date, "
        "to_char(ow.offworkbegin, 'YYYY-MM-DD') AS offwork_begin, "
        "to_char(ow.offworkend, 'YYYY-MM-DD') AS offwork_end, ow.intervalday AS interval_day, "
        "ow.applicationstatus AS application_status, ow.offworkstatus AS offwork_status "
        f"{_REQ_FROM}{where} ORDER BY ow.applicationdate DESC, ow.offworkid DESC "
        f"LIMIT {p.add(page_size)} OFFSET {p.add((page - 1) * page_size)}",
        *p.values,
    )
    return rows, int(total)


async def get_request(conn: Any, offwork_id: int, scope_branch: str | None) -> dict | None:
    p = _Params()
    n = p.add(offwork_id)
    sql = (
        "SELECT ow.offworkid AS offwork_id, ow.employeeid AS employee_id, i.individuname AS full_name, "
        "i.branchcode AS branch_code, e.supervisorid AS supervisor_id, ow.offworktype AS leave_type, "
        "to_char(ow.applicationdate, 'YYYY-MM-DD') AS application_date, "
        "to_char(ow.offworkbegin, 'YYYY-MM-DD') AS offwork_begin, "
        "to_char(ow.offworkend, 'YYYY-MM-DD') AS offwork_end, ow.intervalday AS interval_day, "
        "ow.applicationstatus AS application_status, ow.offworkstatus AS offwork_status, "
        "ow.offworkaddress AS offwork_address, ow.rejection_reason AS rejection_reason, "
        "ow.userinput AS requested_by, ow.userapprover AS reviewed_by, "
        "to_char(ow.dateapprover, 'YYYY-MM-DD HH24:MI') AS reviewed_at, "
        "ow.userproceed AS activated_by, to_char(ow.dateproceed, 'YYYY-MM-DD HH24:MI') AS activated_at "
        f"{_REQ_FROM} WHERE ow.offworkid = {n}"
    )
    sql += _scope_sql(p, scope_branch)
    return await fetch_one(sql, *p.values, conn=conn)


async def get_subtype(conn: Any, leave_type: str, offwork_id: int) -> dict | None:
    """Subtipe sesuai `leave_type`; SQL konstan per tipe (whitelist R/M/P)."""
    if leave_type == "R":
        return await fetch_one(
            "SELECT r.offworkyear AS offwork_year, r.isallowancetaken AS is_allowance_taken, r.note AS note "
            "FROM personalia.offworkregular r WHERE r.offworkid = $1", offwork_id, conn=conn)
    if leave_type == "M":
        return await fetch_one(
            "SELECT m.maternitytype AS maternity_type, m.children AS children, "
            "to_char(m.maternityestimatedate, 'YYYY-MM-DD') AS estimate_date "
            "FROM personalia.offworkmaternity m WHERE m.offworkid = $1", offwork_id, conn=conn)
    if leave_type == "P":
        return await fetch_one(
            "SELECT p.permitdescription AS permit_description, p.description AS description "
            "FROM personalia.offworkpermit p WHERE p.offworkid = $1", offwork_id, conn=conn)
    return None


async def lock_request(conn: Any, offwork_id: int, scope_branch: str | None) -> dict | None:
    """Kunci baris pengajuan (FOR UPDATE) dalam scope cabang; di luar scope = None (→ 404)."""
    p = _Params()
    n = p.add(offwork_id)
    sql = (
        "SELECT ow.offworkid AS offwork_id, ow.employeeid AS employee_id, ow.userinput AS requested_by, "
        "ow.userapprover AS reviewed_by, ow.applicationstatus AS application_status, "
        "ow.offworkstatus AS offwork_status, ow.offworktype AS leave_type, ow.intervalday AS interval_day, "
        "CAST(ow.offworkbegin AS DATE) AS offwork_begin, CAST(ow.offworkend AS DATE) AS offwork_end, "
        "e.supervisorid AS supervisor_id "
        f"{_REQ_FROM} WHERE ow.offworkid = {n}"
    )
    sql += _scope_sql(p, scope_branch) + " FOR UPDATE OF ow"
    return await fetch_one(sql, *p.values, conn=conn)


async def find_overlap(conn: Any, employee_id: str, begin: date, end: date) -> int:
    """Hitung pengajuan yang bertumpuk tanggal: B/B, S/B, S/A (tolak `T` & kadaluarsa `K` diabaikan)."""
    row = await fetch_one(
        "SELECT COUNT(*) AS cnt FROM personalia.offwork ow "
        "WHERE ow.employeeid = $1 "
        "AND ((ow.applicationstatus = 'B' AND ow.offworkstatus = 'B') "
        "  OR (ow.applicationstatus = 'S' AND ow.offworkstatus IN ('B', 'A'))) "
        "AND CAST(ow.offworkbegin AS DATE) <= $3 AND CAST(ow.offworkend AS DATE) >= $2",
        employee_id, begin, end, conn=conn,
    )
    return int(row["cnt"]) if row else 0


async def insert_offwork(
    conn: Any, *, offwork_id: int, application_date: date, begin: date, end: date, interval_day: int,
    employee_id: str, leave_type: str, address: str, actor: str,
) -> None:
    await conn.execute(
        "INSERT INTO personalia.offwork (offworkid, applicationdate, offworkbegin, offworkend, intervalday, "
        "applicationstatus, offworkstatus, userinput, dateinput, employeeid, offworktype, offworkaddress, updated_at) "
        "VALUES ($1, $2, $3, $4, $5, 'B', 'B', $6, NOW(), $7, $8, $9, NOW())",
        offwork_id, to_ts(application_date), to_ts(begin), to_ts(end), interval_day,
        actor, employee_id, leave_type, address,
    )


async def insert_subtype(conn: Any, leave_type: str, offwork_id: int, part: dict) -> None:
    if leave_type == "R":
        await conn.execute(
            "INSERT INTO personalia.offworkregular (offworkid, offworkyear, isallowancetaken, note) "
            "VALUES ($1, $2, 'F', $3)", offwork_id, part["offwork_year"], part.get("note"))
    elif leave_type == "M":
        await conn.execute(
            "INSERT INTO personalia.offworkmaternity (offworkid, maternitytype, children, maternityestimatedate) "
            "VALUES ($1, $2, $3, $4)", offwork_id, part["maternity_type"], part["children"],
            to_ts(part["estimate_date"]) if part.get("estimate_date") else None)
    else:
        await conn.execute(
            "INSERT INTO personalia.offworkpermit (offworkid, permitdescription, description) VALUES ($1, $2, $3)",
            offwork_id, part["permit_description"], part.get("description"))


async def claim_review(conn: Any, *, offwork_id: int, decision: str, reason: str | None, actor: str) -> bool:
    """Klaim atomik tahap Review: hanya dari B/B. False = sudah diproses (→ 409)."""
    row = await fetch_one(
        "UPDATE personalia.offwork SET applicationstatus = $2, rejection_reason = $3, userapprover = $4, "
        "dateapprover = NOW(), updated_at = NOW() "
        "WHERE offworkid = $1 AND applicationstatus = 'B' AND offworkstatus = 'B' RETURNING offworkid",
        offwork_id, decision, reason if decision == "T" else None, actor, conn=conn,
    )
    return row is not None


async def claim_activation(conn: Any, *, offwork_id: int, actor: str) -> bool:
    """Klaim atomik tahap Aktivasi: hanya dari S/B. False = sudah diaktifkan/berubah (→ 409)."""
    row = await fetch_one(
        "UPDATE personalia.offwork SET offworkstatus = 'A', userproceed = $2, dateproceed = NOW(), "
        "updated_at = NOW() WHERE offworkid = $1 AND applicationstatus = 'S' AND offworkstatus = 'B' "
        "RETURNING offworkid",
        offwork_id, actor, conn=conn,
    )
    return row is not None


async def set_regular_allowance_flag(conn: Any, offwork_id: int) -> None:
    await conn.execute("UPDATE personalia.offworkregular SET isallowancetaken = 'T' WHERE offworkid = $1", offwork_id)


async def insert_attendance_day(
    conn: Any, *, attendance_id: int, employee_id: str, day: date, status: str, description: str,
) -> bool:
    """INSERT satu hari; ON CONFLICT DO NOTHING (absensi yang sudah ada tidak ditimpa). False = bentrok."""
    row = await fetch_one(
        "INSERT INTO personalia.attendance (attendanceid, employeeid, attendancedate, attendancestatus, description) "
        "VALUES ($1, $2, $3, $4, $5) "
        "ON CONFLICT (employeeid, (CAST(attendancedate AS DATE))) DO NOTHING RETURNING attendanceid",
        attendance_id, employee_id, to_ts(day), status, description, conn=conn,
    )
    return row is not None
