"""BFF routes GA Stationery (ATK) — master unit/item, 5 transaksi mutasi stok & 5 laporan.

Kontrak: docs/todos/2026-12-06-004-ga-atk-inventory/specs.md §3/§5/§6.

Prinsip keamanan:
- Setiap route punya `require_menu(menu_key, action=...)`; lookup = login saja.
- Identitas (`inputuser`/`edituser`) dan `branch_code` SELALU dari session (body client ditimpa).
- Body ditulis ulang lewat whitelist field → tidak ada field server-side (id, qty_before, dll.)
  yang bisa diinjeksi client.
- Cabang: list/items/lookup/laporan/export lewat `_branch_filter` (single → terkunci,
  cabang lain / `ALL` → 403 BRANCH_DENIED); by-id meneruskan `branch_scope`.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import AppHTTPError, current_user_id_or_401, require_any_menu, require_menu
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

router = APIRouter(prefix='/api/generalaffair', tags=['generalaffair-stationery'])

_BASE = '/api/generalaffair/stationery'
_REPORT_BASE = '/api/generalaffair/report'

_UNIT_MENU = 'generalaffair.parameter.stationery-unit'
_ITEM_MENU = 'generalaffair.parameter.stationery-item'

# tx_type (path) → menu key. Hanya kunci ini yang valid; selain itu → 404.
_TX_MENU: dict[str, str] = {
    'receipts': 'generalaffair.stationery.receipt',
    'returns': 'generalaffair.stationery.return',
    'usages': 'generalaffair.stationery.usage',
    'disposals': 'generalaffair.stationery.disposal',
    'stock-opnames': 'generalaffair.stationery.stock-opname',
}

# nama laporan → menu key
_REPORT_MENU: dict[str, str] = {
    'receipt': 'generalaffair.report.stationery-receipt',
    'return': 'generalaffair.report.stationery-return',
    'usage': 'generalaffair.report.stationery-usage',
    'disposal': 'generalaffair.report.stationery-disposal',
    'recap': 'generalaffair.report.stationery-recap',
}

_MAX_ITEMS = 500
_MAX_PAGE_SIZE = 200


# ── Helpers ───────────────────────────────────────────────────────────────────

def _relay(downstream) -> JSONResponse:
    try:
        content = downstream.json()
    except ValueError:
        return JSONResponse(
            status_code=502,
            content=err('UPSTREAM_ERROR', 'Respons layanan tidak valid'),
        )
    return JSONResponse(status_code=downstream.status_code, content=content)


async def _audit(request: Request, event: str, payload: dict) -> None:
    """Audit metadata-only (id, cabang, jumlah) — tanpa isi body/PII."""
    audit = getattr(request.app.state, 'audit', None)
    if audit is None:
        return
    try:
        await audit.log(event, user_id=session_user_id(request), payload=payload)
    except Exception:  # noqa: BLE001
        pass


def _branch_filter(request: Request, branch: str | None) -> str | None:
    """Cabang efektif untuk list/laporan/export.

    - all-access : '' / 'ALL' → None (semua cabang); selain itu cabang diminta.
    - single     : terkunci ke primary_branch; cabang lain atau 'ALL' → 403 BRANCH_DENIED.
    """
    bp = (branch or '').strip()
    is_all = bp == '' or bp.upper() == 'ALL'
    if request.session.get('branch_access', 'single') == 'all':
        return None if is_all else bp
    if bp.upper() == 'ALL':
        raise AppHTTPError(403, err('BRANCH_DENIED', "Akses 'semua cabang' tidak diizinkan"))
    return resolve_branch(request, bp or None)


def _concrete_branch(request: Request, branch: str | None) -> str:
    """Cabang konkret (untuk lookup stok): all-access tanpa pilihan → primary/'001'."""
    bp = (branch or '').strip()
    if bp.upper() == 'ALL':
        if request.session.get('branch_access', 'single') != 'all':
            raise AppHTTPError(403, err('BRANCH_DENIED', "Akses 'semua cabang' tidak diizinkan"))
        bp = ''
    return resolve_branch(request, bp or None)


def _validate_iso(value: str | None, name: str) -> None:
    if value is None:
        return
    try:
        date.fromisoformat(value)
    except ValueError:
        raise AppHTTPError(422, err('VALIDATION_ERROR', f'{name} harus berformat YYYY-MM-DD')) from None


def _validate_range(date_from: str | None, date_to: str | None) -> None:
    _validate_iso(date_from, 'date_from')
    _validate_iso(date_to, 'date_to')
    if date_from and date_to and date_from > date_to:
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'date_from tidak boleh melebihi date_to'))


def _pick(body: dict, keys: tuple[str, ...]) -> dict:
    return {k: body[k] for k in keys if k in body}


def _clean_items(raw: Any) -> list[dict]:
    if not isinstance(raw, list):
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'items harus berupa daftar'))
    if len(raw) > _MAX_ITEMS:
        raise AppHTTPError(422, err('VALIDATION_ERROR', f'items maksimal {_MAX_ITEMS} baris'))
    out: list[dict] = []
    for row in raw:
        if not isinstance(row, dict):
            raise AppHTTPError(422, err('VALIDATION_ERROR', 'Setiap item harus berupa objek'))
        out.append(_pick(row, ('inv_id', 'qty', 'description')))
    return out


def _tx_body(tx_type: str, body: dict) -> dict:
    keys = ['transaction_date', 'description']
    if tx_type == 'receipts':
        keys += ['po_number', 'receive_by']
    clean = _pick(body, tuple(keys))
    if 'items' in body:
        clean['items'] = _clean_items(body['items'])
    return clean


def _tx_gate(action: str):
    """Dependency: menu key diturunkan dari path `{tx_type}`; tipe tak dikenal → 404."""
    checks = {t: require_menu(key, action=action) for t, key in _TX_MENU.items()}

    async def _dep(request: Request, tx_type: str):
        _, error_response = await current_user_id_or_401(request)
        if error_response is not None:
            raise AppHTTPError(
                status_code=error_response.status_code,
                content=json.loads(error_response.body),
            )
        check = checks.get(tx_type)
        if check is None:
            raise AppHTTPError(404, err('NOT_FOUND', 'Jenis transaksi ATK tidak ditemukan'))
        return await check(request)

    return _dep


# ── Satuan Unit ATK ───────────────────────────────────────────────────────────

@router.get('/stationery/units')
async def list_units(
    request: Request,
    _: str = Depends(require_menu(_UNIT_MENU, action='view')),
    search: str | None = Query(default=None, max_length=100),
    status: str = Query(default='A', pattern='^(A|N|all)$'),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=_MAX_PAGE_SIZE),
):
    params: dict = {'status': status, 'page': page, 'page_size': page_size}
    if search:
        params['search'] = search
    return _relay(await get_api_python(f'{_BASE}/units', params=params))


@router.get('/stationery/branches/lookup')
async def lookup_branches(
    request: Request,
    _: str = Depends(
        require_any_menu(_UNIT_MENU, _ITEM_MENU, *_TX_MENU.values(), *_REPORT_MENU.values(), action='view')
    ),
):
    """Daftar cabang untuk filter (user all-access). Dipakai semua halaman ATK, termasuk role QAC."""
    return _relay(await get_api_python('/api/generalaffair/assets/lookup/branches'))


@router.get('/stationery/units/lookup')
async def lookup_units(request: Request):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    return _relay(await get_api_python(f'{_BASE}/units/lookup'))


@router.post('/stationery/units', status_code=201)
async def create_unit(
    request: Request,
    _: str = Depends(require_menu(_UNIT_MENU, action='tambah')),
):
    body = await session_json(request, identity=('inputuser',), branch_field=None)
    clean = _pick(body, ('inv_unit_code', 'inv_unit_name'))
    clean['inputuser'] = session_user_id(request)
    downstream = await post_api_python(f'{_BASE}/units', json_body=clean)
    if downstream.status_code in (200, 201):
        data = (downstream.json() or {}).get('data') or {}
        await _audit(request, 'ga_stationery_unit_created', {'unit_id': data.get('unit_id')})
    return _relay(downstream)


@router.put('/stationery/units/{unit_id}')
async def update_unit(
    unit_id: int,
    request: Request,
    _: str = Depends(require_menu(_UNIT_MENU, action='edit')),
):
    body = await session_json(request, identity=('edituser',), branch_field=None)
    clean = _pick(body, ('inv_unit_code', 'inv_unit_name'))
    clean['edituser'] = session_user_id(request)
    downstream = await post_api_python(
        f'{_BASE}/units/{unit_id}', json_body=clean, method='PUT'
    )
    if downstream.status_code == 200:
        await _audit(request, 'ga_stationery_unit_updated', {'unit_id': unit_id})
    return _relay(downstream)


@router.patch('/stationery/units/{unit_id}/status')
async def set_unit_status(
    unit_id: int,
    request: Request,
    _: str = Depends(require_menu(_UNIT_MENU, action='edit')),
):
    body = await session_json(request, identity=('edituser',), branch_field=None)
    new_status = body.get('status')
    if new_status not in ('A', 'N'):
        raise AppHTTPError(422, err('VALIDATION_ERROR', "status harus 'A' atau 'N'"))
    downstream = await post_api_python(
        f'{_BASE}/units/{unit_id}/status',
        json_body={'status': new_status, 'edituser': session_user_id(request)},
        method='PATCH',
    )
    if downstream.status_code == 200:
        await _audit(
            request, 'ga_stationery_unit_status', {'unit_id': unit_id, 'status': new_status}
        )
    return _relay(downstream)


# ── Master ATK & stok cabang ──────────────────────────────────────────────────

@router.get('/stationery/items')
async def list_items(
    request: Request,
    _: str = Depends(require_menu(_ITEM_MENU, action='view')),
    search: str | None = Query(default=None, max_length=100),
    branch: str | None = Query(default=None, max_length=20),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=_MAX_PAGE_SIZE),
):
    resolved = _branch_filter(request, branch)
    params: dict = {'page': page, 'page_size': page_size}
    if resolved:
        params['branch'] = resolved
    if search:
        params['search'] = search
    return _relay(await get_api_python(f'{_BASE}/items', params=params))


@router.get('/stationery/items/lookup')
async def lookup_items(
    request: Request,
    search: str | None = Query(default=None, max_length=100),
    branch: str | None = Query(default=None, max_length=20),
):
    _, error_response = await current_user_id_or_401(request)
    if error_response is not None:
        return error_response
    params: dict = {'branch': _concrete_branch(request, branch)}
    if search:
        params['search'] = search
    return _relay(await get_api_python(f'{_BASE}/items/lookup', params=params))


@router.get('/stationery/items/{inv_id}')
async def get_item(
    inv_id: int,
    request: Request,
    _: str = Depends(require_menu(_ITEM_MENU, action='view')),
    branch: str | None = Query(default=None, max_length=20),
):
    resolved = _branch_filter(request, branch)
    params: dict = {**branch_scope(request)}
    if resolved:
        params['branch'] = resolved
    return _relay(await get_api_python(f'{_BASE}/items/{inv_id}', params=params))


@router.post('/stationery/items', status_code=201)
async def create_item(
    request: Request,
    _: str = Depends(require_menu(_ITEM_MENU, action='tambah')),
):
    body = await session_json(request, identity=('inputuser',), force_branch=True)
    clean = _pick(body, ('inv_code', 'inv_name', 'inv_unit_id'))
    clean['inputuser'] = session_user_id(request)
    clean['branch_code'] = body['branch_code']
    downstream = await post_api_python(f'{_BASE}/items', json_body=clean)
    if downstream.status_code in (200, 201):
        data = (downstream.json() or {}).get('data') or {}
        await _audit(
            request,
            'ga_stationery_item_created',
            {'inv_id': data.get('inv_id'), 'branch_code': clean['branch_code']},
        )
    return _relay(downstream)


@router.put('/stationery/items/{inv_id}')
async def update_item(
    inv_id: int,
    request: Request,
    _: str = Depends(require_menu(_ITEM_MENU, action='edit')),
):
    body = await session_json(request, identity=('edituser',), branch_field=None)
    clean = _pick(body, ('inv_code', 'inv_name', 'inv_unit_id'))
    clean['edituser'] = session_user_id(request)
    downstream = await post_api_python(
        f'{_BASE}/items/{inv_id}',
        json_body=clean,
        method='PUT',
        params=branch_scope(request),
    )
    if downstream.status_code == 200:
        await _audit(request, 'ga_stationery_item_updated', {'inv_id': inv_id})
    return _relay(downstream)


# ── Transaksi ATK (receipts|returns|usages|disposals|stock-opnames) ───────────
# Dideklarasikan SETELAH route statis (units/items) agar `/{tx_type}` tidak menimpanya.

@router.get('/stationery/{tx_type}')
async def list_transactions(
    tx_type: str,
    request: Request,
    _=Depends(_tx_gate('view')),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    branch: str | None = Query(default=None, max_length=20),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=_MAX_PAGE_SIZE),
):
    _validate_range(date_from, date_to)
    resolved = _branch_filter(request, branch)
    params: dict = {'page': page, 'page_size': page_size}
    if resolved:
        params['branch'] = resolved
    if date_from:
        params['date_from'] = date_from
    if date_to:
        params['date_to'] = date_to
    if search:
        params['search'] = search
    return _relay(await get_api_python(f'{_BASE}/{tx_type}', params=params))


@router.get('/stationery/{tx_type}/{tx_id}')
async def get_transaction(
    tx_type: str,
    tx_id: int,
    request: Request,
    _=Depends(_tx_gate('view')),
):
    return _relay(
        await get_api_python(f'{_BASE}/{tx_type}/{tx_id}', params=branch_scope(request))
    )


@router.post('/stationery/{tx_type}', status_code=201)
async def create_transaction(
    tx_type: str,
    request: Request,
    _=Depends(_tx_gate('tambah')),
):
    body = await session_json(request, identity=('inputuser',), force_branch=True)
    clean = _tx_body(tx_type, body)
    clean['inputuser'] = session_user_id(request)
    clean['branch_code'] = body['branch_code']
    downstream = await post_api_python(f'{_BASE}/{tx_type}', json_body=clean)
    if downstream.status_code in (200, 201):
        data = (downstream.json() or {}).get('data') or {}
        await _audit(
            request,
            'ga_stationery_tx_created',
            {
                'tx_type': tx_type,
                'transaction_id': data.get('transaction_id'),
                'branch_code': clean['branch_code'],
                'item_count': len(clean.get('items') or []),
            },
        )
    return _relay(downstream)


@router.put('/stationery/{tx_type}/{tx_id}')
async def update_transaction(
    tx_type: str,
    tx_id: int,
    request: Request,
    _=Depends(_tx_gate('edit')),
):
    body = await session_json(request, identity=('edituser',), branch_field=None)
    clean = _tx_body(tx_type, body)
    clean['edituser'] = session_user_id(request)
    downstream = await post_api_python(
        f'{_BASE}/{tx_type}/{tx_id}',
        json_body=clean,
        method='PUT',
        params=branch_scope(request),
    )
    if downstream.status_code == 200:
        await _audit(
            request,
            'ga_stationery_tx_updated',
            {
                'tx_type': tx_type,
                'transaction_id': tx_id,
                'item_count': len(clean.get('items') or []),
            },
        )
    return _relay(downstream)


# ── 5 Laporan ATK (report-api) ────────────────────────────────────────────────

def _register_report(name: str, menu_key: str) -> None:
    is_recap = name == 'recap'
    path = f'/report/stationery-{name}'
    downstream_path = f'{_REPORT_BASE}/stationery-{name}'

    def _params(
        request: Request,
        date_from: str,
        date_to: str,
        inv_id: int | None,
        search: str | None,
        branch: str | None,
    ) -> dict:
        _validate_range(date_from, date_to)
        resolved = _branch_filter(request, branch)
        params: dict = {'date_from': date_from, 'date_to': date_to}
        if resolved:
            params['branch'] = resolved
        if is_recap:
            if search:
                params['search'] = search
        elif inv_id is not None:
            params['inv_id'] = inv_id
        return params

    async def preview(
        request: Request,
        _: str = Depends(require_menu(menu_key, action='view')),
        date_from: str = Query(...),
        date_to: str = Query(...),
        inv_id: int | None = Query(default=None, ge=1),
        search: str | None = Query(default=None, max_length=100),
        branch: str | None = Query(default=None, max_length=20),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=_MAX_PAGE_SIZE),
    ):
        params = _params(request, date_from, date_to, inv_id, search, branch)
        params.update({'page': page, 'page_size': page_size})
        return _relay(await get_report_api(downstream_path, params=params))

    async def export(
        request: Request,
        _: str = Depends(require_menu(menu_key, action='view')),
        date_from: str = Query(...),
        date_to: str = Query(...),
        inv_id: int | None = Query(default=None, ge=1),
        search: str | None = Query(default=None, max_length=100),
        branch: str | None = Query(default=None, max_length=20),
    ):
        params = _params(request, date_from, date_to, inv_id, search, branch)
        return await stream_report_export(
            f'{downstream_path}/export.xlsx',
            params=params,
            default_disposition=f'attachment; filename="laporan-atk-{name}.xlsx"',
        )

    preview.__name__ = f'report_stationery_{name}'
    export.__name__ = f'export_stationery_{name}'
    router.add_api_route(path, preview, methods=['GET'])
    router.add_api_route(f'{path}/export.xlsx', export, methods=['GET'])


for _name, _menu in _REPORT_MENU.items():
    _register_report(_name, _menu)
