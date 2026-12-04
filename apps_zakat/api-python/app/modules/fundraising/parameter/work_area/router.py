from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.fundraising.parameter.common import ParameterError, error_response, not_found
from app.modules.fundraising.parameter.work_area.schema import WorkAreaBody
from app.modules.fundraising.parameter.work_area.service import (
    create_work_area,
    delete_work_area,
    get_work_area,
    list_work_areas,
    update_work_area,
)
from app.shared.db import ping
from app.shared.response import err, ok

router = APIRouter(prefix='/fundraising/parameter/work-areas', tags=['fundraising-parameter'])


def _unavailable() -> JSONResponse:
    return JSONResponse(status_code=503, content=err('DB_UNAVAILABLE', 'Database not ready'))


@router.get('')
async def list_endpoint(
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    if not await ping():
        return _unavailable()
    result = await list_work_areas(search, page, page_size)
    return ok(result.model_dump())


@router.get('/{work_area_id}')
async def get_endpoint(work_area_id: int):
    if not await ping():
        return _unavailable()
    row = await get_work_area(work_area_id)
    if row is None:
        return error_response(not_found('Kantor wilayah tidak ditemukan'))
    return ok(row.model_dump())


@router.post('', status_code=201)
async def create_endpoint(body: WorkAreaBody):
    if not await ping():
        return _unavailable()
    try:
        return ok({'work_area_id': await create_work_area(body), 'name': body.name})
    except ParameterError as e:
        return error_response(e)


@router.put('/{work_area_id}')
async def update_endpoint(work_area_id: int, body: WorkAreaBody):
    if not await ping():
        return _unavailable()
    try:
        await update_work_area(work_area_id, body)
        return ok({'work_area_id': work_area_id, 'name': body.name})
    except ParameterError as e:
        return error_response(e)


@router.delete('/{work_area_id}')
async def delete_endpoint(work_area_id: int):
    if not await ping():
        return _unavailable()
    try:
        await delete_work_area(work_area_id)
        return ok({'work_area_id': work_area_id})
    except ParameterError as e:
        return error_response(e)
