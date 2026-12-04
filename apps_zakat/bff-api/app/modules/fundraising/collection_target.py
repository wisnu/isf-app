"""BFF — Target Penghimpunan (grup FUND-009, legacy FUND011).

Baca (periode + target per produk) diproksikan ke api-python. Ubah target TIDAK menulis langsung:
POST `.../periods/{id}/submit` -> otorisasi `save-and-submit` (entity `collection_target`, aksi
`edit`), dieksekusi dispatcher api-python setelah SPVADM menyetujui. Target bersifat global
(tanpa filter cabang); cabang submission = cabang efektif session. Identitas maker dari session,
bukan body. Respons 202 `{submission_id, status}`.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.services.auth import AppHTTPError, require_menu
from app.services.proxy import get_api_python, post_api_python
from app.services.session_ctx import resolve_branch, session_user_id
from app.shared.response import err

_MENU = 'fundraising.target.collection'
_SAVE_AND_SUBMIT = '/api/finance/monitoring/authorization/save-and-submit/'
_ENTITY = 'collection_target'  # FROZEN
_MODULE = 'penghimpunan'       # FROZEN (otorisasi.entity_config.module)

router = APIRouter(
    prefix='/api/fundraising/collection-targets',
    tags=['fundraising-collection-target'],
)


@router.get('/periods')
async def list_periods(request: Request, _: str = Depends(require_menu(_MENU))):
    downstream = await get_api_python('/api/fundraising/collection-targets/periods')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/periods/{period_id}')
async def get_period(period_id: int, request: Request, _: str = Depends(require_menu(_MENU))):
    downstream = await get_api_python(f'/api/fundraising/collection-targets/periods/{period_id}')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


def _clean_items(body: object) -> list[dict]:
    """Hanya `items[].product_id/target_amount` dari body; kunci lain (identitas, action,
    period_id, entity_type, dst.) dibuang."""
    raw = body.get('items') if isinstance(body, dict) else None
    if not isinstance(raw, list):
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'Daftar target produk wajib berupa array'))
    items: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            raise AppHTTPError(422, err('VALIDATION_ERROR', 'Item target tidak valid'))
        items.append({'product_id': item.get('product_id'), 'target_amount': item.get('target_amount')})
    return items


@router.post('/periods/{period_id}/submit', status_code=202)
async def submit_period(
    period_id: int,
    request: Request,
    _: str = Depends(require_menu(_MENU, action='edit')),
):
    """Ajukan perubahan target periode (PENDING). Data baru efektif setelah SPVADM menyetujui."""
    try:
        body = await request.json()
    except ValueError:
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'Body JSON tidak valid'))
    items = _clean_items(body)
    user_id = session_user_id(request)
    branch = resolve_branch(request, None)

    # Tahun periode dari server (bukan body); sekaligus memastikan periode ada (404).
    detail = await get_api_python(f'/api/fundraising/collection-targets/periods/{period_id}')
    if detail.status_code != 200:
        return JSONResponse(status_code=detail.status_code, content=detail.json())
    period = ((detail.json() or {}).get('data') or {}).get('data') or {}

    payload = {
        'action': 'edit',
        'period_id': period_id,
        'period_year': period.get('period_year'),
        'items': items,
    }
    downstream = await post_api_python(
        _SAVE_AND_SUBMIT,
        json_body={'entity_type': _ENTITY, 'module': _MODULE, 'payload': payload},
        params={'user_id': user_id, 'branch_code': branch},
    )
    status = 202 if downstream.status_code == 200 else downstream.status_code
    return JSONResponse(status_code=status, content=downstream.json())
