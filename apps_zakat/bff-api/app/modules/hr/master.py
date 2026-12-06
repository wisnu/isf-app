"""BFF — HR Master: Bidang Kerja, Level Jabatan, Jabatan Bidang Kerja (Grup 4).

Data organisasi bersifat GLOBAL (tabel `personalia.workunit/position/workunitposition` tidak
punya `branchcode`), jadi tidak ada scoping cabang; akses dijaga `require_menu` per aksi.
Pemetaan login↔karyawan ada di `appadmin/users` (K7), bukan di sini.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Request, UploadFile
from pydantic import BaseModel, Field

from app.modules.hr._common import (
    IdPath,
    JobdeskFile,
    audit_hr,
    download_jobdesk,
    relay,
    upload_jobdesk,
)
from app.services.auth import require_menu
from app.services.proxy import get_api_python, post_api_python
from app.shared.urlpath import seg

router = APIRouter(prefix="/api/hr/master", tags=["hr-master"])

_WU = "hr.master.work-unit"
_POS = "hr.master.position"
_WUP = "hr.master.work-unit-position"
_B = "/api/hr/master"


class WorkUnitIn(BaseModel):
    work_unit_id: str = Field(max_length=50)
    description: str = Field(max_length=200)
    parent_id: str | None = Field(default=None, max_length=50)


class WorkUnitEditIn(BaseModel):
    description: str = Field(max_length=200)
    parent_id: str | None = Field(default=None, max_length=50)


class PositionIn(BaseModel):
    position_id: str = Field(max_length=50)
    description: str = Field(max_length=200)


class PositionEditIn(BaseModel):
    description: str = Field(max_length=200)


class DeactivateIn(BaseModel):
    nonactive_date: date


class AssignIn(BaseModel):
    work_unit_id: str = Field(max_length=50)
    position_id: str = Field(max_length=50)


# ── Bidang Kerja ──────────────────────────────────────────────────────────────


@router.get("/work-units")
async def list_work_units(
    _: str = Depends(require_menu(_WU, "view")),
    search: str | None = Query(default=None, max_length=100),
    status: str | None = Query(default=None, pattern="^[AN]$"),
    parent_id: str | None = Query(default=None, max_length=50),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    params: dict = {"page": page, "page_size": page_size}
    for k, v in (("search", search), ("status", status), ("parent_id", parent_id)):
        if v:
            params[k] = v
    return relay(await get_api_python(f"{_B}/work-units", params=params))


@router.get("/work-units/lookup")
async def lookup_work_units(_: str = Depends(require_menu(_WU, "view"))):
    return relay(await get_api_python(f"{_B}/work-units/lookup"))


@router.get("/work-units/{work_unit_id}")
async def get_work_unit(work_unit_id: IdPath, _: str = Depends(require_menu(_WU, "detail"))):
    return relay(await get_api_python(f"{_B}/work-units/{seg(work_unit_id)}"))


@router.post("/work-units", status_code=201)
async def create_work_unit(
    body: WorkUnitIn, request: Request, user_id: str = Depends(require_menu(_WU, "tambah"))
):
    resp = await post_api_python(f"{_B}/work-units", json_body={**body.model_dump(), "updated_by": user_id})
    if resp.status_code < 300:
        await audit_hr(request, "hr_work_unit_created", user_id, {"menu_key": _WU, "work_unit_id": body.work_unit_id.strip().upper()})
    return relay(resp)


@router.put("/work-units/{work_unit_id}")
async def update_work_unit(
    work_unit_id: IdPath, body: WorkUnitEditIn, request: Request,
    user_id: str = Depends(require_menu(_WU, "edit")),
):
    resp = await post_api_python(
        f"{_B}/work-units/{seg(work_unit_id)}", json_body={**body.model_dump(), "updated_by": user_id}, method="PUT"
    )
    if resp.status_code < 300:
        await audit_hr(request, "hr_work_unit_updated", user_id, {"menu_key": _WU, "work_unit_id": work_unit_id.upper()})
    return relay(resp)


@router.patch("/work-units/{work_unit_id}/deactivate")
async def deactivate_work_unit(
    work_unit_id: IdPath, body: DeactivateIn, request: Request,
    user_id: str = Depends(require_menu(_WU, "edit")),
):
    resp = await post_api_python(
        f"{_B}/work-units/{seg(work_unit_id)}/deactivate",
        json_body={"nonactive_date": body.nonactive_date.isoformat(), "updated_by": user_id},
        method="PATCH",
    )
    if resp.status_code < 300:
        await audit_hr(request, "hr_work_unit_deactivated", user_id, {"menu_key": _WU, "work_unit_id": work_unit_id.upper()})
    return relay(resp)


@router.patch("/work-units/{work_unit_id}/activate")
async def activate_work_unit(
    work_unit_id: IdPath, request: Request, user_id: str = Depends(require_menu(_WU, "edit"))
):
    resp = await post_api_python(
        f"{_B}/work-units/{seg(work_unit_id)}/activate", json_body={"updated_by": user_id}, method="PATCH"
    )
    if resp.status_code < 300:
        await audit_hr(request, "hr_work_unit_activated", user_id, {"menu_key": _WU, "work_unit_id": work_unit_id.upper()})
    return relay(resp)


# ── Level Jabatan ─────────────────────────────────────────────────────────────


@router.get("/positions")
async def list_positions(
    _: str = Depends(require_menu(_POS, "view")),
    search: str | None = Query(default=None, max_length=100),
    status: str | None = Query(default=None, pattern="^[AN]$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    params: dict = {"page": page, "page_size": page_size}
    for k, v in (("search", search), ("status", status)):
        if v:
            params[k] = v
    return relay(await get_api_python(f"{_B}/positions", params=params))


@router.get("/positions/lookup")
async def lookup_positions(_: str = Depends(require_menu(_POS, "view"))):
    return relay(await get_api_python(f"{_B}/positions/lookup"))


@router.get("/positions/{position_id}")
async def get_position(position_id: IdPath, _: str = Depends(require_menu(_POS, "detail"))):
    return relay(await get_api_python(f"{_B}/positions/{seg(position_id)}"))


@router.post("/positions", status_code=201)
async def create_position(
    body: PositionIn, request: Request, user_id: str = Depends(require_menu(_POS, "tambah"))
):
    resp = await post_api_python(f"{_B}/positions", json_body={**body.model_dump(), "updated_by": user_id})
    if resp.status_code < 300:
        await audit_hr(request, "hr_position_created", user_id, {"menu_key": _POS, "position_id": body.position_id.strip().upper()})
    return relay(resp)


@router.put("/positions/{position_id}")
async def update_position(
    position_id: IdPath, body: PositionEditIn, request: Request,
    user_id: str = Depends(require_menu(_POS, "edit")),
):
    resp = await post_api_python(
        f"{_B}/positions/{seg(position_id)}", json_body={**body.model_dump(), "updated_by": user_id}, method="PUT"
    )
    if resp.status_code < 300:
        await audit_hr(request, "hr_position_updated", user_id, {"menu_key": _POS, "position_id": position_id.upper()})
    return relay(resp)


@router.post("/positions/{position_id}/jobdesk")
async def upload_position_jobdesk(
    position_id: IdPath, request: Request, file: UploadFile = JobdeskFile,
    user_id: str = Depends(require_menu(_POS, "edit")),
):
    resp = await upload_jobdesk(f"{_B}/positions/{seg(position_id)}/jobdesk", user_id, file)
    if resp.status_code < 300:
        await audit_hr(request, "hr_position_jobdesk_uploaded", user_id, {"menu_key": _POS, "position_id": position_id.upper()})
    return relay(resp)


@router.get("/positions/{position_id}/jobdesk")
async def download_position_jobdesk(position_id: IdPath, _: str = Depends(require_menu(_POS, "detail"))):
    return await download_jobdesk(f"{_B}/positions/{seg(position_id)}/jobdesk")


@router.patch("/positions/{position_id}/deactivate")
async def deactivate_position(
    position_id: IdPath, body: DeactivateIn, request: Request,
    user_id: str = Depends(require_menu(_POS, "edit")),
):
    resp = await post_api_python(
        f"{_B}/positions/{seg(position_id)}/deactivate",
        json_body={"nonactive_date": body.nonactive_date.isoformat(), "updated_by": user_id},
        method="PATCH",
    )
    if resp.status_code < 300:
        await audit_hr(request, "hr_position_deactivated", user_id, {"menu_key": _POS, "position_id": position_id.upper()})
    return relay(resp)


@router.patch("/positions/{position_id}/activate")
async def activate_position(
    position_id: IdPath, request: Request, user_id: str = Depends(require_menu(_POS, "edit"))
):
    resp = await post_api_python(
        f"{_B}/positions/{seg(position_id)}/activate", json_body={"updated_by": user_id}, method="PATCH"
    )
    if resp.status_code < 300:
        await audit_hr(request, "hr_position_activated", user_id, {"menu_key": _POS, "position_id": position_id.upper()})
    return relay(resp)


# ── Jabatan Bidang Kerja ──────────────────────────────────────────────────────


@router.get("/work-unit-positions")
async def list_work_unit_positions(
    _: str = Depends(require_menu(_WUP, "view")),
    search: str | None = Query(default=None, max_length=100),
    work_unit_id: str | None = Query(default=None, max_length=50),
    position_id: str | None = Query(default=None, max_length=50),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    params: dict = {"page": page, "page_size": page_size}
    for k, v in (("search", search), ("work_unit_id", work_unit_id), ("position_id", position_id)):
        if v:
            params[k] = v
    return relay(await get_api_python(f"{_B}/work-unit-positions", params=params))


@router.get("/work-unit-positions/{work_unit_id}/{position_id}")
async def get_work_unit_position(
    work_unit_id: IdPath, position_id: IdPath, _: str = Depends(require_menu(_WUP, "detail"))
):
    return relay(await get_api_python(f"{_B}/work-unit-positions/{seg(work_unit_id)}/{seg(position_id)}"))


@router.post("/work-unit-positions", status_code=201)
async def create_work_unit_position(
    body: AssignIn, request: Request, user_id: str = Depends(require_menu(_WUP, "tambah"))
):
    resp = await post_api_python(
        f"{_B}/work-unit-positions", json_body={**body.model_dump(), "updated_by": user_id}
    )
    if resp.status_code < 300:
        await audit_hr(
            request, "hr_work_unit_position_assigned", user_id,
            {"menu_key": _WUP, "work_unit_id": body.work_unit_id.strip().upper(), "position_id": body.position_id.strip().upper()},
        )
    return relay(resp)


@router.post("/work-unit-positions/{work_unit_id}/{position_id}/jobdesk")
async def upload_work_unit_position_jobdesk(
    work_unit_id: IdPath, position_id: IdPath, request: Request, file: UploadFile = JobdeskFile,
    user_id: str = Depends(require_menu(_WUP, "edit")),
):
    resp = await upload_jobdesk(
        f"{_B}/work-unit-positions/{seg(work_unit_id)}/{seg(position_id)}/jobdesk", user_id, file
    )
    if resp.status_code < 300:
        await audit_hr(
            request, "hr_work_unit_position_jobdesk_uploaded", user_id,
            {"menu_key": _WUP, "work_unit_id": work_unit_id.upper(), "position_id": position_id.upper()},
        )
    return relay(resp)


@router.get("/work-unit-positions/{work_unit_id}/{position_id}/jobdesk")
async def download_work_unit_position_jobdesk(
    work_unit_id: IdPath, position_id: IdPath, _: str = Depends(require_menu(_WUP, "detail"))
):
    return await download_jobdesk(f"{_B}/work-unit-positions/{seg(work_unit_id)}/{seg(position_id)}/jobdesk")


@router.delete("/work-unit-positions/{work_unit_id}/{position_id}")
async def delete_work_unit_position(
    work_unit_id: IdPath, position_id: IdPath, request: Request,
    user_id: str = Depends(require_menu(_WUP, "hapus")),
):
    resp = await post_api_python(
        f"{_B}/work-unit-positions/{seg(work_unit_id)}/{seg(position_id)}",
        json_body={}, method="DELETE", params={"updated_by": user_id},
    )
    if resp.status_code < 300:
        await audit_hr(
            request, "hr_work_unit_position_removed", user_id,
            {"menu_key": _WUP, "work_unit_id": work_unit_id.upper(), "position_id": position_id.upper()},
        )
    return relay(resp)
