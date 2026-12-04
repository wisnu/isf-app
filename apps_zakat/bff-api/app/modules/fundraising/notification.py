"""BFF Notifikasi (K4 Opsi A): template SMS/Email, pengirim email (alamat saja), SMS Log read-only.

Tidak ada pengiriman. `inputer_id` diambil dari session (bukan dari client);
scope cabang single-branch dikirim sebagai `scope_branch` (log difilter lewat cabang donor).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.services.auth import AppHTTPError, require_menu
from app.services.proxy import get_api_python, post_api_python
from app.services.session_ctx import branch_scope, session_json, session_user_id
from app.shared.response import err

_SENDER_MENU = 'fundraising.email.sender-setting'
_LOG_MENU = 'fundraising.sms.log'
_LOG_DELETED_MENU = 'fundraising.sms.log-deleted'

# kind (URL) → menu key; aksi diturunkan dari method (GET→view, PUT→edit).
_TEMPLATE_MENU: dict[str, str] = {
    'sms-donation': 'fundraising.sms.template-donation',
    'sms-birthday': 'fundraising.sms.template-birthday',
    'email-donation': 'fundraising.email.template-donation',
    'email-birthday': 'fundraising.email.template-birthday',
}

_API = '/api/fundraising/notification'

router = APIRouter(prefix='/api/fundraising/notification', tags=['fundraising-notification'])


async def _template_guard(request: Request, kind: str) -> str:
    key = _TEMPLATE_MENU.get(kind)
    if key is None:
        raise AppHTTPError(404, err('NOT_FOUND', 'Jenis template tidak dikenal'))
    await require_menu(key)(request)
    return key


@router.get('/templates/{kind}')
async def get_template(request: Request, kind: str, _: str = Depends(_template_guard)):
    downstream = await get_api_python(f'{_API}/templates/{kind}')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.put('/templates/{kind}')
async def put_template(request: Request, kind: str, _: str = Depends(_template_guard)):
    body = await session_json(request, identity=('inputer_id',), branch_field=None)
    downstream = await post_api_python(
        f'{_API}/templates/{kind}',
        json_body={k: body.get(k) for k in ('body', 'subject', 'inputer_id')},
        method='PUT',
    )
    content = downstream.json()
    audit = getattr(request.app.state, 'audit', None)
    if downstream.status_code == 200 and audit is not None:
        data = content.get('data') or {}
        # Tanpa isi template di audit (hanya metadata).
        await audit.log(
            'notification_template_update',
            user_id=session_user_id(request),
            payload={'kind': kind, 'changed': bool(data.get('changed'))},
        )
    return JSONResponse(status_code=downstream.status_code, content=content)


@router.get('/email/sender')
async def get_email_sender(request: Request, _: str = Depends(require_menu(_SENDER_MENU))):
    downstream = await get_api_python(f'{_API}/email/sender')
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


async def _logs(request: Request, path: str, date_from: str, date_to: str,
                message_type: int | None, page: int, limit: int) -> JSONResponse:
    params: dict = {**branch_scope(request), 'date_from': date_from, 'date_to': date_to,
                    'page': page, 'limit': limit}
    if message_type is not None:
        params['message_type'] = message_type
    downstream = await get_api_python(path, params=params)
    return JSONResponse(status_code=downstream.status_code, content=downstream.json())


@router.get('/sms/logs')
async def list_sms_logs(
    request: Request,
    _: str = Depends(require_menu(_LOG_MENU)),
    date_from: str = Query(..., pattern=r'^\d{4}-\d{2}-\d{2}$'),
    date_to: str = Query(..., pattern=r'^\d{4}-\d{2}-\d{2}$'),
    message_type: int | None = Query(default=None, ge=1, le=5),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=200),
):
    return await _logs(request, f'{_API}/sms/logs', date_from, date_to, message_type, page, limit)


@router.get('/sms/logs/deleted')
async def list_sms_logs_deleted(
    request: Request,
    _: str = Depends(require_menu(_LOG_DELETED_MENU)),
    date_from: str = Query(..., pattern=r'^\d{4}-\d{2}-\d{2}$'),
    date_to: str = Query(..., pattern=r'^\d{4}-\d{2}-\d{2}$'),
    message_type: int | None = Query(default=None, ge=1, le=5),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=200),
):
    return await _logs(request, f'{_API}/sms/logs/deleted', date_from, date_to, message_type, page, limit)
