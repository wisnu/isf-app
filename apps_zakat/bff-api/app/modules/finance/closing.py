"""Tutup Buku & BackDate — proxy ke api-python /api/finance/closing.

Baca: `status`, `precheck`, `pending`. Tulis: `close-day` & `backdate` **selalu maker-checker** —
BFF whitelist field lalu memanggil `monitoring/authorization/save-and-submit/`
(entity `accounting_close_day` / `accounting_backdate`). Tidak ada endpoint tulis langsung di api-python.

Data global: tanpa branch scope baca; pengajuan hanya oleh user `branch_access='all'` ATAU kantor
pusat ('001') — `require_global_submit`. Identitas pelaku dari session; `run_token`/`summary`
distempel guard server (BFF tidak mengirimnya).
"""

from __future__ import annotations

from datetime import date as _date
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.finance.monitoring import require_global_submit
from app.services.auth import require_menu
from app.services.proxy import get_api_python, post_api_python
from app.services.session_ctx import resolve_branch, session_user_id

_MENU = "finance.closing"
_MENU_CLOSE_DAY = "finance.closing.close_day"
_MENU_BACKDATE = "finance.closing.backdate"
_UPSTREAM = "/api/finance/closing"
_SAVE_AND_SUBMIT = "/api/finance/monitoring/authorization/save-and-submit/"
_MODULE = "keuangan"
_ENTITY_CLOSE_DAY = "accounting_close_day"
_ENTITY_BACKDATE = "accounting_backdate"
_ISO_DATE = r"^\d{4}-\d{2}-\d{2}$"
_MAX_NOTES = 200
_MIN_REASON = 10
_MAX_REASON = 200

router = APIRouter(prefix="/api/finance/closing", tags=["closing"])


def _check_iso(value: str) -> str:
    try:
        _date.fromisoformat(value)
    except ValueError:
        raise ValueError("Tanggal tidak valid (format YYYY-MM-DD)") from None
    return value


@router.get("/status")
async def status(_: str = Depends(require_menu(_MENU))):
    downstream = await get_api_python(f"{_UPSTREAM}/status")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/precheck")
async def precheck(
    process_date: str = Query(..., pattern=_ISO_DATE),
    _: str = Depends(require_menu(_MENU)),
):
    try:
        _check_iso(process_date)
    except ValueError:
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": "Tanggal tidak valid", "details": None}},
        )
    downstream = await get_api_python(f"{_UPSTREAM}/precheck", params={"process_date": process_date})
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/pending")
async def pending(_: str = Depends(require_menu(_MENU))):
    downstream = await get_api_python(f"{_UPSTREAM}/pending")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── Tulis (maker-checker) ─────────────────────────────────────────────────────

class _DatesBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    process_date: str = Field(pattern=_ISO_DATE)
    expected_active_date: str = Field(pattern=_ISO_DATE)

    @field_validator("process_date", "expected_active_date")
    @classmethod
    def _iso(cls, v: str) -> str:
        return _check_iso(v)


class CloseDayBody(_DatesBody):
    """Whitelist field Tutup Buku. Field asing (user_id, branch_code, run_token, ...) → 422."""

    notes: str | None = Field(default=None, max_length=_MAX_NOTES * 4)

    @field_validator("notes")
    @classmethod
    def _notes(cls, v: str | None) -> str | None:
        if v is None:
            return None
        text = v.strip()
        if len(text) > _MAX_NOTES:
            raise ValueError(f"Catatan maksimal {_MAX_NOTES} karakter")
        return text or None


class BackdateBody(_DatesBody):
    """Whitelist field BackDate. `reason` wajib 10–200 karakter."""

    reason: str = Field(max_length=_MAX_REASON * 4)

    @field_validator("reason")
    @classmethod
    def _reason(cls, v: str) -> str:
        text = v.strip()
        if len(text) < _MIN_REASON:
            raise ValueError(f"Alasan wajib diisi (minimal {_MIN_REASON} karakter)")
        if len(text) > _MAX_REASON:
            raise ValueError(f"Alasan maksimal {_MAX_REASON} karakter")
        return text


def _submission_id(content: Any) -> Any:
    node = content.get("data") if isinstance(content, dict) else None
    for _ in range(2):
        if isinstance(node, dict):
            if "submission_id" in node:
                return node["submission_id"]
            node = node.get("data")
    return None


async def _audit(request: Request, event: str, payload: dict[str, Any]) -> None:
    """Audit metadata saja (tanpa notes/reason); tidak boleh menggagalkan alur utama."""
    audit = getattr(request.app.state, "audit", None)
    if audit is None:
        return
    try:
        await audit.log(event, user_id=session_user_id(request), payload=payload)
    except Exception:  # noqa: BLE001
        pass


async def _submit(
    request: Request, entity: str, payload: dict[str, Any], menu_key: str, audit_meta: dict[str, Any],
) -> JSONResponse:
    user_id = session_user_id(request)
    branch = resolve_branch(request, None)  # informasional; selalu dari session
    downstream = await post_api_python(
        _SAVE_AND_SUBMIT,
        json_body={"entity_type": entity, "module": _MODULE, "payload": payload},
        params={"user_id": user_id, "branch_code": branch},
    )
    content = downstream.json()
    if downstream.status_code < 300:
        await _audit(
            request,
            f"{entity}_submitted",
            {"menu_key": menu_key, "entity_type": entity,
             "submission_id": _submission_id(content), **audit_meta},
        )
    return JSONResponse(status_code=downstream.status_code, content=content)


@router.post("/close-day")
async def close_day(
    request: Request,
    body: CloseDayBody,
    _: str = Depends(require_menu(_MENU_CLOSE_DAY, action="edit")),
    __: None = Depends(require_global_submit),
):
    payload: dict[str, Any] = {
        "action": "close_day",
        "process_date": body.process_date,
        "expected_active_date": body.expected_active_date,
    }
    if body.notes:
        payload["notes"] = body.notes
    return await _submit(
        request, _ENTITY_CLOSE_DAY, payload, _MENU_CLOSE_DAY, {"process_date": body.process_date}
    )


@router.post("/backdate")
async def backdate(
    request: Request,
    body: BackdateBody,
    _: str = Depends(require_menu(_MENU_BACKDATE, action="edit")),
    __: None = Depends(require_global_submit),
):
    payload: dict[str, Any] = {
        "action": "backdate",
        "process_date": body.process_date,
        "expected_active_date": body.expected_active_date,
        "reason": body.reason,
    }
    return await _submit(
        request, _ENTITY_BACKDATE, payload, _MENU_BACKDATE, {"process_date": body.process_date}
    )
