"""Router Upload ZIS Non Rutin — prefix tanpa /api (main.py menambahkan prefix="/api").

Identitas (`user_id`) & cabang posting (`branch_code` = primary_branch session, A7) serta
`scope_branch` (user single-branch) di-inject BFF sebagai query param (parse: form atau query).
"""
from __future__ import annotations

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import JSONResponse

from app.core.uploads import MAX_UPLOAD_BYTES
from app.shared.actor import MissingIdentityError
from app.shared.errors import safe_error
from app.shared.response import err, ok
from app.shared.scope import ScopeBranch

from . import parse, repository as repo, service
from .schema import ENTITY_DELETE, ENTITY_UPLOAD, SubmitRequest

router = APIRouter(prefix='/finance/upload/zis-non-routine', tags=['upload-zis-non-routine'])

MAX_FILE_BYTES = MAX_UPLOAD_BYTES  # konsisten dengan app/core/uploads.py (10 MB)
_CHUNK = 64 * 1024
_OLE2 = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
_SIGNATURES = {'xls': (_OLE2,), 'xlsx': (b'PK\x03\x04',)}


def _resp(status: int, code: str, exc_or_msg) -> JSONResponse:
    msg = exc_or_msg if isinstance(exc_or_msg, str) else safe_error(exc_or_msg)
    return JSONResponse(status_code=status, content=err(code, msg))


@router.get('/banks')
async def list_banks(scope_branch: ScopeBranch = None):
    rows = await service.list_banks(scope_branch=scope_branch)
    return ok({'rows': [r.model_dump() for r in rows]})


@router.get('/banks/{account_no}/defaults')
async def get_bank_defaults(
    account_no: str,
    branch_code: str = Query(default=''),
    scope_branch: ScopeBranch = None,
):
    try:
        res = await service.get_bank_defaults(account_no, branch_code, scope_branch=scope_branch)
    except LookupError as exc:
        return _resp(404, 'NOT_FOUND', exc)
    except ValueError as exc:  # DefaultProductError / cabang kosong
        return _resp(422, 'VALIDATION_ERROR', exc)
    return ok(res.model_dump())


async def _read_limited(file: UploadFile) -> bytes | None:
    buf = bytearray()
    while True:
        chunk = await file.read(_CHUNK)
        if not chunk:
            return bytes(buf)
        buf.extend(chunk)
        if len(buf) > MAX_FILE_BYTES:
            return None


@router.post('/parse')
async def parse_upload(
    file: UploadFile = File(...),
    account_no: str = Form(...),
    branch_code: str = Form(default=''),
    scope_branch: str | None = Form(default=None),
    branch_code_q: str = Query(default='', alias='branch_code'),
    scope_branch_q: str | None = Query(default=None, alias='scope_branch'),
):
    filename = service.safe_filename(file.filename)
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext not in parse.ALL_EXTENSIONS:
        return _resp(422, 'INVALID_FORMAT', 'Hanya file .xls, .xlsx, atau .csv yang diterima')
    data = await _read_limited(file)
    if data is None:
        return _resp(413, 'PAYLOAD_TOO_LARGE',
                     f'Ukuran file melebihi batas {MAX_FILE_BYTES // (1024 * 1024) or 1} MB')
    if not data:
        return _resp(400, 'PARSE_ERROR', 'File kosong')
    sigs = _SIGNATURES.get(ext)
    if sigs and not any(data.startswith(s) for s in sigs):
        return _resp(422, 'INVALID_FORMAT', 'Isi file tidak sesuai dengan ekstensinya')
    try:
        res = await service.parse_upload(
            account_no=account_no,
            filename=filename,
            ext=ext,
            data=data,
            branch_code=branch_code or branch_code_q,
            scope_branch=scope_branch or scope_branch_q or None,
        )
    except LookupError as exc:
        return _resp(404, 'NOT_FOUND', exc)
    except parse.UnsupportedFormatError as exc:
        return _resp(422, 'INVALID_FORMAT', exc)
    except parse.ParseError as exc:
        return _resp(400, 'PARSE_ERROR', exc)
    except ValueError as exc:  # DefaultProductError / cabang kosong
        return _resp(422, 'VALIDATION_ERROR', exc)
    except Exception as exc:  # noqa: BLE001 — tanpa stack trace ke client
        return _resp(500, 'SERVER_ERROR', exc)
    return ok(res.model_dump())


@router.post('/submit')
async def submit_upload(
    req: SubmitRequest,
    user_id: str = Query(default=''),
    branch_code: str = Query(default=''),
    scope_branch: ScopeBranch = None,
):
    try:
        res = await service.submit_upload(req, user_id, branch_code, scope_branch=scope_branch)
    except MissingIdentityError as exc:
        return _resp(400, 'VALIDATION_ERROR', exc)
    except LookupError as exc:
        return _resp(404, 'NOT_FOUND', exc)
    except parse.UnsupportedFormatError as exc:
        return _resp(422, 'INVALID_FORMAT', exc)
    except (service.RowValidationError, repo.DefaultProductError) as exc:
        return _resp(422, 'VALIDATION_ERROR', exc)
    except ValueError as exc:
        return _resp(400, 'SUBMIT_ERROR', exc)
    return ok({
        'submission_id': res.get('submission_id') or res.get('id'),
        'status': res.get('status', 'PENDING'),
        'kode_entri': 'TRANS042',
        'entity_type': ENTITY_UPLOAD,
    })


@router.get('/batches')
async def list_batches(
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=100),
    begin: str | None = Query(default=None, pattern=r'^\d{4}-\d{2}-\d{2}$'),
    end: str | None = Query(default=None, pattern=r'^\d{4}-\d{2}-\d{2}$'),
    search: str = Query(default='', max_length=100),
    scope_branch: ScopeBranch = None,
):
    rows, total = await service.list_batches(
        page=page, limit=limit, begin=begin, end=end, search=search, scope_branch=scope_branch,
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
        return _resp(404, 'NOT_FOUND', f'Batch {batch_id} tidak ditemukan')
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
    except MissingIdentityError as exc:
        return _resp(400, 'VALIDATION_ERROR', exc)
    except LookupError as exc:
        return _resp(404, 'NOT_FOUND', exc)
    except service.DeleteConflictError as exc:
        return _resp(409, 'DELETE_CONFLICT', exc)
    except ValueError as exc:
        return _resp(400, 'VALIDATION_ERROR', exc)
    return ok({
        'submission_id': res.get('submission_id') or res.get('id'),
        'status': res.get('status', 'PENDING'),
        'kode_entri': 'TRANS045',
        'entity_type': ENTITY_DELETE,
    })
