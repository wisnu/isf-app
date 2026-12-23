from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, Response

from app.services.auth import require_menu
from app.services.proxy import get_api_python, get_report_api, stream_api_python
from app.services.session_ctx import branch_scope, resolve_branch, session_user_id
from app.shared.response import err
from app.modules.finance._forward import forward_scoped
from app.modules.finance.reports import _branches_for_session, _resolve_branch

router = APIRouter(prefix='/api/finance/inquiry/transaction-history', tags=['transaction-history'])

_MENU = 'finance.transactions.history'
_TX_BASE = '/api/finance/inquiry/transaction-history/transactions'
_XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


# Definisi "SPV" histori transaksi (S7): user yang session `roles`-nya memuat salah satu
# role di bawah (kode role dari login, snapshot session). Efek SPV di api-python:
#   - search/export: melihat transaksi semua inputer (non-SPV hanya `userinput` = dirinya);
#   - delete/repost: boleh memproses transaksi cabang lain (non-SPV hanya cabang yang dikirim
#     BFF = `resolve_branch`: single → primary_branch, all-access → branch transaksi).
# Keputusan ini HANYA diambil di sini dari session — `is_spv`/`user_id` dari client
# tidak pernah dibaca/diteruskan. Hak aksi menu (`hapus`/`edit`) tetap lewat require_menu.
# Keputusan 2026-12-04: SPVACC juga termasuk SPV (SPVADM tidak).
FINANCE_SPV_ROLES: frozenset[str] = frozenset({'SPVKEU', 'SPVACC'})


def is_finance_spv(request: Request) -> bool:
    roles = request.session.get('roles') or []
    return any(str(r).strip().upper() in FINANCE_SPV_ROLES for r in roles)


def _inject(request: Request) -> dict:
    """Derive is_spv, user_id, branch from session (tidak pernah dari request client)."""
    is_spv = is_finance_spv(request)
    user_id = session_user_id(request)
    access = request.session.get('branch_access', 'single')
    primary = request.session.get('primary_branch') or ''
    branch = '' if access == 'all' else primary
    return {'is_spv': is_spv, 'user_id': user_id, 'branch': branch}


@router.get('/search')
async def search(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    begin: str = Query(...),
    end: str = Query(...),
    date_type: str = Query(default='actual'),
    sort_by: str = Query(default='actual_date'),
    search_category: str = Query(default='none'),
    search_text: str | None = Query(default=None),
    cash_account_no: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
):
    inj = _inject(request)
    params: dict = {
        'begin': begin, 'end': end, 'date_type': date_type,
        'sort_by': sort_by, 'search_category': search_category,
        'page': page, 'page_size': page_size,
        'is_spv': str(inj['is_spv']).lower(),
        'user_id': inj['user_id'],
    }
    if inj['branch']:
        params['branch'] = inj['branch']
    if search_text:
        params['search_text'] = search_text
    if cash_account_no:
        params['cash_account_no'] = cash_account_no
    downstream = await get_api_python('/api/finance/inquiry/transaction-history/search', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/search/export.xlsx')
async def search_export(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    begin: str = Query(...),
    end: str = Query(...),
    date_type: str = Query(default='actual'),
    sort_by: str = Query(default='actual_date'),
    search_category: str = Query(default='none'),
    search_text: str | None = Query(default=None),
    cash_account_no: str | None = Query(default=None),
):
    inj = _inject(request)
    params: dict = {
        'begin': begin, 'end': end, 'date_type': date_type,
        'sort_by': sort_by, 'search_category': search_category,
        'is_spv': str(inj['is_spv']).lower(), 'user_id': inj['user_id'],
    }
    if inj['branch']:
        params['branch'] = inj['branch']
    if search_text:
        params['search_text'] = search_text
    if cash_account_no:
        params['cash_account_no'] = cash_account_no
    downstream = await stream_api_python(
        '/api/finance/inquiry/transaction-history/search/export.xlsx', params=params
    )
    if downstream.status_code != 200:
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())
    fname = f'histori-transaksi-{begin}-{end}.xlsx'
    return Response(
        content=downstream.content,
        media_type=_XLSX_MIME,
        headers={'Content-Disposition': f'attachment; filename="{fname}"'},
    )


@router.get('/transactions/{transaction_id}')
async def get_detail(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_MENU)),
):
    # api-python: /api/finance/inquiry/transaction-history/... (path lama → 404). Cabang lain → 404.
    downstream = await get_api_python(
        f'{_TX_BASE}/{transaction_id}', params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


async def _action_branch(request: Request, transaction_id: int) -> str | JSONResponse:
    """Branch yang dikirim ke api-python untuk delete/repost (bukan lagi string kosong).

    `resolve_branch(request, <branch transaksi>)` — nilai `branch_code` dari client diabaikan:
    - single-access → `primary_branch` (transaksi cabang lain tetap 404 lewat `scope_branch`);
    - non-SPV (single maupun all-access) → `primary_branch` (keputusan 2026-12-04: hanya SPV
      yang boleh lintas cabang); transaksi cabang lain ditolak api-python;
    - SPV all-access → branch transaksi itu sendiri, dibaca lewat detail api-python.
    api-python tetap menegakkan scope (`scope_branch`) dan aturan non-SPV
    (branch transaksi harus = `branch_code`).
    """
    # Keputusan 2026-12-04: hanya SPV yang boleh hapus/repost lintas cabang.
    # Non-SPV (termasuk all-access) dikunci ke primary_branch session → api-python
    # menolak (403) transaksi cabang lain karena branch transaksi ≠ branch_code.
    if not is_finance_spv(request):
        primary = (request.session.get('primary_branch') or '').strip()
        if not primary:
            return JSONResponse(
                status_code=403,
                content=err('BRANCH_DENIED', 'User tidak memiliki cabang utama'),
            )
        return primary
    tx_branch: str | None = None
    if request.session.get('branch_access', 'single') == 'all':
        detail = await get_api_python(f'{_TX_BASE}/{transaction_id}', params=branch_scope(request))
        if detail.status_code != 200:
            return JSONResponse(status_code=detail.status_code, content=detail.json())
        tx_branch = ((detail.json() or {}).get('data') or {}).get('branch_code') or None
    return resolve_branch(request, tx_branch)


async def _action_body(request: Request, transaction_id: int) -> dict | JSONResponse:
    """Body delete/repost: identitas, SPV, dan branch — seluruhnya dari session/BFF."""
    inj = _inject(request)
    branch = await _action_branch(request, transaction_id)
    if isinstance(branch, JSONResponse):
        return branch
    return {'user_id': inj['user_id'], 'branch_code': branch, 'is_spv': inj['is_spv']}


@router.post('/transactions/{transaction_id}/delete')
async def do_delete(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_MENU, action='hapus')),
):
    body = await _action_body(request, transaction_id)
    if isinstance(body, JSONResponse):
        return body
    return await forward_scoped(request, 'POST', f'{_TX_BASE}/{transaction_id}/delete', json=body)


@router.post('/transactions/{transaction_id}/repost')
async def do_repost(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_MENU, action='edit')),
):
    body = await _action_body(request, transaction_id)
    if isinstance(body, JSONResponse):
        return body
    return await forward_scoped(request, 'POST', f'{_TX_BASE}/{transaction_id}/repost', json=body)


# ── Cash Advance Inquiry ─────────────────────────────────────────────────────

ca_router = APIRouter(prefix='/api/finance/inquiry/cash-advance', tags=['cash-advance-inquiry'])

_CA_MENU = 'finance.inquiry.cash_advance'


# Scope cabang rekening uang muka/piutang (SECURITY): single-access → `scope_branch` =
# primary_branch (api-python memfilter list akun & menolak mutasi rekening cabang lain
# dengan 404); all-access → tanpa filter. `account_no` dari client tidak pernah cukup.


@ca_router.get('/accounts')
async def ca_accounts(
    request: Request,
    _: str = Depends(require_menu(_CA_MENU)),
):
    downstream = await get_api_python(
        '/api/finance/inquiry/cash-advance/accounts',
        params=branch_scope(request),
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@ca_router.get('/history')
async def ca_history(
    request: Request,
    _: str = Depends(require_menu(_CA_MENU)),
    account_no: str = Query(...),
    begin: str = Query(...),
    end: str = Query(...),
):
    downstream = await get_api_python(
        '/api/finance/inquiry/cash-advance/history',
        params={**branch_scope(request), 'account_no': account_no, 'begin': begin, 'end': end},
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@ca_router.get('/history/export.xlsx')
async def ca_history_export(
    request: Request,
    _: str = Depends(require_menu(_CA_MENU)),
    account_no: str = Query(...),
    begin: str = Query(...),
    end: str = Query(...),
):
    downstream = await stream_api_python(
        '/api/finance/inquiry/cash-advance/history/export.xlsx',
        params={**branch_scope(request), 'account_no': account_no, 'begin': begin, 'end': end},
    )
    if downstream.status_code != 200:
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())
    safe = account_no.replace('/', '-')
    fname = f'riwayat-uangmuka-{safe}-{begin}-{end}.xlsx'
    return Response(
        content=downstream.content,
        media_type=_XLSX_MIME,
        headers={'Content-Disposition': f'attachment; filename="{fname}"'},
    )


# ── Monitoring Uang Muka (outstanding / belum LPJ) — read-only via report-api ──

cam_router = APIRouter(prefix='/api/finance/inquiry/cash-advance-monitor', tags=['cash-advance-monitor'])

_CAM_MENU = 'finance.inquiry.cash_advance_monitor'


# Scope cabang (SECURITY): `_resolve_branch` — single → paksa primary_branch (cabang lain 403
# BRANCH_DENIED); konsolidasi (None) hanya untuk branch_access='all'.
@cam_router.get('/branches')
async def cam_branches(request: Request, _: str = Depends(require_menu(_CAM_MENU))):
    downstream = await _branches_for_session(request)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@cam_router.get('')
async def cam_monitor(
    request: Request,
    _: str = Depends(require_menu(_CAM_MENU)),
    branch: str | None = Query(default=None),
):
    resolved, error = _resolve_branch(request, branch)
    if error is not None:
        return error
    params = {'branch': resolved} if resolved else None
    downstream = await get_report_api('/api/finance/report/cash-advance-monitor', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── Receivable Inquiry (Piutang Karyawan / Non Karyawan) ─────────────────────

ar_router = APIRouter(prefix='/api/finance/inquiry/receivable', tags=['receivable-inquiry'])

_AR_MENU = 'finance.inquiry.receivable'


@ar_router.get('/accounts')
async def ar_accounts(
    request: Request,
    _: str = Depends(require_menu(_AR_MENU)),
):
    downstream = await get_api_python(
        '/api/finance/inquiry/receivable/accounts',
        params=branch_scope(request),
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@ar_router.get('/history')
async def ar_history(
    request: Request,
    _: str = Depends(require_menu(_AR_MENU)),
    account_no: str = Query(...),
    begin: str = Query(...),
    end: str = Query(...),
):
    downstream = await get_api_python(
        '/api/finance/inquiry/receivable/history',
        params={**branch_scope(request), 'account_no': account_no, 'begin': begin, 'end': end},
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@ar_router.get('/history/export.xlsx')
async def ar_history_export(
    request: Request,
    _: str = Depends(require_menu(_AR_MENU)),
    account_no: str = Query(...),
    begin: str = Query(...),
    end: str = Query(...),
):
    downstream = await stream_api_python(
        '/api/finance/inquiry/receivable/history/export.xlsx',
        params={**branch_scope(request), 'account_no': account_no, 'begin': begin, 'end': end},
    )
    if downstream.status_code != 200:
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())
    safe = account_no.replace('/', '-')
    fname = f'riwayat-piutang-{safe}-{begin}-{end}.xlsx'
    return Response(
        content=downstream.content,
        media_type=_XLSX_MIME,
        headers={'Content-Disposition': f'attachment; filename="{fname}"'},
    )
