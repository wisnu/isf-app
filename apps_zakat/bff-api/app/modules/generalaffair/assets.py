"""BFF routes for GA Fixed Assets, Asset Types, Depreciation & Asset Report."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import AppHTTPError, require_any_menu, require_menu
from app.services.proxy import (
    get_api_python,
    get_report_api,
    post_api_python,
    stream_report_export,
)
from app.services.session_ctx import (
    branch_scope,
    resolve_branch,
    session_json,
    session_user_id,
)
from app.shared.response import err

router = APIRouter(prefix='/api/generalaffair', tags=['generalaffair-assets'])

_ASSET_TYPE_MENU = 'generalaffair.parameter.asset-type'
_ASSET_LIST_MENU = 'generalaffair.asset.list'
_ASSET_DEPR_MENU = 'generalaffair.asset.depreciation'
_ASSET_REPORT_MENU = 'generalaffair.report.asset-list'
_ASSET_APPROVAL_MENU = 'generalaffair.approval.asset'

_BASE = '/api/generalaffair'
_REPORT_BASE = '/api/generalaffair/report/assets'

# Keys that must NEVER be accepted from client body (authorization/identity/server-recalc)
_RESERVED_KEYS = frozenset({
    'action',
    'asset_id',
    'before',
    'entity_type',
    'module',
    'user_id',
    'inputer_id',
    'input_user',
    'submitted_by',
    'created_by',
    'updated_by',
    'rows',
    'total_amount',
    'summary',
    'items',
    'preview_rows',
})


def _resolve_optional_branch(request: Request, branch: str | None) -> str | None:
    """Resolve branch for list/log/report/export endpoints.

    - all-access: requested branch (trimmed uppercase), or None if '' / 'ALL'.
    - single-access: locked to primary_branch; other branch -> 403 BRANCH_DENIED.
    """
    bp = (branch or '').strip().upper()
    is_all_req = bp == '' or bp == 'ALL'
    if request.session.get('branch_access', 'single') == 'all':
        return None if is_all_req else bp
    return resolve_branch(request, None if is_all_req else bp)


async def _audit(request: Request, event: str, payload: dict) -> None:
    """Write metadata-only audit log entry without blocking the primary flow."""
    audit = getattr(request.app.state, 'audit', None)
    if audit is None:
        return
    try:
        await audit.log(event, user_id=session_user_id(request), payload=payload)
    except Exception:  # noqa: BLE001
        pass


def _strip_reserved(body: dict) -> dict:
    return {k: v for k, v in body.items() if k not in _RESERVED_KEYS}


# ── Asset Types (Global Parameter) ────────────────────────────────────────────

@router.get('/asset-types/groups')
async def list_asset_type_groups(
    request: Request,
    _: str = Depends(require_menu(_ASSET_TYPE_MENU, action='view')),
):
    downstream = await get_api_python(f'{_BASE}/asset-types/groups')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/asset-types/lookup/coa')
async def lookup_coa(
    request: Request,
    _: str = Depends(require_menu(_ASSET_TYPE_MENU, action='view')),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=50),
):
    params: dict = {'limit': limit}
    if search:
        params['search'] = search
    downstream = await get_api_python(f'{_BASE}/asset-types/lookup/coa', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/asset-types')
async def list_asset_types(
    request: Request,
    _: str = Depends(require_menu(_ASSET_TYPE_MENU, action='view')),
    search: str | None = Query(default=None),
    parent_type_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    params: dict = {'page': page, 'page_size': page_size}
    if search:
        params['search'] = search
    if parent_type_id is not None:
        params['parent_type_id'] = parent_type_id
    downstream = await get_api_python(f'{_BASE}/asset-types', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/asset-types/{type_id}')
async def get_asset_type(
    type_id: int,
    request: Request,
    _: str = Depends(require_menu(_ASSET_TYPE_MENU, action='detail')),
):
    downstream = await get_api_python(f'{_BASE}/asset-types/{type_id}')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.post('/asset-types', status_code=201)
async def create_asset_type(
    request: Request,
    _: str = Depends(require_menu(_ASSET_TYPE_MENU, action='tambah')),
):
    body = await session_json(request, branch_field=None)
    downstream = await post_api_python(f'{_BASE}/asset-types', json_body=_strip_reserved(body))
    if downstream.status_code in (200, 201):
        data = (downstream.json() or {}).get('data') or {}
        await _audit(request, 'ga_asset_type_created', {'asset_type_id': data.get('asset_type_id')})
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.put('/asset-types/{type_id}')
async def update_asset_type(
    type_id: int,
    request: Request,
    _: str = Depends(require_menu(_ASSET_TYPE_MENU, action='edit')),
):
    body = await session_json(request, branch_field=None)
    downstream = await post_api_python(
        f'{_BASE}/asset-types/{type_id}',
        json_body=_strip_reserved(body),
        method='PUT',
    )
    if downstream.status_code == 200:
        await _audit(request, 'ga_asset_type_updated', {'asset_type_id': type_id})
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── Fixed Assets Lookups & Depreciation ───────────────────────────────────────

@router.get('/assets/lookup/types')
async def lookup_asset_types(
    request: Request,
    _: str = Depends(require_any_menu(_ASSET_LIST_MENU, _ASSET_REPORT_MENU, action='view')),
):
    downstream = await get_api_python(f'{_BASE}/assets/lookup/types')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/assets/lookup/branches')
async def lookup_branches(
    request: Request,
    _: str = Depends(require_any_menu(_ASSET_LIST_MENU, _ASSET_DEPR_MENU, _ASSET_REPORT_MENU, action='view')),
):
    downstream = await get_api_python(f'{_BASE}/assets/lookup/branches')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/assets/accounting-years')
async def list_accounting_years(
    request: Request,
    _: str = Depends(require_menu(_ASSET_DEPR_MENU, action='view')),
):
    downstream = await get_api_python(f'{_BASE}/assets/accounting-years')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/assets/depreciation/preview')
async def depreciation_preview(
    request: Request,
    _: str = Depends(require_menu(_ASSET_DEPR_MENU, action='view')),
    year: int = Query(..., ge=2000, le=2100),
    branch_code: str | None = Query(default=None),
):
    resolved = resolve_branch(request, branch_code)
    downstream = await get_api_python(
        f'{_BASE}/assets/depreciation/preview',
        params={'year': year, 'branch_code': resolved},
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.post('/assets/depreciation', status_code=202)
async def submit_depreciation(
    request: Request,
    _: str = Depends(require_menu(_ASSET_DEPR_MENU, action='tambah')),
):
    try:
        raw = await request.json()
    except ValueError:
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'Body JSON tidak valid'))
    if not isinstance(raw, dict):
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'Body harus berupa objek JSON'))

    # B12: forward ONLY year + session-resolved branch + session user_id
    year = raw.get('year')
    if isinstance(year, bool) or year is None:
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'year wajib diisi'))
    try:
        year_int = int(year)
    except (TypeError, ValueError):
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'year harus berupa angka')) from None

    branch = resolve_branch(request, raw.get('branch_code'))
    user_id = session_user_id(request)
    downstream = await post_api_python(
        f'{_BASE}/assets/depreciation',
        json_body={'year': year_int, 'branch_code': branch, 'user_id': user_id},
    )
    if downstream.status_code in (200, 202):
        data = (downstream.json() or {}).get('data') or {}
        await _audit(
            request,
            'ga_asset_depreciation_submitted',
            {
                'year': year_int,
                'branch_code': branch,
                'submission_id': data.get('submission_id'),
                'status': data.get('status'),
            },
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/assets/depreciation/logs')
async def list_depreciation_logs(
    request: Request,
    _: str = Depends(require_menu(_ASSET_DEPR_MENU, action='view')),
    branch_code: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    resolved = _resolve_optional_branch(request, branch_code)
    params: dict = {'page': page, 'page_size': page_size}
    if resolved:
        params['branch_code'] = resolved
    downstream = await get_api_python(f'{_BASE}/assets/depreciation/logs', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/assets/pending')
async def list_pending_assets(
    request: Request,
    _: str = Depends(require_menu(_ASSET_LIST_MENU, action='view')),
):
    downstream = await get_api_python(f'{_BASE}/assets/pending', params=branch_scope(request))
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── Fixed Assets CRUD ─────────────────────────────────────────────────────────

@router.get('/assets')
async def list_assets(
    request: Request,
    _: str = Depends(require_menu(_ASSET_LIST_MENU, action='view')),
    search: str | None = Query(default=None),
    asset_type_id: int | None = Query(default=None, ge=1),
    category: str | None = Query(default=None),
    status: str | None = Query(default=None),
    branch: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    resolved = _resolve_optional_branch(request, branch)
    params: dict = {'page': page, 'page_size': page_size}
    if resolved:
        params['branch_code'] = resolved
    if search:
        params['search'] = search
    if asset_type_id is not None:
        params['asset_type_id'] = asset_type_id
    if category:
        params['category'] = category
    if status:
        params['status'] = status
    downstream = await get_api_python(f'{_BASE}/assets', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.post('/assets', status_code=201)
async def create_asset(
    request: Request,
    _: str = Depends(require_menu(_ASSET_LIST_MENU, action='tambah')),
):
    body = await session_json(request, identity=('user_id',), force_branch=True)
    clean = _strip_reserved(body)
    clean['user_id'] = session_user_id(request)
    clean['branch_code'] = body['branch_code']
    downstream = await post_api_python(f'{_BASE}/assets', json_body=clean)
    if downstream.status_code in (200, 201):
        data = (downstream.json() or {}).get('data') or {}
        await _audit(
            request,
            'ga_asset_created',
            {'asset_id': data.get('asset_id'), 'branch_code': clean['branch_code']},
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/assets/{asset_id}')
async def get_asset(
    asset_id: int,
    request: Request,
    _: str = Depends(require_any_menu(_ASSET_LIST_MENU, _ASSET_APPROVAL_MENU, action='detail')),
):
    downstream = await get_api_python(f'{_BASE}/assets/{asset_id}', params=branch_scope(request))
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.put('/assets/{asset_id}')
async def update_asset(
    asset_id: int,
    request: Request,
    _: str = Depends(require_menu(_ASSET_LIST_MENU, action='edit')),
):
    body = await session_json(request, identity=('user_id',), branch_field=None)
    clean = _strip_reserved(body)
    clean['user_id'] = session_user_id(request)
    downstream = await post_api_python(
        f'{_BASE}/assets/{asset_id}',
        json_body=clean,
        method='PUT',
        params=branch_scope(request),
    )
    if downstream.status_code in (200, 202):
        data = (downstream.json() or {}).get('data') or {}
        await _audit(
            request,
            'ga_asset_updated',
            {
                'asset_id': asset_id,
                'requires_approval': bool(data.get('requires_approval')),
                'submission_id': data.get('submission_id'),
                'status': data.get('status'),
            },
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── Laporan Daftar Aset (report-api) ──────────────────────────────────────────

@router.get('/report/assets')
async def report_assets(
    request: Request,
    _: str = Depends(require_menu(_ASSET_REPORT_MENU, action='view')),
    asset_type_id: int | None = Query(default=None, ge=1),
    category: str = Query(default='A'),
    register_date_from: str | None = Query(default=None),
    register_date_to: str | None = Query(default=None),
    status: str | None = Query(default=None),
    branch: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    resolved = _resolve_optional_branch(request, branch)
    params: dict = {'category': category, 'page': page, 'page_size': page_size}
    if resolved:
        params['branch'] = resolved
    if asset_type_id is not None:
        params['asset_type_id'] = asset_type_id
    if register_date_from:
        params['register_date_from'] = register_date_from
    if register_date_to:
        params['register_date_to'] = register_date_to
    if status:
        params['status'] = status
    downstream = await get_report_api(_REPORT_BASE, params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/report/assets/export.xlsx')
async def export_report_assets(
    request: Request,
    _: str = Depends(require_menu(_ASSET_REPORT_MENU, action='view')),
    asset_type_id: int | None = Query(default=None, ge=1),
    category: str = Query(default='A'),
    register_date_from: str | None = Query(default=None),
    register_date_to: str | None = Query(default=None),
    status: str | None = Query(default=None),
    branch: str | None = Query(default=None),
):
    resolved = _resolve_optional_branch(request, branch)
    params: dict = {'category': category}
    if resolved:
        params['branch'] = resolved
    if asset_type_id is not None:
        params['asset_type_id'] = asset_type_id
    if register_date_from:
        params['register_date_from'] = register_date_from
    if register_date_to:
        params['register_date_to'] = register_date_to
    if status:
        params['status'] = status
    return await stream_report_export(
        f'{_REPORT_BASE}/export.xlsx',
        params=params,
        default_disposition='attachment; filename="laporan-daftar-aset.xlsx"',
    )
