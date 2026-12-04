from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, Response
from app.services.auth import current_user_id_or_401, require_menu
from app.services.proxy import get_api_python
from fastapi import APIRouter, Body, Depends, Query, Request
from fastapi.responses import JSONResponse
from app.services.proxy import get_api_python, post_api_python

coa_router = APIRouter(prefix="/api/finance/master/coa", tags=["coa"])


def _build_passthrough_params(
    search: str | None,
    type: str | None,
    is_detail: str | None,
    max_level: int | None,
) -> dict[str, str | int]:
    params: dict[str, str | int] = {}
    if search:
        params["search"] = search
    if type:
        params["type"] = type
    if is_detail:
        params["is_detail"] = is_detail
    if max_level is not None:
        params["max_level"] = max_level
    return params


@coa_router.get("/accounts")
async def accounts(
    request: Request,
    _: str = Depends(require_menu("finance.coa")),
    search: str | None = Query(default=None),
    type: str | None = Query(default=None),
    is_detail: str | None = Query(default=None),
    max_level: int | None = Query(default=None, ge=0, le=10),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response

    params = _build_passthrough_params(search, type, is_detail, max_level)
    params["page"] = page
    params["page_size"] = page_size
    downstream = await get_api_python("/api/finance/master/coa/accounts", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@coa_router.get("/accounts.xlsx")
async def accounts_xlsx(
    request: Request,
    _: str = Depends(require_menu("finance.coa")),
    search: str | None = Query(default=None),
    type: str | None = Query(default=None),
    is_detail: str | None = Query(default=None),
    max_level: int | None = Query(default=None, ge=0, le=10),
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response

    params = _build_passthrough_params(search, type, is_detail, max_level)
    downstream = await get_api_python(
        "/api/finance/master/coa/accounts.xlsx", params=params or None
    )
    if downstream.status_code != 200:
        try:
            return JSONResponse(
                status_code=downstream.status_code, content=downstream.json()
            )
        except Exception:
            return Response(
                content=downstream.content, status_code=downstream.status_code
            )
    return Response(
        content=downstream.content,
        media_type=downstream.headers.get(
            "content-type", "application/octet-stream"
        ),
        headers={
            "Content-Disposition": downstream.headers.get(
                "Content-Disposition", 'attachment; filename="coa.xlsx"'
            ),
        },
    )

parameter_router = APIRouter(prefix="/api/finance/master/parameter", tags=["parameter"])


@parameter_router.get("/pemilik-anggaran")
async def list_owners(
    request: Request,
    _:       str       = Depends(require_menu("finance.parameter.budget_owner")),
    page:    int       = Query(default=1,    ge=1),
    limit:   int       = Query(default=25,   ge=1, le=100),
    q:       str | None = Query(default=None),
):
    _, err = await current_user_id_or_401(request)
    if err:
        return err
    params: dict = {"page": page, "limit": limit}
    if q:
        params["q"] = q
    downstream = await get_api_python("/api/finance/master/parameter/pemilik-anggaran", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@parameter_router.get("/pemilik-anggaran/lookup")
async def lookup_owners(
    request: Request,
    _:       str       = Depends(require_menu("finance.parameter.budget_owner")),
    q:       str | None = Query(default=None),
):
    _, err = await current_user_id_or_401(request)
    if err:
        return err
    params: dict = {}
    if q:
        params["q"] = q
    downstream = await get_api_python("/api/finance/master/parameter/pemilik-anggaran/lookup", params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@parameter_router.get("/pemilik-anggaran/{ownerid}")
async def get_owner(
    request: Request,
    ownerid: int,
    _:       str = Depends(require_menu("finance.parameter.budget_owner")),
):
    _, err = await current_user_id_or_401(request)
    if err:
        return err
    downstream = await get_api_python(f"/api/finance/master/parameter/pemilik-anggaran/{ownerid}")
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


def _with_actor(request: Request, user_id: str, payload: dict | None) -> dict:
    """Body ke api-python + identitas dari SESSION. Nilai `updated_by`/`branch_code`
    dari client selalu ditimpa (anti-spoofing pelaku)."""
    body = dict(payload or {})
    body["updated_by"] = user_id
    body["branch_code"] = request.session.get("primary_branch") or ""
    return body


async def _audit_owner(
    request: Request, user_id: str, action: str, downstream, *, ownerid, ownercode=None
) -> None:
    """Audit log metadata saja (id, kode, aksi) — tanpa nilai field lain. Gagal audit
    tidak boleh menggagalkan response."""
    audit = getattr(request.app.state, "audit", None)
    if audit is None or downstream.status_code != 200:
        return
    try:
        await audit.log(
            f"budget_owner_{action}",
            user_id=user_id,
            tenant_id=request.session.get("active_tenant_id"),
            ip=request.client.host if request.client else None,
            payload={"ownerid": ownerid, "ownercode": ownercode, "action": action},
        )
    except Exception:
        pass


@parameter_router.post("/pemilik-anggaran")
async def create_owner(
    request: Request,
    _:       str  = Depends(require_menu("finance.parameter.budget_owner.create")),
    payload: dict = Body(...),
):
    user_id, err = await current_user_id_or_401(request)
    if err:
        return err
    downstream = await post_api_python(
        "/api/finance/master/parameter/pemilik-anggaran",
        json_body=_with_actor(request, user_id, payload),
    )
    body = downstream.json()
    ownerid = (body.get("data") or {}).get("ownerid") if isinstance(body, dict) else None
    await _audit_owner(
        request, user_id, "create", downstream,
        ownerid=ownerid, ownercode=(payload.get("ownercode") or "").strip() or None,
    )
    return JSONResponse(status_code=downstream.status_code, content=body)


@parameter_router.put("/pemilik-anggaran/{ownerid}")
async def update_owner(
    request: Request,
    ownerid: int,
    _:       str  = Depends(require_menu("finance.parameter.budget_owner.edit")),
    payload: dict = Body(...),
):
    user_id, err = await current_user_id_or_401(request)
    if err:
        return err
    downstream = await post_api_python(
        f"/api/finance/master/parameter/pemilik-anggaran/{ownerid}",
        json_body=_with_actor(request, user_id, payload), method="PUT",
    )
    await _audit_owner(
        request, user_id, "update", downstream,
        ownerid=ownerid, ownercode=(payload.get("ownercode") or "").strip() or None,
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@parameter_router.delete("/pemilik-anggaran/{ownerid}")
async def delete_owner(
    request: Request,
    ownerid: int,
    _:       str = Depends(require_menu("finance.parameter.budget_owner.delete")),
):
    user_id, err = await current_user_id_or_401(request)
    if err:
        return err
    downstream = await post_api_python(
        f"/api/finance/master/parameter/pemilik-anggaran/{ownerid}",
        json_body=_with_actor(request, user_id, {}), method="DELETE",
    )
    await _audit_owner(request, user_id, "delete", downstream, ownerid=ownerid)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())
