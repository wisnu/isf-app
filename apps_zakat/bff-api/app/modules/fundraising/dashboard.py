"""BFF dashboard penghimpunan → report-api (read-only).

Prefix `/api/fundraising/dashboard`. Spec: docs/todos/2026-12-14-002-dashboard-penghimpunan/specs.md
- Gate menu `dashboard.collection` (view) untuk semua endpoint (D2); `top-donors` juga wajib
  `fundraising.report.top-donor` (D7 — nama donatur = PII).
- `queue`: flag `include_*` ke report-api diturunkan dari hak menu session per sumber (D8);
  flag dari klien diabaikan (param tak dikenal dibuang).
- Scope cabang: `_resolve_branch` menetapkan cabang efektif dari session. single → primary_branch dipaksa,
  cabang lain → 403 BRANCH_DENIED; all → kosong/ALL = seluruh cabang, selain itu regex (422).
  `branch` klien TIDAK pernah diteruskan apa adanya.
- `hc-status`: HC = total lembaga (tanpa scope cabang); `include_amounts` (nominal + uploader) hanya bila
  session branch_access='all' (Addendum B).
- Tidak ada audit tulis dan nama donatur tidak pernah masuk log/audit_log.
"""

from __future__ import annotations

import re

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import AppHTTPError, has_menu, require_any_menu, require_menu
from app.services.proxy import get_report_api
from app.shared.response import err

router = APIRouter(prefix="/api/fundraising/dashboard", tags=["fundraising-dashboard"])

MENU_DASHBOARD = "dashboard.collection"
# Status upload HC juga tampil di Dashboard Keuangan (operator upload HC = ACC/KEU).
MENU_DASHBOARD_FINANCE = "dashboard.finance"
# ... dan di Dashboard Overview (/). Nominal tetap hanya untuk branch_access='all'.
MENU_DASHBOARD_OVERVIEW = "dashboard.overview"
MENU_TOP_DONOR = "fundraising.report.top-donor"
# Sumber antrean → (menu pemberi hak, flag ke report-api)
QUEUE_SOURCES: dict[str, str] = {
    "finance.monitoring.authorization": "include_submissions",
    "finance.upload.collection.approve": "include_batches",
    "fundraising.donation.confirm": "include_donation_confirm",
}

_DASHBOARD = require_menu(MENU_DASHBOARD, action="view")
_TOP_DONOR = require_menu(MENU_TOP_DONOR, action="view")
_HC_STATUS = require_any_menu(
    MENU_DASHBOARD, MENU_DASHBOARD_FINANCE, MENU_DASHBOARD_OVERVIEW, action="view"
)

_BRANCH_RE = re.compile(r"^[A-Za-z0-9]{1,20}$")
_Month = Query(default=None, ge=1, le=12)
_Year = Query(default=None, ge=1900, le=2999)
_Limit = Query(default=None, ge=1, le=10)


def _resolve_branch(request: Request, branch: str | None) -> str | None:
    """Cabang efektif untuk report-api; None = seluruh cabang (hanya user branch_access='all')."""
    access = request.session.get("branch_access", "single")
    primary = (request.session.get("primary_branch") or "").strip()
    bp = (branch or "").strip()
    is_all_req = bp == "" or bp.upper() == "ALL"

    if access == "all":
        if is_all_req:
            return None
        if not _BRANCH_RE.match(bp):
            raise AppHTTPError(422, err("VALIDATION_ERROR", "Kode cabang tidak valid"))
        return bp

    if not primary:
        raise AppHTTPError(403, err("BRANCH_DENIED", "User tidak punya cabang default"))
    if is_all_req or bp == primary:  # kosong/ALL/primary → dipaksa primary (tidak pernah seluruh cabang)
        return primary
    raise AppHTTPError(403, err("BRANCH_DENIED", "Anda hanya boleh mengakses cabang sendiri"))


def _params(month: int | None, year: int | None, branch: str | None, **extra) -> dict:
    params: dict = {}
    if month is not None:
        params["month"] = month
    if year is not None:
        params["year"] = year
    if branch:
        params["branch"] = branch
    params.update({k: v for k, v in extra.items() if v is not None})
    return params


async def _proxy_report(path: str, params: dict | None = None) -> JSONResponse:
    """Proxy ke report-api; timeout → 504, gagal sambung → 502, non-JSON → UPSTREAM_ERROR."""
    try:
        downstream = await get_report_api(path, params=params)
    except httpx.TimeoutException:
        return JSONResponse(
            status_code=504,
            content=err("UPSTREAM_TIMEOUT", "Permintaan data dashboard melebihi batas waktu, silakan coba lagi"),
        )
    except httpx.HTTPError:
        return JSONResponse(
            status_code=502, content=err("UPSTREAM_ERROR", "Layanan dashboard tidak dapat dihubungi"),
        )
    try:
        body = downstream.json()
    except ValueError:
        return JSONResponse(
            status_code=downstream.status_code,
            content=err("UPSTREAM_ERROR", "Layanan dashboard tidak merespons dengan benar"),
        )
    return JSONResponse(status_code=downstream.status_code, content=body)


async def _proxy(request: Request, endpoint: str, params: dict) -> JSONResponse:
    return await _proxy_report(f"/api/fundraising/dashboard/{endpoint}", params=params)


@router.get("/kpis")
async def kpis(request: Request, month: int | None = _Month, year: int | None = _Year,
               branch: str | None = None, _gate: str = Depends(_DASHBOARD)):
    return await _proxy(request, "kpis", _params(month, year, _resolve_branch(request, branch)))


@router.get("/trend")
async def trend(request: Request, month: int | None = _Month, year: int | None = _Year,
                branch: str | None = None, _gate: str = Depends(_DASHBOARD)):
    return await _proxy(request, "trend", _params(month, year, _resolve_branch(request, branch)))


@router.get("/composition")
async def composition(request: Request, month: int | None = _Month, year: int | None = _Year,
                      branch: str | None = None, _gate: str = Depends(_DASHBOARD)):
    return await _proxy(request, "composition", _params(month, year, _resolve_branch(request, branch)))


@router.get("/top-donors")
async def top_donors(request: Request, month: int | None = _Month, year: int | None = _Year,
                     branch: str | None = None, limit: int | None = _Limit,
                     _gate: str = Depends(_DASHBOARD), _gate_donor: str = Depends(_TOP_DONOR)):
    params = _params(month, year, _resolve_branch(request, branch), limit=limit)
    return await _proxy(request, "top-donors", params)


@router.get("/queue")
async def queue(request: Request, branch: str | None = None, _gate: str = Depends(_DASHBOARD)):
    """Antrean kerja: tiap sumber hanya diminta ke report-api bila user punya menu sumbernya (D8)."""
    params = _params(None, None, _resolve_branch(request, branch))
    for menu_key, flag in QUEUE_SOURCES.items():
        if await has_menu(request, menu_key, "view"):
            params[flag] = 1
    return await _proxy(request, "queue", params)


@router.get("/hc-status")
async def hc_status(request: Request, year: int = Query(..., ge=1900, le=2999),
                    _gate: str = Depends(_HC_STATUS)):
    """Status upload HC per bulan (HC = total lembaga, tanpa scope cabang).

    Nominal & uploader hanya untuk branch_access='all' — diturunkan dari session; `include_amounts`
    dan `branch` dari klien diabaikan (param tak dikenal tidak diteruskan).
    """
    params: dict = {"year": year}
    if request.session.get("branch_access", "single") == "all":
        params["include_amounts"] = 1
    return await _proxy(request, "hc-status", params)
