"""Dashboard report-api routes.

`branch` (opsional) = scope cabang yang SUDAH diputuskan BFF dari session
(lihat bff-api `modules/finance/dashboard.py`). Tanpa `branch` → seluruh cabang
(hanya dipakai route konsolidasi BFF). Endpoint internal: dilindungi X-Internal-Token.
"""

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.finance.dashboard.service import (
    get_branch_list,
    get_consolidated_by_branch,
    get_finance_account,
    get_finance_asnaf,
    get_finance_budget,
    get_finance_kpis,
    get_finance_trend,
    get_fund_distribution_budget,
    get_fund_distribution_kpis,
    get_fund_distribution_memo,
    get_summary,
    resolve_period,
)
from app.shared.response import err, ok

_DB_UNAVAILABLE = err("DB_UNAVAILABLE", "Database tidak tersedia")

# Kode cabang: transaction.branch.branchcode varchar(20), alfanumerik.
BRANCH_PATTERN = r"^[A-Za-z0-9]{1,20}$"

router = APIRouter(prefix="/finance/dashboard", tags=["dashboard"])

_Branch = Query(default=None, pattern=BRANCH_PATTERN)
_Month = Query(default=None, ge=1, le=12)
_Year = Query(default=None, ge=1900, le=2999)


def _respond(data: dict | None):
    if data is None:
        return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
    return ok(data)


@router.get("/summary")
def summary(tenant_id: str):
    data = get_summary(tenant_id)
    if data is None:
        return JSONResponse(
            status_code=404,
            content=err("TENANT_NOT_FOUND", f"Tenant '{tenant_id}' not found"),
        )
    return ok(data.model_dump())


@router.get("/branches")
async def branches():
    """Daftar cabang master (opsi filter). Scope per user diputuskan BFF."""
    return _respond(await get_branch_list())


# ── Per-chart endpoints (FE fetches each widget independently) ───────────────

@router.get("/finance/kpis")
async def finance_kpis(month: int | None = _Month, year: int | None = _Year,
                       branch: str | None = _Branch):
    m, y = resolve_period(month, year)
    return _respond(await get_finance_kpis(m, y, branch))


@router.get("/finance/trend")
async def finance_trend(month: int | None = _Month, year: int | None = _Year,
                        branch: str | None = _Branch):
    m, y = resolve_period(month, year)
    return _respond(await get_finance_trend(m, y, branch))


@router.get("/finance/asnaf")
async def finance_asnaf(month: int | None = _Month, year: int | None = _Year,
                        branch: str | None = _Branch):
    m, y = resolve_period(month, year)
    return _respond(await get_finance_asnaf(m, y, branch))


@router.get("/finance/budget")
async def finance_budget(year: int | None = _Year, branch: str | None = _Branch):
    _, y = resolve_period(None, year)
    return _respond(await get_finance_budget(y, branch))


@router.get("/finance/account")
async def finance_account(branch: str | None = _Branch):
    return _respond(await get_finance_account(branch))


@router.get("/fund-distribution/kpis")
async def fund_distribution_kpis(month: int | None = _Month, year: int | None = _Year,
                                 branch: str | None = _Branch):
    m, y = resolve_period(month, year)
    return _respond(await get_fund_distribution_kpis(m, y, branch))


@router.get("/fund-distribution/budget")
async def fund_distribution_budget(year: int | None = _Year, branch: str | None = _Branch):
    _, y = resolve_period(None, year)
    return _respond(await get_fund_distribution_budget(y, branch))


@router.get("/fund-distribution/memo")
async def fund_distribution_memo(branch: str | None = _Branch):
    return _respond(await get_fund_distribution_memo(branch))


# ── Konsolidasi ──────────────────────────────────────────────────────────────

@router.get("/consolidated/by-branch")
async def consolidated_by_branch(month: int | None = _Month, year: int | None = _Year):
    m, y = resolve_period(month, year)
    return _respond(await get_consolidated_by_branch(m, y))
