from __future__ import annotations

import urllib.parse

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import current_user_id_or_401, require_menu
from app.services.session_ctx import branch_scope, session_json
from app.services.proxy import get_api_python, post_api_python
from app.modules.distribution.scope import scoped_path

_MENU = 'fundraising.donation.confirm'

router = APIRouter(
    prefix='/api/fundraising/donation-confirm',
    tags=['fundraising-donation-confirm'],
)


def _resolve_branch(request: Request) -> str | None:
    """Resolve branch_code dari session.
    - Jika branch_access='all', return None (api-python decide)
    - Jika branch_access='single', return primary_branch
    """
    access = request.session.get('branch_access', 'single')
    if access == 'all':
        return None
    return request.session.get('primary_branch') or ''


# ── GET /api/fundraising/donation-confirm ────────────────────────────────────
# List unconfirmed donations dengan filter
@router.get('')
async def list_donation_confirm(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    begin_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    branch_code: str | None = Query(default=None),
    is_all_branch: bool | None = Query(default=None),
    search_category: str | None = Query(default=None),
    search_text: str | None = Query(default=None),
    amount_from: float | None = Query(default=None),
    amount_to: float | None = Query(default=None),
    description: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=500),
    page: int = Query(default=1, ge=1),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp

    # S1: hak lintas cabang ditentukan session, BUKAN `is_all_branch` dari client.
    # - single-access → `scope_branch=primary_branch` (api-python memfilter SELECT + COUNT);
    #   `branch_code`/`is_all_branch` dari client diabaikan.
    # - all-access    → filter cabang opsional dari client; `is_all_branch` hanya berarti
    #   "jangan kirim branch_code" dan tidak pernah diteruskan.
    params: dict = {'page': page, 'limit': limit, **branch_scope(request)}
    if 'scope_branch' not in params and branch_code and not is_all_branch:
        params['branch_code'] = branch_code

    # Add filter params if provided
    if begin_date:
        params['begin_date'] = begin_date
    if end_date:
        params['end_date'] = end_date
    if search_category:
        params['search_category'] = search_category
    if search_text:
        params['search_text'] = search_text
    if amount_from is not None:
        params['amount_from'] = amount_from
    if amount_to is not None:
        params['amount_to'] = amount_to
    if description:
        params['description'] = description

    downstream = await get_api_python('/api/fundraising/donation-confirm', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── DELETE /api/fundraising/donation-confirm/{transaction_id} ─────────────────
# Delete unconfirmed donation transaction
@router.delete('/{transaction_id}')
async def delete_donation_confirm(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_MENU)),
):
    user_id, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp

    # Inject user branch info as query params for validation
    branch_code = _resolve_branch(request)
    branch_access = request.session.get('branch_access', 'single')
    roles = request.session.get('roles', [])

    qs_params: dict = {'user_branch_access': branch_access, 'user_id': user_id}
    if branch_code is not None:
        qs_params['user_branch_code'] = branch_code
    if roles:
        qs_params['user_roles'] = ','.join(roles)
    qs_params.update(branch_scope(request))  # S1: data cabang lain → 404

    qs = urllib.parse.urlencode(qs_params)
    downstream = await post_api_python(
        f'/api/fundraising/donation-confirm/{transaction_id}?{qs}',
        json_body={},
        method='DELETE',
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── POST /api/fundraising/donation-confirm/{transaction_id}/post-journal ──────
# Post journal entries for confirmed donation
@router.post('/{transaction_id}/post-journal')
async def post_journal_donation_confirm(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_MENU, action='edit')),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp

    # Body can be empty or contain journal config
    body = await session_json(request) if await request.body() else {}

    downstream = await post_api_python(
        scoped_path(request, f'/api/fundraising/donation-confirm/{transaction_id}/post-journal'),
        json_body=body,
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── GET /api/fundraising/donation-confirm/{transaction_id}/receipt ────────────
# Data kwitansi (JSON) — dicetak FE via window.print (halaman DonationReceiptPage).
@router.get('/{transaction_id}/receipt')
async def receipt_donation_confirm(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_MENU, action='detail')),
):
    user_id, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp

    # Cabang diperiksa server-side (scope_branch); pencetak = user session.
    downstream = await get_api_python(
        f'/api/fundraising/donation-confirm/{transaction_id}/receipt',
        params={**branch_scope(request), 'printed_by': user_id},
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── GET /api/fundraising/donation-confirm/donor-lookup ────────────────────────
# Pencarian donor untuk dialog "Ganti Donatur". Dideklarasikan SEBELUM `/{transaction_id}`.
@router.get('/donor-lookup')
async def donor_lookup_donation_confirm(
    request: Request,
    q: str = Query(default='', max_length=100),
    _: str = Depends(require_menu(_MENU, action='edit')),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await get_api_python(
        '/api/fundraising/donors/lookup/search', params={**branch_scope(request), 'q': q},
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── GET /api/fundraising/donation-confirm/{transaction_id} ────────────────────
# Detail transaksi donasi (header + item + kas/bank + status).
@router.get('/{transaction_id}')
async def detail_donation_confirm(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_MENU, action='detail')),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await get_api_python(
        f'/api/fundraising/donation-confirm/{transaction_id}',
        params=branch_scope(request),
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── PUT /api/fundraising/donation-confirm/items/{transaction_item_id}/donor ───
# Ganti donatur pada item donasi. `user_id` dari session (bukan dari body).
@router.put('/items/{transaction_item_id}/donor')
async def update_donor_donation_confirm(
    request: Request,
    transaction_item_id: int,
    _: str = Depends(require_menu(_MENU, action='edit')),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp

    body = await session_json(request, identity=('user_id',))

    downstream = await post_api_python(
        scoped_path(request, f'/api/fundraising/donation-confirm/items/{transaction_item_id}/donor'),
        json_body=body,
        method='PUT',
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())
