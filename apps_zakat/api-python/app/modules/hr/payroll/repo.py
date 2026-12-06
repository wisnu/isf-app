"""Query SQL penggajian. 100% parameter `$n`; nama kolom/alias dari konstanta kode (bukan input user).

`salaryitemhistory` SELALU `INNER JOIN salaryhistory` (12 baris orphan legacy di dev tidak ikut terhitung).
`personalia.individu` diproyeksikan kolom eksplisit (tanpa `SELECT *`); `accountno` hanya di-mask pada detail.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.shared.db import fetch_all, fetch_one

# ── Master: grup, item, skema, variabel ───────────────────────────────────────

GROUP_SELECT = (
    "SELECT g.parametergroupid AS parameter_group_id, g.description AS description "
    "FROM personalia.salaryitemparametergroup g WHERE TRUE"
)

ITEM_SELECT = (
    "SELECT p.salaryitemparameterid AS parameter_id, p.parametername AS parameter_name, "
    "p.description AS description, p.parametergroupid AS parameter_group_id, "
    "p.salaryitemtypedefault AS item_type, p.itemvaluedefault AS default_value, "
    "p.salaryitemperiod AS period, p.formuladefault AS default_formula, p.isactive AS is_active "
    "FROM personalia.salaryitemparameter p WHERE TRUE"
)

SCHEME_SELECT = (
    "SELECT s.salaryschemeid AS scheme_id, s.salaryschemename AS scheme_name, s.positionid AS position_id, "
    "pos.description AS position_name, s.isactive AS is_active, "
    "(SELECT COUNT(*) FROM personalia.salaryitemscheme x WHERE x.salaryschemeid = s.salaryschemeid) AS item_count "
    "FROM personalia.salaryscheme s LEFT JOIN personalia.position pos ON pos.positionid = s.positionid WHERE TRUE"
)

SCHEME_ITEMS_SQL = (
    "SELECT salaryitemschemeid AS item_id, salaryitemschemename AS item_name, description AS description, "
    "salaryitemtype AS item_type, itemvalue AS item_value, formula AS formula, isactive AS is_active "
    "FROM personalia.salaryitemscheme WHERE salaryschemeid = $1 ORDER BY salaryitemschemeid"
)

VARIABLE_SQL = (
    "SELECT kode_parameter AS code, nilai_parameter AS value, deskripsi AS description "
    "FROM personalia.parameterglobal WHERE tipe_parameter = 'G' ORDER BY kode_parameter"
)


# ── Slip ──────────────────────────────────────────────────────────────────────

SLIP_FROM = (
    "FROM personalia.salaryhistory sh "
    "JOIN personalia.employee e ON e.employeeid = sh.employeeid "
    "JOIN personalia.individu i ON i.individuid = e.individuid "
    "LEFT JOIN personalia.salaryscheme ss ON ss.salaryschemeid = sh.salaryschemeid "
    "LEFT JOIN personalia.workunit wu ON wu.workunitid = sh.workunit "
    "LEFT JOIN personalia.position po ON po.positionid = sh.position "
    "WHERE TRUE"
)

SLIP_LIST_COLS = (
    "sh.salaryhistoryid AS salary_history_id, sh.employeeid AS employee_id, i.individuname AS employee_name, "
    "COALESCE(wu.description, sh.workunit) AS work_unit, COALESCE(po.description, sh.position) AS position, "
    "sh.monthperiod AS month_period, CAST(sh.yearperiod AS INTEGER) AS year_period, "
    "ss.salaryschemename AS scheme_name, sh.salaryvalue AS net_salary, "
    "to_char(sh.salaryreceiveddate, 'YYYY-MM-DD') AS received_date"
)

SLIP_DETAIL_COLS = (
    f"{SLIP_LIST_COLS}, sh.description AS description, i.branchcode AS branch_code, i.accountno AS account_no_raw, "
    "sh.created_by AS created_by, sh.approved_by AS approved_by"
)

SLIP_ITEMS_SQL = (
    "SELECT ih.salaryitemschemeid AS salary_item_scheme_id, sis.salaryitemschemename AS item_name, "
    "ih.description AS direction, ih.salaryitemvalue AS item_value "
    "FROM personalia.salaryitemhistory ih "
    "JOIN personalia.salaryhistory sh ON sh.salaryhistoryid = ih.salaryhistoryid "
    "JOIN personalia.salaryitemscheme sis ON sis.salaryitemschemeid = ih.salaryitemschemeid "
    "WHERE ih.salaryhistoryid = $1 ORDER BY ih.salaryitemid"
)

# Kolom yang boleh diurutkan di list slip (whitelist konstan).
SLIP_ORDER = (
    "CAST(sh.yearperiod AS INTEGER) DESC, sh.monthperiod DESC, i.individuname ASC, sh.salaryhistoryid DESC"
)

EMPLOYEE_PAYROLL_SQL = (
    "SELECT e.employeeid AS employee_id, i.individuname AS employee_name, e.positionid AS position_id, "
    "e.workunitid AS work_unit_id, e.isactive AS is_active, e.basicsalary AS basic_salary, e.rank AS rank, "
    "e.employeestatus AS employment_status, e.employeeentrydate AS entry_date, i.marital AS marital, "
    "i.branchcode AS branch_code "
    "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
    "WHERE upper(e.employeeid) = $1"
)

ATTENDANCE_AGG_SQL = (
    "SELECT COUNT(*) FILTER (WHERE attendancestatus = 'H') AS he, "
    "COUNT(*) FILTER (WHERE attendancestatus IN ('H', 'T')) AS hte, "
    "COALESCE(SUM(overtime1), 0) AS ot1, COALESCE(SUM(overtime2), 0) AS ot2, "
    "COALESCE(SUM(overtime3), 0) AS ot3, COALESCE(SUM(overtime4), 0) AS ot4, "
    "COALESCE(SUM(overtime5), 0) AS ot5, COALESCE(SUM(totalovertime), 0) AS ott, "
    "COUNT(*) FILTER (WHERE returntime IS NOT NULL AND EXTRACT(HOUR FROM returntime) >= 20) AS uml "
    "FROM personalia.attendance "
    "WHERE employeeid = $1 AND attendancedate >= $2 AND attendancedate < $3"
)

ACTIVE_SCHEME_ITEMS_SQL = (
    "SELECT salaryitemschemeid AS item_id, salaryitemschemename AS item_name, description AS direction, "
    "itemvalue AS item_value, formula AS formula, isactive AS is_active "
    "FROM personalia.salaryitemscheme WHERE salaryschemeid = $1 AND isactive = 'T' ORDER BY salaryitemschemeid"
)


async def get_employee_for_payroll(
    conn: Any, employee_id: str, scope_branch: str | None, *, for_update: bool = False
) -> dict | None:
    sql = EMPLOYEE_PAYROLL_SQL
    params: list[Any] = [(employee_id or "").strip().upper()]
    if scope_branch:
        params.append(scope_branch)
        sql += f" AND i.branchcode = ${len(params)}"
    if for_update:
        sql += " FOR UPDATE OF e"
    return await fetch_one(sql, *params, conn=conn)


async def attendance_aggregate(conn: Any, employee_id: str, start: datetime, end_exclusive: datetime) -> dict:
    row = await fetch_one(ATTENDANCE_AGG_SQL, employee_id, start, end_exclusive, conn=conn)
    return row or {}


async def get_scheme(conn: Any, scheme_id: int) -> dict | None:
    return await fetch_one(
        "SELECT salaryschemeid AS scheme_id, salaryschemename AS scheme_name, positionid AS position_id, "
        "isactive AS is_active FROM personalia.salaryscheme WHERE salaryschemeid = $1",
        scheme_id, conn=conn,
    )


async def active_scheme_items(conn: Any, scheme_id: int) -> list[dict]:
    return await fetch_all(ACTIVE_SCHEME_ITEMS_SQL, scheme_id, conn=conn)


async def scheme_items_all(conn: Any, scheme_id: int) -> list[dict]:
    return await fetch_all(
        "SELECT salaryitemschemeid AS item_id, salaryitemschemename AS item_name, description AS direction, "
        "isactive AS is_active FROM personalia.salaryitemscheme WHERE salaryschemeid = $1",
        scheme_id, conn=conn,
    )
