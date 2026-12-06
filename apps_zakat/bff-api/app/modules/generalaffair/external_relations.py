"""BFF — Hubungan Eksternal (`generalaffair`): Wilayah, Organisasi Islam, Kantor Berita."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import current_user_id_or_401, require_menu
from app.services.proxy import get_api_python, post_api_python
from app.services.session_ctx import resolve_branch, session_json

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/generalaffair/external-relations",
    tags=["generalaffair-external-relations"],
)

_BASE = "/api/generalaffair/external-relations"
_MENU_REGION = "generalaffair.external-relations.region"
_MENU_ISLAMIC_ORG = "generalaffair.external-relations.islamic-org"
_MENU_NEWS_AGENCY = "generalaffair.external-relations.news-agency"


def _extract_data(downstream: Any) -> dict[str, Any]:
    try:
        body = downstream.json()
    except Exception:
        return {}
    data = body.get("data") if isinstance(body, dict) else None
    return data if isinstance(data, dict) else {}


async def _audit(
    request: Request,
    *,
    event: str,
    user_id: str,
    menu_key: str,
    action: str,
    resource: str,
    entity_id: int | None = None,
    contact_id: int | None = None,
) -> None:
    """Catat metadata non-PII mutasi ke `isf_auth.audit_log` (best-effort)."""
    audit = getattr(request.app.state, "audit", None)
    if audit is None:
        return
    payload: dict[str, Any] = {
        "menu_key": menu_key,
        "action": action,
        "resource": resource,
        "entity_id": entity_id,
    }
    if contact_id is not None:
        payload["contact_id"] = contact_id
    try:
        await audit.log(event, user_id=user_id, payload=payload)
    except Exception as exc:  # pragma: no cover - audit tidak boleh memblok operasi
        logger.warning("audit %s gagal: %s", event, type(exc).__name__)


# ── Wilayah & Perwakilan ──────────────────────────────────────────────────────


@router.get("/regions")
async def list_regions(
    request: Request,
    _: str = Depends(require_menu(_MENU_REGION)),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    params: dict[str, Any] = {"page": page, "page_size": page_size}
    if search:
        params["search"] = search
    downstream = await get_api_python(f"{_BASE}/regions", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/regions/{region_id}")
async def get_region(
    request: Request,
    region_id: int,
    _: str = Depends(require_menu(_MENU_REGION)),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await get_api_python(f"{_BASE}/regions/{region_id}")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.post("/regions", status_code=201)
async def create_region(
    request: Request,
    _: str = Depends(require_menu(_MENU_REGION)),
):
    user_id, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    body = await session_json(request, branch_field=None)
    downstream = await post_api_python(f"{_BASE}/regions", json_body=body)
    if downstream.status_code < 300:
        data = _extract_data(downstream)
        await _audit(
            request,
            event="ga_region_created",
            user_id=user_id,
            menu_key=_MENU_REGION,
            action="create",
            resource="region",
            entity_id=data.get("region_area_id"),
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.put("/regions/{region_id}")
async def update_region(
    request: Request,
    region_id: int,
    _: str = Depends(require_menu(_MENU_REGION)),
):
    user_id, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    body = await session_json(request, branch_field=None)
    downstream = await post_api_python(f"{_BASE}/regions/{region_id}", json_body=body, method="PUT")
    if downstream.status_code < 300:
        await _audit(
            request,
            event="ga_region_updated",
            user_id=user_id,
            menu_key=_MENU_REGION,
            action="update",
            resource="region",
            entity_id=region_id,
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.delete("/regions/{region_id}")
async def delete_region(
    request: Request,
    region_id: int,
    _: str = Depends(require_menu(_MENU_REGION)),
):
    user_id, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await post_api_python(f"{_BASE}/regions/{region_id}", json_body={}, method="DELETE")
    if downstream.status_code < 300:
        await _audit(
            request,
            event="ga_region_deleted",
            user_id=user_id,
            menu_key=_MENU_REGION,
            action="delete",
            resource="region",
            entity_id=region_id,
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get("/regions/{region_id}/representatives")
async def list_representatives(
    request: Request,
    region_id: int,
    _: str = Depends(require_menu(_MENU_REGION)),
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    params: dict[str, Any] = {"page": page, "page_size": page_size}
    if search:
        params["search"] = search
    downstream = await get_api_python(f"{_BASE}/regions/{region_id}/representatives", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.post("/regions/{region_id}/representatives", status_code=201)
async def create_representative(
    request: Request,
    region_id: int,
    _: str = Depends(require_menu(_MENU_REGION)),
):
    user_id, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    body = await session_json(request, branch_field=None)
    body["branch_code"] = resolve_branch(request)
    downstream = await post_api_python(f"{_BASE}/regions/{region_id}/representatives", json_body=body)
    if downstream.status_code < 300:
        data = _extract_data(downstream)
        await _audit(
            request,
            event="ga_representative_created",
            user_id=user_id,
            menu_key=_MENU_REGION,
            action="create",
            resource="representative",
            entity_id=region_id,
            contact_id=data.get("region_representation_id"),
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.put("/regions/{region_id}/representatives/{rep_id}")
async def update_representative(
    request: Request,
    region_id: int,
    rep_id: int,
    _: str = Depends(require_menu(_MENU_REGION)),
):
    user_id, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    body = await session_json(request, branch_field=None)
    downstream = await post_api_python(
        f"{_BASE}/regions/{region_id}/representatives/{rep_id}",
        json_body=body,
        method="PUT",
    )
    if downstream.status_code < 300:
        await _audit(
            request,
            event="ga_representative_updated",
            user_id=user_id,
            menu_key=_MENU_REGION,
            action="update",
            resource="representative",
            entity_id=region_id,
            contact_id=rep_id,
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.delete("/regions/{region_id}/representatives/{rep_id}")
async def delete_representative(
    request: Request,
    region_id: int,
    rep_id: int,
    _: str = Depends(require_menu(_MENU_REGION)),
):
    user_id, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await post_api_python(
        f"{_BASE}/regions/{region_id}/representatives/{rep_id}",
        json_body={},
        method="DELETE",
    )
    if downstream.status_code < 300:
        await _audit(
            request,
            event="ga_representative_deleted",
            user_id=user_id,
            menu_key=_MENU_REGION,
            action="delete",
            resource="representative",
            entity_id=region_id,
            contact_id=rep_id,
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── Organisasi Islam & Kantor Berita (shared registration helper) ─────────────


def _register_external_org_routes(
    *,
    org_segment: str,
    contact_segment: str,
    menu_key: str,
    org_resource: str,
    contact_resource: str,
) -> None:
    @router.get(f"/{org_segment}")
    async def list_orgs(
        request: Request,
        _: str = Depends(require_menu(menu_key)),
        search: str | None = Query(default=None, max_length=100),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=200),
    ):
        _, err_resp = await current_user_id_or_401(request)
        if err_resp:
            return err_resp
        params: dict[str, Any] = {"page": page, "page_size": page_size}
        if search:
            params["search"] = search
        downstream = await get_api_python(f"{_BASE}/{org_segment}", params=params)
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    @router.get(f"/{org_segment}/{{org_id}}")
    async def get_org(
        request: Request,
        org_id: int,
        _: str = Depends(require_menu(menu_key)),
    ):
        _, err_resp = await current_user_id_or_401(request)
        if err_resp:
            return err_resp
        downstream = await get_api_python(f"{_BASE}/{org_segment}/{org_id}")
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    @router.post(f"/{org_segment}", status_code=201)
    async def create_org(
        request: Request,
        _: str = Depends(require_menu(menu_key)),
    ):
        user_id, err_resp = await current_user_id_or_401(request)
        if err_resp:
            return err_resp
        body = await session_json(request, branch_field=None)
        downstream = await post_api_python(f"{_BASE}/{org_segment}", json_body=body)
        if downstream.status_code < 300:
            data = _extract_data(downstream)
            await _audit(
                request,
                event=f"ga_{org_resource}_created",
                user_id=user_id,
                menu_key=menu_key,
                action="create",
                resource=org_resource,
                entity_id=data.get("ext_org_id"),
            )
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    @router.put(f"/{org_segment}/{{org_id}}")
    async def update_org(
        request: Request,
        org_id: int,
        _: str = Depends(require_menu(menu_key)),
    ):
        user_id, err_resp = await current_user_id_or_401(request)
        if err_resp:
            return err_resp
        body = await session_json(request, branch_field=None)
        downstream = await post_api_python(
            f"{_BASE}/{org_segment}/{org_id}",
            json_body=body,
            method="PUT",
        )
        if downstream.status_code < 300:
            await _audit(
                request,
                event=f"ga_{org_resource}_updated",
                user_id=user_id,
                menu_key=menu_key,
                action="update",
                resource=org_resource,
                entity_id=org_id,
            )
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    @router.delete(f"/{org_segment}/{{org_id}}")
    async def delete_org(
        request: Request,
        org_id: int,
        _: str = Depends(require_menu(menu_key)),
    ):
        user_id, err_resp = await current_user_id_or_401(request)
        if err_resp:
            return err_resp
        downstream = await post_api_python(
            f"{_BASE}/{org_segment}/{org_id}",
            json_body={},
            method="DELETE",
        )
        if downstream.status_code < 300:
            await _audit(
                request,
                event=f"ga_{org_resource}_deleted",
                user_id=user_id,
                menu_key=menu_key,
                action="delete",
                resource=org_resource,
                entity_id=org_id,
            )
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    @router.get(f"/{org_segment}/{{org_id}}/{contact_segment}")
    async def list_org_contacts(
        request: Request,
        org_id: int,
        _: str = Depends(require_menu(menu_key)),
        search: str | None = Query(default=None, max_length=100),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=200),
    ):
        _, err_resp = await current_user_id_or_401(request)
        if err_resp:
            return err_resp
        params: dict[str, Any] = {"page": page, "page_size": page_size}
        if search:
            params["search"] = search
        downstream = await get_api_python(
            f"{_BASE}/{org_segment}/{org_id}/{contact_segment}",
            params=params,
        )
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    @router.post(f"/{org_segment}/{{org_id}}/{contact_segment}", status_code=201)
    async def create_org_contact(
        request: Request,
        org_id: int,
        _: str = Depends(require_menu(menu_key)),
    ):
        user_id, err_resp = await current_user_id_or_401(request)
        if err_resp:
            return err_resp
        body = await session_json(request, branch_field=None)
        body["branch_code"] = resolve_branch(request)
        downstream = await post_api_python(
            f"{_BASE}/{org_segment}/{org_id}/{contact_segment}",
            json_body=body,
        )
        if downstream.status_code < 300:
            data = _extract_data(downstream)
            await _audit(
                request,
                event=f"ga_{contact_resource}_created",
                user_id=user_id,
                menu_key=menu_key,
                action="create",
                resource=contact_resource,
                entity_id=org_id,
                contact_id=data.get("ext_contact_id"),
            )
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    @router.put(f"/{org_segment}/{{org_id}}/{contact_segment}/{{contact_id}}")
    async def update_org_contact(
        request: Request,
        org_id: int,
        contact_id: int,
        _: str = Depends(require_menu(menu_key)),
    ):
        user_id, err_resp = await current_user_id_or_401(request)
        if err_resp:
            return err_resp
        body = await session_json(request, branch_field=None)
        downstream = await post_api_python(
            f"{_BASE}/{org_segment}/{org_id}/{contact_segment}/{contact_id}",
            json_body=body,
            method="PUT",
        )
        if downstream.status_code < 300:
            await _audit(
                request,
                event=f"ga_{contact_resource}_updated",
                user_id=user_id,
                menu_key=menu_key,
                action="update",
                resource=contact_resource,
                entity_id=org_id,
                contact_id=contact_id,
            )
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    @router.delete(f"/{org_segment}/{{org_id}}/{contact_segment}/{{contact_id}}")
    async def delete_org_contact(
        request: Request,
        org_id: int,
        contact_id: int,
        _: str = Depends(require_menu(menu_key)),
    ):
        user_id, err_resp = await current_user_id_or_401(request)
        if err_resp:
            return err_resp
        downstream = await post_api_python(
            f"{_BASE}/{org_segment}/{org_id}/{contact_segment}/{contact_id}",
            json_body={},
            method="DELETE",
        )
        if downstream.status_code < 300:
            await _audit(
                request,
                event=f"ga_{contact_resource}_deleted",
                user_id=user_id,
                menu_key=menu_key,
                action="delete",
                resource=contact_resource,
                entity_id=org_id,
                contact_id=contact_id,
            )
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())


_register_external_org_routes(
    org_segment="islamic-organizations",
    contact_segment="contacts",
    menu_key=_MENU_ISLAMIC_ORG,
    org_resource="islamic_org",
    contact_resource="islamic_org_contact",
)

_register_external_org_routes(
    org_segment="news-agencies",
    contact_segment="journalists",
    menu_key=_MENU_NEWS_AGENCY,
    org_resource="news_agency",
    contact_resource="journalist",
)
