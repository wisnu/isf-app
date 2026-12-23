from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.modules.distribution.dashboard import service
from app.modules.distribution.dashboard.schema import PipelineMode, PipelineStage, StageSort
from app.modules.distribution.scope_guard import REALIZATION_MEMO, in_scope, not_found
from app.shared.db import ping
from app.shared.errors import safe_error
from app.shared.response import err, ok
from app.shared.scope import ScopeBranch

router = APIRouter(prefix='/distribution/dashboard', tags=['distribution-dashboard'])

_MAX_RANGE_DAYS = 366


def _invalid(msg: str) -> JSONResponse:
    return JSONResponse(status_code=422, content=err('VALIDATION_ERROR', msg))


def _validate_filters(
    date_from: str | None,
    date_to: str | None,
    memo_type: str | None,
) -> tuple[date, date] | JSONResponse:
    if not date_from or not date_to:
        return _invalid('date_from dan date_to wajib diisi')
    try:
        d_from = date.fromisoformat(date_from)
        d_to = date.fromisoformat(date_to)
    except ValueError:
        return _invalid('Format tanggal harus YYYY-MM-DD')
    if d_to < d_from:
        return _invalid('date_to tidak boleh lebih awal dari date_from')
    if (d_to - d_from).days > _MAX_RANGE_DAYS:
        return _invalid('Rentang tanggal maksimal 366 hari')
    if memo_type is not None and memo_type not in ('R', 'N'):
        return _invalid("memo_type harus 'R' atau 'N'")

    return d_from, d_to


@router.get('/memo-pipeline')
async def memo_pipeline(
    date_from: str | None = Query(default=None, max_length=10),
    date_to: str | None = Query(default=None, max_length=10),
    memo_type: str | None = Query(default=None, max_length=1),
    branch_code: str | None = Query(default=None, max_length=10),
    scope_branch: ScopeBranch = None,
    mode: PipelineMode = 'open',
    search: str | None = Query(default=None, max_length=100),
    aged_only: bool = False,
    over_realized_only: bool = False,
    open_since: str | None = Query(default=None, max_length=10),
):
    dates = _validate_filters(date_from, date_to, memo_type)
    if isinstance(dates, JSONResponse):
        return dates
    d_from, d_to = dates
    try:
        d_since = date.fromisoformat(open_since) if open_since else None
    except ValueError:
        return _invalid('Format open_since harus YYYY-MM-DD')
    if not await ping():
        return JSONResponse(status_code=503, content=err('DB_UNAVAILABLE', 'Database not ready'))

    effective_branch = scope_branch or branch_code or None
    try:
        data = await service.get_memo_pipeline(
            d_from, d_to, memo_type, effective_branch, mode, search, aged_only, over_realized_only,
            open_since=d_since,
        )
    except Exception as e:  # noqa: BLE001
        return JSONResponse(status_code=500, content=err('INTERNAL_ERROR', safe_error(e)))
    return ok(data.model_dump())


@router.get('/memo-pipeline/stage/{stage}')
async def memo_pipeline_stage(
    stage: PipelineStage,
    date_from: str | None = Query(default=None, max_length=10),
    date_to: str | None = Query(default=None, max_length=10),
    memo_type: str | None = Query(default=None, max_length=1),
    branch_code: str | None = Query(default=None, max_length=10),
    scope_branch: ScopeBranch = None,
    mode: PipelineMode = 'open',
    search: str | None = Query(default=None, max_length=100),
    aged_only: bool = False,
    over_realized_only: bool = False,
    open_since: str | None = Query(default=None, max_length=10),
    sort: StageSort | None = None,
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=25, ge=1, le=100),
):
    dates = _validate_filters(date_from, date_to, memo_type)
    if isinstance(dates, JSONResponse):
        return dates
    d_from, d_to = dates
    try:
        d_since = date.fromisoformat(open_since) if open_since else None
    except ValueError:
        return _invalid('Format open_since harus YYYY-MM-DD')
    if not await ping():
        return JSONResponse(status_code=503, content=err('DB_UNAVAILABLE', 'Database not ready'))

    effective_branch = scope_branch or branch_code or None
    try:
        data = await service.get_memo_pipeline_stage(
            stage, d_from, d_to, memo_type, effective_branch, mode, search,
            aged_only, over_realized_only, sort, page, page_size, open_since=d_since,
        )
    except Exception as e:  # noqa: BLE001
        return JSONResponse(status_code=500, content=err('INTERNAL_ERROR', safe_error(e)))
    return ok(data.model_dump())


@router.get('/memo-pipeline/{memo_id}')
async def memo_pipeline_detail(
    memo_id: int,
    memo_type: str | None = Query(default=None, max_length=1),
    scope_branch: ScopeBranch = None,
):
    if memo_type is not None and memo_type not in ('R', 'N'):
        return _invalid("memo_type harus 'R' atau 'N'")
    if not await ping():
        return JSONResponse(status_code=503, content=err('DB_UNAVAILABLE', 'Database not ready'))
    try:
        if not await in_scope(REALIZATION_MEMO, memo_id, scope_branch):
            return not_found('Memo tidak ditemukan')
        data = await service.get_memo_pipeline_detail(memo_id, memo_type)
    except Exception as e:  # noqa: BLE001
        return JSONResponse(status_code=500, content=err('INTERNAL_ERROR', safe_error(e)))
    if data is None:
        return not_found('Memo tidak ditemukan')
    return ok(data.model_dump())
