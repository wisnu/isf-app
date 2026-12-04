from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.modules.fundraising.collection_target import service
from app.shared.db import ping
from app.shared.response import err, ok

# Tidak ada endpoint tulis langsung: ubah target hanya lewat otorisasi
# (save-and-submit entity `collection_target`, dispatcher di authorization.py).
router = APIRouter(prefix='/fundraising/collection-targets', tags=['fundraising-collection-target'])


@router.get('/periods')
async def get_periods():
    if not await ping():
        return JSONResponse(status_code=503, content=err('DB_UNAVAILABLE', 'Database not ready'))
    rows = await service.list_periods()
    return ok({'data': [r.model_dump() for r in rows]})


@router.get('/periods/{period_id}')
async def get_period(period_id: int):
    if not await ping():
        return JSONResponse(status_code=503, content=err('DB_UNAVAILABLE', 'Database not ready'))
    detail = await service.get_period_detail(period_id)
    if detail is None:
        return JSONResponse(status_code=404, content=err('NOT_FOUND', 'Periode target tidak ditemukan'))
    return ok({'data': detail.model_dump()})
