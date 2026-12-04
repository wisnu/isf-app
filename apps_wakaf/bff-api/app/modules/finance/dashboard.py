"""Dashboard BFF routes → report-api (portal WAKAF, mirror zakat).

Scope cabang (L-g/L-k, A11 — docs/todos/2026-12-04-005-dashboard-consolidation/specs.md):
- Dashboard biasa (overview/finance/distribution) SELALU per cabang. Cabang efektif
  diputuskan dari session (`_dashboard_branch`), lalu dikirim ke report-api sebagai `branch`:
    single → primary_branch; param `branch` lain → 403 BRANCH_DENIED.
    all    → param `branch` (default primary_branch → DEFAULT_BRANCH; "ALL" = default).
- Dashboard Konsolidasi (`/consolidated/*`): agregat seluruh cabang. Wajib menu
  `dashboard.consolidated` DAN branch_access='all'; report-api dipanggil tanpa `branch`.
Wakaf (specs § Wakaf): path lama `/keuangan/*`, `/penyaluran/*`, `/penghimpunan/*` + bundle
dihapus (menu key Indonesia lama sudah tidak ada di isf_auth_wakaf); daftar cabang dari
report-api `/branches` (api-python wakaf belum punya lookup cabang).
"""

from __future__ import annotations

import re

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import AppHTTPError, current_user_id_or_401, require_any_menu, require_menu
from app.services.proxy import get_report_api
from app.services.session_ctx import DEFAULT_BRANCH
from app.shared.response import err

# Menu key dashboard (lihat web-vue shared/constants/menu-keys.ts + routes.ts).
# Widget finance/* dipakai DashboardView (overview) dan DashboardFinanceView.
_OVERVIEW = require_any_menu("dashboard.overview", action="view")
_FINANCE = require_any_menu("dashboard.overview", "dashboard.finance", action="view")
_DISTRIBUTION = require_any_menu("dashboard.distribution", action="view")
_ANY_DASHBOARD = require_any_menu(
    "dashboard.overview", "dashboard.finance", "dashboard.distribution",
    "dashboard.consolidated", action="view",
)
_CONSOLIDATED = require_menu("dashboard.consolidated", action="view")

_BRANCH_RE = re.compile(r"^[A-Za-z0-9]{1,20}$")

router = APIRouter(prefix="/api/finance/dashboard", tags=["dashboard"])

_Month = Query(default=None, ge=1, le=12)
_Year = Query(default=None, ge=1900, le=2999)


# ── Scope helpers ────────────────────────────────────────────────────────────

def _dashboard_branch(request: Request, requested: str | None) -> str:
    """Cabang efektif dashboard biasa — tidak pernah None (A11)."""
    req = (requested or "").strip()
    if req.upper() == "ALL":
        req = ""
    if req and not _BRANCH_RE.match(req):
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Kode cabang tidak valid"))
    primary = (request.session.get("primary_branch") or "").strip()
    if request.session.get("branch_access", "single") == "all":
        return req or primary or DEFAULT_BRANCH
    if not primary:
        raise AppHTTPError(403, err("BRANCH_DENIED", "User tidak punya cabang default"))
    if req and req != primary:
        raise AppHTTPError(
            403, err("BRANCH_DENIED", "Anda hanya boleh mengakses cabang sendiri")
        )
    return primary


def _require_all_access(request: Request) -> None:
    if request.session.get("branch_access", "single") != "all":
        raise AppHTTPError(
            403,
            err(
                "BRANCH_DENIED",
                "Dashboard konsolidasi hanya untuk user dengan akses seluruh cabang",
            ),
        )


def _period_params(month: int | None, year: int | None) -> dict:
    params: dict = {}
    if month is not None:
        params["month"] = month
    if year is not None:
        params["year"] = year
    return params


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
    # Cabang efektif ikut dikembalikan agar FE menampilkan label dari keputusan server.
    if (
        downstream.status_code == 200
        and isinstance(body, dict)
        and isinstance(body.get("data"), dict)
        and params
        and "branch" in params
    ):
        body["data"]["branch"] = params["branch"]
    return JSONResponse(status_code=downstream.status_code, content=body)


async def _branch_proxy(
    request: Request, path: str, branch: str | None, extra: dict | None = None
) -> JSONResponse:
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    params = {**(extra or {}), "branch": _dashboard_branch(request, branch)}
    return await _proxy_report(f"/api/finance/dashboard{path}", params=params)


async def _consolidated_proxy(request: Request, path: str, extra: dict | None = None) -> JSONResponse:
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    _require_all_access(request)
    # Sengaja TANPA `branch`: agregat seluruh cabang. Param branch klien tidak dibaca.
    return await _proxy_report(f"/api/finance/dashboard{path}", params=extra or None)


# ── Summary (dummy per tenant) ───────────────────────────────────────────────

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


# ── Daftar cabang untuk filter dashboard ─────────────────────────────────────

@router.get("/branches")
async def branches(request: Request, _gate: str = Depends(_ANY_DASHBOARD)):
    """Opsi filter cabang: single → hanya primary_branch; all → seluruh cabang aktif."""
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    try:
        downstream = await get_report_api("/api/finance/dashboard/branches")
        content = downstream.json()
    except (httpx.HTTPError, ValueError):
        return JSONResponse(
            status_code=502,
            content=err("UPSTREAM_ERROR", "Daftar cabang tidak dapat dimuat"),
        )
    if downstream.status_code != 200:
        return JSONResponse(
            status_code=downstream.status_code,
            content=content if isinstance(content, dict) else err(
                "UPSTREAM_ERROR", "Daftar cabang tidak dapat dimuat"
            ),
        )

    inner = content.get("data") if isinstance(content, dict) else None
    rows = inner.get("branches") if isinstance(inner, dict) else None
    rows = [r for r in (rows or []) if isinstance(r, dict) and r.get("branch_code")]
    primary = (request.session.get("primary_branch") or "").strip()
    access = request.session.get("branch_access", "single")
    if access != "all":
        rows = [r for r in rows if r.get("branch_code") == primary]
    default = _dashboard_branch(request, None) if (access == "all" or primary) else None
    return JSONResponse(
        status_code=200,
        content={
            "data": {
                # Kunci `data` = kontrak shared/components/BranchSelect.vue.
                "data": [
                    {"branch_code": r["branch_code"], "branch_name": r.get("branch_name")}
                    for r in rows
                ],
                "default_branch": default,
                "branch_access": "all" if access == "all" else "single",
            },
            "meta": content.get("meta", {}) if isinstance(content, dict) else {},
        },
    )


# ── Per-chart endpoints (per cabang) ─────────────────────────────────────────

@router.get("/finance/kpis")
async def finance_kpis(request: Request, month: int | None = _Month, year: int | None = _Year,
                       branch: str | None = None, _gate: str = Depends(_FINANCE)):
    return await _branch_proxy(request, "/finance/kpis", branch, _period_params(month, year))


@router.get("/finance/trend")
async def finance_trend(request: Request, month: int | None = _Month, year: int | None = _Year,
                        branch: str | None = None, _gate: str = Depends(_FINANCE)):
    return await _branch_proxy(request, "/finance/trend", branch, _period_params(month, year))


@router.get("/finance/asnaf")
async def finance_asnaf(request: Request, month: int | None = _Month, year: int | None = _Year,
                        branch: str | None = None, _gate: str = Depends(_FINANCE)):
    return await _branch_proxy(request, "/finance/asnaf", branch, _period_params(month, year))


@router.get("/finance/budget")
async def finance_budget(request: Request, year: int | None = _Year,
                         branch: str | None = None, _gate: str = Depends(_FINANCE)):
    return await _branch_proxy(request, "/finance/budget", branch, _period_params(None, year))


@router.get("/finance/account")
@router.get("/finance/rekening")
async def finance_account(request: Request, branch: str | None = None,
                          _gate: str = Depends(_FINANCE)):
    return await _branch_proxy(request, "/finance/account", branch)


@router.get("/fund-distribution/kpis")
async def fund_distribution_kpis(request: Request, month: int | None = _Month,
                                 year: int | None = _Year, branch: str | None = None,
                                 _gate: str = Depends(_DISTRIBUTION)):
    return await _branch_proxy(
        request, "/fund-distribution/kpis", branch, _period_params(month, year)
    )


@router.get("/fund-distribution/budget")
async def fund_distribution_budget(request: Request, year: int | None = _Year,
                                   branch: str | None = None,
                                   _gate: str = Depends(_DISTRIBUTION)):
    return await _branch_proxy(
        request, "/fund-distribution/budget", branch, _period_params(None, year)
    )


@router.get("/fund-distribution/memo")
async def fund_distribution_memo(request: Request, branch: str | None = None,
                                 _gate: str = Depends(_DISTRIBUTION)):
    return await _branch_proxy(request, "/fund-distribution/memo", branch)


# ── Dashboard Konsolidasi (seluruh cabang; all-access + menu) ────────────────

@router.get("/consolidated/kpis")
async def consolidated_kpis(request: Request, month: int | None = _Month,
                            year: int | None = _Year, _gate: str = Depends(_CONSOLIDATED)):
    return await _consolidated_proxy(request, "/finance/kpis", _period_params(month, year))


@router.get("/consolidated/trend")
async def consolidated_trend(request: Request, month: int | None = _Month,
                             year: int | None = _Year, _gate: str = Depends(_CONSOLIDATED)):
    return await _consolidated_proxy(request, "/finance/trend", _period_params(month, year))


@router.get("/consolidated/asnaf")
async def consolidated_asnaf(request: Request, month: int | None = _Month,
                             year: int | None = _Year, _gate: str = Depends(_CONSOLIDATED)):
    return await _consolidated_proxy(request, "/finance/asnaf", _period_params(month, year))


@router.get("/consolidated/budget")
async def consolidated_budget(request: Request, year: int | None = _Year,
                              _gate: str = Depends(_CONSOLIDATED)):
    return await _consolidated_proxy(request, "/finance/budget", _period_params(None, year))


@router.get("/consolidated/by-branch")
async def consolidated_by_branch(request: Request, month: int | None = _Month,
                                 year: int | None = _Year, _gate: str = Depends(_CONSOLIDATED)):
    return await _consolidated_proxy(
        request, "/consolidated/by-branch", _period_params(month, year)
    )
