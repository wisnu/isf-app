from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import AppHTTPError, has_menu, require_any_menu
from app.services.proxy import get_api_python
from app.services.session_ctx import branch_scope
from app.shared.response import err

router = APIRouter(
    prefix='/api/distribution/dashboard',
    tags=['distribution-dashboard'],
)

_MENU_REGULAR = 'distribution.program.memo-regular'
_MENU_NON_REGULAR = 'distribution.program.memo-non-regular'


async def _allowed_memo_type(request: Request, memo_type: str | None) -> str | None:
    """User dengan hanya satu menu memo → memo_type dipaksa ke tipe itu; keduanya → apa adanya."""
    can_regular = await has_menu(request, _MENU_REGULAR, 'view')
    can_non_regular = await has_menu(request, _MENU_NON_REGULAR, 'view')
    if can_regular and not can_non_regular:
        return 'R'
    if can_non_regular and not can_regular:
        return 'N'
    return memo_type


@router.get('/memo-pipeline')
async def memo_pipeline(
    request: Request,
    _: str = Depends(
        require_any_menu(_MENU_REGULAR, _MENU_NON_REGULAR, action='view')
    ),
    date_from: str | None = Query(default=None, max_length=10),
    date_to: str | None = Query(default=None, max_length=10),
    memo_type: str | None = Query(default=None, max_length=1),
    branch_code: str | None = Query(default=None, max_length=10),
):
    if not date_from or not date_to:
        raise AppHTTPError(
            422, err('VALIDATION_ERROR', 'date_from dan date_to wajib diisi')
        )
    if memo_type is not None and memo_type not in ('R', 'N'):
        raise AppHTTPError(
            422, err('VALIDATION_ERROR', "memo_type harus 'R' atau 'N'")
        )

    # Batasi memo_type sesuai hak menu: hanya satu key → tipe dipaksa.
    memo_type = await _allowed_memo_type(request, memo_type)

    params: dict = {'date_from': date_from, 'date_to': date_to}
    if memo_type:
        params['memo_type'] = memo_type

    if request.session.get('branch_access', 'single') != 'all':
        # single-branch: cabang dikunci ke primary_branch; param klien diabaikan
        scope = branch_scope(request)
        params['branch_code'] = scope['scope_branch']
        params.update(scope)
    elif branch_code:
        params['branch_code'] = branch_code

    downstream = await get_api_python(
        '/api/distribution/dashboard/memo-pipeline', params=params
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/memo-pipeline/{memo_id}')
async def memo_pipeline_detail(
    request: Request,
    memo_id: int,
    _: str = Depends(
        require_any_menu(_MENU_REGULAR, _MENU_NON_REGULAR, action='view')
    ),
):
    """Detail satu memo untuk panel kartu kanban (header, rincian mustahiq, realisasi)."""
    params: dict = {}
    memo_type = await _allowed_memo_type(request, None)
    if memo_type:
        params['memo_type'] = memo_type
    if request.session.get('branch_access', 'single') != 'all':
        params.update(branch_scope(request))
    downstream = await get_api_python(
        f'/api/distribution/dashboard/memo-pipeline/{memo_id}', params=params
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())
