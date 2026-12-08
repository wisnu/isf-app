"""Periode Akuntansi (read-only) — proxy ke api-python /api/finance/master/accounting-period.

Data global (bukan per cabang) — tidak ada branch scope. Tahap 2 (tutup periode, buat tahun)
akan menambah endpoint tulis di modul ini dengan sub-key aksi.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path
from fastapi.responses import JSONResponse

from app.services.auth import require_menu
from app.services.proxy import get_api_python

_MENU = "finance.parameter.accounting_period"
_UPSTREAM = "/api/finance/master/accounting-period"

router = APIRouter(prefix="/api/finance/master/accounting-period", tags=["accounting-period"])


@router.get("/")
async def overview(_: str = Depends(require_menu(_MENU))):
    downstream = await get_api_python(f"{_UPSTREAM}/")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/years/{year}/periods")
async def periods(
    year: str = Path(..., pattern=r"^\d{4}$"),
    _: str = Depends(require_menu(_MENU)),
):
    downstream = await get_api_python(f"{_UPSTREAM}/years/{year}/periods")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/years/{year}/periods/{period}/days")
async def days(
    year: str = Path(..., pattern=r"^\d{4}$"),
    period: int = Path(..., ge=1, le=13),
    _: str = Depends(require_menu(_MENU)),
):
    downstream = await get_api_python(f"{_UPSTREAM}/years/{year}/periods/{period}/days")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())
