from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.services.auth import current_user_id_or_401, require_menu
from app.services.proxy import get_report_api
from app.shared.response import err

router = APIRouter(prefix="/api/finance/dashboard", tags=["dashboard"])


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


@router.get("/summary")
async def summary(
    request: Request,
    _: str = Depends(require_menu("dashboard.overview")),
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response

    active_tenant = request.session.get("active_tenant_id")
    if not active_tenant:
        return JSONResponse(
            status_code=403, content=err("NO_TENANT", "No active tenant for this session")
        )

    downstream = await get_report_api(
        "/api/finance/dashboard/summary", params={"tenant_id": active_tenant}
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


def _period_params(bulan: int | None, tahun: int | None) -> dict:
    params: dict = {}
    if bulan is not None:
        params["bulan"] = bulan
    if tahun is not None:
        params["tahun"] = tahun
    return params


@router.get("/keuangan")
async def keuangan(
    request: Request,
    _: str = Depends(require_menu("dashboard.keuangan")),
    bulan: int = None,
    tahun: int = None,
):
    """Bundle endpoint — backwards compat. FE baru pakai /keuangan/* per-chart."""
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    branch, branch_error = _account_scope(request)
    if branch_error is not None:
        return branch_error
    params = _period_params(bulan, tahun)
    if branch:
        params["branch"] = branch
    downstream = await get_report_api("/api/finance/dashboard/keuangan", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/keuangan/kpis")
async def keuangan_kpis(
    request: Request,
    _: str = Depends(require_menu("dashboard.keuangan")),
    bulan: int = None,
    tahun: int = None,
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    downstream = await get_report_api(
        "/api/finance/dashboard/keuangan/kpis", params=_period_params(bulan, tahun)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/keuangan/trend")
async def keuangan_trend(
    request: Request,
    _: str = Depends(require_menu("dashboard.keuangan")),
    bulan: int = None,
    tahun: int = None,
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    downstream = await get_report_api(
        "/api/finance/dashboard/keuangan/trend", params=_period_params(bulan, tahun)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/keuangan/anggaran")
async def keuangan_anggaran(
    request: Request,
    _: str = Depends(require_menu("dashboard.keuangan")),
    tahun: int = None,
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    params: dict = {}
    if tahun is not None:
        params["tahun"] = tahun
    downstream = await get_report_api("/api/finance/dashboard/keuangan/anggaran", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/keuangan/rekening")
async def keuangan_rekening(
    request: Request,
    _: str = Depends(require_menu("dashboard.keuangan")),
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    branch, branch_error = _account_scope(request)
    if branch_error is not None:
        return branch_error
    downstream = await get_report_api(
        "/api/finance/dashboard/keuangan/rekening",
        params={"branch": branch} if branch else None,
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/penyaluran")
async def penyaluran(
    request: Request,
    _: str = Depends(require_menu("dashboard.penyaluran")),
    bulan: int = None,
    tahun: int = None,
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    downstream = await get_report_api("/api/finance/dashboard/penyaluran", params=_period_params(bulan, tahun))
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/keuangan/asnaf")
async def keuangan_asnaf(
    request: Request,
    _: str = Depends(require_menu("dashboard.keuangan")),
    bulan: int = None,
    tahun: int = None,
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    downstream = await get_report_api(
        "/api/finance/dashboard/keuangan/asnaf", params=_period_params(bulan, tahun)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/penyaluran/kpis")
async def penyaluran_kpis(
    request: Request,
    _: str = Depends(require_menu("dashboard.penyaluran")),
    bulan: int = None,
    tahun: int = None,
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    downstream = await get_report_api(
        "/api/finance/dashboard/penyaluran/kpis", params=_period_params(bulan, tahun)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/penyaluran/anggaran")
async def penyaluran_anggaran(
    request: Request,
    _: str = Depends(require_menu("dashboard.penyaluran")),
    tahun: int = None,
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    params: dict = {}
    if tahun is not None:
        params["tahun"] = tahun
    downstream = await get_report_api("/api/finance/dashboard/penyaluran/anggaran", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/penyaluran/memo")
async def penyaluran_memo(
    request: Request,
    _: str = Depends(require_menu("dashboard.penyaluran")),
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    downstream = await get_report_api("/api/finance/dashboard/penyaluran/memo")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/penghimpunan/kpis")
async def penghimpunan_kpis(
    request: Request,
    _: str = Depends(require_menu("dashboard.penghimpunan")),
    bulan: int = None,
    tahun: int = None,
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    downstream = await get_report_api(
        "/api/finance/dashboard/penghimpunan/kpis", params=_period_params(bulan, tahun)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/penghimpunan/trend")
async def penghimpunan_trend(
    request: Request,
    _: str = Depends(require_menu("dashboard.penghimpunan")),
    bulan: int = None,
    tahun: int = None,
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    downstream = await get_report_api(
        "/api/finance/dashboard/penghimpunan/trend", params=_period_params(bulan, tahun)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/penghimpunan/breakdown")
async def penghimpunan_breakdown(
    request: Request,
    _: str = Depends(require_menu("dashboard.penghimpunan")),
    bulan: int = None,
    tahun: int = None,
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    downstream = await get_report_api(
        "/api/finance/dashboard/penghimpunan/breakdown", params=_period_params(bulan, tahun)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/penghimpunan/top-donor")
async def penghimpunan_top_donor(
    request: Request,
    _: str = Depends(require_menu("dashboard.penghimpunan")),
    bulan: int = None,
    tahun: int = None,
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    downstream = await get_report_api(
        "/api/finance/dashboard/penghimpunan/top-donor", params=_period_params(bulan, tahun)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/penghimpunan")
async def penghimpunan(
    request: Request,
    _: str = Depends(require_menu("dashboard.penghimpunan")),
    bulan: int = None,
    tahun: int = None,
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    downstream = await get_report_api("/api/finance/dashboard/penghimpunan", params=_period_params(bulan, tahun))
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())
