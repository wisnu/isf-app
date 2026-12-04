from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.fundraising.account_manager import service
from app.modules.fundraising.account_manager.authorization import list_pending
from app.modules.fundraising.account_manager.schema import StatusBody
from app.modules.distribution.scope_guard import not_found
from app.shared.db import ping
from app.shared.response import err, ok
from app.shared.scope import ScopeBranch

router = APIRouter(prefix='/fundraising/account-managers', tags=['fundraising-account-managers'])

# Tidak ada POST/PUT langsung: tambah/ubah lewat otorisasi save-and-submit
# (entity zisam_internal / zisam_external; dispatcher di authorization.py).

_NOT_FOUND = 'ZIS Account Manager tidak ditemukan'


def _db_down() -> JSONResponse:
    return JSONResponse(status_code=503, content=err('DB_UNAVAILABLE', 'Database not ready'))


# ── Lookup (didaftarkan SEBELUM /{kind}/...) ──────────────────────────────────

@router.get('/lookup/employees')
async def lookup_employees(
    search: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=50),
    exclude_marketer_id: int | None = Query(default=None),
):
    if not await ping():
        return _db_down()
    return ok({'data': await service.lookup_employees(search, limit, exclude_marketer_id)})


@router.get('/lookup/supervisors')
async def lookup_supervisors(exclude_id: int | None = Query(default=None)):
    if not await ping():
        return _db_down()
    return ok({'data': await service.lookup_supervisors(exclude_id)})


# ── Per kind ──────────────────────────────────────────────────────────────────

@router.get('/{kind}/pending')
async def get_pending(kind: str, scope_branch: ScopeBranch = None):
    if kind not in service.KIND_TYPE:
        return not_found(_NOT_FOUND)
    if not await ping():
        return _db_down()
    return ok({'data': await list_pending(service.ENTITY_BY_KIND[kind], scope_branch)})


@router.get('/{kind}')
async def list_account_managers(
    kind: str,
    search: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    scope_branch: ScopeBranch = None,
):
    if kind not in service.KIND_TYPE:
        return not_found(_NOT_FOUND)
    if not await ping():
        return _db_down()
    result = await service.list_account_managers(
        kind, search=search, status=status, page=page, page_size=page_size, scope_branch=scope_branch,
    )
    return ok(result)


@router.get('/{kind}/{account_manager_id}')
async def get_account_manager(kind: str, account_manager_id: int, scope_branch: ScopeBranch = None):
    if kind not in service.KIND_TYPE:
        return not_found(_NOT_FOUND)
    if not await ping():
        return _db_down()
    item = await service.get_account_manager(kind, account_manager_id, scope_branch)
    if not item:
        return not_found(_NOT_FOUND)
    return ok({'data': item})


@router.patch('/{kind}/{account_manager_id}/status')
async def patch_status(
    kind: str,
    account_manager_id: int,
    body: StatusBody,
    user_id: str | None = Query(default=None),
    scope_branch: ScopeBranch = None,
):
    if kind not in service.KIND_TYPE:
        return not_found(_NOT_FOUND)
    if not await ping():
        return _db_down()
    result = await service.set_status(
        kind, account_manager_id, body.status, user_id, scope_branch=scope_branch,
    )
    if result is None:
        return not_found(_NOT_FOUND)
    return ok(result)
