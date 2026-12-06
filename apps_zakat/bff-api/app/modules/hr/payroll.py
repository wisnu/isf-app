"""BFF — HR Penggajian (Grup 7): parameter/skema/variabel, slip gaji, rekap gaji.

- Baca → api-python `/api/hr/payroll/...`; TULIS tidak punya endpoint api-python langsung: payload DISUSUN BFF
  (whitelist field via model pydantic, bukan passthrough) lalu dikirim ke `save-and-submit`
  (`hr_payroll_param` / `hr_salary_slip`). Server (guard) memvalidasi penuh & menghitung ulang item/total slip.
- Tier PII (`pii_tier`), `viewer_user_id` & scope cabang SELALU dari session (param klien bernama sama diabaikan).
  Tier payroll: ADM/ADMIN/GA/SPVGA/SPVKEU/SPVADM → `full`; selain itu → `self` (slip milik sendiri saja).
- Audit hanya metadata (kind, action, id, periode, submission_id) — TANPA nominal/rekening/formula.
- Urutan route: path statis (`lookups/*`, `calculate-preview`) sebelum `/{id}`.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.modules.hr._common import IdPath, IntId, audit_hr, relay
from app.services.auth import require_menu
from app.services.proxy import get_api_python, get_report_api, post_api_python, stream_report_export
from app.services.session_ctx import branch_scope, resolve_branch, session_user_id
from app.shared.urlpath import seg

router = APIRouter(prefix="/api/hr", tags=["hr-payroll"])

_M_GROUP = "hr.payroll.parameter-groups"
_M_ITEM = "hr.payroll.parameters"
_M_SCHEME = "hr.payroll.schemes"
_M_VARIABLE = "hr.payroll.variables"
_M_SLIP = "hr.payroll.slips"
_M_RECAP = "hr.report.payroll-recap"

_B = "/api/hr/payroll"
_SAVE_AND_SUBMIT = "/api/finance/monitoring/authorization/save-and-submit/"
_MODULE = "hr"
_ENTITY_PARAM = "hr_payroll_param"
_ENTITY_SLIP = "hr_salary_slip"

_FULL_ROLES = frozenset({"ADM", "ADMIN", "GA", "SPVGA", "SPVKEU", "SPVADM"})
_MAX_SCHEME_ITEMS = 60
_MAX_SLIP_ITEMS = 200
_MAX_AMOUNT = 1e13

VariableCode = Annotated[str, Path(pattern=r"^[A-Za-z0-9_.-]{1,10}$")]
MonthQuery = Annotated[int, Query(ge=1, le=12)]
YearQuery = Annotated[int, Query(ge=2000, le=2100)]
_Direction = Literal["M", "P", "M;P"]
_Flag = Literal["T", "F"]


def payroll_tier_for(request: Request) -> str:
    """Tier PII payroll dari role session (fail-closed: selain HR/keuangan = `self`)."""
    roles = {str(r).strip().upper() for r in (request.session.get("roles") or [])}
    return "full" if roles & _FULL_ROLES else "self"


def read_scope(request: Request) -> dict[str, str]:
    """Param baca: scope cabang, tier & viewer SEMUA dari session."""
    return {
        **branch_scope(request),
        "pii_tier": payroll_tier_for(request),
        "viewer_user_id": session_user_id(request),
    }


# ── Model payload (whitelist: field tak dikenal dibuang; validasi dasar, validasi penuh di server) ──


class _Strict(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class GroupData(_Strict):
    parameter_group_id: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    description: str = Field(min_length=1, max_length=200)


class ItemData(_Strict):
    parameter_group_id: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    parameter_name: str = Field(min_length=1, max_length=100)
    description: _Direction
    item_type: Literal["F", "P", "R"]
    default_value: float = Field(default=0, ge=0, le=_MAX_AMOUNT, allow_inf_nan=False)
    period: Literal["H", "B", "I"]
    default_formula: str | None = Field(default=None, max_length=200)
    is_active: _Flag = "T"


class SchemeItemData(_Strict):
    item_id: int | None = Field(default=None, ge=1, le=2_147_483_647)
    item_name: str = Field(min_length=1, max_length=50)
    description: _Direction
    item_type: Literal["F", "P", "R"]
    item_value: float = Field(default=0, ge=0, le=_MAX_AMOUNT, allow_inf_nan=False)
    formula: str | None = Field(default=None, max_length=200)
    is_active: _Flag = "T"


class SchemeData(_Strict):
    scheme_name: str = Field(min_length=1, max_length=50)
    position_id: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    is_active: _Flag = "T"
    items: list[SchemeItemData] = Field(default_factory=list, max_length=_MAX_SCHEME_ITEMS)


class VariableData(_Strict):
    code: str = Field(min_length=1, max_length=10, pattern=r"^[A-Za-z0-9_.-]+$")
    value: float = Field(ge=-_MAX_AMOUNT, le=_MAX_AMOUNT, allow_inf_nan=False)
    description: str = Field(default="", max_length=60)


class StatusIn(_Strict):
    is_active: _Flag


class SlipItemIn(_Strict):
    salary_item_scheme_id: int = Field(ge=1, le=2_147_483_647)
    item_name: str = Field(min_length=1, max_length=50)
    direction: _Direction
    item_value: float = Field(ge=0, le=_MAX_AMOUNT, allow_inf_nan=False)
    is_active: _Flag = "T"


class SlipPreviewIn(_Strict):
    employee_id: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    salary_scheme_id: int = Field(ge=1, le=2_147_483_647)
    month_period: int = Field(ge=1, le=12)
    year_period: int = Field(ge=2000, le=2100)


class SlipCreateIn(SlipPreviewIn):
    description: str | None = Field(default=None, max_length=200)
    items: list[SlipItemIn] = Field(default_factory=list, max_length=_MAX_SLIP_ITEMS)


def _param_payload(kind: str, action: str, target_id: Any, data: dict[str, Any]) -> dict[str, Any]:
    return {"kind": kind, "action": action, "target_id": target_id, "data": data}


def _extract_submission_id(content: Any) -> Any:
    data = content.get("data") if isinstance(content, dict) else None
    return data.get("submission_id", data.get("id")) if isinstance(data, dict) else None


async def _submit(
    request: Request, entity: str, payload: dict[str, Any], branch_code: str, audit_meta: dict[str, Any],
    menu_key: str,
) -> JSONResponse:
    user_id = session_user_id(request)
    resp = await post_api_python(
        _SAVE_AND_SUBMIT,
        json_body={"entity_type": entity, "module": _MODULE, "payload": payload},
        params={"user_id": user_id, "branch_code": branch_code},
    )
    if resp.status_code < 300:
        try:
            sub_id = _extract_submission_id(resp.json())
        except ValueError:
            sub_id = None
        await audit_hr(request, f"{entity}_submitted", user_id,
                       {"menu_key": menu_key, "submission_id": sub_id, **audit_meta})
    return relay(resp)


async def _submit_param(
    request: Request, menu_key: str, kind: str, action: str, target_id: Any, data: dict[str, Any],
) -> JSONResponse:
    payload = _param_payload(kind, action, target_id, data)
    # Master parameter bersifat global (bukan per cabang); cabang submission = cabang session.
    branch = resolve_branch(request, None)
    return await _submit(
        request, _ENTITY_PARAM, payload, branch,
        {"kind": kind, "action": action, "target_id": target_id}, menu_key,
    )


def _page(page: int, page_size: int, **extra: Any) -> dict[str, Any]:
    params: dict[str, Any] = {"page": page, "page_size": page_size}
    params.update({k: v for k, v in extra.items() if v not in (None, "")})
    return params


# ══ Grup parameter ═══════════════════════════════════════════════════════════


@router.get("/payroll/parameter-groups")
async def list_groups(
    request: Request,
    _: str = Depends(require_menu(_M_GROUP, "view")),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    params = {**branch_scope(request), **_page(page, page_size, search=search)}
    return relay(await get_api_python(f"{_B}/parameter-groups", params=params))


@router.post("/payroll/parameter-groups")
async def create_group(body: GroupData, request: Request, _: str = Depends(require_menu(_M_GROUP, "tambah"))):
    return await _submit_param(request, _M_GROUP, "group", "create", None, body.model_dump())


@router.put("/payroll/parameter-groups/{group_id}")
async def update_group(
    group_id: IdPath, body: GroupData, request: Request, _: str = Depends(require_menu(_M_GROUP, "edit")),
):
    data = {**body.model_dump(), "parameter_group_id": group_id}  # PK dari path, bukan body
    return await _submit_param(request, _M_GROUP, "group", "edit", group_id, data)


@router.delete("/payroll/parameter-groups/{group_id}")
async def delete_group(group_id: IdPath, request: Request, _: str = Depends(require_menu(_M_GROUP, "hapus"))):
    return await _submit_param(request, _M_GROUP, "group", "delete", group_id, {})


# ══ Item parameter (komponen gaji & tunjangan) ═══════════════════════════════


@router.get("/payroll/parameters")
async def list_items(
    request: Request,
    _: str = Depends(require_menu(_M_ITEM, "view")),
    search: str | None = Query(default=None, max_length=100),
    group_id: str | None = Query(default=None, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
    is_active: str | None = Query(default=None, pattern="^[TF]$"),
    period: str | None = Query(default=None, pattern="^[HBI]$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    params = {**branch_scope(request),
              **_page(page, page_size, search=search, group_id=group_id, is_active=is_active, period=period)}
    return relay(await get_api_python(f"{_B}/parameters", params=params))


@router.post("/payroll/parameters")
async def create_item(body: ItemData, request: Request, _: str = Depends(require_menu(_M_ITEM, "tambah"))):
    return await _submit_param(request, _M_ITEM, "item", "create", None, body.model_dump())


@router.put("/payroll/parameters/{item_id}")
async def update_item(
    item_id: IntId, body: ItemData, request: Request, _: str = Depends(require_menu(_M_ITEM, "edit")),
):
    return await _submit_param(request, _M_ITEM, "item", "edit", item_id, body.model_dump())


@router.patch("/payroll/parameters/{item_id}/status")
async def set_item_status(
    item_id: IntId, body: StatusIn, request: Request, _: str = Depends(require_menu(_M_ITEM, "edit")),
):
    return await _submit_param(request, _M_ITEM, "item", "set_status", item_id, body.model_dump())


@router.delete("/payroll/parameters/{item_id}")
async def delete_item(item_id: IntId, request: Request, _: str = Depends(require_menu(_M_ITEM, "hapus"))):
    return await _submit_param(request, _M_ITEM, "item", "delete", item_id, {})


# ══ Skema (rencana gaji per jabatan) ═════════════════════════════════════════


@router.get("/payroll/schemes")
async def list_schemes(
    request: Request,
    _: str = Depends(require_menu(_M_SCHEME, "view")),
    search: str | None = Query(default=None, max_length=100),
    position_id: str | None = Query(default=None, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
    is_active: str | None = Query(default=None, pattern="^[TF]$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    params = {**branch_scope(request),
              **_page(page, page_size, search=search, position_id=position_id, is_active=is_active)}
    return relay(await get_api_python(f"{_B}/schemes", params=params))


@router.post("/payroll/schemes")
async def create_scheme(body: SchemeData, request: Request, _: str = Depends(require_menu(_M_SCHEME, "tambah"))):
    return await _submit_param(request, _M_SCHEME, "scheme", "create", None, body.model_dump())


@router.get("/payroll/schemes/{scheme_id}")
async def get_scheme(
    scheme_id: IntId, request: Request, _: str = Depends(require_menu(_M_SCHEME, "detail")),
):
    return relay(await get_api_python(f"{_B}/schemes/{seg(scheme_id)}", params=branch_scope(request)))


@router.put("/payroll/schemes/{scheme_id}")
async def update_scheme(
    scheme_id: IntId, body: SchemeData, request: Request, _: str = Depends(require_menu(_M_SCHEME, "edit")),
):
    return await _submit_param(request, _M_SCHEME, "scheme", "edit", scheme_id, body.model_dump())


@router.patch("/payroll/schemes/{scheme_id}/status")
async def set_scheme_status(
    scheme_id: IntId, body: StatusIn, request: Request, _: str = Depends(require_menu(_M_SCHEME, "edit")),
):
    return await _submit_param(request, _M_SCHEME, "scheme", "set_status", scheme_id, body.model_dump())


@router.delete("/payroll/schemes/{scheme_id}")
async def delete_scheme(scheme_id: IntId, request: Request, _: str = Depends(require_menu(_M_SCHEME, "hapus"))):
    return await _submit_param(request, _M_SCHEME, "scheme", "delete", scheme_id, {})


# ══ Variabel penggajian ══════════════════════════════════════════════════════


@router.get("/payroll/variables")
async def list_variables(request: Request, _: str = Depends(require_menu(_M_VARIABLE, "view"))):
    return relay(await get_api_python(f"{_B}/variables", params=branch_scope(request)))


@router.post("/payroll/variables")
async def create_variable(
    body: VariableData, request: Request, _: str = Depends(require_menu(_M_VARIABLE, "tambah")),
):
    return await _submit_param(request, _M_VARIABLE, "variable", "create", None, body.model_dump())


@router.put("/payroll/variables/{code}")
async def update_variable(
    code: VariableCode, body: VariableData, request: Request,
    _: str = Depends(require_menu(_M_VARIABLE, "edit")),
):
    data = {**body.model_dump(), "code": code}  # kode dari path, bukan body
    return await _submit_param(request, _M_VARIABLE, "variable", "edit", code, data)


@router.delete("/payroll/variables/{code}")
async def delete_variable(
    code: VariableCode, request: Request, _: str = Depends(require_menu(_M_VARIABLE, "hapus")),
):
    return await _submit_param(request, _M_VARIABLE, "variable", "delete", code, {})


# ══ Slip gaji ════════════════════════════════════════════════════════════════
# Statis dulu (lookups/*, calculate-preview), baru `/{id}`.


@router.get("/payroll/slips/lookups/employees")
async def lookup_employees(
    request: Request,
    _: str = Depends(require_menu(_M_SLIP, "tambah")),
    search: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
):
    params = {**read_scope(request), "limit": limit}
    if search:
        params["search"] = search
    return relay(await get_api_python(f"{_B}/slips/lookups/employees", params=params))


@router.get("/payroll/slips/lookups/schemes")
async def lookup_schemes(
    request: Request,
    _: str = Depends(require_menu(_M_SLIP, "tambah")),
    position_id: str = Query(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
):
    params = {**read_scope(request), "position_id": position_id}
    return relay(await get_api_python(f"{_B}/slips/lookups/schemes", params=params))


@router.post("/payroll/slips/calculate-preview")
async def calculate_preview(
    body: SlipPreviewIn, request: Request, _: str = Depends(require_menu(_M_SLIP, "tambah")),
):
    resp = await post_api_python(
        f"{_B}/slips/calculate-preview", json_body=body.model_dump(), params=read_scope(request),
    )
    return relay(resp)


@router.get("/payroll/slips")
async def list_slips(
    request: Request,
    _: str = Depends(require_menu(_M_SLIP, "view")),
    search: str | None = Query(default=None, max_length=100),
    month: int | None = Query(default=None, ge=1, le=12),
    year: int | None = Query(default=None, ge=2000, le=2100),
    branch_code: str | None = Query(default=None, max_length=10),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    params: dict[str, Any] = {**read_scope(request),
                              **_page(page, page_size, search=search, month=month, year=year)}
    if branch_code:
        params["branch_code"] = resolve_branch(request, branch_code)  # single-branch: cabang lain → 403
    return relay(await get_api_python(f"{_B}/slips", params=params))


@router.post("/payroll/slips")
async def create_slip(body: SlipCreateIn, request: Request, _: str = Depends(require_menu(_M_SLIP, "tambah"))):
    # Pra-cek keberadaan & scope cabang karyawan (lintas cabang → 404); hasil hanya dipakai untuk cabang.
    detail = await get_api_python(
        f"/api/hr/employees/{seg(body.employee_id)}",
        params={**branch_scope(request), "pii_tier": "full", "viewer_user_id": session_user_id(request)},
    )
    if detail.status_code != 200:
        return relay(detail)
    try:
        data = detail.json().get("data") or {}
    except ValueError:
        data = {}
    employee_branch = data.get("branch_code") if isinstance(data, dict) else None
    branch = resolve_branch(request, employee_branch or None)
    # Hanya input klien (item/nilai yang boleh diubah); total & item kanonik dihitung ulang server.
    payload = {
        "action": "create",
        "employee_id": body.employee_id,
        "salary_scheme_id": body.salary_scheme_id,
        "month_period": body.month_period,
        "year_period": body.year_period,
        "description": body.description,
        "items": [i.model_dump() for i in body.items],
    }
    return await _submit(
        request, _ENTITY_SLIP, payload, branch,
        {"action": "create", "employee_id": body.employee_id,
         "month_period": body.month_period, "year_period": body.year_period},
        _M_SLIP,
    )


@router.get("/payroll/slips/{slip_id}")
async def get_slip(slip_id: IntId, request: Request, _: str = Depends(require_menu(_M_SLIP, "detail"))):
    return relay(await get_api_python(f"{_B}/slips/{seg(slip_id)}", params=read_scope(request)))


@router.get("/payroll/slips/{slip_id}/export.xlsx")
async def export_slip(slip_id: IntId, request: Request, _: str = Depends(require_menu(_M_SLIP, "detail"))):
    # Scope cabang, tier & viewer divalidasi report-api (IDOR → 404).
    return await stream_report_export(
        f"/api/hr/payroll/slips/{seg(slip_id)}/export.xlsx",
        params=read_scope(request),
        default_disposition='attachment; filename="slip-gaji.xlsx"',
    )


# ══ Laporan rekap gaji ═══════════════════════════════════════════════════════


def _recap_branch(request: Request, branch_code: str | None) -> str | None:
    """Single-branch dikunci ke primary_branch (cabang lain → 403); all-access boleh param klien / semua."""
    if request.session.get("branch_access", "single") == "all":
        return (branch_code or "").strip() or None
    return resolve_branch(request, branch_code)


def _recap_params(
    request: Request, month: int, year: int, branch_code: str | None, work_unit: str | None,
) -> dict[str, Any]:
    params: dict[str, Any] = {"month": month, "year": year}
    resolved = _recap_branch(request, branch_code)
    if resolved:
        params["branch"] = resolved
    if work_unit:
        params["work_unit"] = work_unit
    return params


@router.get("/report/payroll-recap")
async def payroll_recap(
    request: Request,
    month: MonthQuery,
    year: YearQuery,
    _: str = Depends(require_menu(_M_RECAP, "view")),
    branch_code: str | None = Query(default=None, max_length=10),
    work_unit: str | None = Query(default=None, max_length=50),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    params = {**_recap_params(request, month, year, branch_code, work_unit),
              "page": page, "page_size": page_size}
    return relay(await get_report_api("/api/hr/report/payroll-recap", params=params))


@router.get("/report/payroll-recap/export.xlsx")
async def payroll_recap_export(
    request: Request,
    month: MonthQuery,
    year: YearQuery,
    _: str = Depends(require_menu(_M_RECAP, "view")),
    branch_code: str | None = Query(default=None, max_length=10),
    work_unit: str | None = Query(default=None, max_length=50),
):
    return await stream_report_export(
        "/api/hr/report/payroll-recap/export.xlsx",
        params=_recap_params(request, month, year, branch_code, work_unit),
        default_disposition='attachment; filename="rekap-gaji.xlsx"',
    )


__all__ = ["router", "payroll_tier_for", "read_scope"]
