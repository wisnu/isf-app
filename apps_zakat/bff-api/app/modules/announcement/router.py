"""BFF user Pengumuman → api-python /api/announcements.

Semua user login (tanpa menu key). `user_id`, `active_tenant_id`, `roles` HANYA dari
session — route ini tidak menerima identitas dari query/body klien (anti-IDOR).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Request
from fastapi.responses import JSONResponse

from app.services.auth import current_user_id_or_401
from app.services.proxy import get_api_python, post_api_python
from app.shared.response import ok

router = APIRouter(prefix="/api/announcements", tags=["announcement"])

AnnouncementId = Annotated[str, Path(pattern=r"^[0-9]{1,18}$")]


def _session_roles(request: Request) -> list[str]:
    out: list[str] = []
    for r in request.session.get("roles") or []:
        rid = str(r or "").strip().upper()
        if rid and rid not in out:
            out.append(rid)
    return out


@router.get("/active")
async def list_active(request: Request):
    user_id, error = await current_user_id_or_401(request)
    if error is not None:
        return error
    tenant = request.session.get("active_tenant_id")
    if not tenant:
        return ok([])
    resp = await get_api_python(
        "/api/announcements/active",
        params={"user_id": user_id, "tenant_id": str(tenant), "roles": _session_roles(request)},
    )
    return JSONResponse(status_code=resp.status_code, content=resp.json())


@router.post("/{ann_id}/read")
async def mark_read(ann_id: AnnouncementId, request: Request):
    user_id, error = await current_user_id_or_401(request)
    if error is not None:
        return error
    tenant = request.session.get("active_tenant_id")
    if not tenant:
        return JSONResponse(
            status_code=404,
            content={"error": {"code": "NOT_FOUND", "message": "Pengumuman tidak ditemukan", "details": None}, "meta": {}},
        )
    body = {"user_id": user_id, "tenant_id": str(tenant), "roles": _session_roles(request)}
    resp = await post_api_python(f"/api/announcements/{ann_id}/read", json_body=body)
    return JSONResponse(status_code=resp.status_code, content=resp.json())
