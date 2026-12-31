from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from app.services.auth import require_menu
from app.services.session_ctx import branch_scope, resolve_branch, session_json, session_user_id
from app.services.proxy import get_api_python
from app.shared.config import settings
import httpx
from app.services.proxy import internal_client  # S7: header X-Internal-Token

fund_collection_router = APIRouter(prefix='/api/finance/transaction/fund-collection', tags=['fund-collection'])

_MENU = 'finance.transactions.fund_collection'


def _session(request: Request) -> dict:
    user_id = request.session.get('user_id', '')
    access = request.session.get('branch_access', 'single')
    primary = request.session.get('primary_branch') or ''
    branch = '' if access == 'all' else primary
    return {'user_id': user_id, 'branch': branch}


@fund_collection_router.get('/lookup/account')
async def lookup_account(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    type: str = Query(default='bank'),
):
    s = _session(request)
    params: dict = {'type': type}
    if s['branch']:
        params['branch'] = s['branch']
    # Router upload/collection api-python (route lama di transaction/fund-collection → 500).
    downstream = await get_api_python('/api/finance/fund-collection/lookup/account', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@fund_collection_router.get('/lookup/product')
async def lookup_product(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    currency: str = Query(default='IDR'),
    branch_code: str | None = Query(default=None),
):
    params = {'branch_code': resolve_branch(request, branch_code), 'currency': currency}
    downstream = await get_api_python('/api/finance/fund-collection/lookup/product', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@fund_collection_router.get('/lookup/donor')
async def lookup_donor(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    q: str = Query(default=''),
):
    """Lookup donatur form penghimpunan.

    FE mengirim `q`; api-python menerima `search` + `scope_branch` (S1: single-branch →
    donatur cabangnya saja; all-access → tanpa filter). Cabang TIDAK diambil dari client.
    """
    params: dict = {**branch_scope(request), 'search': q}
    downstream = await get_api_python('/api/finance/transaction/fund-collection/lookup/donor', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@fund_collection_router.get('/')
async def list_fund_collection(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    begin: str = Query(...),
    end: str = Query(...),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    s = _session(request)
    params: dict = {'begin': begin, 'end': end, 'page': page, 'page_size': page_size}
    if s['branch']:
        params['branch'] = s['branch']
    if search:
        params['search'] = search
    downstream = await get_api_python('/api/finance/fund-collection/', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@fund_collection_router.get('/{transaction_id}')
async def detail_fund_collection(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_MENU)),
):
    # Detail SD001 yang aktif ada di router upload/collection api-python
    # (`/api/finance/transaction/fund-collection/{id}` memanggil service yang tidak ada → 500).
    downstream = await get_api_python(
        f'/api/finance/fund-collection/{transaction_id}', params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# Tidak ada POST create di sini: FE membuat penghimpunan lewat otorisasi
# `monitoring/authorization/save-and-submit` (entity `penghimpunan`, maker-checker).
# POST lama menunjuk path yang tidak ada di api-python; target yang ada
# (`/api/finance/fund-collection/`) memposting langsung tanpa otorisasi → sengaja dihapus.

fund_distribution_router = APIRouter(prefix='/api/finance/transaction/fund-distribution', tags=['fund-distribution'])

_MENU = 'finance.transactions.fund_distribution'


def _session(request: Request) -> dict:
    user_id = request.session.get('user_id', '')
    access = request.session.get('branch_access', 'single')
    primary = request.session.get('primary_branch') or ''
    branch = '' if access == 'all' else primary
    return {'user_id': user_id, 'branch': branch}


@fund_distribution_router.get('/lookup/ashnaf')
async def lookup_ashnaf(_: str = Depends(require_menu(_MENU))):
    # Router upload/collection api-python (route lama di transaction/fund-distribution → 500).
    downstream = await get_api_python('/api/finance/fund-distribution/lookup/ashnaf')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@fund_distribution_router.get('/lookup/account')
async def lookup_account(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    type: str = Query(default='bank'),
):
    s = _session(request)
    params: dict = {'type': type}
    if s['branch']:
        params['branch'] = s['branch']
    downstream = await get_api_python('/api/finance/fund-distribution/lookup/account', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@fund_distribution_router.get('/lookup/product')
async def lookup_product(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    currency: str = Query(default='IDR'),
    branch_code: str | None = Query(default=None),
):
    params = {'branch_code': resolve_branch(request, branch_code), 'currency': currency}
    downstream = await get_api_python('/api/finance/fund-distribution/lookup/product', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@fund_distribution_router.get('/lookup/fund-product-account')
async def lookup_fund_product_account(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    bank_account_no: str = Query(...),
    branch_code: str | None = Query(default=None),
):
    params = {'bank_account_no': bank_account_no, 'branch_code': resolve_branch(request, branch_code)}
    downstream = await get_api_python(
        '/api/finance/fund-distribution/lookup/fund-product-account', params=params
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@fund_distribution_router.get('/')
async def list_fund_distribution(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    begin: str = Query(...),
    end: str = Query(...),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    s = _session(request)
    params: dict = {'begin': begin, 'end': end, 'page': page, 'page_size': page_size}
    if s['branch']:
        params['branch'] = s['branch']
    if search:
        params['search'] = search
    downstream = await get_api_python('/api/finance/fund-distribution/', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@fund_distribution_router.get('/{transaction_id}')
async def detail_fund_distribution(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_MENU)),
):
    # Detail DD001 yang aktif ada di router upload/collection api-python
    # (`/api/finance/transaction/fund-distribution/{id}` memanggil service yang tidak ada → 500).
    downstream = await get_api_python(
        f'/api/finance/fund-distribution/{transaction_id}', params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# Tidak ada POST create di sini: FE membuat penyaluran lewat otorisasi
# `monitoring/authorization/save-and-submit` (entity `penyaluran`, maker-checker).
# POST lama menunjuk path yang tidak ada di api-python; target yang ada
# (`/api/finance/fund-distribution/`) memposting langsung tanpa otorisasi → sengaja dihapus.

"""BFF router for Penerimaan Amil (CI - Cash In Amil)."""

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import require_menu
from app.services.proxy import get_api_python
from app.shared.config import settings

amil_income_router = APIRouter(prefix='/api/finance/transaction/amil-income', tags=['amil-income'])

_MENU = 'finance.transactions.amil_income'
# Nama unik per router: modul ini menggabungkan beberapa router, `_BASE` bersama dulu
# tertimpa nilai amil-expense saat runtime (amil-income memanggil path amil-expense).
_AMIL_INCOME_BASE = '/api/finance/transaction/amil-income'  # dulu tanpa /finance → 404


def _session(request: Request) -> dict:
    user_id = request.session.get('user_id', '')
    access = request.session.get('branch_access', 'single')
    primary = request.session.get('primary_branch') or ''
    branch = '' if access == 'all' else primary
    return {'user_id': user_id, 'branch': branch}


async def _amil_branch_options(request: Request) -> JSONResponse:
    """Daftar cabang untuk pemilih cabang form amil (dipakai amil-income & amil-expense).

    Sumber: lookup cabang aktif api-python (sama dengan master bank). Single-branch
    hanya menerima `primary_branch`-nya sendiri — sejalan dengan `resolve_branch`.
    """
    downstream = await get_api_python('/api/finance/master/bank/lookup/branches')
    content = downstream.json()
    if downstream.status_code == 200 and request.session.get('branch_access', 'single') != 'all':
        primary = (request.session.get('primary_branch') or '').strip()
        inner = content.get('data') if isinstance(content, dict) else None
        if isinstance(inner, dict) and isinstance(inner.get('data'), list):
            inner['data'] = [b for b in inner['data'] if b.get('branch_code') == primary]
    return JSONResponse(status_code=downstream.status_code, content=content)


@amil_income_router.get('/')
async def list_amil_income(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
):
    s = _session(request)
    params: dict = {'page': page, 'limit': limit}
    if s['branch']:
        params['branch_code'] = s['branch']
    if date_from:
        params['date_from'] = date_from
    if date_to:
        params['date_to'] = date_to

    downstream = await get_api_python(_AMIL_INCOME_BASE, params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@amil_income_router.get('/lookup/kas-account')
async def lookup_kas_account(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    branch_code: str | None = Query(default=None),
    payment_type: str = Query(default=''),
):
    """Proxy lookup rekening kas/bank amil ke api-python."""
    params: dict = {}
    if payment_type:
        params['payment_type'] = payment_type
    # Lookup cabang SELALU dikirim (S16): single → primary_branch (lain → 403),
    # all-access → cabang diminta / primary_branch (dulu kosong → nomor/rekening tanpa cabang).
    params['branch_code'] = resolve_branch(request, branch_code)
    downstream = await get_api_python(f'{_AMIL_INCOME_BASE}/lookup/kas-account', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@amil_income_router.get('/lookup/gl-account')
async def lookup_gl_account(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    branch_code: str | None = Query(default=None),
    search: str = Query(default=''),
):
    """Proxy lookup GL account pendapatan amil (430xxx) ke api-python."""
    params: dict = {}
    if search:
        params['search'] = search
    # Lookup cabang SELALU dikirim (S16): single → primary_branch (lain → 403),
    # all-access → cabang diminta / primary_branch (dulu kosong → nomor/rekening tanpa cabang).
    params['branch_code'] = resolve_branch(request, branch_code)
    downstream = await get_api_python(f'{_AMIL_INCOME_BASE}/lookup/gl-account', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@amil_income_router.get('/lookup/branches')
async def lookup_branches_income(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    """Cabang untuk pemilih cabang (all-access); single → hanya primary_branch."""
    return await _amil_branch_options(request)


@amil_income_router.get('/next-number')
async def next_number(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    branch_code: str | None = Query(default=None),
    payment_type: str = Query(default='B'),
    bank_account_no: str = Query(default=''),
):
    params: dict = {'payment_type': payment_type}
    if bank_account_no:
        params['bank_account_no'] = bank_account_no
    # Lookup cabang SELALU dikirim (S16): single → primary_branch (lain → 403),
    # all-access → cabang diminta / primary_branch (dulu kosong → nomor/rekening tanpa cabang).
    params['branch_code'] = resolve_branch(request, branch_code)
    downstream = await get_api_python(f'{_AMIL_INCOME_BASE}/next-number', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@amil_income_router.get('/{transaction_id}')
async def get_amil_income(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_MENU)),
):
    # api-python: /api/finance/transaction/amil-income/{id} (`_BASE` lama tanpa /finance → 404).
    downstream = await get_api_python(
        f'/api/finance/transaction/amil-income/{transaction_id}', params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@amil_income_router.post('/save-and-submit')
async def create_amil_income(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    s = _session(request)
    body = await session_json(request, identity=('inputer_id',), force_branch=True)

    url = f"{settings.api_python_base_url}{_AMIL_INCOME_BASE}/save-and-submit"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=body)
    return JSONResponse(status_code=resp.status_code, content=resp.json())

"""BFF router for Pengeluaran Amil (CO - Cash Out Amil)."""

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import require_menu
from app.services.proxy import get_api_python
from app.shared.config import settings

amil_expense_router = APIRouter(prefix='/api/finance/transaction/amil-expense', tags=['amil-expense'])

_MENU = 'finance.transactions.amil_expense'
_AMIL_EXPENSE_BASE = '/api/finance/transaction/amil-expense'  # dulu tanpa /finance → 404


def _session(request: Request) -> dict:
    user_id = request.session.get('user_id', '')
    access = request.session.get('branch_access', 'single')
    primary = request.session.get('primary_branch') or ''
    branch = '' if access == 'all' else primary
    return {'user_id': user_id, 'branch': branch}


@amil_expense_router.get('/')
async def list_amil_expense(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
):
    s = _session(request)
    params: dict = {'page': page, 'limit': limit}
    if s['branch']:
        params['branch_code'] = s['branch']
    if date_from:
        params['date_from'] = date_from
    if date_to:
        params['date_to'] = date_to

    downstream = await get_api_python(_AMIL_EXPENSE_BASE, params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@amil_expense_router.get('/lookup/bank-account')
async def lookup_bank_account(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    branch_code: str | None = Query(default=None),
):
    """Proxy lookup rekening bank untuk pengeluaran amil ke api-python.

    DELTA: TIDAK ada filter isamilaccount='T' — semua rekening aktif boleh digunakan.
    """
    params: dict = {}
    # Lookup cabang SELALU dikirim (S16): single → primary_branch (lain → 403),
    # all-access → cabang diminta / primary_branch (dulu kosong → nomor/rekening tanpa cabang).
    params['branch_code'] = resolve_branch(request, branch_code)
    downstream = await get_api_python(f'{_AMIL_EXPENSE_BASE}/lookup/bank-account', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@amil_expense_router.get('/lookup/petty-cash-account')
async def lookup_petty_cash_account(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    branch_code: str | None = Query(default=None),
):
    """Proxy lookup rekening kas kecil untuk pengeluaran amil ke api-python."""
    params: dict = {}
    # Lookup cabang SELALU dikirim (S16): single → primary_branch (lain → 403),
    # all-access → cabang diminta / primary_branch (dulu kosong → nomor/rekening tanpa cabang).
    params['branch_code'] = resolve_branch(request, branch_code)
    downstream = await get_api_python(f'{_AMIL_EXPENSE_BASE}/lookup/petty-cash-account', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@amil_expense_router.get('/lookup/gl-account')
async def lookup_gl_account(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    branch_code: str | None = Query(default=None),
    search: str = Query(default=''),
):
    """Proxy lookup GL account beban amil (310301xxx, account_type='X') ke api-python.

    DELTA: account_type='X' (Expense/Beban), bukan 'I' (Income) seperti amil-income.
    """
    params: dict = {}
    if search:
        params['search'] = search
    # Lookup cabang SELALU dikirim (S16): single → primary_branch (lain → 403),
    # all-access → cabang diminta / primary_branch (dulu kosong → nomor/rekening tanpa cabang).
    params['branch_code'] = resolve_branch(request, branch_code)
    downstream = await get_api_python(f'{_AMIL_EXPENSE_BASE}/lookup/gl-account', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@amil_expense_router.get('/lookup/budget')
async def lookup_budget(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    search: str = Query(default=''),
):
    """Proxy lookup budget (kode budget + pemilik) ke api-python."""
    params: dict = {}
    if search:
        params['search'] = search
    downstream = await get_api_python(f'{_AMIL_EXPENSE_BASE}/lookup/budget', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@amil_expense_router.get('/lookup/branches')
async def lookup_branches_expense(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    """Cabang untuk pemilih cabang (all-access); single → hanya primary_branch."""
    return await _amil_branch_options(request)


@amil_expense_router.get('/next-number')
async def next_number(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    branch_code: str | None = Query(default=None),
    payment_type: str = Query(default='K'),
    bank_account_no: str = Query(default=''),
):
    """Get next transaction number (KK-YYYY-branch-cashCode-seq).

    Default payment_type='K' (Kas Kecil) — DELTA vs amil-income default 'B' (Bank).
    """
    params: dict = {'payment_type': payment_type}
    if bank_account_no:
        params['bank_account_no'] = bank_account_no
    # Lookup cabang SELALU dikirim (S16): single → primary_branch (lain → 403),
    # all-access → cabang diminta / primary_branch (dulu kosong → nomor/rekening tanpa cabang).
    params['branch_code'] = resolve_branch(request, branch_code)
    downstream = await get_api_python(f'{_AMIL_EXPENSE_BASE}/next-number', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@amil_expense_router.get('/{transaction_id}')
async def get_amil_expense(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_MENU)),
):
    # api-python: /api/finance/transaction/amil-expense/{id} (`_BASE` lama tanpa /finance → 404).
    downstream = await get_api_python(
        f'/api/finance/transaction/amil-expense/{transaction_id}', params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@amil_expense_router.post('/save-and-submit')
async def create_amil_expense(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    """Create & submit pengeluaran amil via otorisasi save-and-submit."""
    s = _session(request)
    body = await session_json(request, identity=('inputer_id',), force_branch=True)

    url = f"{settings.api_python_base_url}{_AMIL_EXPENSE_BASE}/save-and-submit"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=body)
    return JSONResponse(status_code=resp.status_code, content=resp.json())

# NOTE: no PUT/DELETE — amil expense follows the otorisasi maker-checker lifecycle
# (edits/cancels happen via the Otorisasi page on the submission), mirroring amil-income.
# api-python exposes no update/delete endpoints for this entity.

cash_advance_router = APIRouter(prefix='/api/finance/transaction/cash-advance', tags=['cash-advance'])

_MENU = 'finance.transactions.cash_advance'


def _session(request: Request) -> dict:
    user_id = request.session.get('user_id', '')
    access = request.session.get('branch_access', 'single')
    primary = request.session.get('primary_branch') or ''
    branch = '' if access == 'all' else primary
    return {'user_id': user_id, 'branch': branch}


@cash_advance_router.get('/lookup/employee')
async def lookup_employee(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    search: str = Query(default=''),
    active_only: bool = Query(default=True),
):
    s = _session(request)
    params: dict = {'search': search, 'active_only': str(active_only).lower()}
    if s['branch']:
        params['branch_code'] = s['branch']
    downstream = await get_api_python('/api/transaction/cash-advance/lookup/employee', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@cash_advance_router.get('/lookup/cash-account')
async def lookup_cash_account(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    branch_code: str | None = Query(default=None),
):
    params: dict = {'branch_code': resolve_branch(request, branch_code)}
    downstream = await get_api_python('/api/transaction/cash-advance/lookup/cash-account', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@cash_advance_router.get('/lookup/budget')
async def lookup_budget(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    search: str = Query(default=''),
    actual_date: str = Query(...),
):
    s = _session(request)
    params = {'search': search, 'actual_date': actual_date}
    downstream = await get_api_python('/api/transaction/cash-advance/lookup/budget', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@cash_advance_router.get('/')
async def list_cash_advance(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=200),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    employee_id: str | None = Query(default=None),
    authstatus: str | None = Query(default=None),
):
    s = _session(request)
    params: dict = {'page': page, 'limit': limit}
    if s['branch']:
        params['branch_code'] = s['branch']
    if date_from:
        params['date_from'] = date_from
    if date_to:
        params['date_to'] = date_to
    if employee_id:
        params['employee_id'] = employee_id
    if authstatus:
        params['authstatus'] = authstatus
    downstream = await get_api_python('/api/transaction/cash-advance', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@cash_advance_router.get('/{id}')
async def detail_cash_advance(
    request: Request,
    id: int,
    _: str = Depends(require_menu(_MENU)),
):
    # api-python: /api/transaction/cash-advance/{id} (path lama ber-/finance → 404).
    downstream = await get_api_python(
        f'/api/transaction/cash-advance/{id}', params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# Tanpa slash = path yang dipakai web-vue/E2E (hindari 307 redirect pada POST).
@cash_advance_router.post('', include_in_schema=False)
@cash_advance_router.post('/')
async def create_cash_advance(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    s = _session(request)
    body = await session_json(request)
    params = {'user_id': s['user_id'], 'branch_code': resolve_branch(request, body.get('branch_code'))}
    url = f"{settings.api_python_base_url}/api/transaction/cash-advance"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=body, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())

cash_advance_settlement_router = APIRouter(prefix='/api/finance/transaction/cash-advance-settlement', tags=['cash-advance-settlement'])

_MENU = 'finance.transactions.cash_advance_lpj'


def _session(request: Request) -> dict:
    user_id = request.session.get('user_id', '')
    access = request.session.get('branch_access', 'single')
    primary = request.session.get('primary_branch') or ''
    branch = '' if access == 'all' else primary
    return {'user_id': user_id, 'branch': branch}


_LPJ_BASE = '/api/transaction/cash-advance-settlement'
# Field identitas/cabang yang selalu berasal dari sesi — dibuang dari body & items[].
_LPJ_STRIP = ('branch_code', 'user_id', 'inputer', 'inputer_id', 'created_by', 'updated_by', 'authorizer_id')


async def _lpj_get(path: str, params: dict) -> JSONResponse:
    downstream = await get_api_python(f'{_LPJ_BASE}{path}', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# LPJ tidak lintas cabang: semua lookup dikunci ke resolve_branch (single → primary; all → diminta/primary).
@cash_advance_settlement_router.get('/lookup/open-cash-advance')
async def lookup_open_cash_advance(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    employee_id: str = Query(..., min_length=1, max_length=50),
    branch_code: str | None = Query(default=None, max_length=10),
):
    branch = resolve_branch(request, branch_code)
    return await _lpj_get('/lookup/open-cash-advance', {'employee_id': employee_id, 'branch_code': branch})


@cash_advance_settlement_router.get('/lookup/cash-account')
async def lookup_lpj_cash_account(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    search: str = Query(default='', max_length=100),
    branch_code: str | None = Query(default=None, max_length=10),
):
    branch = resolve_branch(request, branch_code)
    return await _lpj_get('/lookup/cash-account', {'branch_code': branch, 'search': search})


@cash_advance_settlement_router.get('/lookup/fund-product-account')
async def lookup_lpj_fund_product_account(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    cash_account_no: str = Query(..., min_length=1, max_length=50),
    branch_code: str | None = Query(default=None, max_length=10),
):
    branch = resolve_branch(request, branch_code)
    return await _lpj_get('/lookup/fund-product-account', {'cash_account_no': cash_account_no, 'branch_code': branch})


@cash_advance_settlement_router.get('/lookup/dist-product')
async def lookup_lpj_dist_product(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    search: str = Query(default='', max_length=100),
    branch_code: str | None = Query(default=None, max_length=10),
):
    branch = resolve_branch(request, branch_code)
    return await _lpj_get('/lookup/dist-product', {'branch_code': branch, 'search': search})


@cash_advance_settlement_router.get('/lookup/gl-account')
async def lookup_lpj_gl_account(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    search: str = Query(default='', max_length=100),
):
    session_user_id(request)  # GL = master global (tanpa cabang); tetap wajib login
    return await _lpj_get('/lookup/gl-account', {'search': search})


@cash_advance_settlement_router.get('/')
async def list_pengembalian(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=200),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    employee_id: str | None = Query(default=None),
):
    s = _session(request)
    params: dict = {'page': page, 'limit': limit}
    if s['branch']:
        params['branch_code'] = s['branch']
    if date_from:
        params['date_from'] = date_from
    if date_to:
        params['date_to'] = date_to
    if employee_id:
        params['employee_id'] = employee_id
    downstream = await get_api_python('/api/transaction/cash-advance-settlement', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# Tanpa slash = path yang dipakai web-vue/E2E (hindari 307 redirect pada POST).
@cash_advance_settlement_router.post('', include_in_schema=False)
@cash_advance_settlement_router.post('/')
async def create_pengembalian(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    # Identitas & cabang dari sesi (query), bukan body; status 409 (hold guard)/422 diteruskan apa adanya.
    body = await session_json(request, identity=('inputer_id',), force_branch=True)
    params = {'user_id': session_user_id(request), 'branch_code': body.get('branch_code')}
    for key in _LPJ_STRIP:
        body.pop(key, None)
    body.pop('inputer_id', None)
    items = body.get('items')
    if isinstance(items, list):
        for it in items:
            if isinstance(it, dict):
                for key in _LPJ_STRIP + ('inputer_id',):
                    it.pop(key, None)
    url = f"{settings.api_python_base_url}{_LPJ_BASE}"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=body, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


# Fase B — detail & kwitansi. Didaftarkan SETELAH /lookup/* agar tidak tertangkap path param.
@cash_advance_settlement_router.get('/{transaction_id}/receipt')
async def receipt_pengembalian(
    transaction_id: int,
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    params = {**branch_scope(request), 'printed_by': session_user_id(request)}
    return await _lpj_get(f'/{transaction_id}/receipt', params)


@cash_advance_settlement_router.get('/{transaction_id}')
async def detail_pengembalian(
    transaction_id: int,
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    return await _lpj_get(f'/{transaction_id}', branch_scope(request))

inter_account_transfer_router = APIRouter(prefix='/api/finance/transaction/inter-account-transfer', tags=['inter-account-transfer'])

_MENU = 'finance.transactions.fund_transfer'


def _session(request: Request) -> dict:
    user_id = request.session.get('user_id', '')
    access = request.session.get('branch_access', 'single')
    primary = request.session.get('primary_branch') or ''
    branch = '' if access == 'all' else primary
    return {'user_id': user_id, 'branch': branch}


@inter_account_transfer_router.get('/lookup/cash-accounts')
async def lookup_cash_accounts(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    search: str | None = Query(default=None),
):
    s = _session(request)
    params: dict = {}
    if search:
        params['search'] = search
    if s['branch']:
        params['branch_code'] = s['branch']
    downstream = await get_api_python('/api/finance/transaction/inter-account-transfer/lookup/cash-accounts', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@inter_account_transfer_router.get('/')
async def list_transfers(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=200),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
):
    s = _session(request)
    params: dict = {'page': page, 'limit': limit}
    if s['branch']:
        params['branch_code'] = s['branch']
    if date_from:
        params['date_from'] = date_from
    if date_to:
        params['date_to'] = date_to
    downstream = await get_api_python('/api/finance/transaction/inter-account-transfer', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@inter_account_transfer_router.get('/{transaction_id}')
async def get_transfer(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_MENU)),
):
    # api-python: /api/finance/transaction/inter-account-transfer/{id} (path lama → 404).
    downstream = await get_api_python(
        f'/api/finance/transaction/inter-account-transfer/{transaction_id}',
        params=branch_scope(request),
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@inter_account_transfer_router.post('/')
async def create_transfer(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    s = _session(request)
    body = await session_json(request)
    url = f"{settings.api_python_base_url}/api/finance/transaction/inter-account-transfer"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=body, params={
            'user_id': s['user_id'],
            'branch_code': resolve_branch(request, body.get('branch_code')),
        })
    return JSONResponse(status_code=resp.status_code, content=resp.json())

"""BFF router for Transaksi Umum (GT - General Transaction)."""

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import require_menu
from app.services.proxy import get_api_python
from app.shared.config import settings

general_transaction_router = APIRouter(prefix='/api/finance/transaction/general', tags=['general-transaction'])

_MENU = 'finance.transactions.general'


def _session(request: Request) -> dict:
    user_id = request.session.get('user_id', '')
    access = request.session.get('branch_access', 'single')
    primary = request.session.get('primary_branch') or ''
    branch = '' if access == 'all' else primary
    return {'user_id': user_id, 'branch': branch}


@general_transaction_router.get('/')
async def list_general_transaction(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    search: str | None = Query(default=None),
):
    s = _session(request)
    params: dict = {'page': page, 'limit': limit}
    if s['branch']:
        params['branch_code'] = s['branch']
    if date_from:
        params['date_from'] = date_from
    if date_to:
        params['date_to'] = date_to
    if search:
        params['search'] = search

    downstream = await get_api_python('/api/transaction/general', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@general_transaction_router.get('/lookup/cash-bank')
async def lookup_cash_bank(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    search: str = Query(default=''),
):
    """Proxy lookup rekening kas/bank ke api-python."""
    s = _session(request)
    params: dict = {}
    if search:
        params['search'] = search
    if s['branch']:
        params['branch_code'] = s['branch']
    downstream = await get_api_python('/api/transaction/general/lookup/cash-bank', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@general_transaction_router.get('/lookup/product')
async def lookup_product(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    search: str = Query(default=''),
    fund_entity: int = Query(default=0),
):
    """Proxy lookup product penghimpunan ke api-python."""
    s = _session(request)
    params: dict = {}
    if search:
        params['search'] = search
    if fund_entity:
        params['fund_entity'] = fund_entity
    if s['branch']:
        params['branch_code'] = s['branch']
    downstream = await get_api_python('/api/transaction/general/lookup/product', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@general_transaction_router.get('/lookup/distribution')
async def lookup_distribution(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    search: str = Query(default=''),
):
    """Proxy lookup program distribution ke api-python."""
    params: dict = {}
    if search:
        params['search'] = search
    downstream = await get_api_python('/api/transaction/general/lookup/distribution', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@general_transaction_router.get('/lookup/donor')
async def lookup_donor(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
    search: str = Query(default=''),
):
    """Proxy lookup donor ke api-python (S1: single-branch → donatur cabangnya)."""
    params: dict = {**branch_scope(request)}
    if search:
        params['search'] = search
    downstream = await get_api_python('/api/transaction/general/lookup/donor', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@general_transaction_router.get('/{transaction_id}')
async def get_general_transaction(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_MENU)),
):
    downstream = await get_api_python(
        f'/api/transaction/general/{transaction_id}', params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@general_transaction_router.post('/')
async def create_general_transaction(
    request: Request,
    _: str = Depends(require_menu(_MENU)),
):
    s = _session(request)
    body = await session_json(request, identity=('inputer_id',), force_branch=True)

    url = f"{settings.api_python_base_url}/api/transaction/general"
    async with internal_client(timeout=30.0) as client:
        resp = await client.post(url, json=body)
    return JSONResponse(status_code=resp.status_code, content=resp.json())

receivable_router = APIRouter(prefix='/api/finance/transaction/receivable', tags=['receivable'])

_RECEIVABLE_MENU = 'finance.transactions.receivable'
_RECEIVABLE_EXTERNAL_DEBTORS_MENU = 'finance.receivable.external_debtors'
_RECEIVABLE_BASE = '/api/transaction/receivable'


def _session(request: Request) -> dict:
    """Resolve user_id, branch dari session berdasarkan access type."""
    user_id = request.session.get('user_id', '')
    access = request.session.get('branch_access', 'single')
    primary = request.session.get('primary_branch') or ''
    branch = '' if access == 'all' else primary
    return {'user_id': user_id, 'branch': branch}


def _resolve_receivable_branch(request: Request, branch_code: str | None = None) -> str:
    """Enforce single-branch restriction for non-'all' users, otherwise allow optional filter."""
    if request.session.get('branch_access', 'single') == 'all':
        return (branch_code or '').strip()
    return request.session.get('primary_branch') or ''


async def _forward_receivable_write(
    request: Request,
    method: str,
    path: str,
    params: dict | None = None,
) -> JSONResponse:
    """Inject session inputer_id and branch_code into body and forward write to api-python."""
    # Identitas & branch dari session: single-access dikunci ke primary_branch
    # (branch lain → 403 BRANCH_DENIED); all-access boleh memilih branch.
    body = await session_json(request, identity=('inputer_id',), force_branch=True)
    url = f"{settings.api_python_base_url}{path}"
    async with internal_client(timeout=30.0) as client:
        resp = await client.request(method, url, json=body, params=params)
    return JSONResponse(status_code=resp.status_code, content=resp.json())


@receivable_router.get('')
@receivable_router.get('/', include_in_schema=False)
async def list_receivable(
    request: Request,
    _: str = Depends(require_menu(_RECEIVABLE_MENU)),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=200),
    transaction_type: str | None = Query(default=None),
    debtor_type: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    branch_code: str | None = Query(default=None),
):
    """List piutang dengan filter dan pagination."""
    params: dict = {'page': page, 'limit': limit}
    resolved_branch = _resolve_receivable_branch(request, branch_code)
    if resolved_branch:
        params['branch_code'] = resolved_branch
    if transaction_type:
        params['transaction_type'] = transaction_type
    if debtor_type:
        params['debtor_type'] = debtor_type
    if date_from:
        params['date_from'] = date_from
    if date_to:
        params['date_to'] = date_to

    downstream = await get_api_python(_RECEIVABLE_BASE, params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@receivable_router.post('')
@receivable_router.post('/', include_in_schema=False)
async def create_receivable(
    request: Request,
    _: str = Depends(require_menu(_RECEIVABLE_MENU)),
):
    """Create piutang (pinjam/bayar) via otorisasi save-and-submit."""
    return await _forward_receivable_write(request, 'POST', _RECEIVABLE_BASE)


@receivable_router.get('/debtors')
@receivable_router.get('/debtor/', include_in_schema=False)
async def lookup_debtor(
    request: Request,
    _: str = Depends(require_menu(_RECEIVABLE_MENU)),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    branch_code: str | None = Query(default=None),
):
    """Lookup debtor (karyawan + eksternal) untuk form selection."""
    params: dict = {'limit': limit}
    resolved_branch = _resolve_receivable_branch(request, branch_code)
    if resolved_branch:
        params['branch_code'] = resolved_branch
    if q:
        params['q'] = q

    downstream = await get_api_python(f'{_RECEIVABLE_BASE}/debtors', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@receivable_router.get('/external-debtors')
@receivable_router.get('/debtor-external/', include_in_schema=False)
async def list_debtor_external(
    request: Request,
    _: str = Depends(require_menu(_RECEIVABLE_EXTERNAL_DEBTORS_MENU)),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=200),
    branch_code: str | None = Query(default=None),
):
    """List debtor eksternal dengan pagination."""
    params: dict = {'page': page, 'limit': limit}
    resolved_branch = _resolve_receivable_branch(request, branch_code)
    if resolved_branch:
        params['branch_code'] = resolved_branch
    if q:
        params['q'] = q

    downstream = await get_api_python(f'{_RECEIVABLE_BASE}/external-debtors', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@receivable_router.get('/cash-accounts')
async def lookup_cash_accounts(
    request: Request,
    _: str = Depends(require_menu(_RECEIVABLE_MENU)),
    q: str | None = Query(default=None),
    branch_code: str | None = Query(default=None),
):
    """Lookup rekening kas/bank aktif untuk transaksi piutang."""
    params: dict = {}
    resolved_branch = _resolve_receivable_branch(request, branch_code)
    if resolved_branch:
        params['branch_code'] = resolved_branch
    if q:
        params['q'] = q

    downstream = await get_api_python(f'{_RECEIVABLE_BASE}/cash-accounts', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@receivable_router.get('/gl-accounts')
async def lookup_gl_accounts(
    _: str = Depends(require_menu(_RECEIVABLE_MENU)),
    q: str | None = Query(default=None),
):
    """Lookup rekening GL detail untuk transaksi piutang."""
    params: dict = {}
    if q:
        params['q'] = q

    downstream = await get_api_python(f'{_RECEIVABLE_BASE}/gl-accounts', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@receivable_router.get('/{transaction_id}')
async def get_receivable(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_RECEIVABLE_MENU)),
):
    """Get detail transaksi piutang berdasarkan transaction_id (cabang lain → 404)."""
    downstream = await get_api_python(
        f'{_RECEIVABLE_BASE}/{transaction_id}', params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@receivable_router.put('/{transaction_id}')
async def update_receivable(
    request: Request,
    transaction_id: int,
    _: str = Depends(require_menu(_RECEIVABLE_MENU)),
):
    """Update piutang (cancel old + create new via otorisasi). Cabang lain → 404."""
    return await _forward_receivable_write(
        request, 'PUT', f'{_RECEIVABLE_BASE}/{transaction_id}', params=branch_scope(request) or None
    )