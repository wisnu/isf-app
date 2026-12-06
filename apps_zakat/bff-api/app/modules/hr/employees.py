"""BFF — HR Karyawan & Profil (Grup 5): list/detail, tambah/ubah (save-and-submit), foto, aktif/nonaktif.

- Tier PII (`pii_tier`), `viewer_user_id` & scope cabang SELALU dari session (param klien dengan nama itu diabaikan).
- Tambah/ubah profil TIDAK menulis langsung: payload di-whitelist lalu dikirim ke `save-and-submit`
  (`entity_type='hr_employee'`); approver SPVGA (menu `hr.approval.employee`).
- Audit hanya metadata ID (employee_id, submission_id, action) — tanpa PII.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from app.modules.hr._common import (
    IdPath,
    PhotoType,
    audit_hr,
    pii_tier_for,
    read_scope,
    relay,
)
from app.services.auth import AppHTTPError, require_menu
from app.services.proxy import (
    get_api_python,
    post_api_python,
    post_multipart_api_python,
    stream_api_python,
)
from app.services.session_ctx import branch_scope, resolve_branch, session_user_id
from app.services.upload import PHOTO_EXT, PHOTO_MAX_BYTES, read_upload
from app.shared.response import err
from app.shared.urlpath import seg

router = APIRouter(prefix="/api/hr", tags=["hr-employees"])

_MENU = "hr.employees"
_B = "/api/hr/employees"
_SAVE_AND_SUBMIT = "/api/finance/monitoring/authorization/save-and-submit/"
_ENTITY = "hr_employee"
_MODULE = "hr"

# Whitelist payload (selaras EmployeePayload api-python; field tak dikenal dibuang).
SCALAR_KEYS: tuple[str, ...] = (
    "full_name", "initial_name", "gender", "birth_place", "birth_date", "identity_type",
    "identity_number", "dependent", "supervisor_id", "employment_status", "entry_date", "rank",
    "rank_effective_date", "work_unit_id", "position_id", "placement_date", "personal_phone",
    "mobile_personal", "mobile_corporate", "personal_email", "corporate_email", "formal_education",
    "marital", "religion", "address_street", "address_kelurahan", "address_kecamatan", "address_city",
    "address_postal_code", "account_no", "basic_salary", "attendance_id",
)
CHILD_KEYS: dict[str, tuple[str, ...]] = {
    "families": ("id", "relationship", "gender", "family_name", "birth_place", "birth_date", "education", "work_sector"),
    "formal_educations": ("id", "edu_year", "institution", "education_level"),
    "nonformal_educations": ("id", "edu_year", "institution", "name"),
    "work_experiences": ("id", "year", "institution", "position", "job_desk"),
    "organization_experiences": ("id", "year", "institution", "position", "job_desk"),
    "training_seminars": ("id", "year", "topic", "institution", "status"),
}
_MAX_CHILDREN = 100
_PHOTO_MEDIA = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}
_ALLOWED_PHOTO_MEDIA = frozenset({"image/jpeg", "image/png"})


class ActivateIn(BaseModel):
    effective_date: date
    description: str | None = Field(default=None, max_length=200)


class DeactivateIn(BaseModel):
    effective_date: date
    description: str = Field(min_length=1, max_length=100)


def build_payload(raw: Any, *, action: str, employee_id: str | None) -> dict[str, Any]:
    """Whitelist field karyawan; `action`/`employee_id` ditentukan server (bukan klien untuk edit)."""
    if not isinstance(raw, dict):
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Body harus berupa objek JSON"))
    payload: dict[str, Any] = {k: raw[k] for k in SCALAR_KEYS if k in raw}
    for kind, allowed in CHILD_KEYS.items():
        if kind not in raw or raw[kind] is None:
            continue
        items = raw[kind]
        if not isinstance(items, list) or len(items) > _MAX_CHILDREN:
            raise AppHTTPError(422, err("VALIDATION_ERROR", f"Data '{kind}' tidak valid"))
        clean = []
        for item in items:
            if not isinstance(item, dict):
                raise AppHTTPError(422, err("VALIDATION_ERROR", f"Data '{kind}' tidak valid"))
            clean.append({k: item[k] for k in allowed if k in item})
        payload[kind] = clean
    payload["action"] = action
    payload["employee_id"] = employee_id if action == "edit" else raw.get("employee_id")
    return payload


def _extract_ids(content: Any) -> tuple[Any, Any]:
    data = content.get("data") if isinstance(content, dict) else None
    if not isinstance(data, dict):
        return None, None
    return data.get("submission_id", data.get("id")), data.get("status")


async def _submit(request: Request, payload: dict[str, Any], branch_code: str, user_id: str) -> JSONResponse:
    resp = await post_api_python(
        _SAVE_AND_SUBMIT,
        json_body={"entity_type": _ENTITY, "module": _MODULE, "payload": payload},
        params={"user_id": user_id, "branch_code": branch_code},
    )
    if resp.status_code < 300:
        try:
            sub_id, _ = _extract_ids(resp.json())
        except ValueError:
            sub_id = None
        await audit_hr(request, "hr_employee_submitted", user_id, {
            "menu_key": _MENU, "employee_id": payload.get("employee_id"),
            "submission_id": sub_id, "action": payload["action"],
        })
    return relay(resp)


# ── Baca ─────────────────────────────────────────────────────────────────────


@router.get("/employees")
async def list_employees(
    request: Request,
    _: str = Depends(require_menu(_MENU, "view")),
    search: str | None = Query(default=None, max_length=100),
    work_unit_id: str | None = Query(default=None, max_length=50),
    position_id: str | None = Query(default=None, max_length=50),
    employment_status: str | None = Query(default=None, max_length=1),
    is_active: str | None = Query(default=None, pattern="^[TF]$"),
    branch: str | None = Query(default=None, max_length=5),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    sort: str = Query(default="full_name", max_length=20),
    order: str = Query(default="asc", pattern="^(asc|desc)$"),
):
    params: dict[str, Any] = {**read_scope(request), "page": page, "page_size": page_size,
                              "sort": sort, "order": order}
    for k, v in (("search", search), ("work_unit_id", work_unit_id), ("position_id", position_id),
                 ("employment_status", employment_status), ("is_active", is_active)):
        if v:
            params[k] = v
    if branch:
        params["branch"] = resolve_branch(request, branch)  # single-branch: cabang lain → 403
    return relay(await get_api_python(_B, params=params))


@router.get("/employees/check-availability")
async def check_availability(
    employee_id: str | None = Query(default=None, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
    attendance_id: str | None = Query(default=None, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
    exclude_employee_id: str | None = Query(default=None, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
    _: str = Depends(require_menu(_MENU, "tambah")),
):
    params = {k: v for k, v in (("employee_id", employee_id), ("attendance_id", attendance_id),
                                ("exclude_employee_id", exclude_employee_id)) if v}
    return relay(await get_api_python(f"{_B}/check-availability", params=params))


@router.get("/employees/{employee_id}")
async def get_employee(
    employee_id: IdPath, request: Request, _: str = Depends(require_menu(_MENU, "view")),
):
    return relay(await get_api_python(f"{_B}/{seg(employee_id)}", params=read_scope(request)))


# ── Tambah / ubah (save-and-submit) ──────────────────────────────────────────


@router.post("/employees")
async def create_employee(request: Request, user_id: str = Depends(require_menu(_MENU, "tambah"))):
    try:
        raw = await request.json()
    except ValueError:
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Body JSON tidak valid"))
    payload = build_payload(raw, action="create", employee_id=None)
    branch = resolve_branch(request, None)
    return await _submit(request, payload, branch, session_user_id(request))


@router.put("/employees/{employee_id}")
async def update_employee(
    employee_id: IdPath, request: Request, user_id: str = Depends(require_menu(_MENU, "edit")),
):
    try:
        raw = await request.json()
    except ValueError:
        raise AppHTTPError(422, err("VALIDATION_ERROR", "Body JSON tidak valid"))
    payload = build_payload(raw, action="edit", employee_id=employee_id)
    # Pra-cek keberadaan & scope cabang (lintas cabang → 404); tier 'full' hanya untuk cek ini, hasil dibuang.
    detail = await get_api_python(
        f"{_B}/{seg(employee_id)}",
        params={**branch_scope(request), "pii_tier": "full", "viewer_user_id": session_user_id(request)},
    )
    if detail.status_code != 200:
        return relay(detail)
    try:
        data = (detail.json().get("data") or {})
    except ValueError:
        data = {}
    branch = resolve_branch(request, (data.get("branch_code") or None) if isinstance(data, dict) else None)
    return await _submit(request, payload, branch, session_user_id(request))


# ── Aktif / nonaktif ─────────────────────────────────────────────────────────


@router.post("/employees/{employee_id}/activate")
async def activate_employee(
    employee_id: IdPath, body: ActivateIn, request: Request,
    user_id: str = Depends(require_menu(_MENU, "edit")),
):
    resp = await post_api_python(
        f"{_B}/{seg(employee_id)}/activate",
        json_body={**body.model_dump(mode="json"), "updated_by": user_id},
        params=branch_scope(request),
    )
    if resp.status_code < 300:
        await audit_hr(request, "hr_employee_activated", user_id, {"menu_key": _MENU, "employee_id": employee_id})
    return relay(resp)


@router.post("/employees/{employee_id}/deactivate")
async def deactivate_employee(
    employee_id: IdPath, body: DeactivateIn, request: Request,
    user_id: str = Depends(require_menu(_MENU, "edit")),
):
    resp = await post_api_python(
        f"{_B}/{seg(employee_id)}/deactivate",
        json_body={**body.model_dump(mode="json"), "updated_by": user_id},
        params=branch_scope(request),
    )
    if resp.status_code < 300:
        await audit_hr(request, "hr_employee_deactivated", user_id, {"menu_key": _MENU, "employee_id": employee_id})
    return relay(resp)


# ── Foto ─────────────────────────────────────────────────────────────────────


@router.post("/employees/{employee_id}/photos")
async def upload_photo(
    employee_id: IdPath,
    request: Request,
    photo_type: str = Form(..., pattern=r"^(profile|signature|initial_paraf)$"),
    file: UploadFile = File(...),
    user_id: str = Depends(require_menu(_MENU, "edit")),
):
    data = await read_upload(file, allowed_ext=PHOTO_EXT, max_bytes=PHOTO_MAX_BYTES)
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    # Nama file klien TIDAK diteruskan; media type ditentukan dari ekstensi tervalidasi.
    resp = await post_multipart_api_python(
        f"{_B}/{seg(employee_id)}/photos",
        data={"photo_type": photo_type, "updated_by": user_id},
        file_content=data,
        filename=f"photo.{ext}",
        content_type=_PHOTO_MEDIA[ext],
        params=branch_scope(request),
    )
    if resp.status_code < 300:
        await audit_hr(request, "hr_employee_photo_uploaded", user_id,
                       {"menu_key": _MENU, "employee_id": employee_id, "photo_type": photo_type})
    return relay(resp)


@router.get("/employees/{employee_id}/photos/{photo_type}")
async def get_photo(
    employee_id: IdPath, photo_type: PhotoType, request: Request,
    _: str = Depends(require_menu(_MENU, "view")),
):
    downstream = await stream_api_python(
        f"{_B}/{seg(employee_id)}/photos/{seg(photo_type)}", params=read_scope(request))
    if downstream.status_code != 200:
        return relay(downstream)
    media = downstream.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media not in _ALLOWED_PHOTO_MEDIA:
        return JSONResponse(status_code=502, content=err("UPSTREAM_ERROR", "Respons layanan tidak valid"))
    return Response(
        content=downstream.content,
        media_type=media,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store",
                 "Content-Disposition": "inline"},
    )


__all__ = ["router", "build_payload", "pii_tier_for"]
