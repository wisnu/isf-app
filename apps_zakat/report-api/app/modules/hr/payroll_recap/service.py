"""Query rekap gaji karyawan dari `dwh.v_hr_payroll_recap` (Grup 7). Tanpa `identitynumber`/`accountno`.

Scope cabang (`branch`) di-resolve BFF dari session (single-branch dikunci). Semua filter via parameter `$n`.
"""

from __future__ import annotations

from typing import Any

from app.shared.db import fetch_all_dwh, fetch_one_dwh, ping_dwh

CAP = 50_000

# Kolom nominal (urutan = urutan kolom laporan). Hanya kolom view non-rahasia.
AMOUNT_COLS: tuple[str, ...] = (
    "basic_salary", "attendance_allowance", "dplk_allowance", "phone_allowance", "overtime_pay",
    "meal_allowance", "jamsostek_allowance", "other_income", "gross_salary", "dplk_deduction",
    "jamsostek_deduction", "qardhul_hasan_deduction", "tax_deduction", "other_deduction",
    "total_deduction", "net_salary",
)
_TEXT_COLS = (
    "salary_history_id", "employee_id", "employee_name", "position_name", "work_unit_name",
    "branch_code", "branch_name", "month_period", "year_period",
)
_SELECT_COLS = ", ".join((*_TEXT_COLS, *AMOUNT_COLS))
_SUMMARY_COLS = ", ".join(f"COALESCE(SUM({c}), 0) AS {c}" for c in AMOUNT_COLS)
_ORDER_BY = "ORDER BY work_unit_name ASC NULLS LAST, employee_name ASC, salary_history_id ASC"


def _build_where(
    month: int, year: int, branch: str | None, work_unit: str | None,
) -> tuple[str, list[Any]]:
    if not 1 <= int(month) <= 12:
        raise ValueError("Bulan tidak valid")
    if not 2000 <= int(year) <= 2100:
        raise ValueError("Tahun tidak valid")
    # Tipe kolom periode di view bisa int/varchar (legacy `yearperiod` varchar) → bandingkan sebagai teks.
    params: list[Any] = [str(int(month)), str(int(year))]
    conds = ["CAST(month_period AS VARCHAR) = $1", "CAST(year_period AS VARCHAR) = $2"]
    if branch and branch.strip():
        params.append(branch.strip().upper())
        conds.append(f"branch_code = ${len(params)}")
    if work_unit and work_unit.strip():
        params.append(work_unit.strip())
        conds.append(f"work_unit_id = ${len(params)}")
    return "WHERE " + " AND ".join(conds), params


def sum_rows(rows: list[dict]) -> dict[str, float]:
    """Total per kolom nominal (dipakai ekspor; halaman JSON memakai SUM SQL atas seluruh hasil)."""
    return {c: float(sum(float(r.get(c) or 0) for r in rows)) for c in AMOUNT_COLS}


async def list_recap(
    *, month: int, year: int, branch: str | None = None, work_unit: str | None = None,
    page: int = 1, page_size: int = 25,
) -> dict | None:
    if not await ping_dwh():
        return None
    where, params = _build_where(month, year, branch, work_unit)
    agg = await fetch_one_dwh(
        f"SELECT COUNT(*) AS total, {_SUMMARY_COLS} FROM dwh.v_hr_payroll_recap {where}", *params,
    )
    total = int(agg["total"]) if agg else 0
    summary = {c: float((agg or {}).get(c) or 0) for c in AMOUNT_COLS}
    offset = (page - 1) * page_size
    rows = await fetch_all_dwh(
        f"SELECT {_SELECT_COLS} FROM dwh.v_hr_payroll_recap {where} {_ORDER_BY} "
        f"LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}",
        *params, page_size, offset,
    )
    return {
        "rows": rows,
        "summary": summary,
        "pagination": {
            "page": page, "page_size": page_size, "total": total,
            "total_pages": -(-total // page_size) if total else 0,
        },
    }


async def export_rows(
    *, month: int, year: int, branch: str | None = None, work_unit: str | None = None,
) -> list[dict] | None:
    if not await ping_dwh():
        return None
    where, params = _build_where(month, year, branch, work_unit)
    return await fetch_all_dwh(
        f"SELECT {_SELECT_COLS} FROM dwh.v_hr_payroll_recap {where} {_ORDER_BY} LIMIT {CAP}", *params,
    )
