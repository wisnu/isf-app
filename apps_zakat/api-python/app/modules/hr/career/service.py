"""Penempatan (careerhistory), grade (rankhistory), kontrak (contracthistory) karyawan."""

from __future__ import annotations

import re
from typing import Any

import asyncpg

from app.modules.hr import ids
from app.modules.hr.access import employee_level, visibility_clause
from app.modules.hr.career.schema import ContractCreate, EffectiveDateBody, GradeCreate, PlacementCreate
from app.modules.hr.common import like_pattern, lock_employee, pagination, to_ts
from app.modules.hr.errors import conflict, invalid, not_found
from app.shared.db import fetch_all, fetch_one, transaction

_CONTRACT_NO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/._-]{0,99}$")

_PLACEMENT_SELECT = (
    "SELECT ch.careerhistoryid AS career_history_id, ch.employeeid AS employee_id, "
    "i.individuname AS full_name, ch.workunitid AS work_unit_id, w.description AS work_unit_name, "
    "ch.positionid AS position_id, p.description AS position_name, "
    "to_char(ch.effectivedate, 'YYYY-MM-DD') AS effective_date, "
    "(ch.careerhistoryid = e.careerhistoryid) AS is_current "
    "FROM personalia.careerhistory ch "
    "JOIN personalia.employee e ON e.employeeid = ch.employeeid "
    "JOIN personalia.individu i ON i.individuid = e.individuid "
    "LEFT JOIN personalia.workunit w ON w.workunitid = ch.workunitid "
    "LEFT JOIN personalia.position p ON p.positionid = ch.positionid"
)


async def list_placements(
    *, employee_id: str | None, search: str | None, page: int, page_size: int,
    scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict[str, Any]:
    params: list[Any] = []
    where = " WHERE TRUE"
    if scope_branch:
        params.append(scope_branch)
        where += f" AND i.branchcode = ${len(params)}"
    where += await visibility_clause(pii_tier, viewer_user_id, params, "e")
    if employee_id and employee_id.strip():
        params.append(employee_id.strip())
        where += f" AND ch.employeeid = ${len(params)}"
    if search and search.strip():
        params.append(like_pattern(search))
        n = len(params)
        where += (
            f" AND (ch.employeeid ILIKE ${n} ESCAPE '\\' OR i.individuname ILIKE ${n} ESCAPE '\\' "
            f"OR w.description ILIKE ${n} ESCAPE '\\' OR p.description ILIKE ${n} ESCAPE '\\')"
        )
    count_sql = (
        "SELECT COUNT(*) AS cnt FROM personalia.careerhistory ch "
        "JOIN personalia.employee e ON e.employeeid = ch.employeeid "
        "JOIN personalia.individu i ON i.individuid = e.individuid "
        "LEFT JOIN personalia.workunit w ON w.workunitid = ch.workunitid "
        "LEFT JOIN personalia.position p ON p.positionid = ch.positionid" + where
    )
    total = (await fetch_one(count_sql, *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{_PLACEMENT_SELECT}{where} ORDER BY ch.effectivedate DESC, ch.careerhistoryid DESC "
        f"LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size,
    )
    return {"rows": rows, "pagination": pagination(page, page_size, total)}


async def list_employee_placements(
    employee_id: str, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> list[dict]:
    await employee_level(employee_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    return await fetch_all(
        f"{_PLACEMENT_SELECT} WHERE ch.employeeid = $1 ORDER BY ch.effectivedate DESC, ch.careerhistoryid DESC",
        employee_id.strip(),
    )


async def _placement_owner(conn: Any, career_history_id: int, scope_branch: str | None) -> dict:
    """Resolve karyawan pemilik entri (IDOR: di luar scope = 404) dan kunci baris karyawan."""
    row = await fetch_one(
        "SELECT employeeid AS employee_id, to_char(effectivedate, 'YYYY-MM-DD') AS effective_date "
        "FROM personalia.careerhistory WHERE careerhistoryid = $1",
        career_history_id, conn=conn,
    )
    if not row or not row["employee_id"]:
        raise not_found("Riwayat penempatan tidak ditemukan.")
    emp = await lock_employee(conn, row["employee_id"], scope_branch, require_active=False)
    return {**row, "employee": emp}


async def create_placement(employee_id: str, body: PlacementCreate, *, scope_branch: str | None) -> dict:
    wu, pos = body.work_unit_id.strip().upper(), body.position_id.strip().upper()
    async with transaction() as conn:
        emp = await lock_employee(conn, employee_id, scope_branch)
        combo = await fetch_one(
            "SELECT 1 AS x FROM personalia.workunitposition WHERE workunitid = $1 AND positionid = $2",
            wu, pos, conn=conn,
        )
        if not combo:
            raise invalid("Kombinasi unit kerja dan jabatan tidak terdaftar.")
        if emp["work_unit_id"] == wu and emp["position_id"] == pos:
            raise conflict("PLACEMENT_UNCHANGED", "Jabatan Dan Unit Kerja Tidak Berubah")
        last = await fetch_one(
            "SELECT MAX(effectivedate) AS last_date FROM personalia.careerhistory WHERE employeeid = $1",
            emp["employee_id"], conn=conn,
        )
        eff = to_ts(body.effective_date)
        if last and last["last_date"] and eff <= last["last_date"]:
            raise invalid("Tanggal efektif harus lebih baru dari penempatan terakhir.")
        new_id = await ids.next_id(conn, "careerhistory")
        await conn.execute(
            "INSERT INTO personalia.careerhistory (careerhistoryid, employeeid, workunitid, positionid, effectivedate) "
            "VALUES ($1, $2, $3, $4, $5)",
            new_id, emp["employee_id"], wu, pos, eff,
        )
        await conn.execute(
            "UPDATE personalia.employee SET careerhistoryid = $1, workunitid = $2, positionid = $3 "
            "WHERE employeeid = $4",
            new_id, wu, pos, emp["employee_id"],
        )
    return {"career_history_id": new_id}


async def update_placement(career_history_id: int, body: EffectiveDateBody, *, scope_branch: str | None) -> dict:
    async with transaction() as conn:
        owner = await _placement_owner(conn, career_history_id, scope_branch)
        prev = await fetch_one(
            "SELECT MAX(effectivedate) AS prev_date FROM personalia.careerhistory "
            "WHERE employeeid = $1 AND careerhistoryid < $2",
            owner["employee_id"], career_history_id, conn=conn,
        )
        eff = to_ts(body.effective_date)
        if prev and prev["prev_date"] and eff <= prev["prev_date"]:
            raise invalid("Tanggal efektif harus lebih baru dari penempatan sebelumnya.")
        await conn.execute(
            "UPDATE personalia.careerhistory SET effectivedate = $1 WHERE careerhistoryid = $2",
            eff, career_history_id,
        )
    return {"career_history_id": career_history_id}


async def delete_placement(career_history_id: int, *, scope_branch: str | None) -> dict:
    async with transaction() as conn:
        owner = await _placement_owner(conn, career_history_id, scope_branch)
        if owner["employee"]["career_history_id"] == career_history_id:
            raise conflict("ACTIVE_PLACEMENT", "Penempatan aktif tidak dapat dihapus.")
        await conn.execute("DELETE FROM personalia.careerhistory WHERE careerhistoryid = $1", career_history_id)
    return {"career_history_id": career_history_id}


# ── Grade ────────────────────────────────────────────────────────────────────

_GRADE_SELECT = (
    "SELECT rh.rankhistoryid AS rank_history_id, rh.employeeid AS employee_id, rh.rank AS rank, "
    "to_char(rh.rankeffectivedate, 'YYYY-MM-DD') AS effective_date, "
    "(rh.rankhistoryid = e.rankhistoryid) AS is_current "
    "FROM personalia.rankhistory rh JOIN personalia.employee e ON e.employeeid = rh.employeeid"
)


async def list_grades(
    employee_id: str, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> list[dict]:
    await employee_level(employee_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    return await fetch_all(
        f"{_GRADE_SELECT} WHERE rh.employeeid = $1 ORDER BY rh.rankeffectivedate DESC, rh.rankhistoryid DESC",
        employee_id.strip(),
    )


async def _grade_owner(conn: Any, rank_history_id: int, scope_branch: str | None) -> dict:
    row = await fetch_one(
        "SELECT employeeid AS employee_id FROM personalia.rankhistory WHERE rankhistoryid = $1",
        rank_history_id, conn=conn,
    )
    if not row or not row["employee_id"]:
        raise not_found("Riwayat grade tidak ditemukan.")
    emp = await lock_employee(conn, row["employee_id"], scope_branch, require_active=False)
    return {**row, "employee": emp}


async def create_grade(employee_id: str, body: GradeCreate, *, scope_branch: str | None) -> dict:
    async with transaction() as conn:
        emp = await lock_employee(conn, employee_id, scope_branch)
        if emp["rank"] is not None and emp["rank"] == body.rank:
            raise conflict("GRADE_UNCHANGED", "Grade tidak berubah dari grade saat ini.")
        last = await fetch_one(
            "SELECT MAX(rankeffectivedate) AS last_date FROM personalia.rankhistory WHERE employeeid = $1",
            emp["employee_id"], conn=conn,
        )
        eff = to_ts(body.effective_date)
        if last and last["last_date"] and eff <= last["last_date"]:
            raise invalid("Tanggal efektif harus lebih baru dari grade terakhir.")
        new_id = await ids.next_id(conn, "rankhistory")
        await conn.execute(
            "INSERT INTO personalia.rankhistory (rankhistoryid, employeeid, rank, rankeffectivedate) "
            "VALUES ($1, $2, $3, $4)",
            new_id, emp["employee_id"], body.rank, eff,
        )
        await conn.execute(
            "UPDATE personalia.employee SET rankhistoryid = $1, rank = $2 WHERE employeeid = $3",
            new_id, body.rank, emp["employee_id"],
        )
    return {"rank_history_id": new_id}


async def update_grade(rank_history_id: int, body: EffectiveDateBody, *, scope_branch: str | None) -> dict:
    async with transaction() as conn:
        owner = await _grade_owner(conn, rank_history_id, scope_branch)
        prev = await fetch_one(
            "SELECT MAX(rankeffectivedate) AS prev_date FROM personalia.rankhistory "
            "WHERE employeeid = $1 AND rankhistoryid < $2",
            owner["employee_id"], rank_history_id, conn=conn,
        )
        eff = to_ts(body.effective_date)
        if prev and prev["prev_date"] and eff <= prev["prev_date"]:
            raise invalid("Tanggal efektif harus lebih baru dari grade sebelumnya.")
        await conn.execute(
            "UPDATE personalia.rankhistory SET rankeffectivedate = $1 WHERE rankhistoryid = $2",
            eff, rank_history_id,
        )
    return {"rank_history_id": rank_history_id}


async def delete_grade(rank_history_id: int, *, scope_branch: str | None) -> dict:
    async with transaction() as conn:
        owner = await _grade_owner(conn, rank_history_id, scope_branch)
        if owner["employee"]["rank_history_id"] == rank_history_id:
            raise conflict("ACTIVE_GRADE", "Grade aktif tidak dapat dihapus.")
        await conn.execute("DELETE FROM personalia.rankhistory WHERE rankhistoryid = $1", rank_history_id)
    return {"rank_history_id": rank_history_id}


# ── Kontrak ──────────────────────────────────────────────────────────────────

async def list_contracts(
    employee_id: str, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None
) -> list[dict]:
    await employee_level(employee_id, scope_branch=scope_branch, pii_tier=pii_tier, viewer_user_id=viewer_user_id)
    return await fetch_all(
        "SELECT contractno AS contract_no, employeeid AS employee_id, "
        "to_char(initialcontractperiod, 'YYYY-MM-DD') AS start_date, "
        "to_char(endcontractperiod, 'YYYY-MM-DD') AS end_date, description "
        "FROM personalia.contracthistory WHERE employeeid = $1 "
        "ORDER BY initialcontractperiod DESC, contractno",
        employee_id.strip(),
    )


async def create_contract(employee_id: str, body: ContractCreate, *, scope_branch: str | None) -> dict:
    contract_no = body.contract_no.strip()
    if not _CONTRACT_NO_RE.fullmatch(contract_no):
        raise invalid("Nomor kontrak hanya boleh huruf, angka, '/', '.', '-' atau '_'.")
    if body.end_date < body.start_date:
        raise invalid("Tanggal akhir kontrak tidak boleh sebelum tanggal mulai.")
    async with transaction() as conn:
        emp = await lock_employee(conn, employee_id, scope_branch)
        if emp["employment_status"] != "K":
            raise conflict("NOT_CONTRACT_EMPLOYEE", "Hanya karyawan berstatus Kontrak yang dapat memiliki kontrak.")
        dup = await fetch_one(
            "SELECT 1 AS x FROM personalia.contracthistory WHERE upper(contractno) = upper($1)",
            contract_no, conn=conn,
        )
        if dup:
            raise conflict("DUPLICATE_CONTRACT_NO", "Nomor kontrak sudah digunakan.")
        try:
            await conn.execute(
                "INSERT INTO personalia.contracthistory "
                "(employeeid, contractno, initialcontractperiod, endcontractperiod, description) "
                "VALUES ($1, $2, $3, $4, $5)",
                emp["employee_id"], contract_no, to_ts(body.start_date), to_ts(body.end_date),
                (body.description or "").strip() or None,
            )
        except asyncpg.UniqueViolationError:
            raise conflict("DUPLICATE_CONTRACT_NO", "Nomor kontrak sudah digunakan.") from None
    return {"contract_no": contract_no}
