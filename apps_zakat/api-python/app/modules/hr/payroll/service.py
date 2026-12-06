"""Layanan BACA + kalkulasi slip penggajian (`hr/payroll`).

TIDAK ada fungsi tulis parameter/slip langsung di sini: penulisan hanya lewat dispatcher otorisasi
(`authorization.py`). Modul ini juga menyediakan kalkulasi slip yang dipakai guard, dispatcher & preview.
Logging: tidak pernah mencetak nominal gaji / rekening / rincian komponen.
"""

from __future__ import annotations

import calendar
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.modules.hr import access
from app.modules.hr.common import like_pattern, pagination
from app.modules.hr.errors import invalid, not_found
from app.modules.hr.payroll import formula as fx
from app.modules.hr.payroll import repo
from app.modules.hr.payroll.schema import CalculatePreviewBody, payroll_tier
from app.shared.db import fetch_all, fetch_one, transaction
from app.shared.scope import add_branch_filter

_CENT = Decimal("0.01")


# ── util ──────────────────────────────────────────────────────────────────────

def money(value: Any) -> Decimal:
    return Decimal(str(value if value is not None else 0)).quantize(_CENT, rounding=ROUND_HALF_UP)


def mask_account(account_no: str | None) -> str | None:
    if not account_no:
        return None
    digits = str(account_no).strip()
    return "****" + digits[-4:] if len(digits) >= 4 else "****"


def split_items(items: list[dict]) -> tuple[list[dict], list[dict], dict[str, float]]:
    """Pecah item ke pendapatan/potongan. `M;P` masuk KEDUANYA; item nonaktif tidak dihitung ke total.

    Item dummy ringkasan (tanpa `salary_item_scheme_id`) tidak pernah sampai ke sini (dibuang di kanonikalisasi).
    """
    income, deduction = [], []
    gross, ded = Decimal(0), Decimal(0)
    for it in items:
        direction = it.get("direction") or ""
        active = it.get("is_active", "T") == "T"
        if "M" in direction:
            income.append(it)
            if active:
                gross += money(it["item_value"])
        if "P" in direction:
            deduction.append(it)
            if active:
                ded += money(it["item_value"])
    totals = {
        "gross_total": float(gross), "deduction_total": float(ded), "net_salary": float(gross - ded),
    }
    return income, deduction, totals


def period_bounds(year: int, month: int) -> tuple[datetime, datetime]:
    start = datetime.combine(date(year, month, 1), time.min)
    ny, nm = (year + 1, 1) if month == 12 else (year, month + 1)
    return start, datetime.combine(date(ny, nm, 1), time.min)


def _tenure_months(entry: datetime | date | None, year: int, month: int) -> int:
    """`int(hari masa kerja / 30)` pada tanggal 10 bulan slip (parity legacy); tidak negatif."""
    if entry is None:
        return 0
    entry_date = entry.date() if isinstance(entry, datetime) else entry
    days = (date(year, month, 10) - entry_date).days
    return max(0, int(days / 30))


async def load_variables(conn: Any, emp: dict, month: int, year: int) -> dict[str, Any]:
    """Variabel formula (parity `ParameterPenggajian`). `Cuti`/`reimburse`/`PLAFOND` tetap nonaktif."""
    start, end = period_bounds(year, month)
    att = await repo.attendance_aggregate(conn, emp["employee_id"], start, end)
    mk_raw = _tenure_months(emp.get("entry_date"), year, month)
    return {
        "GP": float(emp.get("basic_salary") or 0),
        "bk": float(mk_raw),
        "tk": float(mk_raw // 12),
        "mk": float(min(mk_raw, 12)),
        "HE": float(att.get("he") or 0), "HTE": float(att.get("hte") or 0),
        "Rk": float(emp.get("rank") or 1),
        "OT1": float(att.get("ot1") or 0), "OT2": float(att.get("ot2") or 0),
        "OT3": float(att.get("ot3") or 0), "OT4": float(att.get("ot4") or 0),
        "OT5": float(att.get("ot5") or 0), "OTT": float(att.get("ott") or 0),
        "UML": float(att.get("uml") or 0),
        "SPK": (emp.get("marital") or "").strip(),
        "KS": (emp.get("employment_status") or "").strip(),
        "JBT": (emp.get("position_id") or "").strip(),
    }


def compute_item_value(item: dict, variables: dict[str, Any]) -> float:
    """Formula (bila ada) → nilai bulat; selain itu `item_value`. Negatif/tak finite → ValueError."""
    f = (item.get("formula") or "").strip()
    try:
        value = float(fx.evaluate(f, variables)) if f else float(item.get("item_value") or 0)
    except fx.FormulaError as e:
        raise ValueError(f"Rumus item '{item.get('item_name')}' gagal dihitung: {e}") from None
    if value < 0:
        raise ValueError(f"Nilai item '{item.get('item_name')}' bernilai negatif.")
    return value


async def require_payroll_employee(
    conn: Any, employee_id: str, scope_branch: str | None, *, for_update: bool = False
) -> dict:
    emp = await repo.get_employee_for_payroll(conn, employee_id, scope_branch, for_update=for_update)
    if not emp:
        raise not_found("Karyawan tidak ditemukan.")
    if emp["is_active"] != "T":
        raise invalid("Karyawan tidak aktif.")
    return emp


async def require_scheme_for(conn: Any, scheme_id: int, emp: dict) -> dict:
    scheme = await repo.get_scheme(conn, scheme_id)
    if not scheme or scheme["is_active"] != "T":
        raise not_found("Rencana gaji tidak ditemukan atau tidak aktif.")
    if (scheme["position_id"] or "").upper() != (emp["position_id"] or "").upper():
        raise invalid("Rencana gaji tidak sesuai dengan jabatan karyawan.")
    return scheme


async def compute_scheme_items(
    conn: Any, emp: dict, scheme_id: int, month: int, year: int
) -> tuple[list[dict], dict[str, Any]]:
    variables = await load_variables(conn, emp, month, year)
    rows = await repo.active_scheme_items(conn, scheme_id)
    items = []
    for r in rows:
        items.append({
            "salary_item_scheme_id": int(r["item_id"]),
            "item_name": r["item_name"],
            "direction": r["direction"],
            "item_value": compute_item_value(r, variables),
            "is_active": "T",
        })
    return items, variables


# ── Master (baca) ─────────────────────────────────────────────────────────────

def _paged(rows: list[dict], total: int, page: int, page_size: int) -> dict[str, Any]:
    return {"rows": rows, "pagination": pagination(page, page_size, total)}


def _flag(value: str | None, label: str, allowed: tuple[str, ...]) -> str | None:
    if value is None or not value.strip():
        return None
    v = value.strip().upper()
    if v not in allowed:
        raise invalid(f"{label} tidak valid.")
    return v


async def list_parameter_groups(*, search: str | None, page: int, page_size: int) -> dict[str, Any]:
    where, params = "", []
    if search and search.strip():
        params.append(like_pattern(search))
        where = f" AND (g.parametergroupid ILIKE ${len(params)} OR g.description ILIKE ${len(params)})"
    total = (await fetch_one(
        f"SELECT COUNT(*) AS cnt FROM personalia.salaryitemparametergroup g WHERE TRUE{where}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{repo.GROUP_SELECT}{where} ORDER BY g.parametergroupid LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size,
    )
    return _paged(rows, total, page, page_size)


async def list_parameters(
    *, search: str | None, group_id: str | None, is_active: str | None, period: str | None,
    page: int, page_size: int,
) -> dict[str, Any]:
    active = _flag(is_active, "is_active", ("T", "F"))
    per = _flag(period, "period", ("H", "B", "I"))
    where, params = "", []
    if search and search.strip():
        params.append(like_pattern(search))
        where += f" AND (p.parametername ILIKE ${len(params)} OR p.description ILIKE ${len(params)})"
    for value, col in ((group_id.strip() if group_id else None, "p.parametergroupid"), (active, "p.isactive"),
                       (per, "p.salaryitemperiod")):
        if value:
            params.append(value)
            where += f" AND {col} = ${len(params)}"
    total = (await fetch_one(
        f"SELECT COUNT(*) AS cnt FROM personalia.salaryitemparameter p WHERE TRUE{where}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{repo.ITEM_SELECT}{where} ORDER BY p.parametergroupid, p.salaryitemparameterid "
        f"LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size,
    )
    return _paged(rows, total, page, page_size)


async def list_schemes(
    *, search: str | None, position_id: str | None, is_active: str | None, page: int, page_size: int,
) -> dict[str, Any]:
    active = _flag(is_active, "is_active", ("T", "F"))
    where, params = "", []
    if search and search.strip():
        params.append(like_pattern(search))
        where += f" AND s.salaryschemename ILIKE ${len(params)}"
    for value, col in ((position_id.strip().upper() if position_id and position_id.strip() else None,
                        "s.positionid"), (active, "s.isactive")):
        if value:
            params.append(value)
            where += f" AND {col} = ${len(params)}"
    total = (await fetch_one(
        f"SELECT COUNT(*) AS cnt FROM personalia.salaryscheme s WHERE TRUE{where}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"{repo.SCHEME_SELECT}{where} ORDER BY s.salaryschemename, s.salaryschemeid LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size,
    )
    return _paged(rows, total, page, page_size)


async def get_scheme_detail(scheme_id: int) -> dict[str, Any]:
    row = await fetch_one(f"{repo.SCHEME_SELECT} AND s.salaryschemeid = $1", scheme_id)
    if not row:
        raise not_found("Rencana gaji tidak ditemukan.")
    row["items"] = await fetch_all(repo.SCHEME_ITEMS_SQL, scheme_id)
    return row


async def list_variables() -> list[dict]:
    return await fetch_all(repo.VARIABLE_SQL)


# ── Lookup & preview slip ─────────────────────────────────────────────────────

async def lookup_employees(
    *, search: str | None, scope_branch: str | None, pii_tier: str, limit: int = 50,
) -> list[dict]:
    """Karyawan aktif untuk form slip — TANPA `basic_salary`/`account_no`. Tier non-full → kosong."""
    if payroll_tier(pii_tier) != "full":
        return []
    sql = (
        "SELECT e.employeeid AS employee_id, i.individuname AS full_name, e.positionid AS position_id, "
        "e.workunitid AS work_unit_id, to_char(e.employeeentrydate, 'YYYY-MM-DD') AS entry_date "
        "FROM personalia.employee e JOIN personalia.individu i ON i.individuid = e.individuid "
        "WHERE e.isactive = 'T'"
    )
    params: list[Any] = []
    if search and search.strip():
        params.append(like_pattern(search))
        sql += f" AND (e.employeeid ILIKE ${len(params)} OR i.individuname ILIKE ${len(params)})"
    sql, params = add_branch_filter(sql, params, "i.branchcode", scope_branch)
    params.append(limit)
    return await fetch_all(f"{sql} ORDER BY i.individuname, e.employeeid LIMIT ${len(params)}", *params)


async def lookup_schemes(*, position_id: str | None) -> list[dict]:
    sql = (
        "SELECT s.salaryschemeid AS scheme_id, s.salaryschemename AS scheme_name, s.positionid AS position_id "
        "FROM personalia.salaryscheme s WHERE s.isactive = 'T'"
    )
    params: list[Any] = []
    if position_id and position_id.strip():
        params.append(position_id.strip().upper())
        sql += f" AND s.positionid = ${len(params)}"
    return await fetch_all(f"{sql} ORDER BY s.salaryschemename, s.salaryschemeid", *params)


def _check_period(year: int, month: int) -> None:
    if not (1 <= month <= 12):
        raise invalid("Bulan periode tidak valid.")
    if year < 2000 or year > date.today().year + 1:
        raise invalid("Tahun periode tidak valid.")
    calendar.monthrange(year, month)


async def calculate_preview(
    body: CalculatePreviewBody, *, scope_branch: str | None, pii_tier: str,
) -> dict[str, Any]:
    if payroll_tier(pii_tier) != "full":
        raise not_found("Karyawan tidak ditemukan.")
    _check_period(body.year_period, body.month_period)
    async with transaction() as conn:  # read-only; satu koneksi agar snapshot konsisten
        emp = await require_payroll_employee(conn, body.employee_id, scope_branch)
        await require_scheme_for(conn, body.salary_scheme_id, emp)
        items, variables = await compute_scheme_items(
            conn, emp, body.salary_scheme_id, body.month_period, body.year_period)
    income, deduction, totals = split_items(items)
    return {"income_items": income, "deduction_items": deduction, "totals": totals, "variables": variables}


# ── Slip (baca) ───────────────────────────────────────────────────────────────

async def _slip_visibility(base: str, params: list[Any], scope_branch: str | None, pii_tier: str, viewer: str | None):
    base, params = add_branch_filter(base, params, "i.branchcode", scope_branch)
    base += await access.visibility_clause(payroll_tier(pii_tier), viewer, params, "e")
    return base, params


async def list_slips(
    *, search: str | None, month: int | None, year: int | None, branch_code: str | None,
    page: int, page_size: int, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict[str, Any]:
    base, params = repo.SLIP_FROM, []
    if search and search.strip():
        params.append(like_pattern(search))
        base += f" AND (sh.employeeid ILIKE ${len(params)} OR i.individuname ILIKE ${len(params)})"
    if month is not None:
        if not 1 <= month <= 12:
            raise invalid("Bulan tidak valid.")
        params.append(month)
        base += f" AND sh.monthperiod = ${len(params)}"
    if year is not None:
        params.append(str(year))
        base += f" AND sh.yearperiod = ${len(params)}"
    if branch_code and branch_code.strip():
        params.append(branch_code.strip())
        base += f" AND i.branchcode = ${len(params)}"
    base, params = await _slip_visibility(base, params, scope_branch, pii_tier, viewer_user_id)
    total = (await fetch_one(f"SELECT COUNT(*) AS cnt {base}", *params))["cnt"]
    n = len(params)
    rows = await fetch_all(
        f"SELECT {repo.SLIP_LIST_COLS} {base} ORDER BY {repo.SLIP_ORDER} LIMIT ${n + 1} OFFSET ${n + 2}",
        *params, page_size, (page - 1) * page_size,
    )
    return _paged(rows, total, page, page_size)


async def get_slip(
    salary_history_id: int, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict[str, Any]:
    base, params = f"{repo.SLIP_FROM} AND sh.salaryhistoryid = $1", [salary_history_id]
    base, params = await _slip_visibility(base, params, scope_branch, pii_tier, viewer_user_id)
    row = await fetch_one(f"SELECT {repo.SLIP_DETAIL_COLS} {base}", *params)
    if not row:
        raise not_found("Slip gaji tidak ditemukan.")  # lintas cabang / milik orang lain = 404 (IDOR)
    items = await fetch_all(repo.SLIP_ITEMS_SQL, salary_history_id)
    items = [{**it, "is_active": "T"} for it in items]
    income, deduction, totals = split_items(items)
    for lst in (income, deduction):
        for it in lst:
            it.pop("is_active", None)
    account = row.pop("account_no_raw", None)
    row["account_no_masked"] = mask_account(account)
    row["income_items"], row["deduction_items"], row["totals"] = income, deduction, totals
    return row
