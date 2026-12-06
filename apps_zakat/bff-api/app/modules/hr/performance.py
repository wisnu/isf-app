"""BFF — HR Kinerja (Grup 8): Parameter PA, Bobot Unit, Target/Pencapaian & Penilaian Kinerja (PA).

Identitas (`updated_by`), tier PII, viewer & scope cabang SELALU dari session. Nama file klien tidak
diteruskan; audit hanya metadata ID (tanpa skor, catatan/opini, gaji, isi file)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Path, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.modules.hr._common import IdPath, IntId, audit_hr, read_scope, relay, require_any_menu_actions
from app.services.auth import require_menu
from app.services.proxy import (
    get_api_python,
    post_api_python,
    post_multipart_api_python,
    stream_api_python,
)
from app.services.session_ctx import branch_scope
from app.services.upload import (
    HR_DOC_EXT,
    JOBDESK_MAX_BYTES,
    PDF_EXT,
    XLSX_MIME,
    read_upload,
)
from app.shared.urlpath import seg

router = APIRouter(prefix="/api/hr/performance", tags=["hr-performance"])

PARAM = "hr.performance.parameters"
UNITW = "hr.performance.unit-weights"
TARGET = "hr.performance.targets"
APPR = "hr.performance.appraisals"
REVIEW = "hr.performance.appraisal-reviews"
LEGAL = "hr.performance.legal-files"
_B = "/api/hr/performance"

YearPath = Annotated[str, Path(pattern=r"^\d{4}$")]
TargetSlot = Annotated[str, Path(pattern=r"^(target|target_legal|achievement|achievement_legal)$")]

_TARGET_SLOT_EXT = {
    "target": HR_DOC_EXT, "achievement": HR_DOC_EXT,
    "target_legal": PDF_EXT, "achievement_legal": PDF_EXT,
}

# Media type unduhan yang diizinkan (selain itu → octet-stream).
DOWNLOAD_MEDIA = frozenset({
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    XLSX_MIME,
})
_SAFE_HEADERS = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"}


def _either(*pairs: tuple[str, str]):
    return Depends(require_any_menu_actions(*pairs))


async def upload_file(
    path: str, user_id: str, file: UploadFile, allowed_ext: frozenset[str], *,
    document_date: date | None, params: dict,
):
    """Validasi (ext + MIME + magic + 10 MB) lalu teruskan multipart; nama file klien TIDAK diteruskan."""
    data = await read_upload(file, allowed_ext=allowed_ext, max_bytes=JOBDESK_MAX_BYTES)
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    form: dict = {"updated_by": user_id}
    if document_date is not None:
        form["document_date"] = document_date.isoformat()
    return await post_multipart_api_python(
        path, data=form, file_content=data, filename=f"upload.{ext}",
        content_type="application/octet-stream", params=params,
        method="PUT")  # api-python: @router.put (targets/plans files, appraisal legal-file)


async def download_file(path: str, params: dict, fallback_name: str) -> Response:
    downstream = await stream_api_python(path, params=params)
    if downstream.status_code != 200:
        return relay(downstream)
    media = downstream.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media not in DOWNLOAD_MEDIA:
        media = "application/octet-stream"
    disposition = downstream.headers.get("content-disposition", "")
    if not disposition.lower().startswith("attachment"):
        disposition = f'attachment; filename="{fallback_name}"'
    return Response(
        content=downstream.content, media_type=media,
        headers={"Content-Disposition": disposition, **_SAFE_HEADERS})


# ── Parameter PA ─────────────────────────────────────────────────────────────


class _ParameterBase(BaseModel):
    parameter_name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    parent_id: str | None = Field(default=None, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    is_active: str = Field(default="T", pattern=r"^[TF]$")
    is_detail_level: str = Field(default="F", pattern=r"^[TF]$")


class ParameterCreateIn(_ParameterBase):
    parameter_id: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")


class ParameterStatusIn(BaseModel):
    is_active: str = Field(pattern=r"^[TF]$")


@router.get("/parameters")
async def list_parameters(
    request: Request, _: str = Depends(require_menu(PARAM, "view")),
    search: str | None = Query(default=None, max_length=100),
    is_active: str | None = Query(default=None, pattern=r"^[TF]$"),
    parent_id: str | None = Query(default=None, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
    is_detail_level: str | None = Query(default=None, pattern=r"^[TF]$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    params: dict = {"page": page, "page_size": page_size}
    for k, v in (("search", search), ("is_active", is_active), ("parent_id", parent_id),
                 ("is_detail_level", is_detail_level)):
        if v:
            params[k] = v
    return relay(await get_api_python(f"{_B}/parameters", params=params))


@router.get("/parameters/lookup")
async def lookup_parameters(request: Request, _: str = Depends(require_menu(PARAM, "view"))):
    return relay(await get_api_python(f"{_B}/parameters/lookup"))


@router.get("/parameters/{parameter_id}")
async def get_parameter(parameter_id: IdPath, request: Request, _: str = Depends(require_menu(PARAM, "detail"))):
    return relay(await get_api_python(f"{_B}/parameters/{seg(parameter_id)}"))


@router.post("/parameters", status_code=201)
async def create_parameter(
    body: ParameterCreateIn, request: Request, user_id: str = Depends(require_menu(PARAM, "tambah")),
):
    resp = await post_api_python(f"{_B}/parameters", json_body={**body.model_dump(), "updated_by": user_id})
    if resp.status_code < 300:
        await audit_hr(request, "hr_performance_parameter_created", user_id,
                       {"menu_key": PARAM, "parameter_id": body.parameter_id})
    return relay(resp)


@router.put("/parameters/{parameter_id}")
async def update_parameter(
    parameter_id: IdPath, body: _ParameterBase, request: Request,
    user_id: str = Depends(require_menu(PARAM, "edit")),
):
    resp = await post_api_python(
        f"{_B}/parameters/{seg(parameter_id)}", json_body={**body.model_dump(), "updated_by": user_id}, method="PUT")
    if resp.status_code < 300:
        await audit_hr(request, "hr_performance_parameter_updated", user_id,
                       {"menu_key": PARAM, "parameter_id": parameter_id})
    return relay(resp)


@router.patch("/parameters/{parameter_id}/status")
async def set_parameter_status(
    parameter_id: IdPath, body: ParameterStatusIn, request: Request,
    user_id: str = Depends(require_menu(PARAM, "edit")),
):
    resp = await post_api_python(
        f"{_B}/parameters/{seg(parameter_id)}/status",
        json_body={**body.model_dump(), "updated_by": user_id}, method="PATCH")
    if resp.status_code < 300:
        await audit_hr(request, "hr_performance_parameter_status_changed", user_id,
                       {"menu_key": PARAM, "parameter_id": parameter_id})
    return relay(resp)


@router.delete("/parameters/{parameter_id}")
async def delete_parameter(
    parameter_id: IdPath, request: Request, user_id: str = Depends(require_menu(PARAM, "hapus")),
):
    resp = await post_api_python(
        f"{_B}/parameters/{seg(parameter_id)}", json_body={}, method="DELETE", params={"updated_by": user_id})
    if resp.status_code < 300:
        await audit_hr(request, "hr_performance_parameter_deleted", user_id,
                       {"menu_key": PARAM, "parameter_id": parameter_id})
    return relay(resp)


# ── Bobot Unit Kerja ─────────────────────────────────────────────────────────


class UnitWeightCreateIn(BaseModel):
    work_unit_id: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    parameter_id: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    weight_percentage: int = Field(ge=1, le=100)


class UnitWeightUpdateIn(BaseModel):
    weight_percentage: int = Field(ge=1, le=100)


@router.get("/unit-weights")
async def list_unit_weights(
    request: Request, _: str = Depends(require_menu(UNITW, "view")),
    work_unit_id: str | None = Query(default=None, max_length=50, pattern=r"^[A-Za-z0-9_-]+$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    params: dict = {"page": page, "page_size": page_size}
    if work_unit_id:
        params["work_unit_id"] = work_unit_id
    return relay(await get_api_python(f"{_B}/unit-weights", params=params))


@router.post("/unit-weights", status_code=201)
async def create_unit_weight(
    body: UnitWeightCreateIn, request: Request, user_id: str = Depends(require_menu(UNITW, "tambah")),
):
    resp = await post_api_python(f"{_B}/unit-weights", json_body={**body.model_dump(), "updated_by": user_id})
    if resp.status_code < 300:
        await audit_hr(request, "hr_performance_unit_weight_created", user_id,
                       {"menu_key": UNITW, "work_unit_id": body.work_unit_id, "parameter_id": body.parameter_id})
    return relay(resp)


@router.put("/unit-weights/{work_unit_id}/{parameter_id}")
async def update_unit_weight(
    work_unit_id: IdPath, parameter_id: IdPath, body: UnitWeightUpdateIn, request: Request,
    user_id: str = Depends(require_menu(UNITW, "edit")),
):
    resp = await post_api_python(
        f"{_B}/unit-weights/{seg(work_unit_id)}/{seg(parameter_id)}",
        json_body={**body.model_dump(), "updated_by": user_id}, method="PUT")
    if resp.status_code < 300:
        await audit_hr(request, "hr_performance_unit_weight_updated", user_id,
                       {"menu_key": UNITW, "work_unit_id": work_unit_id, "parameter_id": parameter_id})
    return relay(resp)


@router.delete("/unit-weights/{work_unit_id}/{parameter_id}")
async def delete_unit_weight(
    work_unit_id: IdPath, parameter_id: IdPath, request: Request,
    user_id: str = Depends(require_menu(UNITW, "hapus")),
):
    resp = await post_api_python(
        f"{_B}/unit-weights/{seg(work_unit_id)}/{seg(parameter_id)}", json_body={}, method="DELETE",
        params={"updated_by": user_id})
    if resp.status_code < 300:
        await audit_hr(request, "hr_performance_unit_weight_deleted", user_id,
                       {"menu_key": UNITW, "work_unit_id": work_unit_id, "parameter_id": parameter_id})
    return relay(resp)


# ── Target & Pencapaian ──────────────────────────────────────────────────────


@router.get("/targets")
async def list_targets(
    request: Request, _: str = Depends(require_menu(TARGET, "view")),
    period_year: str | None = Query(default=None, pattern=r"^\d{4}$"),
    employee_id: str | None = Query(default=None, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
    work_unit_id: str | None = Query(default=None, max_length=50, pattern=r"^[A-Za-z0-9_-]+$"),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    params: dict = {**read_scope(request), "page": page, "page_size": page_size}
    for k, v in (("period_year", period_year), ("employee_id", employee_id),
                 ("work_unit_id", work_unit_id), ("search", search)):
        if v:
            params[k] = v
    return relay(await get_api_python(f"{_B}/targets", params=params))


@router.get("/targets/template")
async def target_template(
    request: Request, _: str = Depends(require_menu(TARGET, "view")),
    employee_id: str = Query(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
    period_year: str = Query(pattern=r"^\d{4}$"),
):
    return await download_file(
        f"{_B}/targets/template", {**read_scope(request), "employee_id": employee_id, "period_year": period_year},
        "target-template.xlsx")


@router.put("/targets/{employee_id}/{period_year}/files/{slot}")
async def upload_target_file(
    employee_id: IdPath, period_year: YearPath, slot: TargetSlot, request: Request,
    file: UploadFile = File(...), document_date: date = Form(...),
    user_id: str = Depends(require_menu(TARGET, "edit")),
):
    resp = await upload_file(
        f"{_B}/targets/{seg(employee_id)}/{seg(period_year)}/files/{seg(slot)}", user_id, file,
        _TARGET_SLOT_EXT[slot], document_date=document_date, params=read_scope(request))
    if resp.status_code < 300:
        await audit_hr(request, "hr_performance_target_file_uploaded", user_id,
                       {"menu_key": TARGET, "employee_id": employee_id, "period_year": period_year, "slot": slot})
    return relay(resp)


@router.get("/targets/{target_id}")
async def get_target(target_id: IntId, request: Request, _: str = Depends(require_menu(TARGET, "detail"))):
    return relay(await get_api_python(f"{_B}/targets/{target_id}", params=read_scope(request)))


@router.get("/targets/{target_id}/files/{slot}")
async def download_target_file(
    target_id: IntId, slot: TargetSlot, request: Request, _: str = Depends(require_menu(TARGET, "detail")),
):
    return await download_file(
        f"{_B}/targets/{target_id}/files/{seg(slot)}", read_scope(request), f"{slot}-{target_id}")


# ── Penilaian Kinerja (PA) ───────────────────────────────────────────────────


class AppraisalItemIn(BaseModel):
    parameter_id: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    value: Decimal = Field(ge=0, le=5, max_digits=6, decimal_places=4)


class AppraisalCreateIn(BaseModel):
    employee_id: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    initial_period: date
    ending_period: date
    appraisal_date: date
    appraisal_annotation: str | None = Field(default=None, max_length=500)
    items: list[AppraisalItemIn] = Field(min_length=1, max_length=200)


class AppraisalReviewIn(BaseModel):
    employee_opinion: Literal["ST", "SC", "TS"]
    opinion_annotation: str | None = Field(default=None, max_length=500)


_APPR_VIEW = _either((APPR, "view"), (REVIEW, "view"))
_APPR_DETAIL = _either((APPR, "detail"), (REVIEW, "detail"))


@router.get("/appraisals")
async def list_appraisals(
    request: Request, _: str = _APPR_VIEW,
    employee_id: str | None = Query(default=None, max_length=50, pattern=r"^[A-Za-z0-9_-]+$"),
    year_period: str | None = Query(default=None, pattern=r"^\d{4}$"),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    params: dict = {**read_scope(request), "page": page, "page_size": page_size}
    for k, v in (("employee_id", employee_id), ("year_period", year_period), ("search", search)):
        if v:
            params[k] = v
    return relay(await get_api_python(f"{_B}/appraisals", params=params))


@router.get("/appraisals/form-items")
async def appraisal_form_items(
    request: Request, _: str = _APPR_VIEW,
    employee_id: str = Query(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
):
    return relay(await get_api_python(
        f"{_B}/appraisals/form-items", params={**read_scope(request), "employee_id": employee_id}))


@router.post("/appraisals", status_code=201)
async def create_appraisal(
    body: AppraisalCreateIn, request: Request, user_id: str = Depends(require_menu(APPR, "tambah")),
):
    resp = await post_api_python(
        f"{_B}/appraisals", json_body={**body.model_dump(mode="json"), "updated_by": user_id},
        params=read_scope(request))
    if resp.status_code < 300:
        await audit_hr(request, "hr_performance_appraisal_created", user_id,
                       {"menu_key": APPR, "employee_id": body.employee_id, "item_count": len(body.items)})
    return relay(resp)


@router.get("/appraisals/{appraisal_id}")
async def get_appraisal(appraisal_id: IntId, request: Request, _: str = _APPR_DETAIL):
    return relay(await get_api_python(f"{_B}/appraisals/{appraisal_id}", params=read_scope(request)))


@router.post("/appraisals/{appraisal_id}/review")
async def review_appraisal(
    appraisal_id: IntId, body: AppraisalReviewIn, request: Request,
    user_id: str = Depends(require_menu(REVIEW, "edit")),
):
    resp = await post_api_python(
        f"{_B}/appraisals/{appraisal_id}/review",
        json_body={**body.model_dump(), "updated_by": user_id}, params=read_scope(request))
    if resp.status_code < 300:
        # Tanpa isi opini/catatan: hanya ID.
        await audit_hr(request, "hr_performance_appraisal_reviewed", user_id,
                       {"menu_key": REVIEW, "appraisal_id": appraisal_id})
    return relay(resp)


@router.get("/appraisals/{appraisal_id}/export")
async def export_appraisal(appraisal_id: IntId, request: Request, _: str = _APPR_DETAIL):
    return await download_file(
        f"{_B}/appraisals/{appraisal_id}/export", read_scope(request), f"appraisal-{appraisal_id}.xlsx")


@router.put("/appraisals/{appraisal_id}/legal-file")
async def upload_legal_file(
    appraisal_id: IntId, request: Request, file: UploadFile = File(...),
    user_id: str = Depends(require_menu(LEGAL, "edit")),
):
    resp = await upload_file(
        f"{_B}/appraisals/{appraisal_id}/legal-file", user_id, file, PDF_EXT,
        document_date=None, params=read_scope(request))
    if resp.status_code < 300:
        await audit_hr(request, "hr_performance_appraisal_legal_uploaded", user_id,
                       {"menu_key": LEGAL, "appraisal_id": appraisal_id})
    return relay(resp)


@router.get("/appraisals/{appraisal_id}/legal-file")
async def download_legal_file(
    appraisal_id: IntId, request: Request,
    _: str = _either((LEGAL, "detail"), (REVIEW, "detail")),
):
    return await download_file(
        f"{_B}/appraisals/{appraisal_id}/legal-file", read_scope(request), f"appraisal-{appraisal_id}-legal.pdf")
