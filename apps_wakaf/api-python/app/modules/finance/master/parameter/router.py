from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from app.shared.actor import MissingIdentityError, require_actor
from app.shared.db import ping
from app.shared.response import err, ok
from . import service

router = APIRouter(prefix="/finance/master/parameter", tags=["parameter"])


def _actor(payload: dict) -> tuple[str, str]:
    """Pelaku + cabang dari body (diisi BFF dari session). Kosong → 422."""
    try:
        user_id = require_actor(payload.get("updated_by"), "updated_by")
    except MissingIdentityError as exc:
        raise HTTPException(422, str(exc)) from exc
    return user_id, (payload.get("branch_code") or "").strip()


@router.get("/pemilik-anggaran")
async def list_owners(
    page:  int        = Query(default=1,    ge=1),
    limit: int        = Query(default=25,   ge=1, le=100),
    q:     str | None = Query(default=None, max_length=100),
):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database tidak tersedia"))
    data = await service.list_budget_owners(page=page, limit=limit, q=q)
    return ok(data)


@router.get("/pemilik-anggaran/lookup")
async def lookup_owners(q: str | None = Query(default=None, max_length=100)):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database tidak tersedia"))
    data = await service.lookup_groups(q=q)
    return ok({"data": data})


@router.get("/pemilik-anggaran/{ownerid}")
async def get_owner(ownerid: int):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database tidak tersedia"))
    data = await service.get_budget_owner(ownerid)
    return ok(data)


@router.post("/pemilik-anggaran")
async def create_owner(request: Request, payload: dict = Body(...)):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database tidak tersedia"))
    user_id, branch_code = _actor(payload)
    ownerid = await service.create_owner(payload, user_id, branch_code)
    return ok({"ownerid": ownerid})


@router.put("/pemilik-anggaran/{ownerid}")
async def update_owner(ownerid: int, request: Request, payload: dict = Body(...)):
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database tidak tersedia"))
    user_id, branch_code = _actor(payload)
    await service.update_owner(ownerid, payload, user_id, branch_code)
    return ok({"ownerid": ownerid})


@router.delete("/pemilik-anggaran/{ownerid}")
async def delete_owner(ownerid: int, payload: dict = Body(default_factory=dict)):
    _actor(payload)  # pelaku wajib ada (dari BFF) walau tabel tidak menyimpan pengubah saat hapus
    if not await ping():
        return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database tidak tersedia"))
    await service.delete_owner(ownerid)
    return ok({"deleted": ownerid})
