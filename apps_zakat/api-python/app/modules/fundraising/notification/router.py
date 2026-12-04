from __future__ import annotations

import datetime

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.fundraising.notification import service
from app.modules.fundraising.notification.schema import TemplateUpdateBody
from app.shared.actor import MissingIdentityError
from app.shared.db import ping
from app.shared.errors import safe_error
from app.shared.response import err, ok
from app.shared.scope import ScopeBranch

router = APIRouter(prefix="/fundraising/notification", tags=["fundraising-notification"])


def _unavailable() -> JSONResponse:
    return JSONResponse(status_code=503, content=err("DB_UNAVAILABLE", "Database not ready"))


def _unknown_kind() -> JSONResponse:
    return JSONResponse(status_code=404, content=err("NOT_FOUND", "Jenis template tidak dikenal"))


@router.get("/templates/{kind}")
async def get_template(kind: str):
    k = service.get_kind(kind)
    if k is None:
        return _unknown_kind()
    if not await ping():
        return _unavailable()
    return ok(await service.get_template(k))


@router.put("/templates/{kind}")
async def put_template(kind: str, body: TemplateUpdateBody):
    k = service.get_kind(kind)
    if k is None:
        return _unknown_kind()
    if not await ping():
        return _unavailable()
    try:
        return ok(await service.update_template(k, body=body.body, subject=body.subject, inputer_id=body.inputer_id))
    except MissingIdentityError:
        raise
    except ValueError as e:
        return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", str(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.get("/email/sender")
async def get_email_sender():
    if not await ping():
        return _unavailable()
    return ok(await service.get_sender())


async def _logs(deleted, date_from, date_to, message_type, page, limit, scope_branch):
    if not await ping():
        return _unavailable()
    try:
        return ok(
            await service.list_logs(
                deleted=deleted, date_from=date_from, date_to=date_to, message_type=message_type,
                page=page, limit=limit, scope_branch=scope_branch,
            )
        )
    except ValueError as e:
        return JSONResponse(status_code=422, content=err("VALIDATION_ERROR", str(e)))
    except Exception as e:
        return JSONResponse(status_code=500, content=err("INTERNAL_ERROR", safe_error(e)))


@router.get("/sms/logs")
async def list_sms_logs(
    date_from: datetime.date = Query(..., description="ISO YYYY-MM-DD"),
    date_to: datetime.date = Query(..., description="ISO YYYY-MM-DD"),
    message_type: int | None = Query(default=None, ge=1, le=5),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=200),
    scope_branch: ScopeBranch = None,
):
    return await _logs(False, date_from, date_to, message_type, page, limit, scope_branch)


@router.get("/sms/logs/deleted")
async def list_sms_logs_deleted(
    date_from: datetime.date = Query(..., description="ISO YYYY-MM-DD"),
    date_to: datetime.date = Query(..., description="ISO YYYY-MM-DD"),
    message_type: int | None = Query(default=None, ge=1, le=5),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=200),
    scope_branch: ScopeBranch = None,
):
    return await _logs(True, date_from, date_to, message_type, page, limit, scope_branch)
