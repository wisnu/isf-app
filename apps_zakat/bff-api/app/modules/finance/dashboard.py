from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.services.auth import current_user_id_or_401, require_any_menu

# Menu key dashboard (lihat web-vue shared/constants/menu-keys.ts + routes.ts).
# Widget finance/* dipakai DashboardView (overview) dan DashboardFinanceView.
_OVERVIEW = require_any_menu("dashboard.overview", action="view")
_FINANCE = require_any_menu("dashboard.overview", "dashboard.finance", action="view")
_DISTRIBUTION = require_any_menu("dashboard.distribution", action="view")
from app.services.proxy import get_report_api
from app.shared.response import err

router = APIRouter(prefix="/api/finance/dashboard", tags=["dashboard"])


def _period_params(month: int | None, year: int | None) -> dict:
    params: dict = {}
    if month is not None:
        params["month"] = month
    if year is not None:
        params["year"] = year
    return params


def _account_scope(request: Request) -> tuple[str | None, JSONResponse | None]:
    """H5: scope cabang daftar rekening kas/bank dashboard — murni dari session.

    - branch_access='all' → (None, None): semua cabang.
    - single → (primary_branch, None); tanpa cabang default → 403 BRANCH_DENIED.
    """
    if request.session.get("branch_access", "single") == "all":
        return None, None
    primary = request.session.get("primary_branch")
    if not primary:
        return None, JSONResponse(
            status_code=403, content=err("BRANCH_DENIED", "User tidak punya cabang default")
        )
    return primary, None


async def _proxy_report(path: str, params: dict | None = None) -> JSONResponse:
    """Proxy request ke report-api dengan error handling aman jika non-JSON/timeout."""
    try:
        downstream = await get_report_api(path, params=params)
    except httpx.TimeoutException:
        return JSONResponse(
            status_code=504,
            content=err(
                "UPSTREAM_TIMEOUT",
                "Permintaan data dashboard melebihi batas waktu, silakan coba lagi",
            ),
        )
    except httpx.HTTPError:
        return JSONResponse(
            status_code=502,
            content=err("UPSTREAM_ERROR", "Layanan dashboard tidak dapat dihubungi"),
        )

    try:
        body = downstream.json()
    except ValueError:
        return JSONResponse(
            status_code=downstream.status_code,
            content=err("UPSTREAM_ERROR", "Layanan dashboard tidak merespons dengan benar"),
        )
    return JSONResponse(status_code=downstream.status_code, content=body)


@router.get("/summary")
async def summary(request: Request, _gate: str = Depends(_OVERVIEW)):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response

    active_tenant = request.session.get("active_tenant_id")
    if not active_tenant:
        return JSONResponse(
            status_code=403, content=err("NO_TENANT", "No active tenant for this session")
        )

    return await _proxy_report(
        "/api/finance/dashboard/summary", params={"tenant_id": active_tenant}
    )


@router.get("/finance")
async def finance(request: Request, month: int = None, year: int = None, _gate: str = Depends(_FINANCE)):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response

    branch, branch_error = _account_scope(request)
    if branch_error is not None:
        return branch_error
    params = _period_params(month, year)
    if branch:
        params["branch"] = branch
    return await _proxy_report("/api/finance/dashboard/finance", params=params)


@router.get("/fund-distribution")
async def fund_distribution(request: Request, month: int = None, year: int = None, _gate: str = Depends(_DISTRIBUTION)):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response

    return await _proxy_report(
        "/api/finance/dashboard/fund-distribution", params=_period_params(month, year)
    )


# ── Per-chart endpoints (FE fetches each widget independently) ───────────────

@router.get("/finance/kpis")
async def finance_kpis(request: Request, month: int = None, year: int = None, _gate: str = Depends(_FINANCE)):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    return await _proxy_report(
        "/api/finance/dashboard/finance/kpis", params=_period_params(month, year)
    )


@router.get("/finance/trend")
async def finance_trend(request: Request, month: int = None, year: int = None, _gate: str = Depends(_FINANCE)):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    return await _proxy_report(
        "/api/finance/dashboard/finance/trend", params=_period_params(month, year)
    )


@router.get("/finance/asnaf")
async def finance_asnaf(request: Request, month: int = None, year: int = None, _gate: str = Depends(_FINANCE)):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    return await _proxy_report(
        "/api/finance/dashboard/finance/asnaf", params=_period_params(month, year)
    )


@router.get("/finance/anggaran")
async def finance_anggaran(request: Request, year: int = None, _gate: str = Depends(_FINANCE)):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    params: dict = {}
    if year is not None:
        params["year"] = year
    return await _proxy_report("/api/finance/dashboard/finance/anggaran", params=params)


@router.get("/finance/account")
@router.get("/finance/rekening")
async def finance_account(request: Request, _gate: str = Depends(_FINANCE)):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    branch, branch_error = _account_scope(request)
    if branch_error is not None:
        return branch_error
    params = {"branch": branch} if branch else None
    return await _proxy_report("/api/finance/dashboard/finance/account", params=params)


@router.get("/fund-distribution/kpis")
async def fund_distribution_kpis(request: Request, month: int = None, year: int = None, _gate: str = Depends(_DISTRIBUTION)):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    return await _proxy_report(
        "/api/finance/dashboard/fund-distribution/kpis", params=_period_params(month, year)
    )


@router.get("/fund-distribution/anggaran")
async def fund_distribution_anggaran(request: Request, year: int = None, _gate: str = Depends(_DISTRIBUTION)):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    params: dict = {}
    if year is not None:
        params["year"] = year
    return await _proxy_report(
        "/api/finance/dashboard/fund-distribution/anggaran", params=params
    )


@router.get("/fund-distribution/memo")
async def fund_distribution_memo(request: Request, _gate: str = Depends(_DISTRIBUTION)):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    return await _proxy_report("/api/finance/dashboard/fund-distribution/memo")


@router.get("/finance/budget")
async def finance_budget(request: Request, year: int = None, _gate: str = Depends(_FINANCE)):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    params = {}
    if year is not None:
        params["year"] = year
    return await _proxy_report("/api/finance/dashboard/finance/budget", params=params)
