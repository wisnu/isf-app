"""BFF — 8 laporan penghimpunan (grup FUND-009 B) + 2 lookup. Proxy ke report-api.

Prefix `/api/fundraising/report`. Tiap laporan: JSON paged + `/export.xlsx`.
- `require_menu('fundraising.report.<key>')` per endpoint (lookup di bawah menu laporan pemakainya).
- `branch` TIDAK pernah diteruskan dari client apa adanya: `_resolve_branch` menetapkan cabang efektif
  (user single terkunci ke primary_branch; cabang lain -> 403 BRANCH_DENIED).
- Hanya query param dalam allowlist per laporan yang diteruskan ke report-api (param tak dikenal dibuang).
- audit_log: hanya nama laporan + filter non-PII (tanpa donor_id / kata kunci pencarian / nama).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.services.auth import current_user_id_or_401, require_menu
from app.services.proxy import get_report_api, stream_report_export
from app.shared.response import err

router = APIRouter(prefix="/api/fundraising/report", tags=["fundraising-report"])

_MENU = "fundraising.report."
_PAGING = ("page", "page_size")
_DATE_RANGE = ("date_from", "date_to")

# key laporan -> (parameter filter yang diteruskan ke report-api)
_REPORTS: dict[str, tuple[str, ...]] = {
    "donor-data": ("donor_type", "join_date_from", "join_date_to"),
    "top-donor": (*_DATE_RANGE, "limit"),
    "donor-transaction": (*_DATE_RANGE, "donor_id"),
    "collection-target": ("year",),
    "hc-upload": ("batch_id", "tab"),
    "hc-recap": _DATE_RANGE,
    "marketer-data": ("marketer_type", "join_date_from", "join_date_to"),
    "marketer-target": ("year",),
}

# Filter yang boleh masuk audit_log (non-PII). donor_id / q sengaja tidak ada.
_AUDIT_KEYS = ("date_from", "date_to", "year", "donor_type", "marketer_type",
               "join_date_from", "join_date_to", "batch_id", "limit")


def _resolve_branch(request: Request, branch: str | None) -> tuple[str | None, JSONResponse | None]:
    access = request.session.get("branch_access", "single")
    primary = request.session.get("primary_branch")
    bp = (branch or "").strip()
    is_all_req = bp == "" or bp.upper() == "ALL"

    if access == "all":
        return (None if is_all_req else bp), None

    if not primary:
        return None, JSONResponse(
            status_code=403, content=err("BRANCH_DENIED", "User tidak punya cabang default")
        )
    if bp == "" or bp == primary:
        return primary, None
    return None, JSONResponse(
        status_code=403,
        content=err("BRANCH_DENIED", "Anda hanya boleh mengakses cabang sendiri"),
    )


def _forward_params(request: Request, allowed: tuple[str, ...], resolved: str | None) -> dict:
    """Hanya param allowlist yang non-kosong; `branch` selalu dari hasil resolve."""
    q = request.query_params
    params = {k: q[k] for k in allowed if q.get(k) not in (None, "")}
    if resolved:
        params["branch"] = resolved
    return params


async def _audit(request: Request, event: str, report: str, params: dict, user_id: str) -> None:
    audit = getattr(request.app.state, "audit", None)
    if audit is None:
        return
    payload = {"report": report, **{k: params[k] for k in _AUDIT_KEYS if k in params}}
    if "donor_id" in params:
        payload["donor_scope"] = "single"
    if "branch" in params:
        payload["branch"] = params["branch"]
    try:
        await audit.log(event, user_id=user_id, payload=payload)
    except Exception:  # noqa: BLE001 — audit gagal tidak boleh menggagalkan laporan
        pass


def _register(key: str, filters: tuple[str, ...]) -> None:
    menu = Depends(require_menu(_MENU + key))
    name = key.replace("-", "_")
    base = f"/api/fundraising/report/{key}"

    async def data(request: Request, _: str = menu):
        user_id, error = await current_user_id_or_401(request)
        if error is not None:
            return error
        resolved, branch_error = _resolve_branch(request, request.query_params.get("branch"))
        if branch_error is not None:
            return branch_error
        params = _forward_params(request, (*filters, *_PAGING), resolved)
        downstream = await get_report_api(base, params=params)
        if downstream.status_code == 200 and "tab" not in params and params.get("page", "1") == "1":
            await _audit(request, "report_viewed", key, params, user_id)
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    async def export(request: Request, _: str = menu):
        user_id, error = await current_user_id_or_401(request)
        if error is not None:
            return error
        resolved, branch_error = _resolve_branch(request, request.query_params.get("branch"))
        if branch_error is not None:
            return branch_error
        params = _forward_params(request, tuple(f for f in filters if f != "tab"), resolved)
        resp = await stream_report_export(
            f"{base}/export.xlsx", params=params,
            default_disposition=f'attachment; filename="laporan-{key}.xlsx"',
        )
        if resp.status_code == 200:
            await _audit(request, "report_exported", key, params, user_id)
        return resp

    data.__name__ = f"{name}_data"
    export.__name__ = f"{name}_export"
    router.add_api_route(f"/{key}", data, methods=["GET"])
    router.add_api_route(f"/{key}/export.xlsx", export, methods=["GET"])


for _key, _filters in _REPORTS.items():
    _register(_key, _filters)


# ── Lookup (ringan; di bawah menu laporan pemakainya) ────────────────────────

@router.get("/lookup/donors")
async def lookup_donors(request: Request, _: str = Depends(require_menu(_MENU + "donor-transaction"))):
    """Cari donatur untuk filter B3 (min 2 karakter; ter-scope cabang). Kata kunci tidak di-audit."""
    _uid, error = await current_user_id_or_401(request)
    if error is not None:
        return error
    resolved, branch_error = _resolve_branch(request, request.query_params.get("branch"))
    if branch_error is not None:
        return branch_error
    params = _forward_params(request, ("q",), resolved)
    downstream = await get_report_api("/api/fundraising/report/lookup/donors", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/lookup/hc-batches")
async def lookup_hc_batches(request: Request, _: str = Depends(require_menu(_MENU + "hc-upload"))):
    """Daftar batch upload HC untuk filter B5."""
    _uid, error = await current_user_id_or_401(request)
    if error is not None:
        return error
    downstream = await get_report_api("/api/fundraising/report/lookup/hc-batches")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())
