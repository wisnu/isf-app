"""Pelatihan karyawan: `training(trainingtype='E')` + `employeetraining` (baca NULL-safe untuk baris yatim)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from app.modules.hr import ids
from app.modules.hr.access import employee_level, visibility_clause
from app.modules.hr.common import like_pattern, lock_employee, pagination, to_ts
from app.modules.hr.errors import invalid, not_found
from app.modules.hr.training.schema import TrainingCreate, TrainingUpdate
from app.shared.db import fetch_all, fetch_one, transaction

# Baris yatim (employeetraining tanpa parent training) tetap terbaca: LEFT JOIN training.
_FROM = (
    "FROM personalia.employeetraining et "
    "LEFT JOIN personalia.training t ON t.trainingid = et.trainingid "
    "JOIN personalia.employee e ON e.employeeid = et.employeeid "
    "JOIN personalia.individu i ON i.individuid = e.individuid"
)
_TYPE_OK = "(t.trainingid IS NULL OR t.trainingtype = 'E')"
_SELECT = (
    "SELECT et.trainingid AS training_id, et.employeeid AS employee_id, i.individuname AS full_name, "
    "to_char(et.trainingdate, 'YYYY-MM-DD') AS start_date, "
    "to_char(et.trainingdateend, 'YYYY-MM-DD') AS end_date, "
    "et.traininglocation AS location, t.materi AS topic, et.trainingvalue AS cost_amount, "
    "et.certificate AS certificate, t.institution AS institution, "
    "(t.trainingid IS NULL) AS is_orphan "
)


def canonical_cost(value: Decimal) -> str:
    """Nilai biaya → string numerik kanonik (maks 2 desimal, tanpa nol di ujung) untuk varchar(20)."""
    if value < 0:
        raise invalid("Biaya pelatihan tidak boleh negatif.")
    q = value.quantize(Decimal("0.01"))
    text = str(int(q)) if q == q.to_integral_value() else format(q, "f").rstrip("0")
    if len(text) > 20:
        raise invalid("Biaya pelatihan terlalu besar.")
    return text


def _check_dates(start: date, end: date) -> None:
    if end < start:
        raise invalid("Tanggal selesai tidak boleh sebelum tanggal mulai.")


async def list_trainings(
    *, employee_id: str | None, search: str | None, date_from: date | None, date_to: date | None,
    page: int, page_size: int, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict[str, Any]:
    params: list[Any] = []
    where = f" WHERE {_TYPE_OK}"
    if scope_branch:
        params.append(scope_branch)
        where += f" AND i.branchcode = ${len(params)}"
    where += await visibility_clause(pii_tier, viewer_user_id, params, "e")
    if employee_id and employee_id.strip():
        params.append(employee_id.strip())
        where += f" AND et.employeeid = ${len(params)}"
    if search and search.strip():
        params.append(like_pattern(search))
        n = len(params)
        where += (
            f" AND (et.employeeid ILIKE ${n} ESCAPE '\\' OR i.individuname ILIKE ${n} ESCAPE '\\' "
            f"OR t.materi ILIKE ${n} ESCAPE '\\' OR t.institution ILIKE ${n} ESCAPE '\\')"
        )
    if date_from:
        params.append(to_ts(date_from))
        where += f" AND et.trainingdate >= ${len(params)}"
    if date_to:
        params.append(to_ts(date_to))
        where += f" AND et.trainingdate <= ${len(params)}"
    total = (await fetch_one(f"SELECT COUNT(*) AS cnt {_FROM}{where}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{_SELECT}{_FROM}{where} ORDER BY et.trainingdate DESC, et.trainingid DESC LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size,
    )
    return {"rows": rows, "pagination": pagination(page, page_size, total)}


async def get_training(
    training_id: int, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> dict:
    row = await fetch_one(f"{_SELECT}{_FROM} WHERE et.trainingid = $1 AND {_TYPE_OK}", training_id)
    if not row:
        raise not_found("Pelatihan tidak ditemukan.")
    # Cek scope cabang + visibilitas tier (404 bila di luar jangkauan).
    await employee_level(row["employee_id"], scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    return row


async def get_training_card(
    employee_id: str, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> dict:
    """Data kartu pelatihan satu karyawan (header + seluruh pelatihan, urut tanggal naik)."""
    await employee_level(employee_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    emp = await fetch_one(
        "SELECT e.employeeid AS employee_id, i.individuname AS full_name, "
        "w.description AS work_unit_name, p.description AS position_name "
        "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
        "LEFT JOIN personalia.workunit w ON w.workunitid = e.workunitid "
        "LEFT JOIN personalia.position p ON p.positionid = e.positionid "
        "WHERE e.employeeid = $1",
        employee_id.strip(),
    )
    if not emp:
        raise not_found("Karyawan tidak ditemukan.")
    rows = await fetch_all(
        f"{_SELECT}{_FROM} WHERE et.employeeid = $1 AND {_TYPE_OK} ORDER BY et.trainingdate, et.trainingid",
        employee_id.strip(),
    )
    return {"employee": emp, "rows": rows}


async def _owner(conn: Any, training_id: int, scope_branch: str | None, *, allow_orphan: bool) -> dict:
    row = await fetch_one(
        "SELECT et.employeeid AS employee_id, (t.trainingid IS NULL) AS is_orphan "
        "FROM personalia.employeetraining et "
        "LEFT JOIN personalia.training t ON t.trainingid = et.trainingid "
        f"WHERE et.trainingid = $1 AND {_TYPE_OK}",
        training_id, conn=conn,
    )
    if not row or not row["employee_id"] or (row["is_orphan"] and not allow_orphan):
        raise not_found("Pelatihan tidak ditemukan.")
    await lock_employee(conn, row["employee_id"], scope_branch, require_active=False)
    return row


async def create_training(body: TrainingCreate, *, scope_branch: str | None) -> dict:
    _check_dates(body.start_date, body.end_date)
    cost = canonical_cost(body.cost_amount)
    async with transaction() as conn:
        emp = await lock_employee(conn, body.employee_id, scope_branch)
        tid = await ids.next_id(conn, "training")
        await conn.execute(
            "INSERT INTO personalia.training (trainingid, individuid, materi, institution, trainingtype) "
            "VALUES ($1, $2, $3, $4, 'E')",
            tid, emp["individu_id"], body.topic.strip(), body.institution.strip(),
        )
        await conn.execute(
            "INSERT INTO personalia.employeetraining "
            "(trainingid, trainingdate, trainingvalue, certificate, traininglocation, employeeid, trainingdateend) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7)",
            tid, to_ts(body.start_date), cost, (body.certificate or "").strip() or None,
            body.location.strip(), emp["employee_id"], to_ts(body.end_date),
        )
    return {"training_id": tid}


async def update_training(training_id: int, body: TrainingUpdate, *, scope_branch: str | None) -> dict:
    _check_dates(body.start_date, body.end_date)
    cost = canonical_cost(body.cost_amount)
    async with transaction() as conn:
        await _owner(conn, training_id, scope_branch, allow_orphan=False)
        await conn.execute(
            "UPDATE personalia.training SET materi = $1, institution = $2 "
            "WHERE trainingid = $3 AND trainingtype = 'E'",
            body.topic.strip(), body.institution.strip(), training_id,
        )
        await conn.execute(
            "UPDATE personalia.employeetraining SET trainingdate = $1, trainingdateend = $2, "
            "trainingvalue = $3, certificate = $4, traininglocation = $5 WHERE trainingid = $6",
            to_ts(body.start_date), to_ts(body.end_date), cost, (body.certificate or "").strip() or None,
            body.location.strip(), training_id,
        )
    return {"training_id": training_id}


async def delete_training(training_id: int, *, scope_branch: str | None) -> dict:
    async with transaction() as conn:
        await _owner(conn, training_id, scope_branch, allow_orphan=True)
        await conn.execute("DELETE FROM personalia.employeetraining WHERE trainingid = $1", training_id)
        await conn.execute("DELETE FROM personalia.training WHERE trainingid = $1 AND trainingtype = 'E'", training_id)
    return {"training_id": training_id}
