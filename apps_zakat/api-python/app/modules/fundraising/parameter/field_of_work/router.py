from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.fundraising.parameter.common import ParameterError, error_response, not_found
from app.modules.fundraising.parameter.field_of_work.schema import FieldOfWorkBody
from app.modules.fundraising.parameter.field_of_work.service import (
    create_field_of_work,
    delete_field_of_work,
    get_field_of_work,
    list_field_of_work,
    update_field_of_work,
)
from app.shared.db import ping
from app.shared.response import err, ok

router = APIRouter(prefix='/fundraising/parameter/field-of-work', tags=['fundraising-parameter'])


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
    result = await list_field_of_work(search, page, page_size)
    return ok(result.model_dump())


@router.get('/{field_of_work_id}')
async def get_endpoint(field_of_work_id: int):
    if not await ping():
        return _unavailable()
    row = await get_field_of_work(field_of_work_id)
    if row is None:
        return error_response(not_found('Bidang pekerjaan tidak ditemukan'))
    return ok(row.model_dump())


@router.post('', status_code=201)
async def create_endpoint(body: FieldOfWorkBody):
    if not await ping():
        return _unavailable()
    try:
        return ok({'field_of_work_id': await create_field_of_work(body), 'name': body.name})
    except ParameterError as e:
        return error_response(e)


@router.put('/{field_of_work_id}')
async def update_endpoint(field_of_work_id: int, body: FieldOfWorkBody):
    if not await ping():
        return _unavailable()
    try:
        await update_field_of_work(field_of_work_id, body)
        return ok({'field_of_work_id': field_of_work_id, 'name': body.name})
    except ParameterError as e:
        return error_response(e)


@router.delete('/{field_of_work_id}')
async def delete_endpoint(field_of_work_id: int):
    if not await ping():
        return _unavailable()
    try:
        await delete_field_of_work(field_of_work_id)
        return ok({'field_of_work_id': field_of_work_id})
    except ParameterError as e:
        return error_response(e)
