"""BFF admin Pengumuman → api-python /api/appadmin/announcements.

Menu key `appadmin.announcement`; aksi diturunkan dari method (GET→view, POST→tambah,
PUT/PATCH→edit, DELETE→hapus). `tenant_id` & pelaku DISUNTIK dari session — field itu di
body klien diabaikan (model tidak mendeklarasikannya). Audit tanpa isi `body`.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.services.auth import require_menu
from app.services.proxy import get_api_python, post_api_python
from app.shared.response import err

router = APIRouter(prefix="/api/appadmin/announcements", tags=["appadmin-announcement"])

MENU_KEY = "appadmin.announcement"
AnnouncementId = Annotated[str, Path(pattern=r"^[0-9]{1,18}$")]


class AnnouncementIn(BaseModel):
    title: str = Field(..., max_length=120)
    body: str = Field(..., max_length=2000)
    level: Literal["info", "warning", "critical"] = "info"
    target_type: Literal["all", "roles"] = "all"
    role_ids: list[str] = Field(default_factory=list, max_length=50)
    start_date: date | None = None
    end_date: date | None = None
    is_active: bool = True


class StatusIn(BaseModel):
    is_active: bool


def _tenant(request: Request) -> str | None:
    tenant = request.session.get("active_tenant_id")
    return str(tenant) if tenant else None


def _no_tenant() -> JSONResponse:
    return JSONResponse(status_code=403, content=err("NO_TENANT", "Tenant aktif tidak ditemukan"))


async def _audit(request: Request, event: str, user_id: str, payload: dict) -> None:
    audit = getattr(request.app.state, "audit", None)
    if audit is None:
        return
    try:
        await audit.log(event, user_id=user_id, payload=payload)
    except Exception:
        pass


def _relay(resp) -> JSONResponse:
    return JSONResponse(status_code=resp.status_code, content=resp.json())


def _meta(resp, fallback_id: str) -> dict:
    """Metadata audit (tanpa body). Kosong bila downstream gagal."""
    try:
        d = resp.json().get("data") or {}
    except Exception:
        d = {}
    return {
        "id": d.get("id", fallback_id),
        "title": d.get("title"),
        "level": d.get("level"),
        "target_type": d.get("target_type"),
    }


@router.get("/lookup/roles")
async def lookup_roles(user_id: str = Depends(require_menu(MENU_KEY))):
    return _relay(await get_api_python("/api/appadmin/announcements/lookup/roles"))


@router.get("")
async def list_announcements(
    request: Request,
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=100),
    keyword: str | None = Query(None, max_length=100),
    state: str | None = Query(None, pattern="^(live|scheduled|expired|inactive)$"),
    level: str | None = Query(None, pattern="^(info|warning|critical)$"),
    user_id: str = Depends(require_menu(MENU_KEY)),
):
    tenant = _tenant(request)
    if not tenant:
        return _no_tenant()
    params: dict = {"tenant_id": tenant, "page": page, "limit": limit}
    if keyword:
        params["keyword"] = keyword
    if state:
        params["state"] = state
    if level:
        params["level"] = level
    return _relay(await get_api_python("/api/appadmin/announcements", params=params))


@router.get("/{ann_id}")
async def get_announcement(
    ann_id: AnnouncementId,
    request: Request,
    user_id: str = Depends(require_menu(MENU_KEY)),
):
    tenant = _tenant(request)
    if not tenant:
        return _no_tenant()
    return _relay(
        await get_api_python(f"/api/appadmin/announcements/{ann_id}", params={"tenant_id": tenant})
    )


@router.post("")
async def create_announcement(
    payload: AnnouncementIn,
    request: Request,
    user_id: str = Depends(require_menu(MENU_KEY)),
):
    tenant = _tenant(request)
    if not tenant:
        return _no_tenant()
    body = {**payload.model_dump(mode="json"), "tenant_id": tenant, "created_by": user_id}
    resp = await post_api_python("/api/appadmin/announcements", json_body=body)
    if resp.status_code < 400:
        await _audit(request, "announcement_created", user_id, _meta(resp, ""))
    return _relay(resp)


@router.put("/{ann_id}")
async def update_announcement(
    ann_id: AnnouncementId,
    payload: AnnouncementIn,
    request: Request,
    user_id: str = Depends(require_menu(MENU_KEY)),
):
    tenant = _tenant(request)
    if not tenant:
        return _no_tenant()
    body = {**payload.model_dump(mode="json"), "tenant_id": tenant, "updated_by": user_id}
    resp = await post_api_python(
        f"/api/appadmin/announcements/{ann_id}", json_body=body, method="PUT"
    )
    if resp.status_code < 400:
        await _audit(request, "announcement_updated", user_id, _meta(resp, ann_id))
    return _relay(resp)


@router.patch("/{ann_id}/status")
async def update_status(
    ann_id: AnnouncementId,
    payload: StatusIn,
    request: Request,
    user_id: str = Depends(require_menu(MENU_KEY)),
):
    tenant = _tenant(request)
    if not tenant:
        return _no_tenant()
    body = {"is_active": payload.is_active, "tenant_id": tenant, "updated_by": user_id}
    resp = await post_api_python(
        f"/api/appadmin/announcements/{ann_id}/status", json_body=body, method="PATCH"
    )
    if resp.status_code < 400:
        meta = _meta(resp, ann_id)
        meta["is_active"] = payload.is_active
        await _audit(request, "announcement_status_changed", user_id, meta)
    return _relay(resp)


@router.delete("/{ann_id}")
async def delete_announcement(
    ann_id: AnnouncementId,
    request: Request,
    user_id: str = Depends(require_menu(MENU_KEY)),
):
    tenant = _tenant(request)
    if not tenant:
        return _no_tenant()
    # Ambil metadata sebelum dihapus agar audit memuat judul/level (tanpa body).
    before = await get_api_python(
        f"/api/appadmin/announcements/{ann_id}", params={"tenant_id": tenant}
    )
    meta = _meta(before, ann_id) if before.status_code < 400 else {"id": ann_id}
    resp = await post_api_python(
        f"/api/appadmin/announcements/{ann_id}",
        json_body={},
        method="DELETE",
        params={"tenant_id": tenant},
    )
    if resp.status_code < 400:
        await _audit(request, "announcement_deleted", user_id, meta)
    return _relay(resp)
