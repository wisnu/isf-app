"""Periode Akuntansi — proxy ke api-python /api/finance/master/accounting-period.

Baca (tahap 1): overview/periods/days + `next-year` & `pending` (tahap 2).
Tulis (tahap 2): Buat Tahun (`POST /years`) dan Tandai Hari Libur/Kerja (`PATCH /days/{date}`)
**selalu maker-checker** — BFF whitelist field lalu memanggil `monitoring/authorization/save-and-submit/`
(entity `accounting_year_create` / `accounting_day_update`). Tidak ada endpoint tulis langsung di api-python.

Data global (bukan per cabang): tidak ada branch scope baca. Pengajuan hanya boleh oleh user
`branch_access='all'` ATAU kantor pusat ('001') — `require_global_submit` (monitoring.py), juga
ditegakkan di jalur submit generik. Identitas pelaku selalu dari session; `summary`/`before`
distempel guard server (BFF tidak mengirimnya).
"""

from __future__ import annotations

from datetime import date as _date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.finance.monitoring import require_global_submit
from app.services.auth import require_menu
from app.services.proxy import get_api_python, post_api_python
from app.services.session_ctx import resolve_branch, session_user_id

_MENU = "finance.parameter.accounting_period"
_MENU_CREATE_YEAR = "finance.parameter.accounting_period.create_year"
_MENU_EDIT_DAY = "finance.parameter.accounting_period.edit_day"
_UPSTREAM = "/api/finance/master/accounting-period"
_SAVE_AND_SUBMIT = "/api/finance/monitoring/authorization/save-and-submit/"
_MODULE = "keuangan"  # konsisten dengan entity keuangan lain di otorisasi.entity_config
_ENTITY_YEAR = "accounting_year_create"
_ENTITY_DAY = "accounting_day_update"
_ISO_DATE = r"^\d{4}-\d{2}-\d{2}$"
_MAX_DESCRIPTION = 100
_MAX_HOLIDAYS = 366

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


@router.get("/next-year")
async def next_year(_: str = Depends(require_menu(_MENU))):
    downstream = await get_api_python(f"{_UPSTREAM}/next-year")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/pending")
async def pending(_: str = Depends(require_menu(_MENU))):
    downstream = await get_api_python(f"{_UPSTREAM}/pending")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── Tulis (maker-checker) ─────────────────────────────────────────────────────

def _check_iso(value: str) -> str:
    try:
        _date.fromisoformat(value)
    except ValueError:
        raise ValueError("Tanggal tidak valid (format YYYY-MM-DD)") from None
    return value


def _clean_description(value: str | None, *, allow_empty: bool) -> str | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        if allow_empty:
            return None
        raise ValueError("Keterangan tidak boleh kosong")
    return text


class CreateYearBody(BaseModel):
    """Whitelist field Buat Tahun. Field asing (user_id, branch_code, summary, ...) → 422."""

    model_config = ConfigDict(extra="forbid")

    year: int = Field(ge=1000, le=9999)
    description: str | None = Field(default=None, max_length=_MAX_DESCRIPTION * 4)
    holiday_dates: list[Annotated[str, Field(pattern=_ISO_DATE)]] = Field(
        default_factory=list, max_length=_MAX_HOLIDAYS
    )

    @field_validator("description")
    @classmethod
    def _description(cls, v: str | None) -> str | None:
        text = _clean_description(v, allow_empty=True)
        if text is not None and len(text) > _MAX_DESCRIPTION:
            raise ValueError(f"Keterangan maksimal {_MAX_DESCRIPTION} karakter")
        return text

    @field_validator("holiday_dates")
    @classmethod
    def _holidays(cls, v: list[str]) -> list[str]:
        return sorted({_check_iso(x) for x in v})


class UpdateDayBody(BaseModel):
    """Whitelist field Tandai Hari. `description` None/tidak dikirim = tidak diubah."""

    model_config = ConfigDict(extra="forbid")

    is_workday: bool
    description: str | None = Field(default=None, max_length=_MAX_DESCRIPTION * 4)

    @field_validator("description")
    @classmethod
    def _description(cls, v: str | None) -> str | None:
        text = _clean_description(v, allow_empty=False)
        if text is not None and len(text) > _MAX_DESCRIPTION:
            raise ValueError(f"Keterangan maksimal {_MAX_DESCRIPTION} karakter")
        return text


def _submission_id(content: Any) -> Any:
    """submission_id dari respons save-and-submit (flat atau bersarang `data.data`)."""
    node = content.get("data") if isinstance(content, dict) else None
    for _ in range(2):
        if isinstance(node, dict):
            if "submission_id" in node:
                return node["submission_id"]
            node = node.get("data")
    return None


async def _audit(request: Request, event: str, payload: dict[str, Any]) -> None:
    """Audit metadata saja (tanpa description/holiday_dates); tidak boleh menggagalkan alur utama."""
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
    # Data global: cabang submission hanya informasional, selalu dari session.
    branch = resolve_branch(request, None)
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


@router.post("/years")
async def create_year(
    request: Request,
    body: CreateYearBody,
    _: str = Depends(require_menu(_MENU_CREATE_YEAR, action="tambah")),
    __: None = Depends(require_global_submit),
):
    payload: dict[str, Any] = {
        "action": "create",
        "year": body.year,
        "description": body.description,
        "holiday_dates": body.holiday_dates,
    }
    return await _submit(request, _ENTITY_YEAR, payload, _MENU_CREATE_YEAR, {"year": body.year})


@router.patch("/days/{date}")
async def update_day(
    request: Request,
    body: UpdateDayBody,
    date: str = Path(..., pattern=_ISO_DATE),
    _: str = Depends(require_menu(_MENU_EDIT_DAY, action="edit")),
    __: None = Depends(require_global_submit),
):
    try:
        _check_iso(date)
    except ValueError:
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": "Tanggal tidak valid", "details": None}},
        )
    payload: dict[str, Any] = {"action": "update", "date": date, "is_workday": body.is_workday}
    if body.description is not None:
        payload["description"] = body.description
    return await _submit(request, _ENTITY_DAY, payload, _MENU_EDIT_DAY, {"date": date})
