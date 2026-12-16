"""Dashboard penghimpunan — report-api routes (internal, dilindungi X-Internal-Token).

`branch` (opsional) = scope cabang yang SUDAH diputuskan BFF dari session; tanpa `branch` → seluruh cabang
(hanya untuk user branch_access='all'). Flag `include_*` pada /queue diturunkan BFF dari hak menu (D8).
"""

from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.fundraising.dashboard import service as svc
from app.shared.response import err, ok

_DB_UNAVAILABLE = err("DB_UNAVAILABLE", "Database tidak tersedia")

# Kode cabang: transaction.branch.branchcode varchar(20), alfanumerik.
BRANCH_PATTERN = r"^[A-Za-z0-9]{1,20}$"

router = APIRouter(prefix="/fundraising/dashboard", tags=["fundraising-dashboard"])

_Branch = Query(default=None, pattern=BRANCH_PATTERN)
_Month = Query(default=None, ge=1, le=12)
_Year = Query(default=None, ge=1900, le=2999)
_Limit = Query(default=svc.MAX_TOP_LIMIT, ge=1, le=svc.MAX_TOP_LIMIT)


def _respond(data: dict | None):
    if data is None:
        return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
    return ok(data)


@router.get("/kpis")
async def kpis(month: int | None = _Month, year: int | None = _Year, branch: str | None = _Branch):
    m, y = svc.resolve_period(month, year)
    return _respond(await svc.get_kpis(m, y, branch))


@router.get("/trend")
async def trend(month: int | None = _Month, year: int | None = _Year, branch: str | None = _Branch):
    m, y = svc.resolve_period(month, year)
    return _respond(await svc.get_trend(m, y, branch))


@router.get("/composition")
async def composition(month: int | None = _Month, year: int | None = _Year, branch: str | None = _Branch):
    m, y = svc.resolve_period(month, year)
    return _respond(await svc.get_composition(m, y, branch))


@router.get("/top-donors")
async def top_donors(month: int | None = _Month, year: int | None = _Year,
                     branch: str | None = _Branch, limit: int = _Limit):
    m, y = svc.resolve_period(month, year)
    return _respond(await svc.get_top_donors(m, y, branch, limit))


@router.get("/queue")
async def queue(branch: str | None = _Branch, include_submissions: bool = False,
                include_batches: bool = False, include_donation_confirm: bool = False):
    return _respond(await svc.get_queue(
        branch,
        include_submissions=include_submissions,
        include_batches=include_batches,
        include_donation_confirm=include_donation_confirm,
    ))


@router.get("/hc-status")
async def hc_status(year: int = Query(..., ge=1900, le=2999), include_amounts: bool = False):
    """Status upload HC per bulan. `include_amounts` diturunkan BFF dari branch_access='all' (HC = total lembaga)."""
    return _respond(await svc.get_hc_status(year, include_amounts=include_amounts))
