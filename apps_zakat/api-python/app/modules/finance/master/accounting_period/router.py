from __future__ import annotations

from fastapi import APIRouter, Path
from fastapi.responses import JSONResponse

from app.shared.db import ping
from app.shared.response import err, ok
from . import authorization, service

router = APIRouter(prefix="/finance/master/accounting-period", tags=["accounting-period"])

_YEAR = Path(..., pattern=r"^\d{4}$")


def _db_down() -> JSONResponse:
    return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database tidak tersedia"))


@router.get("/")
async def overview():
    """Periode aktif + daftar tahun akuntansi."""
    if not await ping():
        return _db_down()
    return ok(await service.get_overview())


@router.get("/next-year")
async def next_year():
    """Prefill dialog Buat Tahun (max+1, parameter EndOfMonth/EndOfYear, status pending)."""
    if not await ping():
        return _db_down()
    data = await service.get_next_year()
    if data is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", "Belum ada tahun akuntansi"))
    return ok(data)


@router.get("/pending")
async def pending():
    """Submission PENDING/PROCESSING (create tahun & ubah hari) untuk badge UI."""
    if not await ping():
        return _db_down()
    return ok(await authorization.list_pending())


@router.get("/years/{year}/periods")
async def periods(year: str = _YEAR):
    if not await ping():
        return _db_down()
    rows = await service.list_periods(year)
    if rows is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", f"Tahun akuntansi {year} tidak ditemukan"))
    return ok(rows)


@router.get("/years/{year}/periods/{period}/days")
async def days(year: str = _YEAR, period: int = Path(..., ge=1, le=13)):
    if not await ping():
        return _db_down()
    return ok(await service.list_days(year, period))
