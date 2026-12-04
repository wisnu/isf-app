"""BFF — fitur tambahan donatur (grup 010): Generate NPWZ, histori transaksi, non aktivasi.

Route terpisah dari `donors.py` (CRUD donatur, diubah grup 011). Identitas pelaku & cabang
selalu dari session; `force` NPWZ dan proses non aktivasi dibatasi role SPVPHP/ADM.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, Response

from app.services.auth import AppHTTPError, current_user_id_or_401, require_menu
from app.services.proxy import XLSX_MIME, get_api_python, post_api_python, stream_api_python
from app.services.session_ctx import branch_scope, session_user_id
from app.shared.response import err

_IND_MENU = 'fundraising.donor.individual'
_CORP_MENU = 'fundraising.donor.corporate'
_HISTORY_MENU = 'fundraising.donor.history'
_INACTIVATION_MENU = 'fundraising.donor.inactivation'

# Role yang boleh regenerate NPWZ (force) & memproses non aktivasi massal (K1: kode legacy).
PRIVILEGED_ROLES = frozenset({'SPVPHP', 'ADM'})

router = APIRouter(prefix='/api/fundraising/donors', tags=['fundraising-donor-extras'])


def _is_privileged(request: Request) -> bool:
    roles = {str(r).strip().upper() for r in (request.session.get('roles') or [])}
    return bool(roles & PRIVILEGED_ROLES)


def _forward(downstream) -> JSONResponse:
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


async def _audit(request: Request, event: str, user_id: str, payload: dict) -> None:
    audit = getattr(request.app.state, 'audit', None)
    if audit is None:
        return
    try:
        await audit.log(event, user_id=user_id, payload=payload)
    except Exception:
        # Jejak audit tidak boleh menggagalkan operasi yang sudah commit.
        pass


# ── Generate NPWZ ─────────────────────────────────────────────────────────────

async def _generate_npwz(request: Request, donor_id: int, kind: str) -> JSONResponse:
    user_id, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    try:
        raw = await request.json() if await request.body() else {}
    except ValueError:
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'Body JSON tidak valid'))
    force = bool(raw.get('force')) if isinstance(raw, dict) else False
    if force and not _is_privileged(request):
        raise AppHTTPError(403, err('FORCE_DENIED', 'Hanya SPVPHP/ADM yang dapat membuat ulang NPWZ'))

    downstream = await post_api_python(
        f'/api/fundraising/donors/{kind}/{donor_id}/generate-npwz',
        json_body={'force': force, 'user_id': user_id},
        params=branch_scope(request),
    )
    if downstream.status_code == 200:
        data = downstream.json().get('data') or {}
        await _audit(request, 'donor_npwz_generated', user_id, {
            'donor_id': donor_id, 'donor_no': data.get('donor_no'), 'kind': kind, 'force': force,
            'npwz_old': data.get('previous_npwz'), 'npwz_new': data.get('npwz'),
        })
    return _forward(downstream)


@router.post('/individual/{donor_id}/generate-npwz')
async def generate_npwz_individual(
    request: Request, donor_id: int, _: str = Depends(require_menu(_IND_MENU, action='edit')),
):
    return await _generate_npwz(request, donor_id, 'individual')


@router.post('/corporate/{donor_id}/generate-npwz')
async def generate_npwz_corporate(
    request: Request, donor_id: int, _: str = Depends(require_menu(_CORP_MENU, action='edit')),
):
    return await _generate_npwz(request, donor_id, 'corporate')


# ── Histori transaksi donatur ─────────────────────────────────────────────────

@router.get('/lookup/search')
async def search_donors(
    request: Request, q: str = Query(default='', max_length=100),
    _: str = Depends(require_menu(_HISTORY_MENU, action='view')),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    return _forward(await get_api_python(
        '/api/fundraising/donors/lookup/search', params={**branch_scope(request), 'q': q},
    ))


@router.get('/{donor_id}/transactions')
async def donor_transactions(
    request: Request, donor_id: int,
    begin: str = Query(...), end: str = Query(...),
    page: int = Query(default=1, ge=1), page_size: int = Query(default=25, ge=1, le=200),
    _: str = Depends(require_menu(_HISTORY_MENU, action='view')),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    return _forward(await get_api_python(
        f'/api/fundraising/donors/{donor_id}/transactions',
        params={**branch_scope(request), 'begin': begin, 'end': end, 'page': page, 'page_size': page_size},
    ))


@router.get('/{donor_id}/transactions/export.xlsx')
async def donor_transactions_export(
    request: Request, donor_id: int,
    begin: str = Query(...), end: str = Query(...),
    _: str = Depends(require_menu(_HISTORY_MENU, action='view')),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await stream_api_python(
        f'/api/fundraising/donors/{donor_id}/transactions/export.xlsx',
        params={**branch_scope(request), 'begin': begin, 'end': end},
    )
    if downstream.status_code >= 400:
        return _forward(downstream)
    return Response(
        content=downstream.content, media_type=XLSX_MIME,
        headers={'Content-Disposition': f'attachment; filename="histori-donatur-{donor_id}.xlsx"'},
    )


# ── Non aktivasi donatur ──────────────────────────────────────────────────────

@router.get('/inactivation/candidates')
async def inactivation_candidates(
    request: Request, cutoff_date: str = Query(...),
    page: int = Query(default=1, ge=1), page_size: int = Query(default=25, ge=1, le=200),
    _: str = Depends(require_menu(_INACTIVATION_MENU, action='view')),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    return _forward(await get_api_python(
        '/api/fundraising/donors/inactivation/candidates',
        params={**branch_scope(request), 'cutoff_date': cutoff_date, 'page': page, 'page_size': page_size},
    ))


@router.get('/inactivation/candidates/export.xlsx')
async def inactivation_candidates_export(
    request: Request, cutoff_date: str = Query(...),
    _: str = Depends(require_menu(_INACTIVATION_MENU, action='view')),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await stream_api_python(
        '/api/fundraising/donors/inactivation/candidates/export.xlsx',
        params={**branch_scope(request), 'cutoff_date': cutoff_date},
    )
    if downstream.status_code >= 400:
        return _forward(downstream)
    return Response(
        content=downstream.content, media_type=XLSX_MIME,
        headers={'Content-Disposition': 'attachment; filename="non-aktivasi-donatur.xlsx"'},
    )


@router.post('/inactivation/process')
async def inactivation_process(
    request: Request, _: str = Depends(require_menu(_INACTIVATION_MENU, action='edit')),
):
    user_id, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    if not _is_privileged(request):
        raise AppHTTPError(403, err('ROLE_DENIED', 'Hanya SPVPHP/ADM yang dapat memproses non aktivasi massal'))
    try:
        raw = await request.json()
    except ValueError:
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'Body JSON tidak valid'))
    if not isinstance(raw, dict) or not isinstance(raw.get('expected_count'), int) or not raw.get('cutoff_date'):
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'cutoff_date dan expected_count wajib diisi'))
    session_user_id(request)
    downstream = await post_api_python(
        '/api/fundraising/donors/inactivation/process',
        json_body={'cutoff_date': str(raw['cutoff_date']), 'expected_count': raw['expected_count'], 'user_id': user_id},
        params=branch_scope(request),
    )
    if downstream.status_code == 200:
        data = downstream.json().get('data') or {}
        await _audit(request, 'donor_inactivation_processed', user_id, {
            'cutoff_date': str(raw['cutoff_date']), 'batch_id': data.get('batch_id'),
            'affected': data.get('affected'), 'expected_count': raw['expected_count'],
        })
    return _forward(downstream)
