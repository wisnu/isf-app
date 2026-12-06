"""Router 5 laporan ATK + export XLSX. Scope cabang di-resolve BFF (param `branch`)."""

from __future__ import annotations

import asyncio
from datetime import date, datetime

from fastapi import APIRouter, Query, Response
from fastapi.responses import JSONResponse

from app.modules.generalaffair.stationery import service
from app.modules.generalaffair.stationery.export import build_recap_xlsx, build_tx_xlsx
from app.shared.errors import safe_error
from app.shared.response import err, ok

router = APIRouter(prefix='/generalaffair/report', tags=['generalaffair-stationery-report'])

_DB_UNAVAILABLE = err('DB_UNAVAILABLE', 'Database tidak tersedia')
_XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def _bad(e: ValueError) -> JSONResponse:
    return JSONResponse(status_code=422, content=err('VALIDATION_ERROR', safe_error(e)))


def _label(date_from: date, date_to: date, branch: str | None, extra: str = '') -> str:
    parts = [f'Periode: {date_from:%d-%m-%Y} s/d {date_to:%d-%m-%Y}']
    if branch and branch.strip():
        parts.append(f'Cabang: {branch.strip().upper()}')
    if extra:
        parts.append(extra)
    return ' | '.join(parts)


def _xlsx(content: bytes, slug: str) -> Response:
    filename = f'laporan-atk-{slug}-{datetime.now():%Y%m%d-%H%M%S}.xlsx'
    return Response(
        content=content,
        media_type=_XLSX_MIME,
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )


def _register_tx(kind: str) -> None:
    path = f'/stationery-{kind}'

    async def list_report(
        date_from: date = Query(...),
        date_to: date = Query(...),
        inv_id: int | None = Query(default=None, ge=1),
        branch: str | None = Query(default=None, max_length=10),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=200),
    ):
        try:
            result = await service.list_tx_report(
                kind, date_from=date_from, date_to=date_to, inv_id=inv_id,
                branch=branch, page=page, page_size=page_size,
            )
        except ValueError as e:
            return _bad(e)
        if result is None:
            return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
        return ok(result)

    async def export_report(
        date_from: date = Query(...),
        date_to: date = Query(...),
        inv_id: int | None = Query(default=None, ge=1),
        branch: str | None = Query(default=None, max_length=10),
    ):
        try:
            rows = await service.export_tx_report_rows(
                kind, date_from=date_from, date_to=date_to, inv_id=inv_id, branch=branch,
            )
        except ValueError as e:
            return _bad(e)
        if rows is None:
            return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
        content = await asyncio.to_thread(build_tx_xlsx, kind, rows, _label(date_from, date_to, branch))
        return _xlsx(content, kind)

    list_report.__name__ = f'get_stationery_{kind}_report'
    export_report.__name__ = f'export_stationery_{kind}_report'
    router.add_api_route(path, list_report, methods=['GET'])
    router.add_api_route(f'{path}/export.xlsx', export_report, methods=['GET'])


for _kind in service.TX_REPORTS:
    _register_tx(_kind)


@router.get('/stationery-recap')
async def get_stationery_recap(
    date_from: date = Query(...),
    date_to: date = Query(...),
    search: str | None = Query(default=None, max_length=100),
    branch: str | None = Query(default=None, max_length=10),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    try:
        result = await service.list_recap(
            date_from=date_from, date_to=date_to, search=search,
            branch=branch, page=page, page_size=page_size,
        )
    except ValueError as e:
        return _bad(e)
    if result is None:
        return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
    return ok(result)


@router.get('/stationery-recap/export.xlsx')
async def export_stationery_recap(
    date_from: date = Query(...),
    date_to: date = Query(...),
    search: str | None = Query(default=None, max_length=100),
    branch: str | None = Query(default=None, max_length=10),
):
    try:
        res = await service.export_recap_rows(
            date_from=date_from, date_to=date_to, search=search, branch=branch,
        )
    except ValueError as e:
        return _bad(e)
    if res is None:
        return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
    rows, note = res
    content = await asyncio.to_thread(
        build_recap_xlsx, rows, _label(date_from, date_to, branch), note
    )
    return _xlsx(content, 'recap')
