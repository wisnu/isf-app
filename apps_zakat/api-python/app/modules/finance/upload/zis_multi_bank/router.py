from __future__ import annotations

from fastapi import APIRouter, File, Query, UploadFile
from fastapi.responses import JSONResponse, Response

from app.shared.response import err, ok
from app.shared.errors import safe_error
from app.shared.scope import ScopeBranch

from . import service
from .schema import SubmitRequest
from .template import build_template

router = APIRouter(
    prefix='/finance/upload/zis-multi-bank',
    tags=['upload-zis-multi-bank'],
)

_XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


@router.get('/template')
async def download_template():
    xlsx = build_template()
    return Response(
        content=xlsx,
        media_type=_XLSX_MIME,
        headers={
            'Content-Disposition': 'attachment; filename="template-upload-zis-multi-bank.xlsx"'
        },
    )


@router.post('/parse')
async def parse_upload(file: UploadFile = File(...)):
    filename = file.filename or 'upload'
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext not in ('xls', 'xlsx'):
        return JSONResponse(
            status_code=422,
            content=err('INVALID_FORMAT', 'Hanya file .xls dan .xlsx yang diterima'),
        )
    data = await file.read()
    try:
        res = await service.parse_upload(filename, data)
        return ok(res.model_dump())
    except ValueError as exc:
        return JSONResponse(status_code=400, content=err('PARSE_ERROR', safe_error(exc)))
    except Exception as exc:
        return JSONResponse(status_code=500, content=err('SERVER_ERROR', safe_error(exc)))


@router.post('/submit')
async def submit_upload(
    req: SubmitRequest,
    user_id: str = Query(default=''),
    branch_code: str = Query(default=''),
):
    try:
        res = await service.submit_upload(req, user_id, branch_code)
        return ok({
            'submission_id': res.get('submission_id') or res.get('id'),
            'status': res.get('status', 'PENDING'),
            'kode_entri': 'TRANS046',
            'entity_type': 'zis_multi_bank_upload',
        })
    except service.RowValidationError as exc:
        return JSONResponse(status_code=422, content=err('VALIDATION_ERROR', safe_error(exc)))
    except ValueError as exc:
        return JSONResponse(status_code=400, content=err('SUBMIT_ERROR', safe_error(exc)))


@router.get('/batches')
async def list_batches(
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=100),
    begin: str | None = Query(default=None),
    end: str | None = Query(default=None),
    search: str = Query(default=''),
    branch_code: str = Query(default=''),
):
    rows, total = await service.list_batches(
        page=page,
        limit=limit,
        begin=begin,
        end=end,
        search=search,
        branch_code=branch_code,
    )
    return ok({
        'rows': [r.model_dump() for r in rows],
        'pagination': {
            'page': page,
            'limit': limit,
            'total': total,
            'total_pages': -(-total // limit) if total else 0,
        },
    })


@router.get('/batches/{batch_id}')
async def get_batch_detail(batch_id: int, scope_branch: ScopeBranch = None):
    detail = await service.get_batch_detail(batch_id, scope_branch=scope_branch)
    if not detail:
        return JSONResponse(
            status_code=404,
            content=err('NOT_FOUND', f'Batch {batch_id} tidak ditemukan'),
        )
    return ok(detail.model_dump())


@router.delete('/batches/{batch_id}')
async def delete_batch(
    batch_id: int,
    user_id: str = Query(default=''),
    branch_code: str = Query(default=''),
    scope_branch: ScopeBranch = None,
):
    try:
        res = await service.submit_delete(batch_id, user_id, branch_code, scope_branch=scope_branch)
        return ok({
            'submission_id': res.get('submission_id') or res.get('id'),
            'status': res.get('status', 'PENDING'),
            'kode_entri': 'TRANS047',
            'entity_type': 'zis_multi_bank_delete',
        })
    except LookupError as exc:
        return JSONResponse(status_code=404, content=err('NOT_FOUND', safe_error(exc)))
    except ValueError as exc:
        return JSONResponse(status_code=409, content=err('DELETE_CONFLICT', safe_error(exc)))
