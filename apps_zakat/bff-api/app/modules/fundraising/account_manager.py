"""BFF Data ZIS Account Manager (Internal/Independen) — grup FUND-ZISAM.

Tambah/ubah → otorisasi save-and-submit (entity `zisam_internal|zisam_external`); aktif/nonaktif
langsung + audit (metadata saja). Identitas maker & cabang dari session/DB — bukan body.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import AppHTTPError, current_user_id_or_401, has_menu, require_menu
from app.services.proxy import get_api_python, post_api_python
from app.services.session_ctx import branch_scope, resolve_branch, session_json, session_user_id
from app.shared.response import err

router = APIRouter(prefix='/api/fundraising/account-managers', tags=['fundraising-account-manager'])

_BASE = '/api/fundraising/account-managers'
_MENUS = {
    'internal': 'fundraising.account-manager.internal',
    'external': 'fundraising.account-manager.external',
}
_SAVE_AND_SUBMIT = '/api/finance/monitoring/authorization/save-and-submit/'
_MODULE = 'penghimpunan'  # nilai FROZEN (otorisasi.entity_config.module)
# Kunci yang tidak boleh datang dari client (metadata otorisasi / identitas / cabang).
_RESERVED_KEYS = frozenset({
    'action', 'account_manager_id', 'before', 'entity_type', 'module', 'branch_code',
    'user_id', 'inputer_id', 'input_user', 'submitted_by', 'created_by', 'updated_by',
})


def _menu_for(kind: str) -> str:
    menu = _MENUS.get(kind)
    if menu is None:
        raise AppHTTPError(404, err('NOT_FOUND', 'Jenis account manager tidak dikenal'))
    return menu


def _gate(action: str):
    """Dependency: validasi `kind` (404 bila tak dikenal) lalu require_menu(menu_kind, action)."""
    async def _check(request: Request, kind: str):
        return await require_menu(_menu_for(kind), action)(request)
    return _check


def _denied(menu: str, action: str) -> AppHTTPError:
    return AppHTTPError(403, err('MENU_DENIED', f"Menu '{menu}' (aksi '{action}') tidak diizinkan"))


async def _require_login(request: Request) -> None:
    _, error = await current_user_id_or_401(request)
    if error is not None:
        raise AppHTTPError(status_code=error.status_code, content=json.loads(error.body))


async def _lookup_employees_gate(request: Request) -> str:
    """Menu internal: izinkan `tambah` ATAU `edit`."""
    await _require_login(request)
    menu = _MENUS['internal']
    for action in ('tambah', 'edit'):
        if await has_menu(request, menu, action):
            return request.session.get('user_id', '')
    raise _denied(menu, 'tambah/edit')


async def _lookup_supervisors_gate(request: Request) -> str:
    """Izinkan view pada salah satu menu internal/external."""
    await _require_login(request)
    for menu in _MENUS.values():
        if await has_menu(request, menu, 'view'):
            return request.session.get('user_id', '')
    raise _denied(_MENUS['internal'], 'view')


def _form_fields(body: dict) -> dict:
    return {k: v for k, v in body.items() if k not in _RESERVED_KEYS}


async def _submit(
    request: Request, kind: str, action: str, body: dict, branch_code: str,
    account_manager_id: int | None = None,
) -> JSONResponse:
    payload = _form_fields(body)
    payload['action'] = action
    payload['branch_code'] = branch_code
    if account_manager_id is not None:
        payload['account_manager_id'] = account_manager_id
    downstream = await post_api_python(
        _SAVE_AND_SUBMIT,
        json_body={'entity_type': f'zisam_{kind}', 'module': _MODULE, 'payload': payload},
        params={'user_id': session_user_id(request), 'branch_code': branch_code},
    )
    status = 202 if downstream.status_code == 200 else downstream.status_code
    return JSONResponse(status_code=status, content=downstream.json())


async def _object_branch(request: Request, kind: str, am_id: int) -> tuple[str | None, JSONResponse | None]:
    """Cabang objek dari DB (bukan body); scope session → lintas cabang = 404."""
    detail = await get_api_python(f'{_BASE}/{kind}/{am_id}', params=branch_scope(request))
    if detail.status_code != 200:
        return None, JSONResponse(status_code=detail.status_code, content=detail.json())
    data = ((detail.json() or {}).get('data') or {}).get('data') or {}
    return resolve_branch(request, data.get('branch_code') or None), None


async def _audit_status(request: Request, kind: str, am_id: int, status: str) -> None:
    """Audit aktif/nonaktif — metadata saja (tanpa nama/HP/alamat)."""
    audit = getattr(request.app.state, 'audit', None)
    if audit is None:
        return
    try:
        await audit.log(
            'account_manager_status_changed',
            user_id=session_user_id(request),
            payload={'kind': kind, 'account_manager_id': am_id, 'status': status},
        )
    except Exception:  # noqa: BLE001 — audit gagal tidak boleh menggagalkan aksi
        pass


def _passthrough(downstream) -> JSONResponse:
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── Lookups (didaftarkan SEBELUM /{kind}/...) ────────────────────────────────

@router.get('/lookup/employees')
async def lookup_employees(
    request: Request,
    _: str = Depends(_lookup_employees_gate),
    search: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    exclude_marketer_id: int | None = Query(default=None),
):
    params: dict = {**branch_scope(request), 'limit': limit}
    if search:
        params['search'] = search
    if exclude_marketer_id is not None:
        params['exclude_marketer_id'] = exclude_marketer_id
    return _passthrough(await get_api_python(f'{_BASE}/lookup/employees', params=params))


@router.get('/lookup/supervisors')
async def lookup_supervisors(
    request: Request,
    _: str = Depends(_lookup_supervisors_gate),
    exclude_id: int | None = Query(default=None),
):
    params: dict = {**branch_scope(request)}
    if exclude_id is not None:
        params['exclude_id'] = exclude_id
    return _passthrough(await get_api_python(f'{_BASE}/lookup/supervisors', params=params))


# ── List / detail ────────────────────────────────────────────────────────────

@router.get('/{kind}/pending')
async def list_pending(request: Request, kind: str, _: str = Depends(_gate('view'))):
    """Submission PENDING/PROCESSING (badge "Menunggu otorisasi")."""
    return _passthrough(await get_api_python(f'{_BASE}/{kind}/pending', params=branch_scope(request)))


@router.get('/{kind}')
async def list_account_managers(
    request: Request,
    kind: str,
    _: str = Depends(_gate('view')),
    search: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    params: dict = {**branch_scope(request), 'page': page, 'page_size': page_size}
    if search:
        params['search'] = search
    if status:
        params['status'] = status
    return _passthrough(await get_api_python(f'{_BASE}/{kind}', params=params))


@router.get('/{kind}/{am_id}')
async def get_account_manager(
    request: Request, kind: str, am_id: int, _: str = Depends(_gate('detail')),
):
    return _passthrough(await get_api_python(f'{_BASE}/{kind}/{am_id}', params=branch_scope(request)))


# ── Tambah / ubah / status ───────────────────────────────────────────────────

@router.post('/{kind}', status_code=202)
async def create_account_manager(request: Request, kind: str, _: str = Depends(_gate('tambah'))):
    """Ajukan account manager baru (PENDING) — id baru ada setelah AUTHORIZED."""
    body = await session_json(request, force_branch=True)
    return await _submit(request, kind, 'create', body, body['branch_code'])


@router.put('/{kind}/{am_id}')
async def update_account_manager(
    request: Request, kind: str, am_id: int, _: str = Depends(_gate('edit')),
):
    """Ajukan perubahan (PENDING). Cabang submission = cabang objek di DB."""
    body = await session_json(request, branch_field=None)
    branch, error = await _object_branch(request, kind, am_id)
    if error is not None:
        return error
    return await _submit(request, kind, 'edit', body, branch or '', am_id)


@router.patch('/{kind}/{am_id}/status')
async def toggle_status(
    request: Request, kind: str, am_id: int, _: str = Depends(_gate('edit')),
):
    """Aktif/nonaktif langsung (parity legacy) + audit metadata."""
    body = await session_json(request)
    downstream = await post_api_python(
        f'{_BASE}/{kind}/{am_id}/status',
        json_body=body,
        method='PATCH',
        params={**branch_scope(request), 'user_id': session_user_id(request)},
    )
    if downstream.status_code == 200:
        await _audit_status(request, kind, am_id, str(body.get('status')))
    return _passthrough(downstream)
