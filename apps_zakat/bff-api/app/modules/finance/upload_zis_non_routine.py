"""Upload ZIS Non Rutin (mutasi rekening koran per bank) — proxy BFF → api-python.

Kontrak: docs/todos/2026-12-18-001-upload-zis-non-routine/specs.md (Endpoint Contract).

Aturan:
- `user_id` & `branch_code` SELALU dari session (query ke api-python), tidak pernah dari body/query client.
- `branch_code` posting = `primary_branch` (A7) — BUKAN '' untuk akses 'all' dan tanpa fallback '001'.
- Scope baca/ubah by-id & list via `branch_scope` (single → `scope_branch`).
- Action eksplisit per endpoint (hapus benar-benar dipaksakan di DELETE).
"""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse

from app.services.auth import AppHTTPError, require_menu
from app.services.proxy import get_api_python, post_api_python, post_multipart_api_python
from app.services.session_ctx import branch_scope, session_user_id
from app.services.upload import read_upload
from app.shared.response import err

zis_non_routine_router = APIRouter(
    prefix='/api/finance/upload/zis-non-routine',
    tags=['upload-zis-non-routine'],
)

_ZNR_UPLOAD_MENU = 'finance.upload.zis_non_routine'
_ZNR_LIST_MENU = 'finance.upload.zis_non_routine_list'
_BASE = '/api/finance/upload/zis-non-routine'

# Ekstensi mutasi bank mentah: Mandiri xls/xlsx, BSI xls/xlsx/csv (K1/K1a).
# Kecocokan ekstensi per bank divalidasi api-python (bank dideteksi server-side).
ZNR_EXT: frozenset[str] = frozenset({'xls', 'xlsx', 'csv'})

_MAX_ACCOUNT_NO = 50

# Field yang tidak boleh datang dari client: identitas/cabang (ditimpa session) dan
# nilai turunan server (is_valid/total dihitung ulang di api-python).
_STRIP_BODY_KEYS = frozenset({
    'user_id', 'inputer_id', 'inputer', 'upload_user', 'created_by', 'updated_by',
    'authorizer_id', 'authorized_user', 'approved_by', 'submitted_by', 'posted_by',
    'branch_code', 'scope_branch', 'total_amount',
})


def _posting_branch(request: Request) -> str:
    """Cabang posting = primary_branch session (A7). Kosong → 403 (tanpa fallback '001')."""
    session_user_id(request)
    primary = (request.session.get('primary_branch') or '').strip()
    if not primary:
        raise AppHTTPError(403, err('BRANCH_DENIED', 'User tidak memiliki cabang utama'))
    return primary


def _actor_params(request: Request) -> dict[str, str]:
    return {
        **branch_scope(request),
        'user_id': session_user_id(request),
        'branch_code': _posting_branch(request),
    }


def _account_no(value: str) -> str:
    v = (value or '').strip()
    if not v or len(v) > _MAX_ACCOUNT_NO:
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'account_no wajib diisi'))
    return v


def _relay(downstream) -> JSONResponse:
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@zis_non_routine_router.get('/banks')
async def znr_banks(
    request: Request,
    _: str = Depends(require_menu(_ZNR_UPLOAD_MENU, action='view')),
):
    downstream = await get_api_python(f'{_BASE}/banks', params=branch_scope(request))
    return _relay(downstream)


@zis_non_routine_router.get('/banks/{account_no}/defaults')
async def znr_bank_defaults(
    account_no: str,
    request: Request,
    _: str = Depends(require_menu(_ZNR_UPLOAD_MENU, action='view')),
):
    acc = _account_no(account_no)
    downstream = await get_api_python(
        f'{_BASE}/banks/{quote(acc, safe="")}/defaults',
        params={**branch_scope(request), 'branch_code': _posting_branch(request)},
    )
    return _relay(downstream)


@zis_non_routine_router.post('/parse')
async def znr_parse(
    request: Request,
    _: str = Depends(require_menu(_ZNR_UPLOAD_MENU, action='view')),  # preview, tidak menyimpan
    account_no: str = Form(...),
    file: UploadFile = File(...),
):
    acc = _account_no(account_no)
    params = _actor_params(request)
    data = await read_upload(file, allowed_ext=ZNR_EXT)
    downstream = await post_multipart_api_python(
        f'{_BASE}/parse',
        data={'account_no': acc},
        file_content=data,
        filename=file.filename or 'upload',
        content_type=file.content_type or 'application/octet-stream',
        params=params,
    )
    return _relay(downstream)


@zis_non_routine_router.post('/submit')
async def znr_submit(
    request: Request,
    _: str = Depends(require_menu(_ZNR_UPLOAD_MENU, action='tambah')),
):
    params = _actor_params(request)
    try:
        body = await request.json()
    except ValueError:
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'Body JSON tidak valid'))
    if not isinstance(body, dict):
        raise AppHTTPError(422, err('VALIDATION_ERROR', 'Body harus berupa objek JSON'))
    body = {k: v for k, v in body.items() if k not in _STRIP_BODY_KEYS}
    downstream = await post_api_python(f'{_BASE}/submit', json_body=body, params=params)
    return _relay(downstream)


@zis_non_routine_router.get('/batches')
async def znr_list_batches(
    request: Request,
    _: str = Depends(require_menu(_ZNR_LIST_MENU, action='view')),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    begin: str | None = Query(default=None),
    end: str | None = Query(default=None),
    search: str = Query(default=''),
):
    params: dict = {**branch_scope(request), 'page': page, 'limit': limit}
    if begin:
        params['begin'] = begin
    if end:
        params['end'] = end
    if search:
        params['search'] = search
    downstream = await get_api_python(f'{_BASE}/batches', params=params)
    return _relay(downstream)


@zis_non_routine_router.get('/batches/{batch_id}')
async def znr_batch_detail(
    batch_id: int,
    request: Request,
    _: str = Depends(require_menu(_ZNR_LIST_MENU, action='detail')),
):
    downstream = await get_api_python(f'{_BASE}/batches/{batch_id}', params=branch_scope(request))
    return _relay(downstream)


@zis_non_routine_router.delete('/batches/{batch_id}')
async def znr_delete_batch(
    batch_id: int,
    request: Request,
    _: str = Depends(require_menu(_ZNR_LIST_MENU, action='hapus')),
):
    # Membuat pengajuan hapus (maker-checker), bukan hapus langsung.
    downstream = await post_api_python(
        f'{_BASE}/batches/{batch_id}',
        json_body={},
        method='DELETE',
        params=_actor_params(request),
    )
    return _relay(downstream)
