from __future__ import annotations

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.responses import JSONResponse, Response
from app.services.auth import require_menu
from app.services.session_ctx import branch_scope, session_json
from app.services.proxy import get_api_python, post_multipart_api_python
from app.services.upload import EXCEL_EXT, read_upload
from app.shared.config import settings
from app.shared.response import err
import httpx
from app.services.proxy import internal_client  # S7: header X-Internal-Token

upload_collection_router = APIRouter(prefix='/api/finance', tags=['transaction'])

_UPLOAD_MENU = 'finance.upload.collection'
_APPROVE_MENU = 'finance.upload.collection.approve'
_XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def _branch_for_session(request: Request) -> str:
    access = request.session.get('branch_access', 'single')
    primary = request.session.get('primary_branch') or ''
    return '' if access == 'all' else primary


@upload_collection_router.post('/upload/fund-collection/parse')
async def parse(
    request: Request,
    _: str = Depends(require_menu(_UPLOAD_MENU, action='view')),  # preview, tanpa simpan
    file: UploadFile = File(...),
):
    branch_code = _branch_for_session(request)
    data = await read_upload(file, allowed_ext=EXCEL_EXT)
    downstream = await post_multipart_api_python(
        '/api/finance/upload/fund-collection/parse',
        data={'branch_code': branch_code},
        file_content=data,
        filename=file.filename or 'upload',
        content_type=file.content_type or 'application/octet-stream',
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@upload_collection_router.post('/upload/fund-collection/draft')
async def draft(
    request: Request,
    _: str = Depends(require_menu(_UPLOAD_MENU)),
    file: UploadFile = File(...),
):
    user_id = request.session.get('user_id', '')
    branch_code = _branch_for_session(request)
    data = await read_upload(file, allowed_ext=EXCEL_EXT)
    downstream = await post_multipart_api_python(
        '/api/finance/upload/fund-collection/draft',
        data={'branch_code': branch_code, 'upload_user': user_id},
        file_content=data,
        filename=file.filename or 'upload',
        content_type=file.content_type or 'application/octet-stream',
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@upload_collection_router.get('/upload/fund-collection/template')
async def template(
    request: Request,
    _: str = Depends(require_menu(_UPLOAD_MENU)),
):
    downstream = await get_api_python('/api/finance/upload/fund-collection/template')
    if downstream.status_code != 200:
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())
    return Response(
        content=downstream.content,
        media_type=_XLSX_MIME,
        headers={'Content-Disposition': 'attachment; filename="template-upload-penghimpunan.xlsx"'},
    )


@upload_collection_router.get('/upload/fund-collection/batches')
async def batches(
    request: Request,
    _: str = Depends(require_menu(_APPROVE_MENU)),
    begin: str | None = Query(default=None),
    end: str | None = Query(default=None),
    status: str | None = Query(default=None),
):
    # M3: teruskan scope_branch (user single-branch) ke api-python.
    params: dict = {**branch_scope(request)}
    if begin:
        params['begin'] = begin
    if end:
        params['end'] = end
    if status:
        params['status'] = status
    downstream = await get_api_python('/api/finance/upload/fund-collection/batches', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@upload_collection_router.get('/upload/fund-collection/batches/{batch_id}')
async def batch_detail(
    request: Request,
    batch_id: int,
    _: str = Depends(require_menu(_APPROVE_MENU)),
):
    downstream = await get_api_python(
        f'/api/finance/upload/fund-collection/batches/{batch_id}', params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@upload_collection_router.post('/upload/fund-collection/batches/{batch_id}/approve')
async def approve(
    request: Request,
    batch_id: int,
    _: str = Depends(require_menu(_APPROVE_MENU, action='edit')),
):
    user_id = request.session.get('user_id', '')
    branch_code = _branch_for_session(request)
    url = f"{settings.api_python_base_url}/api/finance/upload/fund-collection/batches/{batch_id}/approve"
    async with internal_client(timeout=60.0) as client:
        downstream = await client.post(url, json={
            'authorized_user': user_id,
            'branch_code': branch_code,
            'inputer': user_id,
        }, params=branch_scope(request))
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())

hc_zis_router = APIRouter(prefix='/api/finance', tags=['transaction-hc-zis'])

_MENU_UPLOAD = 'finance.upload.zis_routine'
_MENU_LIST = 'finance.upload.zis_routine_list'


def _branch_for_session(request: Request) -> str:
    """Resolve branch_code dari session berdasarkan access type."""
    access = request.session.get('branch_access', 'single')
    primary = request.session.get('primary_branch') or ''
    return '' if access == 'all' else primary


@hc_zis_router.post('/upload/hc-zis/parse')
async def parse_hc_zis(
    request: Request,
    _: str = Depends(require_menu(_MENU_UPLOAD, action='view')),  # preview, tanpa simpan
    file: UploadFile = File(...),
    tanggal_transaksi: str = Query(...),
):
    """Parse file HC ZIS ke preview rows (validasi, ekstrak data tanpa simpan)."""
    branch_code = _branch_for_session(request)
    data = await read_upload(file, allowed_ext=EXCEL_EXT, excel_any_format=True)
    downstream = await post_multipart_api_python(
        '/api/finance/upload/hc-zis/parse',
        params={'tanggal_transaksi': tanggal_transaksi, 'branch_code': branch_code},
        data={},
        file_content=data,
        filename=file.filename or 'upload.xlsx',
        content_type=file.content_type or 'application/octet-stream',
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@hc_zis_router.post('/upload/hc-zis/submit')
async def submit_hc_zis(
    request: Request,
    _: str = Depends(require_menu(_MENU_UPLOAD)),
):
    """Submit parsed HC ZIS data: simpan batch + rows ke database."""
    user_id = request.session.get('user_id', '')
    branch_code = _branch_for_session(request)
    body = await session_json(request)

    url = f"{settings.api_python_base_url}/api/finance/upload/hc-zis/submit"
    async with internal_client(timeout=30.0) as client:
        downstream = await client.post(
            url,
            json=body,
            params={'user_id': user_id, 'branch_code': branch_code}
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@hc_zis_router.get('/upload/hc-zis/batches')
async def list_hc_zis_batches(
    request: Request,
    _: str = Depends(require_menu(_MENU_LIST)),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    batch_period_desc: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
):
    """List upload batches HC ZIS dengan filter dan pagination."""
    branch_code = _branch_for_session(request)
    params = {
        'page': page,
        'limit': limit,
        'branch_code': branch_code,
    }
    if batch_period_desc:
        params['batch_period_desc'] = batch_period_desc
    if date_from:
        params['date_from'] = date_from
    if date_to:
        params['date_to'] = date_to

    downstream = await get_api_python('/api/finance/upload/hc-zis/batches', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@hc_zis_router.get('/upload/hc-zis/batches/{batch_id}')
async def get_hc_zis_batch(
    request: Request,
    batch_id: int,
    _: str = Depends(require_menu(_MENU_LIST)),
):
    """Ambil detail batch HC ZIS + rows."""
    downstream = await get_api_python(
        f'/api/finance/upload/hc-zis/batches/{batch_id}', params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@hc_zis_router.put('/upload/hc-zis/batches/{batch_id}/date')
async def update_hc_zis_batch_date(
    request: Request,
    batch_id: int,
    _: str = Depends(require_menu(_MENU_LIST)),
):
    """Update tanggal_transaksi untuk batch HC ZIS (hanya status DRAFT/REJECTED)."""
    user_id = request.session.get('user_id', '')
    branch_code = _branch_for_session(request)
    body = await session_json(request)

    url = f"{settings.api_python_base_url}/api/finance/upload/hc-zis/batches/{batch_id}/date"
    async with internal_client(timeout=30.0) as client:
        downstream = await client.put(
            url,
            json=body,
            params={**branch_scope(request), 'user_id': user_id, 'branch_code': branch_code}
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@hc_zis_router.delete('/upload/hc-zis/batches/{batch_id}')
async def delete_hc_zis_batch(
    request: Request,
    batch_id: int,
    _: str = Depends(require_menu(_MENU_LIST)),
):
    """Hapus batch HC ZIS (hanya status DRAFT)."""
    user_id = request.session.get('user_id', '')
    branch_code = _branch_for_session(request)

    url = f"{settings.api_python_base_url}/api/finance/upload/hc-zis/batches/{batch_id}"
    async with internal_client(timeout=30.0) as client:
        downstream = await client.delete(
            url,
            params={**branch_scope(request), 'user_id': user_id, 'branch_code': branch_code}
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── Upload ZIS Multi Bank (fFundCollectionUploadMulti) ────────────────────────

zis_multi_bank_router = APIRouter(
    prefix='/api/finance/upload/zis-multi-bank',
    tags=['upload-zis-multi-bank'],
)

_ZMB_UPLOAD_MENU = 'finance.upload.zis_multi_bank'
_ZMB_LIST_MENU = 'finance.upload.zis_multi_bank_list'


@zis_multi_bank_router.get('/template')
async def zmb_template(
    request: Request,
    _: str = Depends(require_menu(_ZMB_UPLOAD_MENU)),
):
    downstream = await get_api_python('/api/finance/upload/zis-multi-bank/template')
    if downstream.status_code != 200:
        return JSONResponse(status_code=downstream.status_code, content=downstream.json())
    return Response(
        content=downstream.content,
        media_type=_XLSX_MIME,
        headers={
            'Content-Disposition': 'attachment; filename="template-upload-zis-multi-bank.xlsx"'
        },
    )


@zis_multi_bank_router.post('/parse')
async def zmb_parse(
    request: Request,
    _: str = Depends(require_menu(_ZMB_UPLOAD_MENU, action="view")),
    file: UploadFile = File(...),
):
    data = await read_upload(file, allowed_ext=EXCEL_EXT, excel_any_format=True)
    downstream = await post_multipart_api_python(
        '/api/finance/upload/zis-multi-bank/parse',
        data={},
        file_content=data,
        filename=file.filename or 'upload.xlsx',
        content_type=file.content_type or 'application/octet-stream',
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@zis_multi_bank_router.post('/submit')
async def zmb_submit(
    request: Request,
    _: str = Depends(require_menu(_ZMB_UPLOAD_MENU)),
):
    user_id = request.session.get('user_id', '')
    branch_code = _branch_for_session(request)
    body = await request.json()

    url = f"{settings.api_python_base_url}/api/finance/upload/zis-multi-bank/submit"
    async with internal_client(timeout=30.0) as client:
        downstream = await client.post(
            url,
            json=body,
            params={'user_id': user_id, 'branch_code': branch_code},
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@zis_multi_bank_router.get('/batches')
async def zmb_list_batches(
    request: Request,
    _: str = Depends(require_menu(_ZMB_LIST_MENU)),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    begin: str | None = Query(default=None),
    end: str | None = Query(default=None),
    search: str = Query(default=''),
):
    branch_code = _branch_for_session(request)
    params: dict = {
        'page': page,
        'limit': limit,
        'branch_code': branch_code,
    }
    if begin:
        params['begin'] = begin
    if end:
        params['end'] = end
    if search:
        params['search'] = search
    downstream = await get_api_python(
        '/api/finance/upload/zis-multi-bank/batches',
        params=params,
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@zis_multi_bank_router.get('/batches/{batch_id}')
async def zmb_get_batch_detail(
    request: Request,
    batch_id: int,
    _: str = Depends(require_menu(_ZMB_LIST_MENU)),
):
    downstream = await get_api_python(
        f'/api/finance/upload/zis-multi-bank/batches/{batch_id}', params=branch_scope(request)
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@zis_multi_bank_router.delete('/batches/{batch_id}')
async def zmb_delete_batch(
    request: Request,
    batch_id: int,
    _: str = Depends(require_menu(_ZMB_LIST_MENU)),
):
    user_id = request.session.get('user_id', '')
    branch_code = _branch_for_session(request)
    url = f"{settings.api_python_base_url}/api/finance/upload/zis-multi-bank/batches/{batch_id}"
    async with internal_client(timeout=30.0) as client:
        downstream = await client.delete(
            url,
            params={**branch_scope(request), 'user_id': user_id, 'branch_code': branch_code},
        )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())
