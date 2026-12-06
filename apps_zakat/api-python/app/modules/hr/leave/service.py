"""Aturan bisnis cuti kerja (K8): plafond, pengajuan, review → aktivasi 2 tahap, year-rollover (O8).

Tier akses (`pii_tier`, dikirim BFF dari session; default fail-closed `self`):
  - `full`       : HR admin (ADM/ADMIN/GA/SPVGA) — semua karyawan dalam scope cabang.
  - `supervisor` : MGR/GM/DIR — diri sendiri + bawahan langsung (`employee.supervisorid`); hanya review.
  - `self`       : STAFF & lainnya — hanya diri sendiri.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from app.modules.hr.leave import repo
from app.modules.hr.access import resolve_viewer_employee
from app.modules.hr.common import lock_employee, pagination, to_ts
from app.modules.hr.errors import HrError, conflict, invalid, not_found
from app.modules.hr.leave.schema import ActivateBody, QuotaCreate, QuotaUpdate, RequestCreate, ReviewBody
from app.shared.db import transaction

PERMIT_UMROH = 7          # Ibadah Umroh: tidak memotong plafond (legacy)
STAGES = ("pending_review", "pending_activation", "history", "mine")
LEAVE_TYPES = ("R", "M", "P")


# ── Helper murni (tanpa DB) ──────────────────────────────────────────────────

def require_hr(pii_tier: str) -> None:
    if pii_tier != "full":
        raise HrError(403, "FORBIDDEN", "Hanya HR yang dapat mengelola plafond & proses cuti.")


def _as_date(value: date | datetime | None) -> date | None:
    if value is None:
        return None
    return value.date() if isinstance(value, datetime) else value


def years_of_service(entry: date | datetime | None, today: date) -> int:
    d = _as_date(entry)
    if d is None or d > today:
        return 0
    years = today.year - d.year
    if (today.month, today.day) < (d.month, d.day):
        years -= 1
    return max(years, 0)


def is_cuti_besar_year(years: int) -> bool:
    """Cuti besar (plafond 25, tunjangan '200') tiap kelipatan 5 tahun masa kerja."""
    return years > 0 and years % 5 == 0


def workdays(begin: date, end: date) -> list[date]:
    """Hari kerja Senin–Jumat dalam rentang inklusif (Sabtu/Minggu dilewati, sesuai legacy)."""
    out: list[date] = []
    cur = begin
    while cur <= end:
        if cur.weekday() < 5:
            out.append(cur)
        cur += timedelta(days=1)
    return out


def needs_deduction(leave_type: str, permit_description: int | None) -> bool:
    """Cuti tahunan & izin (kecuali Umroh) memotong plafond; cuti bersalin tidak."""
    if leave_type == "R":
        return True
    if leave_type == "P":
        return permit_description != PERMIT_UMROH
    return False


def split_deduction(days: int, offwork_year: str, current_year: str, previous: int, current: int) -> tuple[int, int]:
    """Bagi potongan ke bucket: tahun cuti yang cocok dulu, sisanya dari bucket lain. Tidak pernah negatif."""
    if offwork_year == current_year:
        take_cur = min(current, days)
        take_prev = days - take_cur
    else:
        take_prev = min(previous, days)
        take_cur = days - take_prev
    if take_prev > previous or take_cur > current:
        raise conflict("INSUFFICIENT_QUOTA", "Saldo cuti tidak mencukupi.")
    return take_prev, take_cur


def _viewer_is_owner(viewer_emp: str | None, employee_id: str) -> bool:
    return bool(viewer_emp) and viewer_emp == employee_id


def _same_user(a: str | None, b: str | None) -> bool:
    return bool(a) and bool(b) and a.strip().upper() == b.strip().upper()


def _check_not_self(actor: str, viewer_emp: str | None, row: dict) -> None:
    """Maker ≠ reviewer ≠ activator (K8): akun pengaju & karyawan yang sama tidak boleh memproses."""
    if _same_user(actor, row.get("requested_by")) or _viewer_is_owner(viewer_emp, row["employee_id"]):
        raise HrError(403, "SELF_APPROVAL_NOT_ALLOWED", "Pengajuan cuti tidak boleh diproses oleh pemohonnya.")


# ── Plafond cuti ─────────────────────────────────────────────────────────────

async def list_quotas(
    *, year: str | None, search: str | None, allowance_taken: str | None, scope_branch: str | None,
    pii_tier: str, page: int, page_size: int,
) -> dict[str, Any]:
    require_hr(pii_tier)
    rows, total = await repo.list_quotas(
        year=year, search=search, allowance_taken=allowance_taken, scope_branch=scope_branch,
        page=page, page_size=page_size,
    )
    return {"rows": rows, "pagination": pagination(page, page_size, total)}


async def create_quota(body: QuotaCreate, *, scope_branch: str | None, pii_tier: str) -> dict[str, Any]:
    require_hr(pii_tier)
    async with transaction() as conn:
        await lock_employee(conn, body.employee_id.strip(), scope_branch, require_active=True)
        created = await repo.insert_quota(
            conn, employee_id=body.employee_id.strip(), current_year=body.current_year,
            current_year_plafond=body.current_year_plafond, previous_year_plafond=0,
            is_previous_allowance_taken="T", is_cuti_besar=False, allowance="50",
        )
    if not created:
        raise conflict("QUOTA_EXISTS", "Plafond cuti karyawan sudah ada.")
    return {"employee_id": body.employee_id.strip(), "current_year": body.current_year,
            "current_year_plafond": body.current_year_plafond}


async def update_quota(
    employee_id: str, body: QuotaUpdate, *, scope_branch: str | None, pii_tier: str,
) -> dict[str, Any]:
    require_hr(pii_tier)
    async with transaction() as conn:
        if await repo.lock_quota(conn, employee_id.strip(), scope_branch) is None:
            raise not_found("Plafond cuti tidak ditemukan.")
        await repo.update_quota(conn, employee_id.strip(), body.model_dump())
    return {"employee_id": employee_id.strip(), "updated": True}


async def sync_missing_quotas(
    *, actor: str, scope_branch: str | None, pii_tier: str, today: date | None = None,
) -> dict[str, Any]:
    require_hr(pii_tier)
    today = today or date.today()
    cutoff = today - timedelta(days=365)
    created = 0
    async with transaction() as conn:
        candidates = await repo.list_missing_quota_candidates(conn, cutoff=cutoff, scope_branch=scope_branch)
        for cand in candidates:
            years = years_of_service(cand["entry_date"], today)
            big = is_cuti_besar_year(years)
            ok = await repo.insert_quota(
                conn, employee_id=cand["employee_id"], current_year=str(today.year),
                current_year_plafond=25 if big else 12, previous_year_plafond=0,
                is_previous_allowance_taken="T", is_cuti_besar=big, allowance="200" if big else "50",
            )
            created += 1 if ok else 0
    return {"created": created, "candidates": len(candidates)}


async def reset_previous(*, actor: str, scope_branch: str | None, pii_tier: str) -> dict[str, Any]:
    require_hr(pii_tier)
    async with transaction() as conn:
        updated = await repo.reset_previous(conn, scope_branch)
    return {"updated": updated}


class _NothingToRoll(Exception):
    """Sinyal internal: tidak ada baris untuk diroll → ROLLBACK agar klaim (tahun, cabang) tidak terbakar."""


async def year_rollover(
    *, year: str, actor: str, scope_branch: str | None, pii_tier: str, today: date | None = None,
) -> dict[str, Any]:
    """O8: per karyawan ber-WHERE, idempoten per (tahun, cabang), hanya baris `currentyear = year`.

    Klaim `offwork_rollover_log` dan pemrosesan baris berada dalam satu transaksi. Bila tidak ada baris
    untuk `year` dalam scope, transaksi di-ROLLBACK sehingga klaim tidak tersimpan. `year` dibatasi ke
    tahun berjalan atau tahun lalu (selain itu 422).
    """
    require_hr(pii_tier)
    today = today or date.today()
    allowed_years = (str(today.year), str(today.year - 1))
    if year not in allowed_years:
        raise invalid("Tahun rollover hanya tahun berjalan atau tahun lalu.")
    new_year = str(int(year) + 1)
    scope_key = scope_branch or "*"
    try:
        async with transaction() as conn:
            claimed = await repo.claim_rollover(conn, year=year, scope_key=scope_key, actor=actor)
            if not claimed:
                return {"year": year, "new_year": new_year, "rolled": 0, "skipped": 0, "already_done": True}
            rows = await repo.list_rollover_rows(conn, year=year, scope_branch=scope_branch)
            if not rows:
                raise _NothingToRoll
            rolled = 0
            for r in rows:
                big = is_cuti_besar_year(years_of_service(r["entry_date"], today))
                ok = await repo.apply_rollover(conn, employee_id=r["employee_id"], from_year=year, v={
                    "previous_year_plafond": int(r["current_year_plafond"] or 0),
                    "is_previous_allowance_taken": r["is_current_allowance_taken"] or "F",
                    "previous_allowance_date": r["current_allowance_date"],
                    "new_year": new_year,
                    "current_year_plafond": 25 if big else 12,
                    "iscutibesar": "B" if big else "T",
                    "allowance": "200" if big else "50",
                    "cutibesarbegin": to_ts(today) if big else None,
                })
                rolled += 1 if ok else 0
    except _NothingToRoll:
        return {"year": year, "new_year": new_year, "rolled": 0, "skipped": 0, "already_done": False}
    return {"year": year, "new_year": new_year, "rolled": rolled, "skipped": len(rows) - rolled,
            "already_done": False}


async def my_quota(*, viewer_user_id: str | None) -> dict[str, Any]:
    emp = await resolve_viewer_employee(viewer_user_id)
    if not emp:
        raise not_found("Anda tidak terdaftar sebagai karyawan.")
    q = await repo.get_quota(None, emp)
    prev = int(q["previous_year_plafond"] or 0) if q else 0
    cur = int(q["current_year_plafond"] or 0) if q else 0
    return {"employee_id": emp, "has_quota": q is not None, "current_year": q["current_year"] if q else None,
            "previous_year_plafond": prev, "current_year_plafond": cur, "balance": prev + cur}


# ── Pengajuan cuti ───────────────────────────────────────────────────────────

async def list_requests(
    *, stage: str, search: str | None, leave_type: str | None, scope_branch: str | None,
    pii_tier: str, viewer_user_id: str | None, page: int, page_size: int,
) -> dict[str, Any]:
    if stage not in STAGES:
        raise invalid("Stage tidak dikenal.")
    if leave_type is not None and leave_type not in LEAVE_TYPES:
        raise invalid("Jenis cuti tidak dikenal.")
    viewer_emp = await resolve_viewer_employee(viewer_user_id)
    mode = {"full": "all", "supervisor": "supervised"}.get(pii_tier, "self")
    rows, total = await repo.list_requests(
        stage=stage, search=search, leave_type=leave_type, mode=mode, viewer_emp=viewer_emp,
        scope_branch=scope_branch, page=page, page_size=page_size,
    )
    return {"rows": rows, "pagination": pagination(page, page_size, total)}


async def get_request(
    offwork_id: int, *, scope_branch: str | None, pii_tier: str, viewer_user_id: str | None,
) -> dict[str, Any]:
    row = await repo.get_request(None, offwork_id, scope_branch)
    if row is None:
        raise not_found("Pengajuan cuti tidak ditemukan.")
    viewer_emp = await resolve_viewer_employee(viewer_user_id)
    allowed = (
        pii_tier == "full"
        or _viewer_is_owner(viewer_emp, row["employee_id"])
        or (pii_tier == "supervisor" and bool(viewer_emp) and viewer_emp == row["supervisor_id"])
    )
    if not allowed:
        raise not_found("Pengajuan cuti tidak ditemukan.")  # IDOR: di luar wewenang = 404
    # Alamat selama cuti hanya ada di detail, untuk HR, atasan langsung, dan pemohon sendiri.
    subtype = await repo.get_subtype(None, row["leave_type"], offwork_id) or {}
    quota = await repo.get_quota(None, row["employee_id"])
    prev = int(quota["previous_year_plafond"] or 0) if quota else 0
    cur = int(quota["current_year_plafond"] or 0) if quota else 0
    row.pop("supervisor_id", None)
    return {**row, "subtype": subtype, "balance": {"previous_year_plafond": prev, "current_year_plafond": cur,
                                                   "total": prev + cur}}


async def create_request(body: RequestCreate, *, scope_branch: str | None, pii_tier: str) -> dict[str, Any]:
    today = date.today()
    part = {"R": body.regular, "M": body.maternity, "P": body.permit}[body.leave_type]
    async with transaction() as conn:
        if pii_tier == "full":
            if not body.employee_id or not body.employee_id.strip():
                raise invalid("employee_id wajib diisi untuk pengajuan oleh HR.")
            target = body.employee_id.strip()
        else:
            # ESS: STAFF/atasan hanya mengajukan untuk dirinya; employee_id dari body diabaikan.
            target = await resolve_viewer_employee(body.actor_user_id, conn=conn)
            if not target:
                raise not_found("Anda tidak terdaftar sebagai karyawan.")
        await lock_employee(conn, target, scope_branch, require_active=True)

        days = workdays(part.offwork_begin, part.offwork_end)
        if not days:
            raise invalid("Rentang tanggal tidak mengandung hari kerja.")
        if body.leave_type == "R" and part.offwork_year not in (str(today.year), str(today.year - 1)):
            raise invalid("Tahun cuti hanya tahun berjalan atau tahun sebelumnya.")
        if await repo.find_overlap(conn, target, part.offwork_begin, part.offwork_end):
            raise conflict("OVERLAP", "Tanggal cuti bertumpuk dengan pengajuan lain.")

        perm = part.permit_description if body.leave_type == "P" else None
        if needs_deduction(body.leave_type, perm):
            quota = await repo.lock_quota(conn, target, scope_branch)
            balance = (int(quota["previous_year_plafond"] or 0) + int(quota["current_year_plafond"] or 0)) if quota else 0
            if len(days) > balance:
                raise conflict("INSUFFICIENT_QUOTA", "Saldo cuti tidak mencukupi.")

        offwork_id = (await repo.reserve_ids(conn, "offwork", 1))[0]
        await repo.insert_offwork(
            conn, offwork_id=offwork_id, application_date=body.application_date,
            begin=part.offwork_begin, end=part.offwork_end, interval_day=len(days), employee_id=target,
            leave_type=body.leave_type, address=body.offwork_address.strip(), actor=body.actor_user_id.strip(),
        )
        await repo.insert_subtype(conn, body.leave_type, offwork_id, part.model_dump())
    return {"offwork_id": offwork_id, "application_status": "B", "offwork_status": "B",
            "interval_day": len(days)}


async def review_request(
    offwork_id: int, body: ReviewBody, *, scope_branch: str | None, pii_tier: str,
) -> dict[str, Any]:
    if pii_tier not in ("full", "supervisor"):
        raise HrError(403, "FORBIDDEN", "Anda tidak berwenang meninjau cuti.")
    actor = body.actor_user_id.strip()
    async with transaction() as conn:
        row = await repo.lock_request(conn, offwork_id, scope_branch)
        if row is None:
            raise not_found("Pengajuan cuti tidak ditemukan.")
        viewer_emp = await resolve_viewer_employee(actor, conn=conn)
        _check_not_self(actor, viewer_emp, row)
        if pii_tier == "supervisor" and not (viewer_emp and viewer_emp == row["supervisor_id"]):
            raise not_found("Pengajuan cuti tidak ditemukan.")  # bukan bawahan langsung
        if row["application_status"] != "B" or row["offwork_status"] != "B":
            raise conflict("ALREADY_PROCESSED", "Pengajuan sudah diproses.")
        ok = await repo.claim_review(conn, offwork_id=offwork_id, decision=body.decision,
                                     reason=body.rejection_reason, actor=actor)
        if not ok:
            raise conflict("ALREADY_PROCESSED", "Pengajuan sudah diproses.")
    return {"offwork_id": offwork_id, "application_status": body.decision, "offwork_status": "B"}


async def activate_request(
    offwork_id: int, body: ActivateBody, *, scope_branch: str | None, pii_tier: str,
) -> dict[str, Any]:
    require_hr(pii_tier)
    actor = body.actor_user_id.strip()
    async with transaction() as conn:
        row = await repo.lock_request(conn, offwork_id, scope_branch)
        if row is None:
            raise not_found("Pengajuan cuti tidak ditemukan.")
        viewer_emp = await resolve_viewer_employee(actor, conn=conn)
        _check_not_self(actor, viewer_emp, row)
        if _same_user(actor, row.get("reviewed_by")):
            raise HrError(403, "SELF_APPROVAL_NOT_ALLOWED", "Aktivator tidak boleh sama dengan peninjau.")
        if row["application_status"] != "S" or row["offwork_status"] != "B":
            raise conflict("NOT_ACTIVATABLE", "Pengajuan belum disetujui atau sudah diaktifkan.")

        leave_type = row["leave_type"]
        if body.allowance_taken_date is not None and leave_type != "R":
            raise invalid("Tanggal tunjangan hanya untuk cuti tahunan.")
        sub = await repo.get_subtype(conn, leave_type, offwork_id) or {}
        perm = sub.get("permit_description") if leave_type == "P" else None
        deduct = needs_deduction(leave_type, perm)
        days = int(row["interval_day"] or 0)
        begin, end = row["offwork_begin"], row["offwork_end"]

        if not await repo.claim_activation(conn, offwork_id=offwork_id, actor=actor):
            raise conflict("NOT_ACTIVATABLE", "Pengajuan belum disetujui atau sudah diaktifkan.")

        deducted = 0
        if deduct:
            quota = await repo.lock_quota(conn, row["employee_id"], scope_branch)
            if quota is None:
                raise conflict("INSUFFICIENT_QUOTA", "Saldo cuti tidak tersedia.")
            prev = int(quota["previous_year_plafond"] or 0)
            cur = int(quota["current_year_plafond"] or 0)
            offwork_year = sub.get("offwork_year") or str(quota["current_year"])
            take_prev, take_cur = split_deduction(days, offwork_year, str(quota["current_year"]), prev, cur)
            await repo.set_plafond(conn, row["employee_id"], prev - take_prev, cur - take_cur)
            deducted = days
            if body.allowance_taken_date is not None:
                bucket = "previous" if offwork_year != str(quota["current_year"]) else "current"
                await repo.set_allowance_taken(conn, row["employee_id"], bucket, body.allowance_taken_date)
                await repo.set_regular_allowance_flag(conn, offwork_id)

        # Absensi hari kerja: tidak menimpa baris yang sudah ada (ON CONFLICT DO NOTHING).
        day_list = workdays(begin, end)
        status = "I" if leave_type == "P" else "C"
        description = "Izin Kerja" if leave_type == "P" else "Cuti Kerja"
        ids = await repo.reserve_ids(conn, "attendance", len(day_list)) if day_list else []
        created = 0
        conflicts: list[str] = []
        for day, att_id in zip(day_list, ids):
            if await repo.insert_attendance_day(conn, attendance_id=att_id, employee_id=row["employee_id"],
                                                day=day, status=status, description=description):
                created += 1
            else:
                conflicts.append(day.isoformat())

    return {"offwork_id": offwork_id, "activated": True, "deducted_days": deducted,
            "attendance_days_created": created, "attendance_conflict_dates": conflicts}
