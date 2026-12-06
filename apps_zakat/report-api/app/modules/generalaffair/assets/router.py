"""FastAPI router for GA Fixed Asset List report & XLSX export."""

from __future__ import annotations

import asyncio
from datetime import datetime

from fastapi import APIRouter, Query, Response
from fastapi.responses import JSONResponse

from app.modules.generalaffair.assets.export import build_asset_list_xlsx
from app.modules.generalaffair.assets.service import (
    export_asset_report_rows,
    list_asset_report,
)
from app.shared.errors import safe_error
from app.shared.response import err, ok

router = APIRouter(prefix='/generalaffair/report/assets', tags=['generalaffair-assets-report'])

_DB_UNAVAILABLE = err('DB_UNAVAILABLE', 'Database tidak tersedia')
_XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


@router.get('')
async def get_asset_report(
    asset_type_id: int | None = Query(default=None, ge=1),
    category: str = Query(default='A', max_length=1),
    register_date_from: str | None = Query(default=None),
    register_date_to: str | None = Query(default=None),
    status: str | None = Query(default=None, max_length=1),
    branch: str | None = Query(default=None, max_length=10),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
):
    try:
        result = await list_asset_report(
            asset_type_id=asset_type_id,
            category=category,
            register_date_from=register_date_from,
            register_date_to=register_date_to,
            status=status,
            branch=branch,
            page=page,
            page_size=page_size,
        )
    except ValueError as e:
        return JSONResponse(status_code=422, content=err('VALIDATION_ERROR', safe_error(e)))
    if result is None:
        return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)
    return ok(result)


@router.get('/export.xlsx')
async def export_asset_report(
    asset_type_id: int | None = Query(default=None, ge=1),
    category: str = Query(default='A', max_length=1),
    register_date_from: str | None = Query(default=None),
    register_date_to: str | None = Query(default=None),
    status: str | None = Query(default=None, max_length=1),
    branch: str | None = Query(default=None, max_length=10),
):
    try:
        rows = await export_asset_report_rows(
            asset_type_id=asset_type_id,
            category=category,
            register_date_from=register_date_from,
            register_date_to=register_date_to,
            status=status,
            branch=branch,
        )
    except ValueError as e:
        return JSONResponse(status_code=422, content=err('VALIDATION_ERROR', safe_error(e)))
    if rows is None:
        return JSONResponse(status_code=503, content=_DB_UNAVAILABLE)

    parts = [f"Kategori: {category.upper()}"]
    if branch:
        parts.append(f"Cabang: {branch.upper()}")
    if register_date_from or register_date_to:
        parts.append(f"Tgl Register: {register_date_from or '-'} s/d {register_date_to or '-'}")
    label = ' | '.join(parts)

    content = await asyncio.to_thread(build_asset_list_xlsx, rows, label)
    filename = f"laporan-daftar-aset-{datetime.now():%Y%m%d-%H%M%S}.xlsx"
    return Response(
        content=content,
        media_type=_XLSX_MIME,
        headers={'Content-Disposition': f'attachment; filename="{filename}"'},
    )
