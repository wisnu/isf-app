"""BFF — master parameter fundraising: Kantor Wilayah & Bidang Pekerjaan Donatur.

Master global (tanpa branch scope). Authz per aksi lewat `require_menu` (GET→view,
POST→tambah, PUT→edit, DELETE→hapus; tulis hanya role ADM — lihat seed). Setiap
tulis yang berhasil dicatat ke `isf_auth.audit_log` (kontrol baru; legacy tanpa audit).
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.proxy import get_api_python, post_api_python
from app.services.auth import require_menu
from app.services.session_ctx import session_json

logger = logging.getLogger(__name__)

_MENU_WORK_AREA = 'fundraising.parameter.work-area'
_MENU_FIELD_OF_WORK = 'fundraising.parameter.field-of-work'


async def _audit(request: Request, event: str, user_id: str, entity: str, entity_id: int | None, name: str | None) -> None:
    """Best-effort: kegagalan audit tidak menggagalkan operasi yang sudah commit.
    Payload hanya id + nama master (tanpa PII)."""
    audit = getattr(request.app.state, 'audit', None)
    if audit is None:
        return
    try:
        await audit.log(
            event,
            user_id=user_id,
            payload={'entity': entity, 'entity_id': entity_id, 'name': name},
        )
    except Exception:  # pragma: no cover - audit tidak boleh memblok
        logger.warning('audit %s gagal ditulis', event, exc_info=True)


def _data(downstream) -> dict:
    try:
        body = downstream.json()
    except Exception:
        return {}
    data = body.get('data') if isinstance(body, dict) else None
    return data if isinstance(data, dict) else {}


def _make_router(*, path: str, menu_key: str, entity: str, id_field: str) -> APIRouter:
    """Router CRUD untuk satu master. `path` = segmen setelah /api/fundraising/parameter."""
    api_path = f'/api/fundraising/parameter/{path}'
    router = APIRouter(prefix=api_path, tags=['fundraising-parameter'])

    @router.get('')
    async def list_items(
        user_id: str = Depends(require_menu(menu_key)),
        search: str | None = Query(default=None, max_length=100),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=500),
    ):
        params: dict = {'page': page, 'page_size': page_size}
        if search:
            params['search'] = search
        downstream = await get_api_python(api_path, params=params)
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    @router.get('/{item_id}')
    async def get_item(item_id: int, user_id: str = Depends(require_menu(menu_key))):
        downstream = await get_api_python(f'{api_path}/{item_id}')
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    @router.post('', status_code=201)
    async def create_item(request: Request, user_id: str = Depends(require_menu(menu_key))):
        body = await session_json(request, branch_field=None)
        downstream = await post_api_python(api_path, json_body=body)
        if downstream.status_code < 300:
            data = _data(downstream)
            await _audit(request, f'fund_{entity}_created', user_id, entity, data.get(id_field), data.get('name'))
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    @router.put('/{item_id}')
    async def update_item(item_id: int, request: Request, user_id: str = Depends(require_menu(menu_key))):
        body = await session_json(request, branch_field=None)
        downstream = await post_api_python(f'{api_path}/{item_id}', json_body=body, method='PUT')
        if downstream.status_code < 300:
            await _audit(request, f'fund_{entity}_updated', user_id, entity, item_id, _data(downstream).get('name'))
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    @router.delete('/{item_id}')
    async def delete_item(item_id: int, request: Request, user_id: str = Depends(require_menu(menu_key))):
        downstream = await post_api_python(f'{api_path}/{item_id}', json_body={}, method='DELETE')
        if downstream.status_code < 300:
            await _audit(request, f'fund_{entity}_deleted', user_id, entity, item_id, None)
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())

    return router


work_area_router = _make_router(
    path='work-areas', menu_key=_MENU_WORK_AREA, entity='work_area', id_field='work_area_id',
)
field_of_work_router = _make_router(
    path='field-of-work', menu_key=_MENU_FIELD_OF_WORK, entity='field_of_work', id_field='field_of_work_id',
)
