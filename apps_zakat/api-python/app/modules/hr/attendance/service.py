"""Kehadiran: absen mandiri, absensi manual HRD, daftar & rekap, import Excel (preview → commit).

Aturan utama:
  - Identitas pelaku (`viewer_user_id`) selalu dari session BFF; karyawan (STAFF) dipetakan lewat
    `personalia.logincorporate` (`access.resolve_viewer_employee`). Belum terhubung → 403 EMPLOYEE_NOT_LINKED.
  - Absen mandiri: jam & tanggal dari server (LOCALTIMESTAMP), status 'H', tidak ada input tanggal/status.
  - Non-HR (`is_hr_admin=False`) hanya melihat/menguji baris miliknya; cek kepemilikan dilakukan SEBELUM
    membaca baris (sehingga tidak ada oracle keberadaan) dan baris orang lain = 404.
  - Semua tulis absensi `ON CONFLICT DO NOTHING` / guard status: tidak ada absensi yang ditimpa diam-diam.
"""

from __future__ import annotations

import uuid
from datetime import date, time
from typing import Any

from app.modules.hr import access
from app.modules.hr.attendance import repo, rules
from app.modules.hr.attendance.import_parser import ImportRow, ParsedSheet, parse_single_employee_sheet
from app.modules.hr.attendance.schema import ClockBody, ManualBody, UpdateBody
from app.modules.hr.common import lock_employee, pagination
from app.modules.hr.errors import HrError, conflict, invalid, not_found
from app.shared.actor import require_actor
from app.shared.db import transaction

MAX_RANGE_DAYS = 366
SUMMARY_LIMIT = 500
_IMPORT_NOTE = "Import File HRD"


# ── helper ──────────────────────────────────────────────────────────────────

def _require_hr(is_hr_admin: bool) -> None:
    if not is_hr_admin:
        raise HrError(403, "FORBIDDEN", "Aksi ini hanya untuk HRD.")


async def _self_employee(viewer_user_id: str | None, conn: Any = None) -> str:
    actor = require_actor(viewer_user_id, "viewer_user_id")
    emp = await access.resolve_viewer_employee(actor, conn=conn)
    if not emp:
        raise HrError(403, "EMPLOYEE_NOT_LINKED", "Akun Anda belum terhubung dengan data karyawan. Hubungi HRD.")
    return emp


def _fields(status: str, arrive_s: str | None, ret_s: str | None, hours: rules.WorkHours) -> rules.AttendanceFields:
    try:
        arrive = rules.parse_hhmm(arrive_s)
        ret = rules.parse_hhmm(ret_s)
    except ValueError:
        raise invalid("Format jam harus HH:MM.") from None
    return rules.compute_fields(status, arrive, ret, hours)


async def _check_symbol(conn: Any, symbol: str | None) -> None:
    if not symbol:
        return
    if not any(s["symbol"] == symbol for s in await repo.get_symbols(conn=conn)):
        raise invalid("Kode absensi tidak terdaftar.")


def _present(row: dict, hours: rules.WorkHours) -> dict:
    arrive, ret = row.get("arrive_time"), row.get("return_time")
    out = dict(row)
    out["arrive_time"] = rules.fmt_hhmm(arrive)
    out["return_time"] = rules.fmt_hhmm(ret)
    out["work_hours"] = rules.work_hours(arrive, ret)
    out["meal_night"] = rules.is_meal_night(ret, hours)
    out["late_minutes"] = int(out.get("late_minutes") or 0)
    out["overtime_hours"] = float(out.get("overtime_hours") or 0)
    return out


_SUMMARY_COUNTS = (
    "total_days", "present_count", "leave_count", "permit_count", "sick_count",
    "absent_count", "ineffective_count", "late_days", "late_minutes_total",
)


def _summary(row: dict, hours: rules.WorkHours) -> dict:
    out: dict[str, Any] = {"employee_id": row["employee_id"], "full_name": row["full_name"]}
    for key in _SUMMARY_COUNTS:
        out[key] = int(row.get(key) or 0)
    out["overtime_hours_total"] = round(float(row.get("overtime_hours_total") or 0), 2)
    out["meal_night_days"] = int(row.get("meal_night_days") or 0) if hours.meal_entitled else 0
    return out


def _write(day: date, f: rules.AttendanceFields, symbol: str | None, notes: str | None, actor: str) -> repo.AttendanceWrite:
    return repo.AttendanceWrite(
        attendance_date=day, attendance_status=f.attendance_status, arrival_status=f.arrival_status,
        arrive_time=f.arrive_time, return_time=f.return_time, late_minutes=f.late_minutes,
        overtime_minutes=f.overtime_minutes, symbol=symbol, notes=notes, actor=actor,
    )


# ── absen mandiri ───────────────────────────────────────────────────────────

async def clock(*, viewer_user_id: str | None, body: ClockBody, scope_branch: str | None) -> tuple[dict, int]:
    actor = require_actor(viewer_user_id, "viewer_user_id")
    async with transaction() as conn:
        emp = await _self_employee(actor, conn=conn)
        await lock_employee(conn, emp, scope_branch)  # kunci baris karyawan: serialisasi per karyawan
        now = await repo.now_ts(conn)
        hours = await repo.get_work_hours(conn)
        day, at = now.date(), now.time().replace(microsecond=0)
        row = await repo.get_attendance_on_date(emp, day, conn=conn, for_update=True)

        if body.clock_type == "IN":
            if row is not None:
                if row["arrive_time"] is not None:
                    raise conflict("ALREADY_CLOCKED_IN", "Absen datang hari ini sudah tercatat.")
                raise conflict("ATTENDANCE_EXISTS", "Status absensi hari ini sudah ada. Hubungi HRD.")
            fields = rules.compute_fields("H", at, None, hours)
            new_id = await repo.next_attendance_id(conn)
            inserted = await repo.insert_attendance(conn, new_id, emp, _write(day, fields, None, body.notes, actor))
            if inserted is None:
                raise conflict("ATTENDANCE_EXISTS", "Status absensi hari ini sudah ada. Hubungi HRD.")
            return ({
                "attendance_id": inserted, "attendance_date": day.isoformat(), "attendance_status": "H",
                "arrival_status": fields.arrival_status, "arrive_time": rules.fmt_hhmm(at),
                "return_time": None, "work_hours": None,
            }, 201)

        if row is None or row["arrive_time"] is None:
            raise conflict("CLOCK_IN_REQUIRED", "Belum ada absen datang hari ini.")
        if row["return_time"] is not None:
            raise conflict("ALREADY_CLOCKED_OUT", "Absen pulang hari ini sudah tercatat.")
        overtime = rules.overtime_minutes(at, hours)
        if not await repo.set_clock_out(conn, row["attendance_id"], at, overtime, actor):
            raise conflict("ALREADY_CLOCKED_OUT", "Absen pulang hari ini sudah tercatat.")
        return ({
            "attendance_id": row["attendance_id"], "attendance_date": day.isoformat(),
            "attendance_status": row["attendance_status"], "arrival_status": row["arrival_status"],
            "arrive_time": rules.fmt_hhmm(row["arrive_time"]), "return_time": rules.fmt_hhmm(at),
            "work_hours": rules.work_hours(row["arrive_time"], at),
        }, 200)


async def today(*, viewer_user_id: str | None) -> dict:
    emp = await _self_employee(viewer_user_id)
    now = await repo.now_ts()
    row = await repo.get_attendance_on_date(emp, now.date())
    arrive = row["arrive_time"] if row else None
    ret = row["return_time"] if row else None
    return {
        "attendance_date": now.date().isoformat(),
        "attendance_id": row["attendance_id"] if row else None,
        "attendance_status": row["attendance_status"] if row else None,
        "arrival_status": row["arrival_status"] if row else None,
        "arrive_time": rules.fmt_hhmm(arrive),
        "return_time": rules.fmt_hhmm(ret),
        "work_hours": rules.work_hours(arrive, ret),
        "can_clock_in": row is None,
        "can_clock_out": row is not None and arrive is not None and ret is None,
    }


# ── daftar, rekap, detail ───────────────────────────────────────────────────

async def list_attendance(
    *, date_from: date, date_to: date, employee_id: str | None, status: str | None, page: int, page_size: int,
    is_hr_admin: bool, viewer_user_id: str | None, scope_branch: str | None,
) -> dict:
    if date_to < date_from:
        raise invalid("Tanggal akhir tidak boleh sebelum tanggal awal.")
    if (date_to - date_from).days > MAX_RANGE_DAYS:
        raise invalid(f"Rentang tanggal maksimal {MAX_RANGE_DAYS} hari.")
    self_emp = None if is_hr_admin else await _self_employee(viewer_user_id)
    requested = (employee_id or "").strip() or None
    if self_emp and requested and requested != self_emp:
        return {"rows": [], "summary_by_employee": [], "pagination": pagination(page, page_size, 0)}
    emp_filter = self_emp or requested
    hours = await repo.get_work_hours()
    rows, total = await repo.list_attendance(
        date_from=date_from, date_to=date_to, employee_id=emp_filter, status=status,
        scope_branch=scope_branch, page=page, page_size=page_size,
    )
    summary = await repo.summary_by_employee(
        date_from=date_from, date_to=date_to, employee_id=emp_filter, status=status,
        scope_branch=scope_branch, limit=SUMMARY_LIMIT,
    )
    return {
        "rows": [_present(r, hours) for r in rows],
        "summary_by_employee": [_summary(s, hours) for s in summary],
        "pagination": pagination(page, page_size, total),
    }


async def get_attendance(
    attendance_id: int, *, is_hr_admin: bool, viewer_user_id: str | None, scope_branch: str | None,
) -> dict:
    self_emp = None if is_hr_admin else await _self_employee(viewer_user_id)
    row = await repo.get_attendance_detail(attendance_id, scope_branch, employee_id=self_emp)
    if row is None:
        raise not_found("Data absensi tidak ditemukan.")
    out = _present(row, await repo.get_work_hours())
    if not is_hr_admin:
        out.pop("notes", None)  # catatan HRD tidak dibuka ke karyawan
    return out


# ── absensi manual HRD ──────────────────────────────────────────────────────

async def create_manual(*, body: ManualBody, actor_id: str | None, is_hr_admin: bool, scope_branch: str | None) -> dict:
    _require_hr(is_hr_admin)
    actor = require_actor(actor_id, "viewer_user_id")
    async with transaction() as conn:
        emp = body.employee_id.strip()
        await lock_employee(conn, emp, scope_branch)  # di luar cabang = 404
        now = await repo.now_ts(conn)
        if body.attendance_date > now.date():
            raise invalid("Tanggal absensi tidak boleh melewati hari ini.")
        await _check_symbol(conn, body.attendance_symbol)
        if await repo.get_attendance_on_date(emp, body.attendance_date, conn=conn, for_update=True):
            raise conflict("ATTENDANCE_EXISTS", "Absensi pada tanggal tersebut sudah ada. Gunakan koreksi.")
        hours = await repo.get_work_hours(conn)
        fields = _fields(body.attendance_status, body.arrive_time, body.return_time, hours)
        new_id = await repo.next_attendance_id(conn)
        inserted = await repo.insert_attendance(
            conn, new_id, emp, _write(body.attendance_date, fields, body.attendance_symbol, body.notes, actor),
        )
        if inserted is None:
            raise conflict("ATTENDANCE_EXISTS", "Absensi pada tanggal tersebut sudah ada. Gunakan koreksi.")
    return {"attendance_id": inserted, "employee_id": emp, "attendance_date": body.attendance_date.isoformat()}


async def update_attendance(
    attendance_id: int, *, body: UpdateBody, actor_id: str | None, is_hr_admin: bool, scope_branch: str | None,
) -> dict:
    _require_hr(is_hr_admin)
    actor = require_actor(actor_id, "viewer_user_id")
    async with transaction() as conn:
        row = await repo.get_attendance_detail(attendance_id, scope_branch, conn=conn, for_update=True)
        if row is None:
            raise not_found("Data absensi tidak ditemukan.")
        await _check_symbol(conn, body.attendance_symbol)
        hours = await repo.get_work_hours(conn)
        fields = _fields(body.attendance_status, body.arrive_time, body.return_time, hours)
        day = date.fromisoformat(row["attendance_date"])
        await repo.update_attendance(conn, attendance_id, _write(day, fields, body.attendance_symbol, body.notes, actor))
    return {"attendance_id": attendance_id, "employee_id": row["employee_id"], "attendance_date": row["attendance_date"]}


# ── import Excel: preview → commit ──────────────────────────────────────────

def _classify(
    r: ImportRow, *, today: date, seen: set[date], existing: set[str], symbols: dict[str, dict],
    hours: rules.WorkHours,
) -> tuple[str | None, dict | None]:
    if r.error:
        return r.error, None
    day = r.attendance_date
    if day is None or day > today:
        return "TANGGAL_MASA_DEPAN", None
    if day in seen:
        return "DUPLIKAT_DI_FILE", None
    seen.add(day)
    if day.isoformat() in existing:
        return "SUDAH_ADA", None
    if not r.symbol:
        return "SIMBOL_KOSONG", None
    sym = symbols.get(r.symbol)
    if sym is None or sym["attendance_status"] not in rules.ATTENDANCE_STATUSES:
        return "SIMBOL_TIDAK_VALID", None
    f = rules.compute_fields(sym["attendance_status"], r.arrive_time, r.return_time, hours)
    return None, {
        "line": r.line,
        "attendance_date": day.isoformat(),
        "attendance_status": f.attendance_status,
        "attendance_symbol": r.symbol,
        "arrival_status": f.arrival_status,
        "arrive_time": rules.fmt_hhmm(f.arrive_time),
        "return_time": rules.fmt_hhmm(f.return_time),
        "late_minutes": f.late_minutes,
        "overtime_minutes": f.overtime_minutes,
    }


async def import_preview(
    data: bytes, ext: str, *, actor_id: str | None, is_hr_admin: bool, scope_branch: str | None,
) -> dict:
    _require_hr(is_hr_admin)
    actor = require_actor(actor_id, "viewer_user_id")
    sheet: ParsedSheet = parse_single_employee_sheet(data, ext)
    matches = await repo.find_employee_by_nip(sheet.nip, scope_branch)
    if len(matches) != 1:
        raise invalid("NIP mesin pada file tidak terdaftar di cabang Anda.")
    emp = matches[0]
    hours = await repo.get_work_hours()
    symbols = {s["symbol"]: s for s in await repo.get_symbols()}
    today = (await repo.now_ts()).date()
    days = [r.attendance_date for r in sheet.rows if r.attendance_date is not None]
    existing = (
        await repo.existing_attendance_dates(emp["employee_id"], min(days), max(days)) if days else set()
    )
    valid: list[dict] = []
    invalid_rows: list[dict] = []
    seen: set[date] = set()
    for r in sheet.rows:
        reason, entry = _classify(r, today=today, seen=seen, existing=existing, symbols=symbols, hours=hours)
        if entry is not None:
            valid.append(entry)
        else:
            invalid_rows.append({
                "line": r.line,
                "attendance_date": r.attendance_date.isoformat() if r.attendance_date else None,
                "reason": reason,
            })
    token: str | None = None
    if valid:
        new_token = uuid.uuid4()
        await repo.insert_preview(new_token, actor, scope_branch, emp["employee_id"], valid)
        token = str(new_token)
    return {
        "preview_token": token,
        "employee": {"employee_id": emp["employee_id"], "full_name": emp["full_name"]},
        "summary": {"total_rows": len(sheet.rows), "valid_rows": len(valid), "invalid_rows": len(invalid_rows)},
        "rows": valid,
        "invalid_rows": invalid_rows,
    }


async def import_commit(*, token: uuid.UUID, actor_id: str | None, is_hr_admin: bool, scope_branch: str | None) -> dict:
    _require_hr(is_hr_admin)
    actor = require_actor(actor_id, "viewer_user_id")
    async with transaction() as conn:
        claimed = await repo.claim_preview(conn, token, actor, scope_branch)
        if claimed is None:
            raise HrError(409, "PREVIEW_INVALID",
                          "Token preview tidak valid, sudah kedaluwarsa, atau sudah dipakai. Unggah ulang file.")
        emp = claimed["employee_id"]
        await lock_employee(conn, emp, scope_branch)
        succeeded: list[dict] = []
        failed: list[dict] = []
        for entry in claimed["payload"]:
            day = date.fromisoformat(entry["attendance_date"])
            w = repo.AttendanceWrite(
                attendance_date=day,
                attendance_status=entry["attendance_status"],
                arrival_status=entry["arrival_status"],
                arrive_time=_to_time(entry["arrive_time"]),
                return_time=_to_time(entry["return_time"]),
                late_minutes=int(entry["late_minutes"]),
                overtime_minutes=int(entry["overtime_minutes"]),
                symbol=entry["attendance_symbol"],
                notes=_IMPORT_NOTE,
                actor=actor,
            )
            new_id = await repo.next_attendance_id(conn)
            inserted = await repo.insert_attendance(conn, new_id, emp, w)
            if inserted is None:
                failed.append({"attendance_date": entry["attendance_date"], "reason": "SUDAH_ADA"})
            else:
                succeeded.append({"attendance_id": inserted, "attendance_date": entry["attendance_date"],
                                  "attendance_status": entry["attendance_status"]})
    return {
        "succeeded_count": len(succeeded), "failed_count": len(failed),
        "succeeded": succeeded, "failed": failed,
    }


def _to_time(value: str | None) -> time | None:
    return rules.parse_hhmm(value) if value else None


# ── lookup ──────────────────────────────────────────────────────────────────

async def lookup_employees(*, search: str | None, is_hr_admin: bool, viewer_user_id: str | None,
                           scope_branch: str | None) -> list[dict]:
    self_emp = None if is_hr_admin else await _self_employee(viewer_user_id)
    return await repo.list_employee_lookup(
        search=search, scope_branch=scope_branch, self_employee=self_emp, limit=200,
    )


async def lookup_symbols() -> list[dict]:
    return await repo.get_symbols()
