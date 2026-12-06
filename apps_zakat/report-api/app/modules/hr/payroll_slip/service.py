"""Baca slip gaji (`personalia.*`) untuk ekspor xlsx (Grup 7).

- Scope cabang via `individu.branchcode`; tier `self` hanya slip milik employee yang di-map `logincorporate`
  (fail-closed tanpa mapping). Lintas cabang / milik orang lain → None (404).
- `salaryitemhistory` selalu INNER JOIN `salaryhistory` (baris orphan legacy tak ikut).
- `accountno` hanya keluar ter-mask (`****1234`).
"""

from __future__ import annotations

from typing import Any

from app.shared.db import fetch_all, fetch_one

# Baris dummy ringkasan legacy (caption uipScheme) dibuang.
_DUMMY_NAMES = frozenset({"JUMLAH PENGHASILAN", "TOTAL PENDAPATAN"})


def mask_account(value: object) -> str | None:
    s = str(value or "").strip()
    if not s:
        return None
    return "****" + s[-4:]


async def _resolve_viewer_employee(viewer_user_id: str | None) -> str | None:
    login = (viewer_user_id or "").strip().upper()
    if not login:
        return None
    row = await fetch_one(
        "SELECT lc.employeeid AS employee_id FROM personalia.logincorporate lc "
        "WHERE upper(lc.login) = $1 LIMIT 1",
        login,
    )
    return row["employee_id"] if row else None


def split_items(items: list[dict]) -> tuple[list[dict], list[dict], dict[str, float]]:
    """Pisah pendapatan (M, M;P) & potongan (P, M;P); item `M;P` masuk keduanya; dummy dibuang."""
    income: list[dict] = []
    deduction: list[dict] = []
    for it in items:
        name = str(it.get("item_name") or "").strip()
        if name.upper() in _DUMMY_NAMES:
            continue
        direction = str(it.get("direction") or "").strip().upper()
        if "M" in direction:
            income.append(it)
        if "P" in direction:
            deduction.append(it)
    gross = float(sum(float(i.get("item_value") or 0) for i in income))
    ded = float(sum(float(i.get("item_value") or 0) for i in deduction))
    return income, deduction, {"gross_total": gross, "deduction_total": ded}


async def get_slip(
    slip_id: int, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict | None:
    sql = (
        "SELECT sh.salaryhistoryid AS salary_history_id, sh.employeeid AS employee_id, "
        "i.individuname AS employee_name, sh.workunit AS work_unit, sh.position AS position, "
        "sh.monthperiod AS month_period, sh.yearperiod AS year_period, "
        "ss.salaryschemename AS scheme_name, sh.salaryvalue AS net_salary, "
        "CAST(sh.salaryreceiveddate AS VARCHAR) AS received_date, sh.description AS description, "
        "i.branchcode AS branch_code, i.accountno AS account_no "
        "FROM personalia.salaryhistory sh "
        "JOIN personalia.employee e ON e.employeeid = sh.employeeid "
        "JOIN personalia.individu i ON i.individuid = e.individuid "
        "LEFT JOIN personalia.salaryscheme ss ON ss.salaryschemeid = sh.salaryschemeid "
        "WHERE sh.salaryhistoryid = $1"
    )
    params: list[Any] = [slip_id]
    if scope_branch:
        params.append(scope_branch)
        sql += f" AND i.branchcode = ${len(params)}"
    row = await fetch_one(sql, *params)
    if not row:
        return None
    if pii_tier != "full":
        viewer_emp = await _resolve_viewer_employee(viewer_user_id)
        if viewer_emp is None or row["employee_id"] != viewer_emp:
            return None
    items = await fetch_all(
        "SELECT sih.salaryitemschemeid AS salary_item_scheme_id, sis.salaryitemschemename AS item_name, "
        "sih.description AS direction, sih.salaryitemvalue AS item_value "
        "FROM personalia.salaryitemhistory sih "
        "INNER JOIN personalia.salaryhistory sh ON sh.salaryhistoryid = sih.salaryhistoryid "
        "LEFT JOIN personalia.salaryitemscheme sis ON sis.salaryitemschemeid = sih.salaryitemschemeid "
        "WHERE sih.salaryhistoryid = $1 ORDER BY sih.salaryitemid ASC",
        slip_id,
    )
    income, deduction, totals = split_items(items)
    totals["net_salary"] = float(row["net_salary"] or 0)
    account_no = row.pop("account_no", None)
    return {
        **row,
        "account_no_masked": mask_account(account_no),
        "income_items": income,
        "deduction_items": deduction,
        "totals": totals,
    }
