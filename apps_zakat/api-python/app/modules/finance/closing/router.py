"""Tutup Buku & BackDate — endpoint baca (status, precheck, pending).

Tidak ada endpoint tulis langsung: pengajuan hanya lewat
`POST /api/finance/monitoring/authorization/save-and-submit/` (entity `accounting_close_day` /
`accounting_backdate`) dengan guard + dispatcher di `authorization.py`.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.shared.db import get_pool, ping
from app.shared.response import err, ok

from . import precheck as _precheck
from . import service

router = APIRouter(prefix="/finance/closing", tags=["finance-closing"])


def _db_down() -> JSONResponse:
    return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database tidak tersedia"))


def _invalid(message: str) -> JSONResponse:
    return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", message))


@router.get("/status")
async def status():
    """Hari aktif, tanggal tutup buku terakhir, saklar, pengajuan tertunda, 10 run terakhir."""
    if not await ping():
        return _db_down()
    return ok(await service.get_status())


@router.get("/pending")
async def pending():
    """Submission Tutup Buku/BackDate PENDING/PROCESSING (badge UI)."""
    if not await ping():
        return _db_down()
    return ok(await service.list_pending())


@router.get("/precheck")
async def precheck(process_date: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$")):
    """Precheck read-only untuk [hari aktif, process_date] — tetap jalan walau saklar off."""
    try:
        target = date.fromisoformat(process_date)
    except ValueError:
        return _invalid("Tanggal proses tidak valid (YYYY-MM-DD)")
    if not await ping():
        return _db_down()
    async with get_pool().acquire() as conn:
        dates = await service.read_active_dates(conn)
        if len(dates) != 1:
            return _invalid("Hari aktif tidak ditemukan / lebih dari satu")
        active = dates[0]
        if await service.read_day(conn, target) is None:
            return _invalid("Tanggal proses tidak ada di kalender akuntansi")
        if target < active:
            return _invalid(
                "Tanggal proses harus lebih besar dari tanggal tutup buku terakhir "
                f"({service.fmt(service.last_closed_date(active))})"
            )
        if target > service.today_wib():
            return _invalid("Tanggal proses tidak boleh lebih besar dari tanggal hari ini")
        cal = await service.read_calendar(conn, active)
        try:
            chunk_count: int | None = len(service.plan_chunks(active, target, cal))
        except ValueError:
            chunk_count = None  # isu NEXT_YEAR_MISSING dilaporkan precheck
        nxt = service.next_workday_after(cal, target)
        issues = await _precheck.precheck_close(conn, active, target)
    return ok({
        "ok": not _precheck.has_errors(issues),
        "from_date": active.isoformat(),
        "process_date": target.isoformat(),
        "day_count": (target - active).days + 1,
        "chunk_count": chunk_count,
        "next_active_date": nxt.isoformat() if nxt else None,
        "issues": issues,
    })
