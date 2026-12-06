"""BFF — HR Cuti Kerja & Plafond (Grup 6): plafond, pengajuan, tinjauan (tahap 1), aktivasi (tahap 2).

KONTRAK (lihat docstring `api-python/app/modules/hr/leave/router.py`):
- `viewer_user_id`, `pii_tier` (dari role session), `scope_branch` SELALU dari session.
- Body mutasi: `actor_user_id` DITIMPA dari session (body klien tidak dipercaya).
- Whitelist body; field tak dikenal → 422. `employee_id` pengajuan dipaksa ke karyawan login untuk non-HR
  (tanpa menu `hr.leave.quota`); api-python juga memaksanya.
- Audit hanya metadata (ID, menu_key, aksi, keputusan) — tanpa alamat cuti, alasan, atau PII.
"""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, Depends, Query, Request

from app.modules.hr._common import (
    IdPath,
    IntId,
    audit_hr,
    read_scope,
    relay,
    require_any_menu_actions,
)
from app.services.auth import AppHTTPError, has_menu, require_menu, require_any_menu
from app.services.proxy import get_api_python, post_api_python
from app.services.session_ctx import session_user_id
from app.shared.response import err
from app.shared.urlpath import seg

router = APIRouter(prefix="/api/hr/leave", tags=["hr-leave"])

_B = "/api/hr/leave"
_QUOTA = "hr.leave.quota"
_REQUEST = "hr.leave.request"
_REVIEW = "hr.leave.review"
_ACTIVATION = "hr.leave.activation"
_HISTORY = "hr.leave.history"

_YEAR = r"^[0-9]{4}$"

# Whitelist body per endpoint (selaras schema api-python). `actor_user_id` ditambahkan server.
_QUOTA_CREATE_KEYS = ("employee_id", "current_year", "current_year_plafond")
_QUOTA_UPDATE_KEYS = (
    "previous_year_plafond", "current_year_plafond", "is_previous_allowance_taken",
    "previous_allowance_date", "is_current_allowance_taken", "current_allowance_date",
)
_ROLLOVER_KEYS = ("year",)
_REQUEST_KEYS = (
    "employee_id", "application_date", "offwork_address", "leave_type", "regular", "maternity", "permit",
)
_REVIEW_KEYS = ("decision", "rejection_reason")
_ACTIVATE_KEYS = ("allowance_taken_date",)

# Identitas/scope dari klien: dibuang diam-diam, lalu diisi dari session.
_IGNORED_IDENTITY_KEYS = frozenset({
    "actor_user_id", "viewer_user_id", "pii_tier", "scope_branch", "is_hr_admin",
})

# Gerbang baca detail pengajuan: tinjauan/aktivasi/riwayat, atau pemohon (api-python membatasi kepemilikan).
_DETAIL_GATE = (
    (_REVIEW, "detail"), (_ACTIVATION, "detail"), (_HISTORY, "detail"), (_REQUEST, "view"),
)
_LIST_GATE_KEYS = (_REVIEW, _ACTIVATION, _HISTORY, _REQUEST)


async def _json_body(request: Request) -> Any:
    try:
        return await request.json()
    except ValueError:
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Body JSON tidak valid"))


def _body(raw: Any, allowed: tuple[str, ...]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Body harus berupa objek JSON"))
    candidates = {k: v for k, v in raw.items() if k not in _IGNORED_IDENTITY_KEYS}
    if set(candidates) - set(allowed):
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Field body tidak diizinkan"))
    return {k: candidates[k] for k in allowed if k in candidates}


def _with_actor(body: dict[str, Any], request: Request) -> dict[str, Any]:
    body["actor_user_id"] = session_user_id(request)
    return body


def _ctx(request: Request) -> dict[str, Any]:
    """Konteks baca/tulis dari session: scope cabang, tier PII, viewer."""
    return read_scope(request)


def _data(resp: httpx.Response) -> dict[str, Any]:
    try:
        content = resp.json()
    except ValueError:
        return {}
    data = content.get("data") if isinstance(content, dict) else None
    return data if isinstance(data, dict) else {}


async def _audit_ok(
    request: Request, resp: httpx.Response, event: str, user_id: str, *, menu_key: str,
    keys: tuple[str, ...] = (), extra: dict[str, Any] | None = None,
) -> None:
    if resp.status_code >= 300:
        return
    data = _data(resp)
    payload: dict[str, Any] = {"menu_key": menu_key}
    for key in keys:
        value = data.get(key)
        if isinstance(value, (int, str)) and not isinstance(value, bool):
            payload[key] = value
    payload.update(extra or {})
    await audit_hr(request, event, user_id, payload)


# ── Plafond (route statis dulu) ──────────────────────────────────────────────


@router.get("/quotas/my")
async def my_quota(request: Request, _: str = Depends(require_menu(_REQUEST, "view"))):
    return relay(await get_api_python(
        f"{_B}/quotas/my", params={"viewer_user_id": session_user_id(request)},
    ))


@router.post("/quotas/sync-missing")
async def sync_missing_quotas(
    request: Request,
    user_id: str = Depends(require_menu(_QUOTA, "tambah")),
):
    resp = await post_api_python(
        f"{_B}/quotas/sync-missing", json_body=_with_actor({}, request), params=_ctx(request),
    )
    await _audit_ok(request, resp, "leave_quota_synced", user_id, menu_key=_QUOTA)
    return relay(resp)


@router.post("/quotas/reset-previous")
async def reset_previous_quotas(
    request: Request,
    user_id: str = Depends(require_menu(_QUOTA, "edit")),
):
    resp = await post_api_python(
        f"{_B}/quotas/reset-previous", json_body=_with_actor({}, request), params=_ctx(request),
    )
    await _audit_ok(request, resp, "leave_quota_reset_previous", user_id, menu_key=_QUOTA)
    return relay(resp)


@router.post("/quotas/year-rollover")
async def year_rollover(
    request: Request,
    user_id: str = Depends(require_menu(_QUOTA, "edit")),
):
    body = _with_actor(_body(await _json_body(request), _ROLLOVER_KEYS), request)
    resp = await post_api_python(f"{_B}/quotas/year-rollover", json_body=body, params=_ctx(request))
    await _audit_ok(request, resp, "leave_year_rollover", user_id, menu_key=_QUOTA,
                    extra={"year": body.get("year")})
    return relay(resp)


@router.get("/quotas")
async def list_quotas(
    request: Request,
    _: str = Depends(require_menu(_QUOTA, "view")),
    search: str | None = Query(default=None, max_length=100),
    year: str | None = Query(default=None, pattern=_YEAR),
    allowance_taken: str | None = Query(default=None, pattern=r"^[TF]$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    params: dict[str, Any] = {**_ctx(request), "page": page, "page_size": page_size}
    for key, value in (("search", search), ("year", year), ("allowance_taken", allowance_taken)):
        if value:
            params[key] = value
    return relay(await get_api_python(f"{_B}/quotas", params=params))


@router.post("/quotas", status_code=201)
async def create_quota(request: Request, user_id: str = Depends(require_menu(_QUOTA, "tambah"))):
    body = _with_actor(_body(await _json_body(request), _QUOTA_CREATE_KEYS), request)
    resp = await post_api_python(f"{_B}/quotas", json_body=body, params=_ctx(request))
    await _audit_ok(request, resp, "leave_quota_created", user_id, menu_key=_QUOTA,
                    extra={"employee_id": body.get("employee_id")})
    return relay(resp)


@router.put("/quotas/{employee_id}")
async def update_quota(
    employee_id: IdPath,
    request: Request,
    user_id: str = Depends(require_menu(_QUOTA, "edit")),
):
    body = _with_actor(_body(await _json_body(request), _QUOTA_UPDATE_KEYS), request)
    resp = await post_api_python(
        f"{_B}/quotas/{seg(employee_id)}", json_body=body, method="PUT", params=_ctx(request),
    )
    await _audit_ok(request, resp, "leave_quota_updated", user_id, menu_key=_QUOTA,
                    extra={"employee_id": employee_id})
    return relay(resp)


# ── Pengajuan (route statis dulu) ────────────────────────────────────────────


@router.get("/requests")
async def list_requests(
    request: Request,
    _: str = Depends(require_any_menu(*_LIST_GATE_KEYS, action="view")),
    stage: str = Query(default="mine", max_length=30),
    search: str | None = Query(default=None, max_length=100),
    leave_type: str | None = Query(default=None, pattern=r"^[RMP]$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    params: dict[str, Any] = {**_ctx(request), "stage": stage, "page": page, "page_size": page_size}
    if search:
        params["search"] = search
    if leave_type:
        params["leave_type"] = leave_type
    return relay(await get_api_python(f"{_B}/requests", params=params))


@router.post("/requests", status_code=201)
async def create_request(request: Request, user_id: str = Depends(require_menu(_REQUEST, "tambah"))):
    body = _body(await _json_body(request), _REQUEST_KEYS)
    if not await has_menu(request, _QUOTA, "view"):
        body.pop("employee_id", None)  # non-HR: api-python memaksa ke karyawan login
    body = _with_actor(body, request)
    resp = await post_api_python(f"{_B}/requests", json_body=body, params=_ctx(request))
    await _audit_ok(request, resp, "leave_request_created", user_id, menu_key=_REQUEST,
                    keys=("offwork_id",), extra={"leave_type": body.get("leave_type")})
    return relay(resp)


@router.get("/requests/{offwork_id}")
async def get_request(
    offwork_id: IntId,
    request: Request,
    _: str = Depends(require_any_menu_actions(*_DETAIL_GATE)),
):
    return relay(await get_api_python(f"{_B}/requests/{offwork_id}", params=_ctx(request)))


@router.post("/requests/{offwork_id}/review")
async def review_request(
    offwork_id: IntId,
    request: Request,
    user_id: str = Depends(require_menu(_REVIEW, "edit")),
):
    body = _with_actor(_body(await _json_body(request), _REVIEW_KEYS), request)
    resp = await post_api_python(
        f"{_B}/requests/{offwork_id}/review", json_body=body, params=_ctx(request),
    )
    await _audit_ok(request, resp, "leave_request_reviewed", user_id, menu_key=_REVIEW,
                    extra={"offwork_id": offwork_id, "decision": body.get("decision")})
    return relay(resp)


@router.post("/requests/{offwork_id}/activate")
async def activate_request(
    offwork_id: IntId,
    request: Request,
    user_id: str = Depends(require_menu(_ACTIVATION, "edit")),
):
    body = _with_actor(_body(await _json_body(request), _ACTIVATE_KEYS), request)
    resp = await post_api_python(
        f"{_B}/requests/{offwork_id}/activate", json_body=body, params=_ctx(request),
    )
    await _audit_ok(request, resp, "leave_request_activated", user_id, menu_key=_ACTIVATION,
                    extra={"offwork_id": offwork_id})
    return relay(resp)
