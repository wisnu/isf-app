"""FastAPI router for Penghimpunan Dana (Fund Collection).

Lookup rekening/produk, list, detail, dan create SD001 dilayani router
`upload/collection` (`/api/finance/fund-collection/...`) — BFF memanggil ke sana.
Route lama `lookup/account`, `lookup/product`, list `''` dan `/{id}` di sini memanggil
fungsi service yang tidak ada (selalu 500) dan sudah dihapus.
"""
from __future__ import annotations

from fastapi import APIRouter, Query

from app.shared.response import ok
from app.shared.scope import ScopeBranch
from . import service

router = APIRouter(prefix='/finance/transaction/fund-collection', tags=['fund-collection'])


@router.get('/lookup/donor')
async def lookup_donor(search: str = Query(default=''), scope_branch: ScopeBranch = None):
    """Cari donatur untuk form penghimpunan.

    S1: `scope_branch` (diisi BFF untuk user single-branch) → hanya donatur cabang itu.
    Respons berupa list datar (FE `FundCollectionCreateView` memakai `DonorOption[]`).
    """
    rows = await service.lookup_donor(search=search, scope_branch=scope_branch)
    return ok(rows)


# POST `/save-and-submit` (posting langsung tanpa maker-checker, walau namanya "save-and-submit")
# DIHAPUS (SECURITY): create penghimpunan hanya lewat
# `/api/finance/monitoring/authorization/save-and-submit/` → dispatcher `penghimpunan`.
