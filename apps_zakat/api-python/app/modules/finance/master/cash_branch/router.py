from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.finance.master.cash_branch.service import (
    get_cash_branch_detail,
    get_lookup_branches,
    get_lookup_currencies,
    get_lookup_gl_accounts,
    list_cash_branch,
)
from app.shared.db import ping
from app.shared.response import err, ok
from app.shared.scope import ScopeBranch

# [COA-KAS] Read-only: tulis Kas Besar (create/edit/delete) hanya lewat otorisasi `cash_branch`.
router = APIRouter(prefix="/finance/master/cash-branch", tags=["cash-branch"])


async def _db_unavailable():
    return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database connection not ready"))


@router.get("/accounts")
async def accounts(
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
    scope_branch: ScopeBranch = None,
):
    if not await ping():
        return await _db_unavailable()
    data = await list_cash_branch(search=search, page=page, page_size=page_size, scope_branch=scope_branch)
    return ok(data.model_dump())


@router.get("/accounts/{account_no}")
async def get_account(account_no: str, scope_branch: ScopeBranch = None):
    if not await ping():
        return await _db_unavailable()
    detail = await get_cash_branch_detail(account_no, scope_branch=scope_branch)
    if detail is None:
        return JSONResponse(status_code=404, content=err("NOT_FOUND", "Rekening kas besar tidak ditemukan"))
    return ok(detail.model_dump())


@router.get("/lookup/branches")
async def lookup_branches():
    if not await ping():
        return await _db_unavailable()
    return ok({"data": [i.model_dump() for i in await get_lookup_branches()]})


@router.get("/lookup/currencies")
async def lookup_currencies():
    if not await ping():
        return await _db_unavailable()
    return ok({"data": [i.model_dump() for i in await get_lookup_currencies()]})


@router.get("/lookup/gl_accounts")
async def lookup_gl_accounts(search: str | None = Query(default=None, max_length=100)):
    if not await ping():
        return await _db_unavailable()
    return ok({"data": [i.model_dump() for i in await get_lookup_gl_accounts(search=search)]})
