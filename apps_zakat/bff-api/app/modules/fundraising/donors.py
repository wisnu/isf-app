from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import current_user_id_or_401, require_menu
from app.services.session_ctx import session_json
from app.services.proxy import get_api_python, post_api_python
from app.services.session_ctx import branch_scope, resolve_branch, session_user_id

_CORP_MENU = 'fundraising.donor.corporate'
_IND_MENU = 'fundraising.donor.individual'

corporate_router = APIRouter(
    prefix='/api/fundraising/donors/corporate',
    tags=['fundraising-donor-corporate'],
)

individual_router = APIRouter(
    prefix='/api/fundraising/donors/individual',
    tags=['fundraising-donor-individual'],
)

lookup_router = APIRouter(
    prefix='/api/fundraising/donors',
    tags=['fundraising-donor-lookup'],
)


# ── Tambah/ubah donatur → otorisasi save-and-submit (grup FUND-011, K2 hybrid) ────
# Donatur Individu/Korporat TIDAK ditulis langsung: submission `donor_individual` /
# `donor_corporate` (PENDING) lalu dieksekusi dispatcher api-python setelah SPVPHP menyetujui.
# Identitas maker & cabang dari session — bukan dari body. Respons 202 {submission_id, status}.
_SAVE_AND_SUBMIT = '/api/finance/monitoring/authorization/save-and-submit/'
_MODULE = 'penghimpunan'  # nilai FROZEN (otorisasi.entity_config.module)
# Kunci yang tidak boleh datang dari client (metadata otorisasi / identitas).
_RESERVED_KEYS = frozenset({
    'action', 'donor_id', 'before', 'entity_type', 'module',
    'user_id', 'inputer_id', 'input_user', 'submitted_by', 'created_by', 'updated_by',
})


def _form_fields(body: dict) -> dict:
    return {k: v for k, v in body.items() if k not in _RESERVED_KEYS}


async def _submit_donor(
    request: Request, entity_type: str, action: str, body: dict, branch_code: str,
    donor_id: int | None = None,
) -> JSONResponse:
    payload = _form_fields(body)
    payload['action'] = action
    payload['branch_code'] = branch_code
    if donor_id is not None:
        payload['donor_id'] = donor_id
    downstream = await post_api_python(
        _SAVE_AND_SUBMIT,
        json_body={'entity_type': entity_type, 'module': _MODULE, 'payload': payload},
        params={'user_id': session_user_id(request), 'branch_code': branch_code},
    )
    status = 202 if downstream.status_code == 200 else downstream.status_code
    return JSONResponse(status_code=status, content=downstream.json())


async def _donor_branch(request: Request, kind: str, donor_id: int) -> tuple[str | None, JSONResponse | None]:
    """Cabang donatur dari DB (bukan body). Pakai scope session → donatur cabang lain = 404 (IDOR)."""
    detail = await get_api_python(
        f'/api/fundraising/donors/{kind}/{donor_id}', params=branch_scope(request),
    )
    if detail.status_code != 200:
        return None, JSONResponse(status_code=detail.status_code, content=detail.json())
    data = ((detail.json() or {}).get('data') or {}).get('data') or {}
    # resolve_branch menegakkan: single-branch hanya cabangnya sendiri (403 BRANCH_DENIED).
    return resolve_branch(request, data.get('branch_code') or None), None


async def _audit_status(request: Request, kind: str, donor_id: int, status: str) -> None:
    """Audit toggle aktif/nonaktif (langsung, tanpa otorisasi). Hanya metadata."""
    audit = getattr(request.app.state, 'audit', None)
    if audit is None:
        return
    try:
        await audit.log(
            'donor_status_changed',
            user_id=session_user_id(request),
            payload={'donor_type': kind, 'donor_id': donor_id, 'status': status},
        )
    except Exception:  # noqa: BLE001 — audit gagal tidak boleh menggagalkan aksi
        pass


async def _toggle_status(request: Request, kind: str, donor_id: int) -> JSONResponse:
    body = await session_json(request)
    downstream = await post_api_python(
        f'/api/fundraising/donors/{kind}/{donor_id}/status',
        json_body=body,
        method='PATCH',
        params={**branch_scope(request), 'user_id': session_user_id(request)},
    )
    if downstream.status_code == 200:
        await _audit_status(request, kind, donor_id, str(body.get('status')))
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── Lookups ───────────────────────────────────────────────────────────────────

@lookup_router.get('/lookup/provinces')
async def lookup_provinces(request: Request):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await get_api_python('/api/fundraising/donors/lookup/provinces')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@lookup_router.get('/lookup/countries')
async def lookup_countries(request: Request):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await get_api_python('/api/fundraising/donors/lookup/countries')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@lookup_router.get('/lookup/marketers')
async def lookup_marketers(request: Request):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await get_api_python('/api/fundraising/donors/lookup/marketers')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@lookup_router.get('/lookup/field-of-work')
async def lookup_field_of_work(request: Request):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await get_api_python('/api/fundraising/donors/lookup/field-of-work')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@lookup_router.get('/lookup/work-areas')
async def lookup_work_areas(request: Request):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await get_api_python('/api/fundraising/donors/lookup/work-areas')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


# ── Corporate ─────────────────────────────────────────────────────────────────

@corporate_router.get('')
async def list_corporate(
    request: Request,
    _: str = Depends(require_menu(_CORP_MENU)),
    search: str | None = Query(default=None),
    search_by: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    params: dict = {**branch_scope(request), 'page': page, 'page_size': page_size}
    if search:
        params['search'] = search
    if search_by:
        params['search_by'] = search_by
    if status:
        params['status'] = status
    downstream = await get_api_python('/api/fundraising/donors/corporate', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@corporate_router.get('/pending')
async def list_corporate_pending(
    request: Request,
    _: str = Depends(require_menu(_CORP_MENU)),
):
    """Submission PENDING/PROCESSING (badge "Menunggu otorisasi" di list donatur)."""
    downstream = await get_api_python(
        '/api/fundraising/donors/corporate/pending', params=branch_scope(request),
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@corporate_router.get('/{donor_id}')
async def get_corporate(
    request: Request,
    donor_id: int,
    _: str = Depends(require_menu(_CORP_MENU)),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await get_api_python(f'/api/fundraising/donors/corporate/{donor_id}', params=branch_scope(request))
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@corporate_router.post('', status_code=202)
async def create_corporate(
    request: Request,
    _: str = Depends(require_menu(_CORP_MENU)),
):
    """Ajukan donatur baru (PENDING) — donor_id baru ada setelah AUTHORIZED."""
    body = await session_json(request, force_branch=True)
    return await _submit_donor(request, 'donor_corporate', 'create', body, body['branch_code'])


@corporate_router.put('/{donor_id}')
async def update_corporate(
    request: Request,
    donor_id: int,
    _: str = Depends(require_menu(_CORP_MENU)),
):
    """Ajukan perubahan donatur (PENDING). Cabang submission = cabang donatur di DB."""
    body = await session_json(request, branch_field=None)
    branch, error = await _donor_branch(request, 'corporate', donor_id)
    if error is not None:
        return error
    return await _submit_donor(request, 'donor_corporate', 'update', body, branch or '', donor_id)


@corporate_router.patch('/{donor_id}/status')
async def toggle_corporate_status(
    request: Request,
    donor_id: int,
    _: str = Depends(require_menu(_CORP_MENU)),
):
    """Aktif/nonaktif tetap langsung (parity legacy) + jejak (nonactiveuser/audit_log)."""
    return await _toggle_status(request, 'corporate', donor_id)


# ── Individual ────────────────────────────────────────────────────────────────

@individual_router.get('')
async def list_individual(
    request: Request,
    _: str = Depends(require_menu(_IND_MENU)),
    search: str | None = Query(default=None),
    search_by: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    params: dict = {**branch_scope(request), 'page': page, 'page_size': page_size}
    if search:
        params['search'] = search
    if search_by:
        params['search_by'] = search_by
    if status:
        params['status'] = status
    downstream = await get_api_python('/api/fundraising/donors/individual', params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@individual_router.get('/pending')
async def list_individual_pending(
    request: Request,
    _: str = Depends(require_menu(_IND_MENU)),
):
    """Submission PENDING/PROCESSING (badge "Menunggu otorisasi" di list donatur)."""
    downstream = await get_api_python(
        '/api/fundraising/donors/individual/pending', params=branch_scope(request),
    )
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@individual_router.get('/{donor_id}')
async def get_individual(
    request: Request,
    donor_id: int,
    _: str = Depends(require_menu(_IND_MENU)),
):
    _, err_resp = await current_user_id_or_401(request)
    if err_resp:
        return err_resp
    downstream = await get_api_python(f'/api/fundraising/donors/individual/{donor_id}', params=branch_scope(request))
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@individual_router.post('', status_code=202)
async def create_individual(
    request: Request,
    _: str = Depends(require_menu(_IND_MENU)),
):
    """Ajukan donatur baru (PENDING) — donor_id baru ada setelah AUTHORIZED."""
    body = await session_json(request, force_branch=True)
    return await _submit_donor(request, 'donor_individual', 'create', body, body['branch_code'])


@individual_router.put('/{donor_id}')
async def update_individual(
    request: Request,
    donor_id: int,
    _: str = Depends(require_menu(_IND_MENU)),
):
    """Ajukan perubahan donatur (PENDING). Cabang submission = cabang donatur di DB."""
    body = await session_json(request, branch_field=None)
    branch, error = await _donor_branch(request, 'individual', donor_id)
    if error is not None:
        return error
    return await _submit_donor(request, 'donor_individual', 'update', body, branch or '', donor_id)


@individual_router.patch('/{donor_id}/status')
async def toggle_individual_status(
    request: Request,
    donor_id: int,
    _: str = Depends(require_menu(_IND_MENU)),
):
    """Aktif/nonaktif tetap langsung (parity legacy) + jejak (nonactiveuser/audit_log)."""
    return await _toggle_status(request, 'individual', donor_id)