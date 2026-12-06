"""FastAPI router for GA Fixed Assets, Asset Types & Depreciation."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from app.modules.distribution.scope_guard import FIXED_ASSET, in_scope, not_found
from app.shared.actor import require_actor
from app.shared.db import ping
from app.shared.errors import safe_error
from app.shared.response import err, ok
from app.shared.scope import ScopeBranch

from . import authorization as asset_auth
from . import service
from .schema import (
    AssetTypeBody,
    DepreciationSubmitBody,
    FixedAssetCreate,
    FixedAssetUpdate,
)

router = APIRouter(prefix='/generalaffair', tags=['generalaffair-assets'])


def _db_unavailable() -> JSONResponse:
    return JSONResponse(status_code=503, content=err('DB_UNAVAILABLE', 'Database not ready'))


# ── Asset Types (Global Parameter) ────────────────────────────────────────────

@router.get('/asset-types/groups')
async def list_asset_type_groups():
    if not await ping():
        return _db_unavailable()
    rows = await service.list_asset_type_groups()
    return ok({'rows': rows})


@router.get('/asset-types/lookup/coa')
async def lookup_coa_endpoint(
    search: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=50),
):
    if not await ping():
        return _db_unavailable()
    rows = await service.lookup_coa(search=search, limit=limit)
    return ok({'rows': rows})


@router.get('/asset-types')
async def list_asset_types_endpoint(
    search: str | None = Query(default=None, max_length=100),
    parent_type_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    if not await ping():
        return _db_unavailable()
    result = await service.list_asset_types(
        search=search, parent_type_id=parent_type_id, page=page, page_size=page_size
    )
    return ok(result)


@router.get('/asset-types/{type_id}')
async def get_asset_type_endpoint(type_id: int):
    if not await ping():
        return _db_unavailable()
    detail = await service.get_asset_type(type_id)
    if not detail:
        return not_found('Jenis aset tidak ditemukan')
    return ok(detail)


@router.post('/asset-types', status_code=201)
async def create_asset_type_endpoint(body: AssetTypeBody):
    if not await ping():
        return _db_unavailable()
    try:
        result = await service.create_asset_type(body)
        return ok(result)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err('VALIDATION_ERROR', safe_error(e)))


@router.put('/asset-types/{type_id}')
async def update_asset_type_endpoint(type_id: int, body: AssetTypeBody):
    if not await ping():
        return _db_unavailable()
    try:
        result = await service.update_asset_type(type_id, body)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err('VALIDATION_ERROR', safe_error(e)))
    if not result:
        return not_found('Jenis aset tidak ditemukan')
    return ok(result)


# ── Fixed Assets Lookups & Depreciation (BEFORE /{asset_id}) ──────────────────

@router.get('/assets/lookup/types')
async def lookup_asset_types_endpoint():
    if not await ping():
        return _db_unavailable()
    rows = await service.lookup_asset_types()
    return ok({'rows': rows})


@router.get('/assets/lookup/branches')
async def lookup_branches_endpoint():
    if not await ping():
        return _db_unavailable()
    rows = await service.lookup_branches()
    return ok({'data': rows})


@router.get('/assets/accounting-years')
async def list_accounting_years_endpoint():
    if not await ping():
        return _db_unavailable()
    rows = await service.list_accounting_years()
    return ok({'rows': rows})


@router.get('/assets/depreciation/preview')
async def depreciation_preview_endpoint(
    year: int = Query(..., ge=2000, le=2100),
    branch_code: str = Query(..., min_length=1, max_length=10),
):
    if not await ping():
        return _db_unavailable()
    try:
        calc = await service.calculate_depreciation_schedule(
            branch_code.strip().upper(), year, strict=False
        )
        return ok({
            'year': calc['year'],
            'branch_code': calc['branch_code'],
            'summary': calc['summary'],
            'rows': calc['rows'],
            'issues': calc['issues'],
            'can_process': calc['can_process'],
            'accounting_day': calc['accounting_day'],
        })
    except ValueError as e:
        return JSONResponse(status_code=422, content=err('VALIDATION_ERROR', safe_error(e)))


@router.post('/assets/depreciation', status_code=202)
async def submit_depreciation_endpoint(body: DepreciationSubmitBody):
    if not await ping():
        return _db_unavailable()
    actor = require_actor(body.user_id, 'user_id')
    branch = (body.branch_code or '').strip().upper()
    if not branch:
        return JSONResponse(status_code=422, content=err('VALIDATION_ERROR', 'branch_code wajib diisi'))

    from app.modules.finance.monitoring.authorization import service as otorisasi_svc

    try:
        res = await otorisasi_svc.save_and_submit(
            entity_type=asset_auth.ENTITY_DEPRECIATION,
            module='generalaffair',
            payload={'year': body.year, 'branch_code': branch},
            user_id=actor,
            branch_code=branch,
        )
        return JSONResponse(status_code=202, content=ok(res))
    except HTTPException as e:
        return JSONResponse(status_code=e.status_code, content=err('HTTP_ERROR', e.detail))
    except ValueError as e:
        return JSONResponse(status_code=422, content=err('VALIDATION_ERROR', safe_error(e)))


@router.get('/assets/depreciation/logs')
async def list_depreciation_logs_endpoint(
    branch_code: str | None = Query(default=None, max_length=10),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    if not await ping():
        return _db_unavailable()
    result = await service.list_depreciation_logs(
        branch_code=branch_code.strip().upper() if branch_code else None,
        page=page,
        page_size=page_size,
    )
    return ok(result)


@router.get('/assets/pending')
async def list_pending_assets_endpoint(scope_branch: ScopeBranch = None):
    if not await ping():
        return _db_unavailable()
    rows = await asset_auth.list_pending(scope_branch=scope_branch)
    return ok({'rows': rows})


# ── Fixed Assets CRUD ─────────────────────────────────────────────────────────

@router.get('/assets')
async def list_assets_endpoint(
    search: str | None = Query(default=None, max_length=100),
    asset_type_id: int | None = Query(default=None, ge=1),
    category: str | None = Query(default=None, max_length=1),
    status: str | None = Query(default=None, max_length=1),
    branch_code: str | None = Query(default=None, max_length=10),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    if not await ping():
        return _db_unavailable()
    result = await service.list_assets(
        search=search,
        asset_type_id=asset_type_id,
        category=category.strip().upper() if category else None,
        status=status.strip() if status else None,
        branch_code=branch_code.strip().upper() if branch_code else None,
        page=page,
        page_size=page_size,
    )
    return ok(result)


@router.post('/assets', status_code=201)
async def create_asset_endpoint(body: FixedAssetCreate):
    if not await ping():
        return _db_unavailable()
    actor = require_actor(body.user_id, 'user_id')
    branch = (body.branch_code or '').strip().upper()
    if not branch:
        return JSONResponse(status_code=422, content=err('VALIDATION_ERROR', 'branch_code wajib diisi'))
    try:
        result = await service.create_asset(body, actor=actor, branch_code=branch)
        return ok(result)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err('VALIDATION_ERROR', safe_error(e)))


@router.get('/assets/{asset_id}')
async def get_asset_endpoint(asset_id: int, scope_branch: ScopeBranch = None):
    if not await ping():
        return _db_unavailable()
    if not await in_scope(FIXED_ASSET, asset_id, scope_branch):
        return not_found('Aset tetap tidak ditemukan')
    detail = await service.get_asset_detail(asset_id, scope_branch=scope_branch)
    if not detail:
        return not_found('Aset tetap tidak ditemukan')
    return ok(detail)


@router.put('/assets/{asset_id}')
async def update_asset_endpoint(
    asset_id: int,
    body: FixedAssetUpdate,
    scope_branch: ScopeBranch = None,
):
    if not await ping():
        return _db_unavailable()
    actor = require_actor(body.user_id, 'user_id')
    if not await in_scope(FIXED_ASSET, asset_id, scope_branch):
        return not_found('Aset tetap tidak ditemukan')

    existing = await service.get_asset_detail(asset_id, scope_branch=scope_branch)
    if not existing:
        return not_found('Aset tetap tidak ditemukan')

    if service.requires_authorization_for_update(existing, body):
        from app.modules.finance.monitoring.authorization import service as otorisasi_svc

        asset_branch = str(existing['branch_code']).strip().upper()
        payload = body.model_dump(mode='json', exclude={'user_id', 'branch_code'})
        payload['action'] = 'retire' if body.status == '2' else 'update'
        payload['asset_id'] = asset_id
        payload['branch_code'] = asset_branch
        try:
            res = await otorisasi_svc.save_and_submit(
                entity_type=asset_auth.ENTITY_MUTATION,
                module='generalaffair',
                payload=payload,
                user_id=actor,
                branch_code=asset_branch,
            )
            return JSONResponse(status_code=202, content=ok({**res, 'requires_approval': True}))
        except HTTPException as e:
            return JSONResponse(status_code=e.status_code, content=err('HTTP_ERROR', e.detail))
        except ValueError as e:
            return JSONResponse(status_code=422, content=err('VALIDATION_ERROR', safe_error(e)))

    try:
        result = await service.update_asset_direct(asset_id, body, scope_branch=scope_branch)
    except ValueError as e:
        return JSONResponse(status_code=400, content=err('VALIDATION_ERROR', safe_error(e)))
    if not result:
        return not_found('Aset tetap tidak ditemukan')
    return ok({**result, 'requires_approval': False})
