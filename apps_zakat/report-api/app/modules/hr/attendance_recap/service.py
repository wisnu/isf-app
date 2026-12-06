"""Query agregat rekap absensi per karyawan dari `dwh.v_hr_attendance_recap`.

Aturan:
- Rentang tanggal `date_from`..`date_to` wajib, inklusif, maksimal `MAX_RANGE_DAYS` hari.
- Scope cabang (`scope_branch`, di-inject BFF dari session) dan filter `branch_code` di-AND-kan;
  bila keduanya berbeda hasilnya kosong (fail-closed).
- Semua nilai user lewat parameter `$n`; tidak ada nilai user di string SQL.
- Tanpa nominal rupiah: hanya jumlah hari per status dan jam lembur.
- Bug legacy `Tanpa_Keterangan` (alias ganda di `fLapRekapAbsensi`) diperbaiki: `absent_count`
  hanya menghitung status `'A'`, `ineffective_count` hanya status `'T'`.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from app.shared.db import fetch_all_dwh, fetch_one_dwh, ping_dwh

CAP = 50_000
MAX_RANGE_DAYS = 366

_AGG_COLS = """
    employee_id,
    MAX(employee_name) AS full_name,
    MAX(work_unit_id) AS work_unit_id,
    MAX(work_unit_name) AS work_unit_name,
    MAX(position_name) AS position_name,
    MAX(branch_code) AS branch_code,
    SUM(CASE WHEN attendance_status = 'H' THEN 1 ELSE 0 END) AS present_count,
    SUM(CASE WHEN attendance_status = 'C' THEN 1 ELSE 0 END) AS leave_count,
    SUM(CASE WHEN attendance_status = 'I' THEN 1 ELSE 0 END) AS permit_count,
    SUM(CASE WHEN attendance_status = 'S' THEN 1 ELSE 0 END) AS sick_count,
    SUM(CASE WHEN attendance_status = 'T' THEN 1 ELSE 0 END) AS ineffective_count,
    SUM(CASE WHEN attendance_status = 'A' THEN 1 ELSE 0 END) AS absent_count,
    CAST(COALESCE(SUM(total_overtime), 0) AS FLOAT8) AS total_overtime_hours,
    COUNT(*) AS total_days
"""

_GROUP_ORDER = """
GROUP BY employee_id
ORDER BY MAX(work_unit_name) ASC NULLS LAST, MAX(employee_name) ASC, employee_id ASC
"""


def _parse_date(value: str | None, field: str) -> date:
    if not value or not value.strip():
        raise ValueError(f"Tanggal {field} wajib diisi")
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError(f"Format tanggal {field} tidak valid (YYYY-MM-DD)") from exc


def _build_where(
    *,
    date_from: str | None,
    date_to: str | None,
    branch_code: str | None,
    scope_branch: str | None,
    work_unit_id: str | None,
    employee_id: str | None,
) -> tuple[str, list[Any]]:
    df = _parse_date(date_from, "awal")
    dt = _parse_date(date_to, "akhir")
    if df > dt:
        raise ValueError("Tanggal awal tidak boleh lebih besar dari tanggal akhir")
    if (dt - df).days + 1 > MAX_RANGE_DAYS:
        raise ValueError(f"Rentang tanggal maksimal {MAX_RANGE_DAYS} hari")

    params: list[Any] = [df, dt]
    conds = ["attendance_date BETWEEN $1 AND $2"]

    if scope_branch and scope_branch.strip():
        params.append(scope_branch.strip().upper())
        conds.append(f"branch_code = ${len(params)}")
    if branch_code and branch_code.strip():
        params.append(branch_code.strip().upper())
        conds.append(f"branch_code = ${len(params)}")
    if work_unit_id and work_unit_id.strip():
        params.append(work_unit_id.strip())
        conds.append(f"work_unit_id = ${len(params)}")
    if employee_id and employee_id.strip():
        params.append(employee_id.strip())
        conds.append(f"employee_id = ${len(params)}")

    return "WHERE " + " AND ".join(conds), params


def _rows_to_dicts(rows: list[Any]) -> list[dict]:
    return [dict(r) for r in rows]


async def list_attendance_recap(
    *,
    date_from: str | None,
    date_to: str | None,
    branch_code: str | None = None,
    scope_branch: str | None = None,
    work_unit_id: str | None = None,
    employee_id: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> dict | None:
    where, params = _build_where(
        date_from=date_from, date_to=date_to, branch_code=branch_code,
        scope_branch=scope_branch, work_unit_id=work_unit_id, employee_id=employee_id,
    )
    if not await ping_dwh():
        return None
    count_row = await fetch_one_dwh(
        f"SELECT COUNT(*) AS total FROM (SELECT 1 FROM dwh.v_hr_attendance_recap {where} GROUP BY employee_id) t",
        *params,
    )
    total = int(count_row["total"]) if count_row else 0
    offset = (page - 1) * page_size
    rows = await fetch_all_dwh(
        f"SELECT {_AGG_COLS} FROM dwh.v_hr_attendance_recap {where} {_GROUP_ORDER} "
        f"LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}",
        *params, page_size, offset,
    )
    return {
        "rows": _rows_to_dicts(rows),
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": -(-total // page_size) if total else 0,
        },
    }


async def export_attendance_recap_rows(
    *,
    date_from: str | None,
    date_to: str | None,
    branch_code: str | None = None,
    scope_branch: str | None = None,
    work_unit_id: str | None = None,
    employee_id: str | None = None,
) -> list[dict] | None:
    where, params = _build_where(
        date_from=date_from, date_to=date_to, branch_code=branch_code,
        scope_branch=scope_branch, work_unit_id=work_unit_id, employee_id=employee_id,
    )
    if not await ping_dwh():
        return None
    rows = await fetch_all_dwh(
        f"SELECT {_AGG_COLS} FROM dwh.v_hr_attendance_recap {where} {_GROUP_ORDER} LIMIT {CAP}",
        *params,
    )
    return _rows_to_dicts(rows)
