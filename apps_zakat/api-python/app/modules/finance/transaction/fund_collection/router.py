"""FastAPI router for Penghimpunan Dana (Fund Collection)."""
from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.shared.response import err, ok
from app.shared.scope import ScopeBranch
from .schema import PenghimpunanCreate
from . import service

router = APIRouter(prefix='/finance/transaction/fund-collection', tags=['fund-collection'])


@router.get('/lookup/account')
async def lookup_account(branch_code: str = Query(default=''), search: str = Query(default='')):
    rows = await service.lookup_account(branch_code=branch_code, search=search)
    return ok({'rows': rows})


@router.get('/lookup/product')
async def lookup_product(branch_code: str = Query(default=''), search: str = Query(default='')):
    rows = await service.lookup_product(branch_code=branch_code, search=search)
    return ok({'rows': rows})


@router.get('/lookup/donor')
async def lookup_donor(search: str = Query(default=''), scope_branch: ScopeBranch = None):
    """Cari donatur untuk form penghimpunan.

    S1: `scope_branch` (diisi BFF untuk user single-branch) → hanya donatur cabang itu.
    Respons berupa list datar (FE `FundCollectionCreateView` memakai `DonorOption[]`).
    """
    rows = await service.lookup_donor(search=search, scope_branch=scope_branch)
    return ok(rows)


@router.get('')
async def list_fund_collection(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    branch_code: str = Query(default=''),
    date_from: str = Query(default=''),
    date_to: str = Query(default=''),
):
    rows, total = await service.list_fund_collection(
        branch_code=branch_code, page=page, limit=limit,
        date_from=date_from, date_to=date_to,
    )
    return ok({
        'rows': rows,
        'pagination': {'page': page, 'limit': limit, 'total': total,
                       'total_pages': -(-total // limit) if total else 0},
    })


@router.get('/{transaction_id}')
async def get_fund_collection(transaction_id: int):
    row = await service.get_fund_collection(transaction_id)
    if not row:
        return JSONResponse(status_code=404,
                            content=err('NOT_FOUND', f'Transaksi penghimpunan {transaction_id} tidak ditemukan'))
    return ok(row)


@router.post('/save-and-submit')
async def create_fund_collection(
    body: PenghimpunanCreate,
    user_id: str = Query(...),
    branch_code: str = Query(...),
):
    result = await service.create_fund_collection(body, user_id, branch_code)
    return ok(result)
