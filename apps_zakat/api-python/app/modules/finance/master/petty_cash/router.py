from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.finance.master.petty_cash.service import (
    get_petty_cash_detail,
    get_lookup_branches,
    get_lookup_currencies,
    get_lookup_gl_accounts,
    get_lookup_holders,
    list_petty_cash,
)
from app.shared.db import ping
from app.shared.response import err, ok
from app.shared.scope import ScopeBranch

# [COA-KAS] Read-only: tulis Kas Kecil (create/edit/delete) hanya lewat otorisasi `petty_cash`.
router = APIRouter(prefix="/finance/master/petty-cash", tags=["petty-cash"])


@router.get("/accounts")
async def accounts(
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
    scope_branch: ScopeBranch = None,
):
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    data = await list_petty_cash(search=search, page=page, page_size=page_size, scope_branch=scope_branch)
    return ok(data.model_dump())


@router.get("/accounts/{account_no}")
async def get_account(account_no: str, scope_branch: ScopeBranch = None):
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    detail = await get_petty_cash_detail(account_no, scope_branch=scope_branch)
    if detail is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", "Rekening kas kecil tidak ditemukan"))
    return ok(detail.model_dump())


@router.get("/lookup/branches")
async def lookup_branches():
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    data = await get_lookup_branches()
    return ok({"data": [item.model_dump() for item in data]})


@router.get("/lookup/currencies")
async def lookup_currencies():
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    data = await get_lookup_currencies()
    return ok({"data": [item.model_dump() for item in data]})


@router.get("/lookup/gl_accounts")
async def lookup_gl_accounts(
    search: str | None = Query(default=None, max_length=100),
):
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    data = await get_lookup_gl_accounts(search=search)
    return ok({"data": [item.model_dump() for item in data]})


@router.get("/lookup/users")
async def lookup_users(
    search: str | None = Query(default=None, max_length=100),
):
    if not await ping():
        return JSONResponse(
            status_code=503,
            content=err("DB_UNAVAILABLE", "Database connection not ready"),
        )
    data = await get_lookup_holders(search=search)
    return ok({"data": [item.model_dump() for item in data]})
